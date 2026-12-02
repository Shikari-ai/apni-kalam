// Own-voice recordings (web/own_voice_sentences.json): hold Space, read, let go. Each take is saved
// as a 16 kHz mono WAV in the Downloads folder (own-voice-<id>.wav); tools/collect_own_voice.py moves
// them into tests/e2e/real/own_voice/ and eval/own_voice_eval.py scores them through Kalam.
// Same microphone settings as the exam app (web/audio.js), so the test matches the exam.
import { encodeWav } from './audio.js';

const $ = (id) => document.getElementById(id);
const RATE = 16000;
let items = [];
let at = 0;
const done = new Set();
let ctx = null;
let source = null;
let node = null;
let chunks = null;     // Float32Array pieces while Space is held
let inRate = 48000;

async function load() {
  const j = await (await fetch('own_voice_sentences.json', { cache: 'no-store' })).json();
  items = j.items;
  try { for (const id of JSON.parse(localStorage.getItem('kalam.ownvoice.done') || '[]')) done.add(id); } catch { /* fine */ }
  at = Math.max(0, items.findIndex((x) => !done.has(x.id)));
  show();
}

function show(state) {
  const it = items[at];
  if (!it) return;
  $('meta').textContent = `${at + 1} of ${items.length} · ${it.set}${it.lang === 'en' ? ' (English paper)' : ''} · ${it.id}`;
  $('say').textContent = it.text;
  $('say').lang = it.lang === 'en' ? 'en' : 'hi';
  $('card').className = 'card' + (chunks ? ' rec' : done.has(it.id) ? ' done' : '');
  $('state').textContent = state || (chunks ? 'Recording… let go of Space when you finish.'
    : done.has(it.id) ? 'Saved. Press → for the next one, or R to record it again.' : 'Hold Space and read it.');
  $('progress').textContent = `${done.size} of ${items.length} recorded.` + (done.size === items.length
    ? ' All done: run  python tools/collect_own_voice.py' : '');
}

async function ensureMic() {
  if (ctx) return;
  const stream = await navigator.mediaDevices.getUserMedia({
    audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1 } });
  ctx = new AudioContext();
  inRate = ctx.sampleRate;
  source = ctx.createMediaStreamSource(stream);
  node = ctx.createScriptProcessor(4096, 1, 1);
  node.onaudioprocess = (e) => { if (chunks) chunks.push(new Float32Array(e.inputBuffer.getChannelData(0))); };
  source.connect(node);
  node.connect(ctx.destination);   // silent: the output buffer is never filled
}

function to16k(parts) {
  const n = parts.reduce((s, p) => s + p.length, 0);
  const all = new Float32Array(n);
  let o = 0;
  for (const p of parts) { all.set(p, o); o += p.length; }
  if (inRate === RATE) return all;
  const ratio = inRate / RATE;
  const out = new Float32Array(Math.floor(n / ratio));
  for (let i = 0; i < out.length; i++) {       // average over each source span (simple low-pass)
    const a = Math.floor(i * ratio);
    const b = Math.min(n, Math.floor((i + 1) * ratio));
    let s = 0;
    for (let k = a; k < b; k++) s += all[k];
    out[i] = s / Math.max(1, b - a);
  }
  return out;
}

function save(it, samples) {
  const wav = encodeWav(samples, RATE);
  const a = document.createElement('a');
  a.href = URL.createObjectURL(new Blob([wav], { type: 'audio/wav' }));
  a.download = `own-voice-${it.id}.wav`;
  a.click();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
  done.add(it.id);
  try { localStorage.setItem('kalam.ownvoice.done', JSON.stringify([...done])); } catch { /* fine */ }
}

document.addEventListener('keydown', async (e) => {
  if (e.code === 'Space') {
    e.preventDefault();
    if (e.repeat || chunks) return;
    try { await ensureMic(); } catch (err) { show(`No microphone: ${err.message}`); return; }
    if (ctx.state === 'suspended') await ctx.resume();
    chunks = [];
    show();
  } else if (e.key === 'ArrowRight') { at = Math.min(items.length - 1, at + 1); show(); }
  else if (e.key === 'ArrowLeft') { at = Math.max(0, at - 1); show(); }
  else if (e.key === 'r' || e.key === 'R') { done.delete(items[at].id); show(); }
});

document.addEventListener('keyup', (e) => {
  if (e.code !== 'Space' || !chunks) return;
  e.preventDefault();
  const parts = chunks;
  chunks = null;
  const samples = to16k(parts);
  if (samples.length < RATE * 0.5) { show('Too short: hold Space while you read.'); return; }
  save(items[at], samples);
  if (at < items.length - 1) at++;
  show();
});

load();
