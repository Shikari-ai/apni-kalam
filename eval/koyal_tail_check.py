"""Does Koyal invent words past the end of speech? Real-interview clips (eval/real_interviews.py) where
Koyal wrote many more words than YouTube's captions: hear them again with turbo through the same
server (ear=big: Whisper with the timing guard that drops words after her voice stops) and count words
per second of voice. Words beyond ~5 per second of voice are not speech.

    python -X utf8 eval/koyal_tail_check.py [--base URL] [--who "Ayushi Dabas"] [--n 12]
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402
from server import asr  # noqa: E402

DATA = Path("C:/Users/super/kalam-real-voices")


def voiced_seconds(y: np.ndarray, sr: int = 16000) -> float:
    """Seconds of 20 ms frames within 30 dB of the clip's loudest frames."""
    f = 320
    n = len(y) // f
    if n == 0:
        return 0.0
    rms = np.sqrt(np.mean(y[: n * f].reshape(n, f) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    return float(np.sum(db > np.percentile(db, 95) - 30)) * f / sr


def stt(base: str, body: bytes, ear: str | None = None) -> dict:
    q = "/api/stt?lang=hi&mode=answer" + (f"&ear={ear}" if ear else "")
    req = urllib.request.Request(base + q, data=body, headers={"Content-Type": "audio/wav"}, method="POST")
    return json.loads(urllib.request.urlopen(req, timeout=120).read())


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8795")
    ap.add_argument("--who", default="")
    ap.add_argument("--n", type=int, default=12)
    ap.add_argument("--tag", default="now2")
    a = ap.parse_args()
    items = json.loads((DATA / "manifest.json").read_text("utf-8"))
    res = json.loads((DATA / "results" / f"{a.tag}.json").read_text("utf-8"))
    rows = []
    for it in items:
        if a.who and it["who"] != a.who:
            continue
        k = res.get(it["id"], {}).get("text", "")
        extra = len(textnorm.tokens(k)) - len(textnorm.tokens(it["youtube"]))
        rows.append((extra, it, k))
    rows.sort(key=lambda r: -r[0])
    tot = {"koyal": 0, "turbo": 0, "youtube": 0, "voice": 0.0}
    for extra, it, k in rows[: a.n]:
        body = (DATA / "clips" / it["file"]).read_bytes()
        y, sr = sf.read(DATA / "clips" / it["file"], dtype="float32")
        v = voiced_seconds(y, sr)
        tb = stt(a.base, body, ear="big")
        nk, nt, ny = len(textnorm.tokens(k)), len(textnorm.tokens(tb.get("text", ""))), len(textnorm.tokens(it["youtube"]))
        tot["koyal"] += nk
        tot["turbo"] += nt
        tot["youtube"] += ny
        tot["voice"] += v
        print(f"\n{it['id']} clip {len(y) / sr:.1f} s, voice {v:.1f} s | words: Koyal {nk} ({nk / max(v, .1):.1f}/s), "
              f"turbo {nt} ({nt / max(v, .1):.1f}/s), YouTube {ny}")
        print(f"  YouTube: {it['youtube']}\n  Koyal  : {k}\n  turbo  : {tb.get('text', '')}"
              + (f"  [late words removed: {tb.get('late_words_removed')}]" if tb.get("late_words_removed") else ""))
    v = max(tot["voice"], 0.1)
    print(f"\nTOTAL voice {tot['voice']:.0f} s: Koyal {tot['koyal']} words ({tot['koyal'] / v:.1f}/s), "
          f"turbo {tot['turbo']} ({tot['turbo'] / v:.1f}/s), YouTube {tot['youtube']} ({tot['youtube'] / v:.1f}/s)")


if __name__ == "__main__":
    main()
