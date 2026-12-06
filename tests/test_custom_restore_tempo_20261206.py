"""A restored Custom song keeps its own tempo (2026-12-06 browser run: Custom "Two Five One practice" at 120 ->
Jam Session Generator Rock 112 -> Return to Custom Song Backing -> the slider showed 120 but Play rendered 100).

The workspace restore that runs on the Play rerun re-selected the Custom pick with the Catalog card's tempo guess
(``canonical_active_song_bpm`` knows no Custom song and answers 100) and the shared sync id ``cpl::custom``.
"""
from __future__ import annotations

import pathlib

import pytest

from songs.playback_defaults import canonical_active_song_bpm
from songs.state import _restored_custom_song_bpm

PICK = "custom::fad6c786-0d7a-4bb4-9bec-e64cf0b3829e"
ACTIVE = {"id": "fad6c786-0d7a-4bb4-9bec-e64cf0b3829e", "name": "Two Five One practice", "bpm": 120,
          "groove_style": "Bossa nova", "original_key_center": "Cm", "time_signature": "4/4"}


def test_the_catalog_guess_alone_would_say_100():
    assert canonical_active_song_bpm(dict(ACTIVE)) == 100  # why the guess must never decide a Custom song's tempo


def test_the_songs_own_backing_record_wins():
    session = {"backing_track_state": {"source_owner": "custom:" + PICK, "backing_track_bpm": 135}}
    assert _restored_custom_song_bpm(session, PICK, dict(ACTIVE), canonical_active_song_bpm) == 135


def test_without_its_own_record_the_song_keeps_its_saved_tempo():
    assert _restored_custom_song_bpm({}, PICK, dict(ACTIVE), canonical_active_song_bpm) == 120


@pytest.mark.parametrize("owner", ["entry_jam:gen-rock-d", "custom:custom::another-song", "pk::Jazz\x1fBlue Bossa", ""])
def test_another_sources_record_is_never_used(owner):
    session = {"backing_track_state": {"source_owner": owner, "backing_track_bpm": 112}}
    assert _restored_custom_song_bpm(session, PICK, dict(ACTIVE), canonical_active_song_bpm) == 120


def test_a_song_without_any_tempo_falls_back_to_the_guess():
    active = {k: v for k, v in ACTIVE.items() if k != "bpm"}
    assert _restored_custom_song_bpm({}, PICK, active, lambda _a: 98) == 98


def test_the_restore_uses_the_songs_own_tempo_and_sync_id():
    src = (pathlib.Path(__file__).resolve().parents[1] / "songs" / "state.py").read_text(encoding="utf-8")
    i = src.index("def apply_saved_custom_pick_key_context")
    body = src[i:]
    assert "default_bpm=_restored_custom_song_bpm(st.session_state, pick_key, active, canonical_active_song_bpm)" in body
    assert "default_bpm=canonical_active_song_bpm(active)" not in body
    assert 'custom_revision=str(active.get("id", "") or ""),' in body.split("_sync_id = active_song_sync_id")[0]
