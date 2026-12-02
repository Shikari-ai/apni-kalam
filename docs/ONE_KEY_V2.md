# One-key turn control v2 (approved by the builder, 2026-11-28 night)

Supersedes the gesture part of docs/ONE_KEY_SPEC.md. Everything not changed here stays as in ONE_KEY_SPEC.md.

## Gestures (Space key, and the big on-screen button with the same pointer timing)
- **Single tap** (press shorter than holdMs, and no second press starting within DOUBLE_MS = 400 ms of the first release)
  = pause to think / resume (unchanged behaviour). Because of the double-tap window, the pause acts ~0.4 s after the release.
- **Double tap** (two presses, each shorter than holdMs, the second starting within 400 ms of the first release)
  = **review**. Only in LISTENING (answer turns), whether thinking-paused or not:
  1. capture pauses exactly like a think-pause (her partial sentence is KEPT),
  2. the app speaks: the lines already SAVED for the current question
     (hi: "Sawaal {q}, ab tak aapne likha: {line1}. {line2}." / en: "Question {q}, so far you wrote: ...";
      if none: hi "Is sawaal ka abhi kuch nahi likha." / en "Nothing written for this question yet."),
     then progress (hi: "{done} mein se {total} sawaalon ke jawab likhe. {n} minute bache, extra time milakar." /
      en: "Answered {done} of {total} questions. {n} minutes left, including extra time."),
     then hi "Aage bolne ke liye Space dabaiye." / en "Tap Space to go on.",
  3. state stays think-paused; a single tap resumes and new speech appends to the same sentence.
  In CONFIRMING a double tap repeats the read-back of the pending sentence. Elsewhere it is ignored.
- Hold while a sentence waits for "sahi hai" (CONFIRMING) or a yes/no question waits (CONFIRM_ACTION): **yes**, as
  if she said "sahi hai" (logged `heard {reply: yes, via: key}`). The one reply a loud room cannot garble (at 5 dB
  SNR "गलत है" came out as "अरुटे", "सही है" as "गलत। गलत।"). "galat" is still said aloud. In key mode an unclear
  reply is re-asked with the hint: "सही है या गलत? सही हो तो स्पेस दबाकर रखिए।" Automatic mode has no key.
  Voice equivalents stay ("Kalam, padh ke sunao" reads the answer; "Kalam, kitna time bacha").
- **Long press** (held for holdMs, default 1000 ms, adjustable 0.6-1.5 s) = **send** (unchanged), BUT:

## Cut at press
- When a press becomes a long press, the sentence audio ends at the moment the key went DOWN, not when the hold
  threshold was reached. Audio captured during the hold is discarded (it is silence by definition: she is done).
- The rising tone and "sent" chime are unchanged.

## Auto-send guard (she forgot to press)
- Key mode, LISTENING, NOT think-paused, the current sentence contains real speech (>= 600 ms of speech) and then
  continuous silence:
  - at **8 s** of silence: one gentle reminder (existing reminder line, now at 8 s instead of 15 s),
  - at **15 s** of silence (setup option "Auto-send after silence", default 15 s, choices off / 10 / 15 / 20 / 30 s):
    the app says hi "Bhej rahi hoon." / en "Sending it." and sends exactly as a long press would
    (audio cut at the last speech + 0.5 s), then the normal read-back / "sahi hai" flow.
- Never while think-paused (a tap means she is deliberately thinking), never with an empty sentence.
- Exam clock unaffected. Log event `turn_auto_sent` {silence_ms, q, t}.

## Server timing guard (any model)
- After transcription, find when her voice actually stopped in the (trimmed) clip: the last 20 ms frame louder than
  (noise floor + 8 dB). Drop every word whose start time is later than that moment + 0.5 s. If words were dropped,
  rebuild the text from the kept words and report `late_words_removed: [text]` in the /api/stt response (and log it).
  Never drop words that start before her voice stopped. Applies to answer mode (replies/commands are short and
  already tightly gated, but applying it there too is fine if safe).
- Squeezed tail: a trailing run of 3+ words that all start after her voice stopped, crammed in at < 80 ms a word.
- Squeezed lead-in (only in a clip where the rules above already found invented words): the invented sentence often
  starts just BEFORE her voice stopped, its first words stamped impossibly fast ("कलम एग्जाम खत्म | मुख्यमंत्री
  (4 syllables in 0.04 s) ने कहा कि प्रधानमंत्री | नरेन्द्र मोदी के नेतृत्व में…"). From the first word near her voice
  end (within 0.5 s) spoken at < 30 ms a syllable to the end is cut, when at least two words of that run are that
  fast. No real word measured on our exam audio was ever under 30 ms a syllable (real speech is ~180 ms).
- Keeps the newsreader-phrase cutter as a second layer. A lone "शून्य" right before a newsreader phrase is cut with
  it, and so is a lone "समाप्त" there when it follows a finished sentence ("…होते हैं | समाप्त | प्रादेशिक समाचार…").

## Tests
- Unit (node): tap vs double vs hold classification and timing (400 ms window); review speaks saved lines + progress
  and keeps the partial; double tap in CONFIRMING repeats read-back; auto-send at 15 s only when not paused and
  speech exists; reminder at 8 s; auto-send off setting; cut-at-press buffer slicing.
- Unit (pytest): timing guard drops late invented words and keeps all real ones (synthetic tone + silence with fake
  word timestamps), no change when nothing is late.
- e2e (virtual student): new scenarios l_double_tap_review (answer part, double tap, hear review, tap, continue,
  hold) and m_forget_to_send (answer, then stay silent: app reminds at 8 s and auto-sends at 15 s, she replies
  "sahi hai"); existing 12 scenarios must still pass.

## Ctrl = a command (the builder's idea, 2026-12-02)
- **Hold Ctrl, say the command, let go.** A short low beep says "speak"; the clip is recorded apart from her sentence
  (web/audio.js startCommand / endCommand) and heard with the command vocabulary. "Kalam" is optional ("अगला सवाल").
  It is never written into her answer. A tap under 300 ms does nothing; while Ctrl is held, other keys do nothing
  (Ctrl+R cannot reload the exam). The badge shows "कमांड बोलिए / Say the command".
- Not a command ("2 गुना 3 कितना होता है"): said back, nothing written. Nothing heard: "कमांड सुनाई नहीं दी".
- Misheard ("अगला सवाल" -> "अबला सवाल"): Kalam's command phrases are scored against the clip and she is asked
  "did you say ...?" before anything moves.
- Her unsent sentence stays as it is. Info commands (time, help, where, read...) answer and she goes on; a command
  that would leave the sentence behind (next, previous, go to, skip, delete, finish) says "send what you said first".
- While a line waits for "sahi hai", info commands are answered and "सही है" said with Ctrl is still a yes.
- Spoken "Kalam, ..." commands work as before (Automatic mode has no keys).
- e2e: v_ctrl_commands (next, time, a question to Kalam, next with unsent words).
