# Apni Kalam: virtual student, end-to-end report

Run `final-1130`, 2026-11-30 03:14 (local time), 4946 s in all. App: `242ce21 Web preview labels say plainly which ear is on` + uncommitted changes in server/ or web/; container `apni-kalam GPU build (docker-compose.gpu.yml), RTX 3050 Ti Laptop 4 GB, 3 exams at a time`; ear `small + turbo-int8 + hindi-large-v2-vasista22 (cuda)`, voices `{'hi': 'hi_IN-pratham-medium', 'en': 'en_US-hfc_male-medium'}`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/final-1130/<scenario>/`.

**21/21 scenarios passed. 21/21 voice scenarios finished unaided** (only speech and the student's own Space key after Start; 19 in key mode, 2 in automatic mode).

## Summary

| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | key | yes | yes | 3% / 3% | 3% | 5/5 | 4/4 | - | 0 | 5.8 s | 0 | 236.2 s |
| `b_hinglish_galat` | key | yes | yes | 4% / 11% | 3% | 5/5 | 3/3 | - | 0 | 5.6 s | 0 | 212.4 s |
| `c_english_commands` | key | yes | yes | 0% / 0% | 0% | 6/6 | 6/7 | - | 0 | 1.6 s | 2 | 237.7 s |
| `d_noisy_room` | key | yes | yes | 0% / 0% | 0% | 5/7 | 3/4 | - | 0 | 5.4 s | 4 | 225.3 s |
| `e_long_pauses` | key | yes | yes | 0% / 0% | 0% | 5/5 | 3/3 | - | 0 | 5.4 s | 0 | 234.2 s |
| `f_short_exam` | key | yes | yes | 0% / 0% | 0% | 2/2 | 2/2 | - | 0 | 8.5 s | 0 | 187.3 s |
| `g_unknown_and_finish` | key | yes | yes | 0% / 0% | 0% | 5/5 | 4/4 | - | 0 | 5.4 s | 0 | 178.3 s |
| `h_speech_rate` | key | yes | yes | 4% / 4% | 4% | 4/4 | 3/3 | - | 0 | 5.5 s | 0 | 174.1 s |
| `i_key_think_pause` | key | yes | yes | 0% / 6% | 0% | 3/3 | 2/2 | - | 0 | 6.7 s | 0 | 166.8 s |
| `j_voice_controls` | key (hands-free) | yes | yes | 0% / 4% | 0% | 4/4 | 3/3 | 4/4 | 0 | 5.3 s | 0 | 204.5 s |
| `k_auto_english` | auto | yes | yes | 0% / 0% | 0% | 5/5 | 6/6 | - | 0 | 2.2 s | 0 | 196.1 s |
| `k_auto_hindi` | auto | yes | yes | 0% / 0% | 0% | 4/4 | 3/3 | - | 0 | 6.1 s | 0 | 193.3 s |
| `l_double_tap_review` | key | yes | yes | 0% / 0% | 0% | 4/4 | 2/2 | - | 0 | 5.3 s | 0 | 192.8 s |
| `m_forget_to_send` | key | yes | yes | 0% / 0% | 0% | 3/3 | 2/2 | - | 0 | 9.8 s | 0 | 160.0 s |
| `n_noisy_key_confirm` | key | yes | yes | 0% / 0% | 0% | 1/1 | 3/4 | - | 0 | 5.3 s | 2 | 181.3 s |
| `o_teacher_paper` | key | yes | yes | 0% / 0% | 0% | 4/4 | 3/3 | - | 0 | 7.5 s | 0 | 186.3 s |
| `p_bare_next` | key | yes | yes | 3% / 6% | 3% | 6/6 | 4/4 | - | 0 | 5.6 s | 0 | 252.3 s |
| `q_command_no_key` | key | yes | yes | 0% / 0% | 0% | 5/5 | 4/4 | - | 0 | 3.6 s | 0 | 194.5 s |
| `r_maths_paper` | key | yes | yes | 31% / 32% | 32% | 11/11 | 5/6 | - | 0 | 2.3 s | 3 | 366.9 s |
| `s_real_voices_a` | key | yes | yes | 6% / 9% | 6% | 11/11 | 4/4 | - | 0 | 7.1 s | 0 | 449.3 s |
| `s_real_voices_b` | key | yes | yes | 9% / 14% | 14% | 14/14 | 4/4 | - | 0 | 6.4 s | 2 | 516.2 s |

Turn latency: key mode from the "sent" chime, automatic mode from the end of her speech (see Method). Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.

Maths paper (`r_maths_paper`): the saved text keeps the model's digits ("8") where she said number words ("आठ"), and WER counts those as errors. What matters there is the notation, which the virtual student checks line by line: **5 of 6 lines exactly right the first time**; the rest were rejected with "galat" and said again.

Real human voices (`s_real_voices_a`, `s_real_voices_b`): every answer is a real person's recording from Google FLEURS hi_in (CC BY 4.0, men and women); replies and commands are synthetic. **17 of 18 answers right the first time.**

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **0**
- Replies understood as meant (yes/no reached the machine as yes/no): **112/114**: `a_hindi_clean` 5/5, `b_hinglish_galat` 5/5, `c_english_commands` 6/6, `d_noisy_room` 5/7, `e_long_pauses` 5/5, `f_short_exam` 2/2, `g_unknown_and_finish` 5/5, `h_speech_rate` 4/4, `i_key_think_pause` 3/3, `j_voice_controls` 4/4, `k_auto_english` 5/5, `k_auto_hindi` 4/4, `l_double_tap_review` 4/4, `m_forget_to_send` 3/3, `n_noisy_key_confirm` 1/1, `o_teacher_paper` 4/4, `p_bare_next` 6/6, `q_command_no_key` 5/5, `r_maths_paper` 11/11, `s_real_voices_a` 11/11, `s_real_voices_b` 14/14
  - Misheard replies (said -> heard, times): "सही है" -> "को सी है।" x1; "बिल्कुल सही है" -> "वे कुल सही है।" x1
- Kalam commands understood as meant: **73/77** utterances.
- Spoken turn controls (Kalam ruko / suno / likho) that took effect: **4/4**: "कलम, रुको" heard ['कलम, रुको।'] ok; "कलम, सुनो" heard ['कलम, सुनो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok
- Space presses: 107 holds, 3 taps; presses that did nothing: **4**: `n_noisy_key_confirm` hold (yes by key: practice name, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: read-back, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: read-back, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: confirm finish, state CONFIRM_ACTION, registered True)

## One-key turns (key mode)

| Scenario | Holds / taps / double taps | Sent by key / voice / auto | Think-pauses (key / voice) | Reviews (answer / read-back) | 'Hold Space to send' reminders | Tap acts after release | Send -> read-back | Her last word -> read-back |
|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | 6 / 0 / 0 | 3 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.8 s | 7.4 s |
| `b_hinglish_galat` | 5 / 0 / 0 | 4 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.6 s | 7.0 s |
| `c_english_commands` | 8 / 0 / 0 | 5 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 1.6 s | 3.2 s |
| `d_noisy_room` | 5 / 0 / 0 | 3 / 2 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.4 s | 6.9 s |
| `e_long_pauses` | 5 / 0 / 0 | 3 / 2 / 0 | 0 / 0 | 0 / 0 | 1 | - | 5.4 s | 6.6 s |
| `f_short_exam` | 2 / 0 / 0 | 1 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 8.5 s | 9.2 s |
| `g_unknown_and_finish` | 4 / 0 / 0 | 3 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.4 s | 6.1 s |
| `h_speech_rate` | 4 / 0 / 0 | 3 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.5 s | 6.2 s |
| `i_key_think_pause` | 2 / 2 / 0 | 1 / 1 / 0 | 1 / 0 | 0 / 0 | 0 | 0.4 s | 6.7 s | 7.4 s |
| `j_voice_controls` | 0 / 0 / 0 | 0 / 4 / 0 | 0 / 1 | 0 / 0 | 0 | - | 5.3 s | 8.8 s |
| `l_double_tap_review` | 3 / 1 / 2 | 2 / 1 / 0 | 0 / 0 | 1 / 1 | 0 | 0.4 s | 5.3 s | 6.5 s |
| `m_forget_to_send` | 1 / 0 / 0 | 0 / 1 / 1 | 0 / 0 | 0 / 0 | 1 | - | 9.8 s | 17.8 s |
| `n_noisy_key_confirm` | 9 / 0 / 0 | 2 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.3 s | 6.7 s |
| `o_teacher_paper` | 4 / 0 / 0 | 3 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 7.5 s | 7.6 s |
| `p_bare_next` | 7 / 0 / 0 | 6 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.6 s | 7.1 s |
| `q_command_no_key` | 4 / 0 / 0 | 3 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 3.6 s | 4.7 s |
| `r_maths_paper` | 12 / 0 / 0 | 8 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 2.3 s | 3.7 s |
| `s_real_voices_a` | 12 / 0 / 0 | 9 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 7.1 s | 8.8 s |
| `s_real_voices_b` | 14 / 0 / 0 | 11 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 6.4 s | 8.1 s |

- `e_long_pauses` waited 18000 ms before sending: app said ['भेजना हो तो स्पेस दबाकर रखिए।']; reminders 1; sent by itself: False.
- `i_key_think_pause` think-pause (key): 20040 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 19739 ms (running); command checks heard [].
- `i_key_think_pause` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']
- `j_voice_controls` think-pause (voice): 8191 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 8003 ms (running); command checks heard [].
- `j_voice_controls` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']
- `l_double_tap_review` double tap while confirming (presses [123, 124] ms, gap 152 ms): logged {'via': 'key', 'kind': 'readback', 'q': 1, 't': 40.7}; app said ['मैंने लिखा: प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं। सही है?']; read-back repeated True; still pending True.
- `l_double_tap_review` double tap while answering (presses [124, 124] ms, gap 150 ms): logged {'via': 'key', 'kind': 'answer', 'q': 1, 'lines': 1, 'was_paused': False, 't': 69.9}; app said ['सवाल 1, अब तक आपने लिखा: प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं. 3 में से एक सवाल का जवाब लिखा। 29 मिनट बचे हैं। आगे बोलने के लिए स्पेस दबाइए।']; saved lines ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं'] found at similarity [1.0]; progress True, time True, go-on True; still paused True; taken as taps [].
- `l_double_tap_review` think-pause (double): 4088 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 3750 ms (running); command checks heard [].
- `l_double_tap_review` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं', 'इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं']
- `m_forget_to_send` forgot to send (5757 ms of speech, then silence, no key): app said "भेजना हो तो स्पेस दबाकर रखिए।" at +8.0 s; "भेज रहा हूँ।" at +14.8 s; reminder at 8.0 s, 'bhej raha hoon' at 14.8 s, sent chime at 15.9 s (turn_sent via auto, turn_auto_sent {'silence_ms': 15100, 'q': 1, 't': 42.9}); sent clip 7780 ms (cut 11800 ms off the end); heard "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं".

## Scenarios in detail

### `a_hindi_clean`: Key mode, Hindi paper, quiet room: practice, then 3 answers, every read-back 'sahi hai'

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 236.2 s. Screens: [setup](e2e/final-1130/a_hindi_clean/setup.png), [exam](e2e/final-1130/a_hindi_clean/exam.png), [sheet](e2e/final-1130/a_hindi_clean/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है"; practice command help after 1 tries |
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

Sheet: lines per question {'1': 1, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`174a0f5560c9894e...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.8 s (max 9.6 s, n=4; her last word -> read-back 7.4 s; to the STT request 0.3 s, server STT 5.3 s); reply -> next sound median 1.4 s. App speech: 15 clips, 101.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 13, 'saved': 3, 'error': 0, 'tick': 56, 'sent': 6, 'hold': 6}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 3}. Keys: 6 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `b_hinglish_galat`: Key mode, Hinglish paper: a 'galat' on purpose, then the corrected sentence re-said and saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 212.4 s. Screens: [setup](e2e/final-1130/b_hinglish_galat/setup.png), [exam](e2e/final-1130/b_hinglish_galat/exam.png), [sheet](e2e/final-1130/b_hinglish_galat/sheet.png).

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

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`a547c1c6ea1666fb...`); chain check True; click-to-hear ok [['media_play', '0006-answer'], ['media_playing', '0006-answer'], ['media_ended', '0006-answer'], ['media_play', '0007-reply'], ['media_playing', '0007-reply'], ['media_ended', '0007-reply']].

Latency: sentence end (send) -> read-back median 5.6 s (max 7.5 s, n=4; her last word -> read-back 7.0 s; to the STT request 0.3 s, server STT 5.0 s); reply -> next sound median 1.4 s. App speech: 14 clips, 83.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 12, 'saved': 2, 'error': 0, 'tick': 51, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 1}. Keys: 5 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `c_english_commands`: Key mode, English paper with Hinglish commands: padh ke sunao, last line hatao + confirm, agla sawaal, kitna time bacha

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 237.7 s. Screens: [setup](e2e/final-1130/c_english_commands/setup.png), [exam](e2e/final-1130/c_english_commands/exam.png), [sheet](e2e/final-1130/c_english_commands/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Ashar Rao."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, पढ़ के सुनाओ" (+alts); heard ['Canam pard ke sunao.']; parsed ['read']; app said ['Answer to question 1: Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide. Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, लास्ट लाइन हटाओ" (+alts); heard ['Column last line hathau.']; parsed ['delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['Column, a glass of water.', 'Callum, next question.']; parsed ['unknown', 'next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| command | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['Kalam, kitna time bacha.']; parsed ['time']; app said ['42 minutes left, including extra time.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`d08acf3a90d48d39...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 1.6 s (max 6.3 s, n=3; her last word -> read-back 3.2 s; to the STT request 0.3 s, server STT 1.2 s); reply -> next sound median 1.4 s. App speech: 17 clips, 98.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 16, 'saved': 2, 'error': 0, 'tick': 45, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 5, 'turn_sent/voice': 3}. Keys: 8 holds (median 1203 ms), 0 taps. Retries: 2.

Commands: "Kalam, help" -> "Callum, help." (help); "कलम, पढ़ के सुनाओ" -> "Canam pard ke sunao." (read); "कलम, लास्ट लाइन हटाओ" -> "Column last line hathau." (delete); "कलम, अगला सवाल" -> "Column, a glass of water." (unknown); "Kalam, next question" -> "Callum, next question." (next); "कलम, कितना टाइम बचा" -> "Kalam, kitna time bacha." (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `d_noisy_room`: Key mode, noisy room: babble + pink noise at 15 dB SNR for question 1, then 5 dB SNR for question 2

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 225.3 s. Screens: [setup](e2e/final-1130/d_noisy_room/setup.png), [exam](e2e/final-1130/d_noisy_room/exam.png), [sheet](e2e/final-1130/d_noisy_room/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम, अगला सवाल।']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| room | yes | {'noise': {'bed': 'mix', 'snr_db': 5}} |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['पलम एग्जाम खत्म', 'कलम एग्जाम खत्म करो']; parsed [None, 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`0916fa74cfc3fcd4...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.4 s (max 5.7 s, n=3; her last word -> read-back 6.9 s; to the STT request 0.3 s, server STT 4.6 s); reply -> next sound median 1.4 s. App speech: 16 clips, 83.3 s. Prompts: {'ask_reply': 2, 'confirm_first': 1, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 2, 'error': 2, 'tick': 58, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 2}. Keys: 5 holds (median 1203 ms), 0 taps. Retries: 4.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम, अगला सवाल।" (next); "कलम, एग्ज़ाम ख़त्म" -> "पलम एग्जाम खत्म" (answer); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एग्जाम खत्म करो" (finish)

### `e_long_pauses`: Key mode pauses: 4-6 s of silence before answering (no prompt), 12 s silent while confirming (one re-ask), 18 s waiting to send with 'Auto-send after silence' set to 30 s (exactly one 'hold Space to send' at 8 s, no auto-send before her hold)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 234.2 s. Screens: [setup](e2e/final-1130/e_long_pauses/setup.png), [exam](e2e/final-1130/e_long_pauses/exam.png), [sheet](e2e/final-1130/e_long_pauses/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "खाद्यान"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 5000 ms, app spoke: []; silent 12000 ms while confirming, app spoke: ['सही है या गलत? सही हो तो स्पेस दबाकर रखिए।'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इसमें ऑक्सीजन बाहर निकलती है']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 4000 ms, app spoke: []; waited 18000 ms to send, app spoke: ['भेजना हो तो स्पेस दबाकर रखिए।'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 6000 ms, app spoke: [] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इसमें ऑक्सीजन बाहर निकलती है" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`51b00a9a2e7ca7f3...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.4 s (max 5.5 s, n=4; her last word -> read-back 6.6 s; to the STT request 0.3 s, server STT 4.7 s); reply -> next sound median 1.5 s. App speech: 15 clips, 81.0 s. Prompts: {'ask_reply': 1, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 3, 'error': 1, 'tick': 44, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 3, 'turn_reminder/silence': 1, 'turn_sent/voice': 2}. Keys: 5 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `f_short_exam`: Key mode, short exam (2 min, no extra): the 1-minute warning at a pause, then time up finishes on its own

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: time). 187.3 s. Screens: [setup](e2e/final-1130/f_short_exam/setup.png), [exam](e2e/final-1130/f_short_exam/exam.png), [sheet](e2e/final-1130/f_short_exam/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "सदन"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| wait_warning | yes | {'warning': {'minutes': 1, 'remaining_ms': 59572, 't': 60.4}, 'reminders': []} |
| command (optional) | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['कलम कितना टाइम बचा']; parsed ['time']; app said ['49 सेकंड बचे हैं।'] |
| wait_finish | yes | {'reminders': []} |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`818fe7bc907cc892...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 8.5 s (max 9.4 s, n=2; her last word -> read-back 9.2 s; to the STT request 0.8 s, server STT 7.6 s); reply -> next sound median 1.4 s. App speech: 10 clips, 58.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 33, 'sent': 2, 'hold': 2}. Turn events: {'turn_sent/key': 1, 'turn_sent/voice': 1}. Keys: 2 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time)

### `g_unknown_and_finish`: Key mode, unknown Kalam command (once 'no, do not write', once 'yes, write it'), then 'Kalam, exam khatam' + confirm

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 178.3 s. Screens: [setup](e2e/final-1130/g_unknown_and_finish/setup.png), [exam](e2e/final-1130/g_unknown_and_finish/exam.png), [sheet](e2e/final-1130/g_unknown_and_finish/sheet.png).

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

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`b6065a6127a5ebf3...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.4 s (max 5.4 s, n=2; her last word -> read-back 6.1 s; to the STT request 0.8 s, server STT 4.4 s); reply -> next sound median 1.9 s. App speech: 12 clips, 66.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 2, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 46, 'sent': 4, 'hold': 4}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 1}. Keys: 4 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, आज मौसम अच्छा है" -> "कलम आज मौसम अच्छा है" (unknown); "कलम, सूरज एक तारा है" -> "कलम सूरज एक तारा है" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `h_speech_rate`: Key mode, fast (1.3x) and slow (0.75x) speech for the answers

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 174.1 s. Screens: [setup](e2e/final-1130/h_speech_rate/setup.png), [exam](e2e/final-1130/h_speech_rate/exam.png), [sheet](e2e/final-1130/h_speech_rate/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "पूजा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय"; heard ['मानव हृदय में चार कक्ष होते हैं दो आलन और दो निलय']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय" -> "मानव हृदय में चार कक्ष होते हैं दो आलन और दो निलय" (folded WER 8%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`2c8708a640a15b73...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.5 s (max 6.7 s, n=3; her last word -> read-back 6.2 s; to the STT request 0.3 s, server STT 4.3 s); reply -> next sound median 1.4 s. App speech: 12 clips, 71.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 40, 'sent': 4, 'hold': 4}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 1}. Keys: 4 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `i_key_think_pause`: Key mode think-pause: part 1, tap Space, 20 s of quiet in a low-noise room, tap, part 2, hold Space -> exactly ONE saved line with both parts, no prompt in the pause, clock running

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 166.8 s. Screens: [setup](e2e/final-1130/i_key_think_pause/setup.png), [exam](e2e/final-1130/i_key_think_pause/exam.png), [sheet](e2e/final-1130/i_key_think_pause/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "अंदर जी"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संश्वेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`3b7bb9a9acadc6a1...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 6.7 s (max 6.8 s, n=2; her last word -> read-back 7.4 s; to the STT request 0.8 s, server STT 5.8 s); reply -> next sound median 1.4 s. App speech: 11 clips, 61.0 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 31, 'sent': 2, 'hold': 4}. Turn events: {'think_paused/key': 1, 'think_resumed/key': 1, 'turn_sent/key': 1, 'turn_sent/voice': 1}. Keys: 2 holds (median 1204 ms), 2 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `j_voice_controls`: Hands-free key mode (Space never pressed): 'Kalam, ruko' pauses, 8 s of thinking, 'Kalam, suno' resumes, 'Kalam, likho' sends every answer and command

Mode: key (hands-free) (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 204.5 s. Screens: [setup](e2e/final-1130/j_voice_controls/setup.png), [exam](e2e/final-1130/j_voice_controls/exam.png), [sheet](e2e/final-1130/j_voice_controls/sheet.png).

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

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`894fa529ad0abc3c...`); chain check True; click-to-hear ok [['media_play', '0007-answer'], ['media_playing', '0007-answer'], ['media_ended', '0007-answer'], ['media_play', '0008-reply'], ['media_playing', '0008-reply'], ['media_ended', '0008-reply']].

Latency: sentence end (send) -> read-back median 5.3 s (max 5.4 s, n=3; her last word -> read-back 8.8 s; to the STT request 0.3 s, server STT 4.8 s); reply -> next sound median 1.4 s. App speech: 14 clips, 75.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 43, 'sent': 4, 'hold': 0}. Turn events: {'think_paused/voice': 1, 'think_resumed/voice': 1, 'turn_sent/voice': 4}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

Voice turn controls: think_pause: said ['कलम, रुको'], heard [['कलम, रुको।']], ok; think_resume: said ['कलम, सुनो'], heard [['कलम, सुनो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok

### `k_auto_english`: Automatic mode (setup option): English paper, read answer, delete last line + confirm, next question, time left, finish; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 196.1 s. Screens: [setup](e2e/final-1130/k_auto_english/setup.png), [exam](e2e/final-1130/k_auto_english/exam.png), [sheet](e2e/final-1130/k_auto_english/sheet.png).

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

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`c9301a0ed4d356a8...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (end of speech) -> read-back median 2.2 s (max 2.3 s, n=3; her last word -> read-back 2.2 s; to the STT request 1.2 s, server STT 1.0 s); reply -> next sound median 1.9 s. App speech: 15 clips, 89.5 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 2, 'error': 0, 'tick': 30, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "Kalam, read answer" -> "Kellum, read answer." (read); "Kalam, delete last line" -> "Callum. Delete last line." (delete); "Kalam, next question" -> "Callum, next question." (next); "Kalam, how much time left" -> "Callum, how much time left?" (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `k_auto_hindi`: Automatic mode (setup option): Hindi paper, 1.5 s of quiet ends each sentence, a 5 s thinking pause before an answer, agla sawaal, exam khatam; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 193.3 s. Screens: [setup](e2e/final-1130/k_auto_hindi/setup.png), [exam](e2e/final-1130/k_auto_hindi/exam.png), [sheet](e2e/final-1130/k_auto_hindi/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम किरण है"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; thinking pause 5000 ms, app spoke: [] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`18897309684c96f9...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (end of speech) -> read-back median 6.1 s (max 12.6 s, n=3; her last word -> read-back 6.1 s; to the STT request 1.3 s, server STT 4.8 s); reply -> next sound median 1.9 s. App speech: 12 clips, 84.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 49, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `l_double_tap_review`: Key mode double tap (docs/ONE_KEY_V2.md): a double tap while confirming repeats the read-back; then mid-answer a double tap reviews (saved line of this question, progress, time left, 'tap Space to go on'), she stays paused, a tap goes on, part 2, hold -> ONE saved line with both parts

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 192.8 s. Screens: [setup](e2e/final-1130/l_double_tap_review/setup.png), [exam](e2e/final-1130/l_double_tap_review/exam.png), [sheet](e2e/final-1130/l_double_tap_review/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "दे दिया"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" in 2 parts; heard ['इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" -> "इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" (folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`66c33b948efa6120...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.3 s (max 5.4 s, n=3; her last word -> read-back 6.5 s; to the STT request 0.3 s, server STT 4.6 s); reply -> next sound median 1.5 s. App speech: 13 clips, 82.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 1}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 43, 'sent': 3, 'hold': 8}. Turn events: {'turn_sent/key': 2, 'turn_review/readback': 1, 'turn_review/answer': 1, 'think_resumed/key': 1, 'turn_sent/voice': 1}. Keys: 3 holds (median 1204 ms), 1 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `m_forget_to_send`: Key mode auto-send guard (docs/ONE_KEY_V2.md): she answers, then forgets the key and stays silent; the app reminds her once at 8 s, says 'bhej raha hoon' and sends at 15 s (default setting), cut at her last speech; she says 'sahi hai' and the line is saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 160.0 s. Screens: [setup](e2e/final-1130/m_forget_to_send/setup.png), [exam](e2e/final-1130/m_forget_to_send/exam.png), [sheet](e2e/final-1130/m_forget_to_send/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मोहना"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['forget'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`0cfe4e977fa28be7...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 9.8 s (max 10.9 s, n=2; her last word -> read-back 17.8 s; to the STT request 0.8 s, server STT 9.0 s); reply -> next sound median 1.4 s. App speech: 11 clips, 60.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 1, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 44, 'sent': 2, 'hold': 1}. Turn events: {'turn_reminder/silence': 1, 'turn_auto_sent/auto': 1, 'turn_sent/auto': 1, 'turn_sent/voice': 1}. Keys: 1 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `n_noisy_key_confirm`: Key mode, loud room (babble + pink noise at 5 dB SNR from the start): she confirms every read-back by holding Space; commands still by voice

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 181.3 s. Screens: [setup](e2e/final-1130/n_noisy_key_confirm/setup.png), [exam](e2e/final-1130/n_noisy_key_confirm/exam.png), [sheet](e2e/final-1130/n_noisy_key_confirm/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम, अगला सवाल।']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['पलम एग्जाम खजम', 'कलम एग्जाम खत्म करो']; parsed [None, 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`722aa9b9ab23056f...`); chain check True; click-to-hear ok [['media_play', '0003-answer'], ['media_playing', '0003-answer'], ['media_ended', '0003-answer']].

Latency: sentence end (send) -> read-back median 5.3 s (max 7.0 s, n=3; her last word -> read-back 6.7 s; to the STT request 0.3 s, server STT 4.3 s); reply -> next sound median 1.3 s. App speech: 14 clips, 77.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 12, 'saved': 2, 'error': 0, 'tick': 39, 'sent': 5, 'hold': 9}. Turn events: {'turn_sent/key': 2, 'turn_sent/voice': 3}. Keys: 9 holds (median 1203 ms), 0 taps. Retries: 2.

Commands: "कलम, कितना टाइम बचा" -> "कलम, इट नथ नथ बचा।" (time); "कलम, अगला सवाल" -> "कलम, अगला सवाल।" (next); "कलम, एग्ज़ाम ख़त्म" -> "पलम एग्जाम खजम" (answer); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम एग्जाम खत्म करो" (finish)

### `o_teacher_paper`: Key mode, a paper made by a teacher (18 questions with marks, saved through the teacher page's API): question 1, then 'Kalam, sawaal athaarah' -> she hears question 18 with its 3 marks, answers it, finishes

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 186.3 s. Screens: [setup](e2e/final-1130/o_teacher_paper/setup.png), [exam](e2e/final-1130/o_teacher_paper/exam.png), [sheet](e2e/final-1130/o_teacher_paper/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, सवाल अठारह" (+alts); heard ['कलम सवाल अट्ठारह']; parsed ['goto']; app said ['सवाल 18, 18 में से, 3 अंक: नवीकरणीय ऊर्जा के तीन स्रोत लिखिए।'] |
| answer | yes | said "सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं"; heard ['सौर ऊर्जा पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं" -> "सौर ऊर्जा पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं" (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0, '4': 0, '5': 0, '6': 0, '7': 0, '8': 0, '9': 0, '10': 0, '11': 0, '12': 0, '13': 0, '14': 0, '15': 0, '16': 0, '17': 0, '18': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`fa5da9fdea088aae...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 7.5 s (max 8.1 s, n=3; her last word -> read-back 7.6 s; to the STT request 0.3 s, server STT 6.2 s); reply -> next sound median 1.3 s. App speech: 12 clips, 77.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 45, 'sent': 4, 'hold': 4}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 1}. Keys: 4 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा" (time); "कलम, सवाल अठारह" -> "कलम सवाल अट्ठारह" (goto); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `p_bare_next`: Key mode, Hindi: two lines on question 1, then 'अगला सवाल' WITHOUT 'Kalam' moves on (a tester stayed on question 1 for 9 minutes, 2026-11-29)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 252.3 s. Screens: [setup](e2e/final-1130/p_bare_next/setup.png), [exam](e2e/final-1130/p_bare_next/exam.png), [sheet](e2e/final-1130/p_bare_next/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम चंपक है"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें पानी और कार्बन डाइऑक्साइड लगते हैं"; heard ['इसमें पानी और कार्बन डायबॉक्साइड लगते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "अगला सवाल" (+alts); heard ['कलम, अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में चार कक्ष होते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "अगला सवाल" (+alts); heard ['कलम, अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है"; heard ['वाष्पीकरण से पानी भाव बनकर ऊपर जाता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" (folded WER 0%)
- "इसमें पानी और कार्बन डाइऑक्साइड लगते हैं" -> "इसमें पानी और कार्बन डायबॉक्साइड लगते हैं" (folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में चार कक्ष होते हैं" (folded WER 0%)
- "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है" -> "वाष्पीकरण से पानी भाव बनकर ऊपर जाता है" (folded WER 12%)

Sheet: lines per question {'1': 2, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`18367791eaf71ae1...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.6 s (max 6.9 s, n=5; her last word -> read-back 7.1 s; to the STT request 0.3 s, server STT 5.1 s); reply -> next sound median 1.4 s. App speech: 16 clips, 103.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 15, 'saved': 4, 'error': 0, 'tick': 60, 'sent': 7, 'hold': 7}. Turn events: {'turn_sent/key': 6, 'turn_sent/voice': 1}. Keys: 7 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "अगला सवाल" -> "कलम, अगला सवाल" (next); "अगला सवाल" -> "कलम, अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `q_command_no_key`: Key mode, English paper: a command said on its own goes at once, Space never pressed for it ('Kalam, next' then waiting, a tester's case, 2026-11-29)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 194.5 s. Screens: [setup](e2e/final-1130/q_command_no_key/setup.png), [exam](e2e/final-1130/q_command_no_key/exam.png), [sheet](e2e/final-1130/q_command_no_key/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Harsh."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is how plants make food from sunlight"; heard ['Photosynthesis is how plants make food from sunlight.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "Kalam, next question" (+alts); heard ['Callum, next question.']; parsed ['next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| answer | yes | said "Solid, liquid and gas"; heard ['Solid, liquid and gas.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "next question" (+alts); heard ['Kalam, next question.']; parsed ['next']; app said ['Question 3 of 3: Why do we see lightning before we hear thunder?'] |
| answer | yes | said "Light travels faster than sound"; heard ['Light travels faster than sound.']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is how plants make food from sunlight" -> "Photosynthesis is how plants make food from sunlight." (folded WER 0%)
- "Solid, liquid and gas" -> "Solid, liquid and gas." (folded WER 0%)
- "Light travels faster than sound" -> "Light travels faster than sound." (folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`1a7ca64f20e19889...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 3.6 s (max 5.4 s, n=4; her last word -> read-back 4.7 s; to the STT request 0.3 s, server STT 2.8 s); reply -> next sound median 1.4 s. App speech: 15 clips, 87.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 13, 'saved': 3, 'error': 0, 'tick': 35, 'sent': 6, 'hold': 4}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 3}. Keys: 4 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "Kalam, next question" -> "Callum, next question." (next); "next question" -> "Kalam, next question." (next); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `r_maths_paper`: Key mode, maths paper (maths-hi): spoken maths becomes notation; she accepts a line only when the notation is exactly what she meant

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 366.9 s. Screens: [setup](e2e/final-1130/r_maths_paper/setup.png), [exam](e2e/final-1130/r_maths_paper/exam.png), [sheet](e2e/final-1130/r_maths_paper/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है।"; practice command help after 2 tries |
| answer | yes | said "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य"; heard ['एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "कोष्ठक खोलो एक्स प्लस चार कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस दो कोष्ठक बंद बराबर शून्य"; heard ['कोष्ठक खोलो एक्स प्लस 4 कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस 2 कोष्ठक बंद बराबर 0।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसलिए एक्स बराबर दो या एक्स बराबर माइनस चार"; heard ['इसलिए एक्स बराबर 2 या एक्स बराबर माइनस 4।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अग्ला सवाल']; parsed ['next']; app said ['सवाल 2, 4 में से, 2 अंक: ए प्लस बी, का पूरा वर्ग का विस्तार लिखिए।'] |
| answer | yes | said "ए प्लस बी का पूरा वर्ग बराबर ए का वर्ग प्लस दो ए बी प्लस बी का वर्ग"; heard ['A प्लस B का पूरा वर्ग बराबर A का वर्ग प्लस 2AB प्लस B का वर्ग।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 4 में से, 1 अंक: 144 का वर्गमूल का मान क्या है?'] |
| answer | yes | said "एक सौ चवालीस का वर्गमूल बारह है"; heard ['144 का वर्गमूल 12 है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 4, 4 में से, 2 अंक: एक त्रिभुज के तीनों कोणों का योग कितना होता है?'] |
| answer | yes | said "तीनों कोणों का योग एक सौ अस्सी डिग्री होता है"; heard ['तीनों कोनों का योग 180 डिग्री होता है।', '3 कोणों का योग 180 डिग्री होता है।', 'तीनों कोनों का योग 180 डिग्री होता है।']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एक्साम खत्म तो']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य" -> "एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0।" (folded WER 30%)
- "कोष्ठक खोलो एक्स प्लस चार कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस दो कोष्ठक बंद बराबर शून्य" -> "कोष्ठक खोलो एक्स प्लस 4 कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस 2 कोष्ठक बंद बराबर 0।" (folded WER 18%)
- "इसलिए एक्स बराबर दो या एक्स बराबर माइनस चार" -> "इसलिए एक्स बराबर 2 या एक्स बराबर माइनस 4।" (folded WER 22%)
- "ए प्लस बी का पूरा वर्ग बराबर ए का वर्ग प्लस दो ए बी प्लस बी का वर्ग" -> "A प्लस B का पूरा वर्ग बराबर A का वर्ग प्लस 2AB प्लस B का वर्ग।" (folded WER 39%)
- "एक सौ चवालीस का वर्गमूल बारह है" -> "144 का वर्गमूल 12 है।" (folded WER 57%)
- "तीनों कोणों का योग एक सौ अस्सी डिग्री होता है" -> "तीनों कोनों का योग 180 डिग्री होता है।" (folded WER 30%, unsure words [0, 1, 2, 3, 4, 5, 6, 7], all marked unsure)

Sheet: lines per question {'1': 3, '2': 1, '3': 1, '4': 1} (ok); underlined lines 1 (consistent); SHA-256 head hash ok (`fab5819eebff2e98...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (send) -> read-back median 2.3 s (max 9.7 s, n=9; her last word -> read-back 3.7 s; to the STT request 0.3 s, server STT 1.6 s); reply -> next sound median 1.4 s. App speech: 26 clips, 153.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 1, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 26, 'saved': 6, 'error': 0, 'tick': 66, 'sent': 12, 'hold': 12}. Turn events: {'turn_sent/key': 8, 'turn_sent/voice': 4}. Keys: 12 holds (median 1203 ms), 0 taps. Retries: 3.

Commands: "कलम, मदद" -> "वाल मुम्मदद" (answer); "कलम, मदद करो" -> "खलम मदद करो।" (help); "कलम, अगला सवाल" -> "कलम अग्ला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एक्साम खत्म तो" (finish)

### `s_real_voices_a`: Key mode, Hindi paper: every answer is a REAL human recording (FLEURS hi_in, 9 sentences, male and female speakers); replies and commands synthetic

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 449.3 s. Screens: [setup](e2e/final-1130/s_real_voices_a/setup.png), [exam](e2e/final-1130/s_real_voices_a/exam.png), [sheet](e2e/final-1130/s_real_voices_a/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है"; practice command help after 1 tries |
| answer | yes | said "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआँ दिखाया गया है।"; heard ['टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआं दिखाया गया है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसे केमिकल का pH कहा जाता है. आप लाल गोभी के जूस का इस्तेमाल करके एक संकेतक बना सकते हैं."; heard ['इसे केमिकल का पीएच कहा जाता है आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "कैल्शियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक, चांदी और सोने जैसी धातुएं भी हैं।"; heard ['कैल्शियम और पोटेशियम जैसे तत्वों को धातु माना जाता है बेशक चांदी और सोने जैसी धातुएं भी हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है."; heard ['सबसे नज़दीकी सिरे पर कृष्ण की मोटाई करीब सत्तर किलोमीटर है और सबसे दूर के सिरे पर यह सौ किलोमीटर है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "उन्होंने अफवाहों को “राजनीतिक बकवास और मूर्खतापूर्ण” कहा."; heard ['उन्होंने अफवाहों को राजनीतिक बख्वास और मुक्तपों कहा।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "MS, बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है, जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं."; heard ['एमएस बीमारी केंद्रीय तंत्र का तंत्र पर असर करती है जिसमें दिमांग स्पाइनल कॉड और ऑप्टिक नर्व शामिल हैं']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "यह ऑरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है, क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।"; heard ['यह अरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है क्योंकि आकाश में उस समय अंधकार सा ही रहेगा.']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफ़ारी शब्द का उपयोग किया जाता है."; heard ['विशेष रूप से सवाना पर बेहतरीन अफ्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफारी शब्द का उपयोग किया जाता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है."; heard ['यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआँ दिखाया गया है।" -> "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआं दिखाया गया है" (folded WER 0%)
- "इसे केमिकल का pH कहा जाता है. आप लाल गोभी के जूस का इस्तेमाल करके एक संकेतक बना सकते हैं." -> "इसे केमिकल का पीएच कहा जाता है आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं" (folded WER 10%)
- "कैल्शियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक, चांदी और सोने जैसी धातुएं भी हैं।" -> "कैल्शियम और पोटेशियम जैसे तत्वों को धातु माना जाता है बेशक चांदी और सोने जैसी धातुएं भी हैं" (folded WER 0%)
- "सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है." -> "सबसे नज़दीकी सिरे पर कृष्ण की मोटाई करीब सत्तर किलोमीटर है और सबसे दूर के सिरे पर यह सौ किलोमीटर है" (folded WER 14%)
- "उन्होंने अफवाहों को “राजनीतिक बकवास और मूर्खतापूर्ण” कहा." -> "उन्होंने अफवाहों को राजनीतिक बख्वास और मुक्तपों कहा।" (folded WER 12%)
- "MS, बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है, जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं." -> "एमएस बीमारी केंद्रीय तंत्र का तंत्र पर असर करती है जिसमें दिमांग स्पाइनल कॉड और ऑप्टिक नर्व शामिल हैं" (folded WER 22%)
- "यह ऑरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है, क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।" -> "यह अरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है क्योंकि आकाश में उस समय अंधकार सा ही रहेगा." (folded WER 0%)
- "विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफ़ारी शब्द का उपयोग किया जाता है." -> "विशेष रूप से सवाना पर बेहतरीन अफ्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफारी शब्द का उपयोग किया जाता है" (folded WER 0%)
- "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है." -> "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है" (folded WER 0%)

Sheet: lines per question {'1': 3, '2': 3, '3': 3} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`11a12f0d4e377ce1...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 7.1 s (max 10.7 s, n=10; her last word -> read-back 8.8 s; to the STT request 0.3 s, server STT 6.3 s); reply -> next sound median 1.4 s. App speech: 21 clips, 155.4 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 25, 'saved': 9, 'error': 0, 'tick': 120, 'sent': 12, 'hold': 12}. Turn events: {'turn_sent/key': 9, 'turn_sent/voice': 3}. Keys: 12 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

### `s_real_voices_b`: Key mode, Hindi paper: every answer is a REAL human recording (FLEURS hi_in, 9 sentences, male and female speakers); replies and commands synthetic

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 516.2 s. Screens: [setup](e2e/final-1130/s_real_voices_b/setup.png), [exam](e2e/final-1130/s_real_voices_b/exam.png), [sheet](e2e/final-1130/s_real_voices_b/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है"; practice command help after 1 tries |
| answer | yes | said "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है."; heard ['लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "महिलाएँ: यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है."; heard ['महिलाएं अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक विवाहित स्थिति के बावजूद कहती है कि वह विवाहित है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इंटरनेट, लोगों और अंतर-परस्पर संचार, दोनों के तत्वों को मिलाता है."; heard ['इंटरनेट लोगों और अंतर परस्पर संचार दोनों के तत्वों को मिलता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "हमारे ग्रह की नदियों से महासागरों में जाने वाले पानी का 20% हिस्सा अमेज़न से आता है।"; heard ['हमारे गृह की नदियों से महासागरों में जाने वाला पानी का बीस प्रतिशत हिस्सा अमेजन से आता है']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, असभ्य और अभिमानी होते हैं।"; heard ['ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं। शून्य']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "जियानकार्लो फिशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी."; heard ['जियान कार्लो फिशीचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "1963 में बाँध बनने के बाद, मौसमी बाढ़ जो पूरे नदी में तलछट फैला देगी वह रुक गई थी."; heard ['एक हजार नौ सौ तिरेसठ में बाद बनने के बाद मौसमी बाढ़ जो पूरी नदी में थलचट फैला देगी वह रुक गई थी', 'एक हजार नौ सौ तिरेसठ में बाद बनने के बाद मौसमी बाढ़ जो पूरी नदी में थलचट फैला देगी वह रुक गई थी', 'एक हजार नौ सौ तिरेसठ में बाद बनने के बाद मौसमी बाढ़ जो पूरी नदी में थलचट फैला देगी वह रुक गई थी']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| answer | yes | said "साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों."; heard ['साई के साथसाथ सभी संज्ञा शब्द हमेशा अंग्रेजी के बड़े अक्षर से ही शुरू होते हैं भले ही वे वाक्य के बीच में ही क्यों न हों']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "पुलिस अधीक्षक चंद्र शेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे."; heard ['पुलिस अधीक्षक चंद्रशेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है." -> "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है" (folded WER 0%)
- "महिलाएँ: यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है." -> "महिलाएं अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक विवाहित स्थिति के बावजूद कहती है कि वह विवाहित है" (folded WER 4%)
- "इंटरनेट, लोगों और अंतर-परस्पर संचार, दोनों के तत्वों को मिलाता है." -> "इंटरनेट लोगों और अंतर परस्पर संचार दोनों के तत्वों को मिलता है" (folded WER 18%)
- "हमारे ग्रह की नदियों से महासागरों में जाने वाले पानी का 20% हिस्सा अमेज़न से आता है।" -> "हमारे गृह की नदियों से महासागरों में जाने वाला पानी का बीस प्रतिशत हिस्सा अमेजन से आता है" (folded WER 12%)
- "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, असभ्य और अभिमानी होते हैं।" -> "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं। शून्य" (folded WER 7%)
- "जियानकार्लो फिशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी." -> "जियान कार्लो फिशीचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी।" (folded WER 10%)
- "1963 में बाँध बनने के बाद, मौसमी बाढ़ जो पूरे नदी में तलछट फैला देगी वह रुक गई थी." -> "एक हजार नौ सौ तिरेसठ में बाद बनने के बाद मौसमी बाढ़ जो पूरी नदी में थलचट फैला देगी वह रुक गई थी" (folded WER 32%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22], all marked unsure)
- "साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों." -> "साई के साथसाथ सभी संज्ञा शब्द हमेशा अंग्रेजी के बड़े अक्षर से ही शुरू होते हैं भले ही वे वाक्य के बीच में ही क्यों न हों" (folded WER 0%)
- "पुलिस अधीक्षक चंद्र शेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे." -> "पुलिस अधीक्षक चंद्रशेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे" (folded WER 10%)

Sheet: lines per question {'1': 3, '2': 3, '3': 3} (ok); underlined lines 1 (consistent); SHA-256 head hash ok (`620c6bf401177b0f...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 6.4 s (max 10.5 s, n=12; her last word -> read-back 8.1 s; to the STT request 0.3 s, server STT 5.7 s); reply -> next sound median 1.4 s. App speech: 26 clips, 179.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 1, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 30, 'saved': 9, 'error': 0, 'tick': 130, 'sent': 14, 'hold': 14}. Turn events: {'turn_sent/key': 11, 'turn_sent/voice': 3}. Keys: 14 holds (median 1203 ms), 0 taps. Retries: 2.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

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
