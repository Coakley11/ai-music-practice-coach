"""The queue of Backing renders: who goes next, who is still waiting, and what is no longer worth finishing.

It replaces a one-worker ``ThreadPoolExecutor``: same ``submit(fn, *args, **kwargs) -> Future``. What differs:

* **A request, not a job, is what a session holds.** Every ``submit`` returns that request's own future. Requests
  with the same ``key`` (the arrangement's signature) share one render, also between sessions; the render stops only
  when no request is left.
* **Cancelling works while rendering.** The renderer stops at its next bar and frees its buffers.
* **Abandoned requests delay nobody.** A request is live while its session is connected and looks at it now and
  then (``touch``). A render without a live request gives way as soon as a live one waits, is not started, and is
  dropped if nobody comes back.
* **Order.** Each request has a due time: when it was made, plus its length (a short take may pass a long one that
  was asked for a little earlier), plus a minute if nobody is waiting for it yet (a Key Cycle neighbour). Earliest
  first. The due time never moves, so nothing waits for ever, and one session's repeated requests fall behind.
* **One long render at a time** (memory). A short take somebody waits for renders beside it on a second worker
  while the long one pauses (``backing_render_control``); the memory guard still decides whether both fit.
* A Key Cycle neighbour being rendered gives way to a musician whose turn is earlier, at most twice; it starts again
  afterwards.

The queue knows nothing about songs: a job is a callable with a length, so a take rendered in segments can submit
each segment.
"""

from __future__ import annotations

import logging
import threading
import time
from collections import deque
from concurrent.futures import Future
from typing import Any, Callable, Hashable

import backing_render_control as control

_log = logging.getLogger(__name__)

PLAY = "play"
PREFETCH = "prefetch"

#: Render seconds per second of music before anything was measured on this server.
INITIAL_RATE = 0.06
#: A request may be passed by one that is N seconds of rendering shorter for up to N times this many seconds.
LENGTH_WEIGHT = 2.0
#: A Key Cycle neighbour goes behind every musician's request made up to this many seconds later.
PREFETCH_DELAY_SEC = 60.0
#: A request nobody looked at for this long is no longer live (the pollers look every 0.5 - 2 s).
LEASE_SEC = 75.0
#: A connection may drop for this long (phone, proxy) before the session counts as gone.
AWAY_GRACE_SEC = 5.0
#: A request that is not live is dropped after this long; a released one (Stop, left the page) much sooner.
DROP_SEC = 120.0
RELEASED_DROP_SEC = 15.0
#: A neighbour gives way only if it still has this much to do, and at most this many times.
PREEMPT_MIN_LEFT_SEC = 5.0
MAX_PREEMPTIONS = 2


def session_connected(owner: str) -> bool:
    """False only when Streamlit is running and no longer has ``owner`` connected."""
    try:
        from streamlit.runtime import Runtime

        return not Runtime.exists() or bool(Runtime.instance().is_active_session(owner))
    except Exception:
        return True


class RenderCall:
    """A render with what the queue needs to know: ``submit(RenderCall(fn, ...), *args, **kwargs)``."""

    __slots__ = ("fn", "key", "owner", "kind", "audio_sec", "fits")

    def __init__(self, fn: Callable[..., Any], *, key: Hashable = None, owner: str = "", kind: str = PLAY,
                 audio_sec: float | None = None, fits: Callable[[], bool] | None = None) -> None:
        self.fn, self.key, self.owner, self.kind = fn, key, str(owner or ""), kind
        self.audio_sec = audio_sec
        self.fits = fits  # is there memory for it beside the render that is running?

    def __call__(self, *args: Any, **kwargs: Any) -> Any:
        return self.fn(*args, **kwargs)


class RenderFuture(Future):
    """One session's request. ``cancel()`` always works until the result is there."""

    def __init__(self, queue: "RenderQueue", owner: str, kind: str) -> None:
        super().__init__()
        self._queue = queue
        self.owner, self.kind = owner, kind
        self.at = self._touched = time.monotonic()
        self._away_since: float | None = None
        self._released_at: float | None = None
        self._dead_since: float | None = None
        self.job: "_Job | None" = None  # only while it is waiting or being rendered

    def touch(self) -> None:
        """The session still wants this take (it polled it, or it is waiting for it)."""
        self._touched, self._released_at = time.monotonic(), None

    def release(self) -> None:
        """The session stopped waiting, but may ask again in a moment: keep it only while it costs nobody anything."""
        if self._released_at is None:
            self._released_at = time.monotonic()
        self._queue.wake()

    def live(self, now: float) -> bool:
        ok = self._released_at is None and now - self._touched <= LEASE_SEC
        if ok and self.owner:
            if self._queue.session_connected(self.owner):
                self._away_since = None
            else:
                self._away_since = self._away_since or now
                ok = now - self._away_since <= AWAY_GRACE_SEC
        if ok:
            self._dead_since = None
        elif self._dead_since is None:
            self._dead_since = now
        return ok

    def expired(self, now: float) -> bool:
        if self.live(now) or self._dead_since is None:
            return False
        return now - self._dead_since > (RELEASED_DROP_SEC if self._released_at is not None else DROP_SEC)

    def cancel(self) -> bool:
        cancelled = super().cancel()
        if cancelled:
            self._queue._forget(self)
        return cancelled


class _Job:
    __slots__ = ("key", "call", "args", "kwargs", "audio_sec", "requests", "token", "started", "preemptions", "lane",
                 "room", "queued")

    def __init__(self, call: RenderCall, args: tuple, kwargs: dict) -> None:
        self.key, self.call, self.args, self.kwargs = call.key, call, args, kwargs
        self.audio_sec = float(call.audio_sec or 0.0)
        self.requests: list[RenderFuture] = []
        self.token: control.StopToken | None = None
        self.started = 0.0
        self.preemptions = 0
        self.lane = ""
        self.room = True
        self.queued = time.monotonic()

    def live_requests(self, now: float) -> list[RenderFuture]:
        return [r for r in self.requests if r.live(now)]

    def expired(self, now: float) -> bool:
        return all(r.expired(now) for r in self.requests)


class RenderQueue:
    def __init__(self, *, connected: Callable[[str], bool] = session_connected, name: str = "backing-render") -> None:
        self._cond = threading.Condition()
        self._waiting: list[_Job] = []
        self._running: list[_Job] = []
        self._threads: dict[str, threading.Thread] = {}
        self._name = name
        self._closed = False
        self.session_connected = connected
        self.rate = INITIAL_RATE
        self.stats = {"started": 0, "finished": 0, "failed": 0, "cancelled": 0, "dropped": 0, "gave_way": 0, "shared": 0}
        self.history: "deque[dict[str, Any]]" = deque(maxlen=64)
        #: Called now and then from a worker (unclaimed results, see backing_wav_runtime_cache).
        self.housekeeping: Callable[[], bool] | None = None

    # -- asking ------------------------------------------------------------------------------------------
    def submit(self, fn: Callable[..., Any], /, *args: Any, **kwargs: Any) -> RenderFuture:
        call = fn if isinstance(fn, RenderCall) else RenderCall(fn)
        request = RenderFuture(self, call.owner, call.kind)
        with self._cond:
            job = None
            if call.key is not None:
                # A running render that was just told to stop starts again for this request (see _render).
                job = next((j for j in self._running + self._waiting if j.key == call.key), None)
            if job is None:
                job = _Job(call, args, kwargs)
                self._waiting.append(job)
            else:
                self.stats["shared"] += 1
            request.job = job
            job.requests.append(request)
            if job.token is not None and request.kind == PLAY:
                job.token.background = False
            self._start_threads()
            self._cond.notify_all()
        return request

    def _forget(self, request: RenderFuture) -> None:
        with self._cond:
            job, request.job = request.job, None
            if job is not None and request in job.requests:
                job.requests.remove(request)
            self._cond.notify_all()

    def position(self, request: Any) -> int:
        """How many other renders come before this one (0: it is being rendered or is next)."""
        with self._cond:
            job = getattr(request, "job", None)
            if job is None or request.done() or job in self._running:
                return 0
            now = time.monotonic()
            due = self._due(job, now) or request.at
            ahead = [j for j in self._waiting if j is not job and (self._due(j, now) or float("inf")) < due]
            return len(ahead) + sum(1 for j in self._running if self._stop_reason(j, now) == "")

    def wake(self) -> None:
        with self._cond:
            self._cond.notify_all()

    # -- deciding (under the lock) -------------------------------------------------------------------------
    def _cost(self, job: _Job) -> float:
        return job.audio_sec * self.rate

    def _due(self, job: _Job, now: float) -> float | None:
        """When this job's turn is, or ``None`` while nobody waits for it."""
        times = [r.at + (PREFETCH_DELAY_SEC if r.kind == PREFETCH else 0.0) for r in job.live_requests(now)]
        # The length counts at a fixed rate: a due time never moves.
        return min(times) + LENGTH_WEIGHT * INITIAL_RATE * job.audio_sec if times else None

    def _wanted_now(self, job: _Job, now: float) -> bool:
        return any(r.kind == PLAY for r in job.live_requests(now))

    def _express(self, job: _Job, now: float) -> bool:
        return control.express_take(job.audio_sec) and self._wanted_now(job, now)

    def _pick(self, lane: str) -> _Job | None:
        now = time.monotonic()
        for job in [j for j in self._waiting if j.expired(now)]:
            self._waiting.remove(job)
            self._drop(job)
        ready = [(due, i, j) for i, j in enumerate(self._waiting) if (due := self._due(j, now)) is not None]
        if lane == "express":
            # Only beside a long render: a second short one would share the processor with the first.
            if not any(j.lane == "main" and not self._express(j, now) for j in self._running):
                return None
            ready = [r for r in ready if self._express(r[2], now)]
            for _due, _i, job in ready:  # one that does not fit keeps its place for the main worker
                job.room = job.call.fits is None or bool(job.call.fits())
            ready = [r for r in ready if r[2].room]
        if not ready:
            return None
        job = min(ready)[2]
        self._waiting.remove(job)
        job.lane, job.started = lane, now
        job.token = control.StopToken(lambda: self._ask(job), background=not self._wanted_now(job, now))
        self._running.append(job)
        self.stats["started"] += 1
        self._cond.notify_all()  # the other worker may have something to do beside it
        return job

    def _drop(self, job: _Job) -> None:
        self.stats["dropped" if job.requests else "cancelled"] += 1
        for r in list(job.requests):
            r.cancel()

    def _ask(self, job: _Job) -> str:
        with self._cond:
            return self._stop_reason(job, time.monotonic())

    def _stop_reason(self, job: _Job, now: float) -> str:
        """Why a running render should stop now ('' = carry on)."""
        if job.expired(now):  # also when every request was cancelled
            return "cancelled"
        live = job.live_requests(now)
        if not live:
            return "gave way" if self._someone_waits(job, now) else ""
        if any(r.kind == PLAY for r in live) or job.preemptions >= MAX_PREEMPTIONS:
            return ""
        left = self._cost(job) - (now - job.started)
        # A neighbour whose turn had come (it waited long enough) is not stopped by a later request.
        before = self._due(job, now)
        return "gave way" if left >= PREEMPT_MIN_LEFT_SEC and self._someone_waits(job, now, before=before) else ""

    def _someone_waits(self, job: _Job, now: float, *, before: float | None = None) -> bool:
        """A live request needs this job's worker (a short take has its own beside a long render). With ``before``:
        a musician's, whose turn is before that due time."""
        beside = job.lane == "main" and not self._express(job, now)
        for other in self._waiting:
            due = self._due(other, now)
            if due is None or (beside and other.room and self._express(other, now)):
                continue
            if before is None or (due < before and self._wanted_now(other, now)):
                return True
        return False

    # -- rendering ---------------------------------------------------------------------------------------
    def _start_threads(self) -> None:
        for lane in ("main", "express"):
            t = self._threads.get(lane)
            if t is None or not t.is_alive():
                t = threading.Thread(target=self._work, args=(lane,), name=f"{self._name}-{lane}", daemon=True)
                self._threads[lane] = t
                t.start()

    def _work(self, lane: str) -> None:
        pending_claims = False
        while True:
            with self._cond:
                if self._closed:
                    return
                job = self._pick(lane)
                if job is None:
                    # Waiting requests may go stale or come back without a notification.
                    self._cond.wait(timeout=1.0 if self._waiting else 30.0 if pending_claims else None)
            if job is not None:
                self._render(job)
                job = None
            if lane == "main" and self.housekeeping is not None:
                try:
                    pending_claims = bool(self.housekeeping())
                except Exception:
                    pending_claims = False

    def _render(self, job: _Job) -> None:
        result = error = None
        stopped = ""
        try:
            with control.stop_token(job.token):
                result = job.call(*job.args, **job.kwargs)
            stopped = job.token.reason  # told to stop, yet it returned: something swallowed the stop. Not a take.
        except control.BackingRenderCancelled as exc:
            stopped = str(exc) or "cancelled"
        except BaseException as exc:
            error = exc
        took = time.monotonic() - job.started
        # The musician's wait is queue wait + rendering + starting the player: the first two are told apart here.
        _log.warning("[backing_queue] done lane=%s end=%s waited_s=%.1f render_s=%.1f audio_s=%.0f", job.lane, stopped or ("ok" if error is None else "error"),
                     max(0.0, job.started - job.queued), took, job.audio_sec)
        with self._cond:
            self._running.remove(job)
            self.history.append({"key": job.key, "lane": job.lane, "took": round(took, 2),
                                 "end": stopped or ("ok" if error is None else "error")})
            requests: list[RenderFuture] = []
            if stopped and not job.expired(time.monotonic()):
                # It gave way, or somebody asked for it again while it was stopping: it starts again later.
                if stopped == "gave way":
                    job.preemptions += 1
                    self.stats["gave_way"] += 1
                job.token, job.lane = None, ""
                self._waiting.append(job)
            elif stopped:
                self._drop(job)
            else:
                requests, job.requests = job.requests, []
                for r in requests:
                    r.job = None  # no cycle: the take's bytes go when its reader lets go of them
                self.stats["finished" if error is None else "failed"] += 1
                if error is None and job.audio_sec >= 60 and took > 0:
                    self.rate += 0.3 * (min(1.0, took / job.audio_sec) - self.rate)
            self._cond.notify_all()
        # Outside the lock: a future's callbacks run here (they store the take).
        for r in requests:
            if not r.set_running_or_notify_cancel():
                continue
            if error is not None:
                r.set_exception(error)
            else:
                r.set_result(result)
        result = error = None  # the error's traceback refers to this frame

    # -- the end ------------------------------------------------------------------------
    def shutdown(self, wait: bool = True) -> None:
        with self._cond:
            self._closed = True
            for job in self._running + self._waiting:
                for r in list(job.requests):
                    r.cancel()
            self._waiting.clear()
            self._cond.notify_all()
        if wait:
            for t in self._threads.values():
                t.join(timeout=30)

    def wait_idle(self, timeout: float = 30.0) -> bool:
        end = time.monotonic() + timeout
        with self._cond:
            while self._waiting or self._running:
                left = end - time.monotonic()
                if left <= 0:
                    return False
                self._cond.wait(timeout=min(0.2, left))
        return True


__all__ = ["PLAY", "PREFETCH", "RenderCall", "RenderFuture", "RenderQueue", "session_connected"]
