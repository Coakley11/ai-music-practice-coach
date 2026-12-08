"""Written chord names move by the instrument's interval (letters and semitones), so a sharp-key passage stays sharp for the player."""

import pytest

from music_coach_ami.written_chord_spelling import interval_letters, written_chord_name


@pytest.mark.parametrize("semis, letters", [(9, 5), (2, 1), (7, 4), (3, 2), (14, 1), (21, 5), (0, 0)])
def test_interval_letters(semis, letters):
    assert interval_letters(semis) == letters


@pytest.mark.parametrize("concert, written", [
    # alto saxophone (+9): All the Things You Are's bridge, concert -> as the alto reads it
    ("Am7", "F#m7"), ("D7", "B7"), ("Gmaj7", "Emaj7"), ("F#m7b5", "D#m7b5"), ("B7", "G#7"), ("Emaj7", "C#maj7"), ("C7#5", "A7#5"),
    # and the flat-key A sections stay flat
    ("Fm7", "Dm7"), ("Bbm7", "Gm7"), ("Eb7", "C7"), ("Abmaj7", "Fmaj7"), ("Dbmaj7", "Bbmaj7"), ("Gbmaj7", "Ebmaj7"),
    ("C/E", "A/C#"),
])
def test_alto_spelling_follows_the_concert_spelling(concert, written):
    assert written_chord_name(concert, 9) == written


@pytest.mark.parametrize("concert, written", [("Cm7", "Dm7"), ("F#7", "G#7"), ("Bbmaj7", "Cmaj7"), ("Ebm7", "Fm7")])
def test_tenor_and_trumpet(concert, written):
    assert written_chord_name(concert, 2) == written


def test_concert_pitch_and_empty_are_unchanged():
    assert written_chord_name("Am7", 0) == "Am7" and written_chord_name("", 9) == ""
