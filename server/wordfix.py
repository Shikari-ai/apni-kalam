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
    return [t for t in (re.sub(r"[^\wऀ-ॿ]|[।॥]", "", w) for w in str(text or "").split()) if t]


def split_fix(text: str) -> tuple[list[str], str, list[str]] | None:
    """"दाइना सोर नहीं दाइना सोर" -> (["दाइना", "सोर"], "नहीं", ["दाइना", "सोर"]): every token before
    the first marker, the marker, and the tokens after it (filler like "बल्कि", "है" dropped). None
    when there is no marker or the word right before it is reply vocabulary."""
    toks = _tokens(text)
    low = [t.lower() for t in toks]
    for mk in _MARKERS:
        n = len(mk)
        for i in range(1, len(low) - n + 1):
            if tuple(low[i:i + n]) != mk:
                continue
            if toks[i - 1].lower() in _REPLY_WORDS:
                return None
            return toks[:i], " ".join(toks[i:i + n]), [t for t in toks[i + n:] if t.lower() not in _SKIP_AFTER]
    return None


def fix_options(text: str) -> list[tuple[str, str, str]]:
    """parse_fix (strict=False) and, when the ear split the words in two or three ("दाइना सोर नहीं
    दाइना सोर" for "डायनासोर नहीं डायनासोर"; 38 of 97 bench fixes were lost on "word not in line",
    4 Dec), the joined forms: (x, marker, y) with x = the last 1-3 tokens before the marker and
    y = as many tokens after it. Longest join first; the caller keeps whichever x is found in her line.
    A joined y only when it is a real word: the ear's split hearing of an unusual word joins into
    nonsense ("एडन अबूप" -> "एडनअबूप") that then beats every real candidate; the dictionary's
    sound-alikes of the wrong word still compete."""
    sp = split_fix(text)
    if sp is None:
        return []
    before, marker, after = sp
    after = [t for t in after if t.lower() not in _REPLY_WORDS] if after and after[0].lower() in _REPLY_WORDS else after
    out = []
    for n in range(min(3, len(before)), 0, -1):
        part = before[-n:]
        if n == 1 and part[0].lower() in _REPLY_WORDS:
            continue
        joined = n > 1 and len(after) >= n
        y = "".join(after[:n]) if joined else (after[0] if after else "")
        if joined and not _real_word(y):
            y = ""
        if y.lower() in _REPLY_WORDS:
            y = ""
        opt = ("".join(part), marker, y)
        if opt not in out:
            out.append(opt)
    return out


def _real_word(w: str) -> bool:
    from . import paperwords
    return bool(w) and (lexicon.known(w) or w in {deva for _, deva, _ in paperwords.subject_words()})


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


LATIN_LOCATE_MIN = 0.7    # "aurora" heard for her "अरोरा" scores 0.72 (hinglish.similarity, consonants weigh most)


def _locate_latin(word: str, line: str) -> int | None:
    """The ear wrote an English word in Latin letters ("Skyline नहीं Skyline") where her line has it
    in Devanagari ("स्काईलाइन"), or in Latin too: the line word that sounds most like it."""
    from . import hinglish
    if len(re.sub(r"[^A-Za-z]", "", word)) < 4:      # "is", "the": too short to match by sound
        return None
    best, best_s = None, 0.0
    for i, w in enumerate(str(line or "").split()):
        w = w.strip("".join(_PUNCT))
        if not w:
            continue
        s = 1.0 if w.lower() == word.lower() else hinglish.similarity(word, w)
        if s > best_s:
            best, best_s = i, s
    return best if best_s >= LATIN_LOCATE_MIN else None


def locate(word: str, line: str) -> int | None:
    """Index (in line.split()) of the line word she named, or None. Spelling may differ a little
    ("भाव" said, "भाव," written; "थलचट" heard as "थलचर"): closest by letters, a near sound-key wins
    ties, and it must be at most about half the word away. A word the ear wrote in Latin letters is
    matched by sound (_locate_latin)."""
    if re.search(r"[A-Za-z]", str(word or "")) and not re.search(r"[ऀ-ॿ]", str(word or "")):
        return _locate_latin(word, line)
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
    if same_sound or best_d <= max(1, len(max(n, target, key=len)) // 3):
        return best
    return _locate_sound(target, line)


LOCATE_SOUND_MARGIN = 0.25   # the nearest word must beat the next one by this much (sound + spelling)


def _locate_sound(target: str, line: str) -> int | None:
    """By sound, when the letters are too far apart: "तर्चत नहीं तर्चत" names "थलचट" (TRCT, TLCT),
    "दाइना सोर" names "डायनाशोर". Only words of 3+ consonants, at most one consonant apart, and only
    a clear nearest word (sound apart + share of letters apart, LOCATE_SOUND_MARGIN ahead of the
    next). 5 Dec, the bench's 23 "word not in line" cases: 3 found, all right; shorter words or a
    looser margin also found wrong ones ("पर" -> "कार")."""
    key = lexicon.sound_key(target)
    if len(key) < 3:
        return None
    scored = []
    for i, w in enumerate(str(line or "").split()):
        n = lexicon.norm(w)
        if not n or not re.search(r"[ऀ-ॿ]", n):
            continue
        k = lexicon.sound_key(n)
        apart = lexicon._char_dist(key, k)
        scored.append((apart + _dist(target, n) / max(len(target), len(n)), apart, len(k), i))
    if not scored:
        return None
    scored.sort()
    total, apart, klen, i = scored[0]
    if len(scored) > 1 and scored[1][0] - total < LOCATE_SOUND_MARGIN:
        return None
    return i if apart <= 1 and klen >= 3 else None


def candidates(wrong: str, heard, n: int = 60, avoid=()) -> list[str]:
    """What she may have meant: what the ear heard her say (one word, or a few from its best
    guesses), then dictionary sound-alikes of the wrong word, taking turns between "sounds the same"
    ("गृह" -> "ग्रह") and "spelled nearly the same, same first letter" ("भाव" -> "भाप"), then
    sound-alikes of what it heard. Never the wrong word itself."""
    w = lexicon.norm(wrong)
    skip = {w} | {lexicon.norm(x) for x in avoid}         # words she already turned down for this spot
    heard_list = [heard] if isinstance(heard, str) else list(heard or [])
    # She said the wrong word is wrong. If the right word she said sounds different ("अरोरा नहीं
    # औरोरा"), the wrong word's own sound-alikes ("आरोरा") are out too; if it sounds the same
    # ("केल्सियम नहीं केल्शियम": only the spelling is wrong), its other spellings stay in.
    xg = sound_group(w)
    hg = sound_group(heard_list[0]) if heard_list and heard_list[0] else ""
    same_sound_out = bool(xg and hg and hg != xg)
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
            if same_sound_out and c and sound_group(c) == xg:
                continue
            if c and c not in skip and c not in out:
                out.append(c)
        if len(out) >= n:
            break
    return out


def sound_group(word: str) -> str:
    """Spellings of one sound ("केल्शियम", "कैल्सियम", "कैलशियम" -> "kelsiym"; "आरोरा", "अरोरा";
    "औरोरा", "ऑरोरा"): hinglish.sound_key (vowel length, e/ai, o/au, aspiration, doubled letters
    folded) with the inherent "a" before a consonant dropped too. Real vowel differences stay apart
    ("दिन" din, "दान" dan, "दून" dun; "जगा" jga, "जग" jg)."""
    from . import hinglish
    k = hinglish.sound_key(word)
    return k[:1] + re.sub(r"a(?=[^aeiou])", "", k[1:]) if k else k


def best_spelling(members: list[str]) -> str:
    """Which spelling of one sound to write (members best-scored first): a school-subject word's
    usual spelling ("कैल्शियम", server/subject_words.txt); else the best-scored one if it is a
    dictionary word; else a dictionary word that sounds exactly like it ("औरोरा" -> "ऑरोरा", the
    same hinglish.sound_key, vowels included); else the best-scored one."""
    from . import hinglish, paperwords
    subject = {deva for _, deva, _ in paperwords.subject_words()}
    for m in members:
        if m in subject:
            return m
    top = members[0]
    if lexicon.known(top):
        return top
    key = hinglish.sound_key(top)
    for m in members[1:]:
        if lexicon.known(m) and hinglish.sound_key(m) == key:
            return m
    return top
