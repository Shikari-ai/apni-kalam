"""server/asr.py all_n_words: "3 कोणों" goes back to "तीनों कोणों" when Koyal heard "तीनों" (maths papers)."""
import numpy as np

from server import asr

SPEECH = np.zeros(1600, np.float32)


def _koyal(monkeypatch, text, calls=None):
    def hear(speech, hotwords=None):
        if calls is not None:
            calls.append(1)
        return {"text": text}
    monkeypatch.setattr(asr._state, "koyal", True)
    monkeypatch.setattr(asr.koyal_ear, "hear", hear)


def test_digit_before_a_plural_word_goes_back_to_the_all_word(monkeypatch):
    _koyal(monkeypatch, "तीनों कोनों का योग एक सौ अस्सी डिग्री होता है")
    r = asr.all_n_words("3 कोणों का योग 180 डिग्री होता है।", SPEECH)
    assert r["text"] == "तीनों कोणों का योग 180 डिग्री होता है।"     # her other words as the maths ear wrote them
    assert r["swaps"] == [("3", "तीनों", "all_n")] and r["index"] == [0]


def test_digit_stays_when_koyal_heard_the_plain_number(monkeypatch):
    _koyal(monkeypatch, "तीन कोणों का योग एक सौ अस्सी डिग्री है")
    assert asr.all_n_words("3 कोणों का योग 180 डिग्री है।", SPEECH)["swaps"] == []
    # the "all" word before another word is not hers for this one
    _koyal(monkeypatch, "दोनों भुजाएँ और 2 कोण")
    assert asr.all_n_words("2 कोणों का योग", SPEECH)["swaps"] == []


def test_koyal_is_not_asked_about_maths_itself(monkeypatch):
    calls = []
    _koyal(monkeypatch, "तीनों", calls)
    for line in ["3 एक्स माइनस 5 बराबर 10।", "x² + 2x = 8", "144 का वर्गमूल 12 है।", "2 बटा 3", "4 कोष्ठक बंद"]:
        assert asr.all_n_words(line, SPEECH)["swaps"] == [], line
    assert calls == []


def test_no_koyal_no_change(monkeypatch):
    monkeypatch.setattr(asr._state, "koyal", False)
    assert asr.all_n_words("3 कोणों का योग", SPEECH)["swaps"] == []

    def broken(speech, hotwords=None):
        raise RuntimeError("worker died")
    monkeypatch.setattr(asr._state, "koyal", True)
    monkeypatch.setattr(asr.koyal_ear, "hear", broken)
    assert asr.all_n_words("3 कोणों का योग", SPEECH)["text"] == "3 कोणों का योग"


def test_all_word_without_its_nasal_mark_is_respelled(monkeypatch):
    calls = []
    _koyal(monkeypatch, "", calls)
    r = asr.all_n_words("तीनो भुजाओं का योग 12 सेंटीमीटर है।", SPEECH)
    assert r["text"] == "तीनों भुजाओं का योग 12 सेंटीमीटर है।"
    assert calls == []          # a spelling only: Koyal not needed
