"""Does a model invent words in silence? Answer clips get 0.5 s of room noise before and
1.5 s after (what a real key-mode answer looks like: she stops, then holds Space).

    python eval/tail_probe.py --models faster-whisper-turbo-int8 faster-whisper-hindi-large-v2-vasista22 --device cuda

For each clip: transcribe raw (no trimming, worst case) and with the app's trim_silence.
A clip "invents" when the transcript has 3+ more words than what was said. Reports the
rate per model and setting, and prints the invented text so it can be read.
"""
from __future__ import annotations

import argparse
import json
import sys
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from server.asr import trim_silence  # noqa: E402
import textnorm  # noqa: E402

CLIPS = ROOT / "tests" / "e2e" / "clips"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="+", required=True)
    ap.add_argument("--device", default="cuda", choices=["cpu", "cuda"])
    a = ap.parse_args()
    man = json.loads((CLIPS / "manifest.json").read_text(encoding="utf-8"))
    rng = np.random.default_rng(7)
    items = []
    for v in man.values():
        if v["kind"] not in ("answer", "practice"):
            continue
        with wave.open(str(CLIPS / v["file"])) as w:
            x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
        noise = lambda s: (rng.standard_normal(int(16000 * s)) * 0.003).astype(np.float32)  # quiet room
        items.append((v, np.concatenate([noise(0.5), x, noise(1.5)])))
    report = {}
    for name in a.models:
        m = (WhisperModel(str(ROOT / "models" / name), device="cuda", compute_type="int8_float16") if a.device == "cuda"
             else WhisperModel(str(ROOT / "models" / name), device="cpu", compute_type="int8"))
        for setting in ("raw", "trimmed"):
            invented, counts = 0, []
            for v, x in items:
                lang = "en" if v["voice"].startswith("en") else "hi"
                clip = trim_silence(x) if setting == "trimmed" else x
                segs, _ = m.transcribe(clip, language=lang, beam_size=5, temperature=0.0, vad_filter=True,
                                       word_timestamps=True, condition_on_previous_text=False)
                hyp = " ".join(s.text.strip() for s in segs).strip()
                counts.append(textnorm.compare(v["text"], hyp))
                if len(textnorm.tokens(hyp)) >= len(textnorm.tokens(v["text"])) + 3:
                    invented += 1
                    print(f"  [{name} {setting}] said: {v['text'][:60]} | heard: {hyp[:140]}")
            r = textnorm.rates(counts)
            report[f"{name}:{setting}"] = {"invented": f"{invented}/{len(items)}", "wer_folded": r["wer_folded"]}
            print(name, setting, json.dumps(report[f"{name}:{setting}"]), flush=True)
        del m
    (ROOT / "eval" / "tail_probe.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
