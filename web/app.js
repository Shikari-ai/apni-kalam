// Apni Kalam: the page. DOM + wiring between the pure state machine (core.js), capture and
// playback (audio.js), the speech engines (engines.js) and the server's session API.
// Nothing here edits her words: what the ear returns goes to core.js and to the log unchanged.

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const DEBUG = params.has('debug') && params.get('debug') !== '0';
const QUIET = DEBUG && params.get('quiet') === '1';   // debug only: no sound, speech "ends" at once

const SAMPLE_PAPERS = ['science-hi', 'english', 'mixed-hinglish'];   // fallback when there is no /api/papers
const TICK_MS = 250;              // how often time goes into the machine
const CALIBRATE_MS = 3000;        // "teen second chup rahiye"
const WORK_TICK_MS = 900;         // soft tick while the ear is transcribing
const STT_WAIT_MS = 180000;       // keep retrying while the model is still loading (503)
// One-key turns (docs/ONE_KEY_SPEC.md)
const KEY_REPLY_END_MS = 1000;    // key mode: "sahi hai" / "galat" ends after ~1 s of quiet
const CMD_SEGMENT_MS = 2500;      // key mode: speech up to this long is checked for "Kalam, ruko / likho"
const MIN_SEND_MS = 300;          // key mode: a sent sentence shorter than this holds nothing to write
// One-key v2 (docs/ONE_KEY_V2.md)
const SPEECH_TAIL_MS = 500;       // auto-send: the sentence ends this long after her last speech
const AUTO_SEND_DEFAULT_S = 15;   // setup "Auto-send after silence" (Off / 10 / 15 / 20 / 30 s)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const prefs = {   // per-browser conveniences only (last name, paper, minutes); never exam data
  get(k, d) { try { const v = localStorage.getItem('kalam.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('kalam.' + k, JSON.stringify(v)); } catch { /* private mode */ } },
};

function httpError(r) { const e = new Error(`HTTP ${r.status} ${r.url}`); e.status = r.status; return e; }
async function getJSON(url) {
  const r = await fetch(url, { cache: 'no-store' });
  if (!r.ok) throw httpError(r);
  return r.json();
}
async function postJSON(url, body) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
  if (!r.ok) throw httpError(r);
  return r.json();
}

// ---------------------------------------------------------------------------------------------
// Modules. Loaded dynamically so the setup screen still works if one of them is missing or broken.
// ---------------------------------------------------------------------------------------------
const mods = {};
const modErrors = {};
async function loadModules() {
  const want = { core: './core.js', lang: './lang.js', audio: './audio.js', engines: './engines.js' };
  await Promise.all(Object.entries(want).map(async ([name, path]) => {
    try { mods[name] = await import(path); } catch (e) {
      modErrors[name] = e?.message || String(e);
      console.error(`[kalam] ${path} failed to load`, e);
    }
  }));
}

// ---------------------------------------------------------------------------------------------
// Engines (engines.js) with small fallbacks straight to the server API.
// ---------------------------------------------------------------------------------------------
let stt = null;    // speech-to-text engine from engines.js
let tts = null;    // text-to-speech engine from engines.js
let audio = null;  // capture/playback from audio.js (created on first mic use)

// Engines check /api/health themselves (server when it answers, browser speech otherwise).
function initEngines() {
  const E = mods.engines;
  if (!E) { pollHealth(); return; }   // engines.js missing: read the health endpoint ourselves
  try {
    stt = E.createSTT('auto');
    tts = E.createTTS('auto');
    if (audio) { stt.attach(audio); tts.attach(audio); }
    E.onEngineChange(() => renderPills());
  } catch (e) { console.error('[kalam] engines failed', e); stt = tts = null; pollHealth(); }
}
const sttIsBrowser = () => mods.engines?.engineInfo?.stt?.kind === 'browser';

function normalizeStt(r) {
  r = r || {};
  return {
    text: typeof r.text === 'string' ? r.text : '',
    words: Array.isArray(r.words) ? r.words : [],
    lang: r.lang, duration: r.duration, ms: r.ms,
    dropped: !!r.dropped, drop_reason: r.drop_reason ?? null,
    no_speech_prob: r.no_speech_prob, avg_logprob: r.avg_logprob,
    // Second listen with the command vocabulary (short answers only): used to spot
    // "Kalam, ..." commands, never written into her answer.
    alt: typeof r.alt_text === 'string' ? r.alt_text : '',
  };
}

// The app's last spoken line, so the ear can drop it if the mic caught our own voice.
let lastSpoken = '';

// The current question's text, given to the ear as a hint while she answers it, so subject
// words ("प्रकाश संश्लेषण", "chlorophyll") are spelled right. It only steers how sounds are
// heard; her words are never added to or changed (measured: eval/bench_answers.py).
function questionHint() {
  const q = S()?.q;
  const item = exam?.paper?.questions?.[(q || 1) - 1];
  const text = typeof item === 'string' ? item : (item?.text || '');
  return String(text).slice(0, 300);
}

// Safety guard for the command-vocabulary listen: only a transcript whose FIRST word is
// already roughly "Kalam" (K-sound first, at most two sound classes off K-L-M, e.g.
// "Kanan", "कोलम") may be read as a command. A real answer ("चार कक्ष") never becomes one.
function roughlyKalam(text) {
  const L = mods.lang;
  if (!text || !L?.tokens || !L?.soundSkeleton || !L?.editDistance) return false;
  const first = L.tokens(text)[0] || '';
  const s = L.soundSkeleton(first);
  return s.length >= 2 && s[0] === 'K' && L.editDistance(s, 'KLM') <= 2;
}

const ORDINARY_FIRST = new Set(['the', 'a', 'an', 'this', 'that', 'these', 'those', 'it', 'its', 'is', 'my', 'our',
  'your', 'his', 'her', 'their', 'in', 'on', 'at', 'of', 'to', 'and', 'so', 'i', 'we', 'he', 'she', 'they', 'there',
  'what', 'when', 'where', 'why', 'how', 'yes', 'no', 'यह', 'ये', 'वह', 'वो', 'मेरा', 'मेरी', 'मेरे', 'मैं', 'हम',
  'इस', 'उस', 'और', 'तो', 'क्या', 'जब', 'अगर', 'पानी', 'पौधे']);

// Second safety rule: the first listen garbled only the wake word ("Tell them, next question")
// but the rest already says the SAME command the command-vocabulary listen heard. Short
// phrases only (a real answer is longer and carries no command words after its first word).
function sameCommandAfterWake(text, altCmd) {
  const L = mods.lang;
  if (!text || !altCmd || !L?.tokens || !L?.parseCommand) return false;
  const words = L.tokens(text);
  if (words.length < 2 || words.length > 5) return false;
  // an ordinary sentence start is never a garbled "Kalam" ("The next question is hard")
  if (ORDINARY_FIRST.has(words[0])) return false;
  for (const skip of [1, 2]) {   // the wake word may come out as one or two words
    const c = L.parseCommand('kalam ' + words.slice(skip).join(' '));
    if (c && c.cmd !== 'unknown' && c.cmd === altCmd.cmd) return true;
  }
  return false;
}

// The ear. input = the clip from audio.js (or a WAV); mode = answer | reply | command.
async function transcribe(input, mode, lang, onWait, prompt = '') {
  lang = lang || exam?.lang || 'hi';
  if (stt) return normalizeStt(await stt.transcribe(input, { lang, mode, onWait, echo: lastSpoken, prompt }));
  const wav = input?.wav || input;
  const q = new URLSearchParams({ lang, mode });
  if (lastSpoken) q.set('echo', lastSpoken.slice(0, 300));
  if (prompt) q.set('prompt', prompt);
  const until = Date.now() + STT_WAIT_MS;
  for (;;) {
    const r = await fetch('/api/stt?' + q, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav });
    if (r.status === 503 && Date.now() < until) { onWait?.(); await sleep(2000); continue; }   // model still loading
    if (!r.ok) throw httpError(r);
    return normalizeStt(await r.json());
  }
}

// Interrupts (Space, Esc) end the current speech promise early.
let interruptSpeechNow = null;
function raceInterrupt(p) {
  return Promise.race([Promise.resolve(p), new Promise((res) => { interruptSpeechNow = res; })]);
}
async function asArrayBuffer(x) {
  if (x instanceof ArrayBuffer) return x;
  if (x instanceof Blob) return x.arrayBuffer();
  if (ArrayBuffer.isView(x)) return x.buffer.slice(x.byteOffset, x.byteOffset + x.byteLength);
  return null;
}

// Play a WAV. Through audio.js when we have it (its echo gate then knows the exact end).
let htmlAudio = null;
async function playAudio(data) {
  const buf = await asArrayBuffer(data);
  if (!buf) return;
  const a = audioObj();
  if (a?.playWav) return a.playWav(buf);
  const url = URL.createObjectURL(new Blob([buf], { type: 'audio/wav' }));
  try {
    await new Promise((res) => {
      htmlAudio = new Audio(url);
      htmlAudio.onended = htmlAudio.onerror = () => res();
      htmlAudio.play().catch(() => res());
    });
  } finally { URL.revokeObjectURL(url); htmlAudio = null; }
}

// Last resort voice: the browser's own (local voices only are fine offline).
function browserSpeak(text, lang) {
  return new Promise((res) => {
    if (!('speechSynthesis' in window)) return res();
    const u = new SpeechSynthesisUtterance(text);
    u.lang = /[ऀ-ॿ]/.test(text) || lang === 'hi' ? 'hi-IN' : 'en-IN';
    u.onend = u.onerror = () => res();
    speechSynthesis.speak(u);
  });
}

// The voice. 'auto' sends Devanagari runs to the Hindi voice and Latin runs to the English one.
async function ttsSpeak(text, lang) {
  if (tts) {
    const a = audioObj();
    if (a) tts.attach(a);   // server speech plays through audio.js so the echo gate knows its end
    await raceInterrupt(tts.speak(text, { lang: 'auto' }));
    return;
  }
  // No engines.js: ask the server directly, then the browser.
  try {
    const r = await fetch('/api/tts', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ text, lang: 'auto' }) });
    if (r.ok) { await raceInterrupt(playAudio(await r.arrayBuffer())); return; }
  } catch { /* fall through */ }
  await raceInterrupt(browserSpeak(text, lang));
}

function stopAllPlayback() {
  try { audio?.stopPlayback?.(); } catch { /* ignore */ }
  for (const fn of ['stop', 'cancel']) {
    if (typeof tts?.[fn] === 'function') { try { tts[fn](); } catch { /* ignore */ } break; }
  }
  try { if ('speechSynthesis' in window) speechSynthesis.cancel(); } catch { /* ignore */ }
  try { htmlAudio?.pause(); } catch { /* ignore */ }
}

async function beep(kind) {
  const a = audioObj();
  if (QUIET || !a?.beep) return;
  try { await a.beep(kind); } catch (e) { console.warn('[kalam] beep failed', e); }
}

// audio.js hands onUtterance a clip {wav: ArrayBuffer (16 kHz mono PCM16), samples, ms, mode, ...}.
async function toWav(p) {
  if (!p) return null;
  if (p instanceof ArrayBuffer || p instanceof Blob) return asArrayBuffer(p);
  if (p.wav) return asArrayBuffer(p.wav);
  if (p.samples instanceof Float32Array && mods.audio?.encodeWav) return mods.audio.encodeWav(p.samples, 16000);
  return null;
}

// ---------------------------------------------------------------------------------------------
// Audio (audio.js): one object for capture, VAD, echo gate, playback and earcons.
// ---------------------------------------------------------------------------------------------
const lvl = { db: -100, floor: null, noisy: false };
let micOpen = false;      // audio.js says the mic is armed and not gated (shown as LISTENING)

// The playback side only (no mic permission): enough for "Test voice" and the exam's voice.
function audioObj() {
  if (audio) return audio;
  const make = mods.audio?.createAudio;
  if (typeof make !== 'function') return null;
  audio = make({
    onUtterance: (clip) => onUtterance(clip),
    onLevel: (level, info) => onLevel(level, info),
    onSilence: (ms, info) => onSilence(ms, info),
    onNoisy: (noisy) => { lvl.noisy = !!noisy; meterSoon(); },
    onError: (err) => onAudioError(err),
  });
  audio.on?.('mic', (open) => { micOpen = !!open; renderSoon(); });
  audio.on?.('segment', (clip) => onSegmentClip(clip));   // key mode: maybe "Kalam, ruko / likho"
  audio.on?.('turnfull', () => { if (machine && !finished) feed({ type: 'turn_full', now: vnow() }); });
  stt?.attach(audio);   // the browser ear (live link) follows the mic through this
  tts?.attach(audio);
  return audio;
}

// Capture too: asks for the microphone. Call from a click (it also unlocks playback).
async function ensureMic() {
  const a = audioObj();
  if (!a) throw new Error('audio.js did not load' + (modErrors.audio ? ': ' + modErrors.audio : ''));
  await a.unlock?.();
  await a.init();
  return a;
}

function onLevel(level, info) {
  const db = typeof info?.db === 'number' ? info.db : typeof level === 'number' ? 20 * Math.log10(Math.max(level, 1e-5)) : null;
  if (db == null || !Number.isFinite(db)) return;
  lvl.db = Math.max(-100, db);
  if (typeof info?.floorDb === 'number') lvl.floor = info.floorDb;
  if (typeof info?.noisy === 'boolean') lvl.noisy = info.noisy;
  meterSoon();
}

// audio.js reports quiet time while it waits for speech; the machine decides what it means.
// Key mode: info.heard / speechMs = how much speech her sentence holds, quietMs = her quiet since
// her last speech in it (the reminder at 8 s and the auto-send guard run on these).
function onSilence(ms, info) {
  if (!machine || finished || !listening || transcribing || stateName() === 'PAUSED') return;
  if (listening.key && gesture?.busy) return;   // she is pressing the key right now: she is here
  feed(listening.key
    ? { type: 'silence', ms, heard: !!info?.heard, speechMs: info?.speechMs, quietMs: info?.quietMs }
    : { type: 'silence', ms });
}

function onAudioError(err) {
  const code = err?.code || '';
  console.warn('[kalam] audio:', code, err?.message);
  if (code === 'audio_locked') { note('warn', 'Sound is blocked by the browser: click anywhere on the page once.'); return; }
  if (['mic_lost', 'mic_denied', 'mic_missing', 'mic_error'].includes(code) && exam && !finished && !noMic) {
    // "Mic nahi mil raha, invigilator ko bulaiye": stop the clock until someone fixes it.
    if (stateName() !== 'PAUSED') togglePause('mic');
    $('paused-msg').textContent = `Microphone problem (${code}). Fix the mic, then Resume.`;
    logEvent('mic_error', { code, message: err?.message || '', t: examSeconds() });
  }
}

let meterQueued = false;
function meterSoon() {
  if (meterQueued) return;
  meterQueued = true;
  requestAnimationFrame(() => {
    meterQueued = false;
    const pct = (db) => Math.max(0, Math.min(100, ((db + 60) / 60) * 100));
    const m = $('meter');
    if (m && !$('setup').hidden) {
      $('meter-fill').style.width = pct(lvl.db) + '%';
      m.setAttribute('aria-valuenow', String(Math.round(lvl.db)));
      if (lvl.floor != null) { $('meter-floor').hidden = false; $('meter-floor').style.left = pct(lvl.floor) + '%'; }
    }
    if (exam) $('noise').hidden = !lvl.noisy;
  });
}

// ---------------------------------------------------------------------------------------------
// 1. Setup screen
// ---------------------------------------------------------------------------------------------
let health = null;
let healthFails = 0;
let papers = [];

async function pollHealth() {
  try { health = await getJSON('/api/health'); healthFails = 0; } catch { health = null; healthFails++; }
  renderPills();
  const wait = health ? (health.asr?.ready && health.tts?.ready ? 15000 : 2000) : (healthFails > 3 ? 10000 : 2000);
  setTimeout(pollHealth, wait);
}

function setPill(id, tone, text, title) {
  const el = $(id);
  el.dataset.tone = tone;
  el.querySelector('.txt').textContent = text;
  el.title = title || '';
}

function renderPills() {
  const E = mods.engines;
  if (E?.statusPills && E.engineInfo?.checked) {
    const info = E.engineInfo;
    for (const p of E.statusPills(info, $('lang').value)) {
      // 'wait' blinks; only loading really waits, a fallback is a steady amber.
      const tone = p.state === 'wait' && !/loading|checking/i.test(p.text) ? 'warn' : p.state;
      setPill({ ear: 'pill-ear', voice: 'pill-voice', internet: 'pill-net' }[p.id], tone, p.text, p.title);
    }
    $('banner').hidden = !info.banner;
    if (info.banner) $('banner').textContent = info.banner + '. The offline build (docker compose up) sends nothing anywhere.';
    const s = info.stt, t = info.tts;
    const bits = [
      `Ear: ${esc(s.model || s.kind)}${s.loading ? ' (loading)' : ''}`,
      `Voice: ${esc(t.engine)} (hi: ${esc(t.voices?.hi || 'none')}, en: ${esc(t.voices?.en || 'none')})`,
    ];
    if (info.version) bits.push(`Server ${esc(info.version)}`);
    if (s.error) bits.push(`<span class="err">Ear: ${esc(s.error)}</span>`);
    for (const [name, err] of Object.entries(modErrors)) bits.push(`<span class="err">${esc(name)}.js: ${esc(err)}</span>`);
    $('engine-info').innerHTML = bits.join(' · ');
    return;
  }
  // Without engines.js: straight from /api/health.
  if (health) {
    const a = health.asr || {};
    if (a.ready) setPill('pill-ear', 'ok', 'Offline ear: ready', a.model || '');
    else if (a.error) setPill('pill-ear', 'bad', 'Offline ear: error', a.error);
    else setPill('pill-ear', 'wait', 'Offline ear: loading');
    const t = health.tts || {};
    if (t.ready && t.engine === 'piper' && t.voices?.hi) setPill('pill-voice', 'ok', 'Voice: Hindi ready', t.voices.hi);
    else if (t.ready && t.engine && t.engine !== 'none') setPill('pill-voice', 'warn', `Voice: Hindi fallback (${t.engine})`);
    else setPill('pill-voice', 'warn', 'Voice: fallback (browser voice)');
    setPill('pill-net', 'ok', 'Internet: not needed');
  } else if (healthFails > 0) {
    const online = sttIsBrowser();
    setPill('pill-ear', online ? 'warn' : 'bad', online ? 'Ear: browser (online demo)' : 'Offline ear: no server');
    setPill('pill-voice', 'warn', 'Voice: browser fallback');
    setPill('pill-net', 'warn', 'Internet: needed (online demo)');
  }
  $('banner').hidden = !sttIsBrowser();

  const bits = [];
  if (health) {
    const a = health.asr || {}, t = health.tts || {};
    bits.push(`Ear model: ${esc(a.model || 'none')}${a.loading ? ' (loading)' : ''}`);
    bits.push(`Voice engine: ${esc(t.engine || 'none')} (hi: ${esc(t.voices?.hi || 'none')}, en: ${esc(t.voices?.en || 'none')})`);
    bits.push(`Server ${esc(health.version || '?')}`);
    if (a.error) bits.push(`<span class="err">Ear error: ${esc(a.error)}</span>`);
  }
  for (const [name, err] of Object.entries(modErrors)) bits.push(`<span class="err">${esc(name)}.js: ${esc(err)}</span>`);
  $('engine-info').innerHTML = bits.join(' · ');
}

async function loadPapers() {
  let list = [];
  try { const r = await getJSON('/api/papers'); list = Array.isArray(r) ? r : (r?.papers || []); } catch { /* no server */ }
  if (!list.length) {   // static hosting: read the bundled sample papers directly
    for (const id of SAMPLE_PAPERS) {
      try { const p = await getJSON(`papers/${id}.json`); list.push({ ...p, id: p.id || id }); } catch { /* skip */ }
    }
  }
  papers = list.filter((p) => p && p.id && Array.isArray(p.questions) && p.questions.length);
  const sel = $('paper');
  sel.innerHTML = '';
  if (!papers.length) { sel.innerHTML = '<option value="">No papers found</option>'; return; }
  for (const p of papers) {
    const o = document.createElement('option');
    o.value = p.id;
    o.textContent = `${p.title || p.id} (${p.questions.length} questions)`;
    sel.append(o);
  }
  const saved = prefs.get('paper', null);
  if (saved && papers.some((p) => p.id === saved)) sel.value = saved;
  else if (papers.some((p) => p.id === 'science-hi')) sel.value = 'science-hi';   // Hindi first
  onPaperChange(!prefs.get('setup', null));   // first visit: language follows the paper
}

function currentPaper() { return papers.find((p) => p.id === $('paper').value) || null; }

function onPaperChange(setLang) {
  const p = currentPaper();
  const ol = $('paper-preview');
  ol.innerHTML = '';
  if (!p) return;
  ol.lang = p.lang === 'en' ? 'en' : 'hi';
  for (const q of p.questions) { const li = document.createElement('li'); li.textContent = q; ol.append(li); }
  if (setLang && (p.lang === 'hi' || p.lang === 'en')) $('lang').value = p.lang;
  savePrefs();
}

function readSetup() {
  const num = (id, d, min, max) => {
    const v = Math.round(Number($(id).value));
    return Number.isFinite(v) && $(id).value !== '' ? Math.min(max, Math.max(min, v)) : d;
  };
  // Hold time in seconds on the form (0.6-1.5, default 1.0), milliseconds for the machine.
  const hold = Number($('hold').value);
  // Auto-send after silence: seconds on the form ("0" = off), milliseconds for the machine.
  const autoS = Number($('auto-send').value);
  return {
    student: $('student').value.trim(),
    paper: currentPaper(),
    minutes: num('minutes', 60, 1, 300),
    extra: num('extra', 0, 0, 180),
    lang: $('lang').value === 'en' ? 'en' : 'hi',
    turnMode: $('turn-mode').value === 'auto' ? 'auto' : 'key',
    holdMs: Number.isFinite(hold) && $('hold').value !== '' ? Math.round(Math.min(1.5, Math.max(0.6, hold)) * 10) * 100 : 1000,
    autoSendMs: Number.isFinite(autoS) && $('auto-send').value !== '' ? Math.max(0, Math.round(autoS * 1000)) : AUTO_SEND_DEFAULT_S * 1000,
  };
}

function savePrefs() {
  const s = readSetup();
  prefs.set('setup', { student: s.student, minutes: s.minutes, extra: s.extra, lang: s.lang, turnMode: s.turnMode, holdMs: s.holdMs, autoSendMs: s.autoSendMs });
  if (s.paper) prefs.set('paper', s.paper.id);
  syncTurnFields();
}
function restorePrefs() {
  const s = prefs.get('setup', null);
  if (!s) return;
  if (s.student) $('student').value = s.student;
  if (s.minutes) $('minutes').value = s.minutes;
  if (s.extra != null) $('extra').value = s.extra;
  if (s.lang) $('lang').value = s.lang;
  if (s.turnMode === 'auto' || s.turnMode === 'key') $('turn-mode').value = s.turnMode;
  if (s.holdMs) $('hold').value = (s.holdMs / 1000).toFixed(1);
  setAutoSend(s.autoSendMs);
  syncTurnFields();
}
// Pick the auto-send choice for a value in ms (unknown values keep the default).
function setAutoSend(ms) {
  const v = String(Math.round(Number(ms) / 1000));
  if (ms != null && [...$('auto-send').options].some((o) => o.value === v)) $('auto-send').value = v;
}
// The hold time and the auto-send guard only matter in key mode.
function syncTurnFields() {
  const auto = $('turn-mode').value === 'auto';
  $('hold').disabled = auto;
  $('auto-send').disabled = auto;
}

function note(tone, text) { const n = $('start-note'); n.className = 'note ' + (tone || ''); n.textContent = text || ''; }
function micStatus(tone, text) { const n = $('mic-status'); n.className = 'mic-status ' + (tone || ''); n.textContent = text; }

// Mic test: measure the room, then transcribe one sentence so the invigilator sees the ear works.
let micTest = false;
async function toggleMicTest() {
  const btn = $('mic-btn');
  if (micTest) { stopMicTest(); return; }
  try { await ensureMic(); } catch (e) {
    micStatus('bad', `Mic not available (${e.code || e.message}). Allow the microphone for this page and try again.`);
    return;
  }
  micTest = true;
  btn.textContent = 'Stop mic test';
  btn.setAttribute('aria-pressed', 'true');
  micStatus('', 'Measuring the room. Please keep quiet for 2 seconds.');
  let r = null;
  try { r = await audio.calibrate(2000); } catch (e) { console.warn('[kalam] calibrate failed', e); }
  if (!micTest) return;
  const f = typeof r?.floorDb === 'number' ? r.floorDb : lvl.floor;
  if (f != null) { lvl.floor = f; meterSoon(); }
  const room = f == null ? '' : `Room noise ${Math.round(f)} dB (${f > -35 ? 'noisy: move to a quieter room or closer to the mic' : f > -50 ? 'fine' : 'quiet, good'}). `;
  micStatus(f != null && f > -35 ? 'bad' : '', room + 'Now ask the student to say one sentence.');
  audio.listen({ mode: 'answer' });
}

function stopMicTest() {
  if (!micTest) return;
  micTest = false;
  try { audio?.mute?.(); } catch { /* ignore */ }
  const btn = $('mic-btn');
  btn.textContent = 'Test mic';
  btn.setAttribute('aria-pressed', 'false');
}

async function micTestUtterance(payload) {
  const wav = await toWav(payload);
  if (!wav) return;
  micStatus('', 'Heard speech. Writing it down…');
  try {
    const res = await transcribe(payload?.wav ? payload : wav, 'answer', $('lang').value, () => micStatus('', 'The offline ear is still loading. Waiting…'));
    if (res.dropped || !res.text) {
      micStatus('bad', `Nothing written (${res.drop_reason || 'no words'}). Speak a little louder or closer to the mic.`);
    } else {
      micStatus('good', 'Mic works. This is exactly what the ear heard:');
      const h = $('mic-heard');
      h.hidden = false;
      h.textContent = res.text;
    }
  } catch (e) {
    micStatus('bad', `The ear could not answer (${e.message}).`);
  }
  if (micTest) audio.listen({ mode: 'answer' });
}

async function testVoice() {
  const btn = $('voice-btn');
  btn.disabled = true;
  try { await audioObj()?.unlock?.(); } catch { /* the browser voice still works */ }
  const text = $('lang').value === 'en'
    ? 'Hello. I am your pen. I will write exactly what you say.'
    : 'नमस्ते। मैं आपकी कलम हूँ। आप जो बोलेंगे, मैं वही लिखूँगा।';
  try { await ttsSpeak(text, $('lang').value); } catch (e) { micStatus('bad', `Voice failed (${e.message}).`); }
  btn.disabled = false;
}

// ---------------------------------------------------------------------------------------------
// 2. The exam. core.js decides everything; this part carries out its effects in order:
//    say / say_text -> speak it, then {type:'tts_done'} | beep | listen -> open the mic for one
//    utterance | log -> store | finish -> answer sheet. machine.state is live (mutated in place).
// ---------------------------------------------------------------------------------------------
let machine = null;
let exam = null;          // { id, local, student, paper, minutes, extra, lang }
let starting = false;
let finished = false;

let debugOffset = 0;      // debug: kalamDebug.advance(ms) jumps the exam clock forward
const vnow = () => Date.now() + debugOffset;

const view = { heard: '', saying: '' };   // what the machine does not track: last ear result, current speech
const localLog = [];      // every event logged, also kept here (offline demo, or the server is down)

// The machine's live state: name, q (1-based), lines, pending, action, remainingMs, timer, lang, practice.
const S = () => machine?.state || {};
const stateName = () => S().name || '';
const inPractice = () => !!(S().practice && !S().practice.done && stateName() !== 'FINISHED');
const curLang = () => S().lang || exam?.lang || 'hi';   // "Kalam, English mein" changes it mid-exam
const examSeconds = () => {
  const st = S().timer?.startedAt;
  return st == null ? 0 : Math.max(0, Math.round((vnow() - st) / 1000));
};
const Q_BASE = 1;         // core.js numbers questions from 1, in its state and in every log

// Feed one event into the pure machine and act on what it returns.
// cutAt (key gestures only): audio.markTurn() from when the key went down. A capture effect the
// machine marks end:'press' gets it as `at`, so the sentence is cut where the key went down.
const debugTrail = [];
function feed(event, cutAt = null) {
  if (!machine) return [];
  let effects;
  try { effects = machine.step(event) || []; } catch (e) {
    console.error('[kalam] core.step failed', event, e);
    return [];
  }
  if (DEBUG && (effects.some((f) => f.type !== 'render') || !['tick', 'silence'].includes(event.type))) {
    debugTrail.push({ in: event.type === 'utterance' ? { ...event, words: `[${event.words?.length || 0}]` } : event, out: effects.filter((f) => f.type !== 'render') });
    if (debugTrail.length > 80) debugTrail.shift();
  }
  for (const fx of effects) {
    if (!fx || !fx.type) continue;
    if (fx.type === 'capture' && fx.end === 'press' && cutAt) fx.at = cutAt;   // before it can run
    if (fx.type === 'log') logEvent(fx.event, fx.data);
    else if (fx.type === 'render') renderSoon();
    else enqueue(fx);
  }
  return effects;
}

// Effects that take time (speech, beeps, opening the mic, finishing) run one after another.
const queue = [];
let pumping = false;
let speaking = false;
let spokeInBatch = false; // the machine waits for one tts_done after its speech
let idleSince = Date.now();

function enqueue(fx) { queue.push(fx); pump(); }

async function pump() {
  if (pumping) return;
  pumping = true;
  try {
    while (queue.length) {
      const fx = queue.shift();
      try { await runEffect(fx); } catch (e) { console.error('[kalam] effect failed', fx, e); }
      if (!queue.length && spokeInBatch && !finished) {
        spokeInBatch = false;
        afterSpeech();
      }
    }
  } finally {
    pumping = false;
    idleSince = Date.now();
  }
}

function runEffect(fx) {
  switch (fx.type) {
    case 'say': return speak(fx.text || lineText(fx.key, fx.vars), fx.rate);
    case 'say_text': return speak(fx.text || '', fx.rate);
    case 'beep': return beep(fx.kind);
    case 'listen': return startListening(fx.mode === 'reply' ? 'reply' : 'answer', fx);
    case 'capture': return runCapture(fx);
    case 'finish': return finishExam('machine');
    default: console.warn('[kalam] unknown effect', fx); return null;
  }
}

function lineText(key, vars) {
  try {
    const s = mods.lang?.t?.(key, curLang(), vars || {});
    if (typeof s === 'string' && s) return s;
  } catch (e) { console.warn('[kalam] t() failed', key, e); }
  return key;   // never silent: an unknown key at least shows on screen
}

async function speak(text, rate) {
  listening = null;
  if (!text) return;
  speaking = true;
  spokeInBatch = true;
  lastSpoken = text;
  view.saying = text;
  renderSoon();
  try {
    try { audio?.mute?.(); } catch { /* ignore */ }
    if (rate && tts?.setRate) tts.setRate(rate);   // "dheere bolo" / "tez bolo" (browser voices)
    if (QUIET) { await raceInterrupt(sleep(30)); return; }
    await ttsSpeak(text, curLang());
  } catch (e) {
    console.warn('[kalam] speech failed, trying the browser voice', e);
    try { await raceInterrupt(browserSpeak(text, curLang())); } catch { /* text stays on screen */ }
  } finally {
    interruptSpeechNow = null;
    speaking = false;
    view.saying = '';
    renderSoon();
  }
}

// After the app finishes talking: tell the machine; measure the room if that is what it waits for.
function afterSpeech() {
  feed({ type: 'tts_done', now: vnow() });
  if (stateName() === 'CALIBRATING' && !calibrating) runCalibration();
}

let calibrating = false;
async function runCalibration() {
  calibrating = true;
  renderSoon();
  let r = null;
  try {
    if (audio && !QUIET && !noMic) r = await audio.calibrate(CALIBRATE_MS);
    else await sleep(QUIET ? 50 : CALIBRATE_MS);
  } catch (e) { console.warn('[kalam] calibrate failed', e); }
  if (typeof r?.floorDb === 'number') lvl.floor = r.floorDb;
  calibrating = false;
  feed({ type: 'calibrated', floorDb: r?.floorDb ?? null, noisy: !!r?.noisy, now: vnow() });
}

// Listening. The mic opens only when the machine asks; it closes while the app talks.
let listening = null;     // { mode, since } while the mic is open for the machine
let transcribing = false;
let pushToTalk = false;   // Space held while listening
let noMic = false;        // debug run without a microphone

// fx = the machine's listen effect. Key mode answers: {end:'key', keep, paused}: one sentence is
// recorded across pauses until she sends it (keep = append to the sentence recorded so far).
function startListening(mode, fx = {}) {
  const key = fx.end === 'key';
  if (key && !fx.keep) turnGen++;   // a fresh sentence: late command checks of the old one are dropped
  listening = { mode, since: vnow(), key, paused: key && !!fx.paused };
  // audio.js opens the mic 300 ms after anything still playing, for exactly one utterance
  // (key mode: until sendTurn()).
  if (audio && !noMic) {
    if (key) audio.listen({ mode, end: 'key', keep: !!fx.keep, paused: !!fx.paused });
    else if (mode === 'reply' && keyTurns()) audio.listen({ mode, endMs: KEY_REPLY_END_MS });
    else audio.listen({ mode });
  }
  renderSoon();
}

// The machine steers the key-mode sentence: pause (keep it), drop a spoken command, send it.
// end:'press' = cut it where the key went down (fx.at, added by feed()); end:'speech' = the
// auto-send: cut it at her last speech + 0.5 s; no end (voice) = as recorded.
function runCapture(fx) {
  const a = audio;
  const at = fx.end === 'press' ? fx.at || null : null;
  if (fx.op === 'pause') a?.pauseTurn?.(at ? { at } : {});
  else if (fx.op === 'drop') a?.dropSegment?.(fx.seg);
  else if (fx.op === 'send') {
    turnGen++;
    const how = at ? { at } : fx.end === 'speech' ? { end: 'speech', tailMs: SPEECH_TAIL_MS } : {};
    if (a?.state?.turn) a.sendTurn(how);   // emits the ONE combined clip as 'utterance' -> onUtterance
    else if (noMic) { view.heard = '(debug: kalamDebug.utter("...") delivers the sent sentence)'; }
    else feed({ type: 'utterance', text: '', words: [], now: vnow() });   // nothing was recorded
  }
  renderSoon();
}

function onUtterance(clip) {
  if (micTest) { micTestUtterance(clip); return; }
  // A sent key-mode sentence the machine waits for is never stray, even when the app spoke just
  // before sending it (the auto-send says "Bhej raha hoon" first, and speaking closes `listening`).
  const awaited = clip?.reason === 'send' && stateName() === 'LISTENING' && S().waitingFor === 'transcript';
  if (!machine || finished || (!listening && !awaited) || stateName() === 'PAUSED') return;   // stray audio: ignore
  const mode = listening?.mode || 'answer';
  listening = null;
  pushToTalk = false;
  // Key mode: she sent, but the sentence is (almost) empty: nothing to write, the machine buzzes.
  if (clip?.reason === 'send' && !(clip.ms >= MIN_SEND_MS)) { processWav(null, mode, clip); return; }
  toWav(clip).then((wav) => processWav(wav, mode, clip)).catch((e) => console.error('[kalam] utterance failed', e));
}

// Key mode: a short stretch of speech inside the sentence. Transcribed early (server ear only) to
// spot "Kalam, ruko / likho / suno"; anything else is her answer and simply stays in the sentence.
let turnGen = 0;          // bumps on each new sentence and each send: late checks are ignored
let checking = 0;         // command checks in flight
async function onSegmentClip(clip) {
  if (!machine || finished || !listening?.key || stateName() !== 'LISTENING' || transcribing) return;
  const serverEar = stt ? stt.kind === 'server' : !!health;   // the browser ear (online demo): keys only
  if (!serverEar || !(clip?.speechMs > 0 && clip.speechMs <= CMD_SEGMENT_MS)) return;   // long = dictation
  const gen = turnGen;
  const lang = curLang();
  let res = null;
  checking++;
  try { res = await transcribe(clip, 'command', lang); } catch (e) { console.warn('[kalam] command check failed', e); } finally { checking--; }
  if (gen !== turnGen || finished || !res?.text) return;
  let cmd = null;
  try { cmd = mods.lang?.parseCommand?.(res.text) || null; } catch { cmd = null; }
  if (!cmd || !(mods.lang?.TURN_COMMANDS || []).includes(cmd.cmd)) return;
  const wav = await toWav(clip);
  const clipId = wav ? await uploadClip(wav, 'command') : null;
  if (gen !== turnGen || finished) return;
  logEvent('stt', {
    text: res.text, words: res.words, unsure: [], clip_id: clipId, mode: 'command', kind: 'turn_command', lang,
    dropped: res.dropped, drop_reason: res.drop_reason, t: examSeconds(), clip_ms: clip.ms ?? null, end: 'segment',
  });
  feed({ type: 'segment', text: res.text, seg: clip.seg ?? null, clipId, now: vnow() });
}

// One utterance: transcribe, store the clip, log the ear's raw result, give it to the machine.
async function processWav(wav, mode, clip = null) {
  transcribing = true;
  renderSoon();
  const practice = inPractice();
  const lang = curLang();
  if (!QUIET) audio?.startTicking?.(WORK_TICK_MS);   // soft tick while the ear works
  let res;
  try {
    res = wav ? await transcribe(clip?.wav ? clip : wav, mode, lang, () => { view.heard = '(the offline ear is still loading)'; renderSoon(); },
      mode === 'answer' && !practice ? questionHint() : '')
      : normalizeStt({ dropped: true, drop_reason: 'no_audio' });
  } catch (e) {
    console.error('[kalam] transcription failed', e);
    res = normalizeStt({ dropped: true, drop_reason: 'stt_error: ' + (e.code || e.message) });
  } finally { audio?.stopTicking?.(); }

  let text = res.text;
  let cmd = null;
  try { cmd = text && mods.lang?.parseCommand ? mods.lang.parseCommand(text) : null; } catch { cmd = null; }
  // The first listen missed a command ("कोलम लेक्स्ट सबाल") but the command-vocabulary
  // listen heard a real one: it was a command, so use that text. If it is not a known
  // command, her words stay exactly as first heard.
  if ((!cmd || cmd.cmd === 'unknown') && res.alt && !res.dropped) {
    let altCmd = null;
    try { altCmd = mods.lang?.parseCommand ? mods.lang.parseCommand(res.alt) : null; } catch { altCmd = null; }
    if (altCmd && altCmd.cmd !== 'unknown' && (roughlyKalam(text) || sameCommandAfterWake(text, altCmd))) {
      cmd = altCmd; text = res.alt;
    }
  }
  const kind = practice ? 'practice' : cmd ? 'command' : mode;
  const clipId = wav ? await uploadClip(wav, kind) : null;
  let unsure = [];
  try { if (text && mods.lang?.markUnsure) unsure = mods.lang.markUnsure(text, res.words)?.unsureIdx || []; } catch { unsure = []; }

  // The ear's raw answer, drops included (core.js logs what it did with it as 'heard').
  logEvent('stt', {
    text, words: res.words, unsure, clip_id: clipId, mode, kind, lang,
    dropped: res.dropped, drop_reason: res.drop_reason, no_speech_prob: res.no_speech_prob,
    avg_logprob: res.avg_logprob, duration: res.duration, ms: res.ms, t: examSeconds(),
    clip_ms: clip?.ms ?? null, peak_db: clip?.peakDb ?? null, floor_db: clip?.floorDb ?? null, end: clip?.reason ?? null,
    cut_ms: clip?.cutMs ?? null,   // key mode: audio cut off the end (at the key press / after her last speech)
  });
  transcribing = false;
  view.heard = text || (res.dropped ? `(not written: ${res.drop_reason || 'no speech'})` : '');
  feed({ type: 'utterance', text, words: res.words, unsure, clipId, now: vnow() });
  renderSoon();
}

async function uploadClip(wav, kind) {
  if (!exam || exam.local) return null;
  try {
    const r = await fetch(`/api/sessions/${encodeURIComponent(exam.id)}/clips?kind=${kind}`, {
      method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav,
    });
    if (!r.ok) throw httpError(r);
    return (await r.json()).clip_id || null;
  } catch (e) {
    console.error('[kalam] clip upload failed', e);
    return null;
  }
}

// Events go to the server one at a time, in order (the log is a hash chain).
let logChain = Promise.resolve();
function logEvent(type, data) {
  const rec = { type, data: data ?? {}, ts: Date.now() };
  localLog.push(rec);
  renderSoon();
  if (!exam || exam.local) return;
  logChain = logChain.then(async () => {
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const r = await postJSON(`/api/sessions/${encodeURIComponent(exam.id)}/events`, { type, data: rec.data });
        rec.seq = r.seq; rec.hash = r.hash;
        return;
      } catch (e) {
        if (attempt === 2) { rec.failed = true; console.error('[kalam] event not stored', type, e); }
        else await sleep(500 * (attempt + 1));
      }
    }
  });
}

// Clock loop: time into the machine (silence comes from audio.js), plus two safety nets.
let loopTimer = null;
function startLoops() {
  loopTimer = setInterval(() => {
    if (!machine || finished) return;
    feed({ type: 'tick', now: vnow() });
    // Debug without a mic: report quiet time ourselves so the machine's re-asks still happen.
    if (noMic && listening && !transcribing && vnow() - (listening.lastSilence ?? listening.since) >= 500) {
      listening.lastSilence = vnow();
      feed({ type: 'silence', ms: vnow() - listening.since });
    }
    // Safety nets: never sit forever waiting for a tts_done or a calibration that got lost.
    const idle = !pumping && !queue.length && !speaking && !transcribing && !calibrating && !listening;
    if (idle && Date.now() - idleSince > 4000) {
      idleSince = Date.now();
      if (stateName() === 'SPEAKING') feed({ type: 'tts_done', now: vnow() });
      else if (stateName() === 'CALIBRATING') runCalibration();
    }
    renderExam();
  }, TICK_MS);
}

// Space: stop the app talking (she wants to speak now). The machine then opens the mic.
function interruptSpeech() {
  if (!speaking) return;
  for (let i = queue.length - 1; i >= 0; i--) if (queue[i].type === 'say' || queue[i].type === 'say_text') queue.splice(i, 1);
  stopAllPlayback();
  interruptSpeechNow?.();
}

// Esc: invigilator pause. The machine stops its timer and, on resume, says where she was.
const PAUSABLE = ['PRACTICE', 'LISTENING', 'CONFIRMING', 'CONFIRM_ACTION', 'SPEAKING'];
function togglePause(reason = 'invigilator') {
  if (!machine || finished) return;
  if (stateName() !== 'PAUSED') {
    if (!PAUSABLE.includes(stateName())) { flashFoot('Pause works once the room check is done.'); return; }
    queue.length = 0;                 // drop what was about to be said; it is said again on resume
    clearPress();
    stopAllPlayback();
    interruptSpeechNow?.();
    listening = null;
    pushToTalk = false;
    // Key mode: her sentence is kept but paused, so after Resume her quiet starts again (the
    // auto-send guard never counts the invigilator's pause as her forgetting to send).
    try { if (keyTurns()) audio?.pauseTurn?.(); } catch { /* ignore */ }
    try { audio?.mute?.(); } catch { /* ignore */ }
    $('paused-msg').textContent = 'The timer is stopped and the mic is closed.';
    feed({ type: 'pause', reason, now: vnow() });
  } else {
    feed({ type: 'resume', now: vnow() });
  }
  const p = stateName() === 'PAUSED';
  $('paused').hidden = !p;
  $('pause-btn').textContent = p ? 'Resume' : 'Pause';
  renderExam();
}

function flashFoot(text) {
  const el = $('session-label');
  const old = el.textContent;
  el.textContent = text;
  setTimeout(() => { el.textContent = old; }, 2500);
}

async function onStart(ev) {
  ev?.preventDefault();
  if (starting || exam) return;
  const cfg = readSetup();
  savePrefs();
  if (!cfg.paper) { note('bad', 'Pick a question paper first.'); return; }
  if (!mods.core?.createMachine) { note('bad', `core.js did not load (${modErrors.core || 'missing'}).`); return; }
  if (!mods.lang) note('warn', `lang.js did not load (${modErrors.lang || 'missing'}).`);
  starting = true;
  $('start-btn').disabled = true;
  stopMicTest();
  try {
    try { await ensureMic(); noMic = false; } catch (e) {
      if (!DEBUG) { note('bad', `Microphone not available (${e.code || e.message}). Allow the mic and click Start again.`); return; }
      noMic = true;   // debug: drive it with kalamDebug.inject / feedWav instead
      console.warn('[kalam] debug: starting without a microphone', e);
    }
    note('', 'Starting…');
    let id = null;
    try {
      id = (await postJSON('/api/sessions', { student: cfg.student || 'Student', paper_id: cfg.paper.id, minutes: cfg.minutes, extra: cfg.extra, lang: cfg.lang })).id;
    } catch (e) {
      console.warn('[kalam] no session API: answers stay in this browser only', e);
    }
    exam = { ...cfg, student: cfg.student || 'Student', id: id || 'local-' + Date.now().toString(36), local: !id };
    if (id) prefs.set('lastSession', id);
    machine = mods.core.createMachine({
      lang: cfg.lang, questions: cfg.paper.questions.slice(), minutes: cfg.minutes, extra: cfg.extra, student: exam.student,
      turnMode: cfg.turnMode, holdMs: cfg.holdMs, autoSendMs: cfg.autoSendMs,
    });
    gesture = null;   // timed with this exam's hold time
    showScreen('exam');
    $('session-label').textContent = exam.local ? 'not stored on a server' : `session ${exam.id}`;
    $('key-hint').innerHTML = cfg.turnMode === 'key'
      ? `<kbd>Space</kbd> tap: pause · double tap: review · hold ${esc((cfg.holdMs / 1000).toFixed(1))} s: send`
        + (cfg.autoSendMs > 0 ? ` · auto-send after ${esc(Math.round(cfg.autoSendMs / 1000))} s quiet` : '')
      : '<kbd>Space</kbd> interrupt';
    $('debug').hidden = !DEBUG;
    try { await navigator.wakeLock?.request('screen'); } catch { /* fine without */ }
    window.addEventListener('beforeunload', guardUnload);
    startLoops();
    feed({ type: 'tick', now: vnow() });
    feed({ type: 'start', now: vnow() });
    renderExam();
  } finally {
    starting = false;
    $('start-btn').disabled = false;
  }
}

function guardUnload(e) { if (exam && !finished) { e.preventDefault(); e.returnValue = ''; } }

async function finishExam(by) {
  if (finished) return;
  finished = true;
  listening = null;
  clearInterval(loopTimer);
  clearPress();
  stopAllPlayback();
  try { audio?.mute?.(); } catch { /* ignore */ }
  if (by === 'invigilator') {
    const p = S().pending;
    logEvent('finished', { reason: 'invigilator', t: examSeconds(), lines: S().lines?.length ?? 0, unconfirmed: p ? { q: p.q, text: p.text, clip_id: p.clipId } : null });
  }
  try { audio?.close?.(); } catch { /* ignore */ }   // releases the mic; the sheet plays clips itself
  audio = null;
  window.removeEventListener('beforeunload', guardUnload);
  $('paused').hidden = true;
  renderExam();
  await logChain;   // every event stored before we read the sheet back
  await showSheet(exam.id);
}

// ---------------------------------------------------------------------------------------------
// Exam rendering (36px yellow on black). Transcript regions are aria-live="off" in the HTML.
// ---------------------------------------------------------------------------------------------
const BADGES = {
  SETUP: ['तैयारी', 'Setup'], CALIBRATING: ['चुप रहिए', 'Quiet please'], PRACTICE: ['अभ्यास', 'Practice'],
  SPEAKING: ['बोल रहा हूँ', 'Speaking'], LISTENING: ['सुन रहा हूँ', 'Listening'], CONFIRMING: ['सही है?', 'Confirm?'],
  CONFIRM_ACTION: ['पक्का?', 'Confirm action?'], WORKING: ['लिख रहा हूँ', 'Writing'], PAUSED: ['रुका है', 'Paused'],
  THINKING: ['रुका है, सोचिए', 'Paused - thinking'], FINISHED: ['समाप्त', 'Finished'],
};

function displayState() {
  const s = stateName();
  if (finished || s === 'FINISHED') return 'FINISHED';
  if (s === 'PAUSED') return 'PAUSED';
  if (transcribing || (s === 'LISTENING' && S().turn?.sending)) return 'WORKING';
  if (calibrating || s === 'CALIBRATING') return 'CALIBRATING';
  if (speaking) return 'SPEAKING';
  if (s === 'LISTENING' && S().turn?.paused) return 'THINKING';   // key mode: her think-pause
  if (s === 'PRACTICE') return listening ? 'LISTENING' : 'PRACTICE';
  return BADGES[s] ? s : 'SPEAKING';
}

const pad2 = (n) => String(n).padStart(2, '0');
function fmtClock(ms) { const s = Math.ceil(Math.max(0, ms) / 1000); return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`; }
function fmtT(t) { const s = Math.max(0, Math.round(Number(t) || 0)); return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`; }

// Her words, with unsure ones underlined. Unsure indices point into `words` (as lang.markUnsure
// makes them); when the text splits into the same number of words we show the text itself.
function lineHTML(line) {
  const text = String(line.text ?? '');
  const all = line.all_unsure === true;
  const set = new Set(Array.isArray(line.unsure) ? line.unsure : []);
  if (!all && !set.size) return esc(text);
  const toks = text.trim().split(/\s+/);
  const words = Array.isArray(line.words) ? line.words.map((w) => String(w?.w ?? w?.word ?? '').trim()) : [];
  const parts = words.length && words.length !== toks.length ? words : toks;
  return parts.map((w, i) => (!w ? '' : all || set.has(i) ? `<u class="unsure">${esc(w)}</u>` : esc(w))).filter(Boolean).join(' ');
}
const hasUnsure = (l) => l.all_unsure === true || (Array.isArray(l.unsure) && l.unsure.length > 0);

let renderQueued = false;
function renderSoon() {
  if (renderQueued) return;
  renderQueued = true;
  requestAnimationFrame(() => { renderQueued = false; renderExam(); });
}

function setHTML(el, html) { if (el._html !== html) { el._html = html; el.innerHTML = html; } }
function setText(el, text) { if (el.textContent !== text) el.textContent = text; }

function renderExam() {
  if (!exam || $('exam').hidden) return;
  const st = S();
  const hi = exam.lang === 'hi';
  const ds = displayState();
  const badge = $('badge');
  badge.dataset.state = ds;
  const [bh, be] = BADGES[ds] || [ds, ds];
  setText(badge, hi ? `${bh} · ${be.toUpperCase()}` : be);

  const started = !!st.timer?.started;
  const rem = typeof st.remainingMs === 'number' ? st.remainingMs : (exam.minutes + exam.extra) * 60000;
  const timer = $('timer');
  setText(timer, fmtClock(rem));
  timer.classList.toggle('low', started && rem < 5 * 60000);
  timer.classList.toggle('stopped', !started || ds === 'PAUSED');
  setText($('timer-note'), ds === 'PAUSED' ? 'Paused by invigilator'
    : !started ? (finished ? '' : 'Timer starts after practice')
      : ds === 'THINKING' ? 'Thinking pause: the clock keeps running'
        : `${exam.minutes} + ${exam.extra} extra min`);
  renderTurnButton(ds, hi);

  const qs = exam.paper.questions;
  const qn = Math.min(qs.length, Math.max(1, st.q || 1));
  const practice = inPractice() || ds === 'CALIBRATING';
  setText($('qnum'), practice ? (hi ? 'अभ्यास (समय रुका है)' : 'Practice (timer stopped)') : (hi ? `सवाल ${qn}/${qs.length}` : `Question ${qn}/${qs.length}`));
  setText($('qtext'), practice
    ? (hi ? 'अपना नाम बोलिए, फिर “सही है” बोलिए। फिर “कलम, मदद” बोलकर देखिए।' : 'Say your name, then "yes". Then try "Kalam, help".')
    : qs[qn - 1] || '');
  $('qtext').lang = exam.paper.lang === 'en' ? 'en' : 'hi';

  const saved = (st.lines || []).filter((l) => l.q === qn);
  setHTML($('saved'), saved.map((l) => `<li><span class="ts">[${fmtT(l.t)}]</span>${lineHTML(l)}</li>`).join(''));

  // Amber: what waits for her yes / no.
  let pendHTML = '';
  const a = st.action;
  if (stateName() === 'CONFIRM_ACTION' && a?.kind === 'delete' && a.line) {
    pendHTML = `<span class="tag">${hi ? 'हटा दूँ? · delete this line?' : 'Delete this line?'}</span>${lineHTML(a.line)}`;
  } else if (stateName() === 'CONFIRM_ACTION' && a?.kind === 'finish') {
    pendHTML = `<span class="tag">${hi ? 'पक्का?' : 'Sure?'}</span>${hi ? 'एग्ज़ाम ख़त्म करें?' : 'Finish the exam?'}`;
  } else if (st.pending?.text) {
    const tag = st.pending.practice ? (hi ? 'अभ्यास · practice, not written' : 'Practice, not written')
      : a?.kind === 'write_unsure' ? (hi ? 'शायद मार्क करके लिखूँ? · write marked unsure?' : 'Write it marked unsure?')
        : a?.kind === 'write_unknown' ? (hi ? 'आंसर में लिखूँ? · write it?' : 'Write it in the answer?')
          : (hi ? 'अभी लिखा नहीं · waiting for sahi hai' : 'Not saved yet · waiting for yes');
    pendHTML = `<span class="tag">${tag}</span>${lineHTML(st.pending)}`;
  }
  const pe = $('pending');
  pe.hidden = !pendHTML;
  if (pendHTML) setHTML(pe, pendHTML);

  const sy = $('saying');
  sy.hidden = !view.saying;
  if (view.saying) setHTML(sy, `<span class="tag">${hi ? 'कलम बोल रही है · kalam is saying' : 'Kalam is saying'}</span>${esc(view.saying)}`);

  const he = $('heard');
  const showHeard = view.heard && view.heard !== st.pending?.text;
  he.hidden = !showHeard;
  if (showHeard) setHTML(he, `<span class="tag">${hi ? 'आख़िरी बार सुना · last heard' : 'Last heard'}</span>${esc(view.heard)}`);

  if (DEBUG) {
    const dbg = $('debug');
    const tail = debugTrail.slice(-14).map((x) => `${JSON.stringify(x.in)}\n  -> ${JSON.stringify(x.out)}`).join('\n');
    const at = audio?.state?.turn;
    const turn = st.turn ? ` turn=${st.turn.paused ? 'paused' : st.turn.sending ? 'sending' : 'rec'}${at ? `(${at.ms}ms,${at.segments}seg)` : ''}` : '';
    setText(dbg, `state=${stateName()} shown=${ds} q=${st.q} listening=${listening?.mode || '-'}${turn} mic=${micOpen} queue=[${queue.map((f) => f.type).join(',')}] floor=${lvl.floor?.toFixed?.(1) ?? '-'}dB\n${tail}`);
    dbg.scrollTop = dbg.scrollHeight;
  }
}

// The big one-key button (key mode only): what a tap / double tap / hold does right now.
const TURN_LABELS = {
  recording: ['टैप: रुकिए · दो बार: सुनिए · दबाकर रखिए: भेजिए', 'Tap: pause · Double tap: review · Hold: send'],
  paused: ['टैप: आगे बोलिए · दो बार: सुनिए · दबाकर रखिए: भेजिए', 'Tap: go on · Double tap: review · Hold: send'],
  holding: ['दबाए रखिए… भेज रहा हूँ', 'Keep holding to send…'],
  confirm: ['दो बार टैप: फिर से सुनिए', 'Double tap: hear it again'],
  speaking: ['टैप: आवाज़ रोकिए', 'Tap: stop the voice'],
  off: ['रुकिए…', 'Wait…'],
};
function renderTurnButton(ds, hi) {
  const b = $('turn-btn');
  const on = keyTurns() && !finished && ds !== 'FINISHED';
  b.hidden = !on;
  $('exam').classList.toggle('one-key', on);
  if (!on) return;
  const open = keyTurnOpen();
  const mode = open && gesture?.pressing ? 'holding' : speaking ? 'speaking'
    : open ? (S().turn?.paused ? 'paused' : 'recording') : keyConfirmOpen() ? 'confirm' : 'off';
  b.dataset.mode = mode;
  b.disabled = mode === 'off';
  b.style.setProperty('--hold-ms', holdTime() + 'ms');
  const [h, e] = TURN_LABELS[mode];
  setText(b.querySelector('.txt'), hi ? `${h} · ${e}` : e);
}

function showScreen(name) {
  for (const s of ['setup', 'exam', 'sheet']) $(s).hidden = s !== name;
  window.scrollTo(0, 0);
}

// ---------------------------------------------------------------------------------------------
// 3. Answer sheet: lines per question, click to hear, audit, fingerprints, print.
// ---------------------------------------------------------------------------------------------
let sheet = null;

async function showSheet(id) {
  let data = null;
  if (id && !String(id).startsWith('local-')) {
    for (let i = 0; i < 3 && !data; i++) {
      try { data = await getJSON(`/api/sessions/${encodeURIComponent(id)}`); } catch (e) {
        console.warn('[kalam] sheet fetch failed', e);
        if (e.status === 404) break;   // unknown id: no point retrying
        await sleep(500);
      }
    }
  }
  if (!data && !exam) {   // ?sheet=<id> that the server does not know (or no server)
    showScreen('sheet');
    $('sheet-body').innerHTML = `<h1>Answer sheet not found</h1><p>No stored exam with the id <code>${esc(id)}</code> on this server.</p>`;
    $('sheet-msg').textContent = '';
    return;
  }
  sheet = data ? sheetFromServer(data, id) : sheetFromLocal();
  showScreen('sheet');
  renderSheet(sheet);
}

function sheetFromServer(s, id) {
  const session = s.session || {};
  const paper = (session.paper && Array.isArray(session.paper.questions) ? session.paper : null)
    || papers.find((p) => p.id === session.paper_id) || exam?.paper || { id: session.paper_id, title: session.paper_id, questions: [] };
  // The server sends every saved line (deleted ones removed) as a flat list, sorted by question.
  const lines = Array.isArray(s.lines) ? s.lines : Object.values(s.by_question || {}).flat();
  return {
    id: session.id || id, student: session.student, paper, lang: session.lang, minutes: session.minutes, extra: session.extra,
    created: session.created_ts || session.created, lines, log: Array.isArray(s.log) ? s.log : [], head: s.head_hash || null,
    clips: s.clips || {}, chainOk: s.chain_ok, chainBadSeq: s.chain_bad_seq, clipsOk: s.clips_ok, clipsBad: s.clips_bad || [], local: false,
  };
}

function sheetFromLocal() {
  return {
    id: exam?.id || 'local', student: exam?.student, paper: exam?.paper || { questions: [] }, lang: exam?.lang,
    minutes: exam?.minutes, extra: exam?.extra, created: localLog[0]?.ts || Date.now(), lines: (S().lines || []).slice(),
    log: localLog, head: null, clips: {}, local: true,
  };
}

// One readable line for a log entry on the audit page.
function describe(e) {
  const d = e.data && typeof e.data === 'object' ? e.data : {};
  switch (e.type) {
    case 'started': return `${d.minutes ?? '?'} + ${d.extra ?? 0} min, ${d.questions ?? '?'} questions${d.noise_floor != null ? `, room ${Math.round(d.noise_floor)} dB` : ''}`;
    case 'question': return `Q${d.q}`;
    case 'command': return `Kalam ${d.cmd}${d.arg != null ? ' ' + d.arg : ''} · heard: ${d.text || ''}`;
    case 'warning': return `${d.minutes} min left (spoken)`;
    case 'paused': return `by ${d.reason || 'invigilator'}`;
    case 'resumed': return `Q${d.q ?? ''}`;
    case 'finished': return `${d.reason === 'time' ? 'time up' : d.reason === 'student' ? 'student said "exam khatam"' : d.reason || ''}, ${d.lines ?? 0} line${d.lines === 1 ? '' : 's'} written`;
    case 'mic_error': return `${d.code || ''} ${d.message || ''}`;
    default: {
      const { words, ...rest } = d;
      const str = JSON.stringify(rest);
      return str.length > 140 ? str.slice(0, 137) + '…' : str;
    }
  }
}

// [mm:ss] from the exam start; entries before the timer started (practice) say so.
function evTime(e, startSeq) {
  if (startSeq == null || (typeof e.seq === 'number' && e.seq < startSeq)) return 'practice';
  if (e.type === 'started') return '[00:00]';
  const t = e.data?.t;
  if (typeof t === 'number') return `[${fmtT(t)}]`;
  const ts = typeof e.ts === 'number' ? e.ts : Date.parse(e.ts);
  return Number.isFinite(ts) ? new Date(ts).toLocaleTimeString() : '';   // wall clock when no exam time
}

const REJECT_WHY = {
  galat: ['Rejected', 'she said “galat”'],
  unclear: ['Not confirmed', 'no clear sahi hai / galat after 3 tries'],
  silence: ['Not confirmed', 'no reply'],
  not_written: ['Not written', 'heard after “Kalam”; she said not to write it'],
};

function renderSheet(sh) {
  const qs = sh.paper?.questions || [];
  const byQ = qs.map(() => []);
  const extra = [];
  for (const l of sh.lines) {
    const i = Number.isFinite(Number(l.q)) ? Number(l.q) - Q_BASE : -1;
    if (i >= 0 && i < byQ.length) byQ[i].push(l); else extra.push(l);
  }
  const created = sh.created ? new Date(typeof sh.created === 'number' ? sh.created : Date.parse(sh.created)) : null;
  const lang = sh.lang === 'en' ? 'English' : sh.lang === 'hi' ? 'Hindi / Hinglish' : (sh.lang || '');
  const nLines = sh.lines.length;
  const unsureCount = sh.lines.filter(hasUnsure).length;

  const lineLi = (l) => {
    const clips = [l.clip_id, l.reply_clip_id].filter(Boolean);
    const label = clips.length ? 'Play her sentence and her confirmation' : 'No recording stored for this line';
    return `<li class="line${clips.length ? '' : ' noclip'}${l.skipped ? ' skipped' : ''}" tabindex="0" role="button" aria-label="${esc(label)}" data-clip="${esc(l.clip_id || '')}" data-reply="${esc(l.reply_clip_id || '')}">`
      + `<span class="margin" aria-hidden="true">${hasUnsure(l) ? '?' : ''}</span><span class="ts">[${fmtT(l.t)}]</span><span class="txt">${lineHTML(l)}</span></li>`;
  };

  let html = `<header><h1>Answer sheet · Apni Kalam</h1>
    <div class="meta">
      <div><span>Student:</span> ${esc(sh.student || '')}</div>
      <div><span>Paper:</span> <span lang="hi">${esc(sh.paper?.title || sh.paper?.id || '')}</span></div>
      <div><span>Date:</span> ${created && !isNaN(created) ? esc(created.toLocaleString()) : ''}</div>
      <div><span>Time allowed:</span> ${esc(sh.minutes ?? '')} min + ${esc(sh.extra ?? 0)} min extra</div>
      <div><span>Language:</span> ${esc(lang)}</div>
      <div><span>Session:</span> <span class="mono">${esc(sh.id || '')}</span></div>
    </div>
    <p class="howto">Every line was read back to the student and written only after she said “sahi hai”. Her exact words, nothing added or corrected.
    <u class="unsure">Underlined</u> words were unsure to the ear (read back with “shayad”); a <b>?</b> in the margin marks such lines.
    [mm:ss] is time from the start of the exam.<span class="no-print"> Click a line to hear her sentence, then her “sahi hai”.</span></p></header>`;

  qs.forEach((q, i) => {
    html += `<section class="q-block"><p class="q-title" lang="${sh.paper?.lang === 'en' ? 'en' : 'hi'}"><span class="qn">Q${i + 1}.</span>${esc(q)}</p>`;
    html += byQ[i].length ? `<ol class="lines" lang="hi">${byQ[i].map(lineLi).join('')}</ol>` : '<p class="empty">No answer written.</p>';
    html += '</section>';
  });
  if (extra.length) html += `<section class="q-block"><p class="q-title">Other lines</p><ol class="lines">${extra.map(lineLi).join('')}</ol></section>`;

  html += `<h2>Integrity</h2><div class="integrity">
    <p>${nLines} line${nLines === 1 ? '' : 's'} written, ${unsureCount} with unsure words. ${Object.keys(sh.clips).length} recordings stored.</p>`;
  if (sh.head) {
    html += `<p>Log fingerprint (SHA-256 of the last log entry; each entry includes the hash of the one before, so it covers the whole exam):</p>
      <code class="hash">${esc(sh.head)}</code>`;
    if (sh.chainOk === true) html += '<p>Hash chain re-checked by the server: OK.</p>';
    else if (sh.chainOk === false) html += `<p><b>Hash chain check FAILED${sh.chainBadSeq != null ? ` at entry ${esc(sh.chainBadSeq)}` : ''}.</b></p>`;
    if (sh.clipsOk === true) html += '<p>Every recording matches its stored SHA-256.</p>';
    else if (sh.clipsOk === false) html += `<p><b>Recordings changed or missing: ${esc(sh.clipsBad.join(', '))}.</b></p>`;
  } else {
    html += '<p>This exam ran without the offline server, so nothing was stored or fingerprinted. Use the offline build for real exams.</p>';
  }
  html += '</div>';

  // Audit page: what was heard but not written, then the session's own events.
  const log = sh.log;
  const startSeq = log.find((e) => e.type === 'started')?.seq ?? (sh.local ? log.findIndex((e) => e.type === 'started') : null);
  if (sh.local) log.forEach((e, i) => { e.seq = i; });
  const notWritten = [];
  const events = [];
  const clipKinds = {};
  for (const e of log) {
    const d = e.data && typeof e.data === 'object' ? e.data : {};
    if (e.type === 'clip' && d.clip_id) clipKinds[d.clip_id] = d.kind || '';
    if (e.type === 'line_rejected') {
      const [kind, why] = REJECT_WHY[d.reason] || ['Rejected', d.reason || ''];
      notWritten.push([e, kind, d.text, why]);
    } else if (e.type === 'line_deleted') notWritten.push([e, 'Deleted', d.text, 'she said “Kalam, last line hatao”, then “sahi hai”']);
    else if (e.type === 'line_saved' && d.skipped) notWritten.push([e, 'Skipped', d.heard || '', '“Kalam, chhod do”: a placeholder is written, the recording is kept']);
    else if (e.type === 'stt' && d.dropped) notWritten.push([e, 'Not speech', d.text || '', d.drop_reason || 'filtered by the ear']);
    else if (e.type === 'finished' && d.unconfirmed?.text) notWritten.push([e, 'Unconfirmed', d.unconfirmed.text, 'the exam ended before “sahi hai”']);
    else if (e.type === 'heard' && d.kind === 'late' && d.text) notWritten.push([e, 'After finish', d.text, 'spoken after the exam ended']);
    if (['started', 'question', 'command', 'warning', 'paused', 'resumed', 'finished', 'mic_error'].includes(e.type)) events.push(e);
  }
  const row = (cells) => `<tr>${cells.map((c, i) => `<td class="${i === 1 ? 'kind' : ''}">${c}</td>`).join('')}</tr>`;
  html += `<section class="audit"><h2>Audit</h2>
    <h3>Heard but not written</h3>`;
  html += notWritten.length
    ? `<table><thead><tr><th>Time</th><th>What</th><th>Words heard</th><th>Why</th></tr></thead><tbody lang="hi">${notWritten.map(([e, k, t, r]) => row([esc(evTime(e, startSeq)), esc(k), esc(t || ''), esc(r || '')])).join('')}</tbody></table>`
    : '<p class="none">Nothing was rejected, deleted, skipped or dropped.</p>';
  html += '<h3>Session events</h3>';
  html += events.length
    ? `<table><thead><tr><th>Time</th><th>Event</th><th>Details</th></tr></thead><tbody lang="hi">${events.map((e) => row([esc(evTime(e, startSeq)), esc(e.type), esc(describe(e))])).join('')}</tbody></table>`
    : '<p class="none">No session events.</p>';
  const clipIds = Object.keys(sh.clips);
  html += '<h3>Recording fingerprints (SHA-256)</h3>';
  html += clipIds.length
    ? `<table><thead><tr><th>Clip</th><th>Kind</th><th>SHA-256</th></tr></thead><tbody>${clipIds.map((c) => `<tr><td class="mono">${esc(c)}</td><td>${esc(clipKinds[c] || '')}</td><td class="mono">${esc(sh.clips[c])}</td></tr>`).join('')}</tbody></table>`
    : '<p class="none">No recordings stored.</p>';
  html += `<p class="none">Log entries: ${log.length}.</p></section>`;

  $('sheet-body').innerHTML = html;
  $('sheet-msg').textContent = sh.local ? 'Not stored on a server: print it now.' : '';
}

// Click a line: her sentence, then her "sahi hai".
let playToken = null;
let sheetAudio = null;
function playUrl(url) {
  return new Promise((res) => {
    const a = new Audio(url);
    sheetAudio = a;
    a.onended = a.onerror = () => res();
    a.play().catch(() => res());
  });
}
async function playLine(li) {
  const wasPlaying = li.classList.contains('playing');
  playToken = null;
  try { sheetAudio?.pause(); } catch { /* ignore */ }
  document.querySelectorAll('.line.playing').forEach((x) => x.classList.remove('playing'));
  if (wasPlaying) return;   // second click stops
  const ids = [li.dataset.clip, li.dataset.reply].filter(Boolean);
  if (!ids.length || sheet?.local) { $('sheet-msg').textContent = 'No recording stored for this line.'; return; }
  const token = {};
  playToken = token;
  li.classList.add('playing');
  for (const id of ids) {
    if (playToken !== token) return;
    await playUrl(`/api/sessions/${encodeURIComponent(sheet.id)}/clips/${encodeURIComponent(id)}`);
    await sleep(300);
  }
  if (playToken === token) li.classList.remove('playing');
}

// ---------------------------------------------------------------------------------------------
// Keys and buttons
// ---------------------------------------------------------------------------------------------
// ---- One key (key mode, docs/ONE_KEY_SPEC.md + docs/ONE_KEY_V2.md). Space and the big on-screen
// button (pointer down / up) are timed by audio.createKeyGesture:
//   tap        = pause / resume thinking. It acts 400 ms (DOUBLE_MS) after the release, because a
//                second press starting inside that window makes it a
//   double tap = review: what is written for this question, progress, time left (she stays
//                paused, a tap goes on); while a sentence waits for "sahi hai": its read-back again
//   hold       = send, the moment the hold time is reached (rising tone while held, "sent" chime).
// Cut at press: the sentence ends where the FIRST key of the gesture went down (audio.markTurn),
// so the hold, the tap and its 400 ms window are never part of her answer.
// A press while Kalam is talking only stops the talking. Key repeat is ignored.
const keyTurns = () => (S().turnMode || exam?.turnMode) === 'key';
const holdTime = () => S().holdMs || exam?.holdMs || 1000;
// An answer turn the key steers: listening for her answer, not already sent.
const keyTurnOpen = () => stateName() === 'LISTENING' && !!S().turn && !S().turn.sending && !transcribing;
// A read-back waits for her "sahi hai" (the mic is open for it): a double tap hears it again.
const keyConfirmOpen = () => stateName() === 'CONFIRMING' && !!listening && !transcribing && !speaking;
const press = { src: null, timer: null, stopTone: null, mark: null };   // mark = audio.markTurn() of the gesture
let gesture = null;       // audio.createKeyGesture(), made for this exam's hold time

function gestureObj() {
  const make = mods.audio?.createKeyGesture;
  if (typeof make !== 'function') return null;
  if (!gesture || gesture.holdMs !== holdTime()) gesture = make({ holdMs: holdTime() });
  return gesture;
}

function pressStart(src) {
  const g = gestureObj();
  if (!g || g.pressing) return;                      // already down (key and button together)
  if (speaking) { interruptSpeech(); return; }       // stop the voice; that press does nothing else
  if (!keyTurnOpen() && !keyConfirmOpen()) return;   // nothing a key means right now
  const second = g.waiting;                          // a tap waits: this may make it a double tap
  const mark = keyTurnOpen() ? audio?.markTurn?.() ?? null : null;
  const late = g.down(performance.now());            // a tap whose window already passed comes out first
  runGesture(late);
  if (!second || late.length) press.mark = mark;     // a new gesture: it ends here; a second press keeps the first mark
  press.src = src;
  // The rising tone only where a hold sends (an answer turn), never while confirming.
  if (keyTurnOpen() && !QUIET) press.stopTone = audio?.holdTone?.(holdTime()) || null;
  scheduleGesture();
  renderSoon();
}

function pressEnd(src) {
  const g = gesture;
  if (!g || !g.pressing || (src && press.src !== src)) return;
  stopHoldTone();
  runGesture(g.up(performance.now()));
  renderSoon();
}

// Carry out finished gestures (each one gets the mark of where it started), then time the next.
function runGesture(actions) {
  for (const a of actions) {
    const cut = press.mark;
    press.mark = null;
    stopHoldTone();
    if (finished || transcribing) continue;          // her sentence is with the ear: a late gesture means nothing
    const type = a.type === 'hold' ? 'key_hold' : a.type === 'double' ? 'key_double' : 'key_tap';
    feed({ type, now: vnow() }, cut);                // hold: the machine plays the "sent" chime
  }
  scheduleGesture();
}

// One timer: the hold threshold while the key is down, or the end of the double-tap window.
function scheduleGesture() {
  clearTimeout(press.timer);
  press.timer = null;
  const due = gesture?.nextDue;
  if (due == null) return;
  press.timer = setTimeout(() => {
    press.timer = null;
    if (gesture) runGesture(gesture.due(performance.now()));
    renderSoon();
  }, Math.max(0, due - performance.now()) + 1);
}

function stopHoldTone() {
  const stop = press.stopTone;
  press.stopTone = null;
  try { stop?.(); } catch { /* ignore */ }
}
function clearPress() {
  clearTimeout(press.timer);
  stopHoldTone();
  gesture?.reset();
  Object.assign(press, { src: null, timer: null, mark: null });
}

function onKeyDown(e) {
  if (!exam || finished || $('exam').hidden) return;
  if (e.key === 'Escape') { e.preventDefault(); togglePause(); return; }
  if (e.code === 'Space' || e.key === ' ') {
    e.preventDefault();
    if (e.repeat || stateName() === 'PAUSED') return;
    if (keyTurns()) { pressStart('key'); return; }
    if (speaking) interruptSpeech();
    else if (listening && audio && !noMic) {   // push-to-talk: capture from now until Space is released
      pushToTalk = true;
      audio.startNow({ mode: listening.mode });
      renderSoon();
    }
  }
}
function onKeyUp(e) {
  if (!exam || finished || $('exam').hidden) return;
  if (!(e.code === 'Space' || e.key === ' ')) return;
  if (keyTurns()) { e.preventDefault(); pressEnd('key'); return; }
  if (pushToTalk) {
    pushToTalk = false;
    audio?.endNow?.();
  }
}

// The big button: pointer down / up timing, same as Space. No click handler on purpose, so a
// focused button never fires twice from the keyboard.
function wireTurnButton() {
  const b = $('turn-btn');
  b.addEventListener('pointerdown', (e) => {
    if (e.button !== 0 || !exam || finished || stateName() === 'PAUSED') return;
    e.preventDefault();
    try { b.setPointerCapture(e.pointerId); } catch { /* fine without */ }
    pressStart('pointer');
  });
  for (const type of ['pointerup', 'pointercancel', 'lostpointercapture']) {
    b.addEventListener(type, () => pressEnd('pointer'));
  }
  b.addEventListener('contextmenu', (e) => e.preventDefault());   // long touch: no menu
}

function wireUi() {
  $('setup-form').addEventListener('submit', onStart);
  $('paper').addEventListener('change', () => onPaperChange(true));
  for (const id of ['student', 'minutes', 'extra', 'lang', 'turn-mode', 'hold', 'auto-send']) $(id).addEventListener('change', savePrefs);
  wireTurnButton();
  $('lang').addEventListener('change', renderPills);   // the voice pill is per language
  $('mic-btn').addEventListener('click', toggleMicTest);
  $('voice-btn').addEventListener('click', testVoice);
  $('pause-btn').addEventListener('click', (e) => { e.currentTarget.blur(); togglePause(); });
  $('resume-btn').addEventListener('click', togglePause);
  $('end-btn').addEventListener('click', () => {
    if (confirm('End the exam now? Lines already confirmed are kept; anything not confirmed is not written.')) {
      $('paused').hidden = true;
      finishExam('invigilator');
    }
  });
  $('print-btn').addEventListener('click', () => window.print());
  $('new-btn').addEventListener('click', () => {
    const keep = new URLSearchParams();
    for (const k of ['debug', 'quiet']) if (params.has(k)) keep.set(k, params.get(k));
    location.href = location.pathname + (keep.toString() ? '?' + keep : '');
  });
  $('sheet-body').addEventListener('click', (e) => { const li = e.target.closest('.line'); if (li) playLine(li); });
  $('sheet-body').addEventListener('keydown', (e) => {
    const li = e.target.closest?.('.line');
    if (li && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); playLine(li); }
  });
  document.addEventListener('keydown', onKeyDown);
  document.addEventListener('keyup', onKeyUp);
}

function showLastSheetLink() {
  const id = prefs.get('lastSession', null);
  if (!id || params.get('sheet')) return;
  const p = $('last-sheet');
  p.hidden = false;
  p.innerHTML = `Last exam on this computer: <a href="?sheet=${encodeURIComponent(id)}">open its answer sheet</a>.`;
}

// ---------------------------------------------------------------------------------------------
// Debug hooks (?debug=1): drive the machine without a microphone.
// ---------------------------------------------------------------------------------------------
function snapshot() {
  let core = null;
  try { core = JSON.parse(JSON.stringify(machine?.state ?? null)); } catch { core = String(machine?.state); }
  return {
    screen: ['setup', 'exam', 'sheet'].find((s) => !$(s).hidden), state: stateName(), shown: exam ? displayState() : 'SETUP',
    core, q: S().q ?? null, total: exam?.paper?.questions?.length || 0, pending: S().pending ?? null, lines: S().lines ?? [],
    heard: view.heard, saying: view.saying, listening: listening?.mode || null, speaking, transcribing, calibrating, paused: stateName() === 'PAUSED',
    finished, queue: queue.map((f) => f.type), sessionId: exam?.id || null, local: !!exam?.local,
    remainingMs: S().remainingMs ?? null, timerStarted: !!S().timer?.started, log: localLog.map((r) => ({ type: r.type, data: r.data, seq: r.seq })),
    turnMode: S().turnMode ?? null, turn: S().turn ?? null, audioTurn: audio?.state?.turn ?? null, checking,
    // One-key v2: the key is down / a tap waits 400 ms for a possible second press; the guard's setting.
    pressing: !!gesture?.pressing, keyWaiting: !!gesture?.waiting, autoSendMs: S().autoSendMs ?? null,
  };
}

function exposeDebug() {
  window.kalamDebug = {
    inject: (event) => feed(event),                 // any machine event; returns the effects
    state: snapshot,
    trail: () => debugTrail.slice(),
    // Push a WAV through the real pipeline (ear + clip upload + log), as if she had spoken it.
    feedWav: async (src, mode) => {
      const buf = typeof src === 'string' ? await (await fetch(src)).arrayBuffer() : await asArrayBuffer(src);
      const m = mode || listening?.mode || 'answer';
      listening = null;
      return processWav(buf, m);
    },
    // Play a 16 kHz WAV into the capture path (VAD, echo gate, utterance) as if the mic heard it.
    // Key mode: the WAV goes into her open sentence; send it with kalamDebug.key('hold').
    hear: async (src) => {
      const a = audioObj();
      const buf = typeof src === 'string' ? await (await fetch(src)).arrayBuffer() : await asArrayBuffer(src);
      const samples = mods.audio.parseWav(buf).channels[0];
      if (noMic && listening) {   // arm the VAD (no mic to open)
        a.listen(listening.key ? { mode: listening.mode, end: 'key', keep: true, paused: listening.paused } : { mode: listening.mode });
      }
      const all = new Float32Array(samples.length + 16000 * 2);    // + 2 s of quiet ends the utterance
      all.set(samples);
      for (let i = 0; i < all.length; i += 3200) { a.feed(all.subarray(i, i + 3200)); await sleep(0); }
    },
    // One-key turns, straight into the machine (no 400 ms window, no cut): 'tap' = pause / resume
    // thinking, 'double' = review (or the read-back again while confirming), 'hold' = send.
    // Real key timing: Space keydown / keyup (Playwright keyboard.down / up) or press() below.
    key: (kind = 'tap') => feed({ type: kind === 'hold' ? 'key_hold' : kind === 'double' ? 'key_double' : 'key_tap', now: vnow() }),
    // A timed press through the real gesture path (as the on-screen button): held `ms`, then released.
    // press(150) = a tap (acts 400 ms later), press(150) twice within 400 ms = a double tap, press(1200) = send.
    press: async (ms = 150) => {
      pressStart('debug');
      await sleep(Math.max(0, Number(ms) || 0));
      pressEnd('debug');
    },
    advance: (ms) => { debugOffset += Number(ms) || 0; },   // jump the exam clock forward
    // Say a sentence without a mic: words get p=0.95, or 0.3 at the `unsure` indices.
    utter: (text, { unsure = [], clipId = null } = {}) => {
      const words = String(text).trim().split(/\s+/).filter(Boolean)
        .map((w, i) => ({ w, p: unsure.includes(i) ? 0.3 : 0.95, start: i * 0.4, end: i * 0.4 + 0.35 }));
      listening = null;
      view.heard = text;
      return feed({ type: 'utterance', text, words, unsure, clipId, now: vnow() });
    },
    pause: togglePause,
    interrupt: interruptSpeech,
    start: (opts = {}) => {                         // fill the setup form and press Start
      if (opts.student != null) $('student').value = opts.student;
      if (opts.paper) $('paper').value = opts.paper;
      if (opts.minutes != null) $('minutes').value = opts.minutes;
      if (opts.extra != null) $('extra').value = opts.extra;
      if (opts.lang) $('lang').value = opts.lang;
      if (opts.turnMode) $('turn-mode').value = opts.turnMode === 'auto' ? 'auto' : 'key';   // 'key' (default) | 'auto'
      if (opts.holdMs) $('hold').value = (opts.holdMs / 1000).toFixed(1);
      if (opts.autoSendMs != null) setAutoSend(opts.autoSendMs);   // 0 = off, 10000 / 15000 / 20000 / 30000
      return onStart();
    },
    idle: async (timeout = 15000) => {              // resolves when nothing is queued or running
      const t0 = Date.now();
      while (Date.now() - t0 < timeout) {
        if (!pumping && !queue.length && !transcribing && !calibrating && !speaking) { renderExam(); return true; }
        await sleep(40);
      }
      return false;
    },
    flush: () => logChain,
  };
  console.info('[kalam] debug hooks ready: window.kalamDebug');
}

// ---------------------------------------------------------------------------------------------
// Boot: the setup screen is usable before models (or even modules) are ready.
// ---------------------------------------------------------------------------------------------
async function boot() {
  wireUi();
  if (params.get('sheet')) { showScreen('sheet'); $('sheet-msg').textContent = 'Loading the answer sheet…'; }
  restorePrefs();
  if (DEBUG) exposeDebug();
  await Promise.all([loadPapers(), loadModules().then(initEngines)]);
  restorePrefs();
  renderPills();
  showLastSheetLink();
  const sheetId = params.get('sheet');
  if (sheetId) await showSheet(sheetId);
}

boot();
