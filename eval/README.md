# Evaluation

Each result below came from a script in this repo, and every number quoted in the README comes
from one of these files.

| What | Script | Results |
|---|---|---|
| Whole exams by a virtual student (Chrome, synthetic voices, no human help after Start) | `tests/e2e/run_all.py` | `e2e_report.md`, `e2e_report.json` |
| Exam-code digits, 192 fixed clips, GPU settings | `tests/e2e/digit_lab.py`, report: `tests/e2e/digit_lab_report.py` | `digit_lab/final.json` |
| Exam-code digits, same clips, CPU settings (plain `docker compose up`) | `tests/e2e/digit_lab.py --base <cpu app> --out cpu` | `digit_lab/cpu.json` |
| The whole exam code in one go, 4 voices x 2 speeds, real and fake codes | `tests/e2e/code_whole_check.py` | `code_whole.json` |
| Code screen in Chrome (whole code, digit-by-digit fallback, typed) | `tests/e2e/code_join_check.py` | printed |
| Single spoken digits through free transcription (the browser-ear fallback's word list) | `tests/e2e/code_digits_check.py` | `code_digits.json` |
| Real recorded Hindi: Google FLEURS `hi_in`, 100 clips (CC BY 4.0) | `real_fleurs.py` | `real_fleurs.md` (CPU), `real_fleurs_gpu.md`, `real_fleurs_gpu_vasista22.md` |
| Which model for which job: answers, replies and commands, clean and noisy | `compare_models.py` (uses `parse.mjs`, the app's own parsers) | `model_compare.md`, `model_compare_small.md` |
| Answer speed by CPU threads, beam size and question hint | `bench_answers.py` | `bench_*.json` |

The audio is not in git. The synthetic clips are rebuilt by `tests/e2e/make_clips.py` and
`digit_lab.py`, and FLEURS is fetched from Hugging Face by the user.
