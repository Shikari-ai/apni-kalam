"""The language router (server/langroute.py): pure decisions from fixed signal values, no models.

Words that need the Hindi dictionary are checked only when models/lexicon is installed."""
from __future__ import annotations

import pytest

from server import langroute, lexicon


@pytest.fixture(autouse=True)
def hinglish_mode(monkeypatch):
    """These tests check the text check itself, which decides alone in hinglish mode. The default
    mode (english) also asks the language ID; tests that need it set the mode themselves."""
    monkeypatch.setenv("ASR_LANG_ROUTER", "hinglish")


def test_default_mode_needs_the_language_id_to_leave(monkeypatch):
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    s = sig(8, eng=6, oov=3)                                   # Koyal's Devanagari of an English sentence
    assert langroute.decide(s)["lane"] == "koyal"              # no language ID: stays
    assert langroute.decide(s, lid(0.9, 0.08))["lane"] == "whisper"
    assert langroute.decide(s, lid(0.9, 0.08))["lang"] == "en"
    assert langroute.decide(s, lid(0.01, 0.9))["lane"] == "koyal"      # Hinglish: Whisper hears Hindi


def sig(n, eng=0, oov=0, dict_=True):
    return {"n": n, "eng": eng, "oov": oov, "dict": dict_, "share": oov / n if n else 0.0,
            "eng_share": eng / n if n else 0.0, "unknown": [], "english": []}


def lid(p_en, p_hi, p_ur=0.0):
    return {"p_en": p_en, "p_hi": p_hi, "p_ur": p_ur, "top": "en" if p_en > p_hi else "hi", "ms": 5}


def test_pure_hindi_stays_on_koyal():
    r = langroute.decide(sig(12))
    assert r["lane"] == "koyal" and r["why"] == "hindi" and r["lang"] == "hi"
    # a long news sentence with one English loan and a name or two stays: 1/20 English-looking
    assert langroute.decide(sig(20, eng=1, oov=3))["lane"] == "koyal"


def test_empty_text_stays():
    assert langroute.decide(sig(0)) == {"lane": "koyal", "why": "empty", "eng": 0, "oov": 0, "n": 0, "lang": "hi"}


def test_english_share_leaves():
    r = langroute.decide(sig(10, eng=2))                       # 2 of 10 English-looking: 0.20
    assert r["lane"] == "whisper" and r["why"] == "english_words" and r["lang"] == "hi"
    assert langroute.decide(sig(11, eng=2))["lane"] == "koyal"  # 0.18, nothing unknown: stays


def test_some_english_and_mangled_words_leave():
    # one English-looking word in 8 (0.125) leaves only when Koyal also wrote unknown words (0.125)
    assert langroute.decide(sig(8, eng=1, oov=1))["why"] == "english_and_unknown_words"
    assert langroute.decide(sig(8, eng=1, oov=0))["lane"] == "koyal"
    assert langroute.decide(sig(11, eng=1, oov=3))["lane"] == "koyal"   # 0.09 English-looking: below the line


def test_language_id_only_picks_the_lane_language():
    leaving = sig(6, eng=4)
    assert langroute.decide(leaving, lid(0.98, 0.01))["lang"] == "en"          # an English sentence
    assert langroute.decide(leaving, lid(0.02, 0.90, 0.08))["lang"] == "hi"    # Hinglish: Whisper calls it Hindi
    staying = sig(12)
    r = langroute.decide(staying, lid(0.99, 0.0))                              # never moves Hindi text by itself
    assert r["lane"] == "koyal" and "p_en" not in r
    assert langroute.needs_lid(langroute.decide(leaving)) and not langroute.needs_lid(langroute.decide(staying))


def test_english_mode_lets_only_english_answers_leave():
    leaving = sig(6, eng=4)
    first = langroute.decide(leaving, None, "english")           # text says "may leave": ask the language ID
    assert first["lane"] == "koyal" and langroute.needs_lid(first)
    r = langroute.decide(leaving, lid(0.02, 0.90, 0.08), "english")
    assert r["lane"] == "koyal" and r["why"] == "hinglish_kept" and not langroute.needs_lid(r)
    r = langroute.decide(leaving, lid(0.98, 0.01), "english")
    assert r["lane"] == "whisper" and r["lang"] == "en"
    assert langroute.decide(sig(12), None, "english")["lane"] == "koyal"


def test_whisper_ear_asks_the_language_id_when_no_hindi_grammar(monkeypatch):
    """Koyal not installed: vasista22 wrote "मां इस पास सेल" for "Mitochondria is the powerhouse of the
    cell." -- no English-looking word, but no Hindi grammar word either. Only the language ID lets it
    leave, in every mode; Koyal's text check is unchanged."""
    for how in ("english", "hinglish"):
        s = {**sig(4), "hi_grammar": 0}
        first = langroute.decide(s, None, how, ear="whisper")
        assert first["lane"] == "koyal" and first["why"] == "no_language_id" and langroute.needs_lid(first)
        r = langroute.decide(s, lid(0.97, 0.02), how, ear="whisper")
        assert r["lane"] == "whisper" and r["why"] == "no_hindi_grammar" and r["lang"] == "en"
        r = langroute.decide(s, lid(0.03, 0.9), how, ear="whisper")             # Hindi speech: stays
        assert r["lane"] == "koyal" and r["why"] == "hindi" and not langroute.needs_lid(r)
        assert langroute.decide(s, None, how)["why"] == "hindi"                  # Koyal: as before
    # a Hindi grammar word, or fewer than 3 words: the text decides alone, as for Koyal
    assert langroute.decide({**sig(4), "hi_grammar": 1}, None, "english", ear="whisper")["why"] == "hindi"
    assert langroute.decide({**sig(2), "hi_grammar": 0}, None, "english", ear="whisper")["why"] == "hindi"


def test_whisper_ear_text_already_in_english_stands():
    """turbo forced to Hindi on a CPU wrote "the CPU is the brain of the computer" (3 Dec): English
    already, no language ID, no second decode. Koyal never writes Latin, so its check is unchanged."""
    s = langroute.text_signal("the CPU is the brain of the computer")
    r = langroute.decide(s, None, "english", ear="whisper")
    assert r["lane"] == "koyal" and r["why"] == "already_english" and r["lang"] == "en"
    assert not langroute.needs_lid(r)
    assert langroute.decide(s, None, "english")["why"] != "already_english"
    # Devanagari with a Latin word or two is not "already English"
    s = langroute.text_signal("पौधे sunlight से खाना बनाते हैं")
    assert langroute.decide(s, None, "english", ear="whisper")["why"] != "already_english"


def test_whisper_ear_text_of_real_answers():
    """What the no-Koyal ears wrote on 3 Dec (vasista22 on a GPU, turbo forced to Hindi on a CPU)."""
    def go(text):
        return langroute.decide(langroute.text_signal(text), lid(0.95, 0.04), "english", ear="whisper")
    assert go("सीपीयू इस ब्रेन कंप्यूटर")["lane"] == "whisper"          # The CPU is the brain of the computer.
    assert go("स्पीड डिस्टेंस डिवाइडेड बाय टाइम")["lane"] == "whisper"
    assert go("मां इस पास सेल")["lane"] == "whisper"                    # needs the grammar rule
    # Hindi and Hinglish with grammar words never ask (the language ID above would say English)
    assert go("हिमालय इंडिया के नॉर्थ में है और यह बहुत ऊंचे माउंटेन है")["lane"] == "koyal"
    assert go("पौधे धूप से खाना बनाते हैं")["lane"] == "koyal"


def test_en_share_counts_urdu_as_hindi():
    assert langroute.en_share(lid(0.1, 0.45, 0.45)) == pytest.approx(0.1)
    assert langroute.en_share({"p_en": 0.0, "p_hi": 0.0, "p_ur": 0.0}) == 0.0


def test_without_dictionary_only_english_spelling_counts():
    # no lexicon installed: every word is "unknown", so that signal is ignored
    assert langroute.decide(sig(8, eng=1, oov=8, dict_=False))["lane"] == "koyal"
    assert langroute.decide(sig(8, eng=2, oov=8, dict_=False))["lane"] == "whisper"


@pytest.mark.parametrize("word", ["लॉ", "बॉयलिंग", "स्टेट", "स्पीड", "ट्रायंगल", "ब्लड", "ग्लोबल", "इक्वेशन",
                                  "वार्मिंग", "स्क्वेयर", "डेजर्ट", "कंप्यूटर्स", "लाइट", "डिवाइस", "कंप्यूटर",
                                  "कनेक्ट", "प्रेसिडेंट"])
def test_english_looking(word):
    assert langroute.english_looking(lexicon.norm(word))


@pytest.mark.parametrize("word", ["पानी", "भेंट", "लिंग", "स्पष्ट", "स्कंद", "ग्लानि", "आइए", "भाइयों", "क्यूं",
                                  "प्रकाश", "संश्लेषण", "ऑक्सीजन", "कार्बन", "डाइऑक्साइड", "वाष्पीकरण", "हंस"])
def test_hindi_words_do_not_look_english(word):
    assert not langroute.english_looking(lexicon.norm(word))


def test_text_signal_counts_function_words_and_skips_digits():
    s = langroute.text_signal("द सीपीयू इज़ द ब्रेन ऑफ़ द कंप्यूटर 100")
    assert s["n"] == 8 and s["eng"] >= 6                        # द ×3, इज़, ऑफ़, कंप्यूटर (and maybe more)
    assert langroute.decide(s)["lane"] == "whisper"


def test_hint_words_are_the_papers_own_terms():
    text = "पत्तियाँ क्लोरोफिल से सनलाइट लेती हैं"
    hint = "सनलाइट, क्लोरोफिल। पौधे भोजन कैसे बनाते हैं?"
    assert langroute.text_signal(text)["eng"] >= 1
    assert langroute.text_signal(text, hint)["eng"] == 0


def test_hyphenated_hindi_is_two_words():
    s = langroute.text_signal("साथ-साथ")
    assert s["n"] == 2


@pytest.mark.skipif(not lexicon.available(), reason="Hindi dictionary (models/lexicon) not installed")
def test_real_texts_with_the_dictionary():
    # Koyal's own hearing of eval clips (eval/langroute_eval.md)
    assert langroute.decide(langroute.text_signal("प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं।"))["lane"] == "koyal"
    assert langroute.decide(langroute.text_signal("इसमें ऑक्सीजन बाहर निकलती है।"))["lane"] == "koyal"
    assert langroute.decide(langroute.text_signal("केबोर्ड और माउस इनपुट डिवाइसेस हैं।"))["lane"] == "whisper"
    assert langroute.decide(langroute.text_signal("स्पीड को डिस्टेंस डिवाइडेड बाय टाइम से निकालते हैं।"))["lane"] == "whisper"


def test_switches(monkeypatch):
    monkeypatch.delenv("ASR_LANG_ROUTER", raising=False)
    monkeypatch.delenv("ASR_HINGLISH_MODEL", raising=False)
    assert langroute.enabled() and langroute.lane_name() == "answer" and langroute.mode() == "english"
    monkeypatch.setenv("ASR_LANG_ROUTER", "on")
    assert langroute.enabled() and langroute.mode() == "hinglish"
    monkeypatch.setenv("ASR_LANG_ROUTER", "hinglish")
    assert langroute.enabled() and langroute.mode() == "hinglish"
    monkeypatch.setenv("ASR_LANG_ROUTER", "off")
    monkeypatch.setenv("ASR_HINGLISH_MODEL", "hindi-large-v2-vasista22")
    assert not langroute.enabled() and langroute.lane_name() == "hindi-large-v2-vasista22"
