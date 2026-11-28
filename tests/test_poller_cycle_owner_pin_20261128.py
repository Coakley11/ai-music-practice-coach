"""A take built in the background while the music plays is judged by the poller as the full run that asked for it
judged it (browser trace 2026-11-28, Fly Me to the Moon, Key Cycling off, A1 -> Full song while playing).

The full run captured the take request with Key Cycling owner "catalog". The poller's fragment tick resolved the owner
from the Songs source state and read "composition" (a Composition had been active before the Catalog song), so the
finished Full song take failed its identity check on that field alone. The poller dropped it without asking for a
rerun, A1 played to its end and the transport stopped. Every other field of the request was equal.

Fix: the tick runs under the owner its full run resolved (``pinned_cycle_owner``, as the Key Cycling prefetch tick
already does). Source, Practice Key, cycle position and transport generation are still compared, so a superseded
take is still refused; a refused take while playing (Key Cycling off) asks for one rebuild of the current selection.
"""

from __future__ import annotations

import ast
from concurrent.futures import Future
from pathlib import Path
from types import SimpleNamespace

import pytest

from backing_key_cycle import pinned_cycle_owner, resolve_cycle_owner
from backing_take_identity import capture_take_request, take_install_allowed
from backing_transport_intent import transport_intent

APP = Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py"
FLY = "Jazz\x1fFly Me to the Moon — Bart Howard"
FULL_SIG = ("Fly Me to the Moon", "C", "Intermediate", "Jazz swing", 100, "4/4", 4, ())


def _session(**extra) -> dict:
    ss = {
        "studio_page": "backing",
        "backing_context": {"source": "catalog", "bound_pick_key": FLY, "active_song_id": FLY},
        "active_catalog_pick_key": FLY,
        "song_picker_active_source": "Catalog Song",
        "_backing_transport_intent": "playing",
        "_backing_transport_generation": 1,
    }
    ss.update(extra)
    return ss


def _tick_reads_composition(ss: dict) -> None:
    """What the trace showed: the tick's view of the Songs source says Composition; nothing in the take changed."""
    ss["song_picker_active_source"] = "Composition"


# --- the identity mismatch itself ----------------------------------------------------------------------------------


def test_the_owner_alone_flips_between_the_full_run_and_the_tick():
    ss = _session()
    request = capture_take_request(ss)
    assert request.cycle[0] == "catalog"
    _tick_reads_composition(ss)
    assert resolve_cycle_owner(ss) == "composition"
    assert not take_install_allowed(ss, request)  # the refusal the trace recorded
    with pinned_cycle_owner("catalog"):
        assert take_install_allowed(ss, request)


@pytest.mark.parametrize(
    "change",
    [
        lambda ss: ss.update(_backing_transport_generation=2),  # Stop + Play: a new transport session
        lambda ss: ss.update(active_catalog_pick_key="Jazz\x1fAutumn Leaves", backing_context={
            "source": "catalog", "bound_pick_key": "Jazz\x1fAutumn Leaves", "active_song_id": "Jazz\x1fAutumn Leaves"}),
        lambda ss: ss.update(_kc_prefetch_gen=7),  # Key Cycling invalidated its in-flight work
    ],
)
def test_the_pin_does_not_wave_through_a_superseded_take(change):
    ss = _session()
    request = capture_take_request(ss)
    change(ss)
    with pinned_cycle_owner("catalog"):
        assert not take_install_allowed(ss, request)


# --- the poller, executed from the app source ------------------------------------------------------------------------


class _Rerun(Exception):
    pass


def _poller(ss: dict, *, cycle_active: bool = False):
    """``_render_backing_wav_building_poller`` and its helpers from the app, with a recording ``st``."""
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    funcs = {"_render_backing_wav_building_poller", "backing_wav_is_building", "backing_wav_build_ready",
             "_rearm_refused_take"}
    consts = {"BACKING_WAV_BUILDING_KEY", "BACKING_REBUILD_WHILE_PLAYING_KEY", "BACKING_TAKE_REARMED_KEY"}
    nodes = [n for n in tree.body if (isinstance(n, ast.FunctionDef) and n.name in funcs) or (
        isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id in consts for t in n.targets))]
    ticks = []

    def fragment(run_every=None):
        def deco(fn):
            ticks.append(fn)
            return fn
        return deco

    def rerun(scope="app"):
        raise _Rerun(scope)

    st = SimpleNamespace(session_state=ss, caption=lambda *a, **k: None, fragment=fragment, rerun=rerun)
    import backing_key_cycle

    scope = {"Any": object, "_BACKING_WAV_CACHE": {}, "_BACKING_WAV_FUTURES": {}, "transport_intent": transport_intent}
    exec(compile(ast.Module(body=nodes, type_ignores=[]), "<poller>", "exec"), scope)
    original = backing_key_cycle.is_cycle_active
    backing_key_cycle.is_cycle_active = lambda s: cycle_active
    return st, scope, ticks, lambda: setattr(backing_key_cycle, "is_cycle_active", original)


def _finished_build(scope: dict, ss: dict, request, sig=FULL_SIG, wav=b"RIFF....") -> None:
    fut: Future = Future()
    fut.set_result(wav)
    fut._backing_take_request = request
    scope["_BACKING_WAV_FUTURES"][sig] = fut
    ss[scope["BACKING_WAV_BUILDING_KEY"]] = sig


def _tick(ticks) -> str:
    try:
        ticks[-1]()
    except _Rerun:
        return "rerun"
    return "quiet"


def test_the_full_song_take_is_installed_when_the_tick_reads_another_owner():
    ss = _session()
    st, scope, ticks, undo = _poller(ss)
    try:
        request = capture_take_request(ss)  # the full run that started the build
        scope["_render_backing_wav_building_poller"](st)  # drawn by a full run: owner "catalog"
        _tick_reads_composition(ss)
        _finished_build(scope, ss, request)
        assert _tick(ticks) == "rerun"  # the full run installs it
        assert ss[scope["BACKING_WAV_BUILDING_KEY"]] == FULL_SIG  # marker kept for that run
        assert not ss.get(scope["BACKING_REBUILD_WHILE_PLAYING_KEY"])
    finally:
        undo()


def test_a_refused_take_while_playing_asks_for_one_rebuild_of_the_current_selection():
    ss = _session()
    st, scope, ticks, undo = _poller(ss)
    try:
        request = capture_take_request(ss)
        scope["_render_backing_wav_building_poller"](st)
        ss["_kc_prefetch_gen"] = 9  # a real change after the capture: the take is superseded
        _finished_build(scope, ss, request)
        assert _tick(ticks) == "rerun"
        assert scope["BACKING_WAV_BUILDING_KEY"] not in ss  # never installed
        assert ss[scope["BACKING_REBUILD_WHILE_PLAYING_KEY"]] is True
        # the same signature refused again does not loop
        ss.pop(scope["BACKING_REBUILD_WHILE_PLAYING_KEY"])
        _finished_build(scope, ss, request)
        assert _tick(ticks) == "quiet"
        assert not ss.get(scope["BACKING_REBUILD_WHILE_PLAYING_KEY"])
    finally:
        undo()


@pytest.mark.parametrize("state", ["paused", "cycling"])
def test_no_rebuild_request_when_paused_or_key_cycling(state):
    ss = _session(_backing_transport_intent="paused" if state == "paused" else "playing")
    st, scope, ticks, undo = _poller(ss, cycle_active=state == "cycling")
    try:
        request = capture_take_request(ss)
        scope["_render_backing_wav_building_poller"](st)
        ss["_backing_transport_generation"] = 5
        _finished_build(scope, ss, request)
        assert _tick(ticks) == "quiet"
        assert scope["BACKING_WAV_BUILDING_KEY"] not in ss
        assert not ss.get(scope["BACKING_REBUILD_WHILE_PLAYING_KEY"])
    finally:
        undo()


def test_an_installed_take_clears_the_once_per_signature_guard():
    src = APP.read_text(encoding="utf-8")
    i = src.index('st.session_state[BACKING_TRANSPORT_STATUS] = "ready"')
    assert "st.session_state.pop(BACKING_TAKE_REARMED_KEY, None)" in src[i:i + 200]
