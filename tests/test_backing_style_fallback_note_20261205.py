"""The Backing card says so when a Latin jazz / Samba song plays a stand-in groove (user, 2026-12-05: keep them as
composition styles, but never present Bossa nova as authentic Samba)."""
from __future__ import annotations

import pytest

from backing_art_card import style_fallback_note, style_fallback_note_html


@pytest.fixture(autouse=True)
def _latin_grooves_off(monkeypatch):
    monkeypatch.delenv("MUSIC_LATIN_GROOVES", raising=False)


@pytest.mark.parametrize("style", ["Samba", "Latin jazz"])
def test_a_stand_in_groove_is_named_on_the_card(style):
    note = style_fallback_note(style, "Bossa nova")
    assert note == f"{style} is this song's style. Its own {style} groove is not available yet, so Backing plays Bossa nova."
    assert 'role="note"' in style_fallback_note_html(style, "Bossa nova")


@pytest.mark.parametrize("style,groove", [
    ("Bossa nova", "Bossa nova"),  # the song's own groove
    ("Latin", "Bossa nova"),  # a Catalog "Latin" song plays Bossa nova as its own groove
    ("Jazz", "Jazz swing"),
    ("Samba", "Jazz swing"),  # the musician chose another Feel: the stand-in is not what plays
    ("", "Bossa nova"),
])
def test_no_note_when_nothing_stands_in(style, groove):
    assert style_fallback_note(style, groove) == ""
    assert style_fallback_note_html(style, groove) == ""


def test_with_the_latin_grooves_on_samba_plays_its_own_groove(monkeypatch):
    monkeypatch.setenv("MUSIC_LATIN_GROOVES", "1")
    assert style_fallback_note("Samba", "Bossa nova") == ""
