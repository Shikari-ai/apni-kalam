// audio.js: microphone capture, voice activity detection (VAD), echo gate, playback, earcons.
//
// Pipeline: getUserMedia -> AudioWorklet (pcm-worklet.js: mono, 16 kHz) -> 20 ms frames
// -> createVad() (pure, no browser APIs, unit-tested in tests/audio.test.mjs) -> onUtterance(clip).
//
// Echo gate: every sound we make (TTS, beeps, replayed clips) goes through one playback queue.
// While anything is queued or playing, and for 300 ms after (plus the output latency), mic frames
// are not fed to the VAD as speech, and the pre-roll is thrown away, so the app never hears itself.

import { Resampler } from './pcm-worklet.js';

export const SAMPLE_RATE = 16000;
export const FRAME_SAMPLES = 320; // 20 ms at 16 kHz

export const VAD_DEFAULTS = Object.freeze({
  sampleRate: SAMPLE_RATE,
  frameMs: 20,
  startMarginDb: 10, // speech starts this far above the noise floor ...
  keepMarginDb: 6, // ... and counts as still going while above this (hysteresis)
  minStartDb: -60, // never start below this absolute level (dBFS), even in a silent room
  prerollMs: 300, // audio kept from just before the start
  endMs: 1500, // this much quiet ends the utterance
  maxMs: 30000, // hard cap on one utterance
  minSpeechMs: 250, // shorter bursts (taps, clicks) are ignored as blips
  tailMs: 300, // quiet kept after the last voiced frame
  floorWindowMs: 10000, // the floor is a low percentile of the last 10 s ...
  floorPercentile: 10, // ... namely the quietest 10 %
  floorUpdateMs: 500,
  adaptive: true, // keep tracking the floor after calibration
  defaultFloorDb: -60, // used until calibration / enough history
  minFloorDb: -90,
  maxFloorDb: -15,
  noisyDb: -35, // floor above this for noisyMs = noisy room
  noisyMs: 5000,
  silenceEveryMs: 500, // how often a 'silence' event is emitted while waiting
});

// ---------------------------------------------------------------- small pure helpers

/** RMS level of a frame in dBFS (-140 for digital silence). */
export function frameDb(samples) {
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  const rms = Math.sqrt(sum / Math.max(1, samples.length));
  return rms > 1e-7 ? 20 * Math.log10(rms) : -140;
}

/** p-th percentile (0..100) of a list of numbers (nearest rank). */
export function percentile(values, p) {
  if (!values.length) return NaN;
  const s = Float64Array.from(values).sort();
  const i = Math.round((p / 100) * (s.length - 1));
  return s[Math.min(s.length - 1, Math.max(0, i))];
}

/** dBFS -> 0..1 for a level meter (-70 dB = empty, -10 dB = full). */
export function levelToUnit(db) {
  return Math.min(1, Math.max(0, (db + 70) / 60));
}

/** Float32 samples (-1..1) -> 16-bit PCM mono WAV file, as an ArrayBuffer. */
export function encodeWav(samples, sampleRate = SAMPLE_RATE) {
  const n = samples.length;
  const buf = new ArrayBuffer(44 + n * 2);
  const v = new DataView(buf);
  const str = (off, s) => { for (let i = 0; i < s.length; i++) v.setUint8(off + i, s.charCodeAt(i)); };
  str(0, 'RIFF');
  v.setUint32(4, 36 + n * 2, true);
  str(8, 'WAVE');
  str(12, 'fmt ');
  v.setUint32(16, 16, true); // fmt chunk size
  v.setUint16(20, 1, true); // PCM
  v.setUint16(22, 1, true); // mono
  v.setUint32(24, sampleRate, true);
  v.setUint32(28, sampleRate * 2, true); // byte rate
  v.setUint16(32, 2, true); // block align
  v.setUint16(34, 16, true); // bits per sample
  str(36, 'data');
  v.setUint32(40, n * 2, true);
  for (let i = 0, off = 44; i < n; i++, off += 2) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    v.setInt16(off, s < 0 ? Math.round(s * 32768) : Math.round(s * 32767), true);
  }
  return buf;
}

/**
 * Parse a PCM WAV (8/16/24/32-bit int or 32-bit float, any channel count).
 * Used as a fallback when decodeAudioData fails, and by the tests.
 * @returns {{sampleRate: number, channels: Float32Array[]}}
 */
export function parseWav(arrayBuffer) {
  const v = new DataView(arrayBuffer);
  const tag = (off) => String.fromCharCode(v.getUint8(off), v.getUint8(off + 1), v.getUint8(off + 2), v.getUint8(off + 3));
  if (arrayBuffer.byteLength < 12 || tag(0) !== 'RIFF' || tag(8) !== 'WAVE') throw new Error('not a WAV file');
  let fmt = null;
  let off = 12;
  while (off + 8 <= arrayBuffer.byteLength) {
    const id = tag(off);
    const size = v.getUint32(off + 4, true);
    const body = off + 8;
    if (id === 'fmt ') {
      let format = v.getUint16(body, true);
      if (format === 0xfffe && size >= 26) format = v.getUint16(body + 24, true); // WAVE_FORMAT_EXTENSIBLE
      fmt = { format, channels: v.getUint16(body + 2, true), sampleRate: v.getUint32(body + 4, true), bits: v.getUint16(body + 14, true) };
    } else if (id === 'data') {
      if (!fmt) throw new Error('WAV data before fmt');
      const bytes = fmt.bits / 8;
      const end = Math.min(arrayBuffer.byteLength, body + size); // size may be 0xFFFFFFFF from streams
      const frames = Math.floor((end - body) / (bytes * fmt.channels));
      const channels = Array.from({ length: fmt.channels }, () => new Float32Array(frames));
      for (let i = 0; i < frames; i++) {
        for (let c = 0; c < fmt.channels; c++) {
          const p = body + (i * fmt.channels + c) * bytes;
          let s;
          if (fmt.format === 3 && fmt.bits === 32) s = v.getFloat32(p, true);
          else if (fmt.bits === 16) s = v.getInt16(p, true) / 32768;
          else if (fmt.bits === 8) s = (v.getUint8(p) - 128) / 128;
          else if (fmt.bits === 24) s = ((v.getUint8(p) | (v.getUint8(p + 1) << 8) | (v.getInt8(p + 2) << 16))) / 8388608;
          else if (fmt.bits === 32) s = v.getInt32(p, true) / 2147483648;
          else throw new Error('unsupported WAV bit depth ' + fmt.bits);
          channels[c][i] = s;
        }
      }
      return { sampleRate: fmt.sampleRate, channels };
    }
    off = body + size + (size & 1); // chunks are word-aligned
  }
  throw new Error('WAV has no data chunk');
}

// ---------------------------------------------------------------- earcons (pure data)

/** Each beep is a list of tones: start time and length in seconds, frequency sweep f0 -> f1. */
export const BEEPS = Object.freeze({
  listen: [{ at: 0, dur: 0.18, f0: 600, f1: 900, type: 'sine', gain: 0.3 }], // rising: "speak now"
  saved: [{ at: 0, dur: 0.15, f0: 880, type: 'sine', gain: 0.3 }], // line saved
  error: [ // two low buzzes: not understood
    { at: 0, dur: 0.12, f0: 220, type: 'square', gain: 0.1 },
    { at: 0.2, dur: 0.12, f0: 220, type: 'square', gain: 0.1 },
  ],
  tick: [{ at: 0, dur: 0.03, f0: 1000, type: 'sine', gain: 0.06 }], // soft "working" tick
});

/** The tones of a beep kind, with f1 filled in (empty list for an unknown kind). */
export function beepPlan(kind) {
  return (BEEPS[kind] || []).map((b) => ({ f1: b.f0, ...b }));
}

/** Total length of a beep plan in seconds. */
export function beepDuration(plan) {
  return plan.reduce((m, b) => Math.max(m, b.at + b.dur), 0);
}

// ---------------------------------------------------------------- the VAD (pure)

/**
 * Energy VAD with a calibrated, slowly adapting noise floor. Feed it 20 ms frames of 16 kHz
 * audio with push(frame, gated); it returns events:
 *   {type:'start', db}                      speech began (pre-roll already captured)
 *   {type:'end', samples, reason, ms, speechMs, totalMs, prerollMs, floorDb, peakDb, mode}
 *        reason: 'silence' | 'max' | 'forced' | 'gated'
 *   {type:'blip', ms}                       a burst shorter than minSpeechMs, ignored
 *   {type:'silence', ms}                    every 500 ms of quiet while armed and idle
 *   {type:'calibrated', floorDb, noisy}
 *   {type:'noisy', noisy}                   the floor crossed the noisy-room level
 * It only detects speech while armed (arm()); one 'end' disarms it (one utterance per listen).
 * Time is counted in samples, so it is deterministic and testable.
 */
export function createVad(options = {}) {
  const o = { ...VAD_DEFAULTS, ...options };
  const sr = o.sampleRate;
  const histMax = Math.max(1, Math.round(o.floorWindowMs / o.frameMs));
  const recomputeEvery = Math.max(1, Math.round(o.floorUpdateMs / o.frameMs));
  const msOf = (n) => (n / sr) * 1000;
  const clampFloor = (db) => Math.min(o.maxFloorDb, Math.max(o.minFloorDb, db));

  let floorDb = o.defaultFloorDb;
  let hist = []; // levels of recent un-gated frames
  let sinceFloor = 0;
  let calib = null; // {needMs, ms, levels}
  let armed = null; // listen settings, or null
  let utt = null; // utterance in progress
  let preroll = [];
  let prerollSamples = 0;
  let silenceMs = 0;
  let nextSilenceAt = o.silenceEveryMs;
  let noisy = false;
  let noisyRunMs = 0;
  let lastDb = -140;

  function thresholds() {
    const start = Math.max(floorDb + o.startMarginDb, o.minStartDb);
    const keep = Math.max(floorDb + o.keepMarginDb, o.minStartDb - (o.startMarginDb - o.keepMarginDb));
    return { start, keep };
  }

  function resetSilence(ms = 0) {
    silenceMs = ms;
    nextSilenceAt = (Math.floor(ms / o.silenceEveryMs) + 1) * o.silenceEveryMs;
  }

  function pushPreroll(frame) {
    preroll.push(frame);
    prerollSamples += frame.length;
    const max = (o.prerollMs / 1000) * sr;
    while (preroll.length > 1 && prerollSamples - preroll[0].length >= max) {
      prerollSamples -= preroll.shift().length;
    }
  }

  function begin(forced) {
    utt = {
      frames: preroll,
      samples: prerollSamples,
      startAt: prerollSamples, // sample offset where speech starts (after the pre-roll)
      voicedEnd: prerollSamples, // sample offset after the last voiced frame
      quietMs: 0,
      peakDb: -140,
      forced,
    };
    preroll = [];
    prerollSamples = 0;
    resetSilence(0);
  }

  function add(frame, db, keep) {
    utt.frames.push(frame);
    utt.samples += frame.length;
    if (db > utt.peakDb) utt.peakDb = db;
    if (db >= keep || utt.forced) {
      utt.voicedEnd = utt.samples;
      utt.quietMs = 0;
    } else {
      utt.quietMs += msOf(frame.length);
    }
  }

  function finish(reason, events) {
    const u = utt;
    utt = null;
    const speechMs = msOf(u.voicedEnd - u.startAt);
    if (reason !== 'forced' && !u.forced && speechMs < armed.minSpeechMs) {
      events.push({ type: 'blip', ms: Math.round(speechMs), reason });
      resetSilence(reason === 'gated' ? 0 : u.quietMs); // still armed: keep waiting
      return;
    }
    // Keep the pre-roll, the speech and a short tail; drop the rest of the closing silence.
    const keepSamples = Math.min(u.samples, u.voicedEnd + Math.round((o.tailMs / 1000) * sr));
    const samples = new Float32Array(keepSamples);
    let off = 0;
    for (const f of u.frames) {
      if (off >= keepSamples) break;
      const n = Math.min(f.length, keepSamples - off);
      samples.set(n === f.length ? f : f.subarray(0, n), off);
      off += n;
    }
    const mode = armed.mode;
    armed = null; // one utterance per listen()
    events.push({
      type: 'end', reason, samples, mode,
      ms: msOf(keepSamples), speechMs, totalMs: msOf(u.samples), prerollMs: msOf(u.startAt),
      floorDb, peakDb: u.peakDb,
    });
  }

  function trackNoisy(fms, events) {
    if (floorDb > o.noisyDb) {
      noisyRunMs += fms;
      if (!noisy && noisyRunMs >= o.noisyMs) {
        noisy = true;
        events.push({ type: 'noisy', noisy: true, floorDb });
      }
    } else if (floorDb < o.noisyDb - 3) { // 3 dB hysteresis
      noisyRunMs = 0;
      if (noisy) {
        noisy = false;
        events.push({ type: 'noisy', noisy: false, floorDb });
      }
    }
  }

  /** Process one frame. gated = our own playback may be in the mic: never speech. */
  function push(frame, gated = false) {
    const events = [];
    const db = frameDb(frame);
    lastDb = db;
    const fms = msOf(frame.length);

    if (gated) {
      // She spoke right up to our playback: keep what we have. A push-to-talk utterance survives
      // (Space also stops playback, and its 300 ms tail must not end her turn); the frame is dropped.
      if (utt && !utt.forced) finish('gated', events);
      preroll = [];
      prerollSamples = 0;
      resetSilence(0); // our own sound is not her silence
      return events;
    }

    // 1. Noise floor: a low percentile of recent un-gated frames. Frozen during an utterance.
    hist.push(db);
    if (hist.length > histMax) hist.shift();
    if (calib) {
      calib.levels.push(db);
      calib.ms += fms;
      if (calib.ms >= calib.needMs) {
        floorDb = clampFloor(percentile(calib.levels, o.floorPercentile));
        hist = calib.levels.slice(-histMax);
        sinceFloor = 0;
        calib = null;
        events.push({ type: 'calibrated', floorDb, noisy: floorDb > o.noisyDb });
      }
    } else if (o.adaptive && !utt && ++sinceFloor >= recomputeEvery) {
      sinceFloor = 0;
      floorDb = clampFloor(percentile(hist, o.floorPercentile));
    }
    trackNoisy(fms, events);

    // 2. Detection.
    const { start, keep } = thresholds();
    if (utt) {
      add(frame, db, keep);
      if (!utt.forced && utt.quietMs >= armed.endMs) finish('silence', events);
      else if (msOf(utt.samples) >= armed.maxMs) finish('max', events);
    } else if (armed && db >= start) {
      begin(false);
      add(frame, db, keep);
      events.push({ type: 'start', db });
    } else {
      pushPreroll(frame);
      if (armed) {
        silenceMs += fms;
        if (silenceMs >= nextSilenceAt) {
          events.push({ type: 'silence', ms: Math.round(silenceMs) });
          nextSilenceAt += o.silenceEveryMs;
        }
      }
    }
    return events;
  }

  /** Start waiting for one utterance. opts: {mode, endMs, maxMs, minSpeechMs}. */
  function arm(opts = {}) {
    armed = {
      mode: opts.mode || 'answer',
      endMs: opts.endMs ?? o.endMs,
      maxMs: opts.maxMs ?? o.maxMs,
      minSpeechMs: opts.minSpeechMs ?? o.minSpeechMs,
    };
    utt = null;
    resetSilence(0);
  }

  /** Stop listening; an utterance in progress is discarded. */
  function disarm() {
    armed = null;
    utt = null;
  }

  /** Measure the floor over the next `ms` of un-gated audio ('calibrated' event when done). */
  function calibrate(ms = 3000) {
    calib = { needMs: ms, ms: 0, levels: [] };
  }

  /** Push-to-talk: start an utterance now, whatever the level. Ends only by endNow() or max. */
  function startNow(opts) {
    if (!armed) arm(opts);
    if (utt) return [];
    begin(true);
    return [{ type: 'start', db: lastDb, forced: true }];
  }

  /** End the utterance in progress now (push-to-talk released). */
  function endNow() {
    const events = [];
    if (utt) finish('forced', events);
    return events;
  }

  return {
    push, arm, disarm, calibrate, startNow, endNow, thresholds,
    setFloor(db) { floorDb = clampFloor(db); },
    get floorDb() { return floorDb; },
    get armed() { return !!armed; },
    get mode() { return armed ? armed.mode : null; },
    get speaking() { return !!utt; },
    get calibrating() { return !!calib; },
    get noisy() { return noisy; },
    get lastDb() { return lastDb; },
    get silenceMs() { return silenceMs; },
  };
}

// ---------------------------------------------------------------- the browser part

const WORKLET_URL = new URL('./pcm-worklet.js', import.meta.url);

function codeError(code, message) {
  const e = new Error(message || code);
  e.code = code;
  return e;
}

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/**
 * createAudio({onUtterance, onLevel, onSilence, onSpeechStart, onError, onNoisy, vad, tailMs})
 *
 * Callbacks (all optional; the same events are also available through audio.on(type, fn)):
 *   onUtterance(clip)  clip = {wav: ArrayBuffer (16 kHz mono PCM16 WAV), samples: Float32Array,
 *                      sampleRate, ms, speechMs, reason, mode, floorDb, peakDb, startedAt, endedAt}
 *   onLevel(level, info)  level 0..1 for a meter; info = {db, floorDb, startDb, speaking, gated, armed, noisy}
 *   onSilence(ms)      ms of quiet since listening (re)opened, every 500 ms, while waiting for speech
 *   onSpeechStart()    the VAD heard speech start
 *   onError(err)       err.code: mic_denied | mic_missing | mic_unsupported | insecure | mic_lost |
 *                      mic_error | audio_locked | no_webaudio | playback
 *   onNoisy(noisy)     the room got noisy (floor above -35 dBFS for 5 s) or quiet again
 * Extra events through audio.on(): 'mic' (open: boolean, reason, listenOpts) and 'blip', 'calibrated'.
 * 'mic' says whether the mic is effectively open (listening and not gated); reason when it closes:
 * 'utterance' (VAD ended one), 'gated' (our playback), 'muted' (mute()). listenOpts = the last
 * listen() options, e.g. {mode, lang}: the browser recognizer takes its language from there.
 */
export function createAudio(options = {}) {
  const opts = { tailMs: 300, levelEveryMs: 40, tickEveryMs: 700, volume: 1, ...options };
  const vad = createVad(options.vad || {});

  // ---- events
  const handlers = new Map();
  function on(type, fn) {
    if (!handlers.has(type)) handlers.set(type, new Set());
    handlers.get(type).add(fn);
    return () => handlers.get(type).delete(fn);
  }
  function emit(type, ...args) {
    for (const fn of handlers.get(type) || []) {
      try { fn(...args); } catch (e) { console.error('audio ' + type + ' handler failed', e); }
    }
  }
  if (options.onUtterance) on('utterance', options.onUtterance);
  if (options.onLevel) on('level', options.onLevel);
  if (options.onSilence) on('silence', options.onSilence);
  if (options.onSpeechStart) on('speechstart', options.onSpeechStart);
  if (options.onError) on('error', options.onError);
  if (options.onNoisy) on('noisy', options.onNoisy);

  // ---- state
  let ctx = null; // playback (and usually capture) AudioContext
  let master = null;
  let mic = null; // {stream, source, node, sink, cap, kind, ownStream}
  let micPromise = null;
  let lockedReported = false;
  const queue = []; // playback tasks waiting
  let current = null; // playback task running
  let holds = 0; // external gate holds (hold())
  let gateUntil = 0; // performance.now() until which the mic stays gated
  let micOpen = false;
  let listenOpts = {}; // options of the last listen() / startNow()
  let lastLevelAt = 0;
  let levelPeak = -140;
  let ticker = null;
  let reopenTimer = null;
  const calibWaiters = [];
  let frame = new Float32Array(FRAME_SAMPLES);
  let fill = 0;

  const now = () => performance.now();

  // ---- echo gate
  function latencyMs() {
    if (!ctx) return 0;
    const l = ((ctx.outputLatency || 0) + (ctx.baseLatency || 0)) * 1000;
    return Math.min(300, Math.max(0, l));
  }
  function isGated() {
    return !!current || queue.length > 0 || holds > 0 || now() < gateUntil;
  }
  function closeGateTail() {
    gateUntil = Math.max(gateUntil, now() + opts.tailMs + latencyMs());
    // Frames notice the gate opening by themselves; this timer covers "no mic running".
    clearTimeout(reopenTimer);
    reopenTimer = setTimeout(() => updateMic('open'), Math.max(0, gateUntil - now()) + 20);
  }
  /** Emit 'mic' when "listening and not gated" changes. */
  function updateMic(reason) {
    const open = vad.armed && !isGated();
    if (open === micOpen) return;
    micOpen = open;
    emit('mic', open, open ? 'open' : reason, listenOpts);
  }

  // ---- capture
  function onSamples(chunk) {
    let i = 0;
    while (i < chunk.length) {
      const n = Math.min(FRAME_SAMPLES - fill, chunk.length - i);
      frame.set(chunk.subarray(i, i + n), fill);
      fill += n;
      i += n;
      if (fill === FRAME_SAMPLES) {
        handleFrame(frame);
        frame = new Float32Array(FRAME_SAMPLES);
        fill = 0;
      }
    }
  }

  function handleFrame(f) {
    const gated = isGated();
    dispatch(vad.push(f, gated));
    levelPeak = Math.max(levelPeak, vad.lastDb);
    const t = now();
    if (t - lastLevelAt >= opts.levelEveryMs) {
      lastLevelAt = t;
      const db = levelPeak;
      levelPeak = -140;
      emit('level', levelToUnit(db), {
        db, floorDb: vad.floorDb, startDb: vad.thresholds().start,
        speaking: vad.speaking, gated, armed: vad.armed, noisy: vad.noisy,
      });
    }
    updateMic(gated ? 'gated' : 'utterance');
  }

  function dispatch(events) {
    for (const e of events) {
      if (e.type === 'start') emit('speechstart', e);
      else if (e.type === 'end') {
        updateMic('utterance'); // close first, so a browser recognizer can finalise
        emit('utterance', makeClip(e));
      } else if (e.type === 'blip') emit('blip', e);
      else if (e.type === 'silence') emit('silence', e.ms);
      else if (e.type === 'noisy') emit('noisy', e.noisy, e);
      else if (e.type === 'calibrated') {
        const r = { floorDb: e.floorDb, noisy: e.noisy, timedOut: false };
        calibWaiters.splice(0).forEach((fn) => fn(r));
        emit('calibrated', r);
      }
    }
  }

  function makeClip(e) {
    const startedAt = Date.now() - Math.round(e.totalMs);
    return {
      wav: encodeWav(e.samples, SAMPLE_RATE),
      samples: e.samples,
      sampleRate: SAMPLE_RATE,
      ms: Math.round(e.ms),
      speechMs: Math.round(e.speechMs),
      reason: e.reason,
      mode: e.mode,
      floorDb: Math.round(e.floorDb * 10) / 10,
      peakDb: Math.round(e.peakDb * 10) / 10,
      startedAt,
      endedAt: startedAt + Math.round(e.ms),
    };
  }

  // ---- AudioContext
  async function ensureContext() {
    if (!ctx) {
      const AC = options.createContext ? null : (globalThis.AudioContext || globalThis.webkitAudioContext);
      if (!options.createContext && !AC) throw codeError('no_webaudio', 'Web Audio is not available in this browser');
      ctx = options.createContext ? options.createContext() : new AC({ latencyHint: 'interactive' });
      master = ctx.createGain();
      master.gain.value = opts.volume;
      master.connect(ctx.destination);
    }
    if (ctx.state === 'suspended') {
      try { await Promise.race([ctx.resume(), sleep(1500)]); } catch { /* reported below */ }
      if (ctx.state !== 'running' && !lockedReported) {
        lockedReported = true;
        emit('error', codeError('audio_locked', 'Audio is blocked until someone clicks or presses a key'));
        // Resume on the next click / key press.
        const doc = globalThis.document;
        if (doc) {
          const resume = () => { ctx.resume().catch(() => {}); lockedReported = false; };
          doc.addEventListener('pointerdown', resume, { once: true });
          doc.addEventListener('keydown', resume, { once: true });
        }
      }
    }
    return ctx;
  }

  /** Call from a click handler (e.g. Start): lets audio play without further clicks. */
  async function unlock() {
    const c = await ensureContext();
    try { // a one-sample silent buffer counts as "played after a gesture" everywhere
      const b = c.createBuffer(1, 1, c.sampleRate);
      const s = c.createBufferSource();
      s.buffer = b;
      s.connect(master);
      s.start();
    } catch { /* not needed on most browsers */ }
    return c.state;
  }

  /** Open the microphone (asks permission). init({stream}) uses a given MediaStream instead. */
  function init(initOpts = {}) {
    if (micPromise) return micPromise;
    micPromise = startMic(initOpts).catch((e) => {
      micPromise = null;
      emit('error', e);
      throw e;
    });
    return micPromise;
  }

  async function startMic({ stream } = {}) {
    const c = await ensureContext();
    let s = stream;
    if (!s) {
      const md = globalThis.navigator && globalThis.navigator.mediaDevices;
      if (!md || !md.getUserMedia) {
        throw codeError(globalThis.isSecureContext === false ? 'insecure' : 'mic_unsupported',
          'No microphone access here (needs https or localhost)');
      }
      try {
        s = await md.getUserMedia({
          audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 },
        });
      } catch (e) {
        const code = e.name === 'NotAllowedError' || e.name === 'SecurityError' ? 'mic_denied'
          : e.name === 'NotFoundError' || e.name === 'OverconstrainedError' ? 'mic_missing' : 'mic_error';
        throw codeError(code, e.message || String(e));
      }
    }

    // Capture context: the playback one, unless the browser (Firefox) refuses a mic at another rate.
    let cap = c;
    let source;
    try {
      source = c.createMediaStreamSource(s);
    } catch {
      const track = s.getAudioTracks()[0];
      const rate = track && track.getSettings ? track.getSettings().sampleRate : undefined;
      cap = new c.constructor(rate ? { sampleRate: rate } : {});
      source = cap.createMediaStreamSource(s);
    }

    let node;
    let kind;
    try {
      await cap.audioWorklet.addModule(WORKLET_URL);
      node = new AudioWorkletNode(cap, 'pcm-16k', {
        numberOfInputs: 1, numberOfOutputs: 1, outputChannelCount: [1],
        processorOptions: { targetRate: SAMPLE_RATE, chunk: FRAME_SAMPLES },
      });
      node.port.onmessage = (e) => onSamples(e.data);
      kind = 'worklet';
    } catch {
      // Old browser without AudioWorklet: same resampler on the main thread.
      const rs = new Resampler(cap.sampleRate, SAMPLE_RATE);
      node = cap.createScriptProcessor(2048, 1, 1);
      node.onaudioprocess = (ev) => onSamples(rs.push(ev.inputBuffer.getChannelData(0)));
      kind = 'scriptprocessor';
    }
    // The node must reach the destination to be pulled; a zero gain keeps it silent.
    const sink = cap.createGain();
    sink.gain.value = 0;
    source.connect(node);
    node.connect(sink);
    sink.connect(cap.destination);
    if (cap !== c && cap.state === 'suspended') await cap.resume().catch(() => {});

    const track = s.getAudioTracks()[0];
    if (track) track.addEventListener('ended', () => emit('error', codeError('mic_lost', 'The microphone stopped')));
    mic = { stream: s, source, node, sink, cap, kind, ownStream: !stream };
    return { kind, inputRate: cap.sampleRate, label: (track && track.label) || '' };
  }

  // ---- listening
  /** Measure the room for `ms` of un-gated audio. Resolves {floorDb, noisy, timedOut}. */
  async function calibrate(ms = 3000) {
    await init();
    return new Promise((resolve) => {
      let done = false;
      let timer = null;
      const finish = (r) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve(r);
      };
      calibWaiters.push(finish);
      vad.calibrate(ms);
      // Never hang the exam: give up (keeping the old floor) if the gate never opens.
      timer = setTimeout(() => finish({ floorDb: vad.floorDb, noisy: vad.noisy, timedOut: true }), ms + 8000);
    });
  }

  /**
   * Wait for ONE utterance (then listening stops until the next listen()).
   * opts: {mode: 'answer'|'reply'|'command', lang?: 'hi'|'en' (for the browser ear), endMs (1500),
   *        maxMs (30000), minSpeechMs (250)}.
   * Safe to call while something is playing: the mic opens 300 ms after playback ends.
   * Resolves true when the mic is running, false if it could not be opened (see onError).
   */
  function listen(o = {}) {
    listenOpts = o;
    vad.arm(o);
    updateMic('open');
    return init().then(() => true, () => false);
  }

  /** Stop listening now (the echo gate for "we are about to talk"); drops a half utterance. */
  function mute() {
    vad.disarm();
    updateMic('muted');
  }

  /** Push-to-talk: start capturing now, whatever the level (ends with endNow()). */
  function startNow(o) {
    if (o) listenOpts = o;
    dispatch(vad.startNow(o));
    updateMic('open');
  }

  /** End the utterance in progress now (push-to-talk released). */
  function endNow() {
    dispatch(vad.endNow());
    updateMic('utterance');
  }

  /** Feed 16 kHz samples directly (tests, demo WAVs). Runs the same gate + VAD path as the mic. */
  function feed(samples16k) {
    onSamples(samples16k);
  }

  // ---- playback queue
  /**
   * Run fn(item, tools) exclusively in the playback queue; the mic is gated while it runs.
   * fn may set item.stop = () => {...} so stopPlayback() can cut it short.
   * tools.playBuffer(arrayBuffer, {rate}) plays a WAV/encoded buffer and resolves at its end.
   * Resolves with fn's result ('ended' | 'stopped' | ...), or 'failed' if it threw.
   */
  function enqueue(fn) {
    return new Promise((resolve) => {
      queue.push({ fn, resolve, stopped: false, stop: null });
      updateMic('gated');
      pump();
    });
  }

  async function pump() {
    if (current || !queue.length) return;
    const item = queue.shift();
    current = item;
    let result = 'ended';
    try {
      result = await item.fn(item, { playBuffer: (ab, o) => playBuffer(ab, item, o) });
    } catch (e) {
      result = 'failed';
      emit('error', codeError('playback', (e && e.message) || String(e)));
    }
    current = null;
    closeGateTail();
    item.resolve(item.stopped ? 'stopped' : result);
    pump();
  }

  async function decode(c, arrayBuffer) {
    try {
      // decodeAudioData detaches its input, so decode a copy (the caller may cache the original).
      return await c.decodeAudioData(arrayBuffer.slice(0));
    } catch (e) {
      const w = parseWav(arrayBuffer); // throws if it is not a WAV either
      const b = c.createBuffer(w.channels.length, w.channels[0].length || 1, w.sampleRate);
      w.channels.forEach((ch, i) => b.getChannelData(i).set(ch));
      return b;
    }
  }

  async function playBuffer(arrayBuffer, item, { rate = 1 } = {}) {
    const c = await ensureContext();
    if (item.stopped) return 'stopped';
    const buffer = await decode(c, arrayBuffer);
    if (item.stopped) return 'stopped';
    return new Promise((resolve) => {
      const src = c.createBufferSource();
      src.buffer = buffer;
      if (rate !== 1) src.playbackRate.value = rate;
      src.connect(master);
      let done = false;
      let timer = null;
      const finish = (r) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        try { src.disconnect(); } catch { /* already */ }
        resolve(r);
      };
      src.onended = () => finish(item.stopped ? 'stopped' : 'ended'); // fires at the real end
      // Safety net: a suspended context never fires 'ended'; the exam must not hang.
      timer = setTimeout(() => finish('ended'), (buffer.duration / rate) * 1000 + 1500);
      item.stop = () => { try { src.stop(); } catch { /* not started */ } finish('stopped'); };
      src.start();
    });
  }

  /** Play a WAV (ArrayBuffer, or a Promise of one). Resolves 'ended' | 'stopped' | 'failed' at its end. */
  function playWav(arrayBufferOrPromise, playOpts = {}) {
    stopTicking();
    return enqueue(async (item, tools) => {
      const ab = await arrayBufferOrPromise;
      if (item.stopped) return 'stopped';
      return tools.playBuffer(ab, playOpts);
    });
  }

  /** Earcon: 'listen' | 'saved' | 'error' | 'tick'. Resolves at its end. */
  function beep(kind) {
    if (kind !== 'tick') stopTicking();
    return enqueue((item) => playBeep(kind, item));
  }

  async function playBeep(kind, item) {
    const plan = beepPlan(kind);
    if (!plan.length) return 'ended';
    const c = await ensureContext();
    const t0 = c.currentTime + 0.02;
    const oscs = [];
    for (const b of plan) {
      const osc = c.createOscillator();
      const g = c.createGain();
      const t = t0 + b.at;
      osc.type = b.type;
      osc.frequency.setValueAtTime(b.f0, t);
      if (b.f1 !== b.f0) osc.frequency.exponentialRampToValueAtTime(b.f1, t + b.dur);
      // Short attack and release ramps: no clicks.
      const attack = Math.min(0.005, b.dur / 6);
      const release = Math.min(0.02, b.dur / 3);
      g.gain.setValueAtTime(0, t);
      g.gain.linearRampToValueAtTime(b.gain, t + attack);
      g.gain.setValueAtTime(b.gain, t + b.dur - release);
      g.gain.linearRampToValueAtTime(0, t + b.dur);
      osc.connect(g);
      g.connect(master);
      osc.start(t);
      osc.stop(t + b.dur + 0.005);
      oscs.push(osc);
    }
    const total = beepDuration(plan);
    return new Promise((resolve) => {
      let done = false;
      let timer = null;
      const finish = (r) => {
        if (done) return;
        done = true;
        clearTimeout(timer);
        resolve(r);
      };
      oscs[oscs.length - 1].onended = () => finish(item.stopped ? 'stopped' : 'ended');
      timer = setTimeout(() => finish('ended'), total * 1000 + 600);
      item.stop = () => {
        oscs.forEach((o) => { try { o.stop(); } catch { /* done */ } });
        finish('stopped');
      };
    });
  }

  /** Soft tick every ~700 ms while transcribing. Stops on stopTicking(), playWav() or another beep. */
  function startTicking(everyMs = opts.tickEveryMs) {
    stopTicking();
    const tick = () => { if (!current && !queue.length) beep('tick'); };
    tick();
    ticker = setInterval(tick, everyMs);
  }
  function stopTicking() {
    if (ticker) clearInterval(ticker);
    ticker = null;
  }

  /** Stop what is playing and drop everything queued (Space = interrupt). Returns how many were cut. */
  function stopPlayback() {
    stopTicking();
    const dropped = queue.splice(0);
    dropped.forEach((it) => { it.stopped = true; it.resolve('stopped'); });
    let n = dropped.length;
    if (current) {
      current.stopped = true;
      if (current.stop) current.stop();
      n++;
    }
    return n;
  }

  /** Gate the mic for a sound we play outside the queue. Returns release(); the 300 ms tail follows. */
  function hold() {
    holds++;
    updateMic('gated');
    let released = false;
    return () => {
      if (released) return;
      released = true;
      holds--;
      closeGateTail();
    };
  }

  function setVolume(v) {
    opts.volume = v;
    if (master) master.gain.value = v;
  }

  /** Release the microphone and audio contexts. */
  function close() {
    stopTicking();
    stopPlayback();
    vad.disarm();
    clearTimeout(reopenTimer);
    if (mic) {
      try { mic.node.port && mic.node.port.postMessage({ type: 'stop' }); } catch { /* gone */ }
      try { mic.source.disconnect(); mic.node.disconnect(); mic.sink.disconnect(); } catch { /* gone */ }
      if (mic.ownStream) mic.stream.getTracks().forEach((t) => t.stop());
      if (mic.cap !== ctx) mic.cap.close().catch(() => {});
      mic = null;
    }
    micPromise = null;
    if (ctx && ctx.close) ctx.close().catch(() => {});
    ctx = null;
    master = null;
  }

  return {
    init, unlock, calibrate, listen, mute, startNow, endNow, feed,
    playWav, beep, startTicking, stopTicking, stopPlayback, hold, enqueue, setVolume, close,
    on, encodeWav,
    vad,
    get state() {
      return {
        micReady: !!mic, micKind: mic ? mic.kind : null, context: ctx ? ctx.state : 'none',
        armed: vad.armed, mode: vad.mode, speaking: vad.speaking, gated: isGated(), playing: !!current,
        queued: queue.length, floorDb: vad.floorDb, noisy: vad.noisy, micOpen,
      };
    },
    isPlaying: () => !!current || queue.length > 0,
  };
}
