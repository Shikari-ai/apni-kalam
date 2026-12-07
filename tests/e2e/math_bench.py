"""Spoken maths through the real speech path: what does Kalam write?

Synthesises each sentence with the virtual student's voice (Piper, Hindi female; English female
for the English lines), sends it to /api/stt like the app does and compares the words that came
back with the words that were said (digits and number words count as the same number).

usage: PYTHONIOENCODING=utf-8 python tests/e2e/math_bench.py [--base URL] [--prompt "..."] [--math]
"""
import argparse
import json
import re
import sys
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[1] / "tools" / "demo"))
import director  # noqa: E402  (wav_of: the virtual student's voice, as in the demo)
import make_clips  # noqa: E402

# (said, lang, what the answer book must show: exact, or ~ = these parts must appear, | between parts)
CASES = [
    ("एक्स का वर्ग प्लस दो एक्स बराबर आठ", "hi", "x² + 2x = 8"),
    ("दो बटा तीन प्लस एक बटा तीन बराबर एक", "hi", "2/3 + 1/3 = 1"),
    ("नौ का वर्गमूल तीन होता है", "hi", "√9 3 होता है"),
    ("त्रिभुज के तीनों कोणों का योग एक सौ अस्सी डिग्री होता है", "hi", "~180°"),
    ("ए प्लस बी का पूरा वर्ग बराबर ए का वर्ग प्लस दो ए बी प्लस बी का वर्ग", "hi", "(a + b)² = a² + 2ab + b²"),
    ("एक्स बराबर दो या एक्स बराबर माइनस चार", "hi", "x = 2 या x = −4"),
    ("एक सौ चवालीस का वर्गमूल बारह है", "hi", "√144 12 है"),
    ("तीन एक्स माइनस पाँच बराबर दस", "hi", "3x − 5 = 10"),
    ("इसलिए एक्स बराबर पाँच", "hi", "इसलिए x = 5"),
    ("वृत्त का क्षेत्रफल पाई आर का वर्ग होता है", "hi", "~πr²"),
    ("पच्चीस गुणा चार बराबर सौ", "hi", "25 × 4 = 100"),
    ("दो की घात पाँच बराबर बत्तीस", "hi", "2⁵ = 32"),
    ("वाई बराबर दो एक्स प्लस तीन", "hi", "y = 2x + 3"),
    ("कोष्ठक खोलो एक्स प्लस एक कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस एक कोष्ठक बंद", "hi", "(x + 1) × (x − 1)"),
    ("एक्स स्क्वेयर प्लस टू एक्स इक्वल्स एट", "hi", "x² + 2x = 8"),
    # held out: nothing like these is in the maths prompt
    ("एक्स का घन माइनस आठ बराबर शून्य", "hi", "x³ − 8 = 0"),
    ("दो एक्स प्लस तीन वाई बराबर बारह", "hi", "2x + 3y = 12"),
    ("चार का वर्ग सोलह होता है", "hi", "4² 16 होता है"),
    ("साइन तीस डिग्री बराबर एक बटा दो", "hi", "sin 30° = 1/2"),
    ("आयत का क्षेत्रफल बराबर लंबाई गुणा चौड़ाई", "hi", "~=|×"),
    ("पचास का बीस प्रतिशत दस होता है", "hi", "~20%"),
    ("एक्स बराबर माइनस बी प्लस माइनस बी का वर्ग माइनस चार ए सी का वर्गमूल, बटा दो ए", "hi", "x = (−b ± √(b² − 4ac))/2a"),
    ("x squared plus two x equals eight", "en", "x² + 2x = 8"),
    ("the square root of one hundred and forty four is twelve", "en", "√144 is 12"),
    ("a plus b whole squared equals a squared plus two a b plus b squared", "en", "(a + b)² = a² + 2ab + b²"),
    # 2026-12-07: "all N" words stay words (the ear wrote "तीनों कोणों" as "3 कोणों"), and comparisons
    ("दोनों कोणों का योग नब्बे डिग्री है", "hi", "दोनों कोणों का योग 90° है"),
    ("चारों भुजाओं की लंबाई बराबर होती है", "hi", "चारों भुजाओं की लंबाई बराबर होती है"),
    ("तीनों भुजाओं का योग बारह सेंटीमीटर है", "hi", "तीनों भुजाओं का योग 12 सेंटीमीटर है"),
    ("एक्स पाँच से कम है", "hi", "x < 5 है"),
    ("दो एक्स प्लस तीन, नौ से बड़ा या बराबर है", "hi", "2x + 3 ≥ 9 है"),
    ("x is less than or equal to seven", "en", "x ≤ 7"),
]

HI_NUM = {"शून्य": 0, "एक": 1, "दो": 2, "तीन": 3, "चार": 4, "पाँच": 5, "पांच": 5, "छह": 6, "सात": 7, "आठ": 8, "नौ": 9,
          "दस": 10, "बारह": 12, "पच्चीस": 25, "बत्तीस": 32, "सौ": 100, "चवालीस": 44, "अस्सी": 80}


def norm_words(s):
    s = re.sub(r"[।.,?!:;\"'“”()]", " ", s.lower())
    return [w for w in s.split() if w]


def score(said, got):
    a, b = norm_words(said), norm_words(got)
    # word error rate, plain Levenshtein on words
    d = list(range(len(b) + 1))
    for i in range(1, len(a) + 1):
        prev, d[0] = d[0], i
        for j in range(1, len(b) + 1):
            cur = d[j]
            d[j] = min(d[j] + 1, d[j - 1] + 1, prev + (a[i - 1] != b[j - 1]))
            prev = cur
    return d[len(b)] / max(1, len(a))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--prompt", default=None)
    ap.add_argument("--math", action="store_true", help="send math=1 (the app's maths mode)")
    ap.add_argument("--only", default=None, help="comma-separated case numbers")
    ap.add_argument("--ear", default=None, help="force a model: big | hindi | small")
    ap.add_argument("--mprompt", default=None, help="try another maths prompt (server experiments)")
    ap.add_argument("--no-math-prompt", action="store_true", help="maths mode without the maths vocabulary prompt")
    ap.add_argument("--json", default=None, help="write results here")
    ap.add_argument("--fresh", action="store_true", help="synthesise new clips instead of the fixed ones")
    a = ap.parse_args()
    only = {int(x) for x in a.only.split(",")} if a.only else None
    rows, tot = [], 0.0
    for i, (said, lang, means) in enumerate(CASES, 1):
        if only and i not in only:
            continue
        voice = "hi" if lang == "hi" else "en"
        # The synthetic voice differs a little on every synthesis (Piper samples noise), which moved
        # the score between runs (21-24/25). Fixed clips, made once, compare settings fairly; --fresh
        # makes new ones.
        cache = HERE / "clips" / "math_bench" / f"{i:02d}.wav"
        if cache.is_file() and not a.fresh:
            wav = cache.read_bytes()
        else:
            x = make_clips.synth(said, voice)
            wav = director.wav_of(said) if lang == "hi" else _wav_en(x)
            cache.parent.mkdir(parents=True, exist_ok=True)
            cache.write_bytes(wav)
        q = {"lang": lang, "mode": "answer"}
        if a.prompt:
            q["prompt"] = a.prompt
        if a.math:
            q["math"] = "1"
        if a.ear:
            q["ear"] = a.ear
        if a.mprompt:
            q["mprompt"] = a.mprompt
        if a.no_math_prompt:
            q["math_prompt"] = "0"
        r = urllib.request.Request(f"{a.base}/api/stt?{urllib.parse.urlencode(q)}", data=wav, headers={"Content-Type": "audio/wav"})
        res = json.load(urllib.request.urlopen(r, timeout=120))
        got = res.get("text", "")
        wer = score(said, got)
        tot += wer
        rows.append({"n": i, "said": said, "got": got, "math": res.get("math"), "wer": round(wer, 2), "ms": res.get("ms")})
        print(f"{i:2d} wer {wer:4.2f} {res.get('ms', 0):5d} ms | {said}\n   -> {got}" + (f"\n   => {res['math']}" if res.get("math") else ""), flush=True)
    print(f"\nmean word error {tot / max(1, len(rows)):.3f} over {len(rows)} sentences")
    nots = notation([r["got"] for r in rows])
    right = 0
    for r, n in zip(rows, nots):
        want = CASES[r["n"] - 1][2]
        ok = all(x in n for x in want[1:].split("|")) if want.startswith("~") else n == want
        r["notation"], r["right"] = n, ok
        right += ok
        print(f"{'OK' if ok else '--'} {r['n']:2d} {n}" + ("" if ok else f"   (want {want})"))
    ms = sorted(r["ms"] or 0 for r in rows)
    print(f"\nanswer book right: {right}/{len(rows)}; median {ms[len(ms) // 2]} ms")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")


def notation(texts):
    import subprocess
    js = ("import('file:///" + (HERE.parents[1] / "web" / "math.js").as_posix() + "').then(m => {"
          "const t = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
          "process.stdout.write(JSON.stringify(t.map(x => m.toNotation(x))));})")
    r = subprocess.run(["node", "-e", js], input=json.dumps(texts), capture_output=True, text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def _wav_en(x):
    import io
    import wave
    import numpy as np
    x = make_clips.to_level(np.concatenate([np.zeros(3200, np.float32), x.astype(np.float32), np.zeros(3200, np.float32)]), -21.0)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


if __name__ == "__main__":
    main()
