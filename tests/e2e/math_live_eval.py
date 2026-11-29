"""Score maths-ear settings on clips the app really recorded (the browser mic path, not clean WAVs).

usage: PYTHONIOENCODING=utf-8 python tests/e2e/math_live_eval.py CLIPDIR [--base URL]
CLIPDIR holds <n>-answer.wav files from one r_maths_paper session; EXPECT maps them in order.
"""
import argparse
import json
import subprocess
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
# r_maths_paper answers, three tries each, in the order they were said
EXPECT = ["x² + 2x − 8 = 0"] * 3 + ["(x + 4) × (x − 2) = 0"] * 3 + ["इसलिए x = 2 या x = −4"] * 3 + ["(a + b)² = a² + 2ab + b²"] * 3 \
    + ["√144 12 है"] * 3 + ["तीनों कोणों का योग 180° होता है"] * 3

VARIANTS = {
    "turbo+maths prompt (now)": {"math": "1"},
    "turbo, no prompt": {"math": "1", "math_prompt": "0"},
    "hindi model+maths prompt": {"math": "1", "ear": "hindi"},
    "hindi model, no prompt": {"math": "1", "ear": "hindi", "math_prompt": "0"},
}


def notation(texts):
    js = ("import('file:///" + (ROOT / 'web' / 'math.js').as_posix() + "').then(m => {"
          "const t = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
          "process.stdout.write(JSON.stringify(t.map(x => m.toNotation(x))));})")
    r = subprocess.run(["node", "-e", js], input=json.dumps(texts), capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("clipdir")
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--only", default=None)
    a = ap.parse_args()
    clips = sorted(Path(a.clipdir).glob("*-answer.wav"))[:len(EXPECT)]
    for name, q in VARIANTS.items():
        if a.only and a.only not in name:
            continue
        texts, ms = [], []
        for c in clips:
            qs = urllib.parse.urlencode({"lang": "hi", "mode": "answer", **q})
            r = urllib.request.Request(f"{a.base}/api/stt?{qs}", data=c.read_bytes(), headers={"Content-Type": "audio/wav"})
            res = json.load(urllib.request.urlopen(r, timeout=120))
            texts.append(res.get("text", "")); ms.append(res.get("ms", 0))
        nots = notation(texts)
        ok = [n == e for n, e in zip(nots, EXPECT)]
        print(f"\n=== {name}: {sum(ok)}/{len(ok)} exact, median {sorted(ms)[len(ms) // 2]} ms")
        for c, t, n, e, g in zip(clips, texts, nots, EXPECT, ok):
            print(f"  {'OK ' if g else '-- '}{c.name}: {t}\n       -> {n}" + ("" if g else f"   (want {e})"))


if __name__ == "__main__":
    main()
