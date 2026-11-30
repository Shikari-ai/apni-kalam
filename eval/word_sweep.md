# Word sweep: the Hindi ear on Hindi dictionary words (computer voices)

33209 words from Wiktionary's Hindi dictionary (random sample, fixed seed), each said by 3 offline Piper voices (pratham, priyamvada, rohan), 10 words to a clip, decoded by the app's GPU Hindi model (beam 5, no prompt).

| | Words | Share |
|---|---|---|
| Right with every voice | 13722 | 41.3% |
| A real problem (wrong with 2+ voices) | 12487 | 37.6% |
| Right, voice pratham | 21020 | 63.3% |
| Right, voice priyamvada | 16786 | 50.5% |
| Right, voice rohan | 21437 | 64.6% |

What the problem words became:

- near miss, a letter or two (मैक्रों -> मैक्रो): 5955 (17.9% of all words)
- a different word, or a compound split (पोंछना -> पूछना, छाननेवाले -> छाने वाले): 4465 (13.4% of all words)
- sound-alike spelling (nasal, vowel length, aspirate: पड़ने -> पढने): 1741 (5.2% of all words)
- dropped (not heard at all): 326 (1.0% of all words)

By part of speech (problem words / words):

- noun: 6299 / 16524 (38%)
- verb: 3769 / 9756 (39%)
- adj: 1287 / 4176 (31%)
- name: 836 / 1941 (43%)
- adv: 83 / 311 (27%)
- num: 91 / 157 (58%)
- pron: 36 / 150 (24%)
- intj: 34 / 60 (57%)
- det: 9 / 42 (21%)
- conj: 12 / 34 (35%)
- postp: 5 / 19 (26%)
- character: 15 / 15 (100%)
- particle: 4 / 11 (36%)
- prep: 3 / 8 (38%)
- suffix: 2 / 3 (67%)
- phrase: 2 / 2 (100%)

Most common confusions (dictionary word -> what came back):

- चूमें -> चुमे
- सींव -> सेंगो
- छाननेवाले -> छाने
- मैक्रों -> मैक्रो
- ब्यान -> बयान
- लुढ़केंगी -> लडकेंगी
- फुदकूँगी -> फुदकोंगी
- खलबली -> खलबडी
- नौजवानो -> नौजवानों
- वैलेटा -> बैलेटा
- खेना -> खीना
- पड़ने -> पढने
- अफ़्सरानों -> अफसरानो
- झुकाओ -> झुकाव
- पोंछना -> पहुंचना
- मारनेवालीं -> मरने
- हिल्सा -> हिलसा
- फेंटियेगा -> फेंटेगा
- पौरोहित्य -> परोहित्य
- पीरोज़ा -> पिरोजा
- पकड़वाऊँगा -> पकडाऊंगा
- हालातो -> हालातों
- मर्यादाओं -> मर्यादा
- उलझाइयो -> उलझायों
- मुक्कों -> उलझाइयों
- लुभाओ -> लुभाव
- कचड़ा -> कचरा
- निपटीं -> निपटी
- आसमाँ -> आसमा
- चिपकनीं -> चिपकनी
- अठन्नी -> अठनी
- मुंदरी -> मुंद्री
- बारहवाँ -> 12वां
- मराऊँगा -> बनाऊंगा
- औलाद -> औलान
- क्रय -> घूम
- नापती -> नापति
- ऊख -> चाटोगी
- चाटोगी -> कटने
- कटनेवाला -> वाला

Limits: computer voices, single words in a list (no sentence context; an answer has context), so this shows which words the ear confuses, not how a real student sounds. Wiktionary data: CC BY-SA (kaikki.org).
