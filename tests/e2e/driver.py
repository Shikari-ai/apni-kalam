"""Run ONE virtual-student scenario in Google Chrome and score it.

    python tests/e2e/driver.py tests/e2e/scenarios/a_hindi_clean.json --out eval/e2e/<run>/a_hindi_clean

The student is a policy, not a tape: she polls window.kalamDebug.state() (read only) and
the DOM to see what the app is waiting for, and only speaks (plays a WAV into the fake
mic, see fake_mic.js) when the app is listening, after a 0.5-2 s human delay. She judges
every read-back like a person would: "sahi hai" when it matches what she said (folded WER
<= 0.25), otherwise "galat" and she says it again; a misheard command gets a "galat"/"nahi"
and a rephrase.

Turn ending (the setup option, docs/ONE_KEY_SPEC.md + docs/ONE_KEY_V2.md):
  key (the app's default)  she speaks her answer (or a Kalam command), then HOLDS Space
                           (~1.2 s, a real key press: Playwright keyboard.down / up) to send
                           it. A TAP (~150 ms) pauses her thinking and resumes it (the app acts
                           400 ms after the release, its double-tap window). A DOUBLE TAP (two
                           ~120 ms presses ~150 ms apart) asks for the review while answering,
                           or the read-back again while confirming. A step with send "forget"
                           never presses: the app's guard reminds her at 8 s and sends at 15 s.
                           Replies ("sahi hai", "galat") end by themselves after ~1 s of quiet.
                           A hands-free scenario never touches a key: "Kalam, ruko" pauses,
                           "Kalam, suno" resumes, "Kalam, likho" sends.
  auto                     the old flow: 1.5 s of quiet ends every sentence; no keys at all.

The only clicks are the invigilator's: fill the setup form and Start. kalamDebug.key /
utter / inject are never used in a voice scenario. If the exam cannot be finished by
voice, the harness ends it like an invigilator would (Esc, End exam) to collect the sheet,
and the scenario is marked NOT finished unaided.

Writes <out>/result.json, setup.png, exam.png, sheet.png, trace.json.
"""
from __future__ import annotations

import argparse
import json
import os
import random
import re
import shutil
import statistics
import sys
import tempfile
import time
import traceback
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import textnorm as tn  # noqa: E402
from common import (BASE_URL, CLIPS_DIR, HERE, MANIFEST, PHRASES, TURN_LOG, answer_text, auto_send_s, clip_key,  # noqa: E402
                    phrases_of, turn_mode, turn_phrases_of, uses_voice_controls)

ACCEPT_WER = 0.25            # the student says "sahi hai" when the read-back is this close (folded WER) ...
ACCEPT_CER = 0.15            # ... or this close in folded characters: she HEARS it, "इसमें" / "इस में" sound the same
DEADLINE_S = {"key": 420, "auto": 330}   # all spoken steps must be done by then (scenario "deadline_s" overrides)
HUMAN_DELAY = (0.5, 2.0)     # before she starts speaking
SEND_DELAY = (0.3, 0.9)      # her last word -> she presses Space to send
TAP_MS = 150                 # a tap (pause / resume thinking)
DOUBLE_PRESS_MS = 120        # each press of a double tap ...
DOUBLE_GAP_MS = 150          # ... and the gap between them (the app's window is 400 ms after the first release)
TAP_EFFECT_S = 4             # how long she waits for a tap / double tap to take effect (a tap acts ~0.4 s after release)
HOLD_EXTRA_MS = 200          # she holds a little past the app's threshold (1.0 s -> 1.2 s)
AUTO_SEND_DEFAULT_S = 15     # the app's default "Auto-send after silence" (docs/ONE_KEY_V2.md)
REVIEW_LINE_MATCH = 0.75     # a saved line "is in" the spoken review at this folded partial similarity
                             # (the review puts "shayad" before unsure words, like "padh ke sunao")
# What the app says, by line (web/lang.js, hi + en), to label its speech in the evidence.
APP_LINES = {
    "send_reminder": r"भेजना हो तो|Hold Space to send",
    "auto_sending": r"भेज रहा हूँ|भेज रही हूँ|Sending it",
    "review_lines": r"अब तक आपने लिखा|so far you wrote",
    "review_empty": r"इस सवाल का अभी कुछ नहीं लिखा|Nothing written for this question",
    "review_progress": r"में से .*(सवाल|जवाब)|Answered \d+ of \d+",
    "time_left": r"मिनट|सेकंड|minute|second",
    "review_go_on": r"आगे बोलने के लिए|Tap Space to go on",
    "cmd_send_first": r"फिर कमांड दीजिए|Then give the command",
    "cmd_key_unknown": r"यह कोई कमांड नहीं है|That is not a command",
}


def says(key: str, text: str) -> bool:
    return bool(text) and bool(re.search(APP_LINES[key], text))
SEGMENT_GAP_MS = 1200        # quiet before a spoken "Kalam, ruko": the app cuts speech into segments at 800 ms
VOICE_CONTROL_WAIT_S = 5     # how long she waits for "Kalam, ruko / suno / likho" to take effect (the app needs ~1.7 s)
PART_MATCH = 0.6             # a saved line "contains" a part when the part's folded partial similarity >= this

TURN_PHRASE_MATCH = 0.8      # a text "contains" a turn command phrase at this folded partial similarity


def has_turn_phrase(text: str, phrases: list[str]) -> bool:
    """Does `text` hold one of her spoken turn commands ("Kalam, likho" heard as "कलम लेक दो" too)?"""
    return bool(text) and any(tn.partial_similarity(p, text) >= TURN_PHRASE_MATCH for p in phrases)


def to_notation(texts: list[str]) -> list[str]:
    """The app's own maths writing (web/math.js toNotation) for each text; numbers become digits."""
    import subprocess
    js = ("import('file:///" + (HERE.parents[1] / "web" / "math.js").as_posix() + "').then(m => {"
          "const t = JSON.parse(require('fs').readFileSync(0, 'utf8'));"
          "process.stdout.write(JSON.stringify(t.map(x => m.toNotation(x))));})")
    try:
        r = subprocess.run(["node", "-e", js], input=json.dumps(texts), capture_output=True, text=True,
                           encoding="utf-8", timeout=20)
        return json.loads(r.stdout)
    except Exception:
        return texts


# How picky the virtual student is (E2E_STUDENT). "strict" (the default since 30 Nov): she says "sahi
# hai" only to a read-back that is word for word what she said, spacing aside ("चंद्र शेखर" and
# "चंद्रशेखर" sound the same), as a real student would. "lenient" (the old rule): up to ACCEPT_WER of
# the words, or ACCEPT_CER of the characters, may be wrong. The lenient rule let "भाप" (steam) be saved
# as "भाव" (feeling) and still counted the exam as passed; reports say which rule a run used.
STUDENT = os.environ.get("E2E_STUDENT", "strict").strip().lower()
STUDENT_RULE = ("strict: accepts a read-back only if it is word for word what she said "
                "(spacing, punctuation and same-sounding spellings aside)"
                if STUDENT != "lenient" else
                f"lenient: accepts a read-back with up to {int(ACCEPT_WER * 100)}% of the words wrong")


def same_words(said: str, heard: str) -> bool:
    """Word for word what she said (textnorm.same_words), numbers in either form: "20%" /
    "बीस प्रतिशत", "1963" / "एक हजार नौ सौ तिरेसठ". Used by the strict student and the exact counts.
    (Until 30 Nov 17:00 the strict student compared with WER's fuzzy fold, which passed "विवाहित"
    for "वैवाहिक" and "थलचट" for "तलछट"; this is the fix.)"""
    if tn.same_words(said, heard):
        return True
    a2, b2 = to_notation([said, heard])
    return tn.same_words(a2, b2)


# Fix one word ("भाव नहीं भाप", 30 Nov): when a read-back is wrong by exactly one word, the strict
# student names the wrong word and says the right one instead of "galat" (at most twice per line).
# E2E_FIX=0 turns it off (she says galat, as before).
FIX_ON = os.environ.get("E2E_FIX", "1").strip() != "0"
FIX_MAX = 2


def one_word_swap(said: str, heard: str) -> tuple[str, str] | None:
    """(wrong word as heard, right word as said) when the read-back differs from what she said in
    exactly one word; else None."""
    import difflib
    a = [tn.spelling_key(t) for t in tn.tokens(tn.number_words_to_digits(said))]
    b = [tn.spelling_key(t) for t in tn.tokens(tn.number_words_to_digits(heard))]
    ops = [o for o in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes() if o[0] != "equal"]
    if len(ops) != 1 or ops[0][0] != "replace" or ops[0][2] - ops[0][1] != 1 or ops[0][4] - ops[0][3] != 1:
        return None
    return b[ops[0][3]], a[ops[0][1]]


def sounds_right(said: str, heard: str) -> bool:
    """Would she accept this read-back of what she said?"""
    if STUDENT != "lenient":
        return same_words(said, heard)
    c = tn.compare(said, heard)
    return c["err_folded"] / max(1, c["ref_words_folded"]) <= ACCEPT_WER or c["err_chars"] / max(1, c["ref_chars"]) <= ACCEPT_CER


class Deadline(Exception):
    pass


class Stuck(Exception):
    pass


def now_ms() -> int:
    return int(time.time() * 1000)


# A teacher PIN set on the server under test (server/access.py): the harness reads exams and
# makes papers as the teacher would.
PIN_HEADERS = {"X-Kalam-Pin": os.environ["KALAM_TEACHER_PIN"]} if os.environ.get("KALAM_TEACHER_PIN") else {}


def http_json(url: str, timeout: float = 10):
    with urllib.request.urlopen(urllib.request.Request(url, headers=PIN_HEADERS), timeout=timeout) as r:
        return json.load(r)


# ---------------------------------------------------------------------------------------------
class Student:
    def __init__(self, page, sc: dict, manifest: dict, out: Path, seed: int):
        self.page, self.sc, self.manifest, self.out = page, sc, manifest, out
        self.rng = random.Random(seed)
        self.voice = sc.get("voice", "hi")
        self.speed = float(sc.get("speed", 1.0))
        self.phrases = phrases_of(sc)
        self.turn_phrases = turn_phrases_of(sc)
        self.documented = {k: v[0] for k, v in self.turn_phrases.items()}   # the phrasing the spec teaches
        self.all_turn_phrases = [p for v in self.turn_phrases.values() for p in v]
        self.uses_voice = uses_voice_controls(sc)
        self.mode = turn_mode(sc)
        self.key_mode = self.mode == "key"
        self.hands_free = bool(sc.get("hands_free"))
        self.app_hold_ms = int(round(float((sc.get("setup") or {}).get("hold", 1.0)) * 1000))
        self.hold_press_ms = self.app_hold_ms + HOLD_EXTRA_MS
        self.auto_send_s = auto_send_s(sc)   # the guard's setting (0 = off)
        self.log: list[dict] = []        # the app's own log entries (localLog), in order
        self.events: list[dict] = []     # harness instrument events (fake_mic.js)
        self.utts: list[dict] = []       # what the student said (a key-mode sentence = one record with parts)
        self.said: list[dict] = []       # every clip she played (parts too), for timing
        self.keys: list[dict] = []       # every Space press
        self.voice_controls: list[dict] = []
        self.snap: dict = {}
        self.steps: list[dict] = []      # per-step outcome
        self.retries = 0
        self.notes: list[str] = []
        self.t_start = time.time()
        self.deadline_s = int(sc.get("deadline_s") or DEADLINE_S[self.mode])
        self.deadline = self.t_start + self.deadline_s
        self.exam_shot = False
        self.interventions: list[str] = []
        self._paused_since = None

    # ---- observation -------------------------------------------------------------------
    def poll(self) -> dict:
        s = self.page.evaluate("([a, b]) => window.__student.snap(a, b)", [len(self.log), len(self.events)])
        t = now_ms()
        for e in s.pop("log", []) or []:
            e["_seen"] = t
            self.log.append(e)
        self.events.extend(s.pop("events", []) or [])
        self.snap = s
        if not self.exam_shot and s.get("state") == "CONFIRMING" and s.get("timerStarted"):
            self.exam_shot = True
            self.page.screenshot(path=str(self.out / "exam.png"))
        return s

    def check_deadline(self):
        if time.time() > self.deadline:
            raise Deadline(f"scenario steps exceeded {self.deadline_s} s")

    def done(self, s=None) -> bool:
        s = s or self.snap
        return bool(s.get("finished")) or s.get("screen") == "sheet"

    def think_paused(self, s=None) -> bool:
        s = s or self.snap
        return s.get("state") == "LISTENING" and bool((s.get("turn") or {}).get("paused"))

    def wait_ready(self, timeout: float = 60) -> dict:
        """Until the app listens with the mic open (or the exam is over). Key mode: a sentence
        that sits think-paused (mic closed on purpose) is returned after 1.5 s too, so the
        step can resume it."""
        t_end = time.time() + timeout
        while True:
            self.check_deadline()
            s = self.poll()
            if self.done(s):
                return s
            calm = not s.get("speaking") and not s.get("transcribing") and not s.get("queue")
            if s.get("listening") and s.get("mic") and calm:
                self._paused_since = None
                return s
            if self.key_mode and self.think_paused(s) and calm:
                self._paused_since = self._paused_since or time.time()
                if time.time() - self._paused_since >= 1.5:
                    return s
            else:
                self._paused_since = None
            if time.time() > t_end:
                raise Stuck(f"app not listening after {timeout:.0f} s (state={s.get('state')}, shown={s.get('shown')}, "
                            f"listening={s.get('listening')}, mic={s.get('mic')}, speaking={s.get('speaking')}, "
                            f"transcribing={s.get('transcribing')}, queue={s.get('queue')}, turn={s.get('turn')})")
            time.sleep(0.1)

    def last_sound_t(self) -> int:
        for e in reversed(self.events):
            if e["type"] in ("app_play", "app_play_end", "app_beep"):
                return e["t"]
        return 0

    def wait_quiet(self, timeout: float = 40) -> dict:
        """Until the app is not talking, beeping or transcribing (a Space press while Kalam
        talks only interrupts it; while the ear works it is ignored)."""
        t_end = time.time() + timeout
        while True:
            self.check_deadline()
            s = self.poll()
            if self.done(s):
                return s
            if not s.get("speaking") and not s.get("queue") and not s.get("transcribing") and now_ms() - self.last_sound_t() >= 450:
                return s
            if time.time() > t_end:
                return s
            time.sleep(0.1)

    def idle(self, ms: float):
        """Stay silent (keep polling so nothing is missed)."""
        t_end = time.time() + ms / 1000
        while time.time() < t_end:
            self.check_deadline()
            self.poll()
            if self.done():
                return
            time.sleep(0.1)

    def human_delay(self):
        self.idle(self.rng.uniform(*HUMAN_DELAY) * 1000)

    def wait_log(self, log_from: int, types: tuple, timeout: float, pred=None, give_up=None) -> dict | None:
        t_end = time.time() + timeout
        while True:
            for e in self.log[log_from:]:
                if e.get("type") in types and (pred is None or pred(e)):
                    return e
            if self.done() or time.time() > t_end or (give_up and give_up()):
                return None
            self.check_deadline()
            self.poll()
            time.sleep(0.1)

    def app_speech(self, t0: int, t1: int | None = None) -> list[dict]:
        t1 = t1 or now_ms() + 10 ** 9
        return [e for e in self.events if e["type"] == "app_play" and e.get("text") and t0 <= e["t"] <= t1]

    def stt_entries(self) -> list[dict]:
        return [e for e in self.log if e.get("type") == "stt"]

    def command_ear_texts(self, u: dict) -> list:
        """What the app's early command check (mode=command) heard for this utterance."""
        return [e.get("text") if e.get("text") else f"(dropped: {e.get('drop_reason')})" for e in self.events
                if e["type"] == "stt_resp" and e.get("mode") == "command" and u["start"] - 200 <= (e.get("req_t") or 0) <= u["end"] + 4000]

    # ---- the keyboard (key mode) -----------------------------------------------------
    def press(self, ms: int, kind: str) -> dict:
        """One real Space press, held `ms` (Playwright keyboard.down / up: real keydown and
        keyup events, no repeat). Waits until the app is quiet first."""
        self.wait_quiet()
        state = self.snap.get("state")
        t_down = now_ms()
        touch = getattr(self, "cdp", None)   # --phone: a real touch hold on the big button, not Space
        if touch:
            btn = self.page.locator("#turn-btn")
            btn.scroll_into_view_if_needed()
            box = btn.bounding_box()
            pt = {"x": box["x"] + box["width"] / 2, "y": box["y"] + box["height"] / 2}
            touch.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [pt]})
        else:
            self.page.keyboard.down("Space")
        reg = None
        try:
            reg = self.page.evaluate("() => !!(window.kalamDebug && window.kalamDebug.state().pressing)")
        except Exception:
            pass
        left = ms - (now_ms() - t_down)
        if left > 0:
            time.sleep(left / 1000)
        if touch:
            touch.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
        else:
            self.page.keyboard.up("Space")
        t_up = now_ms()
        k = {"kind": kind, "down": t_down, "up": t_up, "ms": t_up - t_down, "registered": reg, "state": state, "q": self.snap.get("q")}
        self.keys.append(k)
        return k

    def tap(self, why: str = "") -> dict:
        log_from = len(self.log)
        k = self.press(TAP_MS, "tap")
        k["why"] = why
        # The app waits 400 ms after the release for a possible second press, then acts.
        e = self.wait_log(log_from, ("think_paused", "think_resumed"), TAP_EFFECT_S)
        k["effect"] = e["type"] if e else None
        k["acted_after_ms"] = e["_seen"] - k["up"] if e else None
        if not e:
            self.notes.append(f"tap ({why}) changed nothing (state {k['state']}, registered {k['registered']})")
        return k

    def double_tap(self, why: str = "") -> dict:
        """Two real Space presses of ~120 ms, ~150 ms apart (inside the app's 400 ms window):
        the review while answering, the read-back again while confirming. Waits for the app's
        `turn_review` log entry, then until it has finished talking, and keeps what it said."""
        self.wait_quiet()
        state, q = self.snap.get("state"), self.snap.get("q")
        log_from = len(self.log)
        presses = []
        for i in range(2):
            if i:
                time.sleep(max(0, DOUBLE_GAP_MS - (now_ms() - presses[-1]["up"])) / 1000)
            t_down = now_ms()
            self.page.keyboard.down("Space")
            left = DOUBLE_PRESS_MS - (now_ms() - t_down)
            if left > 0:
                time.sleep(left / 1000)
            self.page.keyboard.up("Space")
            presses.append({"down": t_down, "up": now_ms()})
        for p in presses:
            p["ms"] = p["up"] - p["down"]
        k = {"kind": "double", "down": presses[0]["down"], "up": presses[1]["up"], "ms": presses[1]["up"] - presses[0]["down"],
             "presses": presses, "gap_ms": presses[1]["down"] - presses[0]["up"], "state": state, "q": q, "why": why}
        self.keys.append(k)
        e = self.wait_log(log_from, ("turn_review",), TAP_EFFECT_S)
        k["effect"] = "turn_review" if e else None
        k["review_log"] = (e or {}).get("data")
        # A double tap must never be taken as two single taps (a pause, then a resume).
        k["taps_seen"] = [x.get("type") for x in self.log[log_from:] if x.get("type") in ("think_paused", "think_resumed")]
        if e:
            self.wait_quiet(60)                     # the review / read-back is spoken in full
        k["app_said"] = [x["text"] for x in self.app_speech(k["down"])]
        if not e:
            self.notes.append(f"double tap ({why}) did nothing (state {state}, gap {k['gap_ms']} ms)")
        return k

    def forget_to_send(self, turn: dict) -> dict:
        """She has finished speaking and forgets the key: silent, no press. The app's guard
        should remind her once at 8 s and send the sentence itself at the setup value (15 s).
        Times are measured from the end of her last word."""
        t0, log0, ev0, keys0 = turn["end"], len(self.log), len(self.events), len(self.keys)
        limit = (self.auto_send_s or AUTO_SEND_DEFAULT_S) + 15
        e = self.wait_log(log0, ("turn_sent",), limit)
        if e:                                       # the "sent" chime comes right after the log entry
            self.idle(600)
        else:
            self.poll()
        spoke = [{"text": x["text"], "after_ms": x["t"] - t0} for x in self.app_speech(t0)]
        first = lambda key: next((s["after_ms"] for s in spoke if says(key, s["text"])), None)
        chime = next((x for x in self.events[ev0:] if x["type"] == "app_beep" and x.get("kind") == "sent"), None)
        auto = next((x for x in self.log[log0:] if x.get("type") == "turn_auto_sent"), None)
        rec = {
            "waited_ms": now_ms() - t0,
            "sent_via": ((e or {}).get("data") or {}).get("via"),
            "reminders": [x.get("data") for x in self.log[log0:] if x.get("type") == "turn_reminder"
                          and (not e or self.log.index(x) < self.log.index(e))],
            "reminder_at_ms": first("send_reminder"),
            "auto_say_at_ms": first("auto_sending"),
            "sent_chime_at_ms": chime["t"] - t0 if chime else None,
            "auto_sent_log": (auto or {}).get("data"),
            "app_said": spoke,
            "keys_pressed": len(self.keys) - keys0,
        }
        if chime:
            rec["sent_at"] = chime["t"]
        elif e:
            rec["sent_at"] = e.get("_seen")
        if not e:
            self.notes.append(f"she forgot to send and the app never sent it for her within {limit} s (said {[s['text'] for s in spoke]})")
        return rec

    def hold_send(self, why: str = "") -> dict | None:
        """Hold Space past the threshold to send her sentence; tries again if nothing happened."""
        for attempt in range(3):
            if self.done():
                return None
            log_from, ev_from = len(self.log), len(self.events)
            k = self.press(self.hold_press_ms, "hold")
            k["why"] = why
            e = self.wait_log(log_from, ("turn_sent",), 3)
            if e:
                k["effect"] = "turn_sent"
                chime = next((x for x in self.events[ev_from:] if x["type"] == "app_beep" and x.get("kind") == "sent"), None)
                k["sent_at"] = chime["t"] if chime else k["down"] + self.app_hold_ms
                k["chime"] = bool(chime)
                return k
            k["effect"] = None
            self.notes.append(f"hold {attempt + 1} ({why}) did not send (state {self.snap.get('state')}, turn {self.snap.get('turn')}, "
                              f"registered {k['registered']})")
            if self.snap.get("state") not in ("LISTENING", "PRACTICE"):
                return None
            self.idle(800)
        return None

    # ---- speaking --------------------------------------------------------------------
    def ensure_clip(self, text: str, kind: str = "reply", voice: str | None = None, speed: float | None = None) -> str:
        """A clip made on the spot (a line she could not script ahead: "भाव नहीं भाप"), same voice,
        level and padding as make_clips.py; kept in the clip folder and the manifest."""
        voice = voice or self.voice
        speed = float(speed if speed is not None else self.speed)
        key = clip_key(text, voice, speed)
        if key not in self.manifest:
            import numpy as np
            import make_clips as mc
            pad = np.zeros(int(0.15 * mc.SAMPLE_RATE), np.float32)
            x = np.concatenate([pad, mc.to_level(mc.synth(text, voice, speed), mc.SPEECH_DBFS), pad])
            path = CLIPS_DIR / f"{key}.wav"
            mc.write_wav(path, x)
            self.manifest[key] = {"text": text, "voice": voice, "speed": speed, "kind": kind, "file": path.name,
                                  "dur": round(len(x) / mc.SAMPLE_RATE, 3), "runtime": True}
        return key

    def say(self, text: str, kind: str, voice: str | None = None, speed: float | None = None, intent: str = "",
            record: bool = True) -> dict:
        voice = voice or self.voice
        speed = float(speed if speed is not None else self.speed)
        key = clip_key(text, voice, speed)
        if key not in self.manifest:
            raise RuntimeError(f"no clip for {text!r} ({voice}, {speed}); run make_clips.py")
        s = self.poll()
        u = {"i": len(self.utts), "kind": kind, "intent": intent, "text": text, "voice": voice, "speed": speed, "key": key,
             "state": s.get("state"), "q": s.get("q"), "log_from": len(self.log), "stt_from": len(self.stt_entries()),
             "ev_from": len(self.events)}
        r = self.page.evaluate("([u]) => window.__student.play(u)", [f"/__e2e__/{key}.wav"])
        u.update(start=r["start"], end=r["end"], dur=r["dur"])
        self.said.append({"text": text, "start": u["start"], "end": u["end"], "kind": kind})
        if record:
            self.utts.append(u)
        return u

    def wait_processed(self, u: dict, timeout: float = 60, want: str | None = None) -> dict:
        """Until the app has transcribed this utterance (an 'stt' log entry after she began),
        or it clearly never captured it. want: 'send' = a key-mode sentence she sent, None =
        an utterance that ends by itself (auto mode, replies, practice)."""
        t_end = time.time() + timeout
        while True:
            self.check_deadline()
            self.poll()
            entries = self.stt_entries()[u["stt_from"]:]
            reqs = [e for e in self.events[u["ev_from"]:] if e["type"] == "stt_req" and e.get("mode") != "command"]
            for e in entries:
                end = e["data"].get("end")
                if e.get("_used") or end == "segment" or (want == "send") != (end == "send"):
                    continue
                e["_used"] = True
                u["stt"] = {k: e["data"].get(k) for k in ("text", "clip_id", "dropped", "drop_reason", "ms", "kind", "mode", "unsure", "clip_ms", "peak_db",
                                                         "floor_db", "end", "cut_ms")}
                u["stt"]["log_index"] = self.log.index(e)
                return u
            if want != "send" and not reqs and now_ms() > u["end"] + 7000 and self.snap.get("listening") and not self.snap.get("transcribing"):
                u["vad_miss"] = True
                self.notes.append(f"no transcription request within 7 s of utterance {u['i']} ({u['text'][:40]!r}): "
                                  "the VAD missed it or was still capturing")
                return u
            if self.done() or time.time() > t_end:
                u["unprocessed"] = True
                return u
            time.sleep(0.1)

    def no_feedback_check(self, u: dict, after: int):
        """A person who hears nothing back (no beep, no voice) waits a moment before trying again."""
        if (u.get("stt") or {}).get("dropped") or u.get("vad_miss"):
            self.idle(3000)
            if not [e for e in self.events[u["ev_from"]:] if e["type"] in ("app_play", "app_beep") and e.get("kind") not in ("tick", "hold", "sent") and e["t"] > after]:
                u["no_feedback"] = True

    def speak_turn(self, text, kind, voice=None, speed=None, intent="", delay=True, expect=None) -> dict:
        """One utterance that ends by itself (1.5 s quiet in auto mode, ~1 s for replies in key mode)."""
        if delay:
            self.human_delay()
        if self.done():
            return {"skipped": True}
        u = self.say(text, kind, voice, speed, intent)
        if expect:
            u["expect"] = expect
        self.wait_processed(u)
        self.no_feedback_check(u, u["end"])
        return u

    def speak_sentence(self, text, kind, voice=None, speed=None, intent="", delay=True, step=None, attempt=0, expect=None) -> dict:
        """One sentence for the answer listen: an answer, or a Kalam command.
        Auto mode: say it, the app ends it on quiet. Key mode: say it (in parts with the
        step's think-pause between them), then send it: hold Space, or "Kalam, likho"."""
        step = step or {}
        if not self.key_mode:
            return self.speak_turn(text, kind, voice, speed, intent, delay, expect)
        parts = step.get("parts") if kind == "answer" and step.get("parts") else [text]
        if delay:
            self.human_delay()
        if self.done():
            return {"skipped": True}
        s = self.poll()
        if self.think_paused(s):      # a sentence left paused: resume it first
            self.resume_think("resume before speaking")
            self.wait_ready(30)
        turn = {"i": len(self.utts), "kind": kind, "intent": intent, "text": " ".join(parts), "voice": voice or self.voice,
                "speed": float(speed if speed is not None else self.speed), "key": None, "state": s.get("state"), "q": s.get("q"),
                "log_from": len(self.log), "stt_from": len(self.stt_entries()), "ev_from": len(self.events), "parts": [],
                "pauses": [], "sentence": True}
        turn["log0"] = len(self.log)        # where this sentence starts in the app log
        if expect:
            turn["expect"] = expect
        self.utts.append(turn)
        for j, part in enumerate(parts):
            if j:
                self.think_pause(turn, step.get("pause") or {}, short=attempt > 0)
            if self.done():
                break
            turn["parts"].append(self.say(part, kind + "_part", voice, speed, intent, record=False))
        if not turn["parts"]:
            turn.update(start=now_ms(), end=now_ms(), dur=0, unprocessed=True)
            return turn
        turn.update(start=turn["parts"][0]["start"], end=turn["parts"][-1]["end"], dur=sum(p["dur"] for p in turn["parts"]))
        via = step.get("send") or ("voice" if self.hands_free else "key")
        if via == "forget" and attempt:
            via = "key"           # a second try (after a galat): she remembers the key this time
        if via == "forget":
            pass                  # no wait-then-press: forget_to_send() below measures from her last word
        elif step.get("send_after_ms") and attempt == 0:
            t0, log0 = now_ms(), len(self.log)
            self.idle(step["send_after_ms"])
            t1 = now_ms()
            turn["before_send"] = {"ms": step["send_after_ms"], "app_spoke": [e["text"] for e in self.app_speech(t0, t1)],
                                   "reminders": [e["data"] for e in self.log[log0:] if e.get("type") == "turn_reminder"],
                                   "sent_by_itself": any(e.get("type") in ("turn_sent", "stt") for e in self.log[log0:])}
        else:
            self.idle(self.rng.uniform(*SEND_DELAY) * 1000)
        if self.done():
            return turn
        turn["send_via"] = via
        ev_from = len(self.events)
        if via == "forget":
            rec = self.forget_to_send(turn)
            turn["forgot"] = rec
            turn["sent_at"] = rec.get("sent_at")
        elif via == "voice" and kind == "command" and self.wait_log(turn["log0"], ("turn_sent",), 4):
            turn["sent_at"] = now_ms()          # a command on its own goes by itself (2026-11-29): no "likho"
            turn["send_via"] = "voice_auto"
        elif via == "voice":
            rec = self.voice_control("send", why=intent)
            turn["voice_send"] = rec
            if rec["ok"]:
                chime = next((x for x in self.events[ev_from:] if x["type"] == "app_beep" and x.get("kind") == "sent"), None)
                turn["sent_at"] = chime["t"] if chime else rec.get("sent_seen")
            else:
                # Hands-free failed: she cannot end her answer. The key is the fallback (the step is marked).
                turn["voice_send_failed"] = True
                self.notes.append(f"'Kalam, likho' never sent ({intent}); fell back to holding Space")
                k = self.hold_send(intent + " (fallback)")
                turn["hold"] = k
                turn["sent_at"] = (k or {}).get("sent_at")
        else:
            k = self.hold_send(intent)
            turn["hold"] = k
            turn["sent_at"] = (k or {}).get("sent_at")
        if not turn.get("sent_at"):
            turn["not_sent"] = True
            if not self.done():
                self.notes.append(f"sentence {turn['i']} ({turn['text'][:40]!r}) was never sent")
            return turn
        self.wait_processed(turn, want="send")
        self.no_feedback_check(turn, turn["sent_at"])
        return turn

    def resume_think(self, why: str):
        if self.hands_free:
            self.voice_control("think_resume", why=why)
        else:
            self.tap(why)

    def think_pause(self, turn: dict, pause: dict, short: bool = False):
        """Between two parts of her sentence: pause (tap / "Kalam, ruko"), think in silence,
        resume (tap / "Kalam, suno"). Checks that nothing happens while she thinks."""
        via = pause.get("via") or ("voice" if self.hands_free else "key")
        ms = int(pause.get("ms", 5000))
        if short:
            ms = min(ms, 4000)    # a second try: she has thought it through already
        rec = {"via": via, "ms": ms}
        self.idle(self.rng.uniform(0.4, 0.9) * 1000)    # she stops, then pauses
        if via == "voice":
            r = self.voice_control("think_pause", why="think pause")
            rec["pause_ok"] = r["ok"]
        elif via == "double":
            # Double tap = review (docs/ONE_KEY_V2.md): it pauses like a tap (her partial is kept),
            # then reads what is saved for this question, progress and time; she stays paused.
            saved = [l["text"] for l in self.snap.get("lines") or [] if l.get("q") == self.snap.get("q")]
            k = self.double_tap("review")
            rec["review"] = review_evidence(k, saved, self.think_paused(self.poll()))
            rec["pause_ok"] = k.get("effect") == "turn_review" and rec["review"]["paused_after"]
        else:
            k = self.tap("think pause")
            rec["pause_ok"] = k.get("effect") == "think_paused"
        self.wait_quiet()                                  # "Ruk gaya. Sochiye." (or the review) ends
        if pause.get("noise"):
            set_room(self.page, pause["noise"], None)
        t0, log0, ev0 = now_ms(), len(self.log), len(self.events)
        s0 = self.poll()
        rem0 = s0.get("remainingMs")
        not_paused, stopped = [], 0
        while now_ms() - t0 < ms:
            self.check_deadline()
            s = self.poll()
            if self.done(s):
                break
            if not self.think_paused(s):
                not_paused.append(s.get("shown") or s.get("state"))
            if not s.get("timerRunning"):
                stopped += 1
            time.sleep(0.2)
        t1 = now_ms()
        rem1 = self.snap.get("remainingMs")
        if pause.get("noise"):
            set_room(self.page, (self.sc.get("room") or {}).get("noise"), None)
        clock = (rem0 - rem1) if rem0 is not None and rem1 is not None else None
        rec.update(
            quiet_ms=t1 - t0,
            app_spoke=[e["text"] for e in self.app_speech(t0, t1)],
            beeps=[e.get("kind") for e in self.events[ev0:] if e["type"] == "app_beep" and e["t"] <= t1],
            app_log=[e.get("type") for e in self.log[log0:] if e.get("type") not in ("stt",)],
            heard=[e["data"].get("text") for e in self.log[log0:] if e.get("type") == "stt"],
            command_checks=[e.get("text") for e in self.events[ev0:] if e["type"] == "stt_resp" and e.get("mode") == "command"],
            clock_ms=clock,
            clock_running=clock is not None and clock >= (t1 - t0) - 1500 and stopped == 0,
            stayed_paused=not not_paused,
            not_paused_states=sorted(set(not_paused)),
        )
        rec["prompt_or_timeout"] = bool(rec["app_spoke"]) or any(t in ("turn_reminder", "warning", "heard", "line_rejected", "turn_sent", "paused", "command")
                                                                   for t in rec["app_log"])
        if via == "voice":
            r = self.voice_control("think_resume", why="resume")
            rec["resume_ok"] = r["ok"]
        else:
            k = self.tap("resume")
            rec["resume_ok"] = k.get("effect") == "think_resumed"
        try:
            self.wait_ready(30)                            # "Sun raha hoon", beep, mic open
        except Stuck as e:
            self.notes.append(f"after the think-pause: {e}")
        self.idle(self.rng.uniform(0.3, 0.8) * 1000)
        turn["pauses"].append(rec)

    def voice_control(self, cmd: str, why: str = "") -> dict:
        """Say "Kalam, ruko / suno / likho" and wait for it to take effect (rephrase if not)."""
        want = TURN_LOG[cmd]
        phrases = self.turn_phrases[cmd]     # she starts with what worked last time (see below)
        rec = {"cmd": cmd, "why": why, "said": [], "heard": [], "ok": False, "tries": 0}
        for i in range(3):                   # three tries, cycling through her phrasings
            if self.done():
                break
            phrase = phrases[i % len(phrases)]
            self.wait_quiet()
            last_end = self.said[-1]["end"] if self.said else 0
            gap = SEGMENT_GAP_MS - (now_ms() - last_end)
            if gap > 0:
                self.idle(gap)
            if i:
                self.retries += 1
            log_from = len(self.log)
            u = self.say(phrase, "turn_cmd", intent="turn:" + cmd)
            u["expect"] = cmd
            rec["tries"] += 1
            rec["said"].append(phrase)
            e = self.wait_log(log_from, (want,), VOICE_CONTROL_WAIT_S, pred=lambda e: (e.get("data") or {}).get("via") == "voice",
                              give_up=lambda: self.ear_answered(u, 1500))
            u["heard_raw"] = self.command_ear_texts(u)
            rec["heard"].append(u["heard_raw"])
            # its own stt entry (the app logs a recognised turn command, end='segment')
            for se in self.stt_entries()[u["stt_from"]:]:
                if not se.get("_used") and se["data"].get("end") == "segment":
                    se["_used"] = True
                    u["stt"] = {k: se["data"].get(k) for k in ("text", "clip_id", "dropped", "drop_reason", "ms", "kind", "mode", "clip_ms", "end")}
                    u["stt"]["log_index"] = self.log.index(se)
                    break
            u["ok"] = bool(e)
            if e:
                rec["ok"] = True
                rec["sent_seen"] = e.get("_seen")
                if i % len(phrases):   # a person keeps saying what worked
                    self.turn_phrases[cmd] = [phrase] + [x for x in phrases if x != phrase]
                break
        self.voice_controls.append(rec)
        return rec

    def ear_answered(self, u: dict, after_ms: int) -> bool:
        """The app's command check for this utterance came back `after_ms` ago (and did nothing)."""
        return any(e["type"] == "stt_resp" and e.get("mode") == "command" and u["start"] - 200 <= (e.get("req_t") or 0) <= u["end"] + 4000
                   and now_ms() - e["t"] >= after_ms for e in self.events)

    def reply(self, yes: bool, attempt: int | None = None, voice: str | None = None, why: str = "") -> dict:
        """Say yes/no. If the app is still asking the same question after her last reply
        (it did not understand), she rephrases: the next phrase in the list."""
        s = self.snap
        ctx = (s.get("state"), (s.get("pending") or {}).get("clipId"), (s.get("pending") or {}).get("text"),
               (s.get("action") or {}).get("kind"), s.get("q"))
        if attempt is None:
            last = getattr(self, "_last_reply", None)
            attempt = last[2] + 1 if last and last[0] == ctx and last[1] == yes else 0
        self._last_reply = (ctx, yes, attempt)
        # Noisy room in key mode: she confirms by holding Space (core.js onKeyHold), the one reply
        # the noise cannot garble. "galat" is still spoken. Scenario option "confirm_by": "key".
        if yes and self.key_mode and self.sc.get("confirm_by") == "key":
            log_from = len(self.log)
            k = self.press(self.hold_press_ms, "hold")
            k["why"] = "yes by key" + (": " + why if why else "")
            # the app logs the hold as her reply ("heard", via "key"); without this every yes-by-key
            # hold was reported as a press that did nothing (5 Dec n_noisy_key_confirm: 5 of 5)
            e = self.wait_log(log_from, ("heard",), TAP_EFFECT_S, pred=lambda x: (x.get("data") or {}).get("via") == "key")
            k["effect"] = "yes_by_key" if e else None
            if not e:
                self.notes.append(f"hold ({k['why']}) was not taken as a yes (state {self.snap.get('state')})")
            return k
        voice = voice or self.voice
        lst = self.phrases["yes" if yes else "no"] if voice == self.voice else PHRASES[voice]["yes" if yes else "no"]
        text = lst[attempt % len(lst)]
        if attempt:
            self.retries += 1
        return self.speak_turn(text, "reply", voice=voice, intent=("yes" if yes else "no") + (":" + why if why else ""))

    def new_log(self, since: int, typ: str) -> list[dict]:
        return [e for e in self.log[since:] if e.get("type") == typ]

    def my_clip(self, clip_id, utts) -> bool:
        return bool(clip_id) and any((u.get("stt") or {}).get("clip_id") == clip_id for u in utts)

    # ---- generic reactions to a state the step did not want ----------------------------
    def react_unwanted(self, s: dict, why: str) -> None:
        st = s.get("state")
        self.retries += 1
        if st == "PRACTICE":
            p = s.get("practice") or {}
            self.notes.append(f"unexpected practice prompt ({why})")
            ps = getattr(self, "_practice_step", None) or {"name": "Student", "command": ""}
            text = ps.get("name") if p.get("step") == "name" else ps.get("command")
            self.speak_turn(text, "practice", intent="practice:" + why)
        elif st in ("CONFIRMING", "CONFIRM_ACTION"):
            self.reply(False, why=why)
        elif self.key_mode and self.think_paused(s):
            self.notes.append(f"her sentence sat think-paused ({why}); she resumes it")
            self.resume_think("resume (" + why + ")")
        else:
            self.idle(500)

    # ---- steps -----------------------------------------------------------------------
    def step_practice(self, st: dict) -> dict:
        self._practice_step = st
        res = {"do": "practice", "ok": False, "name_heard": None, "command_recognized": None, "skipped": False}
        cmd_texts = [st["command"]] + list(st.get("command_alts", []))
        cmd_tries = 0
        log_from = len(self.log)
        for _ in range(10):
            s = self.wait_ready(120)
            if self.done(s):
                break
            if s.get("timerStarted") and s.get("state") == "LISTENING":
                res["ok"] = True
                break
            state = s.get("state")
            if state == "PRACTICE":
                # Key mode: practice is a key turn too (speak, hold Space), as in the exam (30 Nov).
                speak = self.speak_sentence if self.key_mode else self.speak_turn
                if (s.get("practice") or {}).get("step") == "name":
                    speak(st["name"], "practice", intent="name")
                else:
                    if cmd_tries:
                        self.retries += 1
                    speak(cmd_texts[min(cmd_tries, len(cmd_texts) - 1)], "command", intent="practice_command",
                          expect=st.get("expect_cmd"))
                    cmd_tries += 1
            elif state == "CONFIRMING" and (s.get("pending") or {}).get("practice"):
                res["name_heard"] = s["pending"]["text"]
                self.reply(True, why="practice name")
            elif state in ("CONFIRMING", "CONFIRM_ACTION", "LISTENING"):
                self.react_unwanted(s, "practice")
        cmds = [e["data"].get("cmd") for e in self.new_log(log_from, "command")]
        res["command_recognized"] = cmds[-1] if cmds else None
        res["command_ok"] = st.get("expect_cmd") in cmds
        res["skipped"] = any("कोई बात नहीं" in (e.get("text") or "") or "No problem" in (e.get("text") or "")
                             for e in self.events if e["type"] == "app_play")
        res["command_tries"] = cmd_tries
        return res

    def step_answer(self, st: dict) -> dict:
        text = answer_text(st)
        res = {"do": "answer", "text": text, "ok": False, "attempts": 0, "galat": 0, "forced": st.get("reply"),
               "q": self.snap.get("q")}
        if st.get("parts"):
            res["parts"] = list(st["parts"])
        mine: list[dict] = []
        lines0 = len(self.snap.get("lines") or [])
        forced_done = False
        silence_done = False
        think_done = False
        log_from = len(self.log)
        for _ in range(14):
            s = self.wait_ready(60)
            if self.done(s):
                break
            state = s.get("state")
            lines = s.get("lines") or []
            if state == "LISTENING":
                if len(lines) > lines0 and self.my_clip(lines[-1].get("clip_id"), mine):
                    res["ok"] = True
                    break
                if res["forced"] and forced_done:
                    rej = [e for e in self.new_log(log_from, "line_rejected") if self.my_clip(e["data"].get("clip_id"), mine)]
                    res["ok"] = bool(rej)
                    break
                if res["attempts"] >= 3:
                    break
                if self.key_mode and self.think_paused(s):
                    self.react_unwanted(s, "answer")
                    continue
                if st.get("think_ms") and not think_done:
                    think_done = True
                    t0 = now_ms()
                    self.idle(st["think_ms"])
                    res["think"] = {"ms": st["think_ms"], "app_spoke": [e["text"] for e in self.app_speech(t0)]}
                if res["attempts"]:
                    self.retries += 1
                u = self.speak_sentence(text, "answer", speed=st.get("speed"), voice=st.get("voice"), intent="answer",
                                        delay=not (st.get("think_ms") and res["attempts"] == 0), step=st, attempt=res["attempts"])
                res["attempts"] += 1
                mine.append(u)
            elif state == "CONFIRMING":
                p = s.get("pending") or {}
                if not self.my_clip(p.get("clipId"), mine):
                    self.react_unwanted(s, "read-back of something she did not say")
                    continue
                if st.get("confirm_double_tap") and "confirm_double" not in res:
                    # She did not catch the read-back: a double tap while confirming says it again.
                    self.human_delay()
                    k = self.double_tap("hear the read-back again")
                    log = k.get("review_log") or {}
                    res["confirm_double"] = {
                        "logged": log, "app_said": k.get("app_said"), "pending": p.get("text"), "taps_seen": k.get("taps_seen"),
                        "repeated": log.get("kind") == "readback" and any(tn.partial_similarity(p.get("text") or "", x) >= 0.8
                                                                           for x in k.get("app_said") or []),
                        "still_pending": (self.poll().get("pending") or {}).get("clipId") == p.get("clipId"),
                        "presses_ms": [x["ms"] for x in k.get("presses") or []], "gap_ms": k.get("gap_ms"),
                    }
                    continue
                if st.get("confirm_silence_ms") and not silence_done:
                    silence_done = True
                    t0 = now_ms()
                    self.idle(st["confirm_silence_ms"])
                    res["confirm_silence"] = {"ms": st["confirm_silence_ms"], "app_spoke": [e["text"] for e in self.app_speech(t0)]}
                    continue
                if res["forced"] and not forced_done:
                    forced_done = True
                    self.reply(res["forced"] == "yes", why="scripted")
                    continue
                heard = p.get("text") or ""
                good = sounds_right(text, heard)
                if st.get("math"):
                    # maths paper: she hears the notation read back; right only if it is what she meant
                    res.setdefault("math_seen", []).append(p.get("math"))
                    good = " ".join(str(p.get("math") or "").split()) == st["math"]
                # A Kalam turn command written into her answer: she would not accept that.
                if good and self.uses_voice and has_turn_phrase(heard, self.all_turn_phrases):
                    good = False
                    res.setdefault("turn_words_in_readback", []).append(heard)
                if not good and FIX_ON and STUDENT != "lenient" and not st.get("math")                         and (self.sc.get("setup") or {}).get("lang", "hi") == "hi" and res.get("fix_tries", 0) < FIX_MAX:
                    sw = one_word_swap(text, heard)
                    if sw:
                        res["fix_tries"] = res.get("fix_tries", 0) + 1
                        utter = f"{sw[0]} नहीं {sw[1]}"
                        self.ensure_clip(utter)
                        self.human_delay()
                        u = self.speak_turn(utter, "reply", intent="word_fix", delay=False)
                        res.setdefault("fixes", []).append({"said": utter, "heard": (u.get("stt") or {}).get("text"),
                                                            "line_before": heard})
                        continue
                if not good:
                    res["galat"] += 1
                self.reply(good, why="read-back" if good else "misheard")
            elif state == "CONFIRM_ACTION":
                a = s.get("action") or {}
                p = s.get("pending") or {}
                if a.get("kind") == "write_unsure":
                    self.reply(True, why="write it marked unsure")       # after 3 galat: keep it, marked
                    res["wrote_unsure"] = True
                elif a.get("kind") == "write_unknown" and self.my_clip(p.get("clipId"), mine) \
                        and sounds_right(text, p.get("text") or ""):
                    self.reply(True, why="answer heard as a Kalam command")
                else:
                    self.react_unwanted(s, f"unwanted question {a.get('kind')}")
            elif state == "PRACTICE":
                self.react_unwanted(s, "practice during an answer")
        res["heard"] = [(u.get("stt") or {}).get("text") for u in mine]
        pauses = [p for u in mine for p in u.get("pauses") or []]
        if pauses:
            res["pauses"] = pauses
        bs = [u["before_send"] for u in mine if u.get("before_send")]
        if bs:
            res["before_send"] = bs[0]
        fg = [u for u in mine if u.get("forgot")]
        if fg:
            # her speech vs the clip the app sent: the guard cuts it at her last speech + 0.5 s,
            # so the clip must not hold the 15 s she waited
            res["forgot"] = {**fg[0]["forgot"], "speech_ms": fg[0].get("dur"), "clip_ms": (fg[0].get("stt") or {}).get("clip_ms"),
                             "cut_ms": (fg[0].get("stt") or {}).get("cut_ms"), "heard": (fg[0].get("stt") or {}).get("text")}
        sends = [u.get("send_via") for u in mine if u.get("send_via")]
        if sends:
            res["send_via"] = sends
            res["clip_ms"] = [(u.get("stt") or {}).get("clip_ms") for u in mine]
            res["cut_ms"] = [(u.get("stt") or {}).get("cut_ms") for u in mine]
        if any(u.get("voice_send_failed") for u in mine):
            res["voice_send_failed"] = True
            res["ok"] = False
        if any(u.get("not_sent") for u in mine):
            res["not_sent"] = sum(1 for u in mine if u.get("not_sent"))
        return res

    def step_command(self, st: dict) -> dict:
        expect = st["expect"]
        confirm = st.get("confirm")
        texts = [{"text": st["text"], "voice": st.get("voice")}] + [
            a if isinstance(a, dict) else {"text": a, "voice": st.get("voice")} for a in st.get("alts", [])]
        res = {"do": st["do"], "text": st["text"], "expect": expect, "ok": False, "tries": 0, "issued": False, "heard": []}
        mine: list[dict] = []
        q0 = self.snap.get("q")
        lines0 = list(self.snap.get("lines") or [])
        issued_at = None
        log_from = len(self.log)
        for _ in range(14):
            s = self.wait_ready(90)
            if self.done(s):
                res["ok"] = expect == "finish" and res["issued"]
                break
            state = s.get("state")
            # (an unknown command asks nothing since 2 Dec: Kalam says it back and listens on)
            if res["issued"] and expect not in ("delete", "finish") and state == "LISTENING":
                res["ok"] = True
                break
            if res.get("confirmed") and state == "LISTENING":
                # Her yes can be misheard as no in a loud room ("ठीक है, कुछ नहीं बदला"): like a real
                # student, check that it happened (exam over, line gone), else say the command again.
                undone = expect == "finish" or (expect == "delete" and len(s.get("lines") or []) >= len(lines0))
                if undone and res["tries"] < len(texts):
                    self.notes.append(f"{expect} not done after her yes; she says it again")
                    res["confirmed"] = False
                    res["issued"] = False
                    continue
                res["ok"] = not undone
                break
            if state == "LISTENING":
                if self.key_mode and self.think_paused(s):
                    self.react_unwanted(s, "command")
                    continue
                if res["tries"] >= len(texts):
                    break
                alt = texts[res["tries"]]
                if res["tries"]:
                    self.retries += 1
                u = self.speak_sentence(alt["text"], "command", voice=alt.get("voice"), intent="command:" + expect, expect=expect,
                                        step={"send": st["send"]} if st.get("send") else None)   # "forget": no key, no "likho"
                res["tries"] += 1
                mine.append(u)
                res["heard"].append((u.get("stt") or {}).get("text"))
                cmds = [e["data"].get("cmd") for e in self.new_log(u.get("log_from", len(self.log)), "command")]
                unknown = [e for e in self.new_log(u.get("log_from", len(self.log)), "heard") if e["data"].get("kind") == "unknown_command"]
                if expect == "unknown":
                    res["issued"] = bool(unknown)
                elif expect in cmds:
                    res["issued"] = True
                if res["issued"] and issued_at is None:
                    issued_at = u.get("sent_at") or u.get("end")
                res.setdefault("parsed", []).append(next((c for c in reversed(cmds) if c not in ("send", "think_pause", "think_resume")), None)
                                                    or ("unknown" if unknown else None))
            elif state == "CONFIRM_ACTION":
                a = s.get("action") or {}
                want = {"delete": "delete", "finish": "finish", "unknown": "write_unknown"}.get(expect)
                if a.get("kind") == "guess" and not res.get("guess_replied"):
                    # Kalam scored a command out of the noise and asks "did you say ...?": yes only if
                    # it is the command she meant (a real student would); then it counts as issued.
                    # "सवाल दो" said for "next": a guessed go-to-the-next-question is the same move
                    q_now = s.get("q") or 0
                    right = a.get("cmd") == expect or (a.get("cmd") == "goto" and (
                        (expect == "next" and a.get("arg") == q_now + 1) or (expect == "prev" and a.get("arg") == q_now - 1)))
                    self.reply(right, voice=st.get("confirm_voice"), why=f"did you say {a.get('cmd')}? ({'yes' if right else 'no'})")
                    res.setdefault("guesses", []).append({"guess": a.get("cmd"), "right": right})
                    if right:
                        res["issued"] = True
                        res["guess_replied"] = True
                        if issued_at is None and mine:
                            issued_at = mine[-1].get("sent_at") or mine[-1].get("end")
                    continue
                if res["issued"] and a.get("kind") == want:
                    yes = confirm != "no"
                    self.reply(yes, voice=st.get("confirm_voice"), why="confirm " + expect)
                    res["confirmed"] = True
                    if not yes:
                        continue
                else:
                    self.react_unwanted(s, f"command {expect} misheard ({a.get('kind')})")
            elif state == "CONFIRMING":
                self.react_unwanted(s, f"command {expect} written as an answer")
            elif state == "PRACTICE":
                self.react_unwanted(s, "practice during a command")
        # What did the command do?
        s = self.poll()
        if expect == "next":
            res["q_before"], res["q_after"] = q0, s.get("q")
            res["ok"] = res["ok"] and (s.get("q") or 0) == (q0 or 0) + 1
        if expect == "delete":
            res["deleted"] = [e["data"].get("text") for e in self.new_log(log_from, "line_deleted")]
            res["ok"] = res["ok"] and bool(res["deleted"])
        if expect == "unknown":
            # Everything after "Kalam" is a command, never her answer (2 Dec): nothing is written.
            saved = self.new_log(log_from, "line_saved")
            res["written"] = bool(saved)
            res["ok"] = res["ok"] and not res["written"]
        if issued_at:
            spoke = [e["text"] for e in self.app_speech(issued_at)][:3]
            res["app_said"] = spoke
            if expect == "read":
                texts_saved = [l["text"] for l in lines0 if l.get("q") == q0]
                res["read_back_has_lines"] = all(any(tn.partial_similarity(t, sp) >= 0.8 for sp in spoke) for t in texts_saved) if texts_saved else None
                res["ok"] = res["ok"] and res["read_back_has_lines"] is not False
            if expect == "time":
                res["time_said"] = any(re.search(r"मिनट|सेकंड|minute|second", sp) for sp in spoke)
                res["ok"] = res["ok"] and res["time_said"]
        if any(u.get("voice_send_failed") for u in mine):
            res["voice_send_failed"] = True
            res["ok"] = False
        return res

    def step_wait(self, st: dict) -> dict:
        kind = st["do"]
        res = {"do": kind, "ok": False}
        t_end = time.time() + st.get("timeout_s", 150)
        log_from = len(self.log)
        while time.time() < t_end:
            self.check_deadline()
            s = self.poll()
            if kind == "wait_warning" and self.new_log(log_from, "warning"):
                res["ok"] = True
                res["warning"] = self.new_log(log_from, "warning")[0]["data"]
                break
            if self.done(s):
                res["ok"] = kind == "wait_finish"
                break
            if s.get("state") in ("CONFIRMING", "CONFIRM_ACTION") and s.get("listening") and s.get("mic"):
                self.react_unwanted(s, "question while she waits")
            time.sleep(0.2)
        res["reminders"] = [e["data"] for e in self.new_log(log_from, "turn_reminder")]
        if kind == "wait_warning":
            self.wait_ready(30)
        return res

    def step_room(self, st: dict) -> dict:
        set_room(self.page, st.get("noise"), None)
        self.idle(1500)
        return {"do": "room", "ok": True, "noise": st.get("noise")}

    def step_audio_fault(self, st: dict) -> dict:
        """The laptop's audio device dies under the app while it listens (fake_mic.js killAppAudio:
        "suspend" = no more audio, "error" = Chrome's device error event too). Kalam must notice,
        rebuild its audio and say so ("माइक एक पल के लिए रुक गया था"), never go deaf in silence."""
        how = st.get("how", "suspend")
        res = {"do": "audio_fault", "how": how, "ok": False}
        self.wait_ready(60)
        if self.done():
            return res
        log_from, ev_from = len(self.log), len(self.events)
        t0 = now_ms()
        res["contexts"] = self.page.evaluate("(how) => window.__student.killAppAudio(how)", how)
        e = self.wait_log(log_from, ("mic_back", "paused"), st.get("timeout_s", 20))
        res["event"] = e["type"] if e else None
        res["noticed_after_ms"] = (e["_seen"] - t0) if e and e.get("_seen") else None
        rec = self.new_log(log_from, "audio_recovered")
        res["recovered"] = (rec[0].get("data") or {}) if rec else None
        self.wait_ready(30)
        res["said"] = [x.get("text") for x in self.events[ev_from:] if x["type"] == "app_play" and "माइक" in (x.get("text") or "")]
        res["ok"] = bool(e and e["type"] == "mic_back" and res["said"])
        if not res["ok"]:
            self.notes.append(f"audio fault ({how}): event {res['event']}, said {res['said']}")
        return res

    def step_ctrl(self, st: dict) -> dict:
        """Hold Ctrl, say a command, let go (the user's idea, 2 Dec 2026): a real Control keydown /
        keyup around the clip. Kalam must act on it as a command ("Kalam" optional) and never
        write it into her answer. With "before": she first says those words of her answer (not
        sent), gives the command, then sends her sentence: the saved line must be her words only."""
        expect = st["expect"]
        res = {"do": "ctrl", "text": st["text"], "expect": expect, "ok": False, "heard": None, "acted": None}
        s = self.wait_ready(90)
        if self.done(s):
            return res
        before = st.get("before")
        u_before = None
        if before:
            self.human_delay()
            # recorded as her utterance (the echo check pairs it with what the app heard)
            u_before = self.say(before, "answer", st.get("voice"), None, "answer before a Ctrl command")
            self.idle(600)
        q0, lines0 = s.get("q"), len(s.get("lines") or [])
        self.human_delay()
        log_from = len(self.log)
        self.page.keyboard.down("Control")
        self.idle(450)                                   # she waits for the start cue
        u_cmd = self.say(st["text"], "command", st.get("voice"), None, "ctrl:" + expect)
        self.idle(250)
        self.page.keyboard.up("Control")
        stt = None
        acted = None
        t_end = time.time() + 25           # the app logs a Ctrl command within a few seconds
        while time.time() < t_end and not self.done():
            self.check_deadline()
            self.poll()
            new = self.log[log_from:]
            if stt is None:
                i_stt = next((log_from + j for j, e in enumerate(new)
                              if e.get("type") == "stt" and e["data"].get("kind") == "command_key"), None)
                if i_stt is not None:
                    stt = self.log[i_stt]["data"]
                    u_cmd["stt"] = {"text": stt.get("text"), "log_index": i_stt, "kind": "command_key"}
            cmds = [e["data"].get("cmd") for e in new if e.get("type") == "command"]
            unknown = any(e.get("type") == "heard" and e["data"].get("kind") in ("unknown_command", "command_key") for e in new)
            if stt is not None and (cmds or unknown):
                acted = cmds[-1] if cmds else "unknown"
                break
            if stt is not None and expect == "send_first":
                acted = "send_first"
                break
            s = self.snap
            a = s.get("action") or {}
            if s.get("state") == "CONFIRM_ACTION" and a.get("kind") == "guess" and not res.get("guess"):
                # Kalam scored her command and asks "did you say ...?": yes only if it is what she meant
                q_now = s.get("q") or 0
                right = a.get("cmd") == expect or (a.get("cmd") == "goto" and expect == "next" and a.get("arg") == q_now + 1)
                res["guess"] = {"cmd": a.get("cmd"), "right": right}
                self.reply(right, why=f"did you say {a.get('cmd')}? ({'yes' if right else 'no'})")
                continue
            time.sleep(0.2)
        res["heard"] = (stt or {}).get("text")
        res["acted"] = acted
        t_said = now_ms()
        s = self.wait_ready(60)
        res["app_said"] = [e["text"] for e in self.app_speech(t_said - 3000)][-3:]
        res["q_before"], res["q_after"] = q0, s.get("q")
        res["written"] = len(s.get("lines") or []) > lines0
        ok = acted == expect and not res["written"]
        if expect == "next":
            ok = ok and (s.get("q") or 0) == (q0 or 0) + 1
        if expect == "send_first":     # words waiting + "next question": she is asked to send them first
            ok = (s.get("q") == q0) and not res["written"] and any(says("cmd_send_first", t) for t in res["app_said"])
        if before:
            # she goes on: sends her sentence; the read-back must be her words only, then "sahi hai"
            log_send = len(self.log)
            k = self.hold_send("send after a Ctrl command") or {}
            if u_before is not None:
                u_before["sent_at"] = k.get("sent_at")
                i_sent = next((log_send + j for j, e in enumerate(self.log[log_send:])
                               if e.get("type") == "stt" and e["data"].get("end") == "send"), None)
                if i_sent is None and self.wait_log(log_send, ("stt",), 30):
                    i_sent = next((log_send + j for j, e in enumerate(self.log[log_send:])
                                   if e.get("type") == "stt" and e["data"].get("end") == "send"), None)
                if i_sent is not None:
                    u_before["stt"] = {"text": self.log[i_sent]["data"].get("text"), "log_index": i_sent}
            t_end = time.time() + 60
            while time.time() < t_end and not self.done() and self.poll().get("state") != "CONFIRMING":
                time.sleep(0.2)
            pend = (self.snap.get("pending") or {}).get("text") or ""
            res["sentence_heard"] = pend
            res["sentence_clean"] = same_words(before, pend)
            ok = ok and res["sentence_clean"]
            if self.snap.get("state") == "CONFIRMING":
                self.reply(True, why="her sentence, without the command")
        res["ok"] = bool(ok)
        return res

    def run_steps(self) -> None:
        for st in self.sc.get("steps", []):
            if self.done() and st["do"] != "room":
                self.steps.append({"do": st["do"], "ok": False, "skipped": "exam already finished"})
                continue
            fn = {"practice": self.step_practice, "answer": self.step_answer, "command": self.step_command,
                  "finish": self.step_command, "ctrl": self.step_ctrl, "wait_warning": self.step_wait, "wait_finish": self.step_wait,
                  "room": self.step_room, "audio_fault": self.step_audio_fault}[st["do"]]
            t0 = time.time()
            r = fn(st)
            r["secs"] = round(time.time() - t0, 1)
            r["optional"] = bool(st.get("optional"))
            self.steps.append(r)


# ---------------------------------------------------------------------------------------------
def review_evidence(k: dict, saved: list[str], paused_after: bool) -> dict:
    """What the double-tap review said, checked against docs/ONE_KEY_V2.md: the lines saved for
    this question (or "nothing written yet"), progress, time left, "tap Space to go on"; she is
    still think-paused afterwards and the gesture was not taken as two taps."""
    said = " ".join(k.get("app_said") or [])
    sims = [round(tn.partial_similarity(t, said), 2) for t in saved]
    return {
        "logged": k.get("review_log"),
        "app_said": k.get("app_said"),
        "saved_lines": saved,
        "line_similarity": sims,
        "has_saved_lines": all(x >= REVIEW_LINE_MATCH for x in sims) and (says("review_lines", said) if saved else says("review_empty", said)),
        "has_progress": says("review_progress", said),
        "has_time": says("time_left", said),
        "has_go_on": says("review_go_on", said),
        "paused_after": paused_after,
        "taps_seen": k.get("taps_seen"),
        "presses_ms": [p["ms"] for p in k.get("presses") or []],
        "gap_ms": k.get("gap_ms"),
    }


def set_room(page, noise, echo):
    if noise:
        page.evaluate("([u, g]) => window.__student.noise(u, g)", [f"/__e2e__/noise/{noise['bed']}.wav", -float(noise["snr_db"])])
    elif noise is None:
        page.evaluate("() => window.__student.noise(null)")
    if echo:
        page.evaluate("([g, d]) => window.__student.echo(g, d)", [echo.get("echo_db"), echo.get("echo_delay_ms", 50)])


def fill_setup(page, setup: dict):
    # Advanced options may sit in a collapsed <details>: open every one so each field can be filled.
    page.evaluate("() => document.querySelectorAll('#setup details').forEach((d) => { d.open = true; })")
    page.fill("#student", setup.get("student", "Student"))
    page.select_option("#paper", setup["paper"])
    page.fill("#minutes", str(setup.get("minutes", 30)))
    page.fill("#extra", str(setup.get("extra", 0)))
    page.select_option("#lang", setup.get("lang", "hi"))
    # Turn ending: the invigilator's choice. Key (the default) or Automatic.
    page.select_option("#turn-mode", "auto" if setup.get("turnMode") == "auto" else "key")
    page.dispatch_event("#turn-mode", "change")
    if setup.get("turnMode") != "auto" and setup.get("hold"):
        page.fill("#hold", f"{float(setup['hold']):.1f}")
        page.dispatch_event("#hold", "change")
    # "Auto-send after silence" (key mode): only touched when the scenario sets it (default 15 s).
    if setup.get("turnMode") != "auto" and "autoSend" in setup:
        page.select_option("#auto-send", str(auto_send_s({"setup": setup})))
        page.dispatch_event("#auto-send", "change")


def invigilator_end(page, stu: Student | None, why: str):
    """Esc + End exam: only used when the voice flow could not finish (marks the run)."""
    if stu:
        stu.interventions.append(why)
    try:
        page.keyboard.up("Space")     # never leave a key down
    except Exception:
        pass
    try:
        page.keyboard.press("Escape")
        page.wait_for_selector("#end-btn", state="visible", timeout=5000)
        page.click("#end-btn")
        # The pause dialog asks a second time ("Yes, end exam and show the answer sheet").
        page.wait_for_selector("#end-yes", state="visible", timeout=5000)
        page.click("#end-yes")
    except Exception:
        try:
            page.evaluate("() => { for (const id of ['end-btn', 'end-yes']) { const b = document.getElementById(id); b && b.click(); } }")
        except Exception:
            pass


def sheet_checks(page, sid: str | None, base: str, out: Path, expect_lpq: dict) -> dict:
    res: dict = {"visible": False}
    try:
        page.wait_for_selector("#sheet:not([hidden]) .q-block", timeout=15000)
    except Exception:
        return res
    res["visible"] = True
    page.wait_for_timeout(500)
    page.screenshot(path=str(out / "sheet.png"), full_page=True)
    dom = page.evaluate("""() => {
      const blocks = [...document.querySelectorAll('#sheet-body section.q-block')].filter(b => !b.closest('.audit'));
      return {
        blocks: blocks.map(b => ({title: (b.querySelector('.q-title')||{}).textContent || '',
          lines: [...b.querySelectorAll('li.line')].map(li => ({text: (li.querySelector('.txt')||{}).textContent || '',
            ts: (li.querySelector('.ts')||{}).textContent || '', unsure_u: li.querySelectorAll('u.unsure').length,
            margin: (li.querySelector('.margin')||{}).textContent || '', clip: li.dataset.clip || '', reply: li.dataset.reply || ''}))})),
        hash: [...document.querySelectorAll('#sheet-body code.hash')].map(c => c.textContent.trim()),
        integrity: (document.querySelector('#sheet-body .integrity')||{}).textContent || '',
        audit_rows: document.querySelectorAll('#sheet-body .audit tbody tr').length,
        msg: (document.getElementById('sheet-msg')||{}).textContent || '',
      };
    }""")
    res["dom"] = dom
    server = None
    if sid and not str(sid).startswith("local-"):
        try:
            server = http_json(f"{base}/api/sessions/{sid}")
        except Exception as e:
            res["server_error"] = str(e)
    res["server_head_hash"] = (server or {}).get("head_hash")
    res["chain_ok"] = (server or {}).get("chain_ok")
    res["clips_ok"] = (server or {}).get("clips_ok")
    srv_lines = (server or {}).get("lines") or []
    res["server_lines"] = [{k: l.get(k) for k in ("q", "text", "unsure", "all_unsure", "clip_id", "reply_clip_id", "t", "via", "id")} for l in srv_lines]
    srv_log = (server or {}).get("log") or []
    res["server_turn_events"] = [{"type": e.get("type"), **{k: (e.get("data") or {}).get(k) for k in ("via", "q", "t", "pauses", "reason", "ms",
                                                                                                    "kind", "lines", "silence_ms")}}
                                 for e in srv_log if e.get("type") in ("think_paused", "think_resumed", "turn_sent", "turn_reminder",
                                                                       "turn_review", "turn_auto_sent")]
    started = next((e.get("data") or {} for e in srv_log if e.get("type") == "started"), {})
    res["server_started"] = {k: started.get(k) for k in ("turn_mode", "hold_ms", "remind_ms", "auto_send_ms")}
    # lines per question on the sheet vs expected
    lpq = {str(i + 1): len(b["lines"]) for i, b in enumerate(dom["blocks"]) if not b["title"].startswith("Other")}
    res["lines_per_q"] = lpq
    res["lines_per_q_ok"] = all(lpq.get(k, 0) == v for k, v in (expect_lpq or {}).items()) and \
        all(v == 0 or k in (expect_lpq or {}) for k, v in lpq.items())
    # underline consistency: each sheet line has <u> exactly when the server says it is unsure
    flat = [l for b in dom["blocks"] for l in b["lines"]]
    mism = []
    for i, l in enumerate(flat):
        srv = srv_lines[i] if i < len(srv_lines) else {}
        want = bool(srv.get("all_unsure")) or bool(srv.get("unsure"))
        if want != (l["unsure_u"] > 0) or want != (l["margin"].strip() == "?"):
            mism.append({"i": i, "text": l["text"], "server_unsure": srv.get("unsure"), "u_tags": l["unsure_u"], "margin": l["margin"]})
    res["unsure_lines"] = sum(1 for l in flat if l["unsure_u"] > 0)
    res["underline_ok"] = not mism
    res["underline_mismatch"] = mism
    res["text_matches_server"] = [l["text"] for l in flat] == [l.get("text") for l in srv_lines] if server else None
    h = dom["hash"][0] if dom["hash"] else ""
    res["hash_on_sheet"] = h
    res["hash_ok"] = bool(re.fullmatch(r"[0-9a-f]{64}", h)) and (server is None or h == res["server_head_hash"])
    # click-to-hear: her sentence, then her "sahi hai"
    res["click"] = None
    with_clip = [i for i, l in enumerate(flat) if l["clip"]]
    if with_clip:
        ev0 = page.evaluate("() => window.__student.events.length")
        idx = with_clip[0]
        page.locator("#sheet-body li.line").nth(idx).click()
        page.wait_for_timeout(500)
        # Long enough for a long key-mode sentence (think-pauses make 15-60 s clips) plus her reply.
        t_end = time.time() + 75
        played: list = []
        while time.time() < t_end:
            evs = page.evaluate("(a) => window.__student.events.slice(a)", ev0)
            played = [e for e in evs if e["type"] in ("media_play", "media_playing", "media_ended", "media_error")]
            want = 2 if flat[idx]["reply"] else 1
            if sum(1 for e in played if e["type"] == "media_ended") >= want or any(e["type"] == "media_error" for e in played):
                break
            page.wait_for_timeout(250)
        srcs = [e["src"] for e in played if e["type"] == "media_playing"]
        res["click"] = {
            "line": idx, "events": [(e["type"], e["src"].split("/")[-1]) for e in played],
            "played_sentence": any(flat[idx]["clip"] in s for s in srcs),
            "played_reply": (not flat[idx]["reply"]) or any(flat[idx]["reply"] in s for s in srcs),
            "errors": [e for e in played if e["type"] == "media_error"],
        }
        res["click_ok"] = res["click"]["played_sentence"] and res["click"]["played_reply"] and not res["click"]["errors"]
    else:
        res["click_ok"] = None
    return res


# ---------------------------------------------------------------------------------------------
def pair_stt_responses(log: list[dict], ev: list[dict]) -> dict:
    """stt log index -> the fetch hook's 200 answer it came from (same mode, same text, before
    the entry was seen). Key mode sends many short command checks (mode=command) that the app
    only logs when they are a turn command, so plain order pairing does not work."""
    resps = [e for e in ev if e["type"] == "stt_resp" and e.get("status") == 200]
    used, out = set(), {}
    for i, e in enumerate(log):
        if e.get("type") != "stt":
            continue
        d = e["data"]
        if d.get("drop_reason") == "no_audio":
            continue
        seen = e.get("_seen", 10 ** 15) + 100
        cands = [j for j, r in enumerate(resps) if j not in used and r["t"] <= seen and (r.get("mode") or d.get("mode")) == d.get("mode")]
        j = next((j for j in cands if (resps[j].get("text") or "") == (d.get("text") or "")), cands[0] if cands else None)
        if j is not None:
            used.add(j)
            out[i] = resps[j]
    return out


def compute_metrics(stu: Student, sheet: dict) -> dict:
    ev, log, utts = stu.events, stu.log, stu.utts
    m: dict = {}
    by_clip = {}
    for u in utts:
        c = (u.get("stt") or {}).get("clip_id")
        if c:
            by_clip[c] = u
    used = {(u.get("stt") or {}).get("log_index") for u in utts if u.get("stt")}
    stt_all = [(i, e) for i, e in enumerate(log) if e.get("type") == "stt"]
    resp_of = pair_stt_responses(log, ev)
    req_time = lambda i, e: (resp_of[i].get("req_t") or resp_of[i]["t"] - (resp_of[i].get("rt") or 0)) if i in resp_of else e.get("_seen", 0) - 2000
    # results that arrived after the student stopped waiting (deadline): pair by request time
    for i, e in stt_all:
        if i in used:
            continue
        req_t = req_time(i, e)
        end = e["data"].get("end")
        u = next((u for u in utts if not u.get("stt") and (u.get("sent_at") is not None) == (end == "send")
                  and (u["kind"] == "turn_cmd") == (end == "segment") and u.get("start") and u["start"] <= req_t <= (u.get("sent_at") or u["end"]) + 10000), None)
        if u:
            u["stt"] = {kk: e["data"].get(kk) for kk in ("text", "clip_id", "dropped", "drop_reason", "ms", "kind", "mode", "unsure", "clip_ms", "end")}
            u["stt"].update(log_index=i, late=True)
            used.add(i)
            if u["stt"].get("clip_id"):
                by_clip[u["stt"]["clip_id"]] = u
    phantoms = [e["data"] for i, e in stt_all if i not in used]
    m["phantom_utterances"] = [{"text": p.get("text"), "dropped": p.get("dropped"), "reason": p.get("drop_reason"),
                                "clip_ms": p.get("clip_ms"), "peak_db": p.get("peak_db"), "end": p.get("end")} for p in phantoms]
    # key mode: early command checks of speech she never said (noise, echo) - not acted on unless a turn command
    spans = [(x["start"] - 300, x["end"] + 3000) for x in stu.said]
    m["silent_command_checks"] = [e.get("text") or f"(dropped: {e.get('drop_reason')})" for e in ev
                                  if e["type"] == "stt_resp" and e.get("mode") == "command"
                                  and not any(a <= (e.get("req_t") or 0) <= b for a, b in spans)]
    m["dropped_student_utterances"] = [{"said": u["text"], "reason": u["stt"].get("drop_reason")} for u in utts
                                       if u.get("stt") and u["stt"].get("dropped")]
    m["vad_misses"] = [u["text"] for u in utts if u.get("vad_miss")]
    m["max_clips"] = [e["data"].get("text") or "(dropped)" for _, e in stt_all if e["data"].get("end") == "max"]
    plays = [e for e in ev if e["type"] == "app_play" and e.get("text")]
    m["app_speech"] = {"count": len(plays), "seconds": round(sum((e.get("dur") or 0) for e in plays) / 1000, 1)}
    m["app_said"] = [e["text"] for e in plays]          # every line the app spoke, in order
    # echo hits: anything the ear heard that is the app's own prompt. Only prompts spoken
    # BEFORE the audio was captured can leak into it (for a key-mode sentence: up to its send).
    saved_clips = {l.get("clip_id") for l in (sheet.get("server_lines") or stu.snap.get("lines") or [])}
    hits = []
    for i, e in stt_all:
        d = e["data"]
        text = d.get("text") or ""
        if not text or len(tn.tokens(text)) < 2:
            continue
        src = next((u for u in utts if (u.get("stt") or {}).get("log_index") == i), None)
        if src:
            t_from, t_to = src["start"] - 45000, src.get("sent_at") or src["start"]
        else:
            t_to = req_time(i, e)
            t_from = t_to - 45000
        recent = [p["text"] for p in plays if t_from <= p["t"] < t_to]
        if not recent:
            continue
        psim = max(tn.partial_similarity(text, p) for p in recent)
        # what she really said into that clip: a key-mode sentence also holds any turn command
        # she said that the app did not catch ("कलम, लिखो" heard as "खलम लिको" stays in it)
        said = src["text"] if src else ""
        if src and src.get("sent_at"):
            said = " ".join(x["text"] for x in stu.said if src["start"] - 100 <= x["start"] <= src["sent_at"]) or said
        ssim = tn.similarity(text, said) if src else 0.0
        if src and psim >= 0.7 and ssim < 0.5:
            # digits against number words ("144 का वर्गमूल 12 है" for "एक सौ चवालीस का वर्गमूल बारह है"):
            # compare them as the app writes them (web/math.js), not letter by letter
            nt, ns = to_notation([text, said])
            ssim = max(ssim, tn.similarity(nt, ns))
        if psim >= 0.7 and (src is None or ssim < 0.5) and psim > ssim + 0.1:
            hits.append({"heard": text, "prompt_similarity": round(psim, 2), "student_said": src["text"] if src else None,
                         "saved": d.get("clip_id") in saved_clips})
    saved_lines = sheet.get("server_lines") or stu.snap.get("lines") or []
    m["echo_hits"] = hits
    m["server_echo_drops"] = sum(1 for _, e in stt_all if e["data"].get("drop_reason") in ("echo", "prompt_echo"))
    # WER: saved lines vs what she said; raw ear output for every answer attempt
    saved_counts, saved_rows = [], []
    for l in saved_lines:
        u = by_clip.get(l.get("clip_id"))
        if not u or u["kind"] not in ("answer", "command"):
            continue
        c = tn.compare(u["text"], l.get("text") or "")
        saved_counts.append(c)
        saved_rows.append({"said": u["text"], "saved": l.get("text"), "wer_folded": round(c["err_folded"] / max(1, c["ref_words_folded"]), 3),
                           "exact": same_words(u["text"], l.get("text") or ""),
                           "unsure": l.get("unsure"), "all_unsure": l.get("all_unsure")})
    raw_counts = [tn.compare(u["text"], (u.get("stt") or {}).get("text") or "") for u in utts if u["kind"] == "answer" and u.get("stt")]
    m["wer_saved"] = tn.rates(saved_counts)
    m["wer_raw_answers"] = tn.rates(raw_counts)
    m["saved_lines"] = saved_rows
    # recognition of replies and commands (did the ear + parser get what she meant)
    rep = [u for u in utts if u["kind"] == "reply" and u.get("stt")]
    m["replies"] = {"said": len(rep), "heard_as_said": sum(1 for u in rep if _reply_ok(u, log)),
                    "misheard": [{"said": u["text"], "heard": u["stt"].get("text"), "dropped": u["stt"].get("dropped")}
                                 for u in rep if not _reply_ok(u, log)]}
    cmd_utts = [u for u in utts if u["kind"] == "command" and u.get("expect")]
    for u in cmd_utts:
        u["parsed"] = _cmd_parsed(u, log) if u.get("stt") else None
    m["commands"] = {"said": len(cmd_utts), "understood": sum(1 for u in cmd_utts if u["parsed"] == u["expect"])}
    m["commands_heard"] = [{"said": u["text"], "heard": (u.get("stt") or {}).get("text"), "dropped": (u.get("stt") or {}).get("dropped"),
                            "parsed": u.get("parsed"), "expect": u.get("expect")} for u in cmd_utts]
    tc = [u for u in utts if u["kind"] == "turn_cmd"]
    m["turn_commands"] = {"said": len(tc), "understood": sum(1 for u in tc if u.get("ok")),
                          "heard": [{"said": u["text"], "expect": u.get("expect"), "ok": u.get("ok"), "heard": u.get("heard_raw")} for u in tc]}
    # turn latency: the moment her sentence ended (auto: end of speech; key: the send) -> the app's read-back
    order = sorted(utts, key=lambda u: u.get("start") or 0)
    starts = sorted(x["start"] for x in stu.said)
    lat, from_speech, endp, sttms = [], [], [], []
    for u in order:
        if u["kind"] not in ("answer", "practice") or not u.get("stt") or u["stt"].get("dropped"):
            continue
        ref = u.get("sent_at") or u["end"]
        nxt = next((t for t in starts if t > ref), 10 ** 15)
        p = next((e for e in plays if ref < e["t"] < nxt), None)
        if u.get("sent_at"):
            req = next((e for e in ev if e["type"] == "stt_req" and e.get("mode") != "command" and e["t"] >= ref - 100), None)
        else:
            req = next((e for e in ev if e["type"] == "stt_req" and e.get("mode") != "command" and e["t"] > u["start"]), None)
        if p:
            lat.append(p["t"] - ref)
            from_speech.append(p["t"] - u["end"])
        if req:
            endp.append(req["t"] - ref)
        if u["stt"].get("ms") is not None:
            sttms.append(u["stt"]["ms"])
    med = lambda xs: int(statistics.median(xs)) if xs else None
    m["turn_latency_ms"] = {"median": med(lat), "max": max(lat) if lat else None, "n": len(lat), "from": "send" if stu.key_mode else "end of speech",
                            "speech_to_readback_median": med(from_speech), "endpoint_median": med(endp), "server_stt_median": med(sttms)}
    rlat = []
    for u in order:
        if u["kind"] == "reply" and u.get("stt") and not u["stt"].get("dropped"):
            nxt = next((t for t in starts if t > u["end"]), 10 ** 15)
            b = next((e for e in ev if e["type"] in ("app_beep", "app_play") and e.get("kind") not in ("tick", "hold") and u["end"] < e["t"] < nxt), None)
            if b:
                rlat.append(b["t"] - u["end"])
    m["reply_latency_ms"] = {"median": med(rlat), "n": len(rlat)}
    m["prompts"] = {
        "ask_reply": sum(1 for p in plays if re.search(r"सही है या गलत\?|Is it right\? Say yes or no", p["text"])),
        "confirm_first": sum(1 for p in plays if re.search(r"पहले बताइए|First tell me", p["text"])),
        "gave_up": sum(1 for p in plays if re.search(r"यह लाइन नहीं लिखी|I did not write this line", p["text"])),
        "offer_unsure": sum(1 for p in plays if re.search(r"शायद मार्क|marked as unsure", p["text"])),
        "unknown_command": sum(1 for p in plays if re.search(r"मैंने सुना|I heard:", p["text"])),
        "send_reminder": sum(1 for p in plays if re.search(r"भेजना हो तो|Hold Space to send", p["text"])),
        "think_paused": sum(1 for p in plays if re.search(r"रुक गया|Paused\. Take your time", p["text"])),
        "auto_sending": sum(1 for p in plays if says("auto_sending", p["text"])),
        "review": sum(1 for p in plays if says("review_lines", p["text"]) or says("review_empty", p["text"])),
    }
    beeps = [e for e in ev if e["type"] == "app_beep"]
    m["beeps"] = {k: sum(1 for b in beeps if b.get("kind") == k) for k in ("listen", "saved", "error", "tick", "sent", "hold")}
    # one-key turns
    turn_types = ("think_paused", "think_resumed", "turn_sent", "turn_reminder", "turn_review", "turn_auto_sent")
    tl = [e for e in log if e.get("type") in turn_types]
    # key: "<type>/<via or reason>"; turn_review is keyed by its kind (answer / readback), turn_auto_sent by "auto"
    tag = lambda e: (e.get("data") or {}).get("kind") if e["type"] == "turn_review" else "auto" if e["type"] == "turn_auto_sent"         else ((e.get("data") or {}).get("via") or (e.get("data") or {}).get("reason"))
    m["turn_events"] = {}
    for e in tl:
        k = f"{e['type']}/{tag(e)}"
        m["turn_events"][k] = m["turn_events"].get(k, 0) + 1
    m["keys"] = {"taps": sum(1 for k in stu.keys if k["kind"] == "tap"), "holds": sum(1 for k in stu.keys if k["kind"] == "hold"),
                 "doubles": sum(1 for k in stu.keys if k["kind"] == "double"),
                 "tap_acted_after_ms_median": med([k["acted_after_ms"] for k in stu.keys if k.get("acted_after_ms") is not None]),
                 "no_effect": [{"kind": k["kind"], "why": k.get("why"), "state": k.get("state"), "registered": k.get("registered")}
                               for k in stu.keys if not k.get("effect")],
                 "hold_ms_median": med([k["ms"] for k in stu.keys if k["kind"] == "hold"]),
                 "tap_ms_median": med([k["ms"] for k in stu.keys if k["kind"] == "tap"])}
    m["http_errors"] = [e for e in ev if e["type"] in ("http_error", "fetch_error")]
    m["stt_non200"] = [e for e in ev if e["type"] == "stt_resp" and e.get("status") != 200]
    return m


def _reply_ok(u, log) -> bool:
    want = "yes" if u["intent"].startswith("yes") else "no"
    i = u["stt"].get("log_index")
    for e in log[(i or 0) + 1:(i or 0) + 6]:
        if e.get("type") == "heard" and e["data"].get("kind") == "reply":
            return e["data"].get("reply") == want
        if e.get("type") in ("line_saved",) and want == "yes":
            return True
        if e.get("type") in ("line_rejected", "line_deleted", "finished", "command"):
            return (e["type"] != "line_rejected") == (want == "yes") or e["type"] == "finished"
    return False


def _cmd_parsed(u, log):
    """What the app made of a Kalam command she sent: the command, 'unknown', or 'answer'."""
    i = u["stt"].get("log_index")
    if i is None:
        return None
    if u["stt"].get("dropped"):
        return "dropped"
    for e in log[i + 1:i + 6]:
        d = e.get("data") or {}
        if e.get("type") == "command" and d.get("cmd") not in ("send", "think_pause", "think_resume"):
            return d.get("cmd")
        if e.get("type") == "heard" and d.get("kind") == "unknown_command":
            return "unknown"
        if e.get("type") == "heard" and d.get("kind") in ("answer", "practice"):
            return "answer"
    return None


# ---------------------------------------------------------------------------------------------
def run_logic_only(page, sc: dict, out: Path, base: str) -> dict:
    """LOGIC-ONLY scenario: text events through kalamDebug.utter (no audio, no ear)."""
    res = {"steps": [], "notes": ["LOGIC-ONLY: uses kalamDebug.utter (a debug hook), not a voice test"]}
    t_end = time.time() + DEADLINE_S["auto"]
    for item in sc["script"]:
        want = item["expect_state"]
        ok = False
        while time.time() < t_end:
            s = page.evaluate("() => window.__student.snap(0, 0)")
            if s.get("state") == want and s.get("listening") and not s.get("speaking") and not s.get("queue"):
                ok = True
                break
            if s.get("finished"):
                break
            time.sleep(0.05)
        res["steps"].append({"say": item["say"], "expect_state": want, "ok": ok, "state": s.get("state")})
        if not ok:
            break
        page.evaluate("([t, u]) => window.kalamDebug.utter(t, {unsure: u})", [item["say"], item.get("unsure", [])])
        time.sleep(0.15)
    return res


def parts_check(steps: list[dict], server_lines: list[dict]) -> list[dict]:
    """For each answer said in parts: exactly one saved line on that question holds every part."""
    out = []
    for st in steps:
        if st.get("do") != "answer" or not st.get("parts"):
            continue
        q = st.get("q")
        lines = [l for l in server_lines if q is None or l.get("q") == q]
        sims = [[round(tn.partial_similarity(p, l.get("text") or ""), 2) for p in st["parts"]] for l in lines]
        both = [l.get("text") for l, s in zip(lines, sims) if all(x >= PART_MATCH for x in s)]
        anyp = [l.get("text") for l, s in zip(lines, sims) if any(x >= PART_MATCH for x in s)]
        out.append({"q": q, "parts": st["parts"], "lines": [l.get("text") for l in lines], "similarity": sims,
                    "lines_with_all_parts": both, "lines_with_a_part": anyp, "ok": len(both) == 1 and len(anyp) == 1})
    return out


# ---------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE_URL)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--phone", action="store_true", help="a Pixel 7 (touch, phone screen): holds are touches on the big button")
    args = ap.parse_args()
    if args.base.startswith("https"):      # room mode: the laptop's own certificate (server/tls.py)
        import ssl
        urllib.request.install_opener(urllib.request.build_opener(
            urllib.request.HTTPSHandler(context=ssl._create_unverified_context())))

    sc = json.loads(Path(args.scenario).read_text("utf-8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    seed = args.seed if args.seed is not None else sum(map(ord, sc["id"]))
    result = {"id": sc["id"], "title": sc.get("title"), "logic_only": bool(sc.get("logic_only")), "seed": seed,
              "turn_mode": turn_mode(sc), "hands_free": bool(sc.get("hands_free")),
              "started": time.strftime("%Y-%m-%d %H:%M:%S"), "error": None, "finished_unaided": False}
    console: list[dict] = []
    page_errors: list[str] = []
    stu: Student | None = None
    profile = Path(tempfile.mkdtemp(prefix="kalam-e2e-"))
    t0 = time.time()
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            dev = {k: v for k, v in p.devices["Pixel 7"].items() if k != "default_browser_type"} if args.phone                 else {"viewport": {"width": 1280, "height": 900}}
            ctx = p.chromium.launch_persistent_context(
                str(profile), channel="chrome", headless=not args.headed, ignore_https_errors=True,   # room mode (APP_TLS=1)
                args=["--autoplay-policy=no-user-gesture-required", "--mute-audio",
                      "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                      "--disable-backgrounding-occluded-windows", "--no-first-run", "--no-default-browser-check"],
                permissions=["microphone"], locale="en-IN", **dev)
            ctx.set_default_timeout(20000)

            def serve(route):
                name = route.request.url.split("/__e2e__/", 1)[1].split("?")[0]
                f = (CLIPS_DIR / name).resolve()
                if CLIPS_DIR.resolve() not in f.parents or not f.is_file():
                    return route.fulfill(status=404, body="no clip")
                route.fulfill(status=200, body=f.read_bytes(), headers={"Content-Type": "audio/wav", "Cache-Control": "no-store"})
            ctx.route("**/__e2e__/**", serve)
            ctx.add_init_script(path=str(HERE / "fake_mic.js"))
            page = ctx.pages[0] if ctx.pages else ctx.new_page()
            page.on("console", lambda m: console.append({"type": m.type, "text": m.text[:500], "t": now_ms()}))
            page.on("pageerror", lambda e: page_errors.append(str(e)[:500]))
            page.on("dialog", lambda d: d.accept())

            # A teacher-made paper (teacher.html): made through the real API before the page loads,
            # so it is in the paper list like any paper a teacher saved.
            if (sc.get("setup") or {}).get("create_paper"):
                req = urllib.request.Request(f"{args.base}/api/papers", method="POST",
                                             data=json.dumps(sc["setup"]["create_paper"], ensure_ascii=False).encode("utf-8"),
                                             headers={"Content-Type": "application/json", **PIN_HEADERS})
                with urllib.request.urlopen(req, timeout=20) as resp:
                    sc["setup"]["paper"] = json.load(resp)["id"]
                result["paper_created"] = sc["setup"]["paper"]
            params = sc.get("url_params", "debug=1")
            page.goto(f"{args.base}/?{params}")
            page.wait_for_function("() => window.kalamDebug && window.__student && document.querySelectorAll('#paper option').length > 1", timeout=30000)
            # wait for the ear to be ready (the invigilator would wait for the green pill)
            t_h = time.time()
            h = None
            while time.time() - t_h < 240:
                try:
                    h = http_json(f"{args.base}/api/health", 5)
                    if h.get("asr", {}).get("ready") and h.get("tts", {}).get("ready"):
                        break
                except Exception:
                    pass
                time.sleep(2)
            result["health"] = h
            room = sc.get("room") or {}
            if not sc.get("logic_only"):
                page.evaluate("() => window.__student.resume()")
                set_room(page, room.get("noise"), room)
            fill_setup(page, sc["setup"])
            page.wait_for_timeout(300)
            page.screenshot(path=str(out / "setup.png"))
            result["pills"] = page.evaluate("() => [...document.querySelectorAll('.pill .txt')].map(x => x.textContent)")
            result["setup_turn_mode"] = page.evaluate("() => document.getElementById('turn-mode').value")
            result["setup_auto_send"] = page.evaluate("() => document.getElementById('auto-send').value")
            page.click("#start-btn")

            if sc.get("logic_only"):
                result["logic"] = run_logic_only(page, sc, out, args.base)
                s = page.evaluate("() => window.__student.snap(0, 0)")
                result["finished_unaided"] = bool(s.get("finished"))
                stu = Student(page, sc, manifest, out, seed)
                stu.poll()
                if not stu.done():
                    invigilator_end(page, stu, "logic script did not finish")
                page.screenshot(path=str(out / "exam.png"))
            else:
                stu = Student(page, sc, manifest, out, seed)
                if args.phone:
                    stu.cdp = ctx.new_cdp_session(page)     # Student.press: touch holds on the big button
                try:
                    stu.run_steps()
                    t_f = time.time() + 30
                    while not stu.done() and time.time() < t_f:
                        stu.poll()
                        time.sleep(0.2)
                except (Deadline, Stuck) as e:
                    result["error"] = f"{type(e).__name__}: {e}"
                    stu.notes.append(result["error"])
                    # Let a turn already in flight (her last words being transcribed, the app
                    # answering) complete: a voice finish that lands now still counts.
                    t_g = time.time() + 15
                    while time.time() < t_g and not stu.done():
                        s = stu.poll()
                        if s.get("listening") and s.get("mic") and not s.get("transcribing") and not s.get("speaking"):
                            break
                        time.sleep(0.2)
                    if stu.done():
                        stu.notes.append("the exam finished by voice during the grace period")
                        result["error"] = None
                stu.poll()
                result["finished_unaided"] = stu.done() and not stu.interventions
                if not stu.done():
                    if not (out / "exam.png").exists():
                        page.screenshot(path=str(out / "exam.png"))
                    invigilator_end(page, stu, result["error"] or "voice flow did not reach the end")
            # sheet
            sid = stu.snap.get("sessionId") if stu else None
            if stu:
                t_f = time.time() + 10
                while time.time() < t_f:
                    stu.poll()
                    if stu.snap.get("screen") == "sheet":
                        break
                    time.sleep(0.3)
            if not (out / "exam.png").exists():
                page.screenshot(path=str(out / "exam.png"))
            sheet = sheet_checks(page, sid, args.base, out, sc.get("expect", {}).get("lines_per_q", {}))
            if result.get("paper_created"):        # leave no test paper in the teacher's list
                try:
                    urllib.request.urlopen(urllib.request.Request(
                        f"{args.base}/api/papers/{result['paper_created']}", method="DELETE", headers=PIN_HEADERS),
                        timeout=10).read()
                except Exception as e:
                    result["paper_cleanup_error"] = str(e)[:200]
            stu.poll()
            result["sheet"] = sheet
            result["session_id"] = sid
            # the turn mode the app really ran in (its 'started' log entry, else the machine state)
            result["app_turn_mode"] = (sheet.get("server_started") or {}).get("turn_mode") or stu.snap.get("turnMode")
            fin = [e["data"] for e in stu.log if e.get("type") == "finished"]
            result["finished_reason"] = fin[-1].get("reason") if fin else None
            result["warnings"] = [e["data"].get("minutes") for e in stu.log if e.get("type") == "warning"]
            result["deleted"] = sum(1 for e in stu.log if e.get("type") == "line_deleted")
            result["rejected"] = [{"text": e["data"].get("text"), "reason": e["data"].get("reason")} for e in stu.log if e.get("type") == "line_rejected"]
            result["steps"] = stu.steps
            result["retries"] = stu.retries
            result["notes"] = stu.notes
            result["interventions"] = stu.interventions
            result["no_feedback_utts"] = [u["text"] for u in stu.utts if u.get("no_feedback")]
            result["keys"] = [{k: v for k, v in kk.items()} for kk in stu.keys]
            result["voice_controls"] = stu.voice_controls
            result["metrics"] = compute_metrics(stu, sheet) if not sc.get("logic_only") else {}
            result["parts_check"] = parts_check(stu.steps, sheet.get("server_lines") or [])
            saved_texts = [l.get("text") or "" for l in sheet.get("server_lines") or []]
            result["turn_words_written"] = [t for t in saved_texts if stu.uses_voice and has_turn_phrase(t, stu.all_turn_phrases)]
            result["documented_phrases"] = stu.documented if stu.uses_voice else None
            ctx.close()
    except Exception as e:
        result["error"] = result.get("error") or f"{type(e).__name__}: {e}"
        result["traceback"] = traceback.format_exc()[-3000:]
    finally:
        shutil.rmtree(profile, ignore_errors=True)
    result["secs"] = round(time.time() - t0, 1)
    result["console_errors"] = [c for c in console if c["type"] == "error"]
    result["console_warnings"] = [c for c in console if c["type"] == "warning"][:30]
    result["page_errors"] = page_errors
    result["student_rule"] = STUDENT_RULE
    result["passed"], result["fail_reasons"] = verdict(sc, result)
    # trace for debugging
    if stu:
        trace = {"utterances": stu.utts, "said": stu.said, "keys": stu.keys, "events": stu.events,
                 "log": [{k: v for k, v in e.items() if k != "_used"} for e in stu.log]}
        (out / "trace.json").write_text(json.dumps(trace, ensure_ascii=False, indent=1, default=str), "utf-8")
    (out / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=1, default=str), "utf-8")
    print(json.dumps({"id": sc["id"], "passed": result["passed"], "finished_unaided": result["finished_unaided"],
                      "fail": result["fail_reasons"], "secs": result["secs"]}, ensure_ascii=False))
    return 0


def verdict(sc: dict, r: dict) -> tuple[bool, list[str]]:
    ex = sc.get("expect", {})
    why = []
    if r.get("error"):
        why.append(r["error"])
    if not r.get("finished_unaided"):
        why.append("not finished unaided")
    if not r.get("logic_only") and r.get("app_turn_mode") and r["app_turn_mode"] != r.get("turn_mode"):
        why.append(f"the app ran in {r['app_turn_mode']} mode, the setup asked for {r.get('turn_mode')}")
    sh = r.get("sheet") or {}
    if not sh.get("visible"):
        why.append("answer sheet not shown")
    else:
        if not sh.get("lines_per_q_ok"):
            why.append(f"lines per question {sh.get('lines_per_q')} != expected {ex.get('lines_per_q')}")
        if not sh.get("underline_ok"):
            why.append("unsure underline does not match the saved unsure words")
        if not sh.get("hash_ok"):
            why.append("SHA-256 head hash missing or different from the server")
        if sh.get("click_ok") is False:
            why.append("clicking a line did not play her sentence and her reply")
        if sh.get("chain_ok") is False:
            why.append("server hash chain check failed")
    for needle in ex.get("app_said") or []:          # lines she must have heard (e.g. a question's marks)
        if not any(needle in t for t in (r.get("metrics") or {}).get("app_said") or []):
            why.append(f"the app never said {needle!r}")
    if ex.get("finished_reason") and r.get("finished_reason") != ex["finished_reason"]:
        why.append(f"finished by {r.get('finished_reason')}, expected {ex['finished_reason']}")
    for st in r.get("steps") or []:
        if not st.get("ok") and not st.get("optional"):
            why.append(f"step {st.get('do')} {st.get('expect') or ''} {str(st.get('text') or '')[:30]} failed".replace("  ", " "))
    m = r.get("metrics") or {}
    if m.get("echo_hits"):
        why.append(f"{len(m['echo_hits'])} echo hit(s): the app heard its own voice")
    if ex.get("warnings") and sorted(set(r.get("warnings") or [])) != sorted(ex["warnings"]):
        why.append(f"warnings {r.get('warnings')} != {ex['warnings']}")
    if ex.get("deleted") is not None and r.get("deleted") != ex["deleted"]:
        why.append(f"deleted {r.get('deleted')} lines, expected {ex['deleted']}")
    if ex.get("rejected_min") and len([x for x in r.get("rejected") or [] if x["reason"] == "galat"]) < ex["rejected_min"]:
        why.append("expected a galat rejection in the audit log")
    if ex.get("unsure_lines") and (sh.get("unsure_lines") or 0) < ex["unsure_lines"]:
        why.append("expected underlined unsure words on the sheet")
    if ex.get("no_prompt_in_think"):
        spoke = [t for st in r.get("steps") or [] for t in (st.get("think") or {}).get("app_spoke", [])]
        if spoke:
            why.append(f"the app spoke during a thinking pause: {spoke}")
    if ex.get("ask_reply_after_silence"):
        cs = [st.get("confirm_silence") for st in r.get("steps") or [] if st.get("confirm_silence")]
        n = sum(1 for c in cs for t in c["app_spoke"] if re.search(r"सही है या गलत|yes or no", t))
        if n != ex["ask_reply_after_silence"]:
            why.append(f"expected {ex['ask_reply_after_silence']} 'sahi hai ya galat?' during the silent confirm, got {n}")
    # one-key turns
    if ex.get("reminder_before_send") is not None:
        bs = [st["before_send"] for st in r.get("steps") or [] if st.get("before_send")]
        n = sum(len(b["reminders"]) for b in bs)
        if not bs:
            why.append("no wait-before-send happened")
        elif n != ex["reminder_before_send"]:
            why.append(f"expected {ex['reminder_before_send']} 'hold Space to send' reminder(s) while she waited to send, got {n} ({[b['app_spoke'] for b in bs]})")
        if any(b["sent_by_itself"] for b in bs):
            why.append("the sentence was sent (or transcribed) while she waited, without a hold")
    if ex.get("think_pause"):
        pauses = [p for st in r.get("steps") or [] for p in st.get("pauses") or []]
        if not pauses:
            why.append("no think-pause happened")
        first = pauses[0] if pauses else {}
        if pauses and not (first.get("pause_ok") and first.get("resume_ok")):
            why.append(f"think-pause {'did not start' if not first.get('pause_ok') else 'did not resume'} ({first.get('via')})")
        if pauses and first.get("prompt_or_timeout"):
            why.append(f"something happened during the {first.get('quiet_ms')} ms think-pause: spoke {first.get('app_spoke')}, log {first.get('app_log')}")
        if pauses and not first.get("stayed_paused"):
            why.append(f"the sentence left the think-pause by itself ({first.get('not_paused_states')})")
        if pauses and not first.get("clock_running"):
            why.append(f"the exam clock did not keep running during the think-pause (clock moved {first.get('clock_ms')} ms in {first.get('quiet_ms')} ms)")
    if ex.get("one_line_all_parts"):
        pc = r.get("parts_check") or []
        if not pc or not all(p["ok"] for p in pc):
            why.append(f"not exactly one saved line holding all parts of her paused answer: {[(p['lines_with_all_parts'], p['lines_with_a_part']) for p in pc]}")
    if ex.get("pause_not_recorded"):
        for st in r.get("steps") or []:
            for p, cm in zip(st.get("pauses") or [], st.get("clip_ms") or []):
                # Only a long pause proves it: a 20 s pause recorded makes the clip longer than 20 s.
                # The 4 s pauses of a retry are shorter than her ~10 s of speech (false alarm, 1 Dec).
                if cm and (p.get("quiet_ms") or 0) >= 10000 and cm >= p["quiet_ms"]:
                    why.append(f"the sent clip ({cm} ms) is longer than the think-pause ({p['quiet_ms']} ms): the pause was recorded")
    if ex.get("voice_controls"):
        vc = r.get("voice_controls") or []
        bad = [v for v in vc if not v.get("ok")]
        if not vc:
            why.append("no voice turn control was said")
        if bad:
            why.append("voice turn controls that never worked: " + "; ".join(f"{v['cmd']} said {v['said']} heard {v['heard']}" for v in bad))
        # the phrasing the spec teaches must work at least once
        for cmd, phrase in (r.get("documented_phrases") or {}).items():
            tries = [(v, i) for v in vc if v["cmd"] == cmd for i, s in enumerate(v["said"]) if s == phrase]
            if tries and not any(v["ok"] and i == len(v["said"]) - 1 for v, i in tries):
                heard = [v["heard"][i] for v, i in tries]
                why.append(f"the documented '{phrase}' never worked ({len(tries)} tries, heard {heard})")
    # one-key v2 (docs/ONE_KEY_V2.md)
    if ex.get("review"):
        revs = [p for st in r.get("steps") or [] for p in st.get("pauses") or [] if p.get("via") == "double"]
        if not revs:
            why.append("no double-tap review happened")
        for p in revs:
            rv = p.get("review") or {}
            lg = rv.get("logged") or {}
            if lg.get("kind") != "answer":
                why.append(f"the double tap while answering logged no review (turn_review {lg or None})")
                continue
            missing = [name for name, ok in (("the saved lines of this question", rv.get("has_saved_lines")), ("progress", rv.get("has_progress")),
                                             ("time left", rv.get("has_time")), ("'tap Space to go on'", rv.get("has_go_on"))) if not ok]
            if missing:
                why.append(f"the review did not say {', '.join(missing)} (said {rv.get('app_said')}, saved {rv.get('saved_lines')}, similarity {rv.get('line_similarity')})")
            if not rv.get("paused_after"):
                why.append("she was not think-paused after the review")
            if rv.get("taps_seen"):
                why.append(f"the double tap was also taken as single taps: {rv['taps_seen']}")
            if not p.get("resume_ok"):
                why.append("a tap did not go on after the review")
    if ex.get("readback_again"):
        cds = [st["confirm_double"] for st in r.get("steps") or [] if st.get("confirm_double")]
        if not cds:
            why.append("no double tap while confirming happened")
        for c in cds:
            if not c.get("repeated"):
                why.append(f"a double tap while confirming did not repeat the read-back (log {c.get('logged')}, said {c.get('app_said')})")
            if not c.get("still_pending"):
                why.append("the sentence was no longer waiting for 'sahi hai' after the repeated read-back")
            if c.get("taps_seen"):
                why.append(f"the double tap while confirming was also taken as single taps: {c['taps_seen']}")
    if ex.get("auto_send"):
        want = ex["auto_send"]
        fr = [st["forgot"] for st in r.get("steps") or [] if st.get("forgot")]
        if not fr:
            why.append("no forgotten send happened")
        for f in fr:
            if f.get("sent_via") != "auto":
                why.append(f"her forgotten sentence was not auto-sent (turn_sent via {f.get('sent_via')})")
                continue
            if not f.get("auto_sent_log"):
                why.append("no turn_auto_sent log entry")
            if len(f.get("reminders") or []) != 1:
                why.append(f"expected exactly 1 reminder before the auto-send, got {len(f.get('reminders') or [])}")
            for name, at, (lo, hi) in (("reminder", f.get("reminder_at_ms"), want.get("remind_s", [7, 10])),
                                       ("auto-send ('bhej raha hoon')", f.get("auto_say_at_ms"), want.get("send_s", [14, 18]))):
                if at is None or not lo * 1000 <= at <= hi * 1000:
                    why.append(f"{name} came {at} ms after her last word, expected {lo}-{hi} s")
            if f.get("keys_pressed"):
                why.append(f"she pressed a key {f['keys_pressed']} time(s) while 'forgetting'")
            if f.get("clip_ms") is not None and f.get("speech_ms") and f["clip_ms"] >= f["speech_ms"] + want.get("max_extra_clip_ms", 5000):
                why.append(f"the auto-sent clip ({f['clip_ms']} ms) holds the silence after her {f['speech_ms']} ms of speech (not cut at her last speech)")
    if ex.get("no_keys") and r.get("keys"):
        why.append(f"a hands-free run pressed Space {len(r['keys'])} time(s)")
    if r.get("turn_words_written") and not r.get("logic_only"):
        why.append(f"a turn command was written into an answer: {r['turn_words_written']}")
    if r.get("page_errors"):
        why.append(f"{len(r['page_errors'])} uncaught page error(s)")
    if r.get("logic"):
        bad = [s for s in r["logic"]["steps"] if not s["ok"]]
        if bad:
            why.append(f"logic script stuck at {bad[0]['say']!r} (state {bad[0]['state']}, expected {bad[0]['expect_state']})")
    return (not why), why


if __name__ == "__main__":
    sys.exit(main())
