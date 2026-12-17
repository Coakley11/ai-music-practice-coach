"""Holiday genre + Christmas artwork.

Three things are pinned here, and they are the three the product owner asked
for as SEPARATE properties:

1. **Catalog genre** - a song belongs to more than one genre without a second
   song record. A Christmas song is reachable under Holiday and under Jazz or
   Rock, and a filter that selects both still shows it once.
2. **Artwork** - decided by the song alone. Every artwork function takes a song
   record and nothing else, so no groove, tempo, practice key or instrument can
   make a Christmas song fall back to generic artwork.
3. **Backing groove** - untouched. Changing these songs' genres must not change
   a single note, and the groove assertions below fail if it ever does.

A fourth thing is pinned on purpose: a FUTURE Christmas song must need no new
code, only the Holiday genre on its record.
"""

from __future__ import annotations

import pathlib

import pytest

from song_artwork import (
    ARTWORK_CHRISTMAS,
    ARTWORK_HOLIDAY,
    HOLIDAY_GENRE,
    artwork_world_for_song,
    genre_logo_data_uri,
    song_artwork_key,
)
from song_catalog.catalog import (
    build_libraries,
    curated_song_records,
    format_pick_key,
    search_records,
    song_genres,
)

REPO = pathlib.Path(__file__).resolve().parent.parent

# The Christmas songs and the genre each one keeps beside Holiday. Nine as
# of 2026-12-17: the original seven plus the two backlogged Holiday
# additions (Santa Claus Is Comin' to Town, It's Beginning to Look a Lot
# Like Christmas).
CHRISTMAS: dict[str, str] = {
    "White Christmas": "Jazz",
    "Have Yourself a Merry Little Christmas": "Jazz",
    "The Christmas Song": "Jazz",
    "Let It Snow! Let It Snow! Let It Snow!": "Jazz",
    "Winter Wonderland": "Jazz",
    "Jingle Bell Rock": "Rock",
    "Rockin' Around the Christmas Tree": "Rock",
    "Santa Claus Is Comin' to Town": "Jazz",
    "It's Beginning to Look a Lot Like Christmas": "Jazz",
}

# Kenny G (5) and the pop ballads (3): Pop, and no Kenny G genre.
POP_SONGS = (
    "Forever in Love",
    "Songbird",
    "Silhouette",
    "The Moment",
    "The Wedding Song",
    "Endless Love",
    "Because You Loved Me",
    "If I Ain't Got You",
)

# The groove each of the fifteen plays. Re-genre-ing must not disturb these.
GROOVES = {
    "White Christmas": "Ballad",
    "Rockin' Around the Christmas Tree": "Rock groove",
    "Have Yourself a Merry Little Christmas": "Ballad",
    "The Christmas Song": "Ballad",
    "Let It Snow! Let It Snow! Let It Snow!": "Jazz swing",
    "Winter Wonderland": "Jazz swing",
    "Jingle Bell Rock": "Jazz swing",
    "Santa Claus Is Comin' to Town": "Jazz swing",
    "It's Beginning to Look a Lot Like Christmas": "Jazz swing",
    "Forever in Love": "Ballad",
    "Songbird": "Ballad",
    "Silhouette": "Ballad",
    "The Moment": "Ballad",
    "The Wedding Song": "Ballad",
    "Endless Love": "Ballad",
    "Because You Loved Me": "Ballad",
    "If I Ain't Got You": "Ballad",
}


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


@pytest.fixture(scope="module")
def by_title(records):
    out: dict[str, dict] = {}
    for r in records:
        out.setdefault(r["title"], r)
    return out


# ---------------------------------------------------------------------------
# 1. The genre is multi-valued, and it costs no extra song records
# ---------------------------------------------------------------------------

class TestMultiGenreWithoutDuplicateRecords:
    def test_one_record_per_song_and_artist(self, records):
        seen: dict[tuple[str, str], int] = {}
        for r in records:
            key = (r["title"], r["artist"])
            seen[key] = seen.get(key, 0) + 1
        dupes = {k: n for k, n in seen.items() if n != 1}
        assert not dupes, "duplicate song records: %s" % dupes

    @pytest.mark.parametrize("title,other", sorted(CHRISTMAS.items()))
    def test_christmas_songs_hold_two_genres(self, by_title, title, other):
        genres = song_genres(by_title[title])
        assert genres == [other, HOLIDAY_GENRE], (
            "%s should be %s + Holiday, got %s" % (title, other, genres)
        )

    @pytest.mark.parametrize("title", POP_SONGS)
    def test_kenny_g_and_the_ballads_are_pop(self, by_title, title):
        assert song_genres(by_title[title]) == ["Pop"], (
            "%s should be Pop only (there is no Kenny G genre)" % title
        )

    def test_holiday_is_an_offered_genre(self, records):
        _library, _picker, genres, _all = build_libraries(records)
        assert HOLIDAY_GENRE in genres
        # listed beside the other repertoire genres, not appended at the end
        assert genres.index(HOLIDAY_GENRE) < genres.index("Classical")

    def test_the_holiday_index_holds_exactly_the_seven(self, records):
        library, _picker, _genres, _all = build_libraries(records)
        assert set(library[HOLIDAY_GENRE]) == set(CHRISTMAS)

    def test_a_christmas_song_is_indexed_under_both_genres(self, records):
        library, picker, _genres, _all = build_libraries(records)
        assert "White Christmas" in library["Jazz"]
        assert "White Christmas" in library[HOLIDAY_GENRE]
        assert library["Jazz"]["White Christmas"] == library[HOLIDAY_GENRE]["White Christmas"]
        assert any("White Christmas" in label for label in picker[HOLIDAY_GENRE])


# ---------------------------------------------------------------------------
# 2. Filtering: OR, and each song once
# ---------------------------------------------------------------------------

class TestFiltering:
    def test_holiday_filter_returns_only_christmas_songs(self, records):
        rows = search_records(records, "", genres=[HOLIDAY_GENRE], limit=500)
        assert {r["title"] for r in rows} == set(CHRISTMAS)

    def test_a_song_in_two_selected_genres_appears_once(self, records):
        rows = search_records(records, "", genres=[HOLIDAY_GENRE, "Jazz"], limit=500)
        keys = [(r["title"], r["artist"]) for r in rows]
        assert len(keys) == len(set(keys)), "OR filter duplicated a song"
        assert keys.count(("White Christmas", "Bing Crosby")) == 1

    def test_or_really_is_a_union(self, records):
        jazz = {(r["title"], r["artist"]) for r in search_records(records, "", genres=["Jazz"], limit=500)}
        hol = {(r["title"], r["artist"]) for r in search_records(records, "", genres=[HOLIDAY_GENRE], limit=500)}
        both = {(r["title"], r["artist"]) for r in search_records(records, "", genres=["Jazz", HOLIDAY_GENRE], limit=500)}
        assert both == jazz | hol

    def test_no_christmas_song_appears_under_jewish(self, records):
        rows = search_records(records, "", genres=["Jewish"], limit=500)
        assert not (set(CHRISTMAS) & {r["title"] for r in rows})

    def test_jewish_repertoire_is_unchanged(self, records):
        """Nothing in this change may add or remove a Jewish song."""
        rows = {r["title"] for r in search_records(records, "", genres=["Jewish"], limit=500)}
        assert rows == {
            "Adon Olam",
            "Am Yisrael Chai",
            "Hava Nagila",
            "Hevenu Shalom Aleichem",
            "Hinei Ma Tov",
            "Oseh Shalom",
            "Shalom Aleichem",
            "Siman Tov U'Mazal Tov",
            "Yerushalayim Shel Zahav",
        }

    def test_one_song_keeps_one_pick_key(self, records):
        """The pick key encodes the PRIMARY genre, whichever filter found the song."""
        keys = [format_pick_key(r["genre"], f"{r['title']} — {r['artist']}") for r in records]
        assert len(keys) == len(set(keys))
        hol = search_records(records, "", genres=[HOLIDAY_GENRE], limit=500)
        for r in hol:
            key = format_pick_key(r["genre"], f"{r['title']} — {r['artist']}")
            assert key.startswith(CHRISTMAS[r["title"]]), (
                "%s pick key should still start with its primary genre: %r" % (r["title"], key)
            )

    def test_a_holiday_song_is_searchable_by_either_genre_word(self, records):
        for word in ("holiday", "jazz"):
            hits = {r["title"] for r in search_records(records, "white christmas " + word, limit=50)}
            assert "White Christmas" in hits, "not found by %r" % word


# ---------------------------------------------------------------------------
# 3. Artwork is a property of the song
# ---------------------------------------------------------------------------

class TestArtwork:
    @pytest.mark.parametrize("title", sorted(CHRISTMAS))
    def test_every_christmas_song_gets_the_christmas_artwork(self, by_title, title):
        rec = by_title[title]
        assert song_artwork_key(rec) == ARTWORK_CHRISTMAS
        assert artwork_world_for_song(rec) == "christmas"

    @pytest.mark.parametrize("title", POP_SONGS)
    def test_the_pop_songs_keep_generic_artwork(self, by_title, title):
        assert artwork_world_for_song(by_title[title]) == ""

    def test_jewish_songs_keep_their_own_artwork(self, by_title):
        """A Jewish song must not be given the Christmas artwork."""
        rec = by_title["Shalom Aleichem"]
        assert song_artwork_key(rec) != ARTWORK_CHRISTMAS
        assert artwork_world_for_song(rec) == "", "Jewish songs keep the jewish world"

    def test_a_jewish_holiday_song_would_stay_jewish(self):
        """Pins the rule for when a Jewish holiday song is added: both genres,
        Jewish artwork. Jewish outranks Holiday."""
        rec = {
            "title": "Maoz Tzur",
            "artist": "Traditional",
            "genre": "Jewish",
            "extensions": {"additional_genres": [HOLIDAY_GENRE]},
        }
        assert song_genres(rec) == ["Jewish", HOLIDAY_GENRE]
        assert song_artwork_key(rec) == "jewish"
        assert artwork_world_for_song(rec) == "", "it keeps the jewish artwork world"

    @pytest.mark.parametrize(
        "title,tags",
        [
            ("Silver Bells", ["Christmas"]),        # named by its repertoire tag
            ("A Christmas Lullaby", []),            # named by its title
        ],
    )
    def test_a_future_christmas_song_needs_no_code_change(self, title, tags):
        """Data-driven: a Christmas tag or a Christmas title is enough."""
        rec = {
            "title": title,
            "artist": "Anybody",
            "genre": "Jazz",
            "extensions": {"additional_genres": [HOLIDAY_GENRE], "repertoire_tags": tags},
        }
        assert song_artwork_key(rec) == ARTWORK_CHRISTMAS
        assert artwork_world_for_song(rec) == "christmas"

    @pytest.mark.parametrize("title,tags", [
        ("Auld Lang Syne", ["Holiday", "New Year"]),
        ("Over the River and Through the Wood", ["Holiday", "Thanksgiving"]),
    ])
    def test_a_holiday_song_that_is_not_christmas_gets_no_christmas_artwork(self, title, tags):
        """Being in Holiday must never imply Christmas imagery."""
        rec = {
            "title": title,
            "artist": "Traditional",
            "genre": "Pop",
            "extensions": {"additional_genres": [HOLIDAY_GENRE], "repertoire_tags": tags},
        }
        assert song_artwork_key(rec) == ARTWORK_HOLIDAY
        assert artwork_world_for_song(rec) == "holiday"

    def test_an_explicit_override_wins(self):
        rec = {
            "title": "Something Else",
            "genre": "Jazz",
            "extensions": {"additional_genres": [HOLIDAY_GENRE], "artwork": "jewish"},
        }
        assert song_artwork_key(rec) == "jewish"

    def test_a_thin_backing_row_still_resolves(self, by_title):
        """The Backing card may hold only title/artist/genre, with no extensions."""
        rec = by_title["White Christmas"]
        thin = {"title": rec["title"], "artist": rec["artist"], "genre": rec["genre"]}
        assert artwork_world_for_song(thin, title=thin["title"]) == "christmas"

    def test_a_pick_key_alone_still_resolves(self, by_title):
        rec = by_title["The Christmas Song"]
        pk = format_pick_key(rec["genre"], f"{rec['title']} — {rec['artist']}")
        assert artwork_world_for_song(None, pick_key=pk) == "christmas"

    @pytest.mark.parametrize(
        "field,value",
        [
            ("default_groove", "Bossa nova"),
            ("default_bpm", 200),
            ("time_signature", "3/4"),
        ],
    )
    def test_groove_tempo_and_meter_cannot_change_the_artwork(self, by_title, field, value):
        """The owner's requirement, as an executable check."""
        rec = dict(by_title["White Christmas"])
        rec["extensions"] = dict(rec["extensions"] or {})
        rec["extensions"][field] = value
        assert artwork_world_for_song(rec) == "christmas"

    def test_practice_key_cannot_change_the_artwork(self, by_title):
        rec = dict(by_title["Winter Wonderland"])
        for key in ("C", "F#", "Eb", "B"):
            rec["key"] = key
            assert artwork_world_for_song(rec) == "christmas"

    def test_a_full_record_never_costs_a_catalog_lookup(self, by_title, monkeypatch):
        """Performance guard: this runs on every card render. A record that
        carries ``extensions`` is authoritative and must be answered from it."""
        import song_identity_style as sis

        calls = []
        real = sis._catalog_row
        monkeypatch.setattr(sis, "_catalog_row", lambda t: (calls.append(t), real(t))[1])

        for title in ("Autumn Leaves", "White Christmas", "Shalom Aleichem", "Songbird"):
            artwork_world_for_song(by_title[title])
        assert calls == [], "a full record triggered %d catalog lookups" % len(calls)

        # a thin row is allowed exactly one
        artwork_world_for_song({"title": "White Christmas", "genre": "Jazz"}, title="White Christmas")
        assert len(calls) == 1

    def test_the_artwork_functions_take_no_session(self):
        """Structural guarantee: artwork cannot read the session, so no session
        value - instrument included - can reach it."""
        import inspect

        for fn in (song_artwork_key, artwork_world_for_song):
            params = set(inspect.signature(fn).parameters)
            assert not params & {"session", "session_state", "st", "instrument", "groove"}, (
                "%s must not accept session state" % fn.__name__
            )


# ---------------------------------------------------------------------------
# 4. The assets, and the card frame they have to fit
# ---------------------------------------------------------------------------

class TestAssets:
    @pytest.mark.parametrize("name", ["holiday.svg", "christmas.svg"])
    def test_the_artwork_exists(self, name):
        assert (REPO / "static" / "song_art" / name).is_file()

    def test_it_uses_the_same_frame_as_the_other_artwork(self):
        """song_card_art crops one file into several views, so the canvas must match."""
        svg = (REPO / "static" / "song_art" / "holiday.svg").read_text(encoding="utf-8")
        jewish = (REPO / "static" / "song_art" / "jewish.svg").read_text(encoding="utf-8")
        christmas = (REPO / "static" / "song_art" / "christmas.svg").read_text(encoding="utf-8")
        for token in ('viewBox="0 0 1600 1800"', 'preserveAspectRatio="xMaxYMin slice"'):
            assert token in jewish, "the reference artwork changed: %r" % token
            assert token in svg, "holiday.svg must use %r" % token
            assert token in christmas, "christmas.svg must use %r" % token

    def test_the_genre_logo_loads(self):
        uri = genre_logo_data_uri(HOLIDAY_GENRE)
        assert uri.startswith("data:image/png;base64,")

    def test_other_genres_have_no_logo_image(self):
        for genre in ("Jazz", "Rock", "Pop", "Jewish"):
            assert genre_logo_data_uri(genre) == ""

    def test_the_runtime_assets_stay_small(self):
        """Performance guard. The supplied originals are ~2 MB each and a data
        URI inflates by 4/3; shipping them whole would repeat the 2.1 MB
        markdown re-parse that caused the phone playback delay."""
        budget = {
            pathlib.Path("static/song_art/christmas.svg"): 260_000,
            pathlib.Path("static/song_art/holiday.svg"): 90_000,
            pathlib.Path("static/artwork/holiday_logo_64.png"): 20_000,
            pathlib.Path("static/artwork/christmas_songs_320.jpg"): 60_000,
        }
        for rel, limit in budget.items():
            size = (REPO / rel).stat().st_size
            assert size <= limit, "%s is %d bytes, over its %d budget" % (rel, size, limit)


# ---------------------------------------------------------------------------
# 5. The card system
# ---------------------------------------------------------------------------

class TestCardIdentity:
    def test_artwork_overrides_the_art_but_not_the_genre_badge(self):
        from song_card_art import card_identity

        ident = card_identity("Catalog", "Jazz", artwork="christmas")
        assert ident.art == "christmas", "the Christmas artwork is loaded"
        assert ident.family == "holiday", "and the card wears the Holiday colours"
        assert ident.style_id == "jazz", "while the song is still a Jazz song"
        assert ident.style_name == "Jazz"
        assert ident.classes == "g-holiday st-jazz"

    def test_without_an_override_nothing_moves(self):
        from song_card_art import card_identity

        for style in ("Jazz", "Rock", "Pop", "Jewish", "Classical"):
            plain = card_identity("Catalog", style)
            assert plain.art == plain.family == style.lower()

    def test_the_holiday_card_has_colours_of_its_own(self):
        from song_card_art import _family_vars

        assert "--accent" in _family_vars("holiday")

    def test_the_phone_crop_keeps_the_instrument_in_view(self):
        from song_card_art import _PHONE_VIEW

        for world in ("holiday", "christmas"):
            assert world in _PHONE_VIEW, "a narrow card needs its own crop: %s" % world

    def test_custom_and_composition_have_no_holiday_world(self):
        """There is no custom_holiday.svg, so Holiday must not leak into the
        Custom / Composition style worlds and ask for a file that is missing."""
        from song_card_art import _STYLE_ART, CUSTOM, COMPOSITION

        for source in (CUSTOM, COMPOSITION):
            assert "holiday" not in _STYLE_ART[source]

    def test_every_style_world_artwork_file_exists(self):
        from song_card_art import _STYLE_ART, CUSTOM, COMPOSITION, GENRES

        for genre in GENRES:
            assert (REPO / "static" / "song_art" / f"{genre}.svg").is_file(), genre
        for source in (CUSTOM, COMPOSITION):
            for genre in _STYLE_ART[source]:
                assert (REPO / "static" / "song_art" / f"{source}_{genre}.svg").is_file()


# ---------------------------------------------------------------------------
# 6. The music is untouched
# ---------------------------------------------------------------------------

class TestNoMusicalChange:
    @pytest.mark.parametrize("title,groove", sorted(GROOVES.items()))
    def test_the_groove_is_unchanged(self, by_title, title, groove):
        assert (by_title[title].get("extensions") or {}).get("default_groove") == groove

    @pytest.mark.parametrize("title", sorted(GROOVES))
    def test_the_declared_groove_still_wins_over_the_genre(self, by_title, title):
        """Why re-genre-ing these songs was safe: playback_defaults returns the
        song's own declared groove before it ever consults the genre.

        ``infer_fn`` returns a sentinel that must never surface: if it ever does,
        the genre has started deciding the groove and this change is no longer
        musically neutral.
        """
        from songs.playback_defaults import default_groove_for_song

        def _never(*_a, **_k):
            return "SENTINEL-genre-decided-the-groove"

        row = dict(by_title[title])
        assert default_groove_for_song(row, infer_fn=_never) == GROOVES[title]
        # and it still wins when the genre is swapped for a contrary one
        for genre in ("Funk", "Pop", "Rock", "Jazz", HOLIDAY_GENRE):
            row["genre"] = genre
            assert default_groove_for_song(row, infer_fn=_never) == GROOVES[title]


# ---------------------------------------------------------------------------
# 7. The Browse list - the defect the browser caught
# ---------------------------------------------------------------------------

class TestBrowseResultsSeeEveryGenre:
    """``compose_browse_results`` matched ``row["genre"]`` only.

    Every genre that is ever a song's PRIMARY genre still worked, so Jazz, Pop,
    Rock and Jewish all looked fine and the unit tests passed. Holiday is only
    ever a SECONDARY membership, so tapping it returned "No songs match" in the
    browser while the data layer said seven. Nothing short of driving the page
    - or this test - would have found it.
    """

    def _browse(self, records, genre):
        from songs.picker_session import compose_browse_results

        return compose_browse_results(records, query="", genres=[genre])

    def test_holiday_returns_the_seven(self, records):
        rows = self._browse(records, HOLIDAY_GENRE)
        assert {r["title"] for r in rows} == set(CHRISTMAS)

    @pytest.mark.parametrize(
        "genre,at_least", [("Jazz", 30), ("Pop", 50), ("Rock", 20), ("Jewish", 9)]
    )
    def test_the_primary_genres_are_unaffected(self, records, genre, at_least):
        assert len(self._browse(records, genre)) >= at_least

    def test_a_christmas_song_is_browsable_under_both_its_genres(self, records):
        for genre in ("Jazz", HOLIDAY_GENRE):
            titles = {r["title"] for r in self._browse(records, genre)}
            assert "White Christmas" in titles, "missing under %s" % genre

    def test_selecting_both_genres_still_lists_it_once(self, records):
        from songs.picker_session import compose_browse_results

        rows = compose_browse_results(records, query="", genres=["Jazz", HOLIDAY_GENRE])
        keys = [(r["title"], r["artist"]) for r in rows]
        assert keys.count(("White Christmas", "Bing Crosby")) == 1
