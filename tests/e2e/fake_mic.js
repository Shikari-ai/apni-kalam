// fake_mic.js: injected with Playwright add_init_script before any app code runs.
//
// 1. The student's mouth. navigator.mediaDevices.getUserMedia() returns a track from a
//    MediaStreamAudioDestinationNode in a harness-owned AudioContext. The harness plays
//    WAV clips (window.__student.play), a looping room-noise bed (noise) and an acoustic
//    echo of the app's own output (echo) into it. Everything after getUserMedia is the
//    app's REAL pipeline: AudioWorklet, VAD, echo gate, WAV upload, server Whisper.
// 2. The room's echo. Every app node connected to an AudioContext destination is also
//    connected to a tap; the tap is fed back into the student mic through a delay and a
//    gain (a laptop speaker heard by its own mic, with no hardware echo cancellation).
// 3. Instruments (window.__student.events): app speech starts/ends with the text spoken
//    (fetch /api/tts -> decodeAudioData -> AudioBufferSourceNode.start), earcons by
//    frequency (incl. the key-mode hold tone and "sent" chime), /api/stt requests and
//    answers with their mode (answer / reply / command), HTTP errors, <audio> playback.
// Nothing here calls the app's debug hooks; the harness only "speaks" and presses real
// keys (Playwright keyboard.down / up on Space, see driver.py).
(() => {
  if (window.__student) return;
  const events = [];
  const rec = (type, data = {}) => { events.push({ type, t: Date.now(), ...data }); };

  const AC = window.AudioContext || window.webkitAudioContext;
  const origConnect = AudioNode.prototype.connect;
  const origBufStart = AudioBufferSourceNode.prototype.start;
  const origOscStart = OscillatorNode.prototype.start;
  const origCreateOsc = BaseAudioContext.prototype.createOscillator;
  const origDecode = BaseAudioContext.prototype.decodeAudioData;
  const origFetch = window.fetch.bind(window);
  const origPlay = HTMLMediaElement.prototype.play;

  // ---- the student's context -------------------------------------------------------
  let sctx = null, dest = null, voiceGain = null, noiseGain = null, echoDelay = null, echoGain = null;
  let cur = null;            // voice source playing
  let noiseSrc = null;
  const bufCache = new Map();

  function ensure() {
    if (sctx) return sctx;
    sctx = new AC({ latencyHint: 'interactive' });
    dest = sctx.createMediaStreamDestination();
    dest.channelCount = 1;
    const mixer = sctx.createGain();
    origConnect.call(mixer, dest);
    // keep the graph pulled even if MediaStream consumers stall
    const sink = sctx.createGain(); sink.gain.value = 0;
    origConnect.call(mixer, sink); origConnect.call(sink, sctx.destination);
    voiceGain = sctx.createGain(); origConnect.call(voiceGain, mixer);
    noiseGain = sctx.createGain(); noiseGain.gain.value = 0; origConnect.call(noiseGain, mixer);
    echoDelay = sctx.createDelay(1.0); echoDelay.delayTime.value = 0.05;
    echoGain = sctx.createGain(); echoGain.gain.value = 0;
    origConnect.call(echoDelay, echoGain); origConnect.call(echoGain, mixer);
    rec('student_ctx', { rate: sctx.sampleRate, state: sctx.state });
    return sctx;
  }

  async function resume() {
    ensure();
    if (sctx.state !== 'running') { try { await sctx.resume(); } catch (e) { rec('student_ctx_error', { msg: String(e) }); } }
    return sctx.state;
  }

  async function load(url) {
    ensure();
    if (!bufCache.has(url)) {
      bufCache.set(url, origFetch(url).then((r) => {
        if (!r.ok) throw new Error('clip ' + url + ' HTTP ' + r.status);
        return r.arrayBuffer();
      }).then((ab) => origDecode.call(sctx, ab)));
    }
    return bufCache.get(url);
  }

  const dbToGain = (db) => Math.pow(10, db / 20);

  // ---- getUserMedia: the student's stream ----------------------------------------
  const md = navigator.mediaDevices;
  if (md) {
    const fakeGUM = async (constraints) => {
      rec('gum', { constraints: JSON.stringify(constraints || {}) });
      if (constraints && constraints.video) throw new DOMException('No camera in the test room', 'NotFoundError');
      await resume();
      const track = dest.stream.getAudioTracks()[0].clone();
      return new MediaStream([track]);
    };
    try { Object.defineProperty(md, 'getUserMedia', { value: fakeGUM, configurable: true, writable: true }); } catch (e) { md.getUserMedia = fakeGUM; }
    const origEnum = md.enumerateDevices ? md.enumerateDevices.bind(md) : null;
    md.enumerateDevices = async () => {
      const real = origEnum ? await origEnum().catch(() => []) : [];
      return [{ deviceId: 'virtual-student', groupId: 'e2e', kind: 'audioinput', label: 'Virtual student (e2e harness)', toJSON() { return this; } }, ...real.filter((d) => d.kind !== 'audioinput')];
    };
  }

  // ---- tap of the app's output (echo + timing) -----------------------------------
  const taps = new WeakMap();   // app context -> MediaStreamAudioDestinationNode
  const appCtxs = new Set();    // the app's own contexts (killAppAudio)
  function tapFor(ctx) {
    let t = taps.get(ctx);
    if (t) return t;
    appCtxs.add(ctx);
    t = ctx.createMediaStreamDestination();
    taps.set(ctx, t);
    try {
      ensure();
      const src = sctx.createMediaStreamSource(t.stream);
      origConnect.call(src, echoDelay);
      rec('echo_tap', { rate: ctx.sampleRate });
    } catch (e) { rec('echo_tap_error', { msg: String(e) }); }
    return t;
  }
  AudioNode.prototype.connect = function (target, ...rest) {
    const r = origConnect.call(this, target, ...rest);
    try {
      if (sctx !== this.context && target instanceof AudioDestinationNode) origConnect.call(this, tapFor(this.context));
    } catch (e) { /* never break the app */ }
    return r;
  };

  // TTS text by response size (set synchronously from content-length, before the app decodes)
  const ttsByLen = new Map();
  const bufText = new WeakMap();
  BaseAudioContext.prototype.decodeAudioData = function (ab, ...rest) {
    const text = this !== sctx && ab ? ttsByLen.get(ab.byteLength) : undefined;
    const p = origDecode.call(this, ab, ...rest);
    if (text !== undefined && p && p.then) p.then((b) => { try { bufText.set(b, text); } catch (e) { /* */ } }, () => {});
    return p;
  };
  let playSeq = 0;
  AudioBufferSourceNode.prototype.start = function (...a) {
    if (this.context !== sctx) {
      const id = ++playSeq;
      const b = this.buffer;
      rec('app_play', { id, dur: b ? Math.round(b.duration * 1000) : null, text: b ? (bufText.get(b) ?? null) : null });
      this.addEventListener('ended', () => rec('app_play_end', { id }));
    }
    return origBufStart.apply(this, a);
  };
  BaseAudioContext.prototype.createOscillator = function () {
    const o = origCreateOsc.call(this);
    if (this !== sctx) {
      const fp = o.frequency;
      const sv = fp.setValueAtTime.bind(fp);
      fp.setValueAtTime = (v, t) => { if (o.__f0 == null) o.__f0 = v; return sv(v, t); };
    }
    return o;
  };
  // Earcons by their first frequency (web/audio.js BEEPS). The key-mode "sent" chime is 880 Hz then
  // 1320 Hz (both oscillators start in one go), so an 880 followed by a 1320 is relabelled 'sent';
  // the rising tone while Space is held starts at 300 Hz ('hold').
  const BEEP_KIND = { 600: 'listen', 880: 'saved', 220: 'error', 1000: 'tick', 300: 'hold', 1320: 'sent2' };
  OscillatorNode.prototype.start = function (...a) {
    if (this.context !== sctx && !this.__rec) {
      this.__rec = true;
      const f0 = this.__f0 ?? this.frequency.value;
      const kind = BEEP_KIND[Math.round(f0)] || 'tone_' + Math.round(f0);
      const last = events.length ? events[events.length - 1] : null;
      const recent = last && last.type === 'app_beep' && Date.now() - last.t < 50;
      if (kind === 'sent2') {
        if (recent && last.kind === 'saved') last.kind = 'sent';
        else rec('app_beep', { kind: 'tone_1320' });
      } else if (!(kind === 'error' && recent && last.kind === 'error')) rec('app_beep', { kind });   // the error earcon is two oscillators; log the pair once
    }
    return origOscStart.apply(this, a);
  };

  // ---- network ------------------------------------------------------------------
  window.fetch = async function (input, init) {
    const url = typeof input === 'string' ? input : (input && input.url) || String(input);
    const t0 = Date.now();
    let ttsText = null;
    if (url.includes('/api/tts') && init && typeof init.body === 'string') {
      try { ttsText = JSON.parse(init.body).text; } catch (e) { /* */ }
    }
    const sttMode = url.includes('/api/stt') ? ((/[?&]mode=([a-z]+)/.exec(url) || [])[1] || null) : null;
    if (sttMode) rec('stt_req', { url, mode: sttMode, bytes: init && init.body && (init.body.size ?? init.body.byteLength) });
    let res;
    try { res = await origFetch(input, init); } catch (e) { rec('fetch_error', { url, msg: String(e) }); throw e; }
    try {
      if (url.includes('/api/tts')) {
        const len = Number(res.headers.get('content-length'));
        if (res.ok && len) ttsByLen.set(len, ttsText);
        rec('tts_fetch', { status: res.status, text: ttsText, ms: Date.now() - t0, bytes: len || null, engine: res.headers.get('x-tts-engine') });
      } else if (url.includes('/api/stt')) {
        res.clone().json().then((j) => rec('stt_resp', { status: res.status, mode: sttMode, req_t: t0, text: j.text ?? null, dropped: j.dropped ?? null, drop_reason: j.drop_reason ?? j.error ?? null, ms: j.ms ?? null, rt: Date.now() - t0, level_db: j.level_db ?? null }))
          .catch(() => rec('stt_resp', { status: res.status, mode: sttMode, req_t: t0 }));
      } else if (res.status >= 400) {
        rec('http_error', { url, status: res.status });
      }
    } catch (e) { /* never break the app */ }
    return res;
  };

  // ---- <audio> playback (answer sheet click-to-hear) --------------------------------
  HTMLMediaElement.prototype.play = function (...a) {
    const el = this;
    // the app labels a recording it plays from memory (blob: URL, fetched with the exam key) with
    // its real address in data-src (2 Dec): that is the clip it is
    const name = () => (el.dataset && el.dataset.src) || el.currentSrc || el.src;
    const src = name();
    rec('media_play', { src });
    el.addEventListener('playing', () => rec('media_playing', { src: name(), dur: el.duration }), { once: true });
    el.addEventListener('ended', () => rec('media_ended', { src: name() }), { once: true });
    el.addEventListener('error', () => rec('media_error', { src: name(), code: el.error && el.error.code }), { once: true });
    return origPlay.apply(this, a);
  };

  // ---- the harness API -----------------------------------------------------------
  window.__student = {
    events,
    resume,
    // The laptop's audio device dies under the app (driver step audio_fault; 5 Dec e2e: Chrome's
    // "AudioContext encountered an error from the audio device", no sound after it). The app's
    // own contexts stop ('suspend': no more frames), also fire Chrome's 'error' event ('error'),
    // or close ('close'). The student's context (her mouth) goes on.
    killAppAudio: (how = 'suspend') => {
      // Only the contexts alive now: the app may rebuild during this (the error event is
      // synchronous here), and its new context must live, as after a real device glitch.
      const dying = [...appCtxs].filter((c) => c !== sctx && c.state !== 'closed');
      for (const c of dying) {
        if (how === 'close') c.close().catch(() => {});
        else c.suspend().catch(() => {});
      }
      if (how === 'error') dying.forEach((c) => c.dispatchEvent(new Event('error')));
      const n = dying.length;
      rec('audio_fault', { how, n });
      return n;
    },
    preload: async (urls) => { await Promise.all(urls.map(load)); return urls.length; },
    // Speak one clip; resolves at its real end with page-clock times.
    play: async (url, opts = {}) => {
      await resume();
      const buf = await load(url);
      if (cur) { try { cur.stop(); } catch (e) { /* */ } cur = null; }
      voiceGain.gain.value = dbToGain(opts.gainDb || 0);
      const src = sctx.createBufferSource();
      src.buffer = buf;
      origConnect.call(src, voiceGain);
      return new Promise((resolve) => {
        const start = Date.now();
        rec('student_say_start', { url, dur: Math.round(buf.duration * 1000) });
        let done = false;
        const fin = (why) => {
          if (done) return; done = true; cur = null;
          const end = Date.now();
          rec('student_say_end', { url, why });
          resolve({ start, end, dur: Math.round(buf.duration * 1000), why });
        };
        src.onended = () => fin('ended');
        setTimeout(() => fin('timeout'), buf.duration * 1000 + 3000);
        cur = src;
        origBufStart.call(src);
      });
    },
    silence: () => { if (cur) { try { cur.stop(); } catch (e) { /* */ } cur = null; } },
    // Loop a noise bed under the voice; gainDb = -SNR (beds and voice share one RMS level).
    noise: async (url, gainDb) => {
      await resume();
      if (noiseSrc) { try { noiseSrc.stop(); } catch (e) { /* */ } noiseSrc = null; }
      if (!url) { noiseGain.gain.value = 0; rec('noise', { url: null }); return; }
      const buf = await load(url);
      const s = sctx.createBufferSource();
      s.buffer = buf; s.loop = true;
      origConnect.call(s, noiseGain);
      noiseGain.gain.value = dbToGain(gainDb);
      origBufStart.call(s, 0, Math.random() * buf.duration);
      noiseSrc = s;
      rec('noise', { url, gainDb });
    },
    echo: (gainDb, delayMs) => {
      ensure();
      echoGain.gain.value = gainDb == null ? 0 : dbToGain(gainDb);
      if (delayMs != null) echoDelay.delayTime.value = delayMs / 1000;
      rec('echo', { gainDb, delayMs });
    },
    ctxState: () => (sctx ? sctx.state : 'none'),
    // One poll: the app's debug snapshot (read only), the mic flag from the debug panel,
    // plus every app log entry and harness event since the given indexes.
    snap: (logFrom, evFrom) => {
      const d = window.kalamDebug;
      const out = { t: Date.now(), events: events.slice(evFrom || 0), evLen: events.length };
      if (!d || typeof d.state !== 'function') { out.ready = false; return out; }
      let s;
      try { s = d.state(); } catch (e) { out.ready = false; out.err = String(e); return out; }
      const dbg = document.getElementById('debug');
      const m = /mic=(true|false)/.exec(dbg ? dbg.textContent : '');
      const core = s.core || {};
      Object.assign(out, {
        ready: true, screen: s.screen, state: s.state, shown: s.shown, q: s.q, total: s.total,
        pending: s.pending ? { text: s.pending.text, math: s.pending.math ?? null, practice: !!s.pending.practice, tries: s.pending.tries, clipId: s.pending.clipId ?? null, unsure: s.pending.unsure || [] } : null,
        action: core.action ? { kind: core.action.kind, tries: core.action.tries, cmd: core.action.cmd?.cmd ?? null, arg: core.action.cmd?.arg ?? null } : null,
        practice: core.practice ? { step: core.practice.step, done: !!core.practice.done } : null,
        lines: (s.lines || []).map((l) => ({ id: l.id, q: l.q, text: l.text, unsure: l.unsure || [], clip_id: l.clip_id, reply_clip_id: l.reply_clip_id, all_unsure: !!l.all_unsure, t: l.t, via: l.via || null })),
        heard: s.heard, saying: s.saying, listening: s.listening, speaking: s.speaking, transcribing: s.transcribing,
        calibrating: s.calibrating, finished: s.finished, queue: s.queue, sessionId: s.sessionId, local: s.local,
        remainingMs: s.remainingMs, timerStarted: s.timerStarted, logLen: (s.log || []).length,
        log: (s.log || []).slice(logFrom || 0), mic: m ? m[1] === 'true' : null,
        lang: core.lang || null,
        // one-key turns (docs/ONE_KEY_SPEC.md), read only
        turnMode: s.turnMode ?? core.turnMode ?? null, holdMs: core.holdMs ?? null,
        turn: s.turn ? { paused: !!s.turn.paused, sending: !!s.turn.sending, reminded: !!s.turn.reminded, pauses: s.turn.pauses ?? 0, via: s.turn.via ?? null } : null,
        audioTurn: s.audioTurn || null, pressing: !!s.pressing, checking: s.checking ?? 0, paused: !!s.paused,
        timerRunning: !!(core.timer && core.timer.running), pendingWarning: core.pendingWarning ?? null,
      });
      return out;
    },
  };
})();
