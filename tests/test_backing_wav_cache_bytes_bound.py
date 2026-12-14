"""The process-wide backing WAV cache is bounded by bytes (LRU) and loses nothing it evicts.

Hosted Dev was killed after a 50-minute session (12-14): the cache held up to 12 loops-10
takes of 87-137 MB each. It is now bounded by bytes too; an evicted take moves to its disk
spill and is read back from there, so the bound never makes a take disappear (no re-render,
no silent player). The take a session plays or builds is pinned and leaves memory last.
"""
from __future__ import annotations

import threading
import time
from concurrent.futures import Future
from pathlib import Path

import pytest

import backing_wav_runtime_cache as rc
from backing_wav_runtime_cache import BackingWavCache

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture()
def spill_dir(tmp_path: Path):
    d = tmp_path / "spill"
    d.mkdir()
    return d


def _cache(spill_dir: Path, *, max_bytes: int = 100, max_entries: int = 12, pinned_max: int | None = None,
           writes: list | None = None) -> BackingWavCache:
    def path_for(sig):
        return spill_dir / (f"{abs(hash(repr(sig)))}.wav")

    def write(path, payload):
        if writes is not None:
            writes.append(Path(path).name)
        Path(path).write_bytes(payload)

    return BackingWavCache(max_bytes=max_bytes, max_entries=max_entries, pinned_max_bytes=pinned_max,
                           spill_path=path_for, spill_write=write)


def test_bytes_bound_evicts_least_recently_used(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100)
    c["a"] = b"a" * 40
    c["b"] = b"b" * 40
    assert c.get("a") == b"a" * 40          # a becomes most recent
    c["c"] = b"c" * 40                      # 120 > 100: b (least recent) leaves memory
    assert c.memory_keys() == ["a", "c"]
    assert c.memory_bytes == 80
    assert c.disk_keys() == ["b"]


def test_entry_count_cap_still_applies(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=10_000, max_entries=3)
    for i in range(5):
        c[i] = bytes([i]) * 10
    assert c.memory_keys() == [2, 3, 4]
    assert set(c.keys()) == {0, 1, 2, 3, 4}


def test_just_stored_entry_is_never_evicted_by_its_own_insertion(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100)
    c["old"] = b"o" * 50
    c["big"] = b"B" * 500                   # alone above the budget
    assert c.memory_keys() == ["big"]
    assert c.get("big") == b"B" * 500
    assert c.get("old") == b"o" * 50         # read back from disk


def test_evicted_take_is_still_reachable_with_identical_bytes(spill_dir: Path) -> None:
    writes: list = []
    c = _cache(spill_dir, max_bytes=100, writes=writes)
    payload = b"RIFF" + b"x" * 60
    c["sig"] = payload
    c["other"] = b"y" * 90
    assert "sig" in c
    assert "sig" in list(c.keys())
    assert len(c) == 2
    assert c.size_of("sig") == len(payload)
    assert writes, "an evicted take that was not on disk yet is spilled"
    assert c["sig"] == payload               # disk read, size-checked
    assert c.memory_keys()[-1] == "sig"      # back in memory as most recent
    assert c.stats["disk_hits"] == 1


def test_existing_spill_is_reused_without_writing(spill_dir: Path) -> None:
    writes: list = []
    c = _cache(spill_dir, max_bytes=100, writes=writes)
    payload = b"z" * 70
    c._spill_path("sig").write_bytes(payload)  # the app already spilled this take
    c["sig"] = payload
    c["other"] = b"y" * 90
    assert writes == []
    assert c.get("sig") == payload


def test_missing_or_changed_spill_is_a_miss_not_wrong_audio(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100)
    c["gone"] = b"g" * 60
    c["changed"] = b"c" * 60
    c["new"] = b"n" * 90
    c._spill_path("gone").unlink()
    c._spill_path("changed").write_bytes(b"different length")
    assert "gone" not in c
    assert c.get("gone") is None
    assert c.get("changed") is None
    assert "changed" not in c


def test_pop_and_del_remove_every_tier(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100)
    c["a"] = b"a" * 60
    c["b"] = b"b" * 60
    assert c.disk_keys() == ["a"]
    assert c.pop("a") == b"a" * 60
    assert "a" not in c
    assert c.pop("a", None) is None
    del c["b"]
    assert "b" not in c
    with pytest.raises(KeyError):
        del c["b"]


def test_pinned_take_leaves_memory_last(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100, pinned_max=150)
    c["playing"] = b"p" * 40
    c.pin("session-1", "playing")
    c["n1"] = b"1" * 40
    c["n2"] = b"2" * 40                      # 120 > 100: n1 goes, the older pinned take stays
    assert c.memory_keys() == ["playing", "n2"]
    c["n3"] = b"3" * 40
    assert c.memory_keys() == ["playing", "n3"]


def test_pinned_takes_are_bounded_by_the_pinned_ceiling(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100, pinned_max=100)
    for i in range(4):
        c[f"p{i}"] = bytes([65 + i]) * 40
        c.pin(f"session-{i}", f"p{i}")
    assert c.memory_bytes <= 100
    for i in range(4):
        assert c.get(f"p{i}") == bytes([65 + i]) * 40   # every pinned take is still reachable


def test_pins_lapse_and_are_replaced_per_owner(spill_dir: Path) -> None:
    c = _cache(spill_dir)
    c.pin("s", "a", "b", ttl=60)
    assert c.pinned() == frozenset({"a", "b"})
    c.pin("s", "c", None, ttl=60)
    assert c.pinned() == frozenset({"c"})
    c.pin("t", "d", ttl=0.01)
    time.sleep(0.03)
    assert c.pinned() == frozenset({"c"})
    c.unpin("s")
    assert c.pinned() == frozenset()


def test_install_if_absent_is_check_and_set(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=100)
    assert c.install_if_absent("k", b"first")
    assert not c.install_if_absent("k", b"second")
    assert c["k"] == b"first"
    c["x"] = b"x" * 99                       # k moves to disk; still counts as present
    assert not c.install_if_absent("k", b"third")


def test_concurrent_installs_reads_and_evictions(spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=2_000, max_entries=6)
    errors: list = []
    payloads = {f"k{i}": bytes([i % 256]) * (200 + i) for i in range(40)}

    def worker(offset: int) -> None:
        try:
            for j in range(200):
                key = f"k{(j + offset) % 40}"
                if j % 3 == 0:
                    c[key] = payloads[key]
                elif j % 3 == 1:
                    c.install_if_absent(key, payloads[key])
                else:
                    got = c.get(key)
                    assert got is None or got == payloads[key]
                    list(c.keys())
                    _ = key in c
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(n * 7,)) for n in range(8)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert errors == []
    largest = max(len(v) for v in payloads.values())
    assert c.memory_bytes <= 2_000 + largest
    assert len(c.memory_keys()) <= 6
    for key in list(c.keys()):
        assert c.get(key) == payloads[key]


def test_install_when_done_installs_and_releases_the_job(monkeypatch, spill_dir: Path) -> None:
    c = _cache(spill_dir, max_bytes=1_000)
    monkeypatch.setattr(rc, "BACKING_WAV_CACHE", c)
    sig = ("_t_bytes", "Ab", 1)
    fut: Future = Future()
    rc.BACKING_WAV_FUTURES[sig] = fut
    try:
        rc.install_when_done(sig, fut)
        done = threading.Event()

        def finish() -> None:
            fut.set_result(b"RIFF-neighbour")
            done.set()

        threading.Thread(target=finish).start()
        assert done.wait(5)
        assert c[sig] == b"RIFF-neighbour"
        # The finished job no longer holds a second reference to the WAV.
        assert sig not in rc.BACKING_WAV_FUTURES
    finally:
        rc.BACKING_WAV_FUTURES.pop(sig, None)


def test_evict_oldest_keeps_the_entry_cap_for_plain_dicts() -> None:
    d = {i: i for i in range(rc.BACKING_CACHE_MAX + 3)}
    rc.evict_oldest(d)
    assert list(d) == list(range(3, rc.BACKING_CACHE_MAX + 3))


def test_module_cache_has_a_byte_budget_from_the_environment(monkeypatch) -> None:
    monkeypatch.setenv("BACKING_WAV_CACHE_MAX_MB", "12.5")
    assert rc._env_mb("BACKING_WAV_CACHE_MAX_MB", 300) == int(12.5 * 1024 * 1024)
    monkeypatch.setenv("BACKING_WAV_CACHE_MAX_MB", "junk")
    assert rc._env_mb("BACKING_WAV_CACHE_MAX_MB", 300) == 300 * 1024 * 1024
    assert isinstance(rc.BACKING_WAV_CACHE, BackingWavCache)
    assert 0 < rc.BACKING_WAV_CACHE.max_bytes <= 2 * 1024 ** 3


def test_empty_payload_never_truncates_a_spill(monkeypatch, tmp_path: Path) -> None:
    from songs import key_state

    monkeypatch.setenv("MUSIC_APP_DATA_DIR", str(tmp_path))
    sig = ("_t_spill", "C", 1)
    session: dict = {}
    path = key_state.spill_backing_wav_to_disk(session, b"RIFF-take", sig, update_session=False)
    assert Path(path).read_bytes() == b"RIFF-take"
    again = key_state.spill_backing_wav_to_disk(session, b"", sig, update_session=False)
    assert again == path
    assert Path(path).read_bytes() == b"RIFF-take"
    assert key_state.backing_wav_spill_path(sig) == Path(path)


def test_spill_rewrite_replaces_the_file_instead_of_writing_in_place(monkeypatch, tmp_path: Path) -> None:
    """A hard-linked published copy keeps its bytes when the spill is rewritten."""
    from songs import key_state

    monkeypatch.setenv("MUSIC_APP_DATA_DIR", str(tmp_path))
    sig = ("_t_spill_link", "C", 1)
    path = Path(key_state.spill_backing_wav_to_disk({}, b"RIFF-one", sig, update_session=False))
    link = tmp_path / "published.wav"
    try:
        import os

        os.link(path, link)
    except OSError:
        pytest.skip("no hard links on this file system")
    key_state.spill_backing_wav_to_disk({}, b"RIFF-second-take", sig, update_session=False)
    assert path.read_bytes() == b"RIFF-second-take"
    assert link.read_bytes() == b"RIFF-one"


def test_app_prefetch_spills_without_rereading_or_writing_empty_takes() -> None:
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    assert '_BACKING_WAV_CACHE.get(_sig) or b""' not in src
    assert '_BACKING_WAV_CACHE.get(_hit_sig) or b""' not in src
    assert "_pf_path = _spill_cached_backing_wav(ss, _sig, _wav_ready)" in src
    body = src.split("def _spill_cached_backing_wav(", 1)[1].split("\ndef ", 1)[0]
    assert "if not payload:" in body and 'return ""' in body
    # Each Backing run pins the take it plays and the one it builds.
    i = src.index("_current_backing_signature = _backing_signature_for_bpm(bpm)\n    # The take this session plays")
    assert "_pin_session_backing_takes(" in src[i:i + 400]
