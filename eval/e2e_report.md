# Apni Kalam: virtual student, end-to-end report

Run `try`, 2026-11-28 18:39 (local time), ? s in all. App: `?`; container `?`; ear `None`, voices `None`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/try/<scenario>/`.

**1/4 scenarios passed. 3/4 voice scenarios finished unaided** (only speech and the student's own Space key after Start; 3 in key mode, 1 in automatic mode).

## Summary

| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `e_long_pauses` | key | **no** | yes | 25% / 42% | 29% | 11/17 | 2/6 | - | 0 | 2.0 s | 17 | 337.5 s |
| `i_key_think_pause` | key | yes | yes | 6% / 12% | 6% | 3/3 | 2/2 | - | 0 | 3.0 s | 0 | 137.9 s |
| `j_voice_controls` | key (hands-free) | **no** | **no** | 50% / 62% | 66% | 8/14 | 1/4 | 5/29 | 2 | 2.8 s | 32 | 439.6 s |
| `k_auto_hindi` | auto | **no** | yes | 16% / 32% | 16% | 8/12 | 1/7 | - | 0 | 3.4 s | 16 | 231.1 s |

Turn latency: key mode from the "sent" chime, automatic mode from the end of her speech (see Method). Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.

## Why scenarios failed

- `e_long_pauses`: lines per question {'1': 3, '2': 0, '3': 0} != expected {'1': 2, '2': 1}; step command next कलम, अगला सवाल failed
- `j_voice_controls`: Deadline: scenario steps exceeded 420 s; not finished unaided; lines per question {'1': 1, '2': 0, '3': 0} != expected {'1': 1, '2': 1}; finished by invigilator, expected student; step answer प्रकाश संश्लेषण में पौधे सूरज failed; step command next कलम, अगला सवाल failed; 2 echo hit(s): the app heard its own voice; not exactly one saved line holding all parts of her paused answer: [([], ['प्रकाश संच्वेशर में पोदे सूरज की रोशनी लेती हैं'])]; voice turn controls that never worked: send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम अ भीजो'], ['कलम लेक दो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; think_resume said ['कलम, चलो', 'कलम, सुनो'] heard [['कलम चलू'], ['कणम सुनो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; send said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'] heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']]; the documented 'कलम, सुनो' never worked (2 tries, heard [['कणम सुनो'], ['कणम सुनो']]); the documented 'कलम, लिखो' never worked (7 tries, heard [['खलम लिको'], ['खलम लिको'], ['खलम लिको'], ['खलम लिको'], ['खलम लिको'], ['खलम लिको'], ['खलम लिको']]); a hands-free run pressed Space 7 time(s)
- `k_auto_hindi`: lines per question {'1': 2, '2': 0, '3': 0} != expected {'1': 1, '2': 1}; step command next कलम, अगला सवाल failed

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **2**: `j_voice_controls` कलम नेकस्ट सबाल कलम लिक हो, कलम भीजो, कलम लिक दो; `j_voice_controls` कलम सवाल दो कलम लिक हो कलम भीजो कलम लिक दो
- Replies understood as meant (yes/no reached the machine as yes/no): **30/46**: `e_long_pauses` 11/17, `i_key_think_pause` 3/3, `j_voice_controls` 8/14, `k_auto_hindi` 8/12
  - Misheard replies (said -> heard, times): "गलत है" -> "गरत है" x16
- Kalam commands understood as meant: **6/19** utterances.
- Commands parsed as a DIFFERENT command than she said (the app did the wrong thing): `e_long_pauses` "कलम, अगला सवाल" heard "कलम अग्लां सवाल" -> repeat_question (meant next)
- Spoken turn controls (Kalam ruko / suno / likho) that took effect: **5/29**: "कलम, रुको" heard ['कलम रुको'] ok; "कलम, सुनो" heard ['कणम सुनो'] NOT understood; "कलम, चलो" heard ['कलम चलो'] ok; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम अ भीजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, रुको" heard ['कलम रुको'] ok; "कलम, चलो" heard ['कलम चलो'] ok; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, रुको" heard ['कलम रुको'] ok; "कलम, चलो" heard ['कलम चलू'] NOT understood; "कलम, सुनो" heard ['कणम सुनो'] NOT understood; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood; "कलम, लिखो" heard ['खलम लिको'] NOT understood; "कलम, भेजो" heard ['कलम लगेजो'] NOT understood; "कलम, लिख दो" heard ['कलम लेक दो'] NOT understood
- Space presses: 19 holds, 2 taps; presses that did nothing: **0**
- Commands that never worked in their scenario (said / heard / parsed):
  - `e_long_pauses` "कलम, अगला सवाल": heard ['कलम अग्लां सवाल', 'कोलम लेक्स्ट सबाल', 'कलम सवाल्दो'], parsed ['repeat_question', 'unknown', 'unknown']
  - `j_voice_controls` "कलम, अगला सवाल": heard ['कलम अगला सबाल कलम लिक हो, कलम भीजो, कलम लिक दो', 'कलम नेकस्ट सबाल कलम लिक हो, कलम भीजो, कलम लिक दो', 'कलम सवाल दो कलम लिक हो कलम भीजो कलम लिक दो'], parsed ['unknown', 'unknown', 'unknown']
  - `k_auto_hindi` "कलम, अगला सवाल": heard ['कलम अगलां सबाल', 'कोलम लेक्स्ट सबाल', 'कलम सवाल्दो'], parsed ['unknown', 'unknown', 'unknown']

## One-key turns (key mode)

| Scenario | Holds / taps | Sent by key / voice | Think-pauses (key / voice) | 'Hold Space to send' reminders | Send -> read-back | Her last word -> read-back |
|---|---|---|---|---|---|---|
| `e_long_pauses` | 10 / 0 | 10 / 0 | 0 / 0 | 1 | 2.0 s | 3.5 s |
| `i_key_think_pause` | 2 / 2 | 2 / 0 | 1 / 0 | 0 | 3.0 s | 3.7 s |
| `j_voice_controls` | 7 / 0 | 7 / 0 | 0 / 3 | 0 | 2.8 s | 18.5 s |

- `e_long_pauses` waited 18000 ms before sending: app said ['भेजना हो तो स्पेस दबाकर रखिए।']; reminders 1; sent by itself: False.
- `i_key_think_pause` think-pause (key): 20182 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 20001 ms (running); command checks heard [].
- `i_key_think_pause` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश सन्ज्वेशर में पोदे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']
- `j_voice_controls` think-pause (voice): 8162 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 8001 ms (running); command checks heard [].
- `j_voice_controls` think-pause (voice): 4079 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 3750 ms (running); command checks heard [].
- `j_voice_controls` think-pause (voice): 4084 ms quiet; paused ok, resumed FAILED; stayed paused True; app spoke []; app log []; clock moved 4000 ms (running); command checks heard [].
- `j_voice_controls` answer in parts, question 1: lines with every part 0, lines with any part 1 (NOT ok): ['प्रकाश संच्वेशर में पोदे सूरज की रोशनी लेती हैं']

## Scenarios in detail

### `e_long_pauses`: Key mode pauses: 4-6 s of silence before answering (no prompt), 12 s silent while confirming (one re-ask), 18 s waiting to send (exactly one 'hold Space to send', never an auto-send)

Mode: key (app ran in key). Passed: **no**. Finished unaided: **yes** (finished by: student). 337.5 s. Screens: [setup](e2e/try/e_long_pauses/setup.png), [exam](e2e/try/e_long_pauses/exam.png), [sheet](e2e/try/e_long_pauses/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "काविया"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संच्लेश़ में पवदे सूरच की रोशनी से अपना खाना बनाते है.']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 5000 ms, app spoke: []; silent 12000 ms while confirming, app spoke: ['सही है या गलत?'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इस में अक्सिजन बाहर निकाती है', 'इस में अक्सिजन बाहर निकाती है.', 'इस में अक्सिजन बाहर निकाती है.']; 3 attempt(s), 6 galat; sent by ['key', 'key', 'key']; thinking pause 4000 ms, app spoke: []; waited 18000 ms to send, app spoke: ['भेजना हो तो स्पेस दबाकर रखिए।']; written marked unsure |
| command | **no** | said "कलम, अगला सवाल" (+alts); heard ['कलम अग्लां सवाल', 'कोलम लेक्स्ट सबाल', 'कलम सवाल्दो']; parsed ['repeat_question', 'unknown', 'unknown'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव रिदैं में चार कक्ष होती हैं']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 6000 ms, app spoke: [] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एक्जाम खट्म।', 'कलम एक्जाम खत्म करो']; parsed ['unknown', 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संच्लेश़ में पवदे सूरच की रोशनी से अपना खाना बनाते है." (folded WER 25%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इस में अक्सिजन बाहर निकाती है." (folded WER 40%, unsure words [0, 1, 2, 3, 4, 5], all marked unsure)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव रिदैं में चार कक्ष होती हैं" (folded WER 14%, unsure words [1])

Sheet: lines per question {'1': 3, '2': 0, '3': 0} (NOT as expected); underlined lines 2 (consistent); SHA-256 head hash ok (`e84fe0305920ee12...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply']].

Latency: sentence end (send) -> read-back median 2.0 s (max 2.6 s, n=6; her last word -> read-back 3.5 s; to the STT request 0.3 s, server STT 1.5 s); reply -> next sound median 1.9 s. App speech: 30 clips, 98.0 s. Prompts: {'ask_reply': 7, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 1, 'unknown_command': 3, 'send_reminder': 1, 'think_paused': 0}. Earcons: {'listen': 31, 'saved': 3, 'error': 7, 'tick': 59, 'sent': 10, 'hold': 10}. Turn events: {'turn_sent/key': 10, 'turn_reminder/silence': 1}. Keys: 10 holds (median 1204 ms), 0 taps. Retries: 17.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना ताई बचा" (time); "कलम, अगला सवाल" -> "कलम अग्लां सवाल" (repeat_question); "कलम, नेक्स्ट सवाल" -> "कोलम लेक्स्ट सबाल" (unknown); "कलम, सवाल दो" -> "कलम सवाल्दो" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "कलम एक्जाम खट्म।" (unknown); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एक्जाम खत्म करो" (finish)

### `i_key_think_pause`: Key mode think-pause: part 1, tap Space, 20 s of quiet in a low-noise room, tap, part 2, hold Space -> exactly ONE saved line with both parts, no prompt in the pause, clock running

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 137.9 s. Screens: [setup](e2e/try/i_key_think_pause/setup.png), [exam](e2e/try/i_key_think_pause/exam.png), [sheet](e2e/try/i_key_think_pause/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "अन्रिजी"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश सन्ज्वेशर में पोदे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एक्जाम खत्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश सन्ज्वेशर में पोदे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" (folded WER 6%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`920465813d236fb0...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 3.0 s (max 3.2 s, n=2; her last word -> read-back 3.7 s; to the STT request 0.8 s, server STT 1.8 s); reply -> next sound median 1.8 s. App speech: 10 clips, 48.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 15, 'sent': 2, 'hold': 4}. Turn events: {'think_paused/key': 1, 'think_resumed/key': 1, 'turn_sent/key': 2}. Keys: 2 holds (median 1204 ms), 2 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना ताई बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एक्जाम खत्म।" (finish)

### `j_voice_controls`: Hands-free key mode (Space never pressed): 'Kalam, ruko' pauses, 8 s of thinking, 'Kalam, suno' resumes, 'Kalam, likho' sends every answer and command

Mode: key (hands-free) (app ran in key). Passed: **no**. Finished unaided: **no** (finished by: invigilator). 439.6 s. Screens: [setup](e2e/try/j_voice_controls/setup.png), [exam](e2e/try/j_voice_controls/exam.png), [sheet](e2e/try/j_voice_controls/sheet.png).

Error: `Deadline: scenario steps exceeded 420 s`

Invigilator intervention by the harness: ['Deadline: scenario steps exceeded 420 s']

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "प्विर्हाँ"; practice command time after 1 tries |
| answer | **no** | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश सन्च्वेशर में पूदे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं. कलम लिक हो, कलम भेजो, कलम लिक दो.', 'प्रकाश संच्वेशर में पोदे सूरज की रोष्नी लेते हैं और पानी से आपना खाना बनाते हैं. कलम लिक हो, कलम भेजो, कलम लिक दो.', 'प्रकाश संच्वेशर में पोदे सूरज की रोशनी लेती हैं']; 3 attempt(s), 6 galat; sent by ['voice', 'voice', 'voice']; 'Kalam, likho' failed, sent with the key; written marked unsure |
| command | **no** | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सबाल कलम लिक हो, कलम भीजो, कलम लिक दो', 'कलम नेकस्ट सबाल कलम लिक हो, कलम भीजो, कलम लिक दो', 'कलम सवाल दो कलम लिक हो कलम भीजो कलम लिक दो']; parsed ['unknown', 'unknown', 'unknown']; 'Kalam, likho' failed, sent with the key |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संच्वेशर में पोदे सूरज की रोशनी लेती हैं" (folded WER 50%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8], all marked unsure)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (NOT as expected); underlined lines 1 (consistent); SHA-256 head hash ok (`8ca5eeb4adbf8ae5...`); chain check True; click-to-hear ok [['media_play', '0015-answer'], ['media_playing', '0015-answer'], ['media_ended', '0015-answer'], ['media_play', '0018-reply'], ['media_playing', '0018-reply'], ['media_ended', '0018-reply']].

Latency: sentence end (send) -> read-back median 2.8 s (max 3.6 s, n=5; her last word -> read-back 18.5 s; to the STT request 0.3 s, server STT 1.9 s); reply -> next sound median 1.9 s. App speech: 30 clips, 112.4 s. Prompts: {'ask_reply': 6, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 1, 'unknown_command': 3, 'send_reminder': 0, 'think_paused': 3}. Earcons: {'listen': 26, 'saved': 1, 'error': 6, 'tick': 51, 'sent': 7, 'hold': 7}. Turn events: {'think_paused/voice': 3, 'think_resumed/voice': 2, 'turn_sent/key': 7}. Keys: 7 holds (median 1203 ms), 0 taps. Retries: 32.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना ताई बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सबाल कलम लिक हो, कलम भीजो, कलम लिक दो" (unknown); "कलम, नेक्स्ट सवाल" -> "कलम नेकस्ट सबाल कलम लिक हो, कलम भीजो, कलम लिक दो" (unknown); "कलम, सवाल दो" -> "कलम सवाल दो कलम लिक हो कलम भीजो कलम लिक दो" (unknown)

Voice turn controls: think_pause: said ['कलम, रुको'], heard [['कलम रुको']], ok; think_resume: said ['कलम, सुनो', 'कलम, चलो'], heard [['कणम सुनो'], ['कलम चलो']], ok; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम अ भीजो'], ['कलम लेक दो']], FAILED; think_pause: said ['कलम, रुको'], heard [['कलम रुको']], ok; think_resume: said ['कलम, चलो'], heard [['कलम चलो']], ok; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED; think_pause: said ['कलम, रुको'], heard [['कलम रुको']], ok; think_resume: said ['कलम, चलो', 'कलम, सुनो'], heard [['कलम चलू'], ['कणम सुनो']], FAILED; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED; send: said ['कलम, लिखो', 'कलम, भेजो', 'कलम, लिख दो'], heard [['खलम लिको'], ['कलम लगेजो'], ['कलम लेक दो']], FAILED

Notes: ["'Kalam, likho' never sent (answer); fell back to holding Space", "'Kalam, likho' never sent (answer); fell back to holding Space", "'Kalam, likho' never sent (answer); fell back to holding Space", "'Kalam, likho' never sent (command:next); fell back to holding Space", "'Kalam, likho' never sent (command:next); fell back to holding Space", "'Kalam, likho' never sent (command:next); fell back to holding Space", "'Kalam, likho' never sent (answer); fell back to holding Space", 'Deadline: scenario steps exceeded 420 s']

### `k_auto_hindi`: Automatic mode (setup option): Hindi paper, 1.5 s of quiet ends each sentence, a 5 s thinking pause before an answer, agla sawaal, exam khatam; no key pressed

Mode: auto (app ran in auto). Passed: **no**. Finished unaided: **yes** (finished by: student). 231.1 s. Screens: [setup](e2e/try/k_auto_hindi/setup.png), [exam](e2e/try/k_auto_hindi/exam.png), [sheet](e2e/try/k_auto_hindi/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम किरर है."; practice command not recognised after 2 tries; skipped by the app |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संच्लेश़ में पूदे सूरच्की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; thinking pause 5000 ms, app spoke: [] |
| command | **no** | said "कलम, अगला सवाल" (+alts); heard ['कलम अगलां सबाल', 'कोलम लेक्स्ट सबाल', 'कलम सवाल्दो']; parsed ['unknown', 'unknown', 'unknown'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव रिदै में चार कक्ष होती हैं']; 1 attempt(s), 0 galat |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एकजाम खट्म।', 'कलम एकजाम खत्म करो']; parsed ['unknown', 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संच्लेश़ में पूदे सूरच्की रोशनी से अपना खाना बनाते हैं" (folded WER 25%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव रिदै में चार कक्ष होती हैं" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (NOT as expected); underlined lines 0 (consistent); SHA-256 head hash ok (`9e15dc077113090e...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (end of speech) -> read-back median 3.4 s (max 3.8 s, n=3; her last word -> read-back 3.4 s; to the STT request 1.3 s, server STT 2.0 s); reply -> next sound median 2.4 s. App speech: 22 clips, 73.5 s. Prompts: {'ask_reply': 4, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 4, 'send_reminder': 0, 'think_paused': 0}. Earcons: {'listen': 22, 'saved': 2, 'error': 4, 'tick': 49, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 16.

Commands: "कलम, मदद" -> "प्रारामु मुम्मदध" (answer); "कलम, मदद करो" -> "खलम बदद करो" (answer); "कलम, अगला सवाल" -> "कलम अगलां सबाल" (unknown); "कलम, नेक्स्ट सवाल" -> "कोलम लेक्स्ट सबाल" (unknown); "कलम, सवाल दो" -> "कलम सवाल्दो" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "कलम एकजाम खट्म।" (unknown); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एकजाम खत्म करो" (finish)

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
the app's real pipeline: AudioWorklet resampler, energy VAD with calibrated floor, echo gate, key-mode
sentence buffer and segment checks, WAV upload, server faster-whisper. The room echo: every app node
connected to an AudioContext destination is tapped and fed back into the mic after 50 ms at -10 dB (a
laptop speaker, no hardware echo cancellation: the fake track has none). Chrome runs headless
(`channel="chrome"`, fresh temporary profile, mic permission granted,
`--autoplay-policy=no-user-gesture-required`, `--mute-audio`).

**Turn ending (setup option).** *Key mode* (the app's default, `docs/ONE_KEY_SPEC.md`): after her
answer or Kalam command she waits 0.3-0.9 s, then HOLDS Space for 1.2 s (the app's threshold is 1.0 s);
a TAP is 150 ms. These are real key events (Playwright `keyboard.down("Space")` / `keyboard.up`, no
repeat), sent only when the app is not talking, beeping or transcribing (a press while Kalam talks
only interrupts it). She checks the app's log for `turn_sent` / `think_paused` / `think_resumed`; a hold
that did nothing is retried (at most 3 times) and reported. Replies ("sahi hai", "galat") and the practice
round end on quiet by themselves. A *hands-free* scenario never presses a key: "कलम, रुको" pauses,
"कलम, सुनो" resumes, "कलम, लिखो" sends, each said after 1.2 s of quiet (the app cuts speech into segments
at 800 ms) and rephrased if it did not take effect within 5 s ("कलम, चलो", "कलम, भेजो"); she then keeps
using what worked. *Automatic mode*: the old flow, 1.5 s of quiet ends every sentence, no key at all.
`kalamDebug.key/utter/inject` are used only in the scenario labelled LOGIC-ONLY.

**Policy.** The student reads `window.kalamDebug.state()` (read only) and the `#debug` panel's `mic=`
flag and speaks only when the app listens with the mic open, after a 0.5-2 s human delay (seeded).
She says "sahi hai" when the read-back is within folded WER 0.25, or folded CER 0.15 (she hears it, so
"इसमें" / "इस में" sound alike), of what she said, otherwise "galat" and says the sentence again (after the
third galat she accepts "write it marked unsure"). A read-back that contains one of her spoken turn
commands gets a "galat". A command the app writes as an answer, or a Kalam question she did not ask
for, gets a "galat"/"nahi", then she rephrases (each command step lists 1-3 phrasings). If the app does
not understand her reply it asks again and she uses her second phrasing ("गलत है" -> "नहीं, गलत है").
If nothing at all comes back (dropped clip) she waits 3 s, then repeats. The only clicks are the
invigilator's (setup form, Start). If the exam cannot end by voice, the harness ends it like an
invigilator (Esc, End exam) to get the sheet; such a run is NOT "finished unaided".

**Think-pause checks** (`i_key_think_pause`, `j_voice_controls`). From the end of "रुक गया। सोचिए।" to
her resume press, every 200 ms: the sentence must stay think-paused, the app must not speak, beep or
log a reminder / warning / reply / command, and the exam clock (`remainingMs`) must fall by the wall
time (+-1.5 s) with the timer running. The sent clip must be shorter than the pause (the pause is not
recorded) and exactly one saved line on that question must contain every part (folded partial
similarity >= 0.6 per part).

**WER.** `wer_folded` (headline): both texts transliterated to loose Latin (Devanagari -> Hunterian-style,
final schwa dropped), folded (kh->k, th->t, ph/f->f, aa->a, ee->i, oo->u, c/q->k, w->v, z->j, y->i,
doubled letters), then words match when equal or, for 4+ letters, within an edit distance of a quarter
of the longer word. So "Photosynthesis" = "फोटोसिंथेसिस" and पढ़/पड़ spelling variants are not errors.
`wer_strict`: same script, light normalisation only (case, punctuation, danda, nukta, chandrabindu).
`cer_folded`: character error rate of the folded text without spaces. Saved WER = saved lines vs the
sentence she said for that clip (lines matched by clip id; a key-mode sentence said in parts counts
as one sentence). Raw WER = the ear's first transcript of every answer attempt.

**Latency.** Turn latency = the moment her sentence ended -> first sample of the app's read-back
(AudioBufferSourceNode.start of the TTS buffer, hooked in the page). Key mode: from the "sent" chime
(her hold reaching the threshold), so it is upload + Whisper ("server STT") + TTS; "her last word ->
read-back" adds her pause and the hold. Automatic mode: from the end of her speech, so it includes the
VAD's 1.5 s end-of-speech wait ("endpoint"). Reply latency = end of her reply -> the next earcon or speech.

**Echo hits.** A transcript (2+ words) that matches (folded partial similarity >= 0.7) a prompt the app
spoke in the 45 s before her utterance (for a key-mode sentence: up to its send), or before the request
for a clip she never said, and is not what she said.

## Limits of this harness

- The student is synthetic (Piper TTS). Whisper hears clean TTS differently from a real voice, often
  worse on short Hindi words ("गलत" alone was heard as "बलत"/"तर्फ"/"गरत"). Numbers are for regression
  and for finding app bugs, not a claim about real students.
- The English-paper Hinglish commands are said by the Hindi voice (an Indian accent saying Hindi
  words); one student, two TTS voices.
- No real acoustics: the echo is a delayed, attenuated copy of the app's output; noise is mixed digitally;
  no AGC/noise-suppression/echo-cancellation (the fake track bypasses Chrome's audio processing).
- Chrome runs headless and muted; audio timing comes from Web Audio events, not a loudspeaker.
- Space presses are synthetic key events (Chrome DevTools protocol) to the page, timed in Python
  (+-20 ms); there is no physical keyboard, key bounce or a student fumbling for the key. The on-screen
  button (pointer timing) is not exercised.
- The student judges read-backs from the app's text state (what the app will say), not by listening.
- One STT server is shared; scenarios run one after another. Another builder rebuilding the container
  mid-run makes a scenario fail with a connection error (it is retried once).
