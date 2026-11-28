# Real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)

100 clips, CPU int8, 8 threads, beam 5. Lower is better.

| Model | WER strict | WER folded | CER folded | Median s/clip | p90 s/clip |
|---|---|---|---|---|---|
| faster-whisper-small | 53.7% | 33.3% | 16.7% | 3.24 | 5.28 |
| faster-whisper-turbo-int8 | 31.8% | 18.2% | 9.2% | 5.38 | 6.62 |
