"""The BPM chosen for the active song holds for the whole visit to it (user rule, 2026-11-30).

Open a song (default 120), choose 100 on Backing: Practice, notation / Composition melody playback and a new
Multitrack project use 100; Backing is still 100 after other pages or a jam; Practice Key / instrument / level /
meter / scope changes keep it; another song and back starts at 120 again. Never written to the catalog or a saved
project. A jam / Mission tempo on Backing is never the song's.
"""
from __future__ import annotations

import pytest

import backing_play_session as bps
import song_visit_bpm as svb
from active_song_transition import ACTIVE_SONG_ACTIVATION_EPOCH_KEY
from songs.playback_defaults import retarget_backing_tempo_ownership

SONG = "pk::Jazz\x1fFly Me to the Moon"
JAM = "creative:entry_jam:L1"


@pytest.fixture
def backing(monkeypatch):
    live = {"id": SONG}
    monkeypatch.setattr(bps, "resolve_backing_source_identity", lambda s: live["id"])
    return live


def _session(epoch=3, **kw):
    return {ACTIVE_SONG_ACTIVATION_EPOCH_KEY: epoch, **kw}


def test_a_choice_on_the_songs_own_backing_is_the_visits_tempo(backing):
    s = _session()
    assert svb.note_song_visit_bpm(s, 100)
    assert svb.song_visit_bpm(s) == 100


def test_a_jams_tempo_is_never_the_songs(backing):
    backing["id"] = JAM
    s = _session()
    assert not svb.note_song_visit_bpm(s, 140)
    assert svb.song_visit_bpm(s) == 0


@pytest.mark.parametrize("ident", ["creative:song_improv:x", "creative:mission:m1"])
def test_sbi_and_mission_tempos_are_their_own(backing, ident):
    backing["id"] = ident
    s = _session()
    assert not svb.note_song_visit_bpm(s, 90)


def test_custom_songs_count_as_the_active_song(backing):
    backing["id"] = "custom:custom::blues-in-f-minor"
    s = _session()
    assert svb.note_song_visit_bpm(s, 88) and svb.song_visit_bpm(s) == 88


def test_another_song_starts_a_new_visit(backing):
    s = _session(epoch=3)
    svb.note_song_visit_bpm(s, 100)
    s[ACTIVE_SONG_ACTIVATION_EPOCH_KEY] = 4  # another song became active
    assert svb.song_visit_bpm(s) == 0
    s[ACTIVE_SONG_ACTIVATION_EPOCH_KEY] = 5  # ... and back to the first one: a NEW visit, default again
    assert svb.song_visit_bpm(s) == 0


def test_practice_tempo_order(backing):
    s = _session(backing_track_bpm=112)
    assert svb.practice_tempo(s, 120) == 112  # Backing plays this song at 112 (no explicit choice yet)
    svb.note_song_visit_bpm(s, 100)
    assert svb.practice_tempo(s, 120) == 100  # the visit's choice wins
    backing["id"] = JAM
    s2 = _session(backing_track_bpm=140)
    assert svb.practice_tempo(s2, 120) == 120  # a jam on Backing at 140 is not the song's tempo
    s2[svb.SONG_VISIT_BPM_KEY] = {"epoch": 3, "bpm": 100}
    assert svb.practice_tempo(s2, 120) == 100  # the song's own choice survives the jam


def test_explicit_backing_bpm_edits_record_the_visit_and_implicit_ones_do_not(backing, monkeypatch):
    s = _session(backing_track_bpm=120, bpm=120)
    s[bps.BACKING_PLAY_SESSION_KEY] = {"source_identity": SONG, "launch_id": "L", "expired": False,
                                        "defaults": {"bpm": 120, "groove": "Jazz swing"}, "overrides": {}}
    bps.capture_backing_play_session_overrides(s)  # a rerun reading the widgets: not a choice
    assert svb.song_visit_bpm(s) == 0
    bps.capture_backing_play_session_overrides(s, bpm=100)  # Play or a restored lock passing its tempo: not a choice
    assert svb.song_visit_bpm(s) == 0
    bps.capture_backing_play_session_overrides(s, bpm=100, user_edit=True)  # the musician moved the tempo
    assert svb.song_visit_bpm(s) == 100


def test_returning_to_a_song_drops_its_old_slider_value_but_not_a_jams():
    s = {
        "backing_track_bpm::catalog::pk__Jazz_Fly_Me": 100,
        "backing_track_bpm::pk__Pop_Say": 82,
        "backing_track_bpm::entry_jam::creative_entry_jam_L1": 140,
    }
    retarget_backing_tempo_ownership(s, "pk::Pop\x1fShape of You")
    assert list(k for k in s if k.startswith("backing_track_bpm::")) == ["backing_track_bpm::entry_jam::creative_entry_jam_L1"]


def test_the_app_reads_the_visit_tempo_where_tempo_applies():
    src = open("streamlit_music_practice_app.py", encoding="utf-8").read()
    assert "_practice_visit_tempo(st.session_state" in src  # Practice
    assert "_comp_visit or _comp_pg.get(\"bpm\")" in src  # Composition melody on Practice
    assert "_bk_visit or _bk_comp_pg.get(\"bpm\")" in src  # Composition melody on Backing
    assert 'st.session_state.get("multitrack_bpm")\n            or _mt_visit_tempo' in src  # a NEW Multitrack project
    ps = open("backing_play_session.py", encoding="utf-8").read()
    assert "the tempo chosen for this song" in ps and "note_song_visit_bpm(session, bpm)" in ps


def test_the_visit_tempo_is_never_saved_into_documents_or_the_catalog():
    src = open("song_visit_bpm.py", encoding="utf-8").read()
    for forbidden in ("set_source_bpm", "bpm_by_source", "playback_globals", "save_", "catalog["):
        assert forbidden not in src.split('"""', 2)[2]
