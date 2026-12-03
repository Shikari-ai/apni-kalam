"""Koyal's tail padding: silence after the speech before decoding (server/koyal_ear.py TAIL_PAD_S).

Real interview clips cut mid-sentence made Koyal write words past the end of the audio ("...लेकिन उसके
बाद उसको पढ़ाई करना चाहता हूँ" where turbo heard "...लेकिन उसके"); silence after the speech stopped most
of it. But on the GPU (fp32) a pure tone followed by silence came out "पेड़ों पर" (test_stt_smoke): the
sudden stop is a click. So: variants, each on every set with a reference, plus sounds that are not
speech and must stay empty.

  FLEURS        418 real Hindi recordings, human transcripts (koyal-try/pcm, koyal_fleurs.json)
  exam-style    73 Hindi / Hinglish exam answers, the sentence said (eval/clips/lang)
  interviews    259 clips of 5 blind / low-vision women, YouTube's captions (C:/Users/super/kalam-real-voices)
  not speech    tones, hum, buzz and noise at several levels: anything written is invented

    python -X utf8 eval/koyal_pad_eval.py [--gpu] [--sets fleurs,exam,interviews,noise]

Variants: none | zeros (0.3 s) | fade (30 ms fade-out, then 0.3 s zeros).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402
from server import asr, koyal_ear, koyal_sherpa  # noqa: E402

SR = 16000
PAD_S, FADE_S = 0.3, 0.03


def variant(x: np.ndarray, how: str) -> np.ndarray:
    if how == "none":
        return x
    y = np.array(x, dtype=np.float32)
    if how == "fade":
        n = min(len(y), int(FADE_S * SR))
        y[len(y) - n:] *= 0.5 * (1 + np.cos(np.linspace(0, np.pi, n, dtype=np.float32)))
    return np.concatenate([y, np.zeros(int(PAD_S * SR), np.float32)])


def not_speech() -> list[tuple[str, np.ndarray]]:
    rng = np.random.default_rng(7)
    t = np.arange(2 * SR, dtype=np.float32) / SR
    out = []
    for f in (120, 220, 440, 1000, 3000):
        for a in (0.05, 0.3):
            out.append((f"tone {f} Hz {a}", (a * np.sin(2 * np.pi * f * t)).astype(np.float32)))
    hum = 0.1 * np.sin(2 * np.pi * 50 * t) + 0.05 * np.sin(2 * np.pi * 100 * t) + 0.03 * np.sin(2 * np.pi * 150 * t)
    out.append(("mains hum", hum.astype(np.float32)))
    buzz = np.sign(np.sin(2 * np.pi * 180 * t)) * 0.05
    out.append(("buzz", buzz.astype(np.float32)))
    for a in (0.01, 0.05, 0.2):
        out.append((f"white noise {a}", (a * rng.standard_normal(len(t))).astype(np.float32)))
    pink = np.cumsum(rng.standard_normal(len(t))).astype(np.float32)
    pink = (pink - pink.mean()) / (np.abs(pink).max() + 1e-9) * 0.1
    out.append(("brown noise", pink))
    fan = (0.05 * rng.standard_normal(len(t)) * (1 + 0.5 * np.sin(2 * np.pi * 3 * t))).astype(np.float32)
    out.append(("fan whoosh", fan))
    return out


def sets(which: list[str]):
    if "fleurs" in which:
        d = json.loads(Path("C:/Users/super/koyal-try/koyal_fleurs.json").read_text("utf-8"))
        yield "FLEURS", [(Path("C:/Users/super/koyal-try/pcm") / r["file"], r["ref"]) for r in d["detail"]]
    if "exam" in which:
        lang = ROOT / "eval/clips/lang"
        man = json.loads((lang / "manifest.json").read_text("utf-8"))
        yield "exam-style", [(lang / x["file"], x["text"]) for x in man if x["set"] != "english"]
    if "interviews" in which:
        data = Path("C:/Users/super/kalam-real-voices")
        man = json.loads((data / "manifest.json").read_text("utf-8"))
        yield "interviews (YouTube ref)", [(data / "clips" / x["file"], x["youtube"]) for x in man]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--gpu", action="store_true", help="Koyal as the app runs it (fp32 on the GPU when there is one)")
    ap.add_argument("--sets", default="fleurs,exam,interviews,noise")
    a = ap.parse_args()
    which = a.sets.split(",")
    if a.gpu:
        koyal_ear.TAIL_PAD_S = 0.0                 # the variants pad here
        print("Koyal:", koyal_ear.load())

        def decode(x):
            return koyal_ear.hear(x)["text"]
    else:
        rec = koyal_sherpa.open_recognizer("cpu", "int8", 8)

        def decode(x):
            return koyal_sherpa.decode(rec, x)
    hows = ("none", "zeros", "fade")
    if "noise" in which:
        bad = {h: [] for h in hows}
        sounds = not_speech()
        for name, x in sounds:
            for h in hows:
                txt = decode(variant(asr.trim_silence(x), h))
                if txt.strip():
                    bad[h].append(f"{name}: {txt}")
        print(f"not speech ({len(sounds)} sounds): " + ", ".join(f"{h} wrote words for {len(b)}" for h, b in bad.items()))
        for h, b in bad.items():
            for line in b:
                print(f"   [{h}] {line}")
    for name, rows in sets(which):
        stats = {h: {"err": 0, "ref": 0, "exact": 0, "words": 0} for h in hows}
        for path, ref in rows:
            y, sr = sf.read(path, dtype="float32")
            if y.ndim > 1:
                y = y.mean(axis=1)
            speech = asr.trim_silence(y)            # what the server hands Koyal
            for h in hows:
                out = decode(variant(speech, h))
                c = textnorm.compare(ref, out)
                st = stats[h]
                st["err"] += c["err_folded"]
                st["ref"] += c["ref_words_folded"]
                st["exact"] += textnorm.same_words(ref, out)
                st["words"] += len(textnorm.tokens(out))
        print(f"{name} ({len(rows)} clips):")
        for h, st in stats.items():
            print(f"   {h:5s}: words wrong {st['err'] / max(1, st['ref']):.1%}, word for word {st['exact']}, words written {st['words']}")


if __name__ == "__main__":
    main()
