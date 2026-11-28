"""Compare speech models on the virtual-student clips: accuracy and speed, same settings as the app.

    python eval/compare_models.py                   # every model folder under models/ named faster-whisper-*
    python eval/compare_models.py --models a b      # chosen folders

Each clip is also tested with crowd noise mixed in at 15 dB and 5 dB SNR (deterministic).
Answers: word error rate (strict and folded, see tests/e2e/textnorm.py). Replies and commands:
does the app's own parser (web/lang.js) get the same meaning from the transcript as from
what the student said. Speed: seconds of compute per second of audio on CPU (int8, 4 threads).
Writes eval/model_compare.md and eval/model_compare.json.
"""
from __future__ import annotations

import argparse
import json
import subprocess
import sys
import time
import wave
from pathlib import Path

import numpy as np
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from server.asr import BEAM, VOCAB_PROMPT  # noqa: E402  same prompts and beams as the app
import textnorm  # noqa: E402

CLIPS = ROOT / "tests" / "e2e" / "clips"
KIND_MODE = {"answer": "answer", "practice": "answer", "reply": "reply", "command": "command", "turn_cmd": "command"}


def load(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        a = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    return a


def babble(clips: list[np.ndarray], n: int, seed: int) -> np.ndarray:
    """Crowd noise: three other student clips overlapped and looped to length n."""
    rng = np.random.default_rng(seed)
    out = np.zeros(n, np.float32)
    for i in rng.choice(len(clips), size=3, replace=False):
        c = clips[i]
        reps = int(np.ceil(n / max(1, len(c)))) + 1
        start = int(rng.integers(0, max(1, len(c))))
        out += np.tile(c, reps)[start:start + n]
    return out


def mix(clean: np.ndarray, noise: np.ndarray, snr_db: float) -> np.ndarray:
    ps = np.mean(clean ** 2) + 1e-12
    pn = np.mean(noise ** 2) + 1e-12
    return np.clip(clean + noise * np.sqrt(ps / (pn * 10 ** (snr_db / 10))), -1, 1).astype(np.float32)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--models", nargs="*")
    ap.add_argument("--threads", type=int, default=4)
    args = ap.parse_args()
    names = args.models or sorted(p.name for p in (ROOT / "models").iterdir()
                                  if p.is_dir() and p.name.startswith("faster-whisper") and (p / "model.bin").exists())
    manifest = json.loads((CLIPS / "manifest.json").read_text(encoding="utf-8"))
    items = [(cid, v) for cid, v in sorted(manifest.items()) if v["kind"] in KIND_MODE and (CLIPS / v["file"]).exists()]
    audio = {cid: load(CLIPS / v["file"]) for cid, v in items}
    pool = list(audio.values())
    variants = []
    for k, (cid, v) in enumerate(items):
        a = audio[cid]
        variants.append((cid, "clean", a))
        for snr in (15, 5):
            variants.append((cid, f"noise{snr}", mix(a, babble(pool, len(a), seed=k * 31 + snr), snr)))

    results = {}
    for name in names:
        print(f"== {name}: loading", flush=True)
        t0 = time.perf_counter()
        model = WhisperModel(str(ROOT / "models" / name), device="cpu", compute_type="int8", cpu_threads=args.threads)
        load_s = time.perf_counter() - t0
        rows, compute, audio_s = [], 0.0, 0.0
        for cid, cond, a in variants:
            v = manifest[cid]
            mode = KIND_MODE[v["kind"]]
            lang = "en" if v["voice"].startswith("en") else "hi"
            prompt = VOCAB_PROMPT.get(mode, {}).get(lang)
            t1 = time.perf_counter()
            segs, _ = model.transcribe(a, language=lang, task="transcribe", beam_size=BEAM[mode], best_of=1,
                                       temperature=0.0, vad_filter=True, condition_on_previous_text=False,
                                       initial_prompt=prompt, no_speech_threshold=None)
            hyp = " ".join(s.text.strip() for s in segs).strip()
            dt = time.perf_counter() - t1
            compute += dt
            audio_s += len(a) / 16000
            rows.append({"id": f"{cid}:{cond}", "clip": cid, "cond": cond, "kind": v["kind"], "lang": lang,
                         "ref": v["text"], "hyp": hyp, "secs": round(dt, 3)})
        # meaning checks with the app's own parsers
        to_parse = [{"id": r["id"], "kind": "reply" if r["kind"] == "reply" else "command", "ref": r["ref"], "hyp": r["hyp"]}
                    for r in rows if r["kind"] in ("reply", "command", "turn_cmd")]
        p = subprocess.run(["node", str(ROOT / "eval" / "parse.mjs")], input=json.dumps(to_parse, ensure_ascii=False),
                           capture_output=True, text=True, encoding="utf-8", cwd=ROOT)
        parsed = {x["id"]: x for x in json.loads(p.stdout or "[]")}
        for r in rows:
            if r["id"] in parsed:
                r.update(meaning_ok=parsed[r["id"]]["ok"], want=parsed[r["id"]]["want"], got=parsed[r["id"]]["got"])
            elif r["kind"] in ("answer", "practice"):
                r["cmp"] = textnorm.compare(r["ref"], r["hyp"])
        results[name] = {"load_s": round(load_s, 1), "rtf": round(compute / max(audio_s, 1e-9), 3), "rows": rows}
        print(f"   rtf {results[name]['rtf']}  ({compute:.0f} s compute for {audio_s:.0f} s audio)", flush=True)
        del model

    def summary(rows, cond):
        rs = [r for r in rows if r["cond"] == cond]
        ans = [r["cmp"] for r in rs if "cmp" in r]
        wer = textnorm.rates(ans) if ans else {}
        rep = [r for r in rs if r["kind"] == "reply"]
        cmd = [r for r in rs if r["kind"] in ("command", "turn_cmd")]
        return {"answers_wer_strict": wer.get("wer_strict"), "answers_wer_folded": wer.get("wer_folded"),
                "replies_ok": f"{sum(r['meaning_ok'] for r in rep)}/{len(rep)}",
                "commands_ok": f"{sum(r['meaning_ok'] for r in cmd)}/{len(cmd)}"}

    table = {n: {c: summary(r["rows"], c) for c in ("clean", "noise15", "noise5")} | {"rtf": r["rtf"], "load_s": r["load_s"]}
             for n, r in results.items()}
    (ROOT / "eval" / "model_compare.json").write_text(json.dumps({"table": table, "results": results}, ensure_ascii=False, indent=1),
                                                       encoding="utf-8")
    lines = ["# Speech model comparison (virtual-student clips)", "",
             "Same settings as the app (int8, CPU, %d threads, vocabulary prompts for replies/commands). "
             "Speed = compute seconds per audio second (lower is faster)." % args.threads, "",
             "| Model | Cond | Answer WER folded / strict | Replies | Commands | Speed |", "|---|---|---|---|---|---|"]
    for n, t in table.items():
        for c in ("clean", "noise15", "noise5"):
            s = t[c]
            fw = "-" if s["answers_wer_folded"] is None else f"{s['answers_wer_folded']:.0%} / {s['answers_wer_strict']:.0%}"
            lines.append(f"| {n} | {c} | {fw} | {s['replies_ok']} | {s['commands_ok']} | {t['rtf']} |")
    (ROOT / "eval" / "model_compare.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
