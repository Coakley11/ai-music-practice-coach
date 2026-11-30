"""Generated jams sound in the key they name (user, 2026-11-30).

The Rock template was written in E (I-bVII-IV riff, bVI-bVII-I chorus) but transposed as if written in C, so a Rock
jam "in A-flat" played around C. And the Dark mood ("late-night, minor leaning") opened a major-key section on a MAJOR
chord a minor third down -- A major in C -- instead of the relative minor.
"""
import pytest

from improvisation_intelligence import (
    MINOR_STYLE_PROGRESSIONS,
    STYLE_PROGRESSIONS,
    _chord_quality,
    _chord_root,
    generate_style_progression,
)
from music_theory import normalize_root

MAJOR_KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]
MOODS_NOT_DARK = ["Bright", "Mellow", "Energetic", "Dreamy", "Gritty"]


def _root(ch):
    return normalize_root(_chord_root(ch))


@pytest.mark.parametrize("key", MAJOR_KEYS)
@pytest.mark.parametrize("mood", MOODS_NOT_DARK)
def test_a_rock_jam_opens_and_closes_on_its_own_key(key, mood):
    secs = generate_style_progression(style="Rock", key_center=key, mood=mood, seed=1)
    riff = secs["Riff (Rock)"]
    chorus = secs["Chorus (Rock)"]
    assert _root(riff[0]) == normalize_root(key)  # I
    assert _root(chorus[-1]) == normalize_root(key)  # the chorus lands home
    assert _chord_quality(riff[0]) == "major"


def test_the_rock_template_is_written_in_c_like_the_others():
    riff = dict(STYLE_PROGRESSIONS["Rock"])["Riff"]
    chorus = dict(STYLE_PROGRESSIONS["Rock"])["Chorus"]
    assert riff == ["C", "C", "Bb", "F"] and chorus == ["Ab", "Bb", "C", "C"]  # I-bVII-IV ; bVI-bVII-I


def test_the_users_a_flat_rock_jam():
    secs = generate_style_progression(style="Rock", key_center="Ab", mood="Bright", seed=3)
    assert secs["Riff (Rock)"][:4] == ["Ab", "Ab", "Gb", "Db"]  # was C - C - Bb - F (around C)


@pytest.mark.parametrize("key", MAJOR_KEYS)
@pytest.mark.parametrize("style", ["Rock", "Pop"])
def test_dark_opens_on_the_relative_minor(key, style):
    bright = generate_style_progression(style=style, key_center=key, mood="Bright", seed=1)
    dark = generate_style_progression(style=style, key_center=key, mood="Dark", seed=1)
    first_b = next(iter(bright.values()))[0]
    first_d = next(iter(dark.values()))[0]
    assert _chord_quality(first_b) == "major"
    assert _chord_quality(first_d) in ("minor", "m")  # never a major chord a minor third down
    from music_theory import semitone_distance

    assert semitone_distance(_root(first_d), _root(first_b)) == 3  # vi -> I is up a minor third


def test_dark_leaves_minor_keys_alone():
    for style in MINOR_STYLE_PROGRESSIONS:
        a = generate_style_progression(style=style, key_center="G minor", mood="Dark", seed=4)
        b = generate_style_progression(style=style, key_center="G minor", mood="Bright", seed=4)
        assert a == b
