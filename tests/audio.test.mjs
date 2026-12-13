// Tests for the pure parts of web/audio.js, web/pcm-worklet.js and web/engines.js.
// Run: node --test tests/
import { test } from 'node:test';
import assert from 'node:assert/strict';

import {
  createVad, createAudio, frameDb, percentile, encodeWav, parseWav, beepPlan, beepDuration, levelToUnit,
  SAMPLE_RATE, FRAME_SAMPLES, classifyPress, createTurnBuffer, holdTonePlan, KEY_SEGMENT_END_MS,
  createKeyGesture, DOUBLE_MS,
} from '../web/audio.js';
import { createMachine, STATES } from '../web/core.js';
import { Resampler } from '../web/pcm-worklet.js';
import {
  splitRuns, splitSentences, unsureMask, browserResult, pickVoice, backoffDelay, normalizeResult,
  wavDuration, statusPills, serverTranscribe, checkHealth, configureEngines, engineInfo, createSTT,
  createTTS, stopHealthPolling,
} from '../web/engines.js';

// ---------------------------------------------------------------- signal helpers (16 kHz)

function rng(seed = 1) { // mulberry32: deterministic noise
  return () => {
    seed |= 0; seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}
const N = (ms, sr = SAMPLE_RATE) => Math.round((ms / 1000) * sr);
function noise(ms, db, seed = 7) {
  const r = rng(seed);
  const a = 10 ** (db / 20) * Math.sqrt(3); // uniform noise with this RMS
  return Float32Array.from({ length: N(ms) }, () => (r() * 2 - 1) * a);
}
function tone(ms, db, freq = 300, sr = SAMPLE_RATE) {
  const a = 10 ** (db / 20) * Math.SQRT2;
  return Float32Array.from({ length: N(ms, sr) }, (_, i) => a * Math.sin((2 * Math.PI * freq * i) / sr));
}
function cat(...parts) {
  const out = new Float32Array(parts.reduce((n, p) => n + p.length, 0));
  let off = 0;
  for (const p of parts) { out.set(p, off); off += p.length; }
  return out;
}
/** Push samples through a VAD in 20 ms frames; returns all events. */
function run(vad, samples, gated = false) {
  const events = [];
  for (let i = 0; i + FRAME_SAMPLES <= samples.length; i += FRAME_SAMPLES) {
    events.push(...vad.push(samples.subarray(i, i + FRAME_SAMPLES), gated));
  }
  return events;
}
const ofType = (events, type) => events.filter((e) => e.type === type);
const near = (a, b, tol, msg) => assert.ok(Math.abs(a - b) <= tol, `${msg}: ${a} not within ${tol} of ${b}`);
const rms = (x) => Math.sqrt(x.reduce((s, v) => s + v * v, 0) / x.length);
const wait = (ms) => new Promise((r) => setTimeout(r, ms));

// ---------------------------------------------------------------- helpers

test('frameDb measures RMS level in dBFS', () => {
  near(frameDb(tone(20, -20)), -20, 0.2, 'tone');
  near(frameDb(noise(20, -50)), -50, 1.5, 'noise');
  assert.equal(frameDb(new Float32Array(320)), -140);
  assert.equal(percentile([5, 1, 3, 2, 4], 0), 1);
  assert.equal(percentile([5, 1, 3, 2, 4], 50), 3);
  assert.equal(percentile([5, 1, 3, 2, 4], 100), 5);
  assert.equal(levelToUnit(-100), 0);
  assert.equal(levelToUnit(0), 1);
});

test('encodeWav writes a 16 kHz mono PCM16 WAV that parseWav reads back', () => {
  const x = cat(tone(100, -6), Float32Array.of(1, -1, 2, -2)); // also clips out-of-range values
  const wav = encodeWav(x, 16000);
  assert.equal(wav.byteLength, 44 + x.length * 2);
  const v = new DataView(wav);
  assert.equal(v.getUint32(24, true), 16000);
  assert.equal(v.getUint16(22, true), 1);
  assert.equal(v.getUint16(34, true), 16);
  const back = parseWav(wav);
  assert.equal(back.sampleRate, 16000);
  assert.equal(back.channels.length, 1);
  assert.equal(back.channels[0].length, x.length);
  for (let i = 0; i < x.length - 4; i++) near(back.channels[0][i], x[i], 1 / 16000, 'sample ' + i);
  near(back.channels[0][x.length - 2], 1, 0.001, 'clipped +');
  near(back.channels[0][x.length - 1], -1, 0.001, 'clipped -');
  assert.throws(() => parseWav(new ArrayBuffer(8)));
  near(wavDuration(encodeWav(new Float32Array(16000))), 1, 1e-9, 'wavDuration');
});

// ---------------------------------------------------------------- resampler (pcm-worklet.js)

test('Resampler 48k -> 16k keeps a 1 kHz tone and its level', () => {
  const rs = new Resampler(48000, 16000);
  const x = tone(1000, -10, 1000, 48000);
  let out = [];
  for (let i = 0; i < x.length; i += 128) out.push(rs.push(x.subarray(i, i + 128))); // worklet-sized blocks
  out = cat(...out);
  near(out.length, 16000, 20, 'length');
  const mid = out.subarray(2000, 14000);
  near(20 * Math.log10(rms(mid)), -10, 0.15, 'level');
  // Same output whether fed in blocks or at once.
  const whole = new Resampler(48000, 16000).push(x);
  for (let i = 0; i < Math.min(whole.length, out.length); i += 97) near(out[i], whole[i], 1e-5, 'block ' + i);
});

test('Resampler 44.1k -> 16k works and removes content above 8 kHz', () => {
  const ok = new Resampler(44100, 16000).push(tone(1000, -10, 440, 44100));
  near(ok.length, 16000, 30, 'length');
  near(20 * Math.log10(rms(ok.subarray(2000, 14000))), -10, 0.2, '440 Hz level');
  // 12 kHz would alias to 4 kHz without the low-pass filter; it must be gone (> 40 dB down).
  const alias = new Resampler(48000, 16000).push(tone(1000, -10, 12000, 48000));
  assert.ok(20 * Math.log10(rms(alias.subarray(2000, 14000))) < -50, 'aliasing suppressed');
  assert.equal(new Resampler(16000, 16000).push(Float32Array.of(0.5)).length, 1);
});

// ---------------------------------------------------------------- VAD

test('calibrate measures the noise floor (quietest 10 %)', () => {
  const vad = createVad();
  vad.calibrate(1000);
  const ev = run(vad, noise(1200, -55));
  const cal = ofType(ev, 'calibrated');
  assert.equal(cal.length, 1);
  near(cal[0].floorDb, -55, 2, 'floor');
  assert.equal(cal[0].noisy, false);
  near(vad.thresholds().start, cal[0].floorDb + 10, 1e-9, 'start = floor + 10 dB');
});

test('an utterance: start at floor+10 dB, 300 ms pre-roll, ends after 1500 ms quiet', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -55));
  vad.arm({ mode: 'answer' });
  const ev = run(vad, cat(noise(500, -55, 2), tone(1000, -25), noise(2000, -55, 3)));
  assert.equal(ofType(ev, 'start').length, 1);
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  const e = ends[0];
  assert.equal(e.reason, 'silence');
  assert.equal(e.mode, 'answer');
  near(e.prerollMs, 300, 1, 'pre-roll');
  near(e.speechMs, 1000, 20, 'speech');
  near(e.ms, 300 + 1000 + 300, 25, 'clip = pre-roll + speech + 300 ms tail');
  near(e.totalMs, 300 + 1000 + 1500, 25, 'ended after 1500 ms of quiet');
  // The pre-roll is the quiet just before; the speech follows it.
  assert.ok(frameDb(e.samples.subarray(0, 320)) < -50, 'pre-roll is quiet');
  assert.ok(frameDb(e.samples.subarray(N(320), N(340))) > -30, 'speech after pre-roll');
  assert.equal(vad.armed, false, 'one utterance per listen');
  // More speech without a new arm() is ignored.
  assert.equal(ofType(run(vad, cat(tone(600, -25), noise(2000, -55))), 'start').length, 0);
});

test('thinking pauses shorter than endMs do not split a sentence; endMs is configurable', () => {
  const vad = createVad();
  vad.setFloor(-55);
  vad.arm();
  const ev = run(vad, cat(tone(500, -25), noise(1000, -55), tone(500, -25), noise(1700, -55)));
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  near(ends[0].speechMs, 2000, 25, 'both parts in one utterance');

  vad.arm({ endMs: 800 });
  const ev2 = run(vad, cat(tone(500, -25), noise(1000, -55)));
  assert.equal(ofType(ev2, 'end').length, 1);
  const e2 = ofType(ev2, 'end')[0];
  near(e2.totalMs - e2.prerollMs, 500 + 800, 25, 'ends after 800 ms');
});

test('blips shorter than 250 ms are ignored and listening continues', () => {
  const vad = createVad();
  vad.setFloor(-55);
  vad.arm({ mode: 'reply' });
  const ev = run(vad, cat(tone(120, -20), noise(1700, -55)));
  assert.equal(ofType(ev, 'blip').length, 1);
  assert.equal(ofType(ev, 'end').length, 0);
  assert.equal(vad.armed, true);
  // A short real reply ("haan", ~300 ms) still counts.
  const ev2 = run(vad, cat(tone(300, -25), noise(1700, -55)));
  assert.equal(ofType(ev2, 'end').length, 1);
  assert.equal(ofType(ev2, 'end')[0].mode, 'reply');
});

test('an utterance is capped at 30 s', () => {
  const vad = createVad();
  vad.setFloor(-55);
  vad.arm();
  // speech-like: words with short gaps at the room level (a perfectly steady 31 s tone is the
  // room, not her: the louder-room check drops it)
  const words = [];
  for (let i = 0; i < 100; i++) words.push(tone(220, -25), noise(100, -55, i));
  const ev = run(vad, cat(...words));
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  assert.equal(ends[0].reason, 'max');
  near(ends[0].totalMs, 30000, 20, '30 s');
});

test('echo gate: gated frames never start speech and clear the pre-roll', () => {
  const vad = createVad();
  vad.setFloor(-55);
  vad.arm();
  assert.equal(run(vad, tone(2000, -15), true).length, 0, 'our own loud playback is ignored');
  // 100 ms un-gated quiet, then speech: the pre-roll holds only those 100 ms, not the playback.
  const ev = run(vad, cat(noise(100, -55), tone(600, -25), noise(1600, -55)));
  const e = ofType(ev, 'end')[0];
  assert.ok(e);
  near(e.prerollMs, 100, 1, 'pre-roll after the gate');
  // Speech cut by playback is kept (reason gated) if long enough.
  vad.arm();
  run(vad, tone(600, -25));
  const g = run(vad, tone(100, -15), true);
  assert.equal(ofType(g, 'end')[0].reason, 'gated');
});

test('silence events every 500 ms while waiting; gated time does not count', () => {
  const vad = createVad();
  vad.setFloor(-55);
  vad.arm({ mode: 'reply' });
  const ev = ofType(run(vad, noise(2100, -55)), 'silence');
  assert.deepEqual(ev.map((e) => e.ms), [500, 1000, 1500, 2000]);
  run(vad, noise(200, -55), true); // playback (a re-ask) restarts the count
  assert.deepEqual(ofType(run(vad, noise(600, -55)), 'silence').map((e) => e.ms), [500]);
  vad.disarm();
  assert.equal(ofType(run(vad, noise(1000, -55)), 'silence').length, 0, 'no silence events when not listening');
});

test('push-to-talk: startNow/endNow ignore level and survive the gate tail', () => {
  const vad = createVad();
  vad.setFloor(-55);
  const ev = vad.startNow({ mode: 'answer' });
  assert.equal(ev[0].type, 'start');
  run(vad, noise(200, -55), true); // gate tail after Space stopped the read-back
  run(vad, cat(noise(2000, -55), tone(300, -25), noise(2000, -55)));
  assert.equal(vad.speaking, true, 'silence does not end a push-to-talk turn');
  const end = vad.endNow();
  assert.equal(end[0].type, 'end');
  assert.equal(end[0].reason, 'forced');
  near(end[0].ms, 4300, 25, 'everything kept');
});

test('noise floor adapts and flags a noisy room', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -60));
  near(vad.floorDb, -60, 2, 'quiet room');
  const ev = run(vad, noise(12000, -30, 9));
  near(vad.floorDb, -30, 2, 'floor follows the louder room');
  assert.equal(ofType(ev, 'noisy').length, 1);
  assert.equal(vad.noisy, true);
  run(vad, noise(12000, -60, 5));
  assert.equal(vad.noisy, false);
});

test('a silent room still needs a real voice level to start (-60 dBFS minimum)', () => {
  const vad = createVad();
  vad.setFloor(-90);
  vad.arm();
  assert.equal(ofType(run(vad, tone(500, -65)), 'start').length, 0);
  assert.equal(ofType(run(vad, tone(500, -50)), 'start').length, 1);
});

// ---------------------------------------------------------------- earcons

test('beep plans match the spec', () => {
  const listen = beepPlan('listen');
  assert.equal(listen[0].f0, 600);
  assert.equal(listen[0].f1, 900);
  assert.equal(beepPlan('saved')[0].f0, 880);
  near(beepDuration(beepPlan('saved')), 0.15, 1e-9, 'saved 150 ms');
  const err = beepPlan('error');
  assert.equal(err.length, 2);
  assert.ok(err.every((b) => b.f0 === 220));
  near(beepDuration(beepPlan('tick')), 0.03, 1e-9, 'tick 30 ms');
  assert.equal(beepPlan('tick')[0].f0, 1000);
  assert.ok(beepPlan('tick')[0].gain < listen[0].gain, 'tick is soft');
  assert.deepEqual(beepPlan('nope'), []);
});

// ---------------------------------------------------------------- createAudio with a fake AudioContext

class FakeParam {
  constructor(v) { this.value = v; }
  setValueAtTime() {}
  linearRampToValueAtTime() {}
  exponentialRampToValueAtTime() {}
}
class FakeNode { connect() {} disconnect() {} }
class FakeCtx {
  constructor() { this.state = 'running'; this.sampleRate = 48000; this.destination = new FakeNode(); this.t0 = performance.now(); this.log = []; }
  get currentTime() { return (performance.now() - this.t0) / 1000; }
  createGain() { const n = new FakeNode(); n.gain = new FakeParam(1); return n; }
  createBuffer(ch, len, sr) {
    const data = Array.from({ length: ch }, () => new Float32Array(len));
    return { duration: len / sr, numberOfChannels: ch, length: len, sampleRate: sr, getChannelData: (i) => data[i] };
  }
  async decodeAudioData(ab) {
    const w = parseWav(ab);
    return this.createBuffer(w.channels.length, w.channels[0].length, w.sampleRate);
  }
  createBufferSource() {
    const n = new FakeNode();
    n.playbackRate = new FakeParam(1);
    n.start = () => {
      this.log.push({ type: 'wav', at: performance.now() });
      n.t = setTimeout(() => n.onended && n.onended(), n.buffer.duration * 1000);
    };
    n.stop = () => { clearTimeout(n.t); setTimeout(() => n.onended && n.onended(), 0); };
    return n;
  }
  createOscillator() {
    const n = new FakeNode();
    n.frequency = new FakeParam(440);
    n.start = () => this.log.push({ type: 'osc', at: performance.now() });
    n.stop = (t) => {
      clearTimeout(n.t);
      const ms = t === undefined ? 0 : Math.max(0, (t - this.currentTime) * 1000);
      n.t = setTimeout(() => n.onended && n.onended(), ms);
    };
    return n;
  }
  async resume() { this.state = 'running'; }
  async close() { this.state = 'closed'; }
}

function fakeAudio(extra = {}) {
  const got = { utterances: [], mic: [], levels: 0, errors: [] };
  const audio = createAudio({
    createContext: () => new FakeCtx(),
    onUtterance: (c) => got.utterances.push(c),
    onLevel: () => { got.levels++; },
    onError: (e) => got.errors.push(e.code),
    ...extra,
  });
  audio.on('mic', (open, reason) => got.mic.push([open, reason]));
  audio.vad.setFloor(-55);
  return { audio, got };
}

test('createAudio: fed audio becomes a clip with a 16 kHz WAV', async () => {
  const { audio, got } = fakeAudio();
  await audio.listen({ mode: 'reply' }); // no real mic in node: the error is reported, the VAD still runs
  assert.ok(got.errors.includes('mic_unsupported'));
  audio.feed(cat(noise(400, -55), tone(700, -25), noise(1600, -55)));
  assert.equal(got.utterances.length, 1);
  const clip = got.utterances[0];
  assert.equal(clip.mode, 'reply');
  assert.equal(clip.sampleRate, 16000);
  assert.equal(clip.reason, 'silence');
  near(clip.ms, 1300, 25, 'clip length');
  const w = parseWav(clip.wav);
  assert.equal(w.sampleRate, 16000);
  assert.equal(w.channels[0].length, clip.samples.length);
  assert.ok(got.levels > 0, 'level meter fed');
  assert.deepEqual(got.mic, [[true, 'open'], [false, 'utterance']]);
  audio.close();
});

test('createAudio: playback gates the mic until 300 ms after its exact end', async () => {
  const { audio, got } = fakeAudio();
  await audio.listen();
  const wav = encodeWav(new Float32Array(N(200)), 16000); // 200 ms
  const t0 = performance.now();
  const p = audio.playWav(wav);
  assert.equal(audio.state.gated, true);
  audio.feed(cat(tone(600, -20), noise(1600, -55))); // the app's own voice in the mic
  assert.equal(got.utterances.length, 0, 'nothing heard while playing');
  assert.equal(await p, 'ended');
  const took = performance.now() - t0;
  assert.ok(took >= 190 && took < 450, 'resolved at the end of the WAV (' + took + ' ms)');
  audio.feed(cat(tone(600, -20), noise(1600, -55))); // inside the 300 ms tail
  assert.equal(got.utterances.length, 0, 'still gated in the tail');
  await wait(330);
  assert.equal(audio.state.gated, false);
  audio.feed(cat(noise(100, -55), tone(600, -25), noise(1600, -55)));
  assert.equal(got.utterances.length, 1, 'heard after the tail');
  assert.ok(got.mic.some(([open, r]) => !open && r === 'gated'), 'mic reported closed while playing');
  audio.close();
});

test('createAudio: one playback queue, in order; stopPlayback cuts it', async () => {
  const { audio } = fakeAudio();
  const order = [];
  const a = audio.playWav(encodeWav(new Float32Array(N(150)), 16000)).then((r) => order.push(['wav', r]));
  const b = audio.beep('listen').then((r) => order.push(['beep', r]));
  await Promise.all([a, b]);
  assert.deepEqual(order, [['wav', 'ended'], ['beep', 'ended']]);

  const long = audio.playWav(encodeWav(new Float32Array(N(3000)), 16000));
  const queued = audio.beep('saved');
  await wait(50);
  assert.equal(audio.stopPlayback(), 2);
  assert.equal(await long, 'stopped');
  assert.equal(await queued, 'stopped');
  assert.equal(await audio.playWav(Promise.reject(new Error('fetch failed'))), 'failed');
  audio.close();
});

test('createAudio: hold() gates the mic for outside sounds (browser speech)', async () => {
  const { audio, got } = fakeAudio();
  await audio.listen();
  const release = audio.hold();
  audio.feed(cat(tone(600, -20), noise(1600, -55)));
  assert.equal(got.utterances.length, 0);
  release();
  await wait(330);
  audio.feed(cat(noise(100, -55), tone(600, -25), noise(1600, -55)));
  assert.equal(got.utterances.length, 1);
  audio.close();
});

// ---------------------------------------------------------------- one-key turns (docs/ONE_KEY_SPEC.md)

test('classifyPress: shorter than the hold time = tap, at least the hold time = hold', () => {
  assert.equal(classifyPress(0, 150, 1000), 'tap');
  assert.equal(classifyPress(1000, 1999, 1000), 'tap');
  assert.equal(classifyPress(1000, 2000, 1000), 'hold');
  assert.equal(classifyPress(0, 5000, 1000), 'hold');
  assert.equal(classifyPress(0, 700, 600), 'hold', 'hold time is adjustable (0.6 s)');
  assert.equal(classifyPress(0, 1400, 1500), 'tap', '(1.5 s)');
  assert.equal(classifyPress(0, 999), 'tap', 'default 1 s');
  assert.equal(classifyPress(0, 1000), 'hold');
  assert.equal(classifyPress(NaN, 2000, 1000), 'tap', 'bad input is never a send');
  assert.equal(classifyPress(500, 100, 1000), 'tap');
});

test('turn buffer: pause keeps the partial, resume appends, combine gives one sentence', () => {
  const tb = createTurnBuffer();
  const a = tone(400, -20, 300);
  const b = tone(300, -20, 500);
  for (let i = 0; i < a.length; i += FRAME_SAMPLES) assert.equal(tb.append(a.subarray(i, i + FRAME_SAMPLES)), true);
  tb.pause();
  assert.equal(tb.paused, true);
  assert.equal(tb.append(noise(20, -30)), false, 'nothing is recorded while paused');
  assert.equal(tb.samples, a.length, 'the partial is kept');
  tb.resume();
  for (let i = 0; i < b.length; i += FRAME_SAMPLES) tb.append(b.subarray(i, i + FRAME_SAMPLES));
  const out = tb.combine();
  assert.equal(out.length, a.length + b.length);
  assert.deepEqual(Array.from(out.subarray(0, 50)), Array.from(a.subarray(0, 50)));
  assert.deepEqual(Array.from(out.subarray(a.length, a.length + 50)), Array.from(b.subarray(0, 50)), 'part 2 follows part 1 directly');
  near(tb.ms, 700, 1, 'ms');
  assert.equal(tb.heard, false, 'no speech marked yet');
});

test('turn buffer: a dropped segment (a spoken command) is cut out; marks are clamped', () => {
  const tb = createTurnBuffer();
  const parts = [tone(200, -20, 300), tone(200, -20, 700), tone(200, -20, 1100)];
  for (const p of parts) tb.append(p);
  const n = N(200);
  const s1 = tb.mark(0, n, 180);
  const cmd = tb.mark(n, 2 * n, 150);
  assert.equal(tb.heard, true);
  assert.equal(tb.segments, 2);
  assert.equal(tb.drop(cmd), true);
  assert.equal(tb.drop(cmd), false, 'dropped once');
  assert.equal(tb.drop(999), false);
  const out = tb.combine();
  assert.equal(out.length, 2 * n);
  assert.deepEqual(Array.from(out.subarray(n, n + 40)), Array.from(parts[2].subarray(0, 40)), 'the command audio is gone');
  assert.equal(tb.samples, 2 * n);
  assert.equal(tb.speechMs, 180);
  assert.equal(tb.segments, 1);
  assert.equal(tb.mark(10, 5), null, 'empty range');
  const id = tb.mark(-100, 99999);
  assert.equal(tb.drop(id), true);
  assert.equal(tb.combine().length, 0, 'clamped to what was recorded');
  assert.equal(s1, 1);
});

test('turn buffer: full at its cap', () => {
  const tb = createTurnBuffer({ maxMs: 100 });
  let ok = 0;
  for (let i = 0; i < 10; i++) if (tb.append(new Float32Array(FRAME_SAMPLES))) ok++;
  assert.equal(ok, 5);
  assert.equal(tb.full, true);
  near(tb.ms, 100, 1e-9, 'kept up to the cap');
});

test('earcons: "sent" chime and the rising hold tone', () => {
  const sent = beepPlan('sent');
  assert.equal(sent.length, 2);
  assert.ok(sent[1].f0 > sent[0].f0, 'rising notes');
  assert.ok(beepDuration(sent) < 0.4, 'short');
  const hold = holdTonePlan(1000);
  near(beepDuration(hold), 1, 1e-9, 'as long as the hold time');
  assert.ok(hold[0].f1 > hold[0].f0, 'rising');
  assert.ok(hold[0].gain < sent[0].gain, 'softer than the chime');
  near(beepDuration(holdTonePlan(600)), 0.6, 1e-9, 'follows the setting');
});

test('createAudio key mode: one sentence across silence, pause and resume; sendTurn gives ONE clip', async () => {
  const { audio, got } = fakeAudio();
  const segments = [];
  const silences = [];
  audio.on('segment', (c) => segments.push(c));
  audio.on('silence', (ms, info) => silences.push([ms, info.heard]));
  await audio.listen({ mode: 'answer', end: 'key', keep: false, paused: false });

  // Part 1, then 2 s of quiet: in auto mode this would end the sentence. Here it is one segment.
  audio.feed(cat(noise(400, -55), tone(1000, -25), noise(2000, -55, 3)));
  assert.equal(got.utterances.length, 0, 'silence never ends a key-mode turn');
  assert.equal(segments.length, 1);
  assert.ok(segments[0].seg != null, 'recorded segment');
  near(segments[0].speechMs, 1000, 25, 'segment speech');
  assert.equal(audio.state.turn.heard, true);
  assert.ok(silences.length > 0 && silences.every(([, heard]) => heard === true), 'silence says she spoke');
  near(audio.state.turn.ms, 3400, 1, 'everything recorded, quiet included');

  // Tap: think-pause. 20 s of muttering and quiet are NOT recorded.
  assert.equal(audio.pauseTurn(), true);
  assert.ok(got.mic.some(([open, r]) => !open && r === 'paused'), 'the mic reports paused');
  audio.mute(); // the app speaks "Ruk gaya. Sochiye." (mute keeps the sentence)
  await audio.listen({ mode: 'answer', end: 'key', keep: true, paused: true });
  audio.feed(cat(noise(10000, -55, 5), tone(600, -25), noise(9400, -55, 6)));
  near(audio.state.turn.ms, 3400, 1, 'nothing added while paused');
  assert.equal(segments.at(-1).seg, null, 'speech while paused is heard (for commands) but not recorded');
  assert.equal(segments.at(-1).paused, true);

  // Tap again: "Sun raha hoon", then part 2 appends to the same sentence.
  await audio.listen({ mode: 'answer', end: 'key', keep: true, paused: false });
  audio.feed(cat(noise(300, -55, 7), tone(800, -22, 500), noise(1000, -55, 8)));
  near(audio.state.turn.ms, 5500, 1, 'part 2 appended');
  assert.equal(got.utterances.length, 0);

  // Hold: ONE combined clip with both parts and without the paused 20 s.
  const clip = audio.sendTurn();
  assert.equal(got.utterances.length, 1);
  assert.equal(got.utterances[0], clip);
  assert.equal(clip.reason, 'send');
  assert.equal(clip.mode, 'answer');
  near(clip.ms, 5500, 1, 'part 1 (3.4 s) + part 2 (2.1 s)');
  assert.equal(clip.heard, true);
  assert.equal(clip.segments, 2);
  const w = parseWav(clip.wav);
  assert.equal(w.channels[0].length, clip.samples.length, 'the WAV is exactly what is transcribed');
  assert.ok(frameDb(clip.samples.subarray(N(400), N(420))) > -30, 'part 1 speech');
  assert.ok(frameDb(clip.samples.subarray(N(3400 + 300), N(3400 + 320))) > -30, 'part 2 right after part 1');
  assert.equal(audio.state.turn, null, 'sent: no open sentence');
  assert.equal(audio.sendTurn(), null);
  audio.close();
});

test('createAudio key mode: a spoken command segment is dropped from the sentence', async () => {
  const { audio } = fakeAudio();
  const segments = [];
  audio.on('segment', (c) => segments.push(c));
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(cat(noise(300, -55), tone(1000, -25), noise(1200, -55, 2)));
  const before = audio.state.turn.ms;
  audio.feed(cat(tone(700, -20, 900), noise(1000, -55, 4))); // "Kalam, likho"
  assert.equal(segments.length, 2);
  assert.ok(segments[1].ms < 1500, 'a short segment: checked as a command');
  assert.equal(audio.dropSegment(segments[1].seg), true);
  const clip = audio.sendTurn();
  assert.ok(clip.ms < before + KEY_SEGMENT_END_MS + 400, 'the command is not in the sentence');
  assert.equal(clip.segments, 1);
  // A new listen without keep starts a fresh sentence; an auto listen drops it.
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(noise(400, -55));
  assert.ok(audio.state.turn.ms >= 380 && audio.state.turn.ms <= 420);
  await audio.listen({ mode: 'reply' });
  assert.equal(audio.state.turn, null);
  audio.close();
});

test('virtual student (machine + audio): part 1, tap, 20 s silence, tap, part 2, hold 1 s -> one line', async () => {
  // A tiny app: carries out the machine's effects on a real createAudio (fake AudioContext).
  const { audio, got } = fakeAudio();
  const m = createMachine({ questions: ['Photosynthesis kya hai?'], minutes: 30, practice: false });
  let now = 1_700_000_000_000;
  const spoken = [];
  const run = (fx) => {
    for (const e of fx) {
      if (e.type === 'say' || e.type === 'say_text') { audio.mute(); spoken.push(e.key || e.keys.join('+')); }
      else if (e.type === 'listen') {
        if (e.end === 'key') audio.listen({ mode: e.mode, end: 'key', keep: e.keep, paused: e.paused });
        else audio.listen({ mode: e.mode });
      } else if (e.type === 'capture') {
        if (e.op === 'pause') audio.pauseTurn();
        else if (e.op === 'drop') audio.dropSegment(e.seg);
        else if (e.op === 'send') audio.sendTurn();
      }
    }
    if (m.state.name === STATES.SPEAKING) run(m.step({ type: 'tts_done', now }));
  };
  const step = (ev) => run(m.step({ now, ...ev }));
  audio.on('silence', (ms, info) => step({ type: 'silence', ms, heard: info.heard }));
  audio.on('utterance', (clip) => { got.sent = clip; });
  step({ type: 'tick', now });
  step({ type: 'start' });
  step({ type: 'tts_done' });
  step({ type: 'calibrated' });
  assert.equal(m.state.name, STATES.LISTENING);

  audio.feed(cat(noise(300, -55), tone(1500, -25), noise(1000, -55, 2))); // part 1
  step({ type: 'key_tap' }); // pause
  assert.equal(m.state.turn.paused, true);
  audio.feed(noise(20000, -55, 3)); // 20 s of thinking
  assert.deepEqual(spoken, ['calibrate', 'exam_start_direct+question', 'think_paused'], 'no prompt while she thinks');
  step({ type: 'key_tap' }); // resume
  audio.feed(cat(noise(300, -55, 4), tone(1200, -25, 450), noise(800, -55, 5))); // part 2
  assert.equal(classifyPress(0, 1000, m.state.holdMs), 'hold'); // Space held 1 s
  step({ type: 'key_hold' });
  assert.ok(got.sent, 'one clip sent');
  near(got.sent.ms, 2800 + 2300, 1, 'both parts, not the 20 s');
  assert.equal(got.utterances.length, 1, 'exactly one utterance for the whole answer');
  // The ear returns one text for the one clip; she confirms by voice.
  step({ type: 'utterance', text: 'Paudhe dhoop se khana banate hain', words: [], clipId: 'c1' });
  assert.equal(m.state.name, STATES.CONFIRMING);
  step({ type: 'utterance', text: 'sahi hai', words: [], clipId: 'c2' });
  assert.equal(m.state.lines.length, 1);
  assert.equal(m.state.lines[0].text, 'Paudhe dhoop se khana banate hain');
  assert.equal(m.state.lines[0].clip_id, 'c1');
  audio.close();
});

// ---------------------------------------------------------------- one-key v2 (docs/ONE_KEY_V2.md)

/** Drive a gesture like the app: presses as [downMs, upMs], due() whenever nextDue comes. */
function gestureRun(presses, { holdMs = 1000, until = 5000 } = {}) {
  const g = createKeyGesture({ holdMs });
  const out = [];
  const marks = []; // [t, 'down'|'up']
  for (const [d, u] of presses) marks.push([d, 'down'], [u, 'up']);
  marks.sort((a, b) => a[0] - b[0]);
  let i = 0;
  for (let t = 0; t <= until; t++) {
    if (g.nextDue != null && t >= g.nextDue) out.push(...g.due(t).map((a) => ({ ...a, at: t })));
    while (i < marks.length && marks[i][0] === t) {
      const [mt, kind] = marks[i++];
      out.push(...g[kind](mt).map((a) => ({ ...a, at: mt })));
    }
  }
  return out;
}

test('gesture: a single tap acts 400 ms after its release (the double-tap window)', () => {
  assert.equal(DOUBLE_MS, 400);
  assert.deepEqual(gestureRun([[100, 250]]), [{ type: 'tap', downAt: 100, at: 650 }]);
  const g = createKeyGesture();
  assert.deepEqual(g.down(0), []);
  assert.equal(g.pressing, true);
  assert.equal(g.nextDue, 1000, 'the hold threshold');
  assert.deepEqual(g.up(150), []);
  assert.equal(g.waiting, true);
  assert.equal(g.busy, true);
  assert.equal(g.nextDue, 550, 'the end of the window');
  assert.deepEqual(g.due(549), []);
  assert.deepEqual(g.due(550), [{ type: 'tap', downAt: 0 }]);
  assert.equal(g.busy, false);
  assert.equal(g.nextDue, null);
});

test('gesture: double tap = two short presses, the second starting within 400 ms of the first release', () => {
  assert.deepEqual(gestureRun([[0, 150], [400, 520]]), [{ type: 'double', downAt: 0, at: 520 }]);
  assert.deepEqual(gestureRun([[0, 150], [549, 700]]), [{ type: 'double', downAt: 0, at: 700 }], '399 ms after the release');
  assert.deepEqual(gestureRun([[0, 150], [551, 700]]), [{ type: 'tap', downAt: 0, at: 550 }, { type: 'tap', downAt: 551, at: 1100 }], 'too late: two taps');
  const e = createKeyGesture(); // a press exactly 400 ms after the release, before the timer ran
  e.down(0); e.up(150);
  assert.deepEqual(e.down(550), [], 'exactly 400 ms still counts');
  assert.deepEqual(e.up(650), [{ type: 'double', downAt: 0 }]);
  // A late timer: the window passed but due() never ran. The old tap comes out on the next press.
  const g = createKeyGesture();
  g.down(0); g.up(100);
  assert.deepEqual(g.down(900), [{ type: 'tap', downAt: 0 }]);
  assert.deepEqual(g.up(1000), []);
  assert.deepEqual(g.due(1400), [{ type: 'tap', downAt: 900 }]);
  // Three quick presses: a double, then a fresh press.
  assert.deepEqual(gestureRun([[0, 100], [300, 400], [600, 700]]),
    [{ type: 'double', downAt: 0, at: 400 }, { type: 'tap', downAt: 600, at: 1100 }]);
});

test('gesture: hold fires at the threshold while held; release after it does nothing more', () => {
  assert.deepEqual(gestureRun([[200, 2000]]), [{ type: 'hold', downAt: 200, at: 1200 }]);
  assert.deepEqual(gestureRun([[0, 999]]), [{ type: 'tap', downAt: 0, at: 1399 }], '1 ms short is a tap');
  assert.deepEqual(gestureRun([[0, 700]], { holdMs: 600 }), [{ type: 'hold', downAt: 0, at: 600 }], 'hold time 0.6 s');
  assert.deepEqual(gestureRun([[0, 1400]], { holdMs: 1500 }), [{ type: 'tap', downAt: 0, at: 1800 }], 'hold time 1.5 s');
  // The threshold timer was late: the release still classifies it as a hold.
  const g = createKeyGesture();
  g.down(0);
  assert.deepEqual(g.up(1300), [{ type: 'hold', downAt: 0 }]);
  // A quick press, then a hold within the window: just a hold, cut where the FIRST press went down.
  assert.deepEqual(gestureRun([[0, 120], [300, 1600]]), [{ type: 'hold', downAt: 0, at: 1300 }]);
});

test('gesture: repeat and double downs are ignored; bad times never act; reset drops a waiting tap', () => {
  const g = createKeyGesture();
  g.down(0);
  assert.deepEqual(g.down(50), [], 'key repeat / key and button together');
  assert.deepEqual(g.up(100), []);
  assert.deepEqual(g.up(120), [], 'a second release');
  g.reset();
  assert.equal(g.busy, false);
  assert.deepEqual(g.due(5000), [], 'the waiting tap is gone');
  assert.deepEqual(g.down(NaN), []);
  assert.equal(g.pressing, false);
  assert.deepEqual(createKeyGesture({ holdMs: 0 }).holdMs, 1000, 'bad hold time: the default');
});

test('turn buffer: cut keeps only what came before the mark; segments are trimmed; appends go on', () => {
  const tb = createTurnBuffer();
  const a = tone(500, -20, 300);
  for (let i = 0; i < a.length; i += FRAME_SAMPLES) tb.append(a.subarray(i, i + FRAME_SAMPLES));
  const s1 = tb.mark(0, N(300), 280, N(260));
  const s2 = tb.mark(N(400), N(500), 90, N(480));
  assert.equal(tb.lastSpeechEnd, N(480));
  assert.equal(tb.cut(N(450) + 7), N(50) - 7, 'cut inside a 20 ms frame');
  assert.equal(tb.position, N(450) + 7);
  assert.equal(tb.combine().length, N(450) + 7);
  assert.deepEqual(Array.from(tb.combine().subarray(0, 64)), Array.from(a.subarray(0, 64)));
  assert.equal(tb.segments, 2);
  assert.equal(tb.lastSpeechEnd, N(450) + 7, 'the crossing stretch now ends at the cut');
  assert.ok(tb.speechMs <= 280 + 50.5);
  assert.equal(tb.cut(N(400)), N(50) + 7, 'cut at a stretch start removes it');
  assert.equal(tb.segments, 1);
  assert.equal(tb.lastSpeechEnd, N(260));
  assert.equal(tb.cut(N(999)), 0, 'beyond the end: nothing');
  assert.equal(tb.cut(N(400)), 0, 'at the end: nothing');
  tb.append(new Float32Array(FRAME_SAMPLES).fill(0.5));
  assert.equal(tb.position, N(400) + FRAME_SAMPLES, 'appending goes on from the cut');
  assert.equal(tb.combine()[N(400)], 0.5);
  assert.equal(tb.drop(s2), false, 'a stretch the cut removed is gone');
  assert.equal(tb.drop(s1), true);
  assert.equal(tb.lastSpeechEnd, null);
  assert.equal(tb.cut(0), N(400) + FRAME_SAMPLES);
  assert.equal(tb.combine().length, 0);
  // A full buffer is not full after a cut.
  const f = createTurnBuffer({ maxMs: 100 });
  for (let i = 0; i < 6; i++) f.append(new Float32Array(FRAME_SAMPLES));
  assert.equal(f.full, true);
  f.cut(N(40));
  assert.equal(f.full, false);
  assert.equal(f.append(new Float32Array(FRAME_SAMPLES)), true);
});

test('createAudio cut at press: a hold sends the sentence up to where the key went down', async () => {
  const { audio, got } = fakeAudio();
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(cat(noise(300, -55), tone(1200, -25), noise(1000, -55, 2))); // her answer, then she is done
  const mark = audio.markTurn(); // Space goes down
  near(mark.pos / 16, 2500, 0.01, 'mark position (ms)');
  audio.feed(cat(noise(600, -55, 3), tone(200, -30, 900), noise(300, -55, 4))); // the hold (here un-gated: a key click too)
  const clip = audio.sendTurn({ at: mark });
  assert.equal(got.utterances.length, 1);
  near(clip.ms, 2500, 1, 'ends at the key press');
  near(clip.cutMs, 1100, 1, 'the hold audio is thrown away');
  assert.equal(clip.samples.length, mark.pos);
  assert.ok(frameDb(clip.samples.subarray(N(2400), N(2420))) < -45, 'no key click in it');
  assert.equal(clip.segments, 1, 'the click segment went with the cut');
  audio.close();
});

test('createAudio: pauseTurn({at}) cuts back to the press, then pauses; marks of an old sentence are ignored', async () => {
  const { audio } = fakeAudio();
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(cat(noise(300, -55), tone(1000, -25), noise(900, -55, 2)));
  const mark = audio.markTurn();
  audio.feed(noise(550, -55, 3)); // the tap and its 400 ms window
  assert.equal(audio.pauseTurn({ at: mark }), true);
  near(audio.state.turn.ms, mark.pos / 16, 1, 'cut back to the press');
  assert.equal(audio.state.turn.paused, true);
  audio.feed(noise(2000, -55, 5));
  near(audio.state.turn.ms, mark.pos / 16, 1, 'nothing recorded while paused');
  // Resume and send whole: part 2 follows directly after the cut.
  await audio.listen({ mode: 'answer', end: 'key', keep: true });
  audio.feed(cat(tone(500, -25, 500), noise(900, -55, 6)));
  const clip = audio.sendTurn();
  near(clip.ms, mark.pos / 16 + 1400, 1);
  assert.ok(frameDb(clip.samples.subarray(mark.pos + N(100), mark.pos + N(120))) > -30, 'part 2 right after the press point');
  assert.equal(clip.cutMs, 0);
  // A mark from the sentence before is never applied to a new one.
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(noise(1000, -55, 7));
  const fresh = audio.state.turn.ms;
  audio.pauseTurn({ at: mark });
  assert.equal(audio.state.turn.ms, fresh);
  assert.equal(audio.sendTurn({ at: mark }).cutMs, 0);
  audio.close();
});

test('createAudio: silence info has speechMs and quietMs; quiet runs through our speech, restarts after a pause', async () => {
  const { audio } = fakeAudio();
  const silences = [];
  audio.on('silence', (ms, info) => silences.push({ ms, ...info }));
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(noise(2000, -55));
  let s = silences.at(-1);
  assert.equal(s.heard, false);
  assert.equal(s.speechMs, 0);
  near(s.quietMs, 2000, 20, 'quiet from the turn start');
  audio.feed(cat(tone(1500, -25), noise(3000, -55, 2)));
  s = silences.at(-1);
  assert.equal(s.heard, true);
  near(s.speechMs, 1500, 40, 'speech');
  // The VAD's own count starts when the segment closes (800 ms after her last word); quietMs
  // counts from her last voiced frame.
  near(s.quietMs - s.ms, KEY_SEGMENT_END_MS, 20, 'quiet since her last voiced frame');
  near(audio.state.turn.quietMs, 3000, 20, 'now');
  // We talk (the app mutes, plays a reminder, listens on with keep): her quiet keeps counting.
  audio.mute();
  audio.feed(noise(2500, -55, 3)); // the reminder line
  await audio.listen({ mode: 'answer', end: 'key', keep: true });
  audio.feed(noise(1000, -55, 4));
  s = silences.at(-1);
  near(s.ms, 1000, 20, 'the VAD counts from the new listen');
  near(s.quietMs, 6500, 20, '3 s + 2.5 s reminder + 1 s');
  // A cough (a blip under 250 ms) is not speech: the quiet goes on.
  audio.feed(cat(tone(120, -25), noise(1000, -55, 5)));
  near(silences.at(-1).quietMs, 7620, 30, 'blip does not reset');
  // Think-pause: no quiet counted; going on restarts it.
  audio.pauseTurn();
  audio.feed(noise(5000, -55, 6));
  assert.equal(audio.state.turn.quietMs, 7620);
  await audio.listen({ mode: 'answer', end: 'key', keep: true, paused: false });
  audio.feed(noise(1500, -55, 7));
  near(silences.at(-1).quietMs, 1500, 20, 'starts again after the pause');
  // Not in key mode: no sentence, nothing to report.
  await audio.listen({ mode: 'reply' });
  audio.feed(noise(600, -55, 8));
  assert.deepEqual(Object.keys(silences.at(-1)).sort(), ['heard', 'ms']);
  audio.close();
});

test('createAudio: sendTurn({end:"speech"}) ends the sentence 0.5 s after her last voiced frame', async () => {
  const { audio } = fakeAudio();
  await audio.listen({ mode: 'answer', end: 'key' });
  audio.feed(cat(noise(400, -55), tone(1000, -25), noise(1000, -55, 2), tone(600, -25, 500), noise(16000, -55, 3)));
  const clip = audio.sendTurn({ end: 'speech', tailMs: 500 });
  near(clip.ms, 400 + 1000 + 1000 + 600 + 500, 1, 'last speech + 0.5 s');
  near(clip.cutMs, 16000 - 500, 1);
  assert.equal(clip.segments, 2);
  audio.close();
  // Nothing voiced: nothing is cut.
  const b = fakeAudio().audio;
  await b.listen({ mode: 'answer', end: 'key' });
  b.feed(noise(3000, -55));
  assert.equal(b.sendTurn({ end: 'speech' }).cutMs, 0);
  b.close();
});

test('virtual student (machine + audio): she forgets to send: reminder at 8 s, auto-send at 15 s, cut at speech + 0.5 s', async () => {
  const { audio, got } = fakeAudio();
  const m = createMachine({ questions: ['Photosynthesis kya hai?'], minutes: 30, practice: false });
  const spoken = [];
  const logs = [];
  const run = (fx) => {
    for (const e of fx) {
      if (e.type === 'say' || e.type === 'say_text') { audio.mute(); spoken.push(e.key || e.keys.join('+')); }
      else if (e.type === 'log') logs.push(e);
      else if (e.type === 'listen') {
        if (e.end === 'key') audio.listen({ mode: e.mode, end: 'key', keep: e.keep, paused: e.paused });
        else audio.listen({ mode: e.mode });
      } else if (e.type === 'capture') {
        if (e.op === 'pause') audio.pauseTurn();
        else if (e.op === 'send') audio.sendTurn(e.end === 'speech' ? { end: 'speech', tailMs: 500 } : {});
      }
    }
    if (m.state.name === STATES.SPEAKING) run(m.step({ type: 'tts_done' }));
  };
  const step = (ev) => run(m.step(ev));
  audio.on('silence', (ms, info) => step({ type: 'silence', ms, ...info }));
  step({ type: 'tick', now: 1 });
  step({ type: 'start' });
  step({ type: 'tts_done' });
  step({ type: 'calibrated' });
  assert.equal(m.state.name, STATES.LISTENING);

  // Silence events come every 500 ms of the VAD's count, which starts 800 ms after her last word,
  // so the guard sees her quiet at 1.3 s, 1.8 s, ... (8.3 s, 15.3 s).
  audio.feed(cat(noise(300, -55), tone(2000, -25), noise(7000, -55, 2))); // she answers, then waits 7 s
  assert.deepEqual(spoken.slice(2), [], 'nothing before 8 s');
  audio.feed(noise(1500, -55, 3)); // 8.5 s
  assert.deepEqual(spoken.slice(2), ['send_reminder']);
  audio.feed(noise(6000, -55, 4)); // 14.5 s: the reminder was our speech, her quiet ran on
  assert.equal(got.utterances.length, 0, 'not yet');
  audio.feed(noise(1000, -55, 5)); // 15.5 s
  assert.deepEqual(spoken.slice(2), ['send_reminder', 'auto_sending']);
  assert.equal(got.utterances.length, 1, 'sent for her');
  const clip = got.utterances[0];
  near(clip.ms, 300 + 2000 + 500, 1, 'her answer + 0.5 s; the long quiet is not sent');
  near(logs.find((e) => e.event === 'turn_auto_sent').data.silence_ms, 15000, 500, 'logged');
  assert.equal(m.state.turn.sending, true);
  step({ type: 'utterance', text: 'Paudhe dhoop se khana banate hain', words: [], clipId: 'c1' });
  assert.equal(m.state.name, STATES.CONFIRMING);
  step({ type: 'utterance', text: 'sahi hai', words: [], clipId: 'c2' });
  assert.equal(m.state.lines.length, 1);
  audio.close();
});

test('virtual student (machine + audio): think-paused for 60 s is never auto-sent', async () => {
  const { audio, got } = fakeAudio();
  const m = createMachine({ questions: ['Q'], minutes: 30, practice: false });
  const run = (fx) => {
    for (const e of fx) {
      if (e.type === 'say' || e.type === 'say_text') audio.mute();
      else if (e.type === 'listen' && e.end === 'key') audio.listen({ mode: e.mode, end: 'key', keep: e.keep, paused: e.paused });
      else if (e.type === 'capture' && e.op === 'pause') audio.pauseTurn();
      else if (e.type === 'capture' && e.op === 'send') audio.sendTurn();
    }
    if (m.state.name === STATES.SPEAKING) run(m.step({ type: 'tts_done' }));
  };
  const step = (ev) => run(m.step(ev));
  audio.on('silence', (ms, info) => step({ type: 'silence', ms, ...info }));
  step({ type: 'tick', now: 1 }); step({ type: 'start' }); step({ type: 'tts_done' }); step({ type: 'calibrated' });
  audio.feed(cat(noise(300, -55), tone(2000, -25), noise(1000, -55, 2)));
  step({ type: 'key_tap' });
  audio.feed(noise(60000, -55, 3));
  assert.equal(got.utterances.length, 0);
  assert.equal(m.state.turn.paused, true);
  audio.close();
});

// ---------------------------------------------------------------- engines: pure helpers

test('splitRuns sends Devanagari to Hindi and Latin to English', () => {
  assert.deepEqual(splitRuns('मैंने लिखा: Photosynthesis में पौधे 2 बार। सही है?'), [
    { lang: 'hi', text: 'मैंने लिखा:' },
    { lang: 'en', text: 'Photosynthesis' },
    { lang: 'hi', text: 'में पौधे 2 बार। सही है?' },
  ]);
  assert.deepEqual(splitRuns('15 minute left'), [{ lang: 'en', text: '15 minute left' }]);
  assert.deepEqual(splitRuns('42'), [{ lang: 'hi', text: '42' }]);
  assert.deepEqual(splitRuns(''), []);
});

test('splitRuns: the danda is punctuation, never a Hindi chunk of its own (11 Dec "पूर्णविराम")', () => {
  assert.deepEqual(splitRuns('मैंने लिखा: Apni Kalam will write it far more perfectionally। सही है?'), [
    { lang: 'hi', text: 'मैंने लिखा:' },
    { lang: 'en', text: 'Apni Kalam will write it far more perfectionally.' },
    { lang: 'hi', text: 'सही है?' },
  ]);
  assert.deepEqual(splitRuns('I wrote: It works. । Is it right?'), [{ lang: 'en', text: 'I wrote: It works. Is it right?' }]);
  assert.deepEqual(splitRuns('सही है। अगला सवाल।'), [{ lang: 'hi', text: 'सही है। अगला सवाल।' }]);
  assert.deepEqual(splitRuns('। सही है?'), [{ lang: 'hi', text: 'सही है?' }]);
});

test('splitSentences keeps parts short for browser voices', () => {
  assert.deepEqual(splitSentences('एक। दो? Three.'), ['एक।', 'दो?', 'Three.']);
  const long = Array.from({ length: 60 }, (_, i) => 'word' + i).join(' ');
  const parts = splitSentences(long, 100);
  assert.ok(parts.length > 1 && parts.every((p) => p.length <= 101));
  assert.equal(parts.join(' '), long);
});

test('unsureMask marks only the words an alternative disagrees with', () => {
  const top = 'paudhe dhoop se khana banate hain'.split(' ');
  assert.deepEqual(unsureMask(top, [['paudhe', 'dhup', 'se', 'khana', 'banate', 'hain']]), [false, true, false, false, false, false]);
  // An inserted word in the alternative does not mark the rest.
  assert.deepEqual(unsureMask(top, [['ye', 'paudhe', 'dhoop', 'se', 'khana', 'banate', 'hain']]), [false, false, false, false, false, false]);
  assert.deepEqual(unsureMask(['Sahi', 'hai.'], [['sahi', 'hai']]), [false, false], 'case and punctuation ignored');
});

test('browserResult maps Web Speech confidence to word p', () => {
  const r = browserResult([
    { at: 1, alts: [{ t: 'paudhe dhoop se', c: 0.92 }, { t: 'paudhe dhup se', c: 0 }] },
    { at: 2, alts: [{ t: ' khana banate', c: 0 }] },
  ], { durationSec: 2, lang: 'hi' });
  assert.equal(r.text, 'paudhe dhoop se khana banate');
  assert.deepEqual(r.words.map((w) => w.p), [0.92, 0.5, 0.92, 0.9, 0.9]);
  assert.equal(r.words[0].start, 0);
  assert.equal(r.words[4].end, 2);
  assert.equal(r.dropped, false);
  const low = browserResult([{ alts: [{ t: 'kuch bhi', c: 0.4 }] }]);
  assert.ok(low.words.every((w) => w.p < 0.6), 'low confidence marks the whole sentence');
  const none = browserResult([]);
  assert.equal(none.text, '');
  assert.equal(none.dropped, true);
  assert.equal(none.drop_reason, 'no_speech');
});

test('pickVoice prefers on-device, then Indian voices', () => {
  const list = [
    { name: 'Google US English', lang: 'en-US', localService: false },
    { name: 'Microsoft David', lang: 'en-US', localService: true },
    { name: 'Google हिन्दी', lang: 'hi-IN', localService: false },
    { name: 'Microsoft Heera', lang: 'en-IN', localService: true },
  ];
  assert.equal(pickVoice('en', list).name, 'Microsoft Heera');
  assert.equal(pickVoice('hi', list).name, 'Google हिन्दी');
  assert.equal(pickVoice('hi', list.slice(0, 2)), null);
});

test('backoff, normalizeResult and status pills', () => {
  assert.deepEqual([1, 2, 3, 4, 5].map((a) => backoffDelay(a)), [1000, 2000, 4000, 5000, 5000]);
  const n = normalizeResult({ text: ' Sahi hai', words: [{ w: 'Sahi', p: 0.9, start: 0, end: 0.4 }] });
  assert.equal(n.text, ' Sahi hai', 'text never edited');
  assert.equal(n.dropped, false);
  assert.equal(n.no_speech_prob, 0);
  assert.deepEqual(normalizeResult(null).words, []);
  // Regression (2026-11-28): the command double-check reaches the app (it was dropped here).
  assert.equal(normalizeResult({ text: 'अगला सवाल', alt_text: 'कलम, अगला सवाल।' }).alt_text, 'कलम, अगला सवाल।');
  assert.equal('alt_text' in normalizeResult({ text: 'x' }), false);

  const base = { checked: true, server: true, stt: { kind: 'server', ready: true }, tts: { kind: 'server', engine: 'piper', hindi: 'ready', english: 'fallback' } };
  assert.deepEqual(statusPills(base, 'hi').map((p) => p.text), ['Offline ear: ready', 'Voice: Hindi ready', 'Internet: not needed']);
  assert.equal(statusPills(base, 'en')[1].text, 'Voice: English fallback');
  assert.equal(statusPills({ ...base, stt: { kind: 'server', ready: false } })[0].text, 'Offline ear: loading');
  const web = { checked: true, server: false, stt: { kind: 'browser', ready: true }, tts: { hindi: 'none', english: 'none' } };
  assert.deepEqual(statusPills(web).map((p) => p.state), ['wait', 'bad', 'wait']);
});

// ---------------------------------------------------------------- engines: server calls (fetch mocked)

const realFetch = globalThis.fetch;
function mockFetch(handler) {
  const calls = [];
  globalThis.fetch = async (url, init = {}) => {
    calls.push({ url: String(url), init });
    return handler(String(url), init, calls.length);
  };
  return calls;
}
const json = (status, body) => new Response(JSON.stringify(body), { status, headers: { 'Content-Type': 'application/json' } });
const HEALTH = {
  ok: true, version: '0.1.0',
  asr: { ready: true, model: 'small', loading: false, error: null },
  tts: { ready: true, engine: 'piper', voices: { hi: 'hi_IN-pratham', en: 'en_US-lessac' } },
};

test('server STT waits through 503 asr_loading and tells the caller', async () => {
  const calls = mockFetch((url, init, n) => (n <= 2 ? json(503, { error: 'asr_loading' }) : json(200, {
    text: 'सही है', words: [{ w: 'सही', p: 0.95, start: 0, end: 0.3 }, { w: 'है', p: 0.9, start: 0.3, end: 0.5 }],
    lang: 'hi', duration: 0.8, ms: 120, dropped: false, drop_reason: null, no_speech_prob: 0.01, avg_logprob: -0.2,
  })));
  const waits = [];
  const wav = encodeWav(new Float32Array(N(800)));
  const r = await serverTranscribe(wav, { lang: 'hi', mode: 'reply', prompt: 'प्रकाश संश्लेषण', onWait: (w) => waits.push(w), backoffMs: 1 });
  assert.equal(r.text, 'सही है');
  assert.equal(r.words.length, 2);
  assert.equal(r.engine, 'server');
  assert.deepEqual(waits.map((w) => [w.reason, w.attempt]), [['asr_loading', 1], ['asr_loading', 2]]);
  const u = new URL(calls[0].url, 'http://x');
  assert.equal(u.pathname, '/api/stt');
  assert.equal(u.searchParams.get('lang'), 'hi');
  assert.equal(u.searchParams.get('mode'), 'reply');
  assert.equal(u.searchParams.get('prompt'), 'प्रकाश संश्लेषण');
  assert.equal(calls[0].init.headers['Content-Type'], 'audio/wav');
  assert.equal(calls[0].init.body.size, wav.byteLength);

  mockFetch(() => json(503, { error: 'asr_loading' }));
  await assert.rejects(serverTranscribe(wav, { maxWaitMs: 30, backoffMs: 5 }), (e) => e.code === 'asr_loading');

  mockFetch(() => { throw new TypeError('connection refused'); });
  await assert.rejects(serverTranscribe(wav, { backoffMs: 1 }), (e) => e.code === 'network');

  mockFetch(() => json(500, { error: 'boom' }));
  await assert.rejects(serverTranscribe(wav, { backoffMs: 1 }), (e) => e.code === 'http_500');
  globalThis.fetch = realFetch;
});

test('engines pick the server when /api/health answers, else the browser (none in node)', async () => {
  configureEngines({ apiBase: '', pollMs: 10 });
  mockFetch((url) => (url.endsWith('/api/health') ? new Response('Not found', { status: 404 }) : json(500, {})));
  await checkHealth({ force: true });
  assert.equal(engineInfo.server, false);
  assert.equal(engineInfo.stt.kind, 'none', 'node has no SpeechRecognition');
  assert.equal(statusPills()[0].text, 'Ear: not available');

  const calls = mockFetch((url) => (url.endsWith('/api/health') ? json(200, HEALTH) : json(200, { text: 'haan', words: [] })));
  await checkHealth({ force: true });
  assert.equal(engineInfo.server, true);
  assert.equal(engineInfo.stt.kind, 'server');
  assert.equal(engineInfo.tts.hindi, 'ready');
  assert.deepEqual(statusPills(engineInfo, 'hi').map((p) => p.text), ['Offline ear: ready', 'Voice: Hindi ready', 'Internet: not needed']);

  const stt = createSTT();
  assert.equal(await stt.ready, 'server');
  const clip = { wav: encodeWav(new Float32Array(N(500))), ms: 500, startedAt: Date.now() };
  const r = await stt.transcribe(clip, { lang: 'en', mode: 'command' });
  assert.equal(r.text, 'haan');
  const sttCall = calls.find((c) => c.url.includes('/api/stt'));
  assert.ok(sttCall.url.includes('lang=en') && sttCall.url.includes('mode=command'));
  globalThis.fetch = realFetch;
  stopHealthPolling();
});

test('server TTS plays through the audio queue, caches, and falls back on 503', async () => {
  let ttsMode = 'ok';
  const wav = encodeWav(new Float32Array(N(100)));
  const calls = mockFetch((url, init) => {
    if (url.endsWith('/api/health')) return json(200, HEALTH);
    if (url.endsWith('/api/tts')) {
      return ttsMode === 'ok' ? new Response(wav.slice(0), { status: 200, headers: { 'Content-Type': 'audio/wav' } })
        : json(503, { error: 'tts_unavailable' });
    }
    return json(404, {});
  });
  await checkHealth({ force: true });
  const played = [];
  const audio = { // the part of createAudio() that createTTS uses
    enqueue: (fn) => fn({ stopped: false }, { playBuffer: async (ab) => { played.push(ab.byteLength); return 'ended'; } }),
    stopPlayback: () => 0,
  };
  const tts = createTTS().attach(audio);
  assert.equal(await tts.ready, 'server');
  assert.equal(await tts.speak('सवाल 1, तीन में से।', { lang: 'auto' }), 'ended');
  assert.equal(await tts.speak('सवाल 1, तीन में से।', { lang: 'auto' }), 'ended');
  assert.deepEqual(played, [wav.byteLength, wav.byteLength]);
  const ttsCalls = calls.filter((c) => c.url.endsWith('/api/tts'));
  assert.equal(ttsCalls.length, 1, 'second time from the cache');
  assert.deepEqual(JSON.parse(ttsCalls[0].init.body), { text: 'सवाल 1, तीन में से।', lang: 'auto' });

  ttsMode = 'down';
  assert.equal(await tts.speak('Sahi hai?'), 'failed', 'no browser voice in node either: text + beeps only');
  assert.equal(tts.kind, 'none');
  assert.equal(statusPills(engineInfo, 'hi')[1].text, 'Voice: no Hindi voice');
  // Health saying TTS is ready again re-enables the server voice.
  ttsMode = 'ok';
  await checkHealth({ force: true });
  assert.equal(tts.kind, 'server');
  globalThis.fetch = realFetch;
  stopHealthPolling();
});

// Regression (GPU e2e d_, 2026-11-28): the room got 10 dB louder while the app listened for her
// reply; the floor was frozen during the "utterance" the noise had started, so it ran 30 s and
// swallowed her "सही है" twice.
test('VAD: the room gets louder while she is silent: the noise is dropped, her reply is heard', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -55));
  vad.arm({ mode: 'reply', maxMs: 8000 });
  const ev = run(vad, cat(noise(500, -55, 2), noise(5000, -30, 3), tone(800, -15), noise(2000, -30, 4)));
  const louder = ofType(ev, 'louder');
  assert.equal(louder.length, 1);
  assert.equal(louder[0].discarded, true, 'nothing she said: the noise utterance is dropped');
  near(louder[0].floorDb, -30, 2, 'floor moved up to the louder room');
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1, 'exactly one utterance: her reply');
  assert.equal(ends[0].reason, 'silence');
  near(ends[0].speechMs, 800, 60, 'her reply, not the room');
});

test('VAD: the room gets louder while she speaks: her utterance is kept and still ends', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -55));
  vad.arm({ mode: 'answer' });
  const ev = run(vad, cat(noise(400, -55, 2), tone(1000, -15), noise(6000, -30, 3)));
  const louder = ofType(ev, 'louder');
  assert.equal(louder.length, 1);
  assert.equal(louder[0].discarded, false, 'she spoke above the new room: kept');
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  assert.equal(ends[0].reason, 'silence', 'ends on quiet, not at the 30 s cap');
  assert.ok(ends[0].totalMs < 6500, `ended within seconds, got ${ends[0].totalMs} ms`);
});

test('VAD: a long answer in a steady room is never cut by the louder-room check', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -55));
  vad.arm({ mode: 'answer' });
  const words = [];
  for (let i = 0; i < 30; i++) words.push(tone(220, -25, 250 + (i % 5) * 20), noise(110, -55, 10 + i));  // ~10 s of speech
  const ev = run(vad, cat(...words, noise(2000, -55, 99)));
  assert.equal(ofType(ev, 'louder').length, 0);
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  assert.equal(ends[0].reason, 'silence');
  near(ends[0].speechMs, 30 * 330 - 110, 80, 'the whole answer in one utterance');
});

test('VAD: an utterance that hits its cap re-measures the room at once', () => {
  const vad = createVad();
  vad.calibrate(500);
  run(vad, noise(600, -55));
  vad.arm({ mode: 'reply', maxMs: 2000 });
  // She speaks on and on in a room that got louder (gaps at -40 dB): runs to the 2 s cap.
  const ev = run(vad, cat(noise(100, -55, 2), ...Array.from({ length: 16 }, (_, i) => (i % 2 ? noise(200, -40, i) : tone(200, -22)))));
  const ends = ofType(ev, 'end');
  assert.equal(ends.length, 1);
  assert.equal(ends[0].reason, 'max');
  assert.ok(vad.floorDb > -45, `floor re-measured after the cap, got ${vad.floorDb}`);
});

// ---------------------------------------------------------------------------
// Microphone / speaker choice (a headset is best): exact device, fallback, switch, unplug
// ---------------------------------------------------------------------------
test('createAudio: opens the chosen mic, falls back to the default, switches, recovers from unplug', async () => {
  class Track { constructor(id) { this.id = id; this.label = id === '' ? 'Default - Microphone Array' : `Headset ${id}`; this.stopped = false; this.ls = []; }
    getSettings() { return { deviceId: this.id || 'default', groupId: 'g-' + this.id }; }
    addEventListener(t, fn) { if (t === 'ended') this.ls.push(fn); } stop() { this.stopped = true; } end() { this.ls.forEach((f) => f()); } }
  const asked = [];
  const tracks = [];
  const present = new Set(['', 'usb-2']);            // 'headset-1' is not plugged in
  const md = { getUserMedia: async (c) => {
    const id = c.audio.deviceId?.exact ?? '';
    asked.push(id);
    if (!present.has(id)) { const e = new Error('no such device'); e.name = 'OverconstrainedError'; throw e; }
    const t = new Track(id); tracks.push(t);
    return { getAudioTracks: () => [t], getTracks: () => [t] };
  } };
  const oldNav = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', { value: { mediaDevices: md }, configurable: true, writable: true });
  class MicCtx extends FakeCtx {
    constructor() { super(); this.audioWorklet = { addModule: async () => { throw new Error('no worklet in node'); } }; this.sinks = []; }
    createMediaStreamSource() { return new FakeNode(); }
    createScriptProcessor() { return new FakeNode(); }
    async setSinkId(id) { this.sinks.push(id); }
  }
  let ctxMade = null;
  const events = [];
  const errors = [];
  try {
    const audio = createAudio({ createContext: () => (ctxMade = new MicCtx()), inputDeviceId: 'headset-1', outputDeviceId: 'spk-9', onError: (e) => errors.push(e.code) });
    audio.on('device', (d) => events.push(d));
    const info = await audio.init();
    assert.deepEqual(asked, ['headset-1', ''], 'the missing headset, then the system default');
    assert.ok(events.some((d) => d.kind === 'input' && d.fallback), 'the fallback is reported');
    assert.equal(info.label, 'Default - Microphone Array');
    assert.deepEqual(ctxMade.sinks, ['spk-9'], "Kalam's voice goes to the chosen speaker");

    // switching while open: the old stream stops, the new device is asked for exactly
    const info2 = await audio.setInput('usb-2');
    assert.equal(asked.at(-1), 'usb-2');
    assert.ok(tracks[0].stopped, 'the old mic is released');
    assert.equal(info2.label, 'Headset usb-2');
    assert.equal(audio.state.micLabel, 'Headset usb-2');

    // unplugged mid-exam: mic_lost, and the next init opens a mic again (the default if it is gone)
    present.delete('usb-2');
    tracks.at(-1).end();
    assert.ok(errors.includes('mic_lost'));
    assert.equal(audio.state.micReady, false);
    const info3 = await audio.init();
    assert.equal(info3.label, 'Default - Microphone Array');
    await audio.setOutput('');
    assert.equal(ctxMade.sinks.at(-1), '', 'back to the default speaker');
    audio.close();
  } finally {
    if (oldNav) Object.defineProperty(globalThis, 'navigator', oldNav); else delete globalThis.navigator;
  }
});

// 13 Dec: a Bluetooth headset whose call link fails (soundcore Q20i on Windows) never starts its mic.
test('createAudio: a mic that does not start falls back to the laptop mic and is not asked again', async () => {
  class Track { constructor(id, label) { this.id = id; this.label = label; this.stopped = false; }
    getSettings() { return { deviceId: this.id, groupId: 'g-' + this.id }; }
    addEventListener() {} stop() { this.stopped = true; } }
  const labels = { 'bt-1': 'Headset (soundcore Q20i) (Bluetooth)', 'asus-1': 'AI Noise-cancelling Input (ASUS Utility)', 'arr-1': 'Microphone Array (Realtek(R) Audio)', '': 'Default - Headset (soundcore Q20i)' };
  const broken = new Set(['bt-1', '']);              // the default is the broken headset too
  const asked = [];
  const md = {
    enumerateDevices: async () => [
      { kind: 'audioinput', deviceId: 'default', label: 'Default - Headset (soundcore Q20i)' },
      { kind: 'audioinput', deviceId: 'asus-1', label: labels['asus-1'] },
      { kind: 'audioinput', deviceId: 'bt-1', label: labels['bt-1'] },
      { kind: 'audioinput', deviceId: 'arr-1', label: labels['arr-1'] },
      { kind: 'audiooutput', deviceId: 'hp-1', label: 'Headphones (soundcore Q20i) (Bluetooth)' }],
    getUserMedia: async (c) => {
      const id = c.audio.deviceId?.exact ?? '';
      asked.push(id);
      if (broken.has(id)) { const e = new Error('Could not start audio source'); e.name = 'NotReadableError'; throw e; }
      const t = new Track(id, labels[id]);
      return { getAudioTracks: () => [t], getTracks: () => [t] };
    } };
  const oldNav = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', { value: { mediaDevices: md }, configurable: true, writable: true });
  class MicCtx extends FakeCtx {
    constructor() { super(); this.audioWorklet = { addModule: async () => { throw new Error('no worklet in node'); } }; }
    createMediaStreamSource() { return new FakeNode(); }
    createScriptProcessor() { return new FakeNode(); }
    async setSinkId() {}
  }
  const events = [];
  try {
    const audio = createAudio({ createContext: () => new MicCtx(), inputDeviceId: 'bt-1' });
    audio.on('device', (d) => events.push(d));
    const info = await audio.init();
    assert.deepEqual(asked, ['bt-1', 'arr-1'], 'the headset, then the laptop mic (never the ASUS virtual one, not the broken default)');
    assert.equal(info.label, 'Microphone Array (Realtek(R) Audio)');
    const fb = events.find((d) => d.kind === 'input' && d.fallback);
    assert.ok(fb, 'the fallback is reported');
    assert.equal(fb.reason, 'failed');
    assert.deepEqual(audio.state.failedInputs, ['bt-1']);

    // the same choice again (the app re-applies devices): no new attempt, the laptop mic stays
    asked.length = 0;
    await audio.setInput('bt-1');
    assert.deepEqual(asked, [], 'not asked again while the laptop mic is open');

    // she picks it again by hand (force): it is tried once more, then the laptop mic again
    await audio.setInput('bt-1', true);
    assert.deepEqual(asked, ['bt-1', 'arr-1']);

    // it works now (switched off and on): retryInputs + force opens the headset
    broken.delete('bt-1');
    audio.retryInputs();
    asked.length = 0;
    const back = await audio.setInput('bt-1', true);
    assert.deepEqual(asked, ['bt-1']);
    assert.equal(back.label, 'Headset (soundcore Q20i) (Bluetooth)');
    audio.close();
  } finally {
    if (oldNav) Object.defineProperty(globalThis, 'navigator', oldNav); else delete globalThis.navigator;
  }
});

test('createAudio: a mic that hangs is given up after micOpenMs (permission granted), and a late stream is stopped', async () => {
  class Track { constructor(id) { this.id = id; this.label = id === 'arr-1' ? 'Microphone Array (Realtek(R) Audio)' : 'Headset (Buds)'; this.stopped = false; }
    getSettings() { return { deviceId: this.id }; } addEventListener() {} stop() { this.stopped = true; } }
  let release = null;
  const late = new Track('bt-1');
  const md = {
    enumerateDevices: async () => [{ kind: 'audioinput', deviceId: 'bt-1', label: 'Headset (Buds)' }, { kind: 'audioinput', deviceId: 'arr-1', label: 'Microphone Array (Realtek(R) Audio)' }],
    getUserMedia: (c) => {
      const id = c.audio.deviceId?.exact ?? '';
      if (id === 'bt-1') return new Promise((res) => { release = () => res({ getAudioTracks: () => [late], getTracks: () => [late] }); });
      const t = new Track(id);
      return Promise.resolve({ getAudioTracks: () => [t], getTracks: () => [t] });
    } };
  const oldNav = Object.getOwnPropertyDescriptor(globalThis, 'navigator');
  Object.defineProperty(globalThis, 'navigator', { value: { mediaDevices: md, permissions: { query: async () => ({ state: 'granted' }) } }, configurable: true, writable: true });
  class MicCtx extends FakeCtx {
    constructor() { super(); this.audioWorklet = { addModule: async () => { throw new Error('no worklet in node'); } }; }
    createMediaStreamSource() { return new FakeNode(); }
    createScriptProcessor() { return new FakeNode(); }
  }
  try {
    const audio = createAudio({ createContext: () => new MicCtx(), inputDeviceId: 'bt-1', micOpenMs: 60 });
    const t0 = Date.now();
    const info = await audio.init();
    assert.ok(Date.now() - t0 < 2000, 'it did not wait for the hung mic');
    assert.equal(info.label, 'Microphone Array (Realtek(R) Audio)');
    release();                                       // the headset answers after all: stopped, not used
    await new Promise((r) => setTimeout(r, 0));
    assert.ok(late.stopped, 'the late stream is stopped');
    assert.equal(audio.state.micDeviceId, 'arr-1');
    audio.close();
  } finally {
    if (oldNav) Object.defineProperty(globalThis, 'navigator', oldNav); else delete globalThis.navigator;
  }
});

// 13 Dec venue: people talking near the laptop kept her turn open for 30 s. nearTalker: her voice
// is much louder at the mic than voices farther away; those no longer keep or start her turn.
function chatter(ms, db = -38, seed = 11) {   // other people talking: bursts with short gaps
  const parts = [];
  for (let t = 0, i = 0; t < ms; t += 320, i++) parts.push(noise(240, db, seed + i), noise(80, -58, seed + 100 + i));
  return cat(...parts);
}

test('nearTalker: her turn ends ~1.5 s after she stops although people keep talking more quietly', () => {
  const input = cat(noise(600, -60, 3), tone(1500, -20), chatter(6000));
  const off = createVad({});
  off.setFloor(-60); off.arm({ mode: 'answer' });
  assert.equal(ofType(run(off, input), 'end').length, 0, 'without it the chatter keeps her turn open');

  const on = createVad({ nearTalker: true });
  on.setFloor(-60); on.arm({ mode: 'answer' });
  const ends = ofType(run(on, input), 'end');
  assert.equal(ends.length, 1);
  assert.equal(ends[0].reason, 'silence');
  near(ends[0].speechMs, 1500, 300, 'only her speech');
  assert.ok(ends[0].totalMs < 1500 + 1500 + 700, `ended soon after her, total ${ends[0].totalMs}`);
  near(on.voiceDb, -20, 2, 'her level is learned');
});

test('nearTalker: once learned, quieter voices do not start a turn; hers do, softer too; it eases back after a long wait', () => {
  const vad = createVad({ nearTalker: true, nearRelaxMs: 2000 });
  vad.setFloor(-60); vad.arm({ mode: 'answer' });
  run(vad, cat(tone(1200, -20), noise(2000, -60, 5)));          // her name: learns ~-20 dB
  near(vad.voiceDb, -20, 2, 'learned');

  vad.arm({ mode: 'answer' });
  let ev = run(vad, chatter(1800));                              // the room talks, < nearRelaxMs
  assert.equal(ofType(ev, 'start').length, 0, 'the room does not start her turn');
  ev = run(vad, cat(tone(800, -27), noise(1800, -60, 9)));        // her reply, 7 dB softer than before
  assert.equal(ofType(ev, 'start').length, 1, 'her softer reply starts');
  assert.equal(ofType(ev, 'end').length, 1);

  vad.arm({ mode: 'answer' });                                   // a long wait: the line eases back
  ev = run(vad, chatter(7000));
  assert.ok(ofType(ev, 'start').length >= 1, 'after ~2 x nearRelaxMs of waiting, quieter sound starts a turn again');
  vad.resetVoice();
  assert.equal(vad.voiceDb, null, 'another mic: learned again');
});

test('nearTalker: a quiet voice in a quiet room works exactly as before', () => {
  const input = cat(noise(600, -62, 4), tone(1000, -44), noise(2000, -62, 6));
  const a = createVad({}), b = createVad({ nearTalker: true });
  for (const v of [a, b]) { v.setFloor(-62); v.arm({ mode: 'answer' }); }
  const ea = ofType(run(a, input), 'end'), eb = ofType(run(b, input), 'end');
  assert.equal(ea.length, 1); assert.equal(eb.length, 1);
  near(eb[0].speechMs, ea[0].speechMs, 40, 'same speech');
  near(eb[0].totalMs, ea[0].totalMs, 40, 'same end');
});

test('nearTalker: a turn the room held open to maxMs teaches nothing', () => {
  const vad = createVad({ nearTalker: true });
  vad.setFloor(-60); vad.arm({ mode: 'answer', maxMs: 3000 });
  const ends = ofType(run(vad, chatter(4000, -30)), 'end');
  assert.equal(ends[0]?.reason, 'max');
  assert.equal(vad.voiceDb, null);
});
