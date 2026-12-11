"""The language router ("the watcher") for answers on Hindi papers.

Koyal (server/koyal_ear.py) is fast and accurate on pure Hindi, but it only knows Devanagari
Hindi: an English word comes out as odd Devanagari ("photosynthesis" -> "फ़ोटोसिंथिस") and an
English sentence as Devanagari gibberish. So every Hindi-paper answer is heard by Koyal first,
and this module decides whether Koyal's text stands or the answer is decoded again by the
Whisper lane (the English-capable model the server already has loaded).

The paper's language stays the default: Koyal keeps the answer unless a signal says English
is in it. A wrong route can never silently save wrong text, because every line is read back
to her before it is saved.

Koyal not installed: a Whisper model forced to Hindi is the Hindi ear (the vasista22 Hindi model on
a GPU, the answer model on a CPU), and it writes an English sentence in Devanagari too ("सीपीयू इस
ब्रेन कंप्यूटर"; 3 Dec: 0 of 8 English answers stayed English). The same check runs on its text
(decide(ear="whisper"), which also asks the language ID when 3+ words hold no Hindi grammar word),
and the same lane decodes an English answer again.

Signals (measured in eval/langroute_eval.md, CPU):
  text   Koyal's own words, free (Koyal ran anyway):
           eng   English-looking words: English function words as Koyal spells them ("द",
                 "इज़", "ऑफ़"), or English spelling a Hindi word does not have (ऑ/ॉ, स्ट- ट्र- ब्ल-,
                 -शन -िंग -ेयर, a final -्स, the "ाइ" of लाइट, the "्यू" of कंप्यूटर), minus the
                 standard Hindi names of elements and compounds (ऑक्सीजन, कार्बन डाइऑक्साइड) and
                 minus the paper's own words (the hint the app sends: key words + question).
           oov   words the Hindi dictionary (server/lexicon.py) does not know: Koyal's mangled
                 English ("फ़ोटोसिंथिस") and also names and rare Hindi words.
         Leaves Koyal when eng/n >= 0.20, or when eng/n >= 0.10 and oov/n >= 0.10 (English words
         AND signs that Koyal mangled some). Tuned on half A of the test clips; half B held out.
  lid    Whisper language ID (detect_language) on her speech only (not a padded 30 s window):
         p(en) vs p(hi) + p(ur). It does NOT spot Hinglish (Whisper calls Hinglish speech Hindi:
         median p(en) 0.005); it runs only for an answer the text check flags, and with
         ASR_LANG_ROUTER=english it decides: only answers it hears as English leave.
  lane   the Whisper lane never forces a language: forced English TRANSLATES Hindi speech
         ("कलम, कितना टाइम बचा" -> "Column, how many times do you have?", 2 Dec). Whisper picks
         the language itself, and its text is kept only in lane_languages(); otherwise Koyal's
         text stands (asr.transcribe).
Not used: the unknown-word share alone (pure Hindi news reaches 0.14 with names), and the
language ID as a Hinglish detector (above).

decide() is a pure function of those numbers, unit tested in tests/test_langroute.py.

Settings (environment):
  ASR_LANG_ROUTER     english (default): only answers Whisper hears as English leave Koyal |
                      hinglish (or on): Hinglish and English answers leave Koyal | off: every
                      Hindi answer stays on Koyal, exactly as before (see mode())
  ASR_HINGLISH_WORDS  auto (default): an answer that stays on Koyal but has an English-looking
                      word gets its English words from the Whisper lane (server/hinglish.py), when
                      the lane runs on a GPU | on: also on a CPU (7-15 s) | off: Koyal's spelling
  ASR_HINGLISH_MODEL  the Whisper lane: answer (default: the answer model, turbo; no extra
                      memory) | hindi-large-v2-vasista22 (the old Whisper Hindi ear)
"""
from __future__ import annotations

import os
import re
import time

from . import lexicon

# ---- thresholds (tuned on half A of eval/clips/lang + FLEURS; half B held out) ---------------
ENG_LEAVE = float(os.environ.get("LANGROUTE_ENG", "0.20"))          # English-looking share: leaves
ENG_MIXED = float(os.environ.get("LANGROUTE_ENG_MIXED", "0.10"))    # ...or this much English-looking
OOV_MIXED = float(os.environ.get("LANGROUTE_OOV", "0.10"))          # ...with this much unknown to the dictionary
LID_EN = float(os.environ.get("LANGROUTE_LID_EN", "0.50"))          # p(en) share: the lane writes English
HI_GRAMMAR = float(os.environ.get("LANGROUTE_HI_GRAMMAR", "0.15"))  # Hindi grammar words: Hinglish, stays (english mode)
# A question written in English (Latin letters, the hint the app sends): its answer may hold Hindi-looking
# words without being Hinglish ("Apni Kalam"; Koyal hears English "he", "or", "has" as ही, और, है), so the
# Hinglish shortcut is skipped and the language ID decides (11 Dec rehearsal: an English answer to the demo
# paper's English question had 7 such words in 44 and stayed on Koyal, written in Devanagari).
EN_QUESTION_MIN_LATIN = 12
# ...and such an answer (Hindi grammar 15%+) leaves only when the language ID is this sure it is English: 403 clips
# under an English question, 11 Dec: the 42 the old rule kept scored p(en) <= 0.66 (two short, name-heavy Hinglish
# lines at 0.57 and 0.66 came out in Roman letters at the 0.50 line), every English answer 0.999+ (the rehearsal's too)
LID_EN_QUESTION = float(os.environ.get("LANGROUTE_LID_EN_QUESTION", "0.80"))
# A Whisper Hindi ear (Koyal not installed): this many words and not one Hindi grammar word -> ask the language ID
NOGRAM_MIN_WORDS = int(os.environ.get("LANGROUTE_NOGRAM_WORDS", "3"))
# ...and when that Whisper ear already wrote this share of the words in Latin letters, it is English already
LATIN_DONE = float(os.environ.get("LANGROUTE_LATIN_DONE", "0.6"))

# Whisper lane: ASR_HINGLISH_MODEL value -> the key the eval scores it by, and its model + language
LANE_EVAL_KEY = {"answer": "turbo-hi", "turbo": "turbo-hi", "hindi-large-v2-vasista22": "vasista22-hi",
                 "vasista22": "vasista22-hi"}
LANE_MODEL = {"turbo-hi": ("turbo-int8", "hi"), "turbo-en": ("turbo-int8", "en"),
              "vasista22-hi": ("hindi-large-v2-vasista22", "hi")}

_DEVA = re.compile(r"[ऀ-ॿ]")
_LATIN = re.compile(r"[A-Za-z]")


MODES = ("english", "hinglish", "off")


def mode() -> str:
    """ASR_LANG_ROUTER:
      english (default)  Hindi answers stay on Koyal; only answers Whisper hears as English leave
                         (to the English model). Hinglish stays on Koyal: on eval/langroute_eval.md
                         Koyal got more Hinglish words right (91%) than the Whisper lane (turbo 80%),
                         and this mode moved 0 of 448 pure-Hindi clips, against 8 for hinglish.
      hinglish (or on)   also answers whose text looks Hinglish leave Koyal (the Whisper lane)
      off                every Hindi answer stays on Koyal, exactly as before"""
    v = os.environ.get("ASR_LANG_ROUTER", "english").strip().lower()
    if v in ("off", "0", "false", "no"):
        return "off"
    return "hinglish" if v in ("hinglish", "on", "1", "true", "yes", "all") else "english"


def enabled() -> bool:
    return mode() != "off"


def lane_languages() -> tuple[str, ...]:
    """The languages the Whisper lane's text may be in. The lane never forces a language (forced
    English TRANSLATES Hindi speech: "कलम, कितना टाइम बचा" -> "Column, how many times do you
    have?"); Whisper picks it, and when it picks another one Koyal's text stands.
    english mode: English sentences only. hinglish mode: English, or Hindi with English words."""
    return ("en", "hi") if mode() == "hinglish" else ("en",)


def words_setting() -> str:
    """ASR_HINGLISH_WORDS: where the English words of a Hinglish answer that stays on Koyal come from.
      auto (default)  from the Whisper lane (server/hinglish.py merge), when that model runs on a GPU
                      (one extra turbo decode, ~0.3-0.5 s, only for answers with an English-looking
                      word); on a CPU that decode takes 7-15 s, so Koyal's spelling stands
      on              from the Whisper lane on any device
      off             Koyal's spelling ("फ़ोटोसिंथिस"), as before 3 Dec"""
    v = os.environ.get("ASR_HINGLISH_WORDS", "auto").strip().lower()
    if v in ("off", "0", "false", "no", "koyal"):
        return "off"
    return "on" if v in ("on", "1", "true", "yes", "whisper", "always") else "auto"


def words_max_s() -> float:
    """ASR_HINGLISH_WORDS_MAX_S (default 20): the longest answer the Whisper lane lends its English
    words to. Its decode grows with the answer (on the GPU 1.3-1.5 s for 15-21 s, 3 s for 28 s, 11 s
    for 99 s of FLEURS answers, 6 Dec); a longer answer keeps Koyal's spelling, as on a CPU,
    and the paper's words are still respelled (server/paperwords.py). 0 = no limit."""
    try:
        return float(os.environ.get("ASR_HINGLISH_WORDS_MAX_S", "20"))
    except ValueError:
        return 20.0


def words_sure() -> float:
    """ASR_HINGLISH_WORDS_SURE (default 0.97): when Koyal is at least this sure of every word that is
    not plain Hindi (route['odd_p'], english_confidence), the Whisper lane is not asked. Measured
    6 Dec on 1047 answers through the app (exam-style Hinglish, the audio series, FLEURS, real
    interviews): the check ran on 340 and changed 37; at 0.97 it runs on 259, and the 4 changes it
    no longer makes only wrote a word Koyal had right (p 0.99+) in English letters (ब्लू -> Blue,
    लाइफ -> life). Words wrong unchanged on every set; at 0.95 it would drop "speed ... time" from
    an exam answer. (A narrower search for the lane, beam 1, was 23% quicker but lost
    "photosynthesis ... dioxide" and "impairment": the beam stays 5.) 0 = always ask."""
    try:
        return float(os.environ.get("ASR_HINGLISH_WORDS_SURE", "0.97"))
    except ValueError:
        return 0.97


def merge_wanted(route: dict, lane_on_gpu: bool, paper_word: bool = False, seconds: float = 0.0) -> bool:
    """Should the Whisper lane lend its English words to this answer that stays on Koyal?
    Only when Koyal's text has an English-looking word (route['eng'], text_signal), or a word
    that sounds like an English word of the paper (paper_word: hinglish.paper_word_heard).
    Not for every unknown word: on real pure-Hindi speech (FLEURS) that doubled the extra decodes
    (27 -> 61 of 100 answers) and changed nothing. Not for an answer longer than words_max_s(),
    nor when Koyal is sure of every such word (words_sure), unless it sounds like the paper's."""
    s = words_setting()
    if s == "off" or (s == "auto" and not lane_on_gpu) or not enabled():
        return False
    if 0 < words_max_s() < seconds:
        return False
    sure, odd_p = words_sure(), route.get("odd_p")
    if not paper_word and 0 < sure <= 1 and odd_p is not None and odd_p >= sure:
        return False
    return route.get("lane") == "koyal" and route.get("why") not in ("empty", "may_be_command") \
        and (int(route.get("eng") or 0) >= 1 or paper_word)


def lane_name() -> str:
    """ASR_HINGLISH_MODEL: 'answer' (the turbo answer model) or a Whisper model name."""
    v = os.environ.get("ASR_HINGLISH_MODEL", "answer").strip()
    return v or "answer"


def config() -> dict:
    return {"eng_leave": ENG_LEAVE, "eng_mixed": ENG_MIXED, "oov_mixed": OOV_MIXED, "lid_en": LID_EN,
            "lane": lane_name(), "english_words": words_setting()}


# ---- how an English word looks when a Hindi-only ear writes it in Devanagari ----------------
# English function words as Koyal spells them (nukta removed by lexicon.norm): "द सीपीयू इज़ द
# ब्रेन ऑफ़ द कंप्यूटर". None of these is a Hindi word on its own.
EN_FUNCTION = {"द", "इज", "ऑफ", "एंड", "फ्रॉम", "हैज", "हैव", "दैन", "विच", "दैट", "दिस", "वॉज", "विद", "टु",
               "कैन", "विल", "नॉट", "दीज", "दोज"}
# Spelling that Hindi words do not have but English words written in Devanagari do:
_EN_SPELLING = [
    re.compile(r"[ऑॉऍॅ]"),                                   # the English "o" / "a" (लॉ, बॉडी, ऑर्बिट)
    re.compile(r"^स्[टक](?!ं)|^स्प[ीेोैॉ्]|^(?:ट्र|ड्र|ब्ल|ग्ल(?!ान)|प्ल|फ्ल|थ्र)"),  # स्टेट स्क्रीन स्पीड ट्रेन ब्लड ग्लोबल प्लांट
    re.compile(r"(?:[ेिुं]शन|[^ल]िंग|ेयर|र्ट|(?<!भ)ेंट|[कटडपमनलफ]्स|र्स|क्ट)$"),   # -tion -ing -are -rt -ent -s -ct
    re.compile(r"ाइ[क-मर-ह]"),                         # the English "i": लाइट टाइम डिवाइस (not आइए, भाइयों)
    re.compile(r"[गटडपफबमनलवस]्यू"),                        # the English "u": कंप्यूटर न्यूटन
]
# Standard Hindi names of elements and compounds (CSTT terminology keeps the international name):
# Hindi has no other word for them, so on their own they do not make an answer Hinglish.
HINDI_SCIENCE = {lexicon.norm(w) for w in (
    "ऑक्सीजन", "हाइड्रोजन", "नाइट्रोजन", "कार्बन", "डाइऑक्साइड", "ऑक्साइड", "मोनोऑक्साइड", "क्लोरीन", "सोडियम",
    "पोटैशियम", "कैल्शियम", "मैग्नीशियम", "क्लोराइड", "ग्लूकोज़", "क्लोरोफिल", "प्रोटीन", "विटामिन", "ओज़ोन",
    "हीलियम", "यूरेनियम", "एल्युमिनियम", "सल्फर", "फॉस्फोरस", "अमोनिया", "मीथेन")}


# Hindi grammar words (postpositions, auxiliaries, pronouns, conjunctions). A real English sentence
# that Koyal writes in Devanagari has none of them ("द हार्ट हैज़ 4 चैम्बर्स"); Hinglish is full of them
# ("मैंने तो कभी अवार्ड के लिए जॉइन नहीं किया था"). Whisper's language ID heard that Hinglish as English
# and the English lane TRANSLATED it (real interviews of blind women, 3 Dec): such answers stay on Koyal.
HI_FUNCTION = {lexicon.norm(w) for w in (
    "है", "हैं", "था", "थी", "थे", "हो", "के", "की", "का", "को", "में", "से", "ने", "पर", "और", "तो", "कि", "भी",
    "ही", "नहीं", "नही", "मैं", "मैंने", "मुझे", "मेरा", "मेरी", "मेरे", "हम", "हमें", "हमारा", "हमारी", "यह", "ये",
    "वो", "वह", "जो", "क्या", "लिए", "कर", "किया", "करना", "करते", "करती", "होता", "होती", "होते", "रहा", "रही",
    "रहे", "जाता", "जाती", "जाते", "गया", "गई", "गए", "कुछ", "बहुत", "अब", "जब", "तब", "फिर", "लेकिन", "क्योंकि",
    "उन्हें", "उनको", "उसके", "उसको", "उसकी", "आप", "आपको", "आपके", "हमने", "वाला", "वाली", "वाले", "सकते", "सकती",
    # verb forms and particles: "थोड़ी सी ग्रूमिंग दी जाए तो" was half translated with only "तो" counted (3 Dec);
    # not "सी" (also "sea", "C": "वॉटर इवेपोरेट्स फ़्रॉम द सी")
    "सा", "दी", "दिया", "दिए", "जाए", "जाये", "हुआ", "हुई", "हुए", "लगा", "लगी", "लगता", "बोलती", "बोलता",
    "थोड़ी", "थोड़ा", "मुझसे", "उनके", "उनकी", "इसके", "इसमें", "उसमें", "करके", "जाके", "होके", "अपनी", "अपना", "अपने")}


def english_looking(word: str) -> bool:
    """Does this (normalised) Devanagari word look like an English word written by a Hindi ear?"""
    if word in HINDI_SCIENCE:
        return False
    return any(rx.search(word) for rx in _EN_SPELLING)


def _words(text: str) -> list[str]:
    out = []
    for t in re.split(r"[\s\-‐–—/]+", str(text or "")):      # "साथ-साथ" is two Hindi words
        w = lexicon.norm(t)
        if w and not w.isdigit():
            out.append(w)
    return out


def text_signal(text: str, hint: str | None = None) -> dict:
    """Koyal's words and how English they look.

    n        words (digits not counted; one-letter words count only as English function words)
    oov      words the Hindi dictionary (server/lexicon.py) does not know
    eng      English-looking words: an English function word, or a word with English spelling
             (english_looking), or a Latin-letter word. A word that is also in `hint` (the
             question and the teacher's key words, which the app sends) is the paper's own term
             and is not counted.
    share    oov / n;  eng_share  eng / n
    """
    words = _words(text)
    hint_words = set(_words(hint)) if hint else set()
    eng, oov = [], []
    n = n_latin = 0
    hi_grammar = sum(w in HI_FUNCTION for w in words)
    for w in words:
        if w in EN_FUNCTION:
            eng.append(w)
            n += 1
            continue
        if len(w) < 2:
            continue
        n += 1
        latin = bool(_LATIN.search(w))
        n_latin += latin
        known = not latin and lexicon.known(w)
        if not known:
            oov.append(w)
        if w in hint_words:
            continue
        if latin or english_looking(w):
            eng.append(w)
    return {"n": n, "oov": len(oov), "eng": len(eng), "hi_grammar": hi_grammar, "latin": n_latin,
            "share": round(len(oov) / n, 3) if n else 0.0,
            "eng_share": round(len(eng) / n, 3) if n else 0.0, "dict": lexicon.available(),
            "unknown": oov[:12], "english": eng[:12]}


def english_confidence(words: list[dict], hint: str | None = None) -> tuple[float | None, float | None]:
    """Koyal's lowest word confidence (p) among its English-looking words, counted as text_signal
    counts them (a word of the hint is the paper's own term), and among all its words that are not
    plain Hindi (English-looking, or unknown to the Hindi dictionary). None where there is no such
    word, or no confidences."""
    hint_words = set(_words(hint)) if hint else set()
    eng_p = odd_p = None
    for d in words or ():
        p = d.get("p")
        w = lexicon.norm(str(d.get("w") or ""))
        if p is None or not w or w.isdigit() or w in hint_words:
            continue
        eng = w in EN_FUNCTION or (len(w) >= 2 and (bool(_LATIN.search(w)) or english_looking(w)))
        odd = eng or (len(w) >= 2 and lexicon.available() and not lexicon.known(w))
        if eng:
            eng_p = p if eng_p is None else min(eng_p, p)
        if odd:
            odd_p = p if odd_p is None else min(odd_p, p)
    return eng_p, odd_p


def english_question(hint: str | None) -> bool:
    """Is the question she is answering written in English? `hint` = what the app sends with an
    answer (web/app.js questionHint: the paper's key words, "। ", then the question). Only the question
    counts: the key words are the whole paper's, so Hindi ones would hide an English question and English
    ones would make a Hindi question look English (key words never hold "।": papers.clean_keywords splits
    on it). English = 12+ Latin letters, at least 3 for every Devanagari letter."""
    if not hint:
        return False
    q = hint.split("। ", 1)[-1]
    latin = len(re.findall(r"[A-Za-z]", q))
    deva = len(re.findall(r"[ऀ-ॿ]", q))
    return latin >= EN_QUESTION_MIN_LATIN and latin >= 3 * deva


def decide(sig: dict, lid: dict | None = None, how: str | None = None, ear: str = "koyal",
           english_question: bool = False) -> dict:
    """{lane: 'koyal'|'whisper', why, lang, eng, oov, n, p_en?, check_lid?}. Pure: no model, no clock.

    sig = text_signal(the Hindi ear's text). lid = detect(...) or None. how = 'hinglish' | 'english'
    (default: the ASR_LANG_ROUTER setting). The text decides which answers may leave; for those the
    language ID is asked (check_lid) and only picks the lane's language ('en' when Whisper hears
    English, else 'hi') -- or, with how='english', lets only English answers leave.
    ear = 'koyal' (default) or 'whisper': a Whisper model forced to Hindi is the Hindi ear (Koyal not
    installed). lane 'koyal' then means "the Hindi ear's text stands".
    english_question = the question is written in English (english_question()): Hindi grammar words do
    not keep the answer on Koyal; the language ID decides, and Hinglish it hears as Hindi still stays."""
    how = how or mode()
    n = sig["n"]
    base = {"eng": sig["eng"], "oov": sig["oov"], "n": n, "lang": "hi"}
    if not n:
        return {"lane": "koyal", "why": "empty", **base}
    if ear == "whisper" and sig.get("latin", 0) / n >= LATIN_DONE:
        # Whisper forced to Hindi often writes an English sentence in English anyway (turbo on a CPU:
        # 6 of 8, 3 Dec). It stands: a second decode only made her wait ~11 s longer on a CPU.
        return {"lane": "koyal", "why": "already_english", **{**base, "lang": "en"}}
    eng = sig["eng"] / n
    oov = sig["oov"] / n if sig.get("dict", True) else 0.0      # no dictionary installed: English spelling only
    if eng >= ENG_LEAVE:
        why = "english_words"
    elif eng >= ENG_MIXED and oov >= OOV_MIXED:
        why = "english_and_unknown_words"
    elif ear == "whisper" and n >= NOGRAM_MIN_WORDS and not sig.get("hi_grammar", 0):
        # A Whisper model forced to Hindi shortens an English sentence to a few Devanagari words that
        # look Hindi: "मां इस पास सेल" for "Mitochondria is the powerhouse of the cell." (vasista22,
        # 3 Dec: 8 of 30 English sentences had no English-looking word). Hindi answers of 3+ words
        # nearly always have a grammar word (0 of 418 FLEURS sentences, 2 of 300 Hinglish lines
        # without one). Only the language ID lets such an answer leave, in every mode.
        why = "no_hindi_grammar"
    else:
        return {"lane": "koyal", "why": "hindi", **base}
    # Hindi grammar: Hinglish, not an English sentence. The default (english) mode keeps it on Koyal
    # without asking the language ID, which heard such answers as English (real interviews, 3 Dec) --
    # except under a question written in English, where an English answer has Hindi-looking words too
    # ("अपनी कलम", and "he/or/has" heard as ही/और/है): there the language ID decides (Hinglish it hears
    # as Hindi still stays, only a sure English verdict (LID_EN_QUESTION) lets it leave, and asr.py's
    # lane_translated guard still rejects a translating lane).
    hi_share = sig.get("hi_grammar", 0) / n
    base["hi_grammar"] = sig.get("hi_grammar", 0)
    if english_question:
        base["en_question"] = True
    hinglish = how == "english" and hi_share >= HI_GRAMMAR      # the Hinglish shortcut would keep it
    if hinglish and not english_question:
        return {"lane": "koyal", "why": "hinglish_kept", **base}
    base["check_lid"] = True
    english = False
    if lid is not None:
        p_en = en_share(lid)
        base["p_en"] = round(p_en, 3)
        english = p_en >= (LID_EN_QUESTION if hinglish else LID_EN)
        if english:
            base["lang"] = "en"
    if (how == "english" or why == "no_hindi_grammar") and not english:
        if lid is None:
            return {"lane": "koyal", "why": "no_language_id", **base}
        return {"lane": "koyal", "why": "hindi" if why == "no_hindi_grammar" else "hinglish_kept", **base}
    return {"lane": "whisper", "why": why, **base}


def needs_lid(decision: dict) -> bool:
    """The language ID runs only for an answer the text says may leave Koyal."""
    return bool(decision.get("check_lid")) and "p_en" not in decision


def en_share(lid: dict) -> float:
    """p(en) / (p(en) + p(hi) + p(ur)): Whisper splits Hindi speech between hi and ur."""
    tot = lid.get("p_en", 0.0) + lid.get("p_hi", 0.0) + lid.get("p_ur", 0.0)
    return lid.get("p_en", 0.0) / tot if tot > 0 else 0.0


LID_MIN_FRAMES = 200          # 2 s: a shorter window is padded up to this


def detect(model, speech, window: str = "full") -> dict:
    """Whisper language ID on her speech: {p_hi, p_en, p_ur, top, ms, window}.

    window="full" (default) is faster-whisper's own detect_language: one 30 s window, her
    speech padded with silence, the way Whisper was trained.
    window="speech" encodes only her speech (at least 2 s): ~10x cheaper on a CPU and it agreed
    with the full window on 100/103 clean eval clips with Whisper small, BUT with turbo (the
    server's GPU model) it called 38 of 40 Hindi practice clips of the 2 Dec GPU exams English
    (p_en ~1.0; "कलम, कितना टाइम बचा" went to the English lane and came back "Column, how many
    times do you have?"). The full window on the same clips: 30/30 English sentences English,
    0/30 Hinglish and 0/30 synthetic Hindi. Kept only for experiments."""
    import numpy as np
    t0 = time.perf_counter()
    if window == "full":
        lang, _p, probs = model.detect_language(audio=speech)
        d = dict(probs)
    else:
        import ctranslate2
        feats = model.feature_extractor(np.asarray(speech, dtype=np.float32)[: 30 * 16000])
        feats = feats[:, :3000]
        if feats.shape[1] < LID_MIN_FRAMES:
            feats = np.pad(feats, ((0, 0), (0, LID_MIN_FRAMES - feats.shape[1])))
        enc = model.model.encode(ctranslate2.StorageView.from_array(np.ascontiguousarray(feats[None])), to_cpu=False)
        res = model.model.detect_language(enc)[0]
        d = {tok[2:-2]: float(p) for tok, p in res}
        lang = max(d, key=d.get)
    return {"p_hi": round(float(d.get("hi", 0.0)), 4), "p_en": round(float(d.get("en", 0.0)), 4),
            "p_ur": round(float(d.get("ur", 0.0)), 4), "top": lang, "ms": int((time.perf_counter() - t0) * 1000),
            "window": window}
