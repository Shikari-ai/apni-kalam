"""Text comparison for the virtual student: script-fair WER, CER and echo matching.

Why this exists: the student says a Hindi or Hinglish sentence; Whisper may write an
English word in Latin ("Photosynthesis") or in Devanagari ("फोटोसिंथेसिस"), and Hindi
words with small spelling variants (पढ़ / पड़, ख़त्म / खत्म). A plain WER counts all of
those as errors. So three numbers are reported:

  wer_strict   word error rate after light normalisation only (case, punctuation, danda,
               nukta, chandrabindu -> anusvara, Devanagari digits). Same script required.
  wer_folded   (the headline "WER") both sides are transliterated to a loose Latin form
               (Devanagari -> Hunterian-style Latin, final schwa dropped), then "folded":
               aspirates and doubled letters merged (kh->k, th->t, ph/f->f, aa->a, ee->i,
               oo->u, c/q->k, w->v, z->j, y->i). Two words then match when equal, or, for
               words of 4+ letters, when their character edit distance is at most a quarter
               of the longer word (at least 1) (so "karbon" = "karban", "fotosintesis" = "fotosinthesis").
  cer_folded   character error rate of the folded text with spaces removed, so word
               splits ("पढ़ के" vs "पढ़के") cost almost nothing.

Never used to change what the app saved: this is scoring only.
"""
from __future__ import annotations

import re
import unicodedata

# ---- light normalisation (same spirit as web/lang.js normalize) -----------------

_ZW = re.compile("[​-‍﻿]")


def normalize(s: str) -> str:
    s = unicodedata.normalize("NFD", str(s or ""))
    s = _ZW.sub("", s)
    s = s.replace("़", "")            # nukta
    s = s.replace("ँ", "ं")      # chandrabindu -> anusvara
    s = "".join(c for c in s if not (unicodedata.category(c) == "Mn" and c < "ऀ"))  # Latin accents
    s = "".join(chr(ord(c) - 0x0966 + 48) if "०" <= c <= "९" else c for c in s)
    s = unicodedata.normalize("NFC", s).lower()
    return s


def tokens(s: str) -> list[str]:
    s = normalize(s)
    s = re.sub(r"['’‘`´]", "", s)
    out = []
    for tok in re.split(r"[\s।॥]+", s):
        tok = "".join(c for c in tok if unicodedata.category(c)[0] in "LMN")
        if tok:
            out.append(tok)
    return out


# ---- Devanagari -> loose Latin ------------------------------------------------

_CONS = {
    "क": "k", "ख": "kh", "ग": "g", "घ": "gh", "ङ": "n", "च": "ch", "छ": "chh", "ज": "j", "झ": "jh",
    "ञ": "n", "ट": "t", "ठ": "th", "ड": "d", "ढ": "dh", "ण": "n", "त": "t", "थ": "th", "द": "d",
    "ध": "dh", "न": "n", "प": "p", "फ": "ph", "ब": "b", "भ": "bh", "म": "m", "य": "y", "र": "r",
    "ल": "l", "ळ": "l", "व": "v", "श": "sh", "ष": "sh", "स": "s", "ह": "h",
}
_VOW = {"अ": "a", "आ": "aa", "इ": "i", "ई": "ii", "उ": "u", "ऊ": "uu", "ऋ": "ri", "ए": "e", "ऐ": "ai",
        "ओ": "o", "औ": "au", "ऑ": "o", "ऍ": "e", "ऎ": "e", "ऒ": "o"}
_MATRA = {"ा": "aa", "ि": "i", "ी": "ii", "ु": "u", "ू": "uu", "ृ": "ri", "े": "e", "ै": "ai",
          "ो": "o", "ौ": "au", "ॉ": "o", "ॅ": "e", "ॆ": "e", "ॊ": "o"}
_VIRAMA = "्"
_SIGNS = {"ं": "n", "ः": "h", "ँ": "n"}


def deva_to_latin(word: str) -> str:
    """One word of Devanagari (already nukta-free) to Latin; Latin passes through."""
    out: list[str] = []
    chars = list(word)
    i = 0
    while i < len(chars):
        c = chars[i]
        if c in _CONS:
            out.append(_CONS[c])
            nxt = chars[i + 1] if i + 1 < len(chars) else ""
            if nxt in _MATRA:
                out.append(_MATRA[nxt])
                i += 2
                continue
            if nxt == _VIRAMA:
                i += 2
                continue
            # inherent schwa, dropped at the end of a word of 2+ letters
            if i + 1 < len(chars) or len(chars) == 1:
                out.append("a")
            i += 1
            continue
        if c in _VOW:
            out.append(_VOW[c])
        elif c in _SIGNS:
            out.append(_SIGNS[c])
        elif c in _MATRA:
            out.append(_MATRA[c])
        elif c == _VIRAMA:
            pass
        else:
            out.append(c)
        i += 1
    return "".join(out)


_FOLD_STEPS = [
    ("chh", "c"), ("ch", "c"), ("sh", "s"), ("kh", "k"), ("gh", "g"), ("jh", "j"), ("th", "t"),
    ("dh", "d"), ("ph", "f"), ("bh", "b"), ("rh", "r"),
    ("aa", "a"), ("ii", "i"), ("ee", "i"), ("uu", "u"), ("oo", "u"), ("au", "o"),
]


def fold(word: str) -> str:
    w = deva_to_latin(normalize(word))
    w = "".join(c for c in w if c.isalnum())
    for a, b in _FOLD_STEPS:
        w = w.replace(a, b)
    w = w.replace("x", "ks")
    w = w.translate(str.maketrans({"c": "k", "q": "k", "w": "v", "z": "j", "y": "i"}))
    w = re.sub(r"(.)\1+", r"\1", w)        # doubled letters
    return w


def folded_tokens(s: str) -> list[str]:
    return [f for f in (fold(t) for t in tokens(s)) if f]


# ---- word for word (the strict student and the "exact" counts) --------------------
# fold() above is for WER and is deliberately loose: it merges aspirates (थलचट = तलछट), vowel
# length (काम = कम) and, through fuzzy_equal, lets a quarter of a word's letters differ
# (वैवाहिक = विवाहित). None of that is "word for word". same_words() lets only these differ:
# spacing and punctuation, nukta, chandrabindu/anusvara, and spellings that sound the same
# (गये/गए, नयी/नई, हिन्दी/हिंदी, सम्बन्ध/संबंध, दुःख/दुख). An English word written in the other
# script ("internet" / "इंटरनेट") is matched on its folded form, since a read-back sounds the same.

_NASAL_CLUSTER = re.compile("[ङञणनम]्(?=[क-ह])")
_Y_VOWEL = re.compile("(?<=.)य([ेी])")
_VISARGA_MID = re.compile("ः(?=[क-ह])")


def spelling_key(token: str) -> str:
    """One normalized token with same-sounding spelling variants folded (Devanagari level)."""
    t = _NASAL_CLUSTER.sub("ं", token)
    t = _Y_VOWEL.sub(lambda m: "ए" if m.group(1) == "े" else "ई", t)
    return _VISARGA_MID.sub("", t)


def _is_latin(token: str) -> bool:
    return any("a" <= c <= "z" for c in token)


# ---- one English word in either script (3 Dec) ------------------------------------
# fold() reads Latin letters as Hindi sounds, so an English word and its usual Devanagari
# spelling often fold apart: "sunlight" (sunligt) / "सनलाइट" (sanalait), "gate" / "गेट",
# "garage" / "गैराज". Across scripts two words also count as the same when their CONSONANTS
# match (English spelling read as English, at most one consonant off for 5+ consonants): vowels
# are where the two scripts disagree. Written independently of server/hinglish.py (the code it
# judges). Its known false matches: words that differ only in vowels ("raid" / "रेड", "come" / "काम").
_EN_SPELL = [
    (r"igh", "i"), (r"(?:t|s)ion\b", "shan"), (r"ture\b", "char"), (r"dge", "j"), (r"(?<=[aeiou])ge\b", "j"),
    (r"ph", "f"), (r"ck", "k"), (r"qu", "kv"), (r"sch", "sk"), (r"wh", "v"), (r"x", "ks"),
    (r"c(?=[eiy])", "s"), (r"gh", "g"), (r"ew", "yu"), (r"[ao]w\b", "o"), (r"w(?![aeiou])", ""),
]
_EN_SPELL_RX = [(re.compile(a), b) for a, b in _EN_SPELL]


def consonants(token: str) -> str:
    """How a word sounds, consonants only: Devanagari through fold(), Latin read as English first.
    A first vowel is kept as "V" (इंटरनेट / internet = Vntrnt); h and doubled letters dropped."""
    t = normalize(token)
    if _is_latin(t):
        t = "".join(c for c in t if "a" <= c <= "z")
        for rx, rep in _EN_SPELL_RX:
            t = rx.sub(rep, t)
    f = fold(t)
    if not f:
        return ""
    head = "V" if f[0] in "aeiou" else f[0]
    body = "".join(c for c in f[1:] if c not in "aeiouh")
    return re.sub(r"(.)\1+", r"\1", head + body)


# English letter names as Hindi writes them: an acronym said letter by letter ("pH" -> "पीएच",
# "MS" -> "एमएस", "DNA" -> "डीएनए") is the same word read aloud (e2e s_real_voices_a, 4 Dec: the
# strict student sent back two correct lines for this). Several spellings per letter.
_LETTER_NAMES = {
    "a": ("ए",), "b": ("बी",), "c": ("सी",), "d": ("डी",), "e": ("ई",), "f": ("एफ",), "g": ("जी",),
    "h": ("एच", "ऐच", "एच्"), "i": ("आई",), "j": ("जे",), "k": ("के",), "l": ("एल",), "m": ("एम",),
    "n": ("एन",), "o": ("ओ",), "p": ("पी",), "q": ("क्यू",), "r": ("आर",), "s": ("एस",), "t": ("टी",),
    "u": ("यू",), "v": ("वी",), "w": ("डब्ल्यू", "डब्लू"), "x": ("एक्स",), "y": ("वाई",), "z": ("जेड", "ज़ेड", "ज़ी"),
}


def acronym_same(latin: str, deva: str) -> bool:
    """`latin` is 1-5 letters and `deva` spells exactly those letters' names, in order."""
    letters = re.sub(r"[^a-z]", "", normalize(latin))
    rest = re.sub(r"[^ऀ-ॿ]", "", normalize(deva))
    if not 1 <= len(letters) <= 5 or not rest:
        return False

    def walk(i: int, s: str) -> bool:
        if i == len(letters):
            return not s
        return any(s.startswith(n) and walk(i + 1, s[len(n):])
                   for n in {normalize(v) for v in _LETTER_NAMES[letters[i]]})
    return walk(0, rest)


def cross_script_same(x: str, y: str) -> bool:
    """x and y in different scripts (one Latin, one Devanagari) are the same word read aloud."""
    if _is_latin(x) == _is_latin(y):
        return False
    if acronym_same(*((x, y) if _is_latin(x) else (y, x))):
        return True
    a, b = consonants(x), consonants(y)
    if not a or not b:
        return False
    return a == b or (min(len(a), len(b)) >= 5 and char_ed(a, b) <= 1)


def _hindi_numbers() -> dict[str, int]:
    """Hindi number words 0-99, from the app's own table (web/math.js HI_ONES), plus spellings
    the ears write ("तिरेसठ")."""
    from pathlib import Path
    js = (Path(__file__).resolve().parents[2] / "web" / "math.js").read_text("utf-8")
    block = js[js.index("const HI_ONES = ["): js.index("];", js.index("const HI_ONES = ["))]
    table = {normalize(w): i for i, w in enumerate(re.findall(r"'([^']+)'", block))}
    for w, n in (("तिरेसठ", 63), ("पांच", 5), ("छः", 6), ("पन्द्रह", 15), ("पचीस", 25), ("अट्ठारह", 18)):
        table[normalize(w)] = n
    return table


_HI_NUM: dict[str, int] | None = None
_HI_SCALE = {"सौ": 100, "हजार": 1000, "लाख": 100000, "करोड": 10000000}


def number_words_to_digits(text: str) -> str:
    """Runs of Hindi number words as digits: "एक हजार नौ सौ तिरेसठ में" -> "1963 में", "उन्नीस सौ
    तिरेसठ" -> "1963", "बीस प्रतिशत" -> "20 प्रतिशत". Scoring only (the app writes what it heard)."""
    global _HI_NUM
    if _HI_NUM is None:
        _HI_NUM = _hindi_numbers()
    out, total, cur, run = [], 0, 0, False

    def flush():
        nonlocal total, cur, run
        if run:
            out.append(str(total + cur))
        total, cur, run = 0, 0, False
    for t in tokens(str(text or "").replace("%", " प्रतिशत ")):
        if t in _HI_NUM and (not run or cur % 100 == 0):
            cur += _HI_NUM[t]
            run = True
        elif t in _HI_SCALE and (run or t in ("सौ", "हजार")):     # "सौ" alone is 100
            run = True
            if _HI_SCALE[t] >= 1000:
                total += (cur or 1) * _HI_SCALE[t]
                cur = 0
            else:
                cur = (cur or 1) * _HI_SCALE[t]
        else:
            flush()
            out.append(t)
    flush()
    return " ".join(out)


def same_words(a: str, b: str) -> bool:
    """Are these the same words, as an examiner reading the answer sheet would judge? A number
    may be in digits or words on either side ("1963" / "एक हजार नौ सौ तिरेसठ", "20%" / "बीस प्रतिशत")."""
    def eq(x: str, y: str) -> bool:
        if spelling_key(x) == spelling_key(y):
            return True
        return _is_latin(x) != _is_latin(y) and (fuzzy_equal(fold(x), fold(y)) or cross_script_same(x, y))

    for x, y in ((a, b), (number_words_to_digits(a), number_words_to_digits(b))):
        tx, ty = tokens(x), tokens(y)
        if "".join(map(spelling_key, tx)) == "".join(map(spelling_key, ty)):
            return True                    # spacing aside ("चंद्र शेखर" = "चंद्रशेखर")
        if word_ed(tx, ty, eq) == 0:
            return True
    return False


# ---- edit distances -------------------------------------------------------------

def char_ed(a: str, b: str) -> int:
    if a == b:
        return 0
    if not a:
        return len(b)
    if not b:
        return len(a)
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return prev[-1]


def fuzzy_equal(a: str, b: str) -> bool:
    if a == b:
        return True
    n = max(len(a), len(b))
    if min(len(a), len(b)) < 4:
        return False
    return char_ed(a, b) <= max(1, n // 4)


def word_ed(ref: list[str], hyp: list[str], eq=lambda a, b: a == b) -> int:
    prev = list(range(len(hyp) + 1))
    for i, r in enumerate(ref, 1):
        cur = [i]
        for j, h in enumerate(hyp, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (0 if eq(r, h) else 1)))
        prev = cur
    return prev[-1]


def compare(ref: str, hyp: str) -> dict:
    """Error counts of one hypothesis against one reference (counts, so they can be summed)."""
    rt, ht = tokens(ref), tokens(hyp)
    rf, hf = folded_tokens(ref), folded_tokens(hyp)
    rc, hc = "".join(rf), "".join(hf)
    # (token, folded) pairs, so a word in the other script can also match on its consonants
    rp = [(t, f) for t, f in ((t, fold(t)) for t in rt) if f]
    hp = [(t, f) for t, f in ((t, fold(t)) for t in ht) if f]
    return {
        "ref_words": len(rt),
        "err_strict": word_ed(rt, ht),
        "ref_words_folded": len(rf),
        "err_folded": word_ed(rp, hp, lambda a, b: fuzzy_equal(a[1], b[1]) or cross_script_same(a[0], b[0])),
        "ref_chars": len(rc),
        "err_chars": char_ed(rc, hc),
    }


def rates(counts: list[dict]) -> dict:
    """Sum compare() results into wer_strict / wer_folded / cer_folded (None when empty)."""
    if not counts:
        return {"wer_strict": None, "wer_folded": None, "cer_folded": None, "n": 0}
    s = lambda k: sum(c[k] for c in counts)
    div = lambda a, b: round(a / b, 3) if b else None
    return {
        "wer_strict": div(s("err_strict"), s("ref_words")),
        "wer_folded": div(s("err_folded"), s("ref_words_folded")),
        "cer_folded": div(s("err_chars"), s("ref_chars")),
        "n": len(counts),
    }


def wer_folded(ref: str, hyp: str) -> float:
    c = compare(ref, hyp)
    return c["err_folded"] / max(1, c["ref_words_folded"])


# ---- echo matching --------------------------------------------------------------

def partial_similarity(needle: str, hay: str) -> float:
    """1 - (edit distance of `needle` against the best-matching substring of `hay`) / len(needle),
    on folded characters without spaces. 1.0 = needle appears inside hay."""
    a = "".join(folded_tokens(needle))
    b = "".join(folded_tokens(hay))
    if not a or not b:
        return 0.0
    prev = [0] * (len(b) + 1)               # free start anywhere in hay
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        prev = cur
    return max(0.0, 1 - min(prev) / len(a))  # free end anywhere


def similarity(a: str, b: str) -> float:
    fa, fb = "".join(folded_tokens(a)), "".join(folded_tokens(b))
    if not fa and not fb:
        return 1.0
    return max(0.0, 1 - char_ed(fa, fb) / max(len(fa), len(fb), 1))


if __name__ == "__main__":   # tiny self-check
    assert fold("फोटोसिंथेसिस") == fold("photosynthesis"), (fold("फोटोसिंथेसिस"), fold("photosynthesis"))
    assert compare("पढ़ के सुनाओ", "पड़ के सुनाओ")["err_folded"] == 0
    assert partial_similarity("सही है या गलत", "मैंने लिखा: कुछ। सही है या गलत?") > 0.9
    print("textnorm ok", fold("कार्बन डाइऑक्साइड"), fold("carbon dioxide"))
