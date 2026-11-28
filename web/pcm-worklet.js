// pcm-worklet.js: AudioWorklet that turns the microphone into 16 kHz mono Float32 chunks.
//
// The file is loaded twice, in two different ways:
//  - audio.js calls audioWorklet.addModule() on it: then AudioWorkletProcessor exists and the
//    'pcm-16k' processor is registered.
//  - audio.js (ScriptProcessor fallback) and the node tests import { Resampler } from it as a
//    plain ES module: then the processor part is skipped.

/**
 * Band-limited resampler (windowed-sinc interpolation), streaming.
 * Down-sampling 48 kHz -> 16 kHz needs a low-pass filter first, or everything between 8 and
 * 24 kHz folds back into the speech band. The kernel is a Blackman-windowed sinc with its
 * cut-off just below the output Nyquist, read from a precomputed table.
 */
export class Resampler {
  /**
   * @param {number} inRate  input sample rate (e.g. 48000 or 44100)
   * @param {number} outRate output sample rate (16000)
   * @param {{zeros?: number, rolloff?: number, resolution?: number}} [opts]
   */
  constructor(inRate, outRate = 16000, opts = {}) {
    this.inRate = inRate;
    this.outRate = outRate;
    this.step = inRate / outRate; // input samples per output sample
    this.passthrough = inRate === outRate;
    if (this.passthrough) return;

    // Cut-off as a fraction of the input Nyquist: 0.92 x 8 kHz = 7.36 kHz for 16 kHz output.
    const cut = Math.min(1, outRate / inRate) * (opts.rolloff ?? 0.92);
    const zeros = opts.zeros ?? 12; // sinc zero crossings kept on each side
    const res = opts.resolution ?? 64; // table points per input sample
    this.half = zeros / cut; // kernel half-width, in input samples
    this.res = res;

    // One side of the symmetric kernel, sampled every 1/res input samples.
    const n = Math.ceil(this.half * res) + 2;
    this.table = new Float32Array(n);
    for (let i = 0; i < n; i++) {
      const d = i / res;
      if (d >= this.half) continue; // stays 0
      const x = cut * d;
      const sinc = x === 0 ? 1 : Math.sin(Math.PI * x) / (Math.PI * x);
      const r = d / this.half;
      const blackman = 0.42 + 0.5 * Math.cos(Math.PI * r) + 0.08 * Math.cos(2 * Math.PI * r);
      this.table[i] = cut * sinc * blackman;
    }

    // Input history. It starts with silence so the first outputs have a full kernel.
    const pad = Math.ceil(this.half) + 1;
    this.rest = new Float32Array(pad);
    this.pos = pad; // input-time (index into rest) of the next output sample
  }

  /**
   * Feed input samples, get every output sample that can be computed so far.
   * @param {Float32Array} input
   * @returns {Float32Array}
   */
  push(input) {
    if (this.passthrough) return Float32Array.from(input);
    const buf = new Float32Array(this.rest.length + input.length);
    buf.set(this.rest, 0);
    buf.set(input, this.rest.length);

    const { half, step, table, res } = this;
    const tmax = table.length - 1;
    // Output k needs input up to floor(pos + k*step + half), which must be inside buf.
    const room = buf.length - 1 - half - this.pos;
    const count = room >= 0 ? Math.floor(room / step) + 1 : 0;
    const out = new Float32Array(count);

    let pos = this.pos;
    for (let k = 0; k < count; k++) {
      const lo = Math.ceil(pos - half);
      const hi = Math.floor(pos + half);
      let acc = 0;
      for (let n = lo; n <= hi; n++) {
        const idx = Math.abs(pos - n) * res;
        const i = idx | 0;
        if (i >= tmax) continue;
        const h = table[i] + (table[i + 1] - table[i]) * (idx - i); // linear interpolation
        acc += buf[n] * h;
      }
      out[k] = acc;
      pos += step;
    }

    // Keep only the history the next output still needs.
    const keepFrom = Math.max(0, Math.floor(pos - half) - 1);
    this.rest = buf.slice(keepFrom);
    this.pos = pos - keepFrom;
    return out;
  }
}

// ---------------------------------------------------------------- the worklet processor
// Only defined inside AudioWorkletGlobalScope (where `sampleRate` and registerProcessor exist).
if (typeof AudioWorkletProcessor === 'function' && typeof registerProcessor === 'function') {
  class PcmProcessor extends AudioWorkletProcessor {
    constructor(options) {
      super();
      const o = (options && options.processorOptions) || {};
      // `sampleRate` is the AudioContext rate, a global of the worklet scope.
      // eslint-disable-next-line no-undef
      this.resampler = new Resampler(sampleRate, o.targetRate || 16000);
      this.chunk = o.chunk || 320; // 20 ms at 16 kHz
      this.buf = new Float32Array(this.chunk);
      this.fill = 0;
      this.running = true;
      this.port.onmessage = (e) => {
        if (e.data && e.data.type === 'stop') this.running = false;
      };
    }

    process(inputs) {
      const channels = inputs[0];
      if (channels && channels.length > 0 && channels[0]) {
        // Mix down to mono.
        let mono = channels[0];
        if (channels.length > 1) {
          mono = new Float32Array(channels[0].length);
          for (const ch of channels) {
            for (let i = 0; i < mono.length; i++) mono[i] += ch[i] / channels.length;
          }
        }
        const out = this.resampler.push(mono);
        for (let i = 0; i < out.length; i++) {
          this.buf[this.fill++] = out[i];
          if (this.fill === this.chunk) {
            // Transfer the chunk to the main thread (no copy) and start a new one.
            this.port.postMessage(this.buf, [this.buf.buffer]);
            this.buf = new Float32Array(this.chunk);
            this.fill = 0;
          }
        }
      }
      return this.running; // false lets the node be garbage-collected after 'stop'
    }
  }
  registerProcessor('pcm-16k', PcmProcessor);
}
