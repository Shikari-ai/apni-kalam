"""Offline speech-to-text with faster-whisper (CPU, int8). No internet, no LLM.

The model loads in a background thread at startup, so /api/health answers at once.
transcribe() returns the words exactly as Whisper heard them: nothing is corrected,
reordered or added. A clip is only *dropped* (text "") when it looks like silence
or a known Whisper hallucination, and the reason is returned so the web can audit it.

Drop filters, in order (drop_reason):
  too_quiet          loudest 5% of 20 ms frames below STT_MIN_DBFS (default -50 dBFS)
  no_speech          VAD found no speech, or every segment has
                     no_speech_prob > 0.6 with avg_logprob < -1.0 (Whisper's own rule)
  compression_ratio  a segment repeats itself (zlib ratio > 2.4, script-fair, see below)
  hallucination      the whole text is a known silence phrase ("Thank you.", "धन्यवाद", "ॐ"...)
                     or a run of one repeated character / word
  prompt_echo, echo  the text is just the prompt, or the app's own last line, read back

Before those filters two cutters remove INVENTED words only (never hers), and say so:
  hallucination_removed  newsreader lines the Hindi specialist makes up in silence (strip_bulletin)
  late_words_removed     words that start more than 0.5 s after her voice stopped, or 3+ words crammed
                         in after it at under 80 ms a word (drop_late_words)
"""
from __future__ import annotations

import io
import logging
import os
import shutil
import re
import threading
import time
import unicodedata
import wave
import zlib
from pathlib import Path

import numpy as np

log = logging.getLogger("kalam.asr")

SAMPLE_RATE = 16000
MODES = ("answer", "reply", "command")
LANGS = ("hi", "en")
BEAM = {"answer": 5, "reply": 1, "command": 1}   # short replies want speed; answers want accuracy

MIN_DBFS = float(os.environ.get("STT_MIN_DBFS", "-50"))
NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0
MAX_COMPRESSION = 2.4
MAX_PROMPT_CHARS = 400
MIN_CR_CHARS = 30          # compression-ratio loop check only for segments longer than this
ALT_MAX_SECONDS = 4.0      # answers this short also get a command-vocabulary pass (alt_text)

# Vocabulary prompts for the two small-vocabulary modes (used when the caller sends none).
VOCAB_PROMPT = {
    "reply": {
        "hi": "सही है। गलत है। हाँ, सही है। नहीं, गलत।",
        "en": "Yes, correct. No, wrong. Sahi hai. Galat.",
    },
    "command": {
        "hi": ("कलम, अगला सवाल। कलम, पिछला सवाल। कलम, सवाल दोबारा। कलम, पढ़ के सुनाओ। "
               "कलम, लास्ट लाइन हटाओ। कलम, कितना टाइम बचा। कलम, मदद। कलम, एग्ज़ाम ख़त्म। "
               "कलम, रुको। कलम, सुनो। कलम, लिखो। सही है। गलत।"),
        "en": ("Kalam, next question. Kalam, previous question. Kalam, read it back. "
               "Kalam, delete last line. Kalam, how much time is left. Kalam, help. "
               "Kalam, finish the exam. Kalam, ruko. Kalam, suno. Kalam, likho."),
    },
}


class BadAudio(ValueError):
    pass


# ---- model loading (background) ----------------------------------------------

class _State:
    model = None                   # the fast ear: replies, commands, the command double-check
    name = os.environ.get("ASR_MODEL", "small")
    source: str | None = None      # resolved path, or the name faster-whisper downloads
    answer_model = None            # the accurate ear for her answers (falls back to `model`)
    answer_name: str | None = None
    answer_error: str | None = None
    answer_device = "cpu"
    hindi_model = None             # Hindi specialist for Hindi/Hinglish answers (GPU only by default)
    hindi_name: str | None = None
    hindi_error: str | None = None
    device = "cpu"                 # where the models actually run: "cuda" or "cpu"
    loading = False
    error: str | None = None


_state = _State()
_load_lock = threading.Lock()
_run_lock = threading.Lock()       # one transcription at a time: the CPU is the bottleneck


def models_dir() -> Path:
    return Path(os.environ.get("MODELS_DIR", "/models"))


def resolve_model(name: str, root: Path | None = None) -> str:
    """A path to a local CTranslate2 model if we have one, else the name to download."""
    root = root or models_dir()
    for cand in (Path(name), root / name, root / f"faster-whisper-{name}"):
        if (cand / "model.bin").is_file():
            return str(cand)
    return name


def default_threads() -> int:
    """CPU threads: ASR_THREADS if set, else most of the machine (Whisper's encoder scales well)."""
    v = os.environ.get("ASR_THREADS", "").strip()
    if v.isdigit() and int(v) > 0:
        return int(v)
    return max(2, min(12, (os.cpu_count() or 4) - 2))


def cuda_available() -> bool:
    try:
        import ctranslate2
        return ctranslate2.get_cuda_device_count() > 0
    except Exception:
        return False


def open_model(source: str):
    """GPU first, CPU fallback. ASR_DEVICE = auto (default) | cuda | cpu.

    On a machine without an NVIDIA GPU (or without the CUDA libraries) this quietly uses
    the CPU, so `docker compose up` works everywhere; docker-compose.gpu.yml adds the GPU.
    """
    from faster_whisper import WhisperModel   # slow import, so done here
    want = os.environ.get("ASR_DEVICE", "auto").strip().lower()
    if want in ("auto", "cuda", "gpu") and cuda_available():
        try:
            m = WhisperModel(source, device="cuda", compute_type="int8_float16")
            warm(m)                              # a broken CUDA setup fails here, not mid-exam
            return m, "cuda"
        except Exception as exc:
            log.warning("GPU load failed for %s (%s); using the CPU", source, exc)
    m = WhisperModel(source, device="cpu", compute_type="int8", cpu_threads=default_threads())
    warm(m)
    return m, "cpu"


def warm(model) -> None:
    """The first decode is slow; pay it before saying "ready"."""
    segs, _ = model.transcribe(np.zeros(SAMPLE_RATE, np.float32), language="en",
                               beam_size=1, vad_filter=False, temperature=0.0)
    list(segs)


def load() -> None:
    """Load the fast model, then the answer model (blocking). Safe to call more than once."""
    with _load_lock:
        if _state.model is not None:
            return
        _state.loading, _state.error = True, None
        try:
            _state.name = os.environ.get("ASR_MODEL", "small")
            _state.source = resolve_model(_state.name)
            t0 = time.perf_counter()
            _state.model, _state.device = open_model(_state.source)
            log.info("ASR ready: %s on %s in %.1fs", _state.source, _state.device, time.perf_counter() - t0)
        except Exception as exc:   # report it in /api/health instead of crashing the app
            _state.error = f"{type(exc).__name__}: {exc}"
            log.exception("ASR failed to load")
            _state.loading = False
            return
        # The app is usable now (answers use the fast model until the accurate one is in).
        _state.loading = False
        name = os.environ.get("ASR_ANSWER_MODEL", "turbo-int8").strip()
        if name and name.lower() not in ("none", "same", _state.name.lower()):
            try:
                source = resolve_model(name)
                if not Path(source).is_dir():
                    raise FileNotFoundError(f"answer model {name!r} not found in {models_dir()}")
                t1 = time.perf_counter()
                _state.answer_model, dev = open_model(source)
                _state.answer_name, _state.answer_device = name, dev
                log.info("Answer ASR ready: %s on %s in %.1fs", source, dev, time.perf_counter() - t1)
            except Exception as exc:
                _state.answer_error = f"{type(exc).__name__}: {exc}"
                log.warning("Answer model not loaded (%s); answers use %s", exc, _state.name)
        load_hindi()


def load_hindi() -> None:
    """The Hindi specialist (vasista22 Whisper large-v2, fine-tuned on ~2,400 h of Hindi).

    On our Hindi exam clips it made 3.8% word errors against turbo's 9.8%, but it writes
    English in Devanagari and drops English words, so it is used ONLY for Hindi papers.
    It is a large model: loaded on a GPU only (unless ASR_HINDI_ON_CPU=1); on a CPU-only
    machine Hindi answers use the answer model (turbo) instead.
    """
    name = os.environ.get("ASR_HINDI_MODEL", "hindi-large-v2-vasista22").strip()
    if not name or name.lower() == "none":
        return
    on_cpu_ok = os.environ.get("ASR_HINDI_ON_CPU", "").strip() == "1"
    if not (cuda_available() and os.environ.get("ASR_DEVICE", "auto").lower() in ("auto", "cuda", "gpu")) and not on_cpu_ok:
        _state.hindi_error = "skipped: no GPU (Hindi answers use the answer model)"
        log.info("Hindi model %s skipped: no GPU", name)
        return
    try:
        source = resolve_model(name)
        src = Path(source)
        if not src.is_dir():
            raise FileNotFoundError(f"Hindi model {name!r} not found in {models_dir()}")
        # The published conversion has no tokenizer.json; Whisper large-v2 uses the same
        # multilingual tokenizer (51865 tokens) as Whisper small, so reuse that one.
        if not (src / "tokenizer.json").is_file():
            small_tok = Path(resolve_model(_state.name)) / "tokenizer.json"
            if small_tok.is_file():
                shutil.copyfile(small_tok, src / "tokenizer.json")
        t0 = time.perf_counter()
        _state.hindi_model, dev = open_model(source)
        _state.hindi_name = name
        log.info("Hindi ASR ready: %s on %s in %.1fs", source, dev, time.perf_counter() - t0)
    except Exception as exc:
        _state.hindi_error = f"{type(exc).__name__}: {exc}"
        log.warning("Hindi model not loaded (%s); Hindi answers use the answer model", exc)


def start_loading() -> None:
    _state.loading = True     # set before the thread starts so health never says "idle"
    threading.Thread(target=load, name="asr-load", daemon=True).start()


def status() -> dict:
    return {"ready": _state.model is not None, "model": _state.name,
            "loading": _state.loading, "error": _state.error, "device": _state.device, "answer_device": _state.answer_device,
            "answer_model": _state.answer_name if _state.answer_model is not None else _state.name,
            "answer_error": _state.answer_error,
            "hindi_model": _state.hindi_name if _state.hindi_model is not None else None,
            "hindi_error": _state.hindi_error}


# ---- audio helpers ---------------------------------------------------------

def resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    """Linear-interpolation resample (fine for speech at these rates)."""
    if src == dst or len(x) == 0:
        return x
    n = int(round(len(x) * dst / src))
    return np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x).astype(np.float32)


def decode_wav(data: bytes) -> np.ndarray:
    """WAV bytes -> float32 mono at 16 kHz. PCM via the wave module, anything else via PyAV."""
    try:
        with wave.open(io.BytesIO(data)) as w:
            ch, width, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
            raw = w.readframes(w.getnframes())
        if width == 2:
            x = np.frombuffer(raw, "<i2").astype(np.float32) / 32768.0
        elif width == 1:
            x = (np.frombuffer(raw, np.uint8).astype(np.float32) - 128.0) / 128.0
        elif width == 4:
            x = np.frombuffer(raw, "<i4").astype(np.float32) / 2147483648.0
        else:
            raise BadAudio(f"unsupported sample width {width}")
        if ch > 1:
            x = x[: len(x) // ch * ch].reshape(-1, ch).mean(axis=1)
        return resample(x, rate, SAMPLE_RATE)
    except (wave.Error, EOFError):
        pass
    try:   # e.g. float WAV: let faster-whisper's decoder (PyAV) handle it
        from faster_whisper.audio import decode_audio
        return decode_audio(io.BytesIO(data), sampling_rate=SAMPLE_RATE)
    except Exception as exc:
        raise BadAudio(f"could not read audio: {exc}") from exc


def level_dbfs(x: np.ndarray, frame: int = 320) -> float:
    """Loudness of the loud part: 95th percentile of 20 ms frame RMS, in dBFS.

    A percentile, not the mean, so a short "haan" inside a mostly silent clip
    still counts as loud, while a single click does not.
    """
    if len(x) == 0:
        return -120.0
    n = max(1, len(x) // frame)
    frames = x[: n * frame].reshape(n, -1) if len(x) >= frame else x.reshape(1, -1)
    rms = np.sqrt(np.mean(frames.astype(np.float64) ** 2, axis=1))
    return float(20 * np.log10(np.percentile(rms, 95) + 1e-10))


VOICE_OVER_FLOOR_DB = 8.0   # a 20 ms frame is "her voice" when this much louder than the clip's noise floor
LATE_WORD_GRACE_S = 0.5     # timing guard: words starting later than voice end + this are invented


def frame_db(x: np.ndarray, frame: int = 320) -> np.ndarray:
    """Loudness of each whole 20 ms frame (320 samples at 16 kHz), in dBFS."""
    n = len(x) // frame
    rms = np.sqrt(np.mean(x[: n * frame].astype(np.float64).reshape(n, frame) ** 2, axis=1))
    return 20 * np.log10(rms + 1e-10)


def noise_floor_db(db: np.ndarray) -> float:
    """The clip's own noise floor: its quietest 10% of frames."""
    return float(np.percentile(db, 10))


def trim_silence(x: np.ndarray, frame: int = 320, pad_start: float = 0.45, pad_end: float = 0.4) -> np.ndarray:
    """Cut the quiet lead-in and tail of a clip (20 ms frames, relative to its own noise floor).

    An answer clip ends with the time she takes to hold Space; that empty tail is where
    fine-tuned Whisper models invent text. Only the edges are cut, never the middle.
    """
    n = len(x) // frame
    if n < 10:
        return x
    db = frame_db(x, frame)
    thr = max(noise_floor_db(db) + VOICE_OVER_FLOOR_DB, -55.0)
    loud = np.flatnonzero(db > thr)
    if len(loud) == 0:
        return x
    a = max(0, int(loud[0] * frame - pad_start * SAMPLE_RATE))
    b = min(len(x), int((loud[-1] + 1) * frame + pad_end * SAMPLE_RATE))
    return x[a:b]


def voice_end(x: np.ndarray, frame: int = 320) -> float | None:
    """When her voice stopped, in seconds from the start of `x`: the end of the last 20 ms
    frame louder than the clip's own noise floor + 8 dB (docs/ONE_KEY_V2.md, timing guard).

    None when the clip is too short to have a floor (under 10 frames) or nothing in it
    stands above the floor; the guard then does nothing.
    """
    if len(x) // frame < 10:
        return None
    db = frame_db(x, frame)
    loud = np.flatnonzero(db > noise_floor_db(db) + VOICE_OVER_FLOOR_DB)
    if len(loud) == 0:
        return None
    return float((loud[-1] + 1) * frame / SAMPLE_RATE)


def drop_late_words(segs: list[dict], speech: np.ndarray,
                    grace: float = LATE_WORD_GRACE_S) -> tuple[list[dict], list[str], float | None]:
    """Server timing guard: drop words that START after her voice stopped + `grace` seconds.

    Such words cannot be hers: there is no voice under them, so the model made them up to
    fill the silence after she finished. Word times are relative to `speech`, the very
    array the model heard, so the two clocks match. A word that starts before her voice
    stopped is never dropped, however unlikely it looks. A segment without word timings
    is kept as it is (nothing to judge it by); a partly late segment keeps its early
    words and its text is rebuilt from them; a wholly late one is removed. Then the second
    rule (_drop_squeezed_tail): 3+ trailing words that all start after her voice stopped,
    crammed into under 80 ms a word, are removed too.
    Returns (segments, removed texts, voice end in seconds or None).
    """
    end = voice_end(speech)
    if end is None:
        return segs, [], None
    limit = end + grace
    kept, removed = [], []
    for s in segs:
        words = s.get("words") or []
        late = [w for w in words if w["start"] > limit]
        if not late:
            kept.append(s)
            continue
        removed.append(" ".join(w["w"] for w in late))
        head = [w for w in words if w["start"] <= limit]
        if head:
            kept.append({**s, "words": head, "text": " ".join(w["w"] for w in head)})
    kept, squeezed = _drop_squeezed_tail(kept, end)
    if squeezed:
        removed.append(squeezed)
    return kept, removed, end


# Second rule of the timing guard. The Hindi model sometimes crams a whole invented sentence
# into the last instant of the clip, just after her voice stopped and inside the 0.5 s grace:
# "कलम एग्जाम खत्म | प्रधानमंत्री नरेन्द्र मोदी इस महीने की उनतीस तारीख को" had 9 words in
# 0.12 s (2.07-2.19 s, her voice stopped at 1.94 s; e2e run 2026-11-29). Nobody speaks 3+ words
# at 80 ms a word, and none of them starts while she is still speaking, so such a trailing run
# is not hers. Words that start before her voice stopped are never touched.
SQUEEZED_MIN_WORDS = 3
SQUEEZED_S_PER_WORD = 0.08


def _drop_squeezed_tail(segs: list[dict], end: float) -> tuple[list[dict], str | None]:
    """Remove the trailing run of words that all start at or after `end` (her voice end) when
    there are at least SQUEEZED_MIN_WORDS of them packed faster than SQUEEZED_S_PER_WORD each.
    Returns (segments, removed text or None); segments are rebuilt as drop_late_words does."""
    flat = [(i, w) for i, s in enumerate(segs) for w in (s.get("words") or [])]
    run = 0
    while run < len(flat) and flat[len(flat) - 1 - run][1]["start"] >= end:
        run += 1
    if run < SQUEEZED_MIN_WORDS:
        return segs, None
    tail = [w for _, w in flat[len(flat) - run:]]
    if (tail[-1]["end"] - tail[0]["start"]) / run >= SQUEEZED_S_PER_WORD:
        return segs, None
    first_seg = flat[len(flat) - run][0]
    cut = {id(w) for w in tail}
    out = []
    for i, s in enumerate(segs):
        words = s.get("words") or []
        if i < first_seg or not words:   # before the run, or no timings to judge by: kept as it is
            out.append(s)
            continue
        head = [w for w in words if id(w) not in cut]
        if len(head) == len(words):
            out.append(s)
        elif head:
            out.append({**s, "words": head, "text": " ".join(w["w"] for w in head)})
    return out, " ".join(w["w"] for w in tail)


# Phrases the Hindi specialist (trained partly on All India Radio news, Shrutilipi) invents
# in silence: "प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत है", "इसी के साथ ये
# समाचार बुलेटिन समाप्त हुआ, नमस्कार". A segment is dropped only when it carries these
# newsreader marks; a real answer about news would lack "बुलेटिन"/"आकाशवाणी" phrasing.
#   "प्रादेशिक समाचार आप आकाशवाणी रांची से सुन रहे हैं" is caught from its first word (second
# branch), not only from "आकाशवाणी", which left "प्रादेशिक समाचार आप" behind. (In the first
# branch "समाचारों?" makes only the anusvara optional, so it needs "समाचारो"/"समाचारों".)
_BULLETIN = re.compile(
    r"(?:(?:प्रादेशिक|मुख्य|ताज़ा|ताजा)\s+)?समाचारों?\s+(?:के\s+इस|का\s+यह|बुलेटिन|समाप्त|विस्तार)"
    r"|(?:(?:प्रादेशिक|मुख्य|ताज़ा|ताजा)\s+)?समाचार(?:ों)?\s+आप\s+आकाशवाणी"
    r"|(?:इसी\s+के\s+साथ\s+)?(?:ये|यह)\s+समाचार\s+(?:बुलेटिन\s+)?समाप्त"
    r"|बुलेटिन|आकाशवाणी|आपका\s+फिर\s+से\s+स्वागत")

# The closing line comes as "शून्य इसी के साथ ये समाचार बुलेटिन समाप्त हुआ, नमस्कार": a lone
# "शून्य" ("zero") opens it. Only a single शून्य DIRECTLY before a newsreader phrase is cut.
# Known trade-off: an answer that really ends in "शून्य" and is then followed by an
# invented bulletin loses that word; the two can't be told apart from the text alone.
_BULLETIN_LEAD = "शून्य"


def _is_bulletin_lead(word: dict) -> bool:
    return normalize(word["w"]) == _BULLETIN_LEAD


def strip_bulletin(segs: list[dict]) -> tuple[list[dict], list[str]]:
    """Remove newsreader hallucinations. From the first word of such a phrase to the end of
    its segment is invented (it fills the silence after she stops), so that part is cut;
    a segment that is only newsreader text is dropped. A lone "शून्य" right before the
    phrase (same segment, or the last word of the segment before) is cut with it.
    Returns (segments, removed texts)."""
    kept, removed = [], []
    for s in segs:
        words = s.get("words") or []
        joined = " ".join(w["w"] for w in words)
        m = _BULLETIN.search(joined) if words else _BULLETIN.search(s["text"])
        if not m:
            kept.append(s)
            continue
        if not words:                      # no word timings: drop the whole segment
            removed.append(s["text"].strip())
            continue
        # word index containing the match start (character offsets of the joined words)
        pos, cut = 0, len(words)
        for i, w in enumerate(words):
            if pos + len(w["w"]) > m.start():
                cut = i
                break
            pos += len(w["w"]) + 1
        if cut > 0 and _is_bulletin_lead(words[cut - 1]):
            cut -= 1                       # "... हैं शून्य इसी के साथ ..." -> "... हैं"
        lead = None
        if cut == 0 and kept and kept[-1].get("words") and _is_bulletin_lead(kept[-1]["words"][-1]):
            # the phrase opens this segment and the segment before ends in the lone शून्य
            prev = kept.pop()
            lead = prev["words"][-1]["w"]
            if len(prev["words"]) > 1:
                head = prev["words"][:-1]
                kept.append({**prev, "words": head, "text": " ".join(w["w"] for w in head)})
        removed.append(" ".join(([lead] if lead else []) + [w["w"] for w in words[cut:]]))
        if cut > 0:
            head = words[:cut]
            kept.append({**s, "words": head, "text": " ".join(w["w"] for w in head)})
    return kept, removed


# ---- text checks (pure functions, unit tested) ---------------------------------

def fair_compression_ratio(text: str) -> float:
    """zlib ratio like Whisper's, but with each Devanagari letter counted as one byte.

    UTF-8 spends 3 bytes per Devanagari letter with a shared lead byte, which makes
    ordinary Hindi look repetitive (a 230-letter Hindi answer scores about 2.35 on
    Whisper's measure). Mapping the block to single bytes gives Hindi and English
    the same scale: normal speech about 1.0-1.4, repetition loops 3 and up.
    """
    if not text:
        return 0.0
    b = bytes((ord(c) - 0x0900 + 0x80) if 0x0900 <= ord(c) <= 0x097F
              else (ord(c) if ord(c) < 128 else 0x7F) for c in text)
    return len(b) / len(zlib.compress(b))


def normalize(text: str) -> str:
    """Lower-case, punctuation and symbols to spaces, spaces collapsed. For matching only."""
    text = unicodedata.normalize("NFC", text).lower()
    text = "".join(" " if unicodedata.category(c)[0] in "PSZ" else c for c in text)
    return " ".join(text.split())


# What Whisper says when it hears silence or noise (from YouTube-subtitle training
# data). Matched against the WHOLE normalized text only, so a real answer that
# merely contains "thank you" is never dropped.
_SILENCE_PHRASES = [
    # English
    "thank you", "thank you very much", "thank you so much", "thanks", "thank you bye",
    "thanks for watching", "thank you for watching", "thank you for watching this video",
    "thank you so much for watching", "thanks for listening", "thank you for listening",
    "please subscribe", "please like and subscribe", "like and subscribe",
    "subscribe to my channel", "please subscribe to my channel", "subscribe",
    "see you next time", "see you in the next video", "see you", "bye", "bye bye", "goodbye",
    "you", "so", "uh", "um", "hmm", "hm", "mm", "mmm", "mhm", "ah", "oh",
    "music", "applause", "laughter", "silence", "blank audio", "no speech", "inaudible",
    # Hindi
    "धन्यवाद", "बहुत धन्यवाद", "बहुत बहुत धन्यवाद", "आपका धन्यवाद", "आपका बहुत बहुत धन्यवाद",
    "शुक्रिया", "बहुत शुक्रिया", "बहुत बहुत शुक्रिया", "आपका बहुत शुक्रिया",
    "देखने के लिए धन्यवाद", "वीडियो देखने के लिए धन्यवाद", "सुनने के लिए धन्यवाद",
    "सब्सक्राइब करें", "चैनल को सब्सक्राइब करें", "हमारे चैनल को सब्सक्राइब करें",
    "कृपया सब्सक्राइब करें", "लाइक और सब्सक्राइब करें", "लाइक करें और सब्सक्राइब करें",
    "ॐ", "हम्म", "हम्", "उम्म", "अं", "संगीत", "उपशीर्षक",
]
SILENCE_PHRASES = {normalize(p) for p in _SILENCE_PHRASES}
# Credits lines Whisper invents: never an exam answer, so a prefix is enough.
_CREDIT_PREFIXES = ("subtitles by", "subtitled by", "captions by", "transcribed by",
                    "transcription by", "उपशीर्षक", "सबटाइटल")


def is_hallucination(text: str) -> bool:
    norm = normalize(text)
    if not norm:
        return True                           # only punctuation or symbols ("...", "♪")
    if norm in SILENCE_PHRASES or "amara org" in norm or norm.startswith(_CREDIT_PREFIXES):
        return True
    # Digits are left out: "111" or "1000000" can be a real answer.
    letters = "".join(c for c in norm if not c.isspace() and not c.isdigit())
    if len(letters) >= 3 and len(set(letters)) == 1:
        return True                           # "ॐॐॐ", "aaaa"
    if re.search(r"(.)\1{5,}", letters):
        return True                           # one letter six or more times in a row
    tokens = norm.split()
    if len(tokens) >= 4 and len(set(tokens)) == 1:
        return True                           # "बहुत बहुत बहुत बहुत"
    return False


def is_echo(text: str, source: str | None) -> bool:
    """True when the whole transcript (4+ words) is a piece of `source`.

    Used for the prompt and for the app's own last spoken line. Short texts never
    match, so a real "सही है" after the app asked "... सही है?" is kept.
    """
    if not source:
        return False
    t = normalize(text)
    return len(t.split()) >= 4 and t in normalize(source)


def judge(segments: list[dict], prompt: str | None = None, echo: str | None = None):
    """Decide what to keep. Returns (kept_segments, drop_reason or None).

    segments: [{text, no_speech_prob, avg_logprob, ...}] straight from Whisper.
    Silent segments are removed the way Whisper itself removes them; anything
    else either keeps every word as heard or drops the whole utterance.
    """
    kept = [s for s in segments
            if not (s["no_speech_prob"] > NO_SPEECH_PROB and s["avg_logprob"] < LOW_LOGPROB)]
    text = " ".join(s["text"].strip() for s in kept).strip()
    if not kept or not text:
        return [], "no_speech"
    # A repeating loop needs some length to show; short phrases ("कलम, एग्ज़ाम ख़त्म")
    # compress oddly and were wrongly dropped, so only judge segments of real length.
    if any(len(s["text"].strip()) > MIN_CR_CHARS and fair_compression_ratio(s["text"].strip()) > MAX_COMPRESSION
           for s in kept):
        return [], "compression_ratio"
    if is_hallucination(text):
        return [], "hallucination"
    if is_echo(text, prompt):
        return [], "prompt_echo"
    if is_echo(text, echo):
        return [], "echo"
    return kept, None


# ---- transcription ---------------------------------------------------------

def transcribe(data: bytes, lang: str = "hi", mode: str = "answer",
               prompt: str | None = None, echo: str | None = None) -> dict:
    """WAV bytes -> the /api/stt response (see docs/CONTRACT.md)."""
    t0 = time.perf_counter()
    if lang not in LANGS:
        raise ValueError(f"lang must be one of {LANGS}")
    if mode not in MODES:
        raise ValueError(f"mode must be one of {MODES}")
    model = _state.model
    if model is None:
        raise RuntimeError("asr_loading")

    audio = decode_wav(data)
    level = level_dbfs(audio)
    out = {"text": "", "words": [], "lang": lang, "duration": round(len(audio) / SAMPLE_RATE, 2),
           "ms": 0, "dropped": False, "drop_reason": None, "no_speech_prob": 0.0,
           "avg_logprob": 0.0, "level_db": round(level, 1), "compression_ratio": 0.0,
           "late_words_removed": []}          # filled by the timing guard (drop_late_words)

    def done(**kw):
        out.update(kw)
        out["ms"] = int((time.perf_counter() - t0) * 1000)
        return out

    if len(audio) < SAMPLE_RATE // 10 or level < MIN_DBFS:
        return done(dropped=True, drop_reason="too_quiet")

    prompt = (prompt or "").strip()[:MAX_PROMPT_CHARS] or None
    # Replies and commands come from a tiny vocabulary: telling Whisper which words to
    # expect fixes most mishearings ("कोलम लेक्स्ट सबाल" -> "कलम, नेक्स्ट सवाल"). This
    # vocabulary prompt is ours, so it must not count as "she only repeated the prompt".
    vocab = VOCAB_PROMPT.get(mode, {}).get(lang) if prompt is None else None

    # Cut the quiet lead-in/tail first: empty audio is where Whisper invents words.
    speech = trim_silence(audio)

    def run(initial_prompt, beam, m=None):
        extra = {}
        if (m or model) is _state.hindi_model:
            # skip long silent stretches when the decoder starts inventing (needs word timestamps)
            extra["hallucination_silence_threshold"] = 1.0
        segments, _info = (m or model).transcribe(
            speech,
            **extra,
            language=lang,                     # forced: never auto-detect mid-exam
            task="transcribe",
            beam_size=beam,
            best_of=1,
            temperature=0.0,                   # deterministic; a loop is dropped, not resampled
            vad_filter=True,
            word_timestamps=True,
            condition_on_previous_text=False,
            initial_prompt=initial_prompt,
            no_speech_threshold=None,          # we apply Whisper's silence rule ourselves (judge)
        )
        return [{
            "text": s.text, "no_speech_prob": float(s.no_speech_prob),
            "avg_logprob": float(s.avg_logprob), "n_tokens": len(s.tokens),
            "words": [{"w": w.word.strip(), "p": round(float(w.probability), 3),
                       "start": round(float(w.start), 2), "end": round(float(w.end), 2)}
                      for w in (s.words or []) if w.word.strip()],
        } for s in segments]

    alt_text = None
    # Her answers go to the accurate model when it is loaded. On a GPU that model is also the
    # fastest (fewer decoder layers), so it does everything there; on the CPU replies and
    # commands stay on the small model, which is a few seconds quicker.
    big = _state.answer_model
    on_gpu = big is not None and _state.answer_device == "cuda"
    main_model = big if (big is not None and (on_gpu or mode == "answer")) else model
    # Hindi/Hinglish answers: the Hindi specialist when it is loaded (English papers never).
    if mode == "answer" and lang == "hi" and _state.hindi_model is not None:
        main_model = _state.hindi_model
    # the command double-check is a short command-vocabulary pass: the quickest model does it
    model = big if on_gpu else model
    with _run_lock:
        segs = run(prompt or vocab, BEAM[mode], main_model)
        if main_model is _state.hindi_model and main_model is not None:
            segs, cut = strip_bulletin(segs)
            if cut:
                out["hallucination_removed"] = cut
                log.info("STT removed newsreader hallucination: %r", cut)
        # A short answer may really be a command ("Kalam, agla sawaal"). Listen to it a
        # second time with the command vocabulary; the client uses alt_text ONLY to spot
        # commands. Her answer words always come from the first pass, untouched.
        if mode == "answer" and out["duration"] <= ALT_MAX_SECONDS:
            alt = run(VOCAB_PROMPT["command"].get(lang), 1, model)
            alt_text = " ".join(s["text"].strip() for s in alt).strip() or None

    # Timing guard (any model, any mode): words that start well after her voice stopped
    # in the clip the model heard are invented. The newsreader cutter above stays as a
    # second layer; this one needs no phrase list.
    segs, late, v_end = drop_late_words(segs, speech)
    if late:
        out["late_words_removed"] = late
        log.info("STT removed late words (voice stopped at %.2f s of %.2f s): %r",
                 v_end, len(speech) / SAMPLE_RATE, late)

    nsp = max((s["no_speech_prob"] for s in segs), default=0.0)
    kept, reason = judge(segs, prompt=prompt, echo=echo)
    if alt_text:
        out["alt_text"] = alt_text
    scored = kept or segs
    n_tok = sum(max(1, s["n_tokens"]) for s in scored)
    avg_lp = sum(s["avg_logprob"] * max(1, s["n_tokens"]) for s in scored) / n_tok if scored else 0.0
    cr = max((fair_compression_ratio(s["text"].strip()) for s in scored), default=0.0)
    stats = {"no_speech_prob": round(nsp, 3), "avg_logprob": round(avg_lp, 3),
             "compression_ratio": round(cr, 2)}
    if reason:
        heard = " ".join(s["text"].strip() for s in segs).strip()
        log.info("STT dropped (%s): %r", reason, heard)
        return done(dropped=True, drop_reason=reason, **stats)
    return done(text=" ".join(s["text"].strip() for s in kept).strip(),
                words=[w for s in kept for w in s["words"]], **stats)
