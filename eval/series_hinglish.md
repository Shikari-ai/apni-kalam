# Hinglish at scale: the audio series as a test set (eval/series_hinglish.py)

Lines voiced one by one by Gemini TTS for the user's audio series, with their exact script text (5791 Hinglish and 2504 pure-Hindi lines of 4-30 words; a fixed random sample of 200 + 100). AI voices, not a human. Story narration and dialogue, not exam answers. The scripts write English words (and many names) in Latin; an ear may write them in either script: the scorer counts "sunlight" = "सनलाइट" (tests/e2e/textnorm.py cross_script_same).

| ear | set | lines | word for word | WER strict | WER folded | English words right | Hindi words right | median ms |
|---|---|---|---|---|---|---|---|---|
| koyal (sherpa, cpu) | hinglish | 200 | 77/200 (38%) | 22.1% | 9.6% | 397/521 (76.2%) | 2756/2931 (94.0%) | 421 |
| koyal (sherpa, cpu) | hindi | 100 | 59/100 (59%) | 9.8% | 8.6% | - | 1200/1301 (92.2%) | 329 |
| turbo-auto (cpu) | hinglish | 26 | 2/26 (8%) | 33.0% | 15.4% | 44/54 (81.5%) | 377/434 (86.9%) | 14737 |
| turbo-hi (cpu) | hinglish | 200 | 31/200 (16%) | 28.4% | 9.8% | 424/521 (81.4%) | 2757/2931 (94.1%) | 8831 |
| turbo-hi (cpu) | hindi | 100 | 28/100 (28%) | 19.6% | 9.4% | - | 1193/1301 (91.7%) | 6880 |
| Koyal + English words from turbo (3 Dec fix) | hinglish | 200 | 77/200 (38%) | 22.0% | 9.6% | 397/521 (76.2%) | 2756/2931 (94.0%) | 645 |
| Koyal + English words from turbo (3 Dec fix) | hindi | 100 | 57/100 (57%) | 11.2% | 8.0% | - | 1209/1301 (92.9%) | 340 |

The fix ran on 88 of 200 Hinglish and 12 of 100 pure-Hindi lines (an English-looking word in Koyal's text) and changed words in 3 Hinglish and 9 pure-Hindi lines. Its median wait above adds the turbo decode on this run's device (the server runs it only on a GPU).
