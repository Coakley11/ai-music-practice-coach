"""A Custom song's Practice Key control is guarded like the Catalog one (browser QA 2026-11-30).

With an unsaved take recorded on a Custom song, changing that song's Practice Key on the Practice page never asked:
the Custom control (CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET, _on_custom_workspace_practice_key_change) had no
Multitrack guard. It now asks when the recording belongs to this Custom song (or its song cannot be named), and
lets a change through for a recording owned by another song.
"""
from pathlib import Path

import multitrack_work_state as w

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
CUSTOM = "custom::0f02ac2b-1cd9-497a-85ab-46eaf288881f"


def _session():
    return {"mt_activity_source_context": {"source_type": "custom", "source_id": CUSTOM, "song": "My Custom Tune"},
            "mt_recording_identity": {"song_source_type": "Custom Song", "song_source_id": CUSTOM}}


def test_the_custom_owner_matches_its_own_recording_and_not_another_songs():
    s = _session()
    assert w.recording_owned_by(s, (w.owner_key("custom", CUSTOM),))
    assert w.recording_owned_by(s, (w.owner_key("custom", CUSTOM.split("::", 1)[1]),))
    assert not w.recording_owned_by(s, (w.owner_key("custom", "custom::another-song"),))


def test_the_custom_control_captures_its_shown_key_before_it_is_drawn():
    i = APP.index('st.session_state["_pk_custom_widget_rendered_prior"] = str(')
    j = APP.index('"key": CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET,', i)
    assert i < j


def test_the_custom_callback_asks_before_changing_a_recorded_songs_key():
    i = APP.index("def _on_custom_workspace_practice_key_change() -> None:")
    block = APP[i:i + 5000]
    g = block.index('_cpk_prior = str(st.session_state.get("_pk_custom_widget_rendered_prior")')
    assert g < block.index("set_practice_concert_key(")  # the guard runs before the key is written
    assert "_cpk_at_risk(st.session_state)" in block
    assert "_cpk_owner is None or _cpk_owned_by(st.session_state, _cpk_owner)" in block  # unknown owner keeps asking
    assert "kind=KIND_PRACTICE_KEY" in block and "revert={CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET: _cpk_prior}" in block
