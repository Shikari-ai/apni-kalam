"""Real-person trials: turn the exams real people took on this laptop into one honest table.

After each trial, ask the person one question: "Did the answer book say what you meant? (yes / no
per line)". Everything else comes from the exam's own log:
  - lines written, and how many tries each line took ("galat" = rejected by the student)
  - lines written "marked unsure" after three galat
  - commands Kalam understood, and what it heard but did not write
  - seconds from her sentence to Kalam's read-back (speech-to-text time)
  - exam length

usage: python tools/real_trials.py [--base http://localhost:8790] [--since 2026-11-30] [--md] [--pin 1234]
(--pin, or KALAM_TEACHER_PIN: the teacher PIN, when one is set on this laptop; server/access.py)
"""
import argparse
import json
import os
import statistics
import urllib.request

PIN = os.environ.get("KALAM_TEACHER_PIN", "")


def get(base, path):
    req = urllib.request.Request(base + path, headers={"X-Kalam-Pin": PIN} if PIN else {})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r)


def trial(base, sid):
    s = get(base, f"/api/sessions/{sid}")
    log = s.get("log") or []
    ev = lambda t: [e for e in log if e.get("type") == t]
    heard = [e["data"] for e in ev("heard") if isinstance(e.get("data"), dict)]
    answers = [h for h in heard if h.get("kind") == "answer"]
    replies = [h for h in heard if h.get("kind") == "reply"]
    rejected = ev("line_rejected")
    saved = ev("line_saved")
    unsure_all = [e for e in saved if (e.get("data") or {}).get("all_unsure")]
    cmds = [e["data"] for e in ev("command") if isinstance(e.get("data"), dict)]
    fin = next((e["data"] for e in ev("finished") if isinstance(e.get("data"), dict)), {})
    sess = s.get("session") or {}
    stt_ms = [h.get("stt_ms") for h in heard if isinstance(h.get("stt_ms"), (int, float))]
    return {
        "id": sid, "student": sess.get("student"), "paper": (sess.get("paper") or {}).get("title") or sess.get("paper_id"),
        "lang": sess.get("lang"), "lines": len(saved), "answers_said": len(answers),
        "galat": len(rejected),
        "marked_unsure": len(unsure_all), "commands": len(cmds), "replies": len(replies),
        "finished_by": fin.get("reason"), "secs": round(fin.get("t") or 0),
        "stt_median_ms": round(statistics.median(stt_ms)) if stt_ms else None,
        "chain_ok": s.get("chain_ok"),
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--since", default="", help="only sessions whose id starts at or after this date (YYYYMMDD)")
    ap.add_argument("--md", action="store_true", help="print a Markdown table for the README")
    ap.add_argument("--pin", default="", help="the teacher PIN, if one is set")
    a = ap.parse_args()
    global PIN
    PIN = a.pin or PIN
    since = a.since.replace("-", "")
    rows = [trial(a.base, x["id"]) for x in get(a.base, "/api/sessions") if not since or x["id"][:8] >= since]
    if a.md:
        print("| Trial | Paper | Lines written | Rejected with \"galat\" | Written marked unsure | Commands | Minutes | Finished by |")
        print("|---|---|---|---|---|---|---|---|")
        for i, r in enumerate(rows, 1):
            print(f"| {i} | {r['paper']} ({r['lang']}) | {r['lines']} | {r['galat']} | {r['marked_unsure']} | {r['commands']} | "
                  f"{r['secs'] / 60:.1f} | {r['finished_by'] or 'not finished'} |")
        tl, tg = sum(r["lines"] for r in rows), sum(r["galat"] for r in rows)
        print(f"\n{len(rows)} trials, {tl} lines written, {tg} read-backs rejected with \"galat\".")
    else:
        print(json.dumps(rows, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
