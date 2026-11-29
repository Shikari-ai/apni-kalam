"""Screenshot every Apni Kalam screen (UI review tool).

usage: python -X utf8 tools/shoot.py <base-url> <out-dir> [--only setup,teacher,exam,sheet] [--mobile-only]

Captures, at desktop (1366x900) and phone (390x844) widths:
  setup            the invigilator's setup form (full page)
  teacher-empty    the question-paper page with no paper open
  teacher-paper    the question-paper page with a pasted 18-question paper split into rows
  exam-practice    the exam screen right after Start (practice)
  exam-confirm     a sentence waiting for "sahi hai" (amber pending box)
  exam-saved       after "sahi hai": a saved line under the question
  exam-thinking    think-paused (tap)
  exam-white / exam-light / exam-huge   the other screen colours and the biggest text
  exam-paused      the invigilator pause overlay
  sheet            the answer sheet after the exam (full page)
Runs the app in ?debug=1&quiet=1 mode (no mic, no sound), so it needs no GPU and no speech model.
"""
import argparse
import sys
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

PASTE = """Class 10 Science - Unit Test 2
Time: 90 minutes        Maximum Marks: 40
General instructions:
1. All questions are compulsory.
2. Marks are shown against each question.

Section A
1. What is photosynthesis? (1 mark)
2. Name the gas released during photosynthesis. [1]
3. Which part of the plant absorbs water? (1)
4. Define respiration. (2 marks)
5. Write two differences between arteries and veins. [2]
6. What is the function of the heart? (2)
Section B
7. Explain the structure of the human heart with its four chambers. (3 marks)
8. Why do plants need sunlight? Give two reasons. [3]
9. What is the role of chlorophyll? (3)
10. Describe the process of digestion in the stomach. (3 marks)
"""


def wait_idle(page, ms=600):
    page.wait_for_timeout(ms)


def shot(page, out, name, full=True):
    path = out / f"{name}.png"
    page.screenshot(path=str(path), full_page=full)
    print("saved", path)


def run(base, out, only, widths):
    out.mkdir(parents=True, exist_ok=True)
    with sync_playwright() as p:
        browser = p.chromium.launch(channel="chrome", headless=True, args=["--mute-audio", "--autoplay-policy=no-user-gesture-required"])
        for tag, (w, h) in widths.items():
            ctx = browser.new_context(viewport={"width": w, "height": h}, device_scale_factor=1)
            page = ctx.new_page()
            errors = []
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: errors.append(m.text) if m.type == "error" else None)
            page.on("dialog", lambda d: d.accept())
            # The debug trail panel is a developer overlay, not part of the product: hide it in shots.
            page.add_init_script("document.addEventListener('DOMContentLoaded', () => { const s = document.createElement('style'); s.textContent = '#debug{display:none!important}'; document.head.appendChild(s); });")

            if "setup" in only:
                page.goto(f"{base}/?debug=1&quiet=1")
                page.wait_for_function("() => document.querySelectorAll('#paper option').length > 1", timeout=20000)
                page.select_option("#paper", index=1)
                wait_idle(page)
                shot(page, out, f"{tag}-setup")

            if "teacher" in only:
                page.goto(f"{base}/teacher.html")
                wait_idle(page, 1200)
                shot(page, out, f"{tag}-teacher-empty")
                try:
                    page.evaluate("""(t) => {
                      const h = globalThis.kalamTeacher;
                      if (h && h.newPaper) h.newPaper();
                    }""", PASTE)
                    # open the paste box, paste, split
                    det = page.locator("details").filter(has=page.locator("textarea")).first
                    if det.count():
                        det.evaluate("d => d.open = true")
                    ta = page.locator("details textarea").first
                    if ta.count():
                        ta.fill(PASTE)
                        btn = page.get_by_role("button", name="Split into questions")
                        if btn.count():
                            btn.first.click()
                    wait_idle(page, 800)
                except Exception as e:  # keep shooting the rest
                    print("teacher paste failed:", e)
                shot(page, out, f"{tag}-teacher-paper")

            if "exam" in only or "sheet" in only:
                page.goto(f"{base}/?debug=1&quiet=1")
                page.wait_for_function("() => window.kalamDebug && document.querySelectorAll('#paper option').length > 1", timeout=20000)
                pid = page.evaluate("() => [...document.querySelectorAll('#paper option')].map(o => o.value).find(v => v === 'science-hi') || document.querySelectorAll('#paper option')[1].value")

                def look(theme="yellow", size="36"):
                    page.evaluate("([t, s]) => { const e = document.getElementById('exam'); e.dataset.theme = t; e.dataset.size = s; }", [theme, size])

                page.evaluate("(pid) => window.kalamDebug.start({student: 'Priya Sharma', paper: pid, minutes: 60, extra: 20, lang: 'hi'})", pid)
                page.wait_for_function("() => !document.getElementById('exam').hidden", timeout=10000)
                page.evaluate("() => window.kalamDebug.idle(8000)")
                wait_idle(page, 800)
                if "exam" in only:
                    shot(page, out, f"{tag}-exam-practice", full=False)
                # Leave practice: say name + yes until the first question shows.
                for _ in range(6):
                    st = page.evaluate("() => window.kalamDebug.state()")
                    if st.get("timerStarted"):
                        break
                    page.evaluate("() => window.kalamDebug.utter('प्रिया शर्मा')")
                    page.evaluate("() => window.kalamDebug.idle(4000)")
                    page.evaluate("() => window.kalamDebug.utter('सही है')")
                    page.evaluate("() => window.kalamDebug.idle(4000)")
                    page.evaluate("() => window.kalamDebug.inject({type: 'key_hold', now: performance.now()})")
                    page.evaluate("() => window.kalamDebug.idle(4000)")
                # First answer sentence, waiting for yes.
                page.evaluate("() => window.kalamDebug.utter('प्रकाश संश्लेषण वह क्रिया है जिसमें पौधे सूर्य के प्रकाश में अपना भोजन बनाते हैं', {unsure: [1]})")
                page.evaluate("() => window.kalamDebug.idle(4000)")
                wait_idle(page)
                if "exam" in only:
                    shot(page, out, f"{tag}-exam-confirm", full=False)
                page.evaluate("() => window.kalamDebug.utter('सही है')")
                page.evaluate("() => window.kalamDebug.idle(4000)")
                page.evaluate("() => window.kalamDebug.utter('इसमें कार्बन डाइऑक्साइड और पानी से ग्लूकोज बनता है')")
                page.evaluate("() => window.kalamDebug.idle(4000)")
                page.evaluate("() => window.kalamDebug.utter('सही है')")
                page.evaluate("() => window.kalamDebug.idle(4000)")
                wait_idle(page)
                if "exam" in only:
                    shot(page, out, f"{tag}-exam-saved", full=False)
                    page.evaluate("() => window.kalamDebug.key('tap')")
                    wait_idle(page)
                    shot(page, out, f"{tag}-exam-thinking", full=False)
                    page.evaluate("() => window.kalamDebug.key('tap')")
                    for theme, size, name in (("white", "48", "exam-white"), ("light", "36", "exam-light"), ("yellow", "64", "exam-huge")):
                        look(theme, size)
                        wait_idle(page, 300)
                        shot(page, out, f"{tag}-{name}", full=False)
                    look()
                    page.keyboard.press("Escape")
                    wait_idle(page)
                    shot(page, out, f"{tag}-exam-paused", full=False)
                    page.keyboard.press("Escape")
                    wait_idle(page)
                if "sheet" in only:
                    page.keyboard.press("Escape")
                    page.wait_for_selector("#end-btn", state="visible", timeout=5000)
                    page.click("#end-btn")
                    if page.locator("#end-yes").count():
                        page.wait_for_selector("#end-yes", state="visible", timeout=5000)
                        page.click("#end-yes")
                    page.wait_for_selector("#sheet:not([hidden]) .q-block", timeout=15000)
                    wait_idle(page, 800)
                    shot(page, out, f"{tag}-sheet")
            if errors:
                print(f"[{tag}] page errors:", *errors[:10], sep="\n  ")
            ctx.close()
        browser.close()


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base")
    ap.add_argument("out")
    ap.add_argument("--only", default="setup,teacher,exam,sheet")
    ap.add_argument("--mobile-only", action="store_true")
    ap.add_argument("--desktop-only", action="store_true")
    a = ap.parse_args()
    widths = {"desktop": (1366, 900), "phone": (390, 844)}
    if a.mobile_only:
        widths = {"phone": widths["phone"]}
    if a.desktop_only:
        widths = {"desktop": widths["desktop"]}
    t0 = time.time()
    run(a.base.rstrip("/"), Path(a.out), set(a.only.split(",")), widths)
    print(f"done in {time.time() - t0:.1f} s")
