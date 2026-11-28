"""Server tests: hash chain, answer-sheet aggregation, script-run splitting, STT drop
filters, the HTTP API, and (when a local Whisper model is present) an STT smoke test.

Run from the repo root:  python -m pytest tests/test_server.py -q
The STT smoke test loads models/faster-whisper-<ASR_MODEL> (default small); it is
skipped when that model is not on disk.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import numpy as np
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
# Before importing the app: keep test data out of the real data folder.
os.environ["DATA_DIR"] = tempfile.mkdtemp(prefix="kalam-test-")
os.environ.setdefault("MODELS_DIR", str(ROOT / "models"))

from fastapi.testclient import TestClient  # noqa: E402

from server import asr, main, store as store_mod, tts  # noqa: E402
from server.store import GENESIS, Store, build_lines, event_hash, verify_chain  # noqa: E402

SR = 16000


def wav_bytes(x: np.ndarray, sr: int = SR) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def sine(seconds=1.5, freq=440.0, amp=0.3, sr=SR):
    t = np.arange(int(seconds * sr)) / sr
    return (amp * np.sin(2 * np.pi * freq * t)).astype(np.float32)


@pytest.fixture()
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(main, "store", Store(tmp_path))
    return TestClient(main.app)      # no `with`: the model loaders do not start


# ---- hash chain --------------------------------------------------------------

def test_event_hash_formula():
    data = {"q": 1, "text": "पौधे धूप से खाना बनाते हैं"}
    body = json.dumps({"seq": 1, "ts": 5, "type": "x", "data": data},
                      sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    assert event_hash(GENESIS, 1, 5, "x", data) == hashlib.sha256((GENESIS + body).encode()).hexdigest()


def test_chain_links_and_detects_tampering(tmp_path):
    s = Store(tmp_path)
    sid = s.create_session("Asha", "p1", 60, 20, "hi")["id"]
    r1 = s.append_event(sid, "started", {})
    r2 = s.append_event(sid, "line_saved", {"q": 1, "text": "पहली लाइन", "clip_id": "a"})
    assert (r1["seq"], r2["seq"]) == (2, 3)            # seq 1 is the server's "session" event
    events = s.read_log(sid)
    assert events[0]["type"] == "session" and events[0]["prev"] == GENESIS
    assert all(e["prev"] == p["hash"] for p, e in zip(events, events[1:]))
    assert verify_chain(events) == (True, None)
    summ = s.summary(sid)
    assert summ["chain_ok"] and summ["head_hash"] == r2["hash"]

    # Change one word of a saved line on disk: the chain must break at that line.
    log = tmp_path / "sessions" / sid / "log.jsonl"
    log.write_text(log.read_text("utf-8").replace("पहली", "दूसरी"), "utf-8")
    summ = Store(tmp_path).summary(sid)
    assert summ["chain_ok"] is False and summ["chain_bad_seq"] == 3


def test_chain_survives_half_written_line(tmp_path):
    s = Store(tmp_path)
    sid = s.create_session("", "", 30, 0, "en")["id"]
    s.append_event(sid, "started", {})
    log = tmp_path / "sessions" / sid / "log.jsonl"
    with open(log, "ab") as f:
        f.write(b'{"seq": 3, "ts": 1, "ty')          # crash mid-write
    s2 = Store(tmp_path)                              # restart
    r = s2.append_event(sid, "heard", {"text": "x"})
    assert r["seq"] == 3
    summ = s2.summary(sid)
    assert summ["chain_ok"] and summ["bad_lines"] == 1 and len(summ["log"]) == 3


def test_clip_stored_exactly_and_fingerprinted(tmp_path):
    s = Store(tmp_path)
    sid = s.create_session("", "", 30, 0, "hi")["id"]
    data = wav_bytes(sine(0.5))
    clip_id, digest = s.add_clip(sid, "answer", data)
    assert digest == hashlib.sha256(data).hexdigest()
    assert s.clip_path(sid, clip_id).read_bytes() == data
    clip_id2, _ = s.add_clip(sid, "reply", data)
    assert clip_id != clip_id2
    summ = s.summary(sid)
    assert summ["clips"] == {clip_id: digest, clip_id2: digest} and summ["clips_ok"]
    assert [e["type"] for e in summ["log"]] == ["session", "clip", "clip"]
    # A changed recording is flagged.
    s.clip_path(sid, clip_id).write_bytes(data + b"\0")
    assert s.summary(sid)["clips_bad"] == [clip_id]


def test_ids_cannot_escape_the_data_folder(tmp_path):
    s = Store(tmp_path)
    assert s.get_session("../../etc") is None and s.summary("..") is None
    sid = s.create_session("", "", 30, 0, "hi")["id"]
    assert s.clip_path(sid, "../session") is None


# ---- answer sheet aggregation ------------------------------------------------

def _ev(seq, type_, data):
    return {"seq": seq, "ts": seq, "type": type_, "data": data, "hash": f"h{seq}"}


def test_lines_per_question_minus_deleted():
    events = [
        _ev(1, "session", {}),
        _ev(2, "line_saved", {"q": 1, "text": "a", "clip_id": "c1"}),
        _ev(3, "line_saved", {"q": 2, "text": "b", "clip_id": "c2"}),
        _ev(4, "line_saved", {"q": 1, "text": "c", "clip_id": "c3"}),
        _ev(5, "line_rejected", {"q": 1, "text": "zz"}),
        _ev(6, "line_deleted", {"q": 1}),                 # last line of q1 -> "c"
        _ev(7, "line_saved", {"q": 2, "text": "d", "clip_id": "c4"}),
        _ev(8, "line_deleted", {"clip_id": "c2"}),        # by clip -> "b"
        _ev(9, "line_saved", {"q": 1, "text": "e", "clip_id": "c5"}),
        _ev(10, "line_saved", {"q": 3, "text": "f", "clip_id": "c6"}),
        _ev(11, "line_deleted", {}),                      # last saved anywhere -> "f"
        _ev(12, "line_saved", {"q": 3, "text": "g", "clip_id": "c7"}),
        _ev(13, "line_deleted", {"seq": 9}),              # by seq -> "e"
    ]
    lines = build_lines(events)
    assert [(ln["q"], ln["text"]) for ln in lines] == [(1, "a"), (2, "d"), (3, "g")]
    assert lines[0]["seq"] == 2 and lines[0]["hash"] == "h2" and lines[0]["clip_id"] == "c1"


def test_summary_groups_by_question(tmp_path):
    s = Store(tmp_path)
    sid = s.create_session("", "", 30, 0, "hi")["id"]
    s.append_event(sid, "line_saved", {"q": 2, "text": "दो"})
    s.append_event(sid, "line_saved", {"q": 1, "text": "एक"})
    s.append_event(sid, "finished", {})
    summ = s.summary(sid)
    assert [ln["text"] for ln in summ["lines"]] == ["एक", "दो"]
    assert set(summ["by_question"]) == {"1", "2"} and summ["finished"]


# ---- TTS run splitting --------------------------------------------------------

def test_split_runs_mixed_scripts():
    assert tts.split_runs("Photosynthesis में पौधे sunlight से खाना बनाते हैं।") == [
        ("en", "Photosynthesis"), ("hi", "में पौधे"), ("en", "sunlight"), ("hi", "से खाना बनाते हैं।")]


def test_split_runs_neutral_characters():
    # Digits and punctuation stay with the run before them; leading ones join the first run.
    assert tts.split_runs("सवाल 1, तीन में से: DNA क्या है?") == [
        ("hi", "सवाल 1, तीन में से:"), ("en", "DNA"), ("hi", "क्या है?")]
    assert tts.split_runs("(1) Yes") == [("en", "(1) Yes")]
    assert tts.split_runs("12:30", default="en") == [("en", "12:30")]
    assert tts.split_runs("12:30") == [("hi", "12:30")]
    assert tts.split_runs("   ") == []


class FakeVoiceNew:
    """Stands in for a piper-tts >= 1.3 PiperVoice (synthesize_wav)."""
    class config:
        sample_rate = 22050
        length_scale = 1.0

    def __init__(self):
        self.calls = []

    def synthesize_wav(self, text, wf, syn_config=None):
        self.calls.append(text)
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(22050)
        wf.writeframes((sine(0.3, sr=22050) * 32767).astype("<i2").tobytes())


class FakeVoiceOld:
    """Stands in for a piper-tts 1.2 PiperVoice (synthesize(text, wav_file))."""
    class config:
        sample_rate = 16000
        length_scale = 1.0

    def __init__(self):
        self.calls = []

    def synthesize(self, text, wf, length_scale=None):
        self.calls.append(text)
        wf.setnchannels(1)
        wf.setsampwidth(2)
        wf.setframerate(16000)
        wf.writeframes((sine(0.3, sr=16000) * 32767).astype("<i2").tobytes())


def test_tts_joins_runs_into_one_wav_and_caches(client, tmp_path, monkeypatch):
    hi, en = FakeVoiceNew(), FakeVoiceOld()
    monkeypatch.setattr(tts, "_voices", {"hi": hi, "en": en})
    monkeypatch.setattr(tts, "_voice_names", {"hi": "fake-hi", "en": "fake-en"})
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    r = client.post("/api/tts", json={"text": "Photosynthesis में पौधे", "lang": "auto"})
    assert r.status_code == 200 and r.headers["content-type"] == "audio/wav"
    assert hi.calls == ["में पौधे"] and en.calls == ["Photosynthesis"]
    with wave.open(io.BytesIO(r.content)) as w:
        assert (w.getnchannels(), w.getsampwidth(), w.getframerate()) == (1, 2, 22050)
        assert w.getnframes() > 0.5 * 22050          # both runs are in there
    assert len(list((tmp_path / "tts-cache").glob("*.wav"))) == 1
    r2 = client.post("/api/tts", json={"text": "Photosynthesis में पौधे", "lang": "auto"})
    assert r2.content == r.content and len(hi.calls) == 1   # served from the cache
    assert client.get("/api/health").json()["tts"]["voices"] == {"hi": "fake-hi", "en": "fake-en"}


def test_tts_503_when_no_engine(client, monkeypatch):
    monkeypatch.setattr(tts, "_voices", {})
    monkeypatch.setattr(tts, "_espeak", None)
    r = client.post("/api/tts", json={"text": "नमस्ते", "lang": "hi"})
    assert r.status_code == 503 and r.json() == {"error": "tts_unavailable"}
    assert client.get("/api/health").json()["tts"]["engine"] == "none"


@pytest.mark.skipif(not (shutil.which("espeak-ng") or shutil.which("espeak")), reason="no espeak-ng")
def test_tts_espeak_fallback(client, tmp_path, monkeypatch):
    monkeypatch.setattr(tts, "_voices", {})
    monkeypatch.setenv("DATA_DIR", str(tmp_path))
    r = client.post("/api/tts", json={"text": "सही है? Yes", "lang": "auto"})
    assert r.status_code == 200 and r.headers["x-tts-engine"] == "espeak"


# ---- STT drop filters (no model needed) ----------------------------------------

def test_level_gate_silence_vs_sine():
    assert asr.level_dbfs(np.zeros(SR, np.float32)) < -100
    assert -14 < asr.level_dbfs(sine(amp=0.3)) < -12           # 0.3 amplitude sine = -13.5 dBFS
    quiet_room = np.random.default_rng(0).normal(0, 0.0005, SR).astype(np.float32)
    assert asr.level_dbfs(quiet_room) < asr.MIN_DBFS
    # A short loud word inside a mostly silent clip still passes the gate.
    clip = np.concatenate([np.zeros(int(1.8 * SR), np.float32), sine(0.3, amp=0.1)])
    assert asr.level_dbfs(clip) > asr.MIN_DBFS


@pytest.mark.parametrize("text", [
    "Thank you.", "thank you for watching!", "Subtitles by the Amara.org community",
    "धन्यवाद", "धन्यवाद।", "बहुत बहुत धन्यवाद!", "शुक्रिया", "चैनल को सब्सक्राइब करें",
    "ॐ", "ॐ ॐ ॐ", "...", "♪♪", "you", "Hmm.", "हहहहहहह", "बहुत बहुत बहुत बहुत",
])
def test_hallucinations_are_caught(text):
    assert asr.is_hallucination(text)


@pytest.mark.parametrize("text", [
    "Thank you for the question, plants make food from sunlight.",
    "पौधे धूप से खाना बनाते हैं।", "सही है", "हाँ", "galat", "नहीं", "no", "1000000",
    "मेरा नाम ओम है", "कलम, मदद", "Photosynthesis mein paudhe dhoop se khana banate hain.",
])
def test_real_speech_is_kept(text):
    assert not asr.is_hallucination(text)


def test_fair_compression_ratio():
    hindi = ("भारत की राजधानी नई दिल्ली है। यह एक बहुत बड़ा शहर है और यहाँ बहुत सारे लोग रहते हैं। "
             "दिल्ली में संसद भवन, राष्ट्रपति भवन और इंडिया गेट जैसी कई प्रसिद्ध इमारतें हैं।")
    assert asr.fair_compression_ratio(hindi) < 1.6           # Whisper's raw measure gives ~2.1
    assert asr.fair_compression_ratio("मैं " * 20) > asr.MAX_COMPRESSION
    assert asr.fair_compression_ratio("I am " * 12) > asr.MAX_COMPRESSION


def seg(text, nsp=0.1, lp=-0.3):
    return {"text": text, "no_speech_prob": nsp, "avg_logprob": lp, "n_tokens": 5, "words": []}


def test_judge_rules():
    ok = seg(" पौधे धूप से खाना बनाते हैं।")
    assert asr.judge([ok]) == ([ok], None)
    assert asr.judge([]) == ([], "no_speech")
    assert asr.judge([seg(" Thank you.", nsp=0.9, lp=-1.5)]) == ([], "no_speech")
    # High no_speech_prob but confident text is kept (Whisper's own rule).
    assert asr.judge([seg(" सही है", nsp=0.9, lp=-0.2)])[1] is None
    # A silent segment next to real speech is removed; the real words stay as heard.
    kept, reason = asr.judge([ok, seg(" Thank you.", nsp=0.8, lp=-1.2)])
    assert kept == [ok] and reason is None
    assert asr.judge([seg(" " + "the cell " * 15)]) == ([], "compression_ratio")
    assert asr.judge([seg(" धन्यवाद।")]) == ([], "hallucination")
    prompt = "प्रकाश संश्लेषण क्या है? इसका महत्व समझाइए।"
    assert asr.judge([seg(" प्रकाश संश्लेषण क्या है?")], prompt=prompt) == ([], "prompt_echo")
    last_line = "मैंने लिखा: पौधे धूप से खाना बनाते हैं। सही है?"
    assert asr.judge([seg(" पौधे धूप से खाना बनाते हैं।")], echo=last_line) == ([], "echo")
    assert asr.judge([seg(" सही है")], echo=last_line)[1] is None   # a short real reply stays


def test_decode_wav_resamples_and_mixes():
    stereo = np.stack([sine(1.0, sr=48000), sine(1.0, sr=48000)], axis=1).reshape(-1)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(48000)
        w.writeframes((stereo * 32767).astype("<i2").tobytes())
    x = asr.decode_wav(buf.getvalue())
    assert abs(len(x) - SR) <= 1 and x.dtype == np.float32
    with pytest.raises(asr.BadAudio):
        asr.decode_wav(b"not a wav at all")


# ---- HTTP API -------------------------------------------------------------------

def test_health_answers_without_models(client):
    h = client.get("/api/health").json()
    assert h["ok"] is True and h["version"] == "0.1.0"
    assert set(h["asr"]) >= {"ready", "model", "loading", "error"}
    assert set(h["tts"]) >= {"ready", "engine", "voices"} and set(h["tts"]["voices"]) == {"hi", "en"}


def test_stt_503_while_loading(client, monkeypatch):
    monkeypatch.setattr(asr._state, "model", None)
    monkeypatch.setattr(asr._state, "loading", True)
    r = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(sine()))
    assert r.status_code == 503 and r.json() == {"error": "asr_loading"}
    assert client.post("/api/stt?lang=fr", content=b"").status_code == 400


def test_index_and_papers(client):
    assert client.get("/").status_code == 200
    papers = client.get("/api/papers").json()
    assert isinstance(papers, list)
    for p in papers:
        assert set(p) == {"id", "title", "lang", "questions"} and all(isinstance(q, str) for q in p["questions"])
    assert client.get("/api/nope").json() == {"error": "not_found"}


def test_session_flow(client):
    sid = client.post("/api/sessions", json={"student": "Asha", "paper_id": "x", "minutes": 60,
                                             "extra": 20, "lang": "hi"}).json()["id"]
    audio = wav_bytes(sine(0.4))
    r = client.post(f"/api/sessions/{sid}/clips?kind=answer", content=audio,
                    headers={"content-type": "audio/wav"})
    clip = r.json()
    assert clip["sha256"] == hashlib.sha256(audio).hexdigest()
    reply = client.post(f"/api/sessions/{sid}/clips?kind=reply", content=audio).json()
    assert client.post(f"/api/sessions/{sid}/clips?kind=bad", content=audio).status_code == 400
    assert client.post(f"/api/sessions/{sid}/clips", content=b"hello").status_code == 400

    def ev(type_, data):
        r = client.post(f"/api/sessions/{sid}/events", json={"type": type_, "data": data})
        assert r.status_code == 200, r.text
        return r.json()

    ev("started", {"t": 0})
    ev("line_saved", {"q": 1, "text": "पौधे धूप से खाना बनाते हैं।", "words": [], "unsure": [2],
                      "clip_id": clip["clip_id"], "reply_clip_id": reply["clip_id"], "t": 12.5})
    ev("line_saved", {"q": 1, "text": "गलत लाइन", "clip_id": "zz"})
    ev("line_deleted", {"q": 1, "clip_id": "zz"})
    last = ev("finished", {})
    assert client.post(f"/api/sessions/{sid}/events", json={"type": "clip", "data": {}}).status_code == 400

    s = client.get(f"/api/sessions/{sid}").json()
    assert s["session"]["student"] == "Asha" and s["session"]["extra"] == 20
    assert [ln["text"] for ln in s["lines"]] == ["पौधे धूप से खाना बनाते हैं।"]
    assert s["lines"][0]["unsure"] == [2] and s["lines"][0]["t"] == 12.5
    assert s["head_hash"] == last["hash"] == s["log"][-1]["hash"] and s["chain_ok"]
    assert s["clips"] == {clip["clip_id"]: clip["sha256"], reply["clip_id"]: reply["sha256"]}
    got = client.get(f"/api/sessions/{sid}/clips/{clip['clip_id']}")
    assert got.status_code == 200 and got.content == audio
    assert client.get(f"/api/sessions/{sid}/clips/nope").status_code == 404
    assert client.get("/api/sessions/nope").status_code == 404
    assert client.post("/api/sessions/nope/events", json={"type": "x"}).status_code == 404
    assert client.get("/api/sessions").json()[0]["id"] == sid


# ---- STT smoke test with the real model ----------------------------------------

MODEL_NAME = os.environ.get("ASR_MODEL", "small")
HAVE_MODEL = asr.resolve_model(MODEL_NAME) != MODEL_NAME


def speech_wav(text: str, path: Path) -> bool:
    """Make a spoken WAV offline: espeak-ng, else Windows' built-in voice. False if neither."""
    espeak = shutil.which("espeak-ng") or shutil.which("espeak")
    try:
        if espeak:
            subprocess.run([espeak, "-v", "en-us", "-w", str(path), text], check=True, timeout=30)
            return True
        if os.name == "nt":
            ps = ("Add-Type -AssemblyName System.Speech; "
                  "$s = New-Object System.Speech.Synthesis.SpeechSynthesizer; "
                  "$f = New-Object System.Speech.AudioFormat.SpeechAudioFormatInfo(16000, "
                  "[System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen, "
                  "[System.Speech.AudioFormat.AudioChannel]::Mono); "
                  f"$s.SetOutputToWaveFile('{path}', $f); $s.Speak('{text}'); $s.Dispose()")
            subprocess.run(["powershell", "-NoProfile", "-Command", ps], check=True, timeout=60)
            return path.is_file()
    except (OSError, subprocess.SubprocessError):
        pass
    return False


@pytest.fixture(scope="module")
def loaded_model():
    if not HAVE_MODEL:
        pytest.skip(f"no local faster-whisper-{MODEL_NAME} model")
    asr.load()
    if asr._state.model is None:
        pytest.skip(f"model failed to load: {asr._state.error}")
    return asr._state.model


def test_stt_smoke(client, loaded_model, tmp_path):
    r = client.post("/api/stt?lang=en&mode=reply", content=wav_bytes(np.zeros(2 * SR)))
    body = r.json()
    assert r.status_code == 200 and body["dropped"] and body["drop_reason"] == "too_quiet"
    assert set(body) >= {"text", "words", "lang", "duration", "ms", "dropped", "drop_reason",
                         "no_speech_prob", "avg_logprob"}

    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(sine(2.0))).json()
    assert body["dropped"] and body["text"] == "", body      # a pure tone is not speech

    wav = tmp_path / "speech.wav"
    if not speech_wav("Plants make their food from sunlight and water.", wav):
        pytest.skip("no offline speech synthesizer to make a test sentence")
    body = client.post("/api/stt?lang=en&mode=answer", content=wav.read_bytes()).json()
    assert not body["dropped"], body
    assert "sunlight" in body["text"].lower() or "food" in body["text"].lower(), body
    assert body["words"] and all(0 <= w["p"] <= 1 and w["end"] >= w["start"] for w in body["words"])
    assert " ".join(w["w"] for w in body["words"]) == body["text"]


# Regression (live e2e, 2026-11-28): the Hindi specialist invents All India Radio lines in silence.
def test_strip_bulletin_cuts_only_the_invented_tail():
    from server.asr import strip_bulletin

    def seg(t):
        return {"text": t, "words": [{"w": w, "p": 0.9, "start": 0, "end": 0} for w in t.split()]}

    kept, cut = strip_bulletin([seg("मानव हृदय में चार कक्ष होते हैं प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत है")])
    assert kept[0]["text"] == "मानव हृदय में चार कक्ष होते हैं"
    assert cut and cut[0].startswith("प्रादेशिक")
    kept, cut = strip_bulletin([seg("समाचार पत्र में खबरें छपती हैं")])   # a real answer about news
    assert kept[0]["text"] == "समाचार पत्र में खबरें छपती हैं" and cut == []


def test_trim_silence_cuts_edges_only():
    import numpy as np
    from server.asr import trim_silence
    sr = 16000
    tone = 0.2 * np.sin(2 * np.pi * 220 * np.arange(sr) / sr).astype(np.float32)
    x = np.concatenate([np.zeros(sr * 2, np.float32), tone, np.zeros(sr // 2, np.float32), tone, np.zeros(sr * 3, np.float32)])
    y = trim_silence(x)
    assert len(y) < len(x) - 3 * sr          # most of the 5 s of edge silence is gone
    assert len(y) >= 2.5 * sr                # both tones and the gap between them are kept
