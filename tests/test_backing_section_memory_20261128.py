"""Selected sections remembers the musician's last sections for the song (user, 2026-11-28).

B1 -> Full song -> Selected sections is B1 again, not A1. Full song still plays the full form and still drops the
temporary scope override (the 11-27 rule); the memory is a separate, session-only key that belongs to one song.
"""

from __future__ import annotations

import ast
from pathlib import Path

from backing_track_state import (
    BACKING_REMEMBERED_SECTIONS_KEY,
    remembered_backing_sections,
    seed_backing_multi_sections_for_widget,
    sync_backing_scope_widgets_after_user_edit,
)

APP = Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py"
FLY = "Jazz\x1fFly Me to the Moon — Bart Howard"
AUTUMN = "Jazz\x1fAutumn Leaves"
FLY_SECTIONS = ["A1", "A2", "B1", "A3"]


def _session(pick: str = FLY, **extra) -> dict:
    ss = {
        "backing_context": {"source": "catalog", "bound_pick_key": pick, "active_song_id": pick},
        "active_catalog_pick_key": pick,
        "backing_track_scope": "Selected sections",
        "backing_track_multi_sections": ["B1"],
        "backing_track_single_section": "B1",
    }
    ss.update(extra)
    return ss


def _choose(ss: dict, scope: str) -> None:
    """The Playback scope control's own change: the widget value, then its callback."""
    ss["backing_track_scope"] = scope
    sync_backing_scope_widgets_after_user_edit(ss, scope_switched=True)


def _render_selected(ss: dict, names=FLY_SECTIONS) -> list[str]:
    return seed_backing_multi_sections_for_widget(ss, list(names))


def test_b1_full_song_selected_sections_is_b1_again():
    ss = _session()
    _choose(ss, "Full song")
    assert "backing_track_multi_sections" not in ss  # Full song plays the full form
    assert ss["backing_quick_section"] == "Full song"
    assert remembered_backing_sections(ss) == ["B1"]  # not erased
    _choose(ss, "Selected sections")
    assert ss["backing_track_multi_sections"] == ["B1"]
    assert _render_selected(ss) == ["B1"]
    assert ss["backing_track_single_section"] == "B1"


def test_several_sections_come_back_in_song_order():
    ss = _session(backing_track_multi_sections=["B1", "A3"], backing_track_single_section="")
    _choose(ss, "Full song")
    _choose(ss, "Selected sections")
    assert _render_selected(ss) == ["B1", "A3"]
    assert "backing_track_single_section" not in ss


def test_no_memory_falls_back_to_the_default_section():
    ss = _session()
    ss.pop("backing_track_multi_sections")
    ss.pop("backing_track_single_section")
    ss["backing_track_scope"] = "Full song"
    _choose(ss, "Selected sections")
    assert _render_selected(ss) == ["A1"]


def test_another_song_does_not_inherit_b1():
    ss = _session()
    _choose(ss, "Full song")
    ss["backing_context"] = {"source": "catalog", "bound_pick_key": AUTUMN, "active_song_id": AUTUMN}
    ss["active_catalog_pick_key"] = AUTUMN
    assert remembered_backing_sections(ss) == []
    _choose(ss, "Selected sections")
    assert _render_selected(ss, ["A", "B", "C"]) == ["A"]


def test_the_latest_explicit_section_edit_is_what_is_remembered():
    ss = _session()
    ss["backing_track_multi_sections"] = ["A2"]
    sync_backing_scope_widgets_after_user_edit(ss)  # the section list's own change
    assert remembered_backing_sections(ss) == ["A2"]
    _choose(ss, "Full song")
    _choose(ss, "Selected sections")
    assert _render_selected(ss) == ["A2"]


def test_clearing_every_section_is_not_overridden_by_the_memory():
    ss = _session()
    _choose(ss, "Full song")
    _choose(ss, "Selected sections")
    ss["backing_track_multi_sections"] = []  # the musician removes B1
    sync_backing_scope_widgets_after_user_edit(ss)
    assert ss["backing_track_multi_sections"] == []


def test_a_capture_that_merely_sees_full_song_does_not_rewrite_the_memory():
    """A remount / restore that leaves Full song showing is not the musician switching scope."""
    ss = _session()
    _choose(ss, "Full song")
    ss["backing_track_multi_sections"] = ["A1"]  # a stale default written while Full song showed
    sync_backing_scope_widgets_after_user_edit(ss)  # not a scope switch
    assert remembered_backing_sections(ss) == ["B1"]


def test_a_remembered_name_that_is_not_a_section_of_the_song_never_reaches_the_widget():
    ss = _session()
    _choose(ss, "Full song")
    ss[BACKING_REMEMBERED_SECTIONS_KEY]["sections"] = ["Bridge"]  # e.g. the chart's sections changed
    _choose(ss, "Selected sections")
    assert _render_selected(ss) == ["A1"]
    assert ss["backing_track_multi_sections"] == ["A1"]


def test_full_song_still_drops_the_temporary_scope_override():
    src = (Path(__file__).resolve().parents[1] / "backing_track_state.py").read_text(encoding="utf-8")
    body = src[src.index("def sync_backing_scope_widgets_after_user_edit"):]
    body = body[:body.index("\ndef ")]
    assert "clear_backing_play_session_scope_override(session)" in body


def test_only_the_playback_scope_control_counts_as_a_scope_switch():
    tree = ast.parse(APP.read_text(encoding="utf-8"))
    on_change = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            kw = {k.arg: k.value for k in node.keywords}
            key = kw.get("key")
            if isinstance(key, ast.Constant) and key.value in ("backing_track_scope", "backing_track_multi_sections"):
                cb = kw.get("on_change")
                if isinstance(cb, ast.Name):
                    on_change[key.value] = cb.id
    assert on_change["backing_track_scope"] == "_on_backing_playback_scope_switch"
    assert on_change["backing_track_multi_sections"] == "_on_backing_scope_change"
    src = APP.read_text(encoding="utf-8")
    assert "sync_backing_scope_widgets_after_user_edit(st.session_state, scope_switched=_scope_switch)" in src
