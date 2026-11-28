# Apni Kalam: build contract (shared by every builder)

Apni Kalam ("my own pen") is an offline voice exam scribe for blind / low-vision students and students who cannot write.
The invigilator sets up and clicks Start once; after that the student does everything by voice with eyes closed.
It writes her EXACT words. No LLM, no autocorrect, nothing added. Product spec in detail: `C:\Users\super\wispr-hackathon\activity02-final.md`.
Merged build plan: `C:\Users\super\wispr-hackathon\round2-plan.md`. Hackathon rules: see the "Hard rules" below.

## Hard rules (Round 2, judges run this)
- `docker compose up` (no .env, no keys, no flags) must build and serve the app on port **8790**, showing the main (setup) screen even while models are still loading.
- Never require an API key. `.env.example` lists optional settings with defaults only.
- No paid APIs. Everything runs offline in the container (internet only needed at build time to fetch models).
- All code is ours, written now. Keep files readable, commented where non-obvious.

## Layout
```
docker-compose.yml   Dockerfile   requirements.txt   .env.example   README.md   BUILD_LOG.md
server/  main.py (FastAPI app, routes, static)   asr.py (faster-whisper)   tts.py (Piper + espeak-ng fallback)
         store.py (sessions, clips, hash-chained log)   fetch_models.py (build-time model download, never fails the build)
web/     index.html  style.css  app.js (DOM + wiring)  core.js (pure state machine)  lang.js (lines + parsers)
         audio.js (capture/VAD/echo gate/playback/beeps)  engines.js (STT/TTS engines incl. browser fallback)
         pcm-worklet.js (AudioWorklet)  papers/*.json  fonts/
tests/   core.test.mjs (node --test)   test_server.py (pytest)
eval/    score.py (later)
models/  (gitignored) local model cache copied in for fast dev builds
```

## Server API (FastAPI, port 8790, all JSON unless noted)
- `GET /` → `web/index.html`; static files under `/` from `web/` (e.g. `/app.js`, `/papers/science-hi.json`).
- `GET /api/health` → `{ "ok": true, "asr": {"ready": bool, "model": str, "loading": bool, "error": str|null}, "tts": {"ready": bool, "engine": "piper"|"espeak"|"none", "voices": {"hi": str|null, "en": str|null}}, "version": "0.1.0" }`. Must answer instantly even while models load (load in a background thread at startup).
- `POST /api/stt?lang=hi|en&mode=answer|reply|command&prompt=<optional text>` body = `audio/wav` (16 kHz mono PCM16, sent by the browser) →
  `{ "text": str, "words": [{"w": str, "p": float, "start": float, "end": float}], "lang": str, "duration": float, "ms": int, "dropped": bool, "drop_reason": str|null, "no_speech_prob": float, "avg_logprob": float }`.
  Rules: forced language; `vad_filter=True`; word timestamps + probabilities; mode `reply`/`command` → beam 1, mode `answer` → beam 5; drop (dropped=true, text="") when: audio RMS too low, no_speech_prob > 0.6 with low logprob, compression_ratio > 2.4, or text is a known Whisper silence hallucination (e.g. "Thank you.", "धन्यवाद", "Subtitles by", "ॐ", repeated chars). Never post-edit the words.
  503 `{ "error": "asr_loading" }` while the model loads.
- `POST /api/tts` body `{ "text": str, "lang": "hi"|"en"|"auto" }` → `audio/wav`. Split mixed text into runs: Devanagari runs → Hindi voice, Latin runs → English voice; concatenate into one WAV (same sample rate). Cache by sha1(text+lang) under /data/tts-cache. If Piper is missing use espeak-ng (`-v hi` / `-v en-us`). If neither, 503 `{ "error": "tts_unavailable" }` (browser then falls back to speechSynthesis).
- `POST /api/sessions` body `{ "student": str, "paper_id": str, "minutes": int, "extra": int, "lang": "hi"|"en" }` → `{ "id": str }`.
- `POST /api/sessions/{id}/clips?kind=answer|reply|command|practice` body `audio/wav` → `{ "clip_id": str, "sha256": str }` (stored at `/data/sessions/{id}/clips/{clip_id}.wav`).
- `POST /api/sessions/{id}/events` body `{ "type": str, "data": object }` → `{ "seq": int, "hash": str }`. Appends to `/data/sessions/{id}/log.jsonl` as `{seq, ts, type, data, prev, hash}` with `hash = sha256(prev + canonical_json(seq, ts, type, data))`. Event types used by the web: `started, question, heard, line_saved, line_rejected, line_deleted, command, warning, paused, resumed, finished` (data free-form; `line_saved` data = `{q, text, words, unsure:[idx], clip_id, reply_clip_id, t}` where t = seconds since exam start).
- `GET /api/sessions/{id}` → `{ session, lines: [...line_saved minus deleted, per question], log: [...], head_hash, clips: {clip_id: sha256} }`.
- `GET /api/sessions/{id}/clips/{clip_id}` → `audio/wav`.
- `GET /api/papers` → list of `{id, title, lang, questions: [str]}` read from `web/papers/*.json`.

## Web (plain ES modules, no build step, no framework, no CDN)
- `core.js` exports `createMachine(config)` returning `{ state, step(event) -> effects[] }`. PURE: no DOM, no audio, no fetch, no timers. Time comes in events.
  States: `SETUP, CALIBRATING, PRACTICE, SPEAKING, LISTENING, CONFIRMING, CONFIRM_ACTION, FINISHED`.
  Events in: `{type:'start'}`, `{type:'calibrated'}`, `{type:'tts_done'}`, `{type:'utterance', text, words, unsure, clipId}` (already transcribed; text may be ""), `{type:'silence', ms}`, `{type:'tick', now}` (ms epoch).
  Effects out: `{type:'say', key, vars?}` (key into lang.js lines) | `{type:'say_text', text}` | `{type:'listen', mode:'answer'|'reply'}` | `{type:'beep', kind:'listen'|'saved'|'error'|'tick'}` | `{type:'log', event, data}` | `{type:'render'}` | `{type:'finish'}`.
  Behaviour = the core flow in round2-plan.md section 1: practice round (timer stopped), question read, answer sentence → read back with "shayad" before unsure words → "sahi hai" saves / "galat" discards / unclear 8 s → re-ask, 3rd time give up the line / long speech while confirming → "Pehle batayein..." / 3rd galat in a row → offer to write it marked unsure. Commands (first word fuzzy "kalam") never written; hatao and khatam need confirmation. Warnings at 15/5/1 min left at next pause; at zero → finish. Timer counts minutes+extra from the end of practice.
- `lang.js` exports `LINES` (hi in Devanagari + en), `t(key, lang, vars)`, `parseReply(text) -> 'yes'|'no'|'unclear'|'long'` (≤3 words; reject words win; Devanagari + Latin), `parseCommand(text) -> {cmd, arg}|null` (first word within edit distance 1 of kalam/qalam/calm/column/कलम/क़लम), `markUnsure(text, words, threshold=0.6) -> {spoken, unsureIdx}`.
- `audio.js` exports `createAudio({onUtterance, onLevel})` with `calibrate(ms)`, `listen()`, `mute()` (echo gate), `playWav(arrayBuffer) -> Promise`, `beep(kind) -> Promise`, `encodeWav(float32, 16000)`. Capture: getUserMedia `{echoCancellation, noiseSuppression, autoGainControl: true}`, AudioWorklet → 16 kHz mono; energy VAD with calibrated floor (+10 dB to start), 300 ms pre-roll, end after 1500 ms below floor (configurable), max 30 s; mic ignored while playing + 300 ms after.
- `engines.js` exports `createSTT(mode)` / `createTTS()` choosing server engines when `/api/health` responds, else browser engines (Web Speech API hi-IN/en-IN, speechSynthesis) for the static live link (show a banner: "Online demo: audio goes to Google").
- `app.js` wires everything: setup screen (name, paper picker, minutes, extra, language, mic test with level meter, Start), exam screen (36 px yellow-on-black: state badge, timer, question n/total, pending line amber, saved lines with unsure words underlined), sheet screen (lines with [mm:ss], unsure underlined, click line → play her clip then her "sahi hai" clip, audit page, SHA-256 head hash, Print). Keyboard: Space = push-to-talk/interrupt, Esc = invigilator pause.
- Visible status pills on setup: "Offline ear: ready/loading", "Voice: Hindi ready/fallback", "Internet: not needed".
