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
- Keeps the newsreader-phrase cutter as a second layer.

## Tests
- Unit (node): tap vs double vs hold classification and timing (400 ms window); review speaks saved lines + progress
  and keeps the partial; double tap in CONFIRMING repeats read-back; auto-send at 15 s only when not paused and
  speech exists; reminder at 8 s; auto-send off setting; cut-at-press buffer slicing.
- Unit (pytest): timing guard drops late invented words and keeps all real ones (synthetic tone + silence with fake
  word timestamps), no change when nothing is late.
- e2e (virtual student): new scenarios l_double_tap_review (answer part, double tap, hear review, tap, continue,
  hold) and m_forget_to_send (answer, then stay silent: app reminds at 8 s and auto-sends at 15 s, she replies
  "sahi hai"); existing 12 scenarios must still pass.
