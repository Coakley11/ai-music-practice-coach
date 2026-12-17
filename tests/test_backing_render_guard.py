"""Memory guard, memory release and spill-folder limit of the Backing renderer (2026-12-17). Synthetic data only."""

from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest

import backing_render_guard as guard
import backing_wav_runtime_cache as rc
from songs import key_state as ks

GB = 10**9
LONG = dict(bars=187, loops=10, bar_sec=3.243, style="Ballad", strings=False)  # 101 minutes


@pytest.fixture(autouse=True)
def clean(monkeypatch):
    guard._running.clear()
    guard._refusals.clear()
    monkeypatch.setattr(guard, "_relieve", lambda: None)
    yield
    guard._running.clear()
    guard._refusals.clear()


def free(monkeypatch, value):
    box = value if isinstance(value, list) else [value]
    monkeypatch.setattr(guard, "memory_now", lambda: {"free": box[0], "source": "test", "rss": 1, "limit": None})
    return box


# -- estimates: never below what was measured at 10 loops (VM, 2026-12-14) ------------------------------------
@pytest.mark.parametrize("style,bars,bpm,measured_mb", [
    ("Funk groove", 12, 100, 243), ("Jazz swing", 24, 140, 554), ("Pop groove", 36, 100, 873),
    ("Blues groove", 48, 108, 1097), ("Reggae groove", 48, 72, 1617), ("Bossa nova", 84, 120, 1696),
    ("Jewish ballad", 81, 72, 2734), ("Pop groove", 128, 88, 3538), ("Rock groove", 120, 75, 4472)])
def test_the_estimate_covers_the_measured_peak_without_wild_excess(style, bars, bpm, measured_mb, monkeypatch):
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE", "0")  # these peaks were measured rendering in memory
    est = guard.estimate_bytes(bars=bars, loops=10, bar_sec=240 / bpm, style=style)
    assert measured_mb * 1e6 <= est <= (measured_mb * 1.65e6 + guard.FIXED_BYTES) * guard.SAFETY


def test_strings_and_band_balance_raise_the_estimate(monkeypatch):
    base = guard.estimate_bytes(**LONG)
    assert guard.estimate_bytes(**{**LONG, "strings": True}) > base
    monkeypatch.setenv("MUSIC_BAND_BALANCE", "1")
    assert guard.estimate_bytes(**LONG) > base


# -- admission ----------------------------------------------------------------------------------------------
def test_a_take_that_fits_is_rendered(monkeypatch):
    free(monkeypatch, 20 * GB)
    guard._leave(guard._admit(LONG))
    assert not guard._running


def test_a_take_that_cannot_fit_is_refused_with_the_loops_that_do(monkeypatch):
    free(monkeypatch, int(1.9 * GB))
    with pytest.raises(guard.BackingRenderTooLarge) as e:
        guard._admit(LONG)
    n = e.value.max_loops
    assert 1 <= n < 10 and f"Choose {n} loop" in str(e.value) and "101 minutes" in str(e.value)
    guard._leave(guard._admit({**LONG, "loops": n}))  # the advice is true
    assert not guard._running


def test_cached_takes_are_moved_to_disk_before_refusing(monkeypatch):
    box = free(monkeypatch, [int(1.0 * GB)])
    monkeypatch.setattr(guard, "_relieve", lambda: box.__setitem__(0, 20 * GB))
    guard._leave(guard._admit(LONG))


def test_a_repeated_refusal_is_cheap_and_expires(monkeypatch):
    calls = []
    box = free(monkeypatch, [int(1.0 * GB)])
    monkeypatch.setattr(guard, "_relieve", lambda: calls.append(1))
    for _ in range(5):
        with pytest.raises(guard.BackingRenderTooLarge):
            guard._admit(LONG)
    assert len(calls) == 1
    box[0] = 20 * GB
    guard._refusals.update({k: (0.0, v[1]) for k, v in guard._refusals.items()})
    guard._leave(guard._admit(LONG))


def test_a_second_long_take_waits_for_the_first(monkeypatch):
    need = guard.estimate_bytes(**LONG)
    free(monkeypatch, int(need * 1.5) + guard.MARGIN_BYTES)
    first, order = guard._admit(LONG), []
    t = threading.Thread(target=lambda: (order.append("in"), order.append(guard._admit(LONG))))
    t.start(); time.sleep(0.3)
    assert order == ["in"]  # waiting, not refused and not started
    guard._leave(first); t.join(5)
    assert len(order) == 2


def test_waiting_ends_with_a_clear_message(monkeypatch):
    free(monkeypatch, guard.estimate_bytes(**LONG) + guard.MARGIN_BYTES + 1)
    monkeypatch.setattr(guard, "WAIT_SEC", 0.2)
    guard._admit(LONG)
    with pytest.raises(guard.BackingRenderBusy, match="press Play again"):
        guard._admit(LONG)


def test_unknown_memory_never_blocks_playing(monkeypatch):
    free(monkeypatch, None)
    guard._leave(guard._admit(LONG))


def test_a_failed_render_leaves_no_reservation_and_drops_its_buffers(monkeypatch):
    free(monkeypatch, 20 * GB)
    import gc, weakref

    class Big:  # stands for a full-length buffer
        pass

    seen = []

    @guard.guarded_render
    def render(chords, bpm=100, loops=1, style="Pop groove"):
        big = Big(); seen.append(weakref.ref(big))
        raise ValueError("cancelled")

    with pytest.raises(ValueError) as e:
        render(["C", "F"], bpm=100, loops=2)
    gc.collect()
    assert not guard._running and seen[0]() is None and e.value is not None


def test_the_render_entry_point_is_guarded_and_keeps_its_signature(monkeypatch):
    import inspect

    import backing_audio
    assert list(inspect.signature(backing_audio.generate_backing_track).parameters)[:3] == ["chords", "bpm", "loops"]
    free(monkeypatch, 10 * 1024 * 1024)
    with pytest.raises(guard.BackingRenderTooLarge):
        backing_audio.generate_backing_track(["C"] * 64, bpm=60, loops=10)


def test_switched_off_it_is_out_of_the_way(monkeypatch):
    monkeypatch.setenv("BACKING_RENDER_GUARD", "off")
    free(monkeypatch, 0)
    assert guard.guarded_render(lambda *a, **k: "ok")(["C"], loops=10) == "ok"


# -- reading the container's limit --------------------------------------------------------------------------
def test_the_tightest_container_limit_counts_and_file_cache_is_free(tmp_path):
    root, leaf = tmp_path / "cg", tmp_path / "cg" / "app" / "run"
    leaf.mkdir(parents=True)
    (tmp_path / "self").write_text("0::/app/run\n")
    for node, cap, used, cache in ((leaf, "max", 900, 0), (leaf.parent, 3000, 1500, 400)):
        (node / "memory.max").write_text(f"{cap}\n"); (node / "memory.current").write_text(f"{used}\n")
        (node / "memory.stat").write_text(f"anon 1\ninactive_file {cache}\n")
    assert guard._container_headroom(root, tmp_path / "self") == (1900, 3000)
    assert guard._container_headroom(tmp_path / "none", tmp_path / "missing") is None


def test_the_fixed_ceiling_is_used_only_without_a_container_limit(monkeypatch):
    monkeypatch.setattr(guard, "process_rss", lambda: 800 * guard._MB)
    monkeypatch.setattr(guard, "_system_free", lambda: 50 * GB)
    monkeypatch.setattr(guard, "_container_headroom", lambda: (5 * GB, 6 * GB))
    assert guard.memory_now()["free"] == 5 * GB
    monkeypatch.setattr(guard, "_container_headroom", lambda: None)
    now = guard.memory_now()
    assert (now["free"], now["source"]) == (guard.FALLBACK_CEILING_BYTES - 800 * guard._MB, "ceiling")


def test_release_memory_never_raises():
    assert guard.release_memory() in (True, False)


def test_a_refusal_message_reaches_the_page_and_other_failures_stay_generic():
    rc.note_render_error("sig", guard.BackingRenderBusy("wait"))
    assert rc.BACKING_WAV_ERRORS.pop("sig") == "wait"
    rc.note_render_error("sig", ValueError("internal detail"))
    assert "sig" not in rc.BACKING_WAV_ERRORS


def test_moving_takes_to_disk_frees_memory_and_loses_nothing(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_APP_DATA_DIR", str(tmp_path))
    cache = rc.BackingWavCache()
    takes = {("t", i): bytes([i]) * 50_000 for i in range(4)}
    for k, v in takes.items():
        cache[k] = v
    cache.pin("s", ("t", 0))
    assert cache.move_to_disk() == 200_000 and cache.memory_bytes == 0
    assert {k: cache[k] for k in takes} == takes


# -- spill folder limit -------------------------------------------------------------------------------------
@pytest.fixture
def folder(tmp_path, monkeypatch):
    monkeypatch.setenv("MUSIC_APP_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("BACKING_WAV_SPILL_MAX_MB", "1")
    monkeypatch.setattr(ks, "_spill_used", {}); monkeypatch.setattr(ks, "_spill_owned", {})
    monkeypatch.setattr(ks, "_spill_checked", [time.time() + 10**6])  # only explicit calls prune
    live = set()
    import backing_static_audio
    monkeypatch.setattr(backing_static_audio, "_session_active", lambda sid: sid in live)

    def take(n, age, kb=400):
        p = ks._backing_wav_cache_dir() / f"{n:020x}.wav"
        p.write_bytes(b"x" * kb * 1024); os.utime(p, (time.time() - age,) * 2)
        return p
    return tmp_path, take, live


def test_oldest_takes_go_first_and_the_folder_ends_under_its_limit(folder):
    _root, take, _live = folder
    files = [take(i, age=3600 * (10 - i)) for i in range(6)]
    assert ks.prune_backing_spills(force=True) > 0
    assert [p.exists() for p in files] == [False] * 4 + [True] * 2


def test_takes_of_open_sessions_and_recent_takes_are_never_removed(folder):
    _root, take, live = folder
    mine, gone, fresh, old = take(1, 90000), take(2, 80000), take(3, 60), take(4, 70000)
    live.add("open")
    ks.note_backing_spill_used(mine, "open"); ks.note_backing_spill_used(gone, "closed")
    ks._spill_used.clear()  # hours later: only the session ownership protects them
    ks.prune_backing_spills(force=True)
    assert mine.exists() and fresh.exists() and not gone.exists() and not old.exists()


def test_nothing_but_rendered_takes_is_ever_removed(folder):
    root, take, _live = folder
    keep = [root / "workspaces" / "daniel" / "media" / "recordings" / "a.wav",
            ks._backing_wav_cache_dir() / "my recording.wav", ks._backing_wav_cache_dir() / "notes.json",
            ks._backing_wav_cache_dir() / "sub" / f"{9:020x}.wav"]
    for p in keep:
        p.parent.mkdir(parents=True, exist_ok=True); p.write_bytes(b"k" * 900 * 1024); os.utime(p, (1, 1))
    for i in range(5):
        take(i, 99999)
    ks.prune_backing_spills(force=True)
    assert all(p.exists() for p in keep)


def test_a_published_player_file_survives_the_removal_of_its_take(folder):
    root, take, _live = folder
    src = take(1, 99999, kb=1500); link = root / "player.wav"; os.link(src, link)
    ks.prune_backing_spills(force=True)
    assert not src.exists() and link.stat().st_size == 1500 * 1024


def test_a_take_removed_from_disk_is_a_plain_cache_miss(folder):
    root, _take, _live = folder
    cache = rc.BackingWavCache(); cache["a"] = b"1" * 1_200_000; cache.move_to_disk()
    path = ks.backing_wav_spill_path("a"); os.utime(path, (1, 1)); ks._spill_used.clear()
    ks.prune_backing_spills(force=True)
    assert not Path(path).exists() and cache.get("a") is None and "a" not in cache


def test_pinned_takes_belong_to_their_session(folder):
    _root, _take, live = folder
    live.add("s1"); rc.pin_session_takes("sig-x", None, owner="s1")
    assert Path(ks.backing_wav_spill_path("sig-x")).name in ks._live_spill_names()


def test_a_long_take_is_admitted_on_its_scratch_disk_estimate(monkeypatch):
    """Takes that render from scratch disk are estimated by what they hold in memory then (12-17), not by the in-memory peak."""
    import backing_render_guard as guard
    import backing_take_storage as storage

    take = dict(bars=165, loops=10, bar_sec=60.0 / 74 * 4, style="Pop groove")
    monkeypatch.setattr(storage, "wanted", lambda samples: "")
    in_memory = guard.estimate_bytes(**take)
    monkeypatch.setattr(storage, "wanted", lambda samples: "paged")
    paged = guard.estimate_bytes(**take)
    assert paged < in_memory / 3
    assert paged < 2_000 * 1024 * 1024  # New York State of Mind at 10 loops fits a 2.7 GB server beside a 0.9 GB base
