# Virtual student (end-to-end, unattended)

A synthetic student takes real exams in Google Chrome against the running app
(`docker compose up -d --build`, http://localhost:8790). Nobody needs to be there.

```
python tests/e2e/run_all.py              # all scenarios + direct ear bench, about 45 min
python tests/e2e/run_all.py --only a_ f_ # some scenarios (id prefixes)
python tests/e2e/run_all.py --build      # rebuild and start the container first
python tests/e2e/report.py eval/e2e/<run> # rewrite the report from a finished run
```

Output: `eval/e2e_report.md` (read this), `eval/e2e_report.json`, and per scenario
`eval/e2e/<run>/<scenario>/` with `setup.png`, `exam.png`, `sheet.png`, `result.json`, `trace.json`
(every utterance, app log entry and audio/network event with times).

Needs on the host: Python 3.12 with `playwright` and `piper-tts` (`pip install piper-tts`), Google
Chrome, Node (for `parse_check.mjs`). The first run downloads the student's two Piper voices
(about 127 MB, `fetch_voices.py`, SHA-256 pinned) and renders the clips (`make_clips.py`, cached).

| File | What it does |
|---|---|
| `fetch_voices.py` | the student's voices (female, never used by the app) |
| `make_clips.py` | every utterance as 16 kHz WAV, speed variants, pink / babble noise beds, noisy copies |
| `fake_mic.js` | init script: `getUserMedia` -> harness stream; room echo of the app's output; audio, network and playback instruments |
| `driver.py` | one scenario: the student policy, scoring, sheet checks, screenshots |
| `scenarios/*.json` | the exams (setup, steps, expectations); `z_logic_only` is the only one that uses debug hooks |
| `textnorm.py` | script-fair WER / CER and echo matching |
| `parse_check.mjs` | runs the app's own `parseReply` / `parseCommand` over transcripts |
| `run_all.py`, `report.py` | isolation (one process and Chrome profile per scenario, 6 min cap), bench, report |

Scenario steps: `practice` (name + a Kalam command), `answer` (`think_ms`, `confirm_silence_ms`,
`reply` to force a galat, `speed`, `voice`), `command` / `finish` (`expect`, `alts` to rephrase,
`confirm`), `room` (change the noise), `wait_warning`, `wait_finish`. Method and limits are written
at the end of every report.
