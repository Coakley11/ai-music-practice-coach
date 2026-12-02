"""The Multitrack Practice Key guard compares the new key with the key the control showed (user QA 2026-11-30).

Browser QA (synthetic microphone): an unsaved Blue Bossa take, then a Practice Key change on the Practice page's
sidebar control raised no warning -- the guard read the "previous" key from ``display_key``, which IS that control's
widget key, already moved to the new value when on_change runs; old == new, so it never asked. On Backing (the card
control has its own widget key) it did ask. The previous key is now the value captured as the control is drawn.
"""
from pathlib import Path

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")


def test_the_control_value_is_captured_before_the_control_is_drawn():
    i = APP.index('st.session_state["_pk_widget_rendered_prior"] = {')
    j = APP.index('on_change=_on_mission_or_global_pk_change,', i)
    assert i < j  # captured before the sidebar selectbox / card proxy is built
    assert '"key": _pk_widget_key' in APP[i:i + 300]


def test_the_guard_compares_with_the_captured_value_not_its_own_widget():
    i = APP.index("_pk_snap = st.session_state.get(\"_pk_widget_rendered_prior\")")
    block = APP[i:i + 4000]
    assert '_pk_snap.get("key") == _pk_widget_key' in block  # only a capture of THIS control counts
    assert 'st.session_state.get("improv_mission_concert_key")\n                            or _pk_snap_val' in block
    # Without a capture, the plain control (widget key "display_key") falls back to the committed concert key,
    # never to its own (already moved) value.
    assert 'if _pk_widget_key != "display_key"' in block
    assert block.index("_pk_snap_val") < block.index("request_switch(")


def test_the_revert_restores_the_previous_key():
    i = APP.index("_pk_snap = st.session_state.get(\"_pk_widget_rendered_prior\")")
    block = APP[i:i + 3000]
    assert "revert={_pk_widget_key: _pk_prior}" in block
