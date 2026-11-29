"""Exam-code digits: does the real ear hear one spoken digit per press?

Synthesises every digit 0-9 (Hindi words with two Hindi voices, English words with two English
voices, three speeds), sends each clip to the running app's /api/stt?mode=digits exactly as the
code screen does, and parses the text with web/lang.js parseDigits (via node).

usage: PYTHONIOENCODING=utf-8 python tests/e2e/code_digits_check.py [--base http://localhost:8790]
"""
import argparse
import io
import json
import subprocess
import sys
import urllib.request
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_clips  # noqa: E402

HI = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]
EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
VOICES = {"hi": ["hi", "hi_IN-pratham-medium"], "en": ["en", "en_US-hfc_male-medium"]}   # "hi"/"en" = the virtual student
SPEEDS = (0.85, 1.0, 1.2)


def wav_bytes(x: np.ndarray) -> bytes:
    pad = np.zeros(int(0.35 * 16000), np.float32)          # the gap around a word after the beep
    x = make_clips.to_level(np.concatenate([pad, x, pad]), -23.0)
    pcm = (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000); w.writeframes(pcm)
    return buf.getvalue()


def stt(base: str, data: bytes, lang: str) -> dict:
    req = urllib.request.Request(f"{base}/api/stt?lang={lang}&mode=digits", data=data, headers={"Content-Type": "audio/wav"})
    return json.load(urllib.request.urlopen(req, timeout=60))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    a = ap.parse_args()
    rows = []
    # English digits are also said while the screen is in Hindi (the usual case): test both.
    for lang, words, vlang in (("hi", HI, "hi"), ("en", EN, "en"), ("hi", EN, "en")):
        for v in VOICES[vlang]:
            for sp in SPEEDS:
                for d, w in enumerate(words):
                    try:
                        x = make_clips.synth(w, v, sp)
                    except Exception as exc:       # a voice not on this machine
                        print("skip", v, exc)
                        break
                    r = stt(a.base, wav_bytes(x), lang)
                    rows.append({"lang": lang if words is HI or lang == "en" else "hi+en-words", "voice": v, "speed": sp, "digit": d, "word": w,
                                 "text": r.get("text", ""), "ms": r.get("ms"), "dropped": r.get("drop_reason"),
                                 "picked": r.get("digit"), "p": r.get("digit_p"),
                                 "top": r.get("digit_top")})
    parsed = [[r["picked"]] if isinstance(r["picked"], int) else [] for r in rows]
    ok = 0
    bad = []
    for r, ds in zip(rows, parsed):
        r["parsed"] = ds
        if ds == [r["digit"]]:
            ok += 1
        else:
            bad.append(r)
    print(f"{ok}/{len(rows)} clips gave exactly the right digit")
    by = {}
    for r in rows:
        k = (r["lang"], r["voice"])
        by.setdefault(k, [0, 0])
        by[k][1] += 1
        by[k][0] += r["parsed"] == [r["digit"]]
    for (lang, v), (g, n) in by.items():
        print(f"  {lang} {v}: {g}/{n}")
    wrong = sum(1 for r in rows if isinstance(r["picked"], int) and r["picked"] != r["digit"])
    unclear = sum(1 for r in rows if r["picked"] is None)
    print(f"wrong digit picked: {wrong}, unclear (asks again): {unclear}")
    print("median ms:", int(np.median([r["ms"] or 0 for r in rows])) if rows else None)
    for r in bad:
        print(f"  MISS {r['lang']} {r['voice']} x{r['speed']} {r['digit']} '{r['word']}' -> picked {r['picked']} p={r['p']} top={r['top']}")
    (HERE.parent.parent / "eval" / "code_digits.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    return 0 if ok == len(rows) else 1


if __name__ == "__main__":
    sys.exit(main())
