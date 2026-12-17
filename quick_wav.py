"""Read a WAV exactly as ``librosa.load(path, sr=sr, mono=True)`` does, without loading librosa.

Loading librosa takes 10-20 seconds the first time after the app starts. That wait fell on whoever first pressed
Download recording or Send to AI Coaching (2026-12-17), although the mix itself takes a fifth of a second. These are
the same two libraries librosa uses for this, called the same way, so the samples are identical (tested).
"""

from __future__ import annotations

import io
from typing import Any

import numpy as np

__all__ = ["load_wav_mono"]


def load_wav_mono(audio_bytes: bytes, sr: int) -> Any:
    """float32 mono samples at ``sr``, or None when this is not a plain WAV (the caller then uses librosa)."""
    if not audio_bytes or bytes(audio_bytes[:4]) != b"RIFF":
        return None
    try:
        import soundfile
        import soxr

        y, rate = soundfile.read(io.BytesIO(audio_bytes), dtype="float32", always_2d=False)
        y = y.T
        if y.ndim > 1:
            y = np.mean(y, axis=0)
        if int(rate) != int(sr):
            want = int(np.ceil(y.shape[-1] * float(sr) / rate))
            y = soxr.resample(y, rate, sr, quality="HQ")
            y = y[:want] if y.shape[-1] >= want else np.pad(y, (0, want - y.shape[-1]))
        return np.asarray(y, dtype=np.float32)
    except Exception:
        return None
