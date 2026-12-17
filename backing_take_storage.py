"""Where a long Backing take's buses live while it renders (prototype, 2026-12-17; OFF unless the server sets it).

A take's buses (mix, keys, drums, horns, guitars) are full-length arrays. At 10 passes of a long song one float64 bus
is 1-2 GB and three of them exist at the peak: more than the hosted process may use in all. The music cannot be cut:
every level (the keys against the rhythm section, the drums against the band, the horns, the master's loudness) is
measured over the whole take, so the whole take must exist before its first sample is final. It does not have to exist
in memory.

``MUSIC_BACKING_LONG_TAKE`` (unset / ``0`` = off, every take renders in memory exactly as before):

* ``memmap``: each bus is a ``numpy.memmap`` on a scratch file. The renderer is unchanged; the kernel decides what
  stays in memory (the pages count as the process's *file* memory, reclaimable, and as RSS).
* ``paged``: each bus is a :class:`PagedBus`, 64 Ki-sample pages kept in a small least-recently-used set shared by the
  take's buses (``MUSIC_BACKING_LONG_TAKE_RAM_MB``, default 96) and written to the scratch file when they leave it.
  The band plays forward in time, so only the pages around the current bar are needed. Nothing is mapped: the process's
  own memory stays bounded whatever the take's length, and the rest is ordinary page cache.

Both modes do the same arithmetic on the same values in the same order as the in-memory render: the PCM is identical
(tests/test_backing_long_take_storage.py). Only takes whose in-memory render would pass
``MUSIC_BACKING_LONG_TAKE_MIN_MB`` (default 600) use the disk; shorter ones stay in memory.

Scratch files live in ``MUSIC_BACKING_LONG_TAKE_DIR`` (default: the system temp folder). On POSIX they are unlinked as
soon as they are open, so a killed server leaves nothing behind. The disk is refused (and the take renders in memory)
when the folder is a RAM file system or does not have room for the take.
"""

from __future__ import annotations

import contextlib
import contextvars
import os
import shutil
import tempfile
import threading
import time
from collections import OrderedDict

import numpy as np

SWITCH = "MUSIC_BACKING_LONG_TAKE"
PAGE = 1 << 16  # samples in a page
CHUNK = 1 << 18  # samples in one step of a whole-bus operation
# The in-memory render's peak in float64 arrays of the take's length (memory candidate of 2026-12-14: measured 2.5-4.0).
PEAK_ARRAYS = 3.0
# Scratch bytes per sample a take may hold at once (mix + keys + drums + upright / guitar, then the horns), with room.
DISK_BYTES_PER_SAMPLE = 34

LAST_STORAGE_STATS: dict = {}
LAST_STAGES: dict = {}
_live_lock = threading.Lock()
_live_bytes = 0
_stage_t0 = 0.0


def mode() -> str:
    raw = str(os.environ.get(SWITCH) or "").strip().lower()
    if raw in {"0", "off", "false", "no", "memory"}:
        return ""  # the server switched it off: every take renders in memory
    return raw if raw in {"memmap"} else "paged"  # long takes render from scratch disk unless told otherwise (12-17)


def _env_float(name: str, default: float) -> float:
    try:
        return float(str(os.environ.get(name) or "").strip() or default)
    except ValueError:
        return default


def scratch_dir() -> str:
    return str(os.environ.get("MUSIC_BACKING_LONG_TAKE_DIR") or "").strip() or tempfile.gettempdir()


def ram_file_system(path: str) -> bool:
    """True when ``path`` is on tmpfs / ramfs (Linux): scratch files there would be memory again."""
    try:
        real = os.path.realpath(path)
        best, kind = "", ""
        with open("/proc/mounts", encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split()
                if len(parts) < 3:
                    continue
                mount = parts[1].replace("\\040", " ")
                if (real == mount or real.startswith(mount.rstrip("/") + "/")) and len(mount) >= len(best):
                    best, kind = mount, parts[2]
        return kind in {"tmpfs", "ramfs"}
    except OSError:
        return False


def wanted(samples: int) -> str:
    """The mode a take of ``samples`` renders with: "" (in memory) unless it is switched on, long enough and fits."""
    m = mode()
    if not m or samples * 8 * PEAK_ARRAYS < _env_float("MUSIC_BACKING_LONG_TAKE_MIN_MB", 600.0) * 1048576:
        return ""
    folder = scratch_dir()
    try:
        os.makedirs(folder, exist_ok=True)
        if ram_file_system(folder) or shutil.disk_usage(folder).free < samples * DISK_BYTES_PER_SAMPLE:
            return ""
    except OSError:
        return ""
    return m


def live_disk_bytes() -> int:
    """Scratch bytes written by the takes rendering now (diagnostics)."""
    return _live_bytes


def _count(delta: int) -> None:
    global _live_bytes
    with _live_lock:
        _live_bytes += delta


class _Scratch:
    """One bus's scratch file, read and written at offsets."""

    def __init__(self, folder: str):
        fd, self.path = tempfile.mkstemp(prefix="bk-take-", suffix=".bus", dir=folder)
        self.fh = os.fdopen(fd, "r+b", buffering=0)
        self.bytes = 0
        self.unlinked = False
        if os.name == "posix":
            os.unlink(self.path)
            self.unlinked = True

    def write(self, offset: int, data) -> None:
        view = memoryview(data).cast("B")
        self.fh.seek(offset)
        done = 0
        while done < len(view):
            done += self.fh.write(view[done:])

    def readinto(self, offset: int, out: np.ndarray) -> None:
        view = memoryview(out).cast("B")
        self.fh.seek(offset)
        got = 0
        while got < len(view):
            n = self.fh.readinto(view[got:])
            if not n:
                raise OSError("a long take's scratch file ended early")
            got += n

    def close(self) -> None:
        _count(-self.bytes)
        self.bytes = 0
        try:
            self.fh.close()
        finally:
            if not self.unlinked:
                self.unlinked = True
                with contextlib.suppress(OSError):
                    os.unlink(self.path)


class PagedBus:
    """A zeroed 1-D bus used as the renderer uses an array: ``bus[a:e] += x``, ``bus *= g``, ``bus += other``, ``len``.

    A slice inside one page is a view of it (no copy on the note-by-note path); across pages it is a copy. Every write
    ends in ``__setitem__``, which is what marks a page as changed. A page nobody wrote reads as zeros and is never
    stored. One thread uses a take's buses.
    """

    def __init__(self, store: "TakeStorage", length: int, dtype):
        self.store = store
        self.length = int(length)
        self.dtype = np.dtype(dtype)
        self.ndim = 1
        self.file: _Scratch | None = None
        self.on_disk: dict[int, int] = {}  # page -> how many of the bus's gains its stored samples have had
        self.gains: list = []  # bus *= g, done to each page when it is next read (the same products, in order)
        self.closed = False

    def __len__(self) -> int:
        return self.length

    def _span(self, key) -> tuple[int, int]:
        if not isinstance(key, slice) or key.step not in (None, 1):
            raise TypeError("a long take's bus is read and written by contiguous slices")
        a, e, _ = key.indices(self.length)
        return a, max(a, e)

    def _page(self, p: int, *, create: bool, load: bool = True) -> np.ndarray | None:
        return self.store.page(self, p, create=create, load=load)

    def __getitem__(self, key) -> np.ndarray:
        a, e = self._span(key)
        if e <= a:
            return np.zeros(0, dtype=self.dtype)
        p = a // PAGE
        if (e - 1) // PAGE == p:
            return self._page(p, create=True)[a - p * PAGE : e - p * PAGE]
        out = np.empty(e - a, dtype=self.dtype)
        for p in range(p, (e - 1) // PAGE + 1):
            s, t = max(a, p * PAGE), min(e, (p + 1) * PAGE)
            page = self._page(p, create=False)
            out[s - a : t - a] = 0.0 if page is None else page[s - p * PAGE : t - p * PAGE]
        return out

    def __setitem__(self, key, value) -> None:
        a, e = self._span(key)
        if e <= a:
            return
        if np.ndim(value) == 0:
            for p in range(a // PAGE, (e - 1) // PAGE + 1):
                s, t = max(a, p * PAGE), min(e, (p + 1) * PAGE)
                if value == 0 and not np.signbit(value) and s == p * PAGE and t == min(self.length, (p + 1) * PAGE):
                    self.store.forget(self, p)  # a silent page is not stored
                    continue
                self._page(p, create=True)[s - p * PAGE : t - p * PAGE] = value
                self.store.dirty(self, p)
            return
        value = np.asarray(value)
        if len(value) != e - a:
            raise ValueError(f"could not broadcast {len(value)} samples into {e - a}")
        for p in range(a // PAGE, (e - 1) // PAGE + 1):
            s, t = max(a, p * PAGE), min(e, (p + 1) * PAGE)
            whole = s == p * PAGE and t == min(self.length, (p + 1) * PAGE)
            dst = self._page(p, create=True, load=not whole)[s - p * PAGE : t - p * PAGE]
            src = value[s - a : t - a]
            if not (src.dtype == dst.dtype and src.ctypes.data == dst.ctypes.data):  # else: the page's own view
                dst[:] = src
            self.store.dirty(self, p)

    def _steps(self):
        for s in range(0, self.length, PAGE):
            yield s, min(self.length, s + PAGE)

    def __imul__(self, gain):
        self.gains.append(gain)
        return self

    scale = __imul__

    def __iadd__(self, other):
        if len(other) != self.length:
            raise ValueError("the buses differ in length")
        for s, e in self._steps():
            if isinstance(other, PagedBus) and not other.store.has(other, s // PAGE):
                continue  # nothing plays there (x + 0.0; only a zero's sign could differ, and no stage reads it)
            self[s:e] += other[s:e]
        return self

    def any_in(self, a: int, e: int) -> bool:
        a, e = self._span(slice(a, e))
        for p in range(a // PAGE, (e - 1) // PAGE + 1 if e > a else a // PAGE):
            if self.store.has(self, p) and self[max(a, p * PAGE) : min(e, (p + 1) * PAGE)].any():
                return True
        return False

    def any(self, axis=None, out=None, **_kw) -> bool:
        return self.any_in(0, self.length)

    def view(self, a: int, e: int) -> "_Range":
        return _Range(self, a, e)

    def __array__(self, dtype=None, copy=None):
        out = self[0 : self.length]
        return np.array(out) if dtype is None else out.astype(dtype)


class _Range:
    """``bus[a:e]`` read a slice at a time (the guitar amp streams its input)."""

    def __init__(self, bus, a: int, e: int):
        self.bus, self.a, self.e = bus, int(a), int(e)

    def __len__(self) -> int:
        return self.e - self.a

    def __getitem__(self, key) -> np.ndarray:
        s, t, _ = key.indices(len(self))
        return self.bus[self.a + s : self.a + max(s, t)]

    def __array__(self, dtype=None, copy=None):
        out = self.bus[self.a : self.e]
        return np.array(out) if dtype is None else out.astype(dtype)


class TakeStorage:
    """One take's buses. ``close`` releases everything, whatever ended the render."""

    def __init__(self, kind: str, *, folder: str | None = None, ram_bytes: int | None = None):
        self.kind = kind
        self.folder = folder or scratch_dir()
        self.ram_bytes = int(ram_bytes if ram_bytes is not None
                             else max(16.0, _env_float("MUSIC_BACKING_LONG_TAKE_RAM_MB", 96.0)) * 1048576)
        self._pages: "OrderedDict[tuple[int, int], list]" = OrderedDict()  # (bus, page) -> [array, changed, gains had]
        self._held = 0
        self._buses: list = []
        self._maps: list = []  # (Windows keeps a mapped file until its mapping is gone: memmap is for POSIX servers)
        self.stats = {"mode": kind, "written": 0, "read": 0, "peak_held": 0, "peak_disk": 0}

    # -- buses ---------------------------------------------------------------------------------------------
    def zeros(self, length: int, dtype):
        if self.kind == "memmap":
            return self._map(int(length), np.dtype(dtype))
        bus = PagedBus(self, length, dtype)
        self._buses.append(bus)
        return bus

    def _map(self, length: int, dtype):
        scratch = _Scratch(self.folder)
        size = max(1, length) * dtype.itemsize
        scratch.fh.truncate(size)
        scratch.bytes = size
        _count(size)
        self.stats["peak_disk"] = max(self.stats["peak_disk"], sum(s.bytes for _m, s in self._maps) + size)
        bus = np.memmap(scratch.fh, dtype=dtype, mode="r+", shape=(length,))
        self._maps.append((bus, scratch))
        return bus

    def release(self, bus) -> None:
        """``bus`` has been used for the last time: its pages and its file go now."""
        if isinstance(bus, PagedBus):
            if bus.closed:
                return
            for key in [k for k in self._pages if k[0] == id(bus)]:
                self._held -= self._pages.pop(key)[0].nbytes
            bus.on_disk.clear()
            bus.closed = True
            if bus.file is not None:
                bus.file.close()
                bus.file = None
            return
        for i, (m, scratch) in enumerate(self._maps):
            if m is bus:
                del self._maps[i], m
                scratch.close()  # the mapping itself goes with the caller's last reference
                return

    def close(self) -> None:
        for bus in self._buses:
            self.release(bus)
        for _m, scratch in self._maps:
            scratch.close()
        self._maps.clear()
        self._buses.clear()
        self._pages.clear()
        self._held = 0

    # -- pages ---------------------------------------------------------------------------------------------
    def has(self, bus: PagedBus, p: int) -> bool:
        rec = self._pages.get((id(bus), p))
        return (rec is not None and rec[1]) or p in bus.on_disk

    def page(self, bus: PagedBus, p: int, *, create: bool, load: bool) -> np.ndarray | None:
        key = (id(bus), p)
        rec = self._pages.get(key)
        if rec is not None:
            self._pages.move_to_end(key)
            self._catch_up(bus, rec)
            return rec[0]
        if bus.closed:
            raise RuntimeError("a long take's bus was used after its release")
        had = len(bus.gains)
        if p in bus.on_disk:
            page = np.empty(PAGE, dtype=bus.dtype)
            if load:
                had = bus.on_disk[p]
                bus.file.readinto(p * page.nbytes, page)
                self.stats["read"] += page.nbytes
            changed = not load
        elif not create:
            return None
        else:
            page, changed = np.zeros(PAGE, dtype=bus.dtype), False
        rec = self._pages[key] = [page, changed, had]
        self._catch_up(bus, rec)
        self._held += page.nbytes
        self._shrink()
        self.stats["peak_held"] = max(self.stats["peak_held"], self._held)
        return page

    @staticmethod
    def _catch_up(bus: PagedBus, rec: list) -> None:
        for g in bus.gains[rec[2]:]:
            rec[0] *= g
        rec[2] = len(bus.gains)

    def dirty(self, bus: PagedBus, p: int) -> None:
        self._pages[(id(bus), p)][1] = True

    def forget(self, bus: PagedBus, p: int) -> None:
        rec = self._pages.pop((id(bus), p), None)
        if rec is not None:
            self._held -= rec[0].nbytes
        bus.on_disk.pop(p, None)

    def _shrink(self) -> None:
        while self._held > self.ram_bytes and len(self._pages) > 2:
            key, (page, changed, had) = self._pages.popitem(last=False)
            self._held -= page.nbytes
            if changed:
                self._write(key, page, had)

    def _write(self, key, page: np.ndarray, had: int) -> None:
        bus = next(b for b in self._buses if id(b) == key[0])
        if bus.file is None:
            bus.file = _Scratch(self.folder)
        bus.file.write(key[1] * page.nbytes, page)
        self.stats["written"] += page.nbytes
        new = key[1] not in bus.on_disk
        bus.on_disk[key[1]] = had
        if new:
            bus.file.bytes += page.nbytes
            _count(page.nbytes)
            self.stats["peak_disk"] = max(self.stats["peak_disk"], sum(b.file.bytes for b in self._buses if b.file is not None))


def any_in(bus, a: int, e: int) -> bool:
    """``bus[a:e].any()`` without copying the range."""
    return bus.any_in(a, e) if hasattr(bus, "any_in") else bool(bus[a:e].any())


def view(bus, a: int, e: int):
    """``bus[a:e]``, read a slice at a time when it is not an array."""
    return bus.view(a, e) if not isinstance(bus, np.ndarray) else bus[a:e]


# --- The take being rendered ------------------------------------------------------------------------------------
_ACTIVE: contextvars.ContextVar = contextvars.ContextVar("backing_take_storage", default=None)
# Where the finished take's WAV goes (generate_backing_track_to_file); None: the caller gets the samples.
_WAV_PATH: contextvars.ContextVar = contextvars.ContextVar("backing_take_wav_path", default=None)


def active() -> TakeStorage | None:
    return _ACTIVE.get()


def zeros(length: int, dtype):
    """``np.zeros(length, dtype)`` -- on the take's scratch disk while a long take renders."""
    store = _ACTIVE.get()
    return np.zeros(length, dtype=dtype) if store is None else store.zeros(int(length), dtype)


def release(bus) -> None:
    store = _ACTIVE.get()
    if store is not None and bus is not None:
        store.release(bus)


@contextlib.contextmanager
def rendering(samples: int, *, allowed: bool = True):
    """The storage for one take (None: it renders in memory)."""
    kind = wanted(samples) if allowed else ""
    LAST_STAGES.clear()
    LAST_STORAGE_STATS.clear()
    if not kind:
        yield None
        return
    global _stage_t0
    _stage_t0 = time.perf_counter()
    store = TakeStorage(kind)
    token = _ACTIVE.set(store)
    try:
        yield store
    finally:
        _ACTIVE.reset(token)
        store.close()
        LAST_STORAGE_STATS.update({k: (round(v / 1048576, 1) if isinstance(v, int) else v) for k, v in store.stats.items()})


@contextlib.contextmanager
def wav_path(path):
    token = _WAV_PATH.set(str(path) if path else None)
    try:
        yield
    finally:
        _WAV_PATH.reset(token)


def stage(name: str) -> None:
    """Diagnostics: the time each stage of a take ended."""
    LAST_STAGES[name] = round(time.perf_counter() - _stage_t0, 2)


class StoredTake:
    """A finished take as a 16-bit WAV on disk (what a long take's render returns instead of its samples)."""

    def __init__(self, path: str, samples: int, sr: int):
        self.path, self.samples, self.sr = path, int(samples), int(sr)

    def __len__(self) -> int:
        return self.samples
