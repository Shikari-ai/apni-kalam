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
import time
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
    monkeypatch.setattr(main, "papers_store", main.Papers(main.WEB / "papers", tmp_path))
    monkeypatch.setattr(main, "access", main.Access(tmp_path))    # no teacher PIN unless a test sets one
    monkeypatch.delenv("KALAM_TEACHER_PIN", raising=False)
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


def test_seal_code_survives_later_entries_but_not_a_rewritten_log(tmp_path):
    """The seal code (4 Dec): the invigilator writes it down at the end; a rewrite that recomputes
    every hash keeps the chain unbroken, but the seal no longer matches the paper."""
    s = Store(tmp_path)
    sid = s.create_session("Asha", "p1", 60, 20, "hi")["id"]
    s.append_event(sid, "line_saved", {"q": 1, "text": "पहली लाइन", "clip_id": "a"})
    assert s.summary(sid)["seal_of"] == "last_entry"
    fin = s.append_event(sid, "finished", {"reason": "student", "lines": 1})
    summ = s.summary(sid)
    assert summ["seal_of"] == "finished" and summ["seal_seq"] == fin["seq"]
    paper = summ["seal"]
    assert paper == "-".join(fin["hash"][i:i + 4] for i in range(0, 16, 4)).upper()
    assert len(paper) == 19

    s.append_event(sid, "sheet_printed", {})            # later entries: head moves, seal stays
    later = s.summary(sid)
    assert later["head_hash"] != fin["hash"] and later["seal"] == paper

    # Someone changes her line on the laptop and recomputes every hash after it.
    log = tmp_path / "sessions" / sid / "log.jsonl"
    events = [json.loads(x) for x in log.read_text("utf-8").splitlines()]
    prev = GENESIS
    for e in events:
        if e["type"] == "line_saved":
            e["data"]["text"] = "दूसरी लाइन"
        e["prev"] = prev
        e["hash"] = event_hash(prev, e["seq"], e["ts"], e["type"], e["data"])
        prev = e["hash"]
    log.write_text("".join(json.dumps(e, ensure_ascii=False) + "\n" for e in events), "utf-8")
    forged = Store(tmp_path).summary(sid)
    assert forged["chain_ok"] is True                    # the hash chain alone cannot see it
    assert forged["seal"] != paper                       # the code on paper does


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


def test_build_lines_delete_line_n_from_the_middle():
    """The app's "line 2 hatao" payload: q, n, text and clip_id. The clip decides, not "last line of q"."""
    events = [
        _ev(1, "line_saved", {"q": 1, "text": "one", "clip_id": "c1"}),
        _ev(2, "line_saved", {"q": 1, "text": "two", "clip_id": "c2"}),
        _ev(3, "line_saved", {"q": 1, "text": "three", "clip_id": "c3"}),
        _ev(4, "line_deleted", {"id": "L2", "q": 1, "n": 2, "text": "two", "clip_id": "c2", "reply_clip_id": "r9", "t": 61}),
    ]
    assert [ln["text"] for ln in build_lines(events)] == ["one", "three"]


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


def test_split_runs_danda_is_punctuation():
    """11 Dec: an English answer on a Hindi paper is read back as "मैंने लिखा: ...perfectionally। सही है?";
    the "।" opened a Hindi chunk and the Hindi voice read it out as "पूर्णविराम". It is punctuation: it
    stays with the English sentence (as "."), and no chunk starts with a stop."""
    assert tts.split_runs("मैंने लिखा: Apni Kalam will write it far more perfectionally। सही है?") == [
        ("hi", "मैंने लिखा:"), ("en", "Apni Kalam will write it far more perfectionally."), ("hi", "सही है?")]
    assert tts.split_runs("I wrote: It works.। Is it right?") == [("en", "I wrote: It works. Is it right?")]
    assert tts.split_runs("सही है। अगला सवाल।") == [("hi", "सही है। अगला सवाल।")]       # Hindi: unchanged
    assert tts.split_runs("। सही है?") == [("hi", "सही है?")]
    assert tts.split_runs("पौधे sunlight से खाना बनाते हैं।") == [
        ("hi", "पौधे"), ("en", "sunlight"), ("hi", "से खाना बनाते हैं।")]
    assert tts.split_runs("।") == []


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
        assert set(p) == {"id", "title", "lang", "questions", "marks", "total_marks", "max_marks", "minutes",
                          "instructions", "keywords", "source", "code", "math", "updated"}
        assert all(isinstance(q, str) for q in p["questions"]) and len(p["marks"]) == len(p["questions"])
    assert client.get("/api/nope").json() == {"error": "not_found"}


def test_session_flow(client):
    made = client.post("/api/sessions", json={"student": "Asha", "paper_id": "x", "minutes": 60,
                                              "extra": 20, "lang": "hi"}).json()
    sid, key = made["id"], {"X-Kalam-Key": made["key"]}      # the exam key: this tab writes the exam
    audio = wav_bytes(sine(0.4))
    r = client.post(f"/api/sessions/{sid}/clips?kind=answer", content=audio,
                    headers={"content-type": "audio/wav", **key})
    clip = r.json()
    assert clip["sha256"] == hashlib.sha256(audio).hexdigest()
    reply = client.post(f"/api/sessions/{sid}/clips?kind=reply", content=audio, headers=key).json()
    assert client.post(f"/api/sessions/{sid}/clips?kind=bad", content=audio, headers=key).status_code == 400
    assert client.post(f"/api/sessions/{sid}/clips", content=b"hello", headers=key).status_code == 400

    def ev(type_, data):
        r = client.post(f"/api/sessions/{sid}/events", json={"type": type_, "data": data}, headers=key)
        assert r.status_code == 200, r.text
        return r.json()

    ev("started", {"t": 0})
    ev("line_saved", {"q": 1, "text": "पौधे धूप से खाना बनाते हैं।", "words": [], "unsure": [2],
                      "clip_id": clip["clip_id"], "reply_clip_id": reply["clip_id"], "t": 12.5})
    ev("line_saved", {"q": 1, "text": "गलत लाइन", "clip_id": "zz"})
    ev("line_deleted", {"q": 1, "clip_id": "zz"})
    last = ev("finished", {})
    assert client.post(f"/api/sessions/{sid}/events", json={"type": "clip", "data": {}}, headers=key).status_code == 400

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


def test_session_roll_number(client):
    sid = client.post("/api/sessions", json={"student": "Asha", "roll": " 26140327 ", "paper_id": "x",
                                             "minutes": 60, "extra": 20, "lang": "hi"}).json()["id"]
    assert client.get(f"/api/sessions/{sid}").json()["session"]["roll"] == "26140327"
    old = client.post("/api/sessions", json={"student": "Asha", "paper_id": "x"}).json()["id"]   # older pages: no roll
    assert client.get(f"/api/sessions/{old}").json()["session"]["roll"] == ""
    assert client.post("/api/sessions", json={"student": "A", "roll": "9" * 41}).status_code in (400, 422)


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


def test_strip_bulletin_cuts_lone_shunya_and_full_opening():
    from server.asr import strip_bulletin

    def seg(t):
        return {"text": t, "words": [{"w": w, "p": 0.9, "start": 0, "end": 0} for w in t.split()]}

    # A lone "शून्य" opens the invented closing line: it is cut with it.
    kept, cut = strip_bulletin([seg("इसमें ऑक्सीजन बाहर निकलती है शून्य इसी के साथ ये समाचार बुलेटिन समाप्त हुआ नमस्कार")])
    assert kept[0]["text"] == "इसमें ऑक्सीजन बाहर निकलती है"
    assert cut == ["शून्य इसी के साथ ये समाचार बुलेटिन समाप्त हुआ नमस्कार"]
    # ... also when the model put it at the end of the segment before the phrase.
    kept, cut = strip_bulletin([seg("मेरा नाम मीना है शून्य,"), seg("इसी के साथ ये समाचार बुलेटिन समाप्त हुआ")])
    assert [s["text"] for s in kept] == ["मेरा नाम मीना है"] and cut[0].startswith("शून्य,")
    kept, cut = strip_bulletin([seg("शून्य"), seg("इसी के साथ ये समाचार बुलेटिन समाप्त हुआ")])
    assert kept == [] and cut == ["शून्य इसी के साथ ये समाचार बुलेटिन समाप्त हुआ"]
    # "प्रादेशिक समाचार आप आकाशवाणी ..." is cut from its first word, not from "आकाशवाणी".
    kept, cut = strip_bulletin([seg("मेरा नाम प्रिया शर्मा है प्रादेशिक समाचार आप आकाशवाणी रांची से सुन रहे हैं")])
    assert kept[0]["text"] == "मेरा नाम प्रिया शर्मा है" and cut[0].startswith("प्रादेशिक")
    # Her own "शून्य" stays when no newsreader phrase follows it.
    for real in ("दो में से दो घटाने पर शून्य बचता है", "इसका उत्तर शून्य", "शून्य से छोटी संख्या ऋणात्मक होती है"):
        kept, cut = strip_bulletin([seg(real)])
        assert kept[0]["text"] == real and cut == []
    # Only the word directly before the phrase: an earlier शून्य is hers.
    kept, _ = strip_bulletin([seg("उत्तर शून्य है आपका फिर से स्वागत है")])
    assert kept[0]["text"] == "उत्तर शून्य है"


# Regression (GPU e2e d_ noisy room, 2026-11-28): "…होते हैं समाप्त | प्रादेशिक समाचार आप
# आकाशवाणी रांची से सुन रहे हैं" saved "…होते हैं समाप्त" after the newsreader cut.
def test_strip_bulletin_cuts_lone_samapt_after_a_finished_sentence():
    from server.asr import strip_bulletin

    def seg(t):
        return {"text": t, "words": [{"w": w, "p": 0.9, "start": 0, "end": 0} for w in t.split()]}

    kept, cut = strip_bulletin([seg("मानव हृदय में चार कक्ष होते हैं समाप्त प्रादेशिक समाचार आप आकाशवाणी रांची से सुन रहे हैं")])
    assert kept[0]["text"] == "मानव हृदय में चार कक्ष होते हैं"
    assert cut == ["समाप्त प्रादेशिक समाचार आप आकाशवाणी रांची से सुन रहे हैं"]
    # ... also when "समाप्त" ends the segment before the phrase, and after "हैं।" with a danda
    kept, cut = strip_bulletin([seg("मानव हृदय में चार कक्ष होते हैं। समाप्त"), seg("प्रादेशिक समाचार आप आकाशवाणी रांची से")])
    assert [s["text"] for s in kept] == ["मानव हृदय में चार कक्ष होते हैं।"] and cut[0].startswith("समाप्त")
    # ... and when the model gave the lone "समाप्त" a segment of its own (the GPU e2e case)
    kept, cut = strip_bulletin([seg("मानव हृदय में चार कक्ष होते हैं"), seg("समाप्त"), seg("प्रादेशिक समाचार आप आकाशवाणी रांची से")])
    assert [s["text"] for s in kept] == ["मानव हृदय में चार कक्ष होते हैं"] and cut[0].startswith("समाप्त")
    # Her own "समाप्त" stays: not after a finished sentence, or no newsreader phrase follows.
    kept, cut = strip_bulletin([seg("प्रथम विश्व युद्ध 1918 में समाप्त प्रादेशिक समाचार आप आकाशवाणी रांची से")])
    assert kept[0]["text"] == "प्रथम विश्व युद्ध 1918 में समाप्त" and cut[0].startswith("प्रादेशिक")
    for real in ("कलम परीक्षा समाप्त", "दूसरा विश्व युद्ध 1945 में समाप्त हुआ", "मेरा उत्तर यहाँ है समाप्त"):
        kept, cut = strip_bulletin([seg(real)])
        assert kept[0]["text"] == real and cut == []


# Regression (strict e2e, real FLEURS voice, 2026-11-30): a breath after her last word came back as
# "…अभिमानी होते हैं। समाप्त" (and "शून्य", "स्प्ब" on other tries), one word stretched over ~1 s.
def test_strip_stray_tail_cuts_a_stretched_unsure_last_word():
    from server.asr import strip_stray_tail

    def seg(spec):        # [(word, p, start, end), ...]
        return {"text": " ".join(w for w, *_ in spec), "words": [{"w": w, "p": p, "start": a, "end": b} for w, p, a, b in spec]}

    head = [("अभिमानी", 0.99, 5.82, 6.32), ("होते", 0.99, 6.32, 6.68), ("हैं।", 0.87, 6.68, 6.82)]
    for junk, p in (("समाप्त", 0.80), ("शून्य", 0.76), ("स्प्ब", 0.81)):
        kept, cut = strip_stray_tail([seg(head + [(junk, p, 6.82, 7.82)])])
        assert kept[0]["text"] == "अभिमानी होते हैं।" and cut == junk
    # ... also when the stray word is a segment of its own
    kept, cut = strip_stray_tail([seg(head), seg([("समाप्त", 0.8, 6.82, 7.82)])])
    assert [s["text"] for s in kept] == ["अभिमानी होते हैं।"] and cut == "समाप्त"
    # Her own words stay: a short real last word (the one real case in 1,047 decodes), a clear
    # one, and a stretched unsure word that continues her sentence instead of following it.
    for spec in (head[:2] + [("हो", 0.99, 6.4, 6.6), ("गया", 0.75, 6.6, 6.68)],
                 head + [("धन्यवाद।", 0.97, 6.9, 7.8)],
                 [("दूसरा", 0.99, 0.0, 0.4), ("युद्ध", 0.99, 0.4, 0.8), ("समाप्त", 0.7, 0.8, 1.8)]):
        kept, cut = strip_stray_tail([seg(spec)])
        assert kept[0]["text"] == seg(spec)["text"] and cut is None
    assert strip_stray_tail([]) == ([], None)


# ---- server timing guard (docs/ONE_KEY_V2.md): synthetic tone + silence -----------

def voice_clip(lead=0.45, voice=2.0, tail=3.0, noise=0.0005, seed=0):
    """Room noise, then her "voice", then room noise again. Her voice stops at lead + voice seconds.
    The voice is a pitch around 220 Hz that moves (+-50 Hz, 3 times a second) with two harmonics, at
    -17 dBFS: like speech it has no steady single peak, so asr.steady_tone does not drop it as a beep."""
    rng = np.random.default_rng(seed)

    def bed(s):
        return (rng.standard_normal(int(s * SR)) * noise).astype(np.float32)

    t = np.arange(int(voice * SR)) / SR
    phase = 2 * np.pi * (220 * t - 50 / (2 * np.pi * 3) * np.cos(2 * np.pi * 3 * t))
    v = np.sin(phase) + 0.6 * np.sin(2 * phase) + 0.4 * np.sin(3 * phase)
    tone = (0.2 * v / np.sqrt(np.mean(v ** 2)) / np.sqrt(2)).astype(np.float32)
    return np.concatenate([bed(lead), tone + bed(voice), bed(tail)])


def test_a_steady_beep_is_not_an_answer(client):
    """A beep or hum is dropped before any ear hears it (Koyal, padded, wrote "पेड़ों पर" for a tone)."""
    assert asr.steady_tone(sine(2.0)) and asr.steady_tone(sine(2.0, freq=1000.0, amp=0.05))
    assert not asr.steady_tone(voice_clip()[int(0.45 * SR): int(2.45 * SR)])
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(sine(2.0))).json()
    assert body["dropped"] and body["drop_reason"] == "tone", body


def timed(*words, nsp=0.1, lp=-0.3):
    """A fake Whisper segment from (word, start, end) triples."""
    ws = [{"w": w, "p": 0.9, "start": a, "end": b} for w, a, b in words]
    return {"text": " " + " ".join(w["w"] for w in ws), "no_speech_prob": nsp, "avg_logprob": lp,
            "n_tokens": 2 * len(ws), "words": ws}


def test_voice_end_is_the_last_loud_frame():
    assert asr.voice_end(voice_clip()) == pytest.approx(2.45, abs=0.021)
    # A clip that is voice from end to end has no floor to stand above: the guard stays off.
    assert asr.voice_end(voice_clip(lead=0.0, tail=0.0)) is None
    # the floor is the clip's own: a much noisier room gives the same answer
    assert asr.voice_end(voice_clip(noise=0.01)) == pytest.approx(2.45, abs=0.021)
    # A gap inside her answer does not end it early; only the last loud frame counts.
    gap = np.concatenate([voice_clip(tail=1.5), voice_clip(lead=0.0, voice=1.0, tail=2.0, seed=1)])
    assert asr.voice_end(gap) == pytest.approx(3.95 + 1.0, abs=0.021)
    assert asr.voice_end(np.zeros(SR, np.float32)) is None              # nothing above the floor
    assert asr.voice_end(np.random.default_rng(3).normal(0, 0.001, SR).astype(np.float32)) is None
    assert asr.voice_end(sine(0.1)) is None                              # too short for a floor


def test_koyal_words_get_the_timing_guard_and_follow_the_hinglish_merge():
    """Koyal's words (koyal_sherpa.words_of) carry times like Whisper's, so the timing guard reads
    them too; when the Hinglish merge respells words one for one, the word list follows the new
    text (a changed word is not unsure: both ears heard its sound), else it is emptied."""
    x = voice_clip()                     # her voice stops at 2.45 s
    seg = {"text": "मानव हृदय में चार कक्ष होते", "no_speech_prob": 0.0, "avg_logprob": -0.2, "n_tokens": 6,
           "words": [{"w": w, "p": 0.9, "start": a, "end": b} for w, a, b in (
               ("मानव", 0.5, 0.9), ("हृदय", 0.9, 1.3), ("में", 1.3, 1.5), ("चार", 1.5, 1.8),
               ("कक्ष", 1.8, 2.1), ("होते", 3.6, 3.9))]}
    segs, removed, _ = asr.drop_late_words([seg], x)
    assert removed == ["होते"] and segs[0]["text"] == "मानव हृदय में चार कक्ष"

    ws = [{"w": "फ़ोटोसिंथिस", "p": 0.31, "start": 0.5, "end": 1.2}, {"w": "होता", "p": 0.95, "start": 1.2, "end": 1.5}]
    new = asr.words_follow(ws, "Photosynthesis होता")
    assert [w["w"] for w in new] == ["Photosynthesis", "होता"] and new[0]["p"] == 1.0
    assert new[0]["start"] == 0.5 and new[1] is ws[1]
    assert asr.words_follow(ws, "Photo synthesis होता") == [] and asr.words_follow([], "होता") == []
    # one Koyal word became two English words (real interviews, 4 Dec): the merge's swaps say so
    k = [{"w": w, "p": 0.4, "start": a, "end": a + 0.4} for w, a in (("कभी", 0.0), ("दिसिंग,", 0.5), ("किया", 1.0))]
    new = asr.words_follow(k, "कभी this thing, किया", [("दिसिंग", "this thing", 0.65)])
    assert [w["w"] for w in new] == ["कभी", "this", "thing,", "किया"] and [w["p"] for w in new] == [0.4, 1.0, 1.0, 0.4]
    assert new[1]["start"] == new[2]["start"] == 0.5 and new[2]["end"] == 0.9
    # two Koyal words became one; a swap that does not spell the text gives nothing
    k2 = [{"w": w, "p": 0.4, "start": a, "end": a + 0.4} for w, a in (("यह", 0.0), ("फोटो", 0.5), ("सिंथेसिस", 1.0))]
    assert [w["w"] for w in asr.words_follow(k2, "यह photosynthesis", [("फोटो सिंथेसिस", "photosynthesis", 0.9)])] ==         ["यह", "photosynthesis"]
    assert asr.words_follow(k2, "वह photosynthesis", [("फोटो सिंथेसिस", "photosynthesis", 0.9)]) == []


def test_timing_guard_drops_late_invented_words():
    x = voice_clip()                     # her voice stops at 2.45 s, so the limit is 2.95 s
    real = timed(("मानव", 0.5, 0.9), ("हृदय", 0.9, 1.3), ("में", 1.3, 1.5), ("चार", 1.5, 1.8),
                 ("कक्ष", 1.8, 2.1), ("होते", 2.1, 2.3), ("हैं", 2.3, 2.45))
    tail = timed(("प्रादेशिक", 3.4, 3.9), ("समाचार", 3.9, 4.3), ("आप", 4.3, 4.4))
    segs, removed, end = asr.drop_late_words([real, tail], x)
    assert end == pytest.approx(2.45, abs=0.021)
    assert segs == [real] and removed == ["प्रादेशिक समाचार आप"]

    # Same segment: the invented words go, her words stay, the text is rebuilt from them.
    mixed = timed(*([(w["w"], w["start"], w["end"]) for w in real["words"]]
                    + [("शून्य", 3.1, 3.3), ("नमस्कार", 3.3, 3.9)]))
    segs, removed, _ = asr.drop_late_words([mixed], x)
    assert segs[0]["text"] == "मानव हृदय में चार कक्ष होते हैं" and removed == ["शून्य नमस्कार"]
    assert segs[0]["words"] == real["words"]
    assert segs[0]["no_speech_prob"] == mixed["no_speech_prob"]          # segment stats kept

    # Never a word that starts before her voice stopped, nor inside the 0.5 s grace,
    # however oddly the model stretched it ("प्रादेशिक" 2.40 -> 4.1 s is kept).
    stretched = timed(("हैं", 2.1, 2.4), ("प्रादेशिक", 2.40, 4.1), ("वाला", 2.92, 3.0), ("देर", 3.0, 3.2))
    segs, removed, _ = asr.drop_late_words([stretched], x)
    assert [w["w"] for w in segs[0]["words"]] == ["हैं", "प्रादेशिक", "वाला"] and removed == ["देर"]


def test_timing_guard_drops_a_squeezed_tail_after_her_voice():
    # The e2e case: "कलम एग्जाम खत्म" then 9 invented words crammed into 0.12 s just after her
    # voice stopped, inside the 0.5 s grace (her voice stops at 2.45 s here).
    x = voice_clip()
    hers = [("कलम", 0.5, 1.2), ("एग्जाम", 1.2, 1.8), ("खत्म", 1.8, 2.3)]
    news = [("प्रधानमंत्री", 2.58, 2.62), ("नरेन्द्र", 2.62, 2.66), ("मोदी", 2.66, 2.68), ("इस", 2.68, 2.68),
            ("महीने", 2.68, 2.7), ("की", 2.7, 2.7), ("उनतीस", 2.7, 2.7), ("तारीख", 2.7, 2.7), ("को", 2.7, 2.7)]
    segs, removed, _ = asr.drop_late_words([timed(*(hers + news))], x)
    assert segs[0]["text"] == "कलम एग्जाम खत्म" and [w["w"] for w in segs[0]["words"]] == ["कलम", "एग्जाम", "खत्म"]
    assert removed == ["प्रधानमंत्री नरेन्द्र मोदी इस महीने की उनतीस तारीख को"]
    # Its own segment goes whole; a later segment without timings is kept (nothing to judge by).
    bare = {"text": " कुछ", "no_speech_prob": 0.1, "avg_logprob": -0.3, "n_tokens": 2, "words": []}
    segs, removed, _ = asr.drop_late_words([timed(*hers), timed(*news), bare], x)
    assert [s["text"] for s in segs] == [timed(*hers)["text"], " कुछ"] and len(removed) == 1

    # Kept: words at a speaking pace after her voice end (the 0.5 s grace rule alone decides),
    # only two squeezed words, and squeezed words that start before her voice stopped.
    paced = [("और", 2.5, 2.65), ("फिर", 2.65, 2.8), ("से", 2.8, 2.92)]
    assert asr.drop_late_words([timed(*(hers + paced))], x)[1] == []
    two = [("जी", 2.6, 2.61), ("हाँ", 2.61, 2.62)]
    assert asr.drop_late_words([timed(*(hers + two))], x)[1] == []
    early = [("हैं", 2.40, 2.41), ("ना", 2.41, 2.42), ("जी", 2.42, 2.43), ("हाँ", 2.45, 2.46)]
    assert asr.drop_late_words([timed(*(hers + early))], x)[1] == []


def test_timing_guard_drops_the_squeezed_lead_in_of_an_invented_sentence():
    # The GPU e2e case (h_, l_): "कलम एग्जाम खत्म" + "मुख्यमंत्री ने कहा कि प्रधानमंत्री" squeezed in
    # just BEFORE her voice stopped, then the rest of the invented sentence after it. Timings
    # as the model gave them, shifted so her voice stops at 2.45 s (limit 2.95 s).
    x = voice_clip()
    hers = [("कलम", 0.56, 1.36), ("एग्जाम", 1.36, 1.92), ("खत्म", 1.92, 2.28)]
    lead = [("मुख्यमंत्री", 2.28, 2.32), ("ने", 2.32, 2.34), ("कहा", 2.34, 2.34), ("कि", 2.34, 2.34),
            ("प्रधानमंत्री", 2.34, 2.72)]
    late = [("नरेन्द्र", 3.1, 3.4), ("मोदी", 3.4, 3.6), ("के", 3.6, 3.7), ("नेतृत्व", 3.7, 4.0)]
    segs, removed, _ = asr.drop_late_words([timed(*(hers + lead + late))], x)
    assert segs[0]["text"] == "कलम एग्जाम खत्म" and [w["w"] for w in segs[0]["words"]] == ["कलम", "एग्जाम", "खत्म"]
    assert removed == ["मुख्यमंत्री ने कहा कि प्रधानमंत्री", "नरेन्द्र मोदी के नेतृत्व"]
    # across segments too
    segs, removed, _ = asr.drop_late_words([timed(*hers), timed(*lead), timed(*late)], x)
    assert [s["text"] for s in segs] == [timed(*hers)["text"]] and removed[0] == "मुख्यमंत्री ने कहा कि प्रधानमंत्री"

    # Never on a clip without invented words: the same squeezed words, nothing late, all kept.
    segs, removed, _ = asr.drop_late_words([timed(*(hers + lead))], x)
    assert removed == [] and len(segs[0]["words"]) == 8
    # One impossibly fast word is not enough.
    one = [("प्रधानमंत्री", 2.28, 2.30), ("जी", 2.30, 2.5)]
    segs, removed, _ = asr.drop_late_words([timed(*(hers + one + late))], x)
    assert [w["w"] for w in segs[0]["words"]] == ["कलम", "एग्जाम", "खत्म", "प्रधानमंत्री", "जी"]
    # Fast stamps well before her voice end (more than 0.5 s) are hers: kept.
    early = [("कलम", 0.56, 1.0), ("मुख्यमंत्री", 1.0, 1.02), ("ने", 1.02, 1.02), ("कहा", 1.02, 1.6), ("कि", 1.6, 2.0),
             ("उत्तर", 2.0, 2.4)]
    segs, removed, _ = asr.drop_late_words([timed(*(early + late))], x)
    assert [w["w"] for w in segs[0]["words"]] == [w for w, _, _ in early] and removed == ["नरेन्द्र मोदी के नेतृत्व"]
    # Her words at a speaking pace right before the invented part stay (about 0.2 s a syllable).
    paced = [("होते", 1.9, 2.25), ("हैं", 2.25, 2.45)]
    segs, removed, _ = asr.drop_late_words([timed(*(hers[:2] + paced + late))], x)
    assert [w["w"] for w in segs[0]["words"]] == ["कलम", "एग्जाम", "होते", "हैं"]


def test_syllables():
    # written aksharas (इस = इ + स = 2); real speech runs ~0.18 s per akshara, the bar is 0.03 s
    assert [asr.syllables(w) for w in ("मुख्यमंत्री", "ने", "कहा", "खत्म", "प्रधानमंत्री", "इस", "food", "1945")] \
        == [4, 1, 2, 2, 5, 2, 1, 1]


def test_timing_guard_changes_nothing_when_nothing_is_late():
    x = voice_clip()
    segs_in = [timed(("पौधे", 0.5, 0.9), ("धूप", 0.9, 1.3)),
               timed(("से", 1.5, 1.7), ("खाना", 1.7, 2.1), ("बनाते", 2.1, 2.4), ("हैं।", 2.4, 2.9))]
    segs, removed, _ = asr.drop_late_words(segs_in, x)
    assert segs == segs_in and removed == []
    assert segs[1]["text"] == " से खाना बनाते हैं।"                       # Whisper's own text, untouched
    # No word timestamps: nothing to judge by, so nothing is dropped.
    bare = [{"text": " कुछ भी", "no_speech_prob": 0.1, "avg_logprob": -0.3, "n_tokens": 3, "words": []}]
    assert asr.drop_late_words(bare, x)[:2] == (bare, [])
    # No voice found (silent clip): the guard stays out of it.
    late = [timed(("कुछ", 0.1, 0.4), ("और", 2.5, 2.9))]
    assert asr.drop_late_words(late, np.zeros(3 * SR, np.float32))[:2] == (late, [])


class FakeWhisper:
    """Stands in for a faster-whisper model: her words over the tone, and (when `invent`)
    two made-up words starting 0.8 s and 1.2 s after her voice stopped in the clip it got."""

    def __init__(self, invent=True, language=None, says="Plants make food."):
        self.invent, self.heard = invent, []
        self.language, self.langs = language, []      # what it "hears" when not told; what it was told
        self.says = says

    def transcribe(self, audio, **kw):
        from types import SimpleNamespace as NS
        self.heard.append(len(audio))
        self.langs.append(kw.get("language"))
        end = asr.voice_end(audio)
        said = self.says.split()
        if said == ["Plants", "make", "food."]:
            words = [("Plants", 0.5, 0.9), ("make", 0.9, 1.2), ("food.", 1.2, end)]
        else:                                          # spread over her voice
            step = (end - 0.5) / len(said)
            words = [(w, 0.5 + i * step, 0.5 + (i + 1) * step) for i, w in enumerate(said)]
        if self.invent:
            words += [("Thank", end + 0.8, end + 1.1), ("you.", end + 1.2, end + 1.4)]
        ws = [NS(word=" " + w, start=a, end=b, probability=0.9) for w, a, b in words]
        text = "".join(w.word for w in ws)
        info = NS(language=kw.get("language") or self.language) if self.language else None
        return iter([NS(text=text, no_speech_prob=0.05, avg_logprob=-0.2, tokens=[1] * 8, words=ws)]), info


@pytest.mark.parametrize("invent", [True, False])
def test_stt_reports_late_words_removed(client, monkeypatch, invent):
    fake = FakeWhisper(invent)
    monkeypatch.setattr(asr._state, "model", fake)
    for attr in ("answer_model", "hindi_model"):
        monkeypatch.setattr(asr._state, attr, None)
    r = client.post("/api/stt?lang=en&mode=answer", content=wav_bytes(voice_clip(tail=4.0)))
    body = r.json()
    assert r.status_code == 200 and not body["dropped"], body
    assert body["text"] == "Plants make food."
    assert [w["w"] for w in body["words"]] == ["Plants", "make", "food."]
    assert body["late_words_removed"] == (["Thank you."] if invent else [])


def test_hindi_answer_uses_koyal(client, monkeypatch):
    """Hindi answers come from Koyal. The Whisper models are not asked for those words."""
    fake = FakeWhisper(invent=False)
    monkeypatch.setattr(asr._state, "model", fake)
    monkeypatch.setattr(asr._state, "answer_model", None)
    monkeypatch.setattr(asr._state, "hindi_model", fake)
    monkeypatch.setattr(asr._state, "koyal", True)
    heard = []

    def hear(speech, hotwords=None):
        heard.append(hotwords)
        return {"text": "पौधे धूप से खाना बनाते हैं।", "no_speech_prob": 0.0,
                "avg_logprob": -0.2, "n_tokens": 6, "words": []}

    monkeypatch.setattr(asr.koyal_ear, "hear", hear)
    r = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(voice_clip()))
    body = r.json()
    assert r.status_code == 200 and not body["dropped"], body
    assert body["text"] == "पौधे धूप से खाना बनाते हैं।"
    assert heard == [[]] and "hotwords" not in body


def test_koyal_listens_for_the_papers_words(client, monkeypatch):
    """The hint (key words + question) gives Koyal the paper's words to listen for: the key words
    and the question's own terms, never its grammar or question words; an English subject word as
    its Devanagari spelling (Koyal writes Devanagari only)."""
    heard = []

    def hear(speech, hotwords=None):
        heard.append(hotwords)
        return {"text": "पौधे धूप से खाना बनाते हैं।", "no_speech_prob": 0.0,
                "avg_logprob": -0.2, "n_tokens": 6, "words": []}

    _koyal_says(monkeypatch, "")
    monkeypatch.setattr(asr.koyal_ear, "hear", hear)
    monkeypatch.setattr(asr.koyal_ear.koyal_sherpa, "HOTWORDS", True)     # KOYAL_HOTWORDS=1 (opt-in)
    hint = "भाप, आलिंद। Photosynthesis में मानव हृदय के कितने कक्ष होते हैं? उनके नाम बताइए।"
    body = client.post("/api/stt?lang=hi&mode=answer", params={"prompt": hint},
                       content=wav_bytes(voice_clip())).json()
    assert heard[-1] == ["भाप", "आलिंद", "फोटोसिंथेसिस", "मानव", "हृदय", "कक्ष"], heard
    assert body["hotwords"] == 6
    assert client.get("/api/health").json()["asr"]["paper_hotwords"] == "on"
    # greedy (KOYAL_HOTWORDS=0, the default): the words still reach the ear, which ignores them; the
    # answer and the health check say none were used
    monkeypatch.setattr(asr.koyal_ear.koyal_sherpa, "HOTWORDS", False)
    body = client.post("/api/stt?lang=hi&mode=answer", params={"prompt": hint},
                       content=wav_bytes(voice_clip())).json()
    assert "hotwords" not in body, body
    assert client.get("/api/health").json()["asr"]["paper_hotwords"] == "off"
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    client.post("/api/stt?lang=hi&mode=answer", params={"prompt": hint}, content=wav_bytes(voice_clip()))
    assert heard[-1] == []


def _koyal_says(monkeypatch, text):
    fake = FakeWhisper(invent=False)
    monkeypatch.setattr(asr._state, "model", fake)
    monkeypatch.setattr(asr._state, "answer_model", None)
    monkeypatch.setattr(asr._state, "hindi_model", None)
    monkeypatch.setattr(asr._state, "lane_model", None)
    monkeypatch.setattr(asr._state, "koyal", True)
    monkeypatch.setattr(asr.koyal_ear, "hear", lambda speech, hotwords=None: {
        "text": text, "no_speech_prob": 0.0, "avg_logprob": -0.2, "n_tokens": len(text.split()), "words": []})
    return fake


def test_koyal_answer_does_not_wait_for_other_students_whisper(client, monkeypatch):
    """One laptop for a room (4 Dec): while another request holds the Whisper decode lock (a reply,
    an English answer), a pure-Hindi Koyal answer still comes back. ASR_KOYAL_PARALLEL=0 restores
    the old one-at-a-time queue."""
    import threading
    _koyal_says(monkeypatch, "पौधे सूरज की रोशनी से अपना खाना बनाते हैं।")
    held, release = threading.Event(), threading.Event()

    def other_student():
        with asr._run_lock:
            held.set()
            release.wait(10)

    t = threading.Thread(target=other_student)
    t.start()
    held.wait(5)
    try:
        t0 = time.perf_counter()
        body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
        assert body["text"] == "पौधे सूरज की रोशनी से अपना खाना बनाते हैं।", body
        assert time.perf_counter() - t0 < 5
    finally:
        release.set()
        t.join()

    monkeypatch.setattr(asr, "KOYAL_PARALLEL", False)
    held.clear(); release.clear()
    t = threading.Thread(target=other_student)
    t.start()
    held.wait(5)
    done = []
    w = threading.Thread(target=lambda: done.append(
        client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()))
    w.start()
    w.join(1.0)
    assert not done            # the old way: it waits for the lock
    release.set()
    t.join()
    w.join(10)
    assert done and done[0]["text"].startswith("पौधे")


def _long_answer():
    """6.5 s of voice: longer than ALT_MAX_SECONDS, so no command double-check pass is made."""
    return voice_clip(lead=1.0, voice=6.5, tail=1.0)


# Koyal's hearing of a Hinglish answer (eval/langroute_eval.md): English written as odd Devanagari.
KOYAL_HINGLISH = "केबोर्ड और माउस इनपुट डिवाइसेस हैं।"


def test_router_off_keeps_koyal_exactly_as_before(client, monkeypatch):
    """ASR_LANG_ROUTER=off: Koyal's text stands even with English in it, nothing else listens, no route field."""
    monkeypatch.setenv("ASR_LANG_ROUTER", "off")
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")  # the paper's spelling is its own switch (next test)
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH and "route" not in body and "paper_words" not in body, body
    assert fake.heard == []                       # no Whisper pass (the clip is too long for the command check)


def test_paper_words_respell_a_subject_word_and_say_so(client, monkeypatch):
    """ASR_PAPER_WORDS on (default): Koyal's "केबोर्ड" is written the usual way, and the answer says what changed."""
    monkeypatch.setenv("ASR_LANG_ROUTER", "off")
    monkeypatch.delenv("ASR_PAPER_WORDS", raising=False)
    _koyal_says(monkeypatch, KOYAL_HINGLISH)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == "कीबोर्ड और माउस इनपुट डिवाइसेस हैं।", body
    assert body["paper_words"] == [["केबोर्ड", "कीबोर्ड", "subject"]]
    assert client.get("/api/health").json()["asr"]["paper_words"] == "on"
    # the question's spelling wins over the heard one ("कोनों" -> "कोणों"), and "3" becomes its number word
    _koyal_says(monkeypatch, "3 कोनों का योग 180 डिग्री होता है।")
    q = "एक त्रिभुज के तीनों कोणों का योग कितना होता है?"
    body = client.post("/api/stt?lang=hi&mode=answer&prompt=" + q, content=wav_bytes(_long_answer())).json()
    assert body["text"] == "तीनों कोणों का योग 180 डिग्री होता है।", body


def test_router_keeps_hindi_on_koyal_and_says_so(client, monkeypatch):
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    fake = _koyal_says(monkeypatch, "पौधे धूप से खाना बनाते हैं।")
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == "पौधे धूप से खाना बनाते हैं।", body
    assert body["route"]["lane"] == "koyal" and body["route"]["why"] == "hindi" and isinstance(body["route"]["ms"], int)
    assert fake.heard == []


def test_router_default_keeps_hinglish_on_koyal(client, monkeypatch):
    """Default (ASR_LANG_ROUTER=english): only answers Whisper hears as English leave Koyal. The
    fake model has no language ID, so this Hinglish answer stays on Koyal."""
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")  # routing only; the paper's spelling has its own test
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH, body
    assert body["route"]["lane"] == "koyal" and body["route"]["why"] in ("hinglish_kept", "no_language_id")
    assert fake.heard == []


# Koyal's hearing of an English sentence (Devanagari): 8 words, not a command.
KOYAL_ENGLISH = "द सीपीयू इज़ द ब्रेन ऑफ़ द कंप्यूटर"
LID_ENGLISH = {"p_en": 0.99, "p_hi": 0.01, "p_ur": 0.0, "top": "en", "ms": 1, "window": "full"}
WHISPER_ENGLISH = "The CPU is the brain of the computer."
WHISPER_HINGLISH = "keyboard और mouse input devices हैं।"


def _english_lane(client, monkeypatch, whisper_hears, whisper_says=WHISPER_ENGLISH):
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    fake = _koyal_says(monkeypatch, KOYAL_ENGLISH)
    fake.language, fake.says = whisper_hears, whisper_says
    monkeypatch.setattr(asr.langroute, "detect", lambda model, speech, window="full": dict(LID_ENGLISH))
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    return fake, body


def test_english_lane_lets_whisper_pick_the_language(client, monkeypatch):
    """An English sentence leaves Koyal, and the lane does NOT force language="en": forced English
    translates Hindi speech ("कलम, कितना टाइम बचा" -> "Column, how many times do you have?")."""
    fake, body = _english_lane(client, monkeypatch, whisper_hears="en")
    assert fake.langs == [None]                          # one lane decode, language left to Whisper
    assert body["text"] == WHISPER_ENGLISH, body
    assert body["route"]["lane"] == "whisper" and body["route"]["lang"] == "en"
    # the sound match of an English sentence and Koyal's Devanagari of it is rough ("सीपीयू" / "CPU"):
    # with no Hindi grammar in Koyal's text, Whisper's English stands whatever the match
    assert "lane_agree" in body["route"] and body["route"]["hi_grammar"] == 0


# Hinglish with Hindi grammar that Whisper's language ID heard as English (a blind woman's interview
# answer, 3 Dec): the English lane wrote "My mom was telling me to go to school..." -- a translation.
KOYAL_HINGLISH_TALK = "मेरी मॉम बोलती थी स्कूल में जाके उन्हें इन्फॉर्म किया जाता था"


def test_hinglish_with_hindi_grammar_stays_on_koyal(client, monkeypatch):
    """Default mode: Hindi grammar words make it Hinglish, which stays on Koyal; no English decode."""
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH_TALK)
    fake.language = "en"
    monkeypatch.setattr(asr.langroute, "detect", lambda model, speech, window="full": dict(LID_ENGLISH))
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH_TALK, body
    assert body["route"]["lane"] == "koyal" and body["route"]["why"] == "hinglish_kept"
    assert body["route"]["hi_grammar"] >= 5
    assert fake.langs == []                               # nothing decoded it again


# 11 Dec rehearsal, demo paper Q2 (an English question on a Hindi paper): Koyal's Devanagari of an English
# answer, with "अपनी कलम" x3 and "he/or/has" heard as ही/और/है (7 Hindi grammar words of 44).
KOYAL_REHEARSAL_Q2 = ("अपनी कलम लेट स्टूडेंट स्पीक हिज़ क्वेश्चन आंसर्स एंड अपनी कलम रिव्यूज़ इट टू द स्टूडेंट एंड "
                      "स्टूडेंट कैन हियर हिज़ आंसर, व्हाट्स अपनी कलम है रोड एंड ही कैन फिक्स इट इफ़ देयर इज़ सम "
                      "प्रॉब्लम और ही कैन गो टू नेक्स्ट क्वेश्चन।")
WHISPER_REHEARSAL_Q2 = ("Apni Kalam let student speak his answers and Apni Kalam reviews it to the student and "
                        "student can hear his answer what Apni Kalam has wrote and he can fix it if there is some "
                        "problem or he can go to next question.")
EN_QUESTION = "How does Apni Kalam help a blind student in an exam? Answer in four sentences."
HI_KEYWORDS = "अपनी कलम, दृष्टिहीन, परीक्षा, उत्तर पुस्तिका"     # the paper's key words, sent in front (app.js questionHint)


def test_english_question_lets_an_english_answer_with_hindi_looking_words_leave(client, monkeypatch):
    """An English question (behind Hindi key words, as the app sends it): Hindi-looking words do not keep
    the answer on Koyal; the language ID hears English and the lane's English text is saved. The same
    answer under a Hindi question stays on Koyal as before (hinglish_kept, no language ID, no decode)."""
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    fake = _koyal_says(monkeypatch, KOYAL_REHEARSAL_Q2)
    fake.language, fake.says = "en", WHISPER_REHEARSAL_Q2
    asked = []
    monkeypatch.setattr(asr.langroute, "detect",
                        lambda model, speech, window="full": asked.append(1) or dict(LID_ENGLISH))
    body = client.post("/api/stt", params={"lang": "hi", "mode": "answer", "prompt": f"{HI_KEYWORDS}। {EN_QUESTION}"},
                       content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_REHEARSAL_Q2, body
    r = body["route"]
    assert r["lane"] == "whisper" and r["lang"] == "en" and r["en_question"] is True
    assert r["hi_grammar"] >= 5 and asked == [1] and fake.langs == [None]

    body = client.post("/api/stt", params={"lang": "hi", "mode": "answer",
                                           "prompt": f"{HI_KEYWORDS}। अपनी कलम क्या है? चार वाक्यों में बताइए।"},
                       content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_REHEARSAL_Q2, body
    r = body["route"]
    assert r["lane"] == "koyal" and r["why"] == "hinglish_kept" and "en_question" not in r
    assert asked == [1] and fake.langs == [None]          # no language ID, no second decode


def test_english_question_still_never_keeps_a_translation(client, monkeypatch):
    """Hinglish answered to an English question, heard as English by the language ID, and the lane
    translates it: the translation guard still keeps Koyal's text."""
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH_TALK)
    fake.language, fake.says = "en", "My mom was telling me to go to school and she had informed me."
    monkeypatch.setattr(asr.langroute, "detect", lambda model, speech, window="full": dict(LID_ENGLISH))
    body = client.post("/api/stt", params={"lang": "hi", "mode": "answer", "prompt": EN_QUESTION},
                       content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH_TALK, body
    r = body["route"]
    assert r["en_question"] is True and r["lane"] == "koyal" and r["why"].endswith("+lane_translated")


def test_lane_never_keeps_a_translation(client, monkeypatch):
    """Hinglish mode sends it to the lane; Whisper picks English and writes a sentence that does not
    line up with what Koyal heard, while Koyal heard Hindi grammar: a translation. Koyal's text stands."""
    monkeypatch.setenv("ASR_LANG_ROUTER", "hinglish")
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH_TALK)
    fake.language, fake.says = "en", "My mom was telling me to go to school and she had informed me."
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH_TALK, body
    r = body["route"]
    assert r["lane"] == "koyal" and r["why"].endswith("+lane_translated") and r["lane_agree"] < asr.LANE_AGREE_MIN
    assert r["lane_text"].startswith("My mom was telling me")


def test_english_lane_keeps_koyal_when_whisper_hears_hindi(client, monkeypatch):
    """The language check said English but the lane's own Whisper heard Hindi: Koyal's text stands."""
    fake, body = _english_lane(client, monkeypatch, whisper_hears="hi")
    assert fake.langs == [None]
    assert body["text"] == KOYAL_ENGLISH, body
    r = body["route"]
    assert r["lane"] == "koyal" and r["why"].endswith("+lane_heard_hi") and r["lang"] == "hi"
    assert r["lane_text"] == WHISPER_ENGLISH


def test_lane_in_another_language_keeps_koyal_even_in_hinglish_mode(client, monkeypatch):
    """On a short clip Whisper may pick Urdu, Arabic, French...: that text is never kept."""
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")  # routing only; the paper's spelling has its own test
    monkeypatch.setenv("ASR_LANG_ROUTER", "hinglish")
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH)
    fake.language = "ur"
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH and body["route"]["why"].endswith("+lane_heard_ur"), body
    fake.language, fake.says = "hi", WHISPER_HINGLISH     # Hinglish written by Whisper: kept in this mode
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_HINGLISH and body["route"]["lane"] == "whisper", body


def test_router_sends_hinglish_to_the_whisper_lane(client, monkeypatch):
    monkeypatch.setenv("ASR_LANG_ROUTER", "hinglish")
    fake = _koyal_says(monkeypatch, KOYAL_HINGLISH)
    fake.says = WHISPER_HINGLISH
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_HINGLISH, body              # the Whisper lane's words
    r = body["route"]
    assert r["lane"] == "whisper" and r["koyal_text"] == KOYAL_HINGLISH and r["lang"] == "hi"
    assert len(fake.heard) == 1                               # the lane decode (the language ID failed on the fake: Hindi)


def test_router_leaves_english_papers_and_forced_ears_alone(client, monkeypatch):
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")  # routing only; the paper's spelling has its own test
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    _koyal_says(monkeypatch, KOYAL_HINGLISH)
    body = client.post("/api/stt?lang=hi&mode=answer&ear=hindi", content=wav_bytes(_long_answer())).json()
    assert body["text"] == KOYAL_HINGLISH and "route" not in body, body
    body = client.post("/api/stt?lang=en&mode=answer", content=wav_bytes(voice_clip())).json()
    assert body["text"] == "Plants make food." and "route" not in body


class TwoScriptWhisper(FakeWhisper):
    """A Whisper model that writes Devanagari when told language="hi" and English when it picks the
    language itself (language=None), the way vasista22 / turbo did on 3 Dec without Koyal."""

    def __init__(self, hindi, english, language="en"):
        super().__init__(invent=False, language=language, says=hindi)
        self.hindi, self.english = hindi, english

    def transcribe(self, audio, **kw):
        self.says = self.hindi if kw.get("language") == "hi" else self.english
        return super().transcribe(audio, **kw)


# vasista22's hearing of "Mitochondria is the powerhouse of the cell." (3 Dec, no Koyal): no
# English-looking word, no Hindi grammar word.
WHISPER_HI_ENGLISH = "मां इस पास सेल"
WHISPER_EN = "Mitochondria is the powerhouse of the cell."


def _no_koyal(monkeypatch, hindi_says, english_says=WHISPER_EN, gpu=True, lid=LID_ENGLISH, picks="en"):
    """Koyal not installed. GPU: vasista22 hears Hindi answers, turbo is the lane. CPU: turbo does both."""
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    monkeypatch.setenv("ASR_PAPER_WORDS", "off")
    small = FakeWhisper(invent=False)
    big = TwoScriptWhisper(hindi_says, english_says, language=picks)
    hindi = TwoScriptWhisper(hindi_says, english_says, language=picks) if gpu else None
    for attr, val in (("model", small), ("answer_model", big), ("answer_device", "cuda" if gpu else "cpu"),
                      ("hindi_model", hindi), ("lane_model", None), ("koyal", False)):
        monkeypatch.setattr(asr._state, attr, val)
    monkeypatch.setattr(asr.langroute, "detect", lambda model, speech, window="full": dict(lid))
    return small, big, hindi


@pytest.mark.parametrize("gpu", [True, False])
def test_no_koyal_english_answer_stays_english(client, monkeypatch, gpu):
    """Koyal not installed: the Whisper Hindi ear wrote an English sentence in Devanagari; the router
    checks its text, the language ID hears English, and the lane (Whisper picks the language) writes it."""
    small, big, hindi = _no_koyal(monkeypatch, WHISPER_HI_ENGLISH, gpu=gpu)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_EN, body
    r = body["route"]
    assert r["lane"] == "whisper" and r["lang"] == "en" and r["why"] == "no_hindi_grammar"
    assert r["hindi_text"] == WHISPER_HI_ENGLISH and "koyal_text" not in r
    if gpu:
        assert hindi.langs == ["hi"] and big.langs == [None]       # vasista22, then the turbo lane
    else:
        assert big.langs == ["hi", None]                           # turbo forced Hindi, then turbo free
    assert client.get("/api/health").json()["asr"]["lang_router_ear"] == "whisper"


def test_no_koyal_router_reads_the_text_without_the_invented_bulletin(client, monkeypatch):
    """vasista22 added a news bulletin after "Photosynthesis is the process by which plants make their
    food" (3 Dec live run); its Hindi words kept the answer on the Hindi ear. Cut first, then routed."""
    heard = "फोटोसिंथेसिस प्रोसेसिंग सनलाइट प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत है"
    small, big, hindi = _no_koyal(monkeypatch, heard, english_says="Photosynthesis is the process.")
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == "Photosynthesis is the process.", body
    assert body["route"]["hindi_text"] == "फोटोसिंथेसिस प्रोसेसिंग सनलाइट"
    assert body["hallucination_removed"] == ["प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत है"]
    # Hindi with the same tail: cut once, and the answer stays
    small, big, hindi = _no_koyal(monkeypatch, "पौधे धूप से खाना बनाते हैं प्रादेशिक समाचारों के इस बुलेटिन में आपका फिर से स्वागत है")
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == "पौधे धूप से खाना बनाते हैं" and body["route"]["why"] == "hindi" and big.langs == [], body
    assert len(body["hallucination_removed"]) == 1


def test_no_koyal_router_ignores_words_invented_after_her_voice(client, monkeypatch):
    """vasista22 added Hindi words after her voice stopped (3 Dec: 22 of them after "रेनफॉल इन इंडिया
    डिपेंड मॉनसून"); their grammar words kept the English sentence on the Hindi ear. The timing guard
    runs on the router's copy too."""
    from types import SimpleNamespace as NS
    small, big, hindi = _no_koyal(monkeypatch, WHISPER_HI_ENGLISH)
    inner = hindi.transcribe

    def with_tail(audio, **kw):
        segs, info = inner(audio, **kw)
        segs = list(segs)
        if kw.get("language") == "hi":
            end = asr.voice_end(audio)
            tail = [NS(word=" " + w, start=end + 1.0 + 0.3 * i, end=end + 1.25 + 0.3 * i, probability=0.5)
                    for i, w in enumerate("यह जानकारी हमें बहुत पसंद है और हम इसे सुनते रहेंगे".split())]
            s = segs[0]
            segs = [NS(text=s.text + "".join(w.word for w in tail), no_speech_prob=s.no_speech_prob,
                       avg_logprob=s.avg_logprob, tokens=s.tokens, words=list(s.words) + tail)]
        return iter(segs), info
    monkeypatch.setattr(hindi, "transcribe", with_tail)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_EN, body
    assert body["route"]["hindi_text"] == WHISPER_HI_ENGLISH and body["route"]["why"] == "no_hindi_grammar"


def test_no_koyal_english_already_in_latin_is_decoded_once(client, monkeypatch):
    """CPU, no Koyal: turbo forced to Hindi already wrote the English sentence in English; it stands
    and nothing decodes it again (that second decode cost ~11 s on a CPU, 3 Dec)."""
    small, big, hindi = _no_koyal(monkeypatch, "the CPU is the brain of the computer", gpu=False)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == "the CPU is the brain of the computer", body
    assert body["route"]["why"] == "already_english" and big.langs == ["hi"]


def test_no_koyal_hindi_and_hinglish_stay(client, monkeypatch):
    """Hindi speech (the language ID says Hindi) and Hinglish with grammar words keep the Hindi ear's text."""
    small, big, hindi = _no_koyal(monkeypatch, WHISPER_HI_ENGLISH, lid={**LID_ENGLISH, "p_en": 0.02, "p_hi": 0.97})
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_HI_ENGLISH and body["route"]["why"] == "hindi" and big.langs == [], body
    hinglish = "हिमालय इंडिया के नॉर्थ में है और यह बहुत ऊंचे माउंटेन है"
    small, big, hindi = _no_koyal(monkeypatch, hinglish)
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == hinglish and body["route"]["lane"] == "koyal" and big.langs == [], body


def test_no_koyal_lane_that_hears_hindi_keeps_the_hindi_ear(client, monkeypatch):
    """The language ID said English but the lane's Whisper picked Hindi: the Hindi ear's text stands."""
    small, big, hindi = _no_koyal(monkeypatch, WHISPER_HI_ENGLISH, picks="hi")
    body = client.post("/api/stt?lang=hi&mode=answer", content=wav_bytes(_long_answer())).json()
    assert body["text"] == WHISPER_HI_ENGLISH and body["route"]["why"].endswith("+lane_heard_hi"), body


def test_english_and_maths_stay_off_koyal(client, monkeypatch):
    fake = FakeWhisper(invent=False)
    monkeypatch.setattr(asr._state, "model", fake)
    monkeypatch.setattr(asr._state, "answer_model", fake)
    monkeypatch.setattr(asr._state, "answer_device", "cuda")
    monkeypatch.setattr(asr._state, "hindi_model", None)
    monkeypatch.setattr(asr._state, "koyal", True)

    def boom(_speech, hotwords=None):
        raise AssertionError("Koyal was asked for an English or maths answer")

    monkeypatch.setattr(asr.koyal_ear, "hear", boom)
    en = client.post("/api/stt?lang=en&mode=answer", content=wav_bytes(voice_clip()))
    assert en.status_code == 200 and en.json()["text"] == "Plants make food."
    maths = client.post("/api/stt?lang=hi&mode=answer&math=1", content=wav_bytes(voice_clip()))
    assert maths.status_code == 200 and maths.json()["text"] == "Plants make food."
    assert fake.heard[0] < 4 * SR       # the model got the trimmed clip, not the 6.45 s one


def test_command_double_check_judges_her_speech_not_the_clip(client, monkeypatch):
    # Key mode: a 1.5 s command arrives as a 4.4 s clip (quiet before, her key hold after).
    # The command-vocabulary listen (alt_text) must still run: it is what recovers "Kalam"
    # when noise swallowed it (e2e d_, 2026-11-28). A long answer still gets no second listen.
    fake = FakeWhisper(invent=False)
    monkeypatch.setattr(asr._state, "model", fake)
    for attr in ("answer_model", "hindi_model"):
        monkeypatch.setattr(asr._state, attr, None)
    short = voice_clip(lead=0.9, voice=1.5, tail=4.0)                  # 6.4 s clip, 1.5 s voice
    body = client.post("/api/stt?lang=en&mode=answer", content=wav_bytes(short)).json()
    assert body["duration"] > asr.ALT_MAX_SECONDS and len(fake.heard) == 2 and body.get("alt_text"), body
    fake.heard.clear()
    # a real answer: 7 s of voice in two parts with a pause between them
    long = np.concatenate([voice_clip(lead=0.5, voice=3.5, tail=1.0), voice_clip(lead=0.0, voice=3.5, tail=1.0, seed=1)])
    body = client.post("/api/stt?lang=en&mode=answer", content=wav_bytes(long)).json()
    assert len(fake.heard) == 1 and "alt_text" not in body, body


# ---- teacher papers (server/papers.py, teacher.html) ----------------------------

def test_teacher_paper_create_list_get_update_delete(client):
    qs = [{"text": f"प्रश्न {i}: पौधे भोजन कैसे बनाते हैं?", "marks": (i % 3) + 1} for i in range(1, 19)]
    r = client.post("/api/papers", json={"title": "Science Unit Test 2", "lang": "hi", "questions": qs,
                                         "minutes": 90, "instructions": "सभी प्रश्न अनिवार्य हैं।"})
    assert r.status_code == 200, r.text
    pid = r.json()["id"]
    assert pid.startswith("t-science-unit-test-2-")
    papers = client.get("/api/papers").json()
    assert papers[0]["id"] == pid and papers[0]["source"] == "teacher"        # newest teacher paper first
    assert {p["source"] for p in papers[1:]} == {"sample"}                      # samples still listed
    got = client.get(f"/api/papers/{pid}").json()
    assert len(got["questions"]) == 18 and got["questions"][0].startswith("प्रश्न 1")
    assert got["marks"] == [(i % 3) + 1 for i in range(1, 19)] and got["total_marks"] == sum((i % 3) + 1 for i in range(1, 19))
    assert got["minutes"] == 90 and got["instructions"] == "सभी प्रश्न अनिवार्य हैं।"
    # update: 3 questions, one without marks; empty rows are skipped
    r = client.put(f"/api/papers/{pid}", json={"title": "Science Unit Test 2", "lang": "hi", "questions": [
        {"text": "A", "marks": 5}, {"text": "  ", "marks": 2}, {"text": "B", "marks": None}, {"text": "C", "marks": "10"}]})
    assert r.status_code == 200, r.text
    got = client.get(f"/api/papers/{pid}").json()
    assert got["questions"] == ["A", "B", "C"] and got["marks"] == [5, None, 10] and got["total_marks"] == 15
    # a session keeps its own copy, marks included
    sid = client.post("/api/sessions", json={"student": "Meena", "paper_id": pid, "minutes": 30, "extra": 0,
                                              "lang": "hi"}).json()["id"]
    assert client.get(f"/api/sessions/{sid}").json()["session"]["paper"]["marks"] == [5, None, 10]
    assert client.delete(f"/api/papers/{pid}").json() == {"deleted": pid}
    assert client.get(f"/api/papers/{pid}").status_code == 404
    assert client.get(f"/api/sessions/{sid}").json()["session"]["paper"]["questions"] == ["A", "B", "C"]


def test_teacher_paper_validation_and_samples_are_read_only(client):
    ok = {"title": "T", "lang": "en", "questions": [{"text": "Q", "marks": 1}]}
    for bad, code in (({**ok, "title": "  "}, "no_title"), ({**ok, "lang": "fr"}, "bad_lang"),
                      ({**ok, "questions": []}, "no_questions"), ({**ok, "questions": [{"text": " "}]}, "no_questions"),
                      ({**ok, "questions": [{"text": "Q", "marks": -1}]}, "bad_marks"),
                      ({**ok, "questions": [{"text": "Q", "marks": 2.5}]}, "bad_marks"),
                      ({**ok, "questions": [{"text": "Q", "marks": "five"}]}, "bad_marks"),
                      ({**ok, "minutes": 0}, "bad_minutes"),
                      ({**ok, "questions": [{"text": "Q"}] * 201}, "too_many_questions"),
                      ({**ok, "questions": [{"text": "x" * 3001}]}, "question_too_long")):
        r = client.post("/api/papers", json=bad)
        assert r.status_code == 400 and r.json()["error"] == code, (code, r.text)
    assert client.post("/api/papers", content=b"not json", headers={"Content-Type": "application/json"}).status_code == 422
    # sample papers cannot be changed or deleted, and ids cannot escape the folder
    assert client.delete("/api/papers/science-hi").status_code == 404
    assert client.put("/api/papers/science-hi", json=ok).status_code == 404
    assert client.delete("/api/papers/..%2F..%2Fx").status_code == 404
    assert client.get("/api/papers/science-hi").json()["source"] == "sample"
    # a question paper of 3 or of 30 questions: any length
    for n in (3, 30):
        pid = client.post("/api/papers", json={**ok, "questions": [{"text": f"Q{i}"} for i in range(n)]}).json()["id"]
        assert len(client.get(f"/api/papers/{pid}").json()["questions"]) == n


def test_question_marks_never_go_above_the_papers_max_marks(client):
    # a tester saved 300 + 100 marks on a paper of 100 (2026-11-29): no row and no total above the max
    base = {"title": "Max", "lang": "hi", "max_marks": 100}
    for qs, code in (([300, 100], "question_over_max"), ([101], "question_over_max"), ([60, 50], "marks_over_max")):
        r = client.post("/api/papers", json={**base, "questions": [{"text": f"Q{i}", "marks": m} for i, m in enumerate(qs)]})
        assert r.status_code == 400 and r.json()["error"] == code, (qs, r.text)
    ok = client.post("/api/papers", json={**base, "questions": [{"text": "Q1", "marks": 60}, {"text": "Q2", "marks": 40}]})
    assert ok.status_code == 200, ok.text
    pid = ok.json()["id"]
    r = client.put(f"/api/papers/{pid}", json={**base, "questions": [{"text": "Q1", "marks": 60}, {"text": "Q2", "marks": 41}]})
    assert r.status_code == 400 and r.json()["error"] == "marks_over_max"          # edits are checked too
    short = client.post("/api/papers", json={**base, "questions": [{"text": "Q1", "marks": 30}, {"text": "Q2"}]})
    assert short.status_code == 200                                                # fewer is fine (marks not typed in yet)


def test_teacher_paper_max_marks_is_kept_apart_from_the_row_total(client):
    # the paper says "Max. Marks: 40" but its rows add up to 21 (teacher.html shows 21 / 40)
    ok = {"title": "Max test", "lang": "en", "questions": [{"text": "Q1", "marks": 10}, {"text": "Q2", "marks": 11}]}
    pid = client.post("/api/papers", json={**ok, "max_marks": 40}).json()["id"]
    got = client.get(f"/api/papers/{pid}").json()
    assert got["max_marks"] == 40 and got["total_marks"] == 21
    assert client.put(f"/api/papers/{pid}", json={**ok, "max_marks": None}).status_code == 200
    assert client.get(f"/api/papers/{pid}").json()["max_marks"] is None          # optional
    assert client.put(f"/api/papers/{pid}", json={**ok, "max_marks": "80"}).status_code == 200
    assert client.get(f"/api/papers/{pid}").json()["max_marks"] == 80
    for bad in (-1, 1001, 2.5, "lots"):
        r = client.post("/api/papers", json={**ok, "max_marks": bad})
        assert r.status_code == 400 and r.json()["error"] == "bad_max_marks", (bad, r.text)
    assert client.get("/api/papers/science-hi").json()["max_marks"] is None     # samples: none stated


def test_exam_code_opens_the_paper_for_the_whole_room(client):
    # every paper gets a 6-digit exam code; the teacher gives it to the room, each student says it
    ok = {"title": "Code test", "lang": "hi", "questions": [{"text": "Q1", "marks": 2}], "minutes": 45}
    pid = client.post("/api/papers", json=ok).json()["id"]
    code = client.get(f"/api/papers/{pid}").json()["code"]
    assert len(code) == 6 and code.isdigit() and code[0] != "0"
    assert client.get(f"/api/papers/by-code/{code}").json()["id"] == pid
    assert client.get(f"/api/papers/by-code/{code[:3]} {code[3:]}").json()["id"] == pid      # spaces are fine
    deva = "".join("०१२३४५६७८९"[int(c)] for c in code)
    assert client.get(f"/api/papers/by-code/{deva}").json()["id"] == pid                      # Devanagari digits too
    # the code survives edits (students in the room already have it); many students, one code
    assert client.put(f"/api/papers/{pid}", json={**ok, "title": "Code test v2"}).status_code == 200
    assert client.get(f"/api/papers/{pid}").json()["code"] == code
    for _ in range(3):
        assert client.get(f"/api/papers/by-code/{code}").json()["title"] == "Code test v2"
    # codes are unique, never start with 0, and unknown codes say so
    other = client.post("/api/papers", json={**ok, "title": "Another"}).json()["id"]
    assert client.get(f"/api/papers/{other}").json()["code"] != code
    for bad in ("000000", "12345", "1234567", "abcdef"):
        r = client.get(f"/api/papers/by-code/{bad}")
        assert r.status_code == 404 and r.json()["error"] == "no_paper_for_code", bad
    # the sample papers have fixed codes; a session keeps the code with its copy of the paper
    assert client.get("/api/papers/by-code/472913").json()["id"] == "science-hi"
    assert client.get("/api/papers/by-code/482913").status_code == 404           # its old code (had an 8)
    sid = client.post("/api/sessions", json={"student": "", "paper_id": pid, "minutes": 45, "extra": 15, "lang": "hi"}).json()["id"]
    assert client.get(f"/api/sessions/{sid}").json()["session"]["paper"]["code"] == code
    assert client.delete(f"/api/papers/{pid}").status_code == 200
    assert client.get(f"/api/papers/by-code/{code}").status_code == 404


def test_exam_codes_never_use_6_or_8(client):
    # "छह" was heard as "चार" and "आठ" as "एक": codes leave both out, and the ear does not listen for them
    from server import papers as P
    codes = {main.papers_store._new_code(set()) for _ in range(400)}
    assert all(len(c) == 6 and c[0] != "0" and not set(c) & {"6", "8"} for c in codes)
    assert P.CODE_DIGITS == "".join(str(d) for d in asr.CODE_DIGITS)
    assert all(P.sayable(p["code"]) for p in main.papers_store.samples())
    # a paper saved with a 6 or 8 in its code gets a new one, once
    pid = client.post("/api/papers", json={"title": "Six", "lang": "hi", "questions": [{"text": "Q"}]}).json()["id"]
    f = main.papers_store.dir / f"{pid}.json"
    raw = json.loads(f.read_text("utf-8"))
    raw["code"] = "486913"
    f.write_text(json.dumps(raw), "utf-8")
    code = client.get(f"/api/papers/{pid}").json()["code"]
    assert P.sayable(code) and client.get(f"/api/papers/{pid}").json()["code"] == code


def test_old_teacher_paper_gets_an_exam_code_once(client):
    pid = client.post("/api/papers", json={"title": "Old", "lang": "en", "questions": [{"text": "Q"}]}).json()["id"]
    f = main.papers_store.dir / f"{pid}.json"
    raw = json.loads(f.read_text("utf-8"))
    raw.pop("code")                                    # as saved before exam codes existed
    f.write_text(json.dumps(raw), "utf-8")
    code = client.get(f"/api/papers/{pid}").json()["code"]
    assert code and client.get(f"/api/papers/{pid}").json()["code"] == code      # stored, not re-rolled
    assert json.loads(f.read_text("utf-8"))["updated"] == raw["updated"]          # not shown as an edit


def test_command_double_check_keeps_one_sentence():
    # heavy noise: the command-vocabulary listen looped (e2e d_, 2026-11-28)
    assert asr.first_sentence("कलम, पिछला सवाल। कलम, पिछला सवाल। कलम, पि") == "कलम, पिछला सवाल।"
    assert asr.first_sentence("Kalam, next question. Kalam, next") == "Kalam, next question."
    assert asr.first_sentence("कलम, अगला सवाल") == "कलम, अगला सवाल"      # no end mark: all of it
    assert asr.first_sentence("") == "" and asr.ALT_MAX_TOKENS == 32


# ---- who may read and write (server/access.py, 2 Dec 2026) -----------------------------

def _exam(client):
    return client.post("/api/sessions", json={"student": "Asha", "paper_id": "science-hi", "minutes": 30,
                                              "extra": 0, "lang": "hi"}).json()


def test_only_the_exams_own_tab_can_write_it(client, tmp_path):
    a, b = _exam(client), _exam(client)
    injected = {"type": "line_saved", "data": {"q": 1, "text": "किसी और का लिखा", "clip_id": "x"}}
    url = f"/api/sessions/{a['id']}/events"
    assert client.post(url, json=injected).status_code == 403                                   # no key
    assert client.post(url, json=injected, headers={"X-Kalam-Key": b["key"]}).status_code == 403  # another exam's key
    assert client.post(url, json=injected, headers={"X-Kalam-Key": "A" * 32}).status_code == 403
    clip_url = f"/api/sessions/{a['id']}/clips?kind=answer"
    assert client.post(clip_url, content=wav_bytes(sine(0.3))).status_code == 403
    assert client.get(f"/api/sessions/{a['id']}").json()["lines"] == []                        # nothing got in
    assert client.post(url, json=injected, headers={"X-Kalam-Key": a["key"]}).status_code == 200
    # the key is kept only as its hash, never in the record, the log or the answer sheet
    d = tmp_path / "sessions" / a["id"]
    assert a["key"] not in (d / "session.json").read_text("utf-8") + (d / "log.jsonl").read_text("utf-8")
    assert a["key"] not in client.get(f"/api/sessions/{a['id']}").text
    assert (d / "key.sha256").read_text("ascii") == hashlib.sha256(a["key"].encode()).hexdigest()


def test_teacher_pin_guards_papers_and_past_exams(client):
    a = _exam(client)
    clip = client.post(f"/api/sessions/{a['id']}/clips?kind=answer", content=wav_bytes(sine(0.3)),
                       headers={"X-Kalam-Key": a["key"]}).json()["clip_id"]
    paper = {"title": "Test", "lang": "hi", "questions": ["एक", "दो"]}
    # no PIN set: as before
    assert client.get("/api/teacher").json() == {"pin_set": False, "from_env": False, "ok": True, "locked": False}
    assert client.get("/api/sessions").status_code == 200
    assert client.post("/api/teacher/pin", json={"pin": "12"}).json()["error"] == "bad_pin"
    assert client.post("/api/teacher/pin", json={"pin": "4321"}).status_code == 200
    pin = {"X-Kalam-Pin": "4321"}
    # now papers, the exam list and other exams need it
    assert client.post("/api/papers", json=paper).status_code == 403
    pid = client.post("/api/papers", json=paper, headers=pin).json()["id"]
    assert client.put(f"/api/papers/{pid}", json=paper).status_code == 403
    assert client.delete(f"/api/papers/{pid}").status_code == 403
    assert client.get("/api/sessions").status_code == 403
    assert client.get("/api/sessions", headers=pin).status_code == 200
    assert client.get(f"/api/sessions/{a['id']}").status_code == 403
    assert client.get(f"/api/sessions/{a['id']}/clips/{clip}").status_code == 403
    assert client.get(f"/api/sessions/{a['id']}", headers=pin).status_code == 200
    # her own tab reads her own exam with its key, no PIN
    assert client.get(f"/api/sessions/{a['id']}", headers={"X-Kalam-Key": a["key"]}).status_code == 200
    assert client.get(f"/api/sessions/{a['id']}/clips/{clip}", headers={"X-Kalam-Key": a["key"]}).status_code == 200
    # students still find a paper by its exam code, and papers still list for the setup screen
    assert client.get("/api/papers").status_code == 200
    # changing the PIN needs the old one; five wrong PINs lock checks for a minute
    assert client.post("/api/teacher/pin", json={"pin": "5555", "old": "0000"}).json()["error"] == "wrong_pin"
    for _ in range(4):
        client.get("/api/sessions", headers={"X-Kalam-Pin": "9999"})
    assert client.get("/api/sessions", headers=pin).status_code == 403        # locked, even with the right PIN
    assert client.get("/api/teacher").json()["locked"] is True


def test_teacher_pin_from_the_environment(client, monkeypatch):
    monkeypatch.setenv("KALAM_TEACHER_PIN", "2468")
    assert client.get("/api/teacher").json()["from_env"] is True
    assert client.post("/api/teacher/pin", json={"pin": "1357", "old": "2468"}).json()["error"] == "pin_from_env"
    assert client.get("/api/sessions").status_code == 403
    assert client.get("/api/sessions", headers={"X-Kalam-Pin": "2468"}).status_code == 200


def test_fix_reads_her_recording_only_with_her_key(client, monkeypatch):
    a = _exam(client)
    clip = client.post(f"/api/sessions/{a['id']}/clips?kind=answer", content=wav_bytes(sine(0.3)),
                       headers={"X-Kalam-Key": a["key"]}).json()["clip_id"]
    seen = []
    monkeypatch.setattr(asr, "status", lambda: {"ready": True, "loading": False, "error": None})
    monkeypatch.setattr(asr, "transcribe", lambda *args: seen.append(args[12]) or {"text": ""})   # orig
    q = f"/api/stt?lang=hi&mode=fix&line=x&session={a['id']}&clip={clip}"
    client.post(q, content=wav_bytes(sine(0.3)))
    client.post(q, content=wav_bytes(sine(0.3)), headers={"X-Kalam-Key": a["key"]})
    assert seen[0] is None and seen[1] is not None      # someone else: never her recording


def test_student_mode_name_comes_from_her_voice(client):
    # student mode: no typed name; the name she confirms in practice goes on her answer book
    made = client.post("/api/sessions", json={"student": "Student", "paper_id": "science-hi", "minutes": 60,
                                               "extra": 20, "lang": "hi"}).json()
    sid = made["id"]
    assert client.post(f"/api/sessions/{sid}/events", json={"type": "student_name", "data": {"name": "प्रिया  शर्मा"}},
                       headers={"X-Kalam-Key": made["key"]}).status_code == 200
    s = client.get(f"/api/sessions/{sid}").json()["session"]
    assert s["student"] == "प्रिया शर्मा" and s["student_from"] == "voice"
    assert any(e["type"] == "student_name" for e in client.get(f"/api/sessions/{sid}").json()["log"])
    assert client.get("/api/sessions").json()[0]["student"] == "प्रिया शर्मा"
    # a name the invigilator typed is never replaced
    made2 = client.post("/api/sessions", json={"student": "Meena Kumari", "paper_id": "science-hi", "minutes": 60,
                                                "extra": 0, "lang": "hi"}).json()
    sid2 = made2["id"]
    client.post(f"/api/sessions/{sid2}/events", json={"type": "student_name", "data": {"name": "मीना"}},
                headers={"X-Kalam-Key": made2["key"]})
    assert client.get(f"/api/sessions/{sid2}").json()["session"]["student"] == "Meena Kumari"


# ---- maths papers (2026-11-30) --------------------------------------------------------

def test_maths_paper_flag_from_title_or_teacher(client):
    q = [{"text": "हल कीजिए: x² + 2x = 8", "marks": 3}]
    by_title = client.post("/api/papers", json={"title": "गणित, इकाई परीक्षा", "lang": "hi", "questions": q}).json()["id"]
    ticked = client.post("/api/papers", json={"title": "Unit Test 4", "lang": "hi", "questions": q, "math": True}).json()["id"]
    unticked = client.post("/api/papers", json={"title": "Maths Unit Test", "lang": "en", "questions": q, "math": False}).json()["id"]
    plain = client.post("/api/papers", json={"title": "Science Unit Test", "lang": "hi", "questions": q}).json()["id"]
    got = {p["id"]: p["math"] for p in client.get("/api/papers").json()}
    assert got[by_title] is True and got[ticked] is True
    assert got[unticked] is False, "the teacher's choice wins over the title"
    assert got[plain] is False
    assert all(p["math"] is False for p in client.get("/api/papers").json() if p["source"] == "sample" and p["id"] != "maths-hi")


def test_cut_loops_keeps_one_copy():
    from server.asr import cut_loops
    seg = lambda t: [{"text": t, "words": [], "n_tokens": 5}]
    out, cut = cut_loops(seg("एक्स स्क्वेयर प्लस 2 एक्स एक्स एक्स एक्स एक्स एक्स"))
    assert out[0]["text"] == "एक्स स्क्वेयर प्लस 2 एक्स" and cut
    a = "एक्स बराबर माइनस बी प्लस माइनस बी का वर्ग"
    out, cut = cut_loops(seg(f"{a} {a.replace('बी', 'बी')}"))
    assert out[0]["text"] == a
    for keep in ["x प्लस x प्लस 2", "2 बटा 3 प्लस 1 बटा 3 बराबर 1", "दो दो चार"]:
        out, cut = cut_loops(seg(keep))
        assert out[0]["text"] == keep and not cut


# Regression (a tester's practice clip, GPU fan on, 30 Nov): "कलम मदद" + an invented newsreader line
# squeezed into 0.38 s; the fan kept "her voice" going to the clip's end, so the voice-end rules missed it.
def test_drop_noisy_squeeze_cuts_a_crammed_tail_without_a_voice_end():
    from server.asr import drop_noisy_squeeze

    def seg(spec):
        return {"text": " ".join(w for w, *_ in spec), "words": [{"w": w, "p": 0.9, "start": a, "end": b} for w, a, b in spec]}

    spec = [("कलम", 0.3, 1.74), ("मदद", 1.74, 2.44), ("प्रधानमंत्री", 2.68, 2.86), ("नरेन्द्र", 2.86, 2.98), ("मोदी", 2.98, 3.06),
            ("इस", 3.06, 3.06), ("महीने", 3.06, 3.06), ("की", 3.06, 3.06), ("उनतीस", 3.06, 3.06), ("तारीख", 3.06, 3.06), ("को", 3.06, 3.06)]
    kept, cut = drop_noisy_squeeze([seg(spec)])
    assert kept[0]["text"] == "कलम मदद" and cut == "प्रधानमंत्री नरेन्द्र मोदी इस महीने की उनतीस तारीख को"
    # Real speech stays: normal word lengths, or a fast ending with fewer than 3 zero-length words.
    real = [("पौधे", 0.0, 0.4), ("सूरज", 0.4, 0.8), ("की", 0.8, 0.95), ("रोशनी", 0.95, 1.4), ("से", 1.4, 1.5), ("खाना", 1.5, 1.9)]
    assert drop_noisy_squeeze([seg(real)]) == ([seg(real)], None)
    fast = real + [("बनाते", 1.9, 1.92), ("हैं", 1.92, 1.92), ("और", 1.92, 1.95), ("बढ़ते", 1.95, 1.97), ("हैं", 1.97, 1.97)]
    assert drop_noisy_squeeze([seg(fast)])[1] is None
    assert drop_noisy_squeeze([]) == ([], None)


# Fix one word ("भाव नहीं भाप", 30 Nov): the pure parts of server/wordfix.py and server/lexicon.py.
def test_wordfix_parse_locate_swap():
    from server import wordfix as F
    assert F.parse_fix("भाव नहीं भाप") == ("भाव", "नहीं", "भाप")
    assert F.parse_fix("भाव नहीं, भाप") == ("भाव", "नहीं", "भाप")
    assert F.parse_fix("भाव नहीं बल्कि भाप है") == ("भाव", "नहीं", "भाप")
    assert F.parse_fix("आलन की जगह आलिंद") == ("आलन", "की जगह", "आलिंद")
    assert F.parse_fix("bhaav nahi bhaap") == ("bhaav", "nahi", "bhaap")
    for reply in ("गलत नहीं है", "सही नहीं है", "नहीं, गलत है", "नहीं", "गलत है", "ये सही नहीं", "सही है"):
        assert F.parse_fix(reply) is None and F.parse_fix(reply, strict=False) is None, reply
    assert F.parse_fix("भाव नहीं") is None and F.parse_fix("भाव नहीं", strict=False) == ("भाव", "नहीं", "")
    line = "वाष्पीकरण से पानी भाव बनकर ऊपर जाता है और बादल बनते हैं"
    assert F.locate("भाव", line) == 3 and F.locate("भाग", line) == 3 and F.locate("कमल", line) is None
    assert F.locate("थलचट", "पूरी नदी में थलचट फैला देगी") == 3
    assert F.swap("भाव,", "भाप") == "भाप," and F.swap("भाव", "भाप") == "भाप" and F.swap("(भाव)।", "भाप") == "(भाप)।"


def test_lexicon_sound_alikes_when_installed():
    from server import lexicon as L, wordfix as F
    assert L.sound_key("तलछट") == L.sound_key("थलचट") == "TLCT" and L.sound_key("भाप") != L.sound_key("भाव")
    if not L.available():
        pytest.skip("Hindi word list not installed (python server/fetch_models.py)")
    assert L.known("भाप") and L.known("संश्लेषण") and not L.known("संश्वेषण")
    for wrong, right in (("थलचट", "तलछट"), ("संश्वेषण", "संश्लेषण"), ("गृह", "ग्रह"), ("भाव", "भाप"), ("कम", "काम")):
        c = F.candidates(wrong, wrong)
        assert right in c and wrong not in c, (wrong, right)
    assert "भा" not in F.candidates("भाव", ["भाव", "भा"]), "no fragments from the ear's lower guesses"


# Word-fix bench (4 Dec, 97 real one-word errors on FLEURS): split words, English words in Latin
# letters, and spellings of one sound were where fixes were lost ("अरोरा नहीं ऑरोरा", "केल्सियम नहीं कैल्शियम").
def test_wordfix_split_words_latin_and_one_sound():
    from server import wordfix as F
    # the ear split one word in two: the joined form first, then the last token alone
    assert F.fix_options("मोर को नहीं मोर को.")[0][0] == "मोरको"
    assert F.fix_options("मोर को नहीं मोर को.")[-1][0] == "को"
    assert F.fix_options("भाव नहीं बल्कि भाप है") == [("भाव", "नहीं", "भाप")]
    assert F.fix_options("केल्सियम नहीं, केल्शियम।") == [("केल्सियम", "नहीं", "केल्शियम")], "no danda on the word"
    assert F.fix_options("गलत नहीं है") == [] and F.fix_options("सही है") == []
    assert F.locate("मोरको", "मोरको एक देश है") == 0
    # an English word the ear wrote in Latin letters is found by its sound; a short one is not guessed
    line = "यह अरोरा बोरेलिस को देखने का अच्छा अवसर है"
    assert F.locate("aurora", line) == 1 and F.locate("Skyline", "शहर की स्काईलाइन सुंदर है") == 2
    assert F.locate("is", line) is None and F.locate("Photosynthesis", line) is None
    # spellings of one sound share a group; real vowel differences do not
    assert F.sound_group("केल्सियम") == F.sound_group("कैल्शियम") == F.sound_group("केलशियम")
    assert F.sound_group("औरोरा") == F.sound_group("ऑरोरा") == F.sound_group("aurora") != F.sound_group("अरोरा")
    assert len({F.sound_group(w) for w in ("दिन", "दान", "दून")}) == 3 and F.sound_group("जगा") != F.sound_group("जग")
    # which spelling: the school-subject one, else a dictionary word
    assert F.best_spelling(["केल्शियम", "कैल्सियम", "कैल्शियम"]) == "कैल्शियम"


def test_wordfix_one_sound_candidates_when_installed():
    from server import lexicon as L, wordfix as F
    if not L.available():
        pytest.skip("Hindi word list not installed (python server/fetch_models.py)")
    assert F.best_spelling(["औरोरा", "ओरोरा", "ऑरोरा"]) == "ऑरोरा", "an unknown spelling gives way to the known one"
    assert F.best_spelling(["भाप", "भाव"]) == "भाप", "a dictionary word on top stays"
    # she said a different sound: the wrong word's own sound-alikes are out ("आरोरा" for "अरोरा")
    c = F.candidates("अरोरा", ["औरोरा"])
    assert "ऑरोरा" in c and "आरोरा" not in c and "अरोरा" not in c
    # only the spelling was wrong: its other spellings stay in
    c = F.candidates("केल्सियम", ["केल्शियम"])
    assert "कैल्शियम" in c and "केल्सियम" not in c
    # a joined hearing that is no real word is not offered as her word
    assert F.fix_options("एडन बूप नहीं, एडन अबूप")[0] == ("एडनबूप", "नहीं", "")
    assert F.fix_options("बेतर तीब नहीं, बेतर तीब.")[0] == ("बेतरतीब", "नहीं", "बेतरतीब")


# 5 Dec real voices: "वाला नहीं वाले" (the app heard "वाले") was changed to "वाल". The app's own
# hearing of her reply may stop a change (asr.FIX_EARS_VETO), only when it is clear.
def test_fix_app_hearing_names_one_real_right_word_for_the_same_spot():
    from server import lexicon as L
    from server.asr import _said_right_word, _sounds_far, _veto_key
    if not L.available():
        pytest.skip("Hindi word list not installed (python server/fetch_models.py)")
    said = lambda *a: _said_right_word(*a)[0]
    line = "ये वाला पौधा असभ्य है"
    assert _said_right_word("वाला नहीं वाले।", line, 1, "वाला") == ("वाले", False)
    assert said("वाला नहीं, वाले", line, 1, "वाला") == "वाले"
    assert said("वाला नहीं वाले।", line, 2, "पौधा") == "", "another word of her line"
    assert said("वाला नहीं", line, 1, "वाला") == "", "no right word"
    assert said("वाला नहीं वाला", line, 1, "वाला") == "", "the wrong word itself"
    assert said("शेरो नहीं शेरो।", "शेयरों की तरह", 0, "शेयरों") == "", "both heard alike: no news"
    assert said("अशब्द नहीं, असब्ध है।", line.replace("असभ्य", "अशब्द"), 4, "अशब्द") == "", "alike too (asbd)"
    assert said("बाला नहीं बाली।", line, 1, "वाला") == "बाली"
    assert said("वाला नहीं, वाले है।", line, 1, "वाला") == "वाले", "है after the word does not count"
    assert said("बाला नहीं बालिक", line, 1, "वाला") == "बालिक", "found; score_fix asks if it is a word"
    from server import wordfix as F
    assert F._real_word("वाले") and not F._real_word("असभ्ये"), "असभ्ये (for असभ्य) must not stop a fix"
    assert _veto_key("वाले") == _veto_key("बाले") != _veto_key("वाल"), "Koyal hears व as ब"
    assert said("हाँ सही है", line, 1, "वाला") == "" and said("", line, 1, "वाला") == ""
    # split hearing (5 Dec e2e: "अंतपरस्पर" became "सैंट्रोस्फीअर"): joined, and it stops only a far-off winner
    l2 = "इंटरनेट लोगों और अंतपरस्पर संचार"
    y, split = _said_right_word("अंद परस्पर नहीं, अंतर परस्थर।", l2, 3, "अंतपरस्पर")
    assert (y, split) == ("अंतरपरस्थर", True)
    assert _sounds_far(y, "सैंट्रोस्फीअर") and not _sounds_far(y, "अंतरपरस्पर")
    assert said("वाला नहीं एक दो तीन चार", line, 1, "वाला") == "", "more than 3 words: not one word"


def test_fix_winner_must_not_leave_out_sounds_the_ears_heard():
    from server import lexicon as L
    from server.asr import _leaves_out
    if not L.available():
        pytest.skip("Hindi word list not installed (python server/fetch_models.py)")
    two = lambda t: [t, t]          # both ears heard the same
    # cut short: a consonant heard after where the winner stops, or the wrong word itself cut short
    assert _leaves_out("असब", "अशब्द", two("अशब्द नहीं, असब्ध है।")) == "cut_off"
    assert _leaves_out("जिननास्टि", "जिंनास्टिक्स", ["जीनास्टिक्स नहीं, जिननास्टि", "जी नास्टिक्स नहीं, जिननास्टिक्स."]) == "cut_off"
    assert _leaves_out("क्षार", "क्षारी", two("कशारी नहीं कशारी")) == "cut_off"
    assert _leaves_out("असभ्य", "अशब्द", two("अशब्द नहीं, असभ्ये।")) == "", "a vowel only: the right fix goes on"
    # a consonant every ear heard is gone
    assert _leaves_out("उबाने", "उबालने", two("उबालने नहीं उबलाने।")) == "dropped"
    assert _leaves_out("बाब", "बाग", two("बाग नहीं बाग।")) == "dropped"
    # the same on both sides: vowels, nasals, aspiration may change, consonants may not
    assert _leaves_out("अंतरपरस्तर", "अंतपरस्पर", two("अंतपरस्पर नहीं, अंतपरस्पर।")) == "changed"
    assert _leaves_out("शेरों", "शेयरों", two("शेरो नहीं शेरो")) == ""
    assert _leaves_out("लूना", "लोना", two("लोना नहीं लोना")) == ""
    assert _leaves_out("तलछट", "थलचठ", two("तल्चत नहीं, तल्चत")) == ""
    # ordinary right fixes go through
    for pick, wrong, said in [("भाप", "भाव", "भाव नहीं भाप"), ("ग्रह", "गृह", "गृह नहीं ग्रह"),
                              ("कैल्शियम", "केल्सियम", "कैल्सियम नहीं, कैल्शियम।"), ("वाले", "वाल", "बाल नहीं बाले।"),
                              ("अंतरपरस्पर", "अंतपरस्पर", "अंद परस्पर नहीं, अंतर परस्थर।")]:
        assert _leaves_out(pick, wrong, two(said)) == "", pick
    assert _leaves_out("Skyline", "स्काईलाइन", two("Skyline नहीं Skyline")) == "", "Latin winners: not checked"
    assert _leaves_out("भाप", "भाव", ["", ""]) == "", "no hearing: nothing to compare"
    # her line's own consonants are fine: "तर्चत नहीं तर्चत" for "थलचट" may become "तलछट"
    assert _leaves_out("तलछट", "थलचट", two("तर्चत नहीं, तर्चत।")) == ""
    # her line's word cut down to its start; her first vowel dropped (5 Dec live bench)
    assert _leaves_out("प्रीक्र", "प्रीक्रिश्चियन", ["प्रीक्रिस्टियन नहीं, प्रीक्र", "Pre-Christian नहीं Pre-Christian"]) == "cut_off"
    assert _leaves_out("जुबा", "अजुबा", two("अजबा नहीं अजबा")) == "dropped"
    assert _leaves_out("अजूबा", "अजुबा", two("अजबा नहीं अजबा")) == ""
    assert _leaves_out("मारिया", "मारियां", two("मारिया नहीं मारिया")) == "", "a nasal less is fine"


def test_fix_finds_her_word_by_sound_only_when_it_is_clear():
    from server import lexicon as L
    from server import wordfix as F
    if not L.available():
        pytest.skip("Hindi word list not installed (python server/fetch_models.py)")
    line = "1963 में बांध बनने के बाद मौसमी बाढ़ जो पूरे नदी में थलचट फैला देगी, वह रुक गई थी।"
    assert F.locate("तर्चत", line) == line.split().index("थलचट"), "TRCT names TLCT: one consonant apart"
    assert F.locate("दाइनासोर", "कई लोग उनको डायनाशोर नहीं मानते।") == 3
    # never a wrong word: short words, or two words about as near
    assert F.locate("पर", "इसने हमें ट्रेन कार और इसी प्रकार के कई अन्य परिवहन के साधन दिए हैं।") is None
    assert F.locate("तर्चत", "थलचट और फिर थलचट") is None, "two equally near words: not clear"
    assert F.locate("कमल", "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है") is None, "nothing near"
    assert F.locate("भाव", "पानी भाव बनकर") == 1, "letters still come first"


def test_memory_trim_is_linux_only():
    import sys
    from server import memtrim
    if not sys.platform.startswith("linux"):
        assert memtrim.start() is False


def test_paper_keywords_are_cleaned_and_shown():
    from server.papers import clean, clean_keywords
    assert clean_keywords("भाप, आलिंद,  निलय ,भाप\nवाष्पीकरण।") == ["भाप", "आलिंद", "निलय", "वाष्पीकरण"]
    assert clean_keywords(["प्रकाश संश्लेषण", " ", "x" * 99])[1] == "x" * 40
    assert len(clean_keywords(",".join(f"w{i}" for i in range(100)))) == 60
    assert clean_keywords(None) == [] and clean_keywords("") == []
    p = clean({"title": "T", "questions": ["q"], "keywords": "भाप, आलिंद"})
    assert p["keywords"] == ["भाप", "आलिंद"]
    assert clean({"title": "T", "questions": ["q"]})["keywords"] == []


# Regression (e2e 1 Dec): a long hint ran the 4 GB GPU out of memory and the answer was lost (HTTP 500).
def test_out_of_memory_is_recognised():
    from server.asr import _out_of_memory
    assert _out_of_memory(RuntimeError("CUDA failed with error out of memory"))
    assert _out_of_memory(RuntimeError("parallel_for failed: cudaErrorInvalidDevice: invalid device ordinal"))
    assert not _out_of_memory(RuntimeError("some other failure"))


# Koyal (2 Dec): the command double-check (a Whisper pass) runs only when Koyal's text could be a
# command; on a CPU it made every short Hindi answer wait ~5 s.
def test_koyal_may_be_command():
    from server.asr import koyal_may_be_command as f
    for t in ("कलम, अगला सवाल।", "कलम मदद", "खलम, एग्जाम खत्म", "अगला सवाल", "कोलम लेक्स्ट सबाल", "पलम सवार थे",
              "कलाम पिछला सवाल", "Kalam, next question", "कलम, लाइन दो हटाओ"):
        assert f(t), t
    for t in ("दो आलिंद और दो निलय", "प्रकाश संश्लेषण", "मानव हृदय में चार कक्ष होते हैं।", "मेरा नाम प्रिया शर्मा है",
              "कैल्शियम हड्डियों के लिए जरूरी है", "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं", ""):
        assert not f(t), t
