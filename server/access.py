"""Who may do what (2 Dec 2026). No accounts: two small secrets.

Exam key   POST /api/sessions answers with {"id", "key"}. Only the tab holding that key may add
           to that exam's log or recordings (X-Kalam-Key header). Anyone else on the network
           used to be able to append a "line_saved" to any exam; the hash chain proves the log
           was not changed afterwards, not who wrote each line. The key is stored only as its
           SHA-256 (sessions/{id}/key.sha256, outside the sealed log), so the data folder never
           holds a usable key.

Teacher PIN  Optional. Set on the Teacher page (stored salted + PBKDF2 in DATA_DIR/teacher_pin.json)
           or fixed by the KALAM_TEACHER_PIN environment variable. Once set, it is needed to create,
           change or delete papers, to list the exams on this laptop, and to read an exam's answers
           or recordings (an exam's own tab reads its own with its key). Without a PIN everything
           behaves as before: the laptop is the boundary (docker-compose publishes the port on
           127.0.0.1 only). Five wrong PINs lock PIN checks for a minute.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import re
import secrets
import threading
import time
from pathlib import Path

PIN_RX = re.compile(r"^\d{4,12}$")
PBKDF2_ROUNDS = 200_000
MAX_FAILS = 5
LOCK_S = 60


def _hash_pin(pin: str, salt: bytes) -> str:
    return hashlib.pbkdf2_hmac("sha256", pin.encode("utf-8"), salt, PBKDF2_ROUNDS).hex()


class Access:
    def __init__(self, data_dir: Path | str):
        self.file = Path(data_dir) / "teacher_pin.json"
        self._lock = threading.Lock()
        self._fails = 0
        self._locked_until = 0.0

    # ---- the teacher PIN -------------------------------------------------
    @staticmethod
    def _env_pin() -> str:
        return os.environ.get("KALAM_TEACHER_PIN", "").strip()

    def _stored(self) -> dict | None:
        try:
            d = json.loads(self.file.read_text("utf-8"))
            return d if isinstance(d, dict) and d.get("hash") and d.get("salt") else None
        except (OSError, ValueError):
            return None

    def pin_set(self) -> bool:
        return bool(self._env_pin()) or self._stored() is not None

    def from_env(self) -> bool:
        return bool(self._env_pin())

    def locked(self) -> bool:
        return time.monotonic() < self._locked_until

    def check_pin(self, pin: str | None) -> bool:
        """True when `pin` is the teacher PIN. Wrong PINs count; MAX_FAILS of them lock checks for LOCK_S."""
        pin = str(pin or "").strip()
        with self._lock:
            if self.locked() or not pin:
                return False
            env = self._env_pin()
            if env:
                ok = hmac.compare_digest(pin.encode("utf-8"), env.encode("utf-8"))
            else:
                st = self._stored()
                ok = st is not None and hmac.compare_digest(_hash_pin(pin, bytes.fromhex(st["salt"])), st["hash"])
            if ok:
                self._fails = 0
                return True
            self._fails += 1
            if self._fails >= MAX_FAILS:
                self._fails = 0
                self._locked_until = time.monotonic() + LOCK_S
            return False

    def set_pin(self, new: str | None, old: str | None = None) -> str | None:
        """Set or change the PIN. Returns None, or an error code."""
        new = str(new or "").strip()
        if self.from_env():
            return "pin_from_env"
        if not PIN_RX.match(new):
            return "bad_pin"
        if self.pin_set() and not self.check_pin(old):
            return "locked" if self.locked() else "wrong_pin"
        salt = secrets.token_bytes(16)
        body = json.dumps({"salt": salt.hex(), "hash": _hash_pin(new, salt), "rounds": PBKDF2_ROUNDS,
                           "set": int(time.time())}).encode("utf-8")
        self.file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.file.with_name(self.file.name + ".tmp")
        tmp.write_bytes(body)
        os.replace(tmp, self.file)
        return None

    def teacher_ok(self, pin: str | None) -> bool:
        """Teacher-only actions: open while no PIN is set, else the PIN."""
        return not self.pin_set() or self.check_pin(pin)


def new_key() -> tuple[str, str]:
    """A fresh exam key and the SHA-256 that is stored."""
    key = secrets.token_urlsafe(24)
    return key, hashlib.sha256(key.encode("utf-8")).hexdigest()


def key_matches(stored_sha256: str | None, key: str | None) -> bool:
    if not stored_sha256 or not key:
        return False
    return hmac.compare_digest(stored_sha256.strip(), hashlib.sha256(str(key).encode("utf-8")).hexdigest())
