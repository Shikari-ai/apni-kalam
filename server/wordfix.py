"""Fix one word of the line being read back: "भाव नहीं भाप" ("not bhaav, bhaap").

Kalam reads her line back; one word is wrong. Instead of saying "galat" and dictating the whole
line again (the ear usually makes the same mistake again), she says the wrong word, "नहीं", and
the right one. The ear hears that short clip; but the right word alone is exactly the word it got
wrong before ("भाप" comes back as "भाव" again), so the server does not trust its free hearing of
it. It takes the wrong word from her line, lists dictionary words that SOUND like it (lexicon.py)
plus what it heard, and scores each "<wrong> नहीं <candidate>" against her clip (closed
vocabulary, asr.score_fix). The wrong word itself is never a candidate: she just said it is wrong.

Pure helpers here (unit tested); the audio scoring lives in asr.score_fix.
"""
from __future__ import annotations

import re

from . import lexicon

# "X नहीं Y", "X नहीं, Y", "X नहीं बल्कि Y", "X की जगह Y", "X के बजाय Y" (and the same in Latin letters)
_MARKERS = [("की", "जगह"), ("के", "जगह"), ("की", "बजाय"), ("के", "बजाय"), ("ki", "jagah"), ("ke", "jagah"),
            ("नहीं",), ("नही",), ("नहि",), ("nahi",), ("nahin",), ("nahee",)]
_SKIP_AFTER = {"बल्कि", "balki", "है", "हैं", "hai", "बोलो", "लिखो", "करो", "करें", "likho", "karo"}
# A reply, not a correction: "गलत नहीं है", "सही नहीं", "नहीं, गलत है", "ये ठीक नहीं".
_REPLY_WORDS = {"सही", "गलत", "ग़लत", "हाँ", "हां", "हा", "ठीक", "है", "हैं", "हो", "जी", "नहीं", "नही", "ना",
                "sahi", "galat", "haan", "han", "theek", "thik", "hai", "ji", "nahi", "nahin", "na", "no", "yes",
                "ये", "यह", "वो", "बिल्कुल", "बिलकुल", "कुछ", "भी", "तो", "बस", "अभी", "फिर", "एक", "और"}


def _tokens(text: str) -> list[str]:
    return [t for t in (re.sub(r"[^\wऀ-ॿ]", "", w) for w in str(text or "").split()) if t]


def parse_fix(text: str, strict: bool = True) -> tuple[str, str, str] | None:
    """"भाव नहीं भाप" -> ("भाव", "नहीं", "भाप"); None when it is not a one-word correction.
    strict=False also takes a garbled or missing right word ("भाव नहीं" = "भाव is wrong";
    "छत नहीं तो"): the server then picks the right word from the audio alone. Either way the word
    before the marker must not be reply vocabulary ("गलत नहीं है" is a yes, not a correction)."""
    toks = _tokens(text)
    low = [t.lower() for t in toks]
    for mk in _MARKERS:
        n = len(mk)
        for i in range(1, len(low) - n + 1):
            if tuple(low[i:i + n]) != mk:
                continue
            x = toks[i - 1]
            if x.lower() in _REPLY_WORDS:
                return None
            rest = [t for t in toks[i + n:] if t.lower() not in _SKIP_AFTER]
            y = rest[0] if rest else ""
            if strict and (not y or y.lower() in _REPLY_WORDS):
                return None
            if not strict and y.lower() in _REPLY_WORDS:
                y = ""
            return x, " ".join(toks[i:i + n]), y
    return None


_PUNCT = set(".,;:!?।॥\"'“”‘’()[]-")


def swap(token: str, new: str) -> str:
    """Replace the word in `token`, keeping punctuation around it ("भाव," -> "भाप,")."""
    a, b = 0, len(token)
    while a < b and token[a] in _PUNCT:
        a += 1
    while b > a and token[b - 1] in _PUNCT:
        b -= 1
    return token[:a] + new + token[b:]


def _dist(a: str, b: str) -> int:
    return lexicon._char_dist(a, b)


def locate(word: str, line: str) -> int | None:
    """Index (in line.split()) of the line word she named, or None. Spelling may differ a little
    ("भाव" said, "भाव," written; "थलचट" heard as "थलचर"): closest by letters, a near sound-key wins
    ties, and it must be at most about half the word away."""
    target = lexicon.norm(word)
    if not target:
        return None
    best, best_d = None, None
    key = lexicon.sound_key(target)
    for i, w in enumerate(str(line or "").split()):
        n = lexicon.norm(w)
        if not n:
            continue
        d = _dist(target, n) - (0.5 if key and lexicon.sound_key(n) == key else 0)
        if best_d is None or d < best_d:
            best, best_d = i, d
    if best is None:
        return None
    n = lexicon.norm(str(line).split()[best])
    # Short words need the same sound: "वे" (heard for "गृह") once matched "से" and a correct word was
    # replaced (30 Nov). Longer ones may differ by about a third of their letters.
    if min(len(n), len(target)) <= 2:
        return best if n == target or (lexicon.sound_key(n) == key and len(key) >= 2) else None
    same_sound = len(key) >= 2 and lexicon.sound_key(n) == key             # "ग्रह" heard for "गृह"
    return best if same_sound or best_d <= max(1, len(max(n, target, key=len)) // 3) else None


def candidates(wrong: str, heard, n: int = 60, avoid=()) -> list[str]:
    """What she may have meant: what the ear heard her say (one word, or a few from its best
    guesses), then dictionary sound-alikes of the wrong word, taking turns between "sounds the same"
    ("गृह" -> "ग्रह") and "spelled nearly the same, same first letter" ("भाव" -> "भाप"), then
    sound-alikes of what it heard. Never the wrong word itself."""
    w = lexicon.norm(wrong)
    skip = {w} | {lexicon.norm(x) for x in avoid}         # words she already turned down for this spot
    heard_list = [heard] if isinstance(heard, str) else list(heard or [])
    by_sound = lexicon.neighbours(w, n, by="sound")
    by_spell = lexicon.neighbours(w, n, by="spelling")
    mixed = [c for pair in zip(by_sound, by_spell) for c in pair] + by_sound[len(by_spell):] + by_spell[len(by_sound):]
    extra = [c for h in heard_list[:1] for c in lexicon.neighbours(h, 10)]
    out: list[str] = []
    heard_n = [lexicon.norm(h) for h in heard_list]
    first = heard_n[0] if heard_n else ""
    for c in heard_n + mixed + extra:
        # No fragments: the dictionary's word pieces ("भा"), or the ear's clipped other guesses
        # ("भाव नहीं भा"), win on a weak final consonant. Only its first hearing may be short.
        if c == first or (len(c) >= 3 and len(c) >= len(w) - 2):
            if c and c not in skip and c not in out:
                out.append(c)
        if len(out) >= n:
            break
    return out
