"""Words of the question paper and of the school subjects, spelled the paper's way.

A human scribe who hears "कोनों" in an answer about a triangle's angles writes "कोणों", the
question's word: the two sound the same. This module does that for a Hindi answer, using what the
app sends with it as the hint (the teacher's key words and the current question), plus a fixed list
of English subject words (server/subject_words.txt). It only ever respells a word she said; it never
adds, drops or reorders words.

    1. Same sound as a question word, other spelling ("कोनों" -> "कोणों", "जरूरत" -> "ज़रूरत"):
       the question's spelling. Only for words of 4+ sounds ("कि" / "की" are never touched).
    2. "3 कोणों" where the question says "तीनों कोणों": the question's number word. The ears write
       digits for number words, and the strict student said "galat" to "3 कोणों" for "तीनों कोणों"
       in every r_maths_paper run, the submitted version included (3 Dec).
    3. A word that is not plain Hindi (unknown to the dictionary, or English-looking) and sounds
       like an English word of the hint: that word ("फ़ोटोसिनथेसिस" -> "Photosynthesis"). On a GPU the
       English-words merge (server/hinglish.py) usually did this already; on a CPU it is the only
       way the paper's spelling gets in. Also for a word the dictionary knows when it sounds like the
       subject list's spelling of an English word of the hint ("फोटोसिंथेसिस" -> "Photosynthesis":
       Koyal writes that spelling once it is a hotword, see hotwords()).
    4. A word that is not plain Hindi and sounds like a subject word's usual Devanagari spelling:
       that spelling ("डाइवोक्साइड" -> "डाइऑक्साइड"; both ears misheard "dioxide", e2e b_ 3 Dec).

Thresholds: 1 and 2 need the same sound key (hinglish.sound_key); 3 needs similarity >= 0.8 and
>= 0.7 on the whole sound; 4 needs >= 0.8 on both, and a word of 5+ sounds.
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from . import hinglish

SUBJECT_FILE = Path(__file__).with_name("subject_words.txt")

MIN_KEY = 4            # rule 1: shorter words are never respelled
LATIN_MIN = hinglish.PAPER_MIN   # rule 3
LATIN_FULL_MIN = 0.7
SUBJECT_MIN = 0.8      # rule 4
SUBJECT_FULL_MIN = 0.8
SUBJECT_MIN_KEY = 5

# Hindi number words, the "all N" forms included ("तीनों" = all three)
NUM_VALUE = {
    "एक": 1, "दो": 2, "दोनों": 2, "तीन": 3, "तीनों": 3, "चार": 4, "चारों": 4, "पाँच": 5, "पांच": 5,
    "पाँचों": 5, "पांचों": 5, "छह": 6, "छः": 6, "छहों": 6, "सात": 7, "सातों": 7, "आठ": 8, "आठों": 8,
    "नौ": 9, "दस": 10, "दसों": 10,
}


@lru_cache(maxsize=1)
def subject_words() -> tuple[tuple[str, str, str], ...]:
    """(english, devanagari, sound key of the devanagari) from subject_words.txt."""
    out = []
    try:
        lines = SUBJECT_FILE.read_text("utf-8").splitlines()
    except OSError:
        return ()
    for line in lines:
        line = line.strip()
        if not line or line.startswith("#") or "|" not in line:
            continue
        en, deva = (p.strip() for p in line.split("|", 1))
        if en and deva:
            out.append((en, deva, hinglish.sound_key(deva)))
    return tuple(out)


def _best(word: str, candidates, min_sim: float, min_full: float) -> str | None:
    best, best_sim = None, 0.0
    for c in candidates:
        sim = hinglish.similarity(word, c)
        if sim >= min_sim and hinglish._full_similarity(word, c) >= min_full and sim > best_sim:
            best, best_sim = c, sim
    return best


def _subject(word: str, key: str) -> str | None:
    """Rule 4's pick for a word that is not plain Hindi, or None. Never when the word already is a
    subject word as said ("प्रोटॉन" stays, not the nearest other one, "प्रोटीन"; FLEURS 3 Dec), or a
    plural / longer form of one ("कंप्यूटर्स" stays: only the spelling may change, not the word)."""
    entries = subject_words()
    same = [deva for _, deva, dk in entries if dk == key]
    if same:
        # it sounds exactly like a subject word: that word's usual spelling ("केल्सियम" -> "कैल्शियम":
        # FLEURS real voices, 5 Dec, needed two voice fixes for it), never another subject word
        return same[0] if same[0] != word else None
    best = _best(word, [deva for _, deva, _ in entries], SUBJECT_MIN, SUBJECT_FULL_MIN)
    if best is None:
        return None
    bk = hinglish.sound_key(best)
    if key.startswith(bk) or (key.endswith("s") and not bk.endswith("s")):
        return None
    return best


def fix(text: str, hint: str | None = None, subjects: bool = True) -> dict:
    """-> {"text": respelled text, "swaps": [(old, new, rule)], "index": [token index per swap]}."""
    toks = hinglish._split(text)
    if not toks:
        return {"text": text, "swaps": [], "index": []}
    q = [w for _, w, _ in hinglish._split(hint or "")]
    q_deva: dict[str, str] = {}
    for w in q:
        if hinglish.is_deva(w):
            k = hinglish.sound_key(w)
            if len(k) >= MIN_KEY:
                q_deva.setdefault(k, w)
    q_latin = sorted({w for w in q if hinglish.is_latin(w) and not hinglish.is_deva(w) and len(w) >= 4})
    # the paper's English subject words by the sound of their usual Devanagari spelling: Koyal, given
    # that spelling as a hotword (hotwords below), writes "फोटोसिंथेसिस", which the dictionary knows,
    # so rule 3 alone would leave it in Devanagari under a paper that says "Photosynthesis" (e2e
    # b_hinglish_galat, 6 Dec)
    subj = {en.lower(): deva for en, deva, _ in subject_words()} if subjects else {}
    q_sub = {hinglish.sound_key(subj[w.lower()]): w for w in q_latin if w.lower() in subj}
    words = [w for _, w, _ in toks]
    swaps: list[tuple[str, str, str]] = []
    index: list[int] = []

    for i, w in enumerate(words):
        if not hinglish.is_deva(w):
            continue
        k = hinglish.sound_key(w)
        new, rule = None, ""
        if len(k) >= MIN_KEY and k in q_deva and q_deva[k] != w:
            new, rule = q_deva[k], "paper"
        elif len(k) >= MIN_KEY and k in q_sub:
            new, rule = q_sub[k], "paper"
        elif hinglish._not_plain_hindi(w):
            if q_latin:
                new = _best(w, q_latin, LATIN_MIN, LATIN_FULL_MIN)
                rule = "paper"
            if new is None and subjects and len(k) >= SUBJECT_MIN_KEY:
                new, rule = _subject(w, k), "subject"
        if new and new != w:
            swaps.append((w, new, rule))
            index.append(i)
            words[i] = new

    # "3 कोणों" where the question says "तीनों कोणों": the question's number word
    for i in range(len(words) - 1):
        if not words[i].isdigit():
            continue
        n, nk = int(words[i]), hinglish.sound_key(words[i + 1])
        for j in range(len(q) - 1):
            if NUM_VALUE.get(q[j]) == n and hinglish.sound_key(q[j + 1]) == nk:
                swaps.append((words[i], q[j], "paper_number"))
                index.append(i)
                words[i] = q[j]
                break

    if not swaps:
        return {"text": text, "swaps": [], "index": []}
    out = " ".join(pre + w + post for (pre, _, post), w in zip(toks, words))
    return {"text": out, "swaps": swaps, "index": index}


# Words of a question that are not worth listening for: Hindi grammar words (langroute.HI_FUNCTION)
# and the words questions are made of.
QUESTION_WORDS = {
    "क्या", "क्यों", "कौन", "कौनसा", "कौनसी", "कौनसे", "कैसे", "कैसा", "कैसी", "कहाँ", "कहां", "कब", "कितना", "कितनी",
    "कितने", "किस", "किसे", "किसको", "किसका", "किसकी", "किसके", "किन", "किन्हीं", "बताइए", "बताइये", "बताओ", "लिखिए",
    "लिखिये", "लिखो", "समझाइए", "समझाइये", "कीजिए", "कीजिये", "दीजिए", "दीजिये", "उत्तर", "प्रश्न", "सवाल", "नाम",
    "उदाहरण", "अंतर", "वर्णन", "परिभाषा", "स्पष्ट", "संक्षेप", "दो", "तीन", "चार", "पाँच", "पांच", "एक", "अथवा", "या",
}
HOTWORDS_MAX = 40


def hotwords(hint: str | None, limit: int = HOTWORDS_MAX) -> list[str]:
    """The words of the paper Koyal listens for (server/koyal_sherpa.py HOTWORDS): the hint's (key
    words, then the question) Devanagari words of 2+ sounds that are not grammar or question words,
    and for an English word of the hint that is a subject word, its usual Devanagari spelling
    ("Photosynthesis" -> "फोटोसिंथेसिस": Koyal writes Devanagari only; rule 3 / the English-words merge
    put the paper's English back)."""
    from . import langroute, lexicon

    skip = langroute.HI_FUNCTION | {lexicon.norm(w) for w in QUESTION_WORDS}
    subj = {en.lower(): deva for en, deva, _ in subject_words()}
    out: list[str] = []
    for _, w, _ in hinglish._split(hint or ""):
        w = w.strip("।॥")
        if hinglish.is_deva(w):
            word = w if lexicon.norm(w) not in skip and len(hinglish.sound_key(w)) >= 2 else None
        elif hinglish.is_latin(w):
            word = subj.get(w.lower())
        else:
            word = None
        if word and word not in out:
            out.append(word)
            if len(out) >= limit:
                break
    return out


def respell_words(words: list[dict], text_before: str, result: dict) -> list[dict]:
    """The same swaps in the word list the client gets (word timings, confidences), when it has one
    entry per token of the text; otherwise the list is left as it was."""
    if not result.get("swaps") or not words:
        return words
    toks = hinglish._split(text_before)
    if len(toks) != len(words):
        return words
    out = [dict(w) for w in words]
    for (old, new, _), i in zip(result["swaps"], result["index"]):
        w = str(out[i].get("w", ""))
        out[i]["w"] = w.replace(old, new, 1) if old in w else new
    return out
