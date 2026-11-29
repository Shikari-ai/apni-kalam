"""Compare exam-code digit strategies on the lab results (eval/digit_lab/<setting>.json).

For each setting: the server's own answer, each model alone, weighted mixes, and a per-class
bias fitted leave-one-voice-out (fit on the other voices, test on the held-out one), so a gain
only counts if it carries to a voice it was not tuned on.
usage: PYTHONIOENCODING=utf-8 python tests/e2e/digit_lab_report.py
"""
import json
from pathlib import Path

import numpy as np

LAB = Path(__file__).resolve().parent.parent.parent / "eval" / "digit_lab"
CL = [str(i) for i in range(10)] + ["undo"]


def post(lp: dict) -> np.ndarray:
    v = np.array([lp[c] for c in CL], float)
    e = np.exp(v - v.max())
    return e / e.sum()


def acc(rows, pick):
    groups = {}
    right = 0
    for r in rows:
        ok = pick(r) == r["label"]
        right += ok
        g = groups.setdefault(r["voice"], [0, 0])
        g[0] += ok
        g[1] += 1
    return right, len(rows), groups


def by(r, name):
    return next((d for d in r["scores"] if d.get("model") == name), None)


def mixp(r, w_hindi):
    b, h = by(r, "big"), by(r, "hindi")
    if h is None:
        return post(b)
    return (1 - w_hindi) * post(b) + w_hindi * post(h)


def mix(w_hindi, bias=None):
    def pick(r):
        p = mixp(r, w_hindi)
        lp = np.log(p + 1e-12) + (bias if bias is not None else 0)
        return CL[int(np.argmax(lp))]
    return pick


def fit_bias(rows, w, steps=300, lr=0.05):
    """A per-class log-bias that maximises the mean log-likelihood of the right class."""
    b = np.zeros(len(CL))
    P = np.array([mixp(r, w) for r in rows])
    y = np.array([CL.index(r["label"]) for r in rows])
    L = np.log(P + 1e-12)
    for _ in range(steps):
        z = L + b
        z = np.exp(z - z.max(axis=1, keepdims=True))
        q = z / z.sum(axis=1, keepdims=True)
        g = q.mean(axis=0) - np.bincount(y, minlength=len(CL)) / len(y)
        b -= lr * g * 10
        b -= b.mean()
    return b


def main():
    for f in sorted(LAB.glob("*.json")):
        if f.name == "index.json":
            continue
        rows = json.loads(f.read_text("utf-8"))
        global CL      # the classes the ear listened for (no 6 or 8 since codes stopped using them)
        CL = [c for c in [str(i) for i in range(10)] + ["undo"] if c in rows[0]["scores"][0]]
        rows = [r for r in rows if r["label"] in CL]
        print(f"\n=== {f.stem}  ({len(rows)} clips, median {int(np.median([r['ms'] for r in rows]))} ms)")
        r0, n, g = acc(rows, lambda r: str(r["digit"]))
        print(f"server answer: {r0}/{n}   " + "  ".join(f"{k} {v[0]}/{v[1]}" for k, v in g.items()))
        for name, pick in (("turbo only", mix(0.0)), ("hindi only", mix(1.0)), ("w=0.5", mix(0.5)), ("w=0.7", mix(0.7)), ("w=0.85", mix(0.85))):
            rr, n, g = acc(rows, pick)
            print(f"{name:12s}: {rr}/{n}   " + "  ".join(f"{k} {v[0]}/{v[1]}" for k, v in g.items()))
        voices = sorted({r["voice"] for r in rows})
        for w in (0.5, 0.7):
            tot = 0
            per = []
            for v in voices:
                train = [r for r in rows if r["voice"] != v]
                test = [r for r in rows if r["voice"] == v]
                b = fit_bias(train, w)
                rr, nn, _ = acc(test, mix(w, b))
                tot += rr
                per.append(f"{v} {rr}/{nn}")
            print(f"bias LOVO w={w}: {tot}/{len(rows)}   " + "  ".join(per))
        # confusions of the server answer
        conf = {}
        for r in rows:
            if str(r["digit"]) != r["label"]:
                k = (r["label"], str(r["digit"]))
                conf[k] = conf.get(k, 0) + 1
        print("server confusions (said->picked: n):", ", ".join(f"{a}->{b}: {c}" for (a, b), c in sorted(conf.items(), key=lambda x: -x[1])[:12]))


if __name__ == "__main__":
    main()
