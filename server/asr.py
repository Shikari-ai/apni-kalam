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

import contextlib
import functools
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

from . import hinglish, koyal_ear, langroute, paperwords

log = logging.getLogger("kalam.asr")

SAMPLE_RATE = 16000
MODES = ("answer", "reply", "command", "digits", "code", "cmd", "fix")   # digits: the exam code, one digit per press;
# cmd: closed-vocabulary scores of the given command phrases (a garbled command in a loud room)
# fix: "भाव नहीं भाप" while `line` is read back -> which word to replace, and with what (score_fix)
LANGS = ("hi", "en")
BEAM = {"answer": 5, "reply": 1, "command": 1}   # short replies want speed; answers want accuracy

MIN_DBFS = float(os.environ.get("STT_MIN_DBFS", "-50"))
NO_SPEECH_PROB = 0.6
LOW_LOGPROB = -1.0
MAX_COMPRESSION = 2.4
MAX_PROMPT_CHARS = 400
MIN_CR_CHARS = 30          # compression-ratio loop check only for segments longer than this
ALT_MAX_TOKENS = 32        # the command-vocabulary pass: a command is one short sentence
LANE_AGREE_MIN = 0.5       # the English lane's text replaces Koyal's only if half of Koyal's words line up with it
ALT_MAX_SECONDS = 6.0      # answers this short (speech after trim_silence) also get a command-vocabulary pass (alt_text);
                           # 6 s: in a loud room the quiet can't be trimmed, a key-mode command measures 4.3-4.8 s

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


# Maths papers (math=1): numbers and single letters are what plain dictation drops ("एक्स"
# came back as "एक", 180 as "एक"). The prompt shows the model what a maths answer looks like:
# digits for numbers, the letter names, the operator words.
MATH_PROMPT = {
    "hi": ("एक्स का वर्ग माइनस 3 एक्स बराबर 10। वाई बराबर 4 एक्स प्लस 7। एक्स स्क्वेयर प्लस 5 एक्स इक्वल्स 6। "
           "पी प्लस क्यू का पूरा वर्ग। 81 का वर्गमूल 9 है। 90 डिग्री। 3 बटा 4। 12 गुणा 6 बराबर 72। 3 की घात 4।"),
    "en": ("x squared minus 3x equals 10. y equals 4x plus 7. p plus q whole squared. "
           "The square root of 81 is 9. 90 degrees. 3 by 4. 12 times 6 equals 72."),
}
EARS = ("big", "hindi", "small")   # math_bench / experiments: force one model (?ear=)


class BadAudio(ValueError):
    pass

# ---- exam-code digits: pick one of a fixed list ------------------------------------------
# Free transcription of one short word is where Whisper fails ("दो" came back as "बीड़"). Phone
# systems that ask for an account number constrain the recogniser to the digits instead; so do
# we. Each loaded model scores every candidate (Hindi words, English words, and the way each
# model usually writes them) against the clip with ctranslate2's align(): log P(tokens | audio).
# Per model, a softmax over the classes 0-9 + "undo" (galat); the models' posteriors are
# averaged. The answer is always a digit, "undo", or None when the best is not clear enough.
DIGIT_CANDIDATES = {
    "hi": {   # scored with the Hindi language token: English digits as the Hindi ear writes them
        0: ["शून्य", "ज़ीरो"], 1: ["एक", "वन"], 2: ["दो", "टू"], 3: ["तीन", "थ्री"], 4: ["चार", "फोर"],
        5: ["पाँच", "पांच", "फाइव"], 6: ["छह", "छः", "छे", "छै", "सिक्स"], 7: ["सात", "सेवन"], 8: ["आठ", "एट"],
        9: ["नौ", "नाइन"], "undo": ["गलत", "ग़लत", "गलत है", "रॉन्ग"],
    },
    "en": {   # scored with the English language token
        0: ["Zero."], 1: ["One."], 2: ["Two."], 3: ["Three."], 4: ["Four."], 5: ["Five."], 6: ["Six."],
        7: ["Seven."], 8: ["Eight."], 9: ["Nine."], "undo": ["Galat.", "Wrong."],
    },
}
_ENGLISH_IN_HINDI = [["ज़ीरो", "वन", "टू", "थ्री", "फोर", "फाइव", "सिक्स", "सेवन", "एट", "नाइन"]]
# Candidates scored per align() call. Each one holds the decoder's cross-attention over the whole
# 30 s window: cheap for the 4-layer turbo decoder, heavy for the 32-layer Hindi model (4 GB GPU).
DIGIT_BATCH = {"big": int(os.environ.get("DIGIT_BATCH_BIG", "6")), "hindi": int(os.environ.get("DIGIT_BATCH_HINDI", "2"))}
# Below this posterior: "say it again". 120 test clips (2 Hindi + 2 English voices, 3 speeds): at 0.45 a
# wrong digit is rare and is read back anyway ("चार"), so she can say "गलत".
DIGIT_MIN_P = float(os.environ.get("DIGIT_MIN_P", "0.45"))
DIGIT_WORD = {"hi": ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"],
              "en": ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]}
_tok_cache: dict = {}
# Exam codes never use 6 or 8 (server/papers.py CODE_DIGITS), so the ear does not listen for them:
# "एक" can no longer be taken for "आठ", nor "चार" for "छह".
CODE_DIGITS = (0, 1, 2, 3, 4, 5, 7, 9)


def _tokenizer(m, lang: str):
    from faster_whisper.tokenizer import Tokenizer
    key = (id(m), lang)
    if key not in _tok_cache:
        _tok_cache[key] = Tokenizer(m.hf_tokenizer, m.model.is_multilingual, task="transcribe", language=lang)
    return _tok_cache[key]


# The "previous text" each candidate is scored after: the list of digits, so the model expects one.
# "गलत" / "wrong" are in it too: a hint of digits only made her undo word lose (0.97 -> 0.81).
DIGIT_PROMPT = {"hi": " एक, दो, तीन, चार, पाँच, छह, सात, आठ, नौ, शून्य, गलत", "en": " One, two, three, four, five, six, seven, eight, nine, zero, wrong."}


def _class_scores(m, audio: np.ndarray, langs, chunk: int = 4, native_only: bool = False, cpu_fast: bool = False) -> dict:
    """{class: (log P of its best candidate, that candidate)} for one model.

    The clip is encoded once; every candidate of a language is then scored in ONE batched
    align() call (ctranslate2 wants one encoder output per candidate, so it is repeated)."""
    import ctranslate2
    from faster_whisper.audio import pad_or_trim
    feats = m.feature_extractor(audio)
    n_frames = min(int(feats.shape[-1]) - 1, 3000)
    mel = np.ascontiguousarray(np.expand_dims(pad_or_trim(feats[:, :3000]), 0))
    enc = np.array(m.model.encode(ctranslate2.StorageView.from_array(mel), to_cpu=True))
    full, full_frames = enc, n_frames
    best: dict = {}
    for lang in langs:
        tok = _tokenizer(m, lang)
        enc, n_frames = full, full_frames
        if cpu_fast and lang == "hi":
            # On a CPU the decoder's cost is the 1,500-frame encoder memory, repeated per candidate.
            # The Hindi pass keeps her speech plus 5 s of the silence after it (250 frames, 50 a
            # second): 22 Hindi clips, same accuracy, 3.7 s -> 1.4 s a digit. The English pass keeps
            # it all: cropped, one English voice fell from 31/31 to 23/31.
            keep = min(enc.shape[1], int(len(audio) / 16000 * 50) + 250)
            enc = np.ascontiguousarray(enc[:, :keep, :])
            n_frames = min(n_frames, keep * 2)
        # native_only: the Hindi model scores the Hindi words only (English digits are the
        # multilingual model's job); halves its work, the slow part on a 4 GB GPU.
        cands = [(cls, w) for cls, ws in DIGIT_CANDIDATES[lang].items() if cls == "undo" or cls in CODE_DIGITS
                 for w in (ws[:1] if cpu_fast and lang == "hi" else ws)
                 if not native_only or not any(w in v for v in _ENGLISH_IN_HINDI)]
        start = [tok.sot_prev] + tok.encode(DIGIT_PROMPT[lang]) + tok.sot_sequence + [tok.no_timestamps]
        token_lists = [tok.encode(" " + w) + [tok.eot] for _, w in cands]
        results = []
        for i in range(0, len(cands), max(1, chunk)):
            part = token_lists[i:i + max(1, chunk)]
            batch = ctranslate2.StorageView.from_array(np.ascontiguousarray(np.repeat(enc, len(part), axis=0)))
            results += m.model.align(batch, start, part, n_frames)
        for (cls, w), res in zip(cands, results):
            probs = [max(float(p), 1e-9) for p in res.text_token_probs] or [1e-9]
            lp = float(np.sum(np.log(probs)))
            if cls not in best or lp > best[cls][0]:
                best[cls] = (lp, f"{lang}:{w}")
    return best


def score_digits(speech: np.ndarray, lang: str) -> dict:
    """The exam-code digit in one press: {digit: 0-9 | "undo" | None, digit_p, digit_word, digit_top}."""
    # (model, candidate scripts, weight). Measured on 192 fixed clips (eval/digit_lab: 2 Hindi + 2
    # English Piper voices at 3 speeds, the Windows Indian-English voices Heera / Ravi, "गलत"):
    # with the digit-list hint and an equal mix, 175 right (91%); the multilingual model alone 165,
    # the Hindi model alone 141. No per-digit bias: fitted ones did not help on a held-out voice.
    models = []
    big = _state.answer_model or _state.model
    # On a CPU: Whisper small, one Hindi spelling per digit and a shorter encoder memory (CPU image,
    # 22 Hindi clips: turbo 7.2 s a digit, small 3.7 s, this 1.4 s, same accuracy). DIGIT_MODEL=turbo
    # keeps the GPU settings on a CPU.
    cpu_fast = (_state.answer_device != "cuda" and _state.model is not None
                and os.environ.get("DIGIT_MODEL", "auto").strip().lower() != "turbo")
    if cpu_fast:
        big = _state.model
    hindi = _state.hindi_model if lang == "hi" else None
    # Koyal cannot score a fixed list of words, so with Koyal as the Hindi ear the command ear
    # (Whisper small, already loaded) gives the Hindi second opinion. DIGIT_SECOND=off: big alone.
    if (hindi is None and lang == "hi" and _state.koyal and _state.model is not None and _state.model is not big
            and os.environ.get("DIGIT_SECOND", "auto").strip().lower() != "off"):
        hindi = _state.model
    if big is not None:
        models.append((big, ("hi", "en"), 0.5 if hindi is not None else 1.0))   # hears both languages
    if hindi is not None:
        models.append((hindi, ("hi",), 0.5))                                     # Hindi script only
    if not models:
        raise RuntimeError("asr_loading")
    classes = list(CODE_DIGITS) + ["undo"]
    post = np.zeros(len(classes))
    detail = []
    # Both models score at the same time (separate models on one GPU: ctranslate2 frees the GIL).
    def one(item):
        m, langs, _w = item
        t0 = time.perf_counter()
        sc = _class_scores(m, speech, langs, DIGIT_BATCH["hindi" if m is hindi else "big"], native_only=m is hindi,
                           cpu_fast=cpu_fast and m is big)
        return sc, int((time.perf_counter() - t0) * 1000)
    from concurrent.futures import ThreadPoolExecutor
    try:
        with ThreadPoolExecutor(max_workers=len(models)) as ex:
            outs = list(ex.map(one, models))
    except RuntimeError as exc:          # both at once did not fit the GPU: one after the other
        if "out of memory" not in str(exc):
            raise
        log.warning("digits: GPU memory full, scoring the models one after the other")
        outs = [one(item) for item in models]
    timing = [ms for _, ms in outs]
    posts = []
    for (m, langs, weight), (sc, _ms) in zip(models, outs):
        lps = np.array([sc[c][0] for c in classes])
        e = np.exp(lps - lps.max())
        posts.append((m, weight, e / e.sum(), sc))
    for _m, weight, pm, _sc in posts:
        post += weight * pm
    # every model's own class scores (+ its best candidate per class), for the lab report
    for m, _w, _pm, msc in posts:
        detail.append({"model": "hindi" if m is hindi else "big",
                       **{str(c): round(msc[c][0], 3) for c in classes},
                       "best": {str(c): msc[c][1] for c in classes}})
    post /= post.sum()
    order = np.argsort(-post)
    win = classes[int(order[0])]
    p = float(post[order[0]])
    clear = p >= DIGIT_MIN_P
    word = ("गलत" if lang == "hi" else "galat") if win == "undo" else DIGIT_WORD[lang][win]
    return {"digit": win if clear else None, "digit_p": round(p, 3), "digit_word": word if clear else "",
            "digit_top": [[str(classes[int(i)]), round(float(post[i]), 3)] for i in order[:3]], "digit_scores": detail,
            "digit_ms": timing}



# ---- model loading (background) ----------------------------------------------

class _State:
    model = None                   # the fast ear: replies, commands, the command double-check
    name = os.environ.get("ASR_MODEL", "small")
    source: str | None = None      # resolved path, or the name faster-whisper downloads
    answer_model = None            # the accurate ear for her answers (falls back to `model`)
    answer_name: str | None = None
    answer_error: str | None = None
    answer_device = "cpu"
    hindi_model = None             # Whisper Hindi specialist (vasista22), GPU only by default
    hindi_name: str | None = None
    hindi_error: str | None = None
    koyal = False                  # Hindi answers use Koyal instead of the Whisper Hindi model
    lane_model = None              # ASR_HINGLISH_MODEL=<a Whisper model>: the Whisper lane for Hindi-paper
    lane_name: str | None = None   # answers the router sends away from Koyal (default: the answer model)
    lane_error: str | None = None
    device = "cpu"                 # where the models actually run: "cuda" or "cpu"
    loading = False
    error: str | None = None


_state = _State()
_load_lock = threading.Lock()
# One Whisper decode at a time: the CPU (or the 4 GB GPU) is the bottleneck. Re-entrant, because a
# Whisper answer holds it for its whole pass and its decodes take it again inside (run_once).
_run_lock = threading.RLock()
# Koyal's Hindi answers do not wait in that queue (4 Dec, one laptop for a room): Koyal has its own
# lock (koyal_sherpa / the worker), and the answer takes _run_lock only around the Whisper steps it
# may need (language ID, the English lane, English words, the command double-check). With 20
# students sending at once, a Hindi answer no longer waits behind other students' Whisper jobs.
KOYAL_PARALLEL = os.environ.get("ASR_KOYAL_PARALLEL", "1").strip().lower() not in ("0", "off", "false", "no")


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
    """Hindi answers. Default is Koyal 120M. Set ASR_HINDI_MODEL to the Whisper name to keep
    vasista22, or to none to leave Hindi answers on the English answer model.

    Koyal is used only for Hindi answers, never for English, maths, replies or the exam code.
    It loads on the CPU when there is no NVIDIA GPU. If Koyal cannot be loaded, the Whisper
    Hindi model is tried (GPU only, unless ASR_HINDI_ON_CPU=1).
    """
    name = os.environ.get("ASR_HINDI_MODEL", "koyal").strip()
    if not name or name.lower() == "none":
        return
    if koyal_ear.enabled(name):
        if _load_koyal():
            _load_lane()
            return
        log.warning("Koyal unavailable (%s); trying the Whisper Hindi model", _state.hindi_error)
        name = "hindi-large-v2-vasista22"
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


def _load_koyal() -> bool:
    """True when Koyal is the Hindi ear. A failure is recorded and the caller may fall back."""
    prefer_cuda = cuda_available() and os.environ.get("ASR_DEVICE", "auto").lower() in ("auto", "cuda", "gpu")
    t0 = time.perf_counter()
    try:
        dev = koyal_ear.load(prefer_cuda)
    except Exception as exc:
        _state.koyal = False
        _state.hindi_error = f"{type(exc).__name__}: {exc}"
        log.warning("Koyal failed to load: %s", exc)
        return False
    _state.koyal = True
    _state.hindi_model = None
    _state.hindi_name = "koyal-hi-120m"
    _state.hindi_error = None
    log.info("Hindi ASR ready: koyal on %s in %.1fs", dev, time.perf_counter() - t0)
    return True


def _load_lane() -> None:
    """The Whisper lane for Hindi-paper answers with English in them (server/langroute.py).
    ASR_HINGLISH_MODEL=answer (default) uses the answer model already loaded: no extra memory.
    Any other value is a Whisper model name (hindi-large-v2-vasista22), loaded here like the Hindi
    model (GPU only unless ASR_HINDI_ON_CPU=1); if it cannot be loaded, the answer model is used."""
    name = langroute.lane_name()
    if not langroute.enabled() or name.lower() in ("answer", "turbo", "same"):
        return
    on_cpu_ok = os.environ.get("ASR_HINDI_ON_CPU", "").strip() == "1"
    if not (cuda_available() and os.environ.get("ASR_DEVICE", "auto").lower() in ("auto", "cuda", "gpu")) and not on_cpu_ok:
        _state.lane_error = "skipped: no GPU (the Whisper lane uses the answer model)"
        return
    try:
        source = resolve_model(name)
        src = Path(source)
        if not src.is_dir():
            raise FileNotFoundError(f"Whisper lane model {name!r} not found in {models_dir()}")
        if not (src / "tokenizer.json").is_file():          # same tokenizer as Whisper small (see load_hindi)
            small_tok = Path(resolve_model(_state.name)) / "tokenizer.json"
            if small_tok.is_file():
                shutil.copyfile(small_tok, src / "tokenizer.json")
        t0 = time.perf_counter()
        _state.lane_model, dev = open_model(source)
        _state.lane_name = name
        log.info("Whisper lane ready: %s on %s in %.1fs", source, dev, time.perf_counter() - t0)
    except Exception as exc:
        _state.lane_error = f"{type(exc).__name__}: {exc}"
        log.warning("Whisper lane %s not loaded (%s); routed answers use the answer model", name, exc)


def start_loading() -> None:
    _state.loading = True     # set before the thread starts so health never says "idle"
    threading.Thread(target=load, name="asr-load", daemon=True).start()


def status() -> dict:
    return {"ready": _state.model is not None, "model": _state.name,
            "loading": _state.loading, "error": _state.error, "device": _state.device, "answer_device": _state.answer_device,
            "answer_model": _state.answer_name if _state.answer_model is not None else _state.name,
            "answer_error": _state.answer_error,
            "hindi_model": _state.hindi_name if (_state.hindi_model is not None or _state.koyal) else None,
            "hindi_error": _state.hindi_error,
            # Koyal's device: "cpu" on a GPU laptop after a stalled GPU (koyal_ear.WORKER_WAIT_S)
            "hindi_device": koyal_ear.device() if _state.koyal else None,
            # the language router on Hindi papers (server/langroute.py): Koyal or, when Koyal is not
            # installed, the Whisper model that hears Hindi answers
            "lang_router": langroute.mode() if _state.model is not None else None,
            "lang_router_ear": ("koyal" if _state.koyal else "whisper") if _state.model is not None else None,
            # English words of Hinglish answers from the Whisper lane (server/hinglish.py)
            "english_words": langroute.words_setting() if _state.koyal and langroute.enabled() else None,
            "paper_words": "on" if paperwords_on() else "off",
            # Koyal listens for the paper's words (KOYAL_HOTWORDS; FIXIT turns it off without a rebuild)
            "paper_hotwords": ("on" if koyal_ear.koyal_sherpa.HOTWORDS and paperwords_on() else "off")
            if _state.koyal else None,
            "hinglish_model": (_state.lane_name if _state.lane_model is not None else (_state.answer_name or _state.name))
            if _state.koyal and langroute.enabled() else None}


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


def words_follow(words: list[dict], text: str, swaps=()) -> list[dict]:
    """The word list for `text` after the Hinglish merge replaced some of Koyal's words (Koyal's
    "फ़ोटोसिंथिस" -> turbo's "Photosynthesis"). A changed word is not marked unsure (both ears agreed on
    its sound). Same number of words: each takes the new spelling. Otherwise the merge's `swaps`
    [(koyal words, whisper words, _), ...] say which run became how many words ("दिसिंग" -> "this
    thing", real interviews 4 Dec): the new words share the run's time span. Anything that does not
    then spell `text` exactly gives [], so no stale word can come back: no unsure marks and no timing
    guard for this answer."""
    toks = text.split()
    if not words:
        return []
    if len(toks) == len(words):
        return [w if w["w"] == t else {**w, "w": t, "p": 1.0} for w, t in zip(words, toks)]
    core = [(hinglish._split(w["w"]) or [("", w["w"], "")])[0][1] for w in words]
    out: list[tuple[dict, bool]] = []
    i = 0
    for k, w, *_ in swaps or ():
        ks, n = k.split(), len(w.split())
        j = next((j for j in range(i, len(words) - len(ks) + 1) if core[j:j + len(ks)] == ks), None)
        if j is None:
            return []
        out += [(x, False) for x in words[i:j]]
        a, b = words[j], words[j + len(ks) - 1]
        out += [({"w": "", "p": 1.0, "start": a["start"], "end": b["end"]}, True)] * n
        i = j + len(ks)
    out += [(x, False) for x in words[i:]]
    if len(out) != len(toks) or any(not new and x["w"] != t for (x, new), t in zip(out, toks)):
        return []
    return [{**x, "w": t} if new else x for (x, new), t in zip(out, toks)]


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
    if removed:                        # this clip has invented words: look for their lead-in
        kept, lead_in = _drop_invented_lead_in(kept, end)
        if lead_in:
            removed.insert(0, lead_in)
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


# Third rule of the timing guard. When a clip already has invented words (the rules above cut
# some), the invented sentence often STARTS a little earlier, near the end of her voice, with
# Whisper squeezing its first words into almost no time: "कलम एग्जाम खत्म | मुख्यमंत्री (4
# syllables in 0.04 s) ने (0.02 s) कहा (0 s) कि (0 s) प्रधानमंत्री | नरेन्द्र मोदी के नेतृत्व
# में…" (GPU e2e h_/l_, voice end 1.94 s, the lead-in starts at 1.77 s). Nobody says a syllable
# in under 30 ms (no real word in ~500 measured on our exam audio did). So, from the first such
# impossibly fast word near her voice end, everything to the end is removed, when at least two
# words of that run are impossibly fast. Never runs on a clip without invented words.
LEAD_IN_S_PER_SYLLABLE = 0.03
LEAD_IN_MIN_FAST = 2
LEAD_IN_WINDOW_S = 0.5     # the run must start within this much before her voice end (or after it)


def syllables(word: str) -> int:
    """Syllables in a word: Devanagari aksharas (consonants not killed by a virama, plus
    independent vowels), or Latin vowel groups; at least 1."""
    n = 0
    for i, c in enumerate(word):
        o = ord(c)
        if 0x0904 <= o <= 0x0914:
            n += 1
        elif (0x0915 <= o <= 0x0939 or 0x0958 <= o <= 0x095F) and not (i + 1 < len(word) and word[i + 1] == "्"):
            n += 1
    return max(1, n or len(re.findall(r"[aeiouy]+", word.lower())))


def _impossibly_fast(w: dict) -> bool:
    return (w["end"] - w["start"]) / syllables(w["w"]) < LEAD_IN_S_PER_SYLLABLE


def _drop_invented_lead_in(segs: list[dict], end: float) -> tuple[list[dict], str | None]:
    """Remove the squeezed lead-in of an invented sentence (see above). Returns (segments,
    removed text or None); segments are rebuilt as drop_late_words does."""
    flat = [w for s in segs for w in (s.get("words") or [])]
    k = next((i for i, w in enumerate(flat) if w["start"] >= end - LEAD_IN_WINDOW_S and _impossibly_fast(w)), None)
    if k is None or sum(_impossibly_fast(w) for w in flat[k:]) < LEAD_IN_MIN_FAST:
        return segs, None
    run = flat[k:]
    cut = {id(w) for w in run}
    out = []
    for s in segs:
        words = s.get("words") or []
        head = [w for w in words if id(w) not in cut]
        if not words or len(head) == len(words):
            out.append(s)
        elif head:
            out.append({**s, "words": head, "text": " ".join(w["w"] for w in head)})
    return out, " ".join(w["w"] for w in run)


# Fourth rule, for a loud room: there "her voice end" is useless (a laptop's GPU fan kept the
# level up for all 18 s of a tester's practice clip, 30 Nov), so the rules above never fire, and
# "कलम मदद" came back as "कलम मदद प्रधानमंत्री नरेन्द्र मोदी इस महीने की उनतीस तारीख को": nine
# words in 0.38 s, six of them zero seconds long. A trailing run of 5+ words, every one faster
# than 60 ms a syllable, with 3+ of zero length, is removed wherever her voice seems to end.
NOISY_SQUEEZE_MIN_WORDS = 5
NOISY_SQUEEZE_MIN_ZERO = 3
NOISY_SQUEEZE_S_PER_SYLLABLE = 0.06


def drop_noisy_squeeze(segs: list[dict]) -> tuple[list[dict], str | None]:
    """The fourth timing rule (see above). Returns (segments, removed text or None)."""
    flat = [w for s in segs for w in (s.get("words") or [])]
    run = 0
    while run < len(flat):
        w = flat[len(flat) - 1 - run]
        if (w["end"] - w["start"]) / syllables(w["w"]) >= NOISY_SQUEEZE_S_PER_SYLLABLE:
            break
        run += 1
    tail = flat[len(flat) - run:] if run else []
    if run < NOISY_SQUEEZE_MIN_WORDS or sum(1 for w in tail if w["end"] - w["start"] < 0.005) < NOISY_SQUEEZE_MIN_ZERO:
        return segs, None
    cut = {id(w) for w in tail}
    out = []
    for s in segs:
        words = s.get("words") or []
        head = [w for w in words if id(w) not in cut]
        if not words or len(head) == len(words):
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
# A lone "समाप्त" ("ended", from "समाचार समाप्त") opens it too: "मानव हृदय में चार कक्ष होते
# हैं समाप्त | प्रादेशिक समाचार आप आकाशवाणी रांची से…" (GPU e2e, noisy room, 2026-11-28). It is
# cut only right after a finished sentence (है/हैं/था…), where no answer goes on with
# "समाप्त"; a real "…1918 में समाप्त" stays even when a bulletin follows.
_CLOSING_LEAD = "समाप्त"
_SENTENCE_END = {"है", "हैं", "था", "थे", "थी", "थीं", "हूँ", "हूं", "हो"}


def _is_bulletin_lead(word: dict, prev: dict | None = None) -> bool:
    """Is `word` (the word right before a newsreader phrase) part of it? `prev` = the word before."""
    n = normalize(word["w"])
    if n == _BULLETIN_LEAD:
        return True
    return n == _CLOSING_LEAD and prev is not None and normalize(prev["w"]) in _SENTENCE_END


def strip_bulletin(segs: list[dict]) -> tuple[list[dict], list[str]]:
    """Remove newsreader hallucinations. From the first word of such a phrase to the end of
    its segment is invented (it fills the silence after she stops), so that part is cut;
    a segment that is only newsreader text is dropped. A lone "शून्य" right before the
    phrase (same segment, or the last word of the segment before) is cut with it, and so
    is a lone "समाप्त" there when it follows a finished sentence ("…होते हैं समाप्त").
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
        before = words[cut - 2] if cut > 1 else (kept[-1]["words"][-1] if kept and kept[-1].get("words") else None)
        if cut > 0 and _is_bulletin_lead(words[cut - 1], before):
            cut -= 1                       # "... हैं शून्य इसी के साथ ..." -> "... हैं"
        lead = None
        pw = kept[-1].get("words") if kept else None
        # the word before that lead: in the same segment, or ending the one before it (the model
        # sometimes gives the lone "समाप्त" a segment of its own: "…होते हैं" | "समाप्त" | "प्रादेशिक…")
        pw_before = (pw[-2] if pw and len(pw) > 1 else
                     (kept[-2]["words"][-1] if len(kept) > 1 and kept[-2].get("words") else None))
        if cut == 0 and pw and _is_bulletin_lead(pw[-1], pw_before):
            # the phrase opens this segment and the segment before ends in the lone शून्य/समाप्त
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


# The same habit, cut short: when her clip ends in a breath or room noise rather than silence,
# the Hindi specialist adds ONE word after her finished sentence and stretches it over that
# noise: "…अभिमानी होते हैं। समाप्त" / "शून्य" / "स्प्ब" (a real FLEURS recording, e2e strict
# run 2026-11-30). Over all 1,047 Hindi answer decodes saved so far, a lone last word after a
# finished sentence came 12 times: the 11 invented ones lasted 0.98-1.02 s at p 0.76-0.81, the
# one real one ("…खत्म हो गया") 0.08 s at p 0.75. So such a word is cut only when it is both
# stretched and unsure; her own short last word, or any word she said clearly, stays.
STRAY_TAIL_MIN_S = 0.6
STRAY_TAIL_MAX_P = 0.85


def strip_stray_tail(segs: list[dict]) -> tuple[list[dict], str | None]:
    """Cut a lone invented last word that follows a finished sentence (see above).
    Returns (segments, the removed word or None)."""
    if not segs or not segs[-1].get("words"):
        return segs, None
    words = segs[-1]["words"]
    last = words[-1]
    prev = words[-2] if len(words) > 1 else (segs[-2]["words"][-1] if len(segs) > 1 and segs[-2].get("words") else None)
    if prev is None:
        return segs, None
    finished = prev["w"].rstrip().endswith(("।", "॥", ".", "?", "!")) or normalize(prev["w"]) in _SENTENCE_END
    stretched = last["end"] - last["start"] >= STRAY_TAIL_MIN_S
    if not (finished and stretched and last["p"] < STRAY_TAIL_MAX_P):
        return segs, None
    head = words[:-1]
    kept = segs[:-1] + ([{**segs[-1], "words": head, "text": " ".join(w["w"] for w in head)}] if head else [])
    return kept, last["w"]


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


def first_sentence(text: str) -> str:
    """The first sentence of a transcript, with its own end mark ("कलम, अगला सवाल। कलम, ..." ->
    "कलम, अगला सवाल।"). A comma does not end a sentence."""
    m = re.search(r"[।॥.?!]", text or "")
    return (text[: m.end()] if m else (text or "")).strip()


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

def _digit_model():
    """(model, cpu_fast) for the exam code: turbo on a GPU, Whisper small on a CPU (see score_digits)."""
    big = _state.answer_model or _state.model
    cpu_fast = (_state.answer_device != "cuda" and _state.model is not None
                and os.environ.get("DIGIT_MODEL", "auto").strip().lower() != "turbo")
    return (_state.model if cpu_fast else big), cpu_fast


def score_code(speech: np.ndarray, lang: str, codes) -> dict:
    """The whole exam code said in one go: {text, code, code_p, code_scores, code_ms}.

    Two looks at one encoding of the clip: a free transcript with the digit words as the hint
    (the app reads the digits out of it), and, closed-vocabulary, how well each code that EXISTS on
    this laptop explains the clip (its digits as Hindi words and as English words). The app opens a
    paper only when the two agree; anything else falls back to one digit per press."""
    import ctranslate2
    from faster_whisper.audio import pad_or_trim
    t0 = time.perf_counter()
    m, cpu_fast = _digit_model()
    if m is None:
        raise RuntimeError("asr_loading")
    feats = m.feature_extractor(speech)
    n_frames = min(int(feats.shape[-1]) - 1, 3000)
    mel = np.ascontiguousarray(np.expand_dims(pad_or_trim(feats[:, :3000]), 0))
    enc = np.array(m.model.encode(ctranslate2.StorageView.from_array(mel), to_cpu=True))
    # Two transcripts, one per language: told to expect Hindi, Whisper small writes "four seven"
    # as garbled Devanagari (CPU image: every English-voice code fell back), and the other way round.
    texts = {}
    for kind in ((lang, "en" if lang == "hi" else "hi")):
        tok = _tokenizer(m, kind)
        start = [tok.sot_prev] + tok.encode(DIGIT_PROMPT[kind]) + tok.sot_sequence + [tok.no_timestamps]
        res = m.model.generate(ctranslate2.StorageView.from_array(enc), [start], beam_size=2 if cpu_fast else 5,
                               max_length=len(start) + 36, suppress_blank=True)     # counts the hint too; 6 digit words fit
        texts[kind] = tok.decode([t for t in res[0].sequences_ids[0] if t < tok.eot]).strip()
    text = texts[lang]
    codes = sorted({c for c in (codes or []) if isinstance(c, str) and len(c) == 6 and c.isdigit()})
    scores: dict = {}
    for kind in ("hi", "en"):
        if not codes:
            break
        t = _tokenizer(m, kind)
        st = [t.sot_prev] + t.encode(DIGIT_PROMPT[kind]) + t.sot_sequence + [t.no_timestamps]
        sep = ", " if kind == "en" else " "
        lists = [t.encode(" " + sep.join(DIGIT_WORD[kind][int(d)] for d in c)) + [t.eot] for c in codes]
        out = []
        for i in range(0, len(lists), 4):
            part = lists[i:i + 4]
            batch = ctranslate2.StorageView.from_array(np.ascontiguousarray(np.repeat(enc, len(part), axis=0)))
            out += m.model.align(batch, st, part, n_frames)
        for c, r in zip(codes, out):
            lp = float(np.sum(np.log([max(float(p), 1e-9) for p in r.text_token_probs] or [1e-9])))
            scores[c] = max(scores.get(c, -1e9), lp)
    best, p = None, 0.0
    if scores:
        cs = list(scores)
        v = np.array([scores[c] for c in cs])
        e = np.exp(v - v.max())
        e /= e.sum()
        best, p = cs[int(np.argmax(e))], float(e.max())
    return {"text": text, "texts": texts, "code": best, "code_p": round(p, 3),
            "code_scores": {c: round(v, 2) for c, v in scores.items()},
            "code_ms": int((time.perf_counter() - t0) * 1000)}


def score_phrases(speech: np.ndarray, lang: str, phrases) -> dict:
    """Closed-vocabulary check of a short clip that may be a Kalam command lost in loud noise.

    phrases = [[text, lang], ...] (the app's command list). The clip is encoded once by the answer
    model (it hears Hindi and English); then a free decode in `lang`, and log P(text | audio) for every
    phrase AND for that free decode (ctranslate2 align), each also as a mean per token, so long and
    short phrases compare fairly and a phrase can be compared with "whatever she really said".
    The app asks her "did you say ...?" only when one command clearly wins and fits nearly as well as
    the free decode: on the 5 dB babble clips of 30 Nov the garbled "कलम, अगला सवाल" (heard as
    "कलम और ग्लास दबाएं") scored next at p 0.95-1.00, and her answers fitted the commands far worse."""
    import ctranslate2
    from faster_whisper.audio import pad_or_trim
    t0 = time.perf_counter()
    m = _state.answer_model or _state.model
    if m is None:
        raise RuntimeError("asr_loading")
    feats = m.feature_extractor(speech)
    n_frames = min(int(feats.shape[-1]) - 1, 3000)
    mel = np.ascontiguousarray(np.expand_dims(pad_or_trim(feats[:, :3000]), 0))
    enc = np.array(m.model.encode(ctranslate2.StorageView.from_array(mel), to_cpu=True))   # the whole memory
    tok = _tokenizer(m, lang)
    start = list(tok.sot_sequence) + [tok.no_timestamps]
    res = m.model.generate(ctranslate2.StorageView.from_array(enc), [start], beam_size=5, max_length=120,
                           suppress_blank=True)
    free_ids = [t for t in res[0].sequences_ids[0] if t < tok.eot]
    free = tok.decode(free_ids).strip()
    items = []
    for i, ph in enumerate((phrases or [])[:40]):
        text, plang = (ph if isinstance(ph, (list, tuple)) and len(ph) == 2 else (ph, lang))
        if isinstance(text, str) and text.strip():
            items.append((i, text.strip()[:80], plang if plang in LANGS else lang))
    results: dict = {}
    for L in LANGS:
        grp = [(i, t) for i, t, l in items if l == L]
        with_free = L == lang and free_ids
        if not grp and not with_free:
            continue
        tk = _tokenizer(m, L)
        st = list(tk.sot_sequence) + [tk.no_timestamps]
        lists = [tk.encode(" " + t) + [tk.eot] for _, t in grp] + ([free_ids + [tk.eot]] if with_free else [])
        ids = [i for i, _ in grp] + ([-1] if with_free else [])
        out = []
        for j in range(0, len(lists), 6):
            part = lists[j:j + 6]
            batch = ctranslate2.StorageView.from_array(np.ascontiguousarray(np.repeat(enc, len(part), axis=0)))
            out += m.model.align(batch, st, part, n_frames)
        for i, lst, r in zip(ids, lists, out):
            lp = float(np.sum(np.log([max(float(p), 1e-9) for p in r.text_token_probs] or [1e-9])))
            results[i] = (lp, lp / max(1, len(lst)))
    return {"text": free, "free_per_tok": round(results[-1][1], 3) if -1 in results else None,
            "phrase_scores": [[i, round(results[i][0], 3), round(results[i][1], 3)] for i, _, _ in items if i in results],
            "cmd_ms": int((time.perf_counter() - t0) * 1000)}


FIX_MAX_CANDIDATES = 60
FIX_BATCH = 2          # the 1.5B Hindi decoder shares a 4 GB laptop GPU with two other models (8 ran out of memory)
FIX_ORIG_TOP = 12      # candidates also scored against her original line
FIX_MIN_P = 0.85       # below this share of the candidates' probability, no change: she says it again
# Two ears must not disagree. When the app's own ear heard her reply (`said`) name the same wrong
# word and one right word that sounds different from it, and the scored winner sounds different
# from that right word, her line is not changed: she says it again. 5 Dec e2e real voices:
# "वाला नहीं वाले", heard as "वाले" by the app, was changed to "वाल". 97-line bench: wrong changes
# 22 -> 19, right fixes 31 -> 31. As a head start instead (3.0 log prob for the app's word) it fixed
# "असभ्य" on real voices but made new wrong changes on the bench (the app's word was right only 8
# of 15 times there: "किसी" heard "किसे"), so the app's ear may only stop a change.
FIX_EARS_VETO = os.environ.get("ASR_FIX_EARS_VETO", "1") != "0"
# A right word the app's ear split ("अंतर परस्थर") stops only a winner that sounds nothing like it:
# 5 Dec e2e real voices, "अंतपरस्पर" was changed to "सैंट्रोस्फीअर" (bench: one more wrong stopped).
FIX_SPLIT_FAR = 0.5
# The winner must not leave out sounds the ears heard in her right word (_leaves_out): cut short,
# a consonant dropped, or consonants changed when both ears heard the same word on both sides.
# 5 Dec, 97-line bench: wrong changes 19 -> 14, right fixes 31 -> 31; real voices: "अशब्द" -> "असब"
# and "अंतपरस्पर" -> "अंतरपरस्तर" / "अंतरपरस्" stopped, every right fix still goes through.
FIX_SOUND_CHECK = os.environ.get("ASR_FIX_SOUND_CHECK", "1") != "0"


def _encode(m, speech: np.ndarray):
    import ctranslate2
    from faster_whisper.audio import pad_or_trim
    feats = m.feature_extractor(speech)
    n_frames = min(int(feats.shape[-1]) - 1, 3000)
    mel = np.ascontiguousarray(np.expand_dims(pad_or_trim(feats[:, :3000]), 0))
    return np.array(m.model.encode(ctranslate2.StorageView.from_array(mel), to_cpu=True)), n_frames


def _align_logp(m, enc, n_frames: int, start: list, lists: list) -> list[float]:
    """log P(tokens | audio) for each token list (ctranslate2 align), a few at a time."""
    import ctranslate2
    out = []
    for j in range(0, len(lists), FIX_BATCH):
        part = lists[j:j + FIX_BATCH]
        batch = ctranslate2.StorageView.from_array(np.ascontiguousarray(np.repeat(enc, len(part), axis=0)))
        for r in m.model.align(batch, start, part, n_frames):
            out.append(float(np.sum(np.log([max(float(p), 1e-9) for p in r.text_token_probs] or [1e-9]))))
    return out


def _said_right_word(said: str, line: str, i: int, wrong: str) -> tuple[str, bool]:
    """(right word, split) in the app's own hearing of her reply, when it names the same wrong word
    of her line and a right word that sounds different from what it heard as the wrong word ("शेरो
    नहीं शेरो" tells the two apart not at all). "है", "लिखो" after it do not count. split: the ear
    heard it as 2-3 words ("अंतर परस्थर"), joined here. It can only stop a change, never make one
    (score_fix: a single word only if it is a dictionary word). ("", False) when there is none."""
    from . import lexicon, wordfix
    sp = wordfix.split_fix(said or "")
    if sp is None:
        return "", False
    after = [t for t in sp[2] if t.strip(".,;:!?।॥") and t.lower() not in wordfix._SKIP_AFTER]
    if not after or len(after) > 3:
        return "", False
    for x, _, y in wordfix.fix_options(said):
        if wordfix.locate(x, line) != i:
            continue
        y = lexicon.norm(y or after[0]) if len(after) == 1 else lexicon.norm("".join(after))
        x = lexicon.norm(x)
        if not y or y == wrong or _veto_key(x) == _veto_key(y):
            return "", False
        return y, len(after) > 1
    return "", False


def _sounds_far(a: str, b: str) -> bool:
    """Half the sound key or more differs: "अंतरपरस्थर" vs "सैंट्रोस्फीअर" (far), not vs "अंतरपरस्पर"."""
    from . import lexicon
    ka, kb = _veto_key(a), _veto_key(b)
    return lexicon._char_dist(ka, kb) / max(len(ka), len(kb), 1) > FIX_SPLIT_FAR


def _veto_key(w: str) -> str:
    """wordfix.sound_group with व and ब as one sound: Koyal hears "वाले" as "बाले"."""
    from . import wordfix
    return (wordfix.sound_group(w) or w).replace("v", "b")


def _ear_sides(text: str) -> tuple[str, str, int] | None:
    """(wrong, right, n) as one ear heard her correction: the right word after "नहीं" (2-3 words
    joined, "है" and "लिखो" left out) and as many words before it, joined. None if there is none."""
    from . import lexicon, wordfix
    sp = wordfix.split_fix(text or "")
    if sp is None:
        return None
    after = [t for t in sp[2] if t.strip(".,;:!?।॥")]
    if not after or len(after) > 3 or len(sp[0]) < len(after):
        return None
    return lexicon.norm("".join(sp[0][-len(after):])), lexicon.norm("".join(after)), len(after)


def _consonants(w: str) -> str:
    """Consonant skeleton without nasals, व and ब as one: "बाघ" BG, "उबलाने" BL, "शेरों" SR."""
    from . import lexicon
    return lexicon.sound_key(w).replace("V", "B").replace("N", "")


def _leaves_out(pick: str, wrong: str, heard: list[str]) -> str:
    """Does the winner leave out sounds the ears heard in her right word? `heard`: each ear's whole
    hearing of her reply (the fix ear's, the app's). Devanagari winners only.
      cut_off  an ear heard her right word, as one word, go on where the winner stops with a
               consonant ("असब्ध" -> not "असब", "जिननास्टिक्स" -> not "जिननास्टि"), or the winner is the
               wrong word cut short ("कशारी नहीं कशारी": "क्षारी" -> not "क्षार"). A vowel only does
               not count ("असभ्ये" for "असभ्य").
      dropped  every ear heard a consonant in her right word that the winner lacks ("उबलाने" -> not "उबाने")
      changed  every ear heard the same on both sides of "नहीं", so they cannot tell what she changed,
               and the winner has other consonants than both their hearing and her line's word
               ("बाग नहीं बाग" -> not "बाब"; "अंतपरस्पर" -> not "अंतरपरस्तर"; "तर्चत नहीं तर्चत" for
               "थलचट" may become "तलछट": the line's consonants). Vowels, nasals and aspiration may
               still change ("लोना" -> "लूना", "शेरो" -> "शेरों", "तल्चत" -> "तलछट").
    "" when none of these: the change goes ahead."""
    deva = lambda w: any("ऀ" <= ch <= "ॿ" for ch in w)
    if not deva(pick):
        return ""
    ears = [s for s in (_ear_sides(t) for t in heard) if s and deva(s[1])]
    if not ears:
        return ""
    kp, kw = _veto_key(pick), _veto_key(wrong)
    # her line's word cut down to its start, 2+ consonants gone ("प्रीक्रिश्चियन" -> not "प्रीक्र")
    if kw != kp and kw.startswith(kp) and len(_consonants(wrong)) - len(_consonants(pick)) >= 2:
        return "cut_off"
    for _, y, n in ears:
        ky = _veto_key(y)
        if n == 1 and ky != kp and ky.startswith(kp) and (
                any(c not in "aeiou" for c in ky[len(kp):]) or (kw != kp and kw.startswith(kp))):
            return "cut_off"
    cp = _consonants(pick)
    sub = lambda a, b: (lambda it: all(ch in it for ch in a))(iter(b))     # a inside b, in order
    if all(len(_consonants(y)) > len(cp) and sub(cp, _consonants(y)) for _, y, _ in ears):
        return "dropped"
    vowel_first = lambda w: bool(w) and "ऄ" <= w[0] <= "औ"     # अ आ इ ई उ ऊ ए ऐ ओ औ ऑ
    if vowel_first(wrong) and all(vowel_first(y) for _, y, _ in ears) and not vowel_first(pick):
        return "dropped"                                       # "अजबा नहीं अजबा": not "जुबा"
    if (all(x == y for x, y, _ in ears) and all(_consonants(y) != cp for _, y, _ in ears)
            and _consonants(wrong) != cp):
        return "changed"
    return ""


def score_fix(speech: np.ndarray, lang: str, line: str, orig: np.ndarray | None = None, avoid=(),
              said: str = "") -> dict:
    """"भाव नहीं भाप": fix one word of the line being read back (see wordfix.py).

    1. Her correction clip is encoded once (the Hindi model for Hindi, else the answer model) and
       decoded with 5 hypotheses: is it "<wrong> <नहीं / की जगह> <right>"?
    2. Which word of `line` she named: found by its letters (wordfix.locate); if the ear did not
       catch it, no fix (Kalam asks her again).
    3. The right word: what the ear heard, plus dictionary sound-alikes of the wrong word (never the
       wrong word itself). Each candidate is scored as "<wrong> नहीं <candidate>" against her clip,
       and the best FIX_ORIG_TOP also as her whole line with the candidate in place against her
       ORIGINAL recording of the line (`orig`), when the app sends it: two recordings of the same
       word, and the line's context ("पानी भाप बनकर", not "पानी भाग बनकर"). The two log
       probabilities add up; the best total wins.
    4. If the app's own hearing of her reply (`said`) names one other right word that sounds
       different from the winner, no change either (FIX_EARS_VETO): she says it again.
    Returns {text, fix: {i, from, to, p, gap, top, n} | None, fix_reason, fix_ms}."""
    from . import lexicon, wordfix
    t0 = time.perf_counter()
    hindi = lang == "hi" and _state.hindi_model is not None
    m = _state.hindi_model if hindi else (_state.answer_model or _state.model)
    if m is None:
        raise RuntimeError("asr_loading")
    enc, n_frames = _encode(m, speech)
    tok = _tokenizer(m, lang)
    start = list(tok.sot_sequence) + [tok.no_timestamps]
    import ctranslate2
    res = m.model.generate(ctranslate2.StorageView.from_array(enc), [start], beam_size=5, num_hypotheses=5,
                           max_length=60, suppress_blank=True)
    hyps = [tok.decode([t for t in ids if t < tok.eot]).strip() for ids in res[0].sequences_ids]
    out = {"text": hyps[0] if hyps else "", "fix": None, "fix_reason": None}

    def finish(reason=None):
        out["fix_reason"] = reason
        out["fix_ms"] = int((time.perf_counter() - t0) * 1000)
        return out

    # Only the ear's first hearing decides whether this IS a correction ("गलत नहीं है" is a yes
    # even if a lower guess reads "गलती नहीं है"); its other guesses only add candidates.
    opts = wordfix.fix_options(hyps[0]) if hyps else []
    if not opts:
        return finish("no_correction")
    words = str(line).split()
    # The wrong word must be heard, and found in her line by its letters (or, written in Latin
    # letters, by its sound). The ear may split it in two ("दाइना सोर"): the joined form is tried
    # first. (Guessing it from the audio alone fixed the wrong word: "जो" -> "जोर", 30 Nov.)
    # Otherwise Kalam asks again.
    top, i = None, None
    for o in opts:
        i = wordfix.locate(o[0], line)
        if i is not None:
            top = o
            break
    if i is None:
        return finish("word_not_in_line")
    marker = top[1]
    parsed = [top] + [p for p in (wordfix.parse_fix(h, strict=False) for h in hyps[1:]) if p]
    wrong = lexicon.norm(words[i])
    # Her first hearing's right word leads even when empty (a joined hearing that was no real
    # word): a fragment from a lower guess ("एडन" of "एडन बूप") must not take its place.
    heard = [top[2]] + [p[2] for p in parsed[1:] if p[2]]
    cands = wordfix.candidates(wrong, heard, FIX_MAX_CANDIDATES, avoid)
    if not cands:
        return finish("no_candidates")
    fix_sc = _align_logp(m, enc, n_frames, start, [tok.encode(f" {wrong} {marker} {c}") + [tok.eot] for c in cands])
    order = sorted(range(len(cands)), key=lambda k: -fix_sc[k])
    total = {k: fix_sc[k] for k in order}
    if orig is not None and len(orig) >= SAMPLE_RATE // 4:
        top = order[:FIX_ORIG_TOP]
        oenc, onf = _encode(m, orig)
        lines = []
        for k in top:
            w2 = list(words)
            w2[i] = wordfix.swap(words[i], cands[k])          # keep her punctuation around the word
            lines.append(tok.encode(" " + " ".join(w2)) + [tok.eot])
        orig_sc = _align_logp(m, oenc, onf, start, lines)
        total = {k: fix_sc[k] + o for k, o in zip(top, orig_sc)}
        out["orig_scored"] = len(top)
    ranked = sorted(total, key=lambda k: -total[k])
    vals = np.array([total[k] for k in ranked])
    probs = np.exp(vals - vals[0])
    probs /= probs.sum()
    # Spellings of one sound share their probability ("केल्शियम", "कैल्सियम", "कैल्शियम": the ear cannot
    # tell them apart, and splitting the vote between them left every real-voice "calcium" fix
    # unsure, 4 Dec). The sound with the most probability wins; then its usual spelling is written.
    groups: dict[str, list[int]] = {}
    mass: dict[str, float] = {}
    for k, pr in zip(ranked, probs):
        g = wordfix.sound_group(cands[k]) or cands[k]
        groups.setdefault(g, []).append(k)
        mass[g] = mass.get(g, 0.0) + float(pr)
    win = max(mass, key=lambda g: mass[g])
    best = cands.index(wordfix.best_spelling([cands[k] for k in groups[win]]))
    p = mass[win]
    others = [total[k] for k in ranked if (wordfix.sound_group(cands[k]) or cands[k]) != win]
    gap = float(max(total[k] for k in groups[win]) - others[0]) if others else 99.0
    pick = {"i": i, "from": wrong, "to": cands[best], "p": round(p, 3), "gap": round(gap, 2),
            "p_word": round(float(probs[0]), 3), "same_sound": [cands[k] for k in groups[win]][:5],
            "top": [[cands[k], round(total[k], 2)] for k in ranked[:5]], "n": len(cands)}
    if p < FIX_MIN_P:
        # Not clear enough to change her line: Kalam asks her to say it again (30 Nov: the wrong picks
        # scored 0.76-0.81, the right ones 0.86-1.0).
        out["fix_guess"] = pick
        return finish("unsure")
    app_y, split = _said_right_word(said, line, i, wrong) if FIX_EARS_VETO else ("", False)
    deva = lambda w: any("ऀ" <= ch <= "ॿ" for ch in w)     # Devanagari
    # one script only: "ownership" and "ओनर्शिप" cannot be told apart by sound_group
    # one heard word stops it only if it is a dictionary word ("असभ्ये" for "असभ्य" must not, 5 Dec
    # e2e); a split hearing only a winner that sounds nothing like it
    if (app_y and deva(app_y) == deva(cands[best]) and _veto_key(app_y) != _veto_key(cands[best])
            and (_sounds_far(app_y, cands[best]) if split else wordfix._real_word(app_y))):
        pick["app_heard"] = app_y
        out["fix_guess"] = pick
        return finish("ears_disagree")
    left_out = _leaves_out(cands[best], wrong, [hyps[0], said]) if FIX_SOUND_CHECK else ""
    if left_out:
        pick["left_out"] = left_out
        out["fix_guess"] = pick
        return finish("sound_left_out")
    out["fix"] = pick
    return finish()


def cut_loops(segs: list[dict]) -> tuple[list[dict], str]:
    """Maths dictation loops more than prose ("एक्स एक्स एक्स एक्स", or a whole formula twice).
    Cut a word said 3+ times in a row back to one, and a run of 3+ words that comes again right
    after itself back to one copy. Works on the joined words; the result is one segment."""
    words = [w for s in segs for w in s["words"]] if all(s["words"] for s in segs) else None
    toks = [w["w"] for w in words] if words else " ".join(s["text"].strip() for s in segs).split()
    num = {"शून्य": "0", "एक": "1", "दो": "2", "तीन": "3", "चार": "4", "पाँच": "5", "पांच": "5", "छह": "6",
           "सात": "7", "आठ": "8", "नौ": "9", "दस": "10"}     # "4" and "चार" in two copies of one loop
    norm = [num.get(t, t) for t in (re.sub(r"[।.,?!]", "", t) for t in toks)]
    keep = list(range(len(toks)))
    changed = True
    while changed:
        changed = False
        n = [norm[i] for i in keep]
        for size in range(max(1, len(n) // 2), 0, -1):          # longest repeat first
            for st in range(0, len(n) - 2 * size + 1):
                if n[st:st + size] == n[st + size:st + 2 * size] and (size >= 3 or (size == 1 and st + 2 < len(n) and n[st + 2] == n[st])):
                    # size 1: only a word said 3+ times; size 2: never (e.g. "x plus x plus" is fine)
                    run_end = st + size
                    while n[run_end:run_end + size] == n[st:st + size]:
                        run_end += size
                    keep = keep[:st + size] + keep[run_end:]
                    changed = True
                    break
            if changed:
                break
    if len(keep) == len(toks):
        return segs, ""
    cut = " ".join(toks[i] for i in range(len(toks)) if i not in set(keep))
    text = " ".join(toks[i] for i in keep)
    first = dict(segs[0])
    first["text"] = text
    first["words"] = [words[i] for i in keep] if words else []
    first["n_tokens"] = sum(max(1, s["n_tokens"]) for s in segs)
    return [first], cut


# Could this Koyal hearing be a Kalam command? Then the command double-check (a Whisper pass with
# the command vocabulary) is worth its time; for an ordinary answer it is not. Same idea as the
# app's lang.js mayBeCommand: at most 6 words, and a first word that sounds like "Kalam" (कलम, खलम,
# कलाम, पलम: consonants within one of K-L-M), or a command word anywhere ("अगला सवाल" said bare).
KOYAL_COMMAND_WORDS = {
    "सवाल", "सवार", "सभा", "सबाल", "सबाद", "सवाइ", "सबाइ", "अगला", "अगले", "पिछला", "पिछले", "नेक्स्ट", "दोबारा",
    "मदद", "हेल्प", "हटाओ", "हटा", "मिटाओ", "खत्म", "ख़त्म", "समाप्त", "लिखो", "रुको", "सुनो", "चलो", "पढ़ो", "पढ़",
    "सुनाओ", "टाइम", "समय", "बचा", "पैराग्राफ", "छोड़ो", "छोड़", "कहाँ", "धीरे", "तेज़", "तेज", "इंग्लिश", "हिंदी",
    "next", "previous", "help", "finish", "delete", "repeat", "question", "kalam", "likho", "ruko", "suno",
}


TONE_MIN = 0.9       # steady_tone: share of energy in one steady narrow peak (speech <= 0.77, beeps 1.0)


def steady_tone(speech: np.ndarray) -> bool:
    """A beep, whistle or hum, not speech: in nearly every loud frame one narrow frequency peak (5 bins,
    above ~94 Hz) holds the energy, at the same frequency. Pure tones and mains hum score 1.0; real
    speech at most 0.77 (418 FLEURS, 73 exam-style, 259 interview clips; speech pitch moves). Koyal,
    with the tail padding, wrote "पेड़ों पर" for a 2 s 440 Hz tone (test_stt_smoke, 3 Dec)."""
    frame, hop = 512, 256
    x = np.asarray(speech, dtype=np.float32).reshape(-1)
    if len(x) < frame * 4:
        return False
    win = np.hanning(frame).astype(np.float32)
    n = 1 + (len(x) - frame) // hop
    idx = np.arange(frame)[None, :] + hop * np.arange(n)[:, None]
    fr = x[idx] * win
    rms = np.sqrt(np.mean(fr ** 2, axis=1) + 1e-12)
    keep = 20 * np.log10(rms) > 20 * np.log10(rms.max() + 1e-12) - 30
    if keep.sum() < 4:
        return False
    p = np.abs(np.fft.rfft(fr[keep], axis=1)) ** 2
    p[:, :3] = 0                                    # below ~94 Hz: rumble, not a beep
    k = np.argmax(p, axis=1)
    cs = np.cumsum(np.pad(p, ((0, 0), (3, 3))), axis=1)
    rows = np.arange(len(k))
    share = (cs[rows, k + 6] - cs[rows, k + 1]) / (p.sum(axis=1) + 1e-12)     # bins k-2..k+2
    steady = float(np.mean(np.abs(k - np.bincount(k).argmax()) <= 1))
    return float(np.median(share)) * steady >= TONE_MIN


def paperwords_on() -> bool:
    """ASR_PAPER_WORDS: on (the default) | off. Hindi answers get the paper's / subject spelling of a
    word that sounds the same (server/paperwords.py)."""
    return os.environ.get("ASR_PAPER_WORDS", "on").strip().lower() not in ("off", "0", "no", "false")


# "तीनों कोणों" (all three angles) written "3 कोणों": shown digits, the maths ear writes the
# "all N" words as digits too (2 of 3 browser-mic clips of "तीनों कोणों का योग 180 डिग्री होता है",
# 2 Dec), and a read-back of "3" ("तीन") sounds almost like what she said. Teaching the maths prompt
# the "all" words cost other maths lines (bench 24/31 against 27/31, 7 Dec), so instead: only when
# a digit 2-10 stands before a plain word, Koyal hears the line too, and where Koyal wrote that
# number's "all" word before the same word, the "all" word goes back.
ALL_N = {2: ("दोनों", "दोनो"), 3: ("तीनों", "तीनो"), 4: ("चारों", "चारो"), 5: ("पाँचों", "पांचों", "पाँचो", "पांचो"),
         6: ("छहों", "छहो", "छओं"), 7: ("सातों", "सातो"), 8: ("आठों", "आठो"), 10: ("दसों", "दसो")}
# words a digit stands before in maths itself: letters, operators, units ("3 एक्स", "5 बराबर")
MATHS_WORDS = {
    "एक्स", "ऐक्स", "वाई", "बाई", "य", "ज़ेड", "जेड", "ए", "ऐ", "बी", "सी", "डी", "एफ", "एच", "एल", "एम", "एन", "पी",
    "क्यू", "आर", "एस", "टी", "वी", "प्लस", "माइनस", "गुणा", "गुणे", "भाग", "बटा", "बता", "बाय", "बराबर", "इक्वल",
    "इक्वल्स", "का", "की", "के", "डिग्री", "प्रतिशत", "घात", "वर्ग", "घन", "स्क्वेयर", "स्क्वायर", "क्यूब", "कोष्ठक",
    "दशमलव", "पाई", "थीटा", "से", "या", "और", "है", "हैं", "होता", "होती", "होते", "सेंटीमीटर", "मीटर", "रुपये",
}


def all_n_words(text: str, speech) -> dict:
    """{"text", "swaps", "index"} like paperwords.fix: each "3 कोणों" Koyal heard as "तीनों कोणों"
    gets its "all" word back. Nothing is asked of Koyal when no digit 2-10 stands before a plain word."""
    toks = hinglish._split(text)
    words = [w for _, w, _ in toks]
    swaps, index = [], []
    # the same word without its nasal mark ("तीनो भुजाओं", bench 7 Dec): its usual spelling
    for i, w in enumerate(words):
        for forms in ALL_N.values():
            if w in forms[1:]:
                swaps.append((w, forms[0], "all_n")); index.append(i); words[i] = forms[0]
    spots = [i for i in range(len(words) - 1)
             if words[i].isdigit() and int(words[i]) in ALL_N and hinglish.is_deva(words[i + 1])
             and words[i + 1] not in MATHS_WORDS and len(hinglish.sound_key(words[i + 1])) >= 2]
    heard: list[str] = []
    if spots and _state.koyal:
        try:
            heard = [w for _, w, _ in hinglish._split(koyal_ear.hear(speech)["text"])]
        except Exception as exc:      # noqa: BLE001  (no second opinion: her line stays as written)
            log.warning("all-N check: Koyal failed: %s", exc)
    for i in spots if heard else []:
        forms = ALL_N[int(words[i])]
        if any(heard[k] in forms and hinglish.similarity(heard[k + 1], words[i + 1]) >= 0.75
               for k in range(len(heard) - 1)):
            swaps.append((words[i], forms[0], "all_n"))
            index.append(i)
            words[i] = forms[0]
    if not swaps:
        return {"text": text, "swaps": [], "index": []}
    return {"text": " ".join(pre + w + post for (pre, _, post), w in zip(toks, words)), "swaps": swaps, "index": index}


def koyal_may_be_command(text: str) -> bool:
    from . import lexicon
    words = [w for w in (re.sub(r"[^\wऀ-ॿ]", "", t) for t in str(text or "").split()) if w]
    if not words or len(words) > 6:
        return False
    k = lexicon.sound_key(words[0]) if re.search(r"[ऀ-ॿ]", words[0]) else ""
    if k and 2 <= len(k) <= 4 and lexicon._char_dist(k, "KLM") <= 1:
        return True
    if any(lexicon.norm(w) in {lexicon.norm(c) for c in KOYAL_COMMAND_WORDS} or w.lower() in KOYAL_COMMAND_WORDS
           for w in words):
        return True
    # 1-3 words ending like a command's last word: "वाला मूमादद" was "कलम, मदद" (e2e r_, 3 Dec)
    last = lexicon.sound_key(words[-1]) if re.search(r"[ऀ-ॿ]", words[-1]) else ""
    return len(words) <= 3 and len(last) >= 2 and last in _command_ending_keys()


KOYAL_COMMAND_ENDINGS = ("मदद", "सवाल", "सबाल", "हटाओ", "सुनाओ", "ख़त्म", "दोबारा", "बचा", "पैराग्राफ")


@functools.lru_cache(maxsize=1)
def _command_ending_keys() -> frozenset:
    from . import lexicon
    return frozenset(k for k in (lexicon.sound_key(w) for w in KOYAL_COMMAND_ENDINGS) if len(k) >= 2)


def _out_of_memory(exc: BaseException) -> bool:
    """A GPU that ran out of memory, or was left broken by it ("invalid device ordinal" came right
    after an out-of-memory error, e2e 1 Dec): worth one more try, never a crash."""
    m = str(exc).lower()
    return "out of memory" in m or "cuda" in m or "cudaerror" in m


def _route_answer(speech: np.ndarray, koyal_text: str, hint: str | None = None, ear: str = "koyal") -> dict:
    """Should Koyal's hearing of this Hindi-paper answer stand? (server/langroute.py)
    `hint` = the question / key words the app sent (the paper's own terms do not count as English).
    `ear` = "whisper" when a Whisper model forced to Hindi heard it (Koyal not installed).
    Returns the router's decision plus ms (its own time: the text check, and for an answer that
    leaves Koyal the language ID that picks the lane's language). The language ID uses the
    quickest Whisper model loaded: turbo on a GPU, small on a CPU; if it fails, the lane writes Hindi."""
    t0 = time.perf_counter()
    sig = langroute.text_signal(koyal_text, hint)
    eq = langroute.english_question(hint)          # an English question: Hindi-looking words don't keep it on Koyal
    r = langroute.decide(sig, ear=ear, english_question=eq)
    if langroute.needs_lid(r) and koyal_may_be_command(koyal_text):
        # "कलम, कितना टाइम बचा" has an English word, but it is a command: it stays on Koyal and
        # the command double-check hears it (2 Dec GPU exams: the English lane wrote "Column, how
        # many times do you have?").
        r.update(lane="koyal", why="may_be_command")
    elif langroute.needs_lid(r):
        lm = _state.answer_model if (_state.answer_model is not None and _state.answer_device == "cuda") else _state.model
        try:
            with _run_lock:
                lid = langroute.detect(lm, speech)
            r = langroute.decide(sig, lid, ear=ear, english_question=eq)
        except Exception as exc:          # optional: the lane then decodes in the paper's language
            log.warning("STT route: language ID failed (%s)", exc)
    r.pop("check_lid", None)
    r["ms"] = int((time.perf_counter() - t0) * 1000)
    return r


def transcribe(data: bytes, lang: str = "hi", mode: str = "answer",
               prompt: str | None = None, echo: str | None = None, codes=None,
               math: bool = False, ear: str | None = None, math_prompt: bool = True,
               mprompt: str | None = None, phrases=None, line: str | None = None, orig: bytes | None = None,
               avoid: str | None = None, said: str | None = None) -> dict:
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
    # Maths papers decode with the maths prompt, never with the client's prompt: the app sends the
    # question ("हल कीजिए: x² + 2x = 8") and Whisper copied its symbols into her answer ("एक्स
    # बराबर दो" came back as "x²"; live e2e r_maths_paper, 2026-11-30). The question still serves
    # the echo check (judge) below.
    maths_decode = math and mode == "answer" and math_prompt
    if maths_decode:
        vocab = (mprompt or "").strip()[:MAX_PROMPT_CHARS] or MATH_PROMPT.get(lang)   # mprompt: math_bench experiments

    # Cut the quiet lead-in/tail first: empty audio is where Whisper invents words.
    speech = trim_silence(audio)
    if mode == "answer" and steady_tone(speech):
        log.info("STT dropped (tone): a steady beep / hum, not speech")
        return done(dropped=True, drop_reason="tone")

    if mode == "fix":          # "भाव नहीं भाप" while her line is read back: fix that one word
        orig_audio = None
        if orig:
            try:
                orig_audio = trim_silence(decode_wav(orig))
            except BadAudio:
                orig_audio = None
        with _run_lock:
            try:
                r = score_fix(speech, lang, line or "", orig_audio, [w for w in (avoid or "").split(",") if w.strip()],
                              said or "")
            except RuntimeError as exc:
                if not _out_of_memory(exc):
                    raise
                log.warning("STT fix: GPU out of memory; she is asked to say it again")
                r = {"text": "", "fix": None, "fix_reason": "busy", "fix_ms": 0}
        log.info("STT fix: %r -> %s (%s) ms=%s", r["text"], r["fix"] and (r["fix"]["from"], r["fix"]["to"], r["fix"]["p"]),
                 r["fix_reason"], r["fix_ms"])
        return done(dropped=False, drop_reason=None, **r)

    if mode == "cmd":          # a short clip that may be a command lost in noise: score the command phrases
        with _run_lock:
            r = score_phrases(speech, lang, phrases)
        log.info("STT cmd: free=%r phrases=%d ms=%s", r["text"], len(r["phrase_scores"]), r["cmd_ms"])
        return done(dropped=False, drop_reason=None, **r)

    if mode == "code":         # the whole exam code in one go (codes = the ones on this laptop)
        with _run_lock:
            r = score_code(speech, lang, codes)
        log.info("STT code: %r best=%s p=%.2f ms=%s", r["text"], r["code"], r["code_p"], r["code_ms"])
        return done(dropped=not r["text"], drop_reason=None if r["text"] else "no_code", **r)

    if mode == "digits":       # the exam code: pick one of the digits, never free text
        with _run_lock:
            r = score_digits(speech, lang)
        log.info("STT digits: %s p=%.2f top=%s ms=%s", r["digit"], r["digit_p"], r["digit_top"], r["digit_ms"])
        return done(text=r["digit_word"], dropped=r["digit"] is None, drop_reason=None if r["digit"] is not None else "unclear_digit",
                    **{k: v for k, v in r.items()})

    def run(initial_prompt, beam, m=None, **extra):
        # A 4 GB laptop GPU holds three models; a long hint (a paper's key words) or a fix just before
        # can run it out of memory, and that answer was lost (HTTP 500, e2e 1 Dec). Decode again
        # without the hint, then with a narrower search, rather than lose her words.
        try:
            return run_once(initial_prompt, beam, m, **extra)
        except RuntimeError as exc:
            if not _out_of_memory(exc):
                raise
            log.warning("STT: GPU out of memory (hint %d chars, beam %d): again without the hint",
                        len(initial_prompt or ""), beam)
            out["oom_retry"] = True
        try:
            return run_once(None, beam, m, **extra)
        except RuntimeError as exc:
            if not _out_of_memory(exc):
                raise
            log.warning("STT: GPU out of memory again: beam 1")
            return run_once(None, 1, m, **extra)

    def strip_invented(segs):
        """The newsreader text and a lone invented last word a Whisper Hindi model adds (see
        strip_bulletin): cut, and listed in out["hallucination_removed"]."""
        segs, cut = strip_bulletin(segs)
        segs, stray = strip_stray_tail(segs)
        if stray:
            cut = cut + [stray]
        if cut:
            out["hallucination_removed"] = out.get("hallucination_removed", []) + cut
            log.info("STT removed newsreader hallucination: %r", cut)
        return segs

    def run_once(initial_prompt, beam, m=None, **extra):
        if (m or model) is _state.hindi_model or (_state.lane_model is not None and (m or model) is _state.lane_model):
            # skip long silent stretches when the decoder starts inventing (needs word timestamps)
            extra["hallucination_silence_threshold"] = 1.0
        language = extra.pop("language", None) or lang
        if language == "auto":
            # The language router's English lane: Whisper picks the language itself. Forcing
            # language="en" on Hindi speech makes Whisper TRANSLATE it even with task="transcribe"
            # ("कलम, कितना टाइम बचा" -> "Column, how many times do you have?", 2 Dec GPU exams),
            # and forcing "hi" on an English sentence can loop ("प्रोसेस ब्रोसेस ब्रोसेस ...").
            language = None
        with _run_lock:          # Koyal's answers run outside the lock; their Whisper steps take it here
            return _decode(m, language, beam, initial_prompt, extra)

    def _decode(m, language, beam, initial_prompt, extra):
        segments, _info = (m or model).transcribe(
            speech,
            **extra,
            language=language,                 # forced (the paper's language) except on the router's lane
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
        if language is None:
            lane_heard["lang"] = getattr(_info, "language", None)
        return [{
            "text": s.text, "no_speech_prob": float(s.no_speech_prob),
            "avg_logprob": float(s.avg_logprob), "n_tokens": len(s.tokens),
            "words": [{"w": w.word.strip(), "p": round(float(w.probability), 3),
                       "start": round(float(w.start), 2), "end": round(float(w.end), 2)}
                      for w in (s.words or []) if w.word.strip()],
        } for s in segments]

    alt_text = None
    lane_heard: dict = {}          # the language Whisper picked on the router's lane (run_once)
    # Her answers go to the accurate model when it is loaded. On a GPU that model is also the
    # fastest (fewer decoder layers), so it does everything there; on the CPU replies and
    # commands stay on the small model, which is a few seconds quicker.
    big = _state.answer_model
    on_gpu = big is not None and _state.answer_device == "cuda"
    main_model = big if (big is not None and (on_gpu or mode == "answer")) else model
    # Hindi answers: Koyal when it is loaded. English papers and maths never take this path.
    use_koyal = mode == "answer" and lang == "hi" and not maths_decode and _state.koyal and ear not in ("big", "small")
    # Whisper Hindi specialist, when Koyal is not the ear (English papers never).
    if mode == "answer" and lang == "hi" and _state.hindi_model is not None and not math and not use_koyal:
        main_model = _state.hindi_model
    if ear in EARS:
        main_model = {"big": big, "hindi": _state.hindi_model, "small": _state.model}[ear] or main_model
        if ear == "hindi" and _state.koyal and not maths_decode:
            use_koyal = True
        if ear in ("big", "small"):
            use_koyal = False
    # the command double-check is a short command-vocabulary pass: the quickest model does it
    model = big if on_gpu else model
    # The language router (server/langroute.py): a Hindi-paper answer Koyal heard stays on Koyal
    # unless English is in it; then the Whisper lane decodes it again. Not when the ear is forced.
    # Koyal not installed (or failed to load): a Whisper model forced to Hindi is the Hindi ear, and
    # it writes an English sentence in Devanagari ("सीपीयू इस ब्रेन कंप्यूटर" for "The CPU is the brain of
    # the computer.", 3 Dec: 0 of 8 English answers stayed English). The same router checks its text.
    whisper_ear = (not use_koyal and not _state.koyal and mode == "answer" and lang == "hi" and not math
                   and ear not in EARS)
    routed = (use_koyal or whisper_ear) and ear not in EARS and langroute.enabled()
    heard_key = "koyal_text" if use_koyal else "hindi_text"     # in the route: what the Hindi ear wrote
    # A Whisper answer holds the decode lock for its whole pass; a Koyal answer takes it only for its
    # Whisper steps (run_once, the language ID), so it never queues behind other students' decodes.
    with (contextlib.nullcontext() if use_koyal and KOYAL_PARALLEL else _run_lock):
        try:
            if use_koyal:
                # the paper's words, for Koyal to listen for (koyal_sherpa.HOTWORDS)
                hot = paperwords.hotwords(prompt) if paperwords_on() else []
                segs = [koyal_ear.hear(speech, hotwords=hot)]
                if hot and koyal_ear.koyal_sherpa.HOTWORDS:   # KOYAL_HOTWORDS=0: none were used
                    out["hotwords"] = len(hot)
            else:
                segs = run(vocab if maths_decode else (prompt or vocab), BEAM[mode], main_model)
                if routed and main_model is not None and (
                        main_model is _state.hindi_model or main_model is _state.lane_model):
                    # before the router reads it: vasista22 fills the quiet after her answer with a
                    # news bulletin ("...सनलाइट प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत
                    # है"), whose Hindi kept an English sentence on the Hindi ear (3 Dec)
                    segs = strip_invented(segs)
            if routed:
                rsegs = segs
                if not use_koyal:
                    # the timing guard (below) on a copy first: words a Whisper model invented after
                    # her voice stopped are not hers, and 22 of them kept "रेनफॉल इन इंडिया डिपेंड
                    # मॉनसून" (Rainfall in India depends on the monsoon.) on the Hindi ear (3 Dec)
                    rsegs = drop_noisy_squeeze(drop_late_words(rsegs, speech)[0])[0]
                heard = " ".join(s["text"].strip() for s in rsegs).strip()
                wsegs = None
                route = _route_answer(speech, heard, prompt, ear="koyal" if use_koyal else "whisper")
                if not use_koyal:
                    route["ear"] = _state.hindi_name if main_model is _state.hindi_model else (
                        _state.answer_name if main_model is big else _state.name)
                if route["lane"] == "whisper":
                    lane = _state.lane_model or big or _state.model
                    t_lane = time.perf_counter()
                    try:
                        # never a forced language here: forced English translates Hindi speech
                        wsegs = run(prompt or vocab, BEAM[mode], lane, language="auto")
                    except RuntimeError as exc:      # the lane failed: Koyal's hearing stands
                        if not _out_of_memory(exc):
                            raise
                        wsegs = None
                    route["lane_ms"] = int((time.perf_counter() - t_lane) * 1000)
                    route["lang"] = lane_heard.get("lang") or route["lang"]
                    if wsegs is None:
                        route.update(lane="koyal", why=route["why"] + "+lane_failed")
                    elif route["lang"] not in langroute.lane_languages():
                        # The English lane is for English sentences (hinglish mode: English or
                        # Hindi). Whisper heard something else in this one: Hindi (Koyal writes it
                        # better), or on a short clip Urdu, Arabic, French... (2 Dec replay, every
                        # exam clip forced into the lane): Koyal's hearing stands.
                        route.update(lane="koyal", why=route["why"] + "+lane_heard_" + str(route["lang"]),
                                     lane_text=" ".join(s["text"].strip() for s in wsegs).strip()[:200])
                    elif (agree := hinglish.agreement(
                            heard, " ".join(s["text"].strip() for s in wsegs))) < LANE_AGREE_MIN \
                            and route.get("hi_grammar", 0) > 0:
                        # Whisper picked English for Hinglish speech and TRANSLATED it ("My mom was
                        # telling me to go to school..." for "मेरी मॉम बोलती थी स्कूल में जाके...", real
                        # interviews 3 Dec). A transcription of an English sentence lines up, sound for
                        # sound, with Koyal's Devanagari of it; a translation does not: Koyal's stands.
                        # Only with Hindi grammar in Koyal's text: on a real English sentence the sound
                        # match is rough ("द सीपीयू इज़" / "The CPU is" 0.38) and Whisper's text is kept.
                        route.update(lane="koyal", why=route["why"] + "+lane_translated", lane_agree=agree,
                                     lane_text=" ".join(s["text"].strip() for s in wsegs).strip()[:200])
                    else:
                        route[heard_key] = heard
                        route["lane_agree"] = agree
                        segs, use_koyal, main_model = wsegs, False, lane
                # Hinglish that stays on Koyal: its Hindi words stand, its English words come
                # from the Whisper lane where they sound alike (server/hinglish.py; Koyal wrote
                # "फ़ोटोसिंथिस ... डाइगोक्साइड", b_hinglish_galat 2 Dec). Never for a possible
                # command: "कलम, ..." must reach the app exactly as Koyal heard it.
                if use_koyal:
                    route["eng_p"], route["odd_p"] = langroute.english_confidence(segs[0].get("words") or [], prompt)
                lane = _state.lane_model or big or _state.model
                lane_gpu = lane is not None and (
                    (lane is _state.lane_model and _state.lane_model is not None) or
                    (lane is big and _state.answer_device == "cuda"))
                if use_koyal and langroute.merge_wanted(
                        route, lane_gpu, paper_word=hinglish.paper_word_heard(segs[0]["text"], prompt),
                        seconds=len(speech) / SAMPLE_RATE) and \
                        not koyal_may_be_command(segs[0]["text"]):
                    t_m = time.perf_counter()
                    if route.get("lang") == "hi" and route.get("lane_text") and wsegs:
                        mtext = " ".join(s["text"].strip() for s in wsegs).strip()   # already decoded
                    else:
                        try:
                            # Hindi forced: Hindi speech is transcribed (English words in Latin),
                            # never translated; a word that does not sound like Koyal's is not taken
                            msegs = run(prompt or vocab, BEAM[mode], lane, language="hi")
                        except RuntimeError as exc:      # optional: Koyal's spelling stands
                            if not _out_of_memory(exc):
                                raise
                            msegs = []
                        mtext = " ".join(s["text"].strip() for s in msegs).strip()
                    mg = hinglish.merge(segs[0]["text"], mtext)
                    route["words_ms"] = int((time.perf_counter() - t_m) * 1000)
                    if mg["swaps"]:
                        route["koyal_text"] = segs[0]["text"]
                        route["english_words"] = [[k, w] for k, w, _ in mg["swaps"]]
                        # the word list must follow the new text: the timing guard below rebuilds
                        # the text from it, and the unsure marks read it back word by word
                        segs = [{**segs[0], "text": mg["text"],
                                 "words": words_follow(segs[0].get("words") or [], mg["text"], mg["swaps"])}]
                out["route"] = route
                log.info("STT route: %s/%s (%s) english=%s unknown=%s of %s p_en=%s ms=%s lane_ms=%s "
                         "words_ms=%s english_words=%s ear=%s heard=%r",
                         route["lane"], route["lang"], route["why"], route.get("eng"), route.get("oov"), route.get("n"),
                         route.get("p_en"), route["ms"], route.get("lane_ms"), route.get("words_ms"),
                         route.get("english_words"), route.get("ear", "koyal"), heard)
        except RuntimeError as exc:
            if not _out_of_memory(exc):
                raise
            # Every retry failed: say "not heard" (she says it again; her clip is already saved),
            # never an HTTP 500.
            log.error("STT: GPU failed on every try: %s", exc)
            return done(text="", dropped=True, drop_reason="gpu_busy")
        if not use_koyal and main_model is not None and (
                main_model is _state.hindi_model or main_model is _state.lane_model):
            segs = strip_invented(segs)
        # A short answer may really be a command ("Kalam, agla sawaal"). Listen to it a
        # second time with the command vocabulary; the client uses alt_text ONLY to spot
        # commands. Her answer words always come from the first pass, untouched.
        # Measured on the trimmed speech, not the clip: in key mode a 1.5 s command comes as a
        # 4.2 s clip (her 1.2 s key hold and the quiet around it), and the raw length skipped
        # this check exactly when the noise had swallowed "Kalam" (e2e d_, 2026-11-28).
        # With Koyal as the ear, only when its text could be a command: on a CPU this Whisper pass took
        # 2-8 s and made a short Hindi answer wait ~5 s, while Koyal itself needs ~0.5 s (2 Dec).
        if mode == "answer" and len(speech) / SAMPLE_RATE <= ALT_MAX_SECONDS and (
                not use_koyal or koyal_may_be_command(" ".join(s["text"] for s in segs))):
            # A command is one short sentence: at most 32 tokens, and only its first sentence (in
            # heavy noise this listen can loop "कलम, पिछला सवाल। कलम, पिछला सवाल। ...", e2e d_).
            try:
                alt = run(VOCAB_PROMPT["command"].get(lang), 1, model, max_new_tokens=ALT_MAX_TOKENS)
            except RuntimeError as exc:          # the command double-check is optional
                if not _out_of_memory(exc):
                    raise
                alt = []
            alt_text = first_sentence(" ".join(s["text"].strip() for s in alt).strip()) or None

    # Timing guard (any model, any mode): words that start well after her voice stopped
    # in the clip the model heard are invented. The newsreader cutter above stays as a
    # second layer; this one needs no phrase list.
    segs, late, v_end = drop_late_words(segs, speech)
    segs, squeezed = drop_noisy_squeeze(segs)            # a loud room, where "her voice end" is useless
    if squeezed:
        late = list(late) + [squeezed]
    if late:
        out["late_words_removed"] = late
        log.info("STT removed late words (voice stopped at %.2f s of %.2f s): %r",
                 v_end, len(speech) / SAMPLE_RATE, late)

    if math:
        segs, looped = cut_loops(segs)
        if looped:
            out["loop_removed"] = looped
            log.info("STT removed a repeat loop: %r", looped)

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
    text = " ".join(s["text"].strip() for s in kept).strip()
    words = [w for s in kept for w in s["words"]]
    if mode == "answer" and lang == "hi" and text and paperwords_on():
        # Words of the paper (the hint: key words + question) and of the school subjects, spelled
        # the paper's way when they sound the same ("कोनों" -> "कोणों", "3 कोणों" -> "तीनों कोणों",
        # "डाइवोक्साइड" -> "डाइऑक्साइड"): respelling only, never a word added or dropped.
        pw = paperwords.fix(text, prompt)
        if pw["swaps"]:
            out["paper_words"] = [[a, b, r] for a, b, r in pw["swaps"]]
            log.info("STT paper words: %r", out["paper_words"])
            words = paperwords.respell_words(words, text, pw)
            text = pw["text"]
    if maths_decode and lang == "hi" and text:
        an = all_n_words(text, speech)        # "3 कोणों" -> "तीनों कोणों" when Koyal heard "तीनों"
        if an["swaps"]:
            out["all_n"] = [[a, b] for a, b, _ in an["swaps"]]
            log.info("STT all-N words: %r", out["all_n"])
            words = paperwords.respell_words(words, text, an)
            text = an["text"]
    return done(text=text, words=words, **stats)
