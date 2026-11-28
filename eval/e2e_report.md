# Apni Kalam: virtual student, end-to-end report

Run `gpu6`, 2026-11-29 00:24 (local time), 2882 s in all. App: `00afd9c One-key v2 front end: double tap = review, cut at press, auto-send guard` + uncommitted changes in server/ or web/; container `sha256:e1beedc01aac5b74328059399e48072ade93e907799ef9b81ed1a1870e3fffd6 2026-11-28T18:32:35.588828552Z`; ear `small`, voices `{'hi': 'hi_IN-pratham-medium', 'en': 'en_US-hfc_male-medium'}`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/gpu6_*/<scenario>/`.

**13/14 scenarios passed. 13/14 voice scenarios finished unaided** (only speech and the student's own Space key after Start; 12 in key mode, 2 in automatic mode).

## Summary

| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | key | yes | yes | 3% / 3% | 3% | 5/5 | 3/5 | - | 0 | 5.5 s | 1 | 208.7 s |
| `b_hinglish_galat` | key | yes | yes | 4% / 11% | 3% | 5/5 | 3/3 | - | 0 | 5.5 s | 0 | 196.9 s |
| `c_english_commands` | key | yes | yes | 0% / 0% | 0% | 9/9 | 6/10 | - | 0 | 5.1 s | 8 | 281.3 s |
| `d_noisy_room` | key | **no** | **no** | 4% / 9% | 0% | 7/11 | 0/8 | - | 0 | 4.8 s | 17 | 334.4 s |
| `e_long_pauses` | key | yes | yes | 0% / 0% | 0% | 5/5 | 3/3 | - | 0 | 5.2 s | 0 | 221.0 s |
| `f_short_exam` | key | yes | yes | 0% / 0% | 0% | 2/2 | 2/2 | - | 0 | 6.0 s | 0 | 196.0 s |
| `g_unknown_and_finish` | key | yes | yes | 0% / 0% | 0% | 5/5 | 4/4 | - | 0 | 10.9 s | 0 | 182.3 s |
| `h_speech_rate` | key | yes | yes | 4% / 4% | 4% | 5/5 | 3/4 | - | 0 | 13.0 s | 2 | 205.2 s |
| `i_key_think_pause` | key | yes | yes | 0% / 6% | 0% | 3/3 | 2/2 | - | 0 | 7.4 s | 0 | 160.0 s |
| `j_voice_controls` | key (hands-free) | yes | yes | 0% / 4% | 0% | 4/4 | 3/3 | 6/6 | 0 | 8.3 s | 0 | 201.5 s |
| `k_auto_english` | auto | yes | yes | 0% / 0% | 0% | 5/5 | 6/6 | - | 0 | 8.4 s | 0 | 197.8 s |
| `k_auto_hindi` | auto | yes | yes | 0% / 0% | 0% | 4/4 | 2/4 | - | 0 | 9.0 s | 1 | 173.0 s |
| `l_double_tap_review` | key | yes | yes | 0% / 0% | 0% | 5/5 | 2/3 | - | 0 | 5.4 s | 2 | 192.7 s |
| `m_forget_to_send` | key | yes | yes | 0% / 0% | 0% | 3/3 | 2/2 | - | 0 | 6.2 s | 0 | 131.4 s |

Turn latency: key mode from the "sent" chime, automatic mode from the end of her speech (see Method). Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.

## Why scenarios failed

- `d_noisy_room`: not finished unaided; lines per question {'1': 3, '2': 0, '3': 0} != expected {'1': 1, '2': 1}; finished by invigilator, expected student; step command next कलम, अगला सवाल failed; step finish finish कलम, एग्ज़ाम ख़त्म failed

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **0**
- Replies understood as meant (yes/no reached the machine as yes/no): **67/71**: `a_hindi_clean` 5/5, `b_hinglish_galat` 5/5, `c_english_commands` 9/9, `d_noisy_room` 7/11, `e_long_pauses` 5/5, `f_short_exam` 2/2, `g_unknown_and_finish` 5/5, `h_speech_rate` 5/5, `i_key_think_pause` 3/3, `j_voice_controls` 4/4, `k_auto_english` 5/5, `k_auto_hindi` 4/4, `l_double_tap_review` 5/5, `m_forget_to_send` 3/3
  - Misheard replies (said -> heard, times): "गलत है" -> "गलते है।" x2; "सही है" -> "सही है। विफुल सही है। सही है। विफुल सही है। सही है।" x1; "गलत है" -> "हाँ, कर" x1
- Kalam commands understood as meant: **41/59** utterances.
- Commands parsed as a DIFFERENT command than she said (the app did the wrong thing): `d_noisy_room` "कलम, नेक्स्ट सवाल" heard "कॉलम में एक सवाल" -> goto (meant next)
- Spoken turn controls (Kalam ruko / suno / likho) that took effect: **6/6**: "कलम, रुको" heard ['कलम, रुको।'] ok; "कलम, सुनो" heard ['कलम, सुनो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok
- Space presses: 53 holds, 3 taps; presses that did nothing: **0**
- No transcription request within 7 s after she spoke (VAD missed her, or was still capturing a long clip): `d_noisy_room` "सही है"; `d_noisy_room` "बिल्कुल सही है"
- Clips that ran to the VAD's 30 s cap (end of speech never detected): `d_noisy_room` heard "सही है। विफुल सही है। सही है। विफुल सही है। सही है।"
- Utterances that got no sound back at all (no beep, no voice) within 3 s: `d_noisy_room` "सही है"; `d_noisy_room` "बिल्कुल सही है"
- Commands that never worked in their scenario (said / heard / parsed):
  - `d_noisy_room` "कलम, अगला सवाल": heard ['अगला सवाल', 'कॉलम में एक सवाल', 'कलम सवार दो'], parsed [None, 'goto', 'unknown']
  - `d_noisy_room` "कलम, एग्ज़ाम ख़त्म": heard ['पलम एग्जाम खत्म', 'पल्म एग्जाम खत्म करें', 'प्रम परीक्षा समाप्त'], parsed [None, None, None]

## One-key turns (key mode)

| Scenario | Holds / taps / double taps | Sent by key / voice / auto | Think-pauses (key / voice) | Reviews (answer / read-back) | 'Hold Space to send' reminders | Tap acts after release | Send -> read-back | Her last word -> read-back |
|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | 6 / 0 / 0 | 6 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.5 s | 6.3 s |
| `b_hinglish_galat` | 5 / 0 / 0 | 5 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.5 s | 7.1 s |
| `c_english_commands` | 11 / 0 / 0 | 11 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.1 s | 6.7 s |
| `d_noisy_room` | 8 / 0 / 0 | 8 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 4.8 s | 6.6 s |
| `e_long_pauses` | 5 / 0 / 0 | 5 / 0 / 0 | 0 / 0 | 0 / 0 | 1 | - | 5.2 s | 8.8 s |
| `f_short_exam` | 2 / 0 / 0 | 2 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 6.0 s | 6.8 s |
| `g_unknown_and_finish` | 4 / 0 / 0 | 4 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 10.9 s | 11.6 s |
| `h_speech_rate` | 5 / 0 / 0 | 5 / 0 / 0 | 0 / 0 | 0 / 0 | 0 | - | 13.0 s | 14.5 s |
| `i_key_think_pause` | 2 / 2 / 0 | 2 / 0 / 0 | 1 / 0 | 0 / 0 | 0 | 0.4 s | 7.4 s | 8.1 s |
| `j_voice_controls` | 0 / 0 / 0 | 0 / 4 / 0 | 0 / 1 | 0 / 0 | 0 | - | 8.3 s | 8.3 s |
| `l_double_tap_review` | 4 / 1 / 2 | 4 / 0 / 0 | 0 / 0 | 1 / 1 | 0 | 0.4 s | 5.4 s | 6.4 s |
| `m_forget_to_send` | 1 / 0 / 0 | 1 / 0 / 1 | 0 / 0 | 0 / 0 | 1 | - | 6.2 s | 14.1 s |

- `e_long_pauses` waited 18000 ms before sending: app said ['भेजना हो तो स्पेस दबाकर रखिए।']; reminders 1; sent by itself: False.
- `i_key_think_pause` think-pause (key): 20007 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 19750 ms (running); command checks heard [].
- `i_key_think_pause` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']
- `j_voice_controls` think-pause (voice): 8170 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 7999 ms (running); command checks heard [].
- `j_voice_controls` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']
- `l_double_tap_review` double tap while confirming (presses [123, 124] ms, gap 151 ms): logged {'via': 'key', 'kind': 'readback', 'q': 1, 't': 39.1}; app said ['मैंने लिखा: प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं। सही है?']; read-back repeated True; still pending True.
- `l_double_tap_review` double tap while answering (presses [124, 124] ms, gap 151 ms): logged {'via': 'key', 'kind': 'answer', 'q': 1, 'lines': 1, 'was_paused': False, 't': 56.8}; app said ['सवाल 1, अब तक आपने लिखा: प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं. 3 में से एक सवाल का जवाब लिखा। 29 मिनट बचे हैं। आगे बोलने के लिए स्पेस दबाइए।']; saved lines ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं'] found at similarity [1.0]; progress True, time True, go-on True; still paused True; taken as taps [].
- `l_double_tap_review` think-pause (double): 4083 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 3749 ms (running); command checks heard [].
- `l_double_tap_review` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं', 'इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं']
- `m_forget_to_send` forgot to send (5757 ms of speech, then silence, no key): app said "भेजना हो तो स्पेस दबाकर रखिए।" at +8.0 s; "भेज रहा हूँ।" at +14.8 s; reminder at 8.0 s, 'bhej raha hoon' at 14.8 s, sent chime at 15.9 s (turn_sent via auto, turn_auto_sent {'silence_ms': 15080, 'q': 1, 't': 41.3}); sent clip 7860 ms (cut 11800 ms off the end); heard "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं".

## Scenarios in detail

### `a_hindi_clean`: Key mode, Hindi paper, quiet room: practice, then 3 answers, every read-back 'sahi hai'

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 208.7 s. Screens: [setup](e2e/gpu6_a_/a_hindi_clean/setup.png), [exam](e2e/gpu6_a_/a_hindi_clean/exam.png), [sheet](e2e/gpu6_a_/a_hindi_clean/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है"; practice command not recognised after 2 tries; skipped by the app |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं"; heard ['वाष्पीकरण से पानी भाव बनकर ऊपर जाता है और बादल बनते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)
- "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं" -> "वाष्पीकरण से पानी भाव बनकर ऊपर जाता है और बादल बनते हैं" (folded WER 8%)

Sheet: lines per question {'1': 1, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`3cf83350c89eff44...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (send) -> read-back median 5.5 s (max 5.9 s, n=4; her last word -> read-back 6.3 s; to the STT request 0.3 s, server STT 4.5 s); reply -> next sound median 1.4 s. App speech: 13 clips, 62.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 3, 'error': 0, 'tick': 63, 'sent': 6, 'hold': 6}. Turn events: {'turn_sent/key': 6}. Keys: 6 holds (median 1204 ms), 0 taps. Retries: 1.

Commands: "कलम, मदद" -> "परम मदद" (answer); "कलम, मदद करो" -> "फलम मदद करो" (answer); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `b_hinglish_galat`: Key mode, Hinglish paper: a 'galat' on purpose, then the corrected sentence re-said and saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 196.9 s. Screens: [setup](e2e/gpu6_b_/b_hinglish_galat/setup.png), [exam](e2e/gpu6_b_/b_hinglish_galat/exam.png), [sheet](e2e/gpu6_b_/b_hinglish_galat/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "रेतू वर्मा"; practice command time after 1 tries |
| answer | yes | said "फोटोसिंथेसिस के लिए पौधों को सिर्फ पानी चाहिए"; heard ['फोटोसिंथेसिस के लिए पौधों को सिर्फ पानी चाहिए']; 1 attempt(s), 0 galat; sent by ['key']; scripted reply no |
| answer | yes | said "फोटोसिंथेसिस के लिए पौधों को सनलाइट, पानी और कार्बन डाइऑक्साइड चाहिए"; heard ['फोटोसेंथेसिस के लिए पौधों को सनलाइट पानी और कार्बन डाइडोक्साइड चाहिए']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: Newton का third law of motion अपने शब्दों में समझाइए।'] |
| answer | yes | said "न्यूटन का थर्ड लॉ कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है"; heard ['न्यूटन का थर्ड लॉब कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "फोटोसिंथेसिस के लिए पौधों को सनलाइट, पानी और कार्बन डाइऑक्साइड चाहिए" -> "फोटोसेंथेसिस के लिए पौधों को सनलाइट पानी और कार्बन डाइडोक्साइड चाहिए" (folded WER 0%)
- "न्यूटन का थर्ड लॉ कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है" -> "न्यूटन का थर्ड लॉब कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है" (folded WER 6%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`37f5f894d8b3ff8c...`); chain check True; click-to-hear ok [['media_play', '0006-answer'], ['media_playing', '0006-answer'], ['media_ended', '0006-answer'], ['media_play', '0007-reply'], ['media_playing', '0007-reply'], ['media_ended', '0007-reply']].

Latency: sentence end (send) -> read-back median 5.5 s (max 9.1 s, n=4; her last word -> read-back 7.1 s; to the STT request 0.3 s, server STT 4.9 s); reply -> next sound median 1.5 s. App speech: 12 clips, 64.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 12, 'saved': 2, 'error': 0, 'tick': 57, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 5}. Keys: 5 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `c_english_commands`: Key mode, English paper with Hinglish commands: padh ke sunao, last line hatao + confirm, agla sawaal, kitna time bacha

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 281.3 s. Screens: [setup](e2e/gpu6_c_/c_english_commands/setup.png), [exam](e2e/gpu6_c_/c_english_commands/exam.png), [sheet](e2e/gpu6_c_/c_english_commands/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Asharao."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, पढ़ के सुनाओ" (+alts); heard ['Canam pard ke sunao.']; parsed ['read']; app said ['Answer to question 1: Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide. Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, लास्ट लाइन हटाओ" (+alts); heard ['Column last line.', 'Callum, Last Line Hat Owl.', 'Callum. Delete last line.']; parsed ['unknown', 'unknown', 'delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['Column, a glass of water.', 'Callum, next question.']; parsed ['unknown', 'next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| command | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['Column, how many times do you have?', 'Callum, get the time back up.']; parsed ['unknown', 'time']; app said ['42 minutes left, including extra time.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`1ccc53e493e6e0c6...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.1 s (max 7.9 s, n=3; her last word -> read-back 6.7 s; to the STT request 0.3 s, server STT 4.7 s); reply -> next sound median 1.5 s. App speech: 22 clips, 100.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 4, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 22, 'saved': 2, 'error': 0, 'tick': 64, 'sent': 11, 'hold': 11}. Turn events: {'turn_sent/key': 11}. Keys: 11 holds (median 1204 ms), 0 taps. Retries: 8.

Commands: "Kalam, help" -> "Callum, help." (help); "कलम, पढ़ के सुनाओ" -> "Canam pard ke sunao." (read); "कलम, लास्ट लाइन हटाओ" -> "Column last line." (unknown); "Kalam, last line hatao" -> "Callum, Last Line Hat Owl." (unknown); "Kalam, delete last line" -> "Callum. Delete last line." (delete); "कलम, अगला सवाल" -> "Column, a glass of water." (unknown); "Kalam, next question" -> "Callum, next question." (next); "कलम, कितना टाइम बचा" -> "Column, how many times do you have?" (unknown); "Kalam, kitna time bacha" -> "Callum, get the time back up." (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `d_noisy_room`: Key mode, noisy room: babble + pink noise at 15 dB SNR for question 1, then 5 dB SNR for question 2

Mode: key (app ran in key). Passed: **no**. Finished unaided: **no** (finished by: invigilator). 334.4 s. Screens: [setup](e2e/gpu6_d_/d_noisy_room/setup.png), [exam](e2e/gpu6_d_/d_noisy_room/exam.png), [sheet](e2e/gpu6_d_/d_noisy_room/sheet.png).

Invigilator intervention by the harness: ['voice flow did not reach the end']

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है"; practice command not recognised after 2 tries; skipped by the app |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | **no** | said "कलम, अगला सवाल" (+alts); heard ['अगला सवाल', 'कॉलम में एक सवाल', 'कलम सवार दो']; parsed [None, 'goto', 'unknown'] |
| room | yes | {'noise': {'bed': 'mix', 'snr_db': 5}} |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार पक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | **no** | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['पलम एग्जाम खत्म', 'पल्म एग्जाम खत्म करें', 'प्रम परीक्षा समाप्त']; parsed [None, None, None] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार पक्ष होते हैं" (folded WER 0%)
- "कलम, परीक्षा समाप्त" -> "प्रम परीक्षा समाप्त" (folded WER 33%)

Sheet: lines per question {'1': 3, '2': 0, '3': 0} (NOT as expected); underlined lines 0 (consistent); SHA-256 head hash ok (`fbfef3d978509934...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (send) -> read-back median 4.8 s (max 9.0 s, n=3; her last word -> read-back 6.6 s; to the STT request 0.3 s, server STT 4.4 s); reply -> next sound median 1.4 s. App speech: 22 clips, 82.7 s. Prompts: {'ask_reply': 3, 'confirm_first': 1, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 23, 'saved': 3, 'error': 3, 'tick': 79, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 8}. Keys: 8 holds (median 1204 ms), 0 taps. Retries: 17.

Commands: "कलम, कितना टाइम बचा" -> "कितना टाइम बचा" (answer); "कलम, मदद" -> "परम मदद" (answer); "कलम, अगला सवाल" -> "अगला सवाल" (answer); "कलम, नेक्स्ट सवाल" -> "कॉलम में एक सवाल" (goto); "कलम, सवाल दो" -> "कलम सवार दो" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "पलम एग्जाम खत्म" (answer); "कलम, एग्ज़ाम ख़त्म करो" -> "पल्म एग्जाम खत्म करें" (answer); "कलम, परीक्षा समाप्त" -> "प्रम परीक्षा समाप्त" (answer)

Notes: ["no transcription request within 7 s of utterance 12 ('सही है'): the VAD missed it or was still capturing", "no transcription request within 7 s of utterance 13 ('बिल्कुल सही है'): the VAD missed it or was still capturing"]

### `e_long_pauses`: Key mode pauses: 4-6 s of silence before answering (no prompt), 12 s silent while confirming (one re-ask), 18 s waiting to send with 'Auto-send after silence' set to 30 s (exactly one 'hold Space to send' at 8 s, no auto-send before her hold)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 221.0 s. Screens: [setup](e2e/gpu6_e_/e_long_pauses/setup.png), [exam](e2e/gpu6_e_/e_long_pauses/exam.png), [sheet](e2e/gpu6_e_/e_long_pauses/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "खाद्यान्न"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 5000 ms, app spoke: []; silent 12000 ms while confirming, app spoke: ['सही है या गलत?'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इसमें ऑक्सीजन बाहर निकलती है']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 4000 ms, app spoke: []; waited 18000 ms to send, app spoke: ['भेजना हो तो स्पेस दबाकर रखिए।'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 6000 ms, app spoke: [] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इसमें ऑक्सीजन बाहर निकलती है" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`20abf91cd6d4cd60...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.2 s (max 10.4 s, n=4; her last word -> read-back 8.8 s; to the STT request 0.3 s, server STT 4.7 s); reply -> next sound median 1.5 s. App speech: 13 clips, 59.9 s. Prompts: {'ask_reply': 1, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 3, 'error': 1, 'tick': 53, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 5, 'turn_reminder/silence': 1}. Keys: 5 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `f_short_exam`: Key mode, short exam (2 min, no extra): the 1-minute warning at a pause, then time up finishes on its own

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: time). 196.0 s. Screens: [setup](e2e/gpu6_f_/f_short_exam/setup.png), [exam](e2e/gpu6_f_/f_short_exam/exam.png), [sheet](e2e/gpu6_f_/f_short_exam/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "सदा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| wait_warning | yes | {'warning': {'minutes': 1, 'remaining_ms': 59509, 't': 60.5}, 'reminders': []} |
| command (optional) | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['कलम कितना टाइम बचा']; parsed ['time']; app said ['43 सेकंड बचे हैं।'] |
| wait_finish | yes | {'reminders': []} |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`852652fef80a886c...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 6.0 s (max 6.1 s, n=2; her last word -> read-back 6.8 s; to the STT request 0.8 s, server STT 5.0 s); reply -> next sound median 6.7 s. App speech: 9 clips, 45.4 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 46, 'sent': 2, 'hold': 2}. Turn events: {'turn_sent/key': 2}. Keys: 2 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time)

### `g_unknown_and_finish`: Key mode, unknown Kalam command (once 'no, do not write', once 'yes, write it'), then 'Kalam, exam khatam' + confirm

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 182.3 s. Screens: [setup](e2e/gpu6_g_/g_unknown_and_finish/setup.png), [exam](e2e/gpu6_g_/g_unknown_and_finish/exam.png), [sheet](e2e/gpu6_g_/g_unknown_and_finish/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "नेहा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, आज मौसम अच्छा है" (+alts); heard ['कलम आज मौसम अच्छा है']; parsed ['unknown']; app said ['मैंने सुना: कलम आज मौसम अच्छा है। आंसर में लिखूँ?', 'ठीक है, कुछ नहीं बदला।'] |
| command | yes | said "कलम, सूरज एक तारा है" (+alts); heard ['कलम सूरज एक तारा है']; parsed ['unknown']; app said ['मैंने सुना: कलम सूरज एक तारा है। आंसर में लिखूँ?'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "कलम, सूरज एक तारा है" -> "कलम सूरज एक तारा है" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`7541f3d2cecec043...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 10.9 s (max 14.2 s, n=2; her last word -> read-back 11.6 s; to the STT request 0.8 s, server STT 9.8 s); reply -> next sound median 2.0 s. App speech: 11 clips, 52.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 2, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 65, 'sent': 4, 'hold': 4}. Turn events: {'turn_sent/key': 4}. Keys: 4 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, आज मौसम अच्छा है" -> "कलम आज मौसम अच्छा है" (unknown); "कलम, सूरज एक तारा है" -> "कलम सूरज एक तारा है" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `h_speech_rate`: Key mode, fast (1.3x) and slow (0.75x) speech for the answers

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 205.2 s. Screens: [setup](e2e/gpu6_h_/h_speech_rate/setup.png), [exam](e2e/gpu6_h_/h_speech_rate/exam.png), [sheet](e2e/gpu6_h_/h_speech_rate/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "पूजा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय"; heard ['मानव हृदय में चार कक्ष होते हैं दो आलन और दो निलय']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म मुख्यमंत्री ने कहा कि प्रधानमंत्री', 'कलम एग्जाम खत्म करो']; parsed ['unknown', 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय" -> "मानव हृदय में चार कक्ष होते हैं दो आलन और दो निलय" (folded WER 8%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`dbc275964ced1388...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 13.0 s (max 16.6 s, n=3; her last word -> read-back 14.5 s; to the STT request 0.3 s, server STT 12.3 s); reply -> next sound median 1.2 s. App speech: 12 clips, 60.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 12, 'saved': 2, 'error': 0, 'tick': 77, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 5}. Keys: 5 holds (median 1203 ms), 0 taps. Retries: 2.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म मुख्यमंत्री ने कहा कि प्रधानमंत्री" (unknown); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एग्जाम खत्म करो" (finish)

### `i_key_think_pause`: Key mode think-pause: part 1, tap Space, 20 s of quiet in a low-noise room, tap, part 2, hold Space -> exactly ONE saved line with both parts, no prompt in the pause, clock running

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 160.0 s. Screens: [setup](e2e/gpu6_i_/i_key_think_pause/setup.png), [exam](e2e/gpu6_i_/i_key_think_pause/exam.png), [sheet](e2e/gpu6_i_/i_key_think_pause/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "अंदर जी"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`4a1c6c1bd1791f2f...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 7.4 s (max 7.8 s, n=2; her last word -> read-back 8.1 s; to the STT request 0.8 s, server STT 6.4 s); reply -> next sound median 4.7 s. App speech: 10 clips, 47.8 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 40, 'sent': 2, 'hold': 4}. Turn events: {'think_paused/key': 1, 'think_resumed/key': 1, 'turn_sent/key': 2}. Keys: 2 holds (median 1203 ms), 2 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `j_voice_controls`: Hands-free key mode (Space never pressed): 'Kalam, ruko' pauses, 8 s of thinking, 'Kalam, suno' resumes, 'Kalam, likho' sends every answer and command

Mode: key (hands-free) (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 201.5 s. Screens: [setup](e2e/gpu6_j_/j_voice_controls/setup.png), [exam](e2e/gpu6_j_/j_voice_controls/exam.png), [sheet](e2e/gpu6_j_/j_voice_controls/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "फरहा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['voice'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['voice'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`3530bb99bff469bb...`); chain check True; click-to-hear ok [['media_play', '0007-answer'], ['media_playing', '0007-answer'], ['media_ended', '0007-answer'], ['media_play', '0008-reply'], ['media_playing', '0008-reply'], ['media_ended', '0008-reply']].

Latency: sentence end (send) -> read-back median 8.3 s (max 10.7 s, n=3; her last word -> read-back 8.3 s; to the STT request 0.3 s, server STT 7.0 s); reply -> next sound median 1.5 s. App speech: 12 clips, 56.5 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 45, 'sent': 4, 'hold': 0}. Turn events: {'think_paused/voice': 1, 'think_resumed/voice': 1, 'turn_sent/voice': 4}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

Voice turn controls: think_pause: said ['कलम, रुको'], heard [['कलम, रुको।']], ok; think_resume: said ['कलम, सुनो'], heard [['कलम, सुनो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok

### `k_auto_english`: Automatic mode (setup option): English paper, read answer, delete last line + confirm, next question, time left, finish; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 197.8 s. Screens: [setup](e2e/gpu6_k_auto_e/k_auto_english/setup.png), [exam](e2e/gpu6_k_auto_e/k_auto_english/exam.png), [sheet](e2e/gpu6_k_auto_e/k_auto_english/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Kabir."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat |
| command | yes | said "Kalam, read answer" (+alts); heard ['Kellum, read answer.']; parsed ['read']; app said ['Answer to question 1: Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide. Plants give out oxygen during photosynthesis.'] |
| command | yes | said "Kalam, delete last line" (+alts); heard ['Callum. Delete last line.']; parsed ['delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "Kalam, next question" (+alts); heard ['Callum, next question.']; parsed ['next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| command | yes | said "Kalam, how much time left" (+alts); heard ['Callum, how much time left?']; parsed ['time']; app said ['28 minutes left.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`abaeb8fcf948e552...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (end of speech) -> read-back median 8.4 s (max 8.9 s, n=3; her last word -> read-back 8.4 s; to the STT request 1.2 s, server STT 7.2 s); reply -> next sound median 1.9 s. App speech: 14 clips, 76.4 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 2, 'error': 0, 'tick': 45, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "Kalam, read answer" -> "Kellum, read answer." (read); "Kalam, delete last line" -> "Callum. Delete last line." (delete); "Kalam, next question" -> "Callum, next question." (next); "Kalam, how much time left" -> "Callum, how much time left?" (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `k_auto_hindi`: Automatic mode (setup option): Hindi paper, 1.5 s of quiet ends each sentence, a 5 s thinking pause before an answer, agla sawaal, exam khatam; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 173.0 s. Screens: [setup](e2e/gpu6_k_auto_h/k_auto_hindi/setup.png), [exam](e2e/gpu6_k_auto_h/k_auto_hindi/exam.png), [sheet](e2e/gpu6_k_auto_h/k_auto_hindi/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम किरण है"; practice command not recognised after 2 tries; skipped by the app |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; thinking pause 5000 ms, app spoke: [] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`4f21f37e73f58c8b...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (end of speech) -> read-back median 9.0 s (max 10.5 s, n=3; her last word -> read-back 9.0 s; to the STT request 1.3 s, server STT 7.7 s); reply -> next sound median 2.4 s. App speech: 11 clips, 52.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 58, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 1.

Commands: "कलम, मदद" -> "परम मदद" (answer); "कलम, मदद करो" -> "फलम मदद करो" (answer); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `l_double_tap_review`: Key mode double tap (docs/ONE_KEY_V2.md): a double tap while confirming repeats the read-back; then mid-answer a double tap reviews (saved line of this question, progress, time left, 'tap Space to go on'), she stays paused, a tap goes on, part 2, hold -> ONE saved line with both parts

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 192.7 s. Screens: [setup](e2e/gpu6_l_/l_double_tap_review/setup.png), [exam](e2e/gpu6_l_/l_double_tap_review/exam.png), [sheet](e2e/gpu6_l_/l_double_tap_review/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "दे दिया"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" in 2 parts; heard ['इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म मुख्यमंत्री ने कहा कि प्रधानमंत्री', 'कलम एग्जाम खत्म करो']; parsed ['unknown', 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" -> "इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`821afe3c63d31dea...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.4 s (max 5.7 s, n=3; her last word -> read-back 6.4 s; to the STT request 0.3 s, server STT 4.6 s); reply -> next sound median 1.5 s. App speech: 14 clips, 76.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 1}. Earcons: {'listen': 13, 'saved': 2, 'error': 0, 'tick': 41, 'sent': 4, 'hold': 7}. Turn events: {'turn_sent/key': 4, 'turn_review/readback': 1, 'turn_review/answer': 1, 'think_resumed/key': 1}. Keys: 4 holds (median 1202 ms), 1 taps. Retries: 2.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म मुख्यमंत्री ने कहा कि प्रधानमंत्री" (unknown); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एग्जाम खत्म करो" (finish)

### `m_forget_to_send`: Key mode auto-send guard (docs/ONE_KEY_V2.md): she answers, then forgets the key and stays silent; the app reminds her once at 8 s, says 'bhej raha hoon' and sends at 15 s (default setting), cut at her last speech; she says 'sahi hai' and the line is saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 131.4 s. Screens: [setup](e2e/gpu6_m_/m_forget_to_send/setup.png), [exam](e2e/gpu6_m_/m_forget_to_send/exam.png), [sheet](e2e/gpu6_m_/m_forget_to_send/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मोहना"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['forget'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`dfe2bf5cc58bbbaa...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 6.2 s (max 7.2 s, n=2; her last word -> read-back 14.1 s; to the STT request 0.8 s, server STT 5.3 s); reply -> next sound median 1.4 s. App speech: 10 clips, 47.0 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 1, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 27, 'sent': 2, 'hold': 1}. Turn events: {'turn_reminder/silence': 1, 'turn_auto_sent/auto': 1, 'turn_sent/auto': 1, 'turn_sent/key': 1}. Keys: 1 holds (median 1205 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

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
that did nothing is retried (at most 3 times) and reported. A tap takes effect about 0.4 s after its
release (the app's double-tap window, `docs/ONE_KEY_V2.md`). A *double tap* is two 120 ms presses
150 ms apart: while answering it must log `turn_review` and speak the lines saved for the question,
progress, time left and "tap Space to go on", leave her think-paused (never two single taps), and a tap
must go on into the same sentence; while confirming it must speak the read-back again with the line
still pending. A step that *forgets to send* presses nothing after her last word: the app must remind
her exactly once (expected 7-10 s after her last word), say "भेज रहा हूँ" (14-18 s), send it itself
(`turn_auto_sent`, `turn_sent via auto`) with the clip cut at her speech (not holding the 15 s wait),
then read it back as usual. Replies ("sahi hai", "galat") and the practice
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
