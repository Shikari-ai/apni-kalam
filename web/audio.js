// audio.js: microphone capture, voice activity detection (VAD), echo gate, playback, earcons.
//
// Pipeline: getUserMedia -> AudioWorklet (pcm-worklet.js: mono, 16 kHz) -> 20 ms frames
// -> createVad() (pure, no browser APIs, unit-tested in tests/audio.test.mjs) -> onUtterance(clip).
//
// Echo gate: every sound we make (TTS, beeps, replayed clips) goes through one playback queue.
// While anything is queued or playing, and for 300 ms after (plus the output latency), mic frames
// are not fed to the VAD as speech, and the pre-roll is thrown away, so the app never hears itself.
//
// Key mode ("manual end", docs/ONE_KEY_SPEC.md): listen({end:'key'}) records ONE sentence across
// speech and silence until sendTurn(). The VAD still runs, but its ends are only 'segment' events
// (short ones get checked for "Kalam, ruko / likho"); pauseTurn() stops feeding the sentence and
// keeps it, listen({end:'key', keep:true}) appends on, sendTurn() emits one combined clip.

import { Resampler } from './pcm-worklet.js';

export const SAMPLE_RATE = 16000;
export const FRAME_SAMPLES = 320; // 20 ms at 16 kHz
export const KEY_SEGMENT_END_MS = 800; // key mode: quiet that closes a speech segment (never the turn)
export const TURN_MAX_MS = 300000; // key mode: one sentence holds at most 5 min (~9.6 MB WAV)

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
  // The room got louder (a fan, a crowd outside) while an utterance runs: the floor is frozen
  // during an utterance, so the noise itself kept it going until maxMs and swallowed her next
  // replies (e2e d_, 2026-11-28: 15 -> 5 dB SNR gave one 30 s clip). An utterance this long whose
  // quietest frames of the last louderWindowMs sit louderMarginDb above the keep line is in a
  // louder room: the floor moves up to it. Nothing she said above the new start line -> the
  // utterance was only the room, and is discarded (still armed).
  louderAfterMs: 3000,
  louderWindowMs: 2000,
  louderMarginDb: 2,
  // Her voice, not the room. 13 Dec venue: people talking near the laptop kept her practice turn
  // open for 30 s twice, so Kalam seemed slow. Her mouth is much nearer the mic than anyone else,
  // so her voice arrives louder. Her level = the loud 20 % of her voiced frames. Within her
  // utterance, sound more than nearKeepDb below it does not keep it going (it ends ~endMs after
  // she stops); once learned, sound more than nearStartDb below it does not start one. Waiting
  // with nothing started for nearRelaxMs, the start line eases back to the room line over the
  // next nearRelaxMs (she moved back, or speaks softer). Off here; the app turns it on.
  nearTalker: false,
  nearKeepDb: 15,
  nearStartDb: 12,
  nearMinVoicedMs: 400,
  nearMaxRiseDb: 2,
  nearRelaxMs: 15000,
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

/**
 * One key, two meanings: a press shorter than holdMs is a 'tap' (pause / resume thinking), one
 * at least holdMs long is a 'hold' (send). Times in ms from the same clock (key / pointer events).
 */
export function classifyPress(downMs, upMs, holdMs = 1000) {
  const d = Number(upMs) - Number(downMs);
  const h = Number(holdMs) > 0 ? Number(holdMs) : 1000;
  return Number.isFinite(d) && d >= h ? 'hold' : 'tap';
}

/** One-key v2: a second short press starting this soon after the first release makes a double tap. */
export const DOUBLE_MS = 400;

/**
 * The one-key gesture (docs/ONE_KEY_V2.md), pure: no timers, no clock. The app passes the time of
 * every press down(t) and release up(t) (key or pointer, ms from one clock) and calls due(t) when
 * `nextDue` comes. Each call returns the gestures that just completed:
 *   {type:'hold',   downAt}  held for holdMs: fired AT the threshold, while still held (send)
 *   {type:'tap',    downAt}  a short press and no second press within doubleMs of its release
 *                            (so a tap acts doubleMs after the release)
 *   {type:'double', downAt}  two short presses, the second starting within doubleMs of the first release
 * downAt = when the first press of the gesture went down (where her sentence ends). A short press
 * followed within the window by a hold is just a hold (the quick press was a fumble). Presses after
 * a double tap start fresh.
 */
export function createKeyGesture({ holdMs = 1000, doubleMs = DOUBLE_MS } = {}) {
  const hold = Number(holdMs) > 0 ? Number(holdMs) : 1000;
  const win = Number(doubleMs) >= 0 ? Number(doubleMs) : DOUBLE_MS;
  let downAt = null; // the press that is down now, or null
  let held = false; // ... and it already counted as a hold
  let firstDown = null; // a short press was released and waits for a second one: when it went down
  let releasedAt = null; // ... and when it was released
  let second = false; // the press that is down is the second of a possible double tap

  function clearWaiting() { firstDown = null; releasedAt = null; second = false; }

  return {
    holdMs: hold,
    doubleMs: win,
    down(t) {
      t = Number(t);
      if (downAt != null || !Number.isFinite(t)) return []; // already down (key repeat, key + button)
      const out = [];
      if (releasedAt != null) {
        if (t - releasedAt <= win) second = true;
        else { out.push({ type: 'tap', downAt: firstDown }); clearWaiting(); } // its window had passed
      }
      downAt = t;
      held = false;
      return out;
    },
    up(t) {
      t = Number(t);
      if (downAt == null) return [];
      const d = Number.isFinite(t) ? t - downAt : 0;
      const start = second ? firstDown : downAt;
      const wasHeld = held;
      downAt = null;
      held = false;
      if (wasHeld) { clearWaiting(); return []; } // the hold already fired at the threshold
      if (d >= hold) { clearWaiting(); return [{ type: 'hold', downAt: start }]; } // the threshold timer was late
      if (second) { clearWaiting(); return [{ type: 'double', downAt: start }]; }
      firstDown = start;
      releasedAt = t;
      return []; // a tap, unless a second press comes within the window
    },
    due(t) {
      t = Number(t);
      if (!Number.isFinite(t)) return [];
      if (downAt != null && !held && t - downAt >= hold) {
        held = true;
        const start = second ? firstDown : downAt;
        clearWaiting();
        return [{ type: 'hold', downAt: start }];
      }
      if (downAt == null && releasedAt != null && t - releasedAt >= win) {
        const start = firstDown;
        clearWaiting();
        return [{ type: 'tap', downAt: start }];
      }
      return [];
    },
    /** When due() should be called next (ms), or null. */
    get nextDue() {
      if (downAt != null) return held ? null : downAt + hold;
      return releasedAt != null ? releasedAt + win : null;
    },
    get pressing() { return downAt != null; },
    get waiting() { return downAt == null && releasedAt != null; }, // a tap waits for a possible second press
    get busy() { return downAt != null || releasedAt != null; }, // a gesture is in progress
    reset() { downAt = null; held = false; clearWaiting(); },
  };
}

// ---------------------------------------------------------------- the key-mode sentence (pure)

/**
 * One answer sentence in key mode. append(frame) adds 16 kHz audio while recording (frames are kept,
 * not copied); pause() stops feeding it and keeps what is there; resume() appends on into the same
 * sentence; combine() gives ONE Float32Array of everything kept, so the transcript and the sealed
 * clip are the same audio. mark(start, end, speechMs) remembers a stretch of speech by sample
 * position (position = samples appended so far); drop(id) cuts that stretch out again (a spoken
 * "Kalam, ruko / likho" is never part of the answer). Full at maxMs: append() then returns false.
 * mark(start, end, speechMs, voicedEnd): voicedEnd = position just after the last voiced frame of
 * that stretch (lastSpeechEnd gives the latest one still kept). cut(position) throws away everything
 * recorded from `position` on (one-key v2: the sentence ends where the key went down, or at her
 * last speech + 0.5 s for an auto-send); appending goes on from there.
 */
export function createTurnBuffer({ sampleRate = SAMPLE_RATE, maxMs = TURN_MAX_MS } = {}) {
  const maxSamples = Math.round((maxMs / 1000) * sampleRate);
  const chunks = [];
  let total = 0;
  let paused = false;
  let full = false;
  const segs = new Map(); // id -> {start, end, speechMs, voicedEnd, dropped}
  let nextId = 1;

  // Dropped ranges, sorted and merged.
  function cuts() {
    const list = [...segs.values()].filter((s) => s.dropped).map((s) => [s.start, s.end]).sort((a, b) => a[0] - b[0]);
    const out = [];
    for (const c of list) {
      const last = out[out.length - 1];
      if (last && c[0] <= last[1]) last[1] = Math.max(last[1], c[1]);
      else out.push([...c]);
    }
    return out;
  }
  const kept = () => [...segs.values()].filter((s) => !s.dropped);

  return {
    append(frame) {
      if (paused || full) return false;
      if (total + frame.length > maxSamples) { full = true; return false; }
      chunks.push(frame);
      total += frame.length;
      return true;
    },
    pause() { paused = true; },
    resume() { paused = false; },
    mark(start, end, speechMs = 0, voicedEnd = null) {
      const s = Math.max(0, Math.min(total, Math.round(start)));
      const e = Math.max(s, Math.min(total, Math.round(end)));
      if (e <= s) return null;
      const id = nextId++;
      const v = voicedEnd == null || !Number.isFinite(Number(voicedEnd)) ? e : Math.max(s, Math.min(e, Math.round(voicedEnd)));
      segs.set(id, { start: s, end: e, speechMs: Math.max(0, speechMs || 0), voicedEnd: v, dropped: false });
      return id;
    },
    drop(id) {
      const s = segs.get(id);
      if (!s || s.dropped) return false;
      s.dropped = true;
      return true;
    },
    /** Keep only what was recorded before `position`; returns how many samples were thrown away. */
    cut(position) {
      const p = Math.max(0, Math.round(Number(position)));
      if (!Number.isFinite(p) || p >= total) return 0;
      const removed = total - p;
      let pos = 0;
      let i = 0;
      while (i < chunks.length && pos + chunks[i].length <= p) pos += chunks[i++].length;
      if (i < chunks.length) {
        if (p > pos) { // the cut lands inside chunk i: keep its start
          chunks[i] = chunks[i].subarray(0, p - pos);
          chunks.length = i + 1;
        } else chunks.length = i;
      }
      total = p;
      full = false;
      // Stretches after the cut are gone; one that crosses it ends there (its speech too).
      for (const [id, s] of segs) {
        if (s.start >= p) { segs.delete(id); continue; }
        if (s.end > p) {
          s.end = p;
          s.voicedEnd = Math.min(s.voicedEnd, p);
          s.speechMs = Math.min(s.speechMs, ((p - s.start) / sampleRate) * 1000);
        }
      }
      return removed;
    },
    combine() {
      const cs = cuts();
      const out = new Float32Array(total - cs.reduce((n, [a, b]) => n + (b - a), 0));
      let pos = 0;
      let o = 0;
      let ci = 0;
      for (const ch of chunks) {
        const start = pos;
        const end = pos + ch.length;
        let cur = start;
        while (cur < end) {
          while (ci < cs.length && cs[ci][1] <= cur) ci++;
          if (ci < cs.length && cs[ci][0] <= cur) { cur = Math.min(end, cs[ci][1]); continue; }
          const stop = ci < cs.length ? Math.min(end, cs[ci][0]) : end;
          out.set(ch.subarray(cur - start, stop - start), o);
          o += stop - cur;
          cur = stop;
        }
        pos = end;
      }
      return out;
    },
    get paused() { return paused; },
    get full() { return full; },
    get position() { return total; }, // samples appended so far (mark() positions)
    get samples() { return total - cuts().reduce((n, [a, b]) => n + (b - a), 0); }, // samples combine() gives
    get ms() { return (this.samples / sampleRate) * 1000; },
    get heard() { return kept().length > 0; }, // some speech kept in the sentence
    get speechMs() { return kept().reduce((n, s) => n + s.speechMs, 0); },
    get segments() { return kept().length; },
    /** Position just after her last voiced frame that is still in the sentence, or null. */
    get lastSpeechEnd() { return kept().reduce((m, s) => (m == null || s.voicedEnd > m ? s.voicedEnd : m), null); },
  };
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
  sent: [ // key mode: Space held long enough, the sentence is sent (two bright rising notes)
    { at: 0, dur: 0.08, f0: 880, type: 'sine', gain: 0.3 },
    { at: 0.1, dur: 0.18, f0: 1320, type: 'sine', gain: 0.3 },
  ],
  command: [{ at: 0, dur: 0.07, f0: 520, type: 'sine', gain: 0.2 }], // Ctrl down: "say the command"
});

/** The tones of a beep kind, with f1 filled in (empty list for an unknown kind). */
export function beepPlan(kind) {
  return (BEEPS[kind] || []).map((b) => ({ f1: b.f0, ...b }));
}

/** Key mode: the soft rising tone while Space is held, as long as the hold threshold. */
export function holdTonePlan(holdMs = 1000) {
  return [{ at: 0, dur: Math.max(0.1, (Number(holdMs) || 1000) / 1000), f0: 300, f1: 900, type: 'sine', gain: 0.12 }];
}

/** Total length of a beep plan in seconds. */
export function beepDuration(plan) {
  return plan.reduce((m, b) => Math.max(m, b.at + b.dur), 0);
}

// ---------------------------------------------------------------- the VAD (pure)

/**
 * Energy VAD with a calibrated, slowly adapting noise floor. Feed it 20 ms frames of 16 kHz
 * audio with push(frame, gated); it returns events:
 *   {type:'start', db, samples}             speech began (pre-roll already captured; samples = its length so far)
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
  let voiceDb = null; // her speaking level (nearTalker), learned from her utterances
  let idleMs = 0; // armed, un-gated, and nothing started for this long

  function thresholds() {
    let start = Math.max(floorDb + o.startMarginDb, o.minStartDb);
    let keep = Math.max(floorDb + o.keepMarginDb, o.minStartDb - (o.startMarginDb - o.keepMarginDb));
    if (o.nearTalker) {
      // The keep line only from this utterance's own level (her soft first and last sounds stay);
      // a yes / no reply starts on the room line (a short "haan" must never be a blip).
      const ref = utt ? utt.ref : null;
      if (ref != null) keep = Math.max(keep, ref - o.nearKeepDb);
      if (voiceDb != null && !(armed && armed.mode === 'reply')) {
        const near = voiceDb - o.nearStartDb;
        const ease = Math.min(1, Math.max(0, (idleMs - o.nearRelaxMs) / o.nearRelaxMs));
        if (near > start) start = near - (near - start) * ease;
      }
    }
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
      levels: [], // nearTalker: levels of its voiced frames
      ref: null, // nearTalker: her level in this utterance, once there is enough of it
    };
    preroll = [];
    prerollSamples = 0;
    idleMs = 0;
    resetSilence(0);
  }

  function add(frame, db, keep) {
    utt.frames.push(frame);
    utt.samples += frame.length;
    if (db > utt.peakDb) utt.peakDb = db;
    if (o.nearTalker && db >= floorDb + o.startMarginDb) {
      utt.levels.push(db);
      if (utt.levels.length > 1500) utt.levels.shift();
      if (utt.levels.length % 10 === 0 && utt.levels.length * o.frameMs >= o.nearMinVoicedMs) utt.ref = percentile(utt.levels, 80);
    }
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
    learnVoice(u, reason);
    const mode = armed.mode;
    armed = null; // one utterance per listen()
    events.push({
      type: 'end', reason, samples, mode,
      ms: msOf(keepSamples), speechMs, totalMs: msOf(u.samples), prerollMs: msOf(u.startAt),
      floorDb, peakDb: u.peakDb,
    });
  }

  // nearTalker: her level from each finished utterance (not one the room held open to maxMs). It
  // rises at most nearMaxRiseDb at a time and falls halfway, so one loud moment (a laugh, someone
  // leaning in) cannot lock her softer voice out (review, 13 Dec: it only ever went up before).
  function learnVoice(u, reason) {
    if (!o.nearTalker || reason === 'max' || reason === 'gated') return;
    if (u.levels.length * o.frameMs < o.nearMinVoicedMs) return;
    const p = percentile(u.levels, 80);
    if (voiceDb == null) voiceDb = p;
    else voiceDb = p > voiceDb ? Math.min(p, voiceDb + o.nearMaxRiseDb) : (voiceDb + p) / 2;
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
    } else if (o.adaptive && utt && !utt.forced && ++sinceFloor >= recomputeEvery
               && msOf(utt.samples) >= o.louderAfterMs) {
      sinceFloor = 0;
      const recent = percentile(hist.slice(-Math.max(1, Math.round(o.louderWindowMs / o.frameMs))), o.floorPercentile);
      if (recent > floorDb + o.keepMarginDb + o.louderMarginDb) {
        floorDb = clampFloor(recent);
        hist = hist.slice(-Math.max(1, Math.round(o.louderWindowMs / o.frameMs)));   // the quieter past is gone
        const discarded = utt.peakDb < floorDb + o.startMarginDb;
        events.push({ type: 'louder', floorDb, discarded });
        if (discarded) {   // only the room: forget it, keep waiting for her
          utt = null;
          preroll = [];
          prerollSamples = 0;
          resetSilence(0);
        }
      }
    }
    trackNoisy(fms, events);

    // 2. Detection.
    const { start, keep } = thresholds();
    if (utt) {
      add(frame, db, keep);
      if (!utt.forced && utt.quietMs >= armed.endMs) finish('silence', events);
      else if (msOf(utt.samples) >= armed.maxMs) {
        finish('max', events);
        if (o.adaptive) {   // an utterance that never ended: the room may be louder now (only ever raised here)
          const w = Math.max(1, Math.round(o.louderWindowMs / o.frameMs));
          const recent = percentile(hist.slice(-w), o.floorPercentile);
          if (recent > floorDb) { floorDb = clampFloor(recent); hist = hist.slice(-w); }
        }
      }
    } else if (armed && db >= start) {
      begin(false);
      add(frame, db, keep);
      events.push({ type: 'start', db, samples: utt.samples }); // samples = pre-roll + this frame
    } else {
      pushPreroll(frame);
      if (armed) {
        idleMs += fms;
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
    /** Forget her voice level (another mic: her level there is different). */
    resetVoice() { voiceDb = null; idleMs = 0; },
    /** Her voice only (nearTalker) on or off. */
    setNearTalker(on) { o.nearTalker = !!on; if (!on) voiceDb = null; },
    get nearTalker() { return o.nearTalker; },
    get voiceDb() { return voiceDb; },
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
 * 'utterance' (VAD ended one), 'gated' (our playback), 'muted' (mute()), 'paused' (pauseTurn()).
 * listenOpts = the last listen() options, e.g. {mode, lang}: the browser recognizer takes its
 * language from there.
 * Key mode (listen({end:'key'})): no 'utterance' until sendTurn(); instead
 *   'segment' (clip + {seg, paused})  a stretch of speech ended (800 ms quiet); seg = its id in the
 *                                     sentence (null if it was not recorded, e.g. while paused)
 *   'silence' (ms, {heard, speechMs, quietMs})  heard = the sentence already holds some speech,
 *                                     speechMs = how much; quietMs = her quiet since her last voiced
 *                                     frame in this sentence: it keeps counting while we talk (a
 *                                     reminder is not her speech), stops while the sentence is paused,
 *                                     and starts again when a paused sentence goes on
 *   'turnfull' ({ms})                 the 5-minute cap: nothing more is recorded until it is sent
 * One-key v2: markTurn() -> {turn, pos} (where the sentence stands now, taken when the key goes down);
 * pauseTurn({at}) / sendTurn({at}) first cut the sentence back to that mark, sendTurn({end:'speech',
 * tailMs}) cuts it at her last speech + tailMs (the auto-send). The clip then says cutMs.
 */
// 13 Dec, a Bluetooth headset (soundcore Q20i): Windows could not open its call link, so its mic
// never started (Chrome: mic_error; a native recorder hung) and the exam stalled on it. Now a mic
// that does not start, or not within MIC_OPEN_MS, is skipped for the session and the laptop's own
// mic is used. The time limit only applies once mic permission is granted (not while the browser
// waits for her to press Allow).
const MIC_OPEN_MS = 8000;
const LAPTOP_MIC = /array|internal|built-?in|integrated|realtek|laptop/i;
const NOT_A_MIC = /noise[- ]?cancel|asus utility|virtual(?! surround)|broadcast|krisp|voicemeeter|vb-audio|cable (?:in|out)|steam streaming|stereo mix/i;

export function createAudio(options = {}) {
  const opts = { tailMs: 300, levelEveryMs: 40, tickEveryMs: 700, volume: 1, ...options };
  const micOpenMs = options.micOpenMs ?? MIC_OPEN_MS;
  const failedInputs = new Set(); // mics that did not start this session (see MIC_OPEN_MS)
  const vad = createVad(options.vad || {});
  // The chosen microphone and speaker (MediaDeviceInfo.deviceId; '' = the system default).
  // A headset mic sits at her mouth and Kalam's voice in her ears cannot echo back into it.
  let inputId = options.inputDeviceId || '';
  let outputId = options.outputDeviceId || '';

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
  let lastFrameAt = 0; // when the mic last delivered audio (0 = none yet since it opened)
  let watchdog = null; // the dead-device check (see audioDead)
  let recovering = false;

  // ---- key mode: one sentence across speech, silence and think-pauses (createTurnBuffer)
  let turn = null; // the open sentence, or null
  let turnLive = false; // frames go into it now (listening, not paused, not muted)
  let keyArmed = false; // the VAD is armed for a key-mode turn: its ends are segments
  let recBase = 0; // position where recording last (re)started; a segment never reaches before it
  let segOpen = null; // {start, voicedEnd, sinceVoice} of the speech stretch in progress (turn positions), if recorded
  let turnStartedAt = 0;
  let turnPeakDb = -140;
  let fullReported = false;
  let turnSeq = 0; // bumps with every new sentence, so a mark from an old one is never applied
  let quietSamples = 0; // her quiet in this sentence since her last real speech (see 'silence')

  // ---- Ctrl held: a command, recorded apart from her sentence (startCommand / endCommand)
  let cmdRec = null; // {chunks, n, from, startedAt, peakDb} while Ctrl is down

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
  /** Emit 'mic' when "listening and not gated" changes (a think-paused sentence is not listening). */
  function updateMic(reason) {
    const paused = keyArmed && !!turn && turn.paused;
    const open = vad.armed && !isGated() && !paused;
    if (open === micOpen) return;
    micOpen = open;
    emit('mic', open, open ? 'open' : paused ? 'paused' : reason, listenOpts);
  }

  // ---- capture
  function onSamples(chunk) {
    lastFrameAt = now();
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
    if (cmdRec) {
      // Ctrl is held: these frames are her command. They never go into her sentence or the VAD
      // (no segment, no utterance, no answer). Kalam's voice (cut short at the press) and its echo
      // tail are left out; the start cue is too (see startCommand).
      if (!current && now() >= Math.max(gateUntil, cmdRec.from)) {
        cmdRec.chunks.push(f);
        cmdRec.n += f.length;
        cmdRec.peakDb = Math.max(cmdRec.peakDb, frameDb(f));
      }
      return;
    }
    const gated = isGated();
    // Key mode: every un-gated frame while recording goes into the sentence, speech or not.
    const kept = !!turn && turnLive && !gated && turn.append(f);
    if (turn && turnLive && !gated && !kept && turn.full && !fullReported) {
      fullReported = true;
      emit('turnfull', { ms: turn.ms });
    }
    // Her quiet runs while the sentence is open and not paused, even while we talk.
    if (turn && !turn.paused) {
      quietSamples += f.length;
      if (segOpen) segOpen.sinceVoice += f.length;
    }
    dispatch(vad.push(f, gated));
    if (kept) {
      turnPeakDb = Math.max(turnPeakDb, vad.lastDb);
      // A voiced frame inside a speech stretch: her speech reaches up to here. (It only counts
      // as speech once the stretch is long enough to be a segment, so a cough or a key click
      // never resets her quiet.)
      if (segOpen && vad.speaking && vad.lastDb >= vad.thresholds().keep) {
        segOpen.voicedEnd = turn.position;
        segOpen.sinceVoice = 0;
      }
    }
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
      if (e.type === 'start') {
        if (keyArmed && turn && turnLive) segOpen = { start: Math.max(recBase, turn.position - (e.samples || 0)), voicedEnd: null, sinceVoice: 0 };
        emit('speechstart', e);
      } else if (e.type === 'end') {
        if (keyArmed) { segmentEnded(e); continue; } // key mode: silence never ends the turn
        updateMic('utterance'); // close first, so a browser recognizer can finalise
        emit('utterance', makeClip(e));
      } else if (e.type === 'blip') {
        if (keyArmed) segOpen = null;
        emit('blip', e);
      } else if (e.type === 'silence') {
        emit('silence', e.ms, turn
          ? { heard: turnHeard(), speechMs: Math.round(turn.speechMs), quietMs: Math.round((quietSamples / SAMPLE_RATE) * 1000) }
          : { heard: false });
      }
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
      if (outputId) applyOutput();
      watchContext(ctx);
    }
    if (ctx.state === 'suspended') {
      try { await Promise.race([ctx.resume(), sleep(1500)]); } catch { /* reported below */ }
      if (ctx.state !== 'running' && !lockedReported) {
        lockedReported = true;
        emit('error', codeError('audio_locked', 'Audio is blocked until someone clicks or presses a key'));
        // Resume on the next click / key press.
        const doc = globalThis.document;
        if (doc) {
          const resume = () => { if (ctx) ctx.resume().catch(() => {}); lockedReported = false; };
          doc.addEventListener('pointerdown', resume, { once: true });
          doc.addEventListener('keydown', resume, { once: true });
        }
      }
    }
    return ctx;
  }

  // Kalam's voice and the beeps go to the chosen speaker (Chrome 110+: AudioContext.setSinkId).
  async function applyOutput() {
    if (!ctx || typeof ctx.setSinkId !== 'function') return false;
    try { await ctx.setSinkId(outputId || ''); return true; } catch (e) {
      emit('device', { kind: 'output', fallback: true, message: e.message || String(e) });
      try { await ctx.setSinkId(''); } catch { /* the default it is */ }
      return false;
    }
  }

  /** Use this speaker from now on ('' = system default). Resolves false if the browser cannot. */
  async function setOutput(id) {
    outputId = id || '';
    return ctx ? applyOutput() : typeof (globalThis.AudioContext && globalThis.AudioContext.prototype.setSinkId) === 'function';
  }

  // getUserMedia with a time limit (0 = none). A stream that comes after it is stopped at once.
  function askWithin(md, constraints, ms) {
    const p = md.getUserMedia(constraints);
    if (!ms) return p;
    return new Promise((resolve, reject) => {
      let late = false;
      const t = setTimeout(() => {
        late = true;
        const e = new Error(`The microphone did not start within ${Math.round(ms / 1000)} s`);
        e.name = 'TimeoutError';
        reject(e);
      }, ms);
      p.then((s) => {
        clearTimeout(t);
        if (!late) resolve(s);
        else { try { s.getTracks().forEach((x) => x.stop()); } catch { /* gone */ } }
      }, (e) => { clearTimeout(t); if (!late) reject(e); });
    });
  }

  async function micGranted() {
    try {
      const p = globalThis.navigator && globalThis.navigator.permissions;
      return !!(p && p.query) && (await p.query({ name: 'microphone' })).state === 'granted';
    } catch { return false; }
  }

  // Other mics to try, the laptop's own first; never a virtual one or one that did not start.
  async function fallbackMics(md, skip) {
    let list = [];
    try { list = (await md.enumerateDevices()).filter((d) => d.kind === 'audioinput'); } catch { return []; }
    const ok = list.filter((d) => d.deviceId && d.deviceId !== 'default' && d.deviceId !== 'communications'
      && !skip.has(d.deviceId) && !failedInputs.has(d.deviceId) && !NOT_A_MIC.test(d.label || ''));
    const laptop = ok.filter((d) => LAPTOP_MIC.test(d.label || ''));
    return [...laptop, ...ok.filter((d) => !laptop.includes(d))].map((d) => d.deviceId);
  }

  /** Try the mics that did not start again (the headset was switched off and on). */
  function retryInputs() { failedInputs.clear(); }

  /** Use this microphone from now on ('' = system default); an open mic is switched at once.
   *  force: open it again even if it is the current choice, and try it even if it failed before. */
  async function setInput(id, force = false) {
    const next = id || '';
    if (force) failedInputs.delete(next);
    if (next === inputId && mic && !force) return mic.info;
    inputId = next;
    if (!mic && !micPromise) return null;
    try { await micPromise; } catch { /* reopened below */ }
    dropMic();
    return init();
  }

  // Stop the microphone only (the playback context stays): a device switch, or it was unplugged.
  function dropMic() {
    if (mic) {
      try { mic.node.port && mic.node.port.postMessage({ type: 'stop' }); } catch { /* gone */ }
      try { mic.source.disconnect(); mic.node.disconnect(); mic.sink.disconnect(); } catch { /* gone */ }
      if (mic.ownStream) mic.stream.getTracks().forEach((t) => t.stop());
      if (mic.cap !== ctx) mic.cap.close().catch(() => {});
      mic = null;
    }
    micPromise = null;
  }

  // ---- a dead audio device
  // 5 Dec e2e: Chrome logged "The AudioContext encountered an error from the audio device or the
  // WebAudio renderer", no audio reached the app after that, and Kalam answered "command not
  // heard" for 7 minutes while she kept talking. The track never 'ended', so nothing noticed.
  // Now: the context's error event, a context that closed by itself, or no audio from an open mic
  // for DEAD_MS (it comes every 32 ms) rebuilds the context and the mic once. Back: 'device'
  // {kind: 'audio', recovered}; Kalam tells her to say it again. Not back: 'mic_lost' (the exam
  // pauses: "call the invigilator"). A context that never ran (blocked before a click) has never
  // delivered audio, so it is not taken for a dead one.
  const DEAD_MS = 3000;
  function watchContext(c) {
    if (!c || typeof c.addEventListener !== 'function') return;
    c.addEventListener('error', () => { if (c === ctx || (mic && mic.cap === c)) audioDead('context_error'); });
    c.addEventListener('statechange', () => {
      if (c.state === 'closed' && (c === ctx || (mic && mic.cap === c))) audioDead('context_closed');
    });
  }
  function startWatchdog() {
    if (watchdog) return;
    watchdog = setInterval(() => {
      if (mic && !recovering && lastFrameAt && now() - lastFrameAt > DEAD_MS) audioDead('no_audio');
    }, 1000);
    if (watchdog && watchdog.unref) watchdog.unref();
  }
  function stopWatchdog() {
    clearInterval(watchdog);
    watchdog = null;
  }
  async function waitForAudio(ms) {
    const t0 = now();
    while (now() - t0 < ms) {
      if (lastFrameAt > t0) return true;
      await sleep(100);
    }
    return lastFrameAt > t0;
  }
  async function audioDead(why) {
    if (recovering || !mic) return;
    recovering = true;
    const t0 = now();
    emit('device', { kind: 'audio', dead: true, why });
    const given = mic.ownStream ? null : mic.stream; // a stream handed to init({stream}) is reused
    try {
      dropMic();
      const old = ctx;
      ctx = null;
      master = null;
      if (old && old.close && old.state !== 'closed') old.close().catch(() => {});
      lastFrameAt = 0;
      const live = given && given.getAudioTracks().some((t) => t.readyState === 'live');
      micPromise = startMic(live ? { stream: given } : {});
      try { await micPromise; } catch (e) { micPromise = null; throw e; }
      if (!(await waitForAudio(DEAD_MS))) throw codeError('mic_lost', 'No sound from the microphone after a restart');
      emit('device', { kind: 'audio', recovered: true, why, ms: Math.round(now() - t0) });
    } catch (e) {
      dropMic();
      emit('error', codeError('mic_lost', 'The audio device stopped (' + why + '): ' + ((e && e.message) || e)));
    } finally {
      recovering = false;
    }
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
    lastFrameAt = 0; // the dead-device check starts once this mic has delivered audio
    let s = stream;
    if (!s) {
      const md = globalThis.navigator && globalThis.navigator.mediaDevices;
      if (!md || !md.getUserMedia) {
        throw codeError(globalThis.isSecureContext === false ? 'insecure' : 'mic_unsupported',
          'No microphone access here (needs https or localhost)');
      }
      const base = { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 };
      const within = (await micGranted()) ? micOpenMs : 0;
      const ask = (id) => askWithin(md, { audio: id ? { ...base, deviceId: { exact: id } } : base }, within);
      const denied = (e) => e.name === 'NotAllowedError' || e.name === 'SecurityError';
      const missing = (e) => e.name === 'NotFoundError' || e.name === 'OverconstrainedError';
      try {
        const skip = !!inputId && failedInputs.has(inputId); // it did not start earlier: not again
        let first = null;
        if (!skip) {
          try { s = await ask(inputId); } catch (e) {
            if (denied(e)) throw e;
            first = e;
            if (inputId && !missing(e)) failedInputs.add(inputId);
          }
        }
        if (!s) {
          // The chosen mic is gone (headset unplugged, Bluetooth off): the system default first.
          // It is there but did not start: the laptop's own mic first (the default may be it).
          const gone = !!first && missing(first);
          const tried = new Set(skip ? [] : [inputId]);
          const others = await fallbackMics(md, tried);
          const order = (gone ? ['', ...others] : [...others, '']).filter((id) => !tried.has(id));
          // Chrome opens one mic at a time: after one that hung, the next ask waits in line behind
          // it. So these get longer, and running out of time does not mark them as broken.
          const hung = !!first && first.name === 'TimeoutError';
          for (const id of order) {
            try { s = hung ? await askWithin(md, { audio: id ? { ...base, deviceId: { exact: id } } : base }, within * 3) : await ask(id); } catch (e) {
              if (denied(e)) throw e;
              if (id && !missing(e) && e.name !== 'TimeoutError') failedInputs.add(id);
              continue;
            }
            emit('device', { kind: 'input', fallback: true, reason: gone ? 'missing' : 'failed', wanted: inputId,
              message: first ? (first.message || String(first)) : 'it did not start earlier in this session' });
            break;
          }
          if (!s) throw first || codeError('mic_error', 'No microphone would start');
        }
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
      watchContext(cap);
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
    const settings = (track && track.getSettings && track.getSettings()) || {};
    const info = { kind, inputRate: cap.sampleRate, label: (track && track.label) || '', deviceId: settings.deviceId || '', groupId: settings.groupId || '' };
    if (track) {
      track.addEventListener('ended', () => {
        // Unplugged mid-exam: forget this stream, so the next listen() opens a mic again.
        if (mic && mic.stream === s) dropMic();
        emit('error', codeError('mic_lost', 'The microphone stopped'));
      });
    }
    mic = { stream: s, source, node, sink, cap, kind, ownStream: !stream, info };
    vad.resetVoice();
    startWatchdog();
    emit('device', { kind: 'input', label: info.label, deviceId: info.deviceId, groupId: info.groupId });
    return info;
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
    if (o.end === 'key') {
      // Key mode: {mode:'answer', end:'key', keep, paused}. keep = append to the open sentence.
      if (!o.keep || !turn) startTurn();
      keyArmed = true;
      segOpen = null;
      if (o.paused) {
        turn.pause();
        turnLive = false;
      } else {
        if (turn.paused) quietSamples = 0; // a paused sentence goes on: her quiet starts again
        turn.resume();
        turnLive = true;
        recBase = turn.position;
      }
      vad.arm(segmentArmOpts(o)); // armed while paused too: "Kalam, likho / suno" still heard
    } else {
      dropTurn();
      vad.arm(o);
    }
    updateMic('open');
    return init().then(() => true, () => false);
  }

  /** Stop listening now (the echo gate for "we are about to talk"); drops a half utterance.
   *  A key-mode sentence is kept (recording stops; listen({end:'key', keep:true}) goes on). */
  function mute() {
    vad.disarm();
    if (keyArmed) {
      closeSegment();
      turnLive = false;
      keyArmed = false;
    }
    updateMic('muted');
  }

  // ---- key mode: one sentence until she sends it
  function segmentArmOpts(o = listenOpts) {
    return { mode: o.mode || 'answer', endMs: o.segmentEndMs ?? KEY_SEGMENT_END_MS, maxMs: o.maxMs, minSpeechMs: o.minSpeechMs };
  }

  function startTurn() {
    turn = createTurnBuffer({ sampleRate: SAMPLE_RATE, maxMs: opts.turnMaxMs ?? TURN_MAX_MS });
    turnSeq++;
    turnStartedAt = Date.now();
    turnPeakDb = -140;
    fullReported = false;
    segOpen = null;
    recBase = 0;
    quietSamples = 0;
  }

  function dropTurn() {
    turn = null;
    turnLive = false;
    keyArmed = false;
    segOpen = null;
  }

  const turnHeard = () => !!turn && (turn.heard || !!segOpen);

  /** Close the speech stretch in progress as a segment of the sentence; returns its id or null. */
  function closeSegment(speechMs = 0) {
    const s = segOpen;
    segOpen = null;
    if (!s || !turn) return null;
    if (s.voicedEnd != null) quietSamples = s.sinceVoice; // real speech: her quiet counts from its last voiced frame
    return turn.mark(s.start, turn.position, speechMs, s.voicedEnd);
  }

  /** Where the open sentence stands now (take it when the key goes down), or null. */
  function markTurn() {
    return turn ? { turn: turnSeq, pos: turn.position } : null;
  }

  /** Cut the open sentence back to a mark from markTurn() (only the same sentence). Returns samples cut. */
  function cutTurn(mark) {
    if (!turn || !mark || mark.turn !== turnSeq || !(mark.pos < turn.position)) return 0;
    closeSegment();
    const n = turn.cut(mark.pos);
    recBase = Math.min(recBase, turn.position);
    return n;
  }

  function segmentEnded(e) {
    const seg = closeSegment(e.speechMs);
    const paused = !!turn && turn.paused;
    vad.arm(segmentArmOpts()); // keep listening: a key-mode turn never ends on silence
    emit('segment', { ...makeClip(e), seg, paused });
  }

  /** Think-pause: stop feeding the sentence now; what it holds is kept. The VAD keeps listening
   *  for voice commands (segments are not recorded while paused). pauseOpts.at = a markTurn() mark:
   *  first cut back to it (a key tap acts 400 ms after its release; that bit is not her answer). */
  function pauseTurn(pauseOpts = {}) {
    if (!turn) return false;
    if (pauseOpts && pauseOpts.at) cutTurn(pauseOpts.at);
    closeSegment();
    turn.pause();
    turnLive = false;
    updateMic('paused');
    return true;
  }

  /** Resume: new frames are appended to the same sentence (listen({end:'key', keep:true}) does this too). */
  function resumeTurn() {
    if (!turn) return false;
    if (turn.paused) quietSamples = 0;
    turn.resume();
    if (keyArmed) {
      turnLive = true;
      recBase = turn.position;
    }
    segOpen = null;
    updateMic('open');
    return true;
  }

  /** Cut a recorded segment (a spoken "Kalam, ruko / likho") out of the sentence. */
  function dropSegment(id) {
    return !!turn && id != null && turn.drop(id);
  }

  /**
   * Send: close the sentence and emit ONE combined clip as 'utterance' (reason 'send').
   * sendOpts.at = a markTurn() mark: the sentence ends there (where the key went down; what came
   * during the hold is silence by definition). sendOpts.end = 'speech': it ends at her last voiced
   * frame + tailMs (default 500 ms; the auto-send). Without either it is sent whole.
   */
  function sendTurn(sendOpts = {}) {
    if (!turn) return null;
    closeSegment();
    const t = turn;
    const so = sendOpts || {};
    let cut = 0;
    if (so.at) cut = cutTurn(so.at);
    else if (so.end === 'speech' && t.lastSpeechEnd != null) {
      const tail = Math.round(((so.tailMs ?? 500) / 1000) * SAMPLE_RATE);
      cut = cutTurn({ turn: turnSeq, pos: t.lastSpeechEnd + tail });
    }
    const samples = t.combine();
    const endedAt = Date.now();
    const clip = {
      wav: encodeWav(samples, SAMPLE_RATE),
      samples,
      sampleRate: SAMPLE_RATE,
      ms: Math.round((samples.length / SAMPLE_RATE) * 1000),
      speechMs: Math.round(t.speechMs),
      reason: 'send',
      mode: listenOpts.mode || 'answer',
      floorDb: Math.round(vad.floorDb * 10) / 10,
      peakDb: Math.round(turnPeakDb * 10) / 10,
      heard: t.heard,
      segments: t.segments,
      cutMs: Math.round((cut / SAMPLE_RATE) * 1000), // audio thrown away at the end (cut at press / speech)
      startedAt: turnStartedAt,
      endedAt,
    };
    dropTurn();
    vad.disarm();
    updateMic('utterance'); // close politely, so a browser recognizer finalises her last words
    emit('utterance', clip);
    return clip;
  }

  /** Throw the open sentence away (nothing is sent). */
  function discardTurn() {
    const had = !!turn;
    dropTurn();
    return had;
  }

  /**
   * Ctrl down (app.js): record her command apart from her sentence until endCommand(). The open
   * sentence keeps what it holds and records nothing meanwhile. A short cue plays outside the
   * echo gate (it gates nothing); the first 100 ms + the output latency are not recorded, so the
   * cue is not in the clip (she starts speaking after she hears it). Returns false if already on.
   */
  function startCommand() {
    if (cmdRec) return false;
    if (turn && turnLive) closeSegment();
    cmdRec = { chunks: [], n: 0, from: now() + 100 + latencyMs(), startedAt: Date.now(), peakDb: -140 };
    ensureContext().then(() => playPlan(beepPlan('command'), { stopped: false })).catch(() => {});
    return true;
  }

  /** Ctrl up: the command clip ({wav, samples, ms, reason:'command', ...}), also emitted as 'command'. */
  function endCommand() {
    const r = cmdRec;
    cmdRec = null;
    if (!r) return null;
    const samples = new Float32Array(r.n);
    let at = 0;
    for (const c of r.chunks) { samples.set(c, at); at += c.length; }
    const clip = {
      wav: encodeWav(samples, SAMPLE_RATE),
      samples,
      sampleRate: SAMPLE_RATE,
      ms: Math.round((samples.length / SAMPLE_RATE) * 1000),
      reason: 'command',
      mode: 'command',
      floorDb: Math.round(vad.floorDb * 10) / 10,
      peakDb: Math.round(r.peakDb * 10) / 10,
      startedAt: r.startedAt,
      endedAt: Date.now(),
    };
    if (turn) segOpen = null;      // her sentence goes on from here
    emit('command', clip);
    return clip;
  }

  /** Ctrl released outside the page, or a key tap: drop the command recording. */
  function cancelCommand() {
    const had = !!cmdRec;
    cmdRec = null;
    return had;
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

  /** Earcon: 'listen' | 'saved' | 'error' | 'tick' | 'sent'. Resolves at its end. */
  function beep(kind) {
    if (kind !== 'tick') stopTicking();
    return enqueue((item) => playPlan(beepPlan(kind), item));
  }

  /**
   * Key mode: the rising tone while Space (or the big button) is held, holdMs long. Returns
   * stop(): call it on release or at the threshold. It plays through the queue, so the mic is
   * gated and the tone never lands in her sentence.
   */
  function holdTone(holdMs = 1000) {
    stopTicking();
    const task = { stopped: false, item: null };
    enqueue((item) => {
      if (task.stopped) return 'stopped';
      task.item = item;
      return playPlan(holdTonePlan(holdMs), item);
    });
    return () => {
      task.stopped = true;
      const it = task.item;
      if (it && !it.stopped) {
        it.stopped = true;
        if (it.stop) it.stop();
      }
    };
  }

  async function playPlan(plan, item) {
    if (!plan.length) return 'ended';
    const c = await ensureContext();
    if (item.stopped) return 'stopped'; // e.g. Space released before the hold tone started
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
    stopWatchdog();
    stopTicking();
    stopPlayback();
    vad.disarm();
    dropTurn();
    clearTimeout(reopenTimer);
    dropMic();
    if (ctx && ctx.close) ctx.close().catch(() => {});
    ctx = null;
    master = null;
  }

  return {
    init, unlock, calibrate, listen, mute, startNow, endNow, feed,
    pauseTurn, resumeTurn, sendTurn, dropSegment, discardTurn, holdTone, markTurn,
    startCommand, endCommand, cancelCommand,
    playWav, beep, startTicking, stopTicking, stopPlayback, hold, enqueue, setVolume, close, setInput, setOutput, retryInputs,
    on, encodeWav,
    vad,
    get state() {
      return {
        micReady: !!mic, micKind: mic ? mic.kind : null, context: ctx ? ctx.state : 'none',
        micLabel: mic ? mic.info.label : '', micDeviceId: mic ? mic.info.deviceId : '', micGroupId: mic ? mic.info.groupId : '',
        inputId, outputId, failedInputs: [...failedInputs],
        armed: vad.armed, mode: vad.mode, speaking: vad.speaking, gated: isGated(), playing: !!current,
        queued: queue.length, floorDb: vad.floorDb, noisy: vad.noisy, micOpen, commanding: !!cmdRec,
        // key mode: the open sentence, or null
        turn: turn ? {
          paused: turn.paused, live: turnLive, ms: Math.round(turn.ms), heard: turnHeard(), segments: turn.segments, full: turn.full,
          speechMs: Math.round(turn.speechMs), quietMs: Math.round((quietSamples / SAMPLE_RATE) * 1000),
        } : null,
      };
    },
    isPlaying: () => !!current || queue.length > 0,
  };
}
