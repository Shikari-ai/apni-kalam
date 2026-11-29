// engines.js: speech-to-text (STT) and text-to-speech (TTS) engines.
//
// Server engines (offline, inside the container: faster-whisper, Piper / espeak-ng) are used
// whenever GET /api/health answers. Without a server (the static live link) the browser's
// Web Speech API (hi-IN / en-IN) and speechSynthesis are used instead, and
// engineInfo.banner says "Online demo: audio goes to Google".
// Server TTS that is unavailable (503 tts_unavailable) falls back to speechSynthesis per line.
// No API keys, no paid services, no LLM: the text returned is exactly what the recognizer heard.

import { deviceEarPossible, loadDeviceEar, deviceTranscribe, onDeviceEar, DEVICE_MODEL_LABEL } from './device-ear.js';

const settings = {
  apiBase: '', // prefix for /api/... (empty = same origin)
  healthTimeoutMs: 2500,
  pollMs: 3000, // re-check /api/health this often while the models load
  maxPolls: 400,
};

/** Change apiBase / timeouts (mainly for tests). */
export function configureEngines(o = {}) {
  Object.assign(settings, o);
}

const api = (path) => settings.apiBase + path;
const now = () => performance.now();

function codeError(code, message) {
  const e = new Error(message || code);
  e.code = code;
  return e;
}

function sleep(ms, signal) {
  return new Promise((resolve, reject) => {
    if (signal && signal.aborted) return reject(codeError('aborted'));
    const t = setTimeout(resolve, ms);
    if (signal) signal.addEventListener('abort', () => { clearTimeout(t); reject(codeError('aborted')); }, { once: true });
  });
}

// ---------------------------------------------------------------- engine info (status pills)

/** Live description of the engines in use. Updated in place; subscribe with onEngineChange(). */
export const engineInfo = {
  checked: false, // /api/health has been tried
  server: false, // /api/health answered
  version: null,
  online: false, // true when audio goes to an online service (browser STT)
  banner: null, // text for the online-demo banner, or null
  stt: { kind: 'none', ready: false, loading: false, model: null, error: null },
  tts: {
    kind: 'none', // 'server' | 'browser' | 'none'
    engine: 'none', // 'piper' | 'espeak' | 'speechSynthesis' | 'none'
    voices: { hi: null, en: null }, // server voice names, or browser voice names
    hindi: 'none', // 'ready' | 'fallback' | 'none'
    english: 'none',
  },
};

const listeners = new Set();
/** fn(engineInfo) on every change. Returns an unsubscribe function. */
export function onEngineChange(fn) {
  listeners.add(fn);
  return () => listeners.delete(fn);
}
function notify() {
  for (const fn of listeners) {
    try { fn(engineInfo); } catch (e) { console.error('engine listener failed', e); }
  }
  // web/online-note.js shows which ear is really on (fast = Google, private = this laptop)
  try {
    if (typeof CustomEvent === 'function' && globalThis.dispatchEvent) {
      globalThis.dispatchEvent(new CustomEvent('kalam-ear', { detail: { kind: engineInfo.stt.kind, device: engineInfo.stt.device || null, server: engineInfo.server } }));
    }
  } catch { /* no window (tests) */ }
}

/**
 * The three setup pills: [{id:'ear'|'voice'|'internet', text, state:'ok'|'wait'|'bad', title?}].
 * Pure: pass an engineInfo-like object and the exam language.
 */
export function statusPills(info = engineInfo, lang = 'hi') {
  const s = info.stt;
  let ear;
  if (s.kind === 'server') {
    ear = s.ready ? { text: 'Offline ear: ready', state: 'ok' }
      : s.error ? { text: 'Offline ear: error', state: 'bad', title: s.error }
        : { text: 'Offline ear: loading', state: 'wait' };
  } else if (s.kind === 'browser') {
    ear = { text: 'Ear: online demo (Google)', state: 'wait', title: 'No server: Chrome speech recognition' };
  } else {
    ear = info.checked ? { text: 'Ear: not available', state: 'bad', title: s.error || 'Use Chrome, or run the server' }
      : { text: 'Ear: checking', state: 'wait' };
  }

  const name = lang === 'en' ? 'English' : 'Hindi';
  const q = lang === 'en' ? info.tts.english : info.tts.hindi;
  const voice = q === 'ready' ? { text: `Voice: ${name} ready`, state: 'ok' }
    : q === 'fallback' ? { text: `Voice: ${name} fallback`, state: 'wait', title: info.tts.engine }
      : { text: `Voice: no ${name} voice`, state: 'bad', title: 'Text and beeps only' };

  const internet = s.kind === 'browser'
    ? { text: 'Internet: needed (online demo)', state: 'wait' }
    : { text: 'Internet: not needed', state: info.server ? 'ok' : 'wait' };

  return [{ id: 'ear', ...ear }, { id: 'voice', ...voice }, { id: 'internet', ...internet }];
}

// ---------------------------------------------------------------- /api/health

let healthPromise = null;
let pollTimer = null;
let polls = 0;
let ttsServerDown = false; // set when /api/tts said 503 tts_unavailable
let lastServerTts = null; // the tts block of the last /api/health answer

async function fetchWithTimeout(url, init = {}, ms = 10000, outer) {
  const ctl = new AbortController();
  const onOuter = () => ctl.abort();
  if (outer) {
    if (outer.aborted) throw codeError('aborted');
    outer.addEventListener('abort', onOuter, { once: true });
  }
  let timedOut = false;
  const t = setTimeout(() => { timedOut = true; ctl.abort(); }, ms);
  try {
    return await fetch(url, { ...init, signal: ctl.signal });
  } catch (e) {
    if (outer && outer.aborted) throw codeError('aborted');
    throw codeError(timedOut ? 'timeout' : 'network', (e && e.message) || String(e));
  } finally {
    clearTimeout(t);
    if (outer) outer.removeEventListener('abort', onOuter);
  }
}

function applyHealth(h) {
  engineInfo.server = true;
  engineInfo.version = h.version || null;
  engineInfo.online = false;
  engineInfo.banner = null;
  const a = h.asr || {};
  Object.assign(engineInfo.stt, {
    kind: 'server',
    ready: !!a.ready,
    loading: !a.ready && !a.error, // starting counts as loading
    model: a.model || null,
    error: a.error || null,
  });
  const t = h.tts || {};
  if (t.ready && t.engine && t.engine !== 'none') ttsServerDown = false;
  refreshTts(t);
}

/** Fill engineInfo.tts from the server's tts block (or the browser voices when it has none). */
function refreshTts(serverTts) {
  const t = serverTts || lastServerTts || {};
  if (serverTts) lastServerTts = serverTts;
  const serverOk = engineInfo.server && !ttsServerDown && t.ready && t.engine && t.engine !== 'none';
  if (serverOk) {
    const v = t.voices || {};
    // Piper with a voice for the language = ready; espeak-ng (or Piper without that voice) = fallback.
    const q = (l) => (t.engine === 'piper' && v[l] ? 'ready' : 'fallback');
    Object.assign(engineInfo.tts, {
      kind: 'server', engine: t.engine, voices: { hi: v.hi || null, en: v.en || null }, hindi: q('hi'), english: q('en'),
    });
    return;
  }
  const hasSS = !!globalThis.speechSynthesis;
  const hi = pickVoice('hi');
  const en = pickVoice('en');
  Object.assign(engineInfo.tts, {
    kind: hasSS ? 'browser' : 'none',
    engine: hasSS ? 'speechSynthesis' : 'none',
    voices: { hi: hi ? hi.name : null, en: en ? en.name : null },
    hindi: hi ? 'fallback' : 'none',
    english: en ? 'fallback' : 'none',
  });
}

function applyNoServer(err) {
  engineInfo.server = false;
  engineInfo.version = null;
  const SR = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
  if (SR) {
    Object.assign(engineInfo.stt, { kind: 'browser', ready: true, loading: false, model: 'Web Speech API', error: null });
    engineInfo.online = true;
    engineInfo.banner = 'Web preview, fast mode: your voice goes over the internet to Google for recognition (Chrome’s built-in speech, free, no account). Private mode keeps it on this laptop';
    checkPrivatePossible();
  } else {
    Object.assign(engineInfo.stt, {
      kind: 'none', ready: false, loading: false, model: null,
      error: 'No server and no browser speech recognition (' + ((err && err.code) || 'no server') + ')',
    });
    engineInfo.online = false;
    engineInfo.banner = null;
  }
  refreshTts(null);
}

// ---------------------------------------------------------------- private mode (preview only)
// No Apni Kalam server (the static web preview): Chrome's speech is the default, because it is fast
// on every laptop. "Private mode" runs Whisper large-v3-turbo inside the browser on the laptop's own
// GPU (web/device-ear.js) and switches Chrome's Google recognizer off, so no audio leaves the
// laptop. It is accurate (12/12 maths lines on real exam clips) but slow on integrated GPUs (about
// 30 s a sentence on an Intel Iris Xe laptop chip, 2026-11-30), which is why the product runs its
// models on a local server instead. Turned on by the banner button (kept per browser) or ?ear=device.
const bannerDevice = 'Private mode: speech runs in this browser on your laptop (Whisper large-v3-turbo on WebGPU). Nothing is sent anywhere. Slow without a strong GPU (about 30 s a sentence on an Intel laptop chip)';
const PRIVATE_KEY = 'kalam.private_ear';
let deviceStarted = false;
function wantPrivate() {
  try {
    const q = new URLSearchParams(globalThis.location?.search || '').get('ear');
    if (q === 'device') return true;
    if (q === 'chrome') return false;
    return globalThis.localStorage?.getItem(PRIVATE_KEY) === '1';
  } catch { return false; }
}
/** Private mode on or off (the banner button). On: download (once) and switch to the on-device ear. */
export function setPrivateEar(on) {
  try { globalThis.localStorage?.setItem(PRIVATE_KEY, on ? '1' : '0'); } catch { /* private window */ }
  if (on) startDeviceEar();
  else if (engineInfo.stt.kind === 'device' || deviceStarted) globalThis.location?.reload();
}
async function checkPrivatePossible() {
  engineInfo.privatePossible = await deviceEarPossible();
  notify();
  if (engineInfo.privatePossible && wantPrivate()) startDeviceEar();
}
async function startDeviceEar() {
  if (deviceStarted || engineInfo.server) return;
  deviceStarted = true;
  if (!(await deviceEarPossible())) { deviceStarted = false; return; }
  const SRbanner = engineInfo.banner;
  onDeviceEar((i) => {
    if (engineInfo.server) return;
    if (i.state === 'loading') {
      const pct = Math.round((i.progress || 0) * 100);
      engineInfo.banner = `Private mode: downloading the speech model to this laptop, once (${i.totalMB ? `${i.loadedMB} of ${i.totalMB} MB` : 'starting'}${pct ? `, ${pct}%` : ''}). Until it is ready, Chrome’s speech (Google) is used`;
      Object.assign(engineInfo.stt, { device: 'loading' });
    } else if (i.state === 'ready') {
      Object.assign(engineInfo.stt, { kind: 'device', ready: true, loading: false, model: DEVICE_MODEL_LABEL, error: null, device: 'ready' });
      engineInfo.online = false;
      // Measured on this laptop (web/device-ear.js), with the GPU the browser actually gave us
      // (on Windows, Windows picks it: Chrome ignores the "fastest GPU" request there).
      const s = Math.max(1, Math.round((i.sentenceMs || 0) / 1000));
      const gpu = i.gpu ? `, GPU: ${i.gpu}` : '';
      engineInfo.stt.slow = !!i.sentenceMs && i.sentenceMs > 8000;
      engineInfo.banner = !i.sentenceMs ? bannerDevice + (i.gpu ? `. GPU in use: ${i.gpu}` : '')
        : engineInfo.stt.slow
          ? `Private mode is on: nothing is sent anywhere. But this laptop's GPU is slow for it: about ${s} s a sentence (measured just now${gpu}). For a quick try, use fast mode`
          : `Private mode: speech runs in this browser on your laptop (Whisper large-v3-turbo, WebGPU), about ${s} s a sentence here${gpu}. Nothing is sent anywhere`;
    } else if (i.state === 'failed') {
      Object.assign(engineInfo.stt, { device: 'failed' });
      engineInfo.banner = SRbanner;
      console.warn('[kalam] on-device ear failed, using Chrome speech:', i.error);
    }
    notify();
  });
  loadDeviceEar().catch(() => { /* reported through onDeviceEar */ });
}
const deviceOn = () => engineInfo.stt.kind === 'device' && engineInfo.stt.ready;

/** The device ear's text in the /api/stt result shape (no word timings or confidences). */
export function deviceResult(text, { durationSec = 0, lang = 'hi', ms = 0 } = {}) {
  const r = browserResult(text ? [{ at: 0, alts: [{ t: text, c: 0.9 }] }] : [], { durationSec, lang, ms });
  return { ...r, engine: 'device' };
}

function schedulePoll() {
  clearTimeout(pollTimer);
  pollTimer = null;
  const s = engineInfo.stt;
  const t = lastServerTts || {};
  // Also keep polling while Piper loads: until then the server reports espeak-ng as its voice.
  const waiting = engineInfo.server && ((!s.ready && !s.error) || t.loading || (!t.ready && t.engine && t.engine !== 'none'));
  if (!waiting || polls >= settings.maxPolls) return;
  polls++;
  pollTimer = setTimeout(() => { checkHealth({ force: true }).catch(() => {}); }, settings.pollMs);
  if (pollTimer && pollTimer.unref) pollTimer.unref(); // node: do not keep the process alive
}

/**
 * Ask /api/health which engines exist. Shared: repeated calls return the same promise unless
 * force is set. Keeps polling every 3 s while the ASR model loads. Resolves engineInfo.
 */
export function checkHealth({ force = false } = {}) {
  if (healthPromise && !force) return healthPromise;
  healthPromise = (async () => {
    let lastErr = null;
    // Two tries: a page served by our own server should never be mistaken for the live link.
    for (let attempt = 0; attempt < 2; attempt++) {
      try {
        const r = await fetchWithTimeout(api('/api/health'), { cache: 'no-store' }, settings.healthTimeoutMs);
        if (!r.ok) throw codeError('http_' + r.status);
        const h = await r.json();
        if (!h || h.ok !== true) throw codeError('bad_health');
        applyHealth(h);
        lastErr = null;
        break;
      } catch (e) {
        lastErr = e;
        // A 404 (static hosting) is a clear answer; only retry timeouts / network errors.
        if (e.code && e.code.startsWith('http_')) break;
      }
    }
    if (lastErr) {
      // Once the server has answered, a failed poll just keeps the last state.
      if (!engineInfo.server) applyNoServer(lastErr);
    }
    engineInfo.checked = true;
    if (globalThis.speechSynthesis) loadVoices(); // fills the browser-voice part when it arrives
    notify();
    schedulePoll();
    return engineInfo;
  })();
  return healthPromise;
}

/** Stop the background health polling (tests, or when leaving the page). */
export function stopHealthPolling() {
  clearTimeout(pollTimer);
  pollTimer = null;
}

// ---------------------------------------------------------------- pure text helpers

const DEVANAGARI = /[ऀ-ॿ꣠-ꣿ]/;
const LATIN = /[A-Za-z]/;

/**
 * Split mixed text into script runs: Devanagari -> 'hi', Latin -> 'en'. Digits and punctuation
 * stay with the run they are in (or the next one at the very start).
 * @returns {{lang: 'hi'|'en', text: string}[]}
 */
export function splitRuns(text, fallback = 'hi') {
  const runs = [];
  let cur = null;
  let prefix = '';
  for (const token of String(text || '').split(/(\s+)/)) {
    if (!token) continue;
    const lang = DEVANAGARI.test(token) ? 'hi' : LATIN.test(token) ? 'en' : null;
    if (!lang || (cur && cur.lang === lang)) {
      if (cur) cur.text += token;
      else prefix += token;
      continue;
    }
    cur = { lang, text: prefix + token };
    prefix = '';
    runs.push(cur);
  }
  if (!runs.length && prefix.trim()) runs.push({ lang: fallback, text: prefix });
  return runs.map((r) => ({ lang: r.lang, text: r.text.trim() })).filter((r) => r.text);
}

/** Split text into sentence-sized parts (browser voices cut off very long utterances). */
export function splitSentences(text, max = 180) {
  const parts = [];
  for (const sentence of String(text || '').split(/(?<=[.!?।॥])\s+/)) {
    let s = sentence.trim();
    while (s.length > max) {
      // Cut at the last comma or space before max.
      let cut = Math.max(s.lastIndexOf(',', max), s.lastIndexOf('،', max));
      if (cut < max / 3) cut = s.lastIndexOf(' ', max);
      if (cut < max / 3) cut = max;
      parts.push(s.slice(0, cut + 1).trim());
      s = s.slice(cut + 1).trim();
    }
    if (s) parts.push(s);
  }
  return parts;
}

const normWord = (w) => String(w).toLowerCase().replace(/[.,!?।॥"'“”‘’()]/g, '');

/**
 * Which words of the top transcript some alternative disagrees with (LCS alignment,
 * so one inserted word does not mark the rest of the sentence).
 * @param {string[]} top words of the best transcript
 * @param {string[][]} alts words of each alternative
 * @returns {boolean[]} true = unsure here
 */
export function unsureMask(top, alts) {
  const a = top.map(normWord);
  const mask = a.map(() => false);
  for (const alt of alts) {
    const b = alt.map(normWord);
    const n = a.length;
    const m = b.length;
    // L[i][j] = LCS length of a[i..] and b[j..]
    const L = Array.from({ length: n + 1 }, () => new Uint16Array(m + 1));
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) {
        L[i][j] = a[i] === b[j] ? L[i + 1][j + 1] + 1 : Math.max(L[i + 1][j], L[i][j + 1]);
      }
    }
    const matched = new Array(n).fill(false);
    let i = 0;
    let j = 0;
    while (i < n && j < m) {
      if (a[i] === b[j]) { matched[i] = true; i++; j++; } else if (L[i + 1][j] >= L[i][j + 1]) i++; else j++;
    }
    matched.forEach((ok, k) => { if (!ok) mask[k] = true; });
  }
  return mask;
}

const round = (x, d) => Math.round(x * 10 ** d) / 10 ** d;

/**
 * Turn Web Speech final results into the /api/stt result shape.
 * finals: [{at, alts: [{t: transcript, c: confidence}]}] (best alternative first).
 * Word p = the result's confidence (0.9 when Chrome reports 0 = unknown); words that an
 * alternative disagrees with get p <= 0.5, so markUnsure() puts "shayad" before them.
 * A confidence below 0.6 therefore marks the whole sentence. Times are evenly spread estimates.
 */
export function browserResult(finals, { durationSec = 0, lang = 'hi', ms = 0 } = {}) {
  const texts = [];
  const words = [];
  for (const f of finals || []) {
    const alts = (f.alts || []).filter((x) => x && typeof x.t === 'string');
    if (!alts.length) continue;
    const top = alts[0].t.trim().split(/\s+/).filter(Boolean);
    if (!top.length) continue;
    texts.push(alts[0].t.trim());
    const c = alts[0].c;
    const base = c > 0 && c <= 1 ? c : 0.9;
    const mask = unsureMask(top, alts.slice(1).map((x) => x.t.trim().split(/\s+/).filter(Boolean)));
    top.forEach((w, i) => words.push({ w, p: round(mask[i] ? Math.min(base, 0.5) : base, 3), start: 0, end: 0 }));
  }
  const n = words.length;
  words.forEach((w, i) => {
    w.start = round((durationSec * i) / n, 2);
    w.end = round((durationSec * (i + 1)) / n, 2);
  });
  const text = texts.join(' ');
  return {
    text, words, lang, duration: round(durationSec, 2), ms: Math.round(ms),
    dropped: !text, drop_reason: text ? null : 'no_speech',
    no_speech_prob: text ? 0 : 1, avg_logprob: 0,
    engine: 'browser', estimated_times: true,
  };
}

const num = (x, d) => (typeof x === 'number' && Number.isFinite(x) ? x : d);

/** Make sure a server STT answer has every field of the contract (text is never edited). */
export function normalizeResult(j, engine = 'server') {
  const words = Array.isArray(j && j.words)
    ? j.words.map((w) => ({ w: String(w.w ?? w.word ?? ''), p: num(w.p ?? w.probability, 1), start: num(w.start, 0), end: num(w.end, 0) }))
    : [];
  return {
    text: typeof (j && j.text) === 'string' ? j.text : '',
    words,
    lang: (j && j.lang) || null,
    duration: num(j && j.duration, 0),
    ms: num(j && j.ms, 0),
    dropped: !!(j && j.dropped),
    drop_reason: (j && j.drop_reason) ?? null,
    no_speech_prob: num(j && j.no_speech_prob, 0),
    avg_logprob: num(j && j.avg_logprob, 0),
    // The command double-check (server: short answers get a second listen with the command
    // vocabulary). It used to be dropped here, so the app never saw it (found 2026-11-28).
    ...(j && typeof j.alt_text === 'string' ? { alt_text: j.alt_text } : {}),
    // Exam-code digits (mode=digits): the server picks one of 0-9 / "undo", or null when unclear.
    ...(j && 'digit' in j ? { digit: j.digit, digit_p: num(j.digit_p, 0) } : {}),
    ...(j && 'code' in j ? { code: typeof j.code === 'string' ? j.code : null, code_p: num(j.code_p, 0),
      texts: j.texts && typeof j.texts === 'object' ? Object.values(j.texts).filter((s) => typeof s === 'string') : [] } : {}),
    engine,
  };
}

/** Wait before retry number `attempt` (1-based): 1 s, 2 s, 4 s, then 5 s. */
export function backoffDelay(attempt, base = 1000, max = 5000) {
  return Math.min(max, base * 2 ** Math.max(0, attempt - 1));
}

/** Seconds of audio in a 16 kHz mono PCM16 WAV. */
export function wavDuration(wav, sampleRate = 16000) {
  const bytes = wav ? (wav.byteLength ?? wav.size ?? 0) : 0;
  return Math.max(0, (bytes - 44) / (sampleRate * 2));
}

// ---------------------------------------------------------------- browser voices

let voices = [];
let voicesPromise = null;

/** Load the browser's speechSynthesis voices (Chrome fills the list late). */
export function loadVoices() {
  if (voicesPromise) return voicesPromise;
  const ss = globalThis.speechSynthesis;
  if (!ss) return (voicesPromise = Promise.resolve([]));
  voicesPromise = new Promise((resolve) => {
    const read = () => {
      voices = ss.getVoices() || [];
      refreshTts(null);
      notify();
      if (voices.length) resolve(voices);
    };
    if (ss.addEventListener) ss.addEventListener('voiceschanged', read);
    else ss.onvoiceschanged = read;
    read();
    setTimeout(() => resolve(voices), 2000);
  });
  return voicesPromise;
}

/**
 * Best voice for 'hi' or 'en' from a voice list: on-device voices first, then Indian ones
 * (en-IN for English), then the browser default. Null when there is none.
 */
export function pickVoice(lang, list = voices) {
  const want = lang === 'hi' ? /^hi([-_]|$)/i : /^en([-_]|$)/i;
  const cands = (list || []).filter((v) => want.test(v.lang || ''));
  if (!cands.length) return null;
  const score = (v) => (v.localService ? 2 : 0) + (/[-_]in$/i.test(v.lang) ? 1 : 0) + (v.default ? 0.5 : 0);
  return cands.slice().sort((x, y) => score(y) - score(x))[0];
}

const keepAlive = new Set(); // Chrome drops onend when an utterance object is garbage-collected

function sayOne(ss, text, lang, rate) {
  return new Promise((resolve) => {
    const u = new globalThis.SpeechSynthesisUtterance(text);
    const voice = pickVoice(lang);
    if (voice) { u.voice = voice; u.lang = voice.lang; } else u.lang = lang === 'en' ? 'en-IN' : 'hi-IN';
    u.rate = rate;
    keepAlive.add(u);
    let timer = null;
    const done = () => { clearTimeout(timer); keepAlive.delete(u); resolve(); };
    u.onend = done;
    u.onerror = done;
    timer = setTimeout(done, 3000 + (text.length * 120) / rate); // onend sometimes never comes
    ss.speak(u);
  });
}

/** Speak with speechSynthesis; resolves 'ended' | 'stopped' | 'failed' after the last part. */
async function speakBrowser(text, lang, rate, item) {
  const ss = globalThis.speechSynthesis;
  if (!ss || !globalThis.SpeechSynthesisUtterance) return 'failed';
  await loadVoices();
  let stopped = false;
  if (item) item.stop = () => { stopped = true; ss.cancel(); };
  if (ss.speaking || ss.pending) {
    ss.cancel();
    await sleep(60); // Chrome may drop a speak() issued right after cancel()
  }
  const runs = lang === 'auto' ? splitRuns(text) : [{ lang, text }];
  for (const run of runs) {
    for (const part of splitSentences(run.text)) {
      if (stopped || (item && item.stopped)) return 'stopped';
      await sayOne(ss, part, run.lang, rate);
    }
  }
  return stopped ? 'stopped' : 'ended';
}

// ---------------------------------------------------------------- server STT

/**
 * POST a 16 kHz mono WAV to /api/stt. While the model loads (503 asr_loading) it waits and
 * retries (1 s, 2 s, 4 s, 5 s ...) up to maxWaitMs, calling onWait({reason, attempt, delayMs,
 * waitedMs}) before each wait so the caller can say "please wait". Network errors are retried
 * 3 times. Errors thrown carry .code: asr_loading | network | timeout | aborted | http_<status>.
 */
export async function serverTranscribe(wav, o = {}) {
  const { lang = 'hi', mode = 'answer', prompt = '', onWait, signal, maxWaitMs = 180000, backoffMs = 1000 } = o;
  // A key-mode sentence can be minutes long (think-pauses, several parts): allow 3 s per second of audio.
  const timeoutMs = o.timeoutMs ?? Math.max(90000, wavDuration(wav) * 3000);
  const qs = new URLSearchParams({ lang, mode });
  if (prompt) qs.set('prompt', prompt);
  if (o.math) qs.set('math', '1');            // a maths paper (server: turbo + maths vocabulary)
  // The app's own last spoken line: the server drops a transcript that only repeats it (echo).
  if (o.echo) qs.set('echo', String(o.echo).slice(0, 300));
  const url = api('/api/stt') + '?' + qs.toString();
  const body = typeof Blob !== 'undefined' && wav instanceof Blob ? wav : new Blob([wav], { type: 'audio/wav' });
  const t0 = Date.now();
  let loadingTries = 0;
  let netTries = 0;
  for (;;) {
    let r;
    try {
      r = await fetchWithTimeout(url, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body }, timeoutMs, signal);
    } catch (e) {
      if (e.code === 'aborted' || e.code === 'timeout') throw e;
      if (++netTries > 3) throw e;
      if (onWait) onWait({ reason: 'network', attempt: netTries, delayMs: backoffDelay(netTries, backoffMs), waitedMs: Date.now() - t0 });
      await sleep(backoffDelay(netTries, backoffMs), signal);
      continue;
    }
    if (r.ok) {
      const result = normalizeResult(await r.json(), 'server');
      if (!engineInfo.stt.ready && engineInfo.stt.kind === 'server') {
        Object.assign(engineInfo.stt, { ready: true, loading: false, error: null });
        notify();
      }
      return result;
    }
    let err = null;
    try { err = await r.json(); } catch { /* not JSON */ }
    if (r.status === 503 && err && err.error === 'asr_loading') {
      loadingTries++;
      const waitedMs = Date.now() - t0;
      if (waitedMs >= maxWaitMs) throw codeError('asr_loading', 'The offline ear is still loading');
      if (engineInfo.stt.kind === 'server' && (engineInfo.stt.ready || !engineInfo.stt.loading)) {
        Object.assign(engineInfo.stt, { ready: false, loading: true });
        notify();
        schedulePoll();
      }
      const delayMs = Math.min(backoffDelay(loadingTries, backoffMs), Math.max(0, maxWaitMs - waitedMs));
      if (onWait) onWait({ reason: 'asr_loading', attempt: loadingTries, delayMs, waitedMs });
      await sleep(delayMs, signal);
      continue;
    }
    throw codeError('http_' + r.status, (err && (err.error || err.detail)) || r.statusText || 'STT failed');
  }
}

// ---------------------------------------------------------------- browser STT (Web Speech API)

/**
 * Chrome speech recognition that follows the app's mic: it runs while audio.js is listening
 * and not gated (attach(audio)), is aborted when our own playback starts (echo), and is
 * stopped gracefully when the VAD ends an utterance so the last words become final.
 */
function createRecognizer(onError) {
  const SR = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
  if (!SR) return null;
  let rec = null;
  let want = false;
  let stopping = false;
  let lang = 'hi';
  let finals = [];
  let waiters = [];
  let restartTimer = null;
  let errors = 0;

  const bcp = (l) => (l === 'en' ? 'en-IN' : 'hi-IN');

  function start() {
    if (rec || !want) return;
    const r = new SR();
    r.lang = bcp(lang);
    r.continuous = true;
    r.interimResults = true;
    r.maxAlternatives = 3;
    const seen = new Set();
    r.onresult = (e) => {
      errors = 0;
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const res = e.results[i];
        if (!res.isFinal || seen.has(i)) continue;
        seen.add(i);
        const alts = [];
        for (let k = 0; k < res.length; k++) alts.push({ t: res[k].transcript, c: res[k].confidence });
        finals.push({ at: Date.now(), alts });
      }
    };
    r.onerror = (e) => {
      if (e.error === 'no-speech' || e.error === 'aborted') return; // normal; onend restarts
      if (e.error === 'not-allowed' || e.error === 'service-not-allowed' || e.error === 'audio-capture') want = false;
      else errors++;
      onError(e.error);
    };
    r.onend = () => {
      rec = null;
      stopping = false;
      waiters.splice(0).forEach((f) => f());
      if (want) {
        clearTimeout(restartTimer);
        // Restart 300 ms after the last end; slower after errors (e.g. network).
        restartTimer = setTimeout(start, errors ? Math.min(3000 * errors, 10000) : 300);
      }
    };
    try {
      r.start();
      rec = r;
    } catch {
      rec = null;
    }
  }

  return {
    setLang(l) {
      if (l && l !== lang) {
        lang = l;
        if (rec && !stopping) { try { rec.abort(); } catch { /* ended */ } } // restarts in the new language
      }
    },
    open() {
      want = true;
      clearTimeout(restartTimer);
      start(); // if a stopping session is still ending, onend restarts it
    },
    close(graceful) {
      want = false;
      clearTimeout(restartTimer);
      if (!rec) return;
      try {
        if (graceful) { stopping = true; rec.stop(); } else rec.abort();
      } catch { /* already ended */ }
    },
    /** Wait (up to maxMs) for a stopping session to deliver its final result. */
    settle(maxMs = 3000) {
      return new Promise((resolve) => {
        if (!rec || !stopping) return resolve();
        waiters.push(resolve);
        setTimeout(resolve, maxMs);
      });
    },
    /** Final results received since `since` (ms epoch); clears the list. */
    take(since = 0) {
      const out = finals.filter((f) => f.at >= since);
      finals = [];
      return out;
    },
    get running() { return !!rec; },
  };
}

// ---------------------------------------------------------------- public factories

/**
 * createSTT(prefer = 'auto' | 'server' | 'browser') -> stt
 *   stt.ready                     Promise of the kind chosen ('server' | 'browser' | 'none')
 *   stt.kind                      the kind (after ready)
 *   stt.attach(audio)             needed for the browser engine (follows the mic); harmless otherwise
 *   stt.setLang('hi' | 'en')
 *   stt.transcribe(clipOrWav, {lang, mode, prompt, onWait, signal}) -> Promise<result>
 *       clipOrWav: the clip from audio's onUtterance, or a WAV ArrayBuffer / Blob. A key-mode
 *       sentence (reason 'send') is one combined WAV; the browser ear takes every final result
 *       since clip.startedAt (the start of the turn), so all its parts come back as one text.
 *       result = /api/stt shape {text, words:[{w,p,start,end}], lang, duration, ms, dropped,
 *                drop_reason, no_speech_prob, avg_logprob} + engine.
 *   stt.cancel()                  abort a request in flight
 */
export function createSTT(prefer = 'auto') {
  let kind = 'none';
  let lang = 'hi';
  let recognizer = null;
  let audio = null;
  let offMic = null;
  let inflight = null;
  let warnedAttach = false;

  const onRecError = (code) => {
    engineInfo.stt.error = code;
    notify();
  };

  const ready = checkHealth().then(() => {
    const SR = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
    if (prefer === 'server') kind = engineInfo.server ? 'server' : 'none';
    else if (prefer === 'browser') kind = SR ? 'browser' : 'none';
    else kind = engineInfo.server ? 'server' : SR ? 'browser' : 'none';
    if (kind === 'browser') {
      recognizer = createRecognizer(onRecError);
      recognizer.setLang(lang);
      if (audio && audio.state && audio.state.micOpen) recognizer.open();
    }
    return kind;
  });

  const stt = {
    ready,
    get kind() { return deviceOn() ? 'device' : kind; },
    attach(a) {
      if (offMic) offMic();
      audio = a;
      offMic = a.on('mic', (open, reason, listenOpts) => {
        if (listenOpts && listenOpts.lang) stt.setLang(listenOpts.lang); // audio.listen({mode, lang})
        if (!recognizer) return;
        if (deviceOn()) { recognizer.close(false); return; }   // on-device ear: nothing goes to Google
        if (open) recognizer.open();
        // Utterance over, a key-mode think-pause, or the hold tone of a key-mode press: stop
        // politely so her last words become final (they stay in the list for the combined
        // send). Speech playback / mute: abort.
        else recognizer.close(reason === 'utterance' || reason === 'paused' || (reason === 'gated' && listenOpts && listenOpts.end === 'key'));
      });
      return stt;
    },
    setLang(l) {
      lang = l === 'en' ? 'en' : 'hi';
      if (recognizer) recognizer.setLang(lang);
    },
    async transcribe(input, o = {}) {
      const k = await ready;
      const clip = input && input.wav ? input : o.clip || null;
      const wav = clip ? clip.wav : input;
      if (o.lang) stt.setLang(o.lang);
      if (k === 'server') {
        const ctl = new AbortController();
        inflight = ctl;
        if (o.signal) o.signal.addEventListener('abort', () => ctl.abort(), { once: true });
        try {
          return await serverTranscribe(wav, { ...o, lang, signal: ctl.signal });
        } finally {
          if (inflight === ctl) inflight = null;
        }
      }
      if (deviceOn()) {
        const t0 = now();
        const buf = typeof Blob !== 'undefined' && wav instanceof Blob ? await wav.arrayBuffer() : wav;
        const durationSec = clip && clip.ms ? clip.ms / 1000 : wavDuration(buf);
        const r = await deviceTranscribe(buf, { lang });
        return deviceResult(r.text, { durationSec, lang, ms: now() - t0 });
      }
      if (k === 'browser') {
        if (!audio && !warnedAttach) {
          warnedAttach = true;
          console.warn('engines: browser STT needs stt.attach(audio) to follow the mic');
        }
        const t0 = now();
        await recognizer.settle(3000);
        const since = clip && clip.startedAt ? clip.startedAt - 500 : 0;
        const durationSec = clip && clip.ms ? clip.ms / 1000 : wavDuration(wav);
        return browserResult(recognizer.take(since), { durationSec, lang, ms: now() - t0 });
      }
      throw codeError('stt_unavailable', 'No speech recognition available');
    },
    cancel() {
      if (inflight) inflight.abort();
    },
  };
  return stt;
}

/**
 * createTTS(prefer = 'auto' | 'server' | 'browser') -> tts
 *   tts.attach(audio)          REQUIRED for server speech: it plays through audio.playWav's queue,
 *                              so the echo gate knows the exact end (browser speech uses it too)
 *   tts.speak(text, {lang: 'auto'|'hi'|'en'}) -> Promise<'ended'|'stopped'|'failed'> at the end
 *                              of the sound. 'auto' sends Devanagari to the Hindi voice and Latin
 *                              to the English one.
 *   tts.stop()                 stop speaking now (and anything queued after it)
 *   tts.prefetch([texts], lang) warm the cache (e.g. the fixed prompts)
 *   tts.setRate(0.8..1.4)      speaking speed (browser voices, and sent to /api/tts as rate)
 */
export function createTTS(prefer = 'auto') {
  let audio = null;
  let rate = 1;
  const cache = new Map(); // lang + text -> Promise<ArrayBuffer>
  const CACHE_MAX = 80;

  const ready = checkHealth().then(() => kindNow());

  function kindNow() {
    const serverOk = engineInfo.server && !ttsServerDown && engineInfo.tts.kind === 'server';
    if (prefer === 'browser') return globalThis.speechSynthesis ? 'browser' : 'none';
    if (serverOk) return 'server';
    if (prefer === 'server') return 'none';
    return globalThis.speechSynthesis ? 'browser' : 'none';
  }

  function fetchTts(text, lang) {
    // "dheere bolo" / "tez bolo": the server renders Piper at that speed (rate only sent when not 1).
    const r1 = Math.round(rate * 100) / 100;
    const key = lang + '\n' + r1 + '\n' + text;
    if (cache.has(key)) {
      const p = cache.get(key);
      cache.delete(key); // move to the end (least recently used goes first)
      cache.set(key, p);
      return p;
    }
    const payload = r1 === 1 ? { text, lang } : { text, lang, rate: r1 };
    const p = (async () => {
      const r = await fetchWithTimeout(api('/api/tts'), {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload),
      }, 30000);
      if (!r.ok) {
        let err = null;
        try { err = await r.json(); } catch { /* not JSON */ }
        throw codeError(r.status === 503 && err && err.error === 'tts_unavailable' ? 'tts_unavailable' : 'http_' + r.status);
      }
      return r.arrayBuffer();
    })();
    p.catch(() => cache.delete(key));
    cache.set(key, p);
    while (cache.size > CACHE_MAX) cache.delete(cache.keys().next().value);
    return p;
  }

  async function run(text, lang, item, tools) {
    if (kindNow() === 'server' && tools) {
      try {
        const ab = await fetchTts(text, lang);
        if (item.stopped) return 'stopped';
        return await tools.playBuffer(ab, {});
      } catch (e) {
        if (e.code === 'tts_unavailable') {
          ttsServerDown = true;
          refreshTts(null);
          notify();
        }
        if (item.stopped) return 'stopped';
        console.warn('server TTS failed, using the browser voice:', e.code || e.message);
      }
    }
    return speakBrowser(text, lang, rate, item);
  }

  const tts = {
    ready,
    get kind() { return kindNow(); },
    attach(a) {
      audio = a;
      return tts;
    },
    async speak(text, o = {}) {
      await ready;
      const lang = o.lang || 'auto';
      if (!text || !String(text).trim()) return 'ended';
      if (audio) return audio.enqueue((item, tools) => run(String(text), lang, item, tools));
      if (kindNow() === 'server') throw codeError('tts_not_attached', 'Call tts.attach(audio) before speaking');
      return run(String(text), lang, { stopped: false }, null);
    },
    stop() {
      if (audio) audio.stopPlayback();
      if (globalThis.speechSynthesis) globalThis.speechSynthesis.cancel();
    },
    async prefetch(texts, lang = 'auto') {
      await ready;
      if (kindNow() !== 'server') return;
      for (const t of texts || []) {
        if (t && String(t).trim()) await fetchTts(String(t), lang).catch(() => {});
      }
    },
    setRate(r) {
      rate = Math.min(1.4, Math.max(0.8, Number(r) || 1));
    },
    get rate() { return rate; },
  };
  return tts;
}

/** Convenience: both engines, attached to an audio object from createAudio(). */
export async function createEngines(audio, prefer = 'auto') {
  const stt = createSTT(prefer);
  const tts = createTTS(prefer);
  if (audio) {
    stt.attach(audio);
    tts.attach(audio);
  }
  await Promise.all([stt.ready, tts.ready]);
  return { stt, tts, info: engineInfo };
}
