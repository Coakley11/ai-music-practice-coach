"""Backing state v2: a Backing play session belongs to ONE settings owner (a jam instance, a song) - 2026-12-04.

Browser run at phone width in normal mode on 5b6c5aef: jam A (Bossa Nova 135) -> Feel Jazz swing -> Play; then a NEW
Bossa Nova jam B (125) opened showing Jazz swing. Both jams were generated in one Creative visit (same page sync id)
and produced the same progression, so neither the play-session identity nor open_backing_from_creative's identity
check saw a new jam: jam A's play session (its sealed overrides) was kept and re-applied its Jazz swing to jam B.
Approved rule: every generated jam has its own immutable launch id and never inherits another jam's settings.
"""
from __future__ import annotations

import inspect
from unittest.mock import patch

import backing_play_session as bps
import backing_track_state as bts

SID = "jam_generator::creative_entry_jam_4e3e"


def _sync(prev_owner: str, owner_now: str, *, identity: str = SID) -> dict:
    s = {"_backing_page_bpm_sync_id": identity, "backing_groove_style": "Jazz swing", "backing_track_bpm": 125}
    s[bps.BACKING_PLAY_SESSION_KEY] = {
        "launch_id": "L1",
        "source_identity": SID,
        "defaults": {"bpm": 135, "groove": "Bossa nova"},
        "overrides": {"bpm": 135, "groove": "Jazz swing"},
        bps.PLAY_SESSION_OWNER_FIELD: prev_owner,
    }
    with patch.object(bts, "backing_state_owner", lambda _s: owner_now):
        return bps.sync_backing_play_session_on_backing_page(s)


def test_a_new_jam_instance_never_keeps_the_previous_jams_play_session():
    ps = _sync("entry_jam:gen-A", "entry_jam:gen-B")
    assert ps["launch_id"] != "L1"
    assert not ps.get("overrides")  # jam A's Jazz swing / 135 are not carried onto jam B
    assert ps[bps.PLAY_SESSION_OWNER_FIELD] == "entry_jam:gen-B"


def test_the_same_jam_keeps_its_play_session_on_a_rerun_or_refresh():
    ps = _sync("entry_jam:gen-A", "entry_jam:gen-A")
    assert ps["launch_id"] == "L1"
    assert ps["overrides"] == {"bpm": 135, "groove": "Jazz swing"}


def test_a_custom_songs_pick_string_flicker_is_the_same_play_session():
    ps = _sync("custom:song-7::rev-1", "custom:song-7::rev-2")
    assert ps["launch_id"] == "L1"


def test_a_bag_saved_before_owners_is_stamped_not_expired():
    # A play session that predates owners (an upgrade mid-visit) is kept and stamped; a NEW jam is caught by its
    # launch id in open_backing_from_creative (below).
    ps = _sync("", "entry_jam:gen-A")
    assert ps["launch_id"] == "L1"
    assert ps[bps.PLAY_SESSION_OWNER_FIELD] == "entry_jam:gen-A"


def test_open_backing_from_creative_treats_a_new_launch_id_as_a_new_jam():
    import backing_context

    src = inspect.getsource(backing_context.open_backing_from_creative)
    block = src[src.index("identity_shift = bool("):src.index("source_default_bpm_changed = False")]
    assert "generation_id" in block  # a same-progression second jam is still a new jam
