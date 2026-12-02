"""The master stage uses less memory and sounds exactly the same (2026-11-30).

The limiter reuses its scratch copies (the scaled input becomes the output, the padded peak buffer is released at
once, the first pass is dropped before a second one). The output must be bit-identical to the implementation it
replaced, which is kept here as the reference."""
import math

import numpy as np
import pytest

import backing_loudness as bl

SR = 44100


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
    before = bl.integrated_lufs(x, sr)
    gain_db = target - before
    y, st = _ref_limit(x * 10 ** (gain_db / 20), sr, ceiling)
    short = target - bl.integrated_lufs(y, sr)
    if short > 0.2:
        gain_db += short
        y, st = _ref_limit(x * 10 ** (gain_db / 20), sr, ceiling)
    return y, st


def _signal(kind):
    rng = np.random.default_rng({"gentle": 1, "peaky": 2, "very_peaky": 3}[kind])
    n = SR * 6
    t = np.arange(n) / SR
    x = 0.05 * np.sin(2 * np.pi * 220 * t) + rng.normal(size=n) * 0.01
    if kind != "gentle":
        for s in range(0, n, SR // (2 if kind == "peaky" else 8)):
            x[s: s + 200] += rng.normal(size=min(200, n - s)) * (0.6 if kind == "peaky" else 2.5)
    return x


@pytest.mark.parametrize("kind", ["gentle", "peaky", "very_peaky"])
def test_master_is_bit_identical_to_the_previous_one(kind):
    x = _signal(kind)
    keep = x.copy()
    want, want_st = _ref_master(x, SR)
    got, got_st = bl.master(x, SR)
    assert np.array_equal(got, want)
    for k, v in want_st.items():
        assert got_st[k] == v
    assert np.array_equal(x, keep)  # the caller's mix is never modified


@pytest.mark.parametrize("kind", ["gentle", "peaky", "very_peaky"])
def test_limit_is_bit_identical_owned_or_not(kind):
    x = _signal(kind) * 8.0
    want, want_st = _ref_limit(x, SR, 0.9)
    got, got_st = bl.limit(x.copy(), SR, 0.9)
    own, own_st = bl.limit(x.copy(), SR, 0.9, owned=True)
    assert np.array_equal(got, want) and np.array_equal(own, want)
    assert got_st == want_st == own_st


def test_limit_does_not_touch_an_input_it_does_not_own():
    x = _signal("peaky") * 8.0
    keep = x.copy()
    bl.limit(x, SR, 0.9)
    assert np.array_equal(x, keep)
