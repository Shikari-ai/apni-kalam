"""Koyal backend switch (sherpa-onnx vs NeMo): choice logic, return shape, and, when the ONNX
export is on disk and sherpa_onnx is installed, a real CPU decode in a fresh process that must
not import torch.

Run from the repo root:  python -m pytest tests/test_koyal_sherpa.py -q
"""
from __future__ import annotations

import os
import subprocess
import sys
import textwrap
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from server import koyal_ear, koyal_sherpa  # noqa: E402

HAVE_ONNX = koyal_sherpa.has_files("int8") and koyal_sherpa.importable()
CLIP = Path(r"C:/Users/super/koyal-try/pcm")


@pytest.fixture(autouse=True)
def fresh(monkeypatch):
    """Every test starts unloaded, with no backend env set."""
    for k in ("KOYAL_BACKEND", "KOYAL_ONNX_PRECISION", "KOYAL_ONNX_DIR", "ASR_THREADS"):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setattr(koyal_ear, "_model", None)
    monkeypatch.setattr(koyal_ear, "_rec", None)
    monkeypatch.setattr(koyal_ear, "_backend", None)
    monkeypatch.setattr(koyal_ear, "_device", "cpu")
    monkeypatch.setattr(koyal_ear, "_precision", None)


def fake_dir(tmp_path: Path, precs=("fp32", "int8")) -> Path:
    (tmp_path / "tokens.txt").write_text("a 0\n<blk> 1\n", encoding="utf-8")
    for p in precs:
        for f in koyal_sherpa.FILES[p]:
            (tmp_path / f).write_bytes(b"x")
    return tmp_path


def test_backend_env_values(monkeypatch, tmp_path):
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)
    monkeypatch.setenv("KOYAL_BACKEND", "nemo")
    assert koyal_ear.backend() == "nemo"
    monkeypatch.setenv("KOYAL_BACKEND", "sherpa")
    assert koyal_ear.backend() == "sherpa"
    monkeypatch.setenv("KOYAL_BACKEND", "  AUTO ")
    assert koyal_ear.backend() == "sherpa"
    monkeypatch.setenv("KOYAL_BACKEND", "bogus")          # unknown value = auto
    assert koyal_ear.requested_backend() == "auto"


def test_auto_needs_files_and_package(monkeypatch, tmp_path):
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(tmp_path / "missing"))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)
    assert koyal_ear.backend() == "nemo"                  # no ONNX files
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    assert koyal_ear.backend() == "sherpa"
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: False)
    assert koyal_ear.backend() == "nemo"                  # no sherpa_onnx package


def test_precision_pick(tmp_path):
    d = fake_dir(tmp_path, precs=("int8",))
    assert koyal_sherpa.has_files(d=d)
    assert not koyal_sherpa.has_files("fp32", d=d)
    assert koyal_sherpa.pick_precision("fp32", d=d) == "int8"   # falls back to what exists
    assert koyal_sherpa.pick_precision("int8", d=d) == "int8"
    with pytest.raises(FileNotFoundError):
        koyal_sherpa.pick_precision("int8", d=tmp_path / "nothing")


def test_threads_default_and_env(monkeypatch):
    assert koyal_ear.threads() == 4
    monkeypatch.setenv("ASR_THREADS", "6")
    assert koyal_ear.threads() == 6
    monkeypatch.setenv("ASR_THREADS", "zero")
    assert koyal_ear.threads() == 4


def test_cuda_failure_falls_back_to_cpu(monkeypatch, tmp_path):
    """A CUDA open that throws must end on the CPU with int8, not crash."""
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setitem(sys.modules, "sherpa_onnx", type(sys)("sherpa_onnx"))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)
    monkeypatch.setattr(koyal_sherpa, "prepare_cuda", lambda: None)
    monkeypatch.setattr(koyal_sherpa, "cuda_provider_loaded", lambda: True)
    monkeypatch.setattr(koyal_sherpa, "warm", lambda rec, seconds=1.0: None)
    opened = []

    def fake_open(provider, prec, n, d=None):
        opened.append((provider, prec, n))
        if provider == "cuda":
            raise RuntimeError("cudnn64_9.dll missing")
        return object()

    monkeypatch.setattr(koyal_sherpa, "open_recognizer", fake_open)
    assert koyal_ear.load(prefer_cuda=True) == "cpu"
    assert koyal_ear.backend() == "sherpa" and koyal_ear.precision() == "int8"
    assert opened == [("cuda", "fp32", 4), ("cpu", "int8", 4)]


def test_cuda_path_and_precision_override(monkeypatch, tmp_path):
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setenv("KOYAL_ONNX_PRECISION", "int8")
    monkeypatch.setitem(sys.modules, "sherpa_onnx", type(sys)("sherpa_onnx"))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)
    monkeypatch.setattr(koyal_sherpa, "prepare_cuda", lambda: None)
    monkeypatch.setattr(koyal_sherpa, "cuda_provider_loaded", lambda: True)
    monkeypatch.setattr(koyal_sherpa, "warm", lambda rec, seconds=1.0: None)
    monkeypatch.setattr(koyal_sherpa, "open_recognizer", lambda provider, prec, n, d=None: (provider, prec))
    assert koyal_ear.load(prefer_cuda=True) == "cuda"
    assert koyal_ear.precision() == "int8"


def test_no_cuda_dlls_means_cpu(monkeypatch, tmp_path):
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setitem(sys.modules, "sherpa_onnx", type(sys)("sherpa_onnx"))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)
    monkeypatch.setattr(koyal_sherpa, "prepare_cuda", lambda: "cudnn64_9.dll not found")
    monkeypatch.setattr(koyal_sherpa, "warm", lambda rec, seconds=1.0: None)
    monkeypatch.setattr(koyal_sherpa, "open_recognizer", lambda provider, prec, n, d=None: (provider, prec))
    assert koyal_ear.load(prefer_cuda=True) == "cpu"
    assert koyal_ear._rec == ("cpu", "int8")


def test_auto_falls_back_to_nemo_when_sherpa_breaks(monkeypatch, tmp_path):
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setitem(sys.modules, "sherpa_onnx", type(sys)("sherpa_onnx"))
    monkeypatch.setattr(koyal_sherpa, "importable", lambda: True)

    def broken(*a, **k):
        raise RuntimeError("bad model file")

    monkeypatch.setattr(koyal_sherpa, "open_recognizer", broken)
    monkeypatch.setattr(koyal_ear, "_load_nemo", lambda prefer_cuda: "nemo-called")
    assert koyal_ear.load(prefer_cuda=False) == "nemo-called"
    monkeypatch.setenv("KOYAL_BACKEND", "sherpa")         # explicit sherpa: the error surfaces
    with pytest.raises(RuntimeError):
        koyal_ear.load(prefer_cuda=False)


def test_hear_shape_with_sherpa(monkeypatch):
    seen = {}

    def fake_decode(rec, speech, hotwords=""):
        seen["dtype"] = speech.dtype
        return "  प्रकाश संश्लेषण  "[2:-2]

    monkeypatch.setattr(koyal_ear, "_rec", object())
    monkeypatch.setattr(koyal_sherpa, "decode", fake_decode)
    out = koyal_ear.hear(np.zeros(16000, np.float32))
    assert out == {"text": "प्रकाश संश्लेषण", "no_speech_prob": 0.0, "avg_logprob": -0.2,
                   "n_tokens": 2, "words": []}
    assert koyal_ear.loaded()


def _talk_with_pauses(seconds, pause_every=3.7, pause=0.4, sr=16000):
    """Noise as speech, with silent pauses every `pause_every` s: -> (audio, [(pause start, end)])."""
    rng = np.random.default_rng(7)
    x = (0.3 * rng.standard_normal(int(seconds * sr))).astype(np.float32)
    gaps, t = [], pause_every
    while t + pause < seconds:
        a, b = int(t * sr), int((t + pause) * sr)
        x[a:b] = 0.0
        gaps.append((a, b))
        t += pause_every + pause
    return x, gaps


def test_long_answers_are_cut_in_her_pauses():
    x, gaps = _talk_with_pauses(95.0)
    spans = koyal_ear.pieces(x)
    assert spans[0][0] == 0 and spans[-1][1] == len(x)
    assert all(a == b for (_, a), (b, _) in zip(spans, spans[1:]))          # no gap, no overlap
    assert all(b - a <= 20 * 16000 for a, b in spans) and len(spans) >= 5
    for _, cut in spans[:-1]:
        assert any(a <= cut < b for a, b in gaps), cut / 16000              # every cut in a pause
    assert koyal_ear.pieces(x[:20 * 16000]) == [(0, 20 * 16000)]            # up to 20 s: one piece
    assert koyal_ear.pieces(x, max_s=0) == [(0, len(x))]                    # KOYAL_PIECE_MAX_S=0


def test_hear_joins_the_pieces_in_order(monkeypatch):
    calls = []

    def fake_decode(rec, speech, hotwords=""):
        i = len(calls)
        calls.append((len(speech), hotwords))
        out = koyal_sherpa.Heard(f"शब्द{i} अंत{i}।")
        out.words = [{"w": f"शब्द{i}", "p": 0.9, "start": 0.5, "end": 0.9},
                     {"w": f"अंत{i}।", "p": 0.8, "start": 1.0, "end": 1.4}]
        return out

    monkeypatch.setattr(koyal_ear, "_rec", object())
    monkeypatch.setattr(koyal_ear, "_worker", None)
    monkeypatch.setattr(koyal_sherpa, "decode", fake_decode)
    monkeypatch.setattr(koyal_sherpa, "HOTWORDS", True)
    x, _ = _talk_with_pauses(45.0)
    spans = koyal_ear.pieces(x)
    out = koyal_ear.hear(x, hotwords=["भाप"])
    assert len(calls) == len(spans) >= 3
    assert all(h == "भाप" for _, h in calls)                                 # every piece hears the paper
    assert all(n == (b - a) + int(koyal_ear.TAIL_PAD_S * 16000) for (n, _), (a, b) in zip(calls, spans))
    assert out["text"] == " ".join(f"शब्द{i} अंत{i}।" for i in range(len(spans)))
    assert [w["w"] for w in out["words"]] == out["text"].split()
    starts = [w["start"] for w in out["words"][::2]]
    assert starts == [round(a / 16000 + 0.5, 2) for a, _ in spans]            # times in the whole recording
    assert out["n_tokens"] == 2 * len(spans)


def test_nemo_alignment_frame_count():
    """80 leading zeros centre sherpa's frames on NeMo's; the frame count stays NeMo's."""
    for n in (1, 159, 160, 161, 16000, 23999, 48123):
        y = koyal_sherpa.nemo_aligned(np.full(n, 2.0, np.float32))     # clipped to 1.0
        assert y.dtype == np.float32 and y.flags["C_CONTIGUOUS"]
        assert not y[:80].any() and np.all(y[80:80 + n] == 1.0) and not y[80 + n:].any()
        assert (len(y) + 80) // 160 == n // 160 + 1       # kaldi-native-fbank frames == NeMo frames


def test_foreign_runtime_detection(monkeypatch, tmp_path):
    lib = tmp_path / "lib"
    monkeypatch.setattr(koyal_sherpa, "sherpa_lib_dir", lambda: lib)
    monkeypatch.setattr(sys, "platform", "win32")
    held = {"onnxruntime_providers_shared.dll": str(tmp_path / "piper" / "onnxruntime_providers_shared.dll")}
    monkeypatch.setattr(koyal_sherpa, "loaded_module_path", lambda name: held.get(name))
    assert koyal_sherpa.foreign_runtime() == held["onnxruntime_providers_shared.dll"]
    held = {"onnxruntime_providers_shared.dll": str(lib / "onnxruntime_providers_shared.dll")}
    assert koyal_sherpa.foreign_runtime() is None


def _gpu_setup(monkeypatch, tmp_path, broken):
    """A fake GPU recognizer; `broken(rec)` says whether a decode on `rec` fails."""
    monkeypatch.setenv("KOYAL_ONNX_DIR", str(fake_dir(tmp_path)))
    monkeypatch.setattr(koyal_ear, "_rec", "cuda-fp32-old")
    monkeypatch.setattr(koyal_ear, "_cpu_rec", None)
    monkeypatch.setattr(koyal_ear, "_cuda_fails", 0)
    monkeypatch.setattr(koyal_ear, "_backend", "sherpa")
    monkeypatch.setattr(koyal_ear, "_device", "cuda")
    monkeypatch.setattr(koyal_ear, "_precision", "fp32")
    opened = []

    def open_recognizer(provider, prec, n, d=None):
        opened.append(provider)
        return f"{provider}-{prec}"

    monkeypatch.setattr(koyal_sherpa, "open_recognizer", open_recognizer)
    monkeypatch.setattr(koyal_sherpa, "warm", lambda rec, seconds=1.0: None)

    def decode(rec, speech, hotwords=""):
        if broken(rec):
            raise RuntimeError("BFCArena: Available memory is smaller than requested bytes")
        return f"उत्तर {rec}"

    monkeypatch.setattr(koyal_sherpa, "decode", decode)
    return opened


def test_cuda_memory_cap_gets_a_fresh_gpu_recognizer(monkeypatch, tmp_path):
    """The pool hit its cap: a fresh GPU recognizer decodes the answer; Koyal stays on the GPU."""
    opened = _gpu_setup(monkeypatch, tmp_path, broken=lambda rec: rec == "cuda-fp32-old")
    assert koyal_ear.hear(np.zeros(1600, np.float32))["text"] == "उत्तर cuda-fp32"
    assert opened == ["cuda"] and koyal_ear.device() == "cuda" and koyal_ear._rec == "cuda-fp32"


def test_cuda_failing_twice_uses_the_cpu_for_that_answer_only(monkeypatch, tmp_path):
    opened = _gpu_setup(monkeypatch, tmp_path, broken=lambda rec: rec.startswith("cuda"))
    assert koyal_ear.hear(np.zeros(1600, np.float32))["text"] == "उत्तर cpu-int8"
    assert koyal_ear.device() == "cuda" and opened == ["cuda", "cpu"]
    koyal_ear.hear(np.zeros(1600, np.float32))
    assert koyal_ear.device() == "cuda"
    koyal_ear.hear(np.zeros(1600, np.float32))             # the third answer in a row: CPU for good
    assert koyal_ear.device() == "cpu" and koyal_ear._rec == "cpu-int8"
    assert opened.count("cpu") == 1                          # one CPU recognizer, reused


def test_hear_before_load_raises():
    assert not koyal_ear.loaded()
    with pytest.raises(RuntimeError):
        koyal_ear.hear(np.zeros(1600, np.float32))


@pytest.mark.skipif(not HAVE_ONNX, reason="Koyal ONNX files or sherpa_onnx not present")
def test_real_cpu_decode_without_torch():
    """Fresh process: load sherpa on the CPU, hear a clip (or a tone), and never import torch."""
    clip = next(iter(sorted(CLIP.glob("*.wav"))), None)
    code = textwrap.dedent(f"""
        import sys, wave
        import numpy as np
        sys.path.insert(0, {str(ROOT)!r})
        from server import koyal_ear
        dev = koyal_ear.load(prefer_cuda=False)
        clip = {str(clip) if clip else ''!r}
        if clip:
            with wave.open(clip) as w:
                x = np.frombuffer(w.readframes(w.getnframes()), '<i2').astype(np.float32) / 32768
        else:
            x = np.zeros(16000, np.float32)
        out = koyal_ear.hear(x)
        assert set(out) == {{"text", "no_speech_prob", "avg_logprob", "n_tokens", "words"}}
        ws = out["words"]
        if clip:   # each word: its confidence and times, in the order and spelling of the text
            assert [w["w"] for w in ws] == out["text"].split(), (ws, out["text"])
            assert all(0.0 <= w["p"] <= 1.0 and 0.0 <= w["start"] <= w["end"] <= len(x) / 16000 + 0.4
                       for w in ws), ws
            assert all(a["start"] <= b["start"] for a, b in zip(ws, ws[1:])), ws
        print(koyal_ear.backend(), dev, koyal_ear.precision(), "torch" in sys.modules, "nemo" in sys.modules)
        print(len(out["text"]) > 0 if clip else True)
    """)
    env = dict(os.environ, KOYAL_BACKEND="sherpa", PYTHONUTF8="1")
    r = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, env=env, timeout=300)
    assert r.returncode == 0, r.stderr[-2000:]
    lines = r.stdout.strip().splitlines()
    assert lines[-2] == "sherpa cpu int8 False False", lines
    assert lines[-1] == "True"


@pytest.mark.skipif(not HAVE_ONNX, reason="Koyal ONNX files or sherpa_onnx not present")
def test_koyal_in_its_own_process(monkeypatch):
    """KOYAL_WORKER=1: Koyal runs in server/koyal_worker.py (Linux + GPU uses it by default, because
    sherpa's CUDA onnxruntime and Piper's onnxruntime cannot share a process there). Here on the CPU:
    it starts, answers, and a dead worker is replaced by a fresh one."""
    monkeypatch.setenv("KOYAL_WORKER", "1")
    monkeypatch.setenv("KOYAL_BACKEND", "sherpa")
    for name, value in (("_model", None), ("_rec", None), ("_cpu_rec", None), ("_worker", None), ("_backend", None)):
        monkeypatch.setattr(koyal_ear, name, value)
    try:
        assert koyal_ear.load(False) == "cpu" and koyal_ear._worker is not None and koyal_ear.loaded()
        t = np.arange(16000, dtype=np.float32) / 16000
        assert isinstance(koyal_ear.hear(0.01 * np.sin(2 * np.pi * 220 * t))["text"], str)
        first = koyal_ear._worker.pid
        koyal_ear._worker.kill()
        koyal_ear._worker.wait()
        assert isinstance(koyal_ear.hear(np.zeros(16000, np.float32))["text"], str)
        assert koyal_ear._worker is not None and koyal_ear._worker.pid != first      # a fresh worker
    finally:
        if koyal_ear._worker is not None:
            koyal_ear._worker.kill()


def test_confidence_puts_koyal_unsure_on_the_app_line():
    """Koyal's raw 0.5 (its token probability) lands on the app's 0.6 "शायद" line (web/core.js)."""
    import math
    assert koyal_sherpa.confidence(0.0) == 1.0
    assert koyal_sherpa.confidence(math.log(koyal_sherpa.UNSURE_RAW)) == pytest.approx(0.6, abs=0.001)
    assert koyal_sherpa.confidence(math.log(0.9)) > 0.6 > koyal_sherpa.confidence(math.log(0.3))
    assert koyal_sherpa.confidence(5.0) == 1.0                  # never above 1


def test_words_of_groups_tokens_into_words():
    """A leading space starts a word; a word's confidence is its least sure token; times lose the
    5 ms lead pad koyal_sherpa adds before decoding."""
    lead = koyal_sherpa.LEAD_PAD / koyal_sherpa.SAMPLE_RATE
    toks = [" कुछ", " अणु", "ओं", " में"]
    ts = [0.1 + lead, 0.4 + lead, 0.48 + lead, 0.8 + lead]
    du = [0.08, 0.08, 0.08, 0.16]
    lps = [-0.01, -0.2, -0.9, -0.05]
    ws = koyal_sherpa.words_of(toks, ts, du, lps, "कुछ अणुओं में")
    assert [w["w"] for w in ws] == ["कुछ", "अणुओं", "में"]
    assert [w["start"] for w in ws] == [0.1, 0.4, 0.8] and [w["end"] for w in ws] == [0.18, 0.56, 0.96]
    assert ws[1]["p"] == koyal_sherpa.confidence(-0.9) and ws[1]["p"] < 0.6 < ws[0]["p"]
    # no durations from an older sherpa-onnx: 40 ms a token, the starts still stand
    assert [w["start"] for w in koyal_sherpa.words_of(toks, ts, None, lps, "कुछ अणुओं में")] == [0.1, 0.4, 0.8]


def test_words_of_gives_nothing_it_cannot_line_up():
    """A word list that does not spell the text exactly, or token fields of different lengths:
    no words at all (the answer gets no unsure marks and no timing guard), never wrong ones."""
    toks, ts, lps = [" कुछ", " अणु", "ओं"], [0.1, 0.4, 0.48], [-0.1, -0.1, -0.1]
    assert koyal_sherpa.words_of(toks, ts, None, lps, "कुछ अणु ओं") == []
    assert koyal_sherpa.words_of(toks, ts[:2], None, lps, "कुछ अणुओं") == []
    assert koyal_sherpa.words_of([], [], None, [], "") == []


def test_worker_reply_carries_the_words(monkeypatch):
    """server/koyal_worker.py answers {"text", "words"}: the words cross the process boundary;
    a plain-text reply (an older worker) is still read, without words."""
    import io
    import json
    import struct

    words = [{"w": "पानी", "p": 0.97, "start": 0.3, "end": 0.7}]

    class Fake:
        def __init__(self, body: bytes):
            self.stdin, self.stdout = io.BytesIO(), io.BytesIO(struct.pack("<I", len(body)) + body)

    body = json.dumps({"text": "पानी", "words": words}, ensure_ascii=False).encode("utf-8")
    monkeypatch.setattr(koyal_ear, "_worker_lock", __import__("threading").Lock())
    monkeypatch.setattr(koyal_ear, "_worker", Fake(body))
    out = koyal_ear.hear(np.zeros(16000, np.float32))
    assert out["text"] == "पानी" and out["words"] == words
    monkeypatch.setattr(koyal_ear, "_worker", Fake("पानी".encode("utf-8")))
    out = koyal_ear.hear(np.zeros(16000, np.float32))
    assert out["text"] == "पानी" and out["words"] == []
    # a long recording goes to the worker whole, in one message: the worker cuts the pieces
    fake = Fake(body)
    monkeypatch.setattr(koyal_ear, "_worker", fake)
    koyal_ear.hear(_talk_with_pauses(45.0)[0])
    raw = fake.stdin.getvalue()
    n = struct.unpack("<I", raw[:4])[0]
    assert n == 4 * int((45.0 + koyal_ear.TAIL_PAD_S) * 16000) and len(raw) == 8 + n
    # the paper's words go along with the samples (koyal_worker.py reads them after the audio),
    # with KOYAL_HOTWORDS=1 (opt-in)
    monkeypatch.setattr(koyal_sherpa, "HOTWORDS", True)
    fake = Fake(body)
    monkeypatch.setattr(koyal_ear, "_worker", fake)
    koyal_ear.hear(np.zeros(1600, np.float32), hotwords=["भाप", "steam", "हृदय"])
    raw = fake.stdin.getvalue()
    n = struct.unpack("<I", raw[:4])[0]
    hl = struct.unpack("<I", raw[4 + n:8 + n])[0]
    assert raw[8 + n:8 + n + hl].decode("utf-8") == "भाप/हृदय" and len(raw) == 8 + n + hl


def test_a_worker_that_never_answers_gives_way_to_one_on_the_cpu(monkeypatch):
    """A worker that gives no answer in worker_wait_s (a game holding the GPU) is stopped, and a
    worker on the CPU hears this answer at once: she never waits minutes."""
    import io
    import json
    import struct
    import threading
    import time

    class Stuck:                                   # reads her audio, never answers, until stopped
        def __init__(self):
            self.stopped, self.stdin, self.pid = threading.Event(), io.BytesIO(), 1
            stopped = self.stopped
            self.stdout = type("Out", (), {"read": lambda _, n: b"" if stopped.wait(30) else b""})()

        def kill(self):
            self.stopped.set()

        def wait(self, timeout=None):
            return 0

    body = json.dumps({"text": "पानी", "words": []}, ensure_ascii=False).encode("utf-8")

    class Answers:
        def __init__(self):
            self.stdin, self.stdout = io.BytesIO(), io.BytesIO(struct.pack("<I", len(body)) + body)

    stuck, started = Stuck(), []

    def start(prefer_cuda):
        started.append(prefer_cuda)
        monkeypatch.setattr(koyal_ear, "_worker", Answers())
        monkeypatch.setattr(koyal_ear, "_device", "cpu")
        return "cpu"

    monkeypatch.setattr(koyal_ear, "_worker_lock", threading.Lock())
    monkeypatch.setattr(koyal_ear, "_worker", stuck)
    monkeypatch.setattr(koyal_ear, "_device", "cuda")
    monkeypatch.setattr(koyal_ear, "_start_worker", start)
    monkeypatch.setattr(koyal_ear, "WORKER_WAIT_S", 0.3)
    t0 = time.monotonic()
    out = koyal_ear.hear(np.zeros(32000, np.float32))
    assert out["text"] == "पानी" and started == [False] and stuck.stopped.is_set()
    assert time.monotonic() - t0 < 3 and koyal_ear.device() == "cpu"
    # the limit grows with her speech: a 5-minute answer may take longer than a sentence
    assert koyal_ear.worker_wait_s(300) == pytest.approx(0.3 + 75)
    monkeypatch.setattr(koyal_ear, "WORKER_WAIT_S", 0.0)
    assert koyal_ear.worker_wait_s(300) == 0.0                 # 0 = no limit


def test_cuda_config_keeps_the_cap_and_sets_the_pool_growth(monkeypatch, tmp_path):
    """The zip's cuda.config (checked by its SHA-256) is never edited: sherpa gets a copy in the temp
    folder with KOYAL_CUDA_ARENA's growth and the zip's memory cap; empty = the zip's own file."""
    (tmp_path / "cuda.config").write_text("arena_extend_strategy=kSameAsRequested\ngpu_mem_limit=1610612736\n")
    monkeypatch.setattr(koyal_sherpa.tempfile, "gettempdir", lambda: str(tmp_path / "t"))
    (tmp_path / "t").mkdir()
    monkeypatch.setattr(koyal_sherpa, "CUDA_ARENA", "kNextPowerOfTwo")
    p = koyal_sherpa.cuda_config(tmp_path)
    assert p.parent == tmp_path / "t"
    assert p.read_text().splitlines() == ["arena_extend_strategy=kNextPowerOfTwo", "gpu_mem_limit=1610612736"]
    assert koyal_sherpa.cuda_config(tmp_path) == p                       # written once
    assert "kSameAsRequested" in (tmp_path / "cuda.config").read_text()   # the zip's file untouched
    monkeypatch.setattr(koyal_sherpa, "CUDA_ARENA", "")
    assert koyal_sherpa.cuda_config(tmp_path) == (tmp_path / "cuda.config").resolve()


def test_gpu_warm_up_is_half_again_the_longest_piece(monkeypatch):
    seen = []
    monkeypatch.setattr(koyal_sherpa, "warm", lambda rec, seconds=1.0: seen.append(round(seconds, 2)))
    monkeypatch.setattr(koyal_ear, "PIECE_MAX_S", 20.0)
    koyal_ear.warm_cuda(object())
    assert seen == [1.0, 30.0 + koyal_ear.TAIL_PAD_S]
    seen.clear()
    monkeypatch.setattr(koyal_ear, "PIECE_MAX_S", 12.0)
    koyal_ear.warm_cuda(object())
    assert seen == [1.0, 18.0 + koyal_ear.TAIL_PAD_S]
    seen.clear()
    monkeypatch.setattr(koyal_ear, "PIECE_MAX_S", 40.0)                  # never past WARM_MAX_S
    koyal_ear.warm_cuda(object())
    assert seen == [1.0, koyal_ear.WARM_MAX_S + koyal_ear.TAIL_PAD_S]


def test_hotwords_vocab_file_and_text(monkeypatch, tmp_path):
    """sherpa spells hotwords with a sentencepiece .vocab made from tokens.txt: a piece's score is
    minus its id (Koyal's pieces are BPE merges in order), <blk> left out; written once. Only
    Devanagari words reach sherpa ("/" separates hotwords, ":" would be read as a score)."""
    (tmp_path / "tokens.txt").write_text("<unk> 0\n▁क 1\nा 2\n<blk> 3\n", encoding="utf-8")
    monkeypatch.setattr(koyal_sherpa.tempfile, "gettempdir", lambda: str(tmp_path))
    p = koyal_sherpa.bpe_vocab(tmp_path)
    assert p.read_text("utf-8").splitlines() == ["<unk>\t-0.0", "▁क\t-1.0", "ा\t-2.0"]
    assert koyal_sherpa.bpe_vocab(tmp_path) == p
    assert koyal_sherpa.hotword_text(["भाप", "भाप", "a/b", "Photo", "निलय।", ":३", " हृदय ", "३"]) == "भाप/हृदय"
    assert koyal_sherpa.hotword_text(None) == ""


def test_decode_gives_hotwords_only_to_a_hotword_recognizer():
    class Stream:
        def __init__(self, hot):
            self.hot = hot
            self.result = type("R", (), {"text": " पानी ", "tokens": [], "timestamps": [], "ys_log_probs": []})()

        def accept_waveform(self, sr, x):
            pass

    class Rec:
        hotwords = True

        def __init__(self):
            self.made = []

        def create_stream(self, hot=None):
            self.made.append(hot)
            return Stream(hot)

        def decode_stream(self, s):
            pass

    rec = Rec()
    assert koyal_sherpa.decode(rec, np.zeros(1600, np.float32), "भाप") == "पानी"
    koyal_sherpa.decode(rec, np.zeros(1600, np.float32))
    rec.hotwords = False                       # a greedy recognizer (KOYAL_HOTWORDS=0) never gets them
    koyal_sherpa.decode(rec, np.zeros(1600, np.float32), "भाप")
    assert rec.made == ["भाप", None, None]
