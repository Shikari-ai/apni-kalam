# Build log

Built by voice: the builder dictates every instruction with Wispr Flow into Claude Code.

- 2026-11-28 ~16:45 IST: plan approved; repo scaffolded; docker gate 1.
- 2026-11-28 evening: virtual-student e2e in Chrome; recognition fixes; 7/8 scenarios pass unaided (very noisy room is the model limit).
- 2026-11-28 night: per-language models on GPU (vasista22 Hindi, turbo English/replies); fixed Hindi news-bulletin hallucinations; 12/12 e2e pass unaided, 0 echo.
- 2026-11-29 ~00:30 IST: one-key v2 integrated (docs/ONE_KEY_V2.md): double tap = review / read-back again, cut at press, auto-send guard (reminder 8 s, send 15 s), server timing guard + squeezed-tail rule; virtual student gains real double taps and scenarios l_double_tap_review and m_forget_to_send; 13/14 e2e pass unaided in run gpu6, 0 echo (d_noisy_room failed: the Hindi model misheard "कलम" at 5-15 dB SNR; it was flaky before too, and passed unaided on a rerun).
