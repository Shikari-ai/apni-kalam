# Apni Kalam (अपनी कलम, "my own pen")

**An offline voice exam scribe for blind and low-vision students.**

**Demo video (2:58):** [youtu.be/zaLcVmyvCqk](https://youtu.be/zaLcVmyvCqk). One continuous take of
the real app on a laptop GPU, a full exam by voice, then a maths paper. Hindi, with English captions.

Today a blind student in India takes every exam through a human scribe: often a junior
student, sometimes paid up to ₹1,500 a paper, who may come late, may not come at all, or may
write what he understood instead of what she said. Apni Kalam replaces that scribe with a
pen that writes her exact words.

It reads each question aloud. She answers by speaking, in Hindi, English or Hinglish. It
reads every sentence back, and nothing is saved until she says *"sahi hai"*. It needs no
internet, uses no AI writer and adds, corrects and suggests nothing. Every saved line links
back to a sealed recording of her own voice.

**Made for written-answer papers and for maths.** Short answers, long answers and essays in
science, social science, history, civics and languages. On a maths paper, spoken maths is
written as notation: *"एक्स का वर्ग प्लस दो एक्स बराबर आठ"* goes on the answer book as
**x² + 2x = 8** and is read back to her in words. Diagrams, graphs and constructions still need a
human scribe.

Built for the Scaler × Wispr Flow **"India Runs on Voice"** hackathon. Every instruction to
the coding tool was dictated with Wispr Flow (see [BUILD_LOG.md](BUILD_LOG.md)).

## New on this branch (2 Dec 2026)

- **A faster, more accurate Hindi ear: Koyal 120M** ([adalat-ai](https://huggingface.co/adalat-ai/koyal-hi-120m-1.0),
  CC-BY-4.0, see `web/credits.txt`), run by **sherpa-onnx** (no PyTorch): fp32 on an NVIDIA GPU, int8 on a CPU.
  Real Hindi speech (FLEURS, 418 clips; both models were trained on FLEURS): Koyal **8.6%** words wrong (strict) /
  6.0% (folded), the Whisper Hindi model about 11.1% strict on its own and 11.7% / 8.7% through the app
  (`eval/koyal_sherpa_parity.md`). In the 19 pure-Hindi exams: Kalam's ear takes
  **0.22 s** per answer on the GPU (median) and she waits **0.6 s** after sending (GPU) or **1.0 s** (CPU only); first
  read-back right 33/34 (computer voices) and 8/18 (real recorded voices). Without Koyal's files, Hindi answers use Whisper as before.
- **A language watcher** (`server/langroute.py`): Hindi answers stay on Koyal; an English sentence on a Hindi paper goes
  to the English model, which picks the language itself and never translates. Hinglish stays on Koyal: on our clips it
  got more Hinglish words right than Whisper (91% vs 80%; `eval/langroute_eval.md`). Koyal is not trained for mixed speech.
- **English words inside Hindi answers** (3 Dec, `server/hinglish.py`): Koyal spells some English words oddly
  ("फ़ोटोसिंथिस", "रेगेक्शन"). When an answer has such a word, turbo hears it once more (with the question as a hint)
  and only its English words that sound like Koyal's odd ones are taken ("Photosynthesis", "reaction"); Koyal's Hindi
  words stay. GPU only by default (`ASR_HINGLISH_WORDS`). Measured on 200 Hinglish + 100 Hindi lines of the
  author's audio series, 43 exam-style Hinglish answers and 100 real FLEURS recordings (`eval/series_hinglish.md`):
  exam-style answers right word for word 23 -> 24 of 43; real pure-Hindi speech changed in 1 line of 100; turbo
  alone is 3x worse on real Hindi (18% vs 6% words wrong), so it never replaces Koyal's Hindi.
- **Never a translation** (3 Dec): on real interviews of blind women answering in Hinglish, the language watcher sent
  some answers to the English model, which wrote an English TRANSLATION ("My mom was telling me to go to school..."
  for "मेरी मॉम बोलती थी स्कूल में जाके..."). Now an answer with Hindi grammar (है, के, में, नहीं, था...) stays on
  Koyal, and the English model's text is used only if it lines up with what Koyal heard. Hindi grammar in Koyal's
  text: 0 of 30 English exam sentences, 42 of 43 Hinglish and 30 of 30 Hindi answers (`eval/lane_agree_check.py`).
- **No words past the end** (3 Dec): on interview clips cut mid-sentence Koyal kept writing after the audio stopped
  ("...लेकिन उसके बाद उसको पढ़ाई करना चाहता हूँ" where turbo heard "...लेकिन उसके"). Koyal now hears each answer with a
  short fade and 0.3 s of silence after it: 110 fewer invented words on 259 interview clips (24.7% -> 22.1% words
  different from YouTube's captions), FLEURS and exam clips unchanged (`eval/koyal_pad_eval.py`). A steady beep or
  hum is dropped before any ear hears it (`asr.steady_tone`: tones score 1.0, real speech at most 0.77).
- **The paper's spelling** (3 Dec, `server/paperwords.py`): a word of a Hindi answer that sounds like a word of the
  question (or the teacher's key words) is written the paper's way: "कोनों" -> "कोणों", "3 कोणों" -> "तीनों कोणों" when the
  question says "तीनों कोणों" (the maths exam failed that line in every version, the submitted one too). A word that
  is not plain Hindi and sounds like a school-subject word gets that word's usual spelling ("डाइवोक्साइड" ->
  "डाइऑक्साइड"; `server/subject_words.txt`). Respelling only: never a word added or dropped. On every saved ear
  output (418 FLEURS, 300 series, 73 exam-style lines) it changed 8 lines, all closer to what was said, 5 now word for
  word (`eval/paperwords_check.py`). `ASR_PAPER_WORDS=off` turns it off.
- **A command that lost its "Kalam"**: a 1-3 word clip ending like a command ("वाला मूमादद" for "कलम, मदद") gets its
  command phrases scored even in a quiet room; Kalam asks "did you say ...?" before acting.
- **Commands by key: hold Ctrl, say the command, let go.** "Kalam" is optional; it is never written into her answer.
- **Everything after "Kalam" is a command, never her answer.** A command Kalam does not know is said back and nothing is
  written; what she says without "Kalam" is her answer, questions included.
- **Access:** the server answers only this laptop (`APP_BIND`); each exam has a secret key, so only its own tab can add
  to it; an optional **teacher PIN** (Teacher page, "Teacher PIN…") guards papers and past exams.
- **Your own voice as a test set:** `/record.html` (read 45 sentences), `tools/collect_own_voice.py`, `eval/own_voice_eval.py`.

**Contents:** [Run it](#run-it) · [Try it in two minutes](#try-it-in-two-minutes) ·
[How she uses it](#how-she-uses-it-eyes-closed-by-voice) · [How it works](#how-it-works-the-technical-part) ·
[Why several models](#2-why-one-model-is-not-enough) · [Problems and fixes](#4-the-hard-problems-and-how-each-is-solved) ·
[Numbers](#5-every-number-in-one-place) · [Code map](#whats-inside) · [Tests](#tests) · [Limits](#limits-honest-list) ·
[Settings](#settings)

## Straight answers (the questions judges ask)

| Question | Answer |
|---|---|
| **Does it need an NVIDIA GPU?** | **No.** Plain `docker compose up` is CPU-only and works on any machine. The GPU is an optional extra file (`docker-compose.gpu.yml`), and the server falls back to the CPU by itself (`ASR_DEVICE=auto`). |
| **Which model runs on a CPU?** | Whisper **small** for replies, commands and the exam code, and **large-v3-turbo** for answers. The 1.5B Hindi large-v2 model loads **only on a GPU**. Measured in full exams on a fresh clone (our laptop's CPU): she waits about **7 s** from sending a sentence to hearing it read back (about 8 s on a maths paper), and about 1.8 s after a *"sahi hai"*. **Hindi is less accurate on a CPU:** turbo gets about 18% of words wrong on real Hindi speech (FLEURS) against 8.4% for the GPU's Hindi model, so she says *galat* more often; every line is still read back before it is written. |
| **Is that wait usable?** | It is the wait for the read-back after a whole sentence; a human scribe takes longer to write the sentence down. On our laptop GPU the same wait is about 2 s for English and maths and about 5 s for Hindi (the most accurate, and slowest, model). |
| **Does it run on a Mac?** | Yes, with the same `docker compose up`: it runs on the Mac's own processor in CPU mode (Docker cannot reach Apple's GPU). We have not measured a Mac yet. |
| **Will it run on an old school PC (i3, 4 GB RAM)?** | Not measured yet, and it may be tight. On disk the CPU image is 3.55 GB, of which 1.4 GB is the speech models; the GPU build is 10.1 GB because it carries NVIDIA's CUDA libraries. The running GPU server uses about 1.7 GB of RAM. With Windows, Docker and Chrome on 4 GB that is tight. Next for old PCs: a smaller Indian-language model (AI4Bharat IndicConformer on ONNX), measured on the same clips, and a one-click installer without Docker. |
| **Isn't Python too slow?** | The speech models do not run in Python. faster-whisper runs them on CTranslate2, a native C++ engine with int8 weights; Python (FastAPI) only passes the audio in and the text out. The wait comes from the model's size, so the next step for old PCs is a smaller model, not a rewrite in another language. |
| **What about exam-hall noise?** | Three layers. The page's voice detection measures the room's noise floor and moves it up when the room gets louder; the server runs Silero voice detection inside faster-whisper; and in key mode she holds Space, so she decides when a sentence ends. Two full exams with crowd chatter and hiss mixed in (15 dB and 5 dB) pass with no help. When a command is lost in very loud noise, the clip is scored against Kalam's own command list and Kalam asks *"did you say …?"*; nothing moves without her yes. That check takes under 1 s on a GPU and about 6 s on a CPU, and runs only when a command is lost in noise. Not yet tried in a real noisy hall. |
| **Who pays for it?** | Students never pay, and government schools run it free. Exam bodies pay: in Aug 2025 UPSC, SSC and NTA were asked to build their own scribe pools, and that revision now waits for a "suitable digital system". Also university exam cells, boards, private schools and coaching institutes: a yearly licence per exam centre for setup, invigilator training, support and checking the sealed log. There is no cloud bill per exam. Pitch deck, slide 13. |
| **Does any audio go to the cloud?** | **Never, in the exam app.** It is strictly offline and needs no internet after the first build. If its speech server is not running, the page says so and listens to nothing; it never falls back to an online service. The separate **browser preview** at [apni-kalam.pages.dev](https://apni-kalam.pages.dev), made only for trying the flow without installing, uses Chrome's online speech recognition and says so on screen. |
| **Were the tests only synthetic voices?** | No. Recognition was measured on **418 real recorded human Hindi clips** (Google FLEURS): 8.4% word errors with the Hindi model on a GPU. That is a best case, because that model was trained on FLEURS too; turbo, which never was, gets 18.2%. Two full exams were taken with **every answer a real person's recording** (9 men, 9 women); every line is read back to her before it is written. **The builder took 3 exams with eyes covered** (12 lines, 4 sent back with *galat*, 15 voice commands); the bugs his first two found were fixed the same night. The other full-exam tests use offline Piper and Windows voices, in quiet and noisy rooms. Trials with blind students are the next step. |
| **Must she say exactly "sahi hai"?** | No. *haan, haan ji, theek hai, bilkul, yes, ok, likho, likh do, yahi likho* all save the line; *galat, nahi, no, wrong, mat* reject it. A reject word always wins. |
| **Can it do maths?** | Yes, on maths papers: spoken maths is written as notation (x² + 2x = 8) and read back in words. 22-24 of 25 test sentences right across runs; a full maths exam runs with no human help on the GPU and on a CPU. Diagrams still need a human scribe. |
| **Is it just a wrapper around Whisper?** | The models are open Whisper checkpoints; the product is what makes them safe in an exam: the read-back loop, closed-vocabulary exam codes, silence and timing guards against invented words, the echo gate, one-key turns, maths notation, and a hash-sealed answer book with her voice behind every line. See [How it works](#how-it-works-the-technical-part). |

---

## Run it

**The exam app is strictly offline, with nothing to sign up for:** it runs on the exam laptop itself, and her
voice never leaves that laptop.

**Just want to try the flow?** Open the browser preview at **https://apni-kalam.pages.dev** in Chrome or Edge
(type the exam code `472913` or say it). It is the same app, but with no speech server there it uses Chrome's
online speech recognition, and says so on screen. It is for trying things out, never for a real exam. Teacher
papers made in the preview stay in that browser.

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

- **On a Mac:** the same `docker compose up` works. The base image and the speech engine have
  Apple-silicon (arm64) builds, so it runs natively on the Mac's own processor, in CPU mode, because
  Docker cannot reach Apple's GPU. We have not measured a Mac yet. A native Apple-silicon build
  (MLX or whisper.cpp with Metal) is on the roadmap.

Speed on our laptop (RTX 3050 Ti, 4 GB) is in [the numbers table](#5-every-number-in-one-place).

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
   | `531974` | **Maths, Hindi** (spoken maths becomes notation) |

4. When the code is right, the exam opens at once: Kalam names the paper, does a short practice
   (it asks her name and writes it on the answer book), then reads question 1.
5. Answer by speaking. Kalam reads the sentence back: say *"sahi hai"* to save it or *"galat"*
   to say it again.
6. End with *"Kalam, exam khatam"*. The answer sheet opens, ready to print or save as PDF.

Teachers use the tabs at the top:

- **Exam setup** (`/?setup`): pick a paper, time, extra time, microphone and headphones, screen
  colours and text size, then press Start.
- **Question papers** (`/teacher.html`): paste a whole paper (numbering and marks are split
  out) or type it. Every paper gets its own 6-digit code to read out in the exam hall. The same
  code works for every student in the room. Question marks can never add up to more than the
  paper's max marks. **Maths paper** is ticked by itself when the title says Maths or गणित.
- **Answer sheets** (`/sheets.html`): every finished exam, with the transcript, the unsure words
  marked, the exam code, and her voice behind every line.

## How she uses it (eyes closed, by voice)

| She wants to | She says (Hindi or English) |
|---|---|
| Save the sentence | *"sahi hai"* / *"haan"* / *"yes"* |
| Say it again | *"galat"* / *"nahi"* / *"no"* |
| Hear her answer so far | *"Kalam, padh ke sunao"* / *"Kalam, read answer"* |
| Delete the last line | *"Kalam, last line hatao"* |
| Delete any line of this question | *"Kalam, line do hatao"* / *"doosri line hatao"* / *"delete line two"*: Kalam reads that line and asks first; *"padh ke sunao"* reads the lines with their numbers |
| Start a new paragraph | *"Kalam, naya paragraph"* / *"new paragraph"*: her next line starts it (a gap and an indent on the answer book; the read-back says "naya paragraph") |
| Move between questions | *"Kalam, agla sawal"*, *"pichhla sawal"*, *"sawal teen"*; a plain *"agla sawal"* / *"next question"* said on its own works too |
| Hear the question again | *"Kalam, sawal dobara"* |
| Ask the time left | *"Kalam, kitna time bacha?"* (counts her extra time) |
| Slower or faster speech | *"Kalam, dheere bolo"* / *"tez bolo"* |
| Switch language | *"Kalam, English mein"* / *"Hindi mein"* |
| Finish | *"Kalam, exam khatam"* (asks to confirm) |
| Help | *"Kalam, madad"* |
| Any command, by key | **Hold Ctrl**, say it (*"agla sawal"*, *"kitna time bacha"*; "Kalam" optional), let go. Never written into her answer; with words not sent yet, Kalam asks her to send them first |

Every command starts with **"Kalam"**, so a command never ends up inside her answer. The one
exception is a plain *"agla sawal"* / *"next question"* said on its own, which moves on too: a
whole answer line is never just those words. After the first saved line of each question, Kalam
says how to go on.

**One-key mode** for students who want control over when a sentence ends (all on one key,
Space):

- **Tap** pauses to think. The exam clock keeps running.
- **Hold** (1 s by default, 0.6-1.5 s at setup) sends the sentence.
- **Double tap** (within 400 ms) reads back what she has written for this question, with the time left.
- A **Kalam command said on its own** goes at once, with no key: *"Kalam, next question"* works the
  moment she stops speaking.
- **Arrow keys:** → next question, ← previous question, ↑ ↓ Kalam's voice louder or softer.
  Words she has said but not sent are never thrown away: Kalam asks her to send them first.
- Hands-free alternative: *"Kalam ruko"* to pause, *"Kalam suno"* to resume, *"Kalam likho"* to send.
- A guard reminds her after 8 s of silence and sends after 15 s (set or turn off at setup), so
  exam time is never lost to a forgotten key.

**Maths, said the way she would say it to a scribe** (Hindi, English or a mix):

| She says | Written |
|---|---|
| एक्स, वाई, ए, बी, सी … (or x, y, a, b) | x, y, a, b, c |
| प्लस · माइनस · गुणा / times · भाग / divided by | + · − · × · ÷ |
| बराबर / इक्वल्स / equals · बराबर नहीं | = · ≠ |
| बटा / बाय / by / over (*"दो बटा तीन"*, *"ए बाय बी"*) | 2/3 · a/b |
| का वर्ग / स्क्वायर / square / squared · का घन / क्यूब / cubed · की घात / to the power | x² · x³ · xⁿ |
| … का पूरा वर्ग / whole squared (*"ए प्लस बी का पूरा वर्ग"*) | (a + b)² |
| का वर्गमूल / स्क्वायर रूट ऑफ / square root of · घनमूल | √ · ∛ |
| कोष्ठक खोलो … कोष्ठक बंद / open bracket … close bracket | ( … ) |
| डिग्री · प्रतिशत · पाई · थीटा · साइन, कॉस, टैन · दशमलव / point | ° · % · π · θ · sin, cos, tan · . |
| numbers in words or digits (*"एक सौ अस्सी"*) | 180 |

Only the maths changes form. Every other word stays as she said it: *"इसलिए एक्स बराबर पाँच"*
is written *"इसलिए x = 5"*. One step per line works best.

In ordinary sentences these words stay words: *"दोनों कोण बराबर हैं"*, *"एक वर्ग की भुजा चार सेंटीमीटर है"*
and *"a square has four equal sides"* are written exactly as said; "=" and "²" appear only next to maths.
For a long formula, say the brackets (*कोष्ठक खोलो … कोष्ठक बंद*), as a human scribe would ask where a
root or a fraction ends.

---

## How it works (the technical part)

### 1. The path of one sentence

```
her voice
  │  headset mic picked automatically (a plugged-in headset first)
  ▼
web/audio.js        20 ms frames · voice detection against the room's measured noise floor
                    echo gate: the mic is shut while Kalam speaks (+ tail + output latency)
                    one-key turns: tap = pause, hold = send (audio cut at key-down)
  │  16 kHz mono WAV
  ▼
POST /api/stt?mode=answer|reply|command|code|digits&lang=hi|en[&math=1]
  ▼
server/asr.py       trim the quiet → pick the model for this job → decode
                    → guards: silence phrases, timing, newsreader lines, loops, echo
                    → text + every word's confidence
  ▼
web/core.js         exam state machine (pure, unit-tested): is it a command or her answer?
                    maths paper → web/math.js turns it into notation
                    read-back: "मैंने लिखा: … सही है?"
                    "sahi hai" → line saved · "galat" → thrown away, she says it again
  ▼
server/store.py     her clip + every event in a SHA-256 hash chain
  ▼
answer book         her exact words (notation on maths papers), unsure words underlined,
                    a play button with her own voice behind every line, a verified seal
```

### 2. Why one model is not enough

A scribe does several different jobs, and each one fails in its own way. Her answers are long
and free, so accuracy matters most. *"Sahi hai"* and commands are a handful of words that must
come back instantly. The exam code is six digits where one wrong digit opens the wrong paper.
Maths is numbers and single letters, exactly what normal dictation drops. So each job gets the
model, and the settings, that measured best for it:

| Job | Model (all int8, CTranslate2 / faster-whisper) | Why this one | Measured |
|---|---|---|---|
| **Hindi and Hinglish answers** (GPU) | [vasista22 Whisper Hindi large-v2](https://huggingface.co/digikar/vasista22-whisper-hindi-large-v2-ct2-int8) | Fine-tuned on Indian Hindi speech; writes clean Devanagari | **8.4%** word errors on real Hindi speech (FLEURS), a best case because it was trained on FLEURS too; turbo 18.2%, small 34.6%. About 4-5 s per sentence on our GPU (with the command double-check) |
| **English answers** | [Whisper large-v3-turbo](https://huggingface.co/Zoont/faster-whisper-large-v3-turbo-int8-ct2) | Best English model that fits a 4 GB laptop GPU; 4 decoder layers, so fast | **7%** word errors on our answer clips, against 20% for small. About 0.7 s per sentence |
| **Maths answers** (both languages) | turbo + a **maths prompt** + a **loop cutter**, then `web/math.js` | The Hindi model wrote "एक्स" (x) as "एक" (one) and 180 as "एक". Turbo, shown what a maths answer looks like, writes digits and letter names | **22-24 of 25** maths sentences right in the answer book across runs, against 11 of 25 before. About **1.2 s** per line |
| **Replies and commands** | turbo on the GPU, [Whisper small](https://huggingface.co/Systran/faster-whisper-small) on the CPU; beam 1; a vocabulary prompt | A few words that must come back at once | About **0.17 s** on the GPU |
| **Command double-check** | the same fast model, a second short pass with the command vocabulary | Catches "Kalam, …" said inside an answer turn | Runs only on answers of 6 s or less, at most 32 tokens |
| **The exam code** | closed vocabulary: turbo + the Hindi model score each digit (GPU); small (CPU) | Free transcription got 11 of 30 single digits right | Whole code **24/24**, fake codes **0/16**; single digits **95%** GPU, **87%** CPU |
| **Kalam's voice** | [Piper](https://huggingface.co/rhasspy/piper-voices) `hi_IN-pratham-medium`, `en_US-hfc_male-medium`; espeak-ng fallback; the browser's voice last | Offline, natural Indian Hindi, fast on a CPU | Never needs the internet |
| **Browser preview only** | Chrome's built-in speech recognition | A static site has no speech server | Needs internet; not used by the real product |

The GPU comes first and everything falls back to the CPU by itself (`ASR_DEVICE=auto`). The
Hindi model loads only on a GPU; on a CPU, Hindi answers go to turbo.

### 3. Models and ideas we tried and dropped

| Tried | What happened | So now |
|---|---|---|
| Vaani Whisper large-v3 (Hindi) | Invented random text in silence | Not used |
| Hindi-tuned small models (collabora, vasista22 small) | Worse than turbo on our clips | Not used |
| Free transcription for exam-code digits | 11 of 30 right for the Hindi student voice | Closed vocabulary (below) |
| Digits 6 (छह) and 8 (आठ) in codes | छह was heard as 4, आठ as 1 | Codes never use 6 or 8 |
| Turbo for digits on the CPU | 7 s per digit (its encoder is the slow part) | Whisper small on the CPU, about 2 s |
| The Hindi model for maths | Dropped numbers and letters, 4-5 s a line; 11/25 | Turbo + maths prompt, 22-24/25 |
| The Hindi model with the maths prompt | Cut the ends off lines on real recorded clips (4/12) | Turbo + maths prompt (11/12 on the same clips) |
| A word-list maths prompt | Commas everywhere, prompt words leaking into answers | A prompt of short maths sentences with other numbers |
| The question text as the prompt on maths papers | Whisper copied its symbols: "एक्स बराबर दो" came back as "x²" | Maths papers always decode with the maths prompt |

### 4. The hard problems, and how each is solved

**a. Whisper invents words in silence** (*"Thank you."*, subtitle credits, radio-news lines).
- The quiet lead-in and tail are cut before decoding (keeping 0.45 s / 0.4 s), and faster-whisper's
  Silero voice filter runs inside.
- A segment is dropped when Whisper itself says it is probably silence (no-speech probability over
  0.6 with low confidence), when it loops (compression ratio over 2.4), or when it is a known
  silence phrase.
- **Timing guard:** a word that starts more than 0.5 s after her voice stopped is dropped. Her voice
  is the 20 ms frames at least 8 dB above the clip's own noise floor. A second rule catches a
  sentence crammed into the last instant.
- The Hindi model sometimes recites All India Radio bulletin lines it learned in training: it runs
  with a 1 s silence-skip and a newsreader cutter.
- Maths lines: a **loop cutter** keeps one copy of a word said 3+ times in a row, or of a run that
  repeats right after itself (*"एक्स एक्स एक्स एक्स"*, a whole formula twice).

**b. Kalam must never hear itself.**
- **Echo gate:** the mic is shut while Kalam speaks, plus a tail of 300 ms and the speaker's own
  output latency.
- The server drops a transcript that only repeats Kalam's last line, or the prompt.
- A headset is picked first when one is plugged in. Result: 0 echo hits in our end-to-end runs.

**c. A misheard word never goes in silently.**
- Every sentence is **read back before it is saved**. Nothing is written until she says *"sahi hai"*.
- A word the model is unsure of (confidence below 0.6) is read back with *"शायद"* in front and
  printed underlined, with a **?** in the margin.
- After 3 *"galat"* in a row Kalam offers to write the line marked unsure, so she is never stuck.
- Her recording stays the answer of record: the examiner can play every line.

**d. A command never ends up inside her answer.**
- Every command starts with **"Kalam"**, matched by sound as well as spelling (K-L-M, one sound
  off still counts; *"kal"* and *"kamal"* do not), so a misheard *"कलन"* still works.
- Short answer turns get a second listen with the command vocabulary.
- A plain *"agla sawal"* said on its own moves on; nothing else does without *"Kalam"*.
- Everything after *"Kalam"* is a command, never her answer: one Kalam does not know (*"कलम, 2 गुना 3 कितना
  होता है"*) is said back and nothing is written. Her answers are what she says without *"Kalam"*.
- In a loud room the command listen can invent a command (*"कलम, पिछला सवाल"* for *"कलम, एग्ज़ाम ख़त्म"*): the
  words the Hindi ear heard win, and a command neither listen agrees on is asked about, never acted on.

**e. The exam code, the first thing she does.**
- She says all six digits in one go. Kalam writes the clip out twice (listening for Hindi, then
  English) and also scores how well each paper's code on the laptop explains the clip
  (ctranslate2 `align`: log P(code | audio)).
- A paper opens only when a transcript is exactly a code on the laptop, or is within 2 digits of
  the best-scoring code with a probability of at least 0.9. Codes are never guessed from
  "any 6-digit number".
- Otherwise she goes one digit per press. Each press is scored as a closed vocabulary: only the
  eight digits codes use, and *"गलत"* / *"wrong"* to undo. One digit away from exactly one paper's
  code: Kalam asks for just that digit again.

**f. Maths: spoken maths becomes notation.**
- On a maths paper (`math: true`, ticked on the teacher page or set by a title with Maths / गणित),
  answers go to turbo with the maths prompt and the loop cutter.
- `web/math.js` turns her words into notation. It reads numbers in Hindi and English words
  (*"एक सौ चवालीस"* = 144), letter names (एक्स, वाई, ए, बी …, plus the spellings the model really
  produces: य and बाई for y), operators, powers, roots, fractions, brackets, degrees, %, π and
  sin/cos/tan. A letter counts as a variable only next to other maths, so ordinary Hindi words
  are never touched.
- **The read-back is made from what will be written**, turned back into words: "x² + 2x = 8" is
  read *"एक्स का वर्ग प्लस 2 एक्स बराबर 8"*. If the conversion is wrong, she hears it and says *"galat"*.
- Questions with symbols are read aloud in words too: *"हल कीजिए: एक्स का वर्ग प्लस 2 एक्स बराबर 8"*.
- The answer book prints the notation, and under it her words as she said them.

**g. Noisy exam rooms.**
- A few seconds of quiet at the start measure the room. The noise floor then keeps tracking the
  quietest 10% of the last 10 s, so a louder room raises it.
- Speech starts 10 dB above the floor and continues while 6 dB above it. Clicks shorter than
  250 ms are ignored. Kalam says when the room is too noisy.
- Still the weakest case: very loud chatter (5 dB SNR babble).

**h. Exam time is never lost.**
- The exam clock never stops for her thinking pauses, and extra time is counted in.
- One key does everything (tap, hold, double tap); a forgotten send is reminded at 8 s and sent at 15 s.

**i. A record the examiner can trust.**
- Every event goes into a hash-chained log: each entry carries the SHA-256 of the one before, so a
  changed or deleted line shows. Every clip of her voice is kept and checked.
- The answer book shows the check: *"Log unbroken · Recordings match 16 of 16 · 3 lines written"*.
- Offline: nothing leaves the machine, and nobody can feed her answers over the internet.
- Model files are pinned and checked by SHA-256 when the image is built.

**j. Speed on an ordinary laptop.**
- int8 models fit a 4 GB laptop GPU. With no GPU everything runs on the CPU by itself.
- The CPU code path uses Whisper small, and its Hindi pass reads only the speech plus a short margin.

### 5. Every number in one place

All measured on our laptop (RTX 3050 Ti 4 GB). Unless a row says real speech or a real person, the voices are
synthetic (Piper and Windows voices), which is the main caveat.

| What | Result |
|---|---|
| Real Hindi speech (FLEURS `hi_in`, 418 clips), word error rate | Hindi model **8.4%** (it was trained on FLEURS, so flattering) · turbo 18.2% · small 34.6% |
| English answers, our clips, word error rate | turbo **7%** · small 20% |
| Maths, 25 sentences (Hindi, Hinglish, English) | **22-24/25** right in the answer book with maths mode across runs (11/25 without; the synthetic voice varies a little between runs, so the bench now keeps fixed clips) · about 1.2 s per line. Always missed: the whole quadratic formula in one breath |
| Maths, 20 lines recorded through the browser mic in two full exams (GPU and CPU) | turbo + maths prompt **15/20** exactly right; 3 more wrote *"तीनों"* (all three) as *"3"*, still correct maths; 2 misheard a symbol and were caught by the read-back · Hindi model + maths prompt 4/12 |
| Whole exam code | **24/24** opened the right paper (GPU and CPU) · **0/16** fake codes opened |
| One digit per press | GPU **95%** (148/156, 5 asked again, 3 wrong, ~1.7 s) · CPU **87%** (136/156, ~2.5 s) |
| Speech-to-text alone, GPU | English answer ~0.7 s · maths line ~1.2 s · Hindi answer ~2.4 s for the model (real FLEURS clips) · *"sahi hai"* ~0.17 s · whole code ~0.5 s |
| Her wait, send to read-back, one student, GPU | English ~2 s · maths ~2.3 s · Hindi ~5 s (the model plus the command double-check and the guards) |
| Her wait, send to read-back, CPU (fresh clone, full exams) | Hindi science answer ~6.7 s (speech-to-text 5.6 s) · maths ~7.8 s (7.3 s) · *"sahi hai"* ~1.8 s · whole code ~2 s |
| Full exams, virtual student, GPU (30 Nov 2026) | **21/21 passed with no human help**, 0 echo hits: clean and noisy rooms, Hinglish, English, long pauses, speech rates, one-key turns, forgotten sends, voice commands, a teacher's paper, the maths paper, and **2 exams answered entirely by real human recordings**. Passed = finished with no human help, the right lines under each question and an intact seal; word accuracy is reported separately. Report: `eval/e2e_report.md`. The loudest room (crowd noise at 5 dB) was the exception: her answers were saved (0-5% word errors), but the spoken *"Kalam, agla sawal"* was understood in only 2 of 11 runs, so the second answer stayed in question 1. Fixed: a short garbled clip is now scored against Kalam's own command list (closed vocabulary, like the exam code) and Kalam asks *"क्या आपने कहा: कलम, अगला सवाल?"* before acting. With the fix the loudest-room exam passed **3 of 3** runs, each time on her first try; the **→ key** also moves on. |
| Full exams on a fresh clone from GitHub, CPU (`docker compose up --build`, as a judge would) | short exam and maths exam both passed with no human help |
| Real person, eyes covered (the builder, 29 Nov 2026) | 3 exams by voice and one key: 12 lines written, 4 read-backs rejected with *galat* and said again, 15 voice commands; the first two found bugs (stuck on question 1, marks over the limit, commands waiting for Space), fixed that night; the third was finished unaided in 8 minutes |
| Echo (Kalam hearing itself) | 0 hits in the end-to-end runs |

## What's inside

| Part | What it is |
|---|---|
| `server/` | FastAPI app. `asr.py`: speech recognition (faster-whisper), model routing, the guards, closed-vocabulary code scoring, the maths ear. `tts.py`: Piper voices with an espeak-ng fallback. `store.py`: sessions, clips, hash-chained log. `papers.py`: question papers, exam codes, the maths flag. `fetch_models.py`: pinned, checksummed model download at build time. |
| `web/` | Plain HTML, CSS and ES modules, with no build step and no framework. `core.js`: the exam state machine (pure, unit-tested). `audio.js`: mic capture, voice detection, echo gate, devices. `lang.js`: every spoken line plus the command and digit parsers. `math.js`: spoken maths to notation and back to words. `paper.js`: the teacher's paste parser. |
| `tests/` | Node and pytest unit tests, the end-to-end "virtual student", and the maths benches (`tests/e2e/math_bench.py`, `math_live_eval.py`). |
| `docs/` | `CONTRACT.md` (API and design contract), one-key spec. |

## Tests

```bash
npm test                                     # 176 front-end tests (node --test)
python -m pytest tests/test_server.py        # 73 server tests
python tests/e2e/run_all.py                  # virtual student: full exams in Chrome
python tests/e2e/math_bench.py --math        # 25 spoken maths sentences through the speech path
```

The **virtual student** is a Playwright harness. It feeds synthetic Hindi and English student
voices into Chrome's microphone and takes whole exams against the running container: clean
room, noisy room, Hinglish, long pauses, speech rate, commands, one-key turns, forgotten sends,
teacher papers, a maths paper, and two exams where every answer is a **real person's recording** (Google FLEURS,
`tests/e2e/make_real_clips.py`). It answers every read-back the way a person would (on the maths
paper she says *"sahi hai"* only when the notation is exactly what she meant). It passes only
if the exam finishes with **no human help after Start**. See [tests/e2e/README.md](tests/e2e/README.md)
and `eval/e2e_report.md`.

## Limits (honest list)

- Version one is for students with **clear speech**. Speech affected by cerebral palsy needs its
  own testing before anyone should rely on it.
- No blind student has used it yet. Our real-person evidence is the builder's own eyes-covered exams and real recorded voices (FLEURS); the rest used synthetic voices. Trials with blind students come first in the launch plan.
- It is a prototype for homework and school unit tests, not yet approved by any exam board.
- Hindi and English only for now.
- Maths: equations and expressions said aloud, one step per line. Long formulas said in one
  breath can fail (they are read back, so she hears it). Diagrams, graphs, geometry constructions,
  chemical formulas and maps are not supported.
- Hindi answers: with Koyal about 0.6 s on our laptop GPU and 1.0 s on a CPU from sending to the
  read-back starting; without Koyal's files, about 4-5 s (GPU). No native Apple-silicon build yet.
- Hinglish is not solved: Koyal writes English words in Devanagari, sometimes misspelled; every line is read back.
- An answer that starts with a word sounding like "Kalam" (*"कलाम…"*, *"कॉलम…"*) is taken as a command and not written.
- Koyal's ONNX files: the build downloads them as a zip from Cloudflare R2 (two parts, 566 MB, every file
  checked by SHA-256): [part 1](https://pub-c82082b1636d46398b2d970b920f9dae.r2.dev/koyal-hi-120m-onnx/koyal-hi-120m-onnx.zip.001),
  [part 2](https://pub-c82082b1636d46398b2d970b920f9dae.r2.dev/koyal-hi-120m-onnx/koyal-hi-120m-onnx.zip.002),
  [checksums](https://pub-c82082b1636d46398b2d970b920f9dae.r2.dev/koyal-hi-120m-onnx/SHA256SUMS.txt) and
  [how to join them](https://pub-c82082b1636d46398b2d970b920f9dae.r2.dev/koyal-hi-120m-onnx/HOW-TO-JOIN.txt).
  A CPU build keeps only the int8 files (142 MB) but still downloads the whole zip. Without the files,
  Hindi answers use Whisper.
- The Piper voices are CC BY-NC-SA (non-commercial). A commercial launch needs other voices.

## Settings

All optional. Copy `.env.example` to `.env` to change them.

| Variable | Default | Meaning |
|---|---|---|
| `APP_PORT` | `8790` | Host port |
| `ASR_MODEL` | `small` | Fast ear for replies and commands |
| `ASR_ANSWER_MODEL` | `turbo-int8` | Accurate ear for answers and maths (`none` on a very slow machine) |
| `ASR_HINDI_MODEL` | `koyal` | Hindi answers: Koyal (falls back to `hindi-large-v2-vasista22`, GPU only, when Koyal's files are missing) |
| `KOYAL_BACKEND` | `auto` | `sherpa` (ONNX, no PyTorch) or `nemo` |
| `KOYAL_WORKER` | `auto` | Koyal in its own process: on Linux with an NVIDIA GPU (the GPU Docker image), where its CUDA onnxruntime and Piper's cannot share one process |
| `ASR_LANG_ROUTER` | `english` | the language watcher: `english` (English sentences leave Koyal), `hinglish`, `off` |
| `ASR_HINGLISH_WORDS` | `auto` | English words inside a Hindi answer: Koyal's Hindi plus turbo's English words (`server/hinglish.py`); `auto` = when turbo runs on a GPU, `on` = also on a CPU (7-15 s more per such answer), `off` = Koyal's spelling |
| `ASR_PAPER_WORDS` | `on` | Hindi answers: a word that sounds like a word of the question / key words, or of the school-subject list, is spelled that way (`server/paperwords.py`); `off` = as heard |
| `KALAM_TEACHER_PIN` | (none) | a fixed teacher PIN (else set one on the Teacher page) |
| `APP_BIND` | `127.0.0.1` | who may reach the server; `0.0.0.0` serves a room (set a teacher PIN then) |
| `KOYAL_ZIP_URL` | the public R2 folder (in `fetch_models.py`) | build time: the folder that holds Koyal's zip in two parts |
| `KOYAL_ONNX_REPO` | (none) | build time: or a Hugging Face repo with Koyal's files one by one (`tools/upload_koyal_onnx.py`) |
| `ASR_DEVICE` | `auto` | `auto` = GPU if usable, else CPU |
| `ASR_THREADS` | `8` | CPU threads for recognition |
