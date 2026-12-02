"""Move the own-voice recordings (web/record.html saves own-voice-<id>.wav into Downloads) into
tests/e2e/real/own_voice/ (gitignored: recordings never go into git) and write its manifest.json.
When a sentence was recorded more than once ("own-voice-hi01 (1).wav"), the newest file wins.

    python tools/collect_own_voice.py [--from <folder>]      (default: ~/Downloads)
Then score them:  python eval/own_voice_eval.py
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SENTENCES = ROOT / "web" / "own_voice_sentences.json"
DEST = ROOT / "tests" / "e2e" / "real" / "own_voice"
NAME = re.compile(r"^own-voice-([a-z]{2}\d{2})(?: \(\d+\))?\.wav$")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="src", default=str(Path.home() / "Downloads"))
    a = ap.parse_args()
    items = {it["id"]: it for it in json.loads(SENTENCES.read_text("utf-8"))["items"]}
    newest: dict[str, Path] = {}
    for p in Path(a.src).glob("own-voice-*.wav"):
        m = NAME.match(p.name)
        if m and m.group(1) in items and (m.group(1) not in newest or p.stat().st_mtime > newest[m.group(1)].stat().st_mtime):
            newest[m.group(1)] = p
    DEST.mkdir(parents=True, exist_ok=True)
    rows = []
    for iid, p in sorted(newest.items()):
        shutil.copy2(p, DEST / f"{iid}.wav")
        rows.append({**items[iid], "file": f"{iid}.wav"})
    (DEST / "manifest.json").write_text(json.dumps({"items": rows}, ensure_ascii=False, indent=1), "utf-8")
    missing = sorted(set(items) - set(newest))
    print(f"{len(rows)} of {len(items)} recordings in {DEST}" + (f"; not recorded yet: {', '.join(missing)}" if missing else ""))
    if rows:
        print(f"The copies in {a.src} can be deleted once you are happy with them.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
