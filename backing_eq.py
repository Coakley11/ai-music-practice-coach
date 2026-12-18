"""Small studio filters for the band: biquads in cascade (RBJ cookbook), run with scipy's sosfilt."""

from __future__ import annotations

import math
from functools import lru_cache

import numpy as np
from scipy import signal

from backing_render_control import checkpoint as _checkpoint


def _row(b0: float, b1: float, b2: float, a0: float, a1: float, a2: float) -> tuple[float, ...]:
    return (b0 / a0, b1 / a0, b2 / a0, 1.0, a1 / a0, a2 / a0)


def peak(sr: int, fc: float, q: float, db: float) -> tuple[float, ...]:
    a = 10.0 ** (db / 40.0)
    w = 2.0 * math.pi * fc / sr
    alpha = math.sin(w) / (2.0 * q)
    c = math.cos(w)
    return _row(1 + alpha * a, -2 * c, 1 - alpha * a, 1 + alpha / a, -2 * c, 1 - alpha / a)


def low_shelf(sr: int, fc: float, db: float) -> tuple[float, ...]:
    a = 10.0 ** (db / 40.0)
    w = 2.0 * math.pi * fc / sr
    c = math.cos(w)
    alpha = math.sin(w) / 2.0 * math.sqrt(2.0)
    s = 2.0 * math.sqrt(a) * alpha
    return _row(
        a * ((a + 1) - (a - 1) * c + s), 2 * a * ((a - 1) - (a + 1) * c), a * ((a + 1) - (a - 1) * c - s),
        (a + 1) + (a - 1) * c + s, -2 * ((a - 1) + (a + 1) * c), (a + 1) + (a - 1) * c - s,
    )


def high_shelf(sr: int, fc: float, db: float) -> tuple[float, ...]:
    a = 10.0 ** (db / 40.0)
    w = 2.0 * math.pi * fc / sr
    c = math.cos(w)
    alpha = math.sin(w) / 2.0 * math.sqrt(2.0)
    s = 2.0 * math.sqrt(a) * alpha
    return _row(
        a * ((a + 1) + (a - 1) * c + s), -2 * a * ((a - 1) + (a + 1) * c), a * ((a + 1) + (a - 1) * c - s),
        (a + 1) - (a - 1) * c + s, 2 * ((a - 1) - (a + 1) * c), (a + 1) - (a - 1) * c - s,
    )


def highpass(sr: int, fc: float, q: float = 0.707) -> tuple[float, ...]:
    w = 2.0 * math.pi * fc / sr
    alpha = math.sin(w) / (2.0 * q)
    c = math.cos(w)
    return _row((1 + c) / 2, -(1 + c), (1 + c) / 2, 1 + alpha, -2 * c, 1 - alpha)


def lowpass(sr: int, fc: float, q: float = 0.707) -> tuple[float, ...]:
    w = 2.0 * math.pi * fc / sr
    alpha = math.sin(w) / (2.0 * q)
    c = math.cos(w)
    return _row((1 - c) / 2, 1 - c, (1 - c) / 2, 1 + alpha, -2 * c, 1 - alpha)


@lru_cache(maxsize=64)
def _sos(sr: int, spec: tuple) -> np.ndarray:
    make = {"peak": peak, "low_shelf": low_shelf, "high_shelf": high_shelf, "highpass": highpass, "lowpass": lowpass}
    return np.array([make[name](sr, *args) for name, *args in spec], dtype=np.float64)


def apply(x: np.ndarray, sr: int, spec: tuple) -> np.ndarray:
    """Run ``x`` through ``spec``, a tuple of ``("peak", fc, q, db)``-style steps. An empty spec returns ``x``."""
    if not spec or len(x) == 0:
        return x
    return signal.sosfilt(_sos(int(sr), spec), x)


def apply_f64(x: np.ndarray, sr: int, spec: tuple, *, chunk: int = 1 << 18) -> np.ndarray:
    """``apply(x.astype(np.float64), sr, spec)``, bit-identical, without the full-length float64 copy of ``x``
    (memory, 2026-12-14): converted and filtered a chunk at a time, the filter state carried across chunks."""
    if not spec or len(x) == 0:
        return np.array(x, dtype=np.float64)
    sos = _sos(int(sr), spec)
    out = np.empty(len(x), dtype=np.float64)
    zi = np.zeros((sos.shape[0], 2))
    for s in range(0, len(x), chunk):
        out[s : s + chunk], zi = signal.sosfilt(sos, np.asarray(x[s : s + chunk], dtype=np.float64), zi=zi)
    return out


class FilteredBus:
    """``apply(src.astype(np.float64), sr, spec)``, then scaled in place by each :meth:`scale` -- read a slice at a time.

    Memory (2026-12-14): a guitar's float32 bus through its slot EQ was a full-length float64 copy held until the final
    mix. This keeps only the float32 source, the filter's state where the last read ended (readers go through the bus
    in order) and its state at every ``checkpoint`` samples already passed (for a read elsewhere). A slice is filtered
    on from such a state, so every value is exactly the one the whole-array filter gives (the same IIR run), and each
    scale is the same multiplication, in the same order.
    """

    def __init__(self, src: np.ndarray, sr: int, spec: tuple, *, checkpoint: int = 1 << 18):
        self.src = src
        self.n = len(src)
        self.cp = int(checkpoint)
        self.sos = _sos(int(sr), spec) if spec and self.n else None
        self.scales: list[float] = []
        self.zis: dict[int, np.ndarray] = {0: np.zeros((self.sos.shape[0], 2))} if self.sos is not None else {}
        self._next = -1  # where the last read ended, and the filter's state there
        self._z = None

    def __len__(self) -> int:
        return self.n

    def scale(self, gain: float) -> None:
        self.scales.append(gain)

    def _filter(self, start: int, e: int, zi: np.ndarray) -> np.ndarray:
        """The filtered source over [start, e) from state ``zi`` at ``start``; notes the state at each checkpoint."""
        out = np.empty(e - start, dtype=np.float64)
        s = start
        while s < e:
            _checkpoint()
            t = min(e, (s // self.cp + 1) * self.cp)
            out[s - start : t - start], zi = signal.sosfilt(self.sos, np.asarray(self.src[s:t], dtype=np.float64), zi=zi)
            if t % self.cp == 0 and t // self.cp not in self.zis:
                self.zis[t // self.cp] = zi
            s = t
        self._next, self._z = e, zi
        return out

    def __getitem__(self, key) -> np.ndarray:
        if not isinstance(key, slice) or key.step not in (None, 1):
            raise TypeError("FilteredBus reads contiguous slices only")
        a, e, _ = key.indices(self.n)
        e = max(a, e)
        if self.sos is None:
            y = np.array(self.src[a:e], dtype=np.float64)
        elif e <= a:
            y = np.zeros(0)
        elif a == self._next:  # a reader going through the bus in order: carry on from where the last read ended
            y = self._filter(a, e, self._z)
        else:
            c = max(k for k in self.zis if k * self.cp <= a)
            y = self._filter(c * self.cp, e, self.zis[c])[a - c * self.cp :]
        for g in self.scales:
            y *= g
        return y

    def materialize(self) -> np.ndarray:
        out = np.empty(self.n, dtype=np.float64)
        for s in range(0, self.n, self.cp):
            out[s : s + self.cp] = self[s : s + self.cp]
        return out


def response_db(sr: int, spec: tuple, freqs: np.ndarray) -> np.ndarray:
    """The filter's gain at ``freqs`` in dB (for tests and reports)."""
    _w, h = signal.sosfreqz(_sos(int(sr), spec), worN=np.asarray(freqs, dtype=np.float64), fs=sr)
    return 20.0 * np.log10(np.maximum(np.abs(h), 1e-9))
