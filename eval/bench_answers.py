"""Speed/accuracy bench for ANSWER transcription: CPU threads x beam size x question-as-hint.

    python eval/bench_answers.py --model faster-whisper-turbo-int8 --threads 4 8 12 --beams 5 2 1 --hint none question

Answer clips come from the virtual-student manifest; each answer is linked to the question it
answers by walking the scenario steps (next / goto / prev move the question), so "question"
mode passes that question text as initial_prompt, the way the app would. Clean audio only.
"""
from __future__ import annotations

import argparse
import itertools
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

CLIPS = ROOT / "tests" / "e2e" / "clips"


def question_of_answers() -> dict[str, str]:
    papers = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in (ROOT / "web" / "papers").glob("*.json")}
    out = {}
    for sc in (ROOT / "tests" / "e2e" / "scenarios").glob("*.json"):
        s = json.loads(sc.read_text(encoding="utf-8"))
        paper = papers.get((s.get("setup") or {}).get("paper"))
        if not paper:
            continue
        qs = paper["questions"]
        q = 1
        for st in s.get("steps", []):
            if st.get("do") == "answer" and st.get("text"):
                if 1 <= q <= len(qs):
                    out.setdefault(st["text"], qs[q - 1] if isinstance(qs[q - 1], str) else qs[q - 1].get("text", ""))
            elif st.get("do") == "command":
                e = st.get("expect")
                if e == "next":
                    q += 1
                elif e == "prev":
                    q = max(1, q - 1)
                elif e == "goto":
                    q = int(st.get("arg") or q)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="faster-whisper-turbo-int8")
    ap.add_argument("--threads", nargs="+", type=int, default=[4])
    ap.add_argument("--beams", nargs="+", type=int, default=[5])
    ap.add_argument("--hint", nargs="+", default=["none"], choices=["none", "question"])
    ap.add_argument("--device", default="cpu", choices=["cpu", "cuda"])
    a = ap.parse_args()
    manifest = json.loads((CLIPS / "manifest.json").read_text(encoding="utf-8"))
    qmap = question_of_answers()
    clips = []
    for v in manifest.values():
        if v["kind"] in ("answer", "practice") and (CLIPS / v["file"]).exists():
            with wave.open(str(CLIPS / v["file"])) as w:
                audio = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
            clips.append((v, audio, qmap.get(v["text"])))
    print(f"{len(clips)} clips, {sum(1 for c in clips if c[2])} with a linked question", flush=True)
    rows = []
    for th in a.threads:
        model = (WhisperModel(str(ROOT / "models" / a.model), device="cuda", compute_type="int8_float16") if a.device == "cuda"
                 else WhisperModel(str(ROOT / "models" / a.model), device="cpu", compute_type="int8", cpu_threads=th))
        model.transcribe(clips[0][1], language="hi", beam_size=1)  # warm-up
        for beam, hint in itertools.product(a.beams, a.hint):
            counts, secs = [], []
            for v, audio, q in clips:
                lang = "en" if v["voice"].startswith("en") else "hi"
                prompt = q if (hint == "question" and q) else None
                t0 = time.perf_counter()
                segs, _ = model.transcribe(audio, language=lang, beam_size=beam, best_of=1, temperature=0.0,
                                           vad_filter=True, condition_on_previous_text=False, initial_prompt=prompt)
                hyp = " ".join(s.text.strip() for s in segs).strip()
                secs.append(time.perf_counter() - t0)
                counts.append(textnorm.compare(v["text"], hyp))
            r = textnorm.rates(counts)
            by = {}
            for lang in ("hi", "en"):
                idx = [i for i, (v, _a, _q) in enumerate(clips) if ("en" if v["voice"].startswith("en") else "hi") == lang]
                rl = textnorm.rates([counts[i] for i in idx])
                by[lang] = {"n": len(idx), "wer_folded": rl["wer_folded"], "wer_strict": rl["wer_strict"]}
            row = {"threads": th, "beam": beam, "hint": hint, "wer_folded": r["wer_folded"], "wer_strict": r["wer_strict"],
                   "median_s": round(statistics.median(secs), 2), "max_s": round(max(secs), 2), "by_lang": by}
            rows.append(row)
            print(json.dumps(row), flush=True)
        del model
    (ROOT / "eval" / f"bench_{a.model}.json").write_text(json.dumps(rows, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
