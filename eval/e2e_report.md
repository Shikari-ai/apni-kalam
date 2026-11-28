# Apni Kalam: virtual student, end-to-end report

Run `dev`, 2026-11-28 17:29 (local time), ? s in all. App: `?`; container `?`; ear `None`, voices `None`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/dev/<scenario>/`.

**1/3 scenarios passed. 1/2 voice scenarios finished unaided** (only speech after Start).

## Summary

| Scenario | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Echo hits | Turn latency (median) | Retries | Console errors | Time |
|---|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | **no** | **no** | 13% / 32% | 13% | 1 | 3.0 s | 19 | 0 | 301.9 s |
| `c_english_commands` | **no** | yes | 0% / 0% | 0% | 0 | 2.7 s | 9 | 0 | 274.4 s |
| `z_logic_only` | yes | yes | - / - | - | - | - | 0 | 0 | 6.8 s |

## Why scenarios failed

- `a_hindi_clean`: Deadline: scenario steps exceeded 290 s; not finished unaided; lines per question {'1': 2, '2': 1, '3': 0} != expected {'1': 1, '2': 1, '3': 1}; finished by invigilator, expected student; step command next कलम, अगला सवाल failed; 1 echo hit(s): the app heard its own voice
- `c_english_commands`: step command read कलम, पढ़ के सुनाओ failed

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **1**: `a_hindi_clean` गरत है
- Replies understood as meant (yes/no reached the machine as yes/no): `a_hindi_clean` 4/18, `c_english_commands` 11/11
- Commands that never worked in their scenario (said / heard / parsed):
  - `a_hindi_clean` "कलम, अगला सवाल": heard ['कलम अगलां सबाल', 'कोलम लेक्स्ट्सबाल', 'कलम सवाल्दो'], parsed ['unknown', 'unknown', 'unknown']
  - `c_english_commands` "कलम, पढ़ के सुनाओ": heard ['Kanan Padke Sunao.', 'Callum, paired keys on L', 'Kellem, read answer.'], parsed [None, 'unknown', None]

## Scenarios in detail

### `a_hindi_clean`: Hindi paper, quiet room: practice, then 3 answers, every read-back 'sahi hai'

Passed: **no**. Finished unaided: **no** (finished by: invigilator). 301.9 s. Screens: [setup](e2e/dev/a_hindi_clean/setup.png), [exam](e2e/dev/a_hindi_clean/exam.png), [sheet](e2e/dev/a_hindi_clean/sheet.png).

Error: `Deadline: scenario steps exceeded 290 s`

Invigilator intervention by the harness: ['Deadline: scenario steps exceeded 290 s']

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्या शर्मा है."; practice command not recognised after 2 tries; skipped by the app |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संच्लेश़ में पूदे सूरच की रोशनी से अपना खाना बनाते हैं.']; 1 attempt(s), 0 galat |
| command | **no** | said "कलम, अगला सवाल" (+alts); heard ['कलम अगलां सबाल', 'कोलम लेक्स्ट्सबाल', 'कलम सवाल्दो']; parsed ['unknown', 'unknown', 'unknown'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव रिदै में चार कक्ष होती हैं']; 1 attempt(s), 0 galat |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगलां सबाल', 'कोलम नेक्स्ट सबाल']; parsed ['unknown', 'next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं"; heard ['वाश्पि करन्द से पानी बाप बनकर उपर जाता है, और बादल बनते है.']; 1 attempt(s), 0 galat |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संच्लेश़ में पूदे सूरच की रोशनी से अपना खाना बनाते हैं." (folded WER 8%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव रिदै में चार कक्ष होती हैं" (folded WER 0%)
- "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं" -> "वाश्पि करन्द से पानी बाप बनकर उपर जाता है, और बादल बनते है." (folded WER 25%, unsure words [1])

Sheet: lines per question {'1': 2, '2': 1, '3': 0} (NOT as expected); underlined lines 1 (consistent); SHA-256 head hash ok (`3c02251580b276a3...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: answer -> read-back median 3.0 s (max 3.4 s, n=4; VAD endpoint 1.3 s, server STT 1.6 s); reply -> next sound median 2.4 s. App speech: 30 clips, 94.3 s. Prompts: {'ask_reply': 10, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 5}. Earcons: {'listen': 31, 'saved': 3, 'error': 15, 'tick': 64}. Retries: 19.

Heard while she was silent: ['गरत है']

Commands: "कलम, मदद" -> "प्रालामु मुम्मदध"; "कलम, मदद करो" -> "खलम बदद करो"; "कलम, अगला सवाल" -> "कलम अगलां सबाल"; "कलम, नेक्स्ट सवाल" -> "कोलम लेक्स्ट्सबाल"; "कलम, सवाल दो" -> "कलम सवाल्दो"; "कलम, अगला सवाल" -> "कलम अगलां सबाल"; "कलम, नेक्स्ट सवाल" -> "कोलम नेक्स्ट सबाल"; "कलम, एग्ज़ाम ख़त्म" -> "कलम एक्जाम खट्म।"

Notes: ['Deadline: scenario steps exceeded 290 s']

### `c_english_commands`: English paper with Hinglish commands: padh ke sunao, last line hatao + confirm, agla sawaal, kitna time bacha

Passed: **no**. Finished unaided: **yes** (finished by: student). 274.4 s. Screens: [setup](e2e/dev/c_english_commands/setup.png), [exam](e2e/dev/c_english_commands/exam.png), [sheet](e2e/dev/c_english_commands/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Acharro."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat |
| command | **no** | said "कलम, पढ़ के सुनाओ" (+alts); heard ['Kanan Padke Sunao.', 'Callum, paired keys on L', 'Kellem, read answer.']; parsed [None, 'unknown', None] |
| command | yes | said "कलम, लास्ट लाइन हटाओ" (+alts); heard ['Column last line Hatao.']; parsed ['delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['Column next question.']; parsed ['next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| answer | yes | said "The three states of matter are solid, liquid and gas, for example ice, water and steam."; heard ['The three states of matter are solid, liquid and gas, for example ice, water and steam.']; 1 attempt(s), 0 galat |
| command | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['How much time is left for the pen?', 'Kellem, get the timebaka.', 'Callum, how much time left?']; parsed [None, None, 'time']; app said ['42 minutes left, including extra time.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (folded WER 0%)
- "The three states of matter are solid, liquid and gas, for example ice, water and steam." -> "The three states of matter are solid, liquid and gas, for example ice, water and steam." (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`39cfe8d40560b69e...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: answer -> read-back median 2.7 s (max 2.9 s, n=4; VAD endpoint 1.2 s, server STT 1.3 s); reply -> next sound median 2.3 s. App speech: 24 clips, 101.8 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1}. Earcons: {'listen': 25, 'saved': 3, 'error': 0, 'tick': 50}. Retries: 9.

Commands: "Kalam, help" -> "Callum, help."; "कलम, पढ़ के सुनाओ" -> "Kanan Padke Sunao."; "Kalam, padh ke sunao" -> "Callum, paired keys on L"; "Kalam, read answer" -> "Kellem, read answer."; "कलम, लास्ट लाइन हटाओ" -> "Column last line Hatao."; "कलम, अगला सवाल" -> "Column next question."; "कलम, कितना टाइम बचा" -> "How much time is left for the pen?"; "Kalam, kitna time bacha" -> "Kellem, get the timebaka."; "Kalam, how much time left" -> "Callum, how much time left?"; "Kalam, finish exam" -> "Callum, finish exam."

### `z_logic_only`: LOGIC-ONLY (no audio, not a voice test): drives core.js with kalamDebug.utter text events to check the flow and the sheet without the ear

Passed: **yes**. Finished unaided: **yes** (finished by: student). 6.8 s. Screens: [setup](e2e/dev/z_logic_only/setup.png), [exam](e2e/dev/z_logic_only/exam.png), [sheet](e2e/dev/z_logic_only/sheet.png).

Logic-only script: ok `प्रिया`, ok `सही है`, ok `कलम मदद`, ok `प्रकाश संश्लेषण में पौधे खाना बनाते हैं`, ok `सही है`, ok `यह दूसरी लाइन है`, ok `गलत`, ok `कलम पढ़ के सुनाओ`, ok `कलम अगला सवाल`, ok `चार कक्ष होते हैं`, ok `हाँ`, ok `कलम लास्ट लाइन हटाओ`, ok `हाँ`, ok `हृदय में चार कक्ष होते हैं`, ok `ठीक है`, ok `कलम आज बारिश हुई`, ok `नहीं`, ok `कलम कितना टाइम बचा`, ok `कलम एग्ज़ाम ख़त्म`, ok `हाँ`

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 1 (consistent); SHA-256 head hash ok (`5574baf17274f679...`); chain check True; click-to-hear n/a .

## Method

**Student.** Two female Piper voices that the app never uses: `hi_IN-priyamvada-medium` (Hindi) and
`en_US-lessac-medium` (English), from rhasspy/piper-voices, SHA-256 pinned (`tests/e2e/fetch_voices.py`).
Every utterance is a 16 kHz mono WAV with active speech at -20 dBFS RMS (`tests/e2e/make_clips.py`).
Speed variants use Piper's length_scale. Noise beds (60 s, -20 dBFS RMS): pink noise (1/f, FFT-shaped)
and babble (8 overlapping talkers saying unrelated Hindi and English sentences); `mix` = both at equal
power. In the browser the bed loops under the voice at gain -SNR dB, from before Start, so the app
calibrates in the noisy room.

**Microphone.** `tests/e2e/fake_mic.js` replaces `navigator.mediaDevices.getUserMedia` (Playwright init
script) with a track from a MediaStreamAudioDestinationNode the harness feeds. Everything after that is
the app's real pipeline: AudioWorklet resampler, energy VAD with calibrated floor, echo gate, WAV upload,
server faster-whisper. The room echo: every app node connected to an AudioContext destination is tapped
and fed back into the mic after 50 ms at -10 dB (a laptop speaker, no hardware echo cancellation: the
fake track has none). Chrome runs headless (`channel="chrome"`, fresh temporary profile, mic permission
granted, `--autoplay-policy=no-user-gesture-required`, `--mute-audio`).

**Policy.** The student reads `window.kalamDebug.state()` (read only) and the `#debug` panel's `mic=`
flag and speaks only when the app listens with the mic open, after a 0.5-2 s human delay (seeded).
She says "sahi hai" when the read-back is within folded WER 0.25 of what she said, otherwise
"galat" and says the sentence again (after the third galat she accepts "write it marked unsure").
A command the app writes as an answer, or a Kalam question she did not ask for, gets a "galat"/"nahi",
then she rephrases (each command step lists 1-3 phrasings). If the app does not understand her reply
it asks again and she uses her second phrasing ("गलत है" -> "नहीं, गलत है"). If nothing at all comes
back (dropped clip) she waits 3 s, then repeats. The only clicks are the invigilator's (setup form,
Start). If the exam cannot end by voice, the harness ends it like an invigilator (Esc, End exam) to get
the sheet; such a run is NOT "finished unaided". `kalamDebug.inject/utter` is used only in the
scenario labelled LOGIC-ONLY.

**WER.** `wer_folded` (headline): both texts transliterated to loose Latin (Devanagari -> Hunterian-style,
final schwa dropped), folded (kh->k, th->t, ph/f->f, aa->a, ee->i, oo->u, c/q->k, w->v, z->j, y->i,
doubled letters), then words match when equal or, for 4+ letters, within an edit distance of a quarter
of the longer word. So "Photosynthesis" = "फोटोसिंथेसिस" and पढ़/पड़ spelling variants are not errors.
`wer_strict`: same script, light normalisation only (case, punctuation, danda, nukta, chandrabindu).
`cer_folded`: character error rate of the folded text without spaces. Saved WER = saved lines vs the
sentence she said for that clip (lines matched by clip id). Raw WER = the ear's first transcript of
every answer attempt.

**Latency.** Turn latency = end of her answer clip -> first sample of the app's read-back
(AudioBufferSourceNode.start of the TTS buffer, hooked in the page). It includes the VAD's 1.5 s
end-of-speech wait ("endpoint"), the upload, Whisper ("server STT") and TTS. Reply latency = end of her
reply -> the next earcon or speech.

**Echo hits.** A transcript (2+ words) that matches (folded partial similarity >= 0.7) a prompt the app
spoke in the 45 s before her utterance (or before the request, for a clip she never said) and is not
what she said.

## Limits of this harness

- The student is synthetic (Piper TTS). Whisper hears clean TTS differently from a real voice, often
  worse on short Hindi words ("गलत" alone was heard as "बलत"/"तर्फ"/"गरत"). Numbers are for regression
  and for finding app bugs, not a claim about real students.
- The English-paper Hinglish commands are said by the Hindi voice (an Indian accent saying Hindi
  words); one student, two TTS voices.
- No real acoustics: the echo is a delayed, attenuated copy of the app's output; noise is mixed digitally;
  no AGC/noise-suppression/echo-cancellation (the fake track bypasses Chrome's audio processing).
- Chrome runs headless and muted; audio timing comes from Web Audio events, not a loudspeaker.
- The student judges read-backs from the app's text state (what the app will say), not by listening.
- One STT server is shared; scenarios run one after another. Another builder rebuilding the container
  mid-run makes a scenario fail with a connection error (it is retried once).
