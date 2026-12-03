"""Run every virtual-student scenario, unattended, and write the report.

    python tests/e2e/run_all.py                    # everything
    python tests/e2e/run_all.py --only a_ c_       # some scenarios (id prefixes)
    python tests/e2e/run_all.py --build            # docker compose up -d --build first
    python tests/e2e/run_all.py --no-bench         # skip the direct ear bench

What it does:
 1. Student voices (fetch_voices.py) and clips (make_clips.py), only what is missing.
 2. Makes sure the app answers at http://localhost:8790 with the ear ready (starts it with
    docker compose up -d if it is not running; --build rebuilds).
 3. Each scenario in its own process and its own fresh Chrome profile. The driver stops a
    scenario's spoken steps at its deadline (7 min in key mode, 5.5 min in auto mode) and the
    process is killed after 9 min. A scenario that dies because the app went away (another
    rebuild) is retried once.
 4. Direct ear bench: every clip (clean, noisy, fast/slow) POSTed to /api/stt in the mode the
    app uses for it (answers and Kalam commands: answer; replies: reply; "Kalam, ruko / suno /
    likho": command), scored, and the transcripts run through the app's own parsers.
 5. eval/e2e/<run>/ (screenshots, result.json, trace.json per scenario) and
    eval/e2e_report.md + eval/e2e_report.json.
"""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import textnorm as tn  # noqa: E402
from common import (BASE_URL, BENCH_UTTERANCES, CLIPS_DIR, EVAL_DIR, HERE, MANIFEST, NOISY_DIR, ROOT,  # noqa: E402
                    load_scenarios, utterances_of)

SCENARIO_TIMEOUT_S = 540   # hard kill; the driver's own deadline is 420 s (key) / 330 s (auto)


def timeout_of(sc: dict) -> int:
    """The hard kill comes 2 minutes after the driver's own deadline (a scenario's deadline_s raises both)."""
    return max(SCENARIO_TIMEOUT_S, int(sc.get("deadline_s") or 0) + 120)


def health(base: str, timeout: float = 5):
    try:
        with urllib.request.urlopen(f"{base}/api/health", timeout=timeout) as r:
            return json.load(r)
    except Exception:
        return None


def wait_ready(base: str, max_s: float) -> dict | None:
    t_end = time.time() + max_s
    while time.time() < t_end:
        h = health(base)
        if h and h.get("asr", {}).get("ready") and h.get("tts", {}).get("ready"):
            return h
        time.sleep(3)
    return health(base)


def ensure_app(base: str, build: bool) -> dict:
    info: dict = {}
    if build or not health(base):
        cmd = ["docker", "compose", "up", "-d"] + (["--build"] if build else [])
        print("starting the app:", " ".join(cmd), flush=True)
        r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True, timeout=1800)
        info["compose"] = (r.stdout + r.stderr)[-2000:]
    h = wait_ready(base, 600)
    info["health"] = h
    try:
        cid = subprocess.run(["docker", "compose", "ps", "-q", "kalam"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
        if cid:
            fmt = "{{.Image}} {{.State.StartedAt}}"
            info["container"] = subprocess.run(["docker", "inspect", "-f", fmt, cid], capture_output=True, text=True, timeout=30).stdout.strip()
    except Exception as e:
        info["container"] = f"unknown ({e})"
    try:
        info["git"] = subprocess.run(["git", "log", "-1", "--format=%h %s"], cwd=ROOT, capture_output=True, text=True, timeout=30).stdout.strip()
        info["git_dirty"] = bool(subprocess.run(["git", "status", "--porcelain", "--", "server", "web"], cwd=ROOT,
                                                capture_output=True, text=True, timeout=30).stdout.strip())
    except Exception:
        pass
    return info


def kill_tree(pid: int) -> None:
    if os.name == "nt":
        subprocess.run(["taskkill", "/T", "/F", "/PID", str(pid)], capture_output=True)
    else:
        try:
            os.killpg(pid, 9)
        except Exception:
            pass


def run_scenario(sc: dict, run_dir: Path, base: str, headed: bool) -> dict:
    out = run_dir / sc["id"]
    out.mkdir(parents=True, exist_ok=True)
    cmd = [sys.executable, str(HERE / "driver.py"), sc["_file"], "--out", str(out), "--base", base] + (["--headed"] if headed else [])
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    kw = {"creationflags": subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == "nt" else {"start_new_session": True}
    t0 = time.time()
    with open(out / "driver.log", "w", encoding="utf-8") as logf:
        p = subprocess.Popen(cmd, stdout=logf, stderr=subprocess.STDOUT, env=env, **kw)
        try:
            p.wait(timeout=timeout_of(sc))
        except subprocess.TimeoutExpired:
            kill_tree(p.pid)
            p.wait(timeout=30)
    res_file = out / "result.json"
    if res_file.is_file() and res_file.stat().st_mtime >= t0:
        return json.loads(res_file.read_text("utf-8"))
    return {"id": sc["id"], "title": sc.get("title"), "passed": False, "finished_unaided": False,
            "error": f"driver killed after {timeout_of(sc)} s or crashed (see driver.log)",
            "fail_reasons": ["harness timeout / crash"], "secs": round(time.time() - t0, 1)}


# ---- direct ear bench --------------------------------------------------------------------

def stt(base: str, wav: bytes, lang: str, mode: str) -> dict:
    req = urllib.request.Request(f"{base}/api/stt?lang={lang}&mode={mode}", data=wav, headers={"Content-Type": "audio/wav"})
    for _ in range(30):
        try:
            with urllib.request.urlopen(req, timeout=120) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 503:
                time.sleep(3)
                continue
            return {"error": f"HTTP {e.code}"}
        except Exception as e:
            return {"error": str(e)}
    return {"error": "asr_loading"}


def bench(base: str, scenarios: list[dict]) -> dict:
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    items, seen = [], set()
    for sc in scenarios:
        if sc.get("logic_only"):
            continue
        for u in utterances_of(sc):
            k = (u["key"], u["lang"])
            if k not in seen:
                seen.add(k)
                items.append({**u, "cond": "clean" if u["speed"] == 1.0 else f"speed {u['speed']}"})
    for u in BENCH_UTTERANCES:
        if (u["key"], u["lang"]) not in seen:
            seen.add((u["key"], u["lang"]))
            items.append({**u, "cond": "clean", "bench_only": True})
    noisy = []
    for it in items:
        if it["kind"] == "answer" and it["speed"] == 1.0:
            for bed in ("pink", "babble"):
                for snr in (15, 5):
                    f = NOISY_DIR / f"{it['key']}_{bed}_{snr}.wav"
                    if f.is_file():
                        noisy.append({**it, "cond": f"{bed} {snr} dB", "file": f})
    rows = []
    t0 = time.time()
    for it in items + noisy:
        f = it.get("file") or CLIPS_DIR / manifest[it["key"]]["file"]
        # the app sends mode=answer for a sentence (Kalam commands too: in key mode they are part of
        # the sent sentence), reply while confirming, command for the early "Kalam, ruko/likho" check
        mode = {"reply": "reply", "turn_cmd": "command"}.get(it["kind"], "answer")
        r = stt(base, Path(f).read_bytes(), it["lang"], mode)
        rows.append({"text": it["text"], "voice": it["voice"], "lang": it["lang"], "kind": it["kind"], "expect": it.get("expect"), "mode": mode,
                     "cond": it["cond"], "heard": r.get("text", ""), "dropped": r.get("dropped"), "drop_reason": r.get("drop_reason") or r.get("error"),
                     "ms": r.get("ms"), "bench_only": bool(it.get("bench_only"))})
    # the app's own parsers over what was heard
    tmp_in, tmp_out = EVAL_DIR / "e2e" / "_parse_in.json", EVAL_DIR / "e2e" / "_parse_out.json"
    tmp_in.parent.mkdir(parents=True, exist_ok=True)
    tmp_in.write_text(json.dumps([{"text": r["heard"]} for r in rows], ensure_ascii=False), "utf-8")
    try:
        subprocess.run(["node", str(HERE / "parse_check.mjs"), str(tmp_in), str(tmp_out)], check=True, timeout=120, cwd=ROOT)
        parsed = json.loads(tmp_out.read_text("utf-8"))
    except Exception as e:
        parsed = [{} for _ in rows]
        print("parse_check failed:", e)
    for r, p in zip(rows, parsed):
        r["parsed_reply"] = p.get("reply")
        r["parsed_command"] = (p.get("command") or {}).get("cmd") if p.get("command") else None
        r["near_wake_missed"] = bool(p.get("near_wake") and not p.get("wake"))
        if r["kind"] == "reply":
            r["understood"] = p.get("reply") == r["expect"]
        elif r["kind"] in ("command", "turn_cmd"):
            r["understood"] = r["parsed_command"] == r["expect"] or (r["expect"] == "unknown" and r["parsed_command"] == "unknown")
        else:
            c = tn.compare(r["text"], r["heard"] or "")
            r.update(err_folded=c["err_folded"], ref_words=c["ref_words_folded"], err_strict=c["err_strict"],
                     ref_words_strict=c["ref_words"], err_chars=c["err_chars"], ref_chars=c["ref_chars"],
                     wer_folded=round(c["err_folded"] / max(1, c["ref_words_folded"]), 3))
    for f in (tmp_in, tmp_out):
        f.unlink(missing_ok=True)
    # summary per condition
    summ = {}
    for r in rows:
        if r["kind"] in ("answer", "practice"):
            g = summ.setdefault(f"{r['kind']} / {r['lang']} / {r['cond']}", {"n": 0, "err": 0, "ref": 0, "err_s": 0, "ref_s": 0, "err_c": 0, "ref_c": 0, "dropped": 0})
            g["n"] += 1
            g["err"] += r.get("err_folded", 0); g["ref"] += r.get("ref_words", 0)
            g["err_s"] += r.get("err_strict", 0); g["ref_s"] += r.get("ref_words_strict", 0)
            g["err_c"] += r.get("err_chars", 0); g["ref_c"] += r.get("ref_chars", 0)
            g["dropped"] += 1 if r.get("dropped") else 0
        else:
            g = summ.setdefault(f"{r['kind']} / {r['lang']} / {r['cond']}{' (bench words)' if r['bench_only'] else ''}", {"n": 0, "understood": 0, "dropped": 0})
            g["n"] += 1
            g["understood"] += 1 if r.get("understood") else 0
            g["dropped"] += 1 if r.get("dropped") else 0
    for g in summ.values():
        if "ref" in g:
            g["wer_folded"] = round(g["err"] / max(1, g["ref"]), 3)
            g["wer_strict"] = round(g["err_s"] / max(1, g["ref_s"]), 3)
            g["cer_folded"] = round(g["err_c"] / max(1, g["ref_c"]), 3)
    return {"rows": rows, "summary": summ, "secs": round(time.time() - t0, 1)}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", help="scenario id prefixes")
    ap.add_argument("--run", default=time.strftime("%Y%m%d-%H%M%S"))
    ap.add_argument("--base", default=BASE_URL)
    ap.add_argument("--build", action="store_true", help="docker compose up -d --build before testing")
    ap.add_argument("--no-bench", action="store_true")
    ap.add_argument("--headed", action="store_true")
    args = ap.parse_args()

    t0 = time.time()
    print("1/5 voices and clips", flush=True)
    r = subprocess.run([sys.executable, str(HERE / "make_clips.py")], env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    if r.returncode:
        print("could not prepare the student's clips")
        return 2
    print("2/5 app", flush=True)
    env = ensure_app(args.base, args.build)
    if not (env.get("health") or {}).get("asr", {}).get("ready"):
        print("the app is not ready at", args.base, env)
        return 3
    run_dir = EVAL_DIR / "e2e" / args.run
    run_dir.mkdir(parents=True, exist_ok=True)
    scenarios = load_scenarios(args.only)
    results = []
    print(f"3/5 {len(scenarios)} scenarios -> {run_dir}", flush=True)
    for sc in scenarios:
        for attempt in (1, 2):
            h = wait_ready(args.base, 300)
            if not (h and h.get("asr", {}).get("ready")):
                res = {"id": sc["id"], "title": sc.get("title"), "passed": False, "finished_unaided": False,
                       "error": "app not ready before the scenario", "fail_reasons": ["app not ready"]}
                break
            print(f"   {sc['id']} (try {attempt}) ...", flush=True)
            res = run_scenario(sc, run_dir, args.base, args.headed)
            infra = any(x in str(res.get("error") or "") for x in ("ERR_CONNECTION", "net::", "Connection refused", "app not ready"))
            if not infra or attempt == 2:
                break
            print("   app went away during the scenario; retrying once", flush=True)
        res["attempt"] = attempt
        results.append(res)
        print(f"   -> passed={res.get('passed')} unaided={res.get('finished_unaided')} {res.get('secs')} s "
              f"{'; '.join(res.get('fail_reasons') or [])[:300]}", flush=True)
    bench_res = None
    if not args.no_bench:
        print("4/5 direct ear bench", flush=True)
        if wait_ready(args.base, 300):
            bench_res = bench(args.base, load_scenarios())
            (run_dir / "bench.json").write_text(json.dumps(bench_res, ensure_ascii=False, indent=1, default=str), "utf-8")
    print("5/5 report", flush=True)
    import report
    env["total_secs"] = round(time.time() - t0, 1)
    env["run"] = args.run
    (run_dir / "env.json").write_text(json.dumps(env, ensure_ascii=False, indent=1, default=str), "utf-8")
    md, js = report.write(run_dir, results, bench_res, env)
    print(f"report: {md}\n        {js}")
    return 0 if all(r.get("passed") for r in results) else 1


if __name__ == "__main__":
    sys.exit(main())
