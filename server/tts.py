"""Offline text-to-speech: Piper voices (Hindi + English), espeak-ng as the floor.

Mixed text is split into script runs: Devanagari -> Hindi voice, Latin -> English
voice ("Photosynthesis में पौधे" = one English run + one Hindi run). Digits, spaces
and punctuation stay with the run they follow. The runs are joined into ONE WAV
at one sample rate, so the browser plays a single clip and its echo gate knows
the exact end. Results are cached as WAV files, so a repeated prompt costs nothing.

Voices come from MODELS_DIR/piper/voices.json:
    {"hi": {"model": "hi_IN-....onnx", "config": "hi_IN-....onnx.json"}, "en": {...}}
(paths absolute, or relative to voices.json). A language with no Piper voice uses
espeak-ng (-v hi / -v en-us); with neither, speak() raises Unavailable (HTTP 503)
and the browser falls back to its own speechSynthesis.
"""
from __future__ import annotations

import hashlib
import io
import json
import logging
import os
import re
import shutil
import subprocess
import tempfile
import threading
import wave
from pathlib import Path

import numpy as np

log = logging.getLogger("kalam.tts")

ESPEAK_VOICE = {"hi": "hi", "en": "en-us"}
ESPEAK_WPM = 160          # a little slower than espeak's 175: clearer for an exam
GAP_S = 0.06              # pause inserted between script runs
PAD_S = 0.05              # silence kept at each end of the whole clip


class Unavailable(RuntimeError):
    pass


_voices: dict = {}                  # lang -> loaded PiperVoice
_voice_names: dict = {"hi": None, "en": None}
_espeak = shutil.which("espeak-ng") or shutil.which("espeak")
_loaded = threading.Event()
_loading = False
_synth_lock = threading.Lock()      # Piper's phonemizer (espeak) is not thread-safe


def models_dir() -> Path:
    return Path(os.environ.get("MODELS_DIR", "/models"))


def cache_dir() -> Path:
    data = os.environ.get("DATA_DIR") or str(Path(__file__).resolve().parent.parent / "data")
    return Path(data) / "tts-cache"


# ---- loading -----------------------------------------------------------------

def _find(path_str: str, base: Path) -> Path | None:
    """voices.json paths may be absolute (/models/piper/x.onnx) or relative to it."""
    p = Path(path_str)
    for cand in (p, base / p, base / p.name):
        if cand.is_file():
            return cand
    return None


def load() -> None:
    global _loading
    _loading = True
    try:
        spec_file = models_dir() / "piper" / "voices.json"
        if not spec_file.is_file():
            log.info("No Piper voices (%s missing); espeak-ng: %s", spec_file, _espeak or "missing")
            return
        try:
            from piper import PiperVoice
        except ImportError:
            log.warning("piper-tts is not installed; using espeak-ng: %s", _espeak or "missing")
            return
        spec = json.loads(spec_file.read_text("utf-8"))
        for lang in ("hi", "en"):
            entry = spec.get(lang) or {}
            model = _find(entry.get("model", ""), spec_file.parent) if entry.get("model") else None
            if model is None:
                continue
            config = _find(entry.get("config", ""), spec_file.parent) if entry.get("config") else None
            try:
                voice = PiperVoice.load(str(model), config_path=str(config) if config else None)
                _voices[lang] = voice
                _voice_names[lang] = model.stem       # e.g. "hi_IN-pratham-medium"
                log.info("Piper %s voice: %s", lang, model.name)
            except Exception:
                log.exception("Piper voice %s failed to load", model)
    except Exception:
        log.exception("TTS setup failed")
    finally:
        _loading = False
        _loaded.set()


def start_loading() -> None:
    global _loading
    _loading = True
    threading.Thread(target=load, name="tts-load", daemon=True).start()


def voice_label(lang: str) -> str | None:
    """What will speak this language: a Piper voice name, "espeak-ng:hi", or None."""
    if lang in _voices:
        return _voice_names[lang]
    return f"espeak-ng:{lang}" if _espeak else None


def status() -> dict:
    engine = "piper" if _voices else ("espeak" if _espeak else "none")
    return {"ready": engine != "none", "engine": engine, "loading": _loading,
            "voices": {"hi": voice_label("hi"), "en": voice_label("en")}}


# ---- splitting -----------------------------------------------------------------

DANDA = "।॥"          # Devanagari full stops: punctuation, not letters
SPLIT_VERSION = 2     # in the TTS cache key (speak): 2 = the danda is punctuation (11 Dec)


def script_of(ch: str) -> str | None:
    """'hi' for Devanagari, 'en' for other letters, None for digits/space/punctuation (the danda too:
    after an English word it is that sentence's full stop; on its own at the start of a Hindi chunk the
    Hindi voice reads it out as "पूर्णविराम", 11 Dec: "...perfectionally। सही है?")."""
    if ch in DANDA:
        return None
    cp = ord(ch)
    if 0x0900 <= cp <= 0x097F or 0xA8E0 <= cp <= 0xA8FF or 0x1CD0 <= cp <= 0x1CFF:
        return "hi"
    if ch.isalpha():
        return "en"
    return None


def split_runs(text: str, default: str = "hi") -> list[tuple[str, str]]:
    """Split text into [(lang, chunk)] by script. Neutral characters join the run before
    them (or the first run, at the start). Text with no letters at all is one run in
    `default`. Chunks are stripped; empty chunks are dropped."""
    runs: list[list[str]] = []
    lead = ""                       # neutral characters before the first letter
    for ch in text:
        s = script_of(ch)
        if s is None:
            if runs:
                runs[-1][1] += ch
            else:
                lead += ch
        elif runs and runs[-1][0] == s:
            runs[-1][1] += ch
        else:
            runs.append([s, (lead + ch) if not runs else ch])
            lead = ""
    if not runs:
        runs = [[default, lead]]
    out = [(lang, _tidy(lang, chunk)) for lang, chunk in runs]
    return [(lang, chunk) for lang, chunk in out if chunk]


_LEAD_STOPS = re.compile(r"^[\s।॥.,;:!?]+")


def _tidy(lang: str, chunk: str) -> str:
    """A chunk never starts with a stop (a voice reads a lone stop out loud), and an English chunk
    ends its sentences with "." rather than a danda ("perfectionally।" -> "perfectionally.")."""
    if lang == "en":
        chunk = re.sub(r"\s*[।॥]+", ".", chunk)
        chunk = re.sub(r"([.?!])\.+", r"\1", chunk)
    return _LEAD_STOPS.sub("", chunk).strip()


# ---- synthesis -----------------------------------------------------------------

def _read_wav(data: bytes) -> tuple[np.ndarray, int]:
    with wave.open(io.BytesIO(data)) as w:
        if w.getsampwidth() != 2:
            raise ValueError("expected 16-bit audio")
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2")
        if w.getnchannels() > 1:
            x = x[: len(x) // w.getnchannels() * w.getnchannels()].reshape(-1, w.getnchannels()).mean(1)
        return x.astype(np.int16), w.getframerate()


def _piper(voice, text: str, rate: float) -> tuple[np.ndarray, int]:
    base = float(getattr(voice.config, "length_scale", 1.0) or 1.0)
    buf = io.BytesIO()
    try:
        with wave.open(buf, "wb") as wf:
            if hasattr(voice, "synthesize_wav"):          # piper-tts >= 1.3
                try:
                    from piper import SynthesisConfig
                    voice.synthesize_wav(text, wf, syn_config=SynthesisConfig(length_scale=base / rate))
                except ImportError:
                    voice.synthesize_wav(text, wf)
            else:                                         # piper-tts 1.2: synthesize writes the WAV
                voice.synthesize(text, wf, length_scale=base / rate)
    except wave.Error:          # nothing was spoken (e.g. text was only symbols)
        return np.zeros(0, np.int16), int(getattr(voice.config, "sample_rate", 22050))
    return _read_wav(buf.getvalue())


def _espeak_say(lang: str, text: str, rate: float) -> tuple[np.ndarray, int]:
    fd, out = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        # Text goes in on stdin (UTF-8, -b 1) so nothing in it is read as an option.
        subprocess.run([_espeak, "-v", ESPEAK_VOICE[lang], "-s", str(int(ESPEAK_WPM * rate)),
                        "-b", "1", "-w", out, "--stdin"],
                       input=text.encode("utf-8"), capture_output=True, timeout=30, check=True)
        return _read_wav(Path(out).read_bytes())
    finally:
        try:
            os.unlink(out)
        except OSError:
            pass


def _resample(x: np.ndarray, src: int, dst: int) -> np.ndarray:
    if src == dst or len(x) == 0:
        return x
    n = int(round(len(x) * dst / src))
    y = np.interp(np.linspace(0, len(x) - 1, n), np.arange(len(x)), x.astype(np.float32))
    return np.clip(np.round(y), -32768, 32767).astype(np.int16)


def _trim(x: np.ndarray, sr: int, thresh: int = 200) -> np.ndarray:
    """Cut silence at both ends (keeps 20 ms), so joined runs flow like one sentence."""
    loud = np.nonzero(np.abs(x.astype(np.int32)) > thresh)[0]
    if len(loud) == 0:
        return x[:0]
    keep = int(0.02 * sr)
    return x[max(0, loud[0] - keep): loud[-1] + keep + 1]


def _engine_for(lang: str) -> str:
    if lang in _voices:
        return "piper"
    if _espeak:
        return "espeak"
    raise Unavailable("no voice for " + lang)


def synthesize(text: str, lang: str = "auto", rate: float = 1.0) -> bytes:
    """Text -> one mono 16-bit WAV (no cache). Raises Unavailable if nothing can speak."""
    default = lang if lang in ("hi", "en") else "hi"
    runs = split_runs(text, default)
    if not runs:
        raise ValueError("nothing to say")
    pieces: list[tuple[np.ndarray, int]] = []
    with _synth_lock:
        for run_lang, chunk in runs:
            if _engine_for(run_lang) == "piper":
                try:
                    x, sr = _piper(_voices[run_lang], chunk, rate)
                except Exception:
                    if not _espeak:
                        raise
                    log.exception("Piper failed on %r; using espeak-ng for this run", chunk)
                    x, sr = _espeak_say(run_lang, chunk, rate)
            else:
                x, sr = _espeak_say(run_lang, chunk, rate)
            pieces.append((_trim(x, sr), sr))
    sr = max(p[1] for p in pieces)                  # one rate for the whole clip
    gap = np.zeros(int(GAP_S * sr), np.int16)
    pad = np.zeros(int(PAD_S * sr), np.int16)
    parts = [pad]
    for i, (x, src) in enumerate(pieces):
        if i:
            parts.append(gap)
        parts.append(_resample(x, src, sr))
    parts.append(pad)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(np.concatenate(parts).astype("<i2").tobytes())
    return buf.getvalue()


def speak(text: str, lang: str = "auto", rate: float = 1.0) -> tuple[bytes, str]:
    """Cached synthesize(). Returns (wav_bytes, engine label for the X-TTS-Engine header)."""
    if _loading:
        _loaded.wait(timeout=30)    # first request right after startup: let voices load
    rate = min(2.0, max(0.5, float(rate)))
    default = lang if lang in ("hi", "en") else "hi"
    langs = sorted({run_lang for run_lang, _ in split_runs(text, default)})
    engines = {_engine_for(x) for x in langs}       # raises Unavailable early
    engine = engines.pop() if len(engines) == 1 else "mixed"
    # The voices in use are part of the key: adding Piper later must not replay old espeak audio.
    voices = "|".join(f"{x}={voice_label(x)}" for x in langs)
    # SPLIT_VERSION: how text is cut between the voices; a change must not replay audio cut the old way
    key = hashlib.sha1(f"{text}\x00{lang}\x00{rate:.2f}\x00{voices}\x00{SPLIT_VERSION}".encode("utf-8")).hexdigest()
    path = cache_dir() / f"{key}.wav"
    if path.is_file():
        return path.read_bytes(), engine
    wav = synthesize(text, lang, rate)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + f".{threading.get_ident()}.tmp")
        tmp.write_bytes(wav)
        os.replace(tmp, path)
    except OSError:
        log.warning("Could not write TTS cache %s", path)
    return wav, engine
