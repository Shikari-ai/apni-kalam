// Apni Kalam: the page. DOM + wiring between the pure state machine (core.js), capture and
// playback (audio.js), the speech engines (engines.js) and the server's session API.
// Nothing here edits her words: what the ear returns goes to core.js and to the log unchanged.

const $ = (id) => document.getElementById(id);
const params = new URLSearchParams(location.search);
const DEBUG = params.has('debug') && params.get('debug') !== '0';
const QUIET = DEBUG && params.get('quiet') === '1';   // debug only: no sound, speech "ends" at once

const SAMPLE_PAPERS = ['science-hi', 'english', 'mixed-hinglish', 'maths-hi'];   // fallback when there is no /api/papers
const TICK_MS = 250;              // how often time goes into the machine
const CALIBRATE_MS = 3000;        // "teen second chup rahiye"
const WORK_TICK_MS = 900;         // soft tick while the ear is transcribing
const STT_WAIT_MS = 180000;       // keep retrying while the model is still loading (503)
// One-key turns (docs/ONE_KEY_SPEC.md)
const KEY_REPLY_END_MS = 1000;    // key mode: "sahi hai" / "galat" ends after ~1 s of quiet
const REPLY_MAX_MS = 8000;        // a yes/no reply never runs 8 s: a longer one is the room, not her
const CMD_SEGMENT_MS = 3000;      // key mode: speech up to this long is checked for a spoken command
const MIN_SEND_MS = 300;          // key mode: a sent sentence shorter than this holds nothing to write
// One-key v2 (docs/ONE_KEY_V2.md)
const SPEECH_TAIL_MS = 500;       // auto-send: the sentence ends this long after her last speech
const AUTO_SEND_DEFAULT_S = 15;   // setup "Auto-send after silence" (Off / 10 / 15 / 20 / 30 s)

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
// Per-browser conveniences (paper, minutes, look). One exam thing: 'active', the running exam's
// id and key until it finishes, so a crash or a reload can go back to it (checkResume).
const prefs = {
  get(k, d) { try { const v = localStorage.getItem('kalam.' + k); return v == null ? d : JSON.parse(v); } catch { return d; } },
  set(k, v) { try { localStorage.setItem('kalam.' + k, JSON.stringify(v)); } catch { /* private mode */ } },
};

function httpError(r) { const e = new Error(`HTTP ${r.status} ${r.url}`); e.status = r.status; return e; }
async function getJSON(url, headers = {}) {
  const r = await fetch(url, { cache: 'no-store', headers });
  if (!r.ok) throw httpError(r);
  return r.json();
}
async function postJSON(url, body, headers = {}) {
  const r = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json', ...headers }, body: JSON.stringify(body) });
  if (!r.ok) throw httpError(r);
  return r.json();
}

// Who may read and write (server/access.py). Each exam's key: only the tab that started the exam
// may add to its log and recordings, and read them back. The teacher PIN, if the teacher set one,
// is asked once and kept for this tab. Both live in sessionStorage (this tab only), never in a URL.
const auth = (() => {
  let keys = {};
  let pin = '';
  try { keys = JSON.parse(sessionStorage.getItem('kalam.keys') || '{}') || {}; pin = sessionStorage.getItem('kalam.pin') || ''; } catch { /* private mode: memory only */ }
  const save = () => { try { sessionStorage.setItem('kalam.keys', JSON.stringify(keys)); if (pin) sessionStorage.setItem('kalam.pin', pin); else sessionStorage.removeItem('kalam.pin'); } catch { /* fine */ } };
  return {
    key: (sid) => (sid && keys[sid]) || '',
    setKey(sid, k) { if (sid && k) { keys[sid] = k; save(); } },
    get pin() { return pin; },
    setPin(p) { pin = String(p || '').trim(); save(); },
    headers(sid) {
      const h = {};
      if (sid && keys[sid]) h['X-Kalam-Key'] = keys[sid];
      if (pin) h['X-Kalam-Pin'] = pin;
      return h;
    },
  };
})();
// The teacher PIN, asked when the server says it is needed. '' if she cancels.
function askPin(why) {
  const p = window.prompt(`${why}\nTeacher PIN:`) || '';
  auth.setPin(p);
  return p;
}

// ---------------------------------------------------------------------------------------------
// Modules. Loaded dynamically so the setup screen still works if one of them is missing or broken.
// ---------------------------------------------------------------------------------------------
const mods = {};
const modErrors = {};
async function loadModules() {
  const want = { core: './core.js', lang: './lang.js', audio: './audio.js', engines: './engines.js', seal: './seal.js' };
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
  let text = typeof r.text === 'string' ? r.text : '';
  let words = Array.isArray(r.words) ? r.words : [];
  let heardAll = null;
  // "Kalam, <command>", then the room talking in the same clip: her command is the part before the
  // pause (lang.js commandHead); the rest was never hers.
  try {
    const h = text && mods.lang?.commandHead ? mods.lang.commandHead(text, words) : null;
    if (h) { heardAll = text; text = h.text; words = h.words; }
  } catch { /* as heard */ }
  return {
    text,
    words,
    ...(heardAll ? { heard_all: heardAll } : {}),
    lang: r.lang, duration: r.duration, ms: r.ms,
    dropped: !!r.dropped, drop_reason: r.drop_reason ?? null,
    no_speech_prob: r.no_speech_prob, avg_logprob: r.avg_logprob,
    // Second listen with the command vocabulary (short answers only): used to spot
    // "Kalam, ..." commands, never written into her answer.
    alt: typeof r.alt_text === 'string' ? r.alt_text : '',
    // mode=digits: the exam-code digit the server picked (0-9, "undo"), or null: not clear
    digit: Number.isInteger(r.digit) || r.digit === 'undo' ? r.digit : null,
    digitP: typeof r.digit_p === 'number' ? r.digit_p : null,
    code: typeof r.code === 'string' ? r.code : null,       // whole-code mode: the best code on this laptop
    codeP: typeof r.code_p === 'number' ? r.code_p : null,
    texts: Array.isArray(r.texts) ? r.texts : [],              // whole-code mode: one transcript per language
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
  // The teacher's key words first ("भाप, आलिंद, ..."), at most 150 characters: a longer hint ran the
  // 4 GB laptop GPU out of memory (e2e 1 Dec; the server now decodes again without it if that happens).
  let kw = Array.isArray(exam?.paper?.keywords) ? exam.paper.keywords.join(', ') : '';
  if (kw.length > 150) kw = kw.slice(0, 150).replace(/,[^,]*$/, '');   // whole words only
  return ((kw ? kw + '। ' : '') + String(text).slice(0, 220)).slice(0, 400);
}

// The command double-check (which damaged wake words still count) is lang.js commandFromAlt.

// The ear. input = the clip from audio.js (or a WAV); mode = answer | reply | command.
async function transcribe(input, mode, lang, onWait, prompt = '') {
  lang = lang || exam?.lang || 'hi';
  const math = mode === 'answer' && !!exam?.paper?.math;   // maths paper: the server's maths ear (asr.py MATH_PROMPT)
  if (stt) return normalizeStt(await stt.transcribe(input, { lang, mode, onWait, echo: lastSpoken, prompt, math }));
  const wav = input?.wav || input;
  const q = new URLSearchParams({ lang, mode });
  if (math) q.set('math', '1');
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

// Setup "Kalam listens to: Her voice only" (the default): voices quieter than hers do not keep or
// start her turn (audio.js nearTalker).
const focusVoiceOn = () => prefs.get('setup', null)?.focusVoice !== false;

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
    volume: VOLUMES[volIdx],          // the level chosen with the up / down arrows on this laptop
    vad: { nearTalker: focusVoiceOn() },   // her voice only (setup: Noisy room)
  });
  audio.on?.('mic', (open) => { micOpen = !!open; renderSoon(); });
  audio.on?.('device', (d) => {   // the chosen mic / speaker was missing: the default is used
    if (d?.kind === 'audio') return onAudioDevice(d);
    if (d?.kind === 'input') syncSpeaker();   // a headset's voice follows its mic (liveSpk)
    if (!d?.fallback) return;
    const what = d.kind !== 'input' ? 'The chosen speaker is not available: Kalam’s voice plays on the system default.'
      : d.reason === 'failed' ? 'The headset microphone did not start, so Kalam listens through the laptop microphone; its voice stays in the headphones.'
      : 'The chosen microphone is not connected: Kalam uses the system default.';
    if (exam) { flashFoot(what); logEvent('device_fallback', { kind: d.kind }); } else renderDevices(what, 'warn');
  });
  audio.on?.('segment', (clip) => onSegmentClip(clip));   // key mode: maybe "Kalam, ruko / likho"
  audio.on?.('turnfull', () => { if (machine && !finished) feed({ type: 'turn_full', now: vnow() }); });
  stt?.attach(audio);   // the browser ear (live link) follows the mic through this
  tts?.attach(audio);
  return audio;
}

// Capture too: asks for the microphone. Call from a click (it also unlocks playback).
// The chosen (or automatic: headset first) mic and speaker are applied first.
async function ensureMic() {
  const a = audioObj();
  if (!a) throw new Error('audio.js did not load' + (modErrors.audio ? ': ' + modErrors.audio : ''));
  await listDevices();
  const mic = chosenMic(), spk = chosenSpk();
  try { await a.setOutput?.(spk?.deviceId || ''); } catch { /* default speaker */ }
  if (a.setInput && !a.state.micReady) await a.setInput(mic?.deviceId || '');
  await a.unlock?.();
  const info = await a.init();
  if (!devs.labels) { await listDevices(); renderDevices(); }   // names appear after the first permission
  syncSpeaker();
  return Object.assign(a, { lastMic: info });
}

// ---------------------------------------------------------------------------------------------
// Microphone and speaker. A headset (wired or Bluetooth) is best: the mic sits at her mouth and
// Kalam's voice in her ears cannot echo back into it. "Automatic" (the default) takes a headset
// when one is plugged in, its own earpiece for the voice (same groupId), else the system default.
// The invigilator can pick any device; the choice is kept per browser (student mode uses it too).
// ---------------------------------------------------------------------------------------------
const HEADSET = /head ?set|head ?phone|ear ?phone|earbud|ear ?buds?|airpod|buds|bluetooth|hands-?free|\bbt\b|wireless|boat|jbl|sony|wh-|wf-|realme|oneplus|noise|skullcandy|sennheiser|logitech|hyperx|jabra|plantronics|poly\b|usb audio|usb headset|wired/i;
// Not a headset: the laptop's own devices, and virtual ones (ASUS / NVIDIA / Krisp noise cancelling,
// VB-Cable, Voicemeeter, Steam) that only pass the sound on to the laptop's speaker and mic.
const BUILT_IN = /array|realtek|internal|built-?in|integrated|laptop|webcam|camera|stereo mix|noise[- ]?cancel|asus utility|virtual(?! surround)|broadcast|krisp|voicemeeter|vb-audio|cable (?:in|out)|steam streaming/i;
// A Bluetooth headset has two speakers: "Headset … (Hands-Free)" (call mode) and "Headphones …"
// (music mode). While its mic is open Windows keeps it in call mode and the music one goes silent,
// so Kalam's voice goes to the call-mode speaker of the same headset.
const CALL_MODE = /^head ?set\b|hands-?free/i;
const devs = { inputs: [], outputs: [], known: new Set(), labels: false };
const devPref = () => prefs.get('devices') || { mic: 'auto', spk: 'auto' };
const isHeadset = (d) => !!d && HEADSET.test(d.label || '') && !BUILT_IN.test(d.label || '');
const realDevs = (list) => list.filter((d) => d.deviceId && d.deviceId !== 'default' && d.deviceId !== 'communications');
const shortLabel = (l) => String(l || '').replace(/\s*\([0-9a-f]{4}:[0-9a-f]{4}\)\s*$/i, '').trim();
// The headset's own name: "Headset (soundcore Q20i Hands-Free) (Bluetooth)" -> "soundcore q20i".
const devName = (l) => ((shortLabel(l).replace(/\s*\(bluetooth\)\s*$/i, '').match(/\(([^()]+)\)\s*$/) || [])[1] || '').replace(/\s*(?:hands-?free(?:\s+ag audio)?|stereo)\s*$/i, '').trim().toLowerCase();
// Is this headset's mic the one open right now (then the headset is in call mode)?
const callModeOn = (name) => !!name && !!audio?.state?.micReady && devName(audio.state.micLabel) === name;
const micIsOpen = (d) => !!d && !!audio?.state?.micReady && (audio.state.micDeviceId === d.deviceId || callModeOn(devName(d.label)));

async function listDevices() {
  const md = navigator.mediaDevices;
  if (!md?.enumerateDevices) return false;
  let all = [];
  try { all = await md.enumerateDevices(); } catch { return false; }
  devs.inputs = all.filter((d) => d.kind === 'audioinput');
  devs.outputs = all.filter((d) => d.kind === 'audiooutput');
  devs.labels = devs.inputs.some((d) => d.label);
  return true;
}

// What "Automatic" means right now.
function autoMic() { return realDevs(devs.inputs).find(isHeadset) || null; }
function chosenMic() {
  const pref = devPref();
  if (pref.mic && pref.mic !== 'auto') {
    return devs.inputs.find((d) => d.deviceId === pref.mic) || devs.inputs.find((d) => d.label && d.label === pref.micLabel) || null;
  }
  return autoMic();
}
function chosenSpk() {
  const pref = devPref();
  if (pref.spk && pref.spk !== 'auto') {
    return liveSpk(devs.outputs.find((d) => d.deviceId === pref.spk) || devs.outputs.find((d) => d.label && d.label === pref.spkLabel) || null);
  }
  return headsetSpk(chosenMic());                               // the same headset's earpiece
}
// The speaker of the chosen headset mic (same device or same name), else any headset, in the mode
// that plays now (liveSpk). No headset: null, i.e. the system default.
function headsetSpk(mic) {
  const outs = realDevs(devs.outputs).filter((d) => !BUILT_IN.test(d.label || ''));
  const name = mic ? devName(mic.label) : '';
  const same = outs.filter((d) => (mic?.groupId && d.groupId === mic.groupId) || (name && devName(d.label) === name));
  return liveSpk((same.length ? same : outs.filter(isHeadset))[0] || null);
}
// A Bluetooth headset plays in one mode at a time: call mode ("Headset … Hands-Free") while its mic
// is open, music mode ("Headphones …") otherwise; the other one is silent. So Kalam's voice goes to
// the mode in use, whichever of the two was chosen.
function liveSpk(d) {
  const name = d ? devName(d.label) : '';
  if (!name) return d || null;
  const call = callModeOn(name);
  if (CALL_MODE.test(d.label || '') === call) return d;
  return realDevs(devs.outputs).find((o) => devName(o.label) === name && CALL_MODE.test(o.label || '') === call) || d;
}
// The mic opened or changed: point Kalam's voice at the matching speaker (liveSpk).
function syncSpeaker() {
  const a = audio;
  if (!a?.setOutput) return;
  const id = chosenSpk()?.deviceId || '';
  if (id !== (a.state?.outputId || '')) a.setOutput(id).catch?.(() => {});
}

function renderDevices(msg, tone = '') {
  const mic = $('mic-device'), spk = $('spk-device');
  if (!mic || !spk) return;
  const pref = devPref();
  const sysName = (list) => shortLabel(list.find((d) => d.deviceId === 'default')?.label?.replace(/^Default\s*-\s*/i, '')) || '';
  const fill = (sel, list, cur, autoText) => {
    const opts = [`<option value="auto">${esc(autoText)}</option>`];
    realDevs(list).forEach((d, i) => opts.push(`<option value="${esc(d.deviceId)}">${esc(shortLabel(d.label) || `${sel === mic ? 'Microphone' : 'Speaker'} ${i + 1}`)}${isHeadset(d) ? ' · headset' : ''}</option>`));
    sel.innerHTML = opts.join('');
    sel.value = [...sel.options].some((o) => o.value === cur) ? cur : 'auto';
  };
  const am = autoMic();
  fill(mic, devs.inputs, pref.mic || 'auto', am ? `Automatic: ${shortLabel(am.label)} (headset)` : `Automatic: ${sysName(devs.inputs) || 'system default'}`);
  const as = headsetSpk(chosenMic());
  fill(spk, devs.outputs, pref.spk || 'auto', as ? `Automatic: ${shortLabel(as.label)}` : `Automatic: ${sysName(devs.outputs) || 'system default'}`);
  spk.disabled = !('setSinkId' in AudioContext.prototype) || !devs.outputs.length;
  const hint = $('dev-hint'), m = $('dev-msg');
  if (msg) { m.textContent = msg; hint.dataset.tone = tone; return; }
  const cm = chosenMic();
  if (!devs.labels) {
    m.textContent = 'Press Test mic once to see the names of the microphones and headphones on this laptop.';
    hint.dataset.tone = '';
  } else if (isHeadset(cm) && audio?.state?.micReady && !micIsOpen(cm)) {
    m.textContent = `The headset microphone did not start, so Kalam listens through ${shortLabel(audio.state.micLabel) || 'the laptop microphone'}; its voice stays in the headphones. To try the headset mic again, switch the headphones off and on.`;
    hint.dataset.tone = 'warn';
  } else if (isHeadset(cm)) {
    m.textContent = `Using the headset: ${shortLabel(cm.label)}. Close to her mouth, and no echo of Kalam’s voice.`;
    hint.dataset.tone = 'ok';
  } else {
    m.textContent = 'Wired or wireless headphones with a mic work best: the mic is close to her mouth, and Kalam’s voice in her ears cannot echo back into it.';
    hint.dataset.tone = '';
  }
}

// Point audio.js at the chosen devices (switches an open mic at once). force: open the mic again,
// even one that did not start before (she chose it again, or the headset came back).
async function applyDevices(force = false) {
  const a = audioObj();
  if (!a?.setInput) return;
  const mic = chosenMic(), spk = chosenSpk();
  try { await a.setOutput(spk?.deviceId || ''); } catch { /* default speaker */ }
  try { await a.setInput(mic?.deviceId || '', force); } catch (e) { console.warn('[kalam] mic switch', e); }
  syncSpeaker();
}

async function onDeviceChoice(kind) {
  const pref = { ...devPref() };
  const sel = $(kind === 'mic' ? 'mic-device' : 'spk-device');
  const d = (kind === 'mic' ? devs.inputs : devs.outputs).find((x) => x.deviceId === sel.value);
  pref[kind] = sel.value;
  pref[kind + 'Label'] = d?.label || '';
  prefs.set('devices', pref);
  if (kind === 'mic') { checks.mic = false; checks.micFail = ''; renderChecks(); renderPills(); }
  await applyDevices(kind === 'mic');
  renderDevices();
}

// Plugged in or out (also mid-exam): refresh the lists; "Automatic" follows a new headset.
let headsetRetryAt = 0;
async function onDevicesChanged() {
  const before = new Set(devs.inputs.map((d) => d.deviceId));
  const had = chosenMic();
  await listDevices();
  const added = realDevs(devs.inputs).filter((d) => !before.has(d.deviceId));
  const now = chosenMic();
  const changed = (had?.deviceId || '') !== (now?.deviceId || '');
  let msg = '', tone = '';
  if (added.some(isHeadset) && devPref().mic === 'auto') { msg = `Headset connected: ${shortLabel(added.find(isHeadset).label)}. Kalam now listens through it.`; tone = 'ok'; }
  else if (had && !devs.inputs.some((d) => d.deviceId === had.deviceId)) { msg = `${shortLabel(had.label) || 'The chosen microphone'} was unplugged. Kalam uses ${now ? shortLabel(now.label) : 'the laptop microphone'} now.`; tone = 'warn'; }
  renderDevices(msg, tone);
  if (changed && !exam) { checks.mic = false; renderChecks(); renderPills(); }
  // A headset came back (switched off and on): its mic gets another try.
  const back = added.some(isHeadset) && Date.now() - headsetRetryAt > 15000;
  if (back) { headsetRetryAt = Date.now(); audio?.retryInputs?.(); }
  // Mid-exam: the paused exam (mic lost) reopens a mic on Resume; switch only between turns.
  if ((changed || (back && !exam && audio?.state?.micReady && !micIsOpen(now))) && (!exam || stateName() === 'PAUSED')) await applyDevices(back);
  else syncSpeaker();
  if (exam && stateName() === 'PAUSED' && pauseInfo.reason === 'mic' && now) flashFoot(`Microphone found: ${shortLabel(now.label)}. Press Resume.`);
}

function wireDevices() {
  $('mic-device')?.addEventListener('change', () => onDeviceChoice('mic'));
  $('spk-device')?.addEventListener('change', () => onDeviceChoice('spk'));
  navigator.mediaDevices?.addEventListener?.('devicechange', () => { onDevicesChanged(); });
  listDevices().then(() => renderDevices());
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

// The audio device died and audio.js rebuilt it (audioDead there). Back: Kalam tells her that what
// she said in that moment was lost (core 'mic_back'). Not back: audio.js reports 'mic_lost' and the
// exam pauses below.
function onAudioDevice(d) {
  if (d.dead) {
    console.warn('[kalam] audio device stopped:', d.why);
    if (exam) logEvent('audio_dead', { why: d.why, t: examSeconds() });
    return;
  }
  if (!d.recovered) return;
  if (exam) logEvent('audio_recovered', { why: d.why, ms: d.ms, t: examSeconds() });
  if (machine && exam && !finished) feed({ type: 'mic_back', now: vnow() });
}

function onAudioError(err) {
  const code = err?.code || '';
  console.warn('[kalam] audio:', code, err?.message);
  if (['mic_lost', 'mic_denied', 'mic_missing', 'mic_error'].includes(code)) syncSpeaker();
  if (code === 'audio_locked') { note('warn', 'Sound is blocked by the browser: click anywhere on the page once.'); return; }
  if (['mic_lost', 'mic_denied', 'mic_missing', 'mic_error'].includes(code) && exam && !finished && !noMic) {
    // "Mic nahi mil raha, invigilator ko bulaiye": stop the clock until someone fixes it.
    if (stateName() !== 'PAUSED') togglePause('mic');
    showPauseFault(code);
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
      m.setAttribute('aria-valuetext', lvl.db <= -50 ? 'Quiet' : lvl.db <= -20 ? 'Talking' : 'Loud');
      if (lvl.floor != null) { $('meter-floor').hidden = false; $('meter-floor').style.left = pct(lvl.floor) + '%'; }
    }
    if (exam) renderMicNoise();   // noisy-room chip (debounced), mic mini-meter, listening ring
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

let sessions = null;      // GET /api/sessions (newest first); null until it answers
let saveOk = null;        // the sessions API answers: true / false / null (not asked yet)
// What this page visit checked with the student (step 04). Never stored: every exam checks again.
const checks = { room: null, voice: null, mic: false, micFail: '' };
// Fields the invigilator changed in this visit: a paper's own time or language never overwrites them.
const touched = { minutes: false, extra: false, lang: false };
let startBlock = null;    // why Start is locked right now (null: it is not)

function setPill(id, tone, text, sub = '', title = '') {
  const el = $(id);
  if (!el) return;
  el.dataset.tone = tone;
  el.querySelector('.txt').textContent = text;
  const s = el.querySelector('.sub');
  if (s) { s.textContent = sub || ''; s.hidden = !sub; }
  el.title = title || '';
}

// The listening engine: 'ok' | 'loading' | 'idle' | 'checking' | 'bad' | 'none' | 'online' (browser speech).
// 'idle': the server answers but its speech model is neither ready, loading nor failed, so it never started
// (the server sets "loading" before its loader runs). Saying "loading" there would promise a wait that never ends.
const earIdle = () => { const a = health?.asr; return !!a && !a.ready && !a.error && a.loading === false; };
function earState() {
  const info = mods.engines?.engineInfo;
  if (info?.checked) {
    const s = info.stt;
    if (s.kind === 'server') return s.ready ? 'ok' : s.error ? 'bad' : earIdle() ? 'idle' : 'loading';
    return s.kind === 'browser' ? 'online' : 'none';
  }
  if (health) { const a = health.asr || {}; return a.ready ? 'ok' : a.error ? 'bad' : earIdle() ? 'idle' : 'loading'; }
  if (healthFails > 0) return sttIsBrowser() ? 'online' : 'none';
  return 'checking';
}
// Kalam's voice in this language: 'ready' | 'fallback' | 'none' | 'checking'.
function voiceState(lang) {
  const info = mods.engines?.engineInfo;
  if (info?.checked) return (lang === 'en' ? info.tts.english : info.tts.hindi) || 'none';
  if (health) {
    const t = health.tts || {};
    if (t.ready && t.engine === 'piper' && t.voices?.[lang]) return 'ready';
    if (t.ready && t.engine && t.engine !== 'none') return 'fallback';
  }
  if (health || healthFails > 0) return globalThis.speechSynthesis ? 'fallback' : 'none';
  return 'checking';
}

// The Ready card's checklist (the .pill rows), the online-demo banner and the System details line.
function renderPills() {
  const lang = $('lang').value === 'en' ? 'en' : 'hi';
  const langName = lang === 'en' ? 'English' : 'Hindi';
  const info = mods.engines?.engineInfo?.checked ? mods.engines.engineInfo : null;
  const ear = earState();
  const earErr = info?.stt?.error || health?.asr?.error || '';
  const earModel = info?.stt?.model || health?.asr?.model || '';
  if (ear === 'ok') setPill('pill-ear', 'ok', 'Listening engine ready', 'Hindi and English, on this laptop', earModel);
  else if (ear === 'loading') setPill('pill-ear', 'wait', 'Listening engine is loading', 'This can take a minute after the laptop starts. Fill in the steps meanwhile.');
  else if (ear === 'checking') setPill('pill-ear', 'wait', 'Checking the listening engine…');
  else if (ear === 'online') setPill('pill-ear', 'warn', 'Listening: online demo', 'No Apni Kalam server here, so speech goes to Google.');
  else if (ear === 'idle') setPill('pill-ear', 'bad', 'Listening engine is not running', 'Its speech model has not started on this laptop. Restart Apni Kalam (docker compose up), then reload this page.');
  else if (ear === 'bad') setPill('pill-ear', 'bad', 'Listening engine did not start', 'Restart Apni Kalam on this laptop, then reload this page.', earErr);
  else setPill('pill-ear', 'bad', 'No listening engine', 'Start Apni Kalam on this laptop (docker compose up), then reload this page.', earErr);

  const v = voiceState(lang);
  if (v === 'ready') setPill('pill-voice', 'ok', `Kalam’s voice: ${langName} ready`);
  else if (v === 'fallback') setPill('pill-voice', 'warn', `Kalam’s voice: basic ${langName} voice`, 'It works, but sounds robotic. Play it to the student in step 04.');
  else if (v === 'checking') setPill('pill-voice', 'wait', 'Checking Kalam’s voice…');
  else setPill('pill-voice', 'bad', `No ${langName} voice`, 'The student would hear beeps only. Restart Apni Kalam on this laptop.');

  const micName = shortLabel(audio?.state?.micLabel || chosenMic()?.label || '');
  if (checks.mic) setPill('pill-mic', 'ok', 'Mic heard the student', micName ? `${micName}${isHeadset(chosenMic()) ? ' (headset)' : ''}` : '');
  else if (micTest) setPill('pill-mic', 'wait', 'Checking the mic…', 'Step 04: ask the student to say their name.');
  else if (checks.micFail) setPill('pill-mic', 'warn', 'Mic test did not work', checks.micFail);
  else setPill('pill-mic', 'todo', 'Mic not checked yet', 'Step 04: ask the student to say their name.');

  if (saveOk) setPill('pill-save', 'ok', 'Saving to this laptop');
  else if (saveOk === false) setPill('pill-save', 'warn', 'Not saving on this laptop', 'Answers stay in this browser only. Print the sheet at the end.');
  else setPill('pill-save', 'wait', 'Checking where answers are saved…');

  if (ear === 'online' || info?.online) setPill('pill-net', 'warn', 'Internet needed (online demo)');
  else if (info?.server || health) setPill('pill-net', 'ok', 'No internet needed');
  else if (ear === 'checking') setPill('pill-net', 'wait', 'Checking…');
  else setPill('pill-net', 'warn', 'No Apni Kalam server found');

  renderReady();
  renderEngineInfo(info);
}

function renderEngineInfo(info) {
  if (info) {
    const banner = info.banner;
    $('banner').hidden = !banner;
    if (banner) $('banner').querySelector('.banner-txt').textContent = banner + '.';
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
  // Without engines.js: straight from /api/health (the rows above read it too).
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
  // Teacher papers (teacher.html) first, then the samples. Short labels: the details sit under the select.
  const groups = [['teacher', 'Teachers’ papers'], ['sample', 'Sample papers']];
  for (const [source, label] of groups) {
    const ps = papers.filter((p) => (p.source || 'sample') === source);
    if (!ps.length) continue;
    const g = document.createElement('optgroup');
    g.label = label;
    for (const p of ps) {
      const o = document.createElement('option');
      o.value = p.id;
      o.textContent = p.title || p.id;
      g.append(o);
    }
    sel.append(g);
  }
  const wanted = new URLSearchParams(location.search).get('paper');   // teacher.html: "Start an exam with it"
  const saved = prefs.get('paper', null);
  if (wanted && papers.some((p) => p.id === wanted)) sel.value = wanted;
  else if (saved && papers.some((p) => p.id === saved)) sel.value = saved;
  else if (papers.some((p) => p.id === 'science-hi')) sel.value = 'science-hi';   // Hindi first
  onPaperChange(!prefs.get('setup', null) || !!wanted);   // first visit (or a new paper): language follows it
}

function currentPaper() { return papers.find((p) => p.id === $('paper').value) || null; }

// The paper's own time and language fill the form, unless the invigilator changed them in this visit.
function onPaperChange(setFromPaper) {
  const p = currentPaper();
  previewAll = false;
  renderPaperPreview(p);
  if (p && setFromPaper) {
    if ((p.lang === 'hi' || p.lang === 'en') && !touched.lang) $('lang').value = p.lang;
    if (Number.isInteger(p.minutes) && !touched.minutes) { $('minutes').value = p.minutes; autoExtra(); }
  }
  savePrefs();
  renderPills();   // the voice row is per language; this also refreshes the Ready card
}

const PREVIEW_ROWS = 5;   // a long paper shows its first questions and a "Show all" button
let previewAll = false;
const marksText = (m, lang) => (lang === 'en' ? `${m} ${m === 1 ? 'mark' : 'marks'}` : `${m} अंक`);
function paperTotal(p) {
  if (Number.isFinite(p?.total_marks)) return p.total_marks;
  const ms = (p?.marks || []).filter(Number.isInteger);
  return ms.length ? ms.reduce((a, b) => a + b, 0) : null;
}
const isTeacherPaper = (p) => (p?.source || 'sample') === 'teacher';

function renderPaperPreview(p) {
  const ol = $('paper-preview');
  const meta = $('paper-meta');
  ol.innerHTML = '';
  meta.innerHTML = '';
  ol.hidden = !p;
  if (!p) return;
  const lang = p.lang === 'en' ? 'en' : 'hi';
  const n = p.questions.length;
  const cut = !previewAll && n > PREVIEW_ROWS + 1;
  ol.lang = lang;
  p.questions.forEach((q, i) => {
    if (cut && i >= PREVIEW_ROWS) return;
    const li = document.createElement('li');
    const t = document.createElement('span');
    t.className = 'q-t';
    t.textContent = q;
    li.append(t);
    const m = p.marks?.[i];
    if (Number.isInteger(m)) {
      const b = document.createElement('span');
      b.className = 'marks';
      b.textContent = marksText(m, lang);
      li.append(b);
    }
    ol.append(li);
  });
  if (n > PREVIEW_ROWS + 1) {
    const li = document.createElement('li');
    li.className = 'more';
    li.lang = 'en';
    li.innerHTML = `<button type="button" id="preview-more" class="btn btn-sm btn-ghost" aria-expanded="${!cut}">${cut ? `Show all ${n} questions` : 'Show fewer'}</button>`;
    ol.append(li);
  }
  const total = paperTotal(p);
  const bits = [`<b>${n} question${n === 1 ? '' : 's'}</b>`];
  if (total != null) bits.push(`<b>${total} mark${total === 1 ? '' : 's'}</b>`);
  if (Number.isInteger(p.minutes)) bits.push(`<span>${p.minutes} min</span>`);
  bits.push(lang === 'en' ? '<span>English</span>' : '<span lang="hi">हिन्दी</span>');
  if (p.code) bits.push(`<span class="code-tag" title="Students say this code to open the paper">Exam code <b class="num">${esc(p.code.slice(0, 3))} ${esc(p.code.slice(3))}</b></span>`);
  meta.innerHTML = bits.join('<span class="dotsep" aria-hidden="true"></span>')
    + (isTeacherPaper(p) ? '<span class="tag" data-tone="info">Teacher’s paper</span>'
      : '<span class="tag" data-tone="sample">Sample paper</span>');
}

// Compensatory time: 20 minutes per hour, until the invigilator types their own.
const autoExtraFor = (min) => Math.min(180, Math.max(0, Math.round((Number(min) || 0) / 3)));
function autoExtra() { if (!touched.extra) $('extra').value = autoExtraFor($('minutes').value); }

function onSetupInput(e) {
  const id = e.target.id;
  if (id === 'minutes') { touched.minutes = true; autoExtra(); }
  if (id === 'extra') touched.extra = true;
  renderReady();
}

// Enter in a field moves to the next field. It never submits the form: only the Start button does.
function onSetupKey(e) {
  if (e.key !== 'Enter' || e.isComposing || !(e.target instanceof HTMLInputElement)) return;
  e.preventDefault();
  if (e.target.type === 'radio' || e.target.type === 'checkbox') return;
  const order = [...$('setup-form').elements].filter((el) => (el instanceof HTMLInputElement || el instanceof HTMLSelectElement)
    && !el.disabled && el.tabIndex >= 0 && el.type !== 'radio' && el.offsetParent !== null);
  order[order.indexOf(e.target) + 1]?.focus();
}

let carried = false;      // the form opened with the last visit's paper and settings
function resetSetup() {
  try { localStorage.removeItem('kalam.setup'); } catch { /* private mode */ }
  Object.assign(touched, { minutes: false, extra: false, lang: false });
  $('minutes').value = 60;
  $('extra').value = 20;
  $('lang').value = 'hi';
  $('turn-mode').value = 'key';
  $('hold').value = '1.0';
  setAutoSend(AUTO_SEND_DEFAULT_S * 1000);
  $('theme').value = 'yellow';
  $('text-size').value = '36';
  if ($('focus-voice')) $('focus-voice').value = 'on';   // Noisy room: "Her voice only" is the default
  carried = false;
  $('carry').hidden = true;
  onPaperChange(true);   // the paper stays; its own time and language apply again
}

const THEME_NAMES = { yellow: 'Yellow on black', white: 'White on black', light: 'Black on white' };
const SIZE_NAMES = { 36: 'Large', 48: 'Extra large', 64: 'Huge' };
const firstName = (n) => (n || '').trim().split(/\s+/)[0] || '';
const fmtTimeOfDay = (d) => d.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });

// What the Ready card says, and whether Start is locked. Only the listening engine locks it:
// without it the student would sit in practice with nothing answering.
function readyState(cfg) {
  const ear = earState();
  if (ear === 'loading' || ear === 'checking') {
    return { tone: 'wait', word: 'Not ready yet', block: ear === 'loading' ? 'Waiting for the listening engine…' : 'Checking the system…',
      why: ['info', 'Start unlocks as soon as the listening engine is ready.'] };
  }
  if (ear === 'bad' || ear === 'none' || ear === 'idle') {
    return { tone: 'bad', word: 'Cannot start yet', block: ear === 'idle' ? 'The listening engine is not running' : 'The listening engine is not working',
      why: ['bad', `<b>Kalam cannot hear the student.</b> Restart Apni Kalam on this laptop, then reload this page.${ear === 'idle' ? '' : ' System details (below) say what went wrong.'}`] };
  }
  if (!cfg.paper) return { tone: 'wait', word: 'Pick a question paper' };
  if (!cfg.student) return { tone: 'warn', word: 'Add the student’s name' };
  if (voiceState(cfg.lang) === 'none') return { tone: 'warn', word: 'Ready, but without a voice', why: ['warn', 'There is no voice for this language: the student would hear beeps only.'] };
  if (!checks.mic) return { tone: 'warn', word: 'Almost ready', why: ['info', 'Mic not checked yet. Step 04 takes 30 seconds.'] };
  return { tone: 'ok', word: 'Ready' };
}

const NOTE_ICONS = { ok: 'i-check', good: 'i-check', warn: 'i-warn', bad: 'i-alert', info: 'i-info' };
function renderReady() {
  const cfg = readSetup();
  const r = readyState(cfg);
  $('ready-card').dataset.ready = r.tone;
  setText($('ready-word'), r.word);
  $('ready-ico').className = 'ico ' + ({ ok: 'i-check', wait: 'i-wait', warn: 'i-alert', bad: 'i-alert' }[r.tone]);
  const why = $('ready-why');
  why.hidden = !r.why;
  if (r.why) {
    why.dataset.tone = r.why[0];
    setHTML(why, `<span class="ico ${r.tone === 'wait' ? 'i-wait' : NOTE_ICONS[r.why[0]]}" aria-hidden="true"></span><span>${r.why[1]}</span>`);
  }

  // Start: locked only by the listening engine (never in ?debug, which drives the exam without one).
  startBlock = r.block && !DEBUG ? r.block : null;
  const btn = $('start-btn');
  if (!starting) btn.disabled = !!startBlock;
  const first = firstName(cfg.student);
  setHTML(btn, startBlock
    ? `<span class="ico i-wait" aria-hidden="true"></span><span>${esc(startBlock)}</span>`
    : `<span>${esc(first ? `Start exam for ${first}` : 'Start exam')}</span> <span class="ico i-arrow" aria-hidden="true"></span>`);

  // "This exam": the live summary, plus the one-line version on the phone's Start bar.
  const p = cfg.paper;
  const total = cfg.minutes + cfg.extra;
  const how = cfg.turnMode === 'key' ? `One key, hold ${(cfg.holdMs / 1000).toFixed(1)} s` : 'Hands-free';
  const roll = cfg.roll ? ` <span class="su-roll">Roll ${esc(cfg.roll)}</span>` : '';
  const lines = [cfg.student ? `<p class="who"><b>${esc(cfg.student)}</b>${roll}</p>` : `<p class="who need"><b>Add the student’s name</b>${roll}</p>`];
  if (p) {
    const pt = paperTotal(p);
    const tag = isTeacherPaper(p) ? '<span class="tag" data-tone="info">Teacher’s</span>' : '<span class="tag" data-tone="sample">Sample</span>';
    lines.push(`<p><span lang="${p.lang === 'en' ? 'en' : 'hi'}">${esc(p.title || p.id)}</span> ${tag} · ${p.questions.length} question${p.questions.length === 1 ? '' : 's'}${pt != null ? ` · ${pt} marks` : ''}</p>`);
  } else lines.push('<p class="need"><b>Pick a question paper</b></p>');
  lines.push(`<p><b class="num">${total} min</b> (${cfg.minutes} + ${cfg.extra}) · ${cfg.lang === 'en' ? 'English' : 'Hindi'} · ${how} · ${THEME_NAMES[cfg.theme]}, ${SIZE_NAMES[cfg.textSize]}</p>`);
  setHTML($('exam-summary'), lines.join(''));
  setHTML($('dock-sum'), `<span class="ico ${({ ok: 'i-check', wait: 'i-wait', warn: 'i-alert', bad: 'i-alert' })[r.tone]}" data-tone="${r.tone}" aria-hidden="true"></span><span>${esc([r.word, cfg.student, `${total} min`, cfg.turnMode === 'key' ? 'One key' : 'Hands-free'].filter(Boolean).join(' · '))}</span>`);

  // Step 02: total time and the expected end; "Set from this paper" while the time is the paper's own.
  setHTML($('total-line'), `<span class="ico i-clock" aria-hidden="true"></span><span>Total <b>${cfg.minutes} + ${cfg.extra} = ${total} min</b></span><span>· ends about <b>${esc(fmtTimeOfDay(new Date(Date.now() + total * 60000)))}</b> if started now</span>`);
  $('minutes-from').hidden = !(p && Number.isInteger(p.minutes) && cfg.minutes === p.minutes);

  // Exam options: what is set, visible while the section is closed.
  const isDefault = cfg.holdMs === 1000 && cfg.autoSendMs === AUTO_SEND_DEFAULT_S * 1000 && cfg.theme === 'yellow' && cfg.textSize === '36';
  const opt = [];
  if (cfg.turnMode === 'key') opt.push(`hold ${(cfg.holdMs / 1000).toFixed(1)} s`, cfg.autoSendMs > 0 ? `auto-send ${Math.round(cfg.autoSendMs / 1000)} s` : 'auto-send off');
  opt.push(`${THEME_NAMES[cfg.theme]}, ${SIZE_NAMES[cfg.textSize]}`);
  setText($('options-sum'), (isDefault ? 'Defaults are fine · ' : 'Set for this student · ') + opt.join(' · '));
}

// Recent exams (GET /api/sessions): the Ready card's "Saving" row, the Recent card, the hint under the name.
let recentLocked = false;   // a teacher PIN is set and this tab does not have it: past exams stay hidden
async function loadSessions(tries = 0) {
  try {
    const r = await getJSON('/api/sessions', auth.headers());
    sessions = Array.isArray(r) ? r : [];
    saveOk = true;
    recentLocked = false;
  } catch (e) {
    if (e.status === 403) { sessions = []; saveOk = true; recentLocked = true; }   // the server works; the list is the teacher's
    else {
      saveOk = false;
      if (tries < 30) setTimeout(() => { if (!exam) loadSessions(tries + 1); }, 10000);
    }
  }
  renderRecent();
  renderPills();
}
function unlockRecent() {
  if (askPin('Past exams on this laptop are for the teacher.')) loadSessions();
}
function sessionTime(s) {
  const t = Number(s?.created_ts) || Date.parse(s?.created || '');
  return Number.isFinite(t) && t > 0 ? new Date(t) : null;
}
function fmtWhen(d) {
  if (!d) return '';
  const day = (x) => new Date(x.getFullYear(), x.getMonth(), x.getDate()).getTime();
  const diff = Math.round((day(new Date()) - day(d)) / 86400000);
  if (diff === 0) return `Today ${fmtTimeOfDay(d)}`;
  if (diff === 1) return `Yesterday ${fmtTimeOfDay(d)}`;
  return `${d.getDate()} ${d.toLocaleString('en-US', { month: 'short' })}, ${fmtTimeOfDay(d)}`;
}
const sheetHref = (id) => `?sheet=${encodeURIComponent(id)}`;
function renderRecent() {
  if (recentLocked) {
    $('recent').hidden = false;
    $('recent-list').innerHTML = '<li><span class="what">Past exams are locked with the teacher PIN.</span>'
      + '<button type="button" class="btn btn-sm" id="recent-unlock">Unlock</button></li>';
    $('recent-unlock').addEventListener('click', unlockRecent);
    $('last-hint').hidden = true;
    return;
  }
  const list = (sessions || []).slice(0, 3);
  $('recent').hidden = !list.length;
  $('recent-list').innerHTML = list.map((s) => {
    const title = s.paper?.title || s.paper_id || 'Question paper';
    const who = s.student || 'Student';
    return `<li><span class="who">${esc(who)}${s.roll ? ` <span class="su-roll">Roll ${esc(s.roll)}</span>` : ''}</span>`
      + `<span class="what"><span lang="${s.paper?.lang === 'en' ? 'en' : 'hi'}">${esc(title)}</span> · ${esc(fmtWhen(sessionTime(s)))}</span>`
      + `<a class="btn btn-sm" href="${sheetHref(s.id)}"><span class="ico i-sheet" aria-hidden="true"></span>Open<span class="sr-only"> the answer sheet of ${esc(who)}</span></a></li>`;
  }).join('');
  const last = sessions?.[0];
  $('last-hint').hidden = !last;
  if (last) {
    const when = fmtWhen(sessionTime(last)).replace(/^(Today|Yesterday)/, (w) => w.toLowerCase());
    $('last-hint-txt').textContent = `Last exam on this laptop: ${last.student || 'Student'}${when ? ', ' + when : ''}.`;
  }
  showLastSheetLink();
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
    roll: ($('roll')?.value || '').trim().slice(0, 40),   // optional roll number (session.roll on the server)
    paper: currentPaper(),
    minutes: num('minutes', 60, 1, 300),
    extra: num('extra', 0, 0, 180),
    lang: $('lang').value === 'en' ? 'en' : 'hi',
    turnMode: $('turn-mode').value === 'auto' ? 'auto' : 'key',
    holdMs: Number.isFinite(hold) && $('hold').value !== '' ? Math.round(Math.min(1.5, Math.max(0.6, hold)) * 10) * 100 : 1000,
    autoSendMs: Number.isFinite(autoS) && $('auto-send').value !== '' ? Math.max(0, Math.round(autoS * 1000)) : AUTO_SEND_DEFAULT_S * 1000,
    theme: ['yellow', 'white', 'light'].includes($('theme')?.value) ? $('theme').value : 'yellow',
    textSize: ['36', '48', '64'].includes($('text-size')?.value) ? $('text-size').value : '36',
    focusVoice: $('focus-voice')?.value !== 'off',
  };
}

// Kept per browser: paper, time and accommodations. Never the student's name or roll number:
// the next student must not inherit the last one's name on their answer sheet.
function savePrefs() {
  const s = readSetup();
  prefs.set('setup', { minutes: s.minutes, extra: s.extra, lang: s.lang, turnMode: s.turnMode, holdMs: s.holdMs, autoSendMs: s.autoSendMs,
    theme: s.theme, textSize: s.textSize, focusVoice: s.focusVoice });
  audio?.vad?.setNearTalker?.(s.focusVoice);
  renderScreenPreview();
  if (s.paper) prefs.set('paper', s.paper.id);
  syncTurnFields();
  renderReady();
}
function restorePrefs() {
  const s = prefs.get('setup', null);
  if (!s) return;
  carried = true;
  $('carry').hidden = false;
  if (s.minutes) $('minutes').value = s.minutes;
  if (s.extra != null) $('extra').value = s.extra;
  if (s.minutes && s.extra != null) touched.extra = Number(s.extra) !== autoExtraFor(s.minutes);   // a chosen extra time stays
  if (s.lang) $('lang').value = s.lang;
  if (s.turnMode === 'auto' || s.turnMode === 'key') $('turn-mode').value = s.turnMode;
  if (['yellow', 'white', 'light'].includes(s.theme)) $('theme').value = s.theme;
  if (['36', '48', '64'].includes(s.textSize)) $('text-size').value = s.textSize;
  if (s.holdMs) $('hold').value = (s.holdMs / 1000).toFixed(1);
  if ($('focus-voice')) $('focus-voice').value = s.focusVoice === false ? 'off' : 'on';
  setAutoSend(s.autoSendMs);
  syncTurnFields();
}
// Pick the auto-send choice for a value in ms (unknown values keep the default).
function setAutoSend(ms) {
  const v = String(Math.round(Number(ms) / 1000));
  if (ms != null && [...$('auto-send').options].some((o) => o.value === v)) $('auto-send').value = v;
}
// The hold time and the auto-send guard only matter in key mode (hidden, not greyed, otherwise).
// The two answer-mode cards mirror #turn-mode, which is what the app reads.
function syncTurnFields() {
  const auto = $('turn-mode').value === 'auto';
  $('hold').disabled = auto;
  $('auto-send').disabled = auto;
  $('key-timing').hidden = auto;
  for (const r of document.querySelectorAll('input[name="turn-choice"]')) r.checked = r.value === (auto ? 'auto' : 'key');
}

function note(tone, text) {
  const n = $('start-note');
  n.className = 'note';
  const t = tone === 'good' ? 'ok' : tone;
  if (t) n.dataset.tone = t; else delete n.dataset.tone;
  n.innerHTML = text ? `<span class="ico ${NOTE_ICONS[t] || 'i-info'}" aria-hidden="true"></span><span>${esc(text)}</span>` : '';
}
function micStatus(tone, text) {
  const n = $('mic-status');
  n.className = 'mic-status';
  if (tone) n.dataset.tone = tone; else delete n.dataset.tone;
  n.innerHTML = text ? (tone ? `<span class="ico ${NOTE_ICONS[tone] || 'i-info'}" aria-hidden="true"></span>` : '') + `<span>${esc(text)}</span>` : '';
}
// Mic errors in words a teacher can act on (audio.js codes stay in the console).
function micErrorText(e) {
  const code = e?.code || '';
  if (code === 'mic_denied') return 'The browser blocked the microphone. Click the mic icon in the address bar, choose Allow, then try again.';
  if (code === 'mic_missing') return 'No microphone found. Plug in a mic or headset, then try again.';
  return `The microphone did not start${code ? ` (${code})` : ''}. Check it is plugged in and not used by another app, then try again.`;
}

// Mic test: measure the room, then transcribe one sentence so the invigilator sees the ear works.
// Step 04, three ticks: 1 the room (measured as the mic test starts), 2 the student hears Kalam
// (the invigilator answers Yes / No), 3 Kalam hears the student (one sentence written, then the
// test stops by itself). Tick 3 feeds the Ready card's "Mic heard the student" row.
let micTest = false;
function setMicBtn(running) {
  const btn = $('mic-btn');
  btn.setAttribute('aria-pressed', running ? 'true' : 'false');
  btn.querySelector('.b-t').textContent = running ? 'Stop mic test' : checks.mic ? 'Test again' : 'Test mic';
  btn.querySelector('.ico').className = 'ico ' + (running ? 'i-stop' : 'i-mic');
}
const roomVerdict = (f) => (f > -35 ? ['bad', 'Noisy', 'The room is noisy. Close the door, or move the mic closer to the student.']
  : f > -50 ? ['ok', 'OK', 'A little background noise. That is fine.'] : ['ok', 'Quiet', 'The room is quiet.']);
function renderChecks() {
  const mark = (li, state, n) => {   // state: 'done' | 'warn' | null
    li.toggleAttribute('data-done', state === 'done');
    li.toggleAttribute('data-warn', state === 'warn');
    li.querySelector('.n').innerHTML = state === 'done' ? '<span class="ico i-tick"></span>' : state === 'warn' ? '!' : String(n);
  };
  const tag = $('room-tag');
  if (checks.room != null) {
    const [tone, word, msg] = roomVerdict(checks.room);
    mark($('chk-room'), tone === 'ok' ? 'done' : 'warn', 1);
    tag.hidden = false;
    tag.dataset.tone = tone;
    tag.innerHTML = `<span class="ico ${tone === 'ok' ? 'i-tick' : 'i-warn'}" aria-hidden="true"></span>${word}`;
    $('room-msg').textContent = msg;
  } else { mark($('chk-room'), null, 1); tag.hidden = true; }
  mark($('chk-voice'), checks.voice === true ? 'done' : checks.voice === false ? 'warn' : null, 2);
  mark($('chk-mic'), checks.mic ? 'done' : checks.micFail ? 'warn' : null, 3);
}

async function toggleMicTest() {
  if (micTest) { stopMicTest(); micStatus('', 'Mic test stopped.'); renderPills(); return; }
  try { await ensureMic(); } catch (e) {
    checks.micFail = micErrorText(e);
    micStatus('bad', checks.micFail);
    renderChecks();
    renderPills();
    return;
  }
  micTest = true;
  checks.micFail = '';
  setMicBtn(true);
  $('mic-heard').hidden = true;
  micStatus('', 'Measuring the room. Please keep quiet for 2 seconds.');
  renderChecks();
  renderPills();
  let r = null;
  try { r = await audio.calibrate(2000); } catch (e) { console.warn('[kalam] calibrate failed', e); }
  if (!micTest) return;
  const f = typeof r?.floorDb === 'number' ? r.floorDb : lvl.floor;
  if (f != null) { lvl.floor = f; checks.room = f; meterSoon(); }
  renderChecks();
  micStatus('', 'Now ask the student to say their name.');
  audio.listen({ mode: 'answer' });
}

function stopMicTest() {
  if (!micTest) return;
  micTest = false;
  try { audio?.mute?.(); } catch { /* ignore */ }
  setMicBtn(false);
}

async function micTestUtterance(payload) {
  const wav = await toWav(payload);
  if (!wav) return;
  micStatus('', 'Heard speech. Writing it down…');
  try {
    const res = await transcribe(payload?.wav ? payload : wav, 'answer', $('lang').value, () => micStatus('', 'The listening engine is still loading. Waiting…'));
    if (res.dropped || !res.text) {
      micStatus('bad', 'Kalam heard nothing clear. Ask the student to speak a little louder, or move the mic closer.');
      if (micTest) audio.listen({ mode: 'answer' });
    } else {
      checks.mic = true;
      checks.micFail = '';
      const h = $('mic-heard');
      h.hidden = false;
      h.lang = $('lang').value === 'en' ? 'en' : 'hi';
      h.innerHTML = `<span class="lbl" lang="en">Kalam wrote</span>${esc(res.text)}`;
      stopMicTest();
      micStatus('good', 'Heard clearly. The mic test has stopped by itself.');
    }
  } catch (e) {
    checks.micFail = `The listening engine did not answer (${e.message}). Try again in a moment.`;
    micStatus('bad', checks.micFail);
    if (micTest) audio.listen({ mode: 'answer' });
  }
  renderChecks();
  renderPills();
}

async function testVoice() {
  const btn = $('voice-btn');
  const msg = $('voice-msg');
  btn.disabled = true;
  $('voice-ask').hidden = true;
  msg.textContent = 'Playing Kalam’s voice…';
  const va = audioObj();
  syncSpeaker();   // the speaker the exam will use (a headset's music mode until its mic opens)
  try { await va?.unlock?.(); } catch { /* the browser voice still works */ }
  const lang = $('lang').value === 'en' ? 'en' : 'hi';
  const text = lang === 'en'
    ? 'Hello. I am your pen. I will write exactly what you say.'
    : 'नमस्ते। मैं आपकी कलम हूँ। आप जो बोलेंगे, मैं वही लिखूँगा।';
  let played = true;
  try { await ttsSpeak(text, lang); } catch (e) {
    played = false;
    msg.textContent = `The voice did not play (${e.message}). Check the laptop volume, then play again.`;
  }
  btn.disabled = false;
  btn.querySelector('.b-t').textContent = 'Play again';
  if (played) { msg.textContent = 'Now ask the student.'; $('voice-ask').hidden = false; }
}
function answerVoiceCheck(heard) {
  checks.voice = heard;
  $('voice-ask').hidden = true;
  $('voice-msg').textContent = heard ? 'The student heard Kalam clearly.'
    : 'Turn the laptop volume up, or plug in headphones, then play again.';
  renderChecks();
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
    if (fx.type === 'log') {
      logEvent(fx.event, fx.data);
      if (fx.event === 'student_name' && exam && (exam.fromCode || exam.student === 'Student') && fx.data?.name) { exam.student = fx.data.name; renderSoon(); }
    }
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
    // Her voice level is learned in this exam (her practice name), never from the setup mic test
    // or the last student (review, 13 Dec).
    if (audio && !QUIET && !noMic) { audio.vad?.resetVoice?.(); r = await audio.calibrate(CALIBRATE_MS); }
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
    else if (mode === 'reply' && keyTurns()) audio.listen({ mode, endMs: KEY_REPLY_END_MS, maxMs: REPLY_MAX_MS });
    else audio.listen(mode === 'reply' ? { mode, maxMs: REPLY_MAX_MS } : { mode });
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
  else if (fx.op === 'discard') { turnGen++; a?.discardTurn?.(); }     // an empty sentence, left by an arrow key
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
  if (!exam && join.mode === 'listening' && !$('join').hidden) { joinUtterance(clip); return; }
  // A sent key-mode sentence the machine waits for is never stray, even when the app spoke just
  // before sending it (the auto-send says "Bhej raha hoon" first, and speaking closes `listening`).
  const awaited = clip?.reason === 'send' && ['LISTENING', 'PRACTICE'].includes(stateName()) && S().waitingFor === 'transcript';
  if (!machine || finished || (!listening && !awaited) || stateName() === 'PAUSED') return;   // stray audio: ignore
  const mode = listening?.mode || 'answer';
  listening = null;
  pushToTalk = false;
  // Key mode: she sent, but the sentence is (almost) empty: nothing to write, the machine buzzes.
  if (clip?.reason === 'send' && !(clip.ms >= MIN_SEND_MS)) { processWav(null, mode, clip); return; }
  toWav(clip).then((wav) => processWav(wav, mode, clip)).catch((e) => console.error('[kalam] utterance failed', e));
}

// Key mode: a short stretch of speech inside the sentence. Transcribed early (server ear only) to
// spot "Kalam, ruko / likho / suno", and any other command said on its own ("Kalam, next
// question" right after a saved line: sent at once, no key needed); anything else is her answer
// and simply stays in the sentence.
let turnGen = 0;          // bumps on each new sentence and each send: late checks are ignored
let checking = 0;         // command checks in flight
async function onSegmentClip(clip) {
  if (!machine || finished || !listening?.key || !['LISTENING', 'PRACTICE'].includes(stateName()) || transcribing) return;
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
  const isTurn = !!cmd && (mods.lang?.TURN_COMMANDS || []).includes(cmd.cmd);
  if (!isTurn) {
    // a command that is the whole sentence so far: the machine sends it now, as a hold would
    const alone = (audioObj()?.state?.turn?.segments ?? 0) <= 1;
    let bare = null;
    try { bare = mods.lang?.bareCommand?.(res.text) || null; } catch { bare = null; }
    if (alone && ((cmd && cmd.cmd !== 'unknown') || bare)) {
      console.info('[kalam] spoken command on its own, sending:', res.text);
      feed({ type: 'segment', text: res.text, seg: clip.seg ?? null, alone: true, now: vnow() });
    }
    return;
  }
  const wav = await toWav(clip);
  const clipId = wav ? await uploadClip(wav, 'command') : null;
  if (gen !== turnGen || finished) return;
  logEvent('stt', {
    text: res.text, words: res.words, unsure: [], clip_id: clipId, mode: 'command', kind: 'turn_command', lang,
    dropped: res.dropped, drop_reason: res.drop_reason, t: examSeconds(), clip_ms: clip.ms ?? null, end: 'segment',
  });
  feed({ type: 'segment', text: res.text, seg: clip.seg ?? null, clipId, now: vnow() });
}

// ---- Ctrl held: a command (core.js onCmdKey) --------------------------------------------------
// The user's idea (2 Dec 2026): she holds Ctrl, says a command ("अगला सवाल", "कितना टाइम बचा";
// "Kalam" optional) and lets go. It is recorded apart from her sentence (audio.js startCommand),
// heard with the command vocabulary, and never written into her answer. A tap does nothing.
const CMD_MIN_HOLD_MS = 300;
let cmdHeld = null;      // {at} while Ctrl is down and recording
function cmdKeyDown() {
  if (cmdHeld || !machine || finished || transcribing || gesture?.pressing) return;   // not while Space is down
  if (!['LISTENING', 'PRACTICE', 'CONFIRMING', 'CONFIRM_ACTION', 'SPEAKING'].includes(stateName())) return;
  const serverEar = stt ? stt.kind === 'server' : !!health;   // the browser ear (online demo): no Ctrl commands
  if (!serverEar || noMic || !audio?.startCommand) return;
  if (speaking) interruptSpeech();                             // her command cuts Kalam short
  if (!audio.startCommand()) return;
  cmdHeld = { at: performance.now() };
  renderSoon();
}
function cmdKeyUp() {
  const held = cmdHeld;
  cmdHeld = null;
  if (!held) return;
  const clip = audio?.endCommand?.();
  renderSoon();
  if (!clip || performance.now() - held.at < CMD_MIN_HOLD_MS) return;   // a tap (or Ctrl+key): nothing
  commandClip(clip).catch((e) => { transcribing = false; console.error('[kalam] Ctrl command failed', e); });
}
function cancelCmdKey() {
  if (!cmdHeld) return;
  cmdHeld = null;
  audio?.cancelCommand?.();
  renderSoon();
}
async function commandClip(clip) {
  if (!machine || finished) return;
  transcribing = true;
  renderSoon();
  const lang = curLang();
  const L = mods.lang;
  const wav = await toWav(clip);
  if (!QUIET) audio?.startTicking?.(WORK_TICK_MS);
  let res;
  try {
    res = wav && clip.ms >= 200 ? await transcribe(clip, 'command', lang) : normalizeStt({ dropped: true, drop_reason: 'no_audio' });
  } catch (e) {
    console.error('[kalam] Ctrl command: transcription failed', e);
    res = normalizeStt({ dropped: true, drop_reason: 'stt_error: ' + (e.code || e.message) });
  } finally { audio?.stopTicking?.(); }
  const text = res.dropped ? '' : String(res.text || '').trim();
  // A weak command in a loud room: score Kalam's command phrases, as for a spoken one ("did you say ...?").
  let guess = null;
  if (wav && text && L && !inPractice()) {
    const said = L.parseCommand(text) ? text : 'कलम ' + text;
    let cmd = null;
    try { cmd = L.parseCommand(said); } catch { cmd = null; }
    const total = S()?.total ?? 0;
    const weak = !cmd || cmd.cmd === 'unknown' || cmd.cmd === 'repeat_question'
      || (cmd.cmd === 'goto' && (!(cmd.arg >= 1 && cmd.arg <= total) || cmd.arg === S()?.q));
    if (weak) guess = await guessCommand(wav, said, cmd, lang, clip, true);
  }
  const clipId = wav ? await uploadClip(wav, 'command') : null;
  logEvent('stt', {
    text, words: res.words, unsure: [], clip_id: clipId, mode: 'command', kind: 'command_key', lang,
    dropped: res.dropped, drop_reason: res.drop_reason, ms: res.ms, t: examSeconds(),
    clip_ms: clip.ms ?? null, peak_db: clip.peakDb ?? null, floor_db: clip.floorDb ?? null, end: 'ctrl',
  });
  transcribing = false;
  view.heard = text || '(command not heard)';
  feed({ type: 'cmd_key', text, clipId, guess, heard: !!audio?.state?.turn?.heard, now: vnow() });
  renderSoon();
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
  // Her words or a command? The first listen, or the command double-check (a second listen
  // with the command vocabulary, short clips only) when the first missed or garbled a command
  // (lang.js resolveCommand: "कोलम लेक्स्ट सबाल", "अगला सवाल" with "Kalam" lost). If it is not a
  // known command, her words stay exactly as first heard.
  try {
    if (mods.lang?.resolveCommand) ({ cmd, text } = mods.lang.resolveCommand(text, res.dropped ? '' : res.alt));
    else cmd = text && mods.lang?.parseCommand ? mods.lang.parseCommand(text) : null;
  } catch { cmd = null; text = res.text; }
  // A command lost in loud noise: score Kalam's command phrases against this short clip; a clear
  // winner goes to the machine as a guess, and Kalam asks "did you say ...?" before acting.
  let guess = null;
  const total = S()?.total ?? 0;
  // weak: no command, a garbled "Kalam ...", the vague "repeat question", or a question that does not
  // exist or is the one she is already on ("कलम एक सवाल" on question 1)
  const weak = !cmd || cmd.cmd === 'unknown' || cmd.cmd === 'repeat_question'
    || (cmd.cmd === 'goto' && (!(cmd.arg >= 1 && cmd.arg <= total) || cmd.arg === S()?.q));
  if (!practice && mode === 'answer' && wav && !res.dropped && weak) guess = await guessCommand(wav, text, cmd, lang, clip);
  // "भाव नहीं भाप" while her line is read back: ask the server which word to swap, and for what.
  let fix = null;
  let fixTried = false;
  const waiting = S()?.pending;
  if (!practice && mode === 'reply' && wav && !res.dropped && waiting && !waiting.practice && !waiting.math
      && lang === 'hi' && mods.lang?.mayBeFix?.(text)) {
    fix = await fixWord(wav, text, waiting, lang);
    fixTried = !fix;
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
  feed({ type: 'utterance', text, words: res.words, unsure, clipId, guess, fix, fixTried, now: vnow(),
    dropReason: res.dropped ? res.drop_reason : null, speechMs: clip?.speechMs ?? null });
  renderSoon();
}

// The two optional helpers below (a word fix, a command guess) never hold the exam up: an answer that
// has not come in 45 s (a stalled server, a dropped connection) counts as no help, and the exam goes on
// as if they were not there (the same floor as an answer listen, engines.js serverTranscribe).
const HELPER_WAIT_MS = 45000;
const helperSignal = () => (typeof AbortSignal !== 'undefined' && AbortSignal.timeout ? AbortSignal.timeout(HELPER_WAIT_MS) : undefined);

// "भाव नहीं भाप": the server finds the wrong word in the waiting line and scores dictionary
// sound-alikes against this clip AND her original recording of the line (server/wordfix.py).
async function fixWord(wav, text, pending, lang) {
  if (!QUIET) audio?.startTicking?.(WORK_TICK_MS);
  try {
    // said: what the app's ear heard her say; if it clearly names another right word, no change (asr.py)
    const q = new URLSearchParams({ lang, mode: 'fix', line: pending.text || '', said: String(text || '').slice(0, 300) });
    if (exam?.id && !exam.local && pending.clipId) { q.set('session', exam.id); q.set('clip', pending.clipId); }
    // words she already turned down in this line ("भाव नहीं भाग", then "भाग नहीं भाप"; or a change she
    // took back with galat, core.js undoFix): never offered again
    const avoid = [...(pending.fixes || []).map((f) => f.from), ...(pending.rejected || [])]
      .map((w) => String(w || '').replace(/^[\p{P}]+|[\p{P}]+$/gu, '')).filter(Boolean);
    if (avoid.length) q.set('avoid', avoid.join(','));
    const r = await fetch('/api/stt?' + q, { method: 'POST', headers: { 'Content-Type': 'audio/wav', ...auth.headers(exam?.id) }, body: wav, signal: helperSignal() });   // her key: the server may read her recording
    if (!r.ok) return null;
    const j = await r.json();
    logEvent('word_fix_scores', { text, free: j.text ?? '', fix: j.fix ?? null, reason: j.fix_reason ?? null, ms: j.fix_ms ?? null, t: examSeconds() });
    return j.fix && Number.isInteger(j.fix.i) && j.fix.to ? j.fix : null;
  } catch (e) {
    console.warn('[kalam] word fix failed', e);
    return null;
  } finally { audio?.stopTicking?.(); }
}

// Only for a short clip that could be a command (lang.js mayBeCommand: a Kalam-like first word,
// "सवाल", or a radio-news glitch), in a noisy room or after a garbled "Kalam ...". The server
// scores every command phrase (mode=cmd); lang.js pickCommandGuess keeps a clear winner only.
// force: a Ctrl command (it IS a command): scored whenever the first listen is weak, quiet room or not
// ("अगला सवाल" came back "अबला सवाल" = repeat question, e2e v_ 2 Dec).
async function guessCommand(wav, text, cmd, lang, clip, force = false) {
  const L = mods.lang;
  if (!force) {
    if (!L?.mayBeCommand || !L.mayBeCommand(text)) return null;
    const loud = !!lvl.noisy || (typeof clip?.floorDb === 'number' && clip.floorDb >= -40);
    // quiet room: only a garbled "Kalam ..." or a short clip ending like a command ("वाला मूमादद")
    if (!loud && !(cmd && cmd.cmd === 'unknown') && !L.endsLikeCommand?.(text)) return null;
  }
  if ((clip?.ms ?? 0) > 6000) return null;
  const phrases = L.commandPhrases(lang, S()?.total ?? 0);
  if (!QUIET) audio?.startTicking?.(WORK_TICK_MS);
  try {
    const q = new URLSearchParams({ lang, mode: 'cmd', phrases: JSON.stringify(phrases.map((ph) => [ph.phrase, ph.lang])) });
    const r = await fetch('/api/stt?' + q, { method: 'POST', headers: { 'Content-Type': 'audio/wav' }, body: wav, signal: helperSignal() });
    if (!r.ok) return null;
    const j = await r.json();
    const g = L.pickCommandGuess(phrases, j.phrase_scores, j.free_per_tok);
    logEvent('command_scores', { text, free: j.text ?? '', guess: g?.cmd ?? null, phrase: g?.phrase ?? null, p: g?.p ?? null, gap: g?.gap ?? null, ms: j.cmd_ms ?? null, t: examSeconds() });
    return g;
  } catch (e) {
    console.warn('[kalam] command scoring failed', e);
    return null;
  } finally { audio?.stopTicking?.(); }
}

async function uploadClip(wav, kind) {
  if (!exam || exam.local) return null;
  try {
    const r = await fetch(`/api/sessions/${encodeURIComponent(exam.id)}/clips?kind=${kind}`, {
      method: 'POST', headers: { 'Content-Type': 'audio/wav', ...auth.headers(exam.id) }, body: wav,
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
  const sid = exam.id;
  logChain = logChain.then(async () => {
    for (let attempt = 0; attempt < 3; attempt++) {
      try {
        const r = await postJSON(`/api/sessions/${encodeURIComponent(sid)}/events`, { type, data: rec.data }, auth.headers(sid));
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
    saveExamClock();
    renderExam();
  }, TICK_MS);
}

// Crash resume: the exam clock goes into 'kalam.active' every few seconds. The log has a t only
// at her events, so without this a crash in a long silent think would give her those minutes back.
let clockSavedAt = 0;
function saveExamClock() {
  if (!exam || exam.local || Date.now() - clockSavedAt < 5000) return;
  const st = S();
  const T = st.timer;
  if (!T?.running || T.startedAt == null || st.lastNow == null) return;
  const a = prefs.get('active', null);
  if (!a || a.id !== exam.id) return;
  clockSavedAt = Date.now();
  prefs.set('active', { ...a, tMs: Math.round(st.lastNow - T.startedAt), elapsedMs: Math.round(T.elapsedMs) });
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
    Object.assign(pauseInfo, { since: Date.now(), reason: typeof reason === 'string' ? reason : 'invigilator', code: '', key: '' });
    feed({ type: 'pause', reason, now: vnow() });
  } else {
    feed({ type: 'resume', now: vnow() });
  }
  renderExam();   // shows / hides the pause console (renderPaused) and the footer's Pause label
}

async function onStart(ev, opts = {}) {
  ev?.preventDefault?.();
  if (starting || exam) return;
  const cfg = readSetup();
  savePrefs();
  if (!cfg.paper) { note('bad', 'Pick a question paper first.'); return; }
  if (startBlock) { note('warn', startBlock); return; }   // the listening engine is not ready (never in ?debug)
  if (!cfg.student && !DEBUG && !opts.fromCode) { note('bad', 'Type the student’s name first. It goes on the answer sheet.'); $('student').focus(); return; }
  if (!mods.core?.createMachine) { note('bad', `core.js did not load (${modErrors.core || 'missing'}).`); return; }
  if (!mods.lang) note('warn', `lang.js did not load (${modErrors.lang || 'missing'}).`);
  starting = true;
  $('start-btn').disabled = true;
  stopMicTest();
  try {
    try { await ensureMic(); noMic = false; } catch (e) {
      if (!DEBUG) { note('bad', micErrorText(e) + ' Then press Start again.'); return; }
      noMic = true;   // debug: drive it with kalamDebug.inject / feedWav instead
      console.warn('[kalam] debug: starting without a microphone', e);
    }
    note('', 'Starting…');
    let id = null;
    try {
      const made = await postJSON('/api/sessions', { student: cfg.student || 'Student', roll: cfg.roll, paper_id: cfg.paper.id, minutes: cfg.minutes, extra: cfg.extra, lang: cfg.lang });
      id = made.id;
      auth.setKey(id, made.key);   // only this tab can write this exam (and read it back)
      prefs.set('active', { id, key: made.key, at: Date.now(), theme: cfg.theme, textSize: cfg.textSize, fromCode: !!opts.fromCode });
    } catch (e) {
      console.warn('[kalam] no session API: answers stay in this browser only', e);
    }
    await launchExam(cfg, id, opts);
  } finally {
    starting = false;
    $('start-btn').disabled = false;
  }
}

// The exam screen and the machine, for a new exam (onStart) or one coming back after a crash
// (resumeStudent: opts.resume is resumeFromLog's plan, on the same session).
async function launchExam(cfg, id, opts = {}) {
  exam = { ...cfg, student: cfg.student || 'Student', id: id || 'local-' + Date.now().toString(36), local: !id, fromCode: !!opts.fromCode };
  if (!noMic) logEvent('devices', { mic: audio?.state?.micLabel || '', headset: isHeadset(chosenMic()), speaker: chosenSpk()?.label || 'system default', focus_voice: !!audio?.vad?.nearTalker });
  if (id) prefs.set('lastSession', id);
  machine = mods.core.createMachine({
    lang: cfg.lang, questions: cfg.paper.questions.slice(), marks: (cfg.paper.marks || []).slice(), minutes: cfg.minutes, extra: cfg.extra, student: exam.student,
    turnMode: cfg.turnMode, holdMs: cfg.holdMs, autoSendMs: cfg.autoSendMs, paperTitle: cfg.paper.title || '',
    math: !!cfg.paper.math,
    ...(opts.resume ? { resume: opts.resume, practice: false } : {}),
  });
  gesture = null;   // timed with this exam's hold time
  applyExamLook(cfg);
  showScreen('exam');
  // Footer: renderExam fills student, paper and the save chip (the session id is on the answer sheet).
  $('key-hint').innerHTML = cfg.turnMode === 'key'
    ? '<kbd>Space</kbd> one key for the student'
      + (cfg.autoSendMs > 0 ? `<span class="kh-more"> · auto-send after ${esc(Math.round(cfg.autoSendMs / 1000))} s quiet</span>` : '')
    : '<kbd>Space</kbd> stops the voice · hold to speak';
  $('key-hint').innerHTML += '<span class="kh-more"> · <kbd>←</kbd><kbd>→</kbd> questions · <kbd>↑</kbd><kbd>↓</kbd> volume</span>';
  $('debug').hidden = !DEBUG;
  try { await navigator.wakeLock?.request('screen'); } catch { /* fine without */ }
  window.addEventListener('beforeunload', guardUnload);
  startLoops();
  feed({ type: 'tick', now: vnow() });
  feed({ type: 'start', now: vnow() });
  renderExam();
}

function guardUnload(e) { if (exam && !finished) { e.preventDefault(); e.returnValue = ''; } }

async function finishExam(by) {
  if (finished) return;
  finished = true;
  prefs.set('active', null);   // nothing to go back to any more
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
// State badge words (Hindi, English). The icon, colour and pattern per state are in css/exam.css.
// WORKING never says "writing": nothing is written before her "sahi hai".
const BADGES = {
  SETUP: ['तैयारी', 'Setup'], CALIBRATING: ['चुप रहिए', 'Quiet please'], PRACTICE: ['अभ्यास', 'Practice'],
  SPEAKING: ['बोल रहा हूँ', 'Kalam speaking'], LISTENING: ['सुन रहा हूँ', 'Listening'], CONFIRMING: ['सही है?', 'Is it right?'],
  CONFIRM_ACTION: ['पक्का?', 'Are you sure?'], WORKING: ['समझ रहा हूँ', 'Checking what I heard'], PAUSED: ['रुका है', 'Paused'],
  THINKING: ['सोचिए', 'Thinking'], FINISHED: ['समाप्त', 'Finished'],
  COMMAND: ['कमांड बोलिए', 'Say the command'],   // Ctrl held
};

function displayState() {
  const s = stateName();
  if (finished || s === 'FINISHED') return 'FINISHED';
  if (s === 'PAUSED') return 'PAUSED';
  if (cmdHeld) return 'COMMAND';
  const turnState = s === 'LISTENING' || s === 'PRACTICE';   // key mode: practice is a key turn too
  if (transcribing || (turnState && S().turn?.sending)) return 'WORKING';
  if (calibrating || s === 'CALIBRATING') return 'CALIBRATING';
  if (speaking) return 'SPEAKING';
  if (turnState && S().turn?.paused) return 'THINKING';   // key mode: her think-pause
  if (s === 'PRACTICE') return listening ? 'LISTENING' : 'PRACTICE';
  return BADGES[s] ? s : 'SPEAKING';
}

const pad2 = (n) => String(n).padStart(2, '0');
function fmtLeft(ms) { const s = Math.ceil(Math.max(0, ms) / 1000); return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`; }   // exam countdown mm:ss
function fmtT(t) { const s = Math.max(0, Math.round(Number(t) || 0)); return `${pad2(Math.floor(s / 60))}:${pad2(s % 60)}`; }

// Her words, with unsure ones underlined. Unsure indices point into `words` (as lang.markUnsure
// makes them); when the text splits into the same number of words we show the text itself.
function lineHTML(line, said = false) {
  // A maths line: the notation, then her words as she said them (unsure words underlined there)
  if (line.math) {
    return `<span class="math" lang="en">${esc(line.math)}</span>`
      + `<span class="said${said ? '' : ' said-sm'}"><span class="lbl" lang="en">said</span> ${wordsHTML(line)}</span>`;
  }
  return wordsHTML(line);
}
function wordsHTML(line) {
  const text = String(line.text ?? '');
  const all = line.all_unsure === true;
  const set = new Set(Array.isArray(line.unsure) ? line.unsure : []);
  if (!all && !set.size) return esc(text);
  const toks = text.trim().split(/\s+/);
  if (all) return toks.map((w) => `<u class="unsure">${esc(w)}</u>`).join(' ');
  // Unsure words underlined in the text as written ("1,500" stays one word: the ear's list is "1" + ",500")
  let tIdx = null;
  try { tIdx = mods.lang?.unsureTextIdx ? mods.lang.unsureTextIdx(text, line.words, [...set]) : null; } catch { tIdx = null; }
  if (tIdx) return toks.map((w, k) => (tIdx.has(k) ? `<u class="unsure">${esc(w)}</u>` : esc(w))).join(' ');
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

// Exam screen helpers. Labels are bilingual in Hindi exams (Hindi first), English only in English ones.
const examHi = () => exam?.lang !== 'en';
const ansLang = () => (curLang() === 'en' ? 'en' : 'hi');   // her answer language ("English mein" changes it)
const marksOf = (m, hi) => (Number.isInteger(m) ? (hi ? `${m} अंक` : `${m} ${m === 1 ? 'mark' : 'marks'}`) : '');
const hhmm = (ts) => { const d = new Date(ts); return `${pad2(d.getHours())}:${pad2(d.getMinutes())}`; };
const srUnsure = (html) => html.replace(/<\/u>/g, '</u><span class="sr-only"> (unsure)</span>');
// Lines per question {q: n} and how many questions have at least one (as the spoken review counts).
function lineCounts(lines) {
  const per = new Map();
  for (const l of lines || []) per.set(l.q, (per.get(l.q) || 0) + 1);
  return per;
}
const breakdown = (per) => [...per.entries()].sort((a, b) => a[0] - b[0]).map(([q, n]) => `Q${q}: ${n}`).join(' · ');
function tagHTML(h, e, hi) { return `<span class="tag">${hi ? `<span lang="hi">${h}</span>` : ''}<span class="en" lang="en">${e}</span></span>`; }
function hintHTML(h, e, hi) { return `<span class="hint2">${hi ? `<span lang="hi">${h}</span> · ` : ''}<span lang="en">${e}</span></span>`; }

// The question rail: one dot per question (done = has saved lines, now, todo), marks under each.
// Long papers show a window around the current question.
function railHTML(total, cur, per, hi) {
  const max = { 36: 10, 48: 8, 64: 7 }[exam.textSize] || 10;
  let from = 1;
  let to = total;
  if (total > max) { from = Math.max(1, Math.min(Math.max(1, cur) - Math.floor(max / 2), total - max + 1)); to = from + max - 1; }
  const marks = exam.paper.marks || [];
  let h = from > 1 ? '<li data-q="more"><span class="n">…</span></li>' : '';
  for (let i = from; i <= to; i++) {
    const s = i === cur ? 'now' : per.get(i) ? 'done' : 'todo';
    const m = marksOf(marks[i - 1], hi);
    h += `<li data-q="${s}"><span class="n"><b>${i}</b></span>${m ? `<span class="m">${m}</span>` : ''}</li>`;
  }
  if (to < total) h += '<li data-q="more"><span class="n">…</span></li>';
  return h;
}

let examFocused = false;
const examTitle = { base: null };
const btnFlash = { lines: null, mode: '', until: 0, text: '' };

function renderExam() {
  if (!exam || $('exam').hidden) return;
  const st = S();
  const hi = examHi();
  const ex = $('exam');
  const ds = displayState();
  if (!examFocused) {   // a screen reader lands on the exam (role=application passes Space through)
    examFocused = true;
    try { ex.focus({ preventScroll: true }); } catch { /* ignore */ }
  }
  ex.dataset.lang = hi ? 'hi' : 'en';
  const badge = $('badge');
  badge.dataset.state = ds;
  const [bh, be] = BADGES[ds] || [ds, ds];
  setHTML(badge, hi ? `<span class="bh" lang="hi">${bh}</span><span class="be" lang="en">${be}</span>` : `<span class="bh" lang="en">${be}</span>`);

  // Timer: running / under 15, 5, 1 min (the spoken warnings) / extra time / stopped, always text + icon.
  const started = !!st.timer?.started;
  const rem = typeof st.remainingMs === 'number' ? st.remainingMs : (exam.minutes + exam.extra) * 60000;
  const timer = $('timer');
  setText(timer, fmtLeft(rem));
  timer.classList.toggle('low', started && !finished && rem < 5 * 60000);
  timer.classList.toggle('stopped', !started || ds === 'PAUSED');
  const tb = (h, e) => (hi ? `${h} · ${e}` : e);
  let tn = '';
  let tk = '';
  if (finished || ds === 'FINISHED') tn = '';
  else if (ds === 'PAUSED') { tn = tb('घड़ी रुकी', 'clock stopped'); tk = 'stopped'; }
  else if (!started) { tn = tb('समय अभ्यास के बाद', 'Timer starts after practice'); tk = 'stopped'; }
  else if (rem < 60000) { tn = tb('1 मिनट से कम', 'under 1 min'); tk = 'low'; }
  else if (rem < 5 * 60000) { tn = tb('5 मिनट से कम', 'under 5 min'); tk = 'low'; }
  else if (exam.extra > 0 && rem <= exam.extra * 60000) { tn = tb('एक्स्ट्रा टाइम', 'extra time'); tk = 'extra'; }
  else if (rem < 15 * 60000) { tn = tb('15 मिनट से कम', 'under 15 min'); tk = 'warn'; }
  else if (ds === 'THINKING') tn = tb('घड़ी चल रही है', 'clock running');
  else tn = exam.extra > 0 ? `${exam.minutes} + ${exam.extra} min` : `${exam.minutes} min`;
  const note = $('timer-note');
  setText(note, tn);
  note.hidden = !tn;
  if (tk) note.dataset.t = tk; else delete note.dataset.t;
  renderTurnButton(ds, hi);

  const qs = exam.paper.questions;
  const qn = Math.min(qs.length, Math.max(1, st.q || 1));
  const practice = inPractice() || ds === 'CALIBRATING';
  const qm = marksOf(exam.paper.marks?.[qn - 1], hi);
  setText($('qnum'), practice ? (hi ? 'अभ्यास (समय रुका है) · Practice, timer stopped' : 'Practice (timer stopped)')
    : (hi ? `सवाल ${qn} / ${qs.length}` : `Question ${qn} of ${qs.length}`) + (qm ? ` · ${qm}` : ''));
  $('qnum').lang = hi ? 'hi' : 'en';
  setText($('qtext'), practice
    ? (hi ? 'अपना नाम बोलिए, फिर “सही है” बोलिए। फिर “कलम, मदद” बोलकर देखिए।' : 'Say your name, then "yes". Then try "Kalam, help".')
    : qs[qn - 1] || '');
  $('qtext').lang = practice ? (hi ? 'hi' : 'en') : exam.paper.lang === 'en' ? 'en' : 'hi';

  const per = lineCounts(st.lines);
  const nHere = per.get(qn) || 0;
  setHTML($('qrail'), railHTML(qs.length, practice ? 0 : qn, per, hi));
  const rn = $('rail-note');
  rn.lang = hi ? 'hi' : 'en';
  setText(rn, practice ? (hi ? 'अभ्यास के बाद सवाल 1' : 'Question 1 after practice')
    : hi ? `${per.size} / ${qs.length} हो गए · इस सवाल में ${nHere} ${nHere === 1 ? 'पंक्ति' : 'पंक्तियाँ'}`
      : `${per.size} of ${qs.length} answered · ${nHere} ${nHere === 1 ? 'line' : 'lines'} here`);

  // Her saved lines for this question, numbered; the newest stays in view.
  const saved = (st.lines || []).filter((l) => l.q === qn);
  const sv = $('saved');
  sv.lang = ansLang();
  const svHTML = saved.map((l, i) => `<li${l.para && i ? ' class="para"' : ''}><span class="ts" aria-hidden="true">[${fmtT(l.t)}]</span><span class="t">${l.para && i ? '<span class="sr-only">New paragraph. </span>' : ''}${srUnsure(lineHTML(l))}</span></li>`).join('');
  const r = $('reading');
  if (!r._ro && typeof ResizeObserver === 'function') {   // the Now tray grows: keep the newest line in view
    r._ro = new ResizeObserver(() => { r.scrollTop = r.scrollHeight; });
    r._ro.observe(r);
  }
  if (sv._html !== svHTML) {
    setHTML(sv, svHTML);
    r.scrollTop = r.scrollHeight;
  }

  // The Now tray. Amber, dashed: what waits for her yes / no.
  let pendHTML = '';
  const a = st.action;
  if (stateName() === 'CONFIRM_ACTION' && a?.kind === 'delete' && a.line) {
    pendHTML = tagHTML('यह पंक्ति हटा दूँ?', 'Delete this line?', hi) + `<span class="pt">${srUnsure(lineHTML(a.line))}</span>` + hintHTML('हाँ या नहीं बोलिए', 'Say yes or no', hi);
  } else if (stateName() === 'CONFIRM_ACTION' && a?.kind === 'finish') {
    pendHTML = tagHTML('पक्का?', 'Are you sure?', hi) + `<span class="pt">${hi ? 'एग्ज़ाम ख़त्म करें?' : 'Finish the exam?'}</span>` + hintHTML('हाँ या नहीं बोलिए', 'Say yes or no', hi);
  } else if (st.pending?.text) {
    const tag = st.pending.practice ? tagHTML('अभ्यास, लिखा नहीं जाएगा', 'Practice, not written', hi)
      : a?.kind === 'write_unsure' ? tagHTML('“शायद” मार्क करके लिखूँ?', 'Write it marked unsure?', hi)
        : tagHTML('अभी लिखा नहीं — सही है?', 'Not written yet', hi);
    const hint = a?.kind ? hintHTML('हाँ या नहीं बोलिए', 'Say yes or no', hi) : hintHTML('गलत हो तो “गलत” बोलिए', 'Wrong? Say “galat”', hi);
    pendHTML = tag + `<span class="pt">${srUnsure(lineHTML(st.pending))}</span>` + hint;
  }
  const pe = $('pending');
  pe.hidden = !pendHTML;
  pe.lang = ansLang();
  if (pendHTML) setHTML(pe, pendHTML);

  // Kalam's words, unless they only repeat the sentence already shown in the amber box.
  const sy = $('saying');
  const dup = !!(pendHTML && st.pending?.text && view.saying && view.saying.includes(st.pending.text));
  sy.hidden = !view.saying || dup;
  sy.lang = curLang() === 'en' ? 'en' : 'hi';
  if (!sy.hidden) setHTML(sy, tagHTML('कलम', 'Kalam is saying', hi) + `<span class="st">${esc(view.saying)}</span>`);

  const he = $('heard');
  // What the ear heard, while Kalam answers it (not under the "speak now" prompt, where it is old news).
  const showHeard = view.heard && view.heard !== st.pending?.text && ['SPEAKING', 'WORKING', 'CONFIRMING', 'CONFIRM_ACTION'].includes(ds);
  he.hidden = !showHeard;
  he.lang = ansLang();
  if (showHeard) setHTML(he, tagHTML('आख़िरी बार सुना', 'Last heard', hi) + `<span class="st">${esc(view.heard)}</span>`);

  renderFoot(ds);
  renderMicNoise();
  renderPaused(ds, rem, started, qn, practice, per);
  // A live tab title for the invigilator (and a screen reader's "where am I").
  examTitle.base ??= document.title;
  const title = finished ? examTitle.base
    : practice ? (hi ? 'अभ्यास · Apni Kalam' : 'Practice · Apni Kalam')
      : ds === 'PAUSED' ? (hi ? 'रुका है · Apni Kalam' : 'Paused · Apni Kalam')
        : (hi ? `परीक्षा · सवाल ${qn}/${qs.length} · Apni Kalam` : `Exam · Q ${qn}/${qs.length} · Apni Kalam`);
  if (document.title !== title) document.title = title;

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
// Three cells (tap | double tap | hold): [Hindi verb, English, 'on' = what the key does now | 'off'].
// txt = the button's accessible name. {s} = the hold time from setup. data-mode = the key name;
// 'confirm_action' still shows data-mode="confirm" (a yes / no question, where double tap does nothing).
const TURN_LABELS = {
  recording: { txt: ['टैप: रुकिए · दो बार: सुनिए · दबाकर रखिए: भेजिए', 'Tap: pause · Double tap: review · Hold: send'],
    cells: [['रुकिए', 'Pause'], ['सुनिए', 'Review'], ['भेजिए', 'Send · {s}', 'on']] },
  paused: { txt: ['टैप: आगे बोलिए · दो बार: सुनिए · दबाकर रखिए: भेजिए', 'Tap: go on · Double tap: review · Hold: send'],
    cells: [['आगे बोलिए', 'Go on', 'on'], ['सुनिए', 'Review'], ['भेजिए', 'Send · {s}']] },
  holding: { txt: ['दबाए रखिए… भेज रहा हूँ', 'Keep holding to send…'],
    cells: [['रुकिए', 'Pause', 'off'], ['सुनिए', 'Review', 'off'], ['दबाए रखिए…', 'Keep holding', 'on']] },
  confirm: { txt: ['दबाकर रखिए = सही है · दो बार = फिर सुनिए', 'Hold: yes, write it · Double tap: hear it again'],
    cells: [['—', 'Not now', 'off'], ['फिर सुनिए', 'Hear it again'], ['सही है', 'Yes, write it', 'on']] },
  confirm_action: { txt: ['दबाकर रखिए = हाँ', 'Hold: yes'],
    cells: [['—', 'Not now', 'off'], ['—', 'Not now', 'off'], ['हाँ', 'Yes', 'on']] },
  'holding-yes': { txt: ['दबाए रखिए… सही है', 'Keep holding: yes'],
    cells: [['—', 'Not now', 'off'], ['—', 'Not now', 'off'], ['दबाए रखिए…', 'Keep holding: yes', 'on']] },
  speaking: { txt: ['टैप: आवाज़ रोकिए', 'Tap: stop the voice'],
    cells: [['आवाज़ रोकिए', 'Stop the voice', 'on'], ['—', 'Not now', 'off'], ['—', 'Not now', 'off']] },
  practice: { txt: ['अब बोलिए, रुकने पर अपने आप भेजा जाएगा', 'Speak now. It is sent when you stop'],
    cells: [['अब बोलिए', 'Speak now · sent when you stop', 'on']] },
  off: { txt: ['रुकिए…', 'Wait…'], cells: [['रुकिए…', 'Wait a moment', 'off']] },
};
function renderTurnButton(ds, hi) {
  const b = $('turn-btn');
  const on = keyTurns() && !finished && ds !== 'FINISHED';
  b.hidden = !on;
  $('exam').classList.toggle('one-key', on);
  if (!on) return;
  const open = keyTurnOpen();
  const conf = keyConfirmOpen();
  const pressing = !!gesture?.pressing;
  const action = stateName() === 'CONFIRM_ACTION';
  const key = speaking ? 'speaking'
    : open ? (pressing ? 'holding' : S().turn?.paused ? 'paused' : 'recording')
      : conf ? (pressing ? 'holding-yes' : action ? 'confirm_action' : 'confirm')
        : ds === 'LISTENING' && stateName() === 'PRACTICE' ? 'practice' : 'off';
  const mode = key === 'confirm_action' ? 'confirm' : key;
  b.dataset.mode = mode;
  b.disabled = mode === 'off' || mode === 'practice';
  b.style.setProperty('--hold-ms', holdTime() + 'ms');
  const L = TURN_LABELS[key];
  const secs = `${(holdTime() / 1000).toFixed(1).replace(/\.0$/, '')} s`;
  setText(b.querySelector('.txt'), hi ? `${L.txt[0]} · ${L.txt[1]}` : L.txt[1]);
  const cells = b.querySelectorAll('.cell');
  cells.forEach((el, i) => {
    const c = L.cells[i];
    el.hidden = !c;
    if (!c) return;
    const v = el.querySelector('.v');
    const ve = el.querySelector('.v-en');
    const en = c[1].replace('{s}', secs);
    if (hi) { v.lang = 'hi'; setText(v, c[0]); setText(ve, en); ve.hidden = false; }
    else { v.lang = 'en'; setText(v, en); setText(ve, ''); ve.hidden = true; }
    el.toggleAttribute('data-on', c[2] === 'on');
    el.toggleAttribute('data-off', c[2] === 'off');
  });
  // A short "Sent" / "Written" moment after a hold sends or a line is saved (no claim before it is true).
  const n = (S().lines || []).length;
  const now = Date.now();
  if (btnFlash.lines != null && n > btnFlash.lines) Object.assign(btnFlash, { until: now + 1400, text: hi ? 'लिख दिया · Written' : 'Written' });
  else if (btnFlash.mode === 'holding' && mode !== 'holding' && (S().turn?.sending || transcribing)) Object.assign(btnFlash, { until: now + 1000, text: hi ? 'भेज दिया · Sent' : 'Sent' });
  btnFlash.lines = n;
  btnFlash.mode = mode;
  const fl = b.querySelector('.flash');
  fl.hidden = now >= btnFlash.until || !['off', 'speaking'].includes(mode);   // never over a live key
  if (!fl.hidden) setText(fl, btnFlash.text);
}

// Invigilator strip: who, which paper, is it saved, the mic, Esc.
function renderFoot(ds) {
  setText($('foot-student'), exam.student || 'Student');
  const roll = exam.roll ? `Roll ${exam.roll}` : '';
  $('foot-roll').hidden = !roll;
  setText($('foot-roll'), roll);
  const fp = $('foot-paper');
  fp.lang = exam.paper?.lang === 'en' ? 'en' : 'hi';
  setText(fp, exam.paper?.title || exam.paper?.id || '');
  fp.title = fp.textContent;
  // Save chip, from what the server actually acknowledged (seq) or refused (failed).
  let tone = 'ok';
  let ico = 'i-check';
  let txt;
  const lastLine = localLog.findLast((r) => r.type === 'line_saved');
  if (exam.local) { tone = 'warn'; ico = 'i-warn'; txt = 'Not on the server: answers stay in this window'; }
  else if (localLog.some((r) => r.failed)) { tone = 'bad'; ico = 'i-warn'; txt = 'Not saved to the server: do not close this window'; }
  else if (!lastLine) txt = 'Session saved · no lines yet';
  else if (lastLine.seq == null) { tone = 'wait'; ico = 'i-clock'; txt = 'Saving…'; }
  else txt = `सब सुरक्षित · Saved ${hhmm(lastLine.ts)}`;
  const sl = $('session-label');
  sl.dataset.tone = tone;
  setHTML(sl, `<span class="ico ${ico}" aria-hidden="true"></span>${esc(txt)}`);
  setText($('pause-btn').querySelector('.pb-txt'), ds === 'PAUSED' ? 'Resume' : 'Pause');
}

let flashTimer = null;
function flashFoot(text) {
  const el = $('foot-flash');
  el.textContent = text;
  el.hidden = false;
  clearTimeout(flashTimer);
  flashTimer = setTimeout(() => { el.hidden = true; el.textContent = ''; }, 3500);
}

// Mic mini-meter (footer), the listening ring, and the noisy-room chip. The chip is debounced:
// it shows after 2 s of noise and hides after 5 s of quiet, so it never flickers the layout.
const noiseT = { raw: false, on: false, since: 0 };
function renderMicNoise() {
  if (!exam || finished) return;
  const now = Date.now();
  if (!!lvl.noisy !== noiseT.raw) { noiseT.raw = !!lvl.noisy; noiseT.since = now; }
  if (!noiseT.on && noiseT.raw && now - noiseT.since >= 2000) noiseT.on = true;
  if (noiseT.on && !noiseT.raw && now - noiseT.since >= 5000) noiseT.on = false;
  $('noise').hidden = !noiseT.on;
  const p = Math.max(0, Math.min(1, (lvl.db + 60) / 60));
  const lit = micOpen || listening ? Math.ceil(p * 5 - 0.2) : 0;
  $('micmini').querySelectorAll('i').forEach((bar, i) => bar.toggleAttribute('data-on', i < lit));
  $('now-ring').style.setProperty('--lvl', (micOpen ? p : 0).toFixed(2));
}

// ---- Invigilator pause console (#paused): a dialog with what the invigilator needs to decide.
const pauseInfo = { since: 0, reason: 'invigilator', code: '', key: '' };
let pausedWired = false;
function wirePaused() {
  if (pausedWired) return;
  pausedWired = true;
  const ov = $('paused');
  ov.addEventListener('keydown', (e) => {   // Tab stays inside the dialog
    if (e.key !== 'Tab') return;
    const f = [...ov.querySelectorAll('button, input')].filter((x) => !x.disabled && x.offsetParent !== null);
    if (!f.length) return;
    const i = f.indexOf(document.activeElement);
    const radio = document.activeElement?.type === 'radio';
    if (e.shiftKey && (i <= 0 || radio)) { e.preventDefault(); f[f.length - 1].focus(); }
    else if (!e.shiftKey && i === f.length - 1) { e.preventDefault(); f[0].focus(); }
  });
  $('paused-reasons').addEventListener('change', (e) => {
    if (e.target.name === 'pause-reason') logEvent('pause_reason', { reason: e.target.value, q: S().q, t: examSeconds() });
  });
  $('end-yes').addEventListener('click', () => { $('paused').hidden = true; finishExam('invigilator'); });
  $('end-no').addEventListener('click', () => showEndConfirm(false));
}

// End exam: a second step inside the dialog that says what is kept and what is lost.
function showEndConfirm(on) {
  wirePaused();
  $('end-confirm').hidden = !on;
  $('paused-actions').hidden = on;
  if (!on) { $('end-btn').focus(); return; }
  const st = S();
  const per = lineCounts(st.lines);
  const n = (st.lines || []).length;
  const total = exam.paper.questions.length;
  const left = [];
  for (let q = 1; q <= total; q++) if (!per.get(q)) left.push(q);
  const started = !!st.timer?.started;
  const rem = typeof st.remainingMs === 'number' ? st.remainingMs : (exam.minutes + exam.extra) * 60000;
  setText($('end-title'), `End the exam for ${exam.student || 'the student'} now?`);
  const ok = '<span class="ico i-check" aria-hidden="true"></span>';
  const bad = '<span class="ico i-alert" aria-hidden="true"></span>';
  let h = `<li class="keep">${ok}<span><b>${n} written line${n === 1 ? ' is' : 's are'} kept</b> on the answer sheet${n ? ` (${esc(breakdown(per))})` : ''}.</span></li>`;
  if (st.pending?.text && !st.pending.practice) {
    h += `<li class="lose">${bad}<span><b>The sentence waiting for “<span lang="hi">सही है</span>” will not be written.</b> It is listed under “Heard but not written”.</span></li>`;
  }
  const qtxt = left.length === 1 ? `Question ${left[0]} has no answer.` : left.length ? `Questions ${left.join(', ')} have no answer.` : '';
  const ttxt = started ? `${fmtLeft(rem)} of time is left.` : 'The timer has not started yet.';
  h += `<li class="${left.length ? 'lose' : 'keep'}">${left.length ? bad : ok}<span>${esc(qtxt)} ${esc(ttxt)}</span></li>`;
  setHTML($('end-list'), h);
  $('end-no').focus();
}

// Called from renderExam (every tick while paused, for the "paused for" clock).
function renderPaused(ds, rem, started, qn, practice, per) {
  const ov = $('paused');
  const ex = $('exam');
  const show = ds === 'PAUSED' && !finished;
  wirePaused();
  for (const el of ex.children) if (el !== ov) el.inert = show;   // nothing behind the dialog takes focus
  if (!show) {
    if (!ov.hidden) {
      const had = ov.contains(document.activeElement);
      ov.hidden = true;
      $('end-confirm').hidden = true;
      $('paused-actions').hidden = false;
      Object.assign(pauseInfo, { since: 0, reason: 'invigilator', code: '', key: '' });
      if (had) try { ex.focus({ preventScroll: true }); } catch { /* ignore */ }
    }
    return;
  }
  const first = ov.hidden;
  ov.hidden = false;
  const st = S();
  if (!pauseInfo.since) pauseInfo.since = Date.now();
  const fault = pauseInfo.reason === 'mic';
  const key = `${pauseInfo.since}|${fault}|${pauseInfo.code}`;
  if (key !== pauseInfo.key) {   // the fixed part: once per pause (again if the mic fails during one)
    pauseInfo.key = key;
    ov.querySelector('.console').toggleAttribute('data-fault', fault);
    setHTML(ov.querySelector('.c-ico'), `<span class="ico ${fault ? 'i-mic' : 'i-lock'}"></span>`);
    setHTML($('paused-title'), fault ? '<span lang="hi">माइक की दिक़्क़त</span><span class="en-t" lang="en">MIC PROBLEM</span>'
      : '<span lang="hi">रुका है</span><span class="en-t" lang="en">PAUSED</span>');
    const who = exam.student || 'the student';
    $('paused-msg').textContent = fault
      ? `Kalam lost the microphone${pauseInfo.code ? ` (${pauseInfo.code.replace(/_/g, ' ')})` : ''} at ${hhmm(pauseInfo.since)} and paused the exam. The clock is stopped. Lines already written are kept.`
      : `By the invigilator at ${hhmm(pauseInfo.since)}. The clock is stopped and the mic is closed. Kalam has told ${who} that the invigilator is coming.`;
    $('paused-fix').hidden = !fault;
    $('paused-reasons').hidden = fault;
    for (const r of ov.querySelectorAll('input[name="pause-reason"]')) r.checked = false;
    const p = st.pending;
    const w = $('paused-waiting');
    w.hidden = !(p?.text && !p.practice);
    if (!w.hidden) {
      const t = p.text.length > 80 ? p.text.slice(0, 78).trimEnd() + '…' : p.text;
      w.innerHTML = `<b>Waiting for <span lang="hi">“सही है”</span>:</b> <q lang="${ansLang()}">${esc(t)}</q><br>After Resume, Kalam reads it back and asks her again.`;
    }
  }
  const n = (st.lines || []).length;
  setHTML($('paused-facts'),
    `<div><dt>Paused for</dt><dd class="num">${fmtT(Math.floor((Date.now() - pauseInfo.since) / 1000))}</dd></div>`
    + `<div><dt>Time left</dt><dd class="num">${fmtLeft(rem)}<small>${started ? 'clock stopped' : 'starts after practice'}</small></dd></div>`
    + `<div><dt>Question</dt><dd>${practice ? 'Practice' : `${qn} of ${exam.paper.questions.length}`}<small>${per.size} answered</small></dd></div>`
    + `<div><dt>Lines written</dt><dd>${n}<small>${n ? esc(breakdown(per)) : 'none yet'}</small></dd></div>`);
  if (first) $('resume-btn').focus();
}
function showPauseFault(code) {   // the mic failed: the console says so (and how to fix it)
  Object.assign(pauseInfo, { reason: 'mic', code: code || '' });
  if (!pauseInfo.since) pauseInfo.since = Date.now();
  renderExam();
}

// Exam screen colours and text size (low-vision students): a small preview on the setup form.
function renderScreenPreview() {
  const pv = $('screen-preview');
  if (!pv) return;
  pv.dataset.theme = $('theme')?.value || 'yellow';
  pv.style.fontSize = `${Math.round(Number($('text-size')?.value || 36) * 0.6)}px`;
  // The chosen paper's real question 1, in its own language.
  const p = currentPaper();
  const lang = p?.lang === 'en' ? 'en' : 'hi';
  const n = p?.questions?.length || 0;
  const m = p?.marks?.[0];
  const q = $('pv-q'), t = $('pv-t');
  if (!q || !t) return;
  q.lang = t.lang = lang;
  q.textContent = lang === 'en'
    ? `Question 1${n ? ` of ${n}` : ''}${Number.isInteger(m) ? ` · ${marksText(m, 'en')}` : ''}`
    : `सवाल 1${n ? `/${n}` : ''}${Number.isInteger(m) ? ` · ${marksText(m, 'hi')}` : ''}`;
  t.textContent = p?.questions?.[0] || (lang === 'en' ? 'What is photosynthesis?' : 'प्रकाश संश्लेषण क्या है?');
}
function applyExamLook(cfg) {
  const ex = $('exam');
  ex.dataset.theme = cfg.theme || 'yellow';
  ex.dataset.size = cfg.textSize || '36';
}

function showScreen(name) {
  for (const s of ['home', 'join', 'setup', 'exam', 'sheet']) $(s).hidden = s !== name;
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
      try { data = await getJSON(`/api/sessions/${encodeURIComponent(id)}`, auth.headers(id)); } catch (e) {
        console.warn('[kalam] sheet fetch failed', e);
        if (e.status === 404) break;   // unknown id: no point retrying
        // Someone else's exam and a teacher PIN is set: ask for it (her own exam opens with its key)
        if (e.status === 403) { if (!askPin('This answer sheet is for the teacher.')) break; continue; }
        await sleep(500);
      }
    }
  }
  if (!data && !exam) {   // ?sheet=<id> that the server does not know (or no server)
    showScreen('sheet');
    renderSheetMissing(id);
    return;
  }
  sheet = data ? sheetFromServer(data, id) : sheetFromLocal();
  showScreen('sheet');
  renderSheet(sheet);
  if (!sheet.local && sheet.id) {   // reload / Back keeps the sheet (debug flags kept too)
    try {
      const u = new URL(location.href);
      if (u.searchParams.get('sheet') !== sheet.id) { u.searchParams.set('sheet', sheet.id); history.replaceState(null, '', u); }
    } catch { /* ignore */ }
  }
}

function sheetFromServer(s, id) {
  const session = s.session || {};
  const paper = (session.paper && Array.isArray(session.paper.questions) ? session.paper : null)
    || papers.find((p) => p.id === session.paper_id) || exam?.paper || { id: session.paper_id, title: session.paper_id, questions: [] };
  // The server sends every saved line (deleted ones removed) as a flat list, sorted by question.
  const lines = Array.isArray(s.lines) ? s.lines : Object.values(s.by_question || {}).flat();
  return {
    id: session.id || id, student: session.student, studentFrom: session.student_from || '', roll: session.roll, paper, lang: session.lang, minutes: session.minutes, extra: session.extra,
    created: session.created_ts || session.created, lines, log: Array.isArray(s.log) ? s.log : [], head: s.head_hash || null,
    seal: s.seal || null, sealOf: s.seal_of || null,
    clips: s.clips || {}, chainOk: s.chain_ok, chainBadSeq: s.chain_bad_seq, clipsOk: s.clips_ok, clipsBad: s.clips_bad || [],
    badLines: Number(s.bad_lines) || 0, local: false,
  };
}

function sheetFromLocal() {
  return {
    id: exam?.id || 'local', student: exam?.student, roll: exam?.roll, paper: exam?.paper || { questions: [] }, lang: exam?.lang,
    minutes: exam?.minutes, extra: exam?.extra, created: localLog[0]?.ts || Date.now(), lines: (S().lines || []).slice(),
    log: localLog, head: null, clips: {}, badLines: 0, local: true,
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
    case 'paused': return d.reason === 'mic' ? 'microphone stopped' : d.reason === 'network' ? 'exam server not answering'
      : `by the ${d.reason || 'invigilator'}${d.q != null ? ` · Q${d.q}` : ''}`;
    case 'resumed': return d.q != null ? `Q${d.q}` : '';
    case 'finished': return `${d.reason === 'time' ? 'time up' : d.reason === 'student' ? 'the student said “Kalam, exam khatam”' : d.reason === 'invigilator' ? 'ended by the invigilator' : d.reason || ''}, ${d.lines ?? 0} line${d.lines === 1 ? '' : 's'} written`;
    case 'mic_error': return `${d.code || ''} ${d.message || ''}`;
    case 'devices': return `microphone: ${d.mic || 'system default'}${d.headset ? ' (headset)' : ''} · voice on: ${d.speaker || 'system default'}`;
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

// ---- Formatting for an Indian examiner: 29 Nov 2026 · 10:02 AM · 47 min.
const msOf = (v) => (typeof v === 'number' ? v : Date.parse(v));
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const cssStr = (s) => String(s ?? '').replace(/[\\"]/g, '\\$&').replace(/[\r\n]+/g, ' ');
function fmtDay(ms) {
  const d = new Date(ms);
  return isNaN(d) ? '' : d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
}
function fmtClock(ms) {
  const d = new Date(ms);
  return isNaN(d) ? '' : d.toLocaleTimeString('en-IN', { hour: 'numeric', minute: '2-digit', hour12: true }).replace(/\b(am|pm)\b/i, (x) => x.toUpperCase());
}
function fmtDur(sec) {
  const s = Math.max(0, Math.round(Number(sec) || 0));
  if (s < 60) return `${s} s`;
  const m = Math.floor(s / 60);
  return m >= 10 ? `${Math.round(s / 60)} min` : s % 60 ? `${m} min ${s % 60} s` : `${m} min`;
}

// What the log itself says: when the clock started, how it ended, time on the clock (t at the
// finish already leaves out invigilator pauses) and how long those pauses took (wall clock).
function sheetFacts(log) {
  const started = log.find((e) => e.type === 'started') || null;
  const fin = log.filter((e) => e.type === 'finished').pop() || null;
  let pausedMs = 0, pauses = 0, at = null;
  for (const e of log) {
    if (!started || e.seq < started.seq) continue;
    if (e.type === 'paused' && at == null) { at = msOf(e.ts); pauses++; }
    else if ((e.type === 'resumed' || e.type === 'finished') && at != null) {
      const d = msOf(e.ts) - at;
      if (Number.isFinite(d) && d > 0) pausedMs += d;
      at = null;
    }
  }
  return { started, fin, sd: started?.data || {}, used: typeof fin?.data?.t === 'number' ? fin.data.t : null, pausedMs, pauses };
}

// The no-print banner above the booklet: how the exam ended and whether it is safe.
function renderSheetBanner({ tone, icon, title, bits }) {
  const box = $('sheet-done');
  if (!box) return;
  box.dataset.tone = tone;
  const ico = box.querySelector('.seal .ico');
  if (ico) ico.className = `ico ${icon}`;
  box.querySelector('.db-t').textContent = title;
  box.querySelector('.db-d').innerHTML = bits.join('');
}

function renderSheetMissing(id) {
  const msg = `No answer sheet with the number <code class="mono">${esc(id)}</code> is stored on this laptop, or the exam server is not running.`;
  renderSheetBanner({ tone: 'bad', icon: 'i-alert', title: 'Answer sheet not found', bits: ['<span>Check the sheet number, or open it from All answer sheets.</span>'] });
  $('print-btn').hidden = true;   // nothing to print
  $('sheet-body').innerHTML = `<div class="nf"><h1>Answer sheet not found</h1><p>${msg}</p>
    <p><a class="btn" href="sheets.html"><span class="ico i-sheet" aria-hidden="true"></span>All answer sheets</a></p></div>`;
  $('sheet-msg').textContent = '';
}

function renderSheet(sh) {
  const paper = sh.paper || { questions: [] };
  const qs = paper.questions || [];
  const marks = Array.isArray(paper.marks) ? paper.marks : [];
  const byQ = qs.map(() => []);
  const extra = [];
  for (const l of sh.lines) {
    const i = Number.isFinite(Number(l.q)) ? Number(l.q) - Q_BASE : -1;
    if (i >= 0 && i < byQ.length) byQ[i].push(l); else extra.push(l);
  }
  const log = sh.log;
  if (sh.local) log.forEach((e, i) => { e.seq = i; });
  const f = sheetFacts(log);
  const startSeq = f.started ? f.started.seq : null;
  const pLang = paper.lang === 'en' ? 'en' : 'hi';     // the paper's text
  const aLang = sh.lang === 'en' ? 'en' : 'hi';        // her answers
  const title = String(paper.title || paper.id || '');
  const student = String(sh.student || '').trim();
  const roll = String(sh.roll ?? '').trim();
  const startMs = msOf(f.started?.ts ?? sh.created);
  const nLines = sh.lines.length;
  const unsureCount = sh.lines.filter(hasUnsure).length;
  const answered = byQ.filter((a) => a.length).length;
  const hasClips = !sh.local && sh.lines.some((l) => l.clip_id || l.reply_clip_id);
  const nil = (t) => `<span class="nil">${t}</span>`;

  // Audit data first (the verification box counts it): heard but not written, the session's own
  // events, and what kind each stored recording is.
  const notWritten = [];
  const events = [];
  const clipKinds = {};
  for (const e of log) {
    const d = e.data && typeof e.data === 'object' ? e.data : {};
    if (e.type === 'clip' && d.clip_id) clipKinds[d.clip_id] = d.kind || '';
    if (e.type === 'line_rejected') {
      const [kind, why] = REJECT_WHY[d.reason] || ['Rejected', d.reason || ''];
      notWritten.push([e, kind, d.text, why]);
    } else if (e.type === 'line_deleted') notWritten.push([e, 'Deleted', d.text, d.n ? `she said “Kalam, line ${d.n} hatao”, then “sahi hai”` : 'she said “Kalam, last line hatao”, then “sahi hai”']);
    else if (e.type === 'line_saved' && d.skipped) notWritten.push([e, 'Skipped', d.heard || '', '“Kalam, chhod do”: a placeholder is written, the recording is kept']);
    else if (e.type === 'stt' && d.dropped) notWritten.push([e, 'Not speech', d.text || '', d.drop_reason || 'filtered by the ear']);
    else if (e.type === 'finished' && d.unconfirmed?.text) notWritten.push([e, 'Unconfirmed', d.unconfirmed.text, 'the exam ended before “sahi hai”']);
    else if (e.type === 'heard' && d.kind === 'late' && d.text) notWritten.push([e, 'After finish', d.text, 'spoken after the exam ended']);
    if (['started', 'question', 'command', 'warning', 'paused', 'resumed', 'finished', 'mic_error'].includes(e.type)) events.push(e);
  }
  const clipIds = Object.keys(sh.clips || {});

  // Verification: ok (the server re-checked log and recordings) | bad (a check failed) |
  // none (ran without the server: nothing stored) | unknown (stored, not re-checked).
  const state = sh.local || !sh.head ? 'none'
    : sh.chainOk === false || sh.clipsOk === false ? 'bad'
      : sh.chainOk === true ? 'ok' : 'unknown';

  // Marks: the paper's stated maximum, else the sum of the question marks when every one has them.
  const qMarks = qs.map((_, i) => (Number.isInteger(marks[i]) ? marks[i] : null));
  const qSum = qMarks.reduce((a, m) => a + (m ?? 0), 0);
  const allMarked = qs.length > 0 && qMarks.every((m) => m != null);
  const statedMax = Number.isInteger(paper.max_marks) ? paper.max_marks : null;
  const maxMarks = statedMax ?? (allMarked ? qSum : null);

  // ---- cover: ruled meta grid (4 columns; 2 on a phone). Unknown facts are left out, not guessed.
  const cells = [];
  const add = (row, dt, hiDt, dd, small = '', span = 0) => cells.push({ row, dt, hiDt, dd, small, span });
  add(1, 'Examination', 'परीक्षा', title ? `<span lang="${pLang}">${esc(title)}</span>` : nil('not recorded'));
  add(1, 'Date', 'दिनांक', fmtDay(startMs) ? esc(fmtDay(startMs)) : nil('not recorded'),
    fmtClock(startMs) ? `${f.started ? 'started' : 'set up'} ${esc(fmtClock(startMs))}` : '');
  if (maxMarks != null) {
    add(1, statedMax != null ? 'Max marks' : 'Total marks', '', esc(maxMarks),
      statedMax != null && allMarked && qSum !== statedMax ? `questions add up to ${qSum}` : '');
  }
  add(2, 'Candidate', 'परीक्षार्थी', student ? esc(student) : nil('name not entered'),
    sh.studentFrom === 'voice' ? 'as the candidate said it' : '');
  if (paper.code) add(2, 'Exam code', 'कोड', `<span class="num">${esc(String(paper.code).slice(0, 3))} ${esc(String(paper.code).slice(3))}</span>`);
  if (roll) {
    add(2, 'Roll no.', 'अनुक्रमांक', /^[A-Za-z0-9/-]{1,12}$/.test(roll)
      ? `<span class="sr-only">${esc(roll)}</span><span class="roll" aria-hidden="true">${[...roll].map((c) => `<span>${esc(c)}</span>`).join('')}</span>`
      : esc(roll), '', 2);
  }
  const mins = Number(sh.minutes), ext = Number(sh.extra) || 0;
  add(3, 'Time allowed', '', Number.isFinite(mins) && mins > 0 ? `${mins}${ext ? ` + ${ext}` : ''} min` : nil('not recorded'),
    ext ? 'includes compensatory time' : '');
  if (f.used != null) {
    add(3, 'Time used', '', esc(fmtDur(f.used)),
      f.pauses ? `paused ${f.pausedMs < 1000 ? 'under 1 s' : esc(fmtDur(f.pausedMs / 1000))}${f.pauses > 1 ? ` · ${f.pauses} times` : ''}` : 'no pauses');
  }
  add(3, 'Language', 'भाषा', aLang === 'en' ? 'English' : 'Hindi / Hinglish');
  if (f.sd.turn_mode === 'key') {
    const hold = Number(f.sd.hold_ms), auto = Number(f.sd.auto_send_ms);
    add(3, 'Answer mode', '', 'One key', [hold > 0 && `hold ${(hold / 1000).toFixed(1)} s`, auto > 0 && `auto-send ${Math.round(auto / 1000)} s`].filter(Boolean).join(' · '));
  } else if (f.sd.turn_mode === 'auto') add(3, 'Answer mode', '', 'Automatic', 'a pause ends each sentence');
  for (const r of [1, 2, 3]) {   // each row fills 4 columns; the first flexible cell takes what is left
    const row = cells.filter((c) => c.row === r);
    const fixed = row.reduce((a, c) => a + c.span, 0);
    const free = row.filter((c) => !c.span);
    free.forEach((c, i) => { c.span = 1 + (i === 0 ? Math.max(0, 4 - fixed - free.length) : 0); });
  }
  let run = [];   // phone: a lone half-width cell takes the whole row
  const flush = () => { if (run.length % 2) run[run.length - 1].pw = true; run = []; };
  for (const c of cells) { if (c.span === 1) run.push(c); else flush(); }
  flush();
  const metaHTML = cells.map((c) => `<div class="s${c.span}${c.pw ? ' pw' : ''}"><dt>${c.dt}${c.hiDt ? ` <span class="hi" lang="hi">${c.hiDt}</span>` : ''}</dt>`
    + `<dd>${c.dd}${c.small ? `<small>${c.small}</small>` : ''}</dd></div>`).join('');

  // ---- the examiner's marks grid (a column beside the stamp; a full-width strip for long papers)
  const exHead = '<h2 id="ex-t">For the examiner only <span class="hi" lang="hi">केवल परीक्षक के लिए</span></h2>';
  const mk = (m) => (m == null ? '' : esc(m));
  const sig = '<p class="sig"><i></i>Examiner’s signature and date</p>';
  const wideEx = qs.length > 8;
  let exHTML;
  if (!wideEx) {
    exHTML = `<section class="ex-box" aria-labelledby="ex-t">${exHead}<table><thead><tr><th scope="col">Q.</th><th scope="col">Max</th><th scope="col">Awarded</th></tr></thead><tbody>`
      + qs.map((_, i) => `<tr><td>${i + 1}</td><td>${mk(qMarks[i])}</td><td></td></tr>`).join('')
      + `<tr class="tot"><td>Total</td><td>${mk(maxMarks)}</td><td></td></tr></tbody></table>${sig}</section>`;
  } else {
    let t = '';
    for (let s = 0; s < qs.length; s += 10) {
      const part = qs.slice(s, s + 10).map((_, k) => s + k);
      const pad = '<td class="pad"></td>'.repeat(10 - part.length);
      t += `<table class="ex-t"><tbody><tr class="qn"><th scope="row">Q.</th>${part.map((i) => `<td>${i + 1}</td>`).join('')}${pad}</tr>`
        + `<tr><th scope="row">Max</th>${part.map((i) => `<td>${mk(qMarks[i])}</td>`).join('')}${pad}</tr>`
        + `<tr class="aw"><th scope="row">Awarded</th>${part.map(() => '<td></td>').join('')}${pad}</tr></tbody></table>`;
    }
    exHTML = `<section class="ex-box wide" aria-labelledby="ex-t">${exHead}<div class="ex-grid">${t}</div>`
      + `<div class="ex-foot"><span class="ex-total">Total <i></i>${maxMarks != null ? `/ ${esc(maxMarks)}` : ''}</span>${sig}</div></section>`;
  }

  // ---- verification stamp (the .integrity block the tests read; its code.hash is the log head)
  const chk = (tone, b, rest) => `<li class="${tone}"><span class="ico ${tone === 'ok' ? 'i-check' : tone === 'bad' ? 'i-alert' : 'i-info'}" aria-hidden="true"></span>`
    + `<span><b>${b}</b>${rest}</span></li>`;
  const nw = notWritten.length;
  const checks = [];
  if (state === 'none') {
    checks.push(chk('bad', 'Not stored', 'the answers exist only in this browser window: print them now'));
    checks.push(chk('bad', 'No fingerprint', 'nothing was sealed or recorded, so this sheet cannot be checked later'));
  } else {
    if (sh.chainOk === true) checks.push(chk('ok', 'Log unbroken', `${log.length} entries, each sealed to the one before`));
    else if (sh.chainOk === false) checks.push(chk('bad', 'Log broken', `entry ${sh.chainBadSeq != null ? esc(sh.chainBadSeq) + ' ' : ''}does not match the entries before it: the record was changed after it was written`));
    else checks.push(chk('info', 'Log not checked', 'this server did not re-check the log'));
    if (sh.badLines) checks.push(chk('info', `${plural(sh.badLines, 'unreadable entry', 'unreadable entries')} skipped`, 'half-written when the laptop stopped; never acknowledged to the exam screen'));
    if (!clipIds.length) checks.push(chk('info', 'No recordings stored', 'nothing to compare'));
    else if (sh.clipsOk === false) checks.push(chk('bad', 'Recordings changed or missing', `${sh.clipsBad.length} of ${clipIds.length}: ${esc(sh.clipsBad.join(', '))}`));
    else if (sh.clipsOk === true) checks.push(chk('ok', 'Recordings match', `${clipIds.length} of ${clipIds.length} unchanged since the exam`));
    else checks.push(chk('info', 'Recordings not checked', `${clipIds.length} stored`));
  }
  checks.push(chk(state === 'none' ? 'info' : 'ok', `${plural(nLines, 'line')} written`,
    `${unsureCount} with unsure words · ${nw} heard but not written${nw ? ' (Audit appendix)' : ''}`));
  const STAMP = {
    ok: ['i-shield', 'VERIFIED', 'सत्यापित', 'Verified by the exam server', 'सर्वर द्वारा जाँचा गया'],
    bad: ['i-alert', 'NOT VERIFIED', 'असत्यापित', 'Verification failed', 'जाँच विफल'],
    none: ['i-alert', 'NOT STORED', 'सहेजा नहीं', 'Not verified: this exam ran without the exam server', ''],
    unknown: ['i-info', 'NOT CHECKED', 'जाँच नहीं हुई', 'Stored, but not re-checked by the server', ''],
  }[state];
  const integrityHTML = `<section class="integrity" data-state="${state}" aria-labelledby="v-t">
      <span class="stamp" aria-hidden="true"><span class="ico ${STAMP[0]}"></span><b>${STAMP[1]}</b><b lang="hi">${STAMP[2]}</b></span>
      <h2 id="v-t">${STAMP[3]}${STAMP[4] ? ` <span class="hi" lang="hi">${STAMP[4]}</span>` : ''}</h2>
      <ul class="v-checks">${checks.join('')}</ul>
      ${sh.head ? `<p class="v-code">Log fingerprint (SHA-256) <code class="hash">${esc(sh.head)}</code></p>` : ''}
      ${sh.seal ? `<div class="v-seal">
        <p class="seal-line">Seal code <b class="seal-code">${esc(sh.seal)}</b></p>
        <p class="seal-note">${sh.sealOf === 'finished'
          ? 'Invigilator: write this code on the attendance sheet when the exam ends. Typed back here later, it shows whether this exam’s record on the laptop is still the one that was sealed.'
          : 'This exam has no end entry yet, so the code covers the record up to its last entry.'}</p>
        <form class="seal-check no-print" autocomplete="off">
          <label>Code from the attendance sheet <input name="seal" spellcheck="false" inputmode="text" maxlength="80"></label>
          <button type="submit">Check</button>
          <output class="seal-result" role="status" aria-live="polite"></output>
        </form>
      </div>` : ''}
    </section>`;
  const alarm = state === 'bad'
    ? `NOT VERIFIED: ${sh.chainOk === false ? 'the exam log was changed after it was written' : 'some recordings were changed or are missing'}. See the verification box below.`
    : state === 'none' ? 'NOT STORED: this exam ran without the exam server. Nothing was saved or fingerprinted; this printout is the only copy.' : '';

  // ---- the booklet
  let html = `<header class="ab-mast"><div>
      <p class="kicker">Scribe-recorded examination · <span lang="hi">लेखक-सहायता परीक्षा</span></p>
      <h1>Answer Book <span class="hi" lang="hi">उत्तर पुस्तिका</span></h1>
      <p class="sub">Dictated by the candidate and recorded word for word by Apni Kalam.</p></div>
      <p class="sheet-no"><span>Sheet no.</span><code class="mono">${esc(sh.id || '')}</code></p></header>`;
  if (alarm) html += `<p class="not-verified"><span class="ico i-alert" aria-hidden="true"></span><span>${alarm}</span></p>`;
  html += `<div class="ab-cover${wideEx ? ' wide-ex' : ''}"><dl class="ab-meta">${metaHTML}</dl>${wideEx ? integrityHTML + exHTML : exHTML + integrityHTML}</div>`;
  html += `<div class="howto">
      <p class="promise">Every line below was read back to the candidate and written <b>only after the candidate said “<span lang="hi">सही है</span>”</b>. The candidate’s exact words: nothing added, nothing corrected.</p>
      <p class="legend">
        <span><span class="k"><u class="unsure">word</u></span><span>the ear was unsure of this word</span></span>
        <span><span class="k q">?</span><span>in the margin marks a line with unsure words</span></span>
        <span><span class="k mono">[03:58]</span><span>minutes and seconds from the start of the exam</span></span>
      </p></div>`;
  if (paper.instructions) html += `<p class="paper-instructions" lang="${pLang}"><b lang="en">Instructions on the paper</b>${esc(paper.instructions)}</p>`;
  html += `<div class="ans-title"><h2>Answers <span class="hi" lang="hi">उत्तर</span></h2>${hasClips ? '<span class="no-print">Press play to hear her sentence, then her “<span lang="hi">सही है</span>”</span>' : ''}</div>`;

  // A plain list item whose content IS the answer (screen readers read her words); the play
  // button, only when a recording exists, carries the control.
  const lineLi = (l, qLabel, k) => {
    const clips = sh.local ? [] : [l.clip_id, l.reply_clip_id].filter(Boolean);
    const unsure = hasUnsure(l);
    const name = `${qLabel} line ${k}`;
    const play = `Play ${name}: her sentence${l.reply_clip_id ? ', then her sahi hai' : ''}`;
    const para = l.para && k > 1;                    // "Kalam, naya paragraph": a gap and an indent, as on paper
    return `<li class="line${clips.length ? ' has-clip' : ' noclip'}${l.skipped ? ' skipped' : ''}${para ? ' para' : ''}" data-clip="${esc(l.clip_id || '')}" data-reply="${esc(l.reply_clip_id || '')}" data-name="${esc(name)}">`
      + `<span class="margin" aria-hidden="true">${unsure ? '?' : ''}</span><span class="ts">[${fmtT(l.t)}]</span><span class="txt">${para ? '<span class="sr-only">New paragraph. </span>' : ''}${lineHTML(l, true)}</span>`
      + (unsure ? '<span class="sr-only">(this line has unsure words)</span>' : '')
      + (clips.length ? `<button type="button" class="play no-print" aria-label="${esc(play)}" data-label="${esc(play)}"><span class="ico i-play" aria-hidden="true"></span></button>` : '')
      + '</li>';
  };
  qs.forEach((q, i) => {
    const n = i + 1;
    const withClip = sh.local ? 0 : byQ[i].filter((l) => l.clip_id || l.reply_clip_id).length;
    html += `<section class="q-block${byQ[i].length ? '' : ' is-empty'}" aria-labelledby="qt-${n}">`
      + `<div class="q-head"><p class="q-title" id="qt-${n}" lang="${pLang}"><span class="qn">Q${n}.</span><span>${esc(q)}</span></p>`
      + `<div class="q-score"><span>Max<b>${qMarks[i] != null ? esc(qMarks[i]) : '–'}</b></span><span>Awarded<i class="box"></i></span></div></div>`;
    html += byQ[i].length ? `<ol class="lines" lang="${aLang}">${byQ[i].map((l, k) => lineLi(l, `Q${n}`, k + 1)).join('')}</ol>`
      : '<p class="empty">No answer written · <span lang="hi">उत्तर नहीं लिखा गया</span></p>';
    if (withClip > 1) {
      html += `<div class="q-tools no-print"><button type="button" class="btn btn-sm btn-ghost play-all"><span class="ico i-speaker" aria-hidden="true"></span>Play all ${withClip} lines of Q${n}</button></div>`;
    }
    html += '</section>';
  });
  if (extra.length) {
    html += `<section class="q-block other"><div class="q-head"><p class="q-title other"><span>Other lines (not under a question of this paper)</span></p></div>`
      + `<ol class="lines" lang="${aLang}">${extra.map((l, k) => lineLi(l, 'Other', k + 1)).join('')}</ol></section>`;
  }

  html += `<div class="ab-end">
      <div class="total-box"><span>Total awarded · <span lang="hi">कुल अंक</span></span><span class="tv"><i></i>${maxMarks != null ? `/ ${esc(maxMarks)}` : ''}</span><p class="sig">Examiner’s initials</p></div>
      <section class="cert" aria-labelledby="cert-t">
        <h2 id="cert-t">Invigilator’s certificate <span class="hi" lang="hi">निरीक्षक का प्रमाण</span></h2>
        <p>I certify that the answers above were dictated by the candidate and recorded by Apni Kalam in my presence, and that each line was read back to the candidate and confirmed before it was written.</p>
        <div class="sig-row"><span>Name of invigilator</span><span>Signature</span><span>Date</span></div>
      </section></div>
    <p class="issuer"><span class="brand-s"><svg viewBox="0 0 40 40" aria-hidden="true"><rect width="40" height="40" rx="11" fill="#141C44"/><path d="M20 34.6 11.7 21.4c-1.3-2.1-.9-4.8.9-6.4l2.6-2.3V8.3c0-.7.5-1.2 1.2-1.2h7.2c.7 0 1.2.5 1.2 1.2v4.4l2.6 2.3c1.8 1.6 2.2 4.3.9 6.4Z" fill="#fff"/><circle cx="20" cy="19.3" r="2.8" fill="#F2A60C"/></svg>Issued by Apni Kalam <span lang="hi">अपनी कलम</span></span><span>Offline voice exam scribe · sheet ${esc(sh.id || '')}</span></p>`;

  // ---- audit appendix (own page in print)
  const CLIP_KIND = { answer: 'her sentence', reply: 'her reply', command: 'command', practice: 'practice' };
  html += `<section class="audit" aria-labelledby="audit-t"><h2 id="audit-t">Audit appendix <small>for verification · <span lang="hi">सत्यापन हेतु</span></small></h2>
    <h3>Heard but not written</h3>`;
  html += notWritten.length
    ? `<div class="wide"><table><thead><tr><th>Time</th><th>What</th><th>Words heard</th><th>Why</th></tr></thead><tbody lang="${aLang}">${notWritten.map(([e, k, t, r]) => `<tr><td class="t">${esc(evTime(e, startSeq))}</td><td class="kind" lang="en">${esc(k)}</td><td>${esc(t || '')}</td><td lang="en">${esc(r || '')}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="none">Nothing was rejected, deleted, skipped or dropped.</p>';
  html += '<h3>Session events</h3>';
  html += events.length
    ? `<div class="wide"><table><thead><tr><th>Time</th><th>Event</th><th>Details</th></tr></thead><tbody>${events.map((e) => `<tr><td class="t">${esc(evTime(e, startSeq))}</td><td class="kind">${esc(e.type)}</td><td>${esc(describe(e))}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="none">No session events.</p>';
  html += '<h3>Recording fingerprints (SHA-256)</h3>';
  html += clipIds.length
    ? `<div class="wide"><table><thead><tr><th>Clip</th><th>Kind</th><th>SHA-256</th></tr></thead><tbody>${clipIds.map((c) => `<tr><td class="mono">${esc(c)}</td><td>${esc(CLIP_KIND[clipKinds[c]] || clipKinds[c] || '')}</td><td class="mono">${esc(sh.clips[c])}</td></tr>`).join('')}</tbody></table></div>`
    : '<p class="none">No recordings stored.</p>';
  html += `<p class="none log-end">Log entries: ${log.length}${sh.head ? ` · last entry fingerprint <span class="mono">${esc(sh.head)}</span>` : ''}</p></section>`;

  const body = $('sheet-body');
  body.innerHTML = html;
  body.querySelectorAll('.play-all').forEach((b) => b.addEventListener('click', () => playAll(b)));
  const sealForm = body.querySelector('.seal-check');
  if (sealForm) sealForm.addEventListener('submit', (e) => {
    e.preventDefault();
    const out = sealForm.querySelector('.seal-result');
    const typed = sealForm.elements.seal.value;
    const r = mods.seal ? mods.seal.checkSeal(sh.seal, typed)
      : (typed.toLowerCase().replace(/[^0-9a-f]/g, '').startsWith(String(sh.seal).toLowerCase().replace(/[^0-9a-f]/g, '')) ? 'match' : 'mismatch');
    out.dataset.r = r;
    out.textContent = r === 'match' ? 'Matches: this is the record that was sealed at the exam.'
      : r === 'short' ? 'Type all 16 characters of the code.'
      : 'Does NOT match: this exam’s record was changed after the code was written down, or the code belongs to another exam.';
  });
  $('sheet-msg').textContent = '';
  $('print-btn').hidden = false;

  // ---- the banner above it
  const finMs = f.fin ? msOf(f.fin.ts) : NaN;
  const sameDay = fmtDay(finMs) === fmtDay(Date.now());
  const why = { student: 'The student said “<span lang="hi">कलम, एग्ज़ाम ख़त्म</span>”', time: 'Time ran out', invigilator: 'Ended by the invigilator' }[f.fin?.data?.reason];
  const bits = [state === 'none'
    ? '<span class="bad"><span class="ico i-alert" aria-hidden="true"></span>Not saved: print it before you close this window</span>'
    : '<span class="ok"><span class="ico i-save" aria-hidden="true"></span>Saved on this laptop</span>'];
  if (state === 'bad') bits.push('<span class="bad"><span class="ico i-alert" aria-hidden="true"></span>Verification failed: see the sheet</span>');
  if (!f.fin) bits.push('<span>It may still be running, or its window was closed before the end</span>');
  else if (why) bits.push(`<span>${why}</span>`);
  if (qs.length) bits.push(`<span>Answered ${answered} of ${plural(qs.length, 'question')}</span>`);
  if (unsureCount) bits.push(`<span class="warn"><span class="ico i-info" aria-hidden="true"></span>${plural(unsureCount, 'line')} with unsure words</span>`);
  const alarmTone = state === 'none' || state === 'bad';
  renderSheetBanner({
    tone: alarmTone ? 'bad' : f.fin ? 'ok' : 'warn',
    icon: alarmTone ? 'i-alert' : f.fin ? 'i-check' : 'i-info',
    title: f.fin && fmtClock(finMs) ? `Exam finished at ${fmtClock(finMs)}${sameDay ? '' : `, ${fmtDay(finMs)}`}` : f.fin ? 'Exam finished' : 'No finish recorded for this exam',
    bits,
  });

  // ---- print: a running footer on every page, and a useful file name for "Save as PDF"
  const shortTitle = title.length > 60 ? title.slice(0, 59) + '…' : title;
  const foot = [student, roll && `Roll ${roll}`, shortTitle, `Sheet ${sh.id || ''}`].filter(Boolean).join('  ·  ');
  let st = document.getElementById('sheet-page-style');
  if (!st) { st = document.createElement('style'); st.id = 'sheet-page-style'; document.head.append(st); }
  const boxCss = 'font-family: "Noto Sans Devanagari", sans-serif; font-size: 8pt; color: #4A4F66;';
  st.textContent = `@page { @bottom-left { content: "${cssStr(foot)}"; ${boxCss} } @bottom-right { content: "Page " counter(page) " of " counter(pages); ${boxCss} } }`;
  document.title = ['Answer sheet', student, shortTitle, fmtDay(startMs)].filter(Boolean).join(' - ');
}

// Click a line: her sentence, then her "sahi hai".
let playToken = null;
let sheetAudio = null;
let playAllToken = null;
// A recording is fetched with the exam key / teacher PIN in headers (never in the URL, which would
// land in the server's access log), then played from memory.
async function playUrl(url, sid = sheet?.id) {   // resolves true when it played to the end, false on an error
  let src = url;
  try {
    const r = await fetch(url, { headers: auth.headers(sid) });
    if (!r.ok) return false;
    src = URL.createObjectURL(await r.blob());
  } catch { return false; }
  return new Promise((res) => {
    const a = new Audio(src);
    a.dataset.src = url;           // which recording this is (the src is an anonymous blob: URL)
    sheetAudio = a;
    const done = (ok) => { URL.revokeObjectURL(src); res(ok); };
    a.onended = () => done(true);
    a.onerror = () => done(false);
    a.play().catch(() => done(false));
  });
}
// Visual state of one line: .playing, the ▶ / ■ button and a short status under her words.
function lineStatus(li, text) {
  let s = li.querySelector('.status');
  if (!text) { s?.remove(); return; }
  if (!s) { s = document.createElement('span'); s.className = 'status no-print'; li.append(s); }
  s.textContent = text;
}
function setPlaying(li, on) {
  li.classList.toggle('playing', on);
  const b = li.querySelector('.play');
  if (b) {
    b.setAttribute('aria-label', on ? `Stop playing ${li.dataset.name || 'this line'}` : b.dataset.label || 'Play');
    const ico = b.querySelector('.ico');
    if (ico) ico.className = `ico ${on ? 'i-stop' : 'i-play'}`;
  }
  if (!on) lineStatus(li, '');
}
async function playLine(li, fromAll = false) {
  if (!fromAll) playAllToken = null;
  const wasPlaying = li.classList.contains('playing');
  playToken = null;
  try { sheetAudio?.pause(); } catch { /* ignore */ }
  document.querySelectorAll('.line.playing').forEach((x) => setPlaying(x, false));
  if (wasPlaying && !fromAll) { $('sheet-msg').textContent = 'Stopped.'; return; }   // second click stops
  const ids = [li.dataset.clip, li.dataset.reply].filter(Boolean);
  if (!ids.length || sheet?.local) { $('sheet-msg').textContent = `No recording stored for ${li.dataset.name || 'this line'}.`; return; }
  const token = {};
  playToken = token;
  setPlaying(li, true);
  $('sheet-msg').textContent = '';
  for (const id of ids) {
    if (playToken !== token) return;
    lineStatus(li, id === li.dataset.reply ? 'Playing her “सही है”…' : 'Playing her sentence…');
    const ok = await playUrl(`/api/sessions/${encodeURIComponent(sheet.id)}/clips/${encodeURIComponent(id)}`);
    if (playToken !== token) return;
    if (!ok) {
      setPlaying(li, false);
      lineStatus(li, 'Could not play this recording');
      $('sheet-msg').textContent = `Could not play the recording for ${li.dataset.name || 'this line'}.`;
      return;
    }
    await sleep(300);
  }
  if (playToken === token) setPlaying(li, false);
}
// "Play all lines of Qn": each recorded line in turn; any other click stops it.
async function playAll(btn) {
  if (playAllToken) { playAllToken = null; playToken = null; try { sheetAudio?.pause(); } catch { /* ignore */ } document.querySelectorAll('.line.playing').forEach((x) => setPlaying(x, false)); return; }
  const lis = [...btn.closest('.q-block').querySelectorAll('li.line')].filter((li) => li.dataset.clip || li.dataset.reply);
  const token = {};
  playAllToken = token;
  for (const li of lis) {
    if (playAllToken !== token) return;
    await playLine(li, true);
  }
  if (playAllToken === token) playAllToken = null;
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
// An answer turn the key steers: listening for her answer (or her practice name / command, core.js
// enter), not already sent.
const keyTurnOpen = () => ['LISTENING', 'PRACTICE'].includes(stateName()) && !!S().turn && !S().turn.sending && !transcribing;
// A read-back waits for her "sahi hai", or a yes/no question waits (the mic is open for her
// reply): a double tap hears the read-back again, a hold is "sahi hai" (core.js onKeyHold).
const keyConfirmOpen = () => ['CONFIRMING', 'CONFIRM_ACTION'].includes(stateName()) && !!listening && !transcribing && !speaking;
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
  // The rising tone wherever a hold does something: it sends an answer turn, or, while a
  // sentence or a yes/no question waits, it is "sahi hai" (core.js onKeyHold).
  const confirming = keyTurns() && ['CONFIRMING', 'CONFIRM_ACTION'].includes(S()?.name);
  if ((keyTurnOpen() || confirming) && !QUIET) press.stopTone = audio?.holdTone?.(holdTime()) || null;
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
  const space = e.code === 'Space' || e.key === ' ';
  if (!exam && !$('home').hidden && space && !['home-teacher', 'home-new'].includes(document.activeElement?.id)) {
    e.preventDefault(); if (!e.repeat) goStudent(); return;
  }
  if (!exam && !$('join').hidden && space && document.activeElement?.id !== 'join-back') {
    e.preventDefault(); if (!e.repeat) joinPress(); return;
  }
  if (!exam && !$('join').hidden && !e.repeat && joinKey(e)) return;
  if (!exam || finished || $('exam').hidden) return;
  // Ctrl held = say a command, let go = Kalam hears it (cmdKeyDown). While it is held, other keys
  // do nothing, so Ctrl+R and the like cannot reload or leave the exam by accident.
  if (e.key === 'Control') { e.preventDefault(); if (!e.repeat) cmdKeyDown(); return; }
  if (cmdHeld && (e.ctrlKey || e.metaKey)) { e.preventDefault(); return; }
  if (e.key === 'Escape') { e.preventDefault(); togglePause(); return; }
  if (['ArrowRight', 'ArrowLeft', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
    e.preventDefault();
    if (e.repeat || stateName() === 'PAUSED') return;
    if (e.key === 'ArrowUp' || e.key === 'ArrowDown') { stepVolume(e.key === 'ArrowUp' ? 1 : -1); return; }
    const dir = e.key === 'ArrowRight' ? 'next' : 'prev';
    const go = () => feed({ type: 'key_nav', dir, heard: !!audio?.state?.turn?.heard, now: vnow() });
    if (speaking) { interruptSpeech(); setTimeout(go, 150); } else go();   // cut Kalam short, then move
    return;
  }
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
// Up / down arrows: Kalam's voice louder or softer, in 5 steps, kept for this laptop.
const VOLUMES = [0.4, 0.55, 0.7, 0.85, 1];
let volIdx = (() => { try { const v = Number(localStorage.getItem('kalam.volume')); return VOLUMES.includes(v) ? VOLUMES.indexOf(v) : VOLUMES.length - 1; } catch { return VOLUMES.length - 1; } })();
function stepVolume(d) {
  const next = Math.max(0, Math.min(VOLUMES.length - 1, volIdx + d));
  const key = next === volIdx ? (d > 0 ? 'volume_max' : 'volume_min') : d > 0 ? 'volume_up' : 'volume_down';
  volIdx = next;
  audio?.setVolume?.(VOLUMES[volIdx]);
  try { localStorage.setItem('kalam.volume', String(VOLUMES[volIdx])); } catch { /* fine without */ }
  logEvent('volume', { level: volIdx + 1, of: VOLUMES.length, t: examSeconds() });
  // said at the new level, so she hears the change; never over a sentence Kalam is reading
  if (!speaking) ttsSpeak(mods.lang ? mods.lang.t(key, curLang()) : '', curLang()).catch(() => {});
  renderSoon();
}

function onKeyUp(e) {
  if (e.key === 'Control') { cmdKeyUp(); return; }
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
  $('setup-form').addEventListener('keydown', onSetupKey);   // Enter never starts the exam
  $('paper').addEventListener('change', () => onPaperChange(true));
  for (const id of ['student', 'roll', 'minutes', 'extra', 'lang', 'turn-mode', 'hold', 'auto-send', 'theme', 'text-size', 'focus-voice']) $(id)?.addEventListener('change', savePrefs);
  for (const id of ['student', 'roll', 'minutes', 'extra', 'hold']) $(id).addEventListener('input', onSetupInput);   // live summary
  for (const r of document.querySelectorAll('input[name="turn-choice"]')) {
    r.addEventListener('change', () => { $('turn-mode').value = r.value; $('turn-mode').dispatchEvent(new Event('change')); });
  }
  wireTurnButton();
  $('lang').addEventListener('change', () => { touched.lang = true; renderPills(); });   // the voice row is per language
  $('mic-btn').addEventListener('click', toggleMicTest);
  $('voice-btn').addEventListener('click', testVoice);
  $('voice-yes').addEventListener('click', () => answerVoiceCheck(true));
  $('voice-no').addEventListener('click', () => answerVoiceCheck(false));
  $('reset-btn').addEventListener('click', resetSetup);
  $('paper-preview').addEventListener('click', (e) => {
    if (!e.target.closest('#preview-more')) return;
    previewAll = !previewAll;
    renderPaperPreview(currentPaper());
    $('preview-more')?.focus();
  });
  loadSessions();
  // The expected end time moves with the clock; a stalled engine poll is asked again.
  setInterval(() => {
    if ($('setup').hidden) return;
    renderReady();
    if (['loading', 'checking'].includes(earState())) mods.engines?.checkHealth?.({ force: true }).then(renderPills, () => {});
  }, 30000);
  $('pause-btn').addEventListener('click', (e) => { e.currentTarget.blur(); togglePause(); });
  $('resume-btn').addEventListener('click', togglePause);
  $('end-btn').addEventListener('click', () => showEndConfirm(true));   // a second step in the dialog: #end-yes ends it
  $('print-btn').addEventListener('click', () => window.print());
  wireDevices();
  $('home-student').addEventListener('click', goStudent);
  $('home-teacher').addEventListener('click', goTeacher);
  $('home-new').addEventListener('click', dropResume);
  $('join-btn').addEventListener('click', joinPress);
  $('join-back').addEventListener('click', () => { join.gen++; clearTimeout(join.timer); stopAllPlayback(); try { audio?.mute?.(); } catch { /* ignore */ } join.started = false; goTeacher(); });
  $('new-btn').addEventListener('click', () => {
    if (sheet?.local && !confirm('This answer sheet was not saved on the exam server. If you leave now it is lost. Leave anyway?')) return;
    const keep = new URLSearchParams();
    for (const k of ['debug', 'quiet']) if (params.has(k)) keep.set(k, params.get(k));
    if (!exam?.fromCode) keep.set('setup', '');
    location.href = location.pathname + (keep.toString() ? '?' + keep.toString().replace(/=(&|$)/g, '$1') : '');
  });
  $('sheet-body').addEventListener('click', (e) => { const li = e.target.closest('.line'); if (li) playLine(li); });
  $('sheet-body').addEventListener('keydown', (e) => {
    const li = e.target.closest?.('.line');
    if (li && (e.key === 'Enter' || e.key === ' ')) { e.preventDefault(); playLine(li); }
  });
  document.addEventListener('keydown', onKeyDown);
  document.addEventListener('keyup', onKeyUp);
  // Focus lost while Space is held (an invigilator clicked another window, alt-tab): the keyup
  // never comes. Drop the held press (nothing is sent or paused; her words stay in the open turn)
  // instead of leaving the key stuck down; push-to-talk ends as if released.
  const dropHeldKey = () => {
    if (gesture?.pressing && press.src === 'key') { clearPress(); renderSoon(); }
    if (pushToTalk) { pushToTalk = false; audio?.endNow?.(); }
    cancelCmdKey();   // Ctrl let go outside the page: no command
  };
  window.addEventListener('blur', dropHeldKey);
  document.addEventListener('visibilitychange', () => { if (document.hidden) dropHeldKey(); });
}

// The newest answer sheet. Shown on its own only when the Recent exams card is not (no session list).
function showLastSheetLink() {
  const p = $('last-sheet');
  const id = sessions?.[0]?.id || prefs.get('lastSession', null);
  if (!id || params.get('sheet')) { p.hidden = true; return; }
  p.innerHTML = `Last exam on this laptop: <a href="${sheetHref(id)}">open its answer sheet</a>.`;
  p.hidden = !$('recent').hidden;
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
// 0. Home and the student's exam code. The laptop opens on "I am a student" (one big button or
// Space) and "I am a teacher". The student says the 6-digit code the teacher gave the room, all
// six at once, or ONE DIGIT AT A TIME: beep, say "चार", Kalam repeats it, beep again... Since 7 Dec
// Kalam beeps and listens by itself after each of its lines (joinAutoListen): no key is needed; a
// press still cuts Kalam short and listens, the number keys type digits. After six digits the
// code is looked up; a code that opens a paper goes straight into the exam (no "is that right?"),
// a wrong one is read back and she starts again. "गलत" removes the last digit.
// ---------------------------------------------------------------------------------------------
const CODE_LEN = 6;
const JOIN_LISTEN_MS = 7000;     // no speech this long after the beep: "I heard nothing"
const JOIN_WHOLE_MS = 12000;     // the same for the whole code (she may take ~10 s to say six digits)
// whole: the first press takes all six digits in one go; after that (or if that fails) one digit per press.
const join = { digits: [], mode: 'idle', gen: 0, timer: null, speaking: false, started: false, fixAt: null, undos: {}, fixTries: {}, whole: true, pressWhole: false };
const wholeNext = () => join.whole && !join.digits.length && join.fixAt == null;
const joinLang = () => (prefs.get('setup')?.lang === 'en' ? 'en' : 'hi');
const joinT = (key, vars) => (mods.lang ? mods.lang.t(key, joinLang(), vars) : '');
const digitsSaid = (ds) => (mods.lang ? mods.lang.digitsSpoken(ds, joinLang()) : ds.join(' '));

function joinLook() {
  const th = prefs.get('setup')?.theme;
  for (const id of ['home', 'join']) $(id).dataset.theme = ['yellow', 'white', 'light'].includes(th) ? th : 'yellow';
}

function renderJoin() {
  const el = $('join');
  el.dataset.mode = join.mode;
  [...$('join-digits').children].forEach((li, i) => {
    const d = join.digits[i];
    li.textContent = d != null ? String(d) : '';
    li.dataset.s = join.fixAt === i ? 'fix' : d != null ? 'filled' : i === join.digits.length ? 'next' : 'empty';
  });
  $('join-digits').setAttribute('aria-label', `Exam code: ${join.digits.length} of ${CODE_LEN} digits${join.digits.length ? ': ' + join.digits.join(' ') : ''}`);
  const hi = joinLang() === 'hi';
  const whole = join.mode === 'listening' ? join.pressWhole : wholeNext();
  const label = {
    idle: whole ? (hi ? ['बीप के बाद पूरा कोड बोलिए', 'After the beep, say the whole code'] : ['After the beep, say the whole code', ''])
      : hi ? ['बीप के बाद एक अंक बोलिए', 'After the beep, say one digit'] : ['After the beep, say one digit', ''],
    listening: whole ? (hi ? ['बोलिए, पूरा कोड', 'Say all six digits now'] : ['Say all six digits now', ''])
      : hi ? ['बोलिए, मैं सुन रहा हूँ', 'Say one digit now'] : ['Say one digit now', ''],
    busy: hi ? ['रुकिए…', 'One moment'] : ['One moment…', ''],
    found: hi ? ['कोड सही है', 'Opening your paper'] : ['The code is right', 'Opening your paper'],
    wrong: hi ? ['बीप के बाद पहला अंक बोलिए', 'After the beep, say the first digit'] : ['After the beep, say the first digit', ''],
  }[join.mode] || ['', ''];
  $('join-btn-t').innerHTML = `<span lang="${hi ? 'hi' : 'en'}">${esc(label[0])}</span>${label[1] ? `<span class="en" lang="en">${esc(label[1])}</span>` : ''}`;
  $('join-btn-s').innerHTML = whole
    ? '<span lang="hi">छहों अंक एक साथ बोलिए, जैसे “चार सात दो…”</span> · <span lang="en">All six digits in one go</span>'
    : '<span lang="hi">गलत अंक? “गलत” बोलिए</span> · <span lang="en">Wrong digit? Say “galat”</span>';
  $('join-btn').setAttribute('aria-disabled', join.mode === 'busy' || join.mode === 'found' ? 'true' : 'false');
}

function joinStatus(text) { setText($('join-status'), text || ''); $('join-status').lang = joinLang(); }

// Kalam says a line on the code screen; a press while it talks cuts it short and listens.
async function joinSay(key, vars, extra = '') {
  const text = [key ? joinT(key, vars) : '', extra].filter(Boolean).join(' ');
  joinStatus(text);
  join.speaking = true;
  const gen = join.gen;
  try { await ttsSpeak(text, joinLang()); } catch (e) { console.warn('[kalam] join voice', e); }
  join.speaking = false;
  joinAutoListen(key, gen);
}

// Hands-free code screen (7 Dec): when Kalam's line ends and the screen waits for her, it beeps
// and listens by itself, so a student who cannot press a key never has to (the press and the
// number keys still work, and a press cuts Kalam short). Lines that call the teacher, and lines
// followed by more of Kalam's own work, do not listen. After JOIN_QUIET_AFTER silent turns in a
// row Kalam stops asking and listens on quietly: an empty room is not talked at, and the code
// still works whenever she says it.
const JOIN_NO_AUTO = new Set(['join_mic', 'join_offline', 'join_start_failed', 'join_found', 'join_checking', 'join_wait']);
const JOIN_QUIET_AFTER = 3;
function joinAutoListen(key, gen) {
  if (JOIN_NO_AUTO.has(key)) return;
  setTimeout(() => {
    if (gen !== join.gen || exam || $('join').hidden || join.speaking) return;   // she pressed, typed or left
    if (join.mode !== 'idle' && join.mode !== 'wrong') return;                  // Kalam is still busy
    joinPress({ auto: true });
  }, 250);
}

function showHome() {
  joinLook();
  showScreen('home');
  setTimeout(() => $('home-student').focus({ preventScroll: true }), 0);
}

// ---- Back after a crash (4 Dec) ------------------------------------------------------------
// While an exam runs, its id and key stay in this browser ('kalam.active'; the key only lets
// this laptop add to that one exam). After a reload, a browser crash or a restart, Home asks the
// server for that exam's log; if it has no 'finished' entry the big button becomes "Continue your
// exam" (Space): the same session and log, her saved lines, the question she was on and the time
// she had left. "New exam" beside Teacher drops it (the half exam stays on the teacher's list).
const RESUME_MAX_MS = 12 * 3600 * 1000;
let resumable = null;   // {id, key, theme, textSize, fromCode, plan: resumeFromLog(...)}

async function checkResume() {
  const a = prefs.get('active', null);
  if (!a) return;
  if (!a.id || !a.key || !(Date.now() - (Number(a.at) || 0) < RESUME_MAX_MS)) { prefs.set('active', null); return; }
  auth.setKey(a.id, a.key);
  let data;
  try { data = await getJSON(`/api/sessions/${encodeURIComponent(a.id)}`, auth.headers(a.id)); } catch (e) {
    if (e.status === 404 || e.status === 403) prefs.set('active', null);   // gone, or not this laptop's: a network error keeps it
    console.warn('[kalam] resume check', e);
    return;
  }
  const plan = mods.core?.resumeFromLog?.(data);
  if (!plan || !plan.paper) { prefs.set('active', null); return; }
  if (Number(a.tMs) > plan.tMs && Number.isFinite(Number(a.elapsedMs))) {   // this browser's clock is newer than the log
    plan.tMs = Math.round(Number(a.tMs));
    plan.elapsedMs = Math.round(Math.max(0, Number(a.elapsedMs)));
  }
  if (exam || join.started) return;   // someone pressed on while we asked
  resumable = { ...a, plan };
  renderHomeResume();
}

function renderHomeResume() {
  const t = $('home-student').querySelector('.k-big-t');
  if (t.dataset.plain == null) t.dataset.plain = t.innerHTML;
  $('home-new').hidden = !resumable;
  $('home').dataset.resume = resumable ? 'yes' : 'no';
  if (!resumable) { t.innerHTML = t.dataset.plain; return; }
  const p = resumable.plan;
  const left = Math.max(0, Math.ceil(((p.minutes + p.extra) * 60000 - p.elapsedMs) / 60000));
  const who = p.student && p.student !== 'Student' ? `${p.student} · ` : '';
  t.innerHTML = `<span lang="hi">अपना एग्ज़ाम जारी रखिए</span><span class="en" lang="en">Continue the exam · ${esc(who)}Q${esc(p.q)}, ${esc(p.lines.length)} lines saved, ${esc(left)} min left</span>`;
}

function dropResume() {
  resumable = null;
  prefs.set('active', null);
  renderHomeResume();
  $('home-student').focus({ preventScroll: true });
}

async function resumeStudent() {
  if (join.started || starting || exam) return;   // Space and the click of the same press
  join.started = true;
  const r = resumable;
  const p = r.plan;
  const lang = p.lang;
  const say = async (hi, en) => { try { await ttsSpeak(lang === 'en' ? en : hi, lang); } catch { /* the screen says it too */ } };
  try { await ensureMic(); noMic = false; } catch (e) {
    join.started = false;
    note('bad', micErrorText(e));
    return say('माइक नहीं मिला। शिक्षक को बुलाइए।', 'No microphone. Please call the teacher.');
  }
  for (let i = 0; startBlock && i < 120; i++) {   // the listening engine is still loading
    if (i === 0) say('रुकिए, कलम तैयार हो रहा है।', 'One moment, Kalam is getting ready.');
    await sleep(1000);
  }
  if (startBlock || !mods.core?.createMachine) { join.started = false; return say('अभी नहीं हो पाया। शिक्षक को बुलाइए।', 'That did not work. Please call the teacher.'); }
  const cfg = {
    student: p.student || 'Student', roll: p.roll, paper: p.paper, minutes: p.minutes, extra: p.extra, lang,
    turnMode: p.turnMode, holdMs: p.holdMs ?? 1000, autoSendMs: p.autoSendMs ?? AUTO_SEND_DEFAULT_S * 1000,
    theme: ['yellow', 'white', 'light'].includes(r.theme) ? r.theme : 'yellow', textSize: ['36', '48', '64'].includes(r.textSize) ? r.textSize : '36',
  };
  resumable = null;
  starting = true;
  try {
    stopMicTest();
    await launchExam(cfg, r.id, { fromCode: !!r.fromCode, resume: p });
  } finally {
    starting = false;
    join.started = false;
  }
}

function goTeacher() {
  history.replaceState(null, '', location.pathname + '?setup');
  showScreen('setup');
}

async function goStudent() {
  if (resumable) return resumeStudent();
  if (join.started) return;          // Space and the click of the same press
  join.started = true;
  join.digits = [];
  join.undos = {};
  join.fixTries = {};
  join.whole = true;
  join.mode = 'busy';
  joinLook();
  showScreen('join');
  renderJoin();
  try { await ensureMic(); } catch (e) {
    // Say what is wrong (the mic), then leave the invigilator the browser's fix on screen.
    join.mode = 'idle'; renderJoin();
    await joinSay('join_mic');
    $('join-status').innerHTML = `<span lang="${joinLang()}">${esc(joinT('join_mic'))}</span> <span lang="en">${esc(micErrorText(e))}</span>`;
    return;
  }
  join.mode = 'idle';
  renderJoin();
  setTimeout(() => $('join-btn').focus({ preventScroll: true }), 0);
  await joinSay('join_intro');
}

// One press = listen for one digit (or a few). Ignored while Kalam looks the code up.
// opts.auto: started by Kalam after its line (joinAutoListen); opts.quiet: no beep, no "speak now"
// (after JOIN_QUIET_AFTER silent turns). A real press or key starts the silent count again.
async function joinPress(opts) {
  const auto = opts?.auto === true, quiet = auto && opts?.quiet === true;
  if ($('join').hidden || join.mode === 'busy' || join.mode === 'found' || join.mode === 'listening') return;
  if (join.speaking) { stopAllPlayback(); interruptSpeechNow?.(); join.speaking = false; }
  if (!auto) join.silent = 0;
  const gen = ++join.gen;
  join.pressWhole = wholeNext();
  join.mode = 'listening';
  renderJoin();
  if (!quiet) {
    joinStatus(joinLang() === 'hi' ? 'बोलिए…' : 'Speak now…');
    await beep('listen');
  }
  if (gen !== join.gen) return;
  // One short word: 0.7 s of quiet ends it (1.5 s for sentences), so each digit feels quick.
  // "एक" can be under 0.25 s, the usual blip cut-off: on this screen 0.12 s of speech counts.
  // The whole code: 1.2 s of quiet ends it, so a short breath between digits does not.
  audioObj()?.listen(join.pressWhole ? { mode: 'reply', endMs: 1200, maxMs: 10000, minSpeechMs: 120 }
    : { mode: 'reply', endMs: 700, maxMs: 4000, minSpeechMs: 120 });
  clearTimeout(join.timer);
  join.timer = setTimeout(async () => {
    if (gen !== join.gen || join.mode !== 'listening') return;
    try { audio?.mute?.(); } catch { /* ignore */ }
    join.mode = 'idle'; renderJoin();
    join.silent = (join.silent || 0) + 1;
    if (join.silent >= JOIN_QUIET_AFTER) {           // nobody is speaking: stop asking, keep listening
      if (join.silent === JOIN_QUIET_AFTER) joinStatus(joinT(join.pressWhole ? 'join_silence_whole' : 'join_silence'));
      joinPress({ auto: true, quiet: true });
      return;
    }
    await joinSay(join.pressWhole ? 'join_silence_whole' : 'join_silence');
  }, join.pressWhole ? JOIN_WHOLE_MS : JOIN_LISTEN_MS);
}

async function joinUtterance(clip) {
  clearTimeout(join.timer);
  join.silent = 0;                                   // she spoke: Kalam asks out loud again
  const gen = join.gen;
  try { audio?.mute?.(); } catch { /* ignore */ }
  join.mode = 'busy';
  renderJoin();
  // The server picks one of the ten digits (Hindi or English words) or "undo" (galat), or says
  // it is not clear. The browser's own ear (online demo) only gives text: parse that instead.
  let res = null;
  const whole = join.pressWhole;
  try {
    const wav = clip?.wav ? clip : await toWav(clip);
    res = await transcribe(wav, whole ? 'code' : 'digits', joinLang(), () => joinStatus(joinT('join_wait')));
  } catch (e) { console.warn('[kalam] join: the ear did not answer', e); }
  if (gen !== join.gen) return;
  if (whole) return joinWhole(res);
  let digits = [], undo = false;
  if (res && res.digit != null) {
    if (res.digit === 'undo') undo = true; else digits = [res.digit];
  } else if (res && !res.dropped && res.text && mods.lang) {
    ({ digits, undo } = mods.lang.digitsOfPress(res.text, Number(clip?.speechMs ?? clip?.ms) || 0));
  }
  console.info('[kalam] join heard', res?.digit ?? JSON.stringify(res?.text || ''), res?.digitP != null ? `p=${res.digitP}` : '', '->', digits.join(''), undo ? '(undo)' : '');
  join.mode = 'idle';
  return joinTake(digits, undo);
}

// Levenshtein distance between two digit strings (a digit misheard, dropped or added).
function editDistance(a, b) {
  let prev = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const cur = [i];
    for (let j = 1; j <= b.length; j++) cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] === b[j - 1] ? 0 : 1));
    prev = cur;
  }
  return prev[b.length];
}

// The whole code in one go. The server gives two looks at the clip: a free transcript (its digits
// are read here) and the best of the codes that exist on this laptop with its share of belief.
// A paper opens only when they agree; otherwise she goes on one digit per press.
async function joinWhole(res) {
  const L = mods.lang;
  // The digits of each transcript (Hindi and English listens). The ear sometimes runs on and says
  // the code twice: keep the first six when the rest repeats them.
  const reads = (res && !res.dropped && L ? [res.text, ...(res.texts || [])] : []).filter(Boolean).map((s) => {
    const d = L.parseDigits(s).digits;
    return d.length > CODE_LEN && d.slice(CODE_LEN).every((x, i) => x === d[i % CODE_LEN]) ? d.slice(0, CODE_LEN) : d;
  });
  const known = new Set(papers.map((p) => p.code).filter(Boolean));
  let code = reads.map((d) => d.join('')).find((s) => s.length === CODE_LEN && known.has(s)) || null;
  if (!code && res?.code && (res.codeP ?? 0) >= 0.9
    && reads.some((d) => d.length >= 4 && d.length <= 8 && editDistance(d.join(''), res.code) <= 2)) code = res.code;   // a digit or two misheard
  // What she is told she said: the read closest to six digits.
  const heard = reads.slice().sort((a, b) => Math.abs(a.length - CODE_LEN) - Math.abs(b.length - CODE_LEN))[0] || [];
  console.info('[kalam] join heard whole', JSON.stringify(res?.text || ''), '->', heard.join(''), 'best', res?.code, res?.codeP, '=>', code || 'one by one');
  join.whole = false;              // from here on one digit per press (fixes, "गलत", the rest)
  join.mode = 'idle';
  const sayable = (d) => (L?.CODE_DIGITS || []).includes(d);
  if (code || heard.length === CODE_LEN) {
    // A known code, or six digits that may be one off a code (joinCheck asks for that digit
    // again) or no code at all (joinCheck says so and starts over, one digit at a time).
    join.digits = code ? [...code].map(Number) : heard;
    join.mode = 'busy';
    renderJoin();
    await joinSay('join_digit', { digit: digitsSaid(join.digits) });
    return joinCheck();
  }
  if (heard.length && heard.length < CODE_LEN && heard.every(sayable)) {      // part of it: keep it
    join.digits = heard;
    renderJoin();
    return joinSay('join_some', { digits: digitsSaid(heard) });
  }
  join.digits = [];
  renderJoin();
  return joinSay('join_whole_failed');
}

// A digit (or a few) from her voice or the number keys; "गलत" / Backspace removes the last one.
async function joinTake(digits, undo) {
  if (join.fixAt != null && digits.length) {        // "say digit 3 again": that one place only
    join.digits[join.fixAt] = digits[0];
    join.fixAt = null;
    renderJoin();
    return joinCheck();
  }
  if (undo && !digits.length) {
    if (!join.digits.length) { renderJoin(); return joinSay('join_nothing_to_remove'); }
    join.digits.pop();
    const at = join.digits.length;                 // the place she is fixing
    join.undos[at] = (join.undos[at] || 0) + 1;
    renderJoin();
    // The same place undone twice: this digit keeps being misheard. English digit words are
    // heard best (59 of 60 in our tests), and the number keys are exact.
    return joinSay('join_removed', { digits: digitsSaid(join.digits) || '—' }, join.undos[at] >= 2 ? joinT('join_try_english') : '');
  }
  if (!digits.length) {
    join.misses = (join.misses || 0) + 1;     // two misses in a row: English digits or the keys
    renderJoin();
    return joinSay(join.misses >= 2 ? 'join_unclear_again' : 'join_unclear');
  }
  join.misses = 0;
  const took = digits.slice(0, CODE_LEN - join.digits.length);
  join.digits.push(...took);
  if (join.digits.length >= CODE_LEN) join.mode = 'busy';    // the code is complete: no more presses
  renderJoin();
  // "चार। अगला अंक।" after the first digit; then only the digit, to keep the rhythm quick.
  if (join.digits.length < CODE_LEN) return joinSay('join_digit', { digit: digitsSaid(took) }, join.digits.length === 1 ? joinT('join_next') : '');
  await joinSay('join_digit', { digit: digitsSaid(took) });
  return joinCheck();
}

// The number keys type a digit straight in (exact, for students who can type); Backspace = galat.
function joinKey(e) {
  if (join.mode === 'busy' || join.mode === 'found') return false;
  const d = /^[0-9]$/.test(e.key) ? Number(e.key) : null;
  if (d == null && e.key !== 'Backspace') return false;
  e.preventDefault();
  // Kalam listens by itself most of the time now: a typed digit ends that listen and is taken.
  if (join.mode === 'listening') { clearTimeout(join.timer); try { audio?.mute?.(); } catch { /* ignore */ } join.mode = 'idle'; }
  if (join.speaking) { stopAllPlayback(); interruptSpeechNow?.(); join.speaking = false; }
  join.gen++;
  join.silent = 0;
  joinTake(d == null ? [] : [d], d == null);
  return true;
}

async function joinCheck() {
  join.mode = 'busy';
  renderJoin();
  const code = join.digits.join('');
  let paper = papers.find((p) => p.code === code) || null;
  let reachable = true;
  if (!paper) {
    try { paper = await getJSON(`/api/papers/by-code/${encodeURIComponent(code)}`); } catch (e) {
      paper = null;
      if (e.status !== 404) reachable = papers.length > 0;
    }
  }
  if ((!paper || !Array.isArray(paper.questions)) && reachable) {
    // One digit off from exactly one paper's code (a misheard digit): ask for that digit again.
    const near = papers.filter((p) => p.code && [...p.code].filter((c, i) => c !== String(join.digits[i])).length === 1);
    if (near.length === 1) {
      const at = [...near[0].code].findIndex((c, i) => c !== String(join.digits[i]));
      join.fixAt = at;
      join.fixTries[at] = (join.fixTries[at] || 0) + 1;
      join.mode = 'idle';
      renderJoin();
      // Asked for the same digit twice: it keeps being misheard; English words or the keys.
      return joinSay('join_fix', { n: at + 1, digits: digitsSaid(join.digits) }, join.fixTries[at] >= 2 ? joinT('join_try_english') : '');
    }
  }
  if (!paper || !Array.isArray(paper.questions) || !paper.questions.length) {
    const said = digitsSaid(join.digits);
    join.digits = [];
    join.mode = reachable ? 'wrong' : 'idle';
    renderJoin();
    return reachable ? joinSay('join_wrong', { digits: said }) : joinSay('join_offline');
  }
  // The right code: straight into the exam with the paper's own time and language.
  join.mode = 'found';
  renderJoin();
  if (!papers.some((p) => p.id === paper.id)) await loadPapers();
  if (!papers.some((p) => p.id === paper.id)) papers.unshift(paper);
  $('paper').value = paper.id;
  onPaperChange(true);
  if (paper.lang === 'hi' || paper.lang === 'en') $('lang').value = paper.lang;
  if (Number.isInteger(paper.minutes)) { $('minutes').value = paper.minutes; autoExtra(); }
  $('student').value = '';
  if ($('roll')) $('roll').value = '';
  await joinSay('join_found');
  await onStart(null, { fromCode: true });
  if (!exam) {                       // could not start (mic, engine): say so, let her try again
    join.mode = 'idle';
    join.digits = [];
    showScreen('join');
    renderJoin();
    await joinSay('join_start_failed');
  }
}

// ---------------------------------------------------------------------------------------------
// Boot: the setup screen is usable before models (or even modules) are ready.
// ---------------------------------------------------------------------------------------------
async function boot() {
  wireUi();
  // The laptop opens on Home (Student / Teacher). Teachers' links (?setup, ?paper=), answer-sheet
  // links (?sheet=) and the test harness (?debug) go straight to their screen.
  const direct = ['setup', 'paper', 'sheet', 'debug'].some((k) => params.has(k)) && !params.has('home');
  if (direct) showScreen('setup'); else showHome();
  if (params.get('sheet')) { showScreen('sheet'); $('sheet-msg').textContent = 'Loading the answer sheet…'; }
  restorePrefs();
  if (DEBUG) exposeDebug();
  await Promise.all([loadPapers(), loadModules().then(initEngines)]);
  if (!direct) checkResume();
  restorePrefs();
  renderScreenPreview();
  renderPills();
  showLastSheetLink();
  const sheetId = params.get('sheet');
  if (sheetId) await showSheet(sheetId);
}

boot();
