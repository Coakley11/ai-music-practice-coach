"""Is the backing track audible INSIDE a recorded take (played through speakers, picked up by the microphone)?

Mute, Solo and "Without backing track" only control what the app mixes in. A take that was recorded with the
backing coming out of loudspeakers already contains it, and no mixer setting can remove it. This module says so
instead of letting it look like a mixer fault.

Method (numpy only, measured, not guessed): a coarse 12-note energy profile every ~0.1 s for the take and for the
backing; the take is compared with the backing at every offset within +-1.5 s. Real bleed is locked to the backing
in time, so the best offset stands well above the same comparison made against distant, wrong offsets. A melody
that merely shares the key does not stand out that way.
"""
from __future__ import annotations

import numpy as np

_SR = 11025
_HOP = 1102  # ~0.1 s
_WIN = 4096
#: A take counts as containing the backing only when the locked match beats the wrong-offset matches this clearly.
BLEED_MARGIN = 0.10
BLEED_MIN_SECONDS = 6.0


def _chroma(y: np.ndarray, sr: int) -> np.ndarray:
    y = np.asarray(y, dtype=np.float32)
    if sr != _SR and len(y):
        n = int(len(y) * _SR / sr)
        y = np.interp(np.linspace(0, len(y) - 1, n), np.arange(len(y)), y).astype(np.float32)
    if len(y) < _WIN * 2:
        return np.zeros((0, 12), dtype=np.float32)
    freqs = np.fft.rfftfreq(_WIN, 1.0 / _SR)
    ok = (freqs > 65) & (freqs < 2000)
    pc = (np.round(12 * np.log2(freqs[ok] / 440.0)) % 12).astype(int)
    win = np.hanning(_WIN).astype(np.float32)
    out = []
    for i in range(0, len(y) - _WIN, _HOP):
        mag = np.abs(np.fft.rfft(y[i:i + _WIN] * win))[ok]
        c = np.bincount(pc, weights=mag, minlength=12).astype(np.float32)
        out.append(c)
    return np.asarray(out, dtype=np.float32)


def _unit(c: np.ndarray) -> np.ndarray:
    c = c - c.mean(axis=1, keepdims=True)
    n = np.linalg.norm(c, axis=1, keepdims=True)
    return c / np.maximum(n, 1e-9)


def backing_in_take(take: np.ndarray, backing: np.ndarray, sr: int) -> dict:
    """``{"likely": bool, "locked": float, "elsewhere": float, "seconds": float}``; ``likely`` False when unsure."""
    out = {"likely": False, "locked": 0.0, "elsewhere": 0.0, "seconds": 0.0}
    try:
        a, b = _chroma(take, sr), _chroma(backing, sr)
    except Exception:
        return out
    n = min(len(a), len(b))
    out["seconds"] = round(n * _HOP / _SR, 1)
    if n * _HOP / _SR < BLEED_MIN_SECONDS:
        return out
    a, b = _unit(a[:n]), _unit(b)
    # Frames where the take has real energy only.
    sims = {}
    for lag in range(-15, 16):
        x = a[max(0, lag):n + min(0, lag)]
        y = b[max(0, -lag):max(0, -lag) + len(x)]
        m = min(len(x), len(y))
        if m < 30:
            continue
        sims[lag] = float(np.mean(np.sum(x[:m] * y[:m], axis=1)))
    if len(sims) < 10:
        return out
    lags = sorted(sims)
    best = max(sims[l] for l in lags)
    far = [sims[l] for l in lags if abs(l - max(lags, key=lambda k: sims[k])) >= 4]
    elsewhere = float(np.median(far)) if far else 0.0
    out.update(locked=round(best, 3), elsewhere=round(elsewhere, 3))
    out["likely"] = bool(best - elsewhere >= BLEED_MARGIN and best >= 0.20)
    return out
