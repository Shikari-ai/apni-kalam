# The app's answer pipeline on real human Hindi speech (Google FLEURS hi_in test, CC BY 4.0)

Every clip (418) sent to the running app's `/api/stt` (answer mode, Hindi), as the exam page does. Model: hindi-large-v2-vasista22 on cuda. Note: that Hindi model was fine-tuned on FLEURS, so this is a best case.

| Sentences word for word | One word off | WER strict | WER folded (loose) | CER folded | Median s/clip |
|---|---|---|---|---|---|
| 101 of 418 (24%) | 84 | 11.7% | 8.7% | 5.4% | 5.64 |

Word for word = `textnorm.same_words`: only spacing, punctuation, nukta, chandrabindu, same-sounding spellings and digits vs number words may differ. The read-back still lets her reject any line.
