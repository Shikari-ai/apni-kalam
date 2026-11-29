# Apni Kalam: virtual student, end-to-end report

Run `fix5_p_`, 2026-11-29 18:53 (local time), 254.1 s in all. App: `1bee4dc One-key v2 integration: virtual student double taps and forgets to send; squeezed-tail timing guard` + uncommitted changes in server/ or web/; container `sha256:ccdee128b07c7688beadfa678271b5dfb575dd9c9eb9cf67d706a1a54a9beccd 2026-11-29T13:18:43.741122053Z`; ear `small`, voices `{'hi': 'hi_IN-pratham-medium', 'en': 'en_US-hfc_male-medium'}`.

Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). Screenshots, traces and per-scenario JSON: `eval/e2e/fix5_p_/<scenario>/`.

**1/1 scenarios passed. 1/1 voice scenarios finished unaided** (only speech and the student's own Space key after Start; 1 in key mode, 0 in automatic mode).

## Summary

| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| `p_bare_next` | key | yes | yes | 3% / 6% | 3% | 6/6 | 4/4 | - | 0 | 5.2 s | 0 | 252.4 s |

Turn latency: key mode from the "sent" chime, automatic mode from the end of her speech (see Method). Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.

## Automatic findings (from all scenarios)

- Echo hits (the app transcribed its own voice): **0**
- Replies understood as meant (yes/no reached the machine as yes/no): **6/6**: `p_bare_next` 6/6
- Kalam commands understood as meant: **4/4** utterances.
- Space presses: 7 holds, 0 taps; presses that did nothing: **0**

## One-key turns (key mode)

| Scenario | Holds / taps / double taps | Sent by key / voice / auto | Think-pauses (key / voice) | Reviews (answer / read-back) | 'Hold Space to send' reminders | Tap acts after release | Send -> read-back | Her last word -> read-back |
|---|---|---|---|---|---|---|---|---|
| `p_bare_next` | 7 / 0 / 0 | 6 / 1 / 0 | 0 / 0 | 0 / 0 | 0 | - | 5.2 s | 6.8 s |


## Scenarios in detail

### `p_bare_next`: Key mode, Hindi: two lines on question 1, then 'अगला सवाल' WITHOUT 'Kalam' moves on (a tester stayed on question 1 for 9 minutes, 2026-11-29)

Mode: key (app ran in key). Passed: **yes**. Finished unaided: **yes** (finished by: student). 252.4 s. Screens: [setup](e2e/fix5_p_/p_bare_next/setup.png), [exam](e2e/fix5_p_/p_bare_next/exam.png), [sheet](e2e/fix5_p_/p_bare_next/sheet.png).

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

Sheet: lines per question {'1': 2, '2': 1, '3': 1} (ok); underlined lines 0 (consistent); SHA-256 head hash ok (`efd630164f0b1abb...`); chain check True; click-to-hear ok [['media_play', '0004-answer'], ['media_playing', '0004-answer'], ['media_ended', '0004-answer'], ['media_play', '0005-reply'], ['media_playing', '0005-reply'], ['media_ended', '0005-reply']].

Latency: sentence end (send) -> read-back median 5.2 s (max 6.7 s, n=5; her last word -> read-back 6.8 s; to the STT request 0.3 s, server STT 4.7 s); reply -> next sound median 1.4 s. App speech: 16 clips, 103.9 s. Prompts: {'ask_reply': 0, 'confirm_first': 0, 'gave_up': 0, 'offer_unsure': 0, 'unknown_command': 0, 'send_reminder': 0, 'think_paused': 0, 'auto_sending': 0, 'review': 0}. Earcons: {'listen': 15, 'saved': 4, 'error': 0, 'tick': 61, 'sent': 7, 'hold': 7}. Turn events: {'turn_sent/key': 6, 'turn_sent/voice': 1}. Keys: 7 holds (median 1204 ms), 0 taps. Retries: 0.

Commands: "कलम, मदद" -> "कलम, मदद।" (help); "अगला सवाल" -> "कलम, अगला सवाल" (next); "अगला सवाल" -> "कलम, अगला सवाल" (next); "कलम, एग्ज़ाम ख़त्म" -> "कलम एग्जाम खत्म" (finish)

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
