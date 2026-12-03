"""Never a translation: does the Hindi-grammar check (server/langroute.py HI_FUNCTION / HI_GRAMMAR) tell
English sentences from Hinglish and Hindi? From saved Koyal outputs only (eval/clips/lang).

An answer whose words are HI_GRAMMAR+ Hindi grammar words stays on Koyal (english mode); the English
lane's text is never used when it does not line up with Koyal's (hinglish.agreement < LANE_AGREE_MIN)
while Koyal heard Hindi grammar. Real interviews (3 Dec) showed why: Whisper's language ID heard
Hinglish as English and the English lane wrote a translation.

    python -X utf8 eval/lane_agree_check.py

Wanted: English sentences 0 with Hindi grammar (they must still reach the English lane), Hinglish and
Hindi all of them. Also the agreement of each English sentence with Koyal's Devanagari of it, to show
why agreement alone cannot decide (a real English sentence can line up as little as 0.10).
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from server import hinglish, langroute  # noqa: E402

LANG = ROOT / "eval/clips/lang"


def main() -> None:
    man = {x["id"]: x for x in json.loads((LANG / "manifest.json").read_text("utf-8"))}
    koyal = json.loads((LANG / "cache_koyal.json").read_text("utf-8"))
    for st in ("english", "hinglish", "hindi_syn"):
        rows = [(i, koyal[i]["text"], x["text"]) for i, x in man.items() if x["set"] == st and i in koyal]
        shares = []
        for _, k, _ in rows:
            sig = langroute.text_signal(k)
            shares.append(sig["hi_grammar"] / sig["n"] if sig["n"] else 0.0)
        kept = sum(s >= langroute.HI_GRAMMAR for s in shares)
        line = f"{st:10s} n={len(rows):2d}  Hindi grammar >= {langroute.HI_GRAMMAR:.2f}: {kept:2d}  (share min {min(shares):.2f}, max {max(shares):.2f})"
        if st == "english":
            ag = sorted(hinglish.agreement(k, ref) for _, k, ref in rows)
            line += f"  agreement with the sentence: min {ag[0]:.2f}, median {ag[len(ag) // 2]:.2f}"
        print(line)


if __name__ == "__main__":
    main()
