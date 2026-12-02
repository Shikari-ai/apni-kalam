"""The language router ("the watcher", server/langroute.py) on Hindi papers: does pure Hindi stay
on Koyal, and do Hinglish and English answers leave it for the Whisper lane? CPU only.

Stages (each caches its raw results in eval/clips/lang/, gitignored, so a later stage or a
re-run of the report never decodes again):
  koyal    Koyal 120M (NeMo, CPU) on the synthetic clips (eval/make_lang_clips.py). The 418 real
           FLEURS clips are NOT decoded: their Koyal text is reused from koyal-try/koyal_fleurs.json.
  lid      Whisper small language ID (detect_language) on every clip: p(hi), p(en), p(ur), ms
  lanes    the candidate Whisper lanes on the Hinglish clips: turbo language=hi, turbo language=en,
           and the old Hindi ear vasista22 language=hi (a 15-clip subset: slow on a CPU)
  report   route every clip with server/langroute.decide (the same function the server calls),
           decode the pure-Hindi clips that were routed away with the chosen lane, and write
           eval/langroute_eval.md + .json. Half A of every set tuned the thresholds; half B is
           held out; both are reported.

    set CUDA_VISIBLE_DEVICES=
    python -X utf8 eval/langroute_eval.py koyal|lid|lanes|report

Koyal is loaded here with NeMo directly (server/koyal_ear.py is not imported). Whisper decodes use
the server's answer settings (beam 5, VAD, word times, no previous text, no hint); the server's
newsreader / late-word cutters are not applied here (they rarely fire on clean synthetic clips).
"""
from __future__ import annotations

import json
import os
import statistics
import sys
import time
import wave
from pathlib import Path

os.environ.setdefault("CUDA_VISIBLE_DEVICES", "")
import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
from server import langroute, lexicon  # noqa: E402
import textnorm  # noqa: E402

LANG_DIR = ROOT / "eval" / "clips" / "lang"
MANIFEST = LANG_DIR / "manifest.json"
FLEURS_DIR = Path("C:/Users/super/koyal-try/pcm")
FLEURS_JSON = Path("C:/Users/super/koyal-try/koyal_fleurs.json")
KOYAL_NEMO = Path("C:/Users/super/.cache/huggingface/hub/models--adalat-ai--koyal-hi-120m-1.0/snapshots/"
                  "7f2cb579598ba607b7ebb78a1b523fbcb83f4cf9/koyal-hi-120m-1.0.nemo")
MODELS = ROOT / "models"
CACHE = {k: LANG_DIR / f"cache_{k}.json" for k in ("koyal", "lid", "lanes", "away")}
OUT_MD = ROOT / "eval" / "langroute_eval.md"
OUT_JSON = ROOT / "eval" / "langroute_eval.json"
VASISTA_SUBSET = 15
SR = 16000


def threads() -> int:
    return max(2, min(12, (os.cpu_count() or 4) - 2))      # the server's default (asr.default_threads)


def read_wav(path: Path) -> np.ndarray:
    with wave.open(str(path)) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0
    assert sr == SR, (path, sr)
    return x


def trim(x: np.ndarray, frame: int = 320) -> np.ndarray:
    """Same edges as server/asr.py trim_silence (copied: this script does not import asr)."""
    n = len(x) // frame
    if n < 10:
        return x
    rms = np.sqrt(np.mean(x[: n * frame].astype(np.float64).reshape(n, frame) ** 2, axis=1))
    db = 20 * np.log10(rms + 1e-10)
    loud = np.flatnonzero(db > max(float(np.percentile(db, 10)) + 8.0, -55.0))
    if len(loud) == 0:
        return x
    a = max(0, int(loud[0] * frame - 0.45 * SR))
    b = min(len(x), int((loud[-1] + 1) * frame + 0.4 * SR))
    return x[a:b]


def load_json(p: Path, default):
    return json.loads(p.read_text("utf-8")) if p.is_file() else default


def save_json(p: Path, obj) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(obj, ensure_ascii=False, indent=1), "utf-8")


def all_items() -> list[dict]:
    """Synthetic clips + the FLEURS real clips, one list: {id, set, text, file(abs), half}."""
    syn = json.loads(MANIFEST.read_text("utf-8"))
    for it in syn:
        it["path"] = str(LANG_DIR / it["file"])
    fl = json.loads(FLEURS_JSON.read_text("utf-8"))["detail"]
    import hashlib
    real = [{"id": "fleurs_" + d["file"][:-4], "set": "hindi_fleurs", "text": d["ref"], "koyal": d["hyp"],
             "path": str(FLEURS_DIR / d["file"]),
             "half": "A" if int(hashlib.sha1(d["file"].encode()).hexdigest(), 16) % 2 == 0 else "B"} for d in fl]
    return syn + real


# ---- stage: koyal -------------------------------------------------------------------------

def stage_koyal() -> None:
    import torch
    torch.set_num_threads(threads())
    from nemo.collections.asr.models import ASRModel
    cache = load_json(CACHE["koyal"], {})
    todo = [it for it in all_items() if it["set"] != "hindi_fleurs" and it["id"] not in cache]
    if not todo:
        print("koyal: nothing to do")
        return
    t0 = time.perf_counter()
    model = ASRModel.restore_from(str(KOYAL_NEMO), map_location=torch.device("cpu"))
    model.eval()
    print(f"koyal loaded on cpu in {time.perf_counter() - t0:.1f}s", flush=True)
    model.transcribe([todo[0]["path"]], batch_size=1, verbose=False)       # warm
    for it in todo:
        t1 = time.perf_counter()
        hyps = model.transcribe([it["path"]], batch_size=1, verbose=False)
        ms = int((time.perf_counter() - t1) * 1000)
        if isinstance(hyps, tuple):
            hyps = hyps[0]
        h = hyps[0] if hyps else ""
        text = (h if isinstance(h, str) else getattr(h, "text", "") or "").strip()
        cache[it["id"]] = {"text": text, "ms": ms}
        print(it["id"], ms, text, flush=True)
    save_json(CACHE["koyal"], cache)


# ---- stage: lid ---------------------------------------------------------------------------

def open_whisper(name: str):
    from faster_whisper import WhisperModel
    return WhisperModel(str(MODELS / f"faster-whisper-{name}"), device="cpu", compute_type="int8", cpu_threads=threads())


def stage_lid() -> None:
    """Language ID on her speech only (what the server runs) for every clip; the padded 30 s
    window (faster-whisper's detect_language) on the synthetic clips too, for cost and agreement."""
    cache = load_json(CACHE["lid"], {})
    todo = [it for it in all_items() if it["id"] not in cache or
            (it["set"] != "hindi_fleurs" and "full" not in cache[it["id"]])]
    if not todo:
        print("lid: nothing to do")
        return
    m = open_whisper("small")
    langroute.detect(m, np.zeros(SR, np.float32))                      # warm
    langroute.detect(m, np.zeros(SR, np.float32), window="full")
    for i, it in enumerate(todo):
        x = trim(read_wav(Path(it["path"])))
        r = langroute.detect(m, x)
        if it["set"] != "hindi_fleurs":
            r["full"] = langroute.detect(m, x, window="full")
        cache[it["id"]] = r
        if i % 25 == 0:
            print(i, it["id"], r, flush=True)
            save_json(CACHE["lid"], cache)
    save_json(CACHE["lid"], cache)


# ---- stage: lanes -------------------------------------------------------------------------

def decode(m, x: np.ndarray, lang: str, hindi_model: bool = False) -> tuple[str, int]:
    extra = {"hallucination_silence_threshold": 1.0} if hindi_model else {}
    t0 = time.perf_counter()
    segs, _ = m.transcribe(x, language=lang, task="transcribe", beam_size=5, best_of=1, temperature=0.0,
                           vad_filter=True, word_timestamps=True, condition_on_previous_text=False,
                           initial_prompt=None, no_speech_threshold=None, **extra)
    text = " ".join(s.text.strip() for s in segs).strip()
    return text, int((time.perf_counter() - t0) * 1000)


def stage_lanes() -> None:
    cache = load_json(CACHE["lanes"], {})
    hing = [it for it in all_items() if it["set"] == "hinglish"]
    sub = hing[:3] + hing[3::3][: VASISTA_SUBSET - 3]          # the e2e three + every third new one
    sub_ids = {it["id"] for it in sub}
    m = open_whisper("turbo-int8")
    for it in hing:
        x = trim(read_wav(Path(it["path"])))
        for lang in ("hi", "en"):
            key = f"turbo-{lang}"
            if key in cache.get(it["id"], {}):
                continue
            if lang == "en" and it["id"] not in sub_ids:
                continue      # turbo language=en translates the Hindi half: measured on the 15-clip subset only
            text, ms = decode(m, x, lang)
            cache.setdefault(it["id"], {})[key] = {"text": text, "ms": ms}
            print(it["id"], key, ms, text, flush=True)
        save_json(CACHE["lanes"], cache)
    del m
    m = open_whisper("hindi-large-v2-vasista22")
    for it in sub:
        if "vasista22-hi" in cache.get(it["id"], {}):
            continue
        text, ms = decode(m, trim(read_wav(Path(it["path"]))), "hi", hindi_model=True)
        cache.setdefault(it["id"], {})["vasista22-hi"] = {"text": text, "ms": ms}
        print(it["id"], "vasista22", ms, text, flush=True)
        save_json(CACHE["lanes"], cache)


# ---- scoring ------------------------------------------------------------------------------

def _eq(x: str, y: str) -> bool:
    """One word equal, as tests/e2e/textnorm.same_words judges it (English in Latin or Devanagari)."""
    if textnorm.spelling_key(x) == textnorm.spelling_key(y):
        return True
    return textnorm._is_latin(x) != textnorm._is_latin(y) and textnorm.fuzzy_equal(textnorm.fold(x), textnorm.fold(y))


def words_right(ref: str, hyp: str) -> tuple[int, int, bool]:
    """(reference words matched in order, reference words, whole answer right by same_words)."""
    r, h = textnorm.tokens(textnorm.number_words_to_digits(ref)), textnorm.tokens(textnorm.number_words_to_digits(hyp))
    prev = [0] * (len(h) + 1)
    for a in r:
        cur = [0]
        for j, b in enumerate(h, 1):
            cur.append(max(prev[j], cur[j - 1], prev[j - 1] + (1 if _eq(a, b) else 0)))
        prev = cur
    return prev[-1], len(r), textnorm.same_words(ref, hyp)


def pct(a: int, b: int) -> str:
    return f"{a}/{b} ({100 * a / b:.1f}%)" if b else "0/0"


def q(vals: list[float], p: float) -> float:
    if not vals:
        return 0.0
    s = sorted(vals)
    return s[min(len(s) - 1, int(round(p * (len(s) - 1))))]


# ---- stage: report ------------------------------------------------------------------------

def route_all(items, koyal, lid, how: str = "hinglish") -> list[dict]:
    """Route every clip the way server/asr.py _route_answer does (text check, then the language ID
    only for an answer that leaves Koyal). No hint is sent (the eval has no question per clip)."""
    rows = []
    for it in items:
        ktext = it.get("koyal") if it["set"] == "hindi_fleurs" else koyal[it["id"]]["text"]
        l = lid.get(it["id"])
        t0 = time.perf_counter()
        sig = langroute.text_signal(ktext)
        r = langroute.decide(sig, None, how)
        need = langroute.needs_lid(r)
        if need:
            r = langroute.decide(sig, l, how)
        added = (time.perf_counter() - t0) * 1000 + (l["ms"] if (need and l) else 0)
        rows.append({**{k: it[k] for k in ("id", "set", "half", "text")}, "koyal": ktext, "lane": r["lane"],
                     "lang": r["lang"], "why": r["why"], "eng": sig["eng"], "oov": sig["oov"], "n": sig["n"],
                     "english": sig["english"], "p_en": l and round(langroute.en_share(l), 4), "lid_run": need,
                     "added_ms": round(added, 2), "koyal_ms": koyal.get(it["id"], {}).get("ms")})
    return rows


def stage_report() -> None:
    items = all_items()
    koyal = load_json(CACHE["koyal"], {})
    lid = load_json(CACHE["lid"], {})
    lanes = load_json(CACHE["lanes"], {})
    lexicon.words()
    rows = route_all(items, koyal, lid)
    rows_en = route_all(items, koyal, lid, "english")
    by_id = {it["id"]: it for it in items}
    lane_key = langroute.LANE_EVAL_KEY.get(os.environ.get("ASR_HINGLISH_MODEL", "answer"), "turbo-hi")

    # pure-Hindi clips routed away: decode them with the chosen lane (cached)
    away = load_json(CACHE["away"], {})
    away_rows = [r for r in rows if r["set"] in ("hindi_fleurs", "hindi_syn") and r["lane"] == "whisper"]
    todo = [r for r in away_rows if lane_key not in away.get(r["id"], {})]
    if todo:
        name, lang = langroute.LANE_MODEL[lane_key]
        m = open_whisper(name)
        for r in todo:
            text, ms = decode(m, trim(read_wav(Path(by_id[r["id"]]["path"]))), lang, hindi_model="vasista22" in name)
            away.setdefault(r["id"], {})[lane_key] = {"text": text, "ms": ms}
            print("away", r["id"], ms, text, flush=True)
        save_json(CACHE["away"], away)

    sets = ("hindi_fleurs", "hindi_syn", "hinglish", "english")
    res: dict = {"lane_key": lane_key, "config": langroute.config(), "sets": {}, "bars": {}}
    for s in sets:
        for half in ("A", "B", "all"):
            rs = [r for r in rows if r["set"] == s and (half == "all" or r["half"] == half)]
            n_k = sum(r["lane"] == "koyal" for r in rs)
            res["sets"].setdefault(s, {})[half] = {"n": len(rs), "koyal": n_k, "whisper": len(rs) - n_k,
                                                   "lid_run": sum(r["lid_run"] for r in rs)}
    hindi = [r for r in rows if r["set"] in ("hindi_fleurs", "hindi_syn")]
    stay = [r for r in hindi if r["lane"] == "koyal"]
    added_stay = [r["added_ms"] for r in stay]
    added_all = [r["added_ms"] for r in rows]
    res["added_ms_stay"] = {"median": round(q(added_stay, 0.5), 1), "p90": round(q(added_stay, 0.9), 1),
                            "lid_share": round(sum(r["lid_run"] for r in stay) / max(1, len(stay)), 3)}
    res["added_ms_all"] = {"median": round(q(added_all, 0.5), 1), "p90": round(q(added_all, 0.9), 1)}
    lid_ms = [v["ms"] for v in lid.values()]
    res["lid_ms"] = {"median": q(lid_ms, 0.5), "p90": q(lid_ms, 0.9), "n": len(lid_ms)}
    syn_ids = [i for i, v in lid.items() if "full" in v]
    res["lid_ms_synthetic"] = {"speech": q([lid[i]["ms"] for i in syn_ids], 0.5),
                               "full30s": q([lid[i]["full"]["ms"] for i in syn_ids], 0.5), "n": len(syn_ids),
                               "same_top": sum(lid[i]["top"] == lid[i]["full"]["top"] for i in syn_ids)}
    eng_rows = [r for r in rows if r["set"] == "english"]
    res["english_lane_lang_en"] = [sum(r["lang"] == "en" for r in eng_rows), len(eng_rows)]
    # ASR_LANG_ROUTER=english: only answers Whisper hears as English leave
    res["mode_english"] = {}
    for st in ("hindi_fleurs", "hindi_syn", "hinglish", "english"):
        rs = [r for r in rows_en if r["set"] == st]
        res["mode_english"][st] = {"n": len(rs), "whisper": sum(r["lane"] == "whisper" for r in rs)}
    kms = [v["ms"] for v in koyal.values()]
    res["koyal_cpu_ms"] = {"median": q(kms, 0.5), "p90": q(kms, 0.9), "n": len(kms)}

    # Hinglish: words right first time, Koyal vs each Whisper lane (all clips, and those routed away)
    hing = [r for r in rows if r["set"] == "hinglish"]
    acc: dict = {}
    for lane in ("koyal", "turbo-hi", "turbo-en", "vasista22-hi"):
        for subset in ("all", "routed_away"):
            w = n = ok = c = 0
            ids = []
            for r in hing:
                if subset == "routed_away" and r["lane"] != "whisper":
                    continue
                if lane != "koyal" and lane not in lanes.get(r["id"], {}):
                    continue
                if lane == "vasista22-hi":
                    ids.append(r["id"])
                hyp = r["koyal"] if lane == "koyal" else lanes[r["id"]][lane]["text"]
                a, b, same = words_right(r["text"], hyp)
                w, n, ok, c = w + a, n + b, ok + same, c + 1
            acc.setdefault(lane, {})[subset] = {"clips": c, "words_right": w, "words": n, "answers_right": ok}
    # the same 15 clips for every lane, so vasista22 compares like for like
    sub_ids = [r["id"] for r in hing if "vasista22-hi" in lanes.get(r["id"], {})]
    acc_sub = {}
    for lane in ("koyal", "turbo-hi", "turbo-en", "vasista22-hi"):
        w = n = ok = 0
        for r in hing:
            if r["id"] not in sub_ids:
                continue
            hyp = r["koyal"] if lane == "koyal" else lanes[r["id"]][lane]["text"]
            a, b, same = words_right(r["text"], hyp)
            w, n, ok = w + a, n + b, ok + same
        acc_sub[lane] = {"clips": len(sub_ids), "words_right": w, "words": n, "answers_right": ok}
    lane_ms = {k: {"median": q([v[k]["ms"] for v in lanes.values() if k in v], 0.5)} for k in ("turbo-hi", "turbo-en", "vasista22-hi")}
    res["hinglish_accuracy"] = acc
    res["hinglish_accuracy_subset15"] = acc_sub
    res["lane_cpu_ms"] = lane_ms

    # pure Hindi routed away: Koyal (saved) vs the lane
    aw = {"clips": len(away_rows), "koyal_words_right": 0, "lane_words_right": 0, "words": 0,
          "koyal_answers_right": 0, "lane_answers_right": 0}
    for r in away_rows:
        a, b, s1 = words_right(r["text"], r["koyal"])
        a2, _b, s2 = words_right(r["text"], away[r["id"]][lane_key]["text"])
        r["lane_text"] = away[r["id"]][lane_key]["text"]
        aw["koyal_words_right"] += a
        aw["lane_words_right"] += a2
        aw["words"] += b
        aw["koyal_answers_right"] += s1
        aw["lane_answers_right"] += s2
    res["hindi_routed_away"] = aw

    # bars, per half
    def share(set_names, lane, half):
        rs = [r for r in rows if r["set"] in set_names and (half == "all" or r["half"] == half)]
        return sum(r["lane"] == lane for r in rs), len(rs)
    for half in ("A", "B", "all"):
        k, n = share(("hindi_fleurs", "hindi_syn"), "koyal", half)
        h, hn = share(("hinglish",), "whisper", half)
        e, en = share(("english",), "whisper", half)
        res["bars"][half] = {
            "hindi_stay": [k, n, round(k / n, 4), k / n >= 0.97],
            "hinglish_leave": [h, hn, round(h / hn, 4), h / hn >= 0.90],
            "english_leave": [e, en, round(e / en, 4), e / en >= 0.95],
        }
    lane_acc = acc[lane_key]["all"]
    res["bars"]["hinglish_lane_beats_koyal"] = [lane_acc["words_right"], acc["koyal"]["all"]["words_right"],
                                                lane_acc["words_right"] > acc["koyal"]["all"]["words_right"]]
    res["bars"]["added_wait_stay_median_s"] = [res["added_ms_stay"]["median"] / 1000,
                                               res["added_ms_stay"]["median"] <= 600]
    res["misrouted"] = [{k: r[k] for k in ("id", "set", "half", "lane", "why", "text", "koyal", "eng", "oov", "n", "english", "p_en")}
                        for r in rows if (r["set"] in ("hindi_fleurs", "hindi_syn")) == (r["lane"] == "whisper")]
    res["hindi_routed_away_rows"] = [{k: r.get(k) for k in ("id", "text", "koyal", "lane_text", "why")} for r in away_rows]
    res["rows"] = rows
    save_json(OUT_JSON, res)
    OUT_MD.write_text(render_md(res, rows, lanes), "utf-8")
    print(json.dumps({k: res[k] for k in ("bars", "added_ms_stay", "lid_ms", "hinglish_accuracy_subset15")}, ensure_ascii=False, indent=1))


def render_md(res, rows, lanes) -> str:
    L = []
    cfg = res["config"]
    L.append("# The language router on Hindi papers (eval/langroute_eval.py)\n")
    L.append("Each Hindi-paper answer is heard by Koyal first; server/langroute.py then decides whether it stays "
             "on Koyal (pure Hindi) or is decoded again by the Whisper lane (Hinglish or English). All numbers on the "
             "CPU (CUDA_VISIBLE_DEVICES empty, 14 threads, int8). Generated by `python -X utf8 eval/langroute_eval.py report`.\n")
    L.append(f"Router settings: `{json.dumps(cfg, ensure_ascii=False)}`. Whisper lane measured as `{res['lane_key']}`.\n")
    L.append("## Pass bars (fixed before tuning)\n")
    L.append("Half A of every set was used to tune the thresholds; half B was never looked at while tuning.\n")
    L.append("| bar | half A (tuning) | half B (held out) | all | pass (all) |")
    L.append("|---|---|---|---|---|")
    names = {"hindi_stay": "pure Hindi stays on Koyal (>= 97%)", "hinglish_leave": "Hinglish leaves Koyal (>= 90%)",
             "english_leave": "English leaves Koyal (>= 95%)"}
    for k, label in names.items():
        cells = [f"{res['bars'][h][k][0]}/{res['bars'][h][k][1]} ({100 * res['bars'][h][k][2]:.1f}%)" for h in ("A", "B", "all")]
        L.append(f"| {label} | {cells[0]} | {cells[1]} | {cells[2]} | {'PASS' if res['bars']['all'][k][3] else 'FAIL'} |")
    b = res["bars"]["hinglish_lane_beats_koyal"]
    L.append(f"| Hinglish: Whisper lane gets more words right than Koyal | | | {b[0]} vs {b[1]} words | {'PASS' if b[2] else 'FAIL'} |")
    a = res["added_ms_stay"]
    L.append(f"| added wait on CPU, answers that stay on Koyal: median <= 0.6 s | | | median {a['median'] / 1000:.3f} s, "
             f"p90 {a['p90'] / 1000:.3f} s | {'PASS' if res['bars']['added_wait_stay_median_s'][1] else 'FAIL'} |")
    L.append("")
    L += discussion(res)
    L.append("## Lanes per set\n")
    L.append("| set | half | clips | stay on Koyal | to Whisper | language ID run |")
    L.append("|---|---|---|---|---|---|")
    for s, d in res["sets"].items():
        for h in ("A", "B", "all"):
            x = d[h]
            L.append(f"| {s} | {h} | {x['n']} | {x['koyal']} | {x['whisper']} | {x['lid_run']} |")
    L.append("")
    L.append("## Time on the CPU\n")
    ls = res["lid_ms_synthetic"]
    L.append(f"- Whisper small language ID on her speech only (what the server runs): median {res['lid_ms']['median']} ms, "
             f"p90 {res['lid_ms']['p90']} ms over {res['lid_ms']['n']} clips (FLEURS clips are longer). On the "
             f"{ls['n']} synthetic clips: {ls['speech']} ms on her speech vs {ls['full30s']} ms for faster-whisper's "
             f"padded 30 s window, same top language on {ls['same_top']}/{ls['n']}.")
    L.append(f"- Added wait for answers that stay on Koyal: median {a['median']:.1f} ms, p90 {a['p90']:.1f} ms "
             f"(language ID runs for {100 * a['lid_share']:.1f}% of them; the text check itself is under 1 ms).")
    L.append(f"- Added wait over every clip: median {res['added_ms_all']['median']:.1f} ms, p90 {res['added_ms_all']['p90']:.1f} ms "
             "(answers routed away also pay the Whisper decode, below).")
    L.append(f"- Koyal itself on this CPU: median {res['koyal_cpu_ms']['median']} ms, p90 {res['koyal_cpu_ms']['p90']} ms "
             f"({res['koyal_cpu_ms']['n']} synthetic clips).")
    L.append("- Whisper lane decode per Hinglish answer (CPU): " + ", ".join(
        f"{k} median {v['median']} ms" for k, v in res["lane_cpu_ms"].items()) + ".")
    L.append("")
    L.append("## Hinglish: words right at first hearing\n")
    L.append("Scored with tests/e2e/textnorm (same_words rules: an English word counts in Latin or in Devanagari). "
             "Words right = reference words matched in order; answers right = same_words on the whole answer.\n")
    L.append("| lane | clips | words right | answers right |")
    L.append("|---|---|---|---|")
    for lane, d in res["hinglish_accuracy"].items():
        x = d["all"]
        if x["clips"]:
            L.append(f"| {lane} (all clips it decoded) | {x['clips']} | {pct(x['words_right'], x['words'])} | {pct(x['answers_right'], x['clips'])} |")
    L.append("")
    L.append(f"Same {res['hinglish_accuracy_subset15']['koyal']['clips']} clips for every lane (the vasista22 subset):\n")
    L.append("| lane | words right | answers right |")
    L.append("|---|---|---|")
    for lane, x in res["hinglish_accuracy_subset15"].items():
        L.append(f"| {lane} | {pct(x['words_right'], x['words'])} | {pct(x['answers_right'], x['clips'])} |")
    L.append("")
    x = res["hinglish_accuracy"]
    L.append(f"Hinglish answers that the router sent away: Koyal would have got "
             f"{pct(x['koyal']['routed_away']['words_right'], x['koyal']['routed_away']['words'])} words right, "
             f"the lane ({res['lane_key']}) gets {pct(x[res['lane_key']]['routed_away']['words_right'], x[res['lane_key']]['routed_away']['words'])}.\n")
    aw = res["hindi_routed_away"]
    L.append("## Pure Hindi routed away by mistake: what it costs\n")
    L.append(f"{aw['clips']} pure-Hindi clips went to the Whisper lane. Words right: Koyal (saved) "
             f"{pct(aw['koyal_words_right'], aw['words'])}, the lane {pct(aw['lane_words_right'], aw['words'])}; "
             f"whole answers right: Koyal {aw['koyal_answers_right']}, lane {aw['lane_answers_right']}.\n")
    for r in res["hindi_routed_away_rows"]:
        L.append(f"- `{r['id']}` ({r['why']})  \n  ref: {r['text']}  \n  koyal: {r['koyal']}  \n  lane: {r['lane_text']}")
    L.append("")
    L.append("## Every misrouted clip\n")
    L.append("| id | set | half | went to | why | English-looking / unknown / words | Koyal heard |")
    L.append("|---|---|---|---|---|---|---|")
    for r in res["misrouted"]:
        L.append(f"| {r['id']} | {r['set']} | {r['half']} | {r['lane']} | {r['why']} | {r['eng']} {r['english']} / {r['oov']} / {r['n']} | {r['koyal']} |")
    L.append("")
    L.append("## Hinglish clips, Koyal vs the lanes\n")
    L.append("| id | lane | said | Koyal | turbo hi | turbo en |")
    L.append("|---|---|---|---|---|---|")
    for r in rows:
        if r["set"] != "hinglish":
            continue
        ln = lanes.get(r["id"], {})
        L.append(f"| {r['id']} | {r['lane']} | {r['text']} | {r['koyal']} | {ln.get('turbo-hi', {}).get('text', '')} | "
                 f"{ln.get('turbo-en', {}).get('text', '')} |")
    L.append("")
    return "\n".join(L) + "\n"


def discussion(res) -> list[str]:
    acc, sub, me = res["hinglish_accuracy"], res["hinglish_accuracy_subset15"], res["mode_english"]
    k, t = acc["koyal"]["all"], acc["turbo-hi"]["all"]
    ka, ta = acc["koyal"]["routed_away"], acc["turbo-hi"]["routed_away"]
    aw = res["hindi_routed_away"]
    hs = res["bars"]["all"]["hindi_stay"]
    return [
        "## What the numbers say\n",
        f"1. **Pure Hindi and English are easy; Hinglish is not.** The text check (English-looking words in Koyal's "
        f"text) keeps {hs[0]}/{hs[1]} pure-Hindi clips on Koyal and sends every English sentence away; the language ID "
        f"then hears English in {res['english_lane_lang_en'][0]}/{res['english_lane_lang_en'][1]} of them, so they are "
        "written in English. But only about 60% of the Hinglish answers leave: about a third of the FLEURS \"pure Hindi\" "
        "news sentences carry English words too (वेबसाइट, डिज़ाइन, सॉफ़्टवेयर, स्टूडेंट्स), and a school answer with one "
        "English word in eight looks like a news sentence with two in twenty. Any rule that sends 90% of the Hinglish "
        "away sends 8-20% of FLEURS with it (half A: an English-looking share >= 0.05 moves 16/18 Hinglish and 41/233 "
        "pure Hindi; >= 0.10 moves 16/18 and 17/233).",
        "2. **The language ID does not spot Hinglish.** Whisper calls Hinglish speech Hindi (median p(en) 0.005; "
        "FLEURS 0.008): it separates English sentences (p(en) share >= 0.97 on all 30) from Hindi, nothing finer. "
        "Neither does the unknown-word share alone (Hinglish median 0.08, FLEURS p90 0.12: names and rare words).",
        f"3. **On these clips no Whisper lane beats Koyal on Hinglish.** Words right on all 43: Koyal "
        f"{pct(k['words_right'], k['words'])}, turbo hi {pct(t['words_right'], t['words'])}. On the 15-clip subset: Koyal "
        f"{pct(sub['koyal']['words_right'], sub['koyal']['words'])}, vasista22 "
        f"{pct(sub['vasista22-hi']['words_right'], sub['vasista22-hi']['words'])} (its whole answers fail on newsreader "
        f"tails the server cuts and this script does not), turbo hi {pct(sub['turbo-hi']['words_right'], sub['turbo-hi']['words'])}, "
        f"turbo en {pct(sub['turbo-en']['words_right'], sub['turbo-en']['words'])} (it translates the Hindi). Koyal writes "
        "the common English school words the way Hindi spells them (कंप्यूटर, सीपीयू, लॉ); turbo writes them in Latin, "
        "which counts, but misspells the Hindi around them (पौध ही, प्रित्वी, नौर्थ). So the Hinglish answers the router "
        f"sends away lose words: Koyal {pct(ka['words_right'], ka['words'])} vs the lane {pct(ta['words_right'], ta['words'])}; "
        f"the {aw['clips']} pure-Hindi clips sent away by mistake lose more: Koyal "
        f"{pct(aw['koyal_words_right'], aw['words'])} vs the lane {pct(aw['lane_words_right'], aw['words'])}.",
        "4. **Caveat: clean synthetic voices, on the CPU.** In the live GPU e2e exam Koyal got 0/3 of the "
        "b_hinglish_galat answers right at first read-back and the old Whisper Hindi ear 2/3; here, from the same texts "
        "in clean Piper audio, Koyal gets the first one word for word. The lead's live GPU exams should decide between "
        "the settings below.",
        f"5. **Settings.** `ASR_LANG_ROUTER=hinglish` (or `on`: Hinglish and English leave Koyal; the numbers above) passes the "
        "Hindi, English and wait bars and fails the two Hinglish bars. `ASR_LANG_ROUTER=english` (the default since 2 Dec: "
        "the user's two-way design, Hindi to Koyal and English to the English model; only answers the "
        f"language ID hears as English leave) moves {me['hinglish']['whisper']}/{me['hinglish']['n']} Hinglish, "
        f"{me['english']['whisper']}/{me['english']['n']} English and "
        f"{me['hindi_fleurs']['whisper'] + me['hindi_syn']['whisper']}/{me['hindi_fleurs']['n'] + me['hindi_syn']['n']} "
        "pure Hindi: on these clips it keeps the most words right. `off` = exactly as before. "
        "`ASR_HINGLISH_MODEL=answer` (turbo) stays the default lane: vasista22 does not win here and would be a fourth "
        "model on a 4 GB GPU.",
        "6. **Read-back.** On a Hindi paper the app reads lines with `lang: 'auto'` (web/app.js speak): Devanagari runs "
        "go to the Hindi voice and Latin runs to the English voice (server/tts.py), so turbo's Latin words are read by "
        "the English voice, not spelled out by the Hindi one. Turbo cannot be made to write them in Devanagari; only "
        "vasista22 does, and it does not win on words.",
        "",
        "## What English papers would need (not built)\n",
        "- The mirror problem: the English ear (turbo, language=en) anglicises Hindi words in an English answer. A watcher "
        "there needs a text signal for Hindi in Latin script: Latin words missing from an English word list (an en_US "
        "Hunspell list fetched at build time, like the Hindi one) that fold to a Hindi dictionary word "
        "(tests/e2e/textnorm fold), and the same held-out check on English, Hinglish-in-Latin and Hindi clips.",
        "- A whole answer in Hindi on an English paper is the easy case: the language ID on her speech separates the "
        "languages (p(en) share >= 0.97 on every English clip here), and Koyal would hear it.",
        "- The lane would be Koyal for Hindi-dominant answers and turbo for the rest; the read-back mixes scripts the same way.",
        "",
    ]


if __name__ == "__main__":
    stage = sys.argv[1] if len(sys.argv) > 1 else "report"
    {"koyal": stage_koyal, "lid": stage_lid, "lanes": stage_lanes, "report": stage_report}[stage]()
