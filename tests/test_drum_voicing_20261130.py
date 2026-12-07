"""The recorded kit's place in the band, memory-light (user, 2026-11-30): a per-hit high shelf (cached with the hit),
the kit's own float32 bus turned DOWN in place to the style's level against the harmony instruments, measured in
chunks -- Band Balance's intent without its full-length float64 copies. And the streamed loudness it relies on."""
import os

import numpy as np
import pytest

import backing_band_balance as bb
import backing_drum_voicing as dv
import backing_loudness as bl

SR = 44100


@pytest.fixture
def env(monkeypatch):
    for k in ("MUSIC_DRUM_KIT_V2", "MUSIC_BAND_BALANCE", "MUSIC_DRUM_VOICING"):
        monkeypatch.delenv(k, raising=False)
    return monkeypatch


# --- streamed loudness == integrated loudness of the sum ------------------------------------------------------------


@pytest.mark.parametrize("seconds", [0.3, 0.45, 7.9, 8.0, 8.05, 23.3])
def test_streamed_loudness_equals_the_full_sum(seconds):
    rng = np.random.default_rng(7)
    n = int(seconds * SR)
    a = rng.normal(size=n) * 0.05
    b = np.sin(np.arange(n) / SR * 2 * np.pi * 330.0) * 0.2
    c = np.zeros(n, dtype=np.float32)
    c[: n // 3] = 0.1
    want = bl.integrated_lufs(a + b + c, SR)
    got = bl.integrated_lufs_of_sum([a, b, c, None], SR)
    assert got == pytest.approx(want, abs=1e-9)


def test_streamed_loudness_of_silence_and_nothing():
    assert bl.integrated_lufs_of_sum([], SR) == float("-inf")
    assert bl.integrated_lufs_of_sum([np.zeros(SR * 3)], SR) == float("-inf")


# --- switches -----------------------------------------------------------------------------------------------------


def test_on_with_the_recorded_kit_only(env):
    env.setenv("MUSIC_DRUM_KIT_V2", "0")  # the kit is on by default since BE2 batch 1
    assert not dv.enabled()
    env.setenv("MUSIC_DRUM_KIT_V2", "1")
    assert dv.enabled() and dv.renderer_tag() == f"+dv{dv.VERSION}"
    env.setenv("MUSIC_DRUM_VOICING", "0")
    assert not dv.enabled() and dv.renderer_tag() == ""


def test_steps_aside_for_band_balance(env):
    env.setenv("MUSIC_DRUM_KIT_V2", "1")
    env.setenv("MUSIC_BAND_BALANCE", "1")
    assert not dv.enabled()


# --- level: down only, at most the cap, to the style's target ------------------------------------------------------


def _music(n):
    t = np.arange(n) / SR
    return [0.2 * np.sin(2 * np.pi * 110 * t), 0.15 * np.sin(2 * np.pi * 440 * t)]


def _drums(n, amp):
    rng = np.random.default_rng(3)
    x = np.zeros(n, dtype=np.float32)
    for s in range(0, n, SR // 2):
        e = min(n, s + 2000)
        x[s:e] = (rng.normal(size=e - s) * amp).astype(np.float32)
    return x


def test_loud_drums_come_down_to_the_target():
    n = SR * 12
    music, drums = _music(n), _drums(n, 0.9)
    stats = dv.place_drums_in_place(drums, music, SR, style="Jazz swing")
    after = bl.integrated_lufs_of_sum([drums], SR) - bl.integrated_lufs_of_sum(music, SR)
    if stats["dv_drum_gain_db"] > -bb.MAX_CUT_DB + 1e-6:
        assert after == pytest.approx(dv.target_lu("Jazz swing"), abs=0.05)
    assert stats["dv_drum_gain_db"] <= 0.0


def test_quiet_drums_are_never_raised():
    n = SR * 12
    music, drums = _music(n), _drums(n, 0.002)
    before = drums.copy()
    stats = dv.place_drums_in_place(drums, music, SR, style="Rock groove")
    assert stats["dv_drum_gain_db"] == 0.0 and np.array_equal(drums, before)


def test_the_cut_is_capped():
    n = SR * 12
    music, drums = _music(n), _drums(n, 30.0)
    stats = dv.place_drums_in_place(drums, music, SR, style="Ballad")
    assert stats["dv_drum_gain_db"] == pytest.approx(-bb.MAX_CUT_DB)


def test_intensity_moves_the_target_a_little():
    assert dv.target_lu("Pop groove", "Heavy") > dv.target_lu("Pop groove", "Medium") > dv.target_lu("Pop groove", "Light")
    assert dv.target_lu("Ballad") < dv.target_lu("Jazz swing")


def test_the_bus_stays_float32_and_in_place():
    n = SR * 6
    drums = _drums(n, 0.9)
    ident = id(drums)
    dv.place_drums_in_place(drums, _music(n), SR, style="Pop groove")
    assert drums.dtype == np.float32 and id(drums) == ident


# --- brightness: the style's shelf on each hit ----------------------------------------------------------------------


def _band_rms(x, lo, hi):
    from scipy import signal

    y = signal.sosfilt(signal.butter(4, [lo, hi], "bandpass", fs=SR, output="sos"), x)
    return float(np.sqrt(np.mean(y ** 2)))


def test_the_shelf_calms_the_top_and_leaves_the_body():
    rng = np.random.default_rng(5)
    hit = (rng.normal(size=SR // 2) * np.exp(-np.arange(SR // 2) / SR * 8)).astype(np.float32)
    out = dv.voice_sample(hit, "Jazz swing", SR)
    top = 20 * np.log10(_band_rms(out, 9000, 15000) / _band_rms(hit, 9000, 15000))
    body = 20 * np.log10(_band_rms(out, 200, 1500) / _band_rms(hit, 200, 1500))
    assert top == pytest.approx(dv.shelf_db("Jazz swing"), abs=0.6)
    assert abs(body) < 0.3
    assert out.dtype == np.float32


def test_recorded_hits_are_cached_separately_with_and_without_voicing(env):
    import backing_drum_samples as ds

    folder, mode = ds.pack_settings()
    if not folder:
        pytest.skip("no recorded drum pack")
    pack = ds.SamplePack(folder, mode)
    if not pack.has("ride"):
        pytest.skip("pack has no ride")
    env.setenv("MUSIC_DRUM_KIT_V2", "1")
    env.setenv("MUSIC_DRUM_VOICING", "0")
    plain = pack.hit("ride", 0.8, 0, SR, "Jazz swing")
    env.setenv("MUSIC_DRUM_VOICING", "1")
    voiced = pack.hit("ride", 0.8, 0, SR, "Jazz swing")
    assert plain is not voiced and not np.array_equal(plain, voiced)
    assert _band_rms(voiced, 9000, 15000) < _band_rms(plain, 9000, 15000)
