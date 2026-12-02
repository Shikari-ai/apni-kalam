"""End-to-end smoke test against a running server (the docker container by default).

    python tests/smoke_api.py [http://localhost:8790]

Standard library only. It checks, in order:
  1. GET /api/health answers, the ear is ready, the voice is Piper with Hindi + English voices
  2. GET / is the setup screen
  3. POST /api/tts with a mixed Hindi + English sentence returns one WAV
  4. a Hindi sentence spoken by the container's own Piper voice, resampled to 16 kHz mono PCM16,
     comes back from POST /api/stt?lang=hi&mode=answer as Hindi text
  5. two seconds of silence is dropped (dropped=true, text="")
  6. a session: create, upload a clip, log events, read it back, re-check the hash chain here
Exit code 0 when everything passes.
"""
from __future__ import annotations

import hashlib
import io
import json
import struct
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
import wave

BASE = (sys.argv[1] if len(sys.argv) > 1 else "http://localhost:8790").rstrip("/")
GENESIS = "0" * 64
failures: list[str] = []


def check(ok: bool, what: str, detail: str = "") -> bool:
    print(("PASS " if ok else "FAIL ") + what + (f"  ({detail})" if detail else ""))
    if not ok:
        failures.append(what)
    return ok


HEADERS: dict[str, str] = {}   # the exam key once a session exists (server/access.py)


def request(method: str, path: str, body: bytes | None = None, ctype: str | None = None, timeout=120):
    req = urllib.request.Request(BASE + path, data=body, method=method)
    if ctype:
        req.add_header("Content-Type", ctype)
    for k, v in HEADERS.items():
        req.add_header(k, v)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.headers, r.read()
    except urllib.error.HTTPError as e:
        return e.code, e.headers, e.read()


def post_json(path: str, obj) -> tuple[int, dict]:
    status, _h, raw = request("POST", path, json.dumps(obj, ensure_ascii=False).encode("utf-8"), "application/json")
    return status, json.loads(raw or b"{}")


def wav_info(data: bytes) -> tuple[int, int, int, list[int]]:
    """(sample_rate, channels, sample_width, samples of channel 0)"""
    with wave.open(io.BytesIO(data)) as w:
        sr, ch, sw, n = w.getframerate(), w.getnchannels(), w.getsampwidth(), w.getnframes()
        frames = w.readframes(n)
    assert sw == 2, "expected PCM16"
    all_s = struct.unpack("<%dh" % (len(frames) // 2), frames)
    return sr, ch, sw, list(all_s[::ch])


def to_16k_wav(samples: list[int], sr: int) -> bytes:
    """Linear-interpolation resample to 16 kHz mono PCM16 (what the browser sends)."""
    n = int(len(samples) * 16000 / sr)
    out = []
    for i in range(n):
        x = i * sr / 16000
        j = int(x)
        f = x - j
        a = samples[j]
        b = samples[j + 1] if j + 1 < len(samples) else a
        out.append(int(round(a + (b - a) * f)))
    return pcm16_wav(out)


def pcm16_wav(samples: list[int], sr: int = 16000) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(struct.pack("<%dh" % len(samples), *samples))
    return buf.getvalue()


def stt(wav: bytes, lang: str, mode: str) -> dict:
    q = urllib.parse.urlencode({"lang": lang, "mode": mode})
    for _ in range(90):                       # wait while the model loads (503 asr_loading)
        status, _h, raw = request("POST", "/api/stt?" + q, wav, "audio/wav")
        if status != 503:
            break
        time.sleep(2)
    assert status == 200, f"/api/stt -> {status} {raw[:200]!r}"
    return json.loads(raw)


def canonical(obj) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def main() -> int:
    # 1. health (wait for the ear to finish loading)
    t0 = time.time()
    status, _h, raw = request("GET", "/api/health", timeout=5)
    check(status == 200, "health answers at once", f"{time.time() - t0:.2f}s")
    health = json.loads(raw)
    for _ in range(120):
        if health["asr"]["ready"] or health["asr"]["error"]:
            break
        time.sleep(2)
        health = json.loads(request("GET", "/api/health", timeout=5)[2])
    check(health["asr"]["ready"], "ear ready", health["asr"]["model"] or str(health["asr"]["error"]))
    t = health["tts"]
    check(t["engine"] == "piper" and bool(t["voices"]["hi"]) and bool(t["voices"]["en"]),
          "voice is Piper with Hindi + English", json.dumps(t["voices"]))

    # 2. setup screen
    status, _h, raw = request("GET", "/")
    page = raw.decode("utf-8", "replace")
    check(status == 200 and 'id="setup"' in page and "Apni Kalam" in page, "GET / shows the setup screen")

    # 3. mixed TTS
    mixed = "फोटोसिंथेसिस में पौधे sunlight से खाना बनाते हैं। Chlorophyll हरा होता है।"
    t1 = time.time()
    status, h, wav = request("POST", "/api/tts", json.dumps({"text": mixed, "lang": "auto"}).encode(), "application/json")
    ok = status == 200 and wav[:4] == b"RIFF" and wav[8:12] == b"WAVE"
    sr, _ch, _sw, s = wav_info(wav) if ok else (0, 0, 0, [])
    check(ok and len(s) / max(sr, 1) > 1.5, "mixed Hindi + English TTS returns one WAV",
          f"{len(s) / max(sr, 1):.1f}s at {sr} Hz, engine {h.get('X-TTS-Engine')}, {time.time() - t1:.2f}s")

    # 4. Hindi speech from the container's own Piper voice -> 16 kHz -> STT
    hindi = "पौधे सूरज की रोशनी से अपना खाना बनाते हैं।"
    status, _h, wav = request("POST", "/api/tts", json.dumps({"text": hindi, "lang": "hi"}).encode(), "application/json")
    sr, _ch, _sw, s = wav_info(wav)
    clip16 = to_16k_wav(s, sr)
    t1 = time.time()
    r = stt(clip16, "hi", "answer")
    deva = sum(1 for c in r["text"] if "ऀ" <= c <= "ॿ")
    hits = [w for w in ("पौधे", "सूरज", "रोशनी", "खाना", "बनाते") if w in r["text"]]
    check(not r["dropped"] and deva >= 10 and len(hits) >= 3, "Hindi Piper speech transcribes to Hindi text",
          f"{r['text']!r}, {len(hits)}/5 key words, {r['ms']} ms server, {time.time() - t1:.2f}s round trip, "
          f"{len(r['words'])} words with p")
    check(all({"w", "p", "start", "end"} <= set(w) for w in r["words"]), "words carry w, p, start, end")

    # 5. silence is dropped
    r = stt(pcm16_wav([0] * 32000), "hi", "answer")
    check(r["dropped"] is True and r["text"] == "", "silence is dropped", str(r["drop_reason"]))

    # 6. session, clip, events, hash chain
    status, sess = post_json("/api/sessions", {"student": "स्मोक टेस्ट", "paper_id": "science-hi",
                                               "minutes": 60, "extra": 20, "lang": "hi"})
    check(status == 200 and "id" in sess and sess.get("key"), "session created, with its exam key", sess.get("id", ""))
    sid = sess["id"]
    # without the key nobody may write to the exam (server/access.py)
    status, _h, _raw = request("POST", f"/api/sessions/{sid}/events", b'{"type":"line_saved","data":{}}', "application/json")
    check(status == 403, "no key: a line cannot be added", str(status))
    HEADERS["X-Kalam-Key"] = sess["key"]
    status, _h, raw = request("POST", f"/api/sessions/{sid}/clips?kind=answer", clip16, "audio/wav")
    clip = json.loads(raw)
    check(status == 200 and clip.get("sha256") == hashlib.sha256(clip16).hexdigest(),
          "clip stored with the right SHA-256", clip.get("clip_id", ""))
    status, _h, raw = request("POST", f"/api/sessions/{sid}/clips?kind=reply", pcm16_wav([0] * 8000), "audio/wav")
    reply = json.loads(raw)
    events = [
        ("started", {"minutes": 60, "extra": 20, "questions": 3, "t": 0}),
        ("question", {"q": 1, "text": "प्रकाश संश्लेषण क्या है?", "t": 0}),
        ("line_saved", {"q": 1, "text": hindi, "words": [], "unsure": [1], "clip_id": clip["clip_id"],
                        "reply_clip_id": reply["clip_id"], "t": 12.5}),
        ("line_saved", {"q": 1, "text": "यह लाइन हटेगी", "words": [], "unsure": [], "clip_id": None,
                        "reply_clip_id": None, "t": 30}),
        ("line_deleted", {"q": 1, "text": "यह लाइन हटेगी", "clip_id": None, "t": 40}),
        ("finished", {"reason": "student", "t": 50, "lines": 1}),
    ]
    seqs = []
    for typ, data in events:
        status, res = post_json(f"/api/sessions/{sid}/events", {"type": typ, "data": data})
        seqs.append(res.get("seq"))
    check(all(isinstance(x, int) for x in seqs) and seqs == sorted(seqs), "events appended", str(seqs))
    status, _h, raw = request("GET", f"/api/sessions/{sid}")
    summ = json.loads(raw)
    log = summ["log"]
    prev, chain_ok = GENESIS, True
    for e in log:
        h = hashlib.sha256((prev + canonical({"seq": e["seq"], "ts": e["ts"], "type": e["type"],
                                              "data": e["data"]})).encode("utf-8")).hexdigest()
        chain_ok = chain_ok and e["prev"] == prev and e["hash"] == h
        prev = e["hash"]
    check(chain_ok and summ["head_hash"] == prev, "hash chain re-checked here", f"{len(log)} entries, head {prev[:16]}…")
    check(summ.get("chain_ok") is True and summ.get("clips_ok") is True, "server says chain_ok and clips_ok")
    texts = [ln["text"] for ln in summ["lines"]]
    check(texts == [hindi], "lines = saved minus deleted, words exact", json.dumps(texts, ensure_ascii=False))
    check(summ["clips"].get(clip["clip_id"]) == clip["sha256"], "clips map lists the clip fingerprint")
    status, _h, back = request("GET", f"/api/sessions/{sid}/clips/{clip['clip_id']}")
    check(status == 200 and back == clip16, "clip reads back byte for byte")

    print(f"\n{'ALL PASS' if not failures else str(len(failures)) + ' FAILED: ' + ', '.join(failures)}")
    return 0 if not failures else 1


if __name__ == "__main__":
    sys.exit(main())
