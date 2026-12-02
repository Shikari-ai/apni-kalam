"""Your own voice through Kalam: every recording in tests/e2e/real/own_voice/ (tools/collect_own_voice.py)
is sent to a running Kalam server exactly as the exam app sends an answer (/api/stt), then scored.

    python eval/own_voice_eval.py [--base http://127.0.0.1:8790]

Per set (pure Hindi, Hinglish, English, commands): sentences right word for word (the strict student's
rule, tests/e2e/textnorm.py same_words), word error rate, which ear wrote it (the language watcher's lane),
and for commands whether Kalam understood the command (web/lang.js resolveCommand, run in node).
Writes eval/own_voice_eval.md and .json.
"""
from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
import urllib.parse
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm as tn  # noqa: E402

SRC = ROOT / "tests" / "e2e" / "real" / "own_voice"
OUT = ROOT / "eval" / "own_voice_eval"


def stt(base: str, wav: bytes, lang: str) -> dict:
    q = urllib.parse.urlencode({"lang": lang, "mode": "answer"})
    req = urllib.request.Request(f"{base}/api/stt?{q}", data=wav, method="POST", headers={"Content-Type": "audio/wav"})
    with urllib.request.urlopen(req, timeout=180) as r:
        return json.loads(r.read().decode("utf-8"))


def commands(pairs: list[list[str]]) -> list:
    """web/lang.js resolveCommand(text, alt) for each pair, in node: the app's own decision."""
    code = ("import { resolveCommand } from " + json.dumps((ROOT / "web" / "lang.js").as_uri()) + ";"
            "let s='';process.stdin.on('data',d=>s+=d);process.stdin.on('end',()=>{"
            "const out=JSON.parse(s).map(([t,a])=>{const r=resolveCommand(t,a);return r.cmd?r.cmd.cmd:null;});"
            "process.stdout.write(JSON.stringify(out));});")
    r = subprocess.run(["node", "--input-type=module", "-e", code], input=json.dumps(pairs), capture_output=True,
                       text=True, encoding="utf-8", check=True)
    return json.loads(r.stdout)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8790")
    a = ap.parse_args()
    man = SRC / "manifest.json"
    if not man.is_file():
        print(f"No recordings yet: record them on {a.base}/record.html, then run tools/collect_own_voice.py")
        return 1
    items = json.loads(man.read_text("utf-8"))["items"]
    rows = []
    for it in items:
        r = stt(a.base, (SRC / it["file"]).read_bytes(), it["lang"])
        text = r.get("text") or ""
        rows.append({**it, "heard": text, "alt": r.get("alt_text"), "dropped": r.get("dropped"),
                     "drop_reason": r.get("drop_reason"), "lane": (r.get("route") or {}).get("lane"),
                     "why": (r.get("route") or {}).get("why"), "ms": r.get("ms"),
                     "exact": bool(text) and tn.same_words(it["text"], text), "cmp": tn.compare(it["text"], text)})
        print(f"{it['id']} {'OK ' if rows[-1]['exact'] else '-- '} {text}")
    cmd_rows = [x for x in rows if x["set"] == "command"]
    if cmd_rows:
        got = commands([[x["heard"], x["alt"] or ""] for x in cmd_rows])
        for x, g in zip(cmd_rows, got):
            x["cmd"] = g
            x["exact"] = g == x.get("expect")
    lines = ["# Own voice through Kalam (eval/own_voice_eval.py)", "",
             f"{len(rows)} recordings of one speaker on this laptop's mic, sent to {a.base} as the exam app sends an answer.", "",
             "| set | recordings | right word for word / command understood | WER strict | lanes | median ms |", "|---|---|---|---|---|---|"]
    summary = {}
    for s in ("hindi", "hinglish", "english", "command"):
        xs = [x for x in rows if x["set"] == s]
        if not xs:
            continue
        ok = sum(x["exact"] for x in xs)
        wer = tn.rates([x["cmp"] for x in xs])["wer_strict"] if s != "command" else None
        lanes = dict(Counter(x["lane"] or "-" for x in xs))
        ms = statistics.median([x["ms"] or 0 for x in xs])
        summary[s] = {"n": len(xs), "right": ok, "wer_strict": wer, "lanes": lanes, "median_ms": ms}
        lines.append(f"| {s} | {len(xs)} | {ok}/{len(xs)} | {'' if wer is None else f'{wer:.1%}'} | {lanes} | {ms:.0f} |")
    lines += ["", "## Every recording", "", "| id | said | heard | right |", "|---|---|---|---|"]
    for x in rows:
        lines.append(f"| {x['id']} | {x['text']} | {x['heard'] or '(' + str(x['drop_reason']) + ')'}"
                     f"{' -> ' + str(x.get('cmd')) if x['set'] == 'command' else ''} | {'yes' if x['exact'] else 'no'} |")
    OUT.with_suffix(".md").write_text("\n".join(lines) + "\n", "utf-8")
    OUT.with_suffix(".json").write_text(json.dumps({"summary": summary, "rows": [{k: v for k, v in x.items() if k != "cmp"} for x in rows]},
                                                   ensure_ascii=False, indent=1), "utf-8")
    print("\n".join(lines[:4 + len(summary) + 2]))
    print(f"Written: {OUT.with_suffix('.md')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
