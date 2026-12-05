"""Student mode end to end: Home -> "I am a student" -> say the exam code -> exam.

The virtual student (Piper voice into Chrome's fake mic, tests/e2e/fake_mic.js) presses Space,
waits for the beep and says the whole code in one go (the screen's first press); if that does not
open the paper she goes on one digit per press (--per-digit skips the whole-code try). Checks: the exam screen
opens on the right paper, Kalam says which paper it is, and (typed run) the number keys work.

usage: PYTHONIOENCODING=utf-8 python tests/e2e/code_join_check.py [--base http://localhost:8790]
       [--code 472913] [--voice hi|en] [--typed] [--headed]
"""
import argparse
import io
import json
import sys
import tempfile
import time
import wave
from pathlib import Path

import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import make_clips  # noqa: E402

HI = ["शून्य", "एक", "दो", "तीन", "चार", "पाँच", "छह", "सात", "आठ", "नौ"]
EN = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"]


def wav(x: np.ndarray) -> bytes:
    pad = np.zeros(int(0.25 * 16000), np.float32)
    x = make_clips.to_level(np.concatenate([pad, x, pad]), -23.0)
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(16000)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype("<i2").tobytes())
    return buf.getvalue()


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://localhost:8790")
    ap.add_argument("--code", default="472913")
    ap.add_argument("--voice", default="hi")
    ap.add_argument("--typed", action="store_true")
    ap.add_argument("--per-digit", action="store_true")
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--phone", action="store_true", help="a Pixel 7 (touch, phone screen): taps instead of Space")
    a = ap.parse_args()
    words = HI if a.voice.startswith("hi") else EN
    # a person who is not understood says it again a little slower or faster: 3 takes per digit
    clips = {f"{d}_{k}": wav(make_clips.synth(words[d], a.voice, sp)) for d in range(10) for k, sp in enumerate((1.0, 0.85, 1.2))}
    clips["whole"] = wav(make_clips.synth(", ".join(words[int(d)] for d in a.code), a.voice))
    undo_word = "गलत" if a.voice.startswith("hi") else "wrong"
    clips.update({f"undo_{k}": wav(make_clips.synth(undo_word, a.voice, sp)) for k, sp in enumerate((1.0, 0.85, 1.2))})
    undos = 0
    undos_at: dict = {}
    # after Kalam's hint ("say it in English"), she says the English word (as her Hindi voice says it)
    EN_IN_HI = ["ज़ीरो", "वन", "टू", "थ्री", "फ़ोर", "फ़ाइव", "सिक्स", "सेवन", "एट", "नाइन"]
    if a.voice.startswith("hi"):
        clips.update({f"en{d}": wav(make_clips.synth(EN_IN_HI[d], a.voice)) for d in range(10)})
    tries: dict = {}
    from playwright.sync_api import sync_playwright
    t0 = time.time()
    res = {"code": a.code, "voice": a.voice, "typed": a.typed, "presses": 0, "heard": [], "ok": False}
    with sync_playwright() as p:
        dev = {k: v for k, v in p.devices["Pixel 7"].items() if k != "default_browser_type"} if a.phone             else {"viewport": {"width": 1280, "height": 800}}
        ctx = p.chromium.launch_persistent_context(
            tempfile.mkdtemp(prefix="kalam-code-"), channel="chrome", headless=not a.headed, ignore_https_errors=True,  # room mode (APP_TLS=1)
            args=["--autoplay-policy=no-user-gesture-required", "--mute-audio", "--disable-background-timer-throttling",
                  "--disable-renderer-backgrounding", "--no-first-run"],
            permissions=["microphone"], locale="en-IN", **dev)
        ctx.route("**/__e2e__/**", lambda r: r.fulfill(status=200, body=clips[r.request.url.rsplit("/", 1)[1].split(".")[0]],
                                                      headers={"Content-Type": "audio/wav"}))
        ctx.add_init_script(path=str(HERE / "fake_mic.js"))
        page = ctx.pages[0]
        logs = []
        page.on("console", lambda m: logs.append(m.text))
        page.on("pageerror", lambda e: logs.append("PAGEERROR " + str(e)))
        # a press: Space on a laptop; on a phone she taps the big button
        press = (lambda: page.tap("#join-btn")) if a.phone else (lambda: page.keyboard.press("Space"))
        res["phone"] = a.phone
        page.goto(f"{a.base}/?home=1")
        page.wait_for_selector("#home:not([hidden])")
        page.wait_for_function("() => window.__student")
        if a.phone:
            page.tap("#home-student")                      # "I am a student"
        else:
            page.keyboard.press("Space")                   # "I am a student"
        page.wait_for_selector("#join:not([hidden])")
        page.wait_for_timeout(1200)
        filled = lambda: page.evaluate("() => [...document.querySelectorAll('#join-digits li')].map(li => li.textContent).join('')")
        want = list(a.code)
        deadline = time.time() + 240
        res["whole_ok"] = None
        if not a.typed:
            page.wait_for_function("() => document.getElementById('join').dataset.mode === 'idle'", timeout=30000)
            if a.per_digit:            # say one digit at the first press: the screen goes on digit by digit
                press(); page.wait_for_timeout(650)
                page.evaluate("(u) => window.__student.play(u)", f"/__e2e__/{want[0]}_0.wav")
                tries[0] = 1
            else:                      # all six digits in one go
                press(); page.wait_for_timeout(650)
                page.evaluate("(u) => window.__student.play(u)", "/__e2e__/whole.wav")
            res["presses"] += 1
            page.wait_for_function("() => document.getElementById('join').dataset.mode !== 'listening' || !document.getElementById('exam').hidden", timeout=30000)
            page.wait_for_function("() => ['idle', 'wrong'].includes(document.getElementById('join').dataset.mode) || !document.getElementById('exam').hidden", timeout=40000)
            if not a.per_digit:
                res["whole_ok"] = page.is_visible("#exam")
            page.wait_for_timeout(300)
        while time.time() < deadline and page.is_hidden("#exam"):
            got = filled()
            mode = page.evaluate("() => document.getElementById('join').dataset.mode")
            if mode in ("busy", "found", "listening"):
                page.wait_for_timeout(250); continue
            fix = page.evaluate("() => [...document.querySelectorAll('#join-digits li')].findIndex(li => li.dataset.s === 'fix')")
            # what to say next: the digit at the first wrong / empty / "say again" place
            if fix >= 0:
                pos = fix
            else:
                wrong = next((i for i, c in enumerate(got) if c != want[i]), None)
                if wrong is not None:                       # she hears a wrong digit read back: "गलत"
                    res["presses"] += 1
                    if a.typed:
                        page.keyboard.press("Backspace")
                        page.wait_for_timeout(600); continue
                    press(); page.wait_for_timeout(650)
                    page.evaluate("(u) => window.__student.play(u)", f"/__e2e__/undo_{undos % 3}.wav")
                    undos += 1
                    undos_at[wrong] = undos_at.get(wrong, 0) + 1
                    res["spoken_undos"] = undos
                    page.wait_for_function("() => document.getElementById('join').dataset.mode !== 'listening'", timeout=20000)
                    page.wait_for_function("() => ['idle', 'wrong'].includes(document.getElementById('join').dataset.mode)", timeout=30000)
                    page.wait_for_timeout(300); continue
                pos = len(got)
            if pos >= len(want):
                page.wait_for_timeout(300); continue
            res["presses"] += 1
            if a.typed:
                page.keyboard.press(want[pos])
                page.wait_for_timeout(500)
                continue
            press()                                        # press, beep, then say one digit
            page.wait_for_timeout(650)
            k = tries.get(pos, 0); tries[pos] = k + 1
            clip = f"en{want[pos]}" if (undos_at.get(pos, 0) >= 2 or k >= 2) and a.voice.startswith("hi") else f"{want[pos]}_{k % 3}"
            page.evaluate("(u) => window.__student.play(u)", f"/__e2e__/{clip}.wav")
            page.wait_for_function("() => document.getElementById('join').dataset.mode !== 'listening' || !document.getElementById('exam').hidden", timeout=20000)
            page.wait_for_function("() => document.getElementById('join').dataset.mode === 'idle' || document.getElementById('join').dataset.mode === 'wrong' || !document.getElementById('exam').hidden", timeout=30000)
            page.wait_for_timeout(300)
        res["tries_per_digit"] = tries
        res["heard"] = [l for l in logs if "join heard" in l]
        res["exam_open"] = page.is_visible("#exam")
        if res["exam_open"]:
            page.wait_for_timeout(9000)                    # calibrate + "today's paper" line
            said = page.evaluate("() => (window.__student.events || []).filter(e => e.type === 'app_play' || e.type === 'say').map(e => e.text || '').join(' | ')")
            res["paper_intro_said"] = "आज का प्रश्नपत्र" in said or "Today's paper" in said
            res["qtext"] = page.text_content("#qtext")
            res["ok"] = True
            page.keyboard.press("Escape")
            page.wait_for_selector("#end-btn", state="visible")
            page.click("#end-btn"); page.wait_for_selector("#end-yes", state="visible"); page.click("#end-yes")
            page.wait_for_selector("#sheet:not([hidden]) .q-block", timeout=20000)
            res["sheet_has_code"] = (a.code[:3] + " " + a.code[3:]) in page.text_content("#sheet-body")
        res["errors"] = [l for l in logs if l.startswith("PAGEERROR")][:5]
        res["seconds"] = round(time.time() - t0, 1)
        ctx.close()
    print(json.dumps(res, ensure_ascii=False, indent=1))
    return 0 if res["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
