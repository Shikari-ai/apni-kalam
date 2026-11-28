"""Write eval/e2e_report.md and eval/e2e_report.json from a run (also callable alone):

    python tests/e2e/report.py eval/e2e/<run>
"""
from __future__ import annotations

import json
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
the app's real pipeline: AudioWorklet resampler, energy VAD with calibrated floor, echo gate, WAV upload,
server faster-whisper. The room echo: every app node connected to an AudioContext destination is tapped
and fed back into the mic after 50 ms at -10 dB (a laptop speaker, no hardware echo cancellation: the
fake track has none). Chrome runs headless (`channel="chrome"`, fresh temporary profile, mic permission
granted, `--autoplay-policy=no-user-gesture-required`, `--mute-audio`).

**Policy.** The student reads `window.kalamDebug.state()` (read only) and the `#debug` panel's `mic=`
flag and speaks only when the app listens with the mic open, after a 0.5-2 s human delay (seeded).
She says "sahi hai" when the read-back is within folded WER 0.25 of what she said, otherwise
"galat" and says the sentence again (after the third galat she accepts "write it marked unsure").
A command the app writes as an answer, or a Kalam question she did not ask for, gets a "galat"/"nahi",
then she rephrases (each command step lists 1-3 phrasings). If the app does not understand her reply
it asks again and she uses her second phrasing ("गलत है" -> "नहीं, गलत है"). If nothing at all comes
back (dropped clip) she waits 3 s, then repeats. The only clicks are the invigilator's (setup form,
Start). If the exam cannot end by voice, the harness ends it like an invigilator (Esc, End exam) to get
the sheet; such a run is NOT "finished unaided". `kalamDebug.inject/utter` is used only in the
scenario labelled LOGIC-ONLY.

**WER.** `wer_folded` (headline): both texts transliterated to loose Latin (Devanagari -> Hunterian-style,
final schwa dropped), folded (kh->k, th->t, ph/f->f, aa->a, ee->i, oo->u, c/q->k, w->v, z->j, y->i,
doubled letters), then words match when equal or, for 4+ letters, within an edit distance of a quarter
of the longer word. So "Photosynthesis" = "फोटोसिंथेसिस" and पढ़/पड़ spelling variants are not errors.
`wer_strict`: same script, light normalisation only (case, punctuation, danda, nukta, chandrabindu).
`cer_folded`: character error rate of the folded text without spaces. Saved WER = saved lines vs the
sentence she said for that clip (lines matched by clip id). Raw WER = the ear's first transcript of
every answer attempt.

**Latency.** Turn latency = end of her answer clip -> first sample of the app's read-back
(AudioBufferSourceNode.start of the TTS buffer, hooked in the page). It includes the VAD's 1.5 s
end-of-speech wait ("endpoint"), the upload, Whisper ("server STT") and TTS. Reply latency = end of her
reply -> the next earcon or speech.

**Echo hits.** A transcript (2+ words) that matches (folded partial similarity >= 0.7) a prompt the app
spoke in the 45 s before her utterance (or before the request, for a clip she never said) and is not
what she said.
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
- The student judges read-backs from the app's text state (what the app will say), not by listening.
- One STT server is shared; scenarios run one after another. Another builder rebuilding the container
  mid-run makes a scenario fail with a connection error (it is retried once).
"""


def pct(x):
    return "-" if x is None else f"{x * 100:.0f}%"


def ms(x):
    return "-" if x is None else f"{x / 1000:.1f} s"


def esc(s) -> str:
    return str(s if s is not None else "").replace("|", "\\|").replace("\n", " ")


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
             f"Screenshots, traces and per-scenario JSON: `eval/{rel}/<scenario>/`.\n")
    L.append(f"**{n_pass}/{len(results)} scenarios passed. {n_unaided}/{len(voice_results)} voice scenarios finished unaided** "
             "(only speech after Start).\n")
    L.append("## Summary\n")
    L.append("| Scenario | Passed | Unaided | Saved WER folded / strict | Raw ear WER | Echo hits | Turn latency (median) | Retries | Console errors | Time |")
    L.append("|---|---|---|---|---|---|---|---|---|---|")
    for r in results:
        m = r.get("metrics") or {}
        ws, wr = m.get("wer_saved") or {}, m.get("wer_raw_answers") or {}
        lat = (m.get("turn_latency_ms") or {}).get("median")
        L.append(f"| `{r['id']}` | {'yes' if r.get('passed') else '**no**'} | {'yes' if r.get('finished_unaided') else '**no**'} | "
                 f"{pct(ws.get('wer_folded'))} / {pct(ws.get('wer_strict'))} | {pct(wr.get('wer_folded'))} | "
                 f"{len(m.get('echo_hits') or []) if m else '-'} | {ms(lat)} | {r.get('retries', '-')} | "
                 f"{len(r.get('console_errors') or [])} | {r.get('secs', '-')} s |")
    L.append("")
    fails = [(r["id"], r.get("fail_reasons") or []) for r in results if not r.get("passed")]
    if fails:
        L.append("## Why scenarios failed\n")
        for i, why in fails:
            L.append(f"- `{i}`: " + "; ".join(esc(w) for w in why))
        L.append("")

    # automatic findings
    L.append("## Automatic findings (from all scenarios)\n")
    near, unreplied, nofb, echo, drops = [], [], [], [], []
    for r in voice_results:
        m = r.get("metrics") or {}
        for e in m.get("echo_hits") or []:
            echo.append((r["id"], e))
        for d in m.get("dropped_student_utterances") or []:
            drops.append((r["id"], d))
        for c in m.get("commands_heard") or []:
            pass
        for st in r.get("steps") or []:
            if st.get("do") in ("command", "finish") and not st.get("ok"):
                near.append((r["id"], st.get("text"), st.get("heard"), st.get("parsed")))
        if (r.get("metrics") or {}).get("no_feedback"):
            nofb.append((r["id"], r["metrics"]["no_feedback"]))
        rep = (m.get("replies") or {})
        if rep.get("said"):
            unreplied.append((r["id"], rep.get("heard_as_said"), rep.get("said")))
    L.append(f"- Echo hits (the app transcribed its own voice): **{len(echo)}**" + ("" if not echo else ": " + "; ".join(f"`{i}` {esc(e.get('heard') or e.get('saved_line'))}" for i, e in echo)))
    L.append("- Replies understood as meant (yes/no reached the machine as yes/no): " +
             ", ".join(f"`{i}` {a}/{b}" for i, a, b in unreplied))
    nr = [(r["id"], t) for r in voice_results for t in ((r.get("metrics") or {}).get("vad_misses") or [])]
    if nr:
        L.append("- No transcription request within 7 s after she spoke (VAD missed her, or was still capturing a long clip): " +
                 "; ".join(f"`{i}` \"{esc(t)}\"" for i, t in nr))
    long_clips = [(r["id"], p) for r in voice_results for p in ((r.get("metrics") or {}).get("max_clips") or [])]
    if long_clips:
        L.append("- Clips that ran to the VAD's 30 s cap (end of speech never detected): " +
                 "; ".join(f"`{i}` heard \"{esc(p)}\"" for i, p in long_clips))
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

    # bench
    if bench:
        L.append("## Direct ear bench (clips POSTed straight to /api/stt, no browser)\n")
        L.append(f"{len(bench['rows'])} clips in {bench['secs']} s. Transcripts are run through the app's own `parseReply` / `parseCommand` (`tests/e2e/parse_check.mjs`).\n")
        L.append("| Kind / lang / condition | n | WER folded | WER strict | CER folded | understood | dropped |")
        L.append("|---|---|---|---|---|---|---|")
        for k in sorted(bench["summary"]):
            g = bench["summary"][k]
            if "ref" in g:
                L.append(f"| {esc(k)} | {g['n']} | {pct(g['wer_folded'])} | {pct(g['wer_strict'])} | {pct(g['cer_folded'])} | - | {g['dropped']} |")
            else:
                L.append(f"| {esc(k)} | {g['n']} | - | - | - | {g['understood']}/{g['n']} | {g['dropped']} |")
        L.append("")
        bad = [b for b in bench["rows"] if b["kind"] in ("reply", "command") and not b.get("understood")]
        if bad:
            L.append("Replies and commands the app would not have understood:\n")
            L.append("| Said | Voice / lang | Heard | App parsed | Meant |")
            L.append("|---|---|---|---|---|")
            for b in bad:
                parsed = b.get("parsed_command") if b["kind"] == "command" else b.get("parsed_reply")
                L.append(f"| {esc(b['text'])} | {b['voice']} / {b['lang']} | {esc(b['heard']) or '(dropped: ' + esc(b.get('drop_reason')) + ')'} | {esc(parsed)} | {esc(b['expect'])} |")
            L.append("")

    # per scenario
    L.append("## Scenarios in detail\n")
    for r in results:
        L.append(f"### `{r['id']}`: {esc(r.get('title'))}\n")
        L.append(f"Passed: **{'yes' if r.get('passed') else 'no'}**. Finished unaided: **{'yes' if r.get('finished_unaided') else 'no'}**"
                 f" (finished by: {r.get('finished_reason')}). {r.get('secs')} s. "
                 f"Screens: [setup]({rel}/{r['id']}/setup.png), [exam]({rel}/{r['id']}/exam.png), [sheet]({rel}/{r['id']}/sheet.png).\n")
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
                    det = f"said \"{esc(st.get('text'))}\"; heard {esc(st.get('heard'))}; {st.get('attempts')} attempt(s), {st.get('galat')} galat" + \
                          (f"; scripted reply {st['forced']}" if st.get("forced") else "") + \
                          (f"; thinking pause {st['think']['ms']} ms, app spoke: {esc(st['think']['app_spoke'])}" if st.get("think") else "") + \
                          (f"; silent {st['confirm_silence']['ms']} ms while confirming, app spoke: {esc(st['confirm_silence']['app_spoke'])}" if st.get("confirm_silence") else "")
                elif d in ("command", "finish"):
                    det = f"said \"{esc(st.get('text'))}\" (+alts); heard {esc(st.get('heard'))}; parsed {esc(st.get('parsed'))}" + \
                          (f"; app said {esc(st.get('app_said'))}" if st.get("app_said") else "") + \
                          (f"; deleted {esc(st.get('deleted'))}" if st.get("deleted") else "")
                else:
                    det = esc({k: v for k, v in st.items() if k not in ("do", "ok", "secs", "optional")})
                L.append(f"| {d}{' (optional)' if st.get('optional') else ''} | {'yes' if st.get('ok') else '**no**'} | {det} |")
            L.append("")
        m = r.get("metrics") or {}
        if m.get("saved_lines"):
            L.append("Saved lines (what she said -> what the sheet shows):\n")
            for s in m["saved_lines"]:
                L.append(f"- \"{esc(s['said'])}\" -> \"{esc(s['saved'])}\" (folded WER {pct(s['wer_folded'])}{', unsure words ' + str(s['unsure']) if s.get('unsure') else ''}{', all marked unsure' if s.get('all_unsure') else ''})")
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
            L.append(f"Latency: answer -> read-back median {ms(tl.get('median'))} (max {ms(tl.get('max'))}, n={tl.get('n')}; "
                     f"VAD endpoint {ms(tl.get('endpoint_median'))}, server STT {ms(tl.get('server_stt_median'))}); reply -> next sound median {ms(rl.get('median'))}. "
                     f"App speech: {(m.get('app_speech') or {}).get('count')} clips, {(m.get('app_speech') or {}).get('seconds')} s. "
                     f"Prompts: {m.get('prompts')}. Earcons: {m.get('beeps')}. Retries: {r.get('retries')}.\n")
            if m.get("phantom_utterances"):
                L.append(f"Heard while she was silent: {esc([p['text'] or ('(dropped: ' + str(p['reason']) + ')') for p in m['phantom_utterances']])}\n")
            if m.get("commands_heard"):
                L.append("Commands: " + "; ".join(f"\"{esc(c['said'])}\" -> \"{esc(c['heard'])}\"" for c in m["commands_heard"]) + "\n")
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
               "summary": {"scenarios": len(results), "passed": n_pass, "voice_scenarios": len(voice_results), "finished_unaided": n_unaided},
               "results": results, "bench": bench}
    js_path.write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), "utf-8")
    (run_dir / "e2e_report.md").write_text(md, "utf-8")
    (run_dir / "e2e_report.json").write_text(json.dumps(payload, ensure_ascii=False, indent=1, default=str), "utf-8")
    return md_path, js_path


if __name__ == "__main__":
    rd = Path(sys.argv[1]).resolve()
    res = [json.loads((d / "result.json").read_text("utf-8")) for d in sorted(rd.iterdir()) if (d / "result.json").is_file()]
    load = lambda n: json.loads((rd / n).read_text("utf-8")) if (rd / n).is_file() else None
    print(write(rd, res, load("bench.json"), {**(load("env.json") or {}), "run": rd.name}))
