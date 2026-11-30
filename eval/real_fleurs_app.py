"""The app's own answer pipeline on REAL human Hindi speech: every Google FLEURS hi_in test clip.

    python eval/real_fleurs_app.py [--base http://127.0.0.1:8790] [--n 0]

eval/real_fleurs.py measures a bare model; this one sends each clip to the running app's
/api/stt (mode=answer, lang=hi), exactly as the exam page does, so the newsreader cutter, the
timing guards and the model choice are all included: it is what the answer book would get.
Reports, over all clips:
  sentences word for word   textnorm.same_words: only spacing, punctuation, nukta, chandrabindu,
                            same-sounding spellings (गये/गए) and digits vs number words may differ
  WER strict / WER folded   as in real_fleurs.py (folded is loose: it merges aspirates and vowel
                            length and lets a quarter of a long word's letters differ)
Writes eval/real_fleurs_app.json and eval/real_fleurs_app.md.
Credit: FLEURS, Conneau et al. 2022, https://huggingface.co/datasets/google/fleurs (CC BY 4.0).
"""
from __future__ import annotations

import argparse
import csv
import json
import statistics
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402

DATA = ROOT / "tests" / "e2e" / "real" / "fleurs_hi" / "data" / "hi_in"


def rows() -> list[tuple[str, str, Path]]:
    wavs = {p.name: p for p in DATA.parent.parent.rglob("*.wav")}
    out = []
    with open(DATA / "test.tsv", encoding="utf-8") as f:
        for r in csv.reader(f, delimiter="\t", quoting=csv.QUOTE_NONE):
            if len(r) >= 3 and r[1] in wavs:
                out.append((r[1], r[2], wavs[r[1]]))
    return sorted(out)


def page_wav(path: Path) -> bytes:
    """The clip as the exam page sends it: 16 kHz mono 16-bit PCM WAV (FLEURS files are 32-bit float)."""
    import io
    import wave

    import numpy as np
    from real_fleurs import load
    pcm = (np.clip(load(path), -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16000)
        w.writeframes(pcm)
    return buf.getvalue()


def stt(base: str, wav: bytes) -> dict:
    q = urllib.parse.urlencode({"mode": "answer", "lang": "hi"})
    req = urllib.request.Request(f"{base}/api/stt?{q}", data=wav, headers={"Content-Type": "audio/wav"})
    with urllib.request.urlopen(req, timeout=300) as r:
        return json.load(r)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8790")
    ap.add_argument("--n", type=int, default=0, help="0 = every clip")
    a = ap.parse_args()
    health = json.load(urllib.request.urlopen(f"{a.base}/api/health", timeout=10))
    asr = health.get("asr") or {}
    data = rows()
    if a.n:
        data = data[:: max(1, len(data) // a.n)][: a.n]
    detail, counts, secs = [], [], []
    for i, (name, ref, path) in enumerate(data, 1):
        t0 = time.time()
        d = stt(a.base, page_wav(path))
        secs.append(time.time() - t0)
        hyp = d.get("text") or ""
        c = textnorm.compare(ref, hyp)
        counts.append(c)
        detail.append({"file": name, "ref": ref, "hyp": hyp, "exact": textnorm.same_words(ref, hyp),
                       "err_strict": c["err_strict"], "words": c["ref_words"],
                       "removed": d.get("hallucination_removed") or [], "late": d.get("late_words_removed") or []})
        if i % 25 == 0:
            ex = sum(x["exact"] for x in detail)
            print(f"{i}/{len(data)}  word for word so far {ex}/{i}", flush=True)
    r = textnorm.rates(counts)
    exact = sum(x["exact"] for x in detail)
    one_off = sum(1 for x in detail if not x["exact"] and x["err_strict"] == 1)
    summary = {"clips": len(data), "sentences_word_for_word": exact, "one_word_off": one_off,
               "wer_strict": r["wer_strict"], "wer_folded": r["wer_folded"], "cer_folded": r["cer_folded"],
               "median_s": round(statistics.median(secs), 2), "answer_model": asr.get("answer_model"),
               "hindi_model": asr.get("hindi_model"), "device": asr.get("answer_device")}
    (ROOT / "eval" / "real_fleurs_app.json").write_text(
        json.dumps({"summary": summary, "detail": detail}, ensure_ascii=False, indent=1), "utf-8")
    md = ["# The app's answer pipeline on real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)", "",
          f"Every clip ({len(data)}) sent to the running app's `/api/stt` (answer mode, Hindi), as the exam page "
          f"does. Model: {summary['hindi_model'] or summary['answer_model']} on {summary['device']}. Note: that "
          f"Hindi model was fine-tuned on FLEURS, so this is a best case.", "",
          "| Sentences word for word | One word off | WER strict | WER folded (loose) | CER folded | Median s/clip |",
          "|---|---|---|---|---|---|",
          f"| {exact} of {len(data)} ({exact / len(data):.0%}) | {one_off} | {r['wer_strict']:.1%} | {r['wer_folded']:.1%} "
          f"| {r['cer_folded']:.1%} | {summary['median_s']} |", "",
          "Word for word = `textnorm.same_words`: only spacing, punctuation, nukta, chandrabindu, same-sounding "
          "spellings and digits vs number words may differ. The read-back still lets her reject any line.", ""]
    (ROOT / "eval" / "real_fleurs_app.md").write_text("\n".join(md), "utf-8")
    print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
