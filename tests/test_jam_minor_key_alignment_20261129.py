"""A minor-key generated jam keeps its key when it opens in Backing (user, 2026-11-29, Music Dev 10efdc42).

A Jam Session Generator Jazz quintet in G minor played in E minor and showed E minor's chords (written F-sharp minor
on a B-flat clarinet) while every label said G minor. Opening Backing "aligned" the jam to its declared key with a
chord-based MAJOR tonic inference: G minor's chords infer B-flat (its relative major), B-flat != G, so the whole jam
was moved three semitones down. A minor key is compared with its relative major's frame instead.
"""
import pytest

from improvisation_intelligence import generate_jam_session, generate_style_progression
from music_workflow_generated_session import align_generated_session_to_declared_concert_key, declared_major_frame

MINOR_KEYS = ["A minor", "Bb minor", "B minor", "C minor", "C# minor", "D minor", "Eb minor", "E minor", "F minor",
              "F# minor", "G minor", "G# minor"]
MAJOR_KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def _generator_session(key, sections=None, style="Jazz Swing"):
    jam = generate_jam_session(ensemble="Jazz quintet", style=style, key_center=key, tempo=112, mood="Dark", seed=7)
    if sections is not None:
        jam["sections"] = sections
    return {"improv_entry_mode": "Jam Session Generator", "improv_jam_key": key, "improv_jam_session": jam}


def _chords(session):
    return [c for cs in session["improv_jam_session"]["sections"].values() for c in cs]


def test_major_frame_of_a_minor_key_is_its_relative_major():
    assert declared_major_frame("G minor") == "Bb"
    assert declared_major_frame("Gm") == "Bb"
    assert declared_major_frame("C# minor") == "E"
    assert declared_major_frame("Ab") == "Ab"
    assert declared_major_frame("") == ""


def test_the_users_jam_g_minor_jazz_quintet_stays_in_g_minor():
    s = _generator_session("G minor")
    before = _chords(s)
    assert before[:3] == ["Gm7", "Cm7", "D7"]
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before  # never Em7 - Am7 - B7


@pytest.mark.parametrize("key", MINOR_KEYS)
@pytest.mark.parametrize("style", ["Jazz Swing", "Bossa Nova", "Blues", "Funk", "Pop", "Rock"])
def test_every_minor_key_and_style_keeps_its_chords(key, style):
    s = _generator_session(key, style=style)
    before = _chords(s)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before


@pytest.mark.parametrize("key", MAJOR_KEYS)
def test_major_keys_keep_their_chords(key):
    s = _generator_session(key)
    before = _chords(s)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before


def test_a_minor_jam_left_in_another_key_still_comes_home():
    # The alignment's own purpose: chords that really belong to another key (E minor) under a G minor label.
    e_minor = generate_style_progression(style="Jazz Swing", key_center="E minor", mood="Dark", seed=7)
    s = _generator_session("G minor", sections=e_minor)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s)[:3] == ["Gm7", "Cm7", "D7"]


def test_the_relative_major_frame_jam_is_left_alone():
    # tonality="relative_major": G minor borrowing B-flat's ii-V-I is already in G minor's key signature.
    legacy = generate_style_progression(style="Jazz Swing", key_center="G minor", mood="Dark", seed=7, tonality="relative_major")
    s = _generator_session("G minor", sections=legacy)
    before = _chords(s)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before


# --- the second path (user report 2026-11-29, reproduced): on Backing the Creative entry-mode control is not drawn ---


def _pointer(session, owner="jam_session_generator"):
    from music_workflow_state_store import MUSIC_ACTIVE_WORKFLOW_KEY, ActiveWorkflowPointer

    session[MUSIC_ACTIVE_WORKFLOW_KEY] = ActiveWorkflowPointer(workflow_owner=owner, workflow_session_id="jam-1").to_dict()
    return session


def test_an_empty_entry_mode_aligns_the_active_generator_jam_to_its_own_key_not_style_jams():
    # Traced: entry='' -> owner fell back to Style Jam -> declared 'G' (Style Jam's default) -> the A-flat Generator jam
    # (Bbm7 - Eb7 - Abmaj7) was moved to G (Am7 - D7 - Gmaj7), then its Practice Key and Original followed.
    s = _pointer(_generator_session("Ab"))
    s["improv_entry_mode"] = ""
    s["improv_style_key"] = "G"
    before = _chords(s)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before
    assert s["improv_jam_key"] == "Ab"


def test_an_empty_entry_mode_with_a_minor_generator_jam_keeps_g_minor():
    s = _pointer(_generator_session("G minor"))
    s["improv_entry_mode"] = ""
    s["improv_style_key"] = "G"
    before = _chords(s)
    align_generated_session_to_declared_concert_key(s)
    assert _chords(s) == before


def test_no_entry_mode_and_no_active_jam_changes_nothing():
    s = _generator_session("Ab")
    s["improv_entry_mode"] = ""
    s["improv_style_key"] = "G"
    s["improv_generated_sections"] = {"Groove (Funk)": ["Am7", "Am7", "Dm7", "Dm7"]}
    before, style_before = _chords(s), dict(s["improv_generated_sections"])
    assert align_generated_session_to_declared_concert_key(s) is False
    assert _chords(s) == before and s["improv_generated_sections"] == style_before
