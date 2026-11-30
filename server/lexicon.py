"""The Hindi word list the ear checks its answers against (a spell-check for speech).

Source: the Hindi Hunspell dictionary (LibreOffice dictionaries, hi_IN.dic + hi_IN.aff, GPL;
originally the janabhaaratii / Aspell Hindi list, updated by ShreeDevi Kumar). It is fetched at
build time into MODELS_DIR/lexicon and never committed. This module expands the dictionary's
suffix rules into every word form it accepts (plurals, case forms, verb forms) and gives:

  known(word)            is this a Hindi word (after light normalisation)?
  sound_key(word)        a coarse "how it sounds" key: consonants only, aspirates merged
  neighbours(word, n)    dictionary words that sound like `word` (same key, or one consonant off)

Pure Python, no model; loaded once (about 1 s, a few hundred thousand forms).
"""
from __future__ import annotations

import os
import re
import unicodedata
from functools import lru_cache
from pathlib import Path

LEXICON_DIR = Path(os.environ.get("LEXICON_DIR") or Path(os.environ.get("MODELS_DIR", "models")) / "lexicon")

_NUKTA = "़"


def norm(word: str) -> str:
    """Light normalisation for lookups: NFC, no nukta, chandrabindu -> anusvara, no punctuation."""
    w = unicodedata.normalize("NFD", str(word or "")).replace(_NUKTA, "")
    w = unicodedata.normalize("NFC", w).replace("ँ", "ं")
    return "".join(c for c in w if unicodedata.category(c)[0] in "LM")


# ---- Hunspell .aff / .dic expansion (the subset hi_IN uses: SFX/PFX with continuation flags) ----

def _parse_aff(text: str) -> dict:
    rules: dict[str, dict] = {}
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        p = lines[i].split()
        if len(p) >= 4 and p[0] in ("SFX", "PFX") and p[2] in ("Y", "N") and p[3].isdigit():
            kind, flag, n = p[0], p[1], int(p[3])
            entries = []
            for ln in lines[i + 1:i + 1 + n]:
                q = ln.split()
                if len(q) < 4 or q[0] != kind or q[1] != flag:
                    continue
                strip = "" if q[2] == "0" else q[2]
                add, _, cont = q[3].partition("/")
                add = "" if add == "0" else add
                cond = q[4] if len(q) > 4 else "."
                rx = re.compile((cond + "$") if kind == "SFX" else ("^" + cond)) if cond != "." else None
                entries.append((strip, add, cont, rx))
            rules[flag] = {"kind": kind, "entries": entries}
            i += 1 + n
            continue
        i += 1
    return rules


def _apply(word: str, flags: str, rules: dict, depth: int = 0) -> list[str]:
    out = []
    for f in flags:
        r = rules.get(f)
        if not r:
            continue
        for strip, add, cont, rx in r["entries"]:
            if rx is not None and not rx.search(word):
                continue
            if r["kind"] == "SFX":
                if strip and not word.endswith(strip):
                    continue
                new = (word[: len(word) - len(strip)] if strip else word) + add
            else:
                if strip and not word.startswith(strip):
                    continue
                new = add + (word[len(strip):] if strip else word)
            out.append(new)
            if cont and depth < 1:
                out.extend(_apply(new, cont, rules, depth + 1))
    return out


@lru_cache(maxsize=1)
def words() -> frozenset:
    """Every word form the dictionary accepts, normalised. Empty if the list is not installed."""
    dic, aff = LEXICON_DIR / "hi_IN.dic", LEXICON_DIR / "hi_IN.aff"
    if not dic.exists():
        return frozenset()
    rules = _parse_aff(aff.read_text("utf-8-sig")) if aff.exists() else {}
    out = set()
    for i, line in enumerate(dic.read_text("utf-8-sig").splitlines()):
        if i == 0 and line.strip().isdigit():
            continue
        w, _, flags = line.strip().partition("/")
        if not w:
            continue
        for form in [w] + (_apply(w, flags, rules) if flags else []):
            for part in form.replace("_", " ").replace("-", " ").split():
                n = norm(part)
                if n:
                    out.add(n)
    return frozenset(out)


def available() -> bool:
    return bool(words())


def known(word: str) -> bool:
    return norm(word) in words()


# ---- how a word sounds -------------------------------------------------------------

_CONS_CLASS = {}
for group, key in (("कख", "K"), ("गघ", "G"), ("चछ", "C"), ("जझ", "J"), ("टठत", "T"), ("डढद", "D"),
                   ("थ", "T"), ("ध", "D"), ("ण", "N"), ("न", "N"), ("ङञ", "N"), ("पफ", "P"), ("बभ", "B"),
                   ("म", "M"), ("य", "Y"), ("र", "R"), ("ल", "L"), ("व", "V"), ("शषस", "S"), ("ह", "H")):
    for ch in group:
        _CONS_CLASS[ch] = key
_CONS_CLASS["ं"] = "N"          # anusvara sounds as a nasal consonant
_CONS_CLASS["ृ"] = "R"          # vocalic r


def sound_key(word: str) -> str:
    """Consonant skeleton: "तलछट" and "थलचट" -> TLCT, "भाप" -> BP, "भाव" -> BV. Vowels and
    vowel signs are dropped, aspirates merged, repeated letters collapsed."""
    out = []
    for ch in norm(word):
        k = _CONS_CLASS.get(ch)
        if k and (not out or out[-1] != k):
            out.append(k)
    return "".join(out)


@lru_cache(maxsize=1)
def _by_key() -> dict[str, list[str]]:
    idx: dict[str, list[str]] = {}
    for w in words():
        idx.setdefault(sound_key(w), []).append(w)
    return idx


@lru_cache(maxsize=1)
def _deletes() -> dict[str, set[str]]:
    """key-with-one-letter-deleted -> keys (finds keys one consonant apart: insert, delete, swap)."""
    idx: dict[str, set[str]] = {}
    for k in _by_key():
        for i in range(len(k)):
            idx.setdefault(k[:i] + k[i + 1:], set()).add(k)
    return idx


def _char_dist(a: str, b: str) -> int:
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def neighbours(word: str, n: int = 8, by: str = "sound") -> list[str]:
    """Dictionary words that sound like `word` (never `word` itself). by="sound": same sound
    skeleton first; by="spelling": closest spelling first, keeping her first letter."""
    w = norm(word)
    k = sound_key(w)
    if not k or not words():
        return []
    keys = {k}
    dels = _deletes()
    keys |= dels.get(k, set())                                # one consonant inserted in the heard word
    for i in range(len(k)):
        d = k[:i] + k[i + 1:]
        keys.add(d)                                           # one consonant dropped
        keys |= dels.get(d, set())                            # one consonant changed
    by_key = _by_key()
    cands = {c for kk in keys for c in by_key.get(kk, ()) if c != w}
    # Same sound skeleton first ("गृह" / "ग्रह", "पूरी" / "पूरे"), then one sound away; within each,
    # closest spelling, then the ones that keep her first letter (the ear rarely mishears how a
    # word starts: "भाव" for "भाप", not "काव"), then the same length.
    if by == "spelling":
        return sorted(cands, key=lambda c: (_char_dist(w, c), c[:1] != w[:1], abs(len(c) - len(w)), c))[:n]
    return sorted(cands, key=lambda c: (sound_key(c) != k, _char_dist(w, c), c[:1] != w[:1],
                                        abs(len(c) - len(w)), c))[:n]
