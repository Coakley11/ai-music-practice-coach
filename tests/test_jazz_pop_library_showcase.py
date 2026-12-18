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
    ACTIVE_GENRE_KEY,
    HOME_GENRE_REQUEST_KEY,
    SELECTED_PICK_KEY,
    SHOWCASE_ACTIVE_KEY,
    SHOWCASE_GENRES,
    apply_home_genre_request,
    card_thumbnail_src,
    card_visual_identity,
    difficulty_badge,
    genre_logo,
    group_by_subgenre,
    harmonic_characteristics,
    header_page_id,
    is_selected,
    musical_description,
    open_showcase_song_in_songs,
    pick_key_for_showcase_record,
    practice_benefits,
    practice_levels,
    resolve_active_genre_for_header,
    resolve_showcase_visibility,
    return_to_songs_from_showcase,
    selected_pick_key,
    showcase_card,
    showcase_records,
    subgenre_accent,
    subgenre_for_record,
    toggle_card_selection,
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
        """"Bossa Nova" is a style label (and already the shelf heading), not a
        harmonic fact - only a real theory term like "Minor Key" belongs here."""
        rec = {
            "genre": "Jazz",
            "extensions": {
                "repertoire_tags": ["Bossa Nova", "Minor Key", "Saxophone Friendly", "Beginner Friendly"]
            },
        }
        self.assertEqual(harmonic_characteristics(rec), ["Minor Key"])
        self.assertEqual(
            set(practice_benefits(rec)), {"Saxophone Friendly", "Beginner Friendly"}
        )

    def test_a_style_label_or_artist_name_tag_is_not_a_harmonic_characteristic(self):
        """The catalog tags several songs with an occasion, era, franchise or
        the artist's/composer's own name - none of that is a harmonic fact."""
        rec = {
            "genre": "Pop",
            "extensions": {
                "repertoire_tags": ["Wedding Song", "Love Song", "Piano Ballad", "John Mayer"]
            },
        }
        self.assertEqual(harmonic_characteristics(rec), [])

    def test_card_pick_key_matches_the_canonical_format(self):
        rec = RECORDS[0]
        expected = format_pick_key(rec["genre"], f"{rec['title']} — {rec['artist']}")
        self.assertEqual(pick_key_for_showcase_record(rec), expected)

    def test_every_real_jazz_and_pop_record_produces_a_card_without_raising(self):
        for rec in showcase_records(RECORDS, "Jazz") + showcase_records(RECORDS, "Pop"):
            card = showcase_card(rec)
            self.assertEqual(card["title"], rec["title"])
            self.assertIn(card["genre"], ("Jazz", "Pop"))


class TestVisualIterationFields(unittest.TestCase):
    """The second showcase iteration: artwork identity, subgenre colour,
    a derived description and an honestly-sourced (never guessed) difficulty
    badge - all still pure functions of the record alone."""

    def test_every_subgenre_has_an_accent_and_it_is_a_hex_colour(self):
        for genre in SHOWCASE_GENRES:
            for rec in showcase_records(RECORDS, genre):
                accent = subgenre_accent(subgenre_for_record(rec))
                self.assertTrue(accent.startswith("#"))

    def test_unknown_subgenre_still_gets_a_usable_accent(self):
        self.assertTrue(subgenre_accent("Nonsense Subgenre").startswith("#"))

    def test_difficulty_badge_only_fires_on_an_explicit_catalog_tag(self):
        advanced = {"extensions": {"repertoire_tags": ["Advanced Harmony"]}}
        beginner = {"extensions": {"repertoire_tags": ["Beginner Friendly"]}}
        neither = {"extensions": {"repertoire_tags": ["Bossa Nova", "Saxophone Friendly"]}}
        self.assertEqual(difficulty_badge(advanced), "Advanced Harmony")
        self.assertEqual(difficulty_badge(beginner), "Beginner Friendly")
        self.assertEqual(difficulty_badge(neither), "")

    def test_difficulty_is_never_guessed_from_chord_count(self):
        """Autumn Leaves has nine distinct chord roots but is not hard to play -
        no formula here is trusted to grade it, only the catalog's own tag."""
        autumn_leaves = next(r for r in RECORDS if r["title"] == "Autumn Leaves")
        self.assertEqual(difficulty_badge(autumn_leaves), "")

    def test_practice_levels_reads_full_form_levels_in_fixed_order(self):
        rec = {"extensions": {"full_form_levels": ["Advanced", "Beginner"]}}
        self.assertEqual(practice_levels(rec), ["Beginner", "Advanced"])

    def test_practice_levels_empty_when_unset(self):
        self.assertEqual(practice_levels({"extensions": {}}), [])

    def test_description_is_derived_not_hand_authored(self):
        """Changing the record's own fields changes the description - there is
        no second copy of a song's identity sitting in a hand-written string."""
        rec = {
            "genre": "Jazz",
            "artist": "Nobody",
            "composer": "Somebody Else",
            "key": "C",
            "extensions": {"default_groove": "Jazz swing"},
        }
        desc = musical_description(rec)
        self.assertIn("Somebody Else", desc)
        self.assertIn("C", desc)
        self.assertIn("jazz swing", desc.lower())

    def test_description_never_credits_the_artist_as_a_separate_composer(self):
        rec = {"genre": "Pop", "artist": "Same Person", "composer": "Same Person", "key": "G"}
        desc = musical_description(rec)
        self.assertNotIn("written by", desc)

    def test_every_real_record_gets_a_nonempty_description(self):
        for genre in SHOWCASE_GENRES:
            for rec in showcase_records(RECORDS, genre):
                self.assertTrue(musical_description(rec).strip())

    def test_christmas_songs_get_the_christmas_artwork_identity_here_too(self):
        """The showcase must wear the same Holiday artwork Songs and Backing
        already show for these songs - one artwork decision, not a second one."""
        for title in ("Santa Claus Is Comin' to Town", "It's Beginning to Look a Lot Like Christmas"):
            rec = next(r for r in RECORDS if r["title"] == title)
            identity = card_visual_identity(rec)
            self.assertEqual(identity.art, "christmas")
            self.assertIn("christmas.svg", card_thumbnail_src(identity))

    def test_a_plain_jazz_song_without_special_artwork_keeps_its_genre_world(self):
        rec = next(r for r in RECORDS if r["title"] == "Autumn Leaves")
        identity = card_visual_identity(rec)
        self.assertEqual(identity.art, "jazz")

    def test_identity_and_thumbnail_functions_take_no_session_state(self):
        import inspect

        for fn in (card_visual_identity, card_thumbnail_src, difficulty_badge, practice_levels, musical_description):
            params = inspect.signature(fn).parameters
            self.assertNotIn("st", params)
            self.assertNotIn("session_state", params)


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

    def test_handoff_adds_its_genre_without_dropping_genres_already_selected(self):
        """A musician who already had Reggae ticked, then opens a Jazz song from
        the showcase, must land with BOTH Reggae and Jazz selected - never a
        replace that silently drops Reggae."""
        rec = {"title": "Song for My Father", "artist": "Horace Silver", "genre": "Jazz"}
        session = {WORKSPACE_GENRE_FILTERS_KEY: ["Reggae"]}
        st_like = SimpleNamespace(session_state=session)

        with mock.patch("songs.music_source.activate_catalog_song_for_backing"), mock.patch(
            "studio_nav_history.navigate_studio_page"
        ):
            open_showcase_song_in_songs(st_like, rec)

        self.assertEqual(set(session[WORKSPACE_GENRE_FILTERS_KEY]), {"Reggae", "Jazz"})


class TestHomeGenreRequest(unittest.TestCase):
    def test_a_pending_request_preselects_that_genre_and_is_consumed_once(self):
        session = {HOME_GENRE_REQUEST_KEY: "Pop"}
        apply_home_genre_request(session)
        self.assertEqual(session[ACTIVE_GENRE_KEY], "Pop")
        self.assertNotIn(HOME_GENRE_REQUEST_KEY, session)

    def test_an_unrecognised_request_is_ignored(self):
        session = {HOME_GENRE_REQUEST_KEY: "Reggae"}
        apply_home_genre_request(session)
        self.assertNotIn(ACTIVE_GENRE_KEY, session)

    def test_no_request_leaves_any_existing_active_genre_untouched(self):
        session = {ACTIVE_GENRE_KEY: "Pop"}
        apply_home_genre_request(session)
        self.assertEqual(session[ACTIVE_GENRE_KEY], "Pop")


class TestCardSelectionIsNotActivation(unittest.TestCase):
    def test_selecting_a_card_only_records_its_pick_key(self):
        session = {}
        toggle_card_selection(session, "Jazz::Blue Bossa")
        self.assertEqual(selected_pick_key(session), "Jazz::Blue Bossa")
        self.assertTrue(is_selected(session, "Jazz::Blue Bossa"))

    def test_selecting_the_same_card_again_deselects_it(self):
        session = {}
        toggle_card_selection(session, "Jazz::Blue Bossa")
        toggle_card_selection(session, "Jazz::Blue Bossa")
        self.assertEqual(selected_pick_key(session), "")

    def test_selecting_a_different_card_replaces_the_selection(self):
        session = {}
        toggle_card_selection(session, "Jazz::Blue Bossa")
        toggle_card_selection(session, "Pop::Perfect")
        self.assertEqual(selected_pick_key(session), "Pop::Perfect")

    def test_toggle_card_selection_takes_no_st_parameter(self):
        """Selecting/deselecting a card is pure session-state bookkeeping - it
        cannot itself call activate_catalog_song_for_backing."""
        import inspect

        self.assertNotIn("st", inspect.signature(toggle_card_selection).parameters)


class TestReturnToSongsFromShowcase(unittest.TestCase):
    def test_with_a_selection_it_activates_merges_pins_and_clears_selection(self):
        rec = next(r for r in RECORDS if r["title"] == "Autumn Leaves")
        pick_key = pick_key_for_showcase_record(rec)
        session = {SELECTED_PICK_KEY: pick_key, WORKSPACE_GENRE_FILTERS_KEY: ["Reggae"]}
        st_like = SimpleNamespace(session_state=session)

        with mock.patch("songs.music_source.activate_catalog_song_for_backing") as fake_activate, \
                mock.patch("studio_nav_history.navigate_studio_page") as fake_navigate:
            return_to_songs_from_showcase(st_like, session, "Jazz")

        fake_activate.assert_called_once()
        self.assertEqual(set(session[WORKSPACE_GENRE_FILTERS_KEY]), {"Reggae", "Jazz"})
        self.assertEqual(session[SHOWCASE_PIN_PICK_KEY], pick_key)
        self.assertEqual(session[SELECTED_PICK_KEY], "")
        fake_navigate.assert_called_once_with(session, "picker")

    def test_with_no_selection_it_never_activates_only_merges_the_genre(self):
        """A musician who browses a showcase and leaves without selecting a
        song keeps whatever song - catalog, Custom or Composition - was
        already active; this is the mechanism that guarantees it, because it
        never calls activate_catalog_song_for_backing at all."""
        session = {WORKSPACE_GENRE_FILTERS_KEY: ["Reggae"], "selected_song": {"title": "My Custom Tune"}}
        st_like = SimpleNamespace(session_state=session)

        with mock.patch("songs.music_source.activate_catalog_song_for_backing") as fake_activate, \
                mock.patch("studio_nav_history.navigate_studio_page") as fake_navigate:
            return_to_songs_from_showcase(st_like, session, "Pop")

        fake_activate.assert_not_called()
        self.assertEqual(set(session[WORKSPACE_GENRE_FILTERS_KEY]), {"Reggae", "Pop"})
        self.assertEqual(session["selected_song"], {"title": "My Custom Tune"})
        fake_navigate.assert_called_once_with(session, "picker")

    def test_with_no_selection_and_no_prior_filters_only_this_genre_is_set(self):
        session = {}
        st_like = SimpleNamespace(session_state=session)
        with mock.patch("songs.music_source.activate_catalog_song_for_backing"), \
                mock.patch("studio_nav_history.navigate_studio_page"):
            return_to_songs_from_showcase(st_like, session, "Jazz")
        self.assertEqual(session[WORKSPACE_GENRE_FILTERS_KEY], ["Jazz"])


class TestDynamicHeaderMatchesTheActiveGenre(unittest.TestCase):
    """The decorative header (icon, script word, kicker) must follow whichever
    library is selected - reusing the app's own existing genre logos, never a
    new icon design."""

    def test_jazz_gets_the_existing_saxophone_logo(self):
        self.assertEqual(genre_logo("Jazz"), "\U0001F3B7")  # saxophone

    def test_pop_gets_the_existing_microphone_logo(self):
        self.assertEqual(genre_logo("Pop"), "\U0001F3A4")  # microphone

    def test_header_page_id_is_distinct_per_genre(self):
        self.assertEqual(header_page_id("Jazz"), "jazz_pop_library_jazz")
        self.assertEqual(header_page_id("Pop"), "jazz_pop_library_pop")

    def test_an_unrecognised_genre_falls_back_to_the_plain_page_id(self):
        self.assertEqual(header_page_id("Reggae"), "jazz_pop_library")

    def test_a_pending_home_request_resolves_the_header_to_that_genre(self):
        session = {HOME_GENRE_REQUEST_KEY: "Pop"}
        self.assertEqual(resolve_active_genre_for_header(session), "Pop")
        # Consumed once - the pill widget's own resolution a moment later
        # must see the same already-settled value, not a second request.
        self.assertNotIn(HOME_GENRE_REQUEST_KEY, session)
        self.assertEqual(session[ACTIVE_GENRE_KEY], "Pop")

    def test_with_no_pending_request_it_reads_the_last_active_genre(self):
        session = {f"{ACTIVE_GENRE_KEY}__last": "Pop", ACTIVE_GENRE_KEY: "Pop"}
        self.assertEqual(resolve_active_genre_for_header(session), "Pop")

    def test_with_nothing_set_at_all_it_defaults_to_the_first_showcase_genre(self):
        self.assertEqual(resolve_active_genre_for_header({}), SHOWCASE_GENRES[0])

    def test_genre_logo_and_header_functions_take_no_st_parameter(self):
        import inspect

        for fn in (genre_logo, header_page_id):
            self.assertNotIn("st", inspect.signature(fn).parameters)


class TestShowcaseIsATransientViewOnSongSelection(unittest.TestCase):
    """The showcase is never a second page: it renders on "picker" itself,
    only when resolve_showcase_visibility says so, and it never survives a
    visit to anywhere else as "the last Songs page view"."""

    def test_arriving_fresh_from_home_with_a_request_opens_the_showcase(self):
        session = {"_last_studio_page_for_hydrate": "home", HOME_GENRE_REQUEST_KEY: "Jazz"}
        self.assertTrue(resolve_showcase_visibility(session))
        self.assertTrue(session[SHOWCASE_ACTIVE_KEY])
        self.assertEqual(session[ACTIVE_GENRE_KEY], "Jazz")

    def test_arriving_fresh_from_any_other_page_without_a_request_closes_it(self):
        for prev in ("home", "backing", "practice", "multitrack", "composer", "creative", "custom", "log", "analysis"):
            with self.subTest(previous_page=prev):
                session = {
                    "_last_studio_page_for_hydrate": prev,
                    SHOWCASE_ACTIVE_KEY: True,
                    SELECTED_PICK_KEY: "Jazz::Blue Bossa",
                }
                self.assertFalse(resolve_showcase_visibility(session))
                self.assertFalse(session[SHOWCASE_ACTIVE_KEY])
                self.assertEqual(session[SELECTED_PICK_KEY], "")

    def test_staying_on_picker_across_reruns_preserves_whatever_it_was(self):
        still_open = {"_last_studio_page_for_hydrate": "picker", SHOWCASE_ACTIVE_KEY: True}
        self.assertTrue(resolve_showcase_visibility(still_open))
        still_closed = {"_last_studio_page_for_hydrate": "picker", SHOWCASE_ACTIVE_KEY: False}
        self.assertFalse(resolve_showcase_visibility(still_closed))

    def test_it_is_never_remembered_as_the_last_songs_page_view(self):
        """Open it from Home, leave for another page, then return to Songs
        by a plain click (not through Home again) - the normal Songs page
        must show, not the showcase it was left showing."""
        session = {"_last_studio_page_for_hydrate": "home", HOME_GENRE_REQUEST_KEY: "Jazz"}
        self.assertTrue(resolve_showcase_visibility(session))
        # The showcase's own render just recorded "picker" as visited.
        session["_last_studio_page_for_hydrate"] = "picker"
        # The user leaves for Multitrack; its own note_page_visit records that.
        session["_last_studio_page_for_hydrate"] = "multitrack"
        # A later, plain click back to Songs - not through Home.
        self.assertFalse(resolve_showcase_visibility(session))
        self.assertFalse(session[SHOWCASE_ACTIVE_KEY])

    def test_return_to_songs_closes_the_showcase_with_or_without_a_selection(self):
        real_pick_key = pick_key_for_showcase_record(next(r for r in RECORDS if r["title"] == "Autumn Leaves"))
        for pick_key in ("", real_pick_key):
            with self.subTest(selected=bool(pick_key)):
                session = {SHOWCASE_ACTIVE_KEY: True, SELECTED_PICK_KEY: pick_key}
                st_like = SimpleNamespace(session_state=session)
                with mock.patch("songs.music_source.activate_catalog_song_for_backing"), \
                        mock.patch("studio_nav_history.navigate_studio_page"):
                    return_to_songs_from_showcase(st_like, session, "Jazz")
                self.assertFalse(session[SHOWCASE_ACTIVE_KEY])

    def test_resolve_showcase_visibility_takes_no_st_parameter(self):
        import inspect

        self.assertNotIn("st", inspect.signature(resolve_showcase_visibility).parameters)


if __name__ == "__main__":
    unittest.main()
