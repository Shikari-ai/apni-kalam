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

## New since the round-2 submission (2-4 Dec 2026)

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
- **If Koyal's download fails** (3 Dec): Hindi answers go to a Whisper model forced to Hindi (the Whisper Hindi model
  on a GPU, turbo on a CPU), and the language watcher now reads that text too, after its invented news-bulletin
  lines and trailing words are cut. An English answer on a Hindi paper stays English: 25 of 30 on a GPU (0 of 8
  before the fix), 14 of 15 on a CPU. Hindi, Hinglish and noise clips unchanged; 7 of 7 Hindi-paper exams passed.
- **Koyal downloads by itself** (4 Dec): the build fetches Koyal's files from a public Cloudflare R2 link (a 566 MB
  zip in two parts, every file checked by SHA-256). Before this, a fresh clone fell back to Whisper for Hindi.
- **"शायद" marks and the timing guard on Koyal's answers too** (4 Dec): Koyal now gives every word a confidence
  and its times, as Whisper does. Its unsure words are read back with *"शायद"* and underlined on the sheet,
  and a word that starts after her voice stopped is dropped. On 418 FLEURS + 259 interview clips through the app:
  0.32 / 0.78 marks per sentence, 58% / 63% of them on a really wrong word, and not one text changed
  (same 6.6% and 22.1% as before).
- **A seal code for the invigilator** (4 Dec): the answer book prints a 16-character code. Written on the paper
  attendance sheet at the end of the exam, it later shows whether the laptop's record was rewritten (section 4i).
- **One laptop, 20 students, measured** (4 Dec): with 20 simulated students answering at once, the read-back
  starts **1.07 s** after a student stops speaking on our laptop's GPU and **1.45 s** on its CPU (median; 2.5 s and
  3.0 s for the slowest 10%). Hindi answers no longer queue behind other students' Whisper work: Koyal runs
  beside it (`ASR_KOYAL_PARALLEL`), which took the CPU from 5.75 s to 1.45 s on the same setup. Numbers in section 5.
- **One laptop serves the whole room over HTTPS** (`APP_TLS=1`, `server/tls.py`): browsers give the microphone
  only to https pages, so the server makes its own certificate for this laptop's names and Wi-Fi addresses (no
  internet, no certificate authority). Other laptops and phones open `https://<laptop>:8790`, accept the warning
  once, and take the exam with only a browser. Checked in Chrome on the Wi-Fi address: secure page, microphone
  open, an exam joined by the spoken code. Steps: [MANUAL.md](MANUAL.md), section 5 C.
- **Back after a crash** (`resumeFromLog` in `web/core.js`): if the browser crashes or the laptop restarts, Home
  offers **Continue the exam** (Space). The exam goes on in the same session, from its own hash-chained log: the
  question she was on, every saved line, her language and speech speed, and the minutes she had left (the clock
  does not run while the page is gone). Kalam says *"एग्ज़ाम फिर से शुरू। अब तक के जवाब सुरक्षित हैं..."* and
  reads her question again. Checked in Chrome: two crashes in a row, the same question and lines each time.
- **One-word fixes that land** (`server/wordfix.py`): *"केल्सियम नहीं कैल्शियम"* changes just that word. Kalam now
  finds a word the ear split in two (*"दाइना सोर"*) or wrote in English letters (*"aurora"*), and treats spellings of
  one sound as one answer, writing the textbook spelling. On 97 real one-word errors (FLEURS), right fixes went from
  17 to 31 with no more wrong changes; in the real-voices exam both of her fixes landed on the first try.
- **A fresh clone builds and passes, checked** (4 Dec): GitHub main → `docker compose up --build` on the CPU
  downloaded every model (Koyal from R2 included) in 22.6 min, and a Hindi and a Hinglish exam passed on it
  with no help.
- **Before and after, same laptop, same clips** (submitted -> now): words wrong on real Hindi speech (FLEURS, 418
  clips) 8.5% -> **6.6%**; Hindi answer back from the ear 5.17 s -> **0.16 s** (median, GPU) and 6.94 s -> **0.56 s**
  (CPU only); English sentences on a Hindi paper kept in English 0 of 30 -> **29 of 30**; full exams passed 23 -> **24
  of 25**; invented lines across all exams 4 -> **0**.

**Contents:** [Run it](#run-it) · [Try it in two minutes](#try-it-in-two-minutes) ·
[How she uses it](#how-she-uses-it-eyes-closed-by-voice) · [How it works](#how-it-works-the-technical-part) ·
[Why several models](#2-why-one-model-is-not-enough) · [Problems and fixes](#4-the-hard-problems-and-how-each-is-solved) ·
[Numbers](#5-every-number-in-one-place) · [Code map](#whats-inside) · [Tests](#tests) · [Limits](#limits-honest-list) ·
[Settings](#settings)

## Straight answers (the questions judges ask)

| Question | Answer |
|---|---|
| **Does it need an NVIDIA GPU?** | **No.** Plain `docker compose up` is CPU-only and works on any machine. The GPU is an optional extra file (`docker-compose.gpu.yml`), and the server falls back to the CPU by itself (`ASR_DEVICE=auto`). |
| **Which model runs on a CPU?** | **Koyal 120M** (int8, ONNX) for Hindi answers, Whisper **large-v3-turbo** for English and maths answers, and Whisper **small** for replies, commands and the exam code. The 1.5B Whisper Hindi model loads only on a GPU, and only matters when Koyal's files are missing. Measured on our laptop with the GPU hidden: a Hindi answer comes back from the ear in about **0.56 s** (median, real FLEURS clips) and she hears the read-back about **1 s** after sending; an English answer takes about 6.6 s. Koyal is as accurate on the CPU as on the GPU: 6.7% of words wrong on real Hindi speech (FLEURS), against 6.6%. 5 of 6 full exams passed on the CPU. |
| **Is that wait usable?** | It is the wait for the read-back after a whole sentence; a human scribe takes longer to write the sentence down. On our laptop GPU the same wait is about **0.6 s** for Hindi and about 2 s for English and maths. |
| **Does it run on a Mac?** | Yes, with the same `docker compose up`: it runs on the Mac's own processor in CPU mode (Docker cannot reach Apple's GPU). We have not measured a Mac yet. |
| **Will it run on an old school PC (i3, 4 GB RAM)?** | Not on a real one yet. We simulated two on our laptop: held to 2 cores, Hindi answers took **0.64 s** and English answers on an English paper 9.3 s, and 4 of 6 full exams passed; with AVX also switched off (the cheapest chips), Hindi took 0.71 s and English 14.8 s. Hindi is fast everywhere because Koyal is small (120M); English (turbo) is the slow part on old CPUs. The CPU server peaked at about 2.9 GB of RAM, so with Windows, Docker and Chrome 4 GB is tight. On disk the CPU image was 3.55 GB at submission (1.4 GB of speech models; Koyal's int8 files add 142 MB) and the GPU build 10.1 GB, because it carries NVIDIA's CUDA libraries. Next for old PCs: a one-click installer without Docker. |
| **Isn't Python too slow?** | The speech models do not run in Python. faster-whisper runs them on CTranslate2, a native C++ engine with int8 weights; Python (FastAPI) only passes the audio in and the text out. The wait comes from the model's size, so the next step for old PCs is a smaller model, not a rewrite in another language. |
| **What about exam-hall noise?** | Three layers. The page's voice detection measures the room's noise floor and moves it up when the room gets louder; the server runs Silero voice detection inside faster-whisper; and in key mode she holds Space, so she decides when a sentence ends. Two full exams with crowd chatter and hiss mixed in (15 dB and 5 dB) pass with no help. When a command is lost in very loud noise, the clip is scored against Kalam's own command list and Kalam asks *"did you say …?"*; nothing moves without her yes. That check takes under 1 s on a GPU and about 6 s on a CPU, and runs only when a command is lost in noise. Not yet tried in a real noisy hall. |
| **Who pays for it?** | Students never pay, and government schools run it free. Exam bodies pay: in Aug 2025 UPSC, SSC and NTA were asked to build their own scribe pools, and that revision now waits for a "suitable digital system". Also university exam cells, boards, private schools and coaching institutes: a yearly licence per exam centre for setup, invigilator training, support and checking the sealed log. There is no cloud bill per exam. Pitch deck, slide 13. |
| **Does any audio go to the cloud?** | **Never, in the exam app.** It is strictly offline and needs no internet after the first build. If its speech server is not running, the page says so and listens to nothing; it never falls back to an online service. The separate **browser preview** at [apni-kalam.pages.dev](https://apni-kalam.pages.dev), made only for trying the flow without installing, uses Chrome's online speech recognition and says so on screen. |
| **Were the tests only synthetic voices?** | No. Recognition was measured on **418 real recorded human Hindi clips** (Google FLEURS): **6.6%** of words wrong with Koyal through the app (9.4% counting every spelling difference). That is a best case, because Koyal was trained on FLEURS too; turbo, which never was, gets 18.2%. Also on **259 clips of 5 blind and low-vision women** speaking in public interviews: 22.1% of words differ from YouTube's captions (32.2% at submission); those captions are machine-made too, so this is a rough measure. Two full exams were taken with **every answer a real person's recording** (9 men, 9 women); every line is read back to her before it is written. **The builder took 3 exams with eyes covered** (12 lines, 4 sent back with *galat*, 15 voice commands); the bugs his first two found were fixed the same night. The other full-exam tests use offline Piper and Windows voices, in quiet and noisy rooms. Trials with blind students are the next step. |
| **Must she say exactly "sahi hai"?** | No. *haan, haan ji, theek hai, bilkul, yes, ok, likho, likh do, yahi likho* all save the line; *galat, nahi, no, wrong, mat* reject it. A reject word always wins. |
| **Can it do maths?** | Yes, on maths papers: spoken maths is written as notation (x² + 2x = 8) and read back in words. 22-24 of 25 test sentences right across runs; a full maths exam runs with no human help on the GPU and on a CPU. Diagrams still need a human scribe. |
| **Is it just a wrapper around Whisper?** | The models are open checkpoints: Koyal for Hindi answers, Whisper for English, maths, replies and commands. The product is what makes them safe in an exam: the read-back loop, the language watcher (an English sentence on a Hindi paper goes to the English model, never translated), closed-vocabulary exam codes, silence and timing guards against invented words, the echo gate, one-key turns, maths notation, and a hash-sealed answer book with her voice behind every line. See [How it works](#how-it-works-the-technical-part). |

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
- The first build downloads the speech models (about 1.4 GB, or 2.9 GB for the GPU build) from
  Hugging Face, and Koyal's 566 MB zip from Cloudflare R2 (it keeps 142 MB of it on a CPU, 642 MB on
  a GPU). Every file is checked by SHA-256. After that the app runs **fully offline**.
- The page shows up straight away. The first 1-2 minutes after a start, the models are still
  loading (`/api/health` says when they are ready).
- Plain `docker compose up` runs on the **CPU** on any machine. With an NVIDIA GPU, add the GPU
  file for faster recognition (Koyal in full precision, plus the Whisper Hindi model as a fallback):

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
| Fix one word of the read-back | *"भाव नहीं भाप"*: the wrong word, *"नहीं"*, the right word. Only that word changes; Kalam picks the right word by scoring her clip and her first recording of the line (`server/wordfix.py`) |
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
| *"एक्स पाँच से कम है"* · *"… से बड़ा / से ज़्यादा"* · *"… से कम / बड़ा या बराबर"* · *"… के बराबर"* (or less than, greater than or equal to) | x < 5 · x > 5 · ≤ / ≥ · x = 5 |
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
                    (Hindi answers: Koyal; the language watcher sends an English sentence to turbo)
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

| Job | Model (Whisper: int8 on CTranslate2 / faster-whisper; Koyal: sherpa-onnx) | Why this one | Measured |
|---|---|---|---|
| **Hindi and Hinglish answers** | [Koyal 120M](https://huggingface.co/adalat-ai/koyal-hi-120m-1.0) (fp32 on a GPU, int8 on a CPU); the [vasista22 Whisper Hindi large-v2](https://huggingface.co/digikar/vasista22-whisper-hindi-large-v2-ct2-int8) only when Koyal's files are missing (GPU) | Trained on Indian Hindi speech, small enough to be fast on a CPU too; writes clean Devanagari | **6.6%** of words wrong through the app on real Hindi speech (FLEURS, 418 clips), a best case because it was trained on FLEURS too; the Whisper Hindi model 8.5%, turbo 18.2%, small 34.6%. About **0.16 s** per answer on our GPU and 0.56 s on the CPU (median) |
| **English answers** | [Whisper large-v3-turbo](https://huggingface.co/Zoont/faster-whisper-large-v3-turbo-int8-ct2) | Best English model that fits a 4 GB laptop GPU; 4 decoder layers, so fast | **7%** word errors on our answer clips, against 20% for small. About 0.7 s per sentence. An English sentence on a Hindi paper is sent here by the language watcher: 29 of 30 kept in English |
| **Maths answers** (both languages) | turbo + a **maths prompt** + a **loop cutter**, then `web/math.js` | The Hindi model wrote "एक्स" (x) as "एक" (one) and 180 as "एक". Turbo, shown what a maths answer looks like, writes digits and letter names | **22-24 of 25** maths sentences right in the answer book across runs, against 11 of 25 before. About **1.2 s** per line |
| **Replies and commands** | turbo on the GPU, [Whisper small](https://huggingface.co/Systran/faster-whisper-small) on the CPU; beam 1; a vocabulary prompt | A few words that must come back at once | About **0.17 s** on the GPU |
| **Command double-check** | the same fast model, a second short pass with the command vocabulary | Catches "Kalam, …" said inside an answer turn | Runs only on answers of 6 s or less, at most 32 tokens |
| **The exam code** | closed vocabulary: turbo + Whisper small score each digit (GPU); small (CPU) | Free transcription got 11 of 30 single digits right | Whole code **32/32**, fake codes **0/16**; single digits **93%** GPU, **86%** CPU |
| **Kalam's voice** | [Piper](https://huggingface.co/rhasspy/piper-voices) `hi_IN-pratham-medium`, `en_US-hfc_male-medium`; espeak-ng fallback; the browser's voice last | Offline, natural Indian Hindi, fast on a CPU | Never needs the internet |
| **Browser preview only** | Chrome's built-in speech recognition | A static site has no speech server | Needs internet; not used by the real product |

The GPU comes first and everything falls back to the CPU by itself (`ASR_DEVICE=auto`). Koyal
runs on both. Without Koyal's files, Hindi answers go to the Whisper Hindi model on a GPU and to
turbo on a CPU.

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
- **Timing guard** (every ear; Koyal's word times since 4 Dec): a word that starts more than 0.5 s after her voice stopped is dropped. Her voice
  is the 20 ms frames at least 8 dB above the clip's own noise floor. A second rule catches a
  sentence crammed into the last instant.
- The Whisper Hindi model (the fallback when Koyal's files are missing) sometimes recites All India
  Radio bulletin lines it learned in training: it runs with a 1 s silence-skip and a newsreader cutter.
- Koyal kept writing past the end of clips cut mid-sentence: it now hears each answer with a short
  fade and 0.3 s of silence after it.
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
  printed underlined, with a **?** in the margin. Every ear: since 4 Dec Koyal gives each word a
  confidence too. It is set by the word's least sure piece and scaled so that Koyal's own 0.5 sits on
  the 0.6 line (`server/koyal_sherpa.py`). Through the app it marks 0.32 words per sentence on 418 FLEURS
  clips and 0.78 on 259 interview clips. 58% and 63% of the marked words are really wrong, against 7%
  and 19% of all words (`KOYAL_UNSURE_RAW` moves the line).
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
  read *"एक्स का वर्ग प्लस 2 एक्स, बराबर 8"*. If the conversion is wrong, she hears it and says *"galat"*.
  It pauses where a fraction, bracket, root or power ends, so similar lines sound different: "1/x + 2"
  is *"1 बटा एक्स, प्लस 2"*, "1/(x + 2)" is *"1 बटा कोष्ठक एक्स प्लस 2 कोष्ठक बंद"*, "xⁿ⁺¹" is *"एक्स की
  घात कोष्ठक एन प्लस 1 कोष्ठक बंद"*; "x < 5" is read the Hindi way, *"एक्स, 5 से कम"*.
- "All N" words stay words: when the maths ear writes "3 कोणों" and the Hindi ear heard *"तीनों
  कोणों"*, the answer book says *"तीनों कोणों"*.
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
- **Seal code:** the answer book also prints a 16-character code (*6344-CE37-7138-397A*), taken from the
  hash of the exam's end entry. The invigilator writes it on the paper attendance sheet when the exam ends.
  Typed back into the answer book later, it confirms the record is still the one that was sealed, even
  against someone who rewrites the whole log and every hash (4 Dec, `server/store.py`, `web/seal.js`,
  tested both ways).
- Offline: nothing leaves the machine, and nobody can feed her answers over the internet.
- Model files are pinned and checked by SHA-256 when the image is built.

**j. Speed on an ordinary laptop.**
- int8 models fit a 4 GB laptop GPU. With no GPU everything runs on the CPU by itself.
- On a CPU, Hindi answers use Koyal's int8 files (about 0.56 s per answer on our laptop's CPU), and
  replies, commands and the exam code use Whisper small.

### 5. Every number in one place

All measured on our laptop (RTX 3050 Ti 4 GB), with the current build (3-4 Dec 2026) unless a row says
otherwise. Unless a row says real speech or a real person, the voices are synthetic (Piper and Windows voices),
which is the main caveat.

| What | Result |
|---|---|
| Real Hindi speech (FLEURS `hi_in`, 418 clips), words wrong through the app | Koyal **6.6%** (9.4% counting every spelling difference; it was trained on FLEURS, so flattering), 33% of sentences word for word · the Whisper Hindi model 8.5% · turbo 18.2% · small 34.6% |
| Real interviews of 5 blind and low-vision women (259 clips, public YouTube videos) | **22.1%** of words differ from YouTube's captions (machine-made, so a rough measure) · 32.2% at submission |
| English answers, our clips, word error rate | turbo **7%** · small 20% |
| An English sentence on a Hindi paper (30 clips) | **29/30** kept in English, 4.6% words wrong · at submission 0/30 (written in Devanagari) |
| Hinglish (43 exam-style answers · 300 lines of an audio drama) | 8.1% · 9.3% words wrong |
| Maths, 25 sentences (Hindi, Hinglish, English) | **22-24/25** right in the answer book with maths mode across runs (11/25 without; the synthetic voice varies a little between runs, so the bench now keeps fixed clips) · about 1.2 s per line. Always missed: the whole quadratic formula in one breath |
| Maths, 20 lines recorded through the browser mic in two full exams (GPU and CPU) | turbo + maths prompt **15/20** exactly right; 3 more wrote *"तीनों"* (all three) as *"3"*, still correct maths; 2 misheard a symbol and were caught by the read-back · Hindi model + maths prompt 4/12 |
| Whole exam code | **32/32** opened the right paper (GPU and CPU) · **0/16** fake codes opened |
| One digit per press | GPU **93%** (145/156, 7 asked again, 4 wrong, ~0.7 s) · CPU **86%** (134/156, 11 asked again, 11 wrong, ~3.6 s) · at submission GPU 95% (148/156). Every digit is said back as it is entered and *"गलत"* undoes it; the whole code said at once (the default) opened the right paper 32/32 |
| Speech-to-text alone, GPU | Hindi answer **~0.16 s** (Koyal, real FLEURS clips; slowest 10% 1.1 s) · English answer ~0.7 s · maths line ~1.2 s · *"sahi hai"* ~0.17 s · whole code ~0.5 s |
| Her wait, send to read-back, one student, GPU | Hindi **~0.6 s** · English ~2 s · maths ~2.3 s · at submission Hindi ~5 s |
| CPU only (our laptop with the GPU hidden) | Hindi answer: the ear ~0.56 s, the read-back ~1 s after sending; 6.7% words wrong on FLEURS · English answer ~6.6 s · **5 of 6** full exams passed · peak RAM 2.9 GB |
| Her wait, send to read-back, CPU (fresh clone, full exams, submitted version, 30 Nov) | Hindi science answer ~6.7 s (speech-to-text 5.6 s) · maths ~7.8 s (7.3 s) · *"sahi hai"* ~1.8 s · whole code ~2 s |
| Full exams, virtual student, the Docker images (5 Dec 2026, 25 exams, this code) | **25/25 passed on the GPU image, 24/24 voice exams with no human help**, 0 echo hits; saved lines word for word **93%** (56/60, maths aside), Kalam commands understood 98% (83/85), a Hindi answer read back ~0.6 s after sending. Both exams answered only by real human recordings passed, with her one-word fixes (*"केल्सियम नहीं कैल्शियम"*). **CPU image: 3/3 passed** (Hindi, Hinglish *galat*, real voices), ~0.9 s send to read-back. Room mode in the container: HTTPS on the Wi-Fi address, microphone open, crash resume twice in a row, an exam joined by the spoken code in 21.8 s. Earlier: 24/25 (3 Dec), the submitted version 23/25 on the same exams. Report: `eval/e2e_report.md` |
| If Koyal's download fails (3 Dec 2026) | GPU: an English sentence on a Hindi paper kept in English 25/30 (0/8 before the fix), 7/7 Hindi-paper exams passed · CPU: 14/15 kept |
| Full exams, virtual student, GPU (submitted version, 30 Nov 2026) | **21/21 passed with no human help**, 0 echo hits: clean and noisy rooms, Hinglish, English, long pauses, speech rates, one-key turns, forgotten sends, voice commands, a teacher's paper, the maths paper, and **2 exams answered entirely by real human recordings**. Passed = finished with no human help, the right lines under each question and an intact seal; word accuracy is reported separately. The loudest room (crowd noise at 5 dB) was the exception: her answers were saved (0-5% word errors), but the spoken *"Kalam, agla sawal"* was understood in only 2 of 11 runs, so the second answer stayed in question 1. Fixed: a short garbled clip is now scored against Kalam's own command list (closed vocabulary, like the exam code) and Kalam asks *"क्या आपने कहा: कलम, अगला सवाल?"* before acting. With the fix the loudest-room exam passed **3 of 3** runs, each time on her first try; the **→ key** also moves on. |
| One laptop, many students (4 Dec 2026): simulated students on the server's HTTP API (as a room would use it with `APP_BIND=0.0.0.0`), each speaking a real FLEURS answer (median 10.7 s), hearing the read-back, saying *"सही है"*, thinking 2-5 s, again, for 90 s | Her wait from the end of her answer to the read-back's first sound, median (slowest 10%):<br>**CPU** (the fresh-clone container, i7-11800H, 16 threads): 1 student **0.73 s** · 10 students **1.1 s** (2.2 s) · 20 students **2.7 s** (5.3 s, worst 6.0 s); *"सही है"* understood in 0.9 s · 0.9 s · 3.8 s<br>**GPU** (RTX 3050 Ti 4 GB): 1 student **0.69 s** · 10 students **1.0 s** (1.7 s) · 20 students **1.7 s** (3.2 s, worst 3.9 s); *"सही है"* 0.7 s · 0.4 s · 0.6 s<br>**With Koyal beside Whisper** (4 Dec, `ASR_KOYAL_PARALLEL`, the default now), 20 students: GPU **1.07 s** (2.5 s) · CPU, 4 recognition threads, **1.45 s** (3.0 s); the same CPU setup with the old queue: 5.75 s (9.5 s)<br>Read-backs made fresh for every line (no cache). The students were simulated on this laptop, so Wi-Fi is not included |
| Fresh clone of GitHub main, CPU (`docker compose up --build`, 4 Dec 2026, commit 15863e2) | Build **22.6 min** on home internet, nearly all downloads: Whisper small 6 min, turbo 10 min, **Koyal's 566 MB zip from R2 in 261 s** (no rate-limit errors), Piper voices 1 min; every file checked by SHA-256. Image 3.86 GB; the running container uses 2.4 GB of RAM. Health: CPU, Koyal for Hindi, turbo for English. Full exams on it: Hindi exam **passed** (3/3 answers right on the first read-back, 232 s) and the Hinglish *galat* exam **passed** (293 s), both with no help |
| Full exams on a fresh clone from GitHub, CPU (`docker compose up --build`, as a judge would; submitted version, 30 Nov) | short exam and maths exam both passed with no human help |
| Real person, eyes covered (the builder, 29 Nov 2026) | 3 exams by voice and one key: 12 lines written, 4 read-backs rejected with *galat* and said again, 15 voice commands; the first two found bugs (stuck on question 1, marks over the limit, commands waiting for Space), fixed that night; the third was finished unaided in 8 minutes |
| Echo (Kalam hearing itself) | 0 hits in the end-to-end runs |

## What's inside

| Part | What it is |
|---|---|
| `server/` | FastAPI app. `asr.py`: speech recognition (faster-whisper), model routing, the guards, closed-vocabulary code scoring, the maths ear. `koyal_ear.py`, `koyal_sherpa.py`, `koyal_worker.py`: Koyal, the Hindi answer ear (sherpa-onnx). `langroute.py`: the language watcher. `hinglish.py`: English words inside Hindi answers. `paperwords.py`: the paper's spelling. `wordfix.py`: fixing one word by voice. `lexicon.py`: the Hindi word list. `access.py`: exam keys and the teacher PIN. `tts.py`: Piper voices with an espeak-ng fallback. `store.py`: sessions, clips, hash-chained log. `papers.py`: question papers, exam codes, the maths flag. `fetch_models.py`: pinned, checksummed model download at build time. |
| `web/` | Plain HTML, CSS and ES modules, with no build step and no framework. `core.js`: the exam state machine (pure, unit-tested). `audio.js`: mic capture, voice detection, echo gate, devices. `lang.js`: every spoken line plus the command and digit parsers. `math.js`: spoken maths to notation and back to words. `paper.js`: the teacher's paste parser. |
| `tests/` | Node and pytest unit tests, the end-to-end "virtual student", and the maths benches (`tests/e2e/math_bench.py`, `math_live_eval.py`). |
| `docs/` | `CONTRACT.md` (API and design contract), one-key spec. |

## Tests

```bash
npm test                                     # 199 front-end tests (node --test)
python -m pytest                             # 209 server and tool tests (2 real Koyal decodes skip without sherpa-onnx)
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
- No blind student has used it yet. Our real-person evidence is the builder's own eyes-covered exams, real recorded voices (FLEURS) and 259 clips of 5 blind and low-vision women from public interviews (recognition only, not full exams); the rest used synthetic voices. Trials with blind students come first in the launch plan.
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
| `ASR_HINGLISH_WORDS_MAX_S` | `20` | the longest answer (seconds) that gets turbo's English words; a longer one keeps Koyal's spelling, and the paper's words are still respelled; `0` = any length |
| `ASR_HINGLISH_WORDS_SURE` | `0.97` | when Koyal is this sure of every word in the answer that is not plain Hindi, the English-words check is skipped (a quarter fewer checks; only English-letter spellings of words Koyal had right are lost); `0` = always check |
| `ASR_PAPER_WORDS` | `on` | Hindi answers: a word that sounds like a word of the question / key words, or of the school-subject list, is spelled that way (`server/paperwords.py`); `off` = as heard |
| `KOYAL_HOTWORDS` | `0` | `1` = Koyal's beam search listens for the paper's words (key words and the question's own terms) while it decodes; `0` = greedy decoding, closer to real voices (22.2% vs 23.9% words different on the real interviews) |
| `KOYAL_HOTWORDS_SCORE` | `1.0` | with `KOYAL_HOTWORDS=1`: how strongly Koyal leans toward the paper's words |
| `KOYAL_PIECE_MAX_S` | `20` | a longer recording (one-key mode sends up to 5 minutes at once) is heard in pieces cut at her pauses, each up to this long; `0` = one piece |
| `KOYAL_WORKER_WAIT_S` | `10` | on a GPU, Koyal's worker must answer within this + 0.25 s per second of her speech; if it does not (a game holding the GPU), a worker on the CPU hears that answer and the rest; `0` = no limit |
| `KOYAL_CUDA_ARENA` | `kNextPowerOfTwo` | how Koyal's 1.5 GB GPU memory pool grows; warmed once at 1.5 times the longest piece, it met its cap on 1 of 4000 decodes (7 of 1000 with `kSameAsRequested`, the old way) |
| `KALAM_TEACHER_PIN` | (none) | a fixed teacher PIN (else set one on the Teacher page) |
| `APP_BIND` | `127.0.0.1` | who may reach the server; `0.0.0.0` serves a room (set a teacher PIN then) |
| `APP_TLS` | (off) | `1` = HTTPS with this laptop's own certificate (`server/tls.py`, kept in the data volume): other devices in the room get the microphone |
| `APP_HOSTS` | (none) | names / Wi-Fi addresses the certificate must also cover, comma separated (Docker cannot see the laptop's own Wi-Fi address) |
| `ASR_KOYAL_PARALLEL` | `1` | Hindi answers on Koyal run beside other students' Whisper work; `0` = one queue, as before |
| `KOYAL_ZIP_URL` | the public R2 folder (in `fetch_models.py`) | build time: the folder that holds Koyal's zip in two parts |
| `KOYAL_ONNX_REPO` | (none) | build time: or a Hugging Face repo with Koyal's files one by one (`tools/upload_koyal_onnx.py`) |
| `ASR_DEVICE` | `auto` | `auto` = GPU if usable, else CPU |
| `ASR_THREADS` | `8` | CPU threads for recognition |
