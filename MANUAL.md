# Apni Kalam: user manual

A step-by-step guide to installing Apni Kalam on a laptop and running an exam with it. No
programming is needed. If you only want the short version, see [README.md](README.md).

**Contents:** [1. What you need](#1-what-you-need) · [2. Install](#2-install-once) ·
[3. Start and stop](#3-start-and-stop) · [4. Teacher: make a question paper](#4-teacher-make-a-question-paper) ·
[5. Running an exam](#5-running-an-exam) · [6. Student: taking the exam](#6-student-taking-the-exam) ·
[7. After the exam](#7-after-the-exam-answer-sheets) · [8. Settings](#8-settings) ·
[9. Problems and fixes](#9-problems-and-fixes) · [10. Your data](#10-your-data)

---

> **Strictly offline.** The exam app runs on the exam laptop itself and sends
> nothing anywhere. Everything below happens on that laptop.
>
> To only *try* the flow, the browser preview at https://apni-kalam.pages.dev (Chrome or Edge) is the same app
> using Chrome's online speech recognition. Never use the preview for a real exam.

## 1. What you need

| | |
|---|---|
| **Laptop** | Windows 10/11, macOS or Linux, 8 GB RAM or more |
| **Disk space** | About 7 GB free (about 11 GB for the faster GPU version) |
| **Browser** | Google Chrome or Microsoft Edge |
| **Headset** | Wired or Bluetooth earphones **with a microphone** (strongly recommended: the mic is close to her mouth, and Kalam's voice cannot echo back into it) |
| **Internet** | Only once, for the first setup (about 1.4 GB of speech models). After that, no internet at all |
| **Optional** | An NVIDIA graphics card: answers are checked about 6 times faster |

## 2. Install (once)

### 2.1 Install Docker Desktop

Docker runs Apni Kalam in its own box, so nothing else on the laptop is changed.

1. Download Docker Desktop from **https://www.docker.com/products/docker-desktop/** and install it.
   - On Windows, accept the **WSL 2** option if the installer asks. Restart the laptop when told to.
2. Open Docker Desktop and wait until it says **Engine running** (bottom left).

### 2.2 Download Apni Kalam

Pick one:

- **Easiest:** open **https://github.com/Shikari-ai/apni-kalam**, press the green **Code** button,
  then **Download ZIP**. Unzip it, for example to your Desktop. The folder is called `apni-kalam-main`.
- **With git:** `git clone https://github.com/Shikari-ai/apni-kalam.git`

### 2.3 First start (downloads the speech models)

1. Open a terminal **inside the Apni Kalam folder**:
   - Windows: open the folder in File Explorer, click the address bar, type `powershell`, press Enter.
   - macOS: right-click the folder in Finder → **New Terminal at Folder**.
2. Type this and press Enter:

   ```
   docker compose up --build
   ```

3. The first time, this downloads and checks the speech models. It can take **10 to 30 minutes**,
   depending on the internet. Every file is checked, so a broken download is never used.
4. It is ready when the terminal shows:

   ```
   Uvicorn running on http://0.0.0.0:8790
   ```

5. Open **http://localhost:8790** in Chrome or Edge. When the browser asks, **Allow** the microphone.

**With an NVIDIA graphics card** (faster), use this command instead:

```
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up --build
```

## 3. Start and stop

| To | Do |
|---|---|
| **Start** (after the first time) | Open Docker Desktop, then in the folder's terminal: `docker compose up` (fast, works offline). Add `-d` to keep the terminal free: `docker compose up -d` |
| **Open the app** | http://localhost:8790 |
| **Stop** | Press **Ctrl + C** in the terminal, or run `docker compose down` |
| **Update to a newer version** | Download the new ZIP (or `git pull`), then `docker compose up --build` |

The first 1 to 2 minutes after a start, the speech models are still loading. The page shows
straight away; the **Ready** card in Exam setup says when listening is ready.

## 4. Teacher: make a question paper

1. Open http://localhost:8790 and press **Teacher** (top right).
2. Go to the **Question papers** tab and press **New paper**.
3. **Paste the whole paper** from Word, a PDF or WhatsApp (select all, copy, paste), then press
   **Split into questions**. Numbering and marks such as `[2]`, `(2 marks)` or `(2 अंक)` are found
   for you. Or type the questions one by one.
4. Open **Paper details** to set the title, language (Hindi or English), time and **Max marks**.
   - The question marks can never add up to more than Max marks: a bigger number is lowered
     and you are told why.
5. Press **Listen** on any question to hear it exactly as the student will.
6. Press **Save paper**. The paper gets a **6-digit exam code**, for example `510 431`.
   **Read this code out in the exam room.** One code works for every student, and it stays the
   same when you edit the paper. Codes never use the digits 6 or 8 (they are the easiest to mishear).

Three sample papers are always there to try: **472913** (Science, Hindi), **540719** (Science,
Hinglish) and **315270** (English).

## 5. Running an exam

There are two ways to start. Both lead to the same exam.

**A. The student starts it with the exam code (no setup needed):**

1. Open http://localhost:8790 on the student's laptop. The home screen shows **I am a student**.
2. Give the laptop and headset to the student. From here on, Kalam speaks every step (see section 6).

**B. The invigilator sets it up for a named student:**

1. Press **Teacher**, then the **Exam setup** tab.
2. Step 01: the student's name (and roll number, optional).
3. Step 02: pick the question paper; check the exam time and extra time (20 minutes per hour
   is the usual compensatory time).
4. Step 03: **One key** (Space) for students who can press a key, or **Hands-free**.
5. Step 04: check the microphone and headset with the student (about 30 seconds): **Play Kalam's
   voice**, then **Test mic** and ask the student to say their name.
6. When the **Ready** card turns green, press **Start exam**, then hand the keyboard to the student.

**During the exam:** press **Esc** to pause (the clock stops, for example if the student needs a
break or the room gets noisy). Press **Resume exam** to continue.

**If the browser crashes or the laptop restarts during the exam:** start Apni Kalam again if needed
and open http://localhost:8790 on the same laptop. The big button now says **Continue the exam**
(with the student's question, saved lines and minutes left). Press **Space**: Kalam says the exam is
back, how many lines this question has, the minutes left, and reads the question again. Every
saved line is kept, and the clock did not run while the page was closed. **New exam** (top right)
drops it instead; the half exam stays in the teacher's list.

**C. One laptop for the whole room (optional):** the other laptops (or phones) only need a browser.

1. Set a **teacher PIN** first (Teacher → Teacher PIN…), so students can take exams but cannot
   open papers or other students' answers.
2. Find this laptop's address on the room's Wi-Fi: Win + R, `cmd`, then `ipconfig`, the
   **IPv4 Address** (for example `192.168.1.20`).
3. In `.env` set `APP_BIND=0.0.0.0`, `APP_TLS=1` and `APP_HOSTS=192.168.1.20` (your address),
   then `docker compose up`. If Windows asks, allow Docker on **private** networks.
4. On each student's device open **https://192.168.1.20:8790**. The first time, the browser warns
   that the connection is not private (the certificate is made by this laptop, not bought). Press
   **Advanced → Continue / Proceed**, then allow the microphone. Browsers give the microphone only
   to https pages, which is why room mode needs `APP_TLS=1`.

The room's Wi-Fi does not need internet. On our laptop, 20 simulated students answering at once waited
about 1 to 1.5 seconds for each read-back (see the README's numbers table).

**Lock down the exam laptop (recommended for real exams):**

1. **Turn Wi-Fi off** (and unplug any network cable). Apni Kalam needs no internet during an exam,
   so nothing can be looked up and nothing can leave the laptop.
2. **Open the browser once normally** at http://localhost:8790 and allow the microphone, so the
   browser remembers it.
3. **Start the browser in kiosk mode:** full screen, no tabs, no address bar. Press Win + R and run:
   - Chrome: `chrome --kiosk http://localhost:8790`
   - Edge: `msedge --kiosk http://localhost:8790 --edge-kiosk-type=fullscreen`

   Close it after the exam with **Alt + F4**.
4. A school's IT team can also turn off the browser's developer tools with the browser policy
   *DeveloperToolsAvailability = 2*. Even without it, every line is sealed: the answer sheet's
   verification stamp shows any change made after the exam, and every line keeps her recording.

An invigilator stays in the room, as with a human scribe.

## 6. Student: taking the exam

Everything works by voice, with the eyes closed. One key (the Space bar) is optional help.

### 6.1 The exam code

1. Press the big button (or Space) for **I am a student**.
2. Press once more, and after the beep say **all six digits in one go**:
   *"चार सात दो नौ एक तीन"* or *"four seven two nine one three"*.
3. Kalam reads the code back and opens the paper. If it could not catch the whole code, it asks
   for **one digit per press**: press, say one digit, Kalam repeats it. Say **"गलत"** / **"wrong"**
   to remove a wrong digit. The number keys on the keyboard also work.

### 6.2 Practice (the clock is stopped)

Kalam asks her name. She says her name, and when Kalam reads it back, says **"सही है"** (or holds
Space). Then she tries one command, **"कलम, मदद"** / **"Kalam, help"**. The exam then starts.

### 6.3 Answering

1. Kalam reads the question aloud, with its marks.
2. She says her answer, one sentence at a time.
3. Kalam reads the sentence back. She says **"सही है"** to write it, or **"गलत"** to say it again.
   Nothing is written until she says "सही है".
   **Only one word wrong?** She says the wrong word, **"नहीं"**, and the right word:
   *"भाव नहीं भाप"*, *"केल्सियम नहीं कैल्शियम"*. Only that word changes, and Kalam reads the line
   back again. Kalam picks the right word by listening to this and to her first recording of the line.
4. She can add more sentences to the same answer. When the answer is complete she says
   **"कलम, अगला सवाल"** (or just **"अगला सवाल"** / **"next question"**).

**On a maths paper** (the teacher ticks *Maths paper*; a title with Maths or गणित ticks it by
itself), she says the maths the way she would say it to a scribe, one step per line:
*"एक्स का वर्ग प्लस दो एक्स बराबर आठ"*. Kalam writes **x² + 2x = 8**, and reads back what it wrote,
in words. Words it understands: letter names (एक्स, वाई, ए, बी …), प्लस, माइनस, गुणा, भाग, बटा
(fraction), बराबर, का वर्ग, का घन, की घात, का पूरा वर्ग, का वर्गमूल, कोष्ठक खोलो … कोष्ठक बंद,
डिग्री, प्रतिशत, पाई, साइन / कॉस / टैन, दशमलव, and the same in English ("x squared plus two x
equals eight"). The answer sheet prints the notation and, under it, her words as she said them.
Sample maths paper code: **531974**.

### 6.4 Voice commands (start with "Kalam")

| To | Say |
|---|---|
| Hear her answer so far | "कलम, पढ़ के सुनाओ" / "Kalam, read answer" |
| Delete the last line | "कलम, लास्ट लाइन हटाओ" / "Kalam, delete last line" |
| Delete one line of this question | "कलम, लाइन दो हटाओ" / "दूसरी लाइन हटाओ" / "Kalam, delete line two" (Kalam reads that line and asks first; *"padh ke sunao"* numbers the lines) |
| Start a new paragraph | "कलम, नया पैराग्राफ" / "Kalam, new paragraph" (her next line starts it: a gap and an indent on the answer sheet) |
| Next / previous question | "कलम, अगला सवाल" / "पिछला सवाल" · "Kalam, next question" |
| Go to a question | "कलम, सवाल तीन" / "Kalam, question three" |
| Hear the question again | "कलम, सवाल दोबारा" / "Kalam, repeat question" |
| Time left (counts extra time) | "कलम, कितना टाइम बचा" / "Kalam, how much time left" |
| Where am I | "कलम, कहाँ हूँ" / "Kalam, where am I" |
| Slower or faster voice | "कलम, धीरे बोलो" / "तेज़ बोलो" |
| Switch language | "कलम, इंग्लिश में" / "Kalam, Hindi mein" |
| All commands | "कलम, मदद" / "Kalam, help" |
| Finish the exam | "कलम, एग्ज़ाम ख़त्म" / "Kalam, finish exam" (Kalam asks to confirm: "हाँ") |

### 6.5 Keys (one-key mode)

| Key | What it does |
|---|---|
| **Space: tap** | Pause to think (the exam clock keeps running). Tap again to go on |
| **Space: hold** (about 1 second) | Send the sentence. While Kalam reads a sentence back, holding means "सही है" |
| **Space: double tap** | Hear what is written for this question, and the time left |
| **→ / ←** | Next / previous question |
| **↑ / ↓** | Kalam's voice louder / softer |
| **Esc** | Pause (for the invigilator) |

- A Kalam command said on its own goes at once, with no key.
- Forgot to send? Kalam reminds her after 8 seconds of quiet and sends by itself after 15 seconds.
- Hands-free students say "कलम, रुको" to pause, "कलम, सुनो" to go on, "कलम, लिखो" to send.

## 7. After the exam: answer sheets

1. When the exam ends (by voice, or when time is up), the **answer book** opens.
2. **Print or save as PDF**: every line, with unsure words underlined, marks boxes for the
   examiner, and the invigilator's certificate.
3. Press **▶** next to a line to hear the student's own sentence, then her "सही है".
4. The **verification stamp** rechecks the record. "Log unbroken" means nothing was changed after
   the exam; if anything was changed, it says **NOT VERIFIED**.
5. All exams on this laptop are in the **Answer sheets** tab: search by student, paper or date.

## 8. Settings

All optional. Copy `.env.example` to a new file called `.env` and change a value, then start again.

| Setting | Default | What it does |
|---|---|---|
| `APP_PORT` | `8790` | The address port: http://localhost:8790 |
| `ASR_DEVICE` | `auto` | `auto` uses an NVIDIA card if there is one, else the processor |
| `ASR_ANSWER_MODEL` | `turbo-int8` | The accurate speech model for answers; `none` on a very slow laptop |
| `ASR_THREADS` | `8` | Processor threads for speech recognition |
| `APP_BIND` | `127.0.0.1` | Who may open the app: this laptop only. `0.0.0.0` = the whole room (set a teacher PIN) |
| `APP_TLS` | (off) | `1` = https with this laptop's own certificate, so other devices get the microphone (room mode) |
| `APP_HOSTS` | (none) | This laptop's Wi-Fi address(es) for the certificate, e.g. `192.168.1.20` |

Exam screen colours (yellow on black, white on black, black on white), text size, hold time
and auto-send are set in **Exam setup → Exam options**.

## 9. Problems and fixes

| Problem | Fix |
|---|---|
| `docker` is not recognised / cannot connect | Docker Desktop is not running. Open it and wait for **Engine running** |
| `port is already allocated` | Another program uses 8790. In `.env` set `APP_PORT=8791` and open http://localhost:8791 |
| The page says the listening engine is loading | Wait 1 to 2 minutes after a start |
| Kalam does not hear the student | Allow the microphone (the icon in the browser's address bar). In Exam setup step 04, pick the headset and press **Test mic** |
| The student cannot hear Kalam | Check the volume and the **Kalam's voice plays on** choice in step 04. Press ↑ during the exam |
| Kalam mishears in a noisy room | Use a headset with a mic. Press Esc to pause while the room is loud |
| The whole exam code is not understood | Kalam switches to one digit per press by itself; the number keys also work |
| Answers are slow to come back | Normal on a laptop without an NVIDIA card (about 4 seconds a sentence). With one, use the GPU command in 2.3 |
| Setup says the speech models are missing (the internet dropped during the first build) | Run `docker compose build --no-cache`, then `docker compose up`. A plain rebuild reuses the unfinished step |
| The browser crashed or the laptop restarted mid-exam | Open http://localhost:8790 again on the same laptop and press **Space** on **Continue the exam** (section 5) |
| Another laptop in room mode shows no microphone | Open the **https://** address, not http://, and allow the microphone after **Advanced → Proceed** |
| The headset was unplugged during the exam | The exam pauses. Plug it back in (or use the laptop's mic) and press **Resume exam** |
| In a very loud room Kalam asks *"शोर में ठीक से नहीं सुना। क्या आपने कहा: कलम, अगला सवाल?"* | Kalam could not hear a command clearly, so it checked it against its own command list and asks first. The student says **yes** (or holds **Space**) if that is what she said; **no** keeps it as her answer and nothing moves. In a room this loud, the **→ key** also goes to the next question |

## 10. Your data

- Everything stays **on this laptop**. Nothing is sent to the internet, and no account or API
  key is used.
- Exams, recordings and question papers are kept in a Docker volume called `…_kalam-data`. They
  survive restarts and updates.
- **After every exam, keep a copy outside the app:** open the answer sheet, press **Print or save as
  PDF**, and save the PDF (the printed copy shows the verification stamp and the log fingerprint).
- To back up everything (recordings, logs, papers), copy it out of the running app:
  `docker compose cp kalam:/data ./kalam-backup`
- **Never run `docker compose down -v` on an exam laptop.** The `-v` deletes the volume, and with it
  **every exam, recording and paper** on this laptop, with no way back. Plain `docker compose down`
  is safe. Make a backup first if anyone needs to reset Docker.
