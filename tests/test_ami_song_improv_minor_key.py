"""Song improvisation in a minor song: the key signature follows the song's own mode, and every stored horn line can move through all
twelve keys on Backing (AMI phase 2, found during Stage C2 verification 2026-12-01).

Before: a line built over a minor song's chords carried no tonality, so the ABC writer used the parallel MAJOR signature (Recorda Me
in A minor notated K:A, alto K:F#; Blue Bossa in C minor notated K:C). Pitches were right; the signature and its accidentals were not.
"""

from __future__ import annotations

import re

import pytest

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_coach_ami.scale_engine import abc_pitch_classes

HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
RECORDA = {"Intro": ["Am7", "Bm7", "Am7", "Bm7", "Am7", "C7/G", "Fmaj7", "Bbmaj7", "Am7|G", "Am7"], "Head": HEAD}
BOSSA = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7", "Cm7", "Cm7", "Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7", "Cm7", "Cm7"]}
SONGS = {"Recorda Me": (RECORDA, "Am", "Give me an improvisation over the Intro"),
         "Blue Bossa": (BOSSA, "Cm", "Give me an improvisation over the A section"),
         "Recorda Me lick": (RECORDA, "Am", "Give me a lick over the ii-V-I in bar 12")}
ALTO, TENOR = "Alto saxophone (Eb)", "Tenor saxophone (Bb)"
MINOR_SIGNATURES = {"Am", "Em", "Bm", "F#m", "C#m", "G#m", "D#m", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm"}   # up to six accidentals


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _ask(song: str, instrument: str, kind: str = ""):
    chart, key, question = SONGS[song]
    title = song.replace(" lick", "")
    s = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": instrument}
    if kind:
        s["selected_transposing_instrument"] = kind
    ctx = {"level": "Advanced", "bpm": 120, "display_key": key, "active_song": {"title": title, "key": key, "default_key": key},
           "chart_sections": chart, "chart_sections_key": key, "instrument": instrument}
    r = run_coach_submit(question, s, ami_ctx=ctx)[1]
    return s, r


def _key_line(r) -> str:
    text = str(r.__dict__)
    m = re.search(r"K:([A-G][#b]?m?)\b", text)
    assert m, "no ABC key line"
    return m.group(1)


@pytest.mark.parametrize(("song", "instrument", "kind", "expected"), [
    ("Recorda Me", "Saxophone", ALTO, "F#m"),
    ("Recorda Me", "Saxophone", TENOR, "Bm"),
    ("Recorda Me", "Flute", "", "Am"),
    ("Recorda Me lick", "Saxophone", ALTO, "F#m"),
    ("Blue Bossa", "Saxophone", ALTO, "Am"),
    ("Blue Bossa", "Saxophone", TENOR, "Dm"),
    ("Blue Bossa", "Flute", "", "Cm"),
    ("Blue Bossa", "Trumpet", "", "Dm"),
])
def test_a_minor_song_is_written_in_its_minor_key(song, instrument, kind, expected):
    _s, r = _ask(song, instrument, kind)
    assert _key_line(r) == expected


def test_the_key_text_names_the_mode_once():
    _s, r = _ask("Recorda Me lick", "Saxophone", ALTO)
    steps = "\n".join(r.practice_steps)
    assert "**Concert key:** A natural minor" in steps and "**Written key:** F# natural minor" in steps
    assert "Am natural minor" not in steps


def test_the_stored_line_renders_back_identically_with_its_minor_signature():
    s, _r = _ask("Blue Bossa", "Saxophone", ALTO)
    ex = cs.current_version(s)["exercise"]
    assert ex["provenance"]["written_tonality"] == "natural minor"
    assert "K:Am" in abe.project(ex, "Cm")["abc"]


@pytest.mark.parametrize("song", ["Recorda Me", "Blue Bossa", "Recorda Me lick"])
@pytest.mark.parametrize("kind", [ALTO, TENOR])
def test_every_stored_horn_line_moves_through_all_twelve_keys(song, kind):
    s, _r = _ask(song, "Saxophone", kind)
    ex = cs.current_version(s)["exercise"]
    home = SONGS[song][1]
    base = abc_pitch_classes(abe.project(ex, home)["abc"])
    for key in ("Cm", "C#m", "Dm", "Ebm", "Em", "Fm", "F#m", "Gm", "G#m", "Am", "Bbm", "Bm"):
        view = abe.project(ex, key)                       # raises when no playable octave exists
        moved = abc_pitch_classes(view["abc"])
        assert len(moved) == len(base) and {(b - a) % 12 for a, b in zip(base, moved)} == {view["semitones"] % 12}, key
        written_key = re.search(r"K:(\S+)", view["abc"]).group(1)
        assert written_key in MINOR_SIGNATURES, (key, written_key)   # a real key, never A#m / Abm when Bbm / G#m reads easier


def test_a_seven_sharp_key_gives_way_to_its_five_flat_twin():
    s, _r = _ask("Recorda Me lick", "Saxophone", ALTO)
    ex = cs.current_version(s)["exercise"]
    assert "K:Bbm" in abe.project(ex, "C#m")["abc"]           # alto in C# minor concert reads Bb minor, not A# minor
