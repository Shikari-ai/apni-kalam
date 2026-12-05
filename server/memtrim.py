"""Give freed memory back to the laptop.

The server answers from many threads (FastAPI's thread pool, CTranslate2, the TTS). glibc keeps the
memory each thread frees for later instead of returning it, so the process only ever grows: 5 Dec,
the same clean-Hindi exam three times on the GPU image, 1.22 -> 1.37 -> 1.49 GB, about 130 MB per
exam, which a finale day of demos turns into gigabytes. Two standard remedies, both on by default
in Docker: MALLOC_ARENA_MAX=2 (docker-compose.yml: fewer per-thread pools) and, here, malloc_trim
every TRIM_EVERY_S seconds on a background thread (returns the free parts of the heap).
KALAM_MEM_TRIM=0 turns the thread off. Linux only; elsewhere this does nothing."""
from __future__ import annotations

import ctypes
import logging
import os
import sys
import threading
import time

log = logging.getLogger("kalam.memtrim")

TRIM_EVERY_S = 30


def _loop(libc) -> None:
    while True:
        time.sleep(TRIM_EVERY_S)
        try:
            libc.malloc_trim(0)
        except Exception as exc:          # never take the server down for this
            log.warning("malloc_trim stopped: %s", exc)
            return


def start() -> bool:
    """Start the trim thread (once). True if it runs."""
    if not sys.platform.startswith("linux") or os.environ.get("KALAM_MEM_TRIM", "1").strip() == "0":
        return False
    if any(t.name == "kalam-mem-trim" for t in threading.enumerate()):
        return True
    try:
        libc = ctypes.CDLL("libc.so.6")
        libc.malloc_trim.argtypes = [ctypes.c_size_t]
    except (OSError, AttributeError):
        return False
    threading.Thread(target=_loop, args=(libc,), daemon=True, name="kalam-mem-trim").start()
    return True
