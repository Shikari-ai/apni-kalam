"""Whole exam code in one go: synthetic voices say all six digits; does the right paper open?

For each voice, speed and code it sends the clip to /api/stt?mode=code (as the code screen does)
and applies the screen's own rule (web/app.js joinWhole): open a paper when the transcript's
digits ARE a code on the laptop, or are within 2 edits of the best-scoring code with p >= 0.9;
otherwise fall back to one digit per press. Codes that exist on no paper must never open one.
usage: PYTHONIOENCODING=utf-8 python tests/e2e/code_whole_check.py [--base http://localhost:8790]
"""
import argparse
import io
import json
import subprocess
import sys
import time
import urllib.parse
import urllib.request
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(HERE))
import make_clips  # noqa: E402

HI = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]
EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]
VOICES = {"hi": ("hi", HI), "hi_IN-pratham-medium": ("hi", HI), "en": ("en", EN), "en_US-hfc_male-medium": ("en", EN)}


def wav_bytes(x: np.ndarray) -> bytes:
    pad = np.zeros(int(0.35 * 16000), np.float32)
    x = make_clips.to_level(np.concatenate([pad, x.astype(np.float32), pad]), -23.0)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def parse_digits(texts: list[str]) -> list[str]:
    """The app's own parser (web/lang.js parseDigits), so this judges exactly as the screen does."""
    js = ("import { parseDigits } from './web/lang.js';"
          "const t = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
          "console.log(JSON.stringify(t.map((s) => parseDigits(s).digits.join(''))));")
    js = js.replace("require('fs')", "(await import('node:fs'))")
    out = subprocess.run(["node", "--input-type=module", "-e", js], input=json.dumps(texts), capture_output=True,
                         text=True, encoding="utf-8", cwd=ROOT, check=True)
    return json.loads(out.stdout)


def edit(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        cur = [i]
        for j in range(1, len(b) + 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (a[i - 1] != b[j - 1])))
        prev = cur
    return prev[len(b)]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    a = ap.parse_args()
    known = {p["code"] for p in json.load(urllib.request.urlopen(f"{a.base}/api/papers")) if p.get("code")}
    unknown = ["123457", "975310"]                       # sayable codes no paper has
    rows = []
    for voice, (vlang, words) in VOICES.items():
        for code in sorted(known) + unknown:
            for sp in (0.9, 1.1):
                text = ", ".join(words[int(d)] for d in code)
                clip = wav_bytes(make_clips.synth(text, voice, sp))
                q = urllib.parse.urlencode({"lang": "hi", "mode": "code"})
                t0 = time.perf_counter()
                r = json.load(urllib.request.urlopen(urllib.request.Request(
                    f"{a.base}/api/stt?{q}", data=clip, headers={"Content-Type": "audio/wav"}), timeout=120))
                rows.append({"voice": voice, "code": code, "speed": sp, "text": r.get("text", ""),
                             "texts": list((r.get("texts") or {}).values()), "best": r.get("code"),
                             "p": r.get("code_p") or 0, "ms": int((time.perf_counter() - t0) * 1000)})
    flat = [t for r in rows for t in [r["text"], *r["texts"]]]
    parsed = iter(parse_digits(flat))
    for r in rows:
        reads = []
        for _ in range(1 + len(r["texts"])):
            d = next(parsed)
            if len(d) > 6 and all(x == d[i % 6] for i, x in enumerate(d[6:])):
                d = d[:6]                          # the ear ran on and said it twice (as joinWhole)
            reads.append(d)
        r["heard"] = " / ".join(reads)
        exact = next((d for d in reads if len(d) == 6 and d in known), None)
        if exact:
            r["opened"] = exact
        elif r["best"] and r["p"] >= 0.9 and any(4 <= len(d) <= 8 and edit(d, r["best"]) <= 2 for d in reads):
            r["opened"] = r["best"]
        else:
            r["opened"] = None
    real = [r for r in rows if r["code"] in known]
    fake = [r for r in rows if r["code"] not in known]
    right = sum(r["opened"] == r["code"] for r in real)
    wrong = sum(r["opened"] not in (None, r["code"]) for r in real)
    false_open = sum(r["opened"] is not None for r in fake)
    print(f"real codes: {right}/{len(real)} opened the right paper in one go, {wrong} opened a WRONG paper, "
          f"{len(real) - right - wrong} fell back to one digit per press")
    print(f"codes no paper has: {false_open}/{len(fake)} opened a paper (must be 0)")
    print(f"median {int(np.median([r['ms'] for r in rows]))} ms a code")
    for r in rows:
        if r["opened"] != (r["code"] if r["code"] in known else None):
            print(f"  {r['voice']} {r['code']} x{r['speed']}: heard {r['heard']!r} ({r['text']!r}) best {r['best']} p={r['p']} -> {r['opened']}")
    (ROOT / "eval" / "code_whole.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
