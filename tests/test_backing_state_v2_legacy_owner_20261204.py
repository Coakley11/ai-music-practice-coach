"""Backing state v2: a legacy (ownerless) saved record never drives the active source's controls (2026-12-04).

Legacy-seeded browser run on the v2 candidate 5b6c5aef: an account whose saved Backing record predates owners
(Ballad / 100 / 6/8, no source_owner) opened Perfect (its own Ballad 63) showing 100. At start-up the active source is
not known yet, and an unknown owner counted as "this record's owner", so the boot-time persists (session wins, play
session expiry) pushed the legacy 100 back onto the tempo control. dfb73f77 and cdbc30a2 showed 63 there.
Approved rule: "unknown-owner records never contaminate the active source" - while a legitimate restore of an owned
record across reloads / devices is preserved.
"""
from __future__ import annotations

import pytest

import backing_track_state as bts

SONG = "pk::Pop\x1fPerfect — Ed Sheeran"
OTHER = "pk::Jazz\x1fTenor Madness — Sonny Rollins"
LEGACY = {"backing_groove_style": "Ballad", "backing_track_bpm": 100, "backing_time_signature": "6/8",
          "backing_time_signature_override": True}


@pytest.fixture
def owner(monkeypatch):
    live = {"id": ""}
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: live["id"])
    return live


def _legacy_session() -> dict:
    s: dict = {"backing_track_bpm": 63, "backing_groove_style": "Ballad"}
    s[bts.BACKING_STATE_KEY] = {**LEGACY, bts.BACKING_STATE_OWNER_FIELD: "", "last_write_reason": "autosave"}
    return s


@pytest.mark.parametrize("reason", ["session_backing_wins", "play_session_expire", "autosave", "song_edit"])
def test_a_boot_persist_over_a_legacy_record_leaves_the_controls_on_the_song(owner, reason):
    s = _legacy_session()  # the song's own 63 is on the controls; the active source is not known yet
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Ballad", "backing_track_bpm": 63}, reason=reason)
    assert s["backing_track_bpm"] == 63  # 5b6c5aef put the legacy 100 here
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 100  # the saved record itself is not deleted or changed


def test_restoring_a_legacy_record_keeps_it_saved_but_off_the_controls(owner):
    s: dict = {"backing_track_bpm": 63}
    bts.write_canonical_backing_state(s, dict(LEGACY), reason="cloud_restore", owner="")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 100
    assert s["backing_track_bpm"] == 63
    assert s.get("backing_time_signature") != "6/8"  # the legacy meter does not reach the meter control either


def test_an_owned_record_restores_at_start_up_before_the_source_is_known(owner):
    s: dict = {}
    bts.write_canonical_backing_state(s, dict(LEGACY), reason="cloud_restore", owner=SONG)
    assert s["backing_track_bpm"] == 100  # the reload / other-device restore of the musician's own settings
    assert s["backing_groove_style"] == "Ballad"


def test_an_owned_record_restores_onto_its_own_source(owner):
    owner["id"] = SONG
    s: dict = {"backing_track_bpm": 63}
    bts.write_canonical_backing_state(s, dict(LEGACY), reason="cloud_restore", owner=SONG)
    assert s["backing_track_bpm"] == 100


def test_another_sources_record_never_reaches_the_active_sources_controls(owner):
    owner["id"] = SONG
    s: dict = {"backing_track_bpm": 63}
    bts.write_canonical_backing_state(s, {**LEGACY, "backing_track_bpm": 140}, reason="cloud_restore", owner=OTHER)
    assert s["backing_track_bpm"] == 63


def test_activation_and_edits_still_drive_the_controls(owner):
    s = _legacy_session()
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Ballad", "backing_track_bpm": 63},
                                      reason="backing_context_regular_song")
    assert s["backing_track_bpm"] == 63
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 63  # the activation starts the song's own record
    owner["id"] = SONG
    s["backing_track_bpm"] = 70
    bts.note_backing_edit_fields(s, "backing_track_bpm")
    bts.mark_backing_user_edit(s)
    bts.flush_backing_edits(s, reason="backing_edit")
    assert s["backing_track_bpm"] == 70


@pytest.mark.parametrize(
    "rec_owner, live, reason, expected",
    [
        ("", "", "cloud_restore", False),
        ("", SONG, "cloud_restore", False),
        ("", "", "autosave", False),
        (SONG, "", "cloud_restore", True),
        (SONG, SONG, "autosave", True),
        (OTHER, SONG, "canonical_over_defaults", False),
        ("", "", "backing_context_regular_song", True),
        ("", "", "backing_edit", True),
    ],
)
def test_record_may_drive_controls(owner, rec_owner, live, reason, expected):
    owner["id"] = live
    assert bts.record_may_drive_controls({}, reason=reason, record_owner=rec_owner) is expected


# Block 4 (87891ea2): the legacy record still reached Perfect's tempo control through the cold-start / hard-refresh
# seed (songs.playback_defaults._seed_backing_from_canonical_on_cloud_refresh), and the canonical widget seed then
# ADOPTED the ownerless record as Perfect's own (stamped pk::Perfect).
def test_a_legacy_record_never_seeds_a_cold_start(owner):
    s = _legacy_session()
    for live in ("", SONG):
        owner["id"] = live
        assert bts.has_restored_backing_canonical(s) is False
        assert bts.backing_canonical_playback_seed(s) == (None, None)
        assert bts.backing_canonical_meter_seed(s) == (None, None)


def test_an_owned_record_still_seeds_a_cold_start_of_its_own_song(owner):
    s = _legacy_session()
    s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] = SONG
    for live in ("", SONG):  # a reload before / after the active song is known
        owner["id"] = live
        assert bts.has_restored_backing_canonical(s) is True
        assert bts.backing_canonical_playback_seed(s) == (100, "Ballad")
    owner["id"] = OTHER
    assert bts.backing_canonical_playback_seed(s) == (None, None)


def test_the_canonical_widget_seed_never_adopts_a_legacy_record(owner):
    owner["id"] = SONG
    s = _legacy_session()
    bts.seed_backing_widgets_from_canonical(s, dict(LEGACY), reason="canonical_over_defaults")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == ""  # 87891ea2 stamped pk::Perfect here
    assert s["backing_track_bpm"] == 63


def test_an_unknown_owner_owns_nothing(owner):
    s = _legacy_session()
    owner["id"] = ""
    assert bts.own_settings_record(s) is None
    owner["id"] = SONG
    assert bts.own_settings_record(s) is None
    s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] = SONG
    assert bts.own_settings_record(s) is not None


# Legacy-account run 2026-12-05 on ebbc0c29: Perfect's first autosave kept the legacy record's 100 over its own 63
# (the autosave keeps saved settings over the controls when nothing is dirty) and, the controls being drawn for
# Perfect, stamped that 100 as Perfect's own record; the tempo control was then projected onto 100.
def test_an_autosave_never_turns_a_legacy_record_into_the_active_sources_own(owner):
    owner["id"] = SONG
    s = _legacy_session()  # Perfect's own 63 / Ballad on the controls
    s[bts.BACKING_CONTROLS_DRAWN_FOR_KEY] = SONG
    bts.commit_backing_state_from_session(s, reason="autosave")
    rec = s[bts.BACKING_STATE_KEY]
    assert rec[bts.BACKING_STATE_OWNER_FIELD] == SONG
    assert rec["backing_track_bpm"] == 63  # ebbc0c29 wrote the legacy 100 here
    assert s["backing_track_bpm"] == 63


def test_an_autosave_still_keeps_the_sources_own_saved_tempo(owner):
    owner["id"] = SONG
    s = _legacy_session()
    s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] = SONG  # Perfect's own saved 100
    bts.commit_backing_state_from_session(s, reason="autosave")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 100
