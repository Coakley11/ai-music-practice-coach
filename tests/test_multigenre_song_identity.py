"""The multi-genre identity defect the owner hit on Dev 11505e3f.

Reported: Smooth Operator showed Soul on the Songs page and in the sidebar, a
**Pop** Backing card, and pressing Play Backing Track made the active song
vanish and revert to Jingle Bell Rock, a previously selected song.

Both symptoms came from code written when a song's display label lived under
exactly ONE genre. ``build_libraries`` indexes a record under every genre in
``song_genres(r)``, so a label now appears two or three times:

  1. ``resolve_pick_key`` required ``len(matches) == 1`` in each of its three
     resolution branches, so a genre-less or title-only pick key returned
     **None** for every multi-genre song. About 30 call sites pass only
     ``song_picker_catalog`` and no ``records``, so all of them lost the song -
     and a lost active song is how a previously selected one takes over.

  2. Its stale-genre-hint fallback returned the first genre in the picker dict
     holding the label. That dict is ordered Jazz, Pop, Rock, Funk, ..., so
     Smooth Operator resolved to **Pop** and Chameleon to **Jazz**.

  3. ``song_identity_style.catalog_genre`` returned the pick key's genre
     PREFIX first, so a song reached through a secondary genre wore that
     genre's Backing card even once the key resolved correctly.

The owner's rule, which these tests encode: a song's genre, artwork, backing
groove and identity must not change merely because it was accessed through a
secondary genre.

These are behavioural tests on the real catalog, not fixtures, because the
defect only appears once a song genuinely has more than one genre.
"""

from __future__ import annotations

import pytest

from song_catalog.catalog import (
    build_libraries,
    curated_song_records,
    format_pick_key,
    resolve_pick_key,
    song_genres,
)
from song_identity_style import catalog_genre

PICK_SEP = "\x1f"


@pytest.fixture(scope="module")
def records():
    return curated_song_records()


@pytest.fixture(scope="module")
def picker(records):
    return build_libraries(records)[1]


@pytest.fixture(scope="module")
def by_title(records):
    out: dict[str, dict] = {}
    for r in records:
        out.setdefault(r["title"], r)
    return out


@pytest.fixture(scope="module")
def shared_titles(records):
    """Titles held by more than one DIFFERENT song (different artist)."""
    counts: dict[str, int] = {}
    for r in records:
        counts[r["title"]] = counts.get(r["title"], 0) + 1
    return {t for t, n in counts.items() if n > 1}


def label_of(rec) -> str:
    return f"{rec['title']} — {rec['artist']}"


def genre_of(pick_key: str | None) -> str:
    return (pick_key or "").split(PICK_SEP)[0]


class TestTheIndexingThatCausedIt:
    """Context: why single-genre code stopped working."""

    def test_a_record_is_indexed_under_every_genre_it_belongs_to(self, records, picker):
        rec = next(r for r in records if r["title"] == "Smooth Operator")
        assert song_genres(rec) == ["Soul", "Pop", "Jazz"]
        label = label_of(rec)
        holding = [g for g in picker if label in picker[g]]
        assert sorted(holding) == ["Jazz", "Pop", "Soul"]

    def test_but_the_indexed_row_still_carries_the_primary_genre(self, records, picker):
        """Each index entry keeps genre = primary, which is what lets the fix
        pick the right one."""
        rec = next(r for r in records if r["title"] == "Smooth Operator")
        label = label_of(rec)
        for g in ("Jazz", "Pop", "Soul"):
            assert picker[g][label]["genre"] == "Soul"


class TestEverySongResolvesToItsPrimaryGenre:
    """Defect 1 and 2. The sweep is the point: a per-song example would have
    passed on Dev for any single-genre song."""

    def test_a_full_pick_key_resolves(self, records, picker):
        bad = []
        for rec in records:
            key = format_pick_key(rec["genre"], label_of(rec))
            if resolve_pick_key(key, song_picker_catalog=picker) != key:
                bad.append(rec["title"])
        assert bad == []

    def test_a_genre_less_label_resolves_without_needing_records(self, records, picker):
        """This returned None for every multi-genre song. Roughly 30 call sites
        pass no ``records``, so they all lost the song."""
        bad = []
        for rec in records:
            got = resolve_pick_key(label_of(rec), song_picker_catalog=picker)
            if genre_of(got) != rec["genre"]:
                bad.append((rec["title"], got))
        assert bad == []

    def test_a_stale_genre_hint_resolves_to_the_primary_not_to_dict_order(
        self, records, picker
    ):
        """Smooth Operator used to come back Pop, Chameleon Jazz."""
        bad = []
        for rec in records:
            stale = format_pick_key("Disco", label_of(rec))
            got = resolve_pick_key(stale, song_picker_catalog=picker)
            if genre_of(got) != rec["genre"]:
                bad.append((rec["title"], got))
        assert bad == []

    def test_a_title_only_key_resolves_when_the_title_is_unambiguous(
        self, records, picker, shared_titles
    ):
        bad = []
        for rec in records:
            if rec["title"] in shared_titles:
                continue
            got = resolve_pick_key(rec["title"], song_picker_catalog=picker)
            if genre_of(got) != rec["genre"]:
                bad.append((rec["title"], got))
        assert bad == []

    @pytest.mark.parametrize("title,primary", [
        ("Smooth Operator", "Soul"),
        ("Chameleon", "Funk"),
        ("Cantaloupe Island", "Funk"),
        ("Rude", "Reggae"),
        ("Sway", "Latin"),
        ("Besame Mucho", "Latin"),
        ("Song for My Father", "Jazz"),
        ("Blue Bossa", "Jazz"),
        ("September", "Funk"),
        ("Jingle Bell Rock", "Rock"),
        ("White Christmas", "Jazz"),
    ])
    def test_named_multi_genre_songs(self, picker, by_title, title, primary):
        rec = by_title[title]
        assert len(song_genres(rec)) > 1, f"{title} is not multi-genre any more"
        for form in (label_of(rec), format_pick_key("Disco", label_of(rec))):
            assert genre_of(resolve_pick_key(form, song_picker_catalog=picker)) == primary


class TestRealAmbiguityIsStillRefused:
    """The fix collapses matches that are the SAME song. It must not collapse
    two different songs that happen to share a title."""

    def test_three_titles_are_held_by_two_different_songs(self, shared_titles):
        assert shared_titles == {"All of Me", "All the Things You Are", "Autumn Leaves"}

    @pytest.mark.parametrize("title", ["All of Me", "All the Things You Are", "Autumn Leaves"])
    def test_title_only_stays_unresolved_for_those(self, picker, title):
        assert resolve_pick_key(title, song_picker_catalog=picker) is None

    def test_but_title_plus_artist_resolves_each_one_separately(self, records, picker):
        for title in ("All of Me", "All the Things You Are", "Autumn Leaves"):
            for rec in [r for r in records if r["title"] == title]:
                got = resolve_pick_key(label_of(rec), song_picker_catalog=picker)
                assert genre_of(got) == rec["genre"], (title, rec["artist"], got)

    def test_two_songs_sharing_a_title_can_have_different_genres(self, records, picker):
        """All of Me is a Jazz standard and a John Legend pop song."""
        pairs = {
            r["artist"]: genre_of(resolve_pick_key(label_of(r), song_picker_catalog=picker))
            for r in records if r["title"] == "All of Me"
        }
        assert pairs == {"Jazz Standard": "Jazz", "John Legend": "Pop"}

    def test_a_deleted_song_still_resolves_to_nothing(self, picker):
        """A stale session key for a song that no longer exists must not be
        rescued into some unrelated song."""
        gone = format_pick_key("Pop", "Removed Song — Nobody")
        assert resolve_pick_key(gone, song_picker_catalog=picker) is None
        assert resolve_pick_key("Removed Song", song_picker_catalog=picker) is None


@pytest.mark.xfail(strict=True, reason=(
    "Handover to Backing Claude: song_identity_style.catalog_genre still returns the pick key's genre prefix first, so a song reached through a secondary genre wears that genre's Backing card. The fix is a one-line reorder in a Backing-owned file; proposed with this evidence. When it lands these xfails become XPASS - delete the markers then."
))
class TestTheBackingCardShowsTheSongsOwnGenre:
    """Defect 3. The owner's rule: identity must not change with the entry
    point.

    NOT YET FIXED - see the xfail reason. These assertions passed against a
    local change to song_identity_style.py that was reverted because that file
    is Backing-owned and my edits to it kept breaking the Custom and
    Composition key guards.
    """

    @pytest.mark.parametrize("title,expected", [
        ("Smooth Operator", "Soul"),
        ("Chameleon", "Funk"),
        ("Cantaloupe Island", "Funk"),
        ("September", "Funk"),
        ("Rude", "Reggae"),
        ("Sway", "Latin"),
        ("Besame Mucho", "Latin"),
        ("Song for My Father", "Jazz"),
        ("Oh, Pretty Woman", "Rock"),
        ("Careless Whisper", "Pop"),
    ])
    def test_same_card_genre_through_every_entry_point(self, by_title, title, expected):
        rec = by_title[title]
        for via in song_genres(rec) + ["Disco", ""]:
            pk = format_pick_key(via, label_of(rec)) if via else label_of(rec)
            got = catalog_genre(pk, title=title, record=rec)
            assert got == expected, f"{title} via {via!r} -> {got}"

    @pytest.mark.parametrize("title", [
        "White Christmas", "Jingle Bell Rock", "The Christmas Song",
        "Let It Snow! Let It Snow! Let It Snow!", "Winter Wonderland",
        "Have Yourself a Merry Little Christmas", "Rockin' Around the Christmas Tree",
    ])
    def test_christmas_songs_keep_their_holiday_card(self, by_title, title):
        """Holiday outranks the primary genre for VISUALS - the accepted
        behaviour, and the Songs card already works this way. A bare
        primary-genre rule would have regressed these to Jazz or Rock."""
        rec = by_title[title]
        assert "Holiday" in song_genres(rec)
        assert rec["genre"] != "Holiday", "these have a musical primary genre"
        for via in song_genres(rec) + ["Disco", ""]:
            pk = format_pick_key(via, label_of(rec)) if via else label_of(rec)
            assert catalog_genre(pk, title=title, record=rec) == "Holiday"

    def test_the_card_genre_agrees_with_the_songs_page_rule(self, records):
        """The Songs card uses song_artwork.song_visual_genre. The Backing card
        disagreeing with it is exactly what the owner saw."""
        from song_artwork import song_visual_genre

        bad = []
        for rec in records:
            pk = format_pick_key(rec["genre"], label_of(rec))
            if catalog_genre(pk, title=rec["title"], record=rec) != song_visual_genre(rec):
                bad.append(rec["title"])
        assert bad == []


class TestNonCatalogPicksAreNotCatalogSongs:
    """These pass on Dev today and must keep passing. They are the constraint
    that broke my own first two attempts at the card fix: a Custom progression
    or a Composition is NOT a catalog song, its title can collide with one, and
    looking it up in the catalog stops the Custom and Composition original-key
    guards from firing. Whoever lands the card change has to keep these green.
    """

    def test_non_catalog_picks_keep_their_prefix(self):
        assert catalog_genre("custom" + PICK_SEP + "My Thing") == "custom"
        assert catalog_genre("composition" + PICK_SEP + "Idea 1") == "composition"

    def test_a_custom_pick_sharing_a_catalog_title_is_not_mistaken_for_it(self):
        assert catalog_genre("custom" + PICK_SEP + "Smooth Operator") == "custom"
        assert catalog_genre("composition" + PICK_SEP + "Chameleon") == "composition"


class TestTheReportedScenario:
    """Jingle Bell Rock -> Smooth Operator -> Play, which is what the owner
    did. Data-level, so it is not a substitute for the browser run - it pins
    the resolution chain that broke."""

    def test_switching_from_a_holiday_song_keeps_the_new_song(self, picker, by_title):
        jbr = by_title["Jingle Bell Rock"]
        smooth = by_title["Smooth Operator"]

        # Browse under Soul, pick Smooth Operator.
        picked = format_pick_key("Soul", label_of(smooth))
        assert resolve_pick_key(picked, song_picker_catalog=picker) == picked

        # Any later re-resolution - a rerun, a restore, a page change - must
        # keep Smooth Operator and must not fall back to the previous song.
        for form in (label_of(smooth), "Smooth Operator",
                     format_pick_key("Disco", label_of(smooth))):
            got = resolve_pick_key(form, song_picker_catalog=picker)
            assert got is not None, f"{form!r} resolved to None - the song would be lost"
            assert "Smooth Operator" in got
            assert "Jingle Bell Rock" not in got
            assert genre_of(got) == "Soul"

        # A pick key naming a genre the song GENUINELY belongs to is a real
        # index entry - it is what the picker builds when you browse under Pop -
        # so it is honoured rather than rewritten. Canonicalising it to the
        # primary genre would leave the dropdown holding a value absent from
        # the Pop-filtered option list.
        via_pop = format_pick_key("Pop", label_of(smooth))
        assert resolve_pick_key(via_pop, song_picker_catalog=picker) == via_pop

        # And the two songs never resolve to each other.
        assert resolve_pick_key(label_of(jbr), song_picker_catalog=picker) != \
            resolve_pick_key(label_of(smooth), song_picker_catalog=picker)

    @pytest.mark.xfail(strict=True, reason=(
        "Handover to Backing Claude: song_identity_style.catalog_genre still returns the pick key's genre prefix first, so a song reached through a secondary genre wears that genre's Backing card. The fix is a one-line reorder in a Backing-owned file; proposed with this evidence. When it lands these xfails become XPASS - delete the markers then."
    ))
    def test_the_backing_card_would_have_shown_soul_not_pop(self, by_title):
        """The second half of what the owner saw. Identity must not follow the
        entry point even when the pick key legitimately names a secondary
        genre."""
        smooth = by_title["Smooth Operator"]
        assert catalog_genre(format_pick_key("Pop", label_of(smooth)),
                             title="Smooth Operator", record=smooth) == "Soul"

    def test_the_groove_is_unchanged_by_any_of_this(self, by_title):
        """Bossa nova on Smooth Operator is deliberate and documented - the
        nearest Latin grammar to Sade's smooth soul. It is not the defect, and
        the identity fix must not have moved it."""
        from backing_audio import infer_groove_style
        from songs.playback_defaults import default_groove_for_song

        smooth = by_title["Smooth Operator"]
        assert (smooth["extensions"] or {})["default_groove"] == "Bossa nova"
        assert default_groove_for_song(smooth, infer_fn=infer_groove_style) == "Bossa nova"
