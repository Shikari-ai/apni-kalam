# Real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)

100 clips, GPU (CUDA int8_float16), beam 5. Lower is better.

| Model | WER strict | WER folded | CER folded | Median s/clip | p90 s/clip |
|---|---|---|---|---|---|
| faster-whisper-small | 55.0% | 34.6% | 17.5% | 0.99 | 1.51 |
| faster-whisper-turbo-int8 | 31.8% | 18.2% | 9.4% | 0.81 | 1.08 |
