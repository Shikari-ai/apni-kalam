"""Record the Apni Kalam demo: the real app (docker, GPU) driven like a real exam.

A virtual student (Piper Hindi voice) speaks into the microphone (tests/e2e/fake_mic.js); the
teacher's and student's actions are real clicks and key presses. Recorded:
  - the screen (Playwright video, 1920x960: a caption band is added below it in edit.py)
  - every sound the page makes (Kalam's voice, beeps, her voice into the mic, the answer sheet's
    playback), mixed inside the page and saved as one audio file
  - scene markers with times, for the captions and cuts in edit.py
usage: PYTHONIOENCODING=utf-8 python tools/demo/director.py [--base http://localhost:8790] [--out DIR]
"""
import argparse
import base64
import io
import json
import re
import sys
import time
import urllib.request
import wave
from pathlib import Path

import numpy as np
from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tests" / "e2e"))
import make_clips  # noqa: E402

W, H = 1920, 900
VOICE = "hi"                      # Piper hi_IN-priyamvada (the virtual student)

PAPER = """विज्ञान — इकाई परीक्षा (कक्षा 10)
समय: 30 मिनट   अधिकतम अंक: 10
1. प्रकाश संश्लेषण क्या है? (3 अंक)
2. मानव हृदय में कितने कक्ष होते हैं? (3 अंक)
3. पानी किस तापमान पर उबलता है? (4 अंक)
"""

SPOKEN = {}                       # clip key -> what the student said (for the subtitles)
DIGITS = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]

# Everything the page plays goes into one mix that a MediaRecorder saves (after fake_mic.js).
RECORDER = r"""
(() => {
  const AC = window.AudioContext;
  let mix = null, mixDest = null, recorder = null, chunks = [], micAdded = false;
  const taps = new WeakMap();
  function ensureMix() {
    if (mix) return;
    mix = new AC({ sampleRate: 48000 });
    mixDest = mix.createMediaStreamDestination();
  }
  function tap(ctx) {
    let t = taps.get(ctx);
    if (t) return t;
    t = ctx.createMediaStreamDestination();
    taps.set(ctx, t);
    ensureMix();
    mix.createMediaStreamSource(t.stream).connect(mixDest);
    return t;
  }
  const prev = AudioNode.prototype.connect;
  AudioNode.prototype.connect = function (target, ...rest) {
    const r = prev.call(this, target, ...rest);
    try { if (target instanceof AudioDestinationNode && this.context !== mix) prev.call(this, tap(this.context)); } catch (e) { /* never break the app */ }
    return r;
  };
  // Her live voice is not taken from the mic stream (it can drop out when the app reopens the mic):
  // edit.py lays her clean clips in at the exact times she spoke (take.json events).
  // <audio> playback (her recorded voice on the answer sheet)
  const play = HTMLMediaElement.prototype.play;
  const routed = new WeakSet();
  HTMLMediaElement.prototype.play = function (...a) {
    try {
      if (!routed.has(this)) {
        ensureMix(); routed.add(this);
        const src = mix.createMediaElementSource(this);
        prev.call(src, mix.destination); prev.call(src, mixDest);
      }
    } catch (e) { /* */ }
    return play.apply(this, a);
  };
  window.__rec = {
    start() {
      ensureMix();
      try { mix.resume(); } catch (e) { /* */ }
      recorder = new MediaRecorder(mixDest.stream, { mimeType: 'audio/webm;codecs=opus', audioBitsPerSecond: 160000 });
      chunks = [];
      recorder.ondataavailable = (e) => { if (e.data && e.data.size) chunks.push(e.data); };
      recorder.start(1000);
      return Date.now();
    },
    stop() {
      return new Promise((resolve) => {
        recorder.onstop = async () => {
          const b = new Blob(chunks, { type: 'audio/webm' });
          const buf = new Uint8Array(await b.arrayBuffer());
          let s = '';
          for (let i = 0; i < buf.length; i += 0x8000) s += String.fromCharCode.apply(null, buf.subarray(i, i + 0x8000));
          resolve(btoa(s));
        };
        recorder.stop();
      });
    },
  };
})();
"""


def wav_of(text, speed=1.0):
    x = make_clips.synth(text, VOICE, speed)
    x = make_clips.to_level(np.concatenate([np.zeros(3200, np.float32), x.astype(np.float32), np.zeros(3200, np.float32)]), -21.0)
    b = io.BytesIO()
    with wave.open(b, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return b.getvalue()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--out", default=None)
    ap.add_argument("--scene", choices=["science", "maths"], default="science",
                    help="science: the teacher, the code, a slip and its fix, the answer book; maths: one spoken maths line")
    a = ap.parse_args()
    a.out = a.out or str(ROOT / "deck" / ("demo-take" if a.scene == "science" else "demo-take-maths"))
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    marks = []
    clips = {}

    with sync_playwright() as p:
        b = p.chromium.launch(channel="chrome", args=["--autoplay-policy=no-user-gesture-required", "--mute-audio",
                                                      "--disable-background-timer-throttling", "--disable-renderer-backgrounding"])
        ctx = b.new_context(viewport={"width": W, "height": H}, permissions=["microphone"],
                            record_video_dir=str(out), record_video_size={"width": W, "height": H}, locale="en-IN")
        ctx.route("**/__e2e__/**", lambda r: r.fulfill(status=200, body=clips[r.request.url.rsplit("/", 1)[1].split(".")[0]],
                                                       headers={"Content-Type": "audio/wav"}))
        # The film skips the practice round (core.js option practice: false): no time for it in 3 minutes.
        core_js = (ROOT / "web" / "core.js").read_text("utf-8").replace("practice: true, //", "practice: false, //", 1)
        ctx.route("**/core.js", lambda r: r.fulfill(status=200, body=core_js, headers={"Content-Type": "text/javascript; charset=utf-8"}))
        # Without practice, nothing asks her name, so the invigilator's typed name stays after the code
        # (the app clears it for the practice round to fill), and the calibration screen does not say "practice".
        app_js = (ROOT / "web" / "app.js").read_text("utf-8")
        for a_, b_ in [("$('student').value = '';\n  if ($('roll'))", "if ($('roll'))"), ("const practice = inPractice() || ds === 'CALIBRATING';", "const practice = inPractice();")]:
            assert a_ in app_js, a_
            app_js = app_js.replace(a_, b_, 1)
        ctx.route("**/app.js", lambda r: r.fulfill(status=200, body=app_js, headers={"Content-Type": "text/javascript; charset=utf-8"}))
        ctx.add_init_script(path=str(ROOT / "tests" / "e2e" / "fake_mic.js"))
        ctx.add_init_script(RECORDER)
        pg = ctx.new_page()
        video_t0 = pg.evaluate("Date.now()")
        logs = []
        pg.on("console", lambda m: logs.append(m.text[:200]))

        def mark(name, **kw):
            marks.append({"name": name, "t": pg.evaluate("Date.now()"), **kw})
            print(f"  [{len(marks):02d}] {name}", flush=True)

        def state():
            return pg.evaluate("() => document.getElementById('badge')?.dataset.state || ''")

        def kalam_quiet(ms=700, timeout=60):
            """Wait until Kalam has said everything (no app sound for `ms`)."""
            t_end = time.time() + timeout
            quiet_since = None
            while time.time() < t_end:
                playing = pg.evaluate("""() => { const e = window.__student.events;
                    const s = e.filter(x => x.type === 'app_play').length, f = e.filter(x => x.type === 'app_play_end').length;
                    return s > f; }""")
                if playing:
                    quiet_since = None
                elif quiet_since is None:
                    quiet_since = time.time()
                elif (time.time() - quiet_since) * 1000 >= ms:
                    return True
                pg.wait_for_timeout(150)
            return False

        synth = {}

        def presynth(texts):
            for t in texts:
                if t not in synth:
                    synth[t] = wav_of(t)

        def say(key, text, speed=1.0):
            SPOKEN[key] = text
            presynth([text])                       # made before the exam starts: no gap while she "thinks"
            clips[key] = synth[text]
            r = pg.evaluate("(u) => window.__student.play(u)", f"/__e2e__/{key}.wav")
            return r

        def hold_space(ms=1300):
            pg.keyboard.down("Space"); pg.wait_for_timeout(ms); pg.keyboard.up("Space")

        def wait_state(states, timeout=40):
            t_end = time.time() + timeout
            while time.time() < t_end:
                if state() in states:
                    return True
                pg.wait_for_timeout(200)
            return False

        try:
            presynth(SCRIPT if a.scene == "science" else MATH_SCRIPT)
            say.pre = presynth
            run_scenes(pg, a, mark, state, kalam_quiet, say, hold_space, wait_state)
        except Exception as exc:
            mark("FAILED", error=str(exc)[:300], state=state())
            dump = {"marks": marks, "heard": [l for l in logs if "[kalam]" in l][-30:],
                    "events": pg.evaluate("() => window.__student.events.slice(-60)")}
            (out / "failed.json").write_text(json.dumps(dump, ensure_ascii=False, indent=1), "utf-8")
            raise
        code = marks_code[0] if marks_code else ""
        events = pg.evaluate("() => window.__student.events.filter(e => ['app_play', 'app_play_end', 'student_say_start', 'student_say_end', 'app_beep'].includes(e.type))")
        audio_b64 = pg.evaluate("() => window.__rec.stop()")
        (out / "audio.webm").write_bytes(base64.b64decode(audio_b64))
        video_path = pg.video.path()
        ctx.close()
        b.close()
    Path(video_path).replace(out / "video.webm")
    sd = out / "student"; sd.mkdir(exist_ok=True)
    for k, wav in clips.items():
        (sd / f"{k}.wav").write_bytes(wav)
    meta = {"video_t0": video_t0, "audio_t0": AUDIO_T0[0], "marks": marks, "code": code, "events": events,
            "student_lines": {k: v for k, v in SPOKEN.items()}, "heard": [l for l in logs if "[kalam]" in l][:40]}
    (out / "take.json").write_text(json.dumps(meta, ensure_ascii=False, indent=1), "utf-8")
    print("saved", out)


STUDENT_NAME = "प्रिया शर्मा"
A1_SLIP = "प्रकाश संश्लेषण में पौधे रात में भोजन बनाते हैं"
A1_RIGHT = "प्रकाश संश्लेषण में पौधे सूरज की रोशनी से अपना भोजन बनाते हैं, और ऑक्सीजन छोड़ते हैं"
SCRIPT = [A1_SLIP, A1_RIGHT, "नहीं, गलत है", "सही है", "कलम, एग्ज़ाम ख़त्म", "हाँ, ख़त्म करो"]
MATHS_CODE = "531974"                       # web/papers/maths-hi.json, question 1: हल कीजिए: x² + 2x = 8
M1 = "एक्स का वर्ग प्लस दो एक्स माइनस आठ बराबर शून्य"
M1_READBACK = "एक्स का वर्ग प्लस 2 एक्स माइनस 8 बराबर 0"   # what Kalam says back when the notation is x² + 2x − 8 = 0
MATH_SCRIPT = [M1, "नहीं, गलत है", "सही है"]
marks_code = []
AUDIO_T0 = [0]


def run_scenes(pg, a, mark, state, kalam_quiet, say, hold_space, wait_state):
    if True:
        # ---------------------------------------------------------------- 1. teacher: the paper and its code
        if a.scene == "science":
            pg.goto(a.base + "/teacher.html")
            pg.wait_for_timeout(1500)
            mark("teacher")
            pg.click("#new-btn"); pg.wait_for_timeout(600)
            pg.click("#paste")
            pg.evaluate("(t) => { const el = document.getElementById('paste'); el.value = t; el.dispatchEvent(new Event('input', {bubbles: true})); }", PAPER)
            pg.wait_for_timeout(1500)
            mark("split")
            pg.click("#split-btn"); pg.wait_for_timeout(2200)
            pg.mouse.wheel(0, 500); pg.wait_for_timeout(1500); pg.mouse.wheel(0, -500); pg.wait_for_timeout(500)
            mark("save")
            pg.click("#save-btn")
            pg.wait_for_selector("#code-card:not([hidden])", timeout=15000)
            pg.wait_for_timeout(500)
            code = pg.text_content("#code-value").replace(" ", "").strip()
            marks_code.append(code)
            mark("code", code=code)
            pg.wait_for_timeout(3500)
        else:                                      # the maths take: the sample maths paper (web/papers/maths-hi.json)
            marks_code.append(MATHS_CODE)
        say.pre([" ".join(DIGITS[int(d)] for d in marks_code[0])])     # her code, ready before she is asked

        # The student speaks only after Kalam's "listening" beep, like a real student.
        LAST = [0]
        listens = lambda: pg.evaluate("() => window.__student.events.filter(e => e.type === 'app_beep' && e.kind === 'listen').length")
        playing = lambda: pg.evaluate("""() => { const e = window.__student.events;
            return e.filter(x => x.type === 'app_play').length > e.filter(x => x.type === 'app_play_end').length; }""")

        def wait_listen(timeout=90):
            t_end = time.time() + timeout
            while time.time() < t_end:
                if listens() > LAST[0] and not playing():
                    pg.wait_for_timeout(350)
                    return True
                pg.wait_for_timeout(120)
            raise TimeoutError(f"Kalam never listened (state {state()})")

        def turn(key, text, hold=False, name=None):
            wait_listen()
            if name:
                mark(name)
            say(key, text)
            if hold:                               # one-key mode: hold Space to send the sentence
                pg.wait_for_timeout(450); hold_space()
            LAST[0] = listens()

        # ---------------------------------------------------------------- 2. student: home and the exam code
        pg.goto(a.base + "/?home=1")
        pg.wait_for_selector("#home:not([hidden])"); pg.wait_for_function("() => window.__student")
        pg.evaluate("(n) => { const el = document.getElementById('student'); if (el) el.value = n; }", STUDENT_NAME)
        AUDIO_T0[0] = pg.evaluate("() => window.__rec.start()")      # the teacher page makes no sound
        mark("home")
        pg.wait_for_timeout(2500)
        pg.keyboard.press("Space")
        pg.wait_for_selector("#join:not([hidden])")
        mark("code_screen")
        kalam_quiet(900)
        pg.wait_for_timeout(500)
        LAST[0] = listens()
        pg.keyboard.press("Space")
        code = marks_code[0]
        turn("code", " ".join(DIGITS[int(d)] for d in code), name="say_code")
        pg.wait_for_selector("#exam:not([hidden])", timeout=30000)
        mark("exam_open")

        last_kalam = lambda: pg.evaluate("""() => { const e = window.__student.events.filter(x => x.type === 'app_play' && x.text);
            return e.length ? e[e.length - 1].text : ''; }""")
        kalam_since = lambda n: pg.evaluate("(n) => window.__student.events.filter(x => x.type === 'app_play' && x.text).slice(n).map(x => x.text).join(' ')", n)
        n_kalam = lambda: pg.evaluate("() => window.__student.events.filter(x => x.type === 'app_play' && x.text).length")

        ASKED = r"सही है या गलत|पहले बताइए"
        UNKNOWN = r"आंसर में लिखूँ"

        def reply(key, text, retry_if=ASKED, name=None, tries=3):
            """Say it; say it again only if Kalam asks again (a real student would)."""
            for k in range(tries):
                wait_listen(); n0 = n_kalam()                   # only what Kalam says after this line counts
                turn(f"{key}{k or ''}", text, name=name if k == 0 else None)
                wait_listen(); LAST[0] = listens() - 1          # look, but let the next turn use this beep
                said = kalam_since(n0)
                if re.search(UNKNOWN, said):                    # misheard as words: "no", then again
                    turn(f"{key}_no{k}", "नहीं, गलत है"); wait_listen(); LAST[0] = listens() - 1
                    continue
                if not re.search(retry_if, said):
                    return True
                mark(f"{key}_again", said=said[:80])
            return False

        def answer(key, text, name=None):
            """Her sentence, sent with a Space hold; held again if Kalam only reminds her to send."""
            wait_listen(); n0 = n_kalam()
            turn(key, text, hold=True, name=name)
            for _ in range(2):
                wait_listen(); LAST[0] = listens() - 1
                said = kalam_since(n0)
                if "मैंने लिखा" in said:
                    return True
                if "स्पेस दबाकर" in said:
                    hold_space(); LAST[0] = listens(); n0 = n_kalam()
            return False

        if a.scene == "maths":
            # ------------------------------------------------------------ maths: one spoken line becomes notation
            for k in range(3):
                answer(f"m1{k or ''}", M1, name="m_answer" if k == 0 else None)
                if M1_READBACK in last_kalam():
                    break
                mark(f"m1_wrong{k}", said=last_kalam()[:80])
                reply(f"m1_no{k}", "नहीं, गलत है")           # Kalam wrote something else: "galat", then again
            reply("myes", "सही है", name="m_yes")
            mark("end")
            pg.wait_for_timeout(1500)
            return

        # ---------------------------------------------------------------- 3. question 1: a slip, "galat", the right answer
        answer("a1", A1_SLIP, name="answer1")
        reply("no1", "नहीं, गलत है", name="galat")
        answer("a1b", A1_RIGHT, name="answer1b")
        reply("yes1", "सही है", name="yes")

        # ---------------------------------------------------------------- 6. finish and the answer book
        reply("fin", "कलम, एग्ज़ाम ख़त्म", name="finish")
        turn("haan", "हाँ, ख़त्म करो", name="haan")
        try:
            pg.wait_for_selector("#sheet:not([hidden]) .q-block", timeout=12000)
        except Exception:
            mark("haan_not_heard", state=state())
            kalam_quiet(800)
            if state() == "CONFIRM_ACTION":
                hold_space()                       # one key: a hold is "yes"
            pg.wait_for_selector("#sheet:not([hidden]) .q-block", timeout=30000)
        kalam_quiet(1500, timeout=30)
        mark("sheet")
        pg.wait_for_timeout(3000)                  # the answer book's header: name, paper, time
        mark("play_voice")
        play = pg.locator("button.play").first
        pg.evaluate("(el) => el.scrollIntoView({behavior: 'smooth', block: 'center'})", play.element_handle())
        pg.wait_for_timeout(1500)
        play.click()                               # her own sentence, then her "sahi hai"
        pg.wait_for_timeout(9000)
        mark("stamp")
        stamp = pg.locator(".integrity").first
        pg.evaluate("(el) => el.scrollIntoView({behavior: 'smooth', block: 'center'})", stamp.element_handle())
        pg.wait_for_timeout(4500)
        mark("end")
        pg.wait_for_timeout(1500)


if __name__ == "__main__":
    main()
