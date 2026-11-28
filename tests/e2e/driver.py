"""Run ONE virtual-student scenario in Google Chrome and score it.

    python tests/e2e/driver.py tests/e2e/scenarios/a_hindi_clean.json --out eval/e2e/<run>/a_hindi_clean

The student is a policy, not a tape: she polls window.kalamDebug.state() (read only) and
the DOM to see what the app is waiting for, and only speaks (plays a WAV into the fake
mic, see fake_mic.js) when the app is listening, after a 0.5-2 s human delay. She judges
every read-back like a person would: "sahi hai" when it matches what she said (folded WER
<= 0.25), otherwise "galat" and she says it again; a misheard command gets a "galat"/"nahi"
and a rephrase. The only clicks are the invigilator's: fill the setup form and Start.
If the exam cannot be finished by voice, the harness ends it like an invigilator would
(Esc, End exam) to collect the sheet, and the scenario is marked NOT finished unaided.

Writes <out>/result.json, setup.png, exam.png, sheet.png, trace.json.
"""
from __future__ import annotations

import argparse
import json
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
from common import BASE_URL, CLIPS_DIR, HERE, MANIFEST, clip_key, phrases_of  # noqa: E402

ACCEPT_WER = 0.25          # the student says "sahi hai" when the read-back is this close
STEP_DEADLINE_S = 315      # all spoken steps must be done by then
HUMAN_DELAY = (0.5, 2.0)


class Deadline(Exception):
    pass


class Stuck(Exception):
    pass


def now_ms() -> int:
    return int(time.time() * 1000)


def http_json(url: str, timeout: float = 10):
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.load(r)


# ---------------------------------------------------------------------------------------------
class Student:
    def __init__(self, page, sc: dict, manifest: dict, out: Path, seed: int):
        self.page, self.sc, self.manifest, self.out = page, sc, manifest, out
        self.rng = random.Random(seed)
        self.voice = sc.get("voice", "hi")
        self.speed = float(sc.get("speed", 1.0))
        self.phrases = phrases_of(sc)
        self.log: list[dict] = []        # the app's own log entries (localLog), in order
        self.events: list[dict] = []     # harness instrument events (fake_mic.js)
        self.utts: list[dict] = []       # what the student said
        self.snap: dict = {}
        self.steps: list[dict] = []      # per-step outcome
        self.retries = 0
        self.notes: list[str] = []
        self.t_start = time.time()
        self.deadline = self.t_start + STEP_DEADLINE_S
        self.exam_shot = False
        self.interventions: list[str] = []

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
            raise Deadline(f"scenario steps exceeded {STEP_DEADLINE_S} s")

    def done(self, s=None) -> bool:
        s = s or self.snap
        return bool(s.get("finished")) or s.get("screen") == "sheet"

    def wait_ready(self, timeout: float = 60) -> dict:
        """Until the app listens with the mic open (or the exam is over)."""
        t_end = time.time() + timeout
        while True:
            self.check_deadline()
            s = self.poll()
            if self.done(s):
                return s
            if s.get("listening") and s.get("mic") and not s.get("speaking") and not s.get("transcribing") and not s.get("queue"):
                return s
            if time.time() > t_end:
                raise Stuck(f"app not listening after {timeout:.0f} s (state={s.get('state')}, shown={s.get('shown')}, "
                            f"listening={s.get('listening')}, mic={s.get('mic')}, speaking={s.get('speaking')}, "
                            f"transcribing={s.get('transcribing')}, queue={s.get('queue')})")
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

    def app_speech(self, t0: int, t1: int | None = None) -> list[dict]:
        t1 = t1 or now_ms() + 10 ** 9
        return [e for e in self.events if e["type"] == "app_play" and e.get("text") and t0 <= e["t"] <= t1]

    def stt_entries(self) -> list[dict]:
        return [e for e in self.log if e.get("type") == "stt"]

    # ---- speaking --------------------------------------------------------------------
    def say(self, text: str, kind: str, voice: str | None = None, speed: float | None = None, intent: str = "") -> dict:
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
        self.utts.append(u)
        return u

    def wait_processed(self, u: dict, timeout: float = 60) -> dict:
        """Until the app has transcribed this utterance (an 'stt' log entry whose request
        started after she began speaking), or it clearly never captured it."""
        t_end = time.time() + timeout
        while True:
            self.check_deadline()
            self.poll()
            entries = self.stt_entries()[u["stt_from"]:]
            reqs = [e for e in self.events[u["ev_from"]:] if e["type"] == "stt_req"]
            for e in entries:
                if e.get("_used"):
                    continue
                e["_used"] = True
                u["stt"] = {k: e["data"].get(k) for k in ("text", "clip_id", "dropped", "drop_reason", "ms", "kind", "mode", "unsure", "clip_ms", "peak_db", "floor_db")}
                u["stt"]["log_index"] = self.log.index(e)
                return u
            if not reqs and now_ms() > u["end"] + 7000 and self.snap.get("listening") and not self.snap.get("transcribing"):
                u["vad_miss"] = True
                self.notes.append(f"no transcription request within 7 s of utterance {u['i']} ({u['text'][:40]!r}): "
                                  "the VAD missed it or was still capturing")
                return u
            if self.done() or time.time() > t_end:
                u["unprocessed"] = True
                return u
            time.sleep(0.1)

    def speak_turn(self, text, kind, voice=None, speed=None, intent="", delay=True) -> dict:
        if delay:
            self.human_delay()
        if self.done():
            return {"skipped": True}
        u = self.say(text, kind, voice, speed, intent)
        self.wait_processed(u)
        # A person who hears nothing back (no beep, no voice) waits a moment before trying again.
        if (u.get("stt") or {}).get("dropped") or u.get("vad_miss"):
            self.idle(3000)
            if not [e for e in self.events[u["ev_from"]:] if e["type"] in ("app_play", "app_beep") and e.get("kind") != "tick" and e["t"] > u["end"]]:
                u["no_feedback"] = True
        return u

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
        voice = voice or self.voice
        from common import PHRASES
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
                if (s.get("practice") or {}).get("step") == "name":
                    self.speak_turn(st["name"], "practice", intent="name")
                else:
                    if cmd_tries:
                        self.retries += 1
                    self.speak_turn(cmd_texts[min(cmd_tries, len(cmd_texts) - 1)], "command", intent="practice_command")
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
        text = st["text"]
        res = {"do": "answer", "text": text, "ok": False, "attempts": 0, "galat": 0, "forced": st.get("reply")}
        mine: list[dict] = []
        lines0 = len(self.snap.get("lines") or [])
        forced_done = False
        silence_done = False
        think_done = False
        reply_tries = 0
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
                if st.get("think_ms") and not think_done:
                    think_done = True
                    t0 = now_ms()
                    self.idle(st["think_ms"])
                    res["think"] = {"ms": st["think_ms"], "app_spoke": [e["text"] for e in self.app_speech(t0)]}
                if res["attempts"]:
                    self.retries += 1
                u = self.speak_turn(text, "answer", speed=st.get("speed"), voice=st.get("voice"), intent="answer",
                                    delay=not (st.get("think_ms") and res["attempts"] == 0))
                res["attempts"] += 1
                mine.append(u)
                reply_tries = 0
            elif state == "CONFIRMING":
                p = s.get("pending") or {}
                if not self.my_clip(p.get("clipId"), mine):
                    self.react_unwanted(s, "read-back of something she did not say")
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
                good = tn.wer_folded(text, p.get("text") or "") <= ACCEPT_WER
                if not good:
                    res["galat"] += 1
                self.reply(good, why="read-back" if good else "misheard")
                reply_tries += 1
            elif state == "CONFIRM_ACTION":
                a = s.get("action") or {}
                p = s.get("pending") or {}
                if a.get("kind") == "write_unsure":
                    self.reply(True, why="write it marked unsure")       # after 3 galat: keep it, marked
                    res["wrote_unsure"] = True
                elif a.get("kind") == "write_unknown" and self.my_clip(p.get("clipId"), mine) \
                        and tn.wer_folded(text, p.get("text") or "") <= ACCEPT_WER:
                    self.reply(True, why="answer heard as a Kalam command")
                else:
                    self.react_unwanted(s, f"unwanted question {a.get('kind')}")
            elif state == "PRACTICE":
                self.react_unwanted(s, "practice during an answer")
        res["heard"] = [(u.get("stt") or {}).get("text") for u in mine]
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
            if res["issued"] and expect not in ("delete", "finish", "unknown") and state == "LISTENING":
                res["ok"] = True
                break
            if res.get("confirmed") and state == "LISTENING":
                res["ok"] = True
                break
            if state == "LISTENING":
                if res["tries"] >= len(texts):
                    break
                alt = texts[res["tries"]]
                if res["tries"]:
                    self.retries += 1
                u = self.speak_turn(alt["text"], "command", voice=alt.get("voice"), intent="command:" + expect)
                res["tries"] += 1
                mine.append(u)
                res["heard"].append((u.get("stt") or {}).get("text"))
                cmds = [e["data"].get("cmd") for e in self.new_log(u["log_from"], "command")]
                unknown = [e for e in self.new_log(u["log_from"], "heard") if e["data"].get("kind") == "unknown_command"]
                if expect == "unknown":
                    res["issued"] = bool(unknown)
                elif expect in cmds:
                    res["issued"] = True
                if res["issued"] and issued_at is None:
                    issued_at = u["end"]
                res.setdefault("parsed", []).append(cmds[-1] if cmds else ("unknown" if unknown else None))
            elif state == "CONFIRM_ACTION":
                a = s.get("action") or {}
                want = {"delete": "delete", "finish": "finish", "unknown": "write_unknown"}.get(expect)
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
            saved = [e for e in self.new_log(log_from, "line_saved") if e["data"].get("via") == "unknown_command"]
            res["written"] = bool(saved)
            res["ok"] = res["ok"] and (res["written"] == (confirm == "yes"))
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
        if kind == "wait_warning":
            self.wait_ready(30)
        return res

    def step_room(self, st: dict) -> dict:
        set_room(self.page, st.get("noise"), None)
        self.idle(1500)
        return {"do": "room", "ok": True, "noise": st.get("noise")}

    def run_steps(self) -> None:
        for st in self.sc.get("steps", []):
            if self.done() and st["do"] != "room":
                self.steps.append({"do": st["do"], "ok": False, "skipped": "exam already finished"})
                continue
            fn = {"practice": self.step_practice, "answer": self.step_answer, "command": self.step_command,
                  "finish": self.step_command, "wait_warning": self.step_wait, "wait_finish": self.step_wait,
                  "room": self.step_room}[st["do"]]
            t0 = time.time()
            r = fn(st)
            r["secs"] = round(time.time() - t0, 1)
            r["optional"] = bool(st.get("optional"))
            self.steps.append(r)


# ---------------------------------------------------------------------------------------------
def set_room(page, noise, echo):
    if noise:
        page.evaluate("([u, g]) => window.__student.noise(u, g)", [f"/__e2e__/noise/{noise['bed']}.wav", -float(noise["snr_db"])])
    elif noise is None:
        page.evaluate("() => window.__student.noise(null)")
    if echo:
        page.evaluate("([g, d]) => window.__student.echo(g, d)", [echo.get("echo_db"), echo.get("echo_delay_ms", 50)])


def fill_setup(page, setup: dict):
    page.fill("#student", setup.get("student", "Student"))
    page.select_option("#paper", setup["paper"])
    page.fill("#minutes", str(setup.get("minutes", 30)))
    page.fill("#extra", str(setup.get("extra", 0)))
    page.select_option("#lang", setup.get("lang", "hi"))


def invigilator_end(page, stu: Student | None, why: str):
    """Esc + End exam: only used when the voice flow could not finish (marks the run)."""
    if stu:
        stu.interventions.append(why)
    try:
        page.keyboard.press("Escape")
        page.wait_for_selector("#end-btn", state="visible", timeout=5000)
        page.click("#end-btn")
    except Exception:
        try:
            page.evaluate("() => { const b = document.getElementById('end-btn'); b && b.click(); }")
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
        t_end = time.time() + 12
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
def compute_metrics(stu: Student, sheet: dict) -> dict:
    ev, log, utts = stu.events, stu.log, stu.utts
    m: dict = {}
    # map stt log entries -> utterances
    by_clip = {}
    for u in utts:
        c = (u.get("stt") or {}).get("clip_id")
        if c:
            by_clip[c] = u
    used = {(u.get("stt") or {}).get("log_index") for u in utts if u.get("stt")}
    stt_all = [(i, e) for i, e in enumerate(log) if e.get("type") == "stt"]
    resps = [e for e in ev if e["type"] == "stt_resp" and e.get("status") == 200]
    # results that arrived after the student stopped waiting (deadline): pair by request time
    for k, (i, e) in enumerate(stt_all):
        if i in used:
            continue
        req_t = (resps[k]["t"] - (resps[k].get("rt") or 0)) if k < len(resps) else e.get("_seen", 0) - 2000
        u = next((u for u in utts if not u.get("stt") and u["start"] <= req_t <= u["end"] + 10000), None)
        if u:
            u["stt"] = {kk: e["data"].get(kk) for kk in ("text", "clip_id", "dropped", "drop_reason", "ms", "kind", "mode", "unsure", "clip_ms")}
            u["stt"].update(log_index=i, late=True)
            used.add(i)
            if u["stt"].get("clip_id"):
                by_clip[u["stt"]["clip_id"]] = u
    phantoms = [e["data"] for i, e in stt_all if i not in used]
    m["phantom_utterances"] = [{"text": p.get("text"), "dropped": p.get("dropped"), "reason": p.get("drop_reason"),
                                "clip_ms": p.get("clip_ms"), "peak_db": p.get("peak_db")} for p in phantoms]
    m["dropped_student_utterances"] = [{"said": u["text"], "reason": u["stt"].get("drop_reason")} for u in utts
                                       if u.get("stt") and u["stt"].get("dropped")]
    m["vad_misses"] = [u["text"] for u in utts if u.get("vad_miss")]
    m["max_clips"] = [e["data"].get("text") or "(dropped)" for _, e in stt_all if e["data"].get("end") == "max"]
    # app speech (TTS) with times
    plays = [e for e in ev if e["type"] == "app_play" and e.get("text")]
    m["app_speech"] = {"count": len(plays), "seconds": round(sum((e.get("dur") or 0) for e in plays) / 1000, 1)}
    # echo hits: anything the ear heard that is the app's own prompt. Each stt log entry is
    # paired (in order) with the fetch hook's 200 answers, so we know when its audio was sent;
    # only prompts spoken BEFORE that can have leaked into it (its own read-back comes after).
    saved_clips = {l.get("clip_id") for l in (sheet.get("server_lines") or stu.snap.get("lines") or [])}
    hits = []
    for k, (i, e) in enumerate(stt_all):
        d = e["data"]
        text = d.get("text") or ""
        if not text or len(tn.tokens(text)) < 2:
            continue
        sent = (resps[k]["t"] - (resps[k].get("rt") or 0)) if k < len(resps) else e.get("_seen", 0) - 2000
        src = next((u for u in utts if (u.get("stt") or {}).get("log_index") == i), None)
        before = src["start"] if src else sent
        recent = [p["text"] for p in plays if before - 45000 <= p["t"] < before]
        if not recent:
            continue
        psim = max(tn.partial_similarity(text, p) for p in recent)
        ssim = tn.similarity(text, src["text"]) if src else 0.0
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
                           "unsure": l.get("unsure"), "all_unsure": l.get("all_unsure")})
    raw_counts = [tn.compare(u["text"], (u.get("stt") or {}).get("text") or "") for u in utts if u["kind"] == "answer" and u.get("stt")]
    m["wer_saved"] = tn.rates(saved_counts)
    m["wer_raw_answers"] = tn.rates(raw_counts)
    m["saved_lines"] = saved_rows
    # recognition of replies and commands (did the ear+parser get what she meant)
    rep = [u for u in utts if u["kind"] == "reply" and u.get("stt")]
    m["replies"] = {"said": len(rep), "heard_as_said": sum(1 for u in rep if _reply_ok(u, log))}
    m["commands_heard"] = [{"said": u["text"], "heard": (u.get("stt") or {}).get("text"), "dropped": (u.get("stt") or {}).get("dropped")}
                           for u in utts if u["kind"] == "command"]
    # turn latency: end of her answer -> start of the app's read-back
    lat, endp, sttms = [], [], []
    for k, u in enumerate(utts):
        if u["kind"] not in ("answer", "practice") or not u.get("stt") or u["stt"].get("dropped"):
            continue
        nxt = utts[k + 1]["start"] if k + 1 < len(utts) else 10 ** 15
        p = next((e for e in plays if u["end"] < e["t"] < nxt), None)
        req = next((e for e in ev if e["type"] == "stt_req" and e["t"] > u["start"]), None)
        if p:
            lat.append(p["t"] - u["end"])
        if req:
            endp.append(req["t"] - u["end"])
        if u["stt"].get("ms") is not None:
            sttms.append(u["stt"]["ms"])
    med = lambda xs: int(statistics.median(xs)) if xs else None
    m["turn_latency_ms"] = {"median": med(lat), "max": max(lat) if lat else None, "n": len(lat),
                            "endpoint_median": med(endp), "server_stt_median": med(sttms)}
    rlat = []
    for k, u in enumerate(utts):
        if u["kind"] == "reply" and u.get("stt") and not u["stt"].get("dropped"):
            nxt = utts[k + 1]["start"] if k + 1 < len(utts) else 10 ** 15
            b = next((e for e in ev if e["type"] in ("app_beep", "app_play") and e.get("kind") != "tick" and u["end"] < e["t"] < nxt), None)
            if b:
                rlat.append(b["t"] - u["end"])
    m["reply_latency_ms"] = {"median": med(rlat), "n": len(rlat)}
    m["prompts"] = {
        "ask_reply": sum(1 for p in plays if re.search(r"सही है या गलत\?|Is it right\? Say yes or no", p["text"])),
        "confirm_first": sum(1 for p in plays if re.search(r"पहले बताइए|First tell me", p["text"])),
        "gave_up": sum(1 for p in plays if re.search(r"यह लाइन नहीं लिखी|I did not write this line", p["text"])),
        "offer_unsure": sum(1 for p in plays if re.search(r"शायद मार्क|marked as unsure", p["text"])),
        "unknown_command": sum(1 for p in plays if re.search(r"मैंने सुना|I heard:", p["text"])),
    }
    beeps = [e for e in ev if e["type"] == "app_beep"]
    m["beeps"] = {k: sum(1 for b in beeps if b.get("kind") == k) for k in ("listen", "saved", "error", "tick")}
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


# ---------------------------------------------------------------------------------------------
def run_logic_only(page, sc: dict, out: Path, base: str) -> dict:
    """LOGIC-ONLY scenario: text events through kalamDebug.utter (no audio, no ear)."""
    res = {"steps": [], "notes": ["LOGIC-ONLY: uses kalamDebug.utter (a debug hook), not a voice test"]}
    t_end = time.time() + STEP_DEADLINE_S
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


# ---------------------------------------------------------------------------------------------
def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--out", required=True)
    ap.add_argument("--base", default=BASE_URL)
    ap.add_argument("--headed", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    args = ap.parse_args()

    sc = json.loads(Path(args.scenario).read_text("utf-8"))
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    manifest = json.loads(MANIFEST.read_text("utf-8"))
    seed = args.seed if args.seed is not None else sum(map(ord, sc["id"]))
    result = {"id": sc["id"], "title": sc.get("title"), "logic_only": bool(sc.get("logic_only")), "seed": seed,
              "started": time.strftime("%Y-%m-%d %H:%M:%S"), "error": None, "finished_unaided": False}
    console: list[dict] = []
    page_errors: list[str] = []
    stu: Student | None = None
    profile = Path(tempfile.mkdtemp(prefix="kalam-e2e-"))
    t0 = time.time()
    from playwright.sync_api import sync_playwright
    try:
        with sync_playwright() as p:
            ctx = p.chromium.launch_persistent_context(
                str(profile), channel="chrome", headless=not args.headed,
                args=["--autoplay-policy=no-user-gesture-required", "--mute-audio",
                      "--disable-background-timer-throttling", "--disable-renderer-backgrounding",
                      "--disable-backgrounding-occluded-windows", "--no-first-run", "--no-default-browser-check"],
                permissions=["microphone"], viewport={"width": 1280, "height": 900}, locale="en-IN")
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

            params = sc.get("url_params", "debug=1")
            page.goto(f"{args.base}/?{params}")
            page.wait_for_function("() => window.kalamDebug && window.__student && document.querySelectorAll('#paper option').length > 1", timeout=30000)
            # wait for the ear to be ready (the invigilator would wait for the green pill)
            t_h = time.time()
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
            stu.poll()
            result["sheet"] = sheet
            result["session_id"] = sid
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
            result["metrics"] = compute_metrics(stu, sheet) if not sc.get("logic_only") else {}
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
    result["passed"], result["fail_reasons"] = verdict(sc, result)
    # trace for debugging
    if stu:
        trace = {"utterances": stu.utts, "events": stu.events, "log": [{k: v for k, v in e.items() if k != "_used"} for e in stu.log]}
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
    if r.get("page_errors"):
        why.append(f"{len(r['page_errors'])} uncaught page error(s)")
    if r.get("logic"):
        bad = [s for s in r["logic"]["steps"] if not s["ok"]]
        if bad:
            why.append(f"logic script stuck at {bad[0]['say']!r} (state {bad[0]['state']}, expected {bad[0]['expect_state']})")
    return (not why), why


if __name__ == "__main__":
    sys.exit(main())
