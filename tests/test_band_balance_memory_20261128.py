"""Band balance (MUSIC_BAND_BALANCE) without the memory spike that was the leading suspect for the Music Dev outage
of 2026-11-28 -- and without changing a single sample of what it plays.

Measured before the fix (tracemalloc, in copies of one full-length float64 buffer of the take): the spike limiter
held 9.1 copies at its peak, the whole drum placement 10.1, and a whole render with band balance on 15.1 against
8.3 with it off -- about 1.57 GB instead of 0.86 GB for a 308 s take, growing with every loop. After: 5.0, 6.0 and
10.3. The arithmetic is the original's, so takes are byte-identical (the take tag "+bal1" is unchanged).

The reference functions below are verbatim copies of the 0fdbc093 code, kept so the equality is checked against
the real original rather than against a re-derivation.
"""

from __future__ import annotations

import math
import tracemalloc

import numpy as np
import pytest
from scipy import signal

import backing_band_balance as bb
import backing_loudness as bl

SR = 44100


# --- verbatim originals (0fdbc093) ---------------------------------------------------------------------------------


def _ref_soften_spikes(x, sr, *, threshold_db=bb.SPIKE_THRESHOLD_DB, ratio=bb.SPIKE_RATIO):
    sos = signal.butter(2, bb.SPLIT_HZ, "highpass", fs=sr, output="sos")
    hf = signal.sosfiltfilt(sos, x)
    low = x - hf
    rect = np.abs(hf)
    rms = float(np.sqrt(np.mean(hf ** 2)))
    if rms <= 1e-12:
        return x
    from scipy.ndimage import maximum_filter1d

    hold = maximum_filter1d(rect, size=max(3, int(bb._LOOKAHEAD_SEC * sr)), mode="nearest")
    a_rel = np.exp(-1.0 / (bb._RELEASE_SEC * sr))
    env = np.maximum(hold, signal.lfilter([1 - a_rel], [1, -a_rel], hold))
    thr = rms * 10 ** (threshold_db / 20.0)
    over = env > thr
    gain = np.ones_like(env)
    gain[over] = (thr / env[over]) ** (1.0 - 1.0 / ratio)
    a_s = np.exp(-1.0 / (bb._ATTACK_SEC * sr))
    gain = signal.filtfilt([1 - a_s], [1, -a_s], gain)
    return low + hf * np.minimum(gain, 1.0)


def _ref_integrated_lufs(x, sr):
    y = bl._k_weight(np.asarray(x, dtype=np.float64), sr)
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(y) < n:
        ms = float(np.mean(y ** 2)) if len(y) else 0.0
        return -0.691 + 10 * math.log10(ms) if ms > 0 else float("-inf")
    sq = np.concatenate([[0.0], np.cumsum(y ** 2)])
    starts = np.arange(0, len(y) - n + 1, hop)
    blocks = (sq[starts + n] - sq[starts]) / n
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


def _ref_lufs(x, sr):
    v = float(_ref_integrated_lufs(np.asarray(x, dtype=np.float64), sr))
    return v if np.isfinite(v) else -99.0


def _ref_place_drums(drum_bus, music, sr, *, style, intensity="Medium"):
    x = np.asarray(drum_bus, dtype=np.float64)
    stats = {"drums_lu_before": None, "drums_lu_after": None, "drum_gain_db": 0.0}
    if not np.any(x):
        return x, stats
    x = bb._high_shelf(x, sr, bb.SHELF_HZ, bb.SHELF_DB.get(style, bb.DEFAULT_SHELF_DB))
    x = _ref_soften_spikes(x, sr)
    l_music = _ref_lufs(music, sr)
    if l_music <= -90:
        return x, stats
    before = _ref_lufs(x, sr) - l_music
    target = bb.TARGET_LU.get(style, bb.DEFAULT_TARGET_LU) + bb.INTENSITY_LU_BY_STYLE.get(style, bb.INTENSITY_LU).get(str(intensity), 0.0)
    cut_db = float(np.clip(target - before, -bb.MAX_CUT_DB, 0.0))
    x = x * 10 ** (cut_db / 20.0)
    stats.update(drums_lu_before=round(before, 2), drums_lu_after=round(before + cut_db, 2), drum_gain_db=round(cut_db, 2))
    return x, stats


# --- signals --------------------------------------------------------------------------------------------------------


def _drums(seconds: float, seed: int) -> np.ndarray:
    """Noise with sharp clicks: something for the spike limiter to pull in."""
    rng = np.random.default_rng(seed)
    x = rng.standard_normal(int(seconds * SR)) * 0.03
    for t in rng.integers(0, len(x) - 50, size=int(seconds * 4)):
        x[t:t + 20] += rng.choice([-1.0, 1.0]) * np.linspace(0.9, 0.0, 20)
    return x


def _music(seconds: float, seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed + 1000)
    t = np.arange(int(seconds * SR)) / SR
    return 0.2 * np.sin(2 * np.pi * 220 * t) + rng.standard_normal(len(t)) * 0.02


# --- exactly the same sound -----------------------------------------------------------------------------------------


@pytest.mark.parametrize("seed", [0, 1, 2])
def test_the_spike_limiter_is_bit_identical_to_the_original(seed):
    x = _drums(3.0, seed)
    assert np.array_equal(bb.soften_spikes(x, SR), _ref_soften_spikes(x, SR))


def test_a_silent_high_band_still_returns_the_input_itself():
    x = np.full(SR, 0.1)  # DC: no high band at all
    assert bb.soften_spikes(x, SR) is x


@pytest.mark.parametrize("seconds", [0.0, 0.2, 0.39, 0.4, 2.5, 7.3])
def test_the_loudness_meter_is_bit_identical_to_the_original(seconds):
    x = _music(seconds, 3)
    assert bl.integrated_lufs(x, SR) == _ref_integrated_lufs(x, SR) or (
        math.isinf(bl.integrated_lufs(x, SR)) and math.isinf(_ref_integrated_lufs(x, SR)))


def test_the_loudness_meter_never_changes_its_input():
    x = _music(2.0, 4)
    before = x.copy()
    bl.integrated_lufs(x, SR)
    assert np.array_equal(x, before)


@pytest.mark.parametrize("style", ["Jazz swing", "Bossa nova", "Samba", bb.SAMBA_ENSEMBLE, "Rock groove", "Pop groove"])
@pytest.mark.parametrize("intensity", ["Light", "Medium", "Heavy"])
def test_drum_placement_is_bit_identical_to_the_original(style, intensity):
    d, m = _drums(3.0, 5), _music(3.0, 5)
    want, want_stats = _ref_place_drums(d, m, SR, style=style, intensity=intensity)
    got, got_stats = bb.place_drums(d, m, SR, style=style, intensity=intensity)
    assert np.array_equal(got, want) and got_stats == want_stats
    # the caller's path: the music measured first and passed as a number
    got2, got2_stats = bb.place_drums(d, None, SR, style=style, intensity=intensity, music_lufs=bb.music_loudness(m, SR))
    assert np.array_equal(got2, want) and got2_stats == want_stats


def test_drum_placement_never_scales_the_callers_array():
    d = np.full(SR, 0.1)  # no spikes: soften_spikes hands the array straight back
    keep = d.copy()
    out, _ = bb.place_drums(d, None, SR, style="Rock groove", music_lufs=-60.0)
    assert np.array_equal(d, keep)
    assert out is not d


def test_the_render_measures_the_music_and_releases_it_before_the_drums():
    import inspect

    import backing_audio as ba

    src = inspect.getsource(ba)
    i = src.index("_bb.place_drums(")
    block = src[i - 900:i + 400]
    assert "_music += _bus" in block and "_music = _music + _bus" not in block
    assert "del _music" in block[:block.index("_bb.place_drums(")]
    assert "music_lufs=_music_lufs" in block
    assert "drum_bus = None" in block[block.index("_bb.place_drums("):]


# --- memory: a bounded number of copies, whatever the length ------------------------------------------------------


def _peak_buffers(fn, n: int) -> float:
    tracemalloc.start()
    try:
        tracemalloc.reset_peak()
        base = tracemalloc.get_traced_memory()[0]
        fn()
        peak = tracemalloc.get_traced_memory()[1] - base
    finally:
        tracemalloc.stop()
    return peak / (n * 8)


@pytest.mark.parametrize("seconds", [6.0, 24.0])  # a short song and one four times as long: the same few copies
def test_the_spike_limiter_holds_at_most_six_copies(seconds):
    x = _drums(seconds, 6)
    assert _peak_buffers(lambda: bb.soften_spikes(x, SR), len(x)) <= 6.0  # was 9.1


@pytest.mark.parametrize("seconds", [6.0, 24.0])
def test_drum_placement_holds_at_most_seven_copies(seconds):
    d, m = _drums(seconds, 7), _music(seconds, 7)
    lufs = bb.music_loudness(m, SR)
    assert _peak_buffers(lambda: bb.place_drums(d, None, SR, style="Jazz swing", music_lufs=lufs), len(d)) <= 7.0  # was 10.1


def _render_peak(monkeypatch, *, balance: bool, loops: int) -> float:
    for k, v in {"MUSIC_DRUM_KIT_V2": "1", "MUSIC_PIANO_V2": "recorded", "MUSIC_UPRIGHT_BASS": "recorded",
                 "MUSIC_BACKING_LOUDNESS": "match"}.items():
        monkeypatch.setenv(k, v)
    if balance:
        monkeypatch.setenv("MUSIC_BAND_BALANCE", "1")
    else:
        monkeypatch.delenv("MUSIC_BAND_BALANCE", raising=False)
    import backing_audio as ba

    chords = ["Dm7", "G7", "Cmaj7", "Cmaj7"]
    ba.generate_backing_track(chords, bpm=120, loops=1, style="Jazz swing")  # sample packs into their caches first
    n = int((2.0 * len(chords) * loops + 1) * SR)  # 120 bpm 4/4: 2 s a bar, + the 1 s tail
    return _peak_buffers(lambda: ba.generate_backing_track(chords, bpm=120, loops=loops, style="Jazz swing"), n)


def test_band_balance_costs_a_few_copies_not_seven_and_repeated_loops_do_not_grow_it(monkeypatch):
    """Long takes and repeated loops: the copies per sample stay the same, so memory only grows with the length."""
    off = _render_peak(monkeypatch, balance=False, loops=4)
    on_short = _render_peak(monkeypatch, balance=True, loops=1)
    on_long = _render_peak(monkeypatch, balance=True, loops=4)
    assert on_long - off <= 3.5, (off, on_long)  # was about 6.8 copies more than with band balance off
    assert on_long <= on_short * 1.25 + 0.5, (on_short, on_long)  # four times the loops: no more copies per sample
