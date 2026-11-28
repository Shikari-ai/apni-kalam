# One-key turn control (approved by the builder, 2026-11-28)

Goal: a blind student controls her own turns with ONE key, so thinking pauses never cut her off.

## Answer turns (LISTENING)
- **Tap Space** (press < hold threshold) = **pause to think** / **resume**.
  - On pause: mic recording pauses, her partial sentence (audio + any text so far) is KEPT; app says softly "Ruk gaya. Sochiye." (en: "Paused. Take your time.").
  - While paused: no silence prompts, no timeouts, no "are you there?".
  - On resume: app says "Sun raha hoon." (en: "Listening."), listen beep, and new speech is appended to the SAME sentence (one combined clip for the server, or concatenated text of parts; prefer one combined WAV so the transcript and the sealed clip match).
- **Hold Space** for the hold threshold (default 1.0 s, adjustable 0.6-1.5 s in setup) = **send**.
  - While holding: a rising tone plays; at the threshold a "sent" chime plays, then Kalam transcribes and reads back ("Maine likha: ... Sahi hai?").
  - Releasing before the threshold = it was a tap (pause/resume), the rising tone stops.
- The big on-screen button behaves the same (pointer down/up timing), for the invigilator or a student who prefers it.
- Safety net: if she is speaking-mode (not paused) and silent for ~15 s, the app gently asks once whether to send ("Bhejna ho to Space dabaa kar rakhiye." / "Hold Space to send."). Never auto-sends in key mode.

## Confirm turns (CONFIRMING)
- She just says "sahi hai" / "galat" (short reply). Short replies auto-end after ~1 s of quiet (no key needed).

## Hands-free alternatives (students who cannot press keys)
- Voice: "Kalam, ruko" = pause, "Kalam, likho" = send (these are commands, never written into the answer).
- Setting "Turn ending": **Key (tap to pause, hold to send)** [default] | **Automatic (pause to finish)** [current behaviour: 1.5 s quiet ends a sentence].

## Clock
- The student's think-pause does NOT stop the exam clock. Only the invigilator pause (Esc) stops it.

## Tests
- Unit: tap vs hold timing classification; pause keeps partial; resume appends; send only on hold; voice ruko/likho.
- Virtual student scenario: answer part 1, tap, 20 s silence, tap, part 2, hold 1 s -> one saved line containing both parts; confirm by voice.
