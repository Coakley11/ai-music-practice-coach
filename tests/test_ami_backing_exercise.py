"""Stage C (AMI phase 2): the exact stored AMI exercise handed to Backing, projected to Backing's key without drift."""

from __future__ import annotations

import re

import pytest

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from tests.abc_pitch_decoder import decode_abc_midis

BRIDGE = {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96, "display_key": "F",
          "active_song": {"title": "Bridge Test", "key": "F", "default_key": "F"},
          "chart_sections": {"Verse": ["F", "Bb", "C7", "F"], "Bridge": ["Dm7", "G7", "Gm7", "C7"]}, "chart_sections_key": "F"}
FOURTHS = ["F", "Bb", "Eb", "Ab", "Db", "Gb", "B", "E", "A", "D", "G", "C"]


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


@pytest.fixture()
def stored():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": "F", "instrument": "Saxophone",
         "selected_transposing_instrument": "Alto saxophone (Eb)", "level": "Intermediate"}
    r = run_coach_submit("Give me an advanced bebop improvisation over the bridge", s, ami_ctx=dict(BRIDGE))[1]
    assert r.diagnostics.get("song_improv_exercise") is True, r.diagnostics.get("song_improv_exercise_failed")
    return s, r, cs.current_version(s)["exercise"]


def _midis(rows):
    from music_coach_ami.scale_pattern_harmony import midi_of

    return [midi_of(r["spelled"], int(r["octave"])) for r in rows if r["spelled"] and not str(r["duration"]).startswith("rest")]


def _decoded(abc):
    return decode_abc_midis(re.sub(r'"[^"\n]*"', "", abc))


def test_eligible_only_for_the_active_song(stored):
    _, _, ex = stored
    assert abe.eligibility(ex, active_song_title="Bridge Test") == (True, "")
    ok, why = abe.eligibility(ex, active_song_title="Blue Bossa")
    assert not ok and "Load Bridge Test" in why and "never changes your song" in why
    assert abe.eligibility({"engine": "x"}, active_song_title="Bridge Test")[0] is False


def test_projection_in_its_own_key_is_the_exercise_shown(stored):
    _, r, ex = stored
    view = abe.project(ex, "F")
    assert view["abc"] == r.notation_abc and view["semitones"] == 0


@pytest.mark.parametrize("key", FOURTHS)
def test_every_key_of_the_fourths_cycle_is_projected_from_the_base(stored, key):
    _, _, ex = stored
    view = abe.project(ex, key)
    base_w = _midis(ex["provenance"]["written_events"])
    new_w = _midis(view["written_events"])
    assert len(new_w) == len(base_w)
    diffs = {b - a for a, b in zip(base_w, new_w)}
    assert len(diffs) == 1 and (diffs.pop() - view["semitones"]) % 12 == 0      # one rigid transposition, nothing drifts
    assert _decoded(view["abc"]) == new_w                                          # the staff shows exactly those notes
    off = ex["provenance"]["offset"]
    assert all(w - c == off for w, c in zip(new_w, _midis(view["concert_events"])))  # written = concert + offset, once


def test_chords_move_with_the_key(stored):
    _, _, ex = stored
    view = abe.project(ex, "Bb")
    assert view["chords_concert"][:2] == ["Gm7", "C7"]
    assert '"Em7"' in view["abc"] or '"Em7' in view["abc"]     # alto written: concert Gm7 -> written Em7


def test_round_trip_back_to_the_original_key_is_identical(stored):
    _, r, ex = stored
    for key in FOURTHS:
        abe.project(ex, key)
    assert abe.project(ex, "F")["abc"] == r.notation_abc


def test_measure_sync_entries_cover_every_note_once(stored):
    _, _, ex = stored
    rows = ex["provenance"]["written_events"]
    entries = abe.measure_sync_entries(rows, section="Bridge", meter="4/4")
    assert len(entries) == ex["bars"]
    assert entries[-1]["note_end_index"] == len(_midis(rows))
    assert all(e["section"] == "Bridge" and e["bar_in_section"] == i + 1 for i, e in enumerate(entries))


def test_handoff_is_consumed_once_and_dropped_for_another_song(stored):
    _, _, ex = stored
    sess: dict = {}
    abe.begin_handoff(sess, exercise=ex, song_identity="catalog|bridge-test", tempo_bpm=96)
    active = abe.consume(sess, current_song_identity="catalog|bridge-test")
    assert active and active["exercise_id"] == ex["id"] and abe.PENDING_KEY not in sess
    assert abe.consume(sess, current_song_identity="catalog|bridge-test") is active      # rerun-stable
    assert abe.consume(sess, current_song_identity="catalog|blue-bossa") is None          # song changed
    abe.begin_handoff(sess, exercise=ex, song_identity="catalog|bridge-test", tempo_bpm=96)
    assert abe.consume(sess, current_song_identity="catalog|other") is None and abe.ACTIVE_KEY not in sess
