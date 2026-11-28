# Speech model comparison (virtual-student clips)

Same settings as the app (int8, CPU, 4 threads, vocabulary prompts for replies/commands). Speed = compute seconds per audio second (lower is faster).

| Model | Cond | Answer WER folded / strict | Replies | Commands | Speed |
|---|---|---|---|---|---|
| faster-whisper-small | clean | 20% / 35% | 10/14 | 27/42 | 0.719 |
| faster-whisper-small | noise15 | 21% / 36% | 10/14 | 25/42 | 0.719 |
| faster-whisper-small | noise5 | 39% / 51% | 7/14 | 19/42 | 0.719 |
| faster-whisper-small-hindi-collabora | clean | 28% / 37% | 5/14 | 4/42 | 0.956 |
| faster-whisper-small-hindi-collabora | noise15 | 30% / 41% | 4/14 | 11/42 | 0.956 |
| faster-whisper-small-hindi-collabora | noise5 | 50% / 57% | 3/14 | 1/42 | 0.956 |
| faster-whisper-small-hindi-vasista22 | clean | 27% / 38% | 12/14 | 30/42 | 0.645 |
| faster-whisper-small-hindi-vasista22 | noise15 | 33% / 38% | 8/14 | 26/42 | 0.645 |
| faster-whisper-small-hindi-vasista22 | noise5 | 48% / 54% | 4/14 | 17/42 | 0.645 |
