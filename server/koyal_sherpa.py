"""Koyal Hindi 120M through sherpa-onnx (ONNX Runtime). Never imports torch or NeMo.

The ONNX files come from tools/export_koyal_onnx.py (TDT transducer branch of
adalat-ai/koyal-hi-120m-1.0, CC-BY-4.0):

    <dir>/encoder.onnx decoder.onnx joiner.onnx              fp32, for the GPU
    <dir>/encoder.int8.onnx decoder.int8.onnx joiner.int8.onnx   int8, for the CPU
    <dir>/tokens.txt

<dir> is KOYAL_ONNX_DIR, else MODELS_DIR/koyal-hi-120m-onnx, else ./models/koyal-hi-120m-onnx.

On Windows the CUDA build of sherpa-onnx needs CUDA 12 + cuDNN 9 DLLs. They are taken from
torch's lib folder (found with importlib, torch is not imported), from nvidia-*-cu12 pip
wheels, or from KOYAL_CUDA_DLL_DIR, and made findable before sherpa_onnx is imported.
"""
from __future__ import annotations

import hashlib
import importlib.util
import logging
import math
import os
import re
import sys
import tempfile
import threading
import unicodedata
from pathlib import Path

import numpy as np

log = logging.getLogger("kalam.koyal")

DIR_NAME = "koyal-hi-120m-onnx"
SAMPLE_RATE = 16000
FILES = {
    "fp32": ("encoder.onnx", "decoder.onnx", "joiner.onnx"),
    "int8": ("encoder.int8.onnx", "decoder.int8.onnx", "joiner.int8.onnx"),
}
# What onnxruntime's CUDA provider (CUDA 12 build) loads, checked before asking for it.
CUDA_DLLS = ("cudart64_12.dll", "cublasLt64_12.dll", "cublas64_12.dll", "cufft64_11.dll", "cudnn64_9.dll")
HIGH_FREQ = 8000.0          # NeMo's mel filterbank top edge (sample_rate / 2)
# Optional CUDA EP options next to the model (written by tools/export_koyal_onnx.py, part of the
# checked model zip): gpu_mem_limit caps the arena at 1.5 GB. CUDA_ARENA (KOYAL_CUDA_ARENA) overrides
# its arena_extend_strategy=kSameAsRequested (6 Dec 2026): with a region of exactly each request,
# every new answer length left regions too small for the next long one, and the pool hit its cap
# about once in 140 answers (8 of 1106 in the app's log; a fresh recognizer, ~2 s more for her).
# kNextPowerOfTwo regions, warmed once at 1.5 times the longest piece (koyal_ear.warm_cuda), serve
# every piece she sends. Measured on slices of real speech, 2-20 s, GPU fp32: 7 of 1000 decodes met
# the cap the old way, 1 of 4000 now; the slowest decode 1.30 s -> 0.22-0.8 s; the same text for
# all 1000 compared. The cuDNN search (cudnn_conv_algo_search) made no difference.
CUDA_CONFIG = "cuda.config"
CUDA_ARENA = os.environ.get("KOYAL_CUDA_ARENA", "kNextPowerOfTwo").strip()
# sherpa's fbank (kaldi-native-fbank, snip_edges=False) centres frame t on sample t*160 + 80;
# NeMo's STFT (center=True) centres it on t*160. Leading the audio with 80 zero samples puts
# the frames where NeMo puts them and gives NeMo's frame count (len // 160 + 1). Measured on
# 40 FLEURS clips with NeMo-exact decoding: 28/40 identical to NeMo without it, 39/40 with it.
LEAD_PAD = 80
TAIL_ZEROS = True

_dll_handles: list = []
_lock = threading.Lock()

# The paper's words as hotwords (6 Dec 2026). The app sends the teacher's key words and the question
# with every answer (web/app.js questionHint); server/paperwords.hotwords picks the words worth
# listening for, and Koyal's search gets a bonus on paths that spell them (sherpa-onnx context graph,
# modified_beam_search; the bonus is taken back when the path leaves the word). Opt-in with
# KOYAL_HOTWORDS=1. Greedy search is the default: on the 259 real interview clips of blind and
# low-vision women (eval/real_interviews.py, GPU, 6 Dec) greedy came closer to YouTube's captions,
# 22.2% words different against 23.9%, and it keeps every sentence whole. The paper still shapes the
# answer without hotwords: paperwords.fix writes the paper's spelling of a word she said.
HOTWORDS = os.environ.get("KOYAL_HOTWORDS", "0").strip().lower() in ("1", "yes", "on", "true")
HOTWORDS_SCORE = float(os.environ.get("KOYAL_HOTWORDS_SCORE", "1.0"))
HOTWORDS_PATHS = 4


def model_dir() -> Path:
    env = os.environ.get("KOYAL_ONNX_DIR", "").strip()
    if env:
        return Path(env)
    md = os.environ.get("MODELS_DIR", "").strip()
    if md and (Path(md) / DIR_NAME).is_dir():
        return Path(md) / DIR_NAME
    return Path(__file__).resolve().parents[1] / "models" / DIR_NAME


def has_files(precision: str | None = None, d: Path | None = None) -> bool:
    """tokens.txt plus a full encoder/decoder/joiner set (of `precision`, or of either)."""
    d = d or model_dir()
    if not (d / "tokens.txt").is_file():
        return False
    precs = [precision] if precision else list(FILES)
    return any(p in FILES and all((d / f).is_file() for f in FILES[p]) for p in precs)


def pick_precision(want: str, d: Path | None = None) -> str:
    """`want` if its files are there, else the other set. Raises when neither is there."""
    if has_files(want, d):
        return want
    other = "int8" if want == "fp32" else "fp32"
    if has_files(other, d):
        return other
    raise FileNotFoundError(f"no Koyal ONNX files in {d or model_dir()}")


def importable() -> bool:
    return importlib.util.find_spec("sherpa_onnx") is not None


def cuda_dll_dirs() -> list[str]:
    """Folders holding CUDA 12 / cuDNN 9 DLLs, found without importing torch."""
    dirs: list[str] = []
    env = os.environ.get("KOYAL_CUDA_DLL_DIR", "").strip()
    if env:
        dirs.extend(p for p in env.split(os.pathsep) if p)
    for pkg in ("torch", "nvidia"):
        try:
            spec = importlib.util.find_spec(pkg)      # a top-level find_spec does not import it
        except (ImportError, ValueError):
            spec = None
        for loc in (spec.submodule_search_locations or []) if spec else []:
            root = Path(loc)
            if pkg == "torch":
                cands = [root / "lib"]
            else:                                       # nvidia-cudnn-cu12 etc.: nvidia/<lib>/bin
                cands = sorted(root.glob("*/bin"))
            for c in cands:
                if any(c.glob("*64_*.dll")):
                    dirs.append(str(c))
    seen, out = set(), []
    for d in dirs:
        k = os.path.normcase(os.path.abspath(d))
        if k not in seen and Path(d).is_dir():
            seen.add(k)
            out.append(d)
    return out


def sherpa_lib_dir() -> Path | None:
    """sherpa_onnx/lib (its own onnxruntime DLLs), found without importing sherpa_onnx."""
    try:
        spec = importlib.util.find_spec("sherpa_onnx")
    except (ImportError, ValueError):
        return None
    for loc in (spec.submodule_search_locations or []) if spec else []:
        if (Path(loc) / "lib").is_dir():
            return Path(loc) / "lib"
    return None


def loaded_module_path(name: str) -> str | None:
    """Path of the DLL the Windows loader would hand out for `name`, if one is loaded."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetModuleHandleW.restype = ctypes.c_void_p
    k32.GetModuleHandleW.argtypes = [wintypes.LPCWSTR]
    k32.GetModuleFileNameW.restype = wintypes.DWORD
    k32.GetModuleFileNameW.argtypes = [ctypes.c_void_p, wintypes.LPWSTR, wintypes.DWORD]
    h = k32.GetModuleHandleW(name)
    if not h:
        return None
    buf = ctypes.create_unicode_buffer(32768)
    k32.GetModuleFileNameW(h, buf, 32768)
    return buf.value or None


def _same_file(a: str | Path, b: str | Path) -> bool:
    return os.path.normcase(os.path.abspath(str(a))) == os.path.normcase(os.path.abspath(str(b)))


def reserve_provider_bridge() -> bool:
    """Load sherpa's onnxruntime_providers_shared.dll before any other onnxruntime does.

    Piper TTS uses the Python `onnxruntime` package, which loads its own
    onnxruntime_providers_shared.dll. sherpa's CUDA provider imports that DLL by name, and
    Windows hands it whichever copy was loaded first: Piper's copy makes the first CUDA decode
    crash the process (access violation, measured). Loading sherpa's copy first fixes the
    order; Python onnxruntime still loads and runs its own copy by full path. True when
    sherpa's copy is the one in place. Costs one small library load.

    Linux (the GPU Docker image) has the same trap: with Python onnxruntime loaded first the first
    CUDA decode aborted ("raw_hash_set.cc: Hash table size overflow", 2 Dec); loading sherpa's
    libonnxruntime_providers_shared.so first (RTLD_LOCAL: its soname is taken, no symbols leak
    into Piper's onnxruntime) fixed it.
    """
    if sys.platform != "win32":
        lib = sherpa_lib_dir()
        so = lib / "libonnxruntime_providers_shared.so" if lib else None
        if not so or not so.is_file():
            return False
        if _linux_loaded(so.name, so):
            return True
        if _linux_loaded(so.name):
            return False                         # another copy came first
        import ctypes

        try:
            _dll_handles.append(ctypes.CDLL(str(so)))
        except OSError:
            return False
        return True
    lib = sherpa_lib_dir()
    dll = lib / "onnxruntime_providers_shared.dll" if lib else None
    if not dll or not dll.is_file():
        return False
    held = loaded_module_path("onnxruntime_providers_shared.dll")
    if held:
        return _same_file(held, dll)
    import ctypes

    try:
        _dll_handles.append(ctypes.WinDLL(str(dll)))
    except OSError:
        return False
    return True


def _linux_maps() -> list[str]:
    try:
        with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
            return [ln.split()[-1] for ln in f if "/" in ln]
    except OSError:
        return []


def _linux_loaded(name: str, path: Path | None = None) -> bool:
    """Is a library called `name` mapped into this process (that very file, when `path` is given)?"""
    for p in _linux_maps():
        if p.rsplit("/", 1)[-1] == name and (path is None or _same_file(p, path)):
            return True
    return False


def foreign_runtime() -> str | None:
    """A non-sherpa onnxruntime library that sherpa's CUDA provider would bind to, if any."""
    if sys.platform != "win32":
        lib = sherpa_lib_dir()
        name = "libonnxruntime_providers_shared.so"
        if lib and _linux_loaded(name, lib / name):
            return None                          # sherpa's copy came first: its provider binds to it
        other = next((p for p in _linux_maps() if p.rsplit("/", 1)[-1] == name), None)
        return other
    lib = sherpa_lib_dir()
    for name in ("onnxruntime_providers_shared.dll", "onnxruntime.dll"):
        held = loaded_module_path(name)
        if held and lib and not _same_file(held, lib / name):
            return held
    return None


# Linux (the GPU Docker image): what onnxruntime's CUDA provider loads. The image's first build
# missed libcurand and sherpa fell back to the CPU while Koyal reported "cuda" (2 Dec).
CUDA_SOS = ("libcuda.so.1", "libcudart.so.12", "libcublasLt.so.12", "libcublas.so.12", "libcufft.so.11",
            "libcurand.so.10", "libcudnn.so.9")


def prepare_cuda() -> str | None:
    """Make the CUDA DLLs findable and load them once. None when ready, else the reason."""
    import ctypes

    if sys.platform != "win32":                         # Linux: LD_LIBRARY_PATH / the wheel's rpath
        reserve_provider_bridge()
        other = foreign_runtime()
        if other:
            return f"another onnxruntime is loaded first ({other}); it would crash sherpa's CUDA provider"
        for name in CUDA_SOS:
            try:
                ctypes.CDLL(name)
            except OSError:
                return f"{name} not found (LD_LIBRARY_PATH)"
        return None

    reserve_provider_bridge()
    other = foreign_runtime()
    if other:
        return f"another onnxruntime is loaded first ({other}); its DLLs would crash sherpa's CUDA provider"
    dirs = cuda_dll_dirs()
    for d in dirs:
        try:
            _dll_handles.append(os.add_dll_directory(d))
        except OSError:
            pass
    path = os.environ.get("PATH", "")
    have = {os.path.normcase(p) for p in path.split(os.pathsep)}
    new = [d for d in dirs if os.path.normcase(d) not in have]
    if new:                                             # cuDNN loads its sub-libraries by name
        os.environ["PATH"] = os.pathsep.join(new + [path])
    try:
        ctypes.WinDLL("nvcuda.dll")
    except OSError:
        return "no NVIDIA driver (nvcuda.dll)"
    for name in CUDA_DLLS:
        try:
            ctypes.WinDLL(name)
        except OSError:
            return f"{name} not found (looked in: {', '.join(dirs) or 'PATH'})"
    return None


def cuda_provider_loaded() -> bool:
    """True when onnxruntime's CUDA provider library is in this process: sherpa falls back to the
    CPU with only a printed warning when it cannot load it."""
    if sys.platform != "win32":
        try:
            with open("/proc/self/maps", encoding="utf-8", errors="replace") as f:
                return "libonnxruntime_providers_cuda" in f.read()
        except OSError:
            return True                                  # no /proc: cannot tell, trust the load
    import ctypes

    return bool(ctypes.windll.kernel32.GetModuleHandleW("onnxruntime_providers_cuda.dll"))


def bpe_vocab(d: Path | None = None) -> Path:
    """tokens.txt as a sentencepiece .vocab file (piece TAB score), which sherpa-onnx needs to spell
    hotwords in Koyal's pieces. Koyal's 512 pieces are a sentencepiece BPE vocabulary in merge order
    (the single letters come last), so a piece's score is minus its id: the earlier merge wins, as in
    sentencepiece. Written once per tokens.txt to the temp folder (the model folder may be read-only)."""
    data = ((d or model_dir()) / "tokens.txt").read_bytes()
    out = Path(tempfile.gettempdir()) / f"kalam-koyal-{hashlib.sha1(data).hexdigest()[:12]}.vocab"
    if not out.is_file():
        lines = []
        for line in data.decode("utf-8").splitlines():
            piece, _, i = line.rpartition(" ")
            if piece and piece != "<blk>" and i.strip().isdigit():
                lines.append(f"{piece}\t{-float(i)}")
        tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
        tmp.write_text("\n".join(lines) + "\n", encoding="utf-8")
        os.replace(tmp, out)
    return out


def cuda_config(d: Path | None = None) -> Path:
    """The model's cuda.config with arena_extend_strategy set to CUDA_ARENA, as a file for sherpa-onnx.
    Written once to the temp folder (the model folder may be read-only, and the zip's file is checked
    by its SHA-256); the model's own file when CUDA_ARENA is empty."""
    src = (d or model_dir()) / CUDA_CONFIG
    if not CUDA_ARENA:
        return src.resolve()
    opts = {}
    for line in src.read_text("utf-8").splitlines():
        k, eq, v = line.strip().partition("=")
        if eq and k:
            opts[k.strip()] = v.strip()
    opts["arena_extend_strategy"] = CUDA_ARENA
    text = "".join(f"{k}={v}\n" for k, v in opts.items())
    out = Path(tempfile.gettempdir()) / f"kalam-koyal-{hashlib.sha1(text.encode()).hexdigest()[:12]}.cuda.config"
    if not out.is_file():
        tmp = out.with_name(f"{out.name}.{os.getpid()}.tmp")
        tmp.write_text(text, encoding="utf-8")
        os.replace(tmp, out)
    return out


_HOT_WORD = re.compile(r"^[ऀ-ॣॱ-ॿ]+$")     # Devanagari letters and signs, no dandas or digits


def hotword_text(words) -> str:
    """sherpa's per-answer hotwords string ("a/b/c") from Devanagari words; anything else is left out
    ("/" separates hotwords, a word starting with ":" would be read as a score)."""
    out: list[str] = []
    for w in words or ():
        w = unicodedata.normalize("NFC", str(w).strip())
        if _HOT_WORD.match(w) and w not in out:
            out.append(w)
    return "/".join(out)


def open_recognizer(provider: str, precision: str, threads: int, d: Path | None = None,
                    high_freq: float = HIGH_FREQ, hotwords: bool | None = None):
    """OfflineRecognizer.from_transducer, except that the mel top edge is settable.

    from_transducer leaves it at sherpa's default (-400, i.e. 7600 Hz); NeMo's
    AudioToMelSpectrogramPreprocessor (highfreq None) uses sample_rate / 2 = 8000 Hz.
    With hotwords (default HOTWORDS) the search is modified_beam_search, so decode() can give each
    answer the paper's words; without, greedy_search.
    """
    import sherpa_onnx
    from sherpa_onnx.lib import _sherpa_onnx as so

    d = d or model_dir()
    hot = HOTWORDS if hotwords is None else bool(hotwords)
    enc, dec, join = FILES[precision]
    if provider == "cuda" and (d / CUDA_CONFIG).is_file():
        # sherpa-onnx reads "cuda:<file>" (key=value lines) and forwards them to the CUDA EP.
        provider = f"cuda:{cuda_config(d).as_posix()}"
    model_config = so.OfflineModelConfig(
        transducer=so.OfflineTransducerModelConfig(
            encoder_filename=str(d / enc), decoder_filename=str(d / dec), joiner_filename=str(d / join)),
        tokens=str(d / "tokens.txt"),
        num_threads=max(1, int(threads)),
        debug=False,
        provider=provider,
        model_type="nemo_transducer",
        **({"modeling_unit": "bpe", "bpe_vocab": str(bpe_vocab(d))} if hot else {}),
    )
    feat_config = so.FeatureExtractorConfig(
        sampling_rate=SAMPLE_RATE, feature_dim=80, dither=0.0, low_freq=0.0, high_freq=float(high_freq))
    if hot:
        config = so.OfflineRecognizerConfig(
            feat_config=feat_config, model_config=model_config, decoding_method="modified_beam_search",
            max_active_paths=HOTWORDS_PATHS, hotwords_score=HOTWORDS_SCORE)
    else:
        config = so.OfflineRecognizerConfig(
            feat_config=feat_config, model_config=model_config, decoding_method="greedy_search")
    rec = sherpa_onnx.OfflineRecognizer.__new__(sherpa_onnx.OfflineRecognizer)
    rec.recognizer = so.OfflineRecognizer(config)
    rec.config = config
    rec.hotwords = hot
    return rec


def nemo_aligned(speech: np.ndarray) -> np.ndarray:
    """The samples to hand sherpa so its frames line up with NeMo's (see LEAD_PAD).

    With TAIL_ZEROS the end is padded with zeros as far as the frame count allows, so the last
    frame sees zeros past the end (as NeMo's constant-padded STFT does) instead of a reflection.
    """
    x = np.clip(np.asarray(speech, dtype=np.float32).reshape(-1), -1.0, 1.0)
    if not LEAD_PAD:
        return np.ascontiguousarray(x)
    n = len(x)
    tail = max(0, 159 - n % 160) if TAIL_ZEROS else 0
    out = np.zeros(LEAD_PAD + n + tail, np.float32)
    out[LEAD_PAD:LEAD_PAD + n] = x
    return out


# Word confidence (4 Dec 2026). sherpa-onnx gives every token its log-probability (ys_log_probs),
# start time (timestamps) and TDT duration. A word's confidence is its weakest token. Measured on
# real FLEURS clips (scratchpad koyal_conf_calib.py, fp32 and int8): a weakest token under 0.5 marked
# about one word every 3 sentences, and most marked words were really wrong (about 7% of all words
# are). The app's "shayad" line is p < 0.6 for every ear (web/core.js unsureThreshold), so Koyal's p
# is that weakest-token probability raised to CONF_POWER, which puts its 0.5 exactly on the app's 0.6.
UNSURE_RAW = float(os.environ.get("KOYAL_UNSURE_RAW", "0.5"))
CONF_POWER = math.log(0.6) / math.log(UNSURE_RAW)


class Heard(str):
    """Koyal's text; `.words` = [{w, p, start, end}] with times in seconds of the speech decode() was
    given (Whisper's shape: the timing guards and the unsure marks read it), or [] when the tokens do
    not add up to the text."""
    words: list = []


def confidence(logprob: float) -> float:
    return round(math.exp(min(0.0, logprob)) ** CONF_POWER, 3)


def words_of(tokens, timestamps, durations, logprobs, text: str) -> list[dict]:
    """Group tokens into words (a leading space starts a word; punctuation joins the word before)."""
    toks, ts, lps = list(tokens or []), list(timestamps or []), list(logprobs or [])
    if not toks or not (len(toks) == len(ts) == len(lps)):
        return []
    du = list(durations or [])
    if len(du) != len(toks):
        du = [0.04] * len(toks)
    lead = LEAD_PAD / SAMPLE_RATE
    words: list[dict] = []
    for t, a, d, lp in zip(toks, ts, du, lps):
        if t.startswith(" ") or not words:
            words.append({"w": t.strip(), "lp": lp, "start": a - lead, "end": a + d - lead})
        else:
            words[-1]["w"] += t
            words[-1]["lp"] = min(words[-1]["lp"], lp)
            words[-1]["end"] = a + d - lead
    words = [w for w in words if w["w"]]
    if [w["w"] for w in words] != text.split():
        return []
    return [{"w": w["w"], "p": confidence(w["lp"]), "start": round(max(0.0, w["start"]), 2),
             "end": round(max(w["start"], w["end"], 0.0), 2)} for w in words]


def decode(rec, speech: np.ndarray, hotwords: str = "") -> Heard:
    """`hotwords` = hotword_text() of the paper's words; used only by a recognizer opened with them."""
    samples = nemo_aligned(speech)
    with _lock:
        s = rec.create_stream(hotwords) if hotwords and getattr(rec, "hotwords", False) else rec.create_stream()
        s.accept_waveform(SAMPLE_RATE, samples)
        rec.decode_stream(s)
        r = s.result
        out = Heard((r.text or "").strip())
        try:
            out.words = words_of(r.tokens, r.timestamps, getattr(r, "durations", None),
                                 getattr(r, "ys_log_probs", None), str(out))
        except Exception as exc:          # an older sherpa-onnx without these fields: text only
            log.debug("Koyal word details unavailable: %s", exc)
            out.words = []
        return out


def warm(rec, seconds: float = 1.0) -> None:
    """First decode allocates; pay it at load time (and fail there, not mid-exam). A quiet 220 Hz
    tone of `seconds` (koyal_ear.warm_cuda also warms at the longest piece)."""
    t = np.arange(int(seconds * SAMPLE_RATE), dtype=np.float32) / SAMPLE_RATE
    decode(rec, 0.01 * np.sin(2 * np.pi * 220 * t))
