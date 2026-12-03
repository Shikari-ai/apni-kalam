"""Real voices: blind / low-vision women answering interview questions (public YouTube interviews).

The audio and YouTube's Hindi captions live OUTSIDE the repo (C:/Users/super/kalam-real-voices, never
committed: other people's recordings, for local testing only). Nobody wrote human transcripts of
these, so YouTube's own captions (Google's ear) are the third opinion, not the truth:

    python -X utf8 eval/real_interviews.py cut                      # her answers -> clips + manifest
    python -X utf8 eval/real_interviews.py run --base URL --tag now  # each clip through /api/stt
    python -X utf8 eval/real_interviews.py report [--show N]

cut: caption words with YouTube's word timings -> pieces of 3-12 s split at pauses. Only her voice:
a piece is kept when its pitch is a woman's (median F0 >= F0_MIN on voiced frames) and its words are
not the interviewer's (more "आप ..." than "मैं / मेरा ..." = a question to her). Up to PER_VIDEO pieces
per interview, spread over the whole interview.

report, per ear (tag): words different from YouTube's captions (folded WER, tests/e2e/textnorm), lines
word for word the same, and garbled words (Devanagari words neither in the Hindi dictionary nor
English-looking: server/lexicon.py). Where two ears disagree, which one YouTube agrees with.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
import urllib.request
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402

DATA = Path("C:/Users/super/kalam-real-voices")
RAW, CLIPS = DATA / "raw", DATA / "clips"
MANIFEST, RESULTS = DATA / "manifest.json", DATA / "results"

VIDEOS = {   # id: (who, why she is here)
    "105q6hsaCgg": ("Anjali Sharma", "blind, UPSC AIR 450; Radio Udaan Q&A, male host"),
    "OMLke4Euhqw": ("Simran Sharma", "low vision, Paralympic sprinter; studio podcast with her husband"),
    "JprMyvjPz8o": ("Ayushi Dabas", "blind, IAS AIR 48; long Q&A interview"),
    "cLTnhVGVfZo": ("Chhonzin Angmo", "visually impaired, Everest; All India Radio studio"),
    "n9LTOcZSuJs": ("Resham Talwar", "blind from birth, voice artist; podcast Q&A"),
}
SR = 16000
MIN_S, MAX_S, PAUSE_S = 3.0, 12.0, 0.5
MIN_WORDS = 6
F0_MIN = 165.0
PER_VIDEO = 60

_TAG = re.compile(r"<(\d\d):(\d\d):(\d\d)\.(\d\d\d)><c>(.*?)</c>")
_CUE = re.compile(r"^(\d\d):(\d\d):(\d\d)\.(\d\d\d) --> ")
SECOND = {"आप", "आपका", "आपकी", "आपके", "आपको", "आपने", "आपसे", "आपमें", "आपकी।", "तुम", "तुम्हारा"}
FIRST = {"मैं", "मैंने", "मेरा", "मेरी", "मेरे", "मुझे", "मुझसे", "मुझमें", "हम", "हमने", "हमारा", "हमारी", "हमें"}


def _secs(h, m, s, ms) -> float:
    return int(h) * 3600 + int(m) * 60 + int(s) + int(ms) / 1000


def caption_words(vtt: Path) -> list[tuple[float, str]]:
    """(start second, word) from an auto-caption VTT (YouTube puts word timings inline)."""
    out: list[tuple[float, str]] = []
    cue_start = None
    for line in vtt.read_text("utf-8").splitlines():
        m = _CUE.match(line)
        if m:
            cue_start = _secs(*m.groups())
            continue
        if "<c>" not in line or cue_start is None:
            continue
        first = line.split("<", 1)[0].strip()
        if first:
            out.append((cue_start, first))
        for h, mi, s, ms, w in _TAG.findall(line):
            if w.strip():
                out.append((_secs(h, mi, s, ms), w.strip()))
    out.sort()
    return [(t, w) for t, w in out if not w.startswith("[")]


def pieces(words: list[tuple[float, str]]) -> list[tuple[float, float, str]]:
    out, cur = [], []
    for i, (t, w) in enumerate(words):
        nxt = words[i + 1][0] if i + 1 < len(words) else t + 0.6
        cur.append((t, w))
        end = min(nxt, t + 0.9)
        if nxt - t >= PAUSE_S or end - cur[0][0] >= MAX_S:
            dur = end - cur[0][0]
            if MIN_S <= dur <= MAX_S + 1 and len(cur) >= MIN_WORDS:
                out.append((cur[0][0], end, " ".join(x for _, x in cur)))
            cur = []
    return out


def median_f0(y: np.ndarray) -> float:
    import librosa
    if len(y) < SR // 2:
        return 0.0
    f0 = librosa.yin(y.astype(np.float32), fmin=70, fmax=400, sr=SR, frame_length=1024, hop_length=160)
    rms = librosa.feature.rms(y=y.astype(np.float32), frame_length=1024, hop_length=160)[0][: len(f0)]
    voiced = f0[: len(rms)][rms > max(1e-4, 0.25 * float(np.percentile(rms, 90)))]
    voiced = voiced[(voiced > 75) & (voiced < 390)]
    return float(np.median(voiced)) if len(voiced) >= 20 else 0.0


def cmd_cut(_a) -> None:
    CLIPS.mkdir(parents=True, exist_ok=True)
    manifest = []
    for vid, (who, why) in VIDEOS.items():
        vtt = RAW / f"{vid}.hi-orig.vtt"
        if not vtt.exists():
            vtt = RAW / f"{vid}.hi.vtt"
        audio, sr = sf.read(RAW / f"{vid}.wav", dtype="float32")
        assert sr == SR, (vid, sr)
        ps = pieces(caption_words(vtt))
        kept, f0s = [], []
        for st, en, text in ps:
            y = audio[int(max(0, st - 0.15) * SR): int((en + 0.35) * SR)]
            f0 = median_f0(y)
            f0s.append(f0)
            toks = text.split()
            asks = sum(t in SECOND for t in toks) > sum(t in FIRST for t in toks)
            if f0 >= F0_MIN and not asks:
                kept.append((st, en, text, f0, y))
        step = max(1, len(kept) // PER_VIDEO)
        chosen = kept[::step][:PER_VIDEO]
        hist = np.histogram([f for f in f0s if f > 0], bins=[70, 120, 145, 165, 190, 220, 260, 400])[0].tolist()
        print(f"{vid} {who}: {len(ps)} pieces, pitch hist {hist} (70/120/145/165/190/220/260 Hz), "
              f"hers {len(kept)}, kept {len(chosen)}")
        for i, (st, en, text, f0, y) in enumerate(chosen):
            name = f"{vid}_{i:03d}.wav"
            sf.write(CLIPS / name, y, SR, subtype="PCM_16")
            manifest.append({"id": f"{vid}_{i:03d}", "video": vid, "who": who, "file": name, "start": round(st, 2),
                             "end": round(en, 2), "f0": round(f0, 1), "youtube": text})
    MANIFEST.write_text(json.dumps(manifest, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(manifest)} clips -> {CLIPS}")


def cmd_run(a) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    out_path = RESULTS / f"{a.tag}.json"
    done = json.loads(out_path.read_text("utf-8")) if out_path.exists() else {}
    items = json.loads(MANIFEST.read_text("utf-8"))
    health = json.loads(urllib.request.urlopen(a.base + "/api/health", timeout=10).read())
    print("server:", {k: health["asr"].get(k) for k in ("device", "answer_model", "hindi_model", "lang_router", "english_words", "paper_words")})
    for n, it in enumerate(items):
        if it["id"] in done:
            continue
        body = (CLIPS / it["file"]).read_bytes()
        req = urllib.request.Request(a.base + "/api/stt?lang=hi&mode=answer", data=body,
                                     headers={"Content-Type": "audio/wav"}, method="POST")
        t = time.perf_counter()
        r = json.loads(urllib.request.urlopen(req, timeout=120).read())
        done[it["id"]] = {"text": r.get("text", ""), "dropped": r.get("dropped"), "reason": r.get("drop_reason"),
                          "ms": int((time.perf_counter() - t) * 1000), "paper_words": r.get("paper_words"),
                          "route": r.get("route")}
        if n % 25 == 0:
            out_path.write_text(json.dumps(done, ensure_ascii=False, indent=1), "utf-8")
            print(f"  {n + 1}/{len(items)}")
    done["_server"] = health["asr"]
    out_path.write_text(json.dumps(done, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(items)} clips -> {out_path}")


def garbled(text: str) -> tuple[int, int]:
    from server import langroute, lexicon
    n = bad = 0
    for t in textnorm.tokens(text):
        if not re.search(r"[ऀ-ॿ]", t):
            continue
        n += 1
        w = lexicon.norm(t)
        if lexicon.available() and not lexicon.known(w) and not langroute.english_looking(w) and not t.isdigit():
            bad += 1
    return bad, n


def cmd_report(a) -> None:
    items = json.loads(MANIFEST.read_text("utf-8"))
    tags = sorted(p.stem for p in RESULTS.glob("*.json"))
    res = {t: json.loads((RESULTS / f"{t}.json").read_text("utf-8")) for t in tags}
    print(f"{len(items)} clips of {len({i['who'] for i in items})} women; reference = YouTube's captions (not human)\n")
    print(f"{'ear':10s} {'words != YouTube':>17s} {'lines = YouTube':>16s} {'garbled words':>14s} {'dropped':>8s} {'median ms':>10s}")
    for t in tags:
        e = r = same = bad = n = drop = 0
        ms = []
        for it in items:
            h = res[t].get(it["id"])
            if h is None:
                continue
            c = textnorm.compare(it["youtube"], h["text"])
            e += c["err_folded"]
            r += c["ref_words_folded"]
            same += textnorm.same_words(it["youtube"], h["text"])
            b, k = garbled(h["text"])
            bad, n = bad + b, n + k
            drop += bool(h.get("dropped"))
            ms.append(h["ms"])
        print(f"{t:10s} {e / max(1, r):17.1%} {same:16d} {bad / max(1, n):14.1%} {drop:8d} {int(np.median(ms)) if ms else 0:10d}")
    by_who: dict[str, list] = {}
    for it in items:
        by_who.setdefault(it["who"], []).append(it)
    print("\nper woman (words != YouTube):")
    for who, its in by_who.items():
        row = []
        for t in tags:
            e = r = 0
            for it in its:
                h = res[t].get(it["id"])
                if h is not None:
                    c = textnorm.compare(it["youtube"], h["text"])
                    e, r = e + c["err_folded"], r + c["ref_words_folded"]
            row.append(f"{t} {e / max(1, r):.1%}")
        print(f"  {who:16s} ({len(its)} clips): " + ", ".join(row))
    if len(tags) >= 2:
        x, y = tags[0], tags[1]
        wins = {x: 0, y: 0, "tie": 0}
        for it in items:
            hx, hy = res[x].get(it["id"]), res[y].get(it["id"])
            if not hx or not hy or textnorm.same_words(hx["text"], hy["text"]):
                continue
            ex = textnorm.compare(it["youtube"], hx["text"])["err_folded"]
            ey = textnorm.compare(it["youtube"], hy["text"])["err_folded"]
            wins[x if ex < ey else y if ey < ex else "tie"] += 1
        print(f"\nwhere {x} and {y} differ, closer to YouTube: {wins}")
    if a.show:
        t = a.ear or tags[-1]
        worst = sorted(items, key=lambda it: -textnorm.compare(it["youtube"], res[t].get(it["id"], {}).get("text", ""))["err_folded"])
        for it in worst[: a.show]:
            print(f"\n[{it['id']} {it['who']} f0 {it['f0']}]\n  YouTube: {it['youtube']}")
            for tt in tags:
                print(f"  {tt:8s}: {res[tt].get(it['id'], {}).get('text', '')}")


def main() -> None:
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("cut")
    r = sub.add_parser("run")
    r.add_argument("--base", default="http://127.0.0.1:8795")
    r.add_argument("--tag", required=True)
    rp = sub.add_parser("report")
    rp.add_argument("--show", type=int, default=0)
    rp.add_argument("--ear")
    a = ap.parse_args()
    {"cut": cmd_cut, "run": cmd_run, "report": cmd_report}[a.cmd](a)


if __name__ == "__main__":
    main()
