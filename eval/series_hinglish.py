"""Hinglish at scale: the user's own audio series "From Nobody to King" (Gemini TTS voices, 2026) as a
test set. Its scripts write English words in Latin inside Hindi lines ("सुनसान highway पर ... sheriff की
गाड़ियाँ"), the way a student means Hinglish, and every line was voiced on its own, so each clip has its
exact text. AI voices, not a human: this measures mixed Hindi-English speech, not real-voice accuracy.

    python eval/series_hinglish.py manifest [--root <audiobook folder>]   # clip <-> text, fixed sample
    python eval/series_hinglish.py run <ear> [--device cuda|cpu]           # koyal | turbo-hi | turbo-auto | vasista22-hi
    python eval/series_hinglish.py report                                 # eval/series_hinglish.md

Scored like the exams (tests/e2e/textnorm.py): word for word with same_words (an English word in Latin
or in Devanagari both count), and word error rates strict / folded.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import random
import re
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm as tn  # noqa: E402

DEFAULT_SERIES = Path("C:/Users/super/shorts/nobody-to-king/audiobook")
OUT = ROOT / "eval" / "series_hinglish"
MANIFEST = OUT.with_suffix(".manifest.json")
LATIN = re.compile(r"[A-Za-z]{2,}")
DEVA = re.compile(r"[\u0900-\u097F]")
N_HINGLISH, N_HINDI, SEED = 200, 100, 20261202


def build_manifest(series: Path) -> None:
    sys.path.insert(0, str(series))
    import build_audio  # the series' own parser and file naming (read only)
    import gemini_tts
    rows = []
    for f in sorted((series / "scripts").glob("*.md")):
        m = re.fullmatch(r"AEP(\d+)|S(\d)EP(\d+)", f.stem)
        if not m:
            continue
        n = int(m.group(1)) if m.group(1) else int(m.group(2)) * 100 + int(m.group(3))
        try:
            _, _, ev = build_audio.parse(n)
        except SystemExit:
            continue
        for e in ev:
            if e[0] != "line":
                continue
            who, text, soch = e[1], e[2], e[3]
            if who not in gemini_tts.CAST:
                continue
            p = Path(build_audio.gem_path(who, text, soch))
            if not p.is_file():
                continue
            words = text.split()
            if not (4 <= len(words) <= 30):
                continue
            kind = "hinglish" if LATIN.search(text) and DEVA.search(text) else "hindi" if not LATIN.search(text) else None
            if kind:
                rows.append({"ep": f.stem, "who": who, "text": text, "file": str(p), "set": kind})
    seen, uniq = set(), []
    for r in rows:                       # one clip per distinct line
        if r["file"] not in seen:
            seen.add(r["file"])
            uniq.append(r)
    rng = random.Random(SEED)
    pick = []
    for kind, n in (("hinglish", N_HINGLISH), ("hindi", N_HINDI)):
        pool = [r for r in uniq if r["set"] == kind]
        pick += rng.sample(pool, min(n, len(pool)))
    for i, r in enumerate(pick):
        r["id"] = f"{r['set'][:2]}{i:03d}"
    MANIFEST.write_text(json.dumps({"series": str(series), "pool": {k: sum(1 for r in uniq if r["set"] == k)
                                    for k in ("hinglish", "hindi")}, "items": pick}, ensure_ascii=False, indent=1), "utf-8")
    print(f"{len(uniq)} distinct voiced lines; sample: {sum(r['set'] == 'hinglish' for r in pick)} Hinglish, "
          f"{sum(r['set'] == 'hindi' for r in pick)} pure Hindi -> {MANIFEST}")


def load16k(path: str) -> np.ndarray:
    import soundfile as sf
    x, sr = sf.read(path, dtype="float32", always_2d=False)
    if x.ndim > 1:
        x = x.mean(axis=1)
    if sr != 16000:
        import librosa
        x = librosa.resample(x, orig_sr=sr, target_sr=16000)
    return x.astype(np.float32)


def make_ear(name: str, device: str):
    if name == "koyal":
        import os
        os.environ.setdefault("KOYAL_BACKEND", "sherpa")
        os.environ["KOYAL_WORKER"] = "0"
        from server import koyal_ear
        koyal_ear.load(device == "cuda")
        return lambda x: koyal_ear.hear(x)["text"], f"koyal ({koyal_ear.backend()}, {koyal_ear.device()})"
    from faster_whisper import WhisperModel
    model_dir = {"turbo-hi": "faster-whisper-turbo-int8", "turbo-auto": "faster-whisper-turbo-int8",
                 "vasista22-hi": "faster-whisper-hindi-large-v2-vasista22"}[name]
    src = ROOT / "models" / model_dir
    if name.startswith("vasista22") and not (src / "tokenizer.json").is_file():
        import shutil
        shutil.copyfile(ROOT / "models" / "faster-whisper-small" / "tokenizer.json", src / "tokenizer.json")
    import os
    m = WhisperModel(str(src), device=device, compute_type="int8_float16" if device == "cuda" else "int8",
                     cpu_threads=int(os.environ.get("ASR_THREADS", "0") or 0))
    lang = None if name.endswith("auto") else "hi"

    def hear(x):
        segs, _ = m.transcribe(x, language=lang, task="transcribe", beam_size=5, temperature=0.0,
                               vad_filter=True, condition_on_previous_text=False)
        return " ".join(s.text.strip() for s in segs).strip()
    return hear, f"{name} ({device})"


def run(ear: str, device: str) -> None:
    items = json.loads(MANIFEST.read_text("utf-8"))["items"]
    hear, label = make_ear(ear, device)
    out = OUT.parent / f"series_hinglish.{ear}.json"
    done = json.loads(out.read_text("utf-8")) if out.is_file() else {"label": label, "rows": {}}
    t0 = time.time()
    for i, it in enumerate(items):
        if it["id"] in done["rows"]:
            continue
        x = load16k(it["file"])
        t = time.perf_counter()
        text = hear(x)
        done["rows"][it["id"]] = {"heard": text, "ms": int((time.perf_counter() - t) * 1000)}
        if i % 25 == 0:
            out.write_text(json.dumps(done, ensure_ascii=False, indent=1), "utf-8")
            print(f"{ear}: {i + 1}/{len(items)} ({time.time() - t0:.0f} s)", flush=True)
    out.write_text(json.dumps(done, ensure_ascii=False, indent=1), "utf-8")
    print(f"{ear}: done, {label}")


def merged_rows(koyal: dict, lane: dict) -> dict:
    """The server's 3 Dec fix (server/hinglish.py) offline: Koyal's text, and for an answer whose
    Koyal text has an English-looking word (langroute.merge_wanted: route['eng'] >= 1) the English
    words of the Whisper lane where they sound alike. Not for possible commands (none here). The
    language ID that sends whole English sentences away is not run: Whisper calls Hinglish Hindi."""
    from server import hinglish, langroute
    out = {}
    for cid, r in koyal.items():
        sig = langroute.text_signal(r["heard"])
        w = lane.get(cid)
        if w is None:
            continue
        if sig["eng"] >= 1:
            m = hinglish.merge(r["heard"], w["heard"])
            out[cid] = {"heard": m["text"], "ms": r["ms"] + w["ms"], "swaps": m["swaps"], "ran": True}
        else:
            out[cid] = {"heard": r["heard"], "ms": r["ms"], "swaps": [], "ran": False}
    return out


def word_hits(ref: str, hyp: str) -> tuple[int, int, int, int]:
    """(English words right, English words, Hindi words right, Hindi words) of one line: the
    reference's Latin words are its English words. Aligned word by word with the scorer's own
    rule (tn.compare: folded, or the same word in the other script)."""
    rt, ht = tn.tokens(ref), tn.tokens(hyp)
    eq = lambda a, b: tn.fuzzy_equal(tn.fold(a), tn.fold(b)) or tn.cross_script_same(a, b) or \
        tn.spelling_key(a) == tn.spelling_key(b)
    n, m = len(rt), len(ht)
    d = [[0] * (m + 1) for _ in range(n + 1)]
    for i in range(n + 1):
        d[i][0] = i
    for j in range(m + 1):
        d[0][j] = j
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            d[i][j] = min(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + (0 if eq(rt[i - 1], ht[j - 1]) else 1))
    hit = [False] * n
    i, j = n, m
    while i and j:
        if d[i][j] == d[i - 1][j - 1] + (0 if eq(rt[i - 1], ht[j - 1]) else 1):
            hit[i - 1] = eq(rt[i - 1], ht[j - 1])
            i, j = i - 1, j - 1
        elif d[i][j] == d[i - 1][j] + 1:
            i -= 1
        else:
            j -= 1
    en = [k for k, t in enumerate(rt) if tn._is_latin(t)]
    hi = [k for k, t in enumerate(rt) if not tn._is_latin(t) and not t.isdigit()]
    return sum(hit[k] for k in en), len(en), sum(hit[k] for k in hi), len(hi)


def report() -> None:
    man = json.loads(MANIFEST.read_text("utf-8"))
    items = man["items"]
    ears = sorted(p.name.split(".")[1] for p in OUT.parent.glob("series_hinglish.*.json") if "manifest" not in p.name)
    results = {ear: json.loads((OUT.parent / f"series_hinglish.{ear}.json").read_text("utf-8")) for ear in ears}
    if "koyal" in results and "turbo-hi" in results:
        results["koyal+words"] = {"label": "Koyal + English words from turbo (3 Dec fix)",
                                  "rows": merged_rows(results["koyal"]["rows"], results["turbo-hi"]["rows"])}
    lines = ["# Hinglish at scale: the audio series as a test set (eval/series_hinglish.py)", "",
             f"Lines voiced one by one by Gemini TTS for the user's audio series, with their exact script text "
             f"({man['pool']['hinglish']} Hinglish and {man['pool']['hindi']} pure-Hindi lines of 4-30 words; a fixed "
             f"random sample of {sum(i['set'] == 'hinglish' for i in items)} + {sum(i['set'] == 'hindi' for i in items)}). "
             "AI voices, not a human. Story narration and dialogue, not exam answers. The scripts write English "
             "words (and many names) in Latin; an ear may write them in either script: the scorer counts "
             "\"sunlight\" = \"सनलाइट\" (tests/e2e/textnorm.py cross_script_same).", "",
             "| ear | set | lines | word for word | WER strict | WER folded | English words right | Hindi words right | median ms |",
             "|---|---|---|---|---|---|---|---|---|"]
    summary = {}
    for ear, res in results.items():
        for s in ("hinglish", "hindi"):
            xs = [(it, res["rows"].get(it["id"])) for it in items if it["set"] == s]
            xs = [(it, r) for it, r in xs if r]
            if not xs:
                continue
            exact = sum(tn.same_words(it["text"], r["heard"]) for it, r in xs)
            rates = tn.rates([tn.compare(it["text"], r["heard"]) for it, r in xs])
            ms = sorted(r["ms"] for _, r in xs)[len(xs) // 2]
            wh = [word_hits(it["text"], r["heard"]) for it, r in xs]
            en_ok, en_n, hi_ok, hi_n = (sum(w[k] for w in wh) for k in range(4))
            summary[f"{ear}/{s}"] = {"n": len(xs), "exact": exact, **rates, "median_ms": ms,
                                     "english_words": [en_ok, en_n], "hindi_words": [hi_ok, hi_n]}
            en_cell = f"{en_ok}/{en_n} ({en_ok / en_n:.1%})" if en_n else "-"
            lines.append(f"| {res['label']} | {s} | {len(xs)} | {exact}/{len(xs)} ({exact / len(xs):.0%}) | "
                         f"{rates['wer_strict']:.1%} | {rates['wer_folded']:.1%} | {en_cell} | "
                         f"{hi_ok}/{hi_n} ({hi_ok / hi_n:.1%}) | {ms} |")
    if "koyal+words" in results:
        rows = results["koyal+words"]["rows"]
        kind = {it["id"]: it["set"] for it in items}
        cnt = lambda key, s: sum(1 for c, r in rows.items() if r[key] and kind.get(c) == s)
        lines += ["", f"The fix ran on {cnt('ran', 'hinglish')} of 200 Hinglish and {cnt('ran', 'hindi')} of 100 "
                  f"pure-Hindi lines (an English-looking word in Koyal's text) and changed words in "
                  f"{cnt('swaps', 'hinglish')} Hinglish and {cnt('swaps', 'hindi')} pure-Hindi lines. Its median "
                  "wait above adds the turbo decode on this run's device (the server runs it only on a GPU)."]
    OUT.with_suffix(".md").write_text("\n".join(lines) + "\n", "utf-8")
    OUT.with_suffix(".json").write_text(json.dumps(summary, indent=1), "utf-8")
    print("\n".join(lines))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("cmd", choices=["manifest", "run", "report"])
    ap.add_argument("ear", nargs="?")
    ap.add_argument("--root", default=str(DEFAULT_SERIES))
    ap.add_argument("--device", default="cuda")
    a = ap.parse_args()
    if a.cmd == "manifest":
        build_manifest(Path(a.root))
    elif a.cmd == "run":
        run(a.ear, a.device)
    else:
        report()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
