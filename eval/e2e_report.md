# Apni Kalam: virtual student, end-to-end report

Run `docker-gpu-5dec`, 2026-12-05 02:14 (local time), 5582.1 s in all. App: `05c99a6 Room mode over HTTPS, crash resume, Koyal beside Whisper, word fixes that land`; container `sha256:c28b42e9efeb57bff21807579028930f1191d60e2be058b1e85a1e1205b0bd70 2026-12-04T19:11:00.387058934Z`; ear `small`, voices `{'hi': 'hi_IN-pratham-medium', 'en': 'en_US-hfc_male-medium'}`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/docker-gpu-5dec/<scenario>/`.

**25/25 scenarios passed. 24/24 voice scenarios finished unaided** (only speech and the student's own Space key after Start; 22 in key mode, 2 in automatic mode).

## Summary

| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | key | yes | yes | 3% / 3% | 3% | 5/5 | 4/4 | - | 0 | 0.6 s | 0 | 222.6 s |
| `b_hinglish_galat` | key | yes | yes | 0% / 22% | 0% | 5/5 | 3/3 | - | 0 | 1.2 s | 0 | 190.9 s |
| `c_english_commands` | key | yes | yes | 0% / 0% | 0% | 6/6 | 6/6 | - | 0 | 1.2 s | 0 | 225.4 s |
| `d_noisy_room` | key | yes | yes | 5% / 5% | 8% | 5/10 | 3/4 | - | 0 | 0.6 s | 6 | 238.1 s |
| `e_long_pauses` | key | yes | yes | 4% / 4% | 4% | 5/5 | 3/3 | - | 0 | 0.6 s | 0 | 215.4 s |
| `f_short_exam` | key | yes | yes | 0% / 0% | 0% | 2/2 | 2/2 | - | 0 | 0.5 s | 0 | 187.7 s |
| `g_unknown_and_finish` | key | yes | yes | 11% / 11% | 11% | 4/4 | 4/4 | - | 0 | 0.6 s | 0 | 174.9 s |
| `h_speech_rate` | key | yes | yes | 12% / 12% | 12% | 4/4 | 3/3 | - | 0 | 0.7 s | 0 | 158.9 s |
| `i_key_think_pause` | key | yes | yes | 0% / 0% | 0% | 3/3 | 2/2 | - | 0 | 0.6 s | 0 | 155.2 s |
| `j_voice_controls` | key (hands-free) | yes | yes | 4% / 4% | 4% | 4/4 | 3/3 | 5/5 | 0 | 0.5 s | 0 | 186.3 s |
| `k_auto_english` | auto | yes | yes | 0% / 0% | 0% | 5/5 | 6/6 | - | 0 | 2.2 s | 0 | 204.9 s |
| `k_auto_hindi` | auto | yes | yes | 5% / 5% | 5% | 4/4 | 3/3 | - | 0 | 1.6 s | 0 | 176.8 s |
| `l_double_tap_review` | key | yes | yes | 0% / 0% | 0% | 4/4 | 2/2 | - | 0 | 0.7 s | 0 | 171.8 s |
| `m_forget_to_send` | key | yes | yes | 0% / 0% | 0% | 3/3 | 2/2 | - | 0 | 0.7 s | 0 | 137.2 s |
| `n_noisy_key_confirm` | key | yes | yes | 5% / 5% | 8% | 0/3 | 3/3 | - | 0 | 0.5 s | 1 | 194.1 s |
| `o_teacher_paper` | key | yes | yes | 0% / 0% | 0% | 4/4 | 3/3 | - | 0 | 0.7 s | 0 | 167.1 s |
| `p_bare_next` | key | yes | yes | 3% / 3% | 3% | 6/6 | 4/4 | - | 0 | 0.6 s | 0 | 232.9 s |
| `q_command_no_key` | key | yes | yes | 0% / 0% | 0% | 5/5 | 4/4 | - | 0 | 1.1 s | 0 | 194.6 s |
| `r_maths_paper` | key | yes | yes | 25% / 31% | 28% | 9/9 | 5/6 | - | 0 | 1.7 s | 2 | 337.0 s |
| `s_real_voices_a` | key | yes | yes | 4% / 5% | 6% | 17/19 | 4/4 | - | 0 | 0.9 s | 4 | 543.5 s |
| `s_real_voices_b` | key | yes | yes | 2% / 4% | 2% | 17/24 | 4/4 | - | 0 | 0.8 s | 4 | 626.0 s |
| `t_delete_line_n` | key | yes | yes | 0% / 0% | 0% | 6/6 | 4/4 | - | 0 | 0.4 s | 0 | 204.6 s |
| `u_new_paragraph` | key | yes | yes | 0% / 0% | 0% | 5/5 | 4/4 | - | 0 | 0.4 s | 0 | 206.3 s |
| `v_ctrl_commands` | key | yes | yes | 0% / 0% | 5% | 5/5 | 2/2 | - | 0 | 0.7 s | 0 | 215.6 s |
| `z_logic_only` | logic | yes | yes | - / - | - | - | - | - | - | - | 0 | 5.8 s |

Turn latency: key mode from the "sent" chime, automatic mode from the end of her speech (see Method). Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.

Maths paper (`r_maths_paper`): the saved text keeps the model's digits ("8") where she said number words ("आठ"), and WER counts those as errors. What matters there is the notation, which the virtual student checks line by line: **5 of 6 lines exactly right the first time**; the rest were rejected with "galat" and said again.

Real human voices (`s_real_voices_a`, `s_real_voices_b`): every answer is a real person's recording from Google FLEURS hi_in (CC BY 4.0, men and women); replies and commands are synthetic. **10 of 18 answers read back word for word the first time**; **14 of 18 saved word for word** (virtual student: strict: accepts a read-back only if it is word for word what she said (spacing, punctuation and same-sounding spellings aside)).

**Saved lines exactly right, word for word: 56 of 60 (93%)**, maths excluded. "Passed" means the exam ran unaided with the right lines under each question and an intact seal; it does not mean every word was right.

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **0**
- Replies understood as meant (yes/no reached the machine as yes/no): **133/150**: `a_hindi_clean` 5/5, `b_hinglish_galat` 5/5, `c_english_commands` 6/6, `d_noisy_room` 5/10, `e_long_pauses` 5/5, `f_short_exam` 2/2, `g_unknown_and_finish` 4/4, `h_speech_rate` 4/4, `i_key_think_pause` 3/3, `j_voice_controls` 4/4, `k_auto_english` 5/5, `k_auto_hindi` 4/4, `l_double_tap_review` 4/4, `m_forget_to_send` 3/3, `n_noisy_key_confirm` 0/3, `o_teacher_paper` 4/4, `p_bare_next` 6/6, `q_command_no_key` 5/5, `r_maths_paper` 9/9, `s_real_voices_a` 17/19, `s_real_voices_b` 17/24, `t_delete_line_n` 6/6, `u_new_paragraph` 5/5, `v_ctrl_commands` 5/5
  - Misheard replies (said -> heard, times): "अशब्द नहीं असभ्य" -> "अशब्द नहीं, असभ्य।" x2; "थलचट नहीं तलछट" -> "तल चत नहीं, तल चत।" x2; "पक्ष नहीं कक्ष" -> "पाच्ने ही काच्छ" x1; "पक्ष नहीं कक्ष" -> "पाच नहीं कच।" x1; "गलत है" -> "गलते" x1; "गलत है" -> "अगलत है।" x1; "सही है" -> "को भी है।" x1; "पक्ष नहीं कक्ष" -> "कच नहीं, कच" x1; "पक्ष नहीं कक्ष" -> "बच्ने ही तच्छ" x1; "गलत है" -> "बार के" x1; "केल्सियम नहीं कैल्शियम" -> "कैल्शियम नहीं, कैल्शियम।" x1; "अरोरा नहीं ऑरोरा" -> "आरोरा नहीं, औरोरा।" x1; "अंतपरस्पर नहीं अंतरपरस्पर" -> "अंतपरस्पर नहीं, अंतरपरस्पर।" x1; "वाला नहीं वाले" -> "वाला नहीं वाले।" x1; "वाल नहीं वाले" -> "बाल नहीं बाले।" x1
- Kalam commands understood as meant: **83/85** utterances.
- Spoken turn controls (Kalam ruko / suno / likho) that took effect: **5/5**: "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, रुको" heard ['कलम, रुको।'] ok; "कलम, सुनो" heard ['कलम, सुनो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok; "कलम, लिखो" heard ['कलम, लिखो।'] ok
- Space presses: 172 holds, 3 taps; presses that did nothing: **5**: `n_noisy_key_confirm` hold (yes by key: practice name, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: read-back, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: did you say next? (yes), state CONFIRM_ACTION, registered True); `n_noisy_key_confirm` hold (yes by key: read-back, state CONFIRMING, registered True); `n_noisy_key_confirm` hold (yes by key: confirm finish, state CONFIRM_ACTION, registered True)

## One-key turns (key mode)

| Scenario | Holds / taps / double taps | Sent by key / voice / auto | Think-pauses (key / voice) | Reviews (answer / read-back) | 'Hold Space to send' reminders | Tap acts after release | Send -> read-back | Her last word -> read-back |
|---|---|---|---|---|---|---|---|---|
| `a_hindi_clean` | 8 / 0 / 0 | 4 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.6 s | 2.4 s |
| `b_hinglish_galat` | 7 / 0 / 0 | 4 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 1.2 s | 2.8 s |
| `c_english_commands` | 9 / 0 / 0 | 3 / 6 / 0 | 0 / 0 | 0 / 0 | 0 | - | 1.2 s | 2.7 s |
| `d_noisy_room` | 8 / 0 / 0 | 4 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.6 s | 2.4 s |
| `e_long_pauses` | 7 / 0 / 0 | 4 / 3 / 0 | 0 / 0 | 0 / 0 | 1 | - | 0.6 s | 2.3 s |
| `f_short_exam` | 4 / 0 / 0 | 2 / 2 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.5 s | 2.2 s |
| `g_unknown_and_finish` | 7 / 0 / 0 | 5 / 2 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.6 s | 2.5 s |
| `h_speech_rate` | 6 / 0 / 0 | 3 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.7 s | 2.3 s |
| `i_key_think_pause` | 4 / 2 / 0 | 2 / 2 / 0 | 1 / 0 | 0 / 0 | 0 | 0.4 s | 0.6 s | 2.1 s |
| `j_voice_controls` | 0 / 0 / 0 | 0 / 6 / 0 | 0 / 1 | 0 / 0 | 0 | - | 0.5 s | 4.3 s |
| `l_double_tap_review` | 5 / 1 / 2 | 3 / 2 / 0 | 0 / 0 | 1 / 1 | 0 | 0.4 s | 0.7 s | 2.3 s |
| `m_forget_to_send` | 3 / 0 / 0 | 1 / 2 / 1 | 0 / 0 | 0 / 0 | 1 | - | 0.7 s | 9.3 s |
| `n_noisy_key_confirm` | 12 / 0 / 0 | 6 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.5 s | 2.2 s |
| `o_teacher_paper` | 6 / 0 / 0 | 3 / 3 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.7 s | 2.1 s |
| `p_bare_next` | 9 / 0 / 0 | 7 / 2 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.6 s | 2.1 s |
| `q_command_no_key` | 6 / 0 / 0 | 3 / 5 / 0 | 0 / 0 | 0 / 0 | 0 | - | 1.1 s | 2.8 s |
| `r_maths_paper` | 14 / 0 / 0 | 9 / 5 / 0 | 0 / 0 | 0 / 0 | 0 | - | 1.7 s | 3.3 s |
| `s_real_voices_a` | 18 / 0 / 0 | 14 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.9 s | 2.5 s |
| `s_real_voices_b` | 18 / 0 / 0 | 14 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.8 s | 2.5 s |
| `t_delete_line_n` | 8 / 0 / 0 | 4 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.4 s | 2.1 s |
| `u_new_paragraph` | 8 / 0 / 0 | 4 / 4 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.4 s | 2.1 s |
| `v_ctrl_commands` | 5 / 0 / 0 | 3 / 2 / 0 | 0 / 0 | 0 / 0 | 0 | - | 0.7 s | 2.2 s |

- `e_long_pauses` waited 18000 ms before sending: app said ['भेजना हो तो स्पेस दबाकर रखिए।']; reminders 1; sent by itself: False.
- `i_key_think_pause` think-pause (key): 20204 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 20000 ms (running); command checks heard [].
- `i_key_think_pause` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।']
- `j_voice_controls` think-pause (voice): 8170 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 8000 ms (running); command checks heard [].
- `j_voice_controls` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।']
- `l_double_tap_review` double tap while confirming (presses [123, 123] ms, gap 151 ms): logged {'via': 'key', 'kind': 'readback', 'q': 1, 't': 36.2}; app said ['मैंने लिखा: प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं। सही है?']; read-back repeated True; still pending True.
- `l_double_tap_review` double tap while answering (presses [125, 124] ms, gap 150 ms): logged {'via': 'key', 'kind': 'answer', 'q': 1, 'lines': 1, 'was_paused': False, 't': 57.8}; app said ['सवाल 1, अब तक आपने लिखा: प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं. 3 में से एक सवाल का जवाब लिखा। 29 मिनट बचे हैं। आगे बोलने के लिए स्पेस दबाइए।']; saved lines ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।'] found at similarity [1.0]; progress True, time True, go-on True; still paused True; taken as taps [].
- `l_double_tap_review` think-pause (double): 4084 ms quiet; paused ok, resumed ok; stayed paused True; app spoke []; app log []; clock moved 4000 ms (running); command checks heard [].
- `l_double_tap_review` answer in parts, question 1: lines with every part 1, lines with any part 1 (ok): ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।', 'इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं, और ऑक्सीजन बाहर निकालती हैं।']
- `m_forget_to_send` forgot to send (5757 ms of speech, then silence, no key): app said "भेजना हो तो स्पेस दबाकर रखिए।" at +8.0 s; "भेज रहा हूँ।" at +14.8 s; reminder at 8.0 s, 'bhej raha hoon' at 14.8 s, sent chime at 15.9 s (turn_sent via auto, turn_auto_sent {'silence_ms': 15080, 'q': 1, 't': 42}); sent clip 6880 ms (cut 11800 ms off the end); heard "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।".

## Scenarios in detail

### `a_hindi_clean`: Key mode, Hindi paper, quiet room: practice, then 3 answers, every read-back 'sahi hai'

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 222.6 s. Screens: [setup](e2e/docker-gpu-5dec/a_hindi_clean/setup.png), [exam](e2e/docker-gpu-5dec/a_hindi_clean/exam.png), [sheet](e2e/docker-gpu-5dec/a_hindi_clean/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है।"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में, 4 कक्ष होते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं"; heard ['वाष्पीकरण से पानी भाप बनकर ऊपर जाता है, और बादल बनते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्जाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में, 4 कक्ष होते हैं।" (word for word; folded WER 14%)
- "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है और बादल बनते हैं" -> "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है, और बादल बनते हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`eca8ad3df2c9286f...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=4; her last word -> read-back 2.4 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.4 s. App speech: 15 clips, 122.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 13, 'saved': 3, 'error': 0, 'tick': 13, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 4}. Keys: 8 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्जाम खट्म।" (finish)

### `b_hinglish_galat`: Key mode, Hinglish paper: a 'galat' on purpose, then the corrected sentence re-said and saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 190.9 s. Screens: [setup](e2e/docker-gpu-5dec/b_hinglish_galat/setup.png), [exam](e2e/docker-gpu-5dec/b_hinglish_galat/exam.png), [sheet](e2e/docker-gpu-5dec/b_hinglish_galat/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "ऋतु वर्मा"; practice command time after 1 tries |
| answer | yes | said "फोटोसिंथेसिस के लिए पौधों को सिर्फ पानी चाहिए"; heard ['Photosynthesis के लिए, पौधों को सिर्फ़ पानी चाहिए।']; 1 attempt(s), 0 galat; sent by ['key']; scripted reply no |
| answer | yes | said "फोटोसिंथेसिस के लिए पौधों को सनलाइट, पानी और कार्बन डाइऑक्साइड चाहिए"; heard ['Photosynthesis के लिए पौधों को, Sunlight पानी, और कार्बन, Dioxide चाहिए']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: Newton का third law of motion अपने शब्दों में समझाइए।'] |
| answer | yes | said "न्यूटन का थर्ड लॉ कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है"; heard ['Newton का थर्ड law कहता है, कि हर एक्शन का बराबर और उल्टा reaction होता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्जाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "फोटोसिंथेसिस के लिए पौधों को सनलाइट, पानी और कार्बन डाइऑक्साइड चाहिए" -> "Photosynthesis के लिए पौधों को, Sunlight पानी, और कार्बन, Dioxide चाहिए" (word for word; folded WER 0%)
- "न्यूटन का थर्ड लॉ कहता है कि हर एक्शन का बराबर और उल्टा रिएक्शन होता है" -> "Newton का थर्ड law कहता है, कि हर एक्शन का बराबर और उल्टा reaction होता है।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`aba00e2073d2743f...`); chain check True; click-to-hear ok [['media_play', '0006-answer'], ['media_playing', '0006-answer'], ['media_ended', '0006-answer'], ['media_play', '0007-reply'], ['media_playing', '0007-reply'], ['media_ended', '0007-reply']].

Latency: sentence end (send) -> read-back median 1.2 s (max 1.9 s, n=4; her last word -> read-back 2.8 s; to the STT request 0.3 s, server STT 0.8 s); reply -> next sound median 1.5 s. App speech: 14 clips, 94.8 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 12, 'saved': 2, 'error': 0, 'tick': 13, 'sent': 7, 'hold': 7}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 3}. Keys: 7 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्जाम खट्म।" (finish)

### `c_english_commands`: Key mode, English paper with Hinglish commands: padh ke sunao, last line hatao + confirm, agla sawaal, kitna time bacha

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 225.4 s. Screens: [setup](e2e/docker-gpu-5dec/c_english_commands/setup.png), [exam](e2e/docker-gpu-5dec/c_english_commands/exam.png), [sheet](e2e/docker-gpu-5dec/c_english_commands/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Asher Rao."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, पढ़ के सुनाओ" (+alts); heard ['Canam pard ke sunao.']; parsed ['read']; app said ['Answer to question 1: Line 1: Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide. Line 2: Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, लास्ट लाइन हटाओ" (+alts); heard ['Column last line hathau.']; parsed ['delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['Column, a glass of water.']; parsed [None]; app said ['I could not hear that clearly in the noise. Did you say: कलम, अगला सवाल?', 'Question 2 of 3: Name the three states of matter and give one example of each.'] |
| command | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['Kalam, kitna time bacha.']; parsed ['time']; app said ['43 minutes left, including extra time.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`4fdc8485a9483306...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 1.2 s (max 1.2 s, n=3; her last word -> read-back 2.7 s; to the STT request 0.3 s, server STT 0.8 s); reply -> next sound median 1.4 s. App speech: 16 clips, 115.5 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 15, 'saved': 2, 'error': 0, 'tick': 16, 'sent': 9, 'hold': 9}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 6}. Keys: 9 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "कलम, पढ़ के सुनाओ" -> "Canam pard ke sunao." (read); "कलम, लास्ट लाइन हटाओ" -> "Column last line hathau." (delete); "कलम, अगला सवाल" -> "Column, a glass of water." (next); "कलम, कितना टाइम बचा" -> "Kalam, kitna time bacha." (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `d_noisy_room`: Key mode, noisy room: babble + pink noise at 15 dB SNR for question 1, then 5 dB SNR for question 2

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 238.1 s. Screens: [setup](e2e/docker-gpu-5dec/d_noisy_room/setup.png), [exam](e2e/docker-gpu-5dec/d_noisy_room/exam.png), [sheet](e2e/docker-gpu-5dec/d_noisy_room/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है।"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सब आए']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| room | yes | {'noise': {'bed': 'mix', 'snr_db': 5}} |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में 4 पक्ष होते हैं।', 'मानव हृदय में 4 कक्ष होते हैं।']; 2 attempt(s), 1 galat; sent by ['key', 'key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['पर हम एग्जाम फटेंगे।', 'कलम, एग्ज़ाम खत्म करो।']; parsed [None, 'finish']; app said ['एग्ज़ाम ख़त्म करें?', 'सही है या गलत? सही हो तो स्पेस दबाकर रखिए।', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में 4 कक्ष होते हैं।" (word for word; folded WER 14%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`f4b1eb2a35eb562e...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=4; her last word -> read-back 2.4 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.4 s. App speech: 20 clips, 111.0 s. Prompts: {'ask_reply': 3, 'confirm_first': 0, 'gave_up': 1, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 18, 'saved': 2, 'error': 5, 'tick': 19, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 4}. Keys: 8 holds (median 1204 ms), 0 taps. Retries: 6.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अगला सब आए" (next); "कलम, एग्ज़ाम ख़त्म" -> "पर हम एग्जाम फटेंगे।" (answer); "कलम, एग्ज़ाम ख़त्म करो" -> "कलम, एग्ज़ाम खत्म करो।" (finish)

### `e_long_pauses`: Key mode pauses: 4-6 s of silence before answering (no prompt), 12 s silent while confirming (one re-ask), 18 s waiting to send with 'Auto-send after silence' set to 30 s (exactly one 'hold Space to send' at 8 s, no auto-send before her hold)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 215.4 s. Screens: [setup](e2e/docker-gpu-5dec/e_long_pauses/setup.png), [exam](e2e/docker-gpu-5dec/e_long_pauses/exam.png), [sheet](e2e/docker-gpu-5dec/e_long_pauses/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "खाभ्या।"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 5000 ms, app spoke: []; silent 12000 ms while confirming, app spoke: ['सही है या गलत? सही हो तो स्पेस दबाकर रखिए।'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इसमें ऑक्सीजन बाहर निकलती है।']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 4000 ms, app spoke: []; waited 18000 ms to send, app spoke: ['भेजना हो तो स्पेस दबाकर रखिए।'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में, 4 कक्ष होते हैं।']; 1 attempt(s), 0 galat; sent by ['key']; thinking pause 6000 ms, app spoke: [] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इसमें ऑक्सीजन बाहर निकलती है।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में, 4 कक्ष होते हैं।" (word for word; folded WER 14%)

Sheet: lines per question {'1': 2, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`11df77d250f21515...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=4; her last word -> read-back 2.3 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.4 s. App speech: 15 clips, 90.4 s. Prompts: {'ask_reply': 1, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 3, 'error': 1, 'tick': 12, 'sent': 7, 'hold': 7}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 3, 'turn_reminder/silence': 1}. Keys: 7 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम खट्म।" (finish)

### `f_short_exam`: Key mode, short exam (2 min, no extra): the 1-minute warning at a pause, then time up finishes on its own

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: time). 187.7 s. Screens: [setup](e2e/docker-gpu-5dec/f_short_exam/setup.png), [exam](e2e/docker-gpu-5dec/f_short_exam/exam.png), [sheet](e2e/docker-gpu-5dec/f_short_exam/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "सदर"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| wait_warning | yes | {'warning': {'minutes': 1, 'remaining_ms': 59752, 't': 60.2}, 'reminders': []} |
| command (optional) | yes | said "कलम, कितना टाइम बचा" (+alts); heard ['कलम कितना टाइम बचा?']; parsed ['time']; app said ['52 सेकंड बचे हैं।'] |
| wait_finish | yes | {'reminders': []} |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`30d5a2c43ff11d0c...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.5 s (max 0.6 s, n=2; her last word -> read-back 2.2 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.5 s. App speech: 10 clips, 67.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 6, 'sent': 4, 'hold': 4}. Turn events: {'turn_sent/key': 2, 'turn_sent/voice': 2}. Keys: 4 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time)

### `g_unknown_and_finish`: Key mode, Kalam + words that are no command (a question to Kalam, a sentence): said back, nothing written; the same question without Kalam is written; then 'Kalam, exam khatam' + confirm

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 174.9 s. Screens: [setup](e2e/docker-gpu-5dec/g_unknown_and_finish/setup.png), [exam](e2e/docker-gpu-5dec/g_unknown_and_finish/exam.png), [sheet](e2e/docker-gpu-5dec/g_unknown_and_finish/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "नैहार"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, दो गुना तीन कितना होता है" (+alts); heard ['कलम दोगुना 3 कितना होता है?']; parsed ['unknown']; app said ['मैंने सुना: कलम, दोगुना 3 कितना होता है। यह कोई कमांड नहीं है, कुछ नहीं लिखा। आंसर "कलम" कहे बिना बोलिए। सारे कमांड: कलम, मदद।'] |
| command | yes | said "कलम, सूरज एक तारा है" (+alts); heard ['कलम सूरज एक तारा है।']; parsed ['unknown']; app said ['मैंने सुना: कलम, सूरज एक तारा है। यह कोई कमांड नहीं है, कुछ नहीं लिखा। आंसर "कलम" कहे बिना बोलिए। सारे कमांड: कलम, मदद।'] |
| answer | yes | said "दो गुना तीन कितना होता है"; heard ['2 गुना 3 कितना होता है?']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "दो गुना तीन कितना होता है" -> "2 गुना 3 कितना होता है?" (word for word; folded WER 33%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`936e8be57e5c4785...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=3; her last word -> read-back 2.5 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.4 s. App speech: 12 clips, 89.6 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 2, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 13, 'sent': 7, 'hold': 7}. Turn events: {'turn_sent/key': 5, 'turn_sent/voice': 2}. Keys: 7 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, दो गुना तीन कितना होता है" -> "कलम दोगुना 3 कितना होता है?" (unknown); "कलम, सूरज एक तारा है" -> "कलम सूरज एक तारा है।" (unknown); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम खट्म।" (finish)

### `h_speech_rate`: Key mode, fast (1.3x) and slow (0.75x) speech for the answers

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 158.9 s. Screens: [setup](e2e/docker-gpu-5dec/h_speech_rate/setup.png), [exam](e2e/docker-gpu-5dec/h_speech_rate/exam.png), [sheet](e2e/docker-gpu-5dec/h_speech_rate/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "पूजा"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय"; heard ['मानव हृदय में, 4 कक्ष होते हैं, 2 आलिंद और 2 निलय।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं, दो आलिंद और दो निलय" -> "मानव हृदय में, 4 कक्ष होते हैं, 2 आलिंद और 2 निलय।" (word for word; folded WER 25%, unsure words [8])

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 1 (consistent); SHA-256 head hash ok (`5b00a491ad921dcc...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.7 s (max 0.8 s, n=3; her last word -> read-back 2.3 s; to the STT request 0.3 s, server STT 0.3 s); reply -> next sound median 1.5 s. App speech: 12 clips, 82.5 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 10, 'sent': 6, 'hold': 6}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 3}. Keys: 6 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `i_key_think_pause`: Key mode think-pause: part 1, tap Space, 20 s of quiet in a low-noise room, tap, part 2, hold Space -> exactly ONE saved line with both parts, no prompt in the pause, clock running

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 155.2 s. Screens: [setup](e2e/docker-gpu-5dec/i_key_think_pause/setup.png), [exam](e2e/docker-gpu-5dec/i_key_think_pause/exam.png), [sheet](e2e/docker-gpu-5dec/i_key_think_pause/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "अंजली"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`efd9ccceeed0d084...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=2; her last word -> read-back 2.1 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.5 s. App speech: 11 clips, 69.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 7, 'sent': 4, 'hold': 6}. Turn events: {'turn_sent/key': 2, 'turn_sent/voice': 2, 'think_paused/key': 1, 'think_resumed/key': 1}. Keys: 4 holds (median 1203 ms), 2 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `j_voice_controls`: Hands-free key mode (Space never pressed): 'Kalam, ruko' pauses, 8 s of thinking, 'Kalam, suno' resumes, 'Kalam, likho' sends every answer and command

Mode: key (hands-free) (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 186.3 s. Screens: [setup](e2e/docker-gpu-5dec/j_voice_controls/setup.png), [exam](e2e/docker-gpu-5dec/j_voice_controls/exam.png), [sheet](e2e/docker-gpu-5dec/j_voice_controls/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "फ़रहार"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" in 2 parts; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['voice'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में, 4 कक्ष होते हैं।']; 1 attempt(s), 0 galat; sent by ['voice'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं और पानी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी लेते हैं, और पानी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में, 4 कक्ष होते हैं।" (word for word; folded WER 14%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`44935e2becbf7422...`); chain check True; click-to-hear ok [['media_play', '0008-answer'], ['media_playing', '0008-answer'], ['media_ended', '0008-answer'], ['media_play', '0009-reply'], ['media_playing', '0009-reply'], ['media_ended', '0009-reply']].

Latency: sentence end (send) -> read-back median 0.5 s (max 0.6 s, n=3; her last word -> read-back 4.3 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.5 s. App speech: 14 clips, 84.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 1, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 10, 'sent': 6, 'hold': 0}. Turn events: {'turn_sent/voice': 6, 'think_paused/voice': 1, 'think_resumed/voice': 1}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

Voice turn controls: send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; think_pause: said ['कलम, रुको'], heard [['कलम, रुको।']], ok; think_resume: said ['कलम, सुनो'], heard [['कलम, सुनो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok; send: said ['कलम, लिखो'], heard [['कलम, लिखो।']], ok

### `k_auto_english`: Automatic mode (setup option): English paper, read answer, delete last line + confirm, next question, time left, finish; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 204.9 s. Screens: [setup](e2e/docker-gpu-5dec/k_auto_english/setup.png), [exam](e2e/docker-gpu-5dec/k_auto_english/exam.png), [sheet](e2e/docker-gpu-5dec/k_auto_english/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Kabir."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide."; heard ['Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide.']; 1 attempt(s), 0 galat |
| answer | yes | said "Plants give out oxygen during photosynthesis."; heard ['Plants give out oxygen during photosynthesis.']; 1 attempt(s), 0 galat |
| command | yes | said "Kalam, read answer" (+alts); heard ['Kellum, read answer.']; parsed ['read']; app said ['Answer to question 1: Line 1: Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide. Line 2: Plants give out oxygen during photosynthesis.'] |
| command | yes | said "Kalam, delete last line" (+alts); heard ['Callum. Delete last line.']; parsed ['delete']; app said ['Last line: Plants give out oxygen during photosynthesis. Shall I remove it?', 'Removed. Go on.']; deleted ['Plants give out oxygen during photosynthesis.'] |
| command | yes | said "Kalam, next question" (+alts); heard ['Callum, next question.']; parsed ['next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| command | yes | said "Kalam, how much time left" (+alts); heard ['Callum, how much time left?']; parsed ['time']; app said ['28 minutes left.'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." -> "Photosynthesis is the process by which green plants make food from sunlight, water and carbon dioxide." (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`ff32b5fdfe6745aa...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (end of speech) -> read-back median 2.2 s (max 2.4 s, n=3; her last word -> read-back 2.2 s; to the STT request 1.2 s, server STT 1.0 s); reply -> next sound median 1.9 s. App speech: 15 clips, 106.0 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 2, 'error': 0, 'tick': 22, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "Kalam, read answer" -> "Kellum, read answer." (read); "Kalam, delete last line" -> "Callum. Delete last line." (delete); "Kalam, next question" -> "Callum, next question." (next); "Kalam, how much time left" -> "Callum, how much time left?" (time); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `k_auto_hindi`: Automatic mode (setup option): Hindi paper, 1.5 s of quiet ends each sentence, a 5 s thinking pause before an answer, agla sawaal, exam khatam; no key pressed

Mode: auto (app ran in auto). Passed: **yes**. Finished unaided: **yes** (finished by: student). 176.8 s. Screens: [setup](e2e/docker-gpu-5dec/k_auto_hindi/setup.png), [exam](e2e/docker-gpu-5dec/k_auto_hindi/exam.png), [sheet](e2e/docker-gpu-5dec/k_auto_hindi/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम केरण हैं।"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; thinking pause 5000 ms, app spoke: [] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में, 4 कक्ष होते हैं।']; 1 attempt(s), 0 galat |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में, 4 कक्ष होते हैं।" (word for word; folded WER 14%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`681a5ea1b5c5501f...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (end of speech) -> read-back median 1.6 s (max 1.8 s, n=3; her last word -> read-back 1.6 s; to the STT request 1.3 s, server STT 0.3 s); reply -> next sound median 2.0 s. App speech: 12 clips, 102.2 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 10, 'sent': 0, 'hold': 0}. Turn events: {}. Keys: 0 holds (median None ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `l_double_tap_review`: Key mode double tap (docs/ONE_KEY_V2.md): a double tap while confirming repeats the read-back; then mid-answer a double tap reviews (saved line of this question, progress, time left, 'tap Space to go on'), she stays paused, a tap goes on, part 2, hold -> ONE saved line with both parts

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 171.8 s. Screens: [setup](e2e/docker-gpu-5dec/l_double_tap_review/setup.png), [exam](e2e/docker-gpu-5dec/l_double_tap_review/exam.png), [sheet](e2e/docker-gpu-5dec/l_double_tap_review/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "दीया।"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" in 2 parts; heard ['इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं, और ऑक्सीजन बाहर निकालती हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्जाम खटम।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "इसमें पत्तियाँ कार्बन डाइऑक्साइड लेती हैं और ऑक्सीजन बाहर निकालती हैं" -> "इसमें पत्तियां कार्बन डाइऑक्साइड लेती हैं, और ऑक्सीजन बाहर निकालती हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`e7b50bac68441678...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.7 s (max 0.7 s, n=3; her last word -> read-back 2.3 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.4 s. App speech: 13 clips, 91.7 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 1}. Earcons: {'listen': 11, 'saved': 2, 'error': 0, 'tick': 9, 'sent': 5, 'hold': 10}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 2, 'turn_review/readback': 1, 'turn_review/answer': 1, 'think_resumed/key': 1}. Keys: 5 holds (median 1204 ms), 1 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्जाम खटम।" (finish)

### `m_forget_to_send`: Key mode auto-send guard (docs/ONE_KEY_V2.md): she answers, then forgets the key and stays silent; the app reminds her once at 8 s, says 'bhej raha hoon' and sends at 15 s (default setting), cut at her last speech; she says 'sahi hai' and the line is saved

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 137.2 s. Screens: [setup](e2e/docker-gpu-5dec/m_forget_to_send/setup.png), [exam](e2e/docker-gpu-5dec/m_forget_to_send/exam.png), [sheet](e2e/docker-gpu-5dec/m_forget_to_send/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मूना"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['forget'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`d5ee5ceb75d42af3...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.7 s (max 0.7 s, n=2; her last word -> read-back 9.3 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.5 s. App speech: 11 clips, 69.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 1, 'think_paused': 0, 'auto_sending': 1, 'review': 0}. Earcons: {'listen': 8, 'saved': 1, 'error': 0, 'tick': 7, 'sent': 4, 'hold': 3}. Turn events: {'turn_sent/key': 1, 'turn_sent/voice': 2, 'turn_reminder/silence': 1, 'turn_auto_sent/auto': 1, 'turn_sent/auto': 1}. Keys: 3 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `n_noisy_key_confirm`: Key mode, loud room (babble + pink noise at 5 dB SNR from the start): she confirms every read-back by holding Space; commands still by voice

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 194.1 s. Screens: [setup](e2e/docker-gpu-5dec/n_noisy_key_confirm/setup.png), [exam](e2e/docker-gpu-5dec/n_noisy_key_confirm/exam.png), [sheet](e2e/docker-gpu-5dec/n_noisy_key_confirm/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना खेल"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अयोध्या सदा']; parsed [None]; app said ['शोर में ठीक से नहीं सुना। क्या आपने कहा: कलम, अगला सवाल?', 'सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में 4 पक्ष होते हैं।', 'मानव हृदय में 4 कक्ष होते हैं।']; 2 attempt(s), 1 galat; sent by ['key', 'key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एग्जाम खत्म किया।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में 4 कक्ष होते हैं।" (word for word; folded WER 14%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`c1515756093f4629...`); chain check True; click-to-hear ok [['media_play', '0003-answer'], ['media_playing', '0003-answer'], ['media_ended', '0003-answer']].

Latency: sentence end (send) -> read-back median 0.5 s (max 0.7 s, n=4; her last word -> read-back 2.2 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.4 s. App speech: 17 clips, 103.3 s. Prompts: {'ask_reply': 1, 'confirm_first': 0, 'gave_up': 1, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 15, 'saved': 2, 'error': 3, 'tick': 13, 'sent': 7, 'hold': 12}. Turn events: {'turn_sent/key': 6, 'turn_sent/voice': 1}. Keys: 12 holds (median 1203 ms), 0 taps. Retries: 1.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, अगला सवाल" -> "कलम अयोध्या सदा" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म किया।" (finish)

### `o_teacher_paper`: Key mode, a paper made by a teacher (18 questions with marks, saved through the teacher page's API): question 1, then 'Kalam, sawaal athaarah' -> she hears question 18 with its 3 marks, answers it, finishes

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 167.1 s. Screens: [setup](e2e/docker-gpu-5dec/o_teacher_paper/setup.png), [exam](e2e/docker-gpu-5dec/o_teacher_paper/exam.png), [sheet](e2e/docker-gpu-5dec/o_teacher_paper/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम मीना है।"; practice command time after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, सवाल अठारह" (+alts); heard ['कलम, कल हम सवाल 18']; parsed ['goto']; app said ['सवाल 18, 18 में से, 3 अंक: नवीकरणीय ऊर्जा के तीन स्रोत लिखिए।'] |
| answer | yes | said "सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं"; heard ['सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं" -> "सौर ऊर्जा, पवन ऊर्जा और जल ऊर्जा नवीकरणीय ऊर्जा के स्रोत हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 0, '3': 0, '4': 0, '5': 0, '6': 0, '7': 0, '8': 0, '9': 0, '10': 0, '11': 0, '12': 0, '13': 0, '14': 0, '15': 0, '16': 0, '17': 0, '18': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`0f24b990ef7090e6...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.7 s (max 0.7 s, n=3; her last word -> read-back 2.1 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.4 s. App speech: 12 clips, 87.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 10, 'saved': 2, 'error': 0, 'tick': 10, 'sent': 6, 'hold': 6}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 3}. Keys: 6 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, कितना टाइम बचा" -> "कलम कितना टाइम बचा?" (time); "कलम, सवाल अठारह" -> "कलम, कल हम सवाल 18" (goto); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `p_bare_next`: Key mode, Hindi: two lines on question 1, then 'अगला सवाल' WITHOUT 'Kalam' moves on (a tester stayed on question 1 for 9 minutes, 2026-11-29)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 232.9 s. Screens: [setup](e2e/docker-gpu-5dec/p_bare_next/setup.png), [exam](e2e/docker-gpu-5dec/p_bare_next/exam.png), [sheet](e2e/docker-gpu-5dec/p_bare_next/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम चंपक है।"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें पानी और कार्बन डाइऑक्साइड लगते हैं"; heard ['इसमें पानी, और कार्बन डाइऑक्साइड लगते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "अगला सवाल" (+alts); heard ['अगला सवाल।']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "मानव हृदय में चार कक्ष होते हैं"; heard ['मानव हृदय में, 4 कक्ष होते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "अगला सवाल" (+alts); heard ['अगला सवाल।']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है"; heard ['वाष्पीकरण से पानी भाप बनकर ऊपर जाता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)
- "इसमें पानी और कार्बन डाइऑक्साइड लगते हैं" -> "इसमें पानी, और कार्बन डाइऑक्साइड लगते हैं।" (word for word; folded WER 0%)
- "मानव हृदय में चार कक्ष होते हैं" -> "मानव हृदय में, 4 कक्ष होते हैं।" (word for word; folded WER 14%)
- "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है" -> "वाष्पीकरण से पानी भाप बनकर ऊपर जाता है।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 2, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`cf0a72ee0f48cdce...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.6 s (max 0.7 s, n=5; her last word -> read-back 2.1 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.4 s. App speech: 16 clips, 125.8 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 15, 'saved': 4, 'error': 0, 'tick': 15, 'sent': 9, 'hold': 9}. Turn events: {'turn_sent/key': 7, 'turn_sent/voice': 2}. Keys: 9 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "अगला सवाल" -> "अगला सवाल।" (next); "अगला सवाल" -> "अगला सवाल।" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम खट्म।" (finish)

### `q_command_no_key`: Key mode, English paper: a command said on its own goes at once, Space never pressed for it ('Kalam, next' then waiting, a tester's case, 2026-11-29)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 194.6 s. Screens: [setup](e2e/docker-gpu-5dec/q_command_no_key/setup.png), [exam](e2e/docker-gpu-5dec/q_command_no_key/exam.png), [sheet](e2e/docker-gpu-5dec/q_command_no_key/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "My name is Harsh."; practice command help after 1 tries |
| answer | yes | said "Photosynthesis is how plants make food from sunlight"; heard ['Photosynthesis is how plants make food from sunlight.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "Kalam, next question" (+alts); heard ['Column, next question.']; parsed ['next']; app said ['Question 2 of 3: Name the three states of matter and give one example of each.'] |
| answer | yes | said "Solid, liquid and gas"; heard ['Solid, liquid and gas.']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "next question" (+alts); heard ['Kalam, next question.']; parsed ['next']; app said ['Question 3 of 3: Why do we see lightning before we hear thunder?'] |
| answer | yes | said "Light travels faster than sound"; heard ['Light travels faster than sound.']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "Kalam, finish exam" (+alts); heard ['Callum, finish exam.']; parsed ['finish']; app said ['Finish the exam?', 'Exam finished. Your answers are saved.'] |

Saved lines (what she said -> what the sheet shows):

- "Photosynthesis is how plants make food from sunlight" -> "Photosynthesis is how plants make food from sunlight." (word for word; folded WER 0%)
- "Solid, liquid and gas" -> "Solid, liquid and gas." (word for word; folded WER 0%)
- "Light travels faster than sound" -> "Light travels faster than sound." (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`e554de4e7bc2178c...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 1.1 s (max 1.2 s, n=4; her last word -> read-back 2.8 s; to the STT request 0.3 s, server STT 0.7 s); reply -> next sound median 1.4 s. App speech: 15 clips, 104.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 13, 'saved': 3, 'error': 0, 'tick': 13, 'sent': 8, 'hold': 6}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 5}. Keys: 6 holds (median 1202 ms), 0 taps. Retries: 0.

Commands: "Kalam, help" -> "Callum, help." (help); "Kalam, next question" -> "Column, next question." (next); "next question" -> "Kalam, next question." (next); "Kalam, finish exam" -> "Callum, finish exam." (finish)

### `r_maths_paper`: Key mode, maths paper (maths-hi): spoken maths becomes notation; she accepts a line only when the notation is exactly what she meant

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 337.0 s. Screens: [setup](e2e/docker-gpu-5dec/r_maths_paper/setup.png), [exam](e2e/docker-gpu-5dec/r_maths_paper/exam.png), [sheet](e2e/docker-gpu-5dec/r_maths_paper/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है।"; practice command help after 2 tries |
| answer | yes | said "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य"; heard ['एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "कोष्ठक खोलो एक्स प्लस चार कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस दो कोष्ठक बंद बराबर शून्य"; heard ['कोष्ठक खोलो एक्स प्लस 4 कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस 2 कोष्ठक बंद बराबर 0।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसलिए एक्स बराबर दो या एक्स बराबर माइनस चार"; heard ['इसलिए एक्स बराबर 2 या एक्स बराबर माइनस 4।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अग्ला सवाल']; parsed ['next']; app said ['सवाल 2, 4 में से, 2 अंक: ए प्लस बी, का पूरा वर्ग का विस्तार लिखिए।'] |
| answer | yes | said "ए प्लस बी का पूरा वर्ग बराबर ए का वर्ग प्लस दो ए बी प्लस बी का वर्ग"; heard ['A प्लस B का पूरा वर्ग बराबर A का वर्ग प्लस 2AB प्लस B का वर्ग।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अग्ला सवाल']; parsed ['next']; app said ['सवाल 3, 4 में से, 1 अंक: 144 का वर्गमूल का मान क्या है?'] |
| answer | yes | said "एक सौ चवालीस का वर्गमूल बारह है"; heard ['146 का वर्गमूल 12 है।', '144 का वर्गमूल 12 है।']; 2 attempt(s), 1 galat; sent by ['key', 'key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अग्ला सवाल']; parsed ['next']; app said ['सवाल 4, 4 में से, 2 अंक: एक त्रिभुज के तीनों कोणों का योग कितना होता है?'] |
| answer | yes | said "तीनों कोणों का योग एक सौ अस्सी डिग्री होता है"; heard ['तीनों कोणों का योग 180 डिग्री होता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम एक्साम खत्म के।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य" -> "एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0।" (word for word; folded WER 30%)
- "कोष्ठक खोलो एक्स प्लस चार कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस दो कोष्ठक बंद बराबर शून्य" -> "कोष्ठक खोलो एक्स प्लस 4 कोष्ठक बंद गुणा कोष्ठक खोलो एक्स माइनस 2 कोष्ठक बंद बराबर 0।" (word for word; folded WER 18%)
- "इसलिए एक्स बराबर दो या एक्स बराबर माइनस चार" -> "इसलिए एक्स बराबर 2 या एक्स बराबर माइनस 4।" (word for word; folded WER 22%)
- "ए प्लस बी का पूरा वर्ग बराबर ए का वर्ग प्लस दो ए बी प्लस बी का वर्ग" -> "A प्लस B का पूरा वर्ग बराबर A का वर्ग प्लस 2AB प्लस B का वर्ग।" (word for word; folded WER 17%)
- "एक सौ चवालीस का वर्गमूल बारह है" -> "144 का वर्गमूल 12 है।" (word for word; folded WER 57%)
- "तीनों कोणों का योग एक सौ अस्सी डिग्री होता है" -> "तीनों कोणों का योग 180 डिग्री होता है।" (word for word; folded WER 30%)

Sheet: lines per question {'1': 3, '2': 1, '3': 1, '4': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`01d4640effa2f009...`); chain check True; click-to-hear ok [['media_play', '0005-answer'], ['media_playing', '0005-answer'], ['media_ended', '0005-answer'], ['media_play', '0006-reply'], ['media_playing', '0006-reply'], ['media_ended', '0006-reply']].

Latency: sentence end (send) -> read-back median 1.7 s (max 2.4 s, n=8; her last word -> read-back 3.3 s; to the STT request 0.3 s, server STT 1.3 s); reply -> next sound median 1.5 s. App speech: 23 clips, 165.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 23, 'saved': 6, 'error': 0, 'tick': 31, 'sent': 14, 'hold': 14}. Turn events: {'turn_sent/key': 9, 'turn_sent/voice': 5}. Keys: 14 holds (median 1203 ms), 0 taps. Retries: 2.

Commands: "कलम, मदद" -> "वाल मुम्मदद" (answer); "कलम, मदद करो" -> "खलम मदद करो।" (help); "कलम, अगला सवाल" -> "कलम अग्ला सवाल" (next); "कलम, अगला सवाल" -> "कलम अग्ला सवाल" (next); "कलम, अगला सवाल" -> "कलम अग्ला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एक्साम खत्म के।" (finish)

### `s_real_voices_a`: Key mode, Hindi paper: every answer is a REAL human recording (FLEURS hi_in, 9 sentences, male and female speakers); replies and commands synthetic

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 543.5 s. Screens: [setup](e2e/docker-gpu-5dec/s_real_voices_a/setup.png), [exam](e2e/docker-gpu-5dec/s_real_voices_a/exam.png), [sheet](e2e/docker-gpu-5dec/s_real_voices_a/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है।"; practice command help after 1 tries |
| answer | yes | said "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआँ दिखाया गया है।"; heard ['टेलीविज़न रिपोर्टों में प्लांट से निकलने वाला सफ़ेद धुआँ दिखाया गया है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसे केमिकल का pH कहा जाता है. आप लाल गोभी के जूस का इस्तेमाल करके एक संकेतक बना सकते हैं."; heard ['इसे केमिकल का पीएच कहा जाता है। आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं।', 'इसे केमिकल का पीएच कहा जाता है। आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं।', 'इसे केमिकल का पीएच कहा जाता है। आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं।']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| answer | yes | said "कैल्शियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक, चांदी और सोने जैसी धातुएं भी हैं।"; heard ['केल्सियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक चांदी और सोने जैसी धातुएं भी हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है."; heard ['सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "उन्होंने अफवाहों को “राजनीतिक बकवास और मूर्खतापूर्ण” कहा."; heard ['उन्होंने नफाओं को राजनीतिक बकवास और मुखतापूर्ण कहा।', 'उन्होंने नफाओं को राजनीतिक बकवास और मुख्तार को कहा।', 'उन्होंने नफाओं को राजनीतिक बकवास और मुख्तार को कहा।']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| answer | yes | said "MS, बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है, जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं."; heard ['एमएस बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "यह ऑरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है, क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।"; heard ['यह अरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफ़ारी शब्द का उपयोग किया जाता है."; heard ['विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आम तौर पर सफ़ारी शब्द का उपयोग किया जाता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है."; heard ['यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ़्रीकी शहर की बजाय अरब शहर लगता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "टेलीविजन रिपोर्टों में प्लांट से निकलने वाला सफेद धुआँ दिखाया गया है।" -> "टेलीविज़न रिपोर्टों में प्लांट से निकलने वाला सफ़ेद धुआँ दिखाया गया है।" (word for word; folded WER 0%)
- "इसे केमिकल का pH कहा जाता है. आप लाल गोभी के जूस का इस्तेमाल करके एक संकेतक बना सकते हैं." -> "इसे केमिकल का पीएच कहा जाता है। आप लाल गोभी के जूस को इस्तेमाल करके एक संकेतक बना सकते हैं।" (**not word for word**; folded WER 5%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19], all marked unsure)
- "कैल्शियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक, चांदी और सोने जैसी धातुएं भी हैं।" -> "कैल्शियम और पोटैशियम जैसे तत्वों को धातु माना जाता है। बेशक चांदी और सोने जैसी धातुएं भी हैं।" (word for word; folded WER 0%)
- "सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है." -> "सबसे नज़दीकी सिरे पर क्रस्ट की मोटाई करीब 70 किलोमीटर है और सबसे दूर के सिरे पर यह 100 किलोमीटर है।" (word for word; folded WER 0%, unsure words [4])
- "उन्होंने अफवाहों को “राजनीतिक बकवास और मूर्खतापूर्ण” कहा." -> "उन्होंने नफाओं को राजनीतिक बकवास और मुख्तार को कहा।" (**not word for word**; folded WER 38%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8], all marked unsure)
- "MS, बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है, जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं." -> "एमएस बीमारी केंद्रीय तंत्रिका तंत्र पर असर करती है जिसमें दिमाग, स्पाइनल कॉर्ड और ऑप्टिक नर्व शामिल हैं।" (word for word; folded WER 0%, unsure words [12])
- "यह ऑरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है, क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।" -> "यह ऑरोरा बोरेलिस को देखने का एक अच्छा अवसर प्रदान करता है क्योंकि आकाश में उस समय अंधकार सा ही रहेगा।" (word for word; folded WER 0%)
- "विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आमतौर पर सफ़ारी शब्द का उपयोग किया जाता है." -> "विशेष रूप से सवाना पर बेहतरीन अफ़्रीकी वन्य जीवन को संपूर्ण रूप से देखने के लिए आम तौर पर सफ़ारी शब्द का उपयोग किया जाता है।" (word for word; folded WER 8%, unsure words [18])
- "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ्रीकी शहर की बजाय अरब शहर लगता है." -> "यह शहर देश के बाकी शहरों से अलग है क्योंकि यह किसी अफ़्रीकी शहर की बजाय अरब शहर लगता है।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 3, '2': 3, '3': 3} (ok); underlined lines 5 (consistent); SHA-256 head hash ok (`cc04736076edae69...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.9 s (max 1.8 s, n=14; her last word -> read-back 2.5 s; to the STT request 0.3 s, server STT 0.3 s); reply -> next sound median 1.5 s. App speech: 33 clips, 245.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 2, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 37, 'saved': 9, 'error': 0, 'tick': 45, 'sent': 18, 'hold': 18}. Turn events: {'turn_sent/key': 14, 'turn_sent/voice': 4}. Keys: 18 holds (median 1203 ms), 0 taps. Retries: 4.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `s_real_voices_b`: Key mode, Hindi paper: every answer is a REAL human recording (FLEURS hi_in, 9 sentences, male and female speakers); replies and commands synthetic

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 626.0 s. Screens: [setup](e2e/docker-gpu-5dec/s_real_voices_b/setup.png), [exam](e2e/docker-gpu-5dec/s_real_voices_b/exam.png), [sheet](e2e/docker-gpu-5dec/s_real_voices_b/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "मेरा नाम प्रिया शर्मा है।"; practice command help after 1 tries |
| answer | yes | said "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है."; heard ['लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "महिलाएँ: यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है."; heard ['महिलाएं यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इंटरनेट, लोगों और अंतर-परस्पर संचार, दोनों के तत्वों को मिलाता है."; heard ['इंटरनेट लोगों और अंत-परस्पर संचार दोनों के तत्वों को मिलाता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'] |
| answer | yes | said "हमारे ग्रह की नदियों से महासागरों में जाने वाले पानी का 20% हिस्सा अमेज़न से आता है।"; heard ['हमारे ग्रह की नदियों से महासागरों में जाने वाला पानी का 20% हिस्सा अमेज़न से आता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, असभ्य और अभिमानी होते हैं।"; heard ['ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं।', 'ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं।', 'ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं।']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| answer | yes | said "जियानकार्लो फिशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी."; heard ['जियान कार्लो फ़िशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, अगला सवाल" (+alts); heard ['कलम अगला सवाल']; parsed ['next']; app said ['सवाल 3, 3 में से: जल चक्र में वाष्पीकरण का क्या महत्व है?'] |
| answer | yes | said "1963 में बाँध बनने के बाद, मौसमी बाढ़ जो पूरे नदी में तलछट फैला देगी वह रुक गई थी."; heard ['1963 में बांध बनने के बाद मौसमी बाढ़ जो पूरे नदी में थलचट फैला देगी, वह रुक गई थी।', '1963 में बांध बनने के बाद मौसमी बाढ़ जो पूरे नदी में थलचठ फैला देगी, वह रुक गई थी।', '1963 में बांध बनने के बाद मौसमी बाढ़ जो पूरे नदी में थलचट फैला देगी, वह रुक गई थी।']; 3 attempt(s), 3 galat; sent by ['key', 'key', 'key']; written marked unsure |
| answer | yes | said "साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों."; heard ['साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "पुलिस अधीक्षक चंद्र शेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे."; heard ['पुलिस अधीक्षक चंद्रशेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे।']; 1 attempt(s), 0 galat; sent by ['key'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्जाम खटम।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है." -> "लोग यह अनुमान नहीं लगा सकते हैं कि घर लौटने वाले यात्रियों के लिए धैर्य और समझ भी आवश्यक है।" (word for word; folded WER 0%)
- "महिलाएँ: यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है." -> "महिलाएं यह अनुशंसा की जाती है कि कोई भी महिला यात्री वास्तविक वैवाहिक स्थिति के बावजूद कहती है कि वह विवाहित है।" (word for word; folded WER 0%)
- "इंटरनेट, लोगों और अंतर-परस्पर संचार, दोनों के तत्वों को मिलाता है." -> "इंटरनेट लोगों और अंतरपरस्पर संचार दोनों के तत्वों को मिलाता है।" (word for word; folded WER 0%)
- "हमारे ग्रह की नदियों से महासागरों में जाने वाले पानी का 20% हिस्सा अमेज़न से आता है।" -> "हमारे ग्रह की नदियों से महासागरों में जाने वाले पानी का 20% हिस्सा अमेज़न से आता है।" (word for word; folded WER 0%, unsure words [11])
- "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, असभ्य और अभिमानी होते हैं।" -> "ऐसा माना जाता है कि पेरिस के निवासी अहंकारी, अशब्द और अभिमानी होते हैं।" (**not word for word**; folded WER 0%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13], all marked unsure)
- "जियानकार्लो फिशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी." -> "जियान कार्लो फ़िशिचेला ने अपनी कार पर नियंत्रण खो दिया और शुरू करने के कुछ समय बाद ही दौड़ समाप्त कर दी।" (word for word; folded WER 10%)
- "1963 में बाँध बनने के बाद, मौसमी बाढ़ जो पूरे नदी में तलछट फैला देगी वह रुक गई थी." -> "1963 में बांध बनने के बाद मौसमी बाढ़ जो पूरे नदी में थलचट फैला देगी, वह रुक गई थी।" (**not word for word**; folded WER 0%, unsure words [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18], all marked unsure)
- "साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों." -> "साई के साथ-साथ सभी संज्ञा शब्द हमेशा अंग्रेज़ी के बड़े अक्षर से ही शुरू होते हैं, भले ही वे वाक्य के बीच में ही क्यों न हों।" (word for word; folded WER 0%)
- "पुलिस अधीक्षक चंद्र शेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे." -> "पुलिस अधीक्षक चंद्रशेखर सोलंकी ने कहा कि आरोपी ढके हुए चेहरे के साथ अदालत में पेश हुए थे।" (word for word; folded WER 10%)

Sheet: lines per question {'1': 3, '2': 3, '3': 3} (ok); underlined lines 3 (consistent); SHA-256 head hash ok (`30ca46f672976d13...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.8 s (max 1.1 s, n=14; her last word -> read-back 2.5 s; to the STT request 0.3 s, server STT 0.3 s); reply -> next sound median 1.5 s. App speech: 38 clips, 286.8 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 2, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 42, 'saved': 9, 'error': 4, 'tick': 55, 'sent': 18, 'hold': 18}. Turn events: {'turn_sent/key': 14, 'turn_sent/voice': 4}. Keys: 18 holds (median 1203 ms), 0 taps. Retries: 4.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, अगला सवाल" -> "कलम अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्जाम खटम।" (finish)

### `t_delete_line_n`: Key mode, Hindi paper: three lines, then "कलम, लाइन दो हटाओ" removes the middle one after her yes; the read-back is numbered

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 204.6 s. Screens: [setup](e2e/docker-gpu-5dec/t_delete_line_n/setup.png), [exam](e2e/docker-gpu-5dec/t_delete_line_n/exam.png), [sheet](e2e/docker-gpu-5dec/t_delete_line_n/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "सदर"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "यह काम रात में भी होता है"; heard ['यह काम रात में भी होता है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इसमें ऑक्सीजन बाहर निकलती है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, लाइन दो हटाओ" (+alts); heard ['कलम में लाइन 2 हटाओ।']; parsed ['delete']; app said ['लाइन 2: यह काम रात में भी होता है। हटा दूँ?', 'हटा दिया। आगे बोलिए।']; deleted ['यह काम रात में भी होता है।'] |
| command | yes | said "कलम, पढ़ के सुनाओ" (+alts); heard ['कलम, पढ़ के सुनाओ।']; parsed ['read']; app said ['सवाल 1 का जवाब: लाइन 1: प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं. लाइन 2: इसमें ऑक्सीजन बाहर निकलती है.'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम खट्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं।" (word for word; folded WER 0%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इसमें ऑक्सीजन बाहर निकलती है।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 2, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`8e0c8e44b2fbe3eb...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.4 s (max 0.8 s, n=4; her last word -> read-back 2.1 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.5 s. App speech: 14 clips, 111.1 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 3, 'error': 0, 'tick': 14, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 4}. Keys: 8 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, लाइन दो हटाओ" -> "कलम में लाइन 2 हटाओ।" (delete); "कलम, पढ़ के सुनाओ" -> "कलम, पढ़ के सुनाओ।" (read); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम खट्म।" (finish)

### `u_new_paragraph`: Key mode, Hindi paper: two lines, "कलम, नया पैराग्राफ", a third line that starts a new paragraph; the read-back says so

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 206.3 s. Screens: [setup](e2e/docker-gpu-5dec/u_new_paragraph/setup.png), [exam](e2e/docker-gpu-5dec/u_new_paragraph/exam.png), [sheet](e2e/docker-gpu-5dec/u_new_paragraph/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "सदर"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| answer | yes | said "इसमें ऑक्सीजन बाहर निकलती है"; heard ['इसमें ऑक्सीजन बाहर निकलती है।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, नया पैराग्राफ" (+alts); heard ['कलम नया पैराग्राफ']; parsed ['para']; app said ['नया पैराग्राफ। अगली लाइन नए पैराग्राफ से शुरू होगी।'] |
| answer | yes | said "रात में पौधे भोजन नहीं बनाते"; heard ['रात में पौधे भोजन नहीं बनाते।']; 1 attempt(s), 0 galat; sent by ['key'] |
| command | yes | said "कलम, पढ़ के सुनाओ" (+alts); heard ['कलम, पढ़ के सुनाओ।']; parsed ['read']; app said ['सवाल 1 का जवाब: लाइन 1: प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं. लाइन 2: इसमें ऑक्सीजन बाहर निकलती है. नया पैराग्राफ। लाइन 3: रात में पौधे भोजन नहीं बनाते.'] |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्ज़ाम ख़त्म।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से, अपना भोजन बनाते हैं।" (word for word; folded WER 0%)
- "इसमें ऑक्सीजन बाहर निकलती है" -> "इसमें ऑक्सीजन बाहर निकलती है।" (word for word; folded WER 0%)
- "रात में पौधे भोजन नहीं बनाते" -> "रात में पौधे भोजन नहीं बनाते।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 3, '2': 0, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`8e3741f87deaafbb...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.4 s (max 0.7 s, n=4; her last word -> read-back 2.1 s; to the STT request 0.3 s, server STT 0.1 s); reply -> next sound median 1.5 s. App speech: 13 clips, 114.0 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 13, 'saved': 3, 'error': 0, 'tick': 13, 'sent': 8, 'hold': 8}. Turn events: {'turn_sent/key': 4, 'turn_sent/voice': 4}. Keys: 8 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, नया पैराग्राफ" -> "कलम नया पैराग्राफ" (para); "कलम, पढ़ के सुनाओ" -> "कलम, पढ़ के सुनाओ।" (read); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्ज़ाम ख़त्म।" (finish)

### `v_ctrl_commands`: Key mode, commands by holding Ctrl (2 Dec): next question, time, a question to Kalam (not written), 'next' with unsent words (send first; her sentence stays clean), then 'Kalam, exam khatam'

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 215.6 s. Screens: [setup](e2e/docker-gpu-5dec/v_ctrl_commands/setup.png), [exam](e2e/docker-gpu-5dec/v_ctrl_commands/exam.png), [sheet](e2e/docker-gpu-5dec/v_ctrl_commands/sheet.png).

| Step | OK | Detail |
|---|---|---|
| practice | yes | name heard "आहर"; practice command help after 1 tries |
| answer | yes | said "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं"; heard ['प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।']; 1 attempt(s), 0 galat; sent by ['key'] |
| ctrl | yes | {'text': 'अगला सवाल', 'expect': 'next', 'heard': 'अबला सवाल।', 'acted': 'next', 'guess': {'cmd': 'next', 'right': True}, 'app_said': ['सवाल 2, 3 में से: मानव हृदय में कितने कक्ष होते हैं? उनके नाम बताइए।'], 'q_before': 1, 'q_after': 2, 'written': False} |
| ctrl | yes | {'text': 'कितना टाइम बचा', 'expect': 'time', 'heard': 'कितना टाइम बचा।', 'acted': 'time', 'app_said': ['28 मिनट बचे हैं।'], 'q_before': 2, 'q_after': 2, 'written': False} |
| ctrl | yes | {'text': 'दो गुना तीन कितना होता है', 'expect': 'unknown', 'heard': 'दो गुना तीन कितना होता है।', 'acted': 'unknown', 'app_said': ['मैंने सुना: दो गुना तीन कितना होता है। यह कोई कमांड नहीं है, कुछ नहीं लिखा। सारे कमांड: कलम, मदद।'], 'q_before': 2, 'q_after': 2, 'written': False} |
| ctrl | yes | {'text': 'अगला सवाल', 'expect': 'send_first', 'heard': 'अबला सवाल।', 'acted': 'send_first', 'app_said': ['पहले जो बोला है उसे भेजिए: स्पेस दबाकर रखिए। फिर कमांड दीजिए।'], 'q_before': 2, 'q_after': 2, 'written': False, 'sentence_heard': 'मानव हृदय में, 4 कक्ष होते हैं।', 'sentence_clean': True} |
| finish | yes | said "कलम, एग्ज़ाम ख़त्म" (+alts); heard ['कलम, एग्जाम खटम।']; parsed ['finish']; app said ['एग्ज़ाम ख़त्म करें?', 'एग्ज़ाम ख़त्म। आंसर सेव हो गया।'] |

Saved lines (what she said -> what the sheet shows):

- "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना खाना बनाते हैं" -> "प्रकाश संश्लेषण में, पौधे सूरज की रोशनी से अपना खाना बनाते हैं।" (word for word; folded WER 0%)

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`a029b681aefeb0d3...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 0.7 s (max 0.7 s, n=3; her last word -> read-back 2.2 s; to the STT request 0.3 s, server STT 0.2 s); reply -> next sound median 1.4 s. App speech: 16 clips, 121.3 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 1, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 14, 'saved': 2, 'error': 0, 'tick': 17, 'sent': 5, 'hold': 5}. Turn events: {'turn_sent/key': 3, 'turn_sent/voice': 2}. Keys: 5 holds (median 1203 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "फरम मदद" (help); "कलम, एग्ज़ाम ख़त्म" -> "कलम, एग्जाम खटम।" (finish)

### `z_logic_only`: LOGIC-ONLY (no audio, not a voice test): drives core.js in key mode with kalamDebug.utter text events (an utterance in LISTENING = a sent sentence) to check the flow and the sheet without the ear

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 5.8 s. Screens: [setup](e2e/docker-gpu-5dec/z_logic_only/setup.png), [exam](e2e/docker-gpu-5dec/z_logic_only/exam.png), [sheet](e2e/docker-gpu-5dec/z_logic_only/sheet.png).

Logic-only script: ok `प्रिया`, ok `सही है`, ok `कलम मदद`, ok `प्रकाश संश्लेषण में पौधे खाना बनाते हैं`, ok `सही है`, ok `यह दूसरी लाइन है`, ok `गलत`, ok `कलम पढ़ के सुनाओ`, ok `कलम अगला सवाल`, ok `चार कक्ष होते हैं`, ok `हाँ`, ok `कलम लास्ट लाइन हटाओ`, ok `हाँ`, ok `हृदय में चार कक्ष होते हैं`, ok `ठीक है`, ok `कलम आज बारिश हुई`, ok `कलम कितना टाइम बचा`, ok `कलम एग्ज़ाम ख़त्म`, ok `हाँ`

Sheet: lines per question {'1': 1, '2': 1, '3': 0} (ok); underlined lines 1 (consistent); SHA-256 head hash ok (`86668de751138a8b...`); chain check True; click-to-hear n/a .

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
