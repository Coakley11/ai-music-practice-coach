"""AMI M3 C (owner 2026-12-13): an AMI revision asked while practising on Backing updates the exercise shown there, in place.

Checks: the exercise Backing shows becomes the new version (same section, same song identity); Backing's own state - song, tempo,
Practice Key, loop scope - is not written; a NEW, separate AMI request does not replace what is being practised; a request made on
Backing revises the version Backing shows even when AMI's cursor had moved elsewhere; undo on Backing shows the previous version.
"""

from __future__ import annotations

import copy
import json

import pytest

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_theory import midi_from_spelled_note

IRA = {"A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
       "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7",
                  "Am7|D7"]}
TITLE = "I'll Remember April"
CTX = {"instrument": "Tenor Saxophone", "level": "Intermediate", "bpm": 160, "display_key": "G",
       "active_song": {"title": TITLE, "key": "G", "default_key": "G"}, "chart_sections": IRA, "chart_sections_key": "G"}
BACKING_STATE = {"backing_track_bpm": 160, "display_key": "G", "practice_key": "G", "backing_track_scope": "Bridge",
                 "active_song_identity": "catalog:ira"}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))
    monkeypatch.setattr(abe, "_active_song_title", lambda session: TITLE)


def _session():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Saxophone",
         "selected_transposing_instrument": "Tenor saxophone (Bb)", "level": "Intermediate", "studio_page": "practice"}
    s.update(copy.deepcopy(BACKING_STATE))
    return s


def _ask(s, q):
    return run_coach_submit(q, s, ami_ctx=json.loads(json.dumps(CTX)))[1]


def _on_backing(s):
    """Practice with Backing: the exact current version handed over and taken by Backing (no app needed)."""
    exd = cs.current_version(s)["exercise"]
    abe.begin_handoff(s, exercise=exd, song_identity="catalog:ira", tempo_bpm=160)
    active = abe.consume(s, current_song_identity="catalog:ira")
    assert active and active["exercise"]["id"] == exd["id"]
    s["studio_page"] = "backing"
    return active


def _shown(s):
    active = abe.consume(s, current_song_identity="catalog:ira")
    return abe.follow_current_version(s, active) or active


def _pitches(exd):
    return [int(midi_from_spelled_note(e["spelled"], octave=int(e["octave"]))) for e in exd["provenance"]["concert_events"]
            if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _backing_owned(s):
    return {k: s.get(k) for k in BACKING_STATE}


def test_a_revision_on_backing_replaces_the_shown_exercise_and_touches_nothing_of_backings():
    s = _session()
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    first = _on_backing(s)["exercise"]
    before = _backing_owned(s)
    r = _ask(s, "Make those notes simpler.")
    assert r.direct_answer.startswith("**An easier version**"), r.direct_answer[:200]
    shown = _shown(s)
    new = cs.current_version(s)["exercise"]
    assert shown["exercise"]["id"] == new["id"] != first["id"]
    assert shown["exercise"]["provenance"]["section"] == first["provenance"]["section"] == "Bridge"
    assert shown["song_identity"] == "catalog:ira" and "AMI version 2 of 2" in shown.get("version_note", "")
    assert _pitches(shown["exercise"]) != _pitches(first)
    assert _backing_owned(s) == before                                       # song, tempo, key, loop scope untouched


def test_a_new_separate_request_does_not_replace_what_is_being_practised():
    s = _session()
    _ask(s, "Give me a lyrical improvisation over the bridge of I'll Remember April")
    first = _on_backing(s)["exercise"]
    _ask(s, "Give me an improvisation over the A section")
    shown = _shown(s)
    assert shown["exercise"]["id"] == first["id"]


def test_on_backing_this_exercise_means_the_one_shown_even_if_ami_moved_on():
    s = _session()
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    _ask(s, "Make it smoother.")
    v2 = cs.current_version(s)["exercise"]
    _on_backing(s)                                                           # Backing shows v2
    s["studio_page"] = "practice"
    _ask(s, "undo")                                                          # on the Practice page AMI went back to v1
    v1 = cs.current_version(s)["exercise"]
    assert v1["id"] != v2["id"]
    s["studio_page"] = "backing"
    s[abe.ACTIVE_KEY]["exercise"] = copy.deepcopy(v2)                        # Backing has not re-rendered since
    _ask(s, "Use only chord tones.")
    child = cs.current_version(s)["exercise"]
    assert child["parent_id"] == v2["id"]                                    # revised what Backing shows, not v1


def test_undo_on_backing_shows_the_previous_version_exactly():
    s = _session()
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    first = _on_backing(s)["exercise"]
    _ask(s, "Make it smoother.")
    assert _shown(s)["exercise"]["id"] != first["id"]
    _ask(s, "undo")
    shown = _shown(s)
    assert shown["exercise"]["id"] == first["id"] and _pitches(shown["exercise"]) == _pitches(first)


def test_the_shown_exercise_is_never_a_mix_of_versions():
    s = _session()
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    _on_backing(s)
    _ask(s, "Use thirds and sevenths.")
    shown = _shown(s)["exercise"]
    stored = cs.current_version(s)["exercise"]
    assert shown["provenance"]["concert_events"] == stored["provenance"]["concert_events"]
    assert shown["provenance"]["written_events"] == stored["provenance"]["written_events"]


def test_the_swap_writes_only_amis_own_record_even_during_key_cycling(monkeypatch):
    """Backing (12-13): the in-place swap must be read-only toward Backing, Key Cycling included - no arrangement, BPM, Practice Key,
    take or cycle state, and no rerun that would regenerate the backing."""
    s = _session()
    s.update({"backing_key_cycle_active": True, "backing_key_cycle_index": 3})
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    _on_backing(s)
    _ask(s, "Make it smoother.")
    active = abe.consume(s, current_song_identity="catalog:ira")
    snapshot = copy.deepcopy({k: v for k, v in s.items() if k != abe.ACTIVE_KEY})
    assert abe.follow_current_version(s, active) is not None
    assert {k: v for k, v in s.items() if k != abe.ACTIVE_KEY} == snapshot


def test_slower_on_backing_changes_the_marking_and_points_to_backings_bpm_control_without_writing_it():
    s = _session()
    _ask(s, "Give me an advanced bebop improvisation over the bridge of I'll Remember April")
    _on_backing(s)
    before = _backing_owned(s)
    r = _ask(s, "Slow it down.")
    assert r.direct_answer.startswith("**Slower:"), r.direct_answer[:120]
    assert any("Backing's BPM control" in step for step in r.practice_steps)
    assert _backing_owned(s) == before
