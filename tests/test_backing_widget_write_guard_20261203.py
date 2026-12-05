"""A Backing widget write that would not change its value must not force the browser back (user, 2026-12-03).

Streamlit marks a widget ``set_value`` (the browser is forced to the server's value as of that run) whenever app
code ASSIGNS its key in the run, even to the same value. Backing re-assigned its tempo / Feel / loops / scope / meter
keys on almost every rerun, so a change the musician made while a slow rerun was running was undone when that run's
message landed, and the older value then came back as a "user edit" (reproduced: 137 -> 131 in one session).
These tests run the real Streamlit runtime (AppTest) and read the widget message the browser would receive.
"""
from __future__ import annotations

import pathlib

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


REMOUNT = '''
import streamlit as st
import backing_widget_write_guard as guard
guard.install()
K = "backing_track_bpm::pk__JazzTenor"
if K not in st.session_state:
    st.session_state[K] = 140
# the Backing projection re-writes the same value every run (now skipped by the guard)
st.session_state[K] = st.session_state[K]
if not st.session_state.get("hide_controls"):
    st.slider("Quick BPM", 20, 180, key=K{persist})
'''


def _remount_app(persist: bool) -> AppTest:
    return AppTest.from_string(REMOUNT.format(persist=', persist_state="session"' if persist else ""), default_timeout=30)


def test_a_remounted_backing_control_keeps_its_value_with_persist_state():
    """Key Cycling on re-mounted the controls: without persist_state they came back at 20 BPM / Feel Auto."""
    at = _remount_app(persist=True).run()
    at.slider[0].set_value(126).run()
    at.session_state["hide_controls"] = True
    at.run()  # the control is not drawn in this run
    at.session_state["hide_controls"] = False
    at.run()  # and comes back
    assert at.slider[0].value == 126


def test_without_persist_state_a_remounted_control_would_fall_back_to_its_default():
    at = _remount_app(persist=False).run()
    at.slider[0].set_value(126).run()
    at.session_state["hide_controls"] = True
    at.run()
    at.session_state["hide_controls"] = False
    at.run()
    assert at.slider[0].value != 126  # the regression the Backing controls now avoid


def test_every_backing_control_declares_persist_state():
    src = (pathlib.Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    for key in ('key="backing_track_scope"', 'key="backing_track_loops"', "            key=slider_key,", "key=_feel_wkey,"):
        i = src.index(key)
        assert 'persist_state="session"' in src[i:i + 600], key
    disp = (pathlib.Path(__file__).resolve().parents[1] / "backing_display.py").read_text(encoding="utf-8")
    i = disp.index("key=BACKING_METER_KEY,")
    assert 'persist_state="session"' in disp[i:i + 200]


# --- a slider re-mounted in the browser shows its DEFAULT: that default must be the current tempo (2026-12-04) ------
DEFAULT_SCRIPT = '''
import streamlit as st
import backing_widget_write_guard as guard
guard.install()
K = "backing_track_bpm::sbi_custom::custom_custom__x"
if K not in st.session_state:
    st.session_state[K] = 137
kwargs = {{"value": int(st.session_state[K])}} if {with_value} else {{}}
st.slider("Quick BPM", 20, 180, step=1, key=K, persist_state="session", **kwargs)
'''


def _default_app(with_value: bool) -> AppTest:
    return AppTest.from_string(DEFAULT_SCRIPT.format(with_value=with_value), default_timeout=30)


def test_without_a_value_the_slider_default_sent_to_the_browser_is_20():
    """390 px: the browser re-mounted the slider, showed this default (20) and sent it back as an edit."""
    at = _default_app(with_value=False).run()
    at.run()  # an ordinary rerun: the same-value write is skipped, nothing forces the browser
    assert at.slider[0].value == 137
    assert list(at.slider[0].proto.default) == [20]


def test_with_the_current_tempo_as_value_a_remounted_slider_shows_the_tempo():
    at = _default_app(with_value=True).run()
    at.slider[0].set_value(141).run()
    at.run()
    assert at.slider[0].value == 141
    assert list(at.slider[0].proto.default) == [141]  # what a re-mounted browser slider falls back to


def test_the_backing_tempo_slider_and_feel_box_default_to_their_current_values():
    src = (pathlib.Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = src.index("            key=slider_key,")  # the Quick BPM slider's own line
    assert "value=_bpm_default," in src[i - 300:i]
    j = src.index('key=_feel_wkey,\n                    label_visibility="collapsed",')  # one Feel widget per owner (12-05)
    assert "index=_feel_choices.index(_feel_now)" in src[j - 300:j]
