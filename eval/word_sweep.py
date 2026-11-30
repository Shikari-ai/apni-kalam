"""Word sweep: does the Hindi ear hear each dictionary word right? (computer voices, words in lists)

    python eval/word_sweep.py --source wiktionary [--limit N] [--batch 8]
    python eval/word_sweep.py --report            # rebuild eval/word_sweep.md from the saved rows

Words: Wiktionary's Hindi dictionary (kaikki.org extract, CC BY-SA; models/lexicon/kaikki/, not in
git), single Devanagari words of 2+ letters, shuffled with a fixed seed so a partial run is a fair
random sample. Each word is spoken by three offline Piper Hindi voices (priyamvada, rohan: test
voices in tests/e2e/voices; pratham: the app's own voice), 10 words per clip with a comma pause
between them. The GPU Hindi model (the one the app uses for Hindi answers) decodes 8 clips at a
time with the app's settings (forced Hindi, beam 5, no prompt). A word is right when it comes back
in order with the same spelling (textnorm.spelling_key: nukta, chandrabindu and same-sounding
spellings aside). A word is a real problem for the ear when 2 of the 3 voices get it wrong
(one voice alone can just mispronounce it).

Limits, said plainly: computer voices, and words in a list with no sentence around them (harder
than an answer, where context helps). It measures which words the ear confuses, not how a real
student sounds. Needs the GPU to itself: stop the app first (docker compose stop).
Rows go to eval/word_sweep.rows.jsonl as they finish (a stopped run keeps what it did).
"""
from __future__ import annotations

import argparse
import difflib
import json
import random
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import textnorm as tn  # noqa: E402

KAIKKI = ROOT / "models" / "lexicon" / "kaikki" / "kaikki.org-dictionary-Hindi.jsonl"
ROWS = ROOT / "eval" / "word_sweep.rows.jsonl"
OUT_MD = ROOT / "eval" / "word_sweep.md"
OUT_JSON = ROOT / "eval" / "word_sweep.json"
HINDI_MODEL = ROOT / "models" / "faster-whisper-hindi-large-v2-vasista22"
VOICES = {
    "priyamvada": ROOT / "tests" / "e2e" / "voices" / "hi_IN-priyamvada-medium.onnx",
    "rohan": ROOT / "tests" / "e2e" / "voices" / "hi_IN-rohan-medium.onnx",
    "pratham": ROOT / "models" / "piper" / "hi_IN-pratham-medium.onnx",
}
PER_CLIP = 10
SR = 16000


def wiktionary_words() -> list[tuple[str, str]]:
    seen, out = set(), []
    for line in open(KAIKKI, encoding="utf-8"):
        e = json.loads(line)
        w = e.get("word", "")
        if not re.fullmatch(r"[ऀ-ॿ]{2,}", w) or w in seen:
            continue
        seen.add(w)
        out.append((w, e.get("pos") or "?"))
    random.Random(20261130).shuffle(out)
    return out


def load_voice(path: Path):
    from piper import PiperVoice
    return PiperVoice.load(str(path), config_path=str(path.with_name(path.name + ".json")))


def synth(voice, text: str) -> np.ndarray:
    import io
    import wave
    from piper import SynthesisConfig
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        voice.synthesize_wav(text, w, syn_config=SynthesisConfig(length_scale=1.0))
    buf.seek(0)
    with wave.open(buf) as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(np.float32) / 32768.0
    if sr != SR:
        from math import gcd
        from scipy.signal import resample_poly
        g = gcd(sr, SR)
        x = resample_poly(x, SR // g, sr // g).astype(np.float32)
    pk = float(np.max(np.abs(x))) or 1.0
    return np.concatenate([np.zeros(int(0.2 * SR), np.float32), x * (0.5 / pk), np.zeros(int(0.3 * SR), np.float32)])


class Ear:
    """The Hindi model, batched straight through CTranslate2 (encode + beam-5 generate)."""

    def __init__(self):
        from faster_whisper import WhisperModel
        from faster_whisper.tokenizer import Tokenizer
        self.m = WhisperModel(str(HINDI_MODEL), device="cuda", compute_type="int8_float16")
        self.tok = Tokenizer(self.m.hf_tokenizer, True, task="transcribe", language="hi")
        self.start = list(self.tok.sot_sequence) + [self.tok.no_timestamps]

    def decode(self, clips: list[np.ndarray]) -> list[str]:
        import ctranslate2
        from faster_whisper.audio import pad_or_trim
        mels = np.stack([pad_or_trim(self.m.feature_extractor(c)[:, :3000]) for c in clips]).astype(np.float32)
        feats = ctranslate2.StorageView.from_array(np.ascontiguousarray(mels))
        enc = self.m.model.encode(feats, to_cpu=False)
        # max_length as the app (faster-whisper's 448): 120 cut the last words of a 10-word clip
        # (Devanagari takes several tokens a word), which counted as the ear missing them.
        res = self.m.model.generate(enc, [self.start] * len(clips), beam_size=5, max_length=448, suppress_blank=True)
        return [self.tok.decode([t for t in r.sequences_ids[0] if t < self.tok.eot]).strip() for r in res]


def _key(word: str) -> str:
    """A word as the strict check sees it: normalised (nukta, chandrabindu, punctuation) and with
    same-sounding spellings folded (textnorm.spelling_key), its pieces joined."""
    return "".join(tn.spelling_key(t) for t in tn.tokens(word))


def score(ref: list[str], hyp: str) -> list[tuple[bool, str]]:
    """Per ref word: (heard right, what came back in its place). The words come back in order,
    but one may be split ("अंधविश वासी") or the ear may drop or add one: each ref word is looked
    for as 1-3 consecutive hyp words, a few words ahead of the last match."""
    toks = tn.tokens(hyp)
    keys = [tn.spelling_key(t) for t in toks]

    def find(k, start, span=4):
        for i in range(start, min(len(keys), start + span)):
            for n in (1, 2, 3):
                if i + n <= len(keys) and "".join(keys[i:i + n]) == k:
                    return i, n
        return None

    out, pos = [], 0
    for j, w in enumerate(ref):
        hit = find(_key(w), pos)
        if hit:
            out.append((True, " ".join(toks[hit[0]:hit[0] + hit[1]])))
            pos = hit[0] + hit[1]
            continue
        # Wrong: if the next word follows right after one hyp word, that word took its place
        # (a substitution, "पड़ने" -> "पढने"); otherwise it was dropped.
        nxt = find(_key(ref[j + 1]), pos + 1, 1) if j + 1 < len(ref) else None
        enough = len(toks) - pos >= len(ref) - j          # a hyp word left for every word still to come
        if pos < len(toks) and (nxt or enough or j + 1 == len(ref)):
            out.append((False, toks[pos]))
            pos += 1
        else:
            out.append((False, ""))
    return out


def run(a):
    words = wiktionary_words()
    done = set()
    if ROWS.exists():
        for line in open(ROWS, encoding="utf-8"):
            done.update(w for w, _ in json.loads(line)["words"])
    todo = [w for w in words if w[0] not in done][: a.limit or None]
    print(f"{len(words)} words, {len(done)} done before, {len(todo)} to do now", flush=True)
    voices = {k: load_voice(p) for k, p in VOICES.items() if p.is_file()}
    print("voices:", list(voices), flush=True)
    ear = Ear()
    t0 = time.time()
    from concurrent.futures import ThreadPoolExecutor

    def speak_block(c0):
        """All voices' clips for one block (the CPU makes the next block while the GPU decodes)."""
        block = todo[c0:c0 + PER_CLIP * a.batch]
        groups = [block[i:i + PER_CLIP] for i in range(0, len(block), PER_CLIP)]
        return block, groups, {vn: [synth(v, ", ".join(w for w, _ in g) + "।") for g in groups] for vn, v in voices.items()}

    starts = list(range(0, len(todo), PER_CLIP * a.batch))
    pool = ThreadPoolExecutor(max_workers=1)
    nxt = pool.submit(speak_block, starts[0]) if starts else None
    with open(ROWS, "a", encoding="utf-8") as f:
        for si, c0 in enumerate(starts):
            block, groups, clips_by_voice = nxt.result()
            nxt = pool.submit(speak_block, starts[si + 1]) if si + 1 < len(starts) else None
            # one row per clip with the raw hearing per voice: scoring is redone offline (report())
            hyps_by_voice = {vname: ear.decode(clips) for vname, clips in clips_by_voice.items()}
            for gi, g in enumerate(groups):
                f.write(json.dumps({"words": [[w, pos] for w, pos in g],
                                    "hyp": {vn: hyps_by_voice[vn][gi] for vn in hyps_by_voice}}, ensure_ascii=False) + "\n")
            f.flush()
            n = c0 + len(block)
            el = time.time() - t0
            print(f"{n}/{len(todo)} words  {el / 60:.1f} min  ~{(len(todo) - n) * el / max(1, n) / 60:.0f} min left", flush=True)


def word_rows() -> list[dict]:
    """Per word {word, pos, v: {voice: [right, heard]}}, scored now from the saved clip hearings."""
    out = []
    for line in open(ROWS, encoding="utf-8"):
        c = json.loads(line)
        ref = [w for w, _ in c["words"]]
        per = {vn: score(ref, h) for vn, h in c["hyp"].items()}
        for k, (w, pos) in enumerate(c["words"]):
            out.append({"word": w, "pos": pos, "v": {vn: list(per[vn][k]) for vn in per}})
    return out


def report():
    rows = word_rows()
    n = len(rows)
    if not n:
        print("no rows")
        return
    vnames = sorted({k for r in rows for k in r["v"]})
    per_voice = {v: sum(1 for r in rows if r["v"].get(v, [False])[0]) for v in vnames}
    nv = lambda r: sum(1 for x in r["v"].values() if x[0])
    problem = [r for r in rows if len(r["v"]) - nv(r) >= 2]
    all_right = sum(1 for r in rows if nv(r) == len(r["v"]))
    by_pos = defaultdict(lambda: [0, 0])
    for r in rows:
        by_pos[r["pos"]][0] += 1
        by_pos[r["pos"]][1] += len(r["v"]) - nv(r) >= 2
    conf = Counter()
    for r in problem:
        got = Counter(x[1] for x in r["v"].values() if not x[0] and x[1])
        if got:
            conf[(r["word"], got.most_common(1)[0][0])] += 1
    md = ["# Word sweep: the Hindi ear on Hindi dictionary words (computer voices)", "",
          f"{n} words from Wiktionary's Hindi dictionary (random sample, fixed seed), each said by {len(vnames)} offline Piper "
          f"voices ({', '.join(vnames)}), 10 words to a clip, decoded by the app's GPU Hindi model (beam 5, no prompt).", "",
          "| | Words | Share |", "|---|---|---|",
          f"| Right with every voice | {all_right} | {all_right / n:.1%} |",
          f"| A real problem (wrong with 2+ voices) | {len(problem)} | {len(problem) / n:.1%} |"]
    for v in vnames:
        md.append(f"| Right, voice {v} | {per_voice[v]} | {per_voice[v] / n:.1%} |")
    kinds = Counter()
    for r in problem:
        heard = [x[1] for x in r["v"].values() if not x[0]]
        if all(not h for h in heard):
            kinds["dropped (not heard at all)"] += 1
        elif any(h and tn.fold(h) == tn.fold(r["word"]) for h in heard):
            kinds["sound-alike spelling (nasal, vowel length, aspirate: पड़ने -> पढने)"] += 1
        elif any(h and tn.fuzzy_equal(tn.fold(h), tn.fold(r["word"])) for h in heard):
            kinds["near miss, a letter or two (मैक्रों -> मैक्रो)"] += 1
        else:
            kinds["a different word, or a compound split (पोंछना -> पूछना, छाननेवाले -> छाने वाले)"] += 1
    md += ["", "What the problem words became:", ""]
    md += [f"- {k}: {v} ({v / n:.1%} of all words)" for k, v in kinds.most_common()]
    md += ["", "By part of speech (problem words / words):", ""]
    md += [f"- {p}: {b} / {a} ({b / a:.0%})" for p, (a, b) in sorted(by_pos.items(), key=lambda x: -x[1][0])]
    md += ["", "Most common confusions (dictionary word -> what came back):", ""]
    md += [f"- {w} -> {g}" for (w, g), _ in conf.most_common(40)]
    md += ["", "Limits: computer voices, single words in a list (no sentence context; an answer has context), so this "
           "shows which words the ear confuses, not how a real student sounds. Wiktionary data: CC BY-SA (kaikki.org)."]
    OUT_MD.write_text("\n".join(md) + "\n", "utf-8")
    OUT_JSON.write_text(json.dumps({"words": n, "all_right": all_right, "problem": len(problem), "per_voice": per_voice,
                                    "problems": [{"word": r["word"], "pos": r["pos"], "v": r["v"]} for r in problem]},
                                   ensure_ascii=False, indent=1), "utf-8")
    print("\n".join(md[:12]))


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=0)
    ap.add_argument("--batch", type=int, default=8)
    ap.add_argument("--report", action="store_true")
    a = ap.parse_args()
    report() if a.report else run(a)
