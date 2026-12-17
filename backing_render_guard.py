"""Admission control and memory release for Backing renders.

One long take needs several full-length working buffers. When the process grows past what the server gives it, the
server ends the whole process: every session goes down, with nothing in the log. So before a render starts:

* its peak memory is estimated from its length and style (factors measured per style);
* the memory really available now is read: the container's own limit and usage when the system shows one, the
  machine's free memory, and this process's current size. The configured ceiling is only used when no container
  limit is visible;
* what renders already running may still take is kept for them. A take that only lacks room because of them waits;
* cached takes are moved to disk before anything is refused.

A take that cannot fit raises :class:`BackingRenderTooLarge` with a message for the musician. Nothing about the
music, the number of loops on offer or the rendered audio changes.

After every render, finished, failed or stopped, freed memory is handed back to the system (glibc keeps it otherwise).
"""

from __future__ import annotations

import ctypes
import functools
import gc
import logging
import os
import sys
import threading
import time
import traceback
from pathlib import Path
from typing import Any

import backing_render_control as control

_log = logging.getLogger(__name__)
_MB = 1024 * 1024


def _env_mb(name: str, default: float) -> int:
    try:
        return int(float(os.environ.get(name) or default) * _MB)
    except (TypeError, ValueError):
        return int(default * _MB)


def enabled() -> bool:
    return str(os.environ.get("BACKING_RENDER_GUARD", "on")).strip().lower() not in ("0", "off", "false", "no")


#: Kept free for the rest of the app while a take renders.
MARGIN_BYTES = _env_mb("BACKING_RENDER_MARGIN_MB", 250)
#: Whole-process ceiling, used only where the system shows no container limit.
FALLBACK_CEILING_BYTES = _env_mb("BACKING_RENDER_CEILING_MB", 2600)
#: Samples and packs loaded the first time a style plays.
FIXED_BYTES = _env_mb("BACKING_RENDER_FIXED_MB", 80)
WAIT_SEC = 180.0
#: Estimates are multiplied by this. In the two-hour session of 2026-12-17 one 10-loop take peaked about 30 % above its
#: estimate inside the full application, so the guard reserves more than the renderer alone needs.
SAFETY = max(1.0, float(os.environ.get("BACKING_RENDER_SAFETY", "1.3") or 1.3))

#: Full-length float64 buffers alive at the peak, measured at 10 loops (2026-12-14) plus about 10 %.
#: Scratch-disk renders (backing_take_storage): bytes of process memory per sample, and the page cache + code.
PAGED_BYTES_PER_SAMPLE = 4.6
PAGED_FIXED_BYTES = _env_mb("BACKING_RENDER_PAGED_FIXED_MB", 130)
_ARRAYS_DEFAULT = 3.35
_ARRAYS_BY_STYLE = {"jazz swing": 4.4, "rock groove": 3.85}
_ARRAYS_STRINGS = 1.1
_ARRAYS_BAND_BALANCE = 4.0


class BackingRenderRefused(RuntimeError):
    """The take was not rendered; ``str(exc)`` is written for the musician."""


class BackingRenderTooLarge(BackingRenderRefused):
    def __init__(self, message: str, *, needed: int, available: int, max_loops: int) -> None:
        super().__init__(message)
        self.needed, self.available, self.max_loops = int(needed), int(available), int(max_loops)


class BackingRenderBusy(BackingRenderRefused):
    """Other takes kept the memory for longer than a request should wait."""


# -- what the server has ------------------------------------------------------------------------------------


def _read_int(path: Path) -> int | None:
    try:
        text = path.read_text(encoding="ascii").strip()
        return None if text == "max" else int(text)
    except (OSError, ValueError):
        return None


def _stat_value(path: Path, *names: str) -> int:
    try:
        for line in path.read_text(encoding="ascii").splitlines():
            key, _, value = line.partition(" ")
            if key in names:
                return int(value)
    except (OSError, ValueError):
        pass
    return 0


def process_rss() -> int | None:
    try:
        pages = int(Path("/proc/self/statm").read_text(encoding="ascii").split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE")
    except (OSError, ValueError, IndexError, AttributeError):
        return None


def _container_headroom(root: Path = Path("/sys/fs/cgroup"), proc: Path = Path("/proc/self/cgroup")) -> tuple[int, int] | None:
    """``(free, limit)`` of the tightest visible container limit. Reclaimable file cache counts as free."""
    found: list[tuple[int, int]] = []
    try:
        entries = proc.read_text(encoding="ascii").splitlines()
    except OSError:
        entries = []
    sub = next((e[3:].strip("/") for e in entries if e.startswith("0::")), "")
    node = root / sub if sub else root
    while True:
        limit, used = _read_int(node / "memory.max"), _read_int(node / "memory.current")
        if limit and used is not None:
            found.append((limit - max(0, used - _stat_value(node / "memory.stat", "inactive_file")), limit))
        if node == root or root not in node.parents:
            break
        node = node.parent
    old = root / "memory"
    limit, used = _read_int(old / "memory.limit_in_bytes"), _read_int(old / "memory.usage_in_bytes")
    if limit and limit < 1 << 60 and used is not None:
        found.append((limit - max(0, used - _stat_value(old / "memory.stat", "total_inactive_file", "inactive_file")), limit))
    return min(found) if found else None


def _system_free() -> int | None:
    try:
        for line in Path("/proc/meminfo").read_text(encoding="ascii").splitlines():
            if line.startswith("MemAvailable:"):
                return int(line.split()[1]) * 1024
    except (OSError, ValueError, IndexError):
        pass
    if sys.platform == "win32":
        try:
            class _Status(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong)] + [
                    (n, ctypes.c_ulonglong) for n in ("total", "avail", "tpf", "apf", "tv", "av", "aev")]

            status = _Status()
            status.dwLength = ctypes.sizeof(status)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.avail)
        except Exception:
            pass
    return None


def memory_now() -> dict[str, Any]:
    """Bytes a render could use right now (``free`` is ``None`` when nothing can be measured) and what decided it."""
    rss, container, system = process_rss(), _container_headroom(), _system_free()
    options: list[tuple[int, str]] = []
    if container is not None:
        options.append((container[0], "container"))
    elif rss is not None:
        options.append((FALLBACK_CEILING_BYTES - rss, "ceiling"))
    if system is not None:
        options.append((system, "system"))
    free, source = min(options) if options else (None, "unknown")
    return {"free": free, "source": source, "rss": rss, "limit": container[1] if container else None}


# -- what a take needs --------------------------------------------------------------------------------------


def estimate_bytes(*, bars: int, loops: int, bar_sec: float, style: str = "", strings: bool = False, sr: int = 44100) -> int:
    samples = sr * max(0.0, float(bar_sec)) * max(1, int(bars)) * max(1, int(loops)) + sr
    arrays = _ARRAYS_BY_STYLE.get(str(style or "").strip().lower(), _ARRAYS_DEFAULT)
    if strings:
        arrays += _ARRAYS_STRINGS
    try:
        import backing_band_balance

        if backing_band_balance.enabled():
            arrays += _ARRAYS_BAND_BALANCE
    except Exception:
        pass
    in_memory = int((samples * 8 * arrays + FIXED_BYTES) * SAFETY)
    try:
        import backing_take_storage as _storage

        if _storage.wanted(int(samples)):
            # A long take renders from scratch disk (buses paged to a file): measured 2026-12-17 on 7 songs at 10 loops
            # (up to 101 min): process memory over its start stayed within 6.1 MB per minute of music, plus the finished
            # WAV's bytes (2 per sample) that the caller reads back.
            return min(in_memory, int((samples * PAGED_BYTES_PER_SAMPLE + PAGED_FIXED_BYTES + FIXED_BYTES) * SAFETY))
    except Exception:
        pass
    return in_memory


def audio_seconds(args: tuple, kw: dict[str, Any]) -> float | None:
    """Seconds of music a ``generate_backing_track`` call renders (``None`` when they cannot be read)."""
    take = _describe(args, kw)
    return None if take is None else take["bars"] * take["bar_sec"] * take["loops"]


def _describe(args: tuple, kw: dict[str, Any]) -> dict[str, Any] | None:
    """Length and style of a ``generate_backing_track`` call, or ``None`` when they cannot be read."""
    try:
        from backing_audio import _coerce_chord_events, meter_timing

        names = ("chords", "bpm", "loops", "style")
        call = {**dict(zip(names, args)), **kw}
        ts = call.get("time_signature") or (args[7] if len(args) > 7 else "4/4")
        return {
            "bars": max(1, len(_coerce_chord_events(call.get("chords")))),
            "loops": max(1, int(call.get("loops") or 1)),
            "bar_sec": float(meter_timing(call.get("bpm") or 100, ts).bar_sec),
            "style": str(call.get("style") or "Pop groove"),
            "strings": bool(call.get("strings")),
        }
    except Exception:
        return None


# -- giving memory back -------------------------------------------------------------------------------------


_TRIM: Any = None


def release_memory() -> bool:
    """Hand freed memory back to the system (glibc only; elsewhere it already goes back). Never raises."""
    global _TRIM
    if _TRIM is None:
        try:
            _TRIM = ctypes.CDLL("libc.so.6").malloc_trim if sys.platform.startswith("linux") else False
        except Exception:
            _TRIM = False
    if not _TRIM:
        return False
    try:
        return bool(_TRIM(0))
    except Exception:
        return False


def _relieve() -> None:
    try:
        from backing_wav_runtime_cache import BACKING_WAV_CACHE

        BACKING_WAV_CACHE.move_to_disk()
    except Exception:
        pass
    gc.collect()
    release_memory()


# -- admission ----------------------------------------------------------------------------------------------


_cond = threading.Condition()
_running: dict[int, int] = {}
#: The process size when the first of the renders now running was admitted.
_base_rss: int | None = None
_ids = iter(range(1, 1 << 62))
_announced = False
#: A Key Cycle neighbour asks again every 2 s: the same refusal is answered from here for a moment.
_REFUSAL_SEC = 15.0
_refusals: dict[tuple, tuple[float, BackingRenderTooLarge]] = {}


def _gb(n: int) -> str:
    return f"{max(0, n) / 1e9:.1f} GB"


def _too_large(take: dict[str, Any], needed: int, available: int) -> BackingRenderTooLarge:
    fits = [n for n in range(1, take["loops"]) if estimate_bytes(**{**take, "loops": n}) <= available]
    best = max(fits, default=0)
    minutes = take["bars"] * take["bar_sec"] * take["loops"] / 60.0
    advice = (
        f"Choose {best} loop{'s' if best != 1 else ''} or fewer for now." if best
        else "Please try again in a few minutes, or choose a shorter section."
    )
    return BackingRenderTooLarge(
        f"This backing track would be {minutes:.0f} minutes long at {take['loops']} loops and needs more memory than "
        f"the server has free right now (about {_gb(needed)} needed, {_gb(available)} free). {advice}",
        needed=needed, available=available, max_loops=best,
    )


def _available(now: dict[str, Any], needed: int) -> int | None:
    # A short take keeps a margin of its own size, so ordinary previews are not refused on a busy server.
    return None if now["free"] is None else int(now["free"]) - min(MARGIN_BYTES, needed)


def _still_coming(rss: int | None) -> int:
    """What the running renders may still take. The part they already took is no longer free: it counts once."""
    total = sum(_running.values())
    if not total or rss is None or _base_rss is None:
        return total
    return max(0, total - max(0, int(rss) - _base_rss))


def room_beside(args: tuple, kw: dict[str, Any]) -> bool:
    """Whether a ``generate_backing_track`` call would be admitted right now, beside the renders that are running."""
    take = _describe(args, kw)
    if take is None or not enabled():
        return True
    needed = estimate_bytes(**take)
    now = memory_now()
    available = _available(now, needed)
    with _cond:
        return available is None or needed <= available - _still_coming(now["rss"])


def _admit(take: dict[str, Any]) -> int:
    global _announced, _base_rss
    needed = estimate_bytes(**take)
    key = tuple(sorted(take.items()))
    known = _refusals.get(key)
    if known is not None and time.monotonic() < known[0]:
        raise known[1].with_traceback(None)
    deadline = time.monotonic() + WAIT_SEC
    relieved = False
    while True:
        control.check_stop()  # a request nobody waits for any more does not wait for memory either
        with _cond:
            now = memory_now()
            available = _available(now, needed)
            others = _still_coming(now["rss"])
            if available is None or needed <= available - others:
                if not _running:
                    _base_rss = now["rss"]
                ticket = next(_ids)
                _running[ticket] = needed
                if not _announced:
                    _announced = True
                    _log.warning("[backing_memory] decided_by=%s limit_mb=%s rss_mb=%s free_mb=%s", now["source"],
                                 (now["limit"] or 0) // _MB, (now["rss"] or 0) // _MB, (now["free"] or 0) // _MB)
                return ticket
            if relieved and _running:
                left = deadline - time.monotonic()
                if left <= 0:
                    raise BackingRenderBusy(
                        "The server is still preparing other long backing tracks. Please press Play again in a moment.")
                _cond.wait(timeout=min(1.0, left))
                continue
            if relieved:
                _log.warning("[backing_memory] refused needed_mb=%s free_mb=%s decided_by=%s", needed // _MB,
                             available // _MB, now["source"])
                refusal = _too_large(take, needed, available)
                if len(_refusals) > 64:
                    _refusals.clear()
                _refusals[key] = (time.monotonic() + _REFUSAL_SEC, refusal)
                raise refusal
        relieved = True  # cached takes go to disk first; outside the lock, it writes files
        _relieve()


def _leave(ticket: int) -> None:
    global _base_rss
    with _cond:
        needed = _running.pop(ticket, 0)
        if _running and _base_rss is not None:
            _base_rss += needed // 10  # its finished WAV stays: that is not the other renders' memory
        _cond.notify_all()



# -- measured peak per render (telemetry; only when this is the only render running) -------------------------


def _status_mb(key: str) -> float | None:
    try:
        with open("/proc/self/status", encoding="ascii") as fh:
            for line in fh:
                if line.startswith(key + ":"):
                    return int(line.split()[1]) / 1024.0
    except (OSError, ValueError, IndexError):
        pass
    return None


def _peak_start(take: dict[str, Any] | None) -> tuple[float, float] | None:
    """Reset the peak counter and note the start; ``None`` when another render runs or the kernel offers no counter."""
    try:
        if take is None or len(_running) != 1:
            return None
        before = _status_mb("VmRSS")
        if before is None:
            return None
        with open("/proc/self/clear_refs", "w", encoding="ascii") as fh:
            fh.write("5")
        est = estimate_bytes(**{k: take[k] for k in ("bars", "loops", "bar_sec", "style", "strings")}) / 1048576.0
        return before, est
    except Exception:
        return None


def _peak_report(probe: tuple[float, float] | None) -> None:
    """One log line: estimate against the real peak above the starting size (so the estimate can be checked)."""
    if probe is None:
        return
    try:
        peak = _status_mb("VmHWM")
        if peak is not None:
            _log.warning("[backing_memory] done est_mb=%d peak_over_start_mb=%d start_mb=%d", probe[1], peak - probe[0], probe[0])
    except Exception:
        pass


def guarded_render(fn):
    """Wrap the render entry point: wait for room or refuse before it starts, hand memory back when it ends."""

    @functools.wraps(fn)
    def wrapper(*args: Any, **kw: Any) -> Any:
        take = _describe(args, kw)
        ticket = _admit(take) if take is not None and enabled() else None
        probe = _peak_start(take) if ticket is not None else None
        seconds = take["bars"] * take["bar_sec"] * take["loops"] if take is not None else None
        try:
            with control.render_run(seconds):  # admitted: from here on a short take makes a long one wait
                return fn(*args, **kw)
        except BaseException as exc:
            # A failed render's frames still hold its buffers through the traceback.
            traceback.clear_frames(exc.__traceback__)
            raise
        finally:
            _peak_report(probe)
            release_memory()
            if ticket is not None:
                _leave(ticket)

    return wrapper
