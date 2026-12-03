"""Write eval/e2e_report.md and eval/e2e_report.json from a run (also callable alone):

    python tests/e2e/report.py eval/e2e/<run>
    python tests/e2e/report.py eval/e2e/<run>_a_ eval/e2e/<run>_b_ ...   # merge the runs of run_parallel.sh
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from common import EVAL_DIR, ROOT  # noqa: E402

METHOD = """\
**Student.** Two female Piper voices that the app never uses: `hi_IN-priyamvada-medium` (Hindi) and
`en_US-lessac-medium` (English), from rhasspy/piper-voices, SHA-256 pinned (`tests/e2e/fetch_voices.py`).
Every utterance is a 16 kHz mono WAV with active speech at -20 dBFS RMS (`tests/e2e/make_clips.py`).
Speed variants use Piper's length_scale. Noise beds (60 s, -20 dBFS RMS): pink noise (1/f, FFT-shaped)
and babble (8 overlapping talkers saying unrelated Hindi and English sentences); `mix` = both at equal
power. In the browser the bed loops under the voice at gain -SNR dB, from before Start, so the app
calibrates in the noisy room.

**Microphone.** `tests/e2e/fake_mic.js` replaces `navigator.mediaDevices.getUserMedia` (Playwright init
script) with a track from a MediaStreamAudioDestinationNode the harness feeds. Everything after that is
the app's real pipeline: AudioWorklet resampler, energy VAD with calibrated floor, echo gate, key-mode
sentence buffer and segment checks, WAV upload, server faster-whisper. The room echo: every app node
connected to an AudioContext destination is tapped and fed back into the mic after 50 ms at -10 dB (a
laptop speaker, no hardware echo cancellation: the fake track has none). Chrome runs headless
(`channel="chrome"`, fresh temporary profile, mic permission granted,
`--autoplay-policy=no-user-gesture-required`, `--mute-audio`).

**Turn ending (setup option).** *Key mode* (the app's default, `docs/ONE_KEY_SPEC.md`): after her
answer or Kalam command she waits 0.3-0.9 s, then HOLDS Space for 1.2 s (the app's threshold is 1.0 s);
a TAP is 150 ms. These are real key events (Playwright `keyboard.down("Space")` / `keyboard.up`, no
repeat), sent only when the app is not talking, beeping or transcribing (a press while Kalam talks
only interrupts it). She checks the app's log for `turn_sent` / `think_paused` / `think_resumed`; a hold
that did nothing is retried (at most 3 times) and reported. A tap takes effect about 0.4 s after its
release (the app's double-tap window, `docs/ONE_KEY_V2.md`). A *double tap* is two 120 ms presses
150 ms apart: while answering it must log `turn_review` and speak the lines saved for the question,
progress, time left and "tap Space to go on", leave her think-paused (never two single taps), and a tap
must go on into the same sentence; while confirming it must speak the read-back again with the line
still pending. A step that *forgets to send* presses nothing after her last word: the app must remind
her exactly once (expected 7-10 s after her last word), say "भेज रहा हूँ" (14-18 s), send it itself
(`turn_auto_sent`, `turn_sent via auto`) with the clip cut at her speech (not holding the 15 s wait),
then read it back as usual. Replies ("sahi hai", "galat") and the practice
round end on quiet by themselves. A *hands-free* scenario never presses a key: "कलम, रुको" pauses,
"कलम, सुनो" resumes, "कलम, लिखो" sends, each said after 1.2 s of quiet (the app cuts speech into segments
at 800 ms) and rephrased if it did not take effect within 5 s ("कलम, चलो", "कलम, भेजो"); she then keeps
using what worked. *Automatic mode*: the old flow, 1.5 s of quiet ends every sentence, no key at all.
`kalamDebug.key/utter/inject` are used only in the scenario labelled LOGIC-ONLY.

**Policy.** The student reads `window.kalamDebug.state()` (read only) and the `#debug` panel's `mic=`
flag and speaks only when the app listens with the mic open, after a 0.5-2 s human delay (seeded).
She says "sahi hai" when the read-back is within folded WER 0.25, or folded CER 0.15 (she hears it, so
"इसमें" / "इस में" sound alike), of what she said, otherwise "galat" and says the sentence again (after the
third galat she accepts "write it marked unsure"). A read-back that contains one of her spoken turn
commands gets a "galat". A command the app writes as an answer, or a Kalam question she did not ask
for, gets a "galat"/"nahi", then she rephrases (each command step lists 1-3 phrasings). If the app does
not understand her reply it asks again and she uses her second phrasing ("गलत है" -> "नहीं, गलत है").
If nothing at all comes back (dropped clip) she waits 3 s, then repeats. The only clicks are the
invigilator's (setup form, Start). If the exam cannot end by voice, the harness ends it like an
invigilator (Esc, End exam) to get the sheet; such a run is NOT "finished unaided".

**Think-pause checks** (`i_key_think_pause`, `j_voice_controls`). From the end of "रुक गया। सोचिए।" to
her resume press, every 200 ms: the sentence must stay think-paused, the app must not speak, beep or
log a reminder / warning / reply / command, and the exam clock (`remainingMs`) must fall by the wall
time (+-1.5 s) with the timer running. The sent clip must be shorter than the pause (the pause is not
recorded) and exactly one saved line on that question must contain every part (folded partial
similarity >= 0.6 per part).

**WER.** `wer_folded` (headline): both texts transliterated to loose Latin (Devanagari -> Hunterian-style,
final schwa dropped), folded (kh->k, th->t, ph/f->f, aa->a, ee->i, oo->u, c/q->k, w->v, z->j, y->i,
doubled letters), then words match when equal or, for 4+ letters, within an edit distance of a quarter
of the longer word. So "Photosynthesis" = "फोटोसिंथेसिस" and पढ़/पड़ spelling variants are not errors.
`wer_strict`: same script, light normalisation only (case, punctuation, danda, nukta, chandrabindu).
`cer_folded`: character error rate of the folded text without spaces. Saved WER = saved lines vs the
sentence she said for that clip (lines matched by clip id; a key-mode sentence said in parts counts
as one sentence). Raw WER = the ear's first transcript of every answer attempt.

**Latency.** Turn latency = the moment her sentence ended -> first sample of the app's read-back
(AudioBufferSourceNode.start of the TTS buffer, hooked in the page). Key mode: from the "sent" chime
(her hold reaching the threshold), so it is upload + Whisper ("server STT") + TTS; "her last word ->
read-back" adds her pause and the hold. Automatic mode: from the end of her speech, so it includes the
VAD's 1.5 s end-of-speech wait ("endpoint"). Reply latency = end of her reply -> the next earcon or speech.

**Echo hits.** A transcript (2+ words) that matches (folded partial similarity >= 0.7) a prompt the app
spoke in the 45 s before her utterance (for a key-mode sentence: up to its send), or before the request
for a clip she never said, and is not what she said.
"""

LIMITS = """\
- The student is synthetic (Piper TTS). Whisper hears clean TTS differently from a real voice, often
  worse on short Hindi words ("गलत" alone was heard as "बलत"/"तर्फ"/"गरत"). Numbers are for regression
  and for finding app bugs, not a claim about real students.
- The English-paper Hinglish commands are said by the Hindi voice (an Indian accent saying Hindi
  words); one student, two TTS voices.
- No real acoustics: the echo is a delayed, attenuated copy of the app's output; noise is mixed digitally;
  no AGC/noise-suppression/echo-cancellation (the fake track bypasses Chrome's audio processing).
- Chrome runs headless and muted; audio timing comes from Web Audio events, not a loudspeaker.
- Space presses are synthetic key events (Chrome DevTools protocol) to the page, timed in Python
  (+-20 ms); there is no physical keyboard, key bounce or a student fumbling for the key. The on-screen
  button (pointer timing) is not exercised.
- The student judges read-backs from the app's text state (what the app will say), not by listening.
- One STT server is shared; scenarios run one after another. Another builder rebuilding the container
  mid-run makes a scenario fail with a connection error (it is retried once).
"""



def same_words(said: str, heard: str) -> bool:
    """Word for word (driver.same_words: spacing, punctuation and same-sounding spellings aside)."""
    from driver import same_words as sw
    return sw(said, heard or "")


def line_exact(line: dict) -> bool:
    """Is this saved line word for word what she said? Older results have no "exact" field, and
    their wer_folded == 0 is fuzzy (it passed "विवाहित" for "वैवाहिक"), so recompute those."""
    if "exact" in line:
        return bool(line["exact"])
    return same_words(line.get("said") or "", line.get("saved") or "")

def pct(x):
    return "-" if x is None else f"{x * 100:.0f}%"


def ms(x):
    return "-" if x is None else f"{x / 1000:.1f} s"


def esc(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


def frac(d: dict | None, a: str, b: str) -> str:
    d = d or {}
    return f"{d.get(a, 0)}/{d.get(b, 0)}" if d.get(b) else "-"


def write(run_dir: Path, results: list[dict], bench: dict | None, env: dict) -> tuple[Path, Path]:
    run_dir = Path(run_dir)
    rel = run_dir.relative_to(EVAL_DIR).as_posix()
    voice_results = [r for r in results if not r.get("logic_only")]
    n_pass = sum(1 for r in results if r.get("passed"))
    n_unaided = sum(1 for r in voice_results if r.get("finished_unaided"))
    h = env.get("health") or {}
    L = []
    L.append("# Apni Kalam: virtual student, end-to-end report\n")
    L.append(f"Run `{env.get('run', run_dir.name)}`, {time.strftime('%Y-%m-%d %H:%M')} (local time), {env.get('total_secs', '?')} s in all. "
             f"App: `{env.get('git', '?')}`{' + uncommitted changes in server/ or web/' if env.get('git_dirty') else ''}; "
             f"container `{env.get('container', '?')}`; ear `{(h.get('asr') or {}).get('model')}`, voices `{(h.get('tts') or {}).get('voices')}`.\n")
    L.append("Re-run unattended: `python tests/e2e/run_all.py` (one scenario: `--only c_`; rebuild the app first: `--build`). "
             f"Screenshots, traces and per-scenario JSON: `eval/{env.get('screens_rel') or rel}/<scenario>/`.\n")
    n_key = sum(1 for r in voice_results if r.get("turn_mode") == "key")
    L.append(f"**{n_pass}/{len(results)} scenarios passed. {n_unaided}/{len(voice_results)} voice scenarios finished unaided** "
             f"(only speech and the student's own Space key after Start; {n_key} in key mode, "
             f"{len(voice_results) - n_key} in automatic mode).\n")
    L.append("## Summary\n")
    L.append("| Scenario | Mode | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Replies understood | Commands understood | "
             "Turn controls (voice) | Echo hits | Turn latency (median) | Retries | Time |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        m = r.get("metrics") or {}
        ws, wr = m.get("wer_saved") or {}, m.get("wer_raw_answers") or {}
        lat = (m.get("turn_latency_ms") or {}).get("median")
        mode = "logic" if r.get("logic_only") else (r.get("turn_mode") or "?") + (" (hands-free)" if r.get("hands_free") else "")
        L.append(f"| `{r['id']}` | {mode} | {'yes' if r.get('passed') else '**no**'} | {'yes' if r.get('finished_unaided') else '**no**'} | "
                 f"{pct(ws.get('wer_folded'))} / {pct(ws.get('wer_strict'))} | {pct(wr.get('wer_folded'))} | "
                 f"{frac(m.get('replies'), 'heard_as_said', 'said')} | {frac(m.get('commands'), 'understood', 'said')} | "
                 f"{frac(m.get('turn_commands'), 'understood', 'said')} | "
                 f"{len(m.get('echo_hits') or []) if m else '-'} | {ms(lat)} | {r.get('retries', '-')} | {r.get('secs', '-')} s |")
    L.append("")
    L.append("Turn latency: key mode from the \"sent\" chime, automatic mode from the end of her speech (see Method). "
             "Commands understood = Kalam commands (incl. the practice one) the app parsed as the one she meant, per utterance.\n")
    maths = [r for r in results if (r.get("id") or "").startswith("r_maths")]
    for r in maths:
        ans = [s for s in r.get("steps") or [] if s.get("do") == "answer"]
        first = sum(1 for s in ans if (s.get("math_seen") or [None])[0] and not s.get("galat"))
        L.append(f"Maths paper (`{r['id']}`): the saved text keeps the model's digits (\"8\") where she said number words "
                 f"(\"आठ\"), and WER counts those as errors. What matters there is the notation, which the virtual student "
                 f"checks line by line: **{first} of {len(ans)} lines exactly right the first time**; the rest were rejected "
                 f"with \"galat\" and said again.\n")
    real = [r for r in results if (r.get("id") or "").startswith("s_real")]
    if real:
        ans = [s for r in real for s in r.get("steps") or [] if s.get("do") == "answer"]
        first = sum(1 for s in ans if (s.get("heard") or [None])[0] and same_words(s["text"], s["heard"][0]))
        lines = [l for r in real for l in ((r.get("metrics") or {}).get("saved_lines") or [])]
        exact = sum(1 for l in lines if line_exact(l))
        L.append(f"Real human voices (`{'`, `'.join(r['id'] for r in real)}`): every answer is a real person's recording from "
                 f"Google FLEURS hi_in (CC BY 4.0, men and women); replies and commands are synthetic. **{first} of {len(ans)} "
                 f"answers read back word for word the first time**; **{exact} of {len(lines)} saved word for word** "
                 f"(virtual student: {real[0].get('student_rule') or 'rule not recorded'}).\n")
    # Word for word, across every scenario but maths (whose digits-vs-words count as WER): "passed" is about the
    # exam running unaided, not about every word being right, so say how many saved lines are exact.
    allv = [l for r in results if not (r.get("id") or "").startswith("r_maths")
            for l in ((r.get("metrics") or {}).get("saved_lines") or [])]
    if allv:
        ex = sum(1 for l in allv if line_exact(l))
        L.append(f"**Saved lines exactly right, word for word: {ex} of {len(allv)} ({100 * ex // len(allv)}%)**, maths "
                 f"excluded. \"Passed\" means the exam ran unaided with the right lines under each question and an intact seal; "
                 f"it does not mean every word was right.\n")
    fails = [(r["id"], r.get("fail_reasons") or []) for r in results if not r.get("passed")]
    if fails:
        L.append("## Why scenarios failed\n")
        for i, why in fails:
            L.append(f"- `{i}`: " + "; ".join(esc(w) for w in why))
        L.append("")

    # automatic findings
    L.append("## Automatic findings (from all scenarios)\n")
    near, unreplied, echo, drops, wrong_cmd = [], [], [], [], []
    for r in voice_results:
        m = r.get("metrics") or {}
        for e in m.get("echo_hits") or []:
            echo.append((r["id"], e))
        for d in m.get("dropped_student_utterances") or []:
            drops.append((r["id"], d))
        for c in m.get("commands_heard") or []:
            if c.get("parsed") not in (None, "unknown", "answer", "dropped", c.get("expect")):
                wrong_cmd.append((r["id"], c))
        for st in r.get("steps") or []:
            if st.get("do") in ("command", "finish") and not st.get("ok"):
                near.append((r["id"], st.get("text"), st.get("heard"), st.get("parsed")))
        rep = (m.get("replies") or {})
        if rep.get("said"):
            unreplied.append((r["id"], rep.get("heard_as_said"), rep.get("said")))
    L.append(f"- Echo hits (the app transcribed its own voice): **{len(echo)}**" + ("" if not echo else ": " + "; ".join(f"`{i}` {esc(e.get('heard') or e.get('saved_line'))}" for i, e in echo)))
    tot_r = sum(b for _, _, b in unreplied)
    ok_r = sum(a for _, a, _ in unreplied)
    L.append(f"- Replies understood as meant (yes/no reached the machine as yes/no): **{ok_r}/{tot_r}**: " +
             ", ".join(f"`{i}` {a}/{b}" for i, a, b in unreplied))
    mis = {}
    for r in voice_results:
        for x in ((r.get("metrics") or {}).get("replies") or {}).get("misheard") or []:
            mis.setdefault((x["said"], x.get("heard") or "(dropped)"), []).append(r["id"])
    if mis:
        L.append("  - Misheard replies (said -> heard, times): " + "; ".join(f"\"{esc(a)}\" -> \"{esc(b)}\" x{len(v)}" for (a, b), v in sorted(mis.items(), key=lambda kv: -len(kv[1]))))
    tot_c = sum(((r.get("metrics") or {}).get("commands") or {}).get("said", 0) for r in voice_results)
    ok_c = sum(((r.get("metrics") or {}).get("commands") or {}).get("understood", 0) for r in voice_results)
    L.append(f"- Kalam commands understood as meant: **{ok_c}/{tot_c}** utterances.")
    if wrong_cmd:
        L.append("- Commands parsed as a DIFFERENT command than she said (the app did the wrong thing): " +
                 "; ".join(f"`{i}` \"{esc(c['said'])}\" heard \"{esc(c['heard'])}\" -> {c['parsed']} (meant {c['expect']})" for i, c in wrong_cmd))
    tc_all = [(r["id"], x) for r in voice_results for x in (((r.get("metrics") or {}).get("turn_commands") or {}).get("heard") or [])]
    if tc_all:
        ok_t = sum(1 for _, x in tc_all if x.get("ok"))
        L.append(f"- Spoken turn controls (Kalam ruko / suno / likho) that took effect: **{ok_t}/{len(tc_all)}**: " +
                 "; ".join(f"\"{esc(x['said'])}\" heard {esc(x.get('heard'))} {'ok' if x.get('ok') else 'NOT understood'}" for _, x in tc_all))
    keys_bad = [(r["id"], k) for r in voice_results for k in (((r.get("metrics") or {}).get("keys") or {}).get("no_effect") or [])]
    holds = sum(((r.get("metrics") or {}).get("keys") or {}).get("holds", 0) for r in voice_results)
    taps = sum(((r.get("metrics") or {}).get("keys") or {}).get("taps", 0) for r in voice_results)
    L.append(f"- Space presses: {holds} holds, {taps} taps; presses that did nothing: **{len(keys_bad)}**" +
             ("" if not keys_bad else ": " + "; ".join(f"`{i}` {k['kind']} ({esc(k.get('why'))}, state {k.get('state')}, registered {k.get('registered')})" for i, k in keys_bad)))
    nr = [(r["id"], t) for r in voice_results for t in ((r.get("metrics") or {}).get("vad_misses") or [])]
    if nr:
        L.append("- No transcription request within 7 s after she spoke (VAD missed her, or was still capturing a long clip): " +
                 "; ".join(f"`{i}` \"{esc(t)}\"" for i, t in nr))
    long_clips = [(r["id"], p) for r in voice_results for p in ((r.get("metrics") or {}).get("max_clips") or [])]
    if long_clips:
        L.append("- Clips that ran to the VAD's 30 s cap (end of speech never detected): " +
                 "; ".join(f"`{i}` heard \"{esc(p)}\"" for i, p in long_clips))
    sil = [(r["id"], t) for r in voice_results for t in ((r.get("metrics") or {}).get("silent_command_checks") or [])]
    if sil:
        L.append("- Key-mode command checks of audio she never said (noise or echo): " + "; ".join(f"`{i}` \"{esc(t)}\"" for i, t in sil))
    if drops:
        L.append("- Student utterances dropped by the server filters: " + "; ".join(f"`{i}` \"{esc(d['said'])}\" ({d['reason']})" for i, d in drops))
    nf = [(r["id"], u) for r in voice_results for u in (r.get("no_feedback_utts") or [])]
    if nf:
        L.append("- Utterances that got no sound back at all (no beep, no voice) within 3 s: " + "; ".join(f"`{i}` \"{esc(u)}\"" for i, u in nf))
    if near:
        L.append("- Commands that never worked in their scenario (said / heard / parsed):")
        for i, t, hd, pa in near:
            L.append(f"  - `{i}` \"{esc(t)}\": heard {esc(hd)}, parsed {esc(pa)}")
    if bench:
        miss = [b for b in bench["rows"] if b.get("near_wake_missed")]
        if miss:
            L.append("- First word one edit away from कलम/kalam that `isWakeWord` rejected (bench): " +
                     ", ".join(f"\"{esc(b['heard'])}\"" for b in miss[:12]))
    L.append("")

    # one-key turns
    keyed = [r for r in voice_results if r.get("turn_mode") == "key"]
    if keyed:
        L.append("## One-key turns (key mode)\n")
        L.append("| Scenario | Holds / taps / double taps | Sent by key / voice / auto | Think-pauses (key / voice) | Reviews (answer / read-back) | "
                 "'Hold Space to send' reminders | Tap acts after release | Send -> read-back | Her last word -> read-back |")
        L.append("|---|---|---|---|---|---|---|---|---|")
        for r in keyed:
            m = r.get("metrics") or {}
            k, te, tl = m.get("keys") or {}, m.get("turn_events") or {}, m.get("turn_latency_ms") or {}
            L.append(f"| `{r['id']}` | {k.get('holds', 0)} / {k.get('taps', 0)} / {k.get('doubles', 0)} | "
                     f"{te.get('turn_sent/key', 0)} / {te.get('turn_sent/voice', 0)} / {te.get('turn_sent/auto', 0)} | "
                     f"{te.get('think_paused/key', 0)} / {te.get('think_paused/voice', 0)} | {te.get('turn_review/answer', 0)} / {te.get('turn_review/readback', 0)} | "
                     f"{te.get('turn_reminder/silence', 0) + te.get('turn_reminder/full', 0)} | {ms(k.get('tap_acted_after_ms_median'))} | "
                     f"{ms(tl.get('median'))} | {ms(tl.get('speech_to_readback_median'))} |")
        L.append("")
        for r in keyed:
            for st in r.get("steps") or []:
                for p in st.get("pauses") or []:
                    if p.get("review"):
                        rv = p["review"]
                        L.append(f"- `{r['id']}` double tap while answering (presses {rv.get('presses_ms')} ms, gap {rv.get('gap_ms')} ms): logged {esc(rv.get('logged'))}; "
                                 f"app said {esc(rv.get('app_said'))}; saved lines {esc(rv.get('saved_lines'))} found at similarity {rv.get('line_similarity')}; "
                                 f"progress {rv.get('has_progress')}, time {rv.get('has_time')}, go-on {rv.get('has_go_on')}; still paused {rv.get('paused_after')}; "
                                 f"taken as taps {esc(rv.get('taps_seen'))}.")
                    L.append(f"- `{r['id']}` think-pause ({p.get('via')}): {p.get('quiet_ms')} ms quiet; paused {'ok' if p.get('pause_ok') else 'FAILED'}, "
                             f"resumed {'ok' if p.get('resume_ok') else 'FAILED'}; stayed paused {p.get('stayed_paused')}; app spoke {esc(p.get('app_spoke'))}; "
                             f"app log {esc(p.get('app_log'))}; clock moved {p.get('clock_ms')} ms ({'running' if p.get('clock_running') else 'NOT running'}); "
                             f"command checks heard {esc(p.get('command_checks'))}.")
                if st.get("before_send"):
                    b = st["before_send"]
                    L.append(f"- `{r['id']}` waited {b['ms']} ms before sending: app said {esc(b['app_spoke'])}; reminders {len(b['reminders'])}; "
                             f"sent by itself: {b['sent_by_itself']}.")
                if st.get("confirm_double"):
                    c = st["confirm_double"]
                    L.append(f"- `{r['id']}` double tap while confirming (presses {c.get('presses_ms')} ms, gap {c.get('gap_ms')} ms): logged {esc(c.get('logged'))}; "
                             f"app said {esc(c.get('app_said'))}; read-back repeated {c.get('repeated')}; still pending {c.get('still_pending')}.")
                if st.get("forgot"):
                    f = st["forgot"]
                    said = "; ".join(f"\"{esc(x['text'])}\" at +{x['after_ms'] / 1000:.1f} s" for x in f.get("app_said") or [])
                    L.append(f"- `{r['id']}` forgot to send ({f.get('speech_ms')} ms of speech, then silence, no key): app said {said}; "
                             f"reminder at {ms(f.get('reminder_at_ms'))}, 'bhej raha hoon' at {ms(f.get('auto_say_at_ms'))}, sent chime at "
                             f"{ms(f.get('sent_chime_at_ms'))} (turn_sent via {f.get('sent_via')}, turn_auto_sent {esc(f.get('auto_sent_log'))}); "
                             f"sent clip {f.get('clip_ms')} ms (cut {f.get('cut_ms')} ms off the end); heard \"{esc(f.get('heard'))}\".")
            for pc in r.get("parts_check") or []:
                L.append(f"- `{r['id']}` answer in parts, question {pc['q']}: lines with every part {len(pc['lines_with_all_parts'])}, "
                         f"lines with any part {len(pc['lines_with_a_part'])} ({'ok' if pc['ok'] else 'NOT ok'}): {esc(pc['lines'])}")
        L.append("")

    # bench
    if bench:
        L.append("## Direct ear bench (clips POSTed straight to /api/stt, no browser)\n")
        L.append(f"{len(bench['rows'])} clips in {bench['secs']} s, each in the mode the app uses for it. Transcripts are run through the app's own "
                 "`parseReply` / `parseCommand` (`tests/e2e/parse_check.mjs`).\n")
        L.append("| Kind / lang / condition | n | WER folded | WER strict | CER folded | understood | dropped |")
        L.append("|---|---|---|---|---|---|---|")
        for k in sorted(bench["summary"]):
            g = bench["summary"][k]
            if "ref" in g:
                L.append(f"| {esc(k)} | {g['n']} | {pct(g['wer_folded'])} | {pct(g['wer_strict'])} | {pct(g['cer_folded'])} | - | {g['dropped']} |")
            else:
                L.append(f"| {esc(k)} | {g['n']} | - | - | - | {g['understood']}/{g['n']} | {g['dropped']} |")
        L.append("")
        bad = [b for b in bench["rows"] if b["kind"] in ("reply", "command", "turn_cmd") and not b.get("understood")]
        if bad:
            L.append("Replies and commands the app would not have understood:\n")
            L.append("| Said | Voice / lang | Mode | Heard | App parsed | Meant |")
            L.append("|---|---|---|---|---|---|")
            for b in bad:
                parsed = b.get("parsed_command") if b["kind"] in ("command", "turn_cmd") else b.get("parsed_reply")
                L.append(f"| {esc(b['text'])} | {b['voice']} / {b['lang']} | {b.get('mode', '')} | {esc(b['heard']) or '(dropped: ' + esc(b.get('drop_reason')) + ')'} | {esc(parsed)} | {esc(b['expect'])} |")
            L.append("")

    # per scenario
    L.append("## Scenarios in detail\n")
    for r in results:
        L.append(f"### `{r['id']}`: {esc(r.get('title'))}\n")
        L.append(f"Mode: {r.get('turn_mode')}{' (hands-free)' if r.get('hands_free') else ''} (app ran in {r.get('app_turn_mode')}). "
                 f"Passed: **{'yes' if r.get('passed') else 'no'}**. Finished unaided: **{'yes' if r.get('finished_unaided') else 'no'}**"
                 f" (finished by: {r.get('finished_reason')}). {r.get('secs')} s. "
                 f"Screens: [setup]({r.get('_run_rel', rel)}/{r['id']}/setup.png), [exam]({r.get('_run_rel', rel)}/{r['id']}/exam.png), "
                 f"[sheet]({r.get('_run_rel', rel)}/{r['id']}/sheet.png).\n")
        if r.get("error"):
            L.append(f"Error: `{esc(r['error'])}`\n")
        if r.get("interventions"):
            L.append(f"Invigilator intervention by the harness: {esc(r['interventions'])}\n")
        if r.get("logic"):
            L.append("Logic-only script: " + ", ".join(f"{'ok' if s['ok'] else 'STUCK'} `{esc(s['say'])}`" for s in r["logic"]["steps"]) + "\n")
        steps = r.get("steps") or []
        if steps:
            L.append("| Step | OK | Detail |")
            L.append("|---|---|---|")
            for st in steps:
                d = st.get("do")
                if d == "practice":
                    det = f"name heard \"{esc(st.get('name_heard'))}\"; practice command {st.get('command_recognized') or 'not recognised'} after {st.get('command_tries')} tries" + ("; skipped by the app" if st.get("skipped") else "")
                elif d == "answer":
                    det = f"said \"{esc(st.get('text'))}\"" + (f" in {len(st['parts'])} parts" if st.get("parts") else "") + \
                          f"; heard {esc(st.get('heard'))}; {st.get('attempts')} attempt(s), {st.get('galat')} galat" + \
                          (f"; sent by {esc(st.get('send_via'))}" if st.get("send_via") else "") + \
                          (f"; scripted reply {st['forced']}" if st.get("forced") else "") + \
                          (f"; thinking pause {st['think']['ms']} ms, app spoke: {esc(st['think']['app_spoke'])}" if st.get("think") else "") + \
                          (f"; silent {st['confirm_silence']['ms']} ms while confirming, app spoke: {esc(st['confirm_silence']['app_spoke'])}" if st.get("confirm_silence") else "") + \
                          (f"; waited {st['before_send']['ms']} ms to send, app spoke: {esc(st['before_send']['app_spoke'])}" if st.get("before_send") else "") + \
                          (f"; read-backs holding a turn command: {esc(st['turn_words_in_readback'])}" if st.get("turn_words_in_readback") else "") + \
                          ("; 'Kalam, likho' failed, sent with the key" if st.get("voice_send_failed") else "") + \
                          ("; written marked unsure" if st.get("wrote_unsure") else "")
                elif d in ("command", "finish"):
                    det = f"said \"{esc(st.get('text'))}\" (+alts); heard {esc(st.get('heard'))}; parsed {esc(st.get('parsed'))}" + \
                          (f"; app said {esc(st.get('app_said'))}" if st.get("app_said") else "") + \
                          (f"; deleted {esc(st.get('deleted'))}" if st.get("deleted") else "") + \
                          ("; 'Kalam, likho' failed, sent with the key" if st.get("voice_send_failed") else "")
                else:
                    det = esc({k: v for k, v in st.items() if k not in ("do", "ok", "secs", "optional")})
                L.append(f"| {d}{' (optional)' if st.get('optional') else ''} | {'yes' if st.get('ok') else '**no**'} | {det} |")
            L.append("")
        m = r.get("metrics") or {}
        if m.get("saved_lines"):
            L.append("Saved lines (what she said -> what the sheet shows):\n")
            for s in m["saved_lines"]:
                # word for word first: folded WER forgives near-spellings ("डाइवोक्साइड" for "डाइऑक्साइड"
                # showed 0%, 3 Dec), so it must never be the only verdict on a line
                L.append(f"- \"{esc(s['said'])}\" -> \"{esc(s['saved'])}\" ({'word for word' if line_exact(s) else '**not word for word**'}; folded WER {pct(s['wer_folded'])}{', unsure words ' + str(s['unsure']) if s.get('unsure') else ''}{', all marked unsure' if s.get('all_unsure') else ''})")
            L.append("")
        sh = r.get("sheet") or {}
        if sh.get("visible"):
            ck = sh.get("click") or {}
            L.append(f"Sheet: lines per question {sh.get('lines_per_q')} ({'ok' if sh.get('lines_per_q_ok') else 'NOT as expected'}); "
                     f"underlined lines {sh.get('unsure_lines')} ({'consistent' if sh.get('underline_ok') else 'MISMATCH ' + esc(sh.get('underline_mismatch'))}); "
                     f"SHA-256 head hash {'ok' if sh.get('hash_ok') else 'MISSING/DIFFERENT'} (`{(sh.get('hash_on_sheet') or '')[:16]}...`); "
                     f"chain check {sh.get('chain_ok')}; click-to-hear {'ok' if sh.get('click_ok') else ('n/a' if sh.get('click_ok') is None else 'FAILED')} {esc(ck.get('events'))}.\n")
        if m:
            tl, rl = m.get("turn_latency_ms") or {}, m.get("reply_latency_ms") or {}
            L.append(f"Latency: sentence end ({tl.get('from')}) -> read-back median {ms(tl.get('median'))} (max {ms(tl.get('max'))}, n={tl.get('n')}; "
                     f"her last word -> read-back {ms(tl.get('speech_to_readback_median'))}; to the STT request {ms(tl.get('endpoint_median'))}, "
                     f"server STT {ms(tl.get('server_stt_median'))}); reply -> next sound median {ms(rl.get('median'))}. "
                     f"App speech: {(m.get('app_speech') or {}).get('count')} clips, {(m.get('app_speech') or {}).get('seconds')} s. "
                     f"Prompts: {m.get('prompts')}. Earcons: {m.get('beeps')}. Turn events: {m.get('turn_events')}. "
                     f"Keys: {(m.get('keys') or {}).get('holds')} holds (median {(m.get('keys') or {}).get('hold_ms_median')} ms), "
                     f"{(m.get('keys') or {}).get('taps')} taps. Retries: {r.get('retries')}.\n")
            if m.get("phantom_utterances"):
                L.append(f"Heard while she was silent: {esc([p['text'] or ('(dropped: ' + str(p['reason']) + ')') for p in m['phantom_utterances']])}\n")
            if m.get("commands_heard"):
                L.append("Commands: " + "; ".join(f"\"{esc(c['said'])}\" -> \"{esc(c['heard'])}\" ({c.get('parsed')})" for c in m["commands_heard"]) + "\n")
            if r.get("voice_controls"):
                L.append("Voice turn controls: " + "; ".join(f"{v['cmd']}: said {esc(v['said'])}, heard {esc(v['heard'])}, {'ok' if v['ok'] else 'FAILED'}" for v in r["voice_controls"]) + "\n")
        if r.get("console_errors") or r.get("page_errors"):
            L.append(f"Console errors: {esc([c['text'][:160] for c in r.get('console_errors') or []][:6])}; page errors: {esc(r.get('page_errors'))}\n")
        if r.get("notes"):
            L.append(f"Notes: {esc(r['notes'])}\n")
    L.append("## Method\n")
    L.append(METHOD)
    L.append("## Limits of this harness\n")
    L.append(LIMITS)
    md = "\n".join(L)
    EVAL_DIR.mkdir(parents=True, exist_ok=True)
    md_path = EVAL_DIR / "e2e_report.md"
    js_path = EVAL_DIR / "e2e_report.json"
    md_path.write_text(md, "utf-8")
    payload = {"run": env.get("run", run_dir.name), "run_dir": str(run_dir.relative_to(ROOT).as_posix()), "env": env,
               "summary": {"scenarios": len(results), "passed": n_pass, "voice_scenarios": len(voice_results), "finished_unaided": n_unaided,
                           "key_mode_scenarios": n_key},
               "results": results, "bench": bench}
    js_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), "utf-8")
    (run_dir / "e2e_report.md").write_text(md, "utf-8")
    (run_dir / "e2e_report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), "utf-8")
    return md_path, js_path


if __name__ == "__main__":
    # One run directory, or several (run_parallel.sh writes one per scenario group): their results are
    # merged in scenario order and the report is written into the first directory, named after the
    # shared prefix ("gpu6" for gpu6_a_ ... gpu6_m_).
    dirs = [Path(a).resolve() for a in sys.argv[1:]]
    res = sorted(({**json.loads((d / "result.json").read_text("utf-8")), "_run_rel": rd.relative_to(EVAL_DIR).as_posix()}
                  for rd in dirs for d in sorted(rd.iterdir()) if (d / "result.json").is_file()), key=lambda r: r.get("id", ""))
    rd = dirs[0]
    load = lambda n: json.loads((rd / n).read_text("utf-8")) if (rd / n).is_file() else None
    name = os.path.commonprefix([d.name for d in dirs]).rstrip("_") if len(dirs) > 1 else rd.name
    env = {**(load("env.json") or {}), "run": name or rd.name}
    if len(dirs) > 1:   # the groups ran side by side: "in all" = their summed scenario time
        env["total_secs"] = round(sum(r.get("secs") or 0 for r in res))
        env["screens_rel"] = f"e2e/{name}_*"
    print(write(rd, res, load("bench.json"), env))
