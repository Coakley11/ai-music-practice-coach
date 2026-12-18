"""The Backing render's memory work (2026-12-14) changes no sample.

Every chunked / in-place stage must give exactly the values of the whole-array code it replaced: the references
below are the replaced implementations, kept here verbatim, and the golden hashes are the PCM bytes of renders made
with the unchanged code (d43d672a, Song arranger). A memory-ceiling test keeps the render's peak near the mix's own
buffers (the replaced code held about 8.5 full-length float64 arrays at its peak, the master stage).
"""
from __future__ import annotations

import gc
import hashlib
import math
import tracemalloc

import numpy as np
import pytest
from scipy.signal import lfilter

import backing_audio as ba
import backing_bass_voice as bv
import backing_eq as eq
import backing_loudness as bl

SR = 44100


# --- references: the whole-array code these stages replaced ------------------------------------------------------


def _ref_integrated_lufs(x, sr):
    y = bl._k_weight(np.asarray(x, dtype=np.float64), sr)
    n, hop = int(0.4 * sr), int(0.1 * sr)
    if len(y) < n:
        ms = float(np.mean(y ** 2)) if len(y) else 0.0
        return -0.691 + 10 * math.log10(ms) if ms > 0 else float("-inf")
    np.square(y, out=y)
    sq = np.empty(len(y) + 1)
    sq[0] = 0.0
    np.cumsum(y, out=sq[1:])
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


def _ref_limit(x, sr, ceiling):
    x = np.asarray(x, dtype=np.float64)
    nb = (len(x) + bl._BLOCK - 1) // bl._BLOCK
    pad = np.zeros(nb * bl._BLOCK)
    pad[: len(x)] = np.abs(x)
    peak = pad.reshape(nb, bl._BLOCK).max(axis=1)
    need = np.minimum(1.0, ceiling / np.maximum(peak, 1e-12))
    if float(need.min()) >= 1.0:
        return x.copy(), {"max_gr_db": 0.0, "limited_pct": 0.0, "residual_samples": 0.0}
    look = max(1, int(round(bl.LOOKAHEAD_MS * 1e-3 * sr / bl._BLOCK)))
    from scipy.ndimage import minimum_filter1d, uniform_filter1d

    g = minimum_filter1d(need, size=2 * (look + 1) + 1, mode="nearest")
    g = np.minimum(uniform_filter1d(g, size=2 * look + 1, mode="nearest"), need)
    rel = 1.0 - math.exp(-bl._BLOCK / (bl.RELEASE_MS * 1e-3 * sr))
    out = np.empty_like(g)
    prev = 1.0
    for i, gi in enumerate(g):
        prev = gi if gi < prev else min(gi, prev + (1.0 - prev) * rel)
        out[i] = prev
    centers = np.arange(nb) * bl._BLOCK + bl._BLOCK / 2.0
    gain = np.interp(np.arange(len(x)), centers, out)
    y = x * gain
    over = np.abs(y) > ceiling
    if over.any():
        y[over] = np.sign(y[over]) * ceiling
    return y, {"max_gr_db": round(float(-20 * np.log10(max(float(gain.min()), 1e-9))), 2),
               "limited_pct": round(float(np.mean(gain < 10 ** (-0.5 / 20)) * 100), 3),
               "residual_samples": float(np.count_nonzero(over))}


def _ref_master(audio, sr):
    x = np.asarray(audio, dtype=np.float64)
    target, ceiling = bl.target_lufs(), 10 ** (bl.CEILING_DBFS / 20)
    before = _ref_integrated_lufs(x, sr)
    gain_db = target - before
    y, st = _ref_limit(x * 10 ** (gain_db / 20), sr, ceiling)
    short = target - _ref_integrated_lufs(y, sr)
    if short > 0.2:
        gain_db += short
        y, st = _ref_limit(x * 10 ** (gain_db / 20), sr, ceiling)
    stats = {"lufs_in": round(before, 2), "gain_db": round(gain_db, 2), "lufs_out": round(_ref_integrated_lufs(y, sr), 2),
             "peak_dbfs": round(float(20 * np.log10(max(float(np.max(np.abs(y))), 1e-12))), 2), **st}
    return y, stats


def _ref_sounding_rms(x, sr, within_db=40.0):
    hop = max(1, int(0.05 * sr))
    m = len(x) // hop
    if m == 0:
        return 0.0
    fr = np.sqrt(np.mean(np.asarray(x[: m * hop], dtype=np.float64).reshape(m, hop) ** 2, axis=1))
    top = float(fr.max())
    if top <= 1e-9:
        return 0.0
    on = fr > top * 10 ** (-float(within_db) / 20.0)
    return float(np.sqrt(np.mean(fr[on] ** 2)))


def _music(seconds, seed, *, peaky=True, dtype=np.float64):
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    t = np.arange(n) / SR
    x = 0.08 * np.sin(2 * np.pi * 196 * t) * (1 + 0.5 * np.sin(2 * np.pi * 0.3 * t)) + rng.normal(size=n) * 0.02
    if peaky:
        for s in range(0, n, SR // 3):
            x[s: s + 300] += rng.normal(size=min(300, n - s)) * 1.5
    k = min(n, SR // 2)
    x[:k] *= np.linspace(0.0, 1.0, k)  # a fade-in: quiet blocks for the gates
    return x.astype(dtype)


# Lengths around the chunk (2**18) and block edges, and one long enough for several chunks.
LENGTHS = [SR // 3, int(0.4 * SR), int(0.4 * SR) + 1, (1 << 18) - 1, 1 << 18, (1 << 18) + 4411, 17 * SR + 123]


@pytest.mark.parametrize("n", LENGTHS + [5, 129, 1000])
def test_mean_square_is_numpys_mean_of_squares(n):
    x = np.random.default_rng(n).normal(size=n) * 0.3
    assert bl.mean_square(x) == float(np.mean(x ** 2))
    assert bl.mean_square(x, leaf=4096) == float(np.mean(x ** 2))
    assert ba._rms(x) == float(np.sqrt(np.mean(x ** 2)))
    x32 = x.astype(np.float32)
    assert bl.mean_square(x32, leaf=4096) == float(np.mean(np.asarray(x32, dtype=np.float64) ** 2))


@pytest.mark.parametrize("n", LENGTHS)
@pytest.mark.parametrize("dtype", [np.float64, np.float32])
def test_integrated_lufs_streamed_equals_the_whole_array_form(n, dtype):
    x = _music(n / SR + 1e-9, 7, dtype=dtype)[:n]
    assert bl.integrated_lufs(x, SR) == _ref_integrated_lufs(x, SR)
    silent = np.zeros(n, dtype=dtype)
    assert bl.integrated_lufs(silent, SR) == _ref_integrated_lufs(silent, SR)


@pytest.mark.parametrize("kind", ["quiet", "peaky", "very_peaky"])
def test_master_owned_and_not_owned_equal_the_whole_array_master(kind):
    x = _music(14.3, {"quiet": 1, "peaky": 2, "very_peaky": 3}[kind], peaky=kind != "quiet")
    if kind == "very_peaky":
        x[:: SR // 7] *= 9.0
    want, want_st = _ref_master(x, SR)
    keep = x.copy()
    got, got_st = bl.master(x, SR)
    assert np.array_equal(got, want) and got_st == want_st
    assert np.array_equal(x, keep)  # not owned: the caller's mix is untouched
    own, own_st = bl.master(x, SR, owned=True)
    assert np.array_equal(own, want) and own_st == want_st
    x32 = x.astype(np.float32)  # a float32 mix (MUSIC_BACKING_MIX_FLOAT32) is mastered into a float64 take
    want32, want32_st = _ref_master(x32.astype(np.float64), SR)
    got32, got32_st = bl.master(x32, SR)
    assert got32.dtype == np.float64 and np.array_equal(got32, want32) and got32_st == want32_st


@pytest.mark.parametrize("scale", [0.5, 8.0])
def test_limit_equals_the_whole_array_limiter(scale):
    x = _music(9.1, 5) * scale
    want, want_st = _ref_limit(x, SR, 0.9)
    got, got_st = bl.limit(x.copy(), SR, 0.9)
    own, own_st = bl.limit(x.copy(), SR, 0.9, owned=True)
    assert np.array_equal(got, want) and np.array_equal(own, want)
    assert got_st == want_st == own_st


@pytest.mark.parametrize("dtype", [np.float64, np.float32])
def test_sounding_rms_by_frame_blocks_equals_the_whole_array_form(dtype):
    x = _music(31.7, 11, dtype=dtype)
    x[5 * SR: 9 * SR] = 0.0  # a rest
    assert ba._sounding_rms(x, SR) == _ref_sounding_rms(x, SR)
    assert ba._sounding_rms(x[:1000], SR) == _ref_sounding_rms(x[:1000], SR)


def test_upright_bus_added_in_chunks_equals_finish_upright_bus():
    bus = _music(13.3, 3) * 0.2
    audio = _music(13.3, 4) * 0.3
    want = audio + bv.finish_upright_bus(bus, SR)
    got = audio.copy()
    bv.add_finished_upright_bus(got, bus, SR)
    assert np.array_equal(got, want)


def test_eq_apply_f64_equals_apply_of_a_float64_copy():
    x = _music(12.7, 9, dtype=np.float32)
    spec = ba._guitar_slot_eq()
    assert np.array_equal(eq.apply_f64(x, SR, spec), eq.apply(x.astype(np.float64), SR, spec))
    assert np.array_equal(eq.apply_f64(x, SR, ()), x.astype(np.float64))


def test_filtered_bus_reads_equal_the_filtered_array():
    x = _music(12.7, 9, dtype=np.float32)
    spec = ba._guitar_slot_eq()
    want = eq.apply(x.astype(np.float64), SR, spec)
    fb = eq.FilteredBus(x, SR, spec)
    assert len(fb) == len(want)
    for a, e in [(0, 10), (0, len(x)), (70_000, 400_000), (65_535, 65_537), (len(x) - 5, len(x) + 10)]:
        assert np.array_equal(fb[a:e], want[a:e])
    assert bl.mean_square(fb) == float(np.mean(want ** 2))
    fb.scale(0.37)
    want *= 0.37
    assert np.array_equal(fb[123:300_000], want[123:300_000])
    assert np.array_equal(fb.materialize(), want)


def test_pcm16_by_chunks_equals_the_whole_array_conversion():
    x = np.clip(_music(15.2, 13), -1, 1)
    assert np.array_equal(ba._pcm16(x), (x * 32767).astype(np.int16))


def _guitar_like(seconds, seed):
    rng = np.random.default_rng(seed)
    n = int(SR * seconds)
    x = np.zeros(n, dtype=np.float32)
    k = np.arange(16000)
    for t0 in range(0, max(1, n - 20000), 9000):
        f = 110 + int(rng.integers(0, 300))
        m = min(16000, n - t0)
        x[t0: t0 + m] += (0.3 * np.sin(2 * np.pi * f * k[:m] / SR) * np.exp(-k[:m] / 6000)).astype(np.float32)
    return x


@pytest.mark.parametrize("tone", ["clean", "crunch", "distorted"])
@pytest.mark.parametrize("seconds", [0.05, 1.3, 9.0, 31.7])
def test_amplify_into_equals_adding_the_whole_span_amplify(tone, seconds):
    import backing_guitar_amp as ga

    x = _guitar_like(seconds, 21)
    base = _guitar_like(seconds + 2.0, 22)  # a bus with other audio already in it
    want = base.copy()
    want[SR: SR + len(x)] += ga.amplify(x, tone, SR)
    got = base.copy()
    ga.amplify_into(got, SR, x, tone, SR)
    assert np.array_equal(got, want)


@pytest.mark.parametrize("seconds", [0.05, 9.0, 31.7])
def test_amplify_into_in_place_equals_a_new_zeroed_output(seconds):
    import backing_guitar_amp as ga

    bus = np.concatenate([np.zeros(1000, np.float32), _guitar_like(seconds, 23), np.zeros(500, np.float32)])
    want = np.zeros_like(bus)
    want[1000: len(bus) - 500] += ga.amplify(bus[1000: len(bus) - 500], "clean", SR)
    got = bus.copy()
    got[:1000] = 0.0
    got[len(bus) - 500:] = 0.0
    ga.amplify_into(got, 1000, got[1000: len(bus) - 500], "clean", SR, replace=True)
    assert np.array_equal(got, want)


def test_rock_guitar_paged_bus_behaves_as_a_float32_array():
    import backing_rock_guitar as rg

    n = 300_001
    rng = np.random.default_rng(31)
    plain = np.zeros(n, dtype=np.float32)
    paged = rg._PagedBus(n)
    for _ in range(400):
        a = int(rng.integers(0, n - 10))
        m = min(int(rng.integers(1, 9000)), n - a)
        seg = rng.normal(size=m).astype(np.float32)
        g = float(rng.random())
        plain[a: a + m] += seg * 0.7 * g
        paged[a: a + m] += seg * 0.7 * g
    assert len(paged) == n
    assert np.array_equal(paged[0:n], plain)
    assert np.array_equal(np.asarray(paged), plain)
    assert np.array_equal(paged.view(1000, 250_000)[5:70_000], plain[1005:71_000])
    assert paged.any_in(0, n) and not rg._PagedBus(n).any_in(0, n)
    assert len(paged.pages) <= (n + rg._PagedBus.PAGE - 1) // rg._PagedBus.PAGE


@pytest.mark.parametrize("n", [100, (1 << 18) - 3, 700_001])
def test_band_balance_lean_filtfilt_equals_scipy(n):
    from scipy import signal

    import backing_band_balance as bb

    x = np.random.default_rng(n).normal(size=n) * 0.2
    a_s = np.exp(-1.0 / (0.004 * SR))
    assert np.array_equal(bb._filtfilt_lean([1 - a_s], [1, -a_s], x), signal.filtfilt([1 - a_s], [1, -a_s], x))
    sos = signal.butter(2, 2500.0, "highpass", fs=SR, output="sos")
    keep = x.copy()
    assert np.array_equal(bb._sosfiltfilt_lean(sos, x), signal.sosfiltfilt(sos, x))
    assert np.array_equal(x, keep)  # the input is never filtered in place


def test_sum_bus_mean_square_equals_the_whole_sum():
    a, b = _music(13.1, 41), _music(13.1, 42) * 0.5
    assert ba._loud_mean_square(ba._SumBus(a, b)) == float(np.mean((a + b) ** 2))


# --- whole renders: PCM bytes of the unchanged code ---------------------------------------------------------------

CHORDS = ["Cmaj7", "Am7", "Dm7", "G7", "Em7", "A7", "Dm7 G7", "Cmaj7"]


def _events(n_bars=8):
    return [{"chord": CHORDS[i % len(CHORDS)], "section": "A" if i < 4 else "B", "bar_in_section": i % 4,
             "section_bars": 4} for i in range(n_bars)]


CASES = {
    "jazz_horns_l2": dict(bpm=160, loops=2, style="Jazz swing", horns=("trumpet", "tenor")),
    "rock_strings_horns": dict(bpm=120, loops=1, style="Rock groove", horns=("trumpet", "tenor"), strings=True),
    "bossa_plain": dict(bpm=130, loops=1, style="Bossa nova"),
    "funk_horns_l2": dict(bpm=104, loops=2, style="Funk groove", horns=("trumpet", "tenor", "trombone")),
}
# sha256 of the WAV bytes rendered by d43d672a (before the memory work), same inputs.
GOLDEN = {
    "jazz_horns_l2": "29c771c2aec46948961a099c784bd15a8f487b14d6f818ae993a82e4fc9d6257",
    "rock_strings_horns": "a0baded83b4fcf44ddded7b09a528c3fd1733ab1275f6b75f49011aff54379aa",
    "bossa_plain": "51a67d4b90c3218e77cc9606cf16d8552003bc61581db183b1dd32a10e059140",
    "funk_horns_l2": "b85e1cf9ef4bc5734ed712e4c9248f3fc228ee8b85e91f42c92eaeddbfd1cf26",
}


@pytest.mark.parametrize("name", sorted(CASES))
def test_render_pcm_is_bit_identical_to_the_code_before_the_memory_work(name):
    wav = ba.generate_backing_track(_events(), song_title="Memory Regression Song", song_artist="Test", **CASES[name])
    assert hashlib.sha256(wav).hexdigest() == GOLDEN[name]


def test_render_peak_stays_near_the_mix_buffers():
    """Traced peak of a warm render, in full-length float64 arrays: was ~8.5 (the master held the mix, its scaled
    copy, the K-weighted copies, the running sum and every bus: 8.58 measured here); now 3.6 (the mix, the keys, the
    drums' and the guitar's float32 buses, + fixed scratch that a 64 s take does not amortise)."""
    kw = dict(bpm=120, loops=2, style="Bossa nova", horns=("trumpet", "tenor"), song_title="Memory Regression Song",
              song_artist="Test")
    ev = _events(16)
    ba.generate_backing_track(ev, **{**kw, "loops": 1})  # warm-up: packs and caches load outside the measurement
    gc.collect()
    tracemalloc.start()
    try:
        wav = ba.generate_backing_track(ev, **kw)
        _cur, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()
    arrays = peak / ((len(wav) - 44) // 2 * 8)
    assert arrays < 4.2, f"render peak {arrays:.2f} full-length float64 arrays"


# --- MUSIC_BACKING_MIX_FLOAT32: an experiment for the owner's review, off by default ----------------------------


def test_float32_mix_is_off_by_default_and_tags_its_takes(monkeypatch):
    monkeypatch.delenv("MUSIC_BACKING_MIX_FLOAT32", raising=False)
    assert not ba.mix_float32()
    off = ba.drum_renderer_tag()
    assert "+mix32" not in off
    monkeypatch.setenv("MUSIC_BACKING_MIX_FLOAT32", "1")
    assert ba.mix_float32()
    assert ba.drum_renderer_tag() == off + "+mix32"  # a float32 take is never replayed as a float64 one


def test_float32_mix_differs_by_at_most_one_lsb(monkeypatch):
    """Measured on 38 catalog renders (2026-12-14): 0.008-0.015 % of samples differ, each by exactly 1 LSB."""
    kw = dict(bpm=120, loops=1, style="Bossa nova", horns=("trumpet", "tenor"), song_title="Memory Regression Song",
              song_artist="Test")
    monkeypatch.delenv("MUSIC_BACKING_MIX_FLOAT32", raising=False)
    a = np.frombuffer(ba.generate_backing_track(_events(), **kw)[44:], dtype=np.int16).astype(np.int32)
    monkeypatch.setenv("MUSIC_BACKING_MIX_FLOAT32", "1")
    b = np.frombuffer(ba.generate_backing_track(_events(), **kw)[44:], dtype=np.int16).astype(np.int32)
    assert len(a) == len(b)
    d = np.abs(a - b)
    assert int(d.max()) <= 1
    assert np.count_nonzero(d) <= 0.001 * len(d)
