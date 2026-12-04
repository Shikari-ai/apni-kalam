"""Exam storage: sessions, audio clips and a hash-chained event log, all plain files.

Layout under DATA_DIR (default /data in Docker):
    sessions/{id}/session.json      who, which paper, how long (written once)
    sessions/{id}/clips/{clip}.wav  every recording, exactly as the browser sent it
    sessions/{id}/log.jsonl         one JSON event per line, appended and fsynced

Each log line is {seq, ts, type, data, prev, hash} with
    hash = sha256(prev + canonical_json({seq, ts, type, data}))
and prev = the previous line's hash ("0" * 64 for the first line). Changing,
removing or reordering any line breaks every hash after it, so the last hash
(head_hash) is a fingerprint of the whole exam. The server itself adds two event
types to the chain: "session" (seq 1, the session record) and "clip" (one per
stored recording, with its sha256), so the head hash also covers who sat the exam
and every word of audio.

The head hash alone cannot catch someone who rewrites the whole log on the laptop and
recomputes every hash. So the answer sheet also shows a seal code (4 Dec 2026): the first
16 hex characters of the hash of the exam's "finished" entry, as XXXX-XXXX-XXXX-XXXX, for
the invigilator to write on the attendance sheet. That entry's hash never changes after the
exam (later entries are chained after it), and any rewrite before it changes it; 64 bits
cannot be matched by trying rewrites. An exam with no "finished" entry is sealed by its
last entry.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from .access import key_matches, new_key

GENESIS = "0" * 64
SEAL_CHARS = 16   # hex characters of the seal code: 64 bits


def seal_code(h: str) -> str:
    """'3f9a12c4…' -> '3F9A-12C4-…' (the first SEAL_CHARS hex characters, in groups of 4)."""
    s = h[:SEAL_CHARS].upper()
    return "-".join(s[i:i + 4] for i in range(0, len(s), 4))


def seal_entry(events: list[dict]) -> dict | None:
    """The entry the seal code is taken from: the last "finished" one, else the last entry."""
    fin = next((e for e in reversed(events) if e.get("type") == "finished"), None)
    return fin or (events[-1] if events else None)
SAFE_ID = re.compile(r"^[A-Za-z0-9_-]{1,64}$")   # session and clip ids (no path tricks)
CLIP_KINDS = ("answer", "reply", "command", "practice")
SERVER_TYPES = ("session", "clip")    # written by the server only, never by the web


def canonical_json(obj) -> str:
    """Stable JSON text: sorted keys, no spaces, UTF-8 kept as is (not \\u escapes)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def event_hash(prev: str, seq: int, ts: int, type_: str, data) -> str:
    body = canonical_json({"seq": seq, "ts": ts, "type": type_, "data": data})
    return hashlib.sha256((prev + body).encode("utf-8")).hexdigest()


def verify_chain(events: list[dict]) -> tuple[bool, int | None]:
    """Recompute every hash. Returns (ok, seq of the first bad event or None)."""
    prev = GENESIS
    for i, e in enumerate(events, start=1):
        if (e.get("seq") != i or e.get("prev") != prev
                or e.get("hash") != event_hash(prev, e["seq"], e.get("ts"), e.get("type"), e.get("data"))):
            return False, e.get("seq", i)
        prev = e["hash"]
    return True, None


def _q_key(q):
    # Questions are normally ints; sort anything else after them, as text.
    return (0, q, "") if isinstance(q, (int, float)) and not isinstance(q, bool) else (1, 0, str(q))


def build_lines(events: list[dict]) -> list[dict]:
    """The answer sheet: every line_saved minus the ones a later line_deleted removed.

    line_deleted data names its line by (first match wins): "seq" / "line_seq"
    (the line_saved event's seq), "clip_id", "q" (+ optional "text": the last
    such line of that question), or nothing (the last line saved anywhere).
    Returns a flat list sorted by question, then time; each line is the
    line_saved data plus its event's seq, ts and hash.
    """
    lines: list[dict] = []
    for e in events:
        data = e.get("data") if isinstance(e.get("data"), dict) else {}
        if e.get("type") == "line_saved":
            lines.append({**data, "seq": e["seq"], "ts": e["ts"], "hash": e["hash"]})
        elif e.get("type") == "line_deleted" and lines:
            target = None
            seq = data.get("seq", data.get("line_seq"))
            if seq is not None:
                target = next((ln for ln in lines if ln["seq"] == seq), None)
            elif data.get("clip_id"):
                target = next((ln for ln in reversed(lines) if ln.get("clip_id") == data["clip_id"]), None)
            elif "q" in data:
                same_q = [ln for ln in lines if ln.get("q") == data["q"]
                          and ("text" not in data or ln.get("text") == data["text"])]
                target = same_q[-1] if same_q else None
            else:
                target = lines[-1]
            if target is not None:
                lines.remove(target)
    lines.sort(key=lambda ln: (_q_key(ln.get("q")), ln["seq"]))
    return lines


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


class Store:
    def __init__(self, root: Path | str):
        self.root = Path(root)
        self.sessions = self.root / "sessions"
        self.sessions.mkdir(parents=True, exist_ok=True)
        self._lock = threading.Lock()          # one writer at a time (tiny traffic)
        self._heads: dict[str, tuple[int, str]] = {}   # sid -> (last seq, last hash)
        self._file_hashes: dict[tuple, str] = {}       # (path, size, mtime) -> sha256

    # ---- sessions -------------------------------------------------------
    def _dir(self, sid: str) -> Path | None:
        if not isinstance(sid, str) or not SAFE_ID.match(sid):
            return None
        d = self.sessions / sid
        return d if (d / "session.json").is_file() else None

    def exists(self, sid: str) -> bool:
        return self._dir(sid) is not None

    def create_session(self, student: str, paper_id: str, minutes: int, extra: int,
                       lang: str, paper: dict | None = None, roll: str = "") -> dict:
        now = time.time()
        sid = datetime.now().strftime("%Y%m%d-%H%M%S-") + secrets.token_hex(3)
        session = {
            "id": sid, "student": student, "roll": (roll or "").strip()[:40], "paper_id": paper_id, "minutes": minutes,
            "extra": extra, "lang": lang, "paper": paper,
            "created": datetime.fromtimestamp(now, timezone.utc).isoformat(timespec="seconds"),
            "created_ts": int(now * 1000),
        }
        d = self.sessions / sid
        (d / "clips").mkdir(parents=True)
        # The exam key (server/access.py): only its SHA-256 is kept, outside the record and the log.
        key, key_sha = new_key()
        _write_atomic(d / "key.sha256", key_sha.encode("ascii"))
        _write_atomic(d / "session.json", json.dumps(session, ensure_ascii=False, indent=1).encode("utf-8"))
        self.append_event(sid, "session", session)   # binds the record into the chain
        return {**session, "key": key}               # the key goes to the exam's tab, once

    def check_key(self, sid: str, key: str | None) -> bool:
        """Is `key` this exam's key? (An exam made before keys existed has none: False.)"""
        d = self._dir(sid)
        if d is None:
            return False
        try:
            stored = (d / "key.sha256").read_text("ascii")
        except OSError:
            return False
        return key_matches(stored, key)

    def name_from_voice(self, sid: str, name) -> bool:
        """Student mode: the name she said (and confirmed) in practice goes on her answer book,
        but only when nobody typed one at setup. The event itself is in the log either way."""
        d = self._dir(sid)
        name = " ".join(str(name or "").split())[:200]
        if d is None or not name:
            return False
        with self._lock:
            f = d / "session.json"
            session = json.loads(f.read_text("utf-8"))
            if (session.get("student") or "").strip() not in ("", "Student"):
                return False
            session["student"] = name
            session["student_from"] = "voice"
            _write_atomic(f, json.dumps(session, ensure_ascii=False, indent=1).encode("utf-8"))
        return True

    def get_session(self, sid: str) -> dict | None:
        d = self._dir(sid)
        return json.loads((d / "session.json").read_text("utf-8")) if d else None

    def list_sessions(self) -> list[dict]:
        out = []
        for d in self.sessions.iterdir():
            f = d / "session.json"
            if f.is_file():
                try:
                    out.append(json.loads(f.read_text("utf-8")))
                except (OSError, ValueError):
                    continue
        return sorted(out, key=lambda s: s.get("created_ts", 0), reverse=True)

    # ---- clips ----------------------------------------------------------
    def add_clip(self, sid: str, kind: str, data: bytes) -> tuple[str, str]:
        """Store a recording byte for byte; log its fingerprint. Returns (clip_id, sha256)."""
        d = self._dir(sid)
        if d is None:
            raise KeyError(sid)
        digest = hashlib.sha256(data).hexdigest()
        with self._lock:
            clips = d / "clips"
            n = sum(1 for p in clips.iterdir() if p.suffix == ".wav") + 1
            clip_id = f"{n:04d}-{kind}"
            while (clips / f"{clip_id}.wav").exists():      # never overwrite a recording
                n += 1
                clip_id = f"{n:04d}-{kind}"
            _write_atomic(clips / f"{clip_id}.wav", data)
            self._append_locked(sid, d, "clip", {"clip_id": clip_id, "kind": kind,
                                                 "sha256": digest, "bytes": len(data)})
        return clip_id, digest

    def clip_path(self, sid: str, clip_id: str) -> Path | None:
        d = self._dir(sid)
        if d is None or not SAFE_ID.match(clip_id or ""):
            return None
        p = d / "clips" / f"{clip_id}.wav"
        return p if p.is_file() else None

    # ---- event log ------------------------------------------------------
    def append_event(self, sid: str, type_: str, data) -> dict:
        d = self._dir(sid)
        if d is None:
            raise KeyError(sid)
        with self._lock:
            return self._append_locked(sid, d, type_, data)

    def _append_locked(self, sid: str, d: Path, type_: str, data) -> dict:
        log_path = d / "log.jsonl"
        if sid not in self._heads:
            events, _ = self._read_events(log_path)
            self._heads[sid] = (events[-1]["seq"], events[-1]["hash"]) if events else (0, GENESIS)
        last_seq, prev = self._heads[sid]
        seq, ts = last_seq + 1, int(time.time() * 1000)
        h = event_hash(prev, seq, ts, type_, data)
        line = json.dumps({"seq": seq, "ts": ts, "type": type_, "data": data, "prev": prev, "hash": h},
                          ensure_ascii=False) + "\n"
        # A crash mid-write can leave a half line; start fresh on a new line.
        lead = b""
        if log_path.is_file() and log_path.stat().st_size > 0:
            with open(log_path, "rb") as r:
                r.seek(-1, os.SEEK_END)
                lead = b"" if r.read(1) == b"\n" else b"\n"
        with open(log_path, "ab") as f:
            f.write(lead + line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())    # the line is on disk before we answer: a crash loses nothing
        self._heads[sid] = (seq, h)
        return {"seq": seq, "hash": h}

    @staticmethod
    def _read_events(log_path: Path) -> tuple[list[dict], int]:
        """All parseable events, plus a count of unreadable (half-written) lines."""
        events, bad = [], 0
        if not log_path.is_file():
            return events, bad
        for raw in log_path.read_bytes().split(b"\n"):
            if not raw.strip():
                continue
            try:
                events.append(json.loads(raw.decode("utf-8")))
            except ValueError:
                bad += 1
        return events, bad

    def read_log(self, sid: str) -> list[dict]:
        d = self._dir(sid)
        return self._read_events(d / "log.jsonl")[0] if d else []

    # ---- the answer sheet -----------------------------------------------
    def summary(self, sid: str) -> dict | None:
        d = self._dir(sid)
        if d is None:
            return None
        session = json.loads((d / "session.json").read_text("utf-8"))
        with self._lock:
            events, bad_lines = self._read_events(d / "log.jsonl")
        ok, bad_seq = verify_chain(events)
        seal = seal_entry(events)
        lines = build_lines(events)
        by_question: dict[str, list] = {}
        for ln in lines:
            by_question.setdefault(str(ln.get("q")), []).append(ln)

        # Fingerprints as logged at upload time, re-checked against the files on disk.
        clips = {e["data"].get("clip_id"): e["data"].get("sha256") for e in events
                 if e.get("type") == "clip" and isinstance(e.get("data"), dict)}
        clips_bad = []
        for clip_id, digest in clips.items():
            p = d / "clips" / f"{clip_id}.wav"
            if not p.is_file() or self._file_sha(p) != digest:
                clips_bad.append(clip_id)

        return {
            "session": session,
            "lines": lines,
            "by_question": by_question,
            "log": events,
            "head_hash": events[-1]["hash"] if events else GENESIS,
            # the seal code the invigilator writes down (see the module docstring)
            "seal": seal_code(seal["hash"]) if seal else None,
            "seal_of": None if not seal else ("finished" if seal.get("type") == "finished" else "last_entry"),
            "seal_seq": seal["seq"] if seal else None,
            "clips": clips,
            # bad_lines = half-written lines from a crash (never acknowledged to the web).
            # They are skipped; tampering with any real line still breaks chain_ok.
            "chain_ok": ok,
            "chain_bad_seq": bad_seq,
            "bad_lines": bad_lines,
            "clips_ok": not clips_bad,
            "clips_bad": clips_bad,
            "finished": any(e.get("type") == "finished" for e in events),
        }

    def _file_sha(self, p: Path) -> str:
        st = p.stat()
        key = (str(p), st.st_size, st.st_mtime_ns)
        if key not in self._file_hashes:
            self._file_hashes[key] = _sha256_file(p)
        return self._file_hashes[key]
