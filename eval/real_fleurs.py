"""Accuracy on REAL human Hindi speech: Google FLEURS hi_in test set (CC BY 4.0).

    python eval/real_fleurs.py --models faster-whisper-small faster-whisper-turbo-int8 --n 100 --threads 8

Data: tests/e2e/real/fleurs_hi (not in git; fetched from huggingface.co/datasets/google/fleurs).
Same decoding settings as the app's answer mode (forced Hindi, beam 5 unless --beam, VAD, no
previous-text conditioning). Reports word error rate (strict and script-folded, tests/e2e/textnorm.py),
character error rate, and seconds per clip. Writes eval/real_fleurs.json and eval/real_fleurs.md.
Credit: FLEURS, Conneau et al. 2022, https://huggingface.co/datasets/google/fleurs (CC BY 4.0).
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402

DATA = ROOT / "tests" / "e2e" / "real" / "fleurs_hi" / "data" / "hi_in"


def rows(n: int):
    tsv = DATA / "test.tsv"
    wavs = {p.name: p for p in DATA.parent.parent.rglob("*.wav")}   # the tar unpacks to fleurs_hi/test/
    out = []
    with open(tsv, encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) >= 3 and r[1] in wavs:
                out.append((r[1], r[2], wavs[r[1]]))
    out.sort()
    step = max(1, len(out) // n)          # spread over speakers, deterministic
    return out[::step][:n]


def load(p: Path) -> np.ndarray:
    """FLEURS WAVs: 16 kHz mono, 32-bit float (format 3) or 16-bit PCM. Read the RIFF chunks
    directly so the result never depends on an audio library version."""
    b = p.read_bytes()
    if b[:4] != b"RIFF" or b[8:12] != b"WAVE":
        raise ValueError(f"{p} is not a WAV file")
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, size = b[i:i + 4], int.from_bytes(b[i + 4:i + 8], "little")
        body = b[i + 8:i + 8 + size]
        if cid == b"fmt ":
            fmt = (int.from_bytes(body[0:2], "little"), int.from_bytes(body[2:4], "little"),
                   int.from_bytes(body[4:8], "little"), int.from_bytes(body[14:16], "little"))
        elif cid == b"data":
            data = body
        i += 8 + size + (size & 1)
    tag, channels, rate, bits = fmt
    if rate != 16000:
        raise ValueError(f"{p}: {rate} Hz, expected 16000")
    if tag == 3 and bits == 32:
        a = np.frombuffer(data, dtype="<f4")
    elif tag == 1 and bits == 16:
        a = np.frombuffer(data, dtype="<i2").astype(np.float32) / 32768.0
    else:
        raise ValueError(f"{p}: unsupported WAV format tag={tag} bits={bits}")
    if channels > 1:
        a = a.reshape(-1, channels).mean(axis=1)
    return a.astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["faster-whisper-small", "faster-whisper-turbo-int8"])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--beam", type=int, default=5)
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    ap.add_argument("--out", default="real_fleurs")
    a = ap.parse_args()
    data = [(name, ref, load(p)) for name, ref, p in rows(a.n)]
    print(f"{len(data)} real FLEURS Hindi clips, {sum(len(x[2]) for x in data) / 16000 / 60:.1f} min of speech", flush=True)
    table, detail = {}, {}
    for m in a.models:
        if a.device == "cuda":   # same as the app on a GPU (server/asr.py open_model)
            model = WhisperModel(str(ROOT / "models" / m), device="cuda", compute_type="int8_float16")
        else:
            model = WhisperModel(str(ROOT / "models" / m), device="cpu", compute_type="int8", cpu_threads=a.threads)
        model.transcribe(data[0][2], language="hi", beam_size=1)   # warm-up
        counts, secs, items = [], [], []
        for name, ref, audio in data:
            t0 = time.perf_counter()
            segs, _ = model.transcribe(audio, language="hi", beam_size=a.beam, best_of=1, temperature=0.0,
                                       vad_filter=True, condition_on_previous_text=False)
            hyp = " ".join(s.text.strip() for s in segs).strip()
            secs.append(time.perf_counter() - t0)
            c = textnorm.compare(ref, hyp)
            counts.append(c)
            items.append({"file": name, "ref": ref, "hyp": hyp, "secs": round(secs[-1], 2)})
        r = textnorm.rates(counts)
        table[m] = {**r, "median_s": round(statistics.median(secs), 2), "p90_s": round(sorted(secs)[int(0.9 * len(secs))], 2)}
        detail[m] = items
        print(m, json.dumps(table[m]), flush=True)
        del model
    (ROOT / "eval" / f"{a.out}.json").write_text(json.dumps({"settings": vars(a), "table": table, "detail": detail},
                                                               ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# Real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)", "",
             (f"{len(data)} clips, GPU (CUDA int8_float16), beam {a.beam}. Lower is better." if a.device == "cuda" else f"{len(data)} clips, CPU int8, {a.threads} threads, beam {a.beam}. Lower is better."), "",
             "| Model | WER strict | WER folded | CER folded | Median s/clip | p90 s/clip |", "|---|---|---|---|---|---|"]
    for m, t in table.items():
        lines.append(f"| {m} | {t['wer_strict']:.1%} | {t['wer_folded']:.1%} | {t['cer_folded']:.1%} | {t['median_s']} | {t['p90_s']} |")
    (ROOT / "eval" / f"{a.out}.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
