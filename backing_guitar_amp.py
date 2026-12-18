"""A guitar amplifier and speaker for the recorded guitar (numpy and scipy only).

The chain follows a real amp: input filter, pickup resonance and tone hump, a preamp stage that clips unevenly, the tone
stack, a second stage, a power section that sags under load, then a speaker. Each tone is its own amp
setting, not one distortion turned up. The speaker is a designed response with a cone's uneven peaks,
a roll-off, off-axis mic combing and a hint of the room, made minimum phase so nothing arrives late.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import math

import numpy as np
from scipy import signal
from scipy.signal import _signaltools as _sigtools

import backing_eq as eq
from backing_render_control import checkpoint as _checkpoint


@dataclass(frozen=True)
class AmpTone:
    input: tuple  # before the first stage
    gain1: float
    bias: float  # uneven clipping, for even harmonics
    stack: tuple  # the tone stack between the stages
    gain2: float
    sag: float
    level: float
    speaker: str


TONES: dict[str, AmpTone] = {
    # A clean combo: full lows, scooped mids, sparkle; barely breaking up on hard strokes.
    "clean": AmpTone(
        (("highpass", 65.0), ("peak", 2800.0, 1.2, 5.0)), 1.3, 0.02,
        (("low_shelf", 140.0, 1.0), ("peak", 480.0, 0.8, -3.0), ("high_shelf", 3000.0, 5.0)),
        0.9, 0.12, 1.65, "open",
    ),
    # A cranked vintage stack: forward mids, chords still ring and notes stay distinct.
    "crunch": AmpTone(
        (("highpass", 95.0), ("peak", 900.0, 0.8, 3.0), ("peak", 2800.0, 1.2, 6.0)), 4.5, 0.06,
        (("low_shelf", 130.0, 1.0), ("peak", 520.0, 0.9, -1.0), ("peak", 1500.0, 0.9, 2.0), ("high_shelf", 2000.0, 4.0)),
        1.4, 0.30, 0.86, "closed",
    ),
    # The same stack pushed by an overdrive pedal: tight lows, a mid hump, long sustain.
    "overdrive": AmpTone(
        (("highpass", 150.0), ("peak", 900.0, 0.7, 5.0), ("peak", 2800.0, 1.2, 7.0)), 10.0, 0.08,
        (("peak", 400.0, 1.0, -3.0), ("peak", 1800.0, 0.9, 2.0), ("high_shelf", 2000.0, 5.0)),
        1.8, 0.34, 0.70, "closed",
    ),
    # A high-gain channel: very tight lows, scooped low-mids, thick but still pick-sensitive.
    "distorted": AmpTone(
        (("highpass", 210.0), ("peak", 950.0, 0.7, 6.0), ("peak", 2800.0, 1.2, 8.0)), 24.0, 0.10,
        (("peak", 350.0, 0.8, -5.0), ("peak", 2200.0, 0.9, 2.5), ("high_shelf", 2000.0, 5.0)),
        2.4, 0.26, 0.62, "closed",
    ),
}

_SPEAKERS = {
    # A closed 4x12: a low thump, then the cone's bright uneven region, and nothing above about 5.5 kHz.
    "closed": dict(low=82.0, high=5400.0, order=9.0, peaks=((105.0, 2.2, 3.5), (420.0, 1.1, -5.5), (1150.0, 1.8, 1.0), (2450.0, 2.4, 7.5), (3400.0, 3.5, 6.5), (4150.0, 6.0, -6.0), (4850.0, 5.0, 3.0)), comb=0.000128),
    # An open-back 1x12: less thump, more air, an easier top.
    "open": dict(low=72.0, high=6600.0, order=7.0, peaks=((130.0, 1.6, 1.5), (500.0, 1.0, -4.0), (2100.0, 2.0, 5.0), (3600.0, 3.0, 5.0), (5000.0, 5.0, -3.0)), comb=0.000096),
}
_IR_TAPS = 2048


@lru_cache(maxsize=4)
def speaker_ir(kind: str, sr: int) -> np.ndarray:
    """The speaker as a short minimum-phase impulse response, with the room's first reflections."""
    spec = _SPEAKERS[kind]
    n = 8192
    f = np.maximum(np.fft.rfftfreq(n, 1.0 / sr), 1.0)
    mag = (f / spec["low"]) ** 2 / np.sqrt(1.0 + (f / spec["low"]) ** 4)
    mag = mag / np.sqrt(1.0 + (f / spec["high"]) ** (2.0 * spec["order"]))
    for fc, q, db in spec["peaks"]:
        mag = mag * 10.0 ** (db / 20.0 * (1.0 / (1.0 + ((f - fc) / (fc / q)) ** 2)))
    mag = mag * (1.0 + 0.12 * np.cos(2.0 * np.pi * f * spec["comb"]))
    log_mag = np.log(np.maximum(mag, 1e-5))
    ceps = np.fft.irfft(log_mag, n)
    folded = np.zeros(n)
    folded[0] = ceps[0]
    folded[1 : n // 2] = 2.0 * ceps[1 : n // 2]
    folded[n // 2] = ceps[n // 2]
    h = np.fft.irfft(np.exp(np.fft.rfft(folded)), n)[:_IR_TAPS]
    h *= np.concatenate((np.ones(_IR_TAPS - 256), np.linspace(1.0, 0.0, 256)))
    room = np.zeros(_IR_TAPS + int(0.016 * sr))
    room[: len(h)] += h
    for delay, gain in ((0.0031, 0.10), (0.0074, -0.07), (0.0129, 0.05)):
        d = int(delay * sr)
        room[d : d + len(h)] += gain * h
    k = np.argmin(np.abs(np.fft.rfftfreq(len(room), 1.0 / sr) - 1000.0))
    return (room / (abs(np.fft.rfft(room)[k]) or 1.0)).astype(np.float32)


def amplify(x: np.ndarray, tone_name: str, sr: int) -> np.ndarray:
    """One tone's span through the amp and speaker. Same length as ``x``."""
    tone = TONES[tone_name]
    x = eq.apply(np.asarray(x, dtype=np.float32), sr, tone.input)
    # Twice the sample rate keeps what the clipping folds back well below the music.
    up = signal.resample_poly(x, 2, 1, window=("kaiser", 6.0)).astype(np.float32)
    sr2 = sr * 2
    bias = tone.bias
    y = np.tanh(up * tone.gain1 + bias) - np.tanh(bias)
    y = eq.apply(y, sr2, (("highpass", 35.0),) + tone.stack)
    y = np.tanh(y * tone.gain2 * (1.0 + 0.5 * bias))
    # The power section sags under a hard chord and recovers: it breathes, it does not squash.
    a = 1.0 - np.exp(-1.0 / (0.045 * sr2))
    env = signal.lfilter([a], [1.0, a - 1.0], np.abs(y))
    y = np.tanh(1.05 * y / (1.0 + tone.sag * env))
    down = signal.resample_poly(y, 1, 2, window=("kaiser", 6.0)).astype(np.float32)[: len(x)]
    out = signal.oaconvolve(down, speaker_ir(tone.speaker, sr), mode="full")[: len(x)]
    return (out * tone.level).astype(np.float32)


# --- Streaming (memory, 2026-12-14) -------------------------------------------------------------------------------
# A long span (a guitar that plays through a whole take) ran through the amp as one array: at twice the sample rate
# and in float64, the chain held about thirteen take-length float64 arrays at once (the render's peak in Jazz and
# Blues). amplify_into runs the same chain a chunk at a time with exactly the same arithmetic: the IIR stages carry
# their state, each resampling output is taken only from a window that holds every input its taps reach (the same
# dot product), and the speaker convolution uses scipy's own overlap-add blocks for the span's full length (the same
# FFT blocks, the same overlap sums). tests/test_backing_render_memory_20261214.py compares it bit for bit.

_RESAMPLE_WINDOW = ("kaiser", 6.0)


class _ResampleStream:
    """``signal.resample_poly(x, up, down, window=_RESAMPLE_WINDOW)`` fed in pieces."""

    def __init__(self, up: int, down: int, margin: int):
        self.up, self.down, self.margin = up, down, margin
        self.buf = np.zeros(0)
        self.buf0 = 0  # input index of buf[0]
        self.total = 0  # inputs received
        self.done = 0  # inputs whose outputs have been given (a multiple of down until the end)

    def push(self, x: np.ndarray, final: bool) -> np.ndarray:
        self.buf = np.concatenate([self.buf, x]) if len(self.buf) else np.asarray(x)
        self.total += len(x)
        if final:
            ready = self.total
        else:
            ready = self.total - self.margin
            ready -= ready % self.down
        if ready <= self.done:
            return np.zeros(0, dtype=self.buf.dtype)
        ws = max(0, self.done - self.margin)
        ws -= ws % self.down
        y = signal.resample_poly(self.buf[ws - self.buf0 :], self.up, self.down, window=_RESAMPLE_WINDOW)
        lo = (self.done - ws) * self.up // self.down
        out = y[lo:] if final else y[lo : (ready - ws) * self.up // self.down]
        self.done = ready
        keep = max(0, self.done - self.margin)
        keep -= keep % self.down
        self.buf = self.buf[keep - self.buf0 :]
        self.buf0 = keep
        return out


class _OverlapAddStream:
    """``signal.oaconvolve(x, h, mode="full")[:n]`` for an ``x`` of known length ``n``, block by block."""

    def __init__(self, n: int, h: np.ndarray):
        self.n = n
        self.s2 = len(h)
        self.block, self.overlap, self.step, _ = _sigtools._calc_oa_lens(n, self.s2)
        self.h2 = np.asarray(h).reshape(1, self.s2)
        self.pending = np.zeros(0, dtype=np.float32)
        self.tail = None
        self.emitted = 0

    @staticmethod
    def supported(n: int, s2: int) -> bool:
        """True when oaconvolve splits a length-``n`` input into blocks (else it is one fftconvolve). False too if this
        scipy lacks the helpers the stream reuses (then the span runs through :func:`amplify` whole, as before)."""
        if n <= 0 or not (hasattr(_sigtools, "_calc_oa_lens") and hasattr(_sigtools, "_freq_domain_conv")):
            return False
        try:
            return _sigtools._calc_oa_lens(n, s2)[1] is not None
        except Exception:
            return False

    def _rows(self, rows: np.ndarray) -> np.ndarray:
        ret = _sigtools._freq_domain_conv(np, rows, self.h2, [1], [self.block], calc_fast_len=False)
        out = np.empty((len(rows), self.step), dtype=ret.dtype)
        for j in range(len(rows)):
            head = ret[j, : self.step].copy()
            if self.tail is not None:
                head[: self.overlap] += self.tail
            out[j] = head
            self.tail = ret[j, self.step :].copy()
        return out.reshape(-1)

    def push(self, x: np.ndarray, final: bool) -> np.ndarray:
        self.pending = np.concatenate([self.pending, x]) if len(self.pending) else np.asarray(x)
        if final:
            nsteps = math.ceil((self.n + 1) / self.step)
            if (self.block - self.overlap) * nsteps < self.n + self.s2 - 1:
                nsteps += 1
            rows = np.zeros((nsteps - self.emitted // self.step) * self.step, dtype=self.pending.dtype)
            rows[: len(self.pending)] = self.pending
            outs = self._rows(rows.reshape(-1, self.step))
        else:
            k = len(self.pending) // self.step
            if k == 0:
                return np.zeros(0, dtype=np.float32)
            outs = self._rows(self.pending[: k * self.step].reshape(k, self.step))
            self.pending = self.pending[k * self.step :]
        take = max(0, min(len(outs), self.n - self.emitted))
        self.emitted += len(outs)
        return outs[:take]


def amplify_into(dst: np.ndarray, start: int, x: np.ndarray, tone_name: str, sr: int, *, replace: bool = False,
                 chunk: int = 1 << 18) -> None:
    """``dst[start:start+len(x)] += amplify(x, tone_name, sr)``, bit-identical, without the span-length scratch arrays.

    ``replace=True``: ``dst[start:...] = 0.0 + amplify(...)`` (``dst`` starts as zeros in the caller's code); ``x`` may
    then be that same range of ``dst`` -- each output is written only after every input it depends on was read.
    """
    n = len(x)
    if n == 0:
        return
    tone = TONES[tone_name]
    ir = speaker_ir(tone.speaker, sr)
    if not _OverlapAddStream.supported(n, len(ir)):
        y = amplify(x, tone_name, sr)
        if replace:
            dst[start : start + n] = y
            dst[start : start + n] += np.float32(0.0)  # == 0.0 + y (a -0.0 becomes +0.0, as in out[a:b] += y)
        else:
            dst[start : start + n] += y
        return
    sr2 = sr * 2
    bias = tone.bias
    sos_in = eq._sos(int(sr), tone.input) if tone.input else None
    sos_st = eq._sos(int(sr2), (("highpass", 35.0),) + tone.stack)
    z_in = np.zeros((sos_in.shape[0], 2)) if sos_in is not None else None
    z_st = np.zeros((sos_st.shape[0], 2))
    a = 1.0 - np.exp(-1.0 / (0.045 * sr2))
    z_env = np.zeros(1)
    tanh_bias = np.tanh(bias)
    up = _ResampleStream(2, 1, 64)
    down = _ResampleStream(1, 2, 128)
    conv = _OverlapAddStream(n, ir)
    w = start
    for s in range(0, n, chunk):
        _checkpoint()
        final = s + chunk >= n
        x1 = np.asarray(x[s : s + chunk], dtype=np.float32)
        if sos_in is not None:
            x1, z_in = signal.sosfilt(sos_in, x1, zi=z_in)
        u = up.push(x1, final).astype(np.float32)
        y = np.tanh(u * tone.gain1 + bias) - tanh_bias
        y, z_st = signal.sosfilt(sos_st, y, zi=z_st)
        y = np.tanh(y * tone.gain2 * (1.0 + 0.5 * bias))
        env, z_env = signal.lfilter([a], [1.0, a - 1.0], np.abs(y), zi=z_env)
        y = np.tanh(1.05 * y / (1.0 + tone.sag * env))
        o = conv.push(down.push(y, final).astype(np.float32), final)
        o = (o * tone.level).astype(np.float32)
        if replace:
            o += np.float32(0.0)
            dst[w : w + len(o)] = o
        else:
            dst[w : w + len(o)] += o
        w += len(o)
    if w != start + n:  # never expected: the streamed chain must give exactly n samples
        raise RuntimeError(f"amplify_into: {w - start} samples for a span of {n}")
