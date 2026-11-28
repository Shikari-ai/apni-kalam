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
    wavs = {p.name: p for p in DATA.rglob("*.wav")}
    out = []
    with open(tsv, encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) >= 3 and r[1] in wavs:
                out.append((r[1], r[2], wavs[r[1]]))
    out.sort()
    step = max(1, len(out) // n)          # spread over speakers, deterministic
    return out[::step][:n]


def load(p: Path) -> np.ndarray:
    with wave.open(str(p)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        if w.getframerate() != 16000:
            raise SystemExit(f"{p} is {w.getframerate()} Hz, expected 16 kHz")
    return a


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", default=["faster-whisper-small", "faster-whisper-turbo-int8"])
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--threads", type=int, default=8)
    ap.add_argument("--beam", type=int, default=5)
    a = ap.parse_args()
    data = [(name, ref, load(p)) for name, ref, p in rows(a.n)]
    print(f"{len(data)} real FLEURS Hindi clips, {sum(len(x[2]) for x in data) / 16000 / 60:.1f} min of speech", flush=True)
    table, detail = {}, {}
    for m in a.models:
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
    (ROOT / "eval" / "real_fleurs.json").write_text(json.dumps({"settings": vars(a), "table": table, "detail": detail},
                                                               ensure_ascii=False, indent=1), encoding="utf-8")
    lines = ["# Real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)", "",
             f"{len(data)} clips, CPU int8, {a.threads} threads, beam {a.beam}. Lower is better.", "",
             "| Model | WER strict | WER folded | CER folded | Median s/clip | p90 s/clip |", "|---|---|---|---|---|---|"]
    for m, t in table.items():
        lines.append(f"| {m} | {t['wer_strict']:.1%} | {t['wer_folded']:.1%} | {t['cer_folded']:.1%} | {t['median_s']} | {t['p90_s']} |")
    (ROOT / "eval" / "real_fleurs.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
