"""Koyal through sherpa-onnx vs the saved NeMo run, on the 418 real FLEURS Hindi clips.

Does not re-run NeMo: the NeMo-on-GPU text per clip is read from koyal-try/koyal_fleurs.json
("detail"; 134/418 word for word, WER strict 8.6%, folded 6.0%, median 0.13 s/clip).
Scoring is the same as koyal-try/run_koyal.py (tests/e2e/textnorm.py).

Two configurations, each in its own process (so load time, RAM and VRAM are its own):
  gpu   sherpa-onnx, CUDA provider, fp32 ONNX files
  cpu   sherpa-onnx, CPU provider, int8 ONNX files, 4 threads

Both go through server/koyal_ear.py (KOYAL_BACKEND=sherpa), the same path the exam uses.

    C:/Users/super/koyal-try/.venv/Scripts/python.exe -X utf8 eval/koyal_sherpa_parity.py
    ... eval/koyal_sherpa_parity.py --only gpu --n 20     # smoke
"""
from __future__ import annotations

import argparse
import json
import os
import statistics
import subprocess
import sys
import threading
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm  # noqa: E402

TRY = Path(r"C:/Users/super/koyal-try")
NEMO_JSON = TRY / "koyal_fleurs.json"
PCM = TRY / "pcm"
OUT_JSON = ROOT / "eval" / "koyal_sherpa_parity.json"
OUT_MD = ROOT / "eval" / "koyal_sherpa_parity.md"
CONFIGS = {
    "gpu": {"label": "sherpa-onnx GPU fp32", "prefer_cuda": True, "precision": "fp32", "threads": 4},
    "cpu": {"label": "sherpa-onnx CPU int8, 4 threads", "prefer_cuda": False, "precision": "int8", "threads": 4},
}
BARS = {"gpu_identical_min": 0.95, "gpu_wer_strict_gap_max": 0.003, "cpu_wer_strict_gap_max": 0.005}


def vram_used_mib() -> int | None:
    try:
        r = subprocess.run(["nvidia-smi", "--query-gpu=memory.used", "--format=csv,noheader,nounits"],
                           capture_output=True, text=True, timeout=10)
        return int(r.stdout.strip().splitlines()[0])
    except Exception:
        return None


def read_pcm(name: str) -> np.ndarray:
    import soundfile as sf

    a, sr = sf.read(str(PCM / (Path(name).stem + ".wav")), dtype="float32")
    assert sr == 16000, sr
    return a


def worker(key: str, n: int, out: Path) -> None:
    """One configuration, in this process: load through koyal_ear, hear every clip."""
    import psutil

    cfg = CONFIGS[key]
    os.environ["KOYAL_BACKEND"] = "sherpa"
    os.environ["KOYAL_ONNX_PRECISION"] = cfg["precision"]
    os.environ["ASR_THREADS"] = str(cfg["threads"])
    sys.path.insert(0, str(ROOT))
    from server import koyal_ear

    detail = json.loads(NEMO_JSON.read_text("utf-8"))["detail"]
    if n:
        detail = detail[:n]
    proc = psutil.Process()
    vram0 = vram_used_mib()
    peak_vram = [vram0 or 0]
    stop = threading.Event()

    def poll():
        while not stop.wait(0.5):
            v = vram_used_mib()
            if v is not None:
                peak_vram[0] = max(peak_vram[0], v)

    poller = threading.Thread(target=poll, daemon=True)
    poller.start()
    t0 = time.perf_counter()
    device = koyal_ear.load(prefer_cuda=cfg["prefer_cuda"])
    load_s = time.perf_counter() - t0
    rows = []
    for i, d in enumerate(detail):
        audio = read_pcm(d["file"])
        t = time.perf_counter()
        out_seg = koyal_ear.hear(audio)
        rows.append({"file": d["file"], "secs": time.perf_counter() - t, "text": out_seg["text"],
                     "audio_s": len(audio) / 16000})
        if (i + 1) % 50 == 0:
            print(f"{key}: {i + 1}/{len(detail)}", flush=True)
    stop.set()
    poller.join(timeout=2)
    mem = proc.memory_info()
    result = {
        "key": key,
        "backend": koyal_ear.backend(),
        "device": device,
        "precision": koyal_ear.precision(),
        "threads": cfg["threads"],
        "load_s": round(load_s, 2),
        "peak_ram_mb": round(getattr(mem, "peak_wset", mem.rss) / 2**20),
        "vram_before_mib": vram0,
        "vram_peak_mib": peak_vram[0] if vram0 is not None else None,
        "torch_imported": "torch" in sys.modules,
        "nemo_imported": "nemo" in sys.modules,
        "rows": rows,
    }
    out.write_text(json.dumps(result, ensure_ascii=False), "utf-8")


def score(run: dict, nemo: dict[str, dict]) -> dict:
    counts, detail = [], []
    for r in run["rows"]:
        ref = nemo[r["file"]]["ref"]
        nemo_hyp = nemo[r["file"]]["hyp"].strip()
        c = textnorm.compare(ref, r["text"])
        counts.append(c)
        detail.append({
            "file": r["file"],
            "ref": ref,
            "nemo": nemo_hyp,
            "sherpa": r["text"],
            "identical": r["text"].strip() == nemo_hyp,
            "same_words_as_nemo": textnorm.same_words(nemo_hyp, r["text"]),
            "exact": textnorm.same_words(ref, r["text"]),
            "err_strict": c["err_strict"],
            "words": c["ref_words"],
            "secs": round(r["secs"], 4),
        })
    rates = textnorm.rates(counts)
    secs = sorted(r["secs"] for r in run["rows"])
    p90 = secs[min(len(secs) - 1, int(round(0.9 * (len(secs) - 1))))] if secs else None
    vram = None
    if run.get("vram_peak_mib") is not None and run.get("vram_before_mib") is not None:
        vram = run["vram_peak_mib"] - run["vram_before_mib"]
    n = len(detail)
    return {
        "label": CONFIGS[run["key"]]["label"],
        "backend": run["backend"],
        "device": run["device"],
        "precision": run["precision"],
        "threads": run["threads"],
        "clips": n,
        "identical_to_nemo": sum(x["identical"] for x in detail),
        "same_words_as_nemo": sum(x["same_words_as_nemo"] for x in detail),
        "word_for_word": sum(x["exact"] for x in detail),
        "one_word_off": sum(1 for x in detail if not x["exact"] and x["err_strict"] == 1),
        "wer_strict": rates["wer_strict"],
        "wer_folded": rates["wer_folded"],
        "cer_folded": rates["cer_folded"],
        "median_s": round(statistics.median(secs), 3) if secs else None,
        "p90_s": round(p90, 3) if p90 is not None else None,
        "load_s": run["load_s"],
        "peak_ram_mb": run["peak_ram_mb"],
        "vram_used_mib": vram,
        "torch_imported": run["torch_imported"],
        "nemo_imported": run["nemo_imported"],
        "detail": detail,
    }


def nemo_summary(nemo_all: dict, files: list[str]) -> dict:
    """NeMo's saved numbers, recomputed on the same clip list (equals the saved summary on all 418)."""
    counts = [textnorm.compare(nemo_all[f]["ref"], nemo_all[f]["hyp"]) for f in files]
    r = textnorm.rates(counts)
    return {"clips": len(files), "word_for_word": sum(nemo_all[f]["exact"] for f in files),
            "wer_strict": r["wer_strict"], "wer_folded": r["wer_folded"], "cer_folded": r["cer_folded"]}


def pct(x, n):
    return f"{x}/{n} ({x / n:.1%})" if n else "-"


def write_md(res: dict) -> None:
    nm = res["nemo"]
    lines = [
        "# Koyal through sherpa-onnx vs NeMo (FLEURS hi_in, 418 real clips)",
        "",
        f"Model `adalat-ai/koyal-hi-120m-1.0` (CC-BY-4.0), TDT branch exported to ONNX by "
        f"`tools/export_koyal_onnx.py`, run by sherpa-onnx {res['sherpa_version']} through "
        "`server/koyal_ear.py` (KOYAL_BACKEND=sherpa). NeMo was not re-run: its text per clip is the "
        "saved NeMo-on-GPU run (`koyal-try/koyal_fleurs.json`, median 0.13 s/clip). Same scorer "
        "(`tests/e2e/textnorm.py`) as `koyal-try/run_koyal.py`.",
        "",
        "| | Identical to NeMo | Word for word | WER strict | WER folded | CER folded | Median s/clip | p90 s/clip | Load s | Peak RAM MB | VRAM MiB |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
        f"| NeMo GPU (saved) | - | {pct(nm['word_for_word'], nm['clips'])} | {nm['wer_strict']:.1%} | "
        f"{nm['wer_folded']:.1%} | {nm['cer_folded']:.1%} | 0.13 | - | - | - | - |",
    ]
    for key in ("gpu", "cpu"):
        s = res["runs"].get(key)
        if not s:
            continue
        lines.append(
            f"| {s['label']} ({s['device']}) | {pct(s['identical_to_nemo'], s['clips'])} | "
            f"{pct(s['word_for_word'], s['clips'])} | {s['wer_strict']:.1%} | {s['wer_folded']:.1%} | "
            f"{s['cer_folded']:.1%} | {s['median_s']} | {s['p90_s']} | {s['load_s']} | {s['peak_ram_mb']} | "
            f"{s['vram_used_mib'] if s['vram_used_mib'] is not None else '-'} |")
    lines += ["", "VRAM is the rise in total GPU memory (nvidia-smi) from before load to the peak during the run. "
              "Peak RAM is the process peak working set. torch/nemo imported in the sherpa process: "
              + ", ".join(f"{k}: torch {res['runs'][k]['torch_imported']}, nemo {res['runs'][k]['nemo_imported']}"
                          for k in res["runs"]) + ".", "", "## Pass bars", ""]
    for b in res["bars"]:
        lines.append(f"- {b['name']}: {b['value']} (bar {b['bar']}) - **{'PASS' if b['pass'] else 'FAIL'}**")
    for key in ("gpu", "cpu"):
        s = res["runs"].get(key)
        if not s:
            continue
        diffs = [x for x in s["detail"] if not x["identical"]][:10]
        lines += ["", f"## First 10 clips where {s['label']} differs from NeMo", "",
                  "| Clip | NeMo | sherpa | strict errors NeMo / sherpa |", "|---|---|---|---|"]
        for x in diffs:
            ne = res["nemo_err"][x["file"]]
            lines.append(f"| {x['file'][:12]} | {x['nemo']} | {x['sherpa']} | {ne} / {x['err_strict']} |")
    if res.get("notes"):
        lines += ["", "## Notes", ""] + [f"- {n}" for n in res["notes"]]
    OUT_MD.write_text("\n".join(lines) + "\n", "utf-8")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["gpu", "cpu"], default=None)
    ap.add_argument("--n", type=int, default=0, help="0 = all 418")
    ap.add_argument("--worker", choices=list(CONFIGS), default=None)
    ap.add_argument("--worker-out", default=None)
    ap.add_argument("--note", action="append", default=[])
    a = ap.parse_args()
    if a.worker:
        worker(a.worker, a.n, Path(a.worker_out))
        return

    import sherpa_onnx

    nemo_rows = json.loads(NEMO_JSON.read_text("utf-8"))["detail"]
    nemo_all = {d["file"]: d for d in nemo_rows}
    runs = {}
    for key in ([a.only] if a.only else ["gpu", "cpu"]):
        tmp = OUT_JSON.with_suffix(f".{key}.tmp.json")
        cmd = [sys.executable, "-X", "utf8", str(Path(__file__).resolve()), "--worker", key,
               "--worker-out", str(tmp), "--n", str(a.n)]
        print("running", key, flush=True)
        subprocess.run(cmd, check=True)
        runs[key] = score(json.loads(tmp.read_text("utf-8")), nemo_all)
        tmp.unlink()
        s = runs[key]
        print(f"{key}: identical {s['identical_to_nemo']}/{s['clips']}  wfw {s['word_for_word']}  "
              f"WER strict {s['wer_strict']:.3f} folded {s['wer_folded']:.3f}  median {s['median_s']}s "
              f"p90 {s['p90_s']}s  load {s['load_s']}s  RAM {s['peak_ram_mb']} MB  VRAM {s['vram_used_mib']}",
              flush=True)

    if a.only and not a.n and OUT_JSON.is_file():         # keep the other configuration's saved run
        old = json.loads(OUT_JSON.read_text("utf-8"))
        for key, run in old.get("runs", {}).items():
            if key not in runs and run.get("clips") == len(nemo_rows):
                runs[key] = run
                print(f"{key}: kept from the saved {OUT_JSON.name}", flush=True)
        runs = {k: runs[k] for k in ("gpu", "cpu") if k in runs}
    files = [d["file"] for d in nemo_rows[: a.n or None]]
    nm = nemo_summary(nemo_all, files)
    bars = []
    if "gpu" in runs:
        g = runs["gpu"]
        ident = g["identical_to_nemo"] / g["clips"]
        bars.append({"name": "GPU fp32 text identical to NeMo", "value": f"{ident:.1%}",
                     "bar": ">= 95%", "pass": ident >= BARS["gpu_identical_min"]})
        gap = abs(g["wer_strict"] - nm["wer_strict"])
        bars.append({"name": "GPU fp32 WER strict vs NeMo", "value": f"{g['wer_strict']:.1%} vs {nm['wer_strict']:.1%}",
                     "bar": "within 0.3 points", "pass": gap <= BARS["gpu_wer_strict_gap_max"] + 1e-9})
    if "cpu" in runs:
        c = runs["cpu"]
        gap = abs(c["wer_strict"] - nm["wer_strict"])
        bars.append({"name": "CPU int8 WER strict vs NeMo", "value": f"{c['wer_strict']:.1%} vs {nm['wer_strict']:.1%}",
                     "bar": "within 0.5 points", "pass": gap <= BARS["cpu_wer_strict_gap_max"] + 1e-9})
    res = {
        "sherpa_version": getattr(sherpa_onnx, "__version__", "?"),
        "nemo": nm,
        "nemo_err": {f: nemo_all[f]["err_strict"] for f in files},
        "runs": runs,
        "bars": bars,
        "all_pass": all(b["pass"] for b in bars),
        "notes": a.note,
    }
    OUT_JSON.write_text(json.dumps(res, ensure_ascii=False, indent=1), "utf-8")
    write_md(res)
    print(json.dumps(bars, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
