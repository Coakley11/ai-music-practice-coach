"""Process-lifetime backing WAV/timeline caches (survive Streamlit script reruns).

The main Streamlit script re-executes top-to-bottom each run. A plain
``_BACKING_WAV_CACHE = {}`` in that file would wipe neighbor prefetch between
Play and Key-cycle CONTINUE_PLAY. Imported module globals persist for the
server process lifetime.
"""

from __future__ import annotations

import hashlib
import os
import threading
import time
from collections import OrderedDict
from collections.abc import MutableMapping
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, Callable, Iterator

BACKING_CACHE_MAX = 12


def _env_mb(name: str, default_mb: float) -> int:
    try:
        raw = str(os.environ.get(name) or "").strip()
        mb = float(raw) if raw else float(default_mb)
    except ValueError:
        mb = float(default_mb)
    return max(0, int(mb * 1024 * 1024))


# A loops-10 full-song take is 87-137 MB, so the 12-entry cap alone allowed ~1.6 GB of WAVs in
# memory on a host with ~2.7 GB in all (hosted Dev was killed after a 50-minute session, 12-14).
# The cache is now bounded by bytes as well. What leaves memory is not lost: a take evicted from
# memory stays reachable through its disk spill (the file the players already stream from), so a
# Key Cycle neighbour or a replay never re-renders because of the bound.
BACKING_WAV_CACHE_MAX_BYTES = _env_mb("BACKING_WAV_CACHE_MAX_MB", 300)
# Pinned takes (the one a session plays or is building) are evicted from memory last, and only
# while the cache is above this ceiling. Default: the same as the budget, so memory stays bounded
# however many sessions are open; a pinned take that has to leave memory is still on disk.
BACKING_WAV_CACHE_PINNED_MAX_BYTES = _env_mb(
    "BACKING_WAV_CACHE_PINNED_MAX_MB", BACKING_WAV_CACHE_MAX_BYTES / (1024 * 1024)
)
# How long a session's pin lasts without being renewed by one of its runs.
BACKING_WAV_PIN_TTL_SEC = 15 * 60
# Disk-tier index entries remembered (metadata only; the files are the existing spills).
BACKING_WAV_DISK_INDEX_MAX = 64


def _default_spill_path(signature: Any) -> Any:
    from songs.key_state import backing_wav_spill_path

    return backing_wav_spill_path(signature)


def _default_spill_write(path: Any, payload: bytes) -> None:
    from songs.key_state import write_backing_wav_file

    write_backing_wav_file(path, payload)


class BackingWavCache(MutableMapping):
    """Process-wide backing WAV cache bounded by bytes and by entry count (LRU).

    Same keys and the same bytes as the plain dict it replaces: ``cache[sig]``, ``sig in
    cache``, ``cache.get(sig)``, ``pop``, iteration and ``len`` keep working. Differences:

    * Least recently used first: a read moves the entry to the end.
    * The entry just stored is never evicted by its own insertion, whatever its size.
    * Signatures pinned by a session (``pin``) are evicted only after every unpinned entry,
      and only while the cache is above ``pinned_max_bytes``.
    * An entry evicted from memory moves to a disk tier: its spill file (written now if the
      app has not spilled it yet). Reads, ``in`` and iteration still see it; a read loads the
      file again (size-checked) and puts it back in memory as most recent.
    * Every operation holds one lock: script threads of several sessions and the synthesis
      executor's completion callback all write here.
    """

    def __init__(
        self,
        *,
        max_bytes: int = BACKING_WAV_CACHE_MAX_BYTES,
        max_entries: int = BACKING_CACHE_MAX,
        pinned_max_bytes: int | None = None,
        spill_path: Callable[[Any], Any] | None = None,
        spill_write: Callable[[Any, bytes], None] | None = None,
    ) -> None:
        self._lock = threading.RLock()
        self._mem: "OrderedDict[Any, bytes]" = OrderedDict()
        self._mem_bytes = 0
        # Evicted entries whose spill is being written right now (still readable).
        self._spilling: dict[Any, bytes] = {}
        # sig -> (path, size, mtime_ns) for evicted entries known to be on disk.
        self._disk: "OrderedDict[Any, tuple[str, int, int]]" = OrderedDict()
        # owner -> (signatures, expiry monotonic)
        self._pins: dict[str, tuple[frozenset, float]] = {}
        self.max_bytes = int(max_bytes)
        self.max_entries = int(max_entries)
        self.pinned_max_bytes = int(max_bytes if pinned_max_bytes is None else pinned_max_bytes)
        self._spill_path = spill_path or _default_spill_path
        self._spill_write = spill_write or _default_spill_write
        self.stats = {"hits": 0, "disk_hits": 0, "misses": 0, "evictions": 0, "spill_writes": 0}

    # -- configuration / introspection ---------------------------------------------------
    def configure(
        self,
        *,
        max_bytes: int | None = None,
        max_entries: int | None = None,
        pinned_max_bytes: int | None = None,
    ) -> None:
        with self._lock:
            if max_bytes is not None:
                self.max_bytes = int(max_bytes)
            if max_entries is not None:
                self.max_entries = int(max_entries)
            if pinned_max_bytes is not None:
                self.pinned_max_bytes = int(pinned_max_bytes)
        self._spill(self._evict_locked_snapshot(protect=None))

    @property
    def memory_bytes(self) -> int:
        with self._lock:
            return self._mem_bytes + sum(len(v) for v in self._spilling.values())

    def memory_keys(self) -> list:
        with self._lock:
            return list(self._mem.keys())

    def disk_keys(self) -> list:
        with self._lock:
            return list(self._disk.keys())

    def size_of(self, key: Any) -> int | None:
        """Byte length of the entry for ``key`` (memory or disk tier) without reading it."""
        with self._lock:
            if key in self._mem:
                return len(self._mem[key])
            if key in self._spilling:
                return len(self._spilling[key])
            rec = self._disk.get(key)
            return None if rec is None else int(rec[1])

    # -- pins ----------------------------------------------------------------------------
    def pin(self, owner: str, *signatures: Any, ttl: float = BACKING_WAV_PIN_TTL_SEC) -> None:
        """Mark ``signatures`` as the ones ``owner`` (a session) plays or builds now.

        Replaces that owner's previous pins; lapses after ``ttl`` seconds without renewal."""
        sigs = frozenset(s for s in signatures if s is not None)
        owner = str(owner or "")
        if not owner:
            return
        with self._lock:
            if sigs:
                self._pins[owner] = (sigs, time.monotonic() + float(ttl))
            else:
                self._pins.pop(owner, None)

    def unpin(self, owner: str) -> None:
        with self._lock:
            self._pins.pop(str(owner or ""), None)

    def pinned(self) -> frozenset:
        now = time.monotonic()
        with self._lock:
            for owner in [o for o, (_s, exp) in self._pins.items() if exp <= now]:
                self._pins.pop(owner, None)
            out: set = set()
            for sigs, _exp in self._pins.values():
                out |= sigs
            return frozenset(out)

    # -- eviction ------------------------------------------------------------------------
    def _pop_mem_locked(self, key: Any) -> bytes | None:
        val = self._mem.pop(key, None)
        if val is not None:
            self._mem_bytes -= len(val)
        return val

    def _evict_locked_snapshot(self, protect: Any) -> list[tuple[Any, bytes]]:
        victims: list[tuple[Any, bytes]] = []
        with self._lock:
            pinned = self.pinned()

            def over(limit: int) -> bool:
                return self._mem_bytes > limit or len(self._mem) > self.max_entries

            for key in list(self._mem.keys()):
                if not over(self.max_bytes):
                    break
                if key == protect or key in pinned:
                    continue
                victims.append((key, self._pop_mem_locked(key)))
            for key in list(self._mem.keys()):
                if not over(max(self.pinned_max_bytes, 0)):
                    break
                if key == protect:
                    continue
                victims.append((key, self._pop_mem_locked(key)))
            for key, val in victims:
                self._spilling[key] = val
                self.stats["evictions"] += 1
        return victims

    def _spill(self, victims: list[tuple[Any, bytes]]) -> None:
        """Make sure every evicted entry is on disk, then index it (outside the lock)."""
        for key, val in victims:
            rec = None
            try:
                path = self._spill_path(key)
                size = len(val)
                st = os.stat(path) if os.path.isfile(path) else None
                if st is None or st.st_size != size:
                    self._spill_write(path, val)
                    self.stats["spill_writes"] += 1
                    st = os.stat(path)
                if st.st_size == size:
                    rec = (str(path), size, int(st.st_mtime_ns))
            except Exception:
                rec = None
            with self._lock:
                if self._spilling.get(key) is val:
                    self._spilling.pop(key, None)
                    if rec is not None and key not in self._mem:
                        self._disk[key] = rec
                        self._disk.move_to_end(key)
                        while len(self._disk) > BACKING_WAV_DISK_INDEX_MAX:
                            self._disk.popitem(last=False)

    def evict(self) -> None:
        self._spill(self._evict_locked_snapshot(protect=None))

    def move_to_disk(self) -> int:
        """Move every entry to the disk tier (a render needs the memory). Returns the bytes moved; nothing is lost."""
        with self._lock:
            victims = [(key, self._pop_mem_locked(key)) for key in list(self._mem.keys())]
            for key, val in victims:
                self._spilling[key] = val
                self.stats["evictions"] += 1
        self._spill(victims)
        return sum(len(val) for _key, val in victims)

    # -- disk tier -----------------------------------------------------------------------
    def _disk_record_valid(self, rec: tuple[str, int, int]) -> bool:
        try:
            st = os.stat(rec[0])
        except OSError:
            return False
        return st.st_size == rec[1] and int(st.st_mtime_ns) == rec[2]

    def _read_disk(self, key: Any) -> bytes | None:
        with self._lock:
            rec = self._disk.get(key)
        if rec is None:
            return None
        data: bytes | None = None
        if self._disk_record_valid(rec):
            try:
                from songs.key_state import note_backing_spill_used

                note_backing_spill_used(rec[0])
                with open(rec[0], "rb") as fh:
                    data = fh.read()
            except OSError:
                data = None
        if data is None or len(data) != rec[1]:
            with self._lock:
                if self._disk.get(key) == rec:
                    self._disk.pop(key, None)
            return None
        return data

    # -- mapping API ---------------------------------------------------------------------
    def _store_locked(self, key: Any, value: bytes) -> list[tuple[Any, bytes]]:
        self._pop_mem_locked(key)
        self._spilling.pop(key, None)
        self._disk.pop(key, None)
        self._mem[key] = value
        self._mem_bytes += len(value) if value is not None else 0
        return self._evict_locked_snapshot(protect=key)

    def __setitem__(self, key: Any, value: bytes) -> None:
        with self._lock:
            victims = self._store_locked(key, value)
        self._spill(victims)

    def install_if_absent(self, key: Any, value: bytes) -> bool:
        """Store ``value`` unless an entry for ``key`` exists (atomic check-and-set)."""
        with self._lock:
            if key in self._mem or key in self._spilling or key in self._disk:
                return False
            victims = self._store_locked(key, value)
        self._spill(victims)
        return True

    def __getitem__(self, key: Any) -> bytes:
        val = self.get(key)
        if val is None:
            raise KeyError(key)
        return val

    def get(self, key: Any, default: Any = None) -> Any:
        with self._lock:
            if key in self._mem:
                self._mem.move_to_end(key)
                self.stats["hits"] += 1
                return self._mem[key]
            if key in self._spilling:
                self.stats["hits"] += 1
                return self._spilling[key]
            on_disk = key in self._disk
        if not on_disk:
            with self._lock:
                self.stats["misses"] += 1
            return default
        data = self._read_disk(key)
        if data is None:
            with self._lock:
                self.stats["misses"] += 1
            return default
        with self._lock:
            self.stats["disk_hits"] += 1
            if key in self._mem:
                return self._mem[key]
            if key not in self._disk:
                # Popped meanwhile (an explicit pop/replace): do not resurrect it.
                return data
            self._disk.pop(key, None)
            self._mem[key] = data
            self._mem_bytes += len(data)
            victims = self._evict_locked_snapshot(protect=key)
        self._spill(victims)
        return data

    def __contains__(self, key: object) -> bool:
        with self._lock:
            if key in self._mem or key in self._spilling:
                return True
            rec = self._disk.get(key)
        if rec is None:
            return False
        if self._disk_record_valid(rec):
            return True
        with self._lock:
            if self._disk.get(key) == rec:
                self._disk.pop(key, None)
        return False

    def __delitem__(self, key: Any) -> None:
        with self._lock:
            found = key in self._mem or key in self._spilling or key in self._disk
            self._pop_mem_locked(key)
            self._spilling.pop(key, None)
            self._disk.pop(key, None)
        if not found:
            raise KeyError(key)

    def pop(self, key: Any, *default: Any) -> Any:
        with self._lock:
            if key in self._mem:
                val = self._pop_mem_locked(key)
                self._spilling.pop(key, None)
                self._disk.pop(key, None)
                return val
            if key in self._spilling:
                self._disk.pop(key, None)
                return self._spilling.pop(key)
        if key in self._disk:
            data = self._read_disk(key)
            with self._lock:
                self._disk.pop(key, None)
            if data is not None:
                return data
        if default:
            return default[0]
        raise KeyError(key)

    def keys(self):  # type: ignore[override]
        return list(iter(self))

    def __iter__(self) -> Iterator:
        with self._lock:
            mem = list(self._mem.keys())
            spilling = [k for k in self._spilling if k not in self._mem]
            disk = [(k, rec) for k, rec in self._disk.items() if k not in self._mem and k not in self._spilling]
        valid = [k for k, rec in disk if self._disk_record_valid(rec)]
        return iter(valid + mem + spilling)

    def __len__(self) -> int:
        return len(list(iter(self)))

    def clear(self) -> None:
        with self._lock:
            self._mem.clear()
            self._mem_bytes = 0
            self._spilling.clear()
            self._disk.clear()

    def __repr__(self) -> str:
        return (
            f"BackingWavCache(memory={len(self._mem)} entries/{self._mem_bytes} B, "
            f"disk={len(self._disk)}, max_bytes={self.max_bytes})"
        )


BACKING_WAV_CACHE: BackingWavCache = BackingWavCache()
BACKING_TIMELINE_CACHE: dict = {}

# Neighbor-key audio synthesis (``generate_backing_track``) is the single most
# expensive step in Key Cycle prefetch — observed 5-15s+ per target key. Running
# it inline inside the ``run_every=2`` prefetch fragment blocks that session's
# single script-run thread, so ordinary clicks (Play, Open lead sheet, the Key
# cycling On/Off radio itself) appear to hang for as long as synthesis is in
# flight. Offloading the synthesis call to a background thread keeps every
# fragment tick fast; the fragment only submits/polls a Future here and does
# the (cheap) bookkeeping + any ``st.*`` calls back on the main thread once the
# result is ready. One worker keeps behavior close to the previous serial
# one-target-per-tick order; imported-module scope keeps the pool alive across
# Streamlit script reruns (see module docstring above).
BACKING_WAV_EXECUTOR = ThreadPoolExecutor(max_workers=1, thread_name_prefix="kc-wav-synth")
BACKING_WAV_FUTURES: dict[object, Future] = {}
# Why a take was not rendered (signature -> message for the musician); only the newest few are kept.
BACKING_WAV_ERRORS: dict[object, str] = {}


def note_render_error(signature: Any, exc: BaseException) -> None:
    """Keep a refused render's own message, so the page can show it instead of a generic failure."""
    from backing_render_guard import BackingRenderRefused

    BACKING_WAV_ERRORS.pop(signature, None)
    if isinstance(exc, BackingRenderRefused):
        BACKING_WAV_ERRORS[signature] = str(exc)
        while len(BACKING_WAV_ERRORS) > 32:
            BACKING_WAV_ERRORS.pop(next(iter(BACKING_WAV_ERRORS)), None)


def evict_oldest(cache: Any) -> None:
    """Apply the cache bound. The WAV cache bounds itself on every store (bytes + count);
    a plain dict (the timeline cache) keeps its oldest-first entry cap."""
    if isinstance(cache, BackingWavCache):
        cache.evict()
        return
    while len(cache) > BACKING_CACHE_MAX:
        try:
            first_key = next(iter(cache))
        except StopIteration:
            return
        cache.pop(first_key, None)


def _current_session_owner() -> str:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx(suppress_warning=True)
        return str(getattr(ctx, "session_id", "") or "")
    except Exception:
        return ""


def pin_session_takes(*signatures: Any, owner: str | None = None) -> None:
    """Pin the takes this session plays / builds so the cache evicts them from memory last."""
    try:
        who = owner if owner is not None else _current_session_owner()
        BACKING_WAV_CACHE.pin(who, *signatures)
        from songs.key_state import backing_wav_spill_path, note_backing_spill_used

        for sig in signatures:
            if sig is not None:
                note_backing_spill_used(backing_wav_spill_path(sig), who)
    except Exception:
        pass


def install_when_done(signature, fut: Future) -> None:
    """Put a Key Cycle neighbor WAV in the cache the moment its synthesis ends.

    The prefetch fragment used to move a finished job into the cache only on
    its next tick. Once the cycle stepped on, that tick never came, and the
    stepped-to key's own run discarded the finished job (another take
    request) and synthesized the same arrangement again: 12-48 s per key.
    The cache is keyed by the arrangement signature, so the WAV is the one
    that run would render. A job that was cancelled or replaced installs
    nothing.

    Once installed, the job leaves BACKING_WAV_FUTURES: a finished Future keeps
    its result alive, so a parked job held a second reference to the WAV that
    the cache's byte bound could never release.
    """

    def _done(f: Future, sig=signature) -> None:
        try:
            if f.cancelled() or BACKING_WAV_FUTURES.get(sig) is not f:
                return
            wav = f.result()
        except Exception:
            return
        if not wav:
            return
        try:
            BACKING_WAV_CACHE.install_if_absent(sig, wav)
        except Exception:
            return
        if BACKING_WAV_FUTURES.get(sig) is f:
            BACKING_WAV_FUTURES.pop(sig, None)

    fut.add_done_callback(_done)


def _pitch_class(symbol: str) -> int | None:
    from music_theory import NOTE_TO_MIDI, normalize_root

    s = str(symbol or "").strip()
    if not s:
        return None
    midi = NOTE_TO_MIDI.get(s, NOTE_TO_MIDI.get(normalize_root(s)))
    return None if midi is None else int(midi) % 12


def backing_chord_digest(sections, key: str = "", selected=()) -> str:
    """Short hash of the chords a backing WAV is rendered from (before performance feel).

    The WAV signature names the song, key, tempo and bar counts; without the chords an
    edited progression of the same length replayed the old take. Roots and slash basses are
    hashed as pitch classes relative to ``key``, so a respelling (Db / C#) or the Key Cycling
    prefetch, which transposes the same chart from another key, gives the same digest.
    Only ``selected`` sections count (all when empty), in name order.
    """
    from chord_subdivisions import hit_underlying_chord, is_hit_token, parse_subdivisions
    from music_theory import split_chord

    key_pc = _pitch_class(split_chord(str(key or "C"))[0]) or 0
    want = {str(s) for s in selected or ()}
    parts: list[str] = []
    for name in sorted(sections or {}, key=str):
        if want and str(name) not in want:
            continue
        row: list[str] = []
        for tok in (sections or {}).get(name) or ():
            raw = str((tok.get("chord") if isinstance(tok, dict) else tok) or "").strip()
            hit = is_hit_token(raw)
            cells: list[str] = []
            for sub in parse_subdivisions(hit_underlying_chord(raw) if hit else raw):
                head, _, slash = sub.chord.partition("/")
                root, suffix = split_chord(head)
                root_pc = _pitch_class(root)
                if root_pc is None:
                    cell = sub.chord.lower()
                else:
                    cell = f"{(root_pc - key_pc) % 12}{suffix}"
                    if slash:
                        bass_pc = _pitch_class(slash)
                        cell += f"/{(bass_pc - key_pc) % 12}" if bass_pc is not None else f"/{slash}"
                cells.append(f"{cell}:{sub.weight:g}{'p' if sub.push else ''}")
            row.append("|".join(cells) + (".hit" if hit else ""))
        parts.append(f"{name}=" + ",".join(row))
    return hashlib.sha1("\n".join(parts).encode("utf-8")).hexdigest()[:12]


__all__ = [
    "BACKING_CACHE_MAX",
    "BACKING_WAV_CACHE_MAX_BYTES",
    "BackingWavCache",
    "pin_session_takes",
    "BACKING_TIMELINE_CACHE",
    "BACKING_WAV_CACHE",
    "BACKING_WAV_EXECUTOR",
    "BACKING_WAV_ERRORS",
    "BACKING_WAV_FUTURES",
    "note_render_error",
    "backing_chord_digest",
    "evict_oldest",
]
