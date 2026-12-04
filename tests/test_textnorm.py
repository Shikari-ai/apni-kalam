"""The e2e scorer (tests/e2e/textnorm.py): an English acronym said letter by letter is the same word
in either script, as an examiner reading the sheet (or a student hearing the read-back) would judge.

Run from the repo root:  python -m pytest tests/test_textnorm.py -q
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "e2e"))
import textnorm as tn  # noqa: E402


def test_acronyms_in_either_script():
    for latin, deva in (("pH", "पीएच"), ("MS", "एमएस"), ("DNA", "डीएनए"), ("HIV", "एचआईवी"), ("TV", "टीवी")):
        assert tn.acronym_same(latin, deva), (latin, deva)
        assert tn.same_words(f"इसे {latin} कहते हैं", f"इसे {deva} कहते हैं"), (latin, deva)
    for latin, deva in (("pH", "पीएस"), ("MS", "एम"), ("MS", "एमएसई"), ("photosynthesis", "पीएच")):
        assert not tn.acronym_same(latin, deva), (latin, deva)


def test_real_voice_lines_that_were_sent_back():
    """s_real_voices_a (4 Dec): Koyal wrote the acronym the way it was said; the line is right."""
    assert tn.same_words("MS, बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है, जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं.",
                         "एमएस बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं।")
    # a different word is still different: "का" said as "को"
    assert not tn.same_words("आप लाल गोभी के जूस का इस्तेमाल करके", "आप लाल गोभी के जूस को इस्तेमाल करके")
