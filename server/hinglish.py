"""English words in a Hindi answer: Koyal's Hindi, Whisper's English (server/asr.py, langroute).

Koyal knows only Devanagari Hindi, so the English words of a Hinglish answer come out as odd
Devanagari: "photosynthesis" -> "फ़ोटोसिंथिस", "carbon dioxide" -> "कार्बन, डाइगोक्साइड",
"reaction" -> "रेगेक्शन" (b_hinglish_galat, 2 Dec). Whisper turbo on the same speech writes those
words in English ("photosynthesis के लिए पौधों को sunlight पानी और carbon dioxide चाहिए") but gets
more of the Hindi around them wrong (eval/langroute_eval.md: Koyal 91% of Hinglish words right,
turbo 80%).

merge() keeps Koyal's text and takes from Whisper's text only its English words (Latin letters),
each one only where it lines up with a Koyal word that SOUNDS like it and is not plain Hindi
(English-looking, or unknown to the Hindi dictionary): "कार्बन" and "एक्शन" stay as Hindi writes
them, "डाइगोक्साइड" becomes "dioxide". Everything else, Hindi words, numbers, punctuation, Koyal's
word order, stays Koyal's. A Whisper word that does not sound like the Koyal word in its place (a
mishearing, a translation, an invented tail, Hindi written in Latin) is never taken, so the worst
case is Koyal's own text.

Measured 3 Dec (eval/series_hinglish.md): on exam-style Hinglish answers it fixes the misspelled
English words (first read-back exact 23 -> 24 of 43 clips); on real pure-Hindi speech (FLEURS, 100
clips) it changed 1 line; on story dialogue (the audio series, 200 lines) it rarely acts, because
there Whisper writes most English words in Devanagari too.

Pure functions (no model, no clock): unit tested in tests/test_hinglish.py.
"""
from __future__ import annotations

import re
import unicodedata

# ---- a loose sound key, the same for Devanagari and Latin -----------------------------------
_CONS = {
    "क": "k", "ख": "k", "ग": "g", "घ": "g", "ङ": "n", "च": "c", "छ": "c", "ज": "j", "झ": "j",
    "ञ": "n", "ट": "t", "ठ": "t", "ड": "d", "ढ": "d", "ण": "n", "त": "t", "थ": "t", "द": "d",
    "ध": "d", "न": "n", "प": "p", "फ": "f", "ब": "b", "भ": "b", "म": "m", "य": "y", "र": "r",
    "ल": "l", "ळ": "l", "व": "v", "श": "s", "ष": "s", "स": "s", "ह": "h",
}
_NUKTA_CONS = {"क़": "k", "ख़": "k", "ग़": "g", "ज़": "j", "ड़": "r", "ढ़": "r", "फ़": "f", "य़": "y"}
_VOW = {"अ": "a", "आ": "a", "इ": "i", "ई": "i", "उ": "u", "ऊ": "u", "ऋ": "ri", "ए": "e", "ऐ": "e",
        "ओ": "o", "औ": "o", "ऑ": "o", "ऍ": "e", "ऎ": "e", "ऒ": "o"}
_MATRA = {"ा": "a", "ि": "i", "ी": "i", "ु": "u", "ू": "u", "ृ": "ri", "े": "e", "ै": "e",
          "ो": "o", "ौ": "o", "ॉ": "o", "ॅ": "e", "ॆ": "e", "ॊ": "o"}
_VIRAMA, _NUKTA = "्", "़"
_SIGNS = {"ं": "n", "ँ": "n", "ः": ""}

# English spelling -> roughly how a Hindi ear hears it (order matters)
_EN_RULES = [
    (r"tion\b|sion\b|tion(?=s)", "san"), (r"ture", "car"), (r"dge", "j"), (r"(?<=[aeiou])ge\b", "j"), (r"ph", "f"), (r"ck", "k"), (r"qu", "kv"),
    (r"sch", "sk"), (r"ch", "c"), (r"sh", "s"), (r"th", "t"), (r"wh", "v"), (r"gh", "g"),
    (r"x", "ks"), (r"c(?=[eiy])", "s"), (r"c", "k"), (r"q", "k"), (r"aw(?![aeiou])", "o"),
    (r"w", "v"), (r"z", "j"),
    (r"y", "i"), (r"ee|ea|ie", "i"), (r"oo|ou", "u"), (r"ai|ay|ei", "e"), (r"au", "o"),
]
_EN_RX = [(re.compile(a), b) for a, b in _EN_RULES]
_VOWELS = set("aeiou")


def is_latin(token: str) -> bool:
    return any("a" <= c.lower() <= "z" for c in token)


def is_deva(token: str) -> bool:
    return any("ऀ" <= c <= "ॿ" for c in token)


def _deva_key(word: str) -> str:
    w = unicodedata.normalize("NFC", word)
    out: list[str] = []
    chars = list(w)
    i = 0
    while i < len(chars):
        c = chars[i]
        if i + 1 < len(chars) and chars[i + 1] == _NUKTA and c + _NUKTA in _NUKTA_CONS:
            cons, i = _NUKTA_CONS[c + _NUKTA], i + 1
        elif c in _NUKTA_CONS:
            cons = _NUKTA_CONS[c]
        elif c in _CONS:
            cons = _CONS[c]
        else:
            cons = None
        if cons is not None:
            out.append(cons)
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            if nxt in _MATRA:
                out.append(_MATRA[nxt])
                i += 2
                continue
            if nxt == _VIRAMA:
                i += 2
                continue
            if i + 1 < len(chars) and nxt not in _SIGNS:      # inherent schwa, not at the end
                out.append("a")
            i += 1
            continue
        if c in _VOW:
            out.append(_VOW[c])
        elif c in _SIGNS:
            out.append(_SIGNS[c])
        elif c in _MATRA:
            out.append(_MATRA[c])
        elif c.isdigit():
            out.append(c)
        i += 1
    return "".join(out)


def _latin_key(word: str) -> str:
    w = "".join(c for c in word.lower() if "a" <= c <= "z" or c.isdigit())
    for rx, rep in _EN_RX:
        w = rx.sub(rep, w)
    return w


def sound_key(word: str) -> str:
    """A loose key of how a word sounds: aspiration, vowel length, doubled letters and the usual
    English spellings folded away, so "photosynthesis" and "फ़ोटोसिंथिस" come out alike."""
    k = _deva_key(word) if is_deva(word) else _latin_key(word)
    k = re.sub(r"(?<=.)h", "", k)                   # aspiration / silent h
    k = re.sub(r"(.)\1+", r"\1", k)                 # doubled letters
    return k


def _ed(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a or not b:
        return len(a) + len(b)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def _skeleton(key: str) -> str:
    """Consonants only (a first vowel kept: "इंटरनेट" / "internet" keep their i)."""
    if not key:
        return key
    return key[0] + "".join(c for c in key[1:] if c not in _VOWELS)


def _full_similarity(a: str, b: str) -> float:
    """0..1 on the whole sound key, vowels included."""
    ka, kb = sound_key(a), sound_key(b)
    if not ka or not kb:
        return 0.0
    return 1 - _ed(ka, kb) / max(len(ka), len(kb))


def _not_plain_hindi(word: str) -> bool:
    """English-looking in Devanagari (langroute.english_looking) or unknown to the Hindi dictionary
    (server/lexicon.py). Without the dictionary installed: English-looking only."""
    from . import langroute, lexicon
    w = lexicon.norm(word)
    if langroute.english_looking(w) or w in langroute.EN_FUNCTION:
        return True
    return lexicon.available() and not lexicon.known(w)


PAPER_MIN = 0.8      # an unknown Koyal word this close to an English word of the paper triggers the lane


def paper_word_heard(koyal_text: str, hint: str | None) -> bool:
    """Does Koyal's text have a word that is not plain Hindi and sounds like an English (Latin)
    word of the paper (the question and key words the app sends as the hint)? "फ़ोटोसिनथेसिस" for
    the question's "Photosynthesis" (b_hinglish_galat, 3 Dec): not English-looking to the text
    check, but the Whisper lane, given the question, writes it the paper's way."""
    if not hint:
        return False
    terms = {w for _, w, _ in _split(hint) if is_latin(w) and not is_deva(w) and len(w) >= 4}
    if not terms:
        return False
    for _, k, _ in _split(koyal_text):
        if is_deva(k) and _not_plain_hindi(k) and any(similarity(k, t) >= PAPER_MIN for t in terms):
            return True
    return False


def similarity(a: str, b: str) -> float:
    """0..1: how alike two words sound (sound_key), consonants weighing most."""
    ka, kb = sound_key(a), sound_key(b)
    if not ka or not kb:
        return 0.0
    full = 1 - _ed(ka, kb) / max(len(ka), len(kb))
    sa, sb = _skeleton(ka), _skeleton(kb)
    cons = 1 - _ed(sa, sb) / max(len(sa), len(sb))
    score = 0.4 * full + 0.6 * cons
    # Koyal sometimes adds a consonant after a final vowel: "law" -> "लॉव" / "लॉब" (b_ exams, 3 Dec)
    short, long_ = sorted((ka, kb), key=len)
    if len(short) >= 2 and len(long_) == len(short) + 1 and long_.startswith(short) \
            and short[-1] in _VOWELS and long_[-1] not in _VOWELS:
        score = max(score, 0.8)
    return round(score, 3)


# ---- align Koyal's words with Whisper's ----------------------------------------------------
_PUNCT_EDGE = re.compile(r"^([^\wऀ-ॿ]*)(.*?)([^\wऀ-ॿ]*)$", re.S)


def _split(text: str) -> list[tuple[str, str, str]]:
    """Whitespace tokens as (leading punctuation, word, trailing punctuation)."""
    out = []
    for piece in str(text or "").split():
        m = _PUNCT_EDGE.match(piece)
        pre, core, post = m.group(1), m.group(2), m.group(3)
        if core:
            out.append((pre, core, post))
        elif out:
            out[-1] = (out[-1][0], out[-1][1], out[-1][2] + piece)
    return out


GAP = 0.7            # cost of a word only one ear heard
TAKE_MIN = 0.62      # similarity a Whisper English word needs to replace the Koyal word in its place
FULL_MIN = 0.45      # ...and this much on the whole sound, vowels included
FULL_MIN_SPLIT = 0.7  # ...or this much when one ear split the word in two
AGREE_MIN = 0.6      # a Koyal word "lines up" with a Whisper word at this similarity...
AGREE_SHARE = 0.5    # ...and at least this share of Koyal's words must, or nothing is taken


def align(k_words: list[str], w_words: list[str]) -> list[tuple[list[int], list[int]]]:
    """Best alignment of the two word lists: 1:1, 1:2 and 2:1 matches (a word one ear splits),
    plus gaps. Returns the matched groups as (koyal indices, whisper indices)."""
    n, m = len(k_words), len(w_words)
    INF = float("inf")
    cost = [[INF] * (m + 1) for _ in range(n + 1)]
    back: list[list[tuple | None]] = [[None] * (m + 1) for _ in range(n + 1)]
    cost[0][0] = 0.0
    for i in range(n + 1):
        for j in range(m + 1):
            c = cost[i][j]
            if c == INF:
                continue
            steps = []
            if i < n:
                steps.append((1, 0, GAP))
            if j < m:
                steps.append((0, 1, GAP))
            if i < n and j < m:
                steps.append((1, 1, 1 - similarity(k_words[i], w_words[j])))
            if i < n and j + 1 < m:
                steps.append((1, 2, 1 - similarity(k_words[i], w_words[j] + w_words[j + 1]) + 0.15))
            if i + 1 < n and j < m:
                steps.append((2, 1, 1 - similarity(k_words[i] + k_words[i + 1], w_words[j]) + 0.15))
            for di, dj, sc in steps:
                if c + sc < cost[i + di][j + dj]:
                    cost[i + di][j + dj] = c + sc
                    back[i + di][j + dj] = (i, j, di, dj)
    groups = []
    i, j = n, m
    while (i, j) != (0, 0):
        pi, pj, di, dj = back[i][j]
        if di and dj:
            groups.append((list(range(pi, i)), list(range(pj, j))))
        i, j = pi, pj
    return groups[::-1]


def agreement(koyal_text: str, whisper_text: str) -> float:
    """0..1: the share of Koyal's words that line up with a Whisper word sounding like it (either
    script). Near 1 when both heard the same sentence; low for a translation ("I didn't join voiceover
    for any more..." for "मैंने तो कभी अवार्ड के लिए जॉइन नहीं किया था...", real interviews 3 Dec)."""
    k_words, w_words = [t[1] for t in _split(koyal_text)], [t[1] for t in _split(whisper_text)]
    if not k_words or not w_words:
        return 0.0
    groups = align(k_words, w_words)
    agree = sum(len(ki) for ki, wi in groups
                if similarity("".join(k_words[i] for i in ki), "".join(w_words[j] for j in wi)) >= AGREE_MIN)
    return round(agree / len(k_words), 3)


def merge(koyal_text: str, whisper_text: str, take_min: float = TAKE_MIN) -> dict:
    """{text, swaps: [(koyal words, whisper words, similarity)]}: Koyal's text with each run of
    Koyal words replaced by the Whisper English word(s) lined up with it, when they sound alike."""
    kt, wt = _split(koyal_text), _split(whisper_text)
    k_words, w_words = [t[1] for t in kt], [t[1] for t in wt]
    if not k_words or not any(is_latin(w) for w in w_words):
        return {"text": koyal_text, "swaps": []}
    groups = align(k_words, w_words)
    # Both ears must have heard the same sentence: at least half of Koyal's words line up with a
    # Whisper word that sounds like it (either script). A translation ("Column, how many times do
    # you have?" for "कलम, कितना टाइम बचा") or an invented tail lines up with almost nothing.
    agree = sum(len(ki) for ki, wi in groups
                if similarity("".join(k_words[i] for i in ki), "".join(w_words[j] for j in wi)) >= AGREE_MIN)
    if agree < AGREE_SHARE * len(k_words):
        return {"text": koyal_text, "swaps": [], "agree": round(agree / len(k_words), 2)}
    new = list(kt)
    swaps = []
    for ki, wi in groups:
        ws = [w_words[j] for j in wi]
        ks = [k_words[i] for i in ki]
        if not all(is_latin(w) and not is_deva(w) for w in ws) or not all(is_deva(k) for k in ks):
            continue
        # Only a Koyal word that is not plain Hindi: English-looking ("फ़ोटोसिंथिस", "सनलाइट") or
        # unknown to the Hindi dictionary ("डाइगोक्साइड"). Whisper sometimes writes a whole line in
        # Latin ("Aram Ka Sapna", series test 3 Dec): Hindi words never become Latin.
        if not all(_not_plain_hindi(k) for k in ks):
            continue
        sim = similarity("".join(ks), "".join(ws))
        full = _full_similarity("".join(ks), "".join(ws))
        # a word split by one ear ("हार्ड अवेयर" / "hardware") must sound closer: "इट" is not "you it"
        if sim < take_min or full < (FULL_MIN if len(ki) == len(wi) == 1 else FULL_MIN_SPLIT):
            continue
        first, last = ki[0], ki[-1]
        new[first] = (kt[first][0], " ".join(ws), kt[last][2])
        for i in ki[1:]:
            new[i] = None
        swaps.append((" ".join(ks), " ".join(ws), sim))
    share = round(agree / len(k_words), 2)
    if not swaps:
        return {"text": koyal_text, "swaps": [], "agree": share}
    text = " ".join(pre + core + post for pre, core, post in (t for t in new if t is not None))
    return {"text": text, "swaps": swaps, "agree": share}
