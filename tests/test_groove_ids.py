"""Explicit groove identifiers: named grooves are decided as a whole, never by their first word."""

from __future__ import annotations

import pytest

import groove_feel
import groove_ids
from songs.playback_defaults import normalize_groove_label


@pytest.fixture(autouse=True)
def _latin_off(monkeypatch):
    monkeypatch.delenv("MUSIC_LATIN_GROOVES", raising=False)


@pytest.mark.parametrize(
    "name, engine",
    [
        ("Jazz Funk", "Funk groove"),
        ("jazz-funk", "Funk groove"),
        ("Funk jazz", "Funk groove"),
        ("Acid jazz", "Funk groove"),
        ("Smooth Jazz", "Pop groove"),
        ("smooth jazz", "Pop groove"),
        ("Classic smooth jazz", "Pop groove"),
        ("Smooth jazz ballad", "Ballad"),
        ("R&B ballad", "Ballad"),
        ("Smooth Ballad + R&B", "Ballad"),
        ("JEWISH BALLAD", "Jewish ballad"),
        ("Rhythm and blues", "Funk groove"),
        ("Soul ballad", "Ballad"),
        ("Bebop", "Jazz swing"),
        ("Hard bop", "Jazz swing"),
    ],
)
def test_named_grooves_are_not_decided_by_their_first_word(name, engine):
    assert normalize_groove_label(name) == engine


@pytest.mark.parametrize(
    "name, engine",
    [
        # Names that resolved correctly before keep their groove.
        ("Jazz swing", "Jazz swing"),
        ("Jazz blues", "Jazz swing"),
        ("Jazz ballad", "Jazz swing"),
        ("Modal jazz", "Jazz swing"),
        ("Jazz fusion", "Funk groove"),
        ("Funky", "Funk groove"),
        ("Blues shuffle", "Blues groove"),
        ("Pop rock", "Rock groove"),
        ("Rock ballad", "Rock groove"),
        ("Modern Acoustic Pop Ballad", "Ballad"),
        ("Gospel Pop", "Pop groove"),
        ("Lo-Fi", "Ballad"),
        ("Neo-soul", "Funk groove"),
        ("Latin", "Bossa nova"),
        ("Samba", "Bossa nova"),
        ("Latin jazz", "Bossa nova"),
        ("Jewish hora", "Jewish hora"),
        ("Freylekhs", "Klezmer groove"),
        ("Jewish prayer", "Jewish ballad"),
        ("Reggae", "Pop groove"),
        ("", "Pop groove"),
        ("auto", "Auto"),
    ],
)
def test_existing_names_keep_their_groove(name, engine):
    assert normalize_groove_label(name) == engine


def test_ids_and_labels_resolve_exactly():
    for gid, label in groove_ids.GROOVE_LABELS.items():
        assert groove_ids.resolve_groove_id(gid) == gid
        assert groove_ids.resolve_groove_id(label) == gid
        assert groove_ids.resolve_groove_id(label.upper()) == gid
    assert normalize_groove_label("funk_groove") == "Funk groove"
    assert normalize_groove_label("jazz_swing") == "Jazz swing"


def test_ids_match_style_recipe_ids():
    from backing_style_recipes import style_recipe_id

    for gid, label in groove_ids.GROOVE_LABELS.items():
        assert style_recipe_id(label) == gid
    # The old word rules sent these to the Jazz swing / Bossa nova recipes.
    assert style_recipe_id("Latin jazz") == "latin_jazz"
    assert style_recipe_id("Samba") == "samba"


class _Profile:
    feel = ""
    mood = "Mellow"
    intensity = "Medium"

    def __init__(self, style):
        self._style = style

    def canonical_style(self):
        return self._style


@pytest.mark.parametrize("style", ["Latin jazz", "Samba"])
def test_recipe_never_replaces_the_latin_grids(style):
    from backing_style_recipes import apply_profile_to_synthesis

    grid = {"hat_beats": [0.0, 0.5, 1.0, 2.0, 2.5, 3.5], "bass_beats": [1.5, 3.0], "comp_dur": 0.3}
    sp, pat = apply_profile_to_synthesis(style=style, song_profile={}, patterns=grid, profile=_Profile(style))
    assert pat == grid
    assert not sp.get("swing") and sp.get("bass_mode") != "walk" and not sp.get("ride_jazz")


def test_recipe_still_owns_the_grid_for_recipe_grooves():
    from backing_style_recipes import apply_profile_to_synthesis

    grid = {"hat_beats": [0.0, 1.0, 2.0, 3.0], "bass_beats": [0.0], "comp_dur": 0.3}
    sp, pat = apply_profile_to_synthesis(style="Jazz swing", song_profile={}, patterns=grid,
                                         profile=_Profile("Jazz swing"))
    assert sp["recipe_id"] == "jazz_swing" and sp.get("bass_mode") == "walk"
    assert pat["bass_beats"] == [0, 1, 2, 3]


@pytest.mark.parametrize("style, groove", [("Latin jazz", "Bossa nova"), ("Samba", "Bossa nova"),
                                           ("Jazz", "Jazz swing"), ("Soul/R&B", "Funk groove")])
def test_custom_styles_without_a_preset_get_a_groove(style, groove):
    from custom_progression_lab import cpl_default_groove_for_active

    assert cpl_default_groove_for_active({"groove_style": "Auto", "progression_style": style}) == groove


def test_latin_grooves_follow_their_switch(monkeypatch):
    monkeypatch.setenv("MUSIC_LATIN_GROOVES", "1")
    assert normalize_groove_label("samba") == "Samba"
    assert normalize_groove_label("Latin") == "Latin jazz"
    assert groove_ids.label_for_id("samba") == "Samba"
    assert groove_ids.label_for_id("latin_jazz") == "Latin jazz"
    assert groove_ids.resolve_groove_id("Latin jazz") == "latin_jazz"
    assert groove_ids.resolve_groove_id("Samba bossa") == "bossa_nova"
    monkeypatch.delenv("MUSIC_LATIN_GROOVES")
    assert groove_ids.label_for_id("samba") == "Bossa nova"
    assert normalize_groove_label("samba") == "Bossa nova"


@pytest.mark.parametrize(
    "name, feel",
    [
        ("Jazz Funk", "Funk groove"),
        ("Smooth Jazz", "Pop groove"),
        ("R&B ballad", "Ballad"),
        ("Jazz swing", "Jazz swing"),
        ("Bossa nova", "Bossa nova"),
        ("Jewish ballad", "Jewish ballad"),
    ],
)
def test_practice_hints_agree_on_named_grooves(name, feel):
    assert groove_feel.resolve_groove_style(name) == feel
