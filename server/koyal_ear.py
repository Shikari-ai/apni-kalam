"""Hindi answers via Koyal Hindi 120M. Local ear. English stays on Whisper.

The weights are adalat-ai/koyal-hi-120m-1.0 (CC-BY-4.0). Two backends, same text out:

  sherpa  sherpa-onnx + ONNX Runtime on the ONNX export in models/koyal-hi-120m-onnx
          (tools/export_koyal_onnx.py). fp32 on CUDA, int8 on the CPU. Never imports torch.
  nemo    the original NeMo/PyTorch model, loaded on first use from the Hugging Face cache.

KOYAL_BACKEND = auto (default: sherpa when the ONNX files exist and sherpa_onnx is installed,
else nemo) | sherpa | nemo. KOYAL_ONNX_PRECISION = fp32 | int8 overrides the sherpa precision.
The sherpa CPU path uses ASR_THREADS threads (default 4).

Nothing heavy is imported until load(), so the rest of the server still starts where neither
backend is installed.
"""
from __future__ import annotations

import json
import logging
import os
import sys
import tempfile
import threading
import wave

from pathlib import Path

import numpy as np

from . import koyal_sherpa

MODEL_ID = "adalat-ai/koyal-hi-120m-1.0"
NAMES = {"koyal", "koyal-hi-120m", "koyal-hi-120m-1.0"}
BACKENDS = ("auto", "sherpa", "nemo")

log = logging.getLogger("kalam.koyal")

_model = None          # NeMo model
_rec = None            # sherpa-onnx OfflineRecognizer
_cpu_rec = None        # the CPU one, made only when the GPU could not decode an answer
_cuda_fails = 0        # answers in a row the GPU could not decode, even with a fresh recognizer
CUDA_FAILS_MAX = 3
# Silence after her speech before Koyal decodes it (KOYAL_TAIL_PAD_S). asr.transcribe trims the quiet
# tail, and on audio that stops abruptly Koyal wrote words past the end: "...लेकिन उसके बाद उसको पढ़ाई
# करना चाहता हूँ" where turbo heard "...लेकिन उसके" (real interviews of blind women, 3 Dec). Measured in
# eval/koyal_pad_eval.py (GPU fp32): interviews 24.7% -> 22.1% words wrong, 110 fewer invented words of
# 4905; FLEURS and exam clips unchanged (5.9 -> 6.0%, 7.0 -> 7.1%). The last 30 ms fade out first: a
# sound that stops dead is a click. A pure tone could still come out as a word: asr.steady_tone drops
# those before Koyal hears them.
TAIL_PAD_S = float(os.environ.get("KOYAL_TAIL_PAD_S", "0.3"))
TAIL_FADE_S = 0.03
# Long answers in pieces (6 Dec 2026). In key mode one send holds everything she said since her last
# send, up to 5 minutes (web/audio.js TURN_MAX_MS). Koyal hears a recording longer than PIECE_MAX_S in
# pieces cut at the quietest 0.2 s between PIECE_MIN_S and PIECE_MAX_S into each piece, and joins the
# words in order: each piece is a length Koyal decodes well, and its GPU pool (cuda.config) stays far
# below the cap. Measured through the app on the GPU (joined FLEURS answers with the paper's key words):
# a 99 s answer waits 1.3 s, a 68 s one 1.0 s (with ASR_HINGLISH_WORDS_MAX_S); a 36 s one 0.45 s.
# Why 20 s: on 24 long answers (25-100 s, 28 min of FLEURS speech, GPU) words wrong were 8.9% with
# 15 s pieces, 8.0% with 20 s and 25 s, 7.9% with 30 s; 20 s keeps the most room in the GPU pool
# (a 30 s piece needs about 1.2 GB of its 1.5 GB). 0 = one piece.
PIECE_MAX_S = float(os.environ.get("KOYAL_PIECE_MAX_S", "20"))
PIECE_MIN_S = 8.0
QUIET_WIN_S = 0.2
# A time limit on the worker's answer (6 Dec 2026). A game sharing the 4 GB GPU once held answers for
# minutes (CUDA waits for the busy card) and nothing gave up: the page waited at least 90 s. Now a
# worker that has not answered in KOYAL_WORKER_WAIT_S + 0.25 s per second of her speech is stopped,
# and a worker on the CPU hears this answer and the rest (Hindi on the CPU: about 1 s). On the GPU
# an answer takes 0.3-1.5 s, a fresh recognizer after the memory cap about 2 s more. 0 = no limit.
WORKER_WAIT_S = float(os.environ.get("KOYAL_WORKER_WAIT_S", "10"))
WORKER_WAIT_PER_S = 0.25
_backend: str | None = None
_device = "cpu"
_precision: str | None = None
_worker = None         # Koyal in its own process (server/koyal_worker.py), when use_worker()
_worker_lock = None
_hear_lock = threading.Lock()   # hear(): one Koyal answer at a time (see hear)


def enabled(name: str | None) -> bool:
    return (name or "").strip().lower() in NAMES


def loaded() -> bool:
    return _model is not None or _rec is not None or _worker is not None


def use_worker(prefer_cuda: bool) -> bool:
    """KOYAL_WORKER = auto (default: Linux, sherpa on an NVIDIA GPU) | 1 | 0. On Linux sherpa's
    CUDA onnxruntime and Piper's onnxruntime cannot share a process (server/koyal_worker.py)."""
    v = os.environ.get("KOYAL_WORKER", "auto").strip().lower()
    if v in ("0", "no", "off", "false"):
        return False
    if v in ("1", "yes", "on", "true"):
        return choose_backend() == "sherpa"
    return sys.platform != "win32" and prefer_cuda and choose_backend() == "sherpa"


def _start_worker(prefer_cuda: bool) -> str:
    """Start server/koyal_worker.py and wait for its READY line. Returns its device."""
    global _worker, _worker_lock, _backend, _device, _precision
    import subprocess
    import threading

    env = dict(os.environ, KOYAL_WORKER="0", KOYAL_WORKER_DEVICE="cuda" if prefer_cuda else "cpu")
    proc = subprocess.Popen([sys.executable, "-m", "server.koyal_worker"], stdin=subprocess.PIPE,
                            stdout=subprocess.PIPE, cwd=str(Path(__file__).resolve().parents[1]), env=env)
    line = proc.stdout.readline().decode("ascii", "replace").split()
    if len(line) < 2 or line[0] != "READY":
        proc.kill()
        raise RuntimeError("the Koyal worker did not start")
    _worker, _worker_lock = proc, threading.Lock()
    _backend, _device = "sherpa", line[1]
    _precision = line[2] if len(line) > 2 and line[2] != "-" else None
    log.info("Koyal runs in its own process (pid %s) on %s", proc.pid, _device)
    return _device


def worker_wait_s(seconds: float) -> float:
    """How long hear() waits for the worker's answer to `seconds` of speech (0 = for ever)."""
    return WORKER_WAIT_S + WORKER_WAIT_PER_S * seconds if WORKER_WAIT_S > 0 else 0.0


def _ask_worker(proc, msg: bytes, limit: float) -> bytes:
    """Send one request to the worker and read its answer. The read runs in a helper thread so the
    wait has a limit: TimeoutError when no answer came in `limit` seconds (the caller stops the
    worker, which ends the helper's read)."""
    import struct

    box: dict = {}

    def talk() -> None:
        try:
            proc.stdin.write(msg)
            proc.stdin.flush()
            head = proc.stdout.read(4)
            if len(head) < 4:
                raise EOFError("the Koyal worker ended")
            box["body"] = proc.stdout.read(struct.unpack("<I", head)[0])
        except BaseException as exc:  # handed to the caller below
            box["exc"] = exc

    t = threading.Thread(target=talk, name="koyal-worker-io", daemon=True)
    t.start()
    t.join(limit if limit > 0 else None)
    if t.is_alive():
        raise TimeoutError(f"no answer in {limit:.0f} s")
    if "exc" in box:
        raise box["exc"]
    return box["body"]


def _stop_worker() -> None:
    global _worker
    proc, _worker = _worker, None
    try:
        proc.kill()
        proc.wait(timeout=5)
    except Exception:
        pass


def _hear_worker(speech: np.ndarray, hotwords: str = "") -> str:
    """One answer through the worker. If it died, one fresh worker tries; if it gave no answer in
    worker_wait_s, a worker on the CPU hears it (and every later answer); then the CPU, here."""
    import struct

    data = np.ascontiguousarray(speech, dtype="<f4").tobytes()
    hot = hotwords.encode("utf-8")
    msg = struct.pack("<I", len(data)) + data + struct.pack("<I", len(hot)) + hot
    secs = len(speech) / 16000
    for attempt in range(2):
        try:
            with _worker_lock:
                body = _ask_worker(_worker, msg, worker_wait_s(secs))
            if body[:1] == b"{":                      # {"text", "words"} (koyal_worker.py)
                d = json.loads(body.decode("utf-8"))
                out = koyal_sherpa.Heard(d.get("text", ""))
                out.words = d.get("words") or []
                return out
            return body.decode("utf-8")
        except TimeoutError as exc:
            log.warning("Koyal worker on the %s: %s for a %.1f s recording%s", _device, exc, secs,
                        "; a worker on the CPU takes over" if attempt == 0 else "")
            _stop_worker()
            on_cuda = False
        except (OSError, EOFError, ValueError) as exc:
            log.warning("Koyal worker failed (%s)%s", exc, "; starting a fresh one" if attempt == 0 else "")
            _stop_worker()
            on_cuda = _device == "cuda"
        if attempt == 0:
            try:
                _start_worker(on_cuda)
                continue
            except Exception as exc2:
                log.warning("Koyal worker could not restart (%s)", exc2)
        break
    log.warning("Koyal: the worker is gone; Koyal runs here on the CPU")
    _load_sherpa(False)
    return _hear_sherpa(speech, hotwords)


def device() -> str:
    return _device


def requested_backend() -> str:
    v = os.environ.get("KOYAL_BACKEND", "auto").strip().lower()
    return v if v in BACKENDS else "auto"


def choose_backend() -> str:
    """The backend load() will try first: 'sherpa' or 'nemo'."""
    want = requested_backend()
    if want != "auto":
        return want
    return "sherpa" if koyal_sherpa.has_files() and koyal_sherpa.importable() else "nemo"


def backend() -> str:
    """'sherpa' or 'nemo': the loaded backend, else the one load() would pick."""
    return _backend or choose_backend()


def precision() -> str | None:
    """'fp32' or 'int8' when the sherpa backend is loaded, else None."""
    return _precision


def threads() -> int:
    v = os.environ.get("ASR_THREADS", "").strip()
    return int(v) if v.isdigit() and int(v) > 0 else 4


def load(prefer_cuda: bool = True) -> str:
    """Load Koyal once. Returns 'cuda' or 'cpu'. Raises if no backend can be loaded."""
    if loaded():
        return _device
    if choose_backend() == "sherpa":
        if use_worker(prefer_cuda):
            try:
                return _start_worker(prefer_cuda)
            except Exception as exc:
                log.warning("Koyal worker failed to start (%s); Koyal runs here on the CPU", exc)
                prefer_cuda = False         # never sherpa CUDA beside Piper in one Linux process
        try:
            return _load_sherpa(prefer_cuda)
        except Exception as exc:
            if requested_backend() == "sherpa":
                raise
            log.warning("Koyal via sherpa-onnx failed (%s: %s); trying NeMo", type(exc).__name__, exc)
    return _load_nemo(prefer_cuda)


def _load_sherpa(prefer_cuda: bool) -> str:
    global _rec, _backend, _device, _precision
    import sherpa_onnx  # noqa: F401  (ImportError here sends auto mode to NeMo)

    forced = os.environ.get("KOYAL_ONNX_PRECISION", "").strip().lower()
    forced = forced if forced in koyal_sherpa.FILES else ""
    n = threads()
    if prefer_cuda:
        why = koyal_sherpa.prepare_cuda()
        if why is None:
            try:
                prec = koyal_sherpa.pick_precision(forced or "fp32")
                rec = koyal_sherpa.open_recognizer("cuda", prec, n)
                if not koyal_sherpa.cuda_provider_loaded():
                    raise RuntimeError("onnxruntime CUDA provider did not load")
                warm_cuda(rec)
                _rec, _backend, _device, _precision = rec, "sherpa", "cuda", prec
                return _device
            except Exception as exc:
                log.warning("Koyal sherpa-onnx on CUDA failed (%s: %s); using the CPU", type(exc).__name__, exc)
        else:
            log.warning("Koyal sherpa-onnx: CUDA not usable (%s); using the CPU", why)
    prec = koyal_sherpa.pick_precision(forced or "int8")
    rec = koyal_sherpa.open_recognizer("cpu", prec, n)
    koyal_sherpa.warm(rec)
    _rec, _backend, _device, _precision = rec, "sherpa", "cpu", prec
    return _device


def _cpu_precision() -> str:
    forced = os.environ.get("KOYAL_ONNX_PRECISION", "").strip().lower()
    return koyal_sherpa.pick_precision(forced if forced in koyal_sherpa.FILES else "int8")


def _cpu_recognizer():
    """A CPU recognizer (int8 unless KOYAL_ONNX_PRECISION says fp32), made once when first needed."""
    global _cpu_rec
    if _cpu_rec is None:
        _cpu_rec = koyal_sherpa.open_recognizer("cpu", _cpu_precision(), threads())
    return _cpu_rec


def _to_cpu() -> None:
    """Replace the CUDA recognizer with the CPU one for good."""
    global _rec, _device, _precision
    _rec, _device, _precision = _cpu_recognizer(), "cpu", _cpu_precision()


def _rebuild_cuda() -> None:
    """A fresh CUDA recognizer, so a fresh memory pool.

    onnxruntime keeps GPU memory for every answer length it has seen: on the 4 GB laptop GPU the
    pool grew to 3.9 GB over 60 FLEURS clips, while one decode of a 31 s clip needs 1.2 GB in all
    (2 Dec). cuda.config caps the pool (gpu_mem_limit); when an answer hits the cap, the old
    recognizer is dropped (its pool is freed) and a new one loads in ~2 s. With the pool grown in
    powers of two and warmed long (warm_cuda, 6 Dec) that is about 1 answer in 4000."""
    global _rec
    import gc

    prec = _precision or "fp32"
    _rec = None
    gc.collect()
    rec = koyal_sherpa.open_recognizer("cuda", prec, threads())
    warm_cuda(rec)
    _rec = rec


def warm_cuda(rec) -> None:
    """The usual first decode, then one half again as long as the longest piece (PIECE_MAX_S, or
    20 s; at most WARM_MAX_S): the GPU pool takes its regions at that size once, and every piece
    she sends fits in them (koyal_sherpa.CUDA_ARENA). Warmed at the longest piece itself, about
    1 decode in 1000 still met the cap (9 in 9000); at 1.5 times it, none in 4000 (6 Dec)."""
    koyal_sherpa.warm(rec)
    koyal_sherpa.warm(rec, min(WARM_MAX_S, 1.5 * (PIECE_MAX_S if PIECE_MAX_S > 0 else 20.0)) + TAIL_PAD_S)


WARM_MAX_S = 30.0     # a 31 s decode needs 1.2 GB of the 1.5 GB pool (2 Dec)


def _hear_sherpa(speech: np.ndarray, hotwords: str = "") -> str:
    """Decode on the loaded recognizer. On the GPU a failed decode (the memory cap, a broken
    CUDA state) never loses the answer: a fresh GPU recognizer tries again, then the CPU decodes
    this one answer; after CUDA_FAILS_MAX answers in a row that the GPU could not decode, Koyal
    stays on the CPU."""
    global _cuda_fails
    try:
        text = koyal_sherpa.decode(_rec, speech, hotwords)
        _cuda_fails = 0
        return text
    except RuntimeError as exc:
        if _device != "cuda":
            raise
        # only the message: the exception's traceback holds the old recognizer, whose GPU pool
        # must be freed before the fresh one loads
        first = str(exc)[:160]
    secs = len(speech) / koyal_sherpa.SAMPLE_RATE
    log.warning("Koyal CUDA decode failed on a %.1f s answer (%s); fresh GPU recognizer", secs, first)
    try:
        _rebuild_cuda()
        text = koyal_sherpa.decode(_rec, speech, hotwords)
        _cuda_fails = 0
        return text
    except Exception as exc:
        _cuda_fails += 1
        log.warning("Koyal CUDA failed again (%s); this answer on the CPU (%d in a row)", str(exc)[:160], _cuda_fails)
    if _cuda_fails >= CUDA_FAILS_MAX or _rec is None:
        log.warning("Koyal: switching to the CPU for good")
        _to_cpu()
        return koyal_sherpa.decode(_rec, speech, hotwords)
    return koyal_sherpa.decode(_cpu_recognizer(), speech, hotwords)


def _load_nemo(prefer_cuda: bool) -> str:
    global _model, _backend, _device, _precision
    import torch
    import nemo.collections.asr as nemo_asr

    use_cuda = prefer_cuda and torch.cuda.is_available()
    dev = "cuda" if use_cuda else "cpu"
    model = nemo_asr.models.ASRModel.from_pretrained(MODEL_ID)
    model = model.to(dev)
    model.eval()
    _model, _backend, _device, _precision = model, "nemo", dev, None
    return _device


def _hear_nemo(speech: np.ndarray) -> str:
    pcm = (np.clip(speech, -1, 1) * 32767).astype("<i2")
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm.tobytes())
        hyps = _model.transcribe([path], batch_size=1)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if isinstance(hyps, tuple):
        hyps = hyps[0]
    item = hyps[0] if hyps else None
    text = item if isinstance(item, str) else (getattr(item, "text", None) or "")
    return text.strip()


def _reserve_early() -> None:
    """At import (before Piper TTS loads the Python onnxruntime), put sherpa's onnxruntime
    provider bridge first in the process, so a later CUDA load cannot crash. See
    koyal_sherpa.reserve_provider_bridge. Never raises; does nothing when sherpa is not the pick."""
    try:
        if choose_backend() == "sherpa":
            koyal_sherpa.reserve_provider_bridge()
    except Exception as exc:  # pragma: no cover - best effort only
        log.debug("koyal: early onnxruntime reserve skipped (%s)", exc)


_reserve_early()


def pieces(x: np.ndarray, sr: int = 16000, max_s: float | None = None,
           min_s: float = PIECE_MIN_S) -> list[tuple[int, int]]:
    """[(start, end)] sample ranges that cover x in order, none longer than max_s (PIECE_MAX_S): each
    cut is at the middle of the quietest QUIET_WIN_S between min_s and max_s after the piece's start,
    a pause between her words."""
    max_s = PIECE_MAX_S if max_s is None else max_s
    n = len(x)
    if max_s <= 0 or n <= int(max_s * sr):
        return [(0, n)]
    hop = sr // 100                                    # 10 ms frames
    frames = n // hop
    energy = np.square(x[:frames * hop].reshape(frames, hop).astype(np.float64)).mean(axis=1)
    win = max(1, int(round(QUIET_WIN_S * 100)))
    quiet = np.convolve(energy, np.ones(win) / win, mode="same")
    out, start = [], 0
    while n - start > int(max_s * sr):
        lo = (start + int(min_s * sr)) // hop
        hi = min(frames, (start + int(max_s * sr)) // hop)
        cut = (lo + int(np.argmin(quiet[lo:hi]))) * hop + hop // 2
        out.append((start, cut))
        start = cut
    out.append((start, n))
    return out


def _tail_padded(x: np.ndarray) -> np.ndarray:
    """Her speech, its last 30 ms faded out, then TAIL_PAD_S of silence (see TAIL_PAD_S)."""
    if TAIL_PAD_S <= 0:
        return x
    x = np.array(x, dtype=np.float32)
    n = min(len(x), int(TAIL_FADE_S * 16000))
    if n:
        x[len(x) - n:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, n, dtype=np.float32)))
    return np.concatenate([x, np.zeros(int(TAIL_PAD_S * 16000), np.float32)])


def _hear_one(speech: np.ndarray, hot: str) -> str:
    """One recording (or one piece of one) through whichever Koyal is loaded."""
    if _worker is not None:
        return _hear_worker(speech, hot)
    if _rec is not None:
        return _hear_sherpa(speech, hot)
    if _model is not None:
        return _hear_nemo(speech)
    raise RuntimeError("koyal is not loaded")


def hear(speech: np.ndarray, hotwords=None) -> dict:
    """16 kHz mono float audio -> one segment dict, the shape asr.transcribe already uses.
    `hotwords` = words of the paper for the sherpa search to listen for (koyal_sherpa.HOTWORDS);
    NeMo ignores them.

    With sherpa-onnx each word carries its confidence and times (koyal_sherpa.words_of), so the
    timing guards and the unsure marks read Koyal's words like Whisper's; with NeMo there are no
    word times, and the timing guards keep a segment they cannot time. Koyal writes nothing on
    silence in published checks, and the quiet-clip check has already run.

    A recording longer than PIECE_MAX_S is heard in pieces (pieces()); the words come back in order,
    their times counted from the start of the whole recording.
    """
    x = np.asarray(speech, dtype=np.float32).reshape(-1)
    hot = koyal_sherpa.hotword_text(hotwords) if koyal_sherpa.HOTWORDS else ""
    # One Koyal answer at a time, including its recovery (a fresh GPU recognizer, the CPU fallback,
    # a fresh worker): asr.transcribe no longer holds its Whisper lock around Koyal (4 Dec).
    with _hear_lock:
        if _worker is not None:
            # the worker process (server/koyal_worker.py) runs this same hear(): it cuts the pieces
            heard = [(0, _hear_worker(_tail_padded(x), hot))]
        else:
            heard = [(a, _hear_one(_tail_padded(x[a:b]), hot)) for a, b in pieces(x)]
    # sherpa-onnx: each word's confidence and times (koyal_sherpa.words_of), so the unsure marks
    # and the timing guard work on Koyal too (4 Dec); the tail pad is after her speech, so the
    # times are hers. NeMo: text only.
    if len(heard) == 1:
        words = list(getattr(heard[0][1], "words", None) or [])
        text = str(heard[0][1])
    else:
        texts, words, timed = [], [], True
        for a, t in heard:
            s = str(t).strip()
            if not s:
                continue
            texts.append(s)
            w = list(getattr(t, "words", None) or [])
            timed = timed and bool(w)
            off = a / 16000
            words += [{**d, "start": round(d["start"] + off, 2), "end": round(d["end"] + off, 2)} for d in w]
        text = " ".join(texts)
        if not timed or [d["w"] for d in words] != text.split():
            words = []
        log.info("Koyal: a %.1f s answer in %d pieces", len(x) / 16000, len(heard))
    return {
        "text": text,
        "no_speech_prob": 0.0,
        "avg_logprob": -0.2,
        "n_tokens": max(1, len(text.split())),
        "words": words,
    }
