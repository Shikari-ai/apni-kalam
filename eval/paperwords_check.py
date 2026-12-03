"""No-harm check for server/paperwords.py on every saved ear output (no decoding, seconds to run).

    python -X utf8 eval/paperwords_check.py [--show]

Sets: FLEURS (418 real Hindi recordings, Koyal's text, koyal-try/koyal_fleurs.json), the audio-series
lines (300, Koyal on the CPU, eval/series_hinglish.koyal.json + manifest) and the exam-style clips
(103, eval/clips/lang cache_koyal.json + manifest). None has a question, so this measures the subject
word list (rule 4) and the dictionary guard; the question rules are covered by tests/test_paperwords.py.
For each set: lines changed, and of those, how many got closer to / further from what was said
(strict word errors, tests/e2e/textnorm.compare) and how many became word for word right.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))

from server import paperwords  # noqa: E402
import textnorm  # noqa: E402


def load_sets() -> dict[str, list[tuple[str, str, str | None]]]:
    sets: dict[str, list[tuple[str, str, str | None]]] = {}
    fl = Path("C:/Users/super/koyal-try/koyal_fleurs.json")
    if fl.exists():
        d = json.loads(fl.read_text("utf-8"))
        sets["FLEURS (real voices)"] = [(r["ref"], r["hyp"], None) for r in d["detail"]]
    man, ko = ROOT / "eval/series_hinglish.manifest.json", ROOT / "eval/series_hinglish.koyal.json"
    if man.exists() and ko.exists():
        items = {i["id"]: i for i in json.loads(man.read_text("utf-8"))["items"]}
        rows = json.loads(ko.read_text("utf-8"))["rows"]
        for sid in ("hinglish", "hindi"):
            sets[f"series {sid}"] = [(items[k]["text"], r["heard"], None) for k, r in rows.items()
                                     if k in items and items[k]["set"] == sid]
    lm, lc = ROOT / "eval/clips/lang/manifest.json", ROOT / "eval/clips/lang/cache_koyal.json"
    if lm.exists() and lc.exists():
        cache = json.loads(lc.read_text("utf-8"))
        for x in json.loads(lm.read_text("utf-8")):
            if x["id"] in cache and x["set"] != "english":
                sets.setdefault(f"exam-style {x['set']}", []).append((x["text"], cache[x["id"]]["text"], None))
    return sets


def main() -> None:
    show = "--show" in sys.argv
    total_changed = 0
    for name, rows in load_sets().items():
        changed = better = worse = became_exact = lost_exact = 0
        for ref, hyp, hint in rows:
            r = paperwords.fix(hyp, hint)
            if not r["swaps"]:
                continue
            changed += 1
            a, b = textnorm.compare(ref, hyp)["err_strict"], textnorm.compare(ref, r["text"])["err_strict"]
            better += b < a
            worse += b > a
            ea, eb = textnorm.same_words(ref, hyp), textnorm.same_words(ref, r["text"])
            became_exact += eb and not ea
            lost_exact += ea and not eb
            if show:
                print(f"  [{name}] {r['swaps']}\n     said: {ref}\n    heard: {hyp}\n      now: {r['text']}")
        total_changed += changed
        print(f"{name:28s} lines {len(rows):4d}  changed {changed:3d}  closer {better:3d}  further {worse:3d}"
              f"  now word for word +{became_exact} -{lost_exact}")
    print(f"total lines changed: {total_changed}")


if __name__ == "__main__":
    main()
