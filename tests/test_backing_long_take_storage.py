"""A long take rendered from scratch disk (backing_take_storage, off by default) is the same take, bit for bit."""

from __future__ import annotations

import hashlib
import os

import numpy as np
import pytest

import backing_audio as ba
import backing_loudness as bl
import backing_take_storage as ts

CHORDS = ["Cmaj7", "Am7", "Dm7", "G7", "Em7", "A7", "Dm7 G7", "Cmaj7"]


def _events(n_bars=8):
    return [{"chord": CHORDS[i % len(CHORDS)], "section": "A" if i < 4 else "B", "bar_in_section": i % 4, "section_bars": 4}
            for i in range(n_bars)]


CASES = {
    "jazz_horns": dict(bpm=160, loops=2, style="Jazz swing", horns=("trumpet", "tenor")),
    "rock_strings_horns": dict(bpm=120, loops=1, style="Rock groove", horns=("trumpet", "tenor"), strings=True),
    "ballad": dict(bpm=84, loops=2, style="Ballad"),
}


def _render(**kw):
    wav = ba.generate_backing_track(_events(), song_title="Memory Regression Song", song_artist="Test", **kw)
    stats = {k: v for k, v in ba.LAST_MIX_STATS.items()}
    return wav, stats


def _on(monkeypatch, tmp_path, kind, ram_mb="16", min_mb="0"):
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE", kind)
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE_MIN_MB", min_mb)
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE_RAM_MB", ram_mb)
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE_DIR", str(tmp_path))
    monkeypatch.setattr(ts, "ram_file_system", lambda _p: False)


KINDS = ["paged"] + (["memmap"] if os.name == "posix" else [])


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("name", sorted(CASES))
def test_same_bytes_and_stats_as_in_memory(monkeypatch, tmp_path, kind, name):
    monkeypatch.delenv("MUSIC_BACKING_LONG_TAKE", raising=False)
    want, want_stats = _render(**CASES[name])
    _on(monkeypatch, tmp_path, kind)
    got, stats = _render(**CASES[name])
    assert ts.LAST_STORAGE_STATS["mode"] == kind
    assert hashlib.sha256(got).hexdigest() == hashlib.sha256(want).hexdigest()
    assert stats == want_stats
    assert list(tmp_path.iterdir()) == [], "nothing is left on the disk"
    assert ts.live_disk_bytes() == 0


def test_file_output_is_the_same_take_and_appears_whole(monkeypatch, tmp_path):
    want, _ = _render(**CASES["ballad"])
    out = tmp_path / "out"
    out.mkdir()
    args = dict(song_title="Memory Regression Song", song_artist="Test", **CASES["ballad"])
    assert ba.generate_backing_track_to_file(out / "ram.wav", _events(), **args) == len(want)  # switched off: as before
    _on(monkeypatch, tmp_path / "scratch", "paged")
    ba.generate_backing_track_to_file(out / "disk.wav", _events(), **args)
    assert (out / "ram.wav").read_bytes() == want and (out / "disk.wav").read_bytes() == want
    assert sorted(p.name for p in out.iterdir()) == ["disk.wav", "ram.wav"]


def test_a_failed_render_leaves_nothing(monkeypatch, tmp_path):
    _on(monkeypatch, tmp_path, "paged")
    monkeypatch.setattr(bl, "_lufs_from_running_sum", lambda *_a: (_ for _ in ()).throw(RuntimeError("stopped")))
    with pytest.raises(RuntimeError):
        _render(**CASES["ballad"])
    assert list(tmp_path.iterdir()) == [] and ts.active() is None and ts.live_disk_bytes() == 0


def test_off_short_or_on_a_ram_disk_stays_in_memory(monkeypatch, tmp_path):
    monkeypatch.delenv("MUSIC_BACKING_LONG_TAKE", raising=False)
    assert ts.wanted(10**9) == ""
    _on(monkeypatch, tmp_path, "paged", min_mb="600")
    assert ts.wanted(10**6) == "" and ts.wanted(3 * 10**7) == "paged"
    monkeypatch.setattr(ts, "ram_file_system", lambda _p: True)
    assert ts.wanted(3 * 10**7) == ""


@pytest.mark.parametrize("dtype", [np.float64, np.float32])
def test_paged_bus_behaves_like_an_array(tmp_path, dtype):
    rng = np.random.default_rng(5)
    n = ts.PAGE * 9 + 1234
    store = ts.TakeStorage("paged", folder=str(tmp_path), ram_bytes=3 * ts.PAGE * 8)
    bus, ref = store.zeros(n, dtype), np.zeros(n, dtype=dtype)
    other, oref = store.zeros(n, np.float32), np.zeros(n, dtype=np.float32)
    for _ in range(120):
        a = int(rng.integers(0, n - 1))
        e = min(n, a + int(rng.integers(1, ts.PAGE * 2)))
        x = rng.standard_normal(e - a)
        bus[a:e] += x * 0.3
        ref[a:e] += x * 0.3
        if rng.random() < 0.3:
            other[a:e] += x
            oref[a:e] += x
        if rng.random() < 0.15:
            g = float(rng.random())
            bus *= g
            ref *= g
        if rng.random() < 0.1:
            bus[a:e] = 0.0
            ref[a:e] = 0.0
    bus += other
    ref += oref
    assert np.array_equal(np.asarray(bus), ref)
    assert store.stats["written"] > 0 and store.stats["peak_held"] <= 4 * ts.PAGE * 8
    assert bus.any_in(0, n) == bool(ref.any())
    store.close()
    assert list(tmp_path.iterdir()) == []


def test_streamed_limiter_curve_is_the_whole_array_curve(monkeypatch):
    rng = np.random.default_rng(3)
    n = 700_013
    x = np.tanh(rng.standard_normal(n) * 0.25 * (1 + np.sin(np.arange(n) / 90000.0)))
    peaks = np.concatenate([bl._block_peaks(x[s : s + bl._CHUNK]) for s in range(0, n, bl._CHUNK)])
    monkeypatch.setattr(bl, "_PLAN_STEP", 5000)
    for scale in (0.4, 1.3, 2.7):
        a = bl._LimiterPlan(x, scale, 44100, 0.89)
        b = bl._StreamedLimiterPlan(peaks, n, scale, 44100, 0.89)
        assert a.identity == b.identity
        for s in range(0, n, bl._CHUNK):
            e = min(n, s + bl._CHUNK)
            assert np.array_equal(a.chunk(x, s, e), b.chunk(x, s, e))
        assert a.final_stats() == b.final_stats()
