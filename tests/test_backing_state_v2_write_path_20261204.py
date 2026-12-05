"""Backing state v2, stage 2: ONE validated write path for the playback settings (user, 2026-12-04).

Cloud acceptance of cdbc30a2 failed: a groove-only change wrote BPM 100; an autosave 4 s later reversed the groove;
startup alignment and the workspace sync copied an older jam's Bossa nova 135 over a newer edit; a page reload let a
jam's leftover tempo become a Catalog song's. Rules pinned here (approved 2026-12-04):
  * a Feel-only edit changes only Feel; a BPM-only edit changes only BPM;
  * a new source initializes its own settings; autosave / page change / Stop / expiry persist without modifying;
  * restores never overwrite a newer edit, and never another source's settings;
  * an unknown owner never re-stamps or adopts settings; the controls show the active source's own record.
"""
from __future__ import annotations

import pytest

import backing_track_state as bts

JAM = "entry_jam:gen-1"
SONG = "pk::Jazz\x1fTenor Madness — Sonny Rollins"


@pytest.fixture
def owner(monkeypatch):
    live = {"id": JAM}
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: live["id"])
    return live


def _activated(groove="Bossa nova", bpm=125, meter="4/4") -> dict:
    s: dict = {}
    bts.write_canonical_backing_state(
        s, {"backing_groove_style": groove, "backing_track_bpm": bpm, "backing_time_signature": meter},
        reason="backing_context_entry_jam",
    )
    return s


def _edit(s: dict, field: str, **controls) -> None:
    s.update(controls)
    bts.note_backing_edit_fields(s, field)
    bts.mark_backing_user_edit(s)
    bts.flush_backing_edits(s, reason="backing_edit")


def test_a_feel_only_edit_changes_only_the_feel(owner):
    s = _activated()
    _edit(s, "backing_groove_style", backing_groove_style="Jazz swing", backing_track_bpm=100)  # a stale tempo control
    rec = s[bts.BACKING_STATE_KEY]
    assert rec["backing_groove_style"] == "Jazz swing"
    assert rec["backing_track_bpm"] == 125  # the Cloud bug wrote 100 here


def test_a_bpm_only_edit_changes_only_the_bpm(owner):
    s = _activated()
    _edit(s, "backing_track_bpm", backing_groove_style="Ballad", backing_track_bpm=128)  # a stale Feel control
    rec = s[bts.BACKING_STATE_KEY]
    assert rec["backing_track_bpm"] == 128
    assert rec["backing_groove_style"] == "Bossa nova"


@pytest.mark.parametrize("reason", ["autosave", "page_change", "stop", "play", "key_cycle", "play_session_expire",
                                    "reconcile_on_load", "session_backing_wins", "song_edit"])
def test_ordinary_writes_persist_without_modifying(owner, reason):
    s = _activated()
    _edit(s, "backing_groove_style", backing_groove_style="Jazz swing")
    s.update(backing_groove_style="Bossa nova", backing_track_bpm=135)  # controls left on another jam's values
    bts.write_canonical_backing_state(s, bts.gather_backing_filters(s), reason=reason)
    rec = s[bts.BACKING_STATE_KEY]
    assert (rec["backing_groove_style"], rec["backing_track_bpm"]) == ("Jazz swing", 125)


def test_a_new_source_initializes_its_own_settings(owner):
    s = _activated(groove="Jazz swing", bpm=128)
    owner["id"] = "entry_jam:gen-2"  # a new Bossa Nova jam at 125
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Bossa nova", "backing_track_bpm": 125},
                                      reason="backing_context_entry_jam")
    rec = s[bts.BACKING_STATE_KEY]
    assert (rec[bts.BACKING_STATE_OWNER_FIELD], rec["backing_groove_style"], rec["backing_track_bpm"]) == (
        "entry_jam:gen-2", "Bossa nova", 125)


def test_an_ordinary_save_never_adopts_another_sources_settings(owner):
    s = _activated(groove="Ballad", bpm=115)  # the jam's record
    owner["id"] = SONG                        # a reload made a Catalog song active
    bts.commit_backing_state_from_session(s, reason="autosave")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == JAM  # not re-stamped as the song's


def test_an_unknown_owner_never_re_stamps_a_known_record(owner):
    s = _activated()
    owner["id"] = ""  # first run after a reload, source not resolved yet
    bts.commit_backing_state_from_session(s, reason="autosave")
    _edit(s, "backing_groove_style", backing_groove_style="Ballad")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == JAM
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Bossa nova"


def test_the_controls_show_the_active_sources_own_record(owner):
    s = _activated(groove="Jazz swing", bpm=125)
    s.update({"backing_groove_style": "Bossa nova", "backing_track_bpm": 135, "backing_track_bpm::jam": 135})
    bts.project_own_settings_onto_controls(s, slider_key="backing_track_bpm::jam")
    assert (s["backing_groove_style"], s["backing_track_bpm::jam"]) == ("Jazz swing", 125)


def test_the_controls_are_not_projected_from_another_sources_record(owner):
    s = _activated(groove="Ballad", bpm=115)
    owner["id"] = SONG
    s.update({"backing_groove_style": "Jazz swing", "backing_track_bpm": 140})
    assert bts.project_own_settings_onto_controls(s) is False
    assert (s["backing_groove_style"], s["backing_track_bpm"]) == ("Jazz swing", 140)


# --- restores ---------------------------------------------------------------------------------------------------------
def test_startup_alignment_never_copies_an_older_or_foreign_record(owner):
    from music_startup_canonical_align import align_authoritative_canonical_from_hydrated

    s = _activated()
    _edit(s, "backing_groove_style", backing_groove_style="Jazz swing")  # version 1
    older = {"backing_track_state": {"backing_groove_style": "Bossa nova", "backing_track_bpm": 135,
                                     bts.BACKING_STATE_OWNER_FIELD: JAM, bts.BACKING_SETTINGS_REV_FIELD: 0}}
    align_authoritative_canonical_from_hydrated(s, older)
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"
    foreign = {"backing_track_state": {"backing_groove_style": "Bossa nova", "backing_track_bpm": 135,
                                       bts.BACKING_STATE_OWNER_FIELD: "entry_jam:gen-0",
                                       bts.BACKING_SETTINGS_REV_FIELD: 99}}
    align_authoritative_canonical_from_hydrated(s, foreign)
    assert (s[bts.BACKING_STATE_KEY]["backing_groove_style"], s[bts.BACKING_STATE_KEY]["backing_track_bpm"]) == (
        "Jazz swing", 125)


def test_the_workspace_restore_keeps_this_sessions_jam_context_when_not_newer():
    import pathlib

    src = (pathlib.Path(__file__).resolve().parents[1] / "music_persistent_state.py").read_text(encoding="utf-8")
    from music_persistent_state import _V2_RECORD_ONLY_BACKING_KEYS, _V2_SOURCE_STATE_KEYS

    assert "backing_context" in _V2_SOURCE_STATE_KEYS and "_backing_play_session" in _V2_SOURCE_STATE_KEYS
    assert {"backing_groove_style", "backing_track_bpm", "backing_time_signature"} <= _V2_RECORD_ONLY_BACKING_KEYS
    assert "if key in _V2_RECORD_ONLY_BACKING_KEYS:" in src


@pytest.mark.parametrize("reason,cls", [("backing_context_entry_jam", "activate"), ("backing_edit", "edit"),
                                        ("cloud_restore", "restore"), ("canonical_over_defaults", "restore"),
                                        ("autosave", "persist"), ("play_session_expire", "persist")])
def test_every_writer_is_classified(reason, cls):
    assert bts.settings_write_class(reason) == cls


def test_a_feel_chosen_while_the_previous_jams_take_plays_is_kept(owner, monkeypatch):
    """Browser, 76020001: a new Bossa Nova jam opened while jam A's Jazz swing take still played; choosing Jazz swing
    for it was taken for "audible lag" (it equals the playing take's groove) and reverted to Bossa nova."""
    import backing_key_cycle

    monkeypatch.setattr(backing_key_cycle, "key_cycle_settings_pending", lambda s: True)
    s = _activated(groove="Bossa nova", bpm=125)
    s["_kc_audible_groove"] = "Jazz swing"  # the previous jam's take, still sounding
    _edit(s, "backing_groove_style", backing_groove_style="Jazz swing", backing_track_bpm=125)
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"
    assert s["backing_groove_style"] == "Jazz swing"


def test_a_redraw_without_a_named_edit_is_still_treated_as_lag(owner, monkeypatch):
    import backing_key_cycle

    monkeypatch.setattr(backing_key_cycle, "key_cycle_settings_pending", lambda s: True)
    s = _activated(groove="Bossa nova", bpm=125)
    s["_kc_audible_groove"] = "Jazz swing"
    s["backing_groove_style"] = "Jazz swing"  # a control redraw, no callback named a field
    bts.flush_backing_edits(s, reason="play")
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Bossa nova"
