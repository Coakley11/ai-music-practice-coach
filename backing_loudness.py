"""Loudness-matched master for Backing takes.

On by default since BE2 batch 1 (backing_sound_defaults): an unset server setting plays the loudness-matched master;
``MUSIC_BACKING_LOUDNESS=0`` keeps the earlier peak master. Nothing here runs then.

Today every take is scaled so its loudest sample sits at 0.86, so how loud a take *sounds* depends on how peaky
it is. The recorded instruments' natural attacks made the full band up to 6.6 dB quieter than today's synthesized
band in the same song. With the switch on, every full-mix take is set to one integrated loudness (ITU-R BS.1770-4,
gated), and a look-ahead peak limiter keeps every sample under the ceiling. The limiter acts only on the few peaks
above it; :data:`LAST_STATS` reports how much and how often, so its effect can be checked song by song.
"""

from __future__ import annotations

import math
import os
from backing_render_control import checkpoint as _checkpoint
from backing_sound_defaults import sound_switch as _sound_switch  # BE2 batch 1 defaults

import numpy as np
from scipy.signal import lfilter

DEFAULT_TARGET_LUFS = -22.0
CEILING_DBFS = -1.0
LOOKAHEAD_MS = 5.0
RELEASE_MS = 80.0
_BLOCK = 32
LAST_STATS: dict[str, float] = {}


def loudness_mode() -> str:
    raw = str(_sound_switch("MUSIC_BACKING_LOUDNESS") or "").strip().lower()
    return "match" if raw in {"match", "1", "on", "true", "yes"} else ""


def target_lufs() -> float:
    try:
        return float(os.environ.get("MUSIC_BACKING_LOUDNESS_TARGET") or DEFAULT_TARGET_LUFS)
    except ValueError:
        return DEFAULT_TARGET_LUFS


def loudness_renderer_tag() -> str:
    """Part of a saved backing's identity, so a take mastered the other way is never replayed as this one."""
    if not loudness_mode():
        return ""
    return f"+lufs{target_lufs():g}c{CEILING_DBFS:g}"


def _k_weight(x: np.ndarray, sr: int) -> np.ndarray:
    """BS.1770 K-weighting: the high-shelf pre-filter, then the RLB high-pass, designed for ``sr``."""
    f0, gain_db, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = math.tan(math.pi * f0 / sr)
    vh = 10 ** (gain_db / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    b = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]
    a = [1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    y = lfilter(b, a, x)
    f1, q1 = 38.13547087602444, 0.5003270373238773
    k = math.tan(math.pi * f1 / sr)
    a0 = 1 + k / q1 + k * k
    return lfilter([1.0, -2.0, 1.0], [1.0, 2 * (k * k - 1) / a0, (1 - k / q1 + k * k) / a0], y)


def _k_coeffs(sr: int):
    """The two K-weighting stages' (b, a), exactly as :func:`_k_weight` designs them."""
    f0, gain_db, q = 1681.974450955533, 3.999843853973347, 0.7071752369554196
    k = math.tan(math.pi * f0 / sr)
    vh = 10 ** (gain_db / 20)
    vb = vh ** 0.4996667741545416
    a0 = 1 + k / q + k * k
    b1 = [(vh + vb * k / q + k * k) / a0, 2 * (k * k - vh) / a0, (vh - vb * k / q + k * k) / a0]
    a1 = [1.0, 2 * (k * k - 1) / a0, (1 - k / q + k * k) / a0]
    f1, q1 = 38.13547087602444, 0.5003270373238773
    k = math.tan(math.pi * f1 / sr)
    a0 = 1 + k / q1 + k * k
    return (b1, a1), ([1.0, -2.0, 1.0], [1.0, 2 * (k * k - 1) / a0, (1 - k / q1 + k * k) / a0])


def integrated_lufs_of_sum(parts, sr: int, *, chunk_sec: float = 8.0) -> float:
    """:func:`integrated_lufs` of the sum of ``parts`` (equal-length buses; ``None`` skipped), streamed in chunks.

    Memory (2026-11-30, Band Balance's full-buffer peak behind the Cloud outage suspicion): the full-length sum and its
    K-weighted copy are never built -- each chunk is summed, filtered with the filter state carried across chunks
    (the same IIR run as one pass), and only its 100 ms hop energies are kept. Same gating as integrated_lufs.
    """
    parts = [p for p in (parts or ()) if p is not None]
    if not parts:
        return float("-inf")
    n_total = min(len(p) for p in parts)
    hop = int(0.1 * sr)
    block_hops = int(round(0.4 * sr / hop))
    chunk = max(hop, int(chunk_sec / 0.1) * hop)
    (b1, a1), (b2, a2) = _k_coeffs(sr)
    z1 = np.zeros(2)
    z2 = np.zeros(2)
    hops: list[np.ndarray] = []
    carry = np.zeros(0)
    for s in range(0, n_total, chunk):
        _checkpoint()
        e = min(n_total, s + chunk)
        seg = np.array(parts[0][s:e], dtype=np.float64)
        for p in parts[1:]:
            seg += p[s:e]
        y, z1 = lfilter(b1, a1, seg, zi=z1)
        y, z2 = lfilter(b2, a2, y, zi=z2)
        np.square(y, out=y)
        if len(carry):
            y = np.concatenate([carry, y])
        m = len(y) // hop
        hops.append(y[: m * hop].reshape(m, hop).sum(axis=1))
        carry = y[m * hop:]
    h = np.concatenate(hops) if hops else np.zeros(0)
    n_blk = int(0.4 * sr)
    if n_total < n_blk or len(h) < block_hops:
        ms = float(h.sum() + (carry.sum() if len(carry) else 0.0)) / max(1, n_total)
        return -0.691 + 10 * math.log10(ms) if ms > 0 else float("-inf")
    c = np.concatenate([[0.0], np.cumsum(h)])
    blocks = (c[block_hops:] - c[:-block_hops]) / n_blk
    blocks = blocks[blocks > 0]
    if not len(blocks):
        return float("-inf")
    loud = -0.691 + 10 * np.log10(blocks)
    gated = blocks[loud > -70.0]
    if not len(gated):
        return float("-inf")
    rel = -0.691 + 10 * math.log10(float(np.mean(gated))) - 10.0
    gated = gated[(-0.691 + 10 * np.log10(gated)) > rel]
    return -0.691 + 10 * math.log10(float(np.mean(gated)))


# Memory (2026-12-14): the stages below work through the take in chunks of this many samples (a multiple of the
# limiter's block), so no full-length scratch array (K-weighted copy, running sum, gain curve, scaled copy) is built.
# Every chunked step repeats the whole-array operation's arithmetic exactly (IIR state carried, running sums carried,
# numpy's pairwise sums rebuilt): the results are bit-identical (tests/test_backing_render_memory_20261214.py).
_CHUNK = 1 << 18


def _pairwise_sum_sq(x, a: int, n: int, leaf: int, on_leaf=None) -> np.float64:
    """``np.add.reduce(x[a:a+n] ** 2)`` (float64) with numpy's own pairwise split, squared one leaf at a time."""
    if n <= leaf:
        _checkpoint()
        seg = np.asarray(x[a : a + n], dtype=np.float64)
        if on_leaf is not None:
            on_leaf(a, seg)
        return np.add.reduce(np.square(seg))
    n2 = n // 2
    n2 -= n2 % 8  # numpy's pairwise_sum splits a block at a multiple of its 8-way unroll
    return _pairwise_sum_sq(x, a, n2, leaf, on_leaf) + _pairwise_sum_sq(x, a + n2, n - n2, leaf, on_leaf)


def mean_square(x, *, leaf: int = 1 << 20, on_leaf=None) -> float:
    """``np.mean(np.asarray(x, float64) ** 2)``, bit-identical, without the full-length squared copy. ``x`` may be any
    sliceable bus (an array, or a :class:`backing_eq.FilteredBus` read a leaf at a time, in order). ``on_leaf(start,
    values)`` sees every value once, in order (a caller that also mixes the bus reads it only once)."""
    n = len(x)
    if n == 0:
        return float("nan")  # np.mean of an empty array
    if n <= leaf:
        seg = np.asarray(x[0:n], dtype=np.float64)
        if on_leaf is not None:
            on_leaf(0, seg)
        return float(np.mean(seg ** 2))
    return float(_pairwise_sum_sq(x, 0, n, leaf, on_leaf) / n)


class _KWeightedRunningSum:
    """BS.1770 K-weighting and the running sum of its squares, fed chunk by chunk.

    Keeps the running sum only at every ``hop``-th sample (the block edges ``integrated_lufs`` reads): the same values
    as the full-length ``cumsum`` it replaces, because the IIR state and the running total are carried across chunks.
    """

    def __init__(self, sr: int, hop: int):
        (self.b1, self.a1), (self.b2, self.a2) = _k_coeffs(sr)
        self.z1 = None
        self.z2 = None
        self.hop = hop
        self.total = 0.0
        self.count = 0
        self.edges: list[np.ndarray] = [np.zeros(1)]  # sq[0] = 0.0

    def feed(self, x: np.ndarray) -> None:
        _checkpoint()
        x = np.asarray(x, dtype=np.float64)
        if not len(x):
            return
        y, self.z1 = lfilter(self.b1, self.a1, x, zi=self.z1 if self.z1 is not None else np.zeros(2))
        y, self.z2 = lfilter(self.b2, self.a2, y, zi=self.z2 if self.z2 is not None else np.zeros(2))
        np.square(y, out=y)
        y[0] += self.total
        np.cumsum(y, out=y)
        self.total = float(y[-1])
        # sq[j] (j = count + i + 1) is y[i]; keep the j that are multiples of hop.
        first = (-(self.count + 1)) % self.hop
        if first < len(y):
            self.edges.append(y[first :: self.hop].copy())
        self.count += len(y)

    def sq_at_hops(self) -> np.ndarray:
        return np.concatenate(self.edges)


def _gated_lufs(blocks: np.ndarray) -> float:
    blocks = blocks[blocks > 0]
    if not len(blocks):
        return float("-inf")
    loud = -0.691 + 10 * np.log10(blocks)
    gated = blocks[loud > -70.0]
    if not len(gated):
        return float("-inf")
    rel = -0.691 + 10 * math.log10(float(np.mean(gated))) - 10.0
    gated = gated[(-0.691 + 10 * np.log10(gated)) > rel]
    return -0.691 + 10 * math.log10(float(np.mean(gated)))


def _lufs_from_running_sum(acc: _KWeightedRunningSum, n_total: int, n: int) -> float:
    hop = acc.hop
    sq = acc.sq_at_hops()  # sq[k] == the full running sum at sample k * hop
    k = n // hop
    m = (n_total - n) // hop + 1  # block starts 0, hop, ... <= n_total - n
    blocks = (sq[k : k + m] - sq[:m]) / n
    return _gated_lufs(blocks)


def integrated_lufs(x: np.ndarray, sr: int) -> float:
    """Gated integrated loudness of a mono signal (400 ms blocks, 75 % overlap, -70 LUFS and relative -10 LU gates)."""
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(x) >= n and hop > 0 and n % hop == 0:
        # Streamed (2026-12-14): chunk by chunk, no full-length K-weighted copy or running-sum array; bit-identical.
        acc = _KWeightedRunningSum(sr, hop)
        for s in range(0, len(x), _CHUNK):
            acc.feed(x[s : s + _CHUNK])
        return _lufs_from_running_sum(acc, len(x), n)
    return _integrated_lufs_whole(x, sr)


def _integrated_lufs_whole(x: np.ndarray, sr: int) -> float:
    """The whole-array form (short signals, or a rate whose 400 ms block is not a whole number of 100 ms hops)."""
    y = _k_weight(np.asarray(x, dtype=np.float64), sr)
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(y) < n:
        ms = float(np.mean(y ** 2)) if len(y) else 0.0
        return -0.691 + 10 * math.log10(ms) if ms > 0 else float("-inf")
    # In place (2026-11-28): y is the K-weighting's own output, and one running-sum array replaces y ** 2, its
    # cumsum and the concatenated copy. Same operations on the same values: the loudness is bit-identical.
    np.square(y, out=y)
    sq = np.empty(len(y) + 1)
    sq[0] = 0.0
    np.cumsum(y, out=sq[1:])
    starts = np.arange(0, len(y) - n + 1, hop)
    blocks = (sq[starts + n] - sq[starts]) / n
    return _gated_lufs(blocks)


class _LimiterPlan:
    """The limiter's gain curve for ``x * scale``, from its 32-sample block peaks (one small array per block)."""

    def __init__(self, x: np.ndarray, scale: float | None, sr: int, ceiling: float):
        self.n = len(x)
        self.scale = scale
        self.ceiling = ceiling
        nb = (self.n + _BLOCK - 1) // _BLOCK
        # The block peaks of |x * scale| (the last block padded with zeros), a chunk at a time.
        peak = np.empty(nb)
        for s in range(0, self.n, _CHUNK):  # _CHUNK is a multiple of _BLOCK: a block never spans two chunks
            _checkpoint()
            e = min(self.n, s + _CHUNK)
            seg = self._scaled(x, s, e)
            k = (e - s + _BLOCK - 1) // _BLOCK
            if (e - s) % _BLOCK:
                pad = np.zeros(k * _BLOCK)
                np.abs(seg, out=pad[: e - s])
            else:
                pad = np.abs(seg, out=seg)
            peak[s // _BLOCK : s // _BLOCK + k] = pad.reshape(k, _BLOCK).max(axis=1)
            del seg, pad
        need = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12))
        self.identity = float(need.min()) >= 1.0
        if self.identity:
            self.stats = {"max_gr_db": 0.0, "limited_pct": 0.0, "residual_samples": 0.0}
            return
        look = max(1, int(round(LOOKAHEAD_MS * 1e-3 * sr / _BLOCK)))
        from scipy.ndimage import minimum_filter1d, uniform_filter1d

        g = minimum_filter1d(need, size=2 * (look + 1) + 1, mode="nearest")
        g = np.minimum(uniform_filter1d(g, size=2 * look + 1, mode="nearest"), need)
        rel = 1.0 - math.exp(-_BLOCK / (RELEASE_MS * 1e-3 * sr))
        out = np.empty_like(g)
        prev = 1.0
        for i, gi in enumerate(g):  # recover slowly, fall at once (the look-ahead already prepared the fall)
            prev = gi if gi < prev else min(gi, prev + (1.0 - prev) * rel)
            out[i] = prev
        self.curve = out
        self.centers = np.arange(nb) * _BLOCK + _BLOCK / 2.0
        self.reset()

    def reset(self) -> None:
        """Start a new pass over the take: the stats count what the next pass of :meth:`chunk` calls sees."""
        self.residual = 0
        self.gmin = math.inf
        self.turned = 0

    def _scaled(self, x: np.ndarray, s: int, e: int) -> np.ndarray:
        seg = np.array(x[s:e], dtype=np.float64)
        if self.scale is not None:
            seg *= self.scale  # == (x * scale)[s:e]
        return seg

    def _gain(self, s: int, e: int) -> np.ndarray:
        return np.interp(np.arange(s, e), self.centers, self.curve)

    def chunk(self, x: np.ndarray, s: int, e: int) -> np.ndarray:
        """``limit(x * scale)[s:e]``, computed for that chunk alone (a new array)."""
        y = self._scaled(x, s, e)
        if self.identity:
            return y
        gain = self._gain(s, e)
        self.gmin = min(self.gmin, float(gain.min()))
        self.turned += int(np.count_nonzero(gain < 10 ** (-0.5 / 20)))
        y *= gain
        del gain
        over = (y > self.ceiling) | (y < -self.ceiling)  # == np.abs(y) > ceiling
        if over.any():  # interpolation edge: scale only those samples onto the ceiling
            y[over] = np.sign(y[over]) * self.ceiling
            self.residual += int(np.count_nonzero(over))
        return y

    def final_stats(self) -> dict[str, float]:
        """The limiter's stats for the last full pass (as ``limit`` reports them for its whole-array gain curve)."""
        if self.identity:
            return dict(self.stats)
        return {
            "max_gr_db": round(float(-20 * np.log10(max(self.gmin, 1e-9))), 2),
            # Share of the take turned down by more than 0.5 dB (the release tail below that is inaudible).
            # (== np.mean(gain < thr): a count of whole numbers over the length, exact in float64)
            "limited_pct": round(float(np.float64(self.turned) / self.n * 100), 3),
            "residual_samples": float(self.residual),
        }


def limit(x: np.ndarray, sr: int, ceiling: float, *, owned: bool = False) -> tuple[np.ndarray, dict[str, float]]:
    """Look-ahead peak limiter: every sample ends at or under ``ceiling``; signal under it is left exactly alone.

    The gain needed per 32-sample block is spread over the look-ahead on both sides (a minimum then a mean over
    it, so the gain is already down when a peak arrives and never above what any nearby sample needs), then
    recovers at the release rate.

    ``owned=True``: ``x`` is the caller's scratch copy and becomes the output (no second full-length array).
    Memory (2026-11-30, 2026-12-14): the block peaks and the gain curve are taken a chunk at a time, and the output is
    written chunk by chunk (into ``x`` when owned, else into one new array) -- the same operations on the same values,
    so the output is bit-identical.
    """
    x = np.asarray(x, dtype=np.float64)
    plan = _LimiterPlan(x, None, sr, ceiling)
    y = x if owned else np.empty_like(x)
    for s in range(0, len(x), _CHUNK):
        e = min(len(x), s + _CHUNK)
        y[s:e] = plan.chunk(x, s, e)
    return y, plan.final_stats()


def _write_limited(x: np.ndarray, plan: _LimiterPlan, y: np.ndarray, sr: int) -> tuple[float, float]:
    """``y[:] = limit(x * scale)`` a chunk at a time; returns (its integrated loudness, its peak), measured on the way."""
    n, hop = int(0.4 * sr), int(0.1 * sr)
    stream = len(x) >= n and hop > 0 and n % hop == 0
    acc = _KWeightedRunningSum(sr, hop) if stream else None
    plan.reset()
    peak = 0.0
    for s in range(0, len(x), _CHUNK):
        e = min(len(x), s + _CHUNK)
        seg = plan.chunk(x, s, e)
        peak = max(peak, float(np.max(np.abs(seg)))) if len(seg) else peak
        if acc is not None:
            acc.feed(seg)  # feed squares a copy of its own: seg keeps the limited values
        y[s:e] = seg
        del seg
    lufs = _lufs_from_running_sum(acc, len(x), n) if acc is not None else _integrated_lufs_whole(y, sr)
    return lufs, peak


def master(audio: np.ndarray, sr: int, *, owned: bool = False) -> tuple[np.ndarray, dict[str, float]]:
    """The full mix at the target loudness, every sample under the ceiling (two passes: the limiter takes a little).

    Memory (2026-12-14): the limiter's peaks, gain curve and output are taken a chunk at a time and the loudness of
    each pass is measured while it is written into one output array (no scaled copy, gain curve, K-weighted copies or
    running-sum array). ``owned``: the caller no longer needs ``audio`` (kept for callers; the output is always a new
    float64 array, so a float32 mix is rounded only once). Bit-identical to the whole-array master it replaces.
    """
    x = np.asarray(audio)
    if x.dtype not in (np.float64, np.float32):
        x = np.asarray(x, dtype=np.float64)
    target, ceiling = target_lufs(), 10 ** (CEILING_DBFS / 20)
    before = integrated_lufs(x, sr)
    if not math.isfinite(before):
        LAST_STATS.clear()
        return x, {}
    gain_db = target - before
    y = np.empty(len(x), dtype=np.float64)
    plan = _LimiterPlan(x, 10 ** (gain_db / 20), sr, ceiling)
    lufs_y, peak = _write_limited(x, plan, y, sr)
    short = target - lufs_y
    if short > 0.2:
        gain_db += short
        plan = _LimiterPlan(x, 10 ** (gain_db / 20), sr, ceiling)
        lufs_y, peak = _write_limited(x, plan, y, sr)
    st = plan.final_stats()
    stats = {"lufs_in": round(before, 2), "gain_db": round(gain_db, 2), "lufs_out": round(lufs_y, 2),
             "peak_dbfs": round(float(20 * np.log10(max(peak, 1e-12))), 2), **st}
    LAST_STATS.clear()
    LAST_STATS.update(stats)
    return y, stats


# --- A long take's master (2026-12-17, backing_take_storage) ------------------------------------------------------
# The same values as ``np.tanh`` + :func:`master` + the 16-bit conversion, for a mix that is read a chunk at a time from
# the disk and written to a WAV file: no full-length array, and the limiter's per-block curve is one array (a quarter
# of a byte per sample) instead of six.


def wav_writer(path: str, sr: int, samples: int):
    """A mono 16-bit WAV of known length, opened for writing (its header is final from the start)."""
    import wave

    wf = wave.open(str(path), "wb")
    wf.setnchannels(1)
    wf.setsampwidth(2)
    wf.setframerate(sr)
    wf.setnframes(int(samples))
    return wf


class _SoftClipped:
    """``np.tanh(mix)`` read a slice at a time (always a new float64 array)."""

    def __init__(self, mix):
        self.mix = mix

    def __len__(self) -> int:
        return len(self.mix)

    def __getitem__(self, key) -> np.ndarray:
        return np.asarray(np.tanh(self.mix[key]), dtype=np.float64)


_PLAN_STEP = 1 << 16  # limiter blocks handled at a time


def _block_peaks(seg: np.ndarray) -> np.ndarray:
    """The peak of |seg| in each 32-sample block, the last one padded with zeros."""
    k = (len(seg) + _BLOCK - 1) // _BLOCK
    pad = np.zeros(k * _BLOCK)
    np.abs(seg, out=pad[: len(seg)])
    return pad.reshape(k, _BLOCK).max(axis=1)


class _StreamedLimiterPlan(_LimiterPlan):
    """:class:`_LimiterPlan` from the take's unscaled block peaks, its curve built in one array.

    ``peaks * scale`` are the peaks of ``|x * scale|``: a multiplication by a positive number keeps the order of the
    rounded values, so the largest sample of a block is also its largest scaled sample.
    """

    def __init__(self, peaks: np.ndarray, n: int, scale: float, sr: int, ceiling: float):
        from scipy.ndimage import minimum_filter1d

        self.n, self.scale, self.ceiling = int(n), scale, ceiling
        nb = len(peaks)

        def need(a: int, e: int) -> np.ndarray:
            return np.minimum(1.0, ceiling / np.maximum(peaks[a:e] * scale, 1e-12))

        self.identity = all(float(need(s, min(nb, s + _PLAN_STEP)).min()) >= 1.0 for s in range(0, nb, _PLAN_STEP))
        if self.identity:
            self.stats = {"max_gr_db": 0.0, "limited_pct": 0.0, "residual_samples": 0.0}
            return
        look = max(1, int(round(LOOKAHEAD_MS * 1e-3 * sr / _BLOCK)))
        wide = look + 1  # the minimum filter's reach on both sides

        def floor(a: int, e: int) -> np.ndarray:
            """``minimum_filter1d(need, 2 * wide + 1, mode="nearest")[a:e]``, the ends held outside the take."""
            lo, hi = max(0, a), min(nb, e)
            ws, we = max(0, min(lo, nb - 1) - wide), min(nb, max(hi, 1) + wide)
            g = minimum_filter1d(need(ws, we), size=2 * wide + 1, mode="nearest")
            return g[np.clip(np.arange(a, e), 0, nb - 1) - ws]

        rel = 1.0 - math.exp(-_BLOCK / (RELEASE_MS * 1e-3 * sr))
        size = 2 * look + 1
        curve = np.empty(nb)
        prev, total = 1.0, None
        for s in range(0, nb, _PLAN_STEP):
            e = min(nb, s + _PLAN_STEP)
            # uniform_filter1d(g, size, mode="nearest")[s:e]: scipy keeps one running sum over the whole line, so it is
            # carried from step to step exactly as it adds it up.
            g = floor(s - look - 1, e + look)  # g[i] is the take's block i + s - look - 1
            steps = g[size:] - g[:-size]
            if total is None:
                first = 0.0
                for v in g[1 : 1 + size].tolist():
                    first += v
                steps[0] = first
            else:
                steps[0] += total
            run = np.cumsum(steps)
            total = float(run[-1])
            block = np.minimum(run / float(size), need(s, e)).tolist()
            for i, gi in enumerate(block):  # recover slowly, fall at once
                prev = gi if gi < prev else min(gi, prev + (1.0 - prev) * rel)
                block[i] = prev
            curve[s:e] = block
        self.curve = curve
        self.reset()

    def _gain(self, s: int, e: int) -> np.ndarray:
        a, b = max(0, s // _BLOCK - 1), min(len(self.curve), e // _BLOCK + 2)
        centers = np.arange(a, b) * _BLOCK + _BLOCK / 2.0
        return np.interp(np.arange(s, e), centers, self.curve[a:b])


def master_to_wav(mix, sr: int, path: str) -> dict[str, float]:
    """``_pcm16(master(np.tanh(mix), sr))`` written to ``path``; returns the master's stats. ``mix`` is any sliceable bus."""
    x = _SoftClipped(mix)
    n_total = len(x)
    target, ceiling = target_lufs(), 10 ** (CEILING_DBFS / 20)
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if n_total < n or hop <= 0 or n % hop:
        raise ValueError("a long take is measured in whole 100 ms hops")
    acc = _KWeightedRunningSum(sr, hop)
    peaks = np.empty((n_total + _BLOCK - 1) // _BLOCK)
    for s in range(0, n_total, _CHUNK):  # its loudness and its block peaks in one read
        seg = x[s : s + _CHUNK]
        acc.feed(seg)
        pk = _block_peaks(seg)
        peaks[s // _BLOCK : s // _BLOCK + len(pk)] = pk
    before = _lufs_from_running_sum(acc, n_total, n)
    LAST_STATS.clear()

    def write(plan) -> tuple[float, float]:
        acc, peak = _KWeightedRunningSum(sr, hop), 0.0
        with wav_writer(path, sr, n_total) as wf:
            for s in range(0, n_total, _CHUNK):
                e = min(n_total, s + _CHUNK)
                y = x[s:e] if plan is None else plan.chunk(x, s, e)
                peak = max(peak, float(np.max(np.abs(y))))
                acc.feed(y)
                wf.writeframes(memoryview((y * 32767).astype(np.int16)).cast("B"))
        return _lufs_from_running_sum(acc, n_total, n), peak

    if not math.isfinite(before):
        write(None)
        return {}
    gain_db = target - before
    plan = _StreamedLimiterPlan(peaks, n_total, 10 ** (gain_db / 20), sr, ceiling)
    lufs_y, peak = write(plan)
    short = target - lufs_y
    if short > 0.2:
        gain_db += short
        del plan
        plan = _StreamedLimiterPlan(peaks, n_total, 10 ** (gain_db / 20), sr, ceiling)
        lufs_y, peak = write(plan)
    stats = {"lufs_in": round(before, 2), "gain_db": round(gain_db, 2), "lufs_out": round(lufs_y, 2),
             "peak_dbfs": round(float(20 * np.log10(max(peak, 1e-12))), 2), **plan.final_stats()}
    LAST_STATS.update(stats)
    return stats
