"""Genre artwork for the two new genres, and a census that no card asks for a
file that does not exist.

The review the brief asked for found that the established system is per-genre
SVG card art in ``static/song_art/<genre>.svg``, with Custom and Composition
variations (``custom_<genre>.svg``, ``composition_<genre>.svg``), and emoji on
the filter pills - only Holiday has a logo image. Funk, Soul, Blues, Jazz, Rock
and Pop already had all of that, so nothing was redrawn for them. Latin and
Reggae did not, and a Latin song was silently wearing **pop** card art, because
``song_card_art.GENRES`` is a hard-coded tuple and anything outside it falls
back to "pop".

So two files were authored, latin.svg and reggae.svg, and both genres were
added to ``GENRES`` - but deliberately excluded from ``_SOURCE_STYLE_GENRES``,
exactly as Holiday is. Adding them without that exclusion would make every
Custom and Composition card with a Latin or Reggae style request
``custom_latin.svg`` and friends, which do not exist. The census test at the
bottom is the one that would have caught that.
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from song_card_art import ART_DIR, GENRES, _SOURCE_STYLE_GENRES, card_identity
from song_catalog.catalog import curated_song_records, song_genres

NEW_ART = ("latin", "reggae")
# The genres the brief asked to review. All of these must have card art.
REVIEWED = ("funk", "soul", "blues", "latin", "reggae", "jazz", "rock", "pop")


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


def svg_path(name: str) -> Path:
    return ART_DIR / f"{name}.svg"


class TestTheReviewedGenresAllHaveArt:
    @pytest.mark.parametrize("genre", REVIEWED)
    def test_a_card_art_file_exists(self, genre):
        assert svg_path(genre).exists(), f"{genre}.svg missing"

    @pytest.mark.parametrize("genre", REVIEWED)
    def test_the_genre_is_a_known_art_world(self, genre):
        assert genre in GENRES

    @pytest.mark.parametrize("genre", REVIEWED)
    def test_a_catalog_card_in_that_genre_wears_its_own_world(self, genre):
        identity = card_identity("catalog", genre.capitalize())
        assert identity.art == genre, (
            f"a {genre} song wears {identity.art!r} art, not its own"
        )

    @pytest.mark.parametrize("genre", REVIEWED)
    def test_the_filter_pill_has_a_genre_specific_emoji(self, genre):
        from practice_studio import genre_visual_style

        style = genre_visual_style(genre)
        generic = genre_visual_style("Something Unmapped")
        assert style["emoji"] != generic["emoji"], f"{genre} falls back to the generic note"


class TestTheTwoNewFiles:
    @pytest.mark.parametrize("name", NEW_ART)
    def test_it_is_well_formed_xml(self, name):
        ET.parse(svg_path(name))

    @pytest.mark.parametrize("name", NEW_ART)
    def test_it_matches_the_established_canvas(self, name):
        """Every crop the app takes assumes this viewBox and alignment."""
        root = ET.parse(svg_path(name)).getroot()
        assert root.get("viewBox") == "0 0 1600 1800"
        assert root.get("preserveAspectRatio") == "xMaxYMin slice"

    @pytest.mark.parametrize("name", NEW_ART)
    def test_every_internal_reference_resolves(self, name):
        """A dangling xlink:href renders as nothing at all, silently."""
        text = svg_path(name).read_text(encoding="utf-8")
        ids = set(re.findall(r'\sid="([^"]+)"', text))
        refs = set(re.findall(r'xlink:href="#([^"]+)"', text))
        assert refs <= ids, refs - ids

    @pytest.mark.parametrize("name", NEW_ART)
    def test_it_is_an_optimised_runtime_asset(self, name):
        """Hand-authored vector, in the same size band as the existing art -
        no large raster original exists to preserve for these two."""
        size = svg_path(name).stat().st_size
        existing = [svg_path(g).stat().st_size for g in
                    ("pop", "rock", "jazz", "blues", "soul", "funk")]
        assert size <= max(existing) * 1.5, f"{name}.svg is {size} bytes"
        assert size > 2000, f"{name}.svg is suspiciously small at {size} bytes"

    @pytest.mark.parametrize("name", NEW_ART)
    def test_it_uses_its_genre_palette(self, name):
        """The art has to belong to the same colour family as the pill."""
        from practice_studio import genre_visual_style

        text = svg_path(name).read_text(encoding="utf-8").lower()
        gradient = genre_visual_style(name)["gradient"].lower()
        stops = re.findall(r"#[0-9a-f]{6}", gradient)
        assert stops, gradient
        assert all(stop in text for stop in stops), [s for s in stops if s not in text]

    @pytest.mark.parametrize("name", NEW_ART)
    def test_it_covers_the_lower_body_not_just_the_hero(self, name):
        """The canvas is 1800 tall and the lower crop is a real crop; art that
        stops at the hero leaves a blank card below the fold."""
        text = svg_path(name).read_text(encoding="utf-8")
        assert 'y="640"' in text, "no lower-body panel"


class TestTheSourceWorldsWereLeftAlone:
    def test_latin_and_reggae_are_excluded_like_holiday(self):
        for genre in ("holiday", *NEW_ART):
            assert genre not in _SOURCE_STYLE_GENRES, genre

    def test_the_original_nine_source_variations_are_unchanged(self):
        assert _SOURCE_STYLE_GENRES == (
            "pop", "rock", "jazz", "blues", "country", "soul", "funk",
            "jewish", "classical",
        )

    @pytest.mark.parametrize("source", ["custom", "composition"])
    @pytest.mark.parametrize("style", ["Latin", "Reggae"])
    def test_a_custom_or_composition_card_keeps_its_own_world(self, source, style):
        identity = card_identity(source, style)
        assert identity.art == source
        assert svg_path(identity.art).exists()

    @pytest.mark.parametrize("source", ["custom", "composition"])
    def test_and_still_gets_its_variation_for_the_older_genres(self, source):
        identity = card_identity(source, "Soul")
        assert identity.art == f"{source}_soul"
        assert svg_path(identity.art).exists()


class TestNoCardAsksForAMissingFile:
    """The census. Every record in the catalog, through the real resolver."""

    def test_every_catalog_record_resolves_to_a_file_that_exists(self, records):
        from song_artwork import artwork_world_for_song

        missing = []
        for rec in records:
            for genre in song_genres(rec):
                try:
                    artwork = artwork_world_for_song(rec) or ""
                except Exception:  # pragma: no cover - resolver is optional
                    artwork = ""
                identity = card_identity("catalog", genre, artwork=artwork)
                if not svg_path(identity.art).exists():
                    missing.append((rec["title"], genre, identity.art))
        assert missing == [], missing

    def test_every_genre_in_use_has_card_art(self, records):
        from song_card_art import style_world

        unresolved = []
        for genre in sorted({g for r in records for g in song_genres(r)}):
            world, _name, _logo = style_world(genre)
            if not world or not svg_path(world).exists():
                unresolved.append((genre, world))
        assert unresolved == [], unresolved

    def test_the_two_new_genres_no_longer_borrow_pop(self, records):
        """What the bug looked like before: a Latin song wearing pop art."""
        from song_card_art import style_world

        for genre in ("Latin", "Reggae"):
            world, name, _logo = style_world(genre)
            assert world == genre.lower(), f"{genre} resolves to {world!r}"
            assert name == genre

    @pytest.mark.parametrize("source", ["catalog", "custom", "composition"])
    def test_every_source_and_genre_pair_resolves(self, source, records):
        missing = []
        for genre in sorted({g for r in records for g in song_genres(r)}):
            identity = card_identity(source, genre)
            if not svg_path(identity.art).exists():
                missing.append((source, genre, identity.art))
        assert missing == [], missing
