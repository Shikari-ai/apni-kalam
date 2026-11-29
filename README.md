# Apni Kalam (अपनी कलम, "my own pen")

**An offline voice exam scribe for blind and low-vision students.**

Today a blind student in India takes every exam through a human scribe: often a junior
student, sometimes paid up to ₹1,500 a paper, who may come late, may not come at all, or may
write what he understood instead of what she said. Apni Kalam replaces that scribe with a
pen that writes her exact words.

It reads each question aloud. She answers by speaking, in Hindi, English or Hinglish. It
reads every sentence back, and nothing is saved until she says *"sahi hai"*. It needs no
internet, uses no AI writer and adds, corrects and suggests nothing. Every saved line links
back to a sealed recording of her own voice.

**Made for written-answer papers:** short answers, long answers and essays in science, social
science, history, civics and languages. It writes words, not maths: equations, diagrams and
symbols are outside version one.

Built for the Scaler × Wispr Flow **"India Runs on Voice"** hackathon. Every instruction to
the coding tool was dictated with Wispr Flow (see [BUILD_LOG.md](BUILD_LOG.md)).

---

## Run it

**Try it in the browser first:** **https://apni-kalam.pages.dev/** is an online
preview (Chrome or Edge). It is the same app without its speech server, so speech goes to
Chrome's recognition and needs internet, and papers and exams are saved in your browser only.
The real product below runs fully offline with our own speech models.
(Maintainers: redeploy the preview with
`npx wrangler pages deploy web --project-name apni-kalam --branch main`.)

New to Docker, or setting it up for a school? Follow the step-by-step **[user manual](MANUAL.md)**:
installing, running an exam, the student's voice commands and keys, printing answer sheets, and fixes
for common problems.

```bash
docker compose up --build
```

Then open **http://localhost:8790** in Chrome or Edge and allow the microphone.

- No API keys, no accounts, no `.env` needed. [.env.example](.env.example) lists the optional
  settings and their defaults.
- The first build downloads the speech models (about 1.4 GB, or 2.9 GB for the GPU build; each
  file is checked by SHA-256) from Hugging Face. After that the app runs **fully offline**.
- The page shows up straight away. The first 1-2 minutes after a start, the models are still
  loading (`/api/health` says when they are ready).
- Plain `docker compose up` runs on the **CPU** on any machine. With an NVIDIA GPU, add the GPU
  file for faster recognition and the Hindi specialist model:

  ```bash
  docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
  ```

  Speed on our laptop (RTX 3050 Ti, 4 GB): an answer sentence takes about 0.7 s on the GPU and
  about 4.4 s on the CPU. A whole exam code takes about 0.5 s to check on the GPU and 2 s on the
  CPU.

## Try it in two minutes

1. Open http://localhost:8790. The home screen asks: student or teacher?
2. Press the big **I am a student** button (or Space). From here on Kalam speaks every step.
3. Kalam asks for the 6-digit exam code. Press the button once and **say all six digits**
   (*"चार सात दो नौ एक तीन"* or *"four seven two nine one three"*). If Kalam can't catch the whole
   code, it goes one digit per press: it reads each digit back, and *"गलत"* / *"wrong"* undoes
   one. Typing the digits also works. Codes never use 6 or 8, the two digits most often misheard.
   Sample codes:

   | Code | Paper |
   |---|---|
   | `472913` | Science, Hindi |
   | `540719` | Science, Hinglish |
   | `315270` | English |

4. When the code is right, the exam opens at once: Kalam names the paper, does a short practice
   (it asks her name and writes it on the answer book), then reads question 1.
5. Answer by speaking. Kalam reads the sentence back: say *"sahi hai"* to save it or *"galat"*
   to say it again.
6. End with *"Kalam, exam khatam"*. The answer sheet opens, ready to print.

Teachers use the tabs at the top:

- **Exam setup** (`/?setup`): pick a paper, time, extra time, microphone and headphones, screen
  colours and text size, then press Start.
- **Question papers** (`/teacher.html`): paste a whole paper (numbering and marks are split
  out) or type it. Every paper gets its own 6-digit code to read out in the exam hall. The same
  code works for every student in the room. Question marks can never add up to more than the
  paper's max marks.
- **Answer sheets** (`/sheets.html`): every finished exam, with the transcript, the unsure words
  marked, the exam code, and her voice behind every line.

## How she uses it (eyes closed, by voice)

| She wants to | She says (Hindi or English) |
|---|---|
| Save the sentence | *"sahi hai"* / *"haan"* / *"yes"* |
| Say it again | *"galat"* / *"nahi"* / *"no"* |
| Hear her answer so far | *"Kalam, padh ke sunao"* / *"Kalam, read answer"* |
| Delete the last line | *"Kalam, last line hatao"* |
| Move between questions | *"Kalam, agla sawal"*, *"pichhla sawal"*, *"sawal teen"*; a plain *"agla sawal"* / *"next question"* said on its own works too |
| Hear the question again | *"Kalam, sawal dobara"* |
| Ask the time left | *"Kalam, kitna time bacha?"* (counts her extra time) |
| Slower or faster speech | *"Kalam, dheere bolo"* / *"tez bolo"* |
| Switch language | *"Kalam, English mein"* / *"Hindi mein"* |
| Finish | *"Kalam, exam khatam"* (asks to confirm) |
| Help | *"Kalam, madad"* |

Every command starts with **"Kalam"**, so a command never ends up inside her answer. The one
exception is a plain *"agla sawal"* / *"next question"* said on its own, which moves on too: a
whole answer line is never just those words. After the first saved line of each question, Kalam
says how to go on.

**One-key mode** for students who want control over when a sentence ends (all on one key,
Space):

- **Tap** pauses to think. The exam clock keeps running.
- **Hold** sends the sentence.
- **Double tap** reads back what she has written for this question, with the time left.
- A **Kalam command said on its own** goes at once, with no key: *"Kalam, next question"* works the
  moment she stops speaking.
- **Arrow keys:** → next question, ← previous question, ↑ ↓ Kalam's voice louder or softer.
  Words she has said but not sent are never thrown away: Kalam asks her to send them first.
- Hands-free alternative: *"Kalam ruko"* to pause, *"Kalam suno"* to resume, *"Kalam likho"* to send.
- A guard reminds her after 8 s of silence and sends after 15 s (set or turn off at setup), so
  exam time is never lost to a forgotten key.

## Why it can be trusted

- **Her exact words.** The speech recogniser's text is never rewritten, so there's no AI
  "improving" her answer. Words the recogniser is unsure of are read back and marked on the
  printout.
- **Nothing invented in silence.** A silence filter and hallucination guards drop the phrases
  Whisper models make up in quiet audio (*"Thank you."*, radio-news lines) before she hears
  them.
- **Sealed record.** Every clip of her voice is kept. Every event goes into a hash-chained log
  (each entry carries the SHA-256 of the one before), so a changed line shows.
- **Offline.** Nothing leaves the machine, and nobody can feed her answers over the internet.

## What's inside

| Part | What it is |
|---|---|
| `server/` | FastAPI app. `asr.py`: speech recognition (faster-whisper). `tts.py`: Piper voices with an espeak-ng fallback. `store.py`: sessions, clips, hash-chained log. `papers.py`: question papers and exam codes. `fetch_models.py`: pinned, checksummed model download at build time. |
| `web/` | Plain HTML, CSS and ES modules, with no build step and no framework. `core.js`: the exam state machine (pure, unit-tested). `audio.js`: mic capture, voice detection, echo gate, devices. `lang.js`: every spoken line plus the command and digit parsers. |
| `tests/` | Node and pytest unit tests, and the end-to-end "virtual student" (below). |
| `docs/` | `CONTRACT.md` (API and design contract), one-key spec. |

**Speech models** (all open, run locally):

| Job | Model | Licence |
|---|---|---|
| Replies and commands (fast) | [Systran/faster-whisper-small](https://huggingface.co/Systran/faster-whisper-small) | MIT |
| Answers, English and exam-code digits | [Whisper large-v3-turbo, int8](https://huggingface.co/Zoont/faster-whisper-large-v3-turbo-int8-ct2) | MIT |
| Hindi and Hinglish answers (GPU build) | [vasista22 Whisper Hindi large-v2, int8](https://huggingface.co/digikar/vasista22-whisper-hindi-large-v2-ct2-int8) | Apache-2.0 |
| Kalam's voice | [Piper](https://huggingface.co/rhasspy/piper-voices) `hi_IN-pratham-medium`, `en_US-hfc_male-medium` | CC BY-NC-SA 4.0 |

**The exam code** is checked against the codes that exist on the laptop, never against every
possible number. When she says the whole code, Kalam writes it out twice (once listening for
Hindi, once for English) and also scores how well each paper's code explains the clip. A paper
opens only when a transcript is that code, or is within two digits of the best-scoring code.
Results with four synthetic voices at two speeds:

- **Real codes:** 24 of 24 opened the right paper in one go, on both the GPU and the CPU.
- **Codes no paper has:** 0 of 16 opened a paper.

If the whole code fails, she goes one digit per press. Each digit is then scored as a closed
vocabulary: only the eight digits codes use (never 6 or 8, the two most often misheard) and
*"गलत"* / *"wrong"*. On our fixed test set this gets:

- **GPU:** 148 of 156 single digits right (95%), 5 asked again, 3 wrong, about 1.7 s each.
- **CPU:** 136 of 156 right (87%), about 2.5 s each.

The test set is Hindi and English synthetic voices at three speeds plus the Windows
Indian-English voices. Free transcription got 11 of 30 single digits right for the Hindi student
voice.

## Tests (numbers from our runs)

```bash
npm test                                     # 146 front-end tests (node --test)
python -m pytest tests/test_server.py        # 69 server tests
python tests/e2e/run_all.py                  # virtual student: full exams in Chrome
```

The **virtual student** is a Playwright harness. It feeds synthetic Hindi and English student
voices into Chrome's microphone and takes whole exams against the running container: clean
room, noisy room, Hinglish, long pauses, speech rate, commands, one-key turns, forgotten sends,
teacher papers. It passes only if the exam finishes with **no human help after Start**. See
[tests/e2e/README.md](tests/e2e/README.md) and `eval/e2e_report.md`.

On real recorded Hindi speech (Google FLEURS `hi_in`, CC BY 4.0), the word error rate is 8.4%
with the Hindi model on the GPU. That model was trained on FLEURS too, so this figure is
flattering. Turbo gets 18.2% and small gets 34.6%.

## Limits (honest list)

- Version one is for students with **clear speech**. Speech affected by cerebral palsy needs its
  own testing before anyone should rely on it.
- Most of our testing used synthetic voices. Real students still have to try it.
- It is a prototype for homework and school unit tests, not yet approved by any exam board.
- Hindi and English only for now.
- Words only: maths equations, chemical formulas, diagrams and maps are not supported yet.
- The Piper voices are CC BY-NC-SA (non-commercial). A commercial launch needs other voices.

## Settings

All optional. Copy `.env.example` to `.env` to change them.

| Variable | Default | Meaning |
|---|---|---|
| `APP_PORT` | `8790` | Host port |
| `ASR_MODEL` | `small` | Fast ear for replies and commands |
| `ASR_ANSWER_MODEL` | `turbo-int8` | Accurate ear for answers (`none` on a very slow machine) |
| `ASR_HINDI_MODEL` | `hindi-large-v2-vasista22` | Hindi specialist (used only on a GPU) |
| `ASR_DEVICE` | `auto` | `auto` = GPU if usable, else CPU |
| `ASR_THREADS` | `8` | CPU threads for recognition |
