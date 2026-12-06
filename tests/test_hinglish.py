"""server/hinglish.py: Koyal's Hindi + the Whisper lane's English words (pure functions)."""
from server import hinglish as H
from server import langroute


def test_exam_answer_gets_english_words():
    # b_hinglish_galat, 2 Dec: Koyal's hearing vs turbo (language=hi) on the same answer
    k = "फ़ोटोसिंथिस के लिए पौधों को, सनलाइट पानी, और कार्बन, डाइगोक्साइड चाहिए।"
    w = "photosynthesis के लिए पौधों को sunlight पानी और carbon dioxide चाहिए"
    m = H.merge(k, w)
    # कार्बन is how Hindi writes carbon (a known word): it stays; the misspelled words are replaced
    assert m["text"] == "photosynthesis के लिए पौधों को, sunlight पानी, और कार्बन, dioxide चाहिए।"
    assert [s[1] for s in m["swaps"]] == ["photosynthesis", "sunlight", "dioxide"]


def test_hindi_words_stay_koyals():
    # turbo misspells the Hindi around the English words; those words are never taken
    k = "न्यूटन का थर्ड लॉव कहता है, कि हर एक्शन का बराबर और उल्टा रेगेक्शन होता है।"
    w = "Newton का third law कहता है कि हर action का बराबर और उर्टा reaction होता है"
    m = H.merge(k, w)
    assert m["text"] == "Newton का थर्ड law कहता है, कि हर एक्शन का बराबर और उल्टा reaction होता है।"


def test_word_that_does_not_sound_alike_is_not_taken():
    # Whisper misheard "red" as "RAID"-like words elsewhere; here it heard a different word
    m = H.merge("पानी का रंग नीला है।", "money का रंग नीला है")
    assert m["text"] == "पानी का रंग नीला है।" and m["swaps"] == []


def test_translation_is_never_used():
    # forced English translated Hindi speech (2 Dec); nothing of it may reach the sheet
    k = "उसने कितना टाइम लगाया, पता नहीं।"
    w = "I don't know how much time he took."
    m = H.merge(k, w)
    assert m["text"] == k and m["swaps"] == []


def test_pure_hindi_and_empty_unchanged():
    assert H.merge("मेरा नाम राम है।", "मेरा नाम राम है")["text"] == "मेरा नाम राम है।"
    assert H.merge("", "something")["text"] == ""
    assert H.merge("मेरा नाम राम है।", "")["text"] == "मेरा नाम राम है।"


def test_split_word_lines_up():
    m = H.merge("बिग मोको लगता है, वो लमेसा में है।", "Big Mo को लगता है, वो La Mesa में है")
    assert "La Mesa" in m["text"] and "को लगता" in m["text"]


def test_romanised_hindi_never_taken():
    # Whisper wrote a whole line in Latin (series test, 3 Dec): Hindi words stay Devanagari, and
    # a short word is not swapped for two ("इट" -> "you it")
    m = H.merge("फ्रॉम नो बडी टू किंग एपिसोड 17, आराम का सपना", "From Nobody to King Episode 17, Aram Ka Sapna")
    assert "आराम का सपना" in m["text"]
    m = H.merge("उसने कहा, वीडियो नो इट वॉज़ यू, इट वॉज यू।", "उसने कहा, we didn't know it was you, you it was you")
    assert "you it" not in m["text"]


def test_sound_key_and_similarity():
    assert H.sound_key("फ़ोन्स") == H.sound_key("phones") or H.similarity("फ़ोन्स", "phones") > 0.9
    assert H.similarity("सेल्सियस", "Celsius") >= H.TAKE_MIN
    assert H.similarity("पानी", "money") < H.TAKE_MIN


def test_merge_wanted(monkeypatch):
    route = {"lane": "koyal", "why": "hindi", "eng": 2}
    monkeypatch.setenv("ASR_LANG_ROUTER", "english")
    monkeypatch.setenv("ASR_HINGLISH_WORDS", "auto")
    assert langroute.merge_wanted(route, lane_on_gpu=True)
    assert not langroute.merge_wanted(route, lane_on_gpu=False)          # CPU: 7-15 s, not by default
    assert not langroute.merge_wanted({**route, "eng": 0}, True)         # no English-looking word
    assert not langroute.merge_wanted({**route, "why": "may_be_command"}, True)
    assert not langroute.merge_wanted({**route, "lane": "whisper"}, True)
    # a long answer keeps Koyal's spelling: the lane's decode grows with it (11 s for 99 s)
    assert langroute.merge_wanted(route, True, seconds=19.5)
    assert not langroute.merge_wanted(route, True, seconds=28.4)
    monkeypatch.setenv("ASR_HINGLISH_WORDS_MAX_S", "0")                  # 0 = no limit
    assert langroute.merge_wanted(route, True, seconds=98.8)
    monkeypatch.delenv("ASR_HINGLISH_WORDS_MAX_S")
    monkeypatch.setenv("ASR_HINGLISH_WORDS", "on")
    assert langroute.merge_wanted(route, lane_on_gpu=False)
    monkeypatch.setenv("ASR_HINGLISH_WORDS", "off")
    assert not langroute.merge_wanted(route, lane_on_gpu=True)
    monkeypatch.setenv("ASR_HINGLISH_WORDS", "auto")
    monkeypatch.setenv("ASR_LANG_ROUTER", "off")
    assert not langroute.merge_wanted(route, lane_on_gpu=True)


def test_no_check_when_koyal_is_sure_of_its_english_words(monkeypatch):
    """Koyal at least ASR_HINGLISH_WORDS_SURE sure of every word that is not plain Hindi: the lane
    could only write a word Koyal had right in English letters ("लाइफ" -> "life"), so it is not
    asked, unless the word sounds like the paper's English term."""
    monkeypatch.setenv("ASR_LANG_ROUTER", "english")
    monkeypatch.setenv("ASR_HINGLISH_WORDS", "auto")
    route = {"lane": "koyal", "why": "hindi", "eng": 1}
    assert langroute.merge_wanted({**route, "odd_p": 0.39}, True)          # "फ़ोटोसिंथिस" (garbled)
    assert langroute.merge_wanted({**route, "odd_p": 0.957}, True)         # "स्पीड ... टाइम"
    assert not langroute.merge_wanted({**route, "odd_p": 0.991}, True)     # "लाइफ"
    assert langroute.merge_wanted({**route, "odd_p": 0.991}, True, paper_word=True)
    assert langroute.merge_wanted({**route, "odd_p": None}, True)          # no confidences: as before
    monkeypatch.setenv("ASR_HINGLISH_WORDS_SURE", "0")                     # 0 = always ask
    assert langroute.merge_wanted({**route, "odd_p": 0.999}, True)


def test_english_confidence_reads_koyals_words():
    words = [{"w": "स्पीड", "p": 0.96}, {"w": "इज़", "p": 0.99}, {"w": "पानी", "p": 0.4},
             {"w": "टाइम।", "p": 0.91}, {"w": "3", "p": 0.2}]
    eng_p, odd_p = langroute.english_confidence(words)
    assert eng_p == 0.91 and odd_p <= 0.91                      # Hindi "पानी" and digits do not count
    assert langroute.english_confidence(words, hint="टाइम कितना है")[0] == 0.96   # the paper's own word
    assert langroute.english_confidence([{"w": "पानी", "p": 0.5}]) == (None, None) or \
        langroute.english_confidence([{"w": "पानी", "p": 0.5}])[0] is None
    assert langroute.english_confidence([]) == (None, None)


def test_paper_word_triggers_the_lane():
    q = "Photosynthesis के लिए पौधों को किन चीज़ों की ज़रूरत होती है?"
    assert H.paper_word_heard("फ़ोटोसिनथेसिस के लिए, पौधों को सिर्फ़ पानी चाहिए।", q)
    assert not H.paper_word_heard("पौधों को सिर्फ़ पानी चाहिए।", q)            # no such word
    assert not H.paper_word_heard("फ़ोटोसिनथेसिस के लिए पानी चाहिए।", None)   # no paper words sent
    route = {"lane": "koyal", "why": "hindi", "eng": 0}
    assert langroute.merge_wanted(route, lane_on_gpu=True, paper_word=True)
    assert not langroute.merge_wanted(route, lane_on_gpu=True, paper_word=False)


def test_koyal_text_ending_like_a_command_gets_the_command_check():
    from server import asr
    assert asr.koyal_may_be_command("वाला मूमादद")          # "कलम, मदद" (e2e r_, 3 Dec)
    assert asr.koyal_may_be_command("कलम अगला सवाल")
    assert not asr.koyal_may_be_command("यह एक बड़ा मुद्दा है")
    assert not asr.koyal_may_be_command("मानव हृदय में चार कक्ष होते हैं")
