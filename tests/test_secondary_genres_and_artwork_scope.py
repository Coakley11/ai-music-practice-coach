"""Two integration questions the product owner asked before this reaches Dev.

1. **Secondary genre membership is genre-AGNOSTIC.** Today the only secondary
   membership in the real catalog is ``Holiday`` on seven Christmas songs, so
   every existing test proves the mechanism for Holiday and for genres that are
   somebody's PRIMARY genre. Neither case would catch a resolver that special-
   cased the string "Holiday". The tests below drive synthetic records whose
   secondary genre is Jazz, Pop, Rock, Blues, Funk, Jewish, Classical or
   Holiday through all five consumers, so the mechanism is pinned for whatever
   genre pair is added next.

2. **The artwork change is confined to its intended categories.** A census over
   every real catalog record, rather than a check of the songs that were meant
   to change: the artwork resolves to an image for the seven Christmas songs
   and for nothing else, and the card identity of every other genre is
   byte-identical to the identity it had before the ``artwork`` argument
   existed.
"""

from __future__ import annotations

import pytest

import song_card_art as A
from song_artwork import (
    ARTWORK_CHRISTMAS,
    ARTWORK_HOLIDAY,
    ARTWORK_JEWISH,
    HOLIDAY_GENRE,
    artwork_world_for_song,
    genre_logo_data_uri,
    song_artwork_key,
)
from song_catalog.catalog import (
    build_libraries,
    build_search_blob,
    curated_song_records,
    format_pick_key,
    search_records,
    song_genres,
)
from songs.picker_session import compose_browse_results

from ._catalog_census import EXPECTED_RECORD_COUNT

# The songs that really do carry a secondary genre, and the artwork each
# wears. Nine as of 2026-12-17 (Santa Claus Is Comin' to Town and It's
# Beginning to Look a Lot Like Christmas added).
CHRISTMAS_TITLES = {
    "White Christmas",
    "Have Yourself a Merry Little Christmas",
    "The Christmas Song",
    "Let It Snow! Let It Snow! Let It Snow!",
    "Winter Wonderland",
    "Jingle Bell Rock",
    "Rockin' Around the Christmas Tree",
    "Santa Claus Is Comin' to Town",
    "It's Beginning to Look a Lot Like Christmas",
}

# Every genre the catalog offers, as the primary/secondary pairs below use them.
ALL_GENRES = ("Jazz", "Pop", "Rock", "Funk", "Blues", "Jewish", "Classical", HOLIDAY_GENRE)

# primary -> secondary, deliberately covering pairs the catalog does not have.
PAIRS = [
    ("Jazz", "Blues"),
    ("Blues", "Jazz"),
    ("Rock", "Pop"),
    ("Pop", "Rock"),
    ("Funk", "Jazz"),
    ("Classical", "Jewish"),
    ("Jewish", HOLIDAY_GENRE),
    (HOLIDAY_GENRE, "Classical"),
]


def _song(title, primary, secondary=None, artist="Test Artist"):
    """A record shaped like a catalog record, with no musical content."""
    ext: dict = {}
    if secondary:
        ext["additional_genres"] = [secondary]
    return {
        "title": title,
        "artist": artist,
        "genre": primary,
        "key": "C",
        "sections": {"A": ["C"]},
        "chart_versions": {},
        "extensions": ext,
    }


@pytest.fixture(scope="module")
def real_records():
    return curated_song_records()


# ---------------------------------------------------------------------------
# 1. Secondary membership works for any genre, not only Holiday
# ---------------------------------------------------------------------------


class TestSecondaryGenreIsGenreAgnostic:
    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_song_genres_reports_both_primary_first(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        assert song_genres(rec) == [primary, secondary]

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_the_single_genre_filter_finds_it_under_the_secondary(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        found = search_records([rec], "", genre=secondary)
        assert [r["title"] for r in found] == ["Probe"], (
            "selecting %s alone did not return a song whose secondary genre it is" % secondary
        )

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_the_multi_genre_filter_is_a_union_not_an_intersection(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        other = _song("Elsewhere", "Funk" if primary != "Funk" else "Pop")
        pool = [rec, other]
        for selection in ([primary], [secondary], [primary, secondary]):
            titles = [r["title"] for r in search_records(pool, "", genres=selection)]
            assert "Probe" in titles, "missing for selection %s" % selection

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_selecting_both_genres_returns_the_song_once(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        found = search_records([rec], "", genres=[primary, secondary])
        assert [r["title"] for r in found].count("Probe") == 1

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_browse_finds_it_under_either_genre(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        for genre in (primary, secondary):
            rows = compose_browse_results([rec], query="", genres=[genre])
            assert [r["title"] for r in rows] == ["Probe"], "browse missed %s" % genre

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_browse_lists_it_once_when_both_are_selected(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        rows = compose_browse_results([rec], query="", genres=[primary, secondary])
        assert [r["title"] for r in rows].count("Probe") == 1

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_both_indexes_hold_it_and_records_still_hold_one(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        library, picker, genres, records = build_libraries([rec])
        assert len(records) == 1, "a secondary genre must not create a second record"
        for genre in (primary, secondary):
            assert "Probe" in library[genre], "library missing under %s" % genre
            assert "Probe — Test Artist" in picker[genre], "picker missing under %s" % genre
        assert primary in genres and secondary in genres

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_it_keeps_exactly_one_pick_key_the_primary_one(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        library, picker, _genres, _records = build_libraries([rec])
        # The row is indexed under both, but the row's own genre - what the
        # pick key is built from - stays the primary one on both sides.
        assert picker[primary]["Probe — Test Artist"]["genre"] == primary
        assert picker[secondary]["Probe — Test Artist"]["genre"] == primary
        assert format_pick_key(
            picker[secondary]["Probe — Test Artist"]["genre"], "Probe — Test Artist"
        ) == format_pick_key(primary, "Probe — Test Artist")

    @pytest.mark.parametrize("primary,secondary", PAIRS)
    def test_free_text_search_matches_either_genre_word(self, primary, secondary):
        rec = _song("Probe", primary, secondary)
        blob = build_search_blob(rec)
        assert primary.lower() in blob.lower()
        assert secondary.lower() in blob.lower()

    @pytest.mark.parametrize("genre", ALL_GENRES)
    def test_a_song_with_no_secondary_is_found_under_its_genre_only(self, genre):
        rec = _song("Solo", genre)
        assert song_genres(rec) == [genre]
        for other in ALL_GENRES:
            rows = compose_browse_results([rec], query="", genres=[other])
            expected = ["Solo"] if other == genre else []
            assert [r["title"] for r in rows] == expected, (
                "a song with no secondary genre leaked into %s" % other
            )

    def test_three_genres_on_one_song_all_resolve(self):
        rec = _song("Triple", "Jazz")
        rec["extensions"]["additional_genres"] = ["Blues", HOLIDAY_GENRE]
        assert song_genres(rec) == ["Jazz", "Blues", HOLIDAY_GENRE]
        for genre in ("Jazz", "Blues", HOLIDAY_GENRE):
            assert [r["title"] for r in compose_browse_results(
                [rec], query="", genres=[genre])] == ["Triple"]
        rows = compose_browse_results(
            [rec], query="", genres=["Jazz", "Blues", HOLIDAY_GENRE])
        assert [r["title"] for r in rows].count("Triple") == 1

    def test_a_duplicated_secondary_genre_is_not_listed_twice(self):
        rec = _song("Dupe", "Jazz")
        rec["extensions"]["additional_genres"] = ["Jazz", "Blues", "Blues"]
        assert song_genres(rec) == ["Jazz", "Blues"]


# ---------------------------------------------------------------------------
# 2. The artwork change reaches the intended categories and nothing else
# ---------------------------------------------------------------------------


class TestArtworkScopeCensus:
    def test_only_the_christmas_songs_resolve_to_an_artwork_image(self, real_records):
        with_art = {
            r["title"] for r in real_records if artwork_world_for_song(r)
        }
        assert with_art == CHRISTMAS_TITLES

    def test_every_other_record_resolves_to_no_override_at_all(self, real_records):
        leaked = sorted(
            r["title"]
            for r in real_records
            if r["title"] not in CHRISTMAS_TITLES and song_artwork_key(r) != ""
        )
        assert leaked == [], "artwork leaked onto %s" % leaked

    def test_the_christmas_songs_resolve_to_christmas_not_generic_holiday(self, real_records):
        for r in real_records:
            if r["title"] in CHRISTMAS_TITLES:
                assert song_artwork_key(r) == ARTWORK_CHRISTMAS, r["title"]

    def test_no_real_record_wears_the_generic_holiday_artwork_yet(self, real_records):
        # Correct today: every Holiday song in the catalog is a Christmas song.
        # It is asserted so that adding a non-Christmas holiday song makes this
        # fail loudly rather than silently changing what Holiday looks like.
        assert [r["title"] for r in real_records
                if song_artwork_key(r) == ARTWORK_HOLIDAY] == []

    def test_no_real_record_is_pushed_into_the_jewish_artwork_by_holiday(self, real_records):
        # The Jewish-wins-over-Christmas rule only fires for a song in BOTH
        # genres, and there is none - Jewish songs keep their artwork through
        # their genre, exactly as before this change.
        assert [r["title"] for r in real_records
                if song_artwork_key(r) == ARTWORK_JEWISH] == []

    def test_jewish_songs_are_untouched_by_the_holiday_work(self, real_records):
        jewish = [r for r in real_records if "Jewish" in song_genres(r)]
        assert jewish, "no Jewish records found - the census would be vacuous"
        for r in jewish:
            assert song_artwork_key(r) == ""
            assert artwork_world_for_song(r) == ""
            assert HOLIDAY_GENRE not in song_genres(r), (
                "%s was moved into Holiday; the owner asked that it stay Jewish only"
                % r["title"]
            )

    @pytest.mark.parametrize("genre", [g for g in ALL_GENRES if g != HOLIDAY_GENRE])
    def test_a_catalog_card_without_artwork_is_identical_to_before(self, genre):
        # The `artwork` argument defaults to "", and with that default the
        # identity must be exactly what it was: same family, same style, same
        # art file, same CSS classes.
        plain = A.card_identity(A.CATALOG, genre.lower())
        explicit = A.card_identity(A.CATALOG, genre.lower(), artwork="")
        assert (plain.family, plain.style_id, plain.art, plain.classes) == (
            explicit.family, explicit.style_id, explicit.art, explicit.classes)
        assert plain.art == genre.lower(), (
            "%s no longer loads its own artwork" % genre)
        assert plain.family == genre.lower()

    def test_the_christmas_override_changes_the_art_but_not_the_badge(self):
        ident = A.card_identity(A.CATALOG, "jazz", artwork=ARTWORK_CHRISTMAS)
        assert ident.art == ARTWORK_CHRISTMAS, "Christmas artwork was not applied"
        assert ident.style_id == "jazz", "the Jazz badge must survive the artwork"
        assert ident.family == "holiday", "Holiday colours carry the Christmas art"

    @pytest.mark.parametrize("source", [A.CUSTOM, A.COMPOSITION])
    def test_custom_and_composition_cannot_pick_up_holiday_artwork(self, source):
        # Their style worlds exclude holiday on purpose, so a Custom song named
        # after a carol cannot wear the Christmas card.
        assert "holiday" not in A._STYLE_ART[source]
        ident = A.card_identity(source, "holiday")
        assert ident.art != ARTWORK_CHRISTMAS
        assert ident.art != "holiday"

    def test_only_holiday_has_a_genre_logo_image(self):
        assert genre_logo_data_uri(HOLIDAY_GENRE).startswith("data:image/")
        for genre in ALL_GENRES:
            if genre == HOLIDAY_GENRE:
                continue
            assert genre_logo_data_uri(genre) == "", (
                "%s unexpectedly grew a logo image" % genre)

    def test_the_record_count_is_unchanged_and_every_record_is_unique(self, real_records):
        assert len(real_records) == EXPECTED_RECORD_COUNT
        keys = [(r["title"], r["artist"]) for r in real_records]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        assert dupes == [], "duplicate song records: %s" % dupes
        assert len(set(keys)) == EXPECTED_RECORD_COUNT
