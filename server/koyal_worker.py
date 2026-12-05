"""Koyal in a process of its own (server/koyal_ear.py starts it; Linux + NVIDIA GPU by default).

Why: sherpa-onnx's CUDA build brings onnxruntime 1.28, Piper (TTS) the Python onnxruntime 1.32,
and on Linux the two share symbols in one process. Measured in the GPU Docker image (2 Dec):
Piper first, then Koyal's CUDA session: the process aborted ("raw_hash_set.cc: Hash table size
overflow"); Koyal first: Koyal worked but Piper fell back to espeak. Windows does not mix them
(koyal_sherpa.reserve_provider_bridge is enough there). In its own process Koyal keeps all of
koyal_ear's in-process behaviour (memory cap, fresh recognizer, CPU fallback).

Protocol on stdin / stdout (stderr is the log):
    started:  one line  "READY <cuda|cpu> <fp32|int8>\\n"
    request:  4-byte little-endian length, then that many bytes of float32 16 kHz mono samples;
              then 4-byte length, then that many bytes of UTF-8 hotwords ("a/b/c", may be empty)
    answer:   4-byte little-endian length, then UTF-8 JSON {"text": str, "words": [{w, p, start, end}]}
              (koyal_ear._hear_worker also reads a plain-text answer: an older worker, no words)
EOF on stdin ends it.
"""
from __future__ import annotations

import json
import logging
import os
import struct
import sys

import numpy as np


def _read(stream, n: int) -> bytes | None:
    buf = b""
    while len(buf) < n:
        chunk = stream.read(n - len(buf))
        if not chunk:
            return None
        buf += chunk
    return buf


def main() -> int:
    logging.basicConfig(level=os.environ.get("LOG_LEVEL", "INFO"), stream=sys.stderr,
                        format="%(asctime)s %(levelname)s %(name)s (worker): %(message)s")
    os.environ["KOYAL_WORKER"] = "0"           # in here: Koyal in-process, the normal way
    from server import koyal_ear

    prefer_cuda = os.environ.get("KOYAL_WORKER_DEVICE", "cuda") == "cuda"
    dev = koyal_ear.load(prefer_cuda)
    out, inp = sys.stdout.buffer, sys.stdin.buffer
    out.write(f"READY {dev} {koyal_ear.precision() or '-'}\n".encode("ascii"))
    out.flush()
    while True:
        head = _read(inp, 4)
        if head is None:
            return 0
        body = _read(inp, struct.unpack("<I", head)[0])
        hlen = _read(inp, 4) if body is not None else None
        hot = _read(inp, struct.unpack("<I", hlen)[0]) if hlen is not None else None
        if hot is None:
            return 0
        words = [w for w in hot.decode("utf-8", "replace").split("/") if w]
        r = koyal_ear.hear(np.frombuffer(body, dtype="<f4"), hotwords=words)
        data = json.dumps({"text": r["text"], "words": r["words"]}, ensure_ascii=False).encode("utf-8")
        out.write(struct.pack("<I", len(data)) + data)
        out.flush()


if __name__ == "__main__":
    sys.exit(main())
