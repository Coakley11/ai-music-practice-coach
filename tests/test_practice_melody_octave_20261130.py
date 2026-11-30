"""A Practice Melody is drawn at the octave the generator chose (user, 2026-11-29).

The stored MIDI is written pitch (MIDI 60 = C4). The notation was drawn one octave higher: a tenor saxophone phrase
peaking at a stored F5 was drawn as F6 and looked like altissimo. ABC: C4 is "C", C5 is "c", F5 is "f", C6 is "c'".
"""
import re

import pytest

from practice_melody_model import MelodyEvent, MelodySection, PracticeMelody
from practice_melody_notation import (
    practice_melody_full_song_abc,
    practice_melody_section_abc,
    practice_melody_sections_abc,
)


def _melody(midis, names):
    events = tuple(
        MelodyEvent(measure=1, beat=float(i), duration_beats=1.0, is_rest=False, pitch=n, midi=m, chord="C", tone_role="chord")
        for i, (m, n) in enumerate(zip(midis, names))
    )
    sec = MelodySection(section_id="A", section_type="verse", measures=1, beats_per_measure=4.0, chords=("C",), events=events)
    return PracticeMelody(schema_version=1, melody_id="t", source="test", song_id="t", song_title="T", level="Intermediate",
                          key_center="C", meter=(4, 4), tempo_bpm=100.0, style="Pop", seed=1, alt_index=0,
                          generator_version="t", section_order=("A",), sections=(sec,))


def _body(abc):
    return "\n".join(line for line in abc.splitlines() if not re.match(r"^[A-Za-z]:", line) and not line.startswith("%"))


def _notes(abc):
    body = re.sub(r'"[^"]*"', "", _body(abc))  # drop chord symbols
    return re.findall(r"[_^=]*([A-Ga-g])([,']*)", body)


@pytest.mark.parametrize("build", ["section", "sections", "full"])
def test_middle_c_f5_and_c6_are_drawn_where_they_are(build):
    mel = _melody([60, 77, 84, 55], ["C", "F", "C", "G"])
    abc = {"section": lambda: practice_melody_section_abc(mel, mel.sections[0]),
           "sections": lambda: practice_melody_sections_abc(mel, list(mel.sections)),
           "full": lambda: practice_melody_full_song_abc(mel)}[build]()
    assert _notes(abc)[:4] == [("C", ""), ("f", ""), ("c", "'"), ("G", ",")]


def test_the_bass_clef_is_drawn_at_the_stored_octave_too():
    mel = _melody([40, 48], ["E", "C"])
    notes = _notes(practice_melody_section_abc(mel, mel.sections[0], clef="bass"))
    assert notes[:2] == [("E", ",,"), ("C", ",")]  # E2, C3
