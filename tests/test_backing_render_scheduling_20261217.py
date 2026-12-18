"""Queue of Backing renders: cancelling, sharing, order, short takes first, abandoned sessions (2026-12-17).

Synthetic renders (a loop of "bars" that sleeps and calls the renderer's checkpoint) unless the real one is named.
"""
from __future__ import annotations

import ast
import functools
import gc
import hashlib
import threading
import time
import weakref
from concurrent.futures import CancelledError, Future
from pathlib import Path
from types import SimpleNamespace

import pytest

import backing_audio as ba
import backing_render_guard as guard
import backing_wav_runtime_cache as rc

ROOT = Path(__file__).resolve().parents[1]
BAR = 0.02


def _checkpoint():
    getattr(ba, "_checkpoint", lambda: None)()  # the code before this change has none


class Studio:
    """Fake renderer: ``render(name, bars)`` takes ``bars * BAR`` seconds and can only be stopped between bars."""

    def __init__(self):
        self.started, self.finished, self.stopped = [], [], []

    def render(self, name, bars=50, **_kw):
        self.started.append(name)
        try:
            for _ in range(bars):
                _checkpoint()
                time.sleep(BAR)
        except BaseException:
            self.stopped.append(name)
            raise
        self.finished.append(name)
        return f"wav-{name}".encode()


def until(check, timeout=10.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if check():
            return True
        time.sleep(0.005)
    return bool(check())


@pytest.fixture
def q():
    from backing_render_queue import RenderQueue

    gone: set[str] = set()
    queue = RenderQueue(connected=lambda owner: owner not in gone)
    queue.gone = gone
    yield queue
    queue.shutdown()


def call(studio, name, owner, *, kind="play", audio=600.0, key=None):
    from backing_render_queue import RenderCall

    return RenderCall(studio.render, key=key or name, owner=owner, kind=kind, audio_sec=audio)


@functools.lru_cache
def app_code():
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    body = [n for n in ast.parse(src).body if (isinstance(n, ast.FunctionDef) and n.name == "_cached_backing_wav_nonblocking")
            or (isinstance(n, ast.ImportFrom) and n.module == "backing_wav_runtime_cache")]
    future = ast.ImportFrom("__future__", [ast.alias("annotations")], 0)
    return compile(ast.fix_missing_locations(ast.Module([future, *body], [])), "app", "exec")


# -- the app's own request path (works on the code before this change too) --------------------------------------
@pytest.fixture
def app(monkeypatch):
    """``_cached_backing_wav_nonblocking``, taken from the app's source."""
    studio = Studio()
    scope = {"Any": object, "_kc_regen_timing": lambda *_a: None, "generate_backing_track": None}
    exec(app_code(), scope)
    who = threading.local()
    monkeypatch.setattr(rc, "_current_session_owner", lambda: getattr(who, "id", ""))

    def ask(owner, sig, *, bars=50, request=None, prefetch=False):
        scope["generate_backing_track"] = lambda events, **_kw: studio.render(events, bars)
        return as_session(owner, lambda: scope["_cached_backing_wav_nonblocking"](
            sig, backing_events=sig[1], bpm=100, loops=1, style="", level="", song_title="", song_artist="",
            time_signature="4/4", take_request=request if request is not None else ("r", owner, sig),
            install_when_done=prefetch))

    def as_session(owner, fn):
        who.id = owner
        try:
            return fn()
        finally:
            who.id = ""

    yield SimpleNamespace(ask=ask, studio=studio, scope=scope, as_session=as_session)
    for owner in ("a", "b", "c", ""):
        who.id = owner
        for sig in list(rc.BACKING_WAV_FUTURES):
            fut = rc.BACKING_WAV_FUTURES.pop(sig, None)
            if fut is not None:
                fut.cancel()
    who.id = ""
    for sig in [k for k in rc.BACKING_WAV_CACHE if isinstance(k, tuple) and k[:1] == ("_s",)]:
        rc.BACKING_WAV_CACHE.pop(sig, None)
    until(lambda: len(studio.started) == len(studio.finished) + len(studio.stopped), 5)


def sig(name):
    return ("_s", name)


def test_a_new_take_stops_the_one_it_replaces(app):
    assert app.ask("a", sig("old"))[1] == "started"
    assert until(lambda: app.studio.started == ["old"])
    assert app.ask("a", sig("new"), bars=5)[1] == "started"
    assert until(lambda: app.studio.finished == ["new"], 5)
    assert app.studio.stopped == ["old"]
    assert app.ask("a", sig("new")) == (b"wav-new", "ready")
    assert sig("old") not in rc.BACKING_WAV_CACHE and sig("old") not in rc.BACKING_WAV_FUTURES


def test_two_sessions_wanting_the_same_take_share_one_render_and_keep_their_requests(app):
    assert app.ask("a", sig("x"), bars=30)[1] == "started"
    assert until(lambda: app.studio.started == ["x"])
    assert app.ask("b", sig("x"), bars=30)[1] == "started"
    assert app.ask("a", sig("x"))[1] == "pending" and app.ask("b", sig("x"))[1] == "pending"
    assert app.as_session("a", lambda: rc.BACKING_WAV_FUTURES[sig("x")]._backing_take_request) == ("r", "a", sig("x"))
    assert until(lambda: app.studio.finished == ["x"], 5)
    assert app.ask("a", sig("x")) == (b"wav-x", "ready") and app.ask("b", sig("x")) == (b"wav-x", "ready")
    assert rc.BACKING_WAV_FUTURES.total() == 0
    assert app.studio.started == ["x"]


def test_a_shared_take_goes_on_until_the_last_session_leaves_it(app):
    app.ask("a", sig("x"))
    until(lambda: app.studio.started == ["x"])
    app.ask("b", sig("x"))
    app.ask("a", sig("y"), bars=2)  # a moves on
    time.sleep(0.15)
    assert app.studio.stopped == []
    app.ask("b", sig("z"), bars=2)  # so does b
    assert until(lambda: app.studio.stopped == ["x"], 5)
    assert until(lambda: sorted(app.studio.finished) == ["y", "z"], 5)


def test_a_neighbour_becomes_the_key_that_is_played_without_starting_again(app):
    app.ask("a", sig("next"), bars=30, prefetch=True, request="prefetch")
    until(lambda: app.studio.started == ["next"])
    assert app.ask("a", sig("next"), bars=30, request="step")[1] == "started"  # its own request, never relabelled
    assert app.as_session("a", lambda: rc.BACKING_WAV_FUTURES[sig("next")]._backing_take_request) == "step"
    assert until(lambda: app.studio.finished == ["next"], 5)
    assert app.ask("a", sig("next"), request="step") == (b"wav-next", "ready")
    assert app.studio.started == ["next"]


def test_a_musician_waiting_goes_before_neighbours_being_prepared(app):
    app.ask("a", sig("running"), bars=15)
    until(lambda: app.studio.started == ["running"])
    app.ask("b", sig("k+1"), bars=2, prefetch=True)
    app.ask("c", sig("play"), bars=2)
    assert until(lambda: len(app.studio.finished) == 3, 5)
    assert app.studio.started == ["running", "play", "k+1"]


def test_neighbours_of_an_older_request_stop_and_those_of_one_request_stay(app):
    for name, request in (("old+1", "1"), ("new+1", "2"), ("new-1", "2")):
        app.ask("a", sig(name), bars=10, prefetch=True, request=request)
        until(lambda n=name: n in app.studio.started, 0.2)
    assert until(lambda: len(app.studio.finished) == 2, 5)
    assert app.studio.finished == ["new+1", "new-1"] and app.studio.stopped == ["old+1"]
    assert until(lambda: sig("new+1") in rc.BACKING_WAV_CACHE and sig("new-1") in rc.BACKING_WAV_CACHE)
    assert not app.as_session("a", lambda: list(rc.BACKING_WAV_FUTURES))


# -- stopping a running render ---------------------------------------------------------------------------------
def test_cancelling_stops_at_the_next_bar_and_frees_the_worker(q):
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 500)
    assert until(lambda: s.started == ["a"])
    b = q.submit(call(s, "b", "2"), "b", 1)
    t0 = time.monotonic()
    assert a.cancel() and a.cancelled()
    assert b.result(5) == b"wav-b" and time.monotonic() - t0 < 1.0
    assert s.stopped == ["a"]
    with pytest.raises(CancelledError):
        a.result(0)


def test_the_real_renderer_stops_mid_take_and_releases_its_buffers(monkeypatch):
    from backing_render_control import BackingRenderCancelled, StopToken, stop_token

    monkeypatch.setattr(guard, "memory_now", lambda: {"free": None, "source": "test", "rss": None, "limit": None})
    refs, bars = [], []
    real = ba._checkpoint

    def counting():
        f = __import__("sys")._getframe(1)
        if "keys_bus" in f.f_locals and "idx" in f.f_locals:
            bars.append(f.f_locals["idx"])
            if len(bars) == 4:
                refs[:] = [weakref.ref(f.f_locals["audio"]), weakref.ref(f.f_locals["keys_bus"])]
        real()

    monkeypatch.setattr(ba, "_checkpoint", counting)
    token = StopToken(lambda: "cancelled" if len(bars) >= 4 else "")
    monkeypatch.setattr("backing_render_control.POLL_SEC", 0.0)
    events = [{"chord": c, "section": "A"} for c in ["C", "Am7", "F", "G7"] * 4]
    kw = dict(bpm=160, loops=2, style="Jazz swing", song_title="Stop Me", strings=True)
    with pytest.raises(BackingRenderCancelled), stop_token(token):
        ba.generate_backing_track(events, **kw)
    gc.collect()
    assert len(bars) == 4 and [r() for r in refs] == [None, None]
    assert not guard._running and ba._ACTIVE_DRUM_KIT.get() is None
    # The same take afterwards is the take it would have been.
    first = ba.generate_backing_track(events, **kw)
    with stop_token(StopToken(lambda: "")):
        assert hashlib.sha256(ba.generate_backing_track(events, **kw)).digest() == hashlib.sha256(first).digest()


def test_every_stage_after_the_last_bar_can_be_stopped_too(monkeypatch):
    """The mix of a ten-loop take lasts several seconds: checkpoints go on to the WAV bytes."""
    import backing_bass_voice, backing_eq, backing_guitar_amp, backing_horns, backing_loudness

    seen = []
    for mod in (ba, backing_bass_voice, backing_eq, backing_guitar_amp, backing_horns, backing_loudness):
        monkeypatch.setattr(mod, "_checkpoint", lambda m=mod.__name__: seen.append(m))
    ba.generate_backing_track(["C7", "F7"] * 4, bpm=120, style="Jazz swing", horns=("trumpet", "tenor"), song_title="T")
    ba.generate_backing_track(["C5", "F5"] * 4, bpm=120, style="Rock groove", song_title="T")
    assert {"backing_audio", "backing_bass_voice", "backing_horns", "backing_loudness"} <= set(seen)
    assert seen[-1] == "backing_audio"  # the 16-bit conversion


def test_a_render_that_swallowed_the_stop_is_never_handed_out(q):
    def deaf():
        try:
            for _ in range(500):
                _checkpoint(); time.sleep(BAR)
        except BaseException:
            pass
        return b"half a take"

    from backing_render_queue import RenderCall

    with_token = []

    def fn():
        with_token.append(1)
        from backing_render_control import render_run
        with render_run(600.0):
            return deaf()

    a = q.submit(RenderCall(fn, key="k", owner="1", audio_sec=600.0))
    until(lambda: with_token)
    time.sleep(0.05)
    b = q.submit(RenderCall(lambda: b"b", key="k2", owner="2", audio_sec=600.0))
    a.cancel()
    assert b.result(5) == b"b" and a.cancelled()


# The fake renders above are not "renders" for the checkpoint unless they run inside one, as the guard arranges.
@pytest.fixture(autouse=True)
def inside_a_render(monkeypatch):
    try:
        from backing_render_control import render_run
    except ImportError:
        return
    real = Studio.render

    def render(self, name, bars=50, **kw):
        with render_run(bars * 12.0):  # 50 bars: 600 s of music; 5 bars: a short take
            return real(self, name, bars, **kw)

    monkeypatch.setattr(Studio, "render", render)


# -- abandoned requests -----------------------------------------------------------------------------------------
def test_a_closed_tab_holds_nobody_up(q, monkeypatch):
    monkeypatch.setattr("backing_render_queue.AWAY_GRACE_SEC", 0.1)
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 500)
    until(lambda: s.started == ["a"])
    b = q.submit(call(s, "b", "2"), "b", 20)
    q.gone.add("1")
    assert b.result(5) == b"wav-b"
    assert s.stopped == ["a"] and not a.done()  # a short disconnection may still come back for it


def test_a_session_that_comes_back_gets_its_take(q, monkeypatch):
    monkeypatch.setattr("backing_render_queue.AWAY_GRACE_SEC", 0.1)
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 40)
    until(lambda: s.started == ["a"])
    q.gone.add("1")
    b = q.submit(call(s, "b", "2"), "b", 20)
    assert b.result(5) == b"wav-b"
    time.sleep(0.2)
    assert s.started == ["a", "b"]  # nobody waits for a: it is not started
    q.gone.clear()
    assert a.result(5) == b"wav-a"


def test_nobody_returns_so_the_request_is_dropped(q, monkeypatch):
    monkeypatch.setattr("backing_render_queue.AWAY_GRACE_SEC", 0.05)
    monkeypatch.setattr("backing_render_queue.DROP_SEC", 0.2)
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 500)
    until(lambda: s.started == ["a"])
    q.gone.add("1")
    assert until(a.cancelled, 5) and until(lambda: s.stopped == ["a"], 5)
    assert q.wait_idle(5) and not q._waiting and not q._running


def test_a_request_nobody_looks_at_gives_way_and_one_that_is_looked_at_does_not(q, monkeypatch):
    monkeypatch.setattr("backing_render_queue.LEASE_SEC", 0.3)
    s = Studio()
    q.submit(call(s, "left", "1"), "left", 500)
    until(lambda: s.started == ["left"])
    b = q.submit(call(s, "b", "2"), "b", 20)
    until(lambda: (b.touch(), b.done())[1], 5)
    assert b.result(0) == b"wav-b" and s.stopped == ["left"]


def test_stop_lets_others_go_first_and_play_again_at_once_keeps_the_work(q):
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 30)
    until(lambda: s.started == ["a"])
    a.release()
    time.sleep(0.1)
    assert s.stopped == []  # nobody waits: it goes on for a moment
    again = q.submit(call(s, "a", "1"), "a", 30)
    a.cancel()
    assert again.result(5) == b"wav-a" and s.started == ["a"]


def test_an_unclaimed_take_leaves_the_map_for_the_cache(app, monkeypatch):
    monkeypatch.setattr(rc.SessionRenders, "UNCLAIMED_SEC", 0.0)
    app.ask("a", sig("u"), bars=1)
    until(lambda: app.studio.finished == ["u"])
    total = rc.BACKING_WAV_FUTURES.total
    assert until(lambda: (rc.BACKING_WAV_FUTURES.sweep(), total())[1] == 0)
    assert rc.BACKING_WAV_CACHE[sig("u")] == b"wav-u"


# -- order --------------------------------------------------------------------------------------------------------
def order(q, s, jobs):
    """Submit ``(name, owner, kind, audio, age)`` behind a running take; the order they start in."""
    first = q.submit(call(s, "first", "0"), "first", 20)
    until(lambda: s.started == ["first"])
    futs = []
    for name, owner, kind, audio, age in jobs:
        f = q.submit(call(s, name, owner, kind=kind, audio=audio), name, 1)
        f.at -= age
        futs.append(f)
    for f in [first, *futs]:
        f.result(10)
    return s.started[1:]


def test_a_shorter_take_passes_a_longer_one_asked_for_a_little_earlier(q):
    assert order(q, Studio(), [("long", "1", "play", 2400, 5), ("mid", "2", "play", 500, 0)]) == ["mid", "long"]


def test_waiting_counts_so_a_long_take_is_never_starved(q):
    assert order(q, Studio(), [("long", "1", "play", 2400, 400), ("mid", "2", "play", 500, 0)]) == ["long", "mid"]


def test_a_neighbour_waiting_long_enough_gets_its_turn(q):
    jobs = [("k+1", "1", "prefetch", 600, 70), ("play", "2", "play", 600, 0), ("k+2", "3", "prefetch", 600, 30)]
    assert order(q, Studio(), jobs) == ["k+1", "play", "k+2"]


def test_one_session_cannot_push_ahead_by_asking_again(q):
    jobs = [("b", "2", "play", 600, 1), ("a2", "1", "play", 600, 0), ("a3", "1", "play", 600, 0)]
    assert order(q, Studio(), jobs) == ["b", "a2", "a3"]


def test_a_running_neighbour_gives_way_to_a_waiting_musician_but_not_for_ever(q, monkeypatch):
    s = Studio()
    k = q.submit(call(s, "k+1", "1", kind="prefetch", audio=2400), "k+1", 60)
    for name in ("p1", "p2", "p3"):
        until(lambda: s.started and s.started[-1] == "k+1")
        time.sleep(0.05)
        p = q.submit(call(s, name, "2"), name, 20)
        if name != "p3":
            assert p.result(10)
    assert k.result(10) == b"wav-k+1" and p.result(10)
    assert s.started == ["k+1", "p1", "k+1", "p2", "k+1", "p3"] and s.stopped == ["k+1", "k+1"]
    assert s.finished == ["p1", "p2", "k+1", "p3"]


# -- short takes beside a long one --------------------------------------------------------------------------------
def test_a_short_take_renders_beside_a_long_one_which_waits_for_it(q):
    s = Studio()
    long = q.submit(call(s, "long", "1"), "long", 60)
    until(lambda: s.started == ["long"])
    short = q.submit(call(s, "short", "2", audio=60.0), "short", 5)
    assert short.result(5) == b"wav-short" and not long.done()
    assert long.result(10) == b"wav-long"
    assert s.started == ["long", "short"] and s.stopped == []


def test_a_short_take_without_memory_beside_the_long_one_is_next(q):
    from backing_render_queue import RenderCall

    s, room = Studio(), [False]
    long = q.submit(call(s, "long", "1"), "long", 60)
    until(lambda: s.started == ["long"])
    other = q.submit(call(s, "other", "2"), "other", 20)
    short = q.submit(RenderCall(s.render, key="short", owner="3", audio_sec=60.0, fits=lambda: room[0]), "short", 5)
    assert short.result(10) == b"wav-short"
    assert long.done() and not other.done() and s.started[:2] == ["long", "short"]
    assert other.result(10)


def test_two_long_takes_never_render_together(q):
    s = Studio()
    futs = [q.submit(call(s, n, n), n, 20) for n in "abc"]
    peak = 0
    while not all(f.done() for f in futs):
        peak = max(peak, len(s.started) - len(s.finished))
        time.sleep(0.005)
    assert peak == 1


def test_a_render_outside_the_queue_goes_first_too_and_the_pause_is_bounded(monkeypatch):
    import backing_render_control as control

    monkeypatch.setattr(control, "MAX_PAUSE_SEC", 1.0)
    stop, steps = threading.Event(), []

    def long():
        with control.render_run(3000.0):
            while not stop.is_set():
                control.checkpoint()
                steps.append(time.monotonic())
                time.sleep(0.005)

    t = threading.Thread(target=long)
    t.start()
    until(lambda: len(steps) > 3)
    try:
        with control.render_run(30.0):  # a Composition preview on its own session's thread
            time.sleep(0.15)
            n = len(steps)
            time.sleep(0.1)
            assert len(steps) == n  # the long render waits
            assert until(lambda: len(steps) > n + 3, 4)  # but not for ever
    finally:
        stop.set()
        t.join(5)
    assert not control._express_runs


def test_a_neighbour_never_makes_a_long_take_wait():
    import backing_render_control as control

    with control.stop_token(control.StopToken(lambda: "", background=True)), control.render_run(30.0):
        assert control._express_runs == 0


# -- memory guard and errors ------------------------------------------------------------------------------------
def test_a_request_dropped_while_it_waits_for_memory_stops_waiting(monkeypatch):
    from backing_render_control import BackingRenderCancelled, StopToken, stop_token

    take = dict(bars=100, loops=10, bar_sec=2.0, style="Ballad", strings=False)
    monkeypatch.setattr(guard, "_relieve", lambda: None)
    need = guard.estimate_bytes(**take)
    monkeypatch.setattr(guard, "memory_now", lambda: {"free": int(need * 1.5), "source": "t", "rss": 1, "limit": None})
    first = guard._admit(take)
    wanted = [True]
    try:
        threading.Timer(0.2, lambda: wanted.__setitem__(0, False)).start()
        t0 = time.monotonic()
        with pytest.raises(BackingRenderCancelled), stop_token(StopToken(lambda: "" if wanted[0] else "cancelled")):
            guard._admit(take)
        assert time.monotonic() - t0 < 3
    finally:
        guard._leave(first)
    assert not guard._running


def test_memory_a_render_already_took_is_not_counted_twice(monkeypatch):
    monkeypatch.setenv("MUSIC_BACKING_LONG_TAKE", "0")  # this test is about in-memory renders
    gb = 10**9
    long = dict(bars=60, loops=10, bar_sec=2.0, style="Pop groove", strings=False)
    events = [{"chord": "C"}] * 16
    short = ((events,), dict(bpm=120, loops=1, style="Pop groove"))
    need = guard.estimate_bytes(**long)
    assert 1.2 * gb < need < 2.2 * gb  # (with the 30 % reserve of 12-17)
    box = {"free": int(need + 0.65 * gb), "source": "t", "rss": int(0.2 * gb), "limit": None}  # room for it and a little more
    monkeypatch.setattr(guard, "_relieve", lambda: None)
    monkeypatch.setattr(guard, "memory_now", lambda: dict(box))
    ticket = guard._admit(long)
    try:
        assert guard.room_beside(*short)  # nothing allocated yet: kept for the long one, and still enough
        box.update(free=box["free"] - need, rss=box["rss"] + need)  # now it holds all it will need
        assert guard.room_beside(*short)
        guard._leave(guard._admit(guard._describe(*short)))
        box.update(free=int(0.2 * gb))  # something else took the rest
        assert not guard.room_beside(*short)
    finally:
        guard._leave(ticket)
    assert not guard._running


def test_an_error_reaches_every_session_that_asked_and_the_queue_goes_on(q):
    from backing_render_queue import RenderCall

    def broken():
        raise guard.BackingRenderBusy("wait a moment")

    gate = q.submit(RenderCall(lambda: time.sleep(0.1) or b"g", key="g", audio_sec=600.0))
    a = q.submit(RenderCall(broken, key="k", owner="1", audio_sec=600.0))
    b = q.submit(RenderCall(broken, key="k", owner="2", audio_sec=600.0))
    for f in (a, b):
        with pytest.raises(guard.BackingRenderBusy, match="wait a moment"):
            f.result(5)
    assert gate.result(0) == b"g" and q.submit(lambda: b"next").result(5) == b"next"
    assert q.stats["failed"] == 1 and q.stats["shared"] == 1


def test_a_finished_take_is_not_kept_alive_by_the_queue(q):
    from backing_render_queue import RenderCall

    class Wav:
        pass

    f = q.submit(RenderCall(Wav, key="k", audio_sec=600.0))
    ref = weakref.ref(f.result(5))
    assert q.wait_idle(5)
    gc.disable()
    try:
        del f
        assert until(lambda: ref() is None, 2)
    finally:
        gc.enable()


def test_cancelled_dropped_and_finished_requests_leave_nothing_behind(app):
    for i in range(6):
        app.ask("a", sig(f"n{i}"), bars=3)
        app.ask("b", sig(f"n{i % 2}"), bars=3)
    assert until(lambda: app.ask("a", sig("n5"))[1] == "ready", 5)
    assert until(lambda: app.ask("b", sig("n1"))[1] == "ready", 5)
    assert rc.BACKING_WAV_FUTURES.total() == 0
    queue = rc.BACKING_WAV_EXECUTOR
    assert queue.wait_idle(5) and not queue._waiting and not queue._running


# -- what the musician waits for ------------------------------------------------------------------------------------
def test_the_place_in_the_queue(q):
    s = Studio()
    a = q.submit(call(s, "a", "1"), "a", 20)
    until(lambda: s.started == ["a"])
    k = q.submit(call(s, "k", "1", kind="prefetch"), "k", 1)
    b, c = (q.submit(call(s, n, n), n, 1) for n in "bc")
    assert [q.position(f) for f in (a, b, c, k)] == [0, 1, 2, 3]
    assert rc.waiting_text(0) == "" and "after 1 other." in rc.waiting_text(1) and "2 others" in rc.waiting_text(2)


def test_waiting_for_a_take_says_where_it_is_and_can_be_left(q, monkeypatch):
    monkeypatch.setattr(rc, "BACKING_WAV_EXECUTOR", q)
    s, said = Studio(), []
    a = q.submit(call(s, "a", ""), "a", 40)
    until(lambda: s.started == ["a"])
    b = q.submit(call(s, "b", ""), "b", 25)
    assert rc.wait_for_take(b, notice=said.append) == b"wav-b"
    assert said == [rc.waiting_text(1), ""] and a.done()

    class RunEnded(BaseException):
        pass

    def may_stop():
        raise RunEnded

    c = q.submit(call(s, "c", ""), "c", 50)
    with pytest.raises(RunEnded):
        rc.wait_for_take(c, may_stop=may_stop)
    done = Future()
    done.set_exception(TimeoutError("the render's own"))
    with pytest.raises(TimeoutError, match="own"):
        rc.wait_for_take(done)


def test_the_page_stops_waiting_when_the_musician_moves_on():
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    wait = src.split("_wait_for_backing_take(\n", 1)[1][:700]
    assert "may_stop=lambda: st.session_state.get(" in wait and "notice=" in wait
    stop = src.split("def _stop_backing_playback(", 1)[1].split("\ndef ", 1)[0]
    assert "_release_session_renders()" in stop
    assert 'if _studio_page != "backing":' in src
