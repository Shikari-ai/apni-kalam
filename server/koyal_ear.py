"""Hindi answers via Koyal Hindi 120M (NeMo). Local ear. English stays on Whisper.

The weights are adalat-ai/koyal-hi-120m-1.0 (CC-BY-4.0), loaded on first use from the
Hugging Face cache. This module does not import NeMo until load(), so the rest of the
server still starts where NeMo is not installed.
"""
from __future__ import annotations

import os
import tempfile
import wave

import numpy as np

MODEL_ID = "adalat-ai/koyal-hi-120m-1.0"
NAMES = {"koyal", "koyal-hi-120m", "koyal-hi-120m-1.0"}

_model = None
_device = "cpu"


def enabled(name: str | None) -> bool:
    return (name or "").strip().lower() in NAMES


def loaded() -> bool:
    return _model is not None


def device() -> str:
    return _device


def load(prefer_cuda: bool = True) -> str:
    """Load Koyal once. Returns 'cuda' or 'cpu'. Raises if NeMo or the weights are missing."""
    global _model, _device
    if _model is not None:
        return _device
    import torch
    import nemo.collections.asr as nemo_asr

    use_cuda = prefer_cuda and torch.cuda.is_available()
    _device = "cuda" if use_cuda else "cpu"
    model = nemo_asr.models.ASRModel.from_pretrained(MODEL_ID)
    model = model.to(_device)
    model.eval()
    _model = model
    return _device


def hear(speech: np.ndarray) -> dict:
    """16 kHz mono float audio -> one segment dict, the shape asr.transcribe already uses.

    No word times: the timing guards keep a segment they cannot time. Koyal writes nothing
    on silence in published checks, and the quiet-clip check has already run.
    """
    if _model is None:
        raise RuntimeError("koyal is not loaded")
    pcm = (np.clip(speech, -1, 1) * 32767).astype("<i2")
    fd, path = tempfile.mkstemp(suffix=".wav")
    os.close(fd)
    try:
        with wave.open(path, "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(16000)
            w.writeframes(pcm.tobytes())
        hyps = _model.transcribe([path], batch_size=1)
    finally:
        try:
            os.remove(path)
        except OSError:
            pass
    if isinstance(hyps, tuple):
        hyps = hyps[0]
    item = hyps[0] if hyps else None
    text = item if isinstance(item, str) else (getattr(item, "text", None) or "")
    text = text.strip()
    return {
        "text": text,
        "no_speech_prob": 0.0,
        "avg_logprob": -0.2,
        "n_tokens": max(1, len(text.split())),
        "words": [],
    }
