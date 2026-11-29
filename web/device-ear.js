// The on-device ear for the web preview: Whisper large-v3-turbo running inside the browser on the
// laptop's own GPU (WebGPU, transformers.js). No speech server and no cloud: her audio never leaves
// the laptop. The model (about 560 MB, 4-bit) downloads once from Hugging Face and is cached by the
// browser. Used only when there is no Apni Kalam server (the static preview); the real product uses
// the server's models (server/asr.py).

const TF_URL = 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@3.5.1';
// Model sizes for different GPUs (dtype per part: [with shader-f16, without]).
export const DEVICE_MODELS = {
  turbo: { id: 'onnx-community/whisper-large-v3-turbo', label: 'Whisper large-v3-turbo',
    dtype: [{ encoder_model: 'q4f16', decoder_model_merged: 'q4f16' }, { encoder_model: 'q4', decoder_model_merged: 'q4' }] },
  // (a 16-bit turbo encoder, 1.5 GB, crashed the tab while downloading: not offered)
  small: { id: 'onnx-community/whisper-small', label: 'Whisper small',
    dtype: [{ encoder_model: 'fp16', decoder_model_merged: 'q4' }, { encoder_model: 'fp32', decoder_model_merged: 'q4' }] },
  base: { id: 'onnx-community/whisper-base', label: 'Whisper base',
    dtype: [{ encoder_model: 'fp32', decoder_model_merged: 'q4' }, { encoder_model: 'fp32', decoder_model_merged: 'q4' }] },
};
let modelKey = (() => {
  try { const k = new URLSearchParams(globalThis.location?.search || '').get('ear_model'); return DEVICE_MODELS[k] ? k : 'turbo'; } catch { return 'turbo'; }
})();
export function setDeviceModel(k) { if (DEVICE_MODELS[k] && !pipe && !loading) modelKey = k; return modelKey; }
export const DEVICE_MODEL_LABEL = 'Whisper in this browser (WebGPU)';
export const deviceModel = () => ({ key: modelKey, ...DEVICE_MODELS[modelKey] });

let pipe = null;
let loading = null;
let info = { state: 'idle', progress: 0, loadedMB: 0, totalMB: 0, error: null, dtype: null };
const listeners = new Set();

export function deviceEarInfo() { return { ...info }; }
export function onDeviceEar(fn) { listeners.add(fn); return () => listeners.delete(fn); }
function set(patch) {
  info = { ...info, ...patch };
  for (const fn of listeners) { try { fn(deviceEarInfo()); } catch { /* a listener never breaks loading */ } }
}

// Ask for the fastest GPU. It is only a hint: on a dual-GPU Windows laptop, Windows decides which GPU
// Chrome gets (Settings > System > Display > Graphics), and on this laptop Chrome still got the Intel
// Iris Xe, not the RTX (2026-11-30). On a single-GPU machine (a Mac, a desktop) it is the only GPU anyway.
const GPU_HINT = { powerPreference: 'high-performance' };

/** WebGPU present and an adapter available (Chrome / Edge on Windows, Mac and recent Android). */
export async function deviceEarPossible() {
  try {
    if (!globalThis.navigator?.gpu) return false;
    return !!(await navigator.gpu.requestAdapter(GPU_HINT));
  } catch { return false; }
}

/** Which GPU the browser gave us (vendor / architecture), for the banner and the logs. */
export async function deviceGpu() {
  try {
    const a = await navigator.gpu?.requestAdapter(GPU_HINT);
    return a ? { vendor: a.info?.vendor || '', architecture: a.info?.architecture || '', f16: a.features.has('shader-f16') } : null;
  } catch { return null; }
}

/** Load the model once (progress through onDeviceEar). Resolves to the pipeline. */
export function loadDeviceEar() {
  if (pipe) return Promise.resolve(pipe);
  if (loading) return loading;
  loading = (async () => {
    set({ state: 'loading', progress: 0, error: null });
    const adapter = await navigator.gpu.requestAdapter(GPU_HINT);
    const f16 = !!adapter?.features?.has?.('shader-f16');
    const m = DEVICE_MODELS[modelKey];
    const dtype = m.dtype[f16 ? 0 : 1];
    const gpuName = [adapter?.info?.vendor, adapter?.info?.architecture].filter(Boolean).join(' ');
    set({ dtype: JSON.stringify(dtype), model: m.label, gpu: gpuName });
    const tf = await import(/* @vite-ignore */ TF_URL);
    tf.env.allowLocalModels = false;
    // the same hint for ONNX Runtime's own adapter request (it picks the GPU the model runs on)
    try { if (tf.env.backends?.onnx?.webgpu) tf.env.backends.onnx.webgpu.powerPreference = 'high-performance'; } catch { /* older runtime */ }
    const files = new Map();   // file -> [loaded, total]
    const progress_callback = (e) => {
      if (e.status === 'progress' && e.file) {
        files.set(e.file, [e.loaded || 0, e.total || 0]);
        let l = 0, t = 0;
        for (const [a, b] of files.values()) { l += a; t += b; }
        set({ progress: t ? Math.min(0.99, l / t) : 0, loadedMB: Math.round(l / 1e6), totalMB: Math.round(t / 1e6) });
      }
    };
    pipe = await tf.pipeline('automatic-speech-recognition', m.id, { device: 'webgpu', dtype, progress_callback });
    // One warm-up (compiles the GPU shaders) that also measures this laptop: Whisper always reads a
    // 30 s window, so a short clip costs about what a sentence costs. The banner shows it, so a slow
    // laptop says so at once instead of leaving someone waiting.
    const w0 = performance.now();
    try { await pipe(new Float32Array(16000), { language: 'hindi', task: 'transcribe' }); } catch { /* fine */ }
    set({ sentenceMs: Math.round(performance.now() - w0) });
    set({ state: 'ready', progress: 1 });
    return pipe;
  })().catch((e) => {
    loading = null;
    set({ state: 'failed', error: String(e?.message || e) });
    throw e;
  });
  return loading;
}

/** 16 kHz mono PCM16 WAV -> Float32Array samples. */
export function wavToFloat32(buf) {
  const ab = buf instanceof ArrayBuffer ? buf : buf.buffer.slice(buf.byteOffset, buf.byteOffset + buf.byteLength);
  const dv = new DataView(ab);
  let off = 12, dataOff = 44, dataLen = ab.byteLength - 44;
  while (off + 8 <= ab.byteLength) {                    // find the "data" chunk
    const id = String.fromCharCode(dv.getUint8(off), dv.getUint8(off + 1), dv.getUint8(off + 2), dv.getUint8(off + 3));
    const size = dv.getUint32(off + 4, true);
    if (id === 'data') { dataOff = off + 8; dataLen = Math.min(size, ab.byteLength - dataOff); break; }
    off += 8 + size + (size & 1);
  }
  const n = Math.floor(dataLen / 2);
  const out = new Float32Array(n);
  for (let i = 0; i < n; i++) out[i] = dv.getInt16(dataOff + i * 2, true) / 32768;
  return out;
}

/** Transcribe one clip on the device. Returns { text, ms }. */
export async function deviceTranscribe(wav, { lang = 'hi' } = {}) {
  const p = await loadDeviceEar();
  const samples = wav instanceof Float32Array ? wav : wavToFloat32(wav);
  const t0 = performance.now();
  const out = await p(samples, { language: lang === 'en' ? 'english' : 'hindi', task: 'transcribe', chunk_length_s: 30, stride_length_s: 5 });
  const ms = Math.round(performance.now() - t0);
  set({ sentenceMs: ms });   // the banner keeps showing the real speed on this laptop
  return { text: String(out?.text || '').trim(), ms };
}
