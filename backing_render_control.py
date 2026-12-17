"""Cooperative control of a running Backing render: stop it between two bars, or let a short take go first.

A render is one long numpy call chain on one thread, so nothing outside can interrupt it. The renderer calls
:func:`checkpoint` once per bar and between its mixing stages. There, and only there:

* a render whose queue job is no longer wanted raises :class:`BackingRenderCancelled` (its buffers go with it);
* a long render waits while a short one (a Composition preview, a Mission, a two-chorus jam) renders, so the short
  one gets the processor to itself instead of sharing it for a minute. Nothing already rendered is thrown away.

A checkpoint never touches the audio: a render that is not cancelled gives the same bytes with or without it.
"""

from __future__ import annotations

import os
import threading
import time
from contextlib import contextmanager
from typing import Any, Callable, Iterator


def _env_sec(name: str, default: float) -> float:
    try:
        return float(os.environ.get(name) or default)
    except ValueError:
        return float(default)


#: A take up to this many seconds of music is short (most songs at the default two loops; about ten seconds of work):
#: it may render beside a long one, which waits for it.
EXPRESS_AUDIO_SEC = _env_sec("BACKING_RENDER_EXPRESS_AUDIO_SEC", 400.0)
#: A long render gives way to short ones for at most this long in all; after that it runs on beside them.
MAX_PAUSE_SEC = _env_sec("BACKING_RENDER_MAX_PAUSE_SEC", 45.0)
#: How often a running render asks whether it is still wanted.
POLL_SEC = 0.1


class BackingRenderCancelled(BaseException):
    """The render was stopped on purpose. Not an ``Exception``: the renderer's own fallbacks must not swallow it."""


class StopToken:
    """Asks ``should_stop`` now and then; once it says yes (a reason) the render stays stopped."""

    def __init__(self, should_stop: Callable[[], str] | None = None, *, background: bool = False) -> None:
        self._should_stop = should_stop
        self._next = 0.0
        self.reason = ""
        self.background = background  # nobody is waiting for it: it never makes another render wait

    def stop(self, reason: str) -> None:
        self.reason = self.reason or str(reason or "stopped")

    def check(self) -> None:
        if not self.reason and self._should_stop is not None:
            now = time.monotonic()
            if now >= self._next:
                self._next = now + POLL_SEC
                self.reason = str(self._should_stop() or "")
        if self.reason:
            raise BackingRenderCancelled(self.reason)


class _Run:
    __slots__ = ("token", "express", "paused")

    def __init__(self, token: StopToken | None, express: bool) -> None:
        self.token, self.express, self.paused = token, express, 0.0


_local = threading.local()
_gate = threading.Condition()
_express_runs = 0


def express_take(audio_sec: float | None) -> bool:
    return audio_sec is not None and 0.0 < float(audio_sec) <= EXPRESS_AUDIO_SEC


@contextmanager
def stop_token(token: StopToken | None) -> Iterator[None]:
    """The renders this thread starts inside obey ``token``."""
    before = getattr(_local, "token", None)
    _local.token = token
    try:
        yield
    finally:
        _local.token = before


@contextmanager
def render_run(audio_sec: float | None) -> Iterator[None]:
    """One render on this thread, from its admission to its end."""
    global _express_runs
    token = getattr(_local, "token", None)
    express = express_take(audio_sec) and not (token is not None and token.background)
    before = getattr(_local, "run", None)
    _local.run = _Run(token, express)
    if express:
        with _gate:
            _express_runs += 1
    try:
        yield
    finally:
        _local.run = before
        if express:
            with _gate:
                _express_runs -= 1
                _gate.notify_all()


def check_stop() -> None:
    """Raise if this thread's render is no longer wanted (also while it still waits for memory)."""
    token = getattr(_local, "token", None)
    if token is not None:
        token.check()


def checkpoint() -> None:
    """Between two bars or two mixing stages. Costs nothing outside a render."""
    run = getattr(_local, "run", None)
    if run is None:
        return
    if run.token is not None:
        run.token.check()
    if run.express or not _express_runs:
        return
    while run.paused < MAX_PAUSE_SEC:
        t0 = time.monotonic()
        with _gate:
            if not _express_runs:
                return
            _gate.wait(timeout=min(POLL_SEC, MAX_PAUSE_SEC - run.paused))
        run.paused += time.monotonic() - t0
        if run.token is not None:
            run.token.check()


def current_pause() -> float:
    """Seconds this thread's render has given way so far (tests, measurements)."""
    run = getattr(_local, "run", None)
    return 0.0 if run is None else float(run.paused)


__all__ = ["BackingRenderCancelled", "EXPRESS_AUDIO_SEC", "MAX_PAUSE_SEC", "StopToken", "check_stop", "checkpoint",
           "express_take", "render_run", "stop_token"]
