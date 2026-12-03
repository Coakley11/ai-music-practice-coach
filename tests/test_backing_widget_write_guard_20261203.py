"""A Backing widget write that would not change its value must not force the browser back (user, 2026-12-03).

Streamlit marks a widget ``set_value`` (the browser is forced to the server's value as of that run) whenever app
code ASSIGNS its key in the run, even to the same value. Backing re-assigned its tempo / Feel / loops / scope / meter
keys on almost every rerun, so a change the musician made while a slow rerun was running was undone when that run's
message landed, and the older value then came back as a "user edit" (reproduced: 137 -> 131 in one session).
These tests run the real Streamlit runtime (AppTest) and read the widget message the browser would receive.
"""
from __future__ import annotations

import pytest

pytest.importorskip("streamlit.testing.v1")
from streamlit.testing.v1 import AppTest  # noqa: E402

import backing_widget_write_guard as guard  # noqa: E402

SCRIPT = '''
import streamlit as st
import backing_widget_write_guard as guard
if {install}:
    guard.install()
else:
    guard.uninstall()
K = {key!r}
if K not in st.session_state:
    st.session_state[K] = 120
# a Backing projection that re-writes the value the key already holds (the pattern that snapped the tempo back)
st.session_state[K] = st.session_state[K] {write}
st.slider("Quick BPM", 20, 180, key=K)
'''


def _app(*, install: bool, key: str = "backing_track_bpm::sbi_custom::custom_custom__x", write: str = "") -> AppTest:
    return AppTest.from_string(SCRIPT.format(install=install, key=key, write=write), default_timeout=30)


@pytest.fixture(autouse=True)
def _restore_streamlit():
    yield
    guard.uninstall()


def _set_value(at: AppTest) -> bool:
    return bool(at.slider[0].proto.set_value)


def test_without_the_guard_a_same_value_write_forces_the_browser():
    at = _app(install=False).run()
    at.slider[0].set_value(137).run()
    assert at.slider[0].value == 137
    assert _set_value(at) is True  # Streamlit would push 137 back: the run-start value on a slow rerun


def test_the_guard_drops_a_same_value_write_to_a_backing_control():
    at = _app(install=True).run()
    at.slider[0].set_value(137).run()
    assert at.slider[0].value == 137
    assert _set_value(at) is False  # the browser keeps the musician's latest value


def test_a_real_change_is_still_written_and_shown():
    at = _app(install=True, write="- 37").run()  # a restore / source switch: a genuinely different value
    assert at.slider[0].value == 83
    assert _set_value(at) is True


@pytest.mark.parametrize("key", ["other_tempo_slider", "practice_bpm"])
def test_other_widgets_keep_streamlits_behaviour(key):
    at = _app(install=True, key=key).run()
    at.slider[0].set_value(137).run()
    assert _set_value(at) is True


@pytest.mark.parametrize("key", ["backing_groove_style", "backing_track_loops", "backing_track_scope",
                                 "backing_time_signature", "backing_time_signature_override",
                                 "backing_track_bpm::custom_custom__x", "backing_track_bpm::cpl__x"])
def test_guarded_keys(key):
    assert guard.is_guarded_key(key)


def test_install_is_idempotent_and_reversible():
    assert guard.install() is True
    assert guard.install() is True
    from streamlit.runtime.state.session_state_proxy import SessionStateProxy

    assert getattr(SessionStateProxy, "_backing_noop_write_guard", False) is True
    guard.uninstall()
    assert getattr(SessionStateProxy, "_backing_noop_write_guard", False) is False


def test_plain_dict_sessions_are_untouched():
    s = {"backing_track_scope": "Full song"}
    s["backing_track_scope"] = "Full song"
    assert s == {"backing_track_scope": "Full song"}


def test_backing_state_module_installs_the_guard():
    import importlib

    import backing_track_state

    importlib.reload(backing_track_state)
    from streamlit.runtime.state.session_state_proxy import SessionStateProxy

    assert getattr(SessionStateProxy, "_backing_noop_write_guard", False) is True
