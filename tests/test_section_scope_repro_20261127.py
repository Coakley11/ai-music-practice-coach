"""Practice section choice and the Loop-in-Backing handoff stick (user, 2026-11-27, Fly Me to the Moon A1/B1/A2/B2).

Three measured causes, one test each:
  1. Practice: a Full Song fallback queued while widgets were locked (a song switch, a stale page snapshot) was
     applied on the NEXT run, after the musician's own section click, and overwrote it.
  2. Practice -> Backing: the first Backing sync after a song switch ran Backing's song-change reset after the
     handoff had queued B1, so Backing opened on Full Song.
  3. Backing: choosing Full Song kept the previous "Selected sections" in Backing's temporary settings, so the next
     sync put the old selection back (until the page was left).
"""

from __future__ import annotations

from backing_play_session import (
    BACKING_PLAY_SESSION_KEY,
    BACKING_SETTINGS_ACTIVATION_EPOCH_KEY,
    capture_backing_play_session_overrides,
    sync_backing_play_session_on_backing_page,
)
from backing_track_state import sync_backing_scope_widgets_after_user_edit

from tests.test_backing_settings_follow_song import _song_session

FLY = ["A1", "B1", "A2", "B2"]


def _fly_session() -> dict:
    s = _song_session()
    s["song"] = "Fly Me to the Moon"
    return s


# --- 3. Backing: Full Song applies at once ------------------------------------------------------------------------


def test_backing_full_song_choice_is_not_undone_by_the_temporary_settings():
    s = _fly_session()
    sync_backing_play_session_on_backing_page(s)
    s["backing_track_scope"] = "Selected sections"
    s["backing_track_multi_sections"] = ["B1"]
    capture_backing_play_session_overrides(s)
    assert s[BACKING_PLAY_SESSION_KEY]["overrides"].get("scope") == "Selected sections"

    # The musician picks Full Song (the scope control's own on_change path).
    s["backing_track_scope"] = "Full song"
    sync_backing_scope_widgets_after_user_edit(s)
    capture_backing_play_session_overrides(s)
    # Next run, still on Backing.
    sync_backing_play_session_on_backing_page(s)
    assert s["backing_track_scope"] == "Full song"
    assert s[BACKING_PLAY_SESSION_KEY]["overrides"].get("scope") in (None, "Full song")
    assert not s.get("backing_track_multi_sections")

    # ... and back to a section, then Full Song again, without leaving the page.
    s["backing_track_scope"] = "Selected sections"
    s["backing_track_multi_sections"] = ["A1"]
    capture_backing_play_session_overrides(s)
    sync_backing_play_session_on_backing_page(s)
    assert s["backing_track_scope"] == "Selected sections" and s["backing_track_multi_sections"] == ["A1"]
    s["backing_track_scope"] = "Full song"
    sync_backing_scope_widgets_after_user_edit(s)
    capture_backing_play_session_overrides(s)
    sync_backing_play_session_on_backing_page(s)
    assert s["backing_track_scope"] == "Full song"


def test_a_remount_default_still_keeps_a_real_selection():
    # The guard the capture has for remount noise stays: a capture that sees Full Song WITHOUT the scope
    # control's own edit (e.g. a BPM change while the widget was momentarily reset) keeps the selection.
    s = _fly_session()
    sync_backing_play_session_on_backing_page(s)
    s["backing_track_scope"] = "Selected sections"
    s["backing_track_multi_sections"] = ["B1"]
    capture_backing_play_session_overrides(s)
    s["backing_track_scope"] = "Full song"
    s["backing_track_multi_sections"] = []
    capture_backing_play_session_overrides(s, bpm=90)
    assert s[BACKING_PLAY_SESSION_KEY]["overrides"].get("scope") == "Selected sections"


# --- 2. Practice -> Backing after a song switch ------------------------------------------------------------------


def test_loop_b1_survives_the_first_backing_sync_after_a_song_switch(monkeypatch):
    import backing_source_navigation as bsn

    s = _fly_session()
    s[BACKING_SETTINGS_ACTIVATION_EPOCH_KEY] = 2  # Backing last saw an earlier song (epoch 3 is Fly Me)
    s["studio_page"] = "practice"
    monkeypatch.setattr(bsn, "resolve_regular_practice_backing_owner", lambda session: "catalog")
    monkeypatch.setattr(bsn, "_backing_sections_for_practice_handoff", lambda session: FLY, raising=False)
    bsn.begin_practice_loop_backing_handoff(s, section_key="B1")
    assert s[BACKING_SETTINGS_ACTIVATION_EPOCH_KEY] == 3  # the song switch was followed on the click itself
    s["studio_page"] = "backing"
    sync_backing_play_session_on_backing_page(s)  # the Backing run's first sync (song-change check)
    sync_backing_play_session_on_backing_page(s)  # and the second one in the same run
    # B1 is still queued for the scope controls (applied just before they are built) ...
    assert s.get("_pending_backing_scope") == "Selected sections"
    assert s.get("_pending_backing_multi_sections") == ["B1"]
    # ... and the song-defaults fresh start recognises it as this song's handoff and leaves it.
    assert bsn.practice_loop_scope_handoff_pending(s)
    import inspect
    import songs.playback_defaults as pd

    src = inspect.getsource(pd)
    assert "if not keep_play and not _loop_handoff:\n                reset_backing_playback_scope_to_full_song(" in src


def test_an_unrelated_pending_scope_is_not_mistaken_for_a_handoff():
    import backing_source_navigation as bsn

    s = {"_pending_backing_scope": "Selected sections", "_pending_backing_multi_sections": ["B1"]}
    assert not bsn.practice_loop_scope_handoff_pending(s)  # no Practice loop snapshot
    s[bsn.PRACTICE_LOOP_BACKING_KEY] = {"owner": "catalog", "sections": ["A1"]}
    assert not bsn.practice_loop_scope_handoff_pending(s)  # not the handed-over sections
    s[bsn.PRACTICE_LOOP_BACKING_KEY] = {"owner": "catalog", "sections": ["B1"]}
    assert bsn.practice_loop_scope_handoff_pending(s)
    s.pop("_pending_backing_scope")  # applied by the scope controls: no longer pending
    assert not bsn.practice_loop_scope_handoff_pending(s)


# --- 1. Practice: a queued fallback never overrides the musician's click ----------------------------------------


def test_a_queued_full_song_fallback_does_not_overwrite_the_next_section_click():
    import session_widget_safe as sws
    from music_restore_phase import STREAMLIT_WIDGETS_LOCKED_KEY

    s = {"practice_focus_section": "Verse", STREAMLIT_WIDGETS_LOCKED_KEY: True}
    sws.safe_session_assign(s, "practice_focus_section", "Full Song")  # the fallback, while widgets are locked
    assert s.get("_pending_widget_practice_focus_section") == "Full Song"
    # Next run: the musician's click on B1 lands first (its on_change runs before the script) ...
    s.pop(STREAMLIT_WIDGETS_LOCKED_KEY)
    s["practice_focus_section"] = "B1"
    sws.drop_pending_widget_write(s, "practice_focus_section")  # the section control's own on_change
    # ... then the script applies the queued widget writes.
    sws.apply_pending_widget_hydrates(s)
    assert s["practice_focus_section"] == "B1"


def test_the_practice_section_control_drops_its_queued_write_on_a_click():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index("def _on_practice_focus_change() -> None:")
    body = app[i:app.index("\ndef ", i + 10)]
    assert 'drop_pending_widget_write(st.session_state, "practice_focus_section")' in body
    assert "_on_practice_filter_change()" in body
    assert 'state_key="practice_focus_section", on_change=_on_practice_focus_change' in app
