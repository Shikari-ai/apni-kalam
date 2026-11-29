"""Exam-code digit lab: one fixed clip set, scored by the running app.

1. builds (once) eval/digit_lab/clips/*.wav: Piper voices (Hindi student, Hindi male, 2 English)
   at 3 speeds, and the Windows Indian-English voices Heera / Ravi (English words, and Hindi digits
   in Roman letters) from tests/e2e/winvoice.ps1, plus "गलत" / "galat" / "wrong" for undo;
2. sends every clip to /api/stt?mode=digits (lang=hi, the code screen's default) and keeps the
   per-model class scores in eval/digit_lab/final.json (read by digit_lab_report.py).
usage: PYTHONIOENCODING=utf-8 python tests/e2e/digit_lab.py [--base ...] [--winclips DIR]
"""
import argparse
import io
import json
import sys
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import make_clips  # noqa: E402

LAB = ROOT / "eval" / "digit_lab"
HI = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]
EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
EN_IN_HI = ["ज़ीरो", "वन", "टू", "थ्री", "फ़ोर", "फ़ाइव", "सिक्स", "सेवन", "एट", "नाइन"]


def to_wav(x: np.ndarray) -> bytes:
    pad = np.zeros(int(0.35 * 16000), np.float32)
    x = make_clips.to_level(np.concatenate([pad, x.astype(np.float32), pad]), -23.0)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def read_any(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        sr, ch, n = w.getframerate(), w.getnchannels(), w.getnframes()
        x = np.frombuffer(w.readframes(n), "<i2").astype(np.float32) / 32768.0
    if ch > 1:
        x = x.reshape(-1, ch).mean(axis=1)
    return make_clips.resample(x, sr, 16000)


def build(winclips: Path | None) -> list[dict]:
    clips_dir = LAB / "clips"
    index = LAB / "index.json"
    if index.is_file():
        return json.loads(index.read_text("utf-8"))
    clips_dir.mkdir(parents=True, exist_ok=True)
    items = []

    def add(voice, label, word, x, speed=1.0):
        name = f"{voice}_{label}_{len(items):03d}.wav"
        (clips_dir / name).write_bytes(to_wav(x))
        items.append({"file": name, "voice": voice, "label": label, "word": word, "speed": speed})

    for v, vname in (("hi", "piper_hi_f"), ("hi_IN-pratham-medium", "piper_hi_m")):
        for sp in (0.85, 1.0, 1.2):
            for d, w in enumerate(HI):
                add(vname, str(d), w, make_clips.synth(w, v, sp), sp)
            add(vname, "undo", "गलत", make_clips.synth("गलत", v, sp), sp)
        for d, w in enumerate(EN_IN_HI):                     # a Hindi speaker saying "four"
            add(vname, str(d), w, make_clips.synth(w, v))
    for v, vname in (("en", "piper_en_f"), ("en_US-hfc_male-medium", "piper_en_m")):
        for sp in (0.85, 1.0, 1.2):
            for d, w in enumerate(EN):
                add(vname, str(d), w, make_clips.synth(w, v, sp), sp)
        add(vname, "undo", "wrong", make_clips.synth("wrong", v))
    if winclips and winclips.is_dir():
        for vname in ("Heera", "Ravi"):
            d0 = winclips / vname
            for d in range(10):
                for kind in ("en", "hi"):
                    f = d0 / f"{kind}_{d}.wav"
                    if f.is_file():
                        add(f"win_{vname.lower()}", str(d), f"{kind}:{d}", read_any(f))
            for kind in ("en", "hi"):
                f = d0 / f"{kind}_undo.wav"
                if f.is_file():
                    add(f"win_{vname.lower()}", "undo", f"{kind}:undo", read_any(f))
    index.write_text(json.dumps(items, ensure_ascii=False, indent=1), "utf-8")
    return items


def score(base: str, items: list[dict]) -> list[dict]:
    out = []
    for it in items:
        q = {"lang": "hi", "mode": "digits"}
        data = (LAB / "clips" / it["file"]).read_bytes()
        req = urllib.request.Request(f"{base}/api/stt?" + urllib.parse.urlencode(q), data=data,
                                     headers={"Content-Type": "audio/wav"})
        r = json.load(urllib.request.urlopen(req, timeout=120))
        out.append({**it, "digit": r.get("digit"), "p": r.get("digit_p"), "scores": r.get("digit_scores"),
                    "ms": r.get("ms")})
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--winclips", default="")
    ap.add_argument("--out", default="final", help="results name: eval/digit_lab/<out>.json")
    a = ap.parse_args()
    items = build(Path(a.winclips) if a.winclips else None)
    print(len(items), "clips")
    rows = score(a.base, items)
    (LAB / f"{a.out}.json").write_text(json.dumps(rows, ensure_ascii=False), "utf-8")
    ok = sum(1 for r in rows if str(r["digit"]) == r["label"])
    print(f"{ok}/{len(rows)} right, median {int(np.median([r['ms'] for r in rows]))} ms")
    return 0


if __name__ == "__main__":
    sys.exit(main())
