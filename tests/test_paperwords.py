"""server/paperwords.py: the paper's / subject spelling of a word that sounds the same."""
from server import paperwords as pw

Q_ANGLES = "एक त्रिभुज के तीनों कोणों का योग कितना होता है?"
Q_PHOTO = "Photosynthesis के लिए पौधों को किन चीज़ों की ज़रूरत होती है?"


def test_question_spelling_of_the_same_sound():
    r = pw.fix("तीनों कोनों का योग 180 डिग्री होता है।", Q_ANGLES)
    assert r["text"] == "तीनों कोणों का योग 180 डिग्री होता है।"
    assert r["swaps"] == [("कोनों", "कोणों", "paper")]


def test_digit_becomes_the_question_number_word():
    # the strict student said "galat" to this in every r_maths_paper run (3 Dec)
    assert pw.fix("3 कोणों का योग 180 डिग्री होता है।", Q_ANGLES)["text"] == "तीनों कोणों का योग 180 डिग्री होता है।"
    assert pw.fix("3 कोनों का योग 180 डिग्री होता है।", Q_ANGLES)["text"] == "तीनों कोणों का योग 180 डिग्री होता है।"


def test_digit_kept_without_the_question_phrase():
    r = pw.fix("मानव हृदय में, 4 कक्ष होते हैं।", "मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।")
    assert r["swaps"] == [] and r["text"] == "मानव हृदय में, 4 कक्ष होते हैं।"
    # a different number than the question's: hers stays
    assert pw.fix("2 कोणों का योग", Q_ANGLES)["swaps"] == []


def test_english_word_of_the_question():
    r = pw.fix("फ़ोटोसिनथेसिस के लिए, पौधों को सिर्फ़ पानी चाहिए।", Q_PHOTO)
    assert r["text"] == "Photosynthesis के लिए, पौधों को सिर्फ़ पानी चाहिए।"
    # the subject list's own spelling (Koyal's hotword), which the dictionary knows: still the
    # paper's English (e2e b_hinglish_galat, 6 Dec)
    r = pw.fix("फोटोसिंथेसिस के लिए, पौधों को सिर्फ़ पानी चाहिए।", Q_PHOTO)
    assert r["text"] == "Photosynthesis के लिए, पौधों को सिर्फ़ पानी चाहिए।"
    assert r["swaps"] == [("फोटोसिंथेसिस", "Photosynthesis", "paper")]
    # without the English word on the paper it stays Devanagari
    assert pw.fix("फोटोसिंथेसिस के लिए पानी चाहिए।", "पौधों को किन चीज़ों की ज़रूरत होती है?")["swaps"] == []


def test_subject_word_spelling():
    # both ears misheard "dioxide" (e2e b_hinglish_galat, 3 Dec)
    r = pw.fix("Photosynthesis के लिए पौधों को, सनलाइट पानी, और कार्बन, डाइवोक्साइड चाहिए।", Q_PHOTO)
    assert r["swaps"] == [("डाइवोक्साइड", "डाइऑक्साइड", "subject")]
    assert pw.fix("सेल का पावर हाउस माइट्रोकॉन्ड्रिया होता है।")["text"] == "सेल का पावर हाउस माइटोकॉन्ड्रिया होता है।"
    # the very same sound as a subject word, spelled otherwise: its usual spelling (FLEURS real
    # voices, 5 Dec: "केल्सियम" took two voice fixes); never another subject word
    r = pw.fix("केल्सियम और पोटैशियम जैसे तत्वों को धातु माना जाता है।")
    assert r["swaps"] == [("केल्सियम", "कैल्शियम", "subject")]
    assert pw.fix("कैल्शियम और प्रोटॉन")["swaps"] == []


def test_right_words_are_never_touched():
    # already a subject word: never the nearest other one ("प्रोटॉन" is not "प्रोटीन")
    assert pw.fix("कई प्रोटॉन और न्यूट्रॉन वाले एक नाभिक")["swaps"] == []
    # plurals stay plurals
    assert pw.fix("लाखों कंप्यूटर्स को कनेक्ट करता है")["swaps"] == []
    assert pw.fix("सॉफ्टवेयर वो प्रोग्राम्स हैं")["swaps"] == []
    # plain Hindi and short words: never
    plain = "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना खाना बनाते हैं।"
    assert pw.fix(plain, "प्रकाश संश्लेषण क्या है? पौधे कि की")["text"] == plain
    assert pw.fix("", Q_ANGLES)["text"] == ""


def test_word_list_follows_the_swaps():
    text = "3 कोनों का योग"
    words = [{"w": "3", "p": 0.9}, {"w": "कोनों", "p": 0.8}, {"w": "का", "p": 1.0}, {"w": "योग", "p": 1.0}]
    r = pw.fix(text, Q_ANGLES)
    out = pw.respell_words(words, text, r)
    assert [w["w"] for w in out] == ["तीनों", "कोणों", "का", "योग"]
    assert words[0]["w"] == "3"                     # the caller's list is not changed
    # a list that does not line up with the text is left as it was
    assert pw.respell_words(words[:2], text, r) == words[:2]


def test_subject_list_loads():
    entries = pw.subject_words()
    assert len(entries) > 100
    assert ("dioxide", "डाइऑक्साइड", entries[[e[0] for e in entries].index("dioxide")][2]) in entries
