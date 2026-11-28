# Speech model comparison (virtual-student clips)

Same settings as the app (int8, CPU, 4 threads, vocabulary prompts for replies/commands). Speed = compute seconds per audio second (lower is faster).

| Model | Cond | Answer WER folded / strict | Replies | Commands | Speed |
|---|---|---|---|---|---|
| faster-whisper-turbo-int8 | clean | 7% / 17% | 9/14 | 31/42 | 2.3 |
| faster-whisper-turbo-int8 | noise15 | 11% / 22% | 10/14 | 33/42 | 2.3 |
| faster-whisper-turbo-int8 | noise5 | 31% / 41% | 7/14 | 24/42 | 2.3 |
