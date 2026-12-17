"""Jazz & Pop Library showcase: subgenre grouping, card data, and the handoff to Songs.

Three things matter and are pinned separately:
1. The showcase is read-only data derived from the existing catalog - no new
   per-song field, no second identity for any song.
2. Browsing never activates a song. Only the handoff function does, and it
   is the exact function Song Selection itself uses.
3. compose_browse_results' new pin_first_pick_key is additive: every
   existing caller (which never passes it) sees byte-identical behavior.
"""

from __future__ import annotations

import unittest
from types import SimpleNamespace
from unittest import mock

from jazz_pop_library_ui import (
    SHOWCASE_GENRES,
    group_by_subgenre,
    harmonic_characteristics,
    open_showcase_song_in_songs,
    pick_key_for_showcase_record,
    practice_benefits,
    showcase_card,
    showcase_records,
    subgenre_for_record,
)
from song_catalog.catalog import curated_song_records, format_pick_key
from songs.picker_session import (
    SHOWCASE_PIN_PICK_KEY,
    WORKSPACE_GENRE_FILTERS_KEY,
    compose_browse_results,
)

RECORDS = list(curated_song_records())


class TestShowcaseIsReadOnlyCatalogData(unittest.TestCase):
    def test_genres_are_exactly_jazz_and_pop(self):
        self.assertEqual(SHOWCASE_GENRES, ("Jazz", "Pop"))

    def test_showcase_records_filters_by_primary_genre_only(self):
        jazz = showcase_records(RECORDS, "Jazz")
        pop = showcase_records(RECORDS, "Pop")
        self.assertTrue(jazz)
        self.assertTrue(pop)
        for rec in jazz:
            self.assertEqual(rec["genre"], "Jazz")
        for rec in pop:
            self.assertEqual(rec["genre"], "Pop")
        # No song can land in both - genre is one field, not a set.
        self.assertFalse({id(r) for r in jazz} & {id(r) for r in pop})

    def test_jobim_bossa_novas_group_under_bossa_nova(self):
        jazz = showcase_records(RECORDS, "Jazz")
        groups = group_by_subgenre(jazz)
        self.assertIn("Bossa Nova", groups)
        titles = {r["title"] for r in groups["Bossa Nova"]}
        self.assertIn("Song for My Father", titles)

    def test_fallback_subgenre_for_untagged_jazz_is_jazz_standards(self):
        rec = {"genre": "Jazz", "extensions": {"repertoire_tags": ["Essential Repertoire"]}}
        self.assertEqual(subgenre_for_record(rec), "Jazz Standards")

    def test_fallback_subgenre_for_untagged_pop_is_pop(self):
        rec = {"genre": "Pop", "extensions": {"repertoire_tags": []}}
        self.assertEqual(subgenre_for_record(rec), "Pop")

    def test_practice_benefit_tags_are_not_also_counted_as_harmonic_character(self):
        rec = {
            "genre": "Jazz",
            "extensions": {
                "repertoire_tags": ["Bossa Nova", "Saxophone Friendly", "Beginner Friendly"]
            },
        }
        self.assertEqual(harmonic_characteristics(rec), ["Bossa Nova"])
        self.assertEqual(
            set(practice_benefits(rec)), {"Saxophone Friendly", "Beginner Friendly"}
        )

    def test_card_pick_key_matches_the_canonical_format(self):
        rec = RECORDS[0]
        expected = format_pick_key(rec["genre"], f"{rec['title']} — {rec['artist']}")
        self.assertEqual(pick_key_for_showcase_record(rec), expected)

    def test_every_real_jazz_and_pop_record_produces_a_card_without_raising(self):
        for rec in showcase_records(RECORDS, "Jazz") + showcase_records(RECORDS, "Pop"):
            card = showcase_card(rec)
            self.assertEqual(card["title"], rec["title"])
            self.assertIn(card["genre"], ("Jazz", "Pop"))


class TestComposeBrowseResultsPinIsAdditive(unittest.TestCase):
    ROWS = [
        {"title": "Alpha", "artist": "A", "genre": "Jazz"},
        {"title": "Beta", "artist": "B", "genre": "Jazz"},
        {"title": "Gamma", "artist": "C", "genre": "Jazz"},
    ]

    def test_default_pin_is_a_no_op(self):
        plain = compose_browse_results(self.ROWS, genres=["Jazz"])
        pinned_empty = compose_browse_results(self.ROWS, genres=["Jazz"], pin_first_pick_key="")
        self.assertEqual(plain, pinned_empty)

    def test_pin_moves_the_named_row_first_without_dropping_or_duplicating(self):
        gamma_key = format_pick_key("Jazz", "Gamma — C")
        result = compose_browse_results(self.ROWS, genres=["Jazz"], pin_first_pick_key=gamma_key)
        self.assertEqual([r["title"] for r in result], ["Gamma", "Alpha", "Beta"])

    def test_pin_for_a_row_not_in_the_result_is_a_no_op(self):
        missing_key = format_pick_key("Jazz", "Nope — Nobody")
        plain = compose_browse_results(self.ROWS, genres=["Jazz"])
        pinned = compose_browse_results(self.ROWS, genres=["Jazz"], pin_first_pick_key=missing_key)
        self.assertEqual(plain, pinned)

    def test_pin_already_first_changes_nothing(self):
        alpha_key = format_pick_key("Jazz", "Alpha — A")
        result = compose_browse_results(self.ROWS, genres=["Jazz"], pin_first_pick_key=alpha_key)
        self.assertEqual([r["title"] for r in result], ["Alpha", "Beta", "Gamma"])


class TestBrowsingNeverActivatesASong(unittest.TestCase):
    def test_display_functions_take_no_session_state_and_cannot_activate_anything(self):
        """showcase_card/subgenre_for_record/grouping take a record and nothing
        else - there is no session_state parameter for them to write to, so
        rendering a whole page of cards cannot change the active song. Only
        open_showcase_song_in_songs (which DOES take st) can do that."""
        import inspect

        for fn in (showcase_card, subgenre_for_record, harmonic_characteristics,
                   practice_benefits, group_by_subgenre, showcase_records):
            params = inspect.signature(fn).parameters
            self.assertNotIn("st", params)
            self.assertNotIn("session_state", params)

        # And they genuinely run clean over the real catalog.
        rec = RECORDS[0]
        showcase_card(rec)
        group_by_subgenre(showcase_records(RECORDS, "Jazz"))


class TestOpenShowcaseSongInSongs(unittest.TestCase):
    def test_handoff_activates_sets_filter_and_pin_then_navigates(self):
        rec = {"title": "Song for My Father", "artist": "Horace Silver", "genre": "Jazz"}
        expected_key = format_pick_key("Jazz", "Song for My Father — Horace Silver")
        session = {}
        st_like = SimpleNamespace(session_state=session)

        with mock.patch(
            "songs.music_source.activate_catalog_song_for_backing"
        ) as fake_activate, mock.patch(
            "studio_nav_history.navigate_studio_page"
        ) as fake_navigate:
            open_showcase_song_in_songs(st_like, rec)

        fake_activate.assert_called_once()
        called_args, called_kwargs = fake_activate.call_args
        self.assertIs(called_args[0], st_like)
        self.assertEqual(called_args[1], expected_key)
        self.assertEqual(called_kwargs.get("reason"), "jazz_pop_library_showcase")

        self.assertEqual(session[WORKSPACE_GENRE_FILTERS_KEY], ["Jazz"])
        self.assertEqual(session[SHOWCASE_PIN_PICK_KEY], expected_key)

        fake_navigate.assert_called_once_with(session, "picker")


if __name__ == "__main__":
    unittest.main()
