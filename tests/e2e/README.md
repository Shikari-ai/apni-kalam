# Virtual student (end-to-end, unattended)

A synthetic student takes real exams in Google Chrome against the running app
(`docker compose up -d --build`, http://localhost:8790). Nobody needs to be there.

```
python tests/e2e/run_all.py              # all scenarios + direct ear bench, about 60 min
python tests/e2e/run_all.py --only a_ i_ # some scenarios (id prefixes)
python tests/e2e/run_all.py --build      # rebuild and start the container first
python tests/e2e/report.py eval/e2e/<run> # rewrite the report from a finished run
```

Output: `eval/e2e_report.md` (read this), `eval/e2e_report.json`, and per scenario
`eval/e2e/<run>/<scenario>/` with `setup.png`, `exam.png`, `sheet.png`, `result.json`, `trace.json`
(every utterance, Space press, app log entry and audio/network event with times).

Needs on the host: Python 3.12 with `playwright` and `piper-tts` (`pip install piper-tts`), Google
Chrome, Node (for `parse_check.mjs`). The first run downloads the student's two Piper voices
(about 127 MB, `fetch_voices.py`, SHA-256 pinned) and renders the clips (`make_clips.py`, cached).

## Turn ending: both modes are covered

The setup option "Turn ending" decides how a sentence ends (`docs/ONE_KEY_SPEC.md`):

- **Key** (the app's default; `"turnMode": "key"` in a scenario's `setup`): she speaks, then HOLDS
  Space ~1.2 s (real `keyboard.down` / `keyboard.up`, never `kalamDebug.key`) to send; a 150 ms TAP
  pauses / resumes her thinking (the app acts ~0.4 s after the release: its double-tap window).
  A DOUBLE TAP (two 120 ms presses, 150 ms apart; `docs/ONE_KEY_V2.md`) asks for the review while
  answering (`"pause": {"via": "double"}`) or the read-back again while confirming
  (`"confirm_double_tap": true`). `"send": "forget"` never presses after her answer: the app's guard
  must remind her at 8 s and send at the setup's "Auto-send after silence" (`"autoSend"` in `setup`,
  seconds or `"off"`, default 15). Replies and the practice round end on quiet. `"hands_free": true`
  never touches a key: "कलम, रुको" / "कलम, सुनो" / "कलम, लिखो" (`common.TURN_PHRASES`).
- **Automatic** (`"turnMode": "auto"`, the `k_auto_*` family): 1.5 s of quiet ends a sentence.

Deadline per scenario: 420 s of spoken steps in key mode, 330 s in automatic mode (`deadline_s`
overrides); the process is killed at 540 s.

| File | What it does |
|---|---|
| `fetch_voices.py` | the student's voices (female, never used by the app) |
| `make_clips.py` | every utterance as 16 kHz WAV, speed variants, pink / babble noise beds, noisy copies |
| `fake_mic.js` | init script: `getUserMedia` -> harness stream; room echo of the app's output; audio (incl. hold tone, "sent" chime), network (STT mode) and playback instruments |
| `driver.py` | one scenario: the student policy (speech + Space key), think-pause checks, scoring, sheet checks, screenshots |
| `scenarios/*.json` | the exams (setup, steps, expectations); `z_logic_only` is the only one that uses debug hooks |
| `textnorm.py` | script-fair WER / CER and echo matching |
| `parse_check.mjs` | runs the app's own `parseReply` / `parseCommand` over transcripts |
| `run_all.py`, `report.py` | isolation (one process and Chrome profile per scenario), bench, report |

Scenario steps: `practice` (name + a Kalam command), `answer` (`text` or `parts` with a `pause`
`{via: key|voice, ms}` between them, `send: key|voice`, `send_after_ms`, `think_ms`,
`confirm_silence_ms`, `reply` to force a galat, `speed`, `voice`), `command` / `finish` (`expect`,
`alts` to rephrase, `confirm`), `room` (change the noise), `wait_warning`, `wait_finish`.
Expectations include `think_pause`, `one_line_all_parts`, `pause_not_recorded`, `reminder_before_send`,
`voice_controls`, `no_keys`, and for one-key v2 `review` (the double-tap review said the saved lines,
progress, time left and "tap Space to go on", and she stayed paused), `readback_again` (a double tap
while confirming repeated the read-back) and `auto_send` (`remind_s` / `send_s` windows from her last
word, exactly one reminder, `turn_auto_sent`, the clip cut at her speech: `max_extra_clip_ms`).
Method and limits are written at the end of every report.

`run_parallel.sh` writes one run directory per scenario group; merge them into one report with
`python tests/e2e/report.py eval/e2e/<run>_a_ eval/e2e/<run>_b_ ...`.
