"""A Multitrack take belongs to the song it was recorded for (2026-11-30).

The user's report: an unsaved take was recorded on the Catalog song *Blue Bossa*. Later,
in an unrelated Style Jam, changing the Practice Key to C raised "Changing the Practice
Key to C would affect your current recording" - about the Blue Bossa take, which the
Style Jam's key could not touch.

What is pinned here:

* a key change owned by a different song or session is allowed without a prompt;
* a key change for the recording's own song is still held, and an owner that cannot be
  named on either side is still held (fail closed);
* the prompt, Save as New Project and Discard all name the recording's own song;
* Discard also forgets the take's frozen identity, and never touches saved projects;
* Continue Editing goes back to Multitrack, Cancel stays put;
* every button carries an icon while the choice values stay exactly as they were.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

from multitrack_slots import MULTITRACK_SLOTS
from multitrack_switch_intent import (
    CHOICE_CANCEL,
    CHOICE_CONTINUE_EDITING,
    CHOICE_DISCARD,
    CHOICE_SAVE_AS_NEW,
    CHOICE_SAVE_CHANGES,
    KIND_LOAD_PROJECT,
    KIND_PRACTICE_KEY,
    describe_pending,
    request_switch,
    resolve_choice,
    switch_is_pending,
)
from multitrack_work_state import (
    mark_project_saved,
    owner_key,
    practice_key_owner,
    recording_owned_by,
    recording_owner,
    recording_song_title,
    switch_guard,
)
import multitrack_switch_prompt_ui as ui

ROOT = Path(__file__).resolve().parents[1]
SLOT = MULTITRACK_SLOTS[4]
WAV = b"RIFF" + bytes(2048)
BLUE_BOSSA_PICK = "Jazz\x1fBlue Bossa — Kenny Dorham"
AUTUMN_PICK = "Jazz\x1fAutumn Leaves — Joseph Kosma"
STYLE_JAM = "creative|creative::entry_style_jam"


def blue_bossa_take(**over):
    """An unsaved take recorded on Blue Bossa, with both ownership records."""
    state = {
        "mt_tracks": {SLOT: WAV},
        "mt_track_filenames": {},
        "display_key": "Bb",
        "song": "Blue Bossa",
        "mt_activity_source_context": {
            "source_type": "catalog",
            "source_id": BLUE_BOSSA_PICK,
            "song": "Blue Bossa",
        },
        "mt_recording_identity": {
            "recording_concert_key": "C",
            "song_source_type": "Catalog Song",
            "song_source_id": BLUE_BOSSA_PICK,
            "song_source_name": "Blue Bossa",
        },
        "mt_layer_recording_keys": {SLOT: "C"},
    }
    state.update(over)
    return state


class OwnersAreComparedInOneForm(unittest.TestCase):
    def test_both_recording_records_reduce_to_the_same_catalog_owner(self):
        owner = recording_owner(blue_bossa_take())
        self.assertEqual(owner["keys"], (f"catalog|{BLUE_BOSSA_PICK}",))
        self.assertEqual(owner["title"], "Blue Bossa")
        self.assertTrue(owner["known"])

    def test_custom_ids_match_with_or_without_their_prefix(self):
        self.assertEqual(owner_key("custom", "custom::abc"), "custom|abc")
        self.assertEqual(owner_key("Custom Song", "custom::abc"), "custom|abc")
        self.assertEqual(owner_key("custom", "custom\x1fabc"), "custom|abc")
        # A Custom pick wrongly labelled catalog is still a Custom song.
        self.assertEqual(owner_key("catalog", "custom::abc"), "custom|abc")

    def test_composition_ids_match_across_both_records(self):
        self.assertEqual(owner_key("composition", "composition::d1"), "composition|d1")
        self.assertEqual(owner_key("Composed Song", "d1"), "composition|d1")

    def test_a_missing_part_is_no_owner(self):
        self.assertEqual(owner_key("catalog", ""), "")
        self.assertEqual(owner_key("", BLUE_BOSSA_PICK), "")


class AKeyChangeElsewhereIsNotThisRecordingsChange(unittest.TestCase):
    def test_a_style_jam_key_change_is_allowed_without_a_prompt(self):
        state = blue_bossa_take()
        asked = request_switch(state, kind=KIND_PRACTICE_KEY, target="C",
                               revert={"display_key_style_jam_backing": "F"},
                               owner=(STYLE_JAM,))
        self.assertTrue(asked["allowed"])
        self.assertTrue(asked["other_owner"])
        self.assertFalse(switch_is_pending(state))
        # And the take is exactly as it was.
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["mt_layer_recording_keys"], {SLOT: "C"})

    def test_another_catalog_song_is_a_different_owner(self):
        state = blue_bossa_take()
        self.assertFalse(recording_owned_by(state, (owner_key("catalog", AUTUMN_PICK),)))
        self.assertTrue(switch_guard(state, owner=owner_key("catalog", AUTUMN_PICK))["allowed"])

    def test_the_style_jam_backing_widget_belongs_to_the_style_jam(self):
        state = blue_bossa_take()
        owner = practice_key_owner(state, "display_key_style_jam_backing")
        self.assertEqual(owner, (STYLE_JAM,))
        self.assertFalse(recording_owned_by(state, owner))

    def test_a_creative_style_jam_on_the_shared_widget_belongs_to_the_jam(self):
        state = blue_bossa_take(studio_page="creative")
        with mock.patch("songs.practice_key_state.creative_jam_owns_practice_settings",
                        return_value=True), \
             mock.patch("songs.practice_key_state.resolve_creative_settings_pick",
                        return_value="creative::entry_style_jam"):
            owner = practice_key_owner(state, "display_key")
        self.assertEqual(owner, (STYLE_JAM,))
        self.assertFalse(recording_owned_by(state, owner))

    def test_a_custom_sbi_preview_is_not_the_recordings_song(self):
        state = blue_bossa_take()
        with mock.patch("source_session_state.sbi_custom_identity_is_global_active",
                        return_value=False), \
             mock.patch("source_session_state._resolve_sbi_custom_uuid_pick",
                        return_value="custom::trial"):
            owner = practice_key_owner(state, "display_key_sbi_custom")
        self.assertEqual(owner, ("preview|sbi_custom|custom::trial",))
        self.assertFalse(recording_owned_by(state, owner))


class TheRecordingsOwnSongIsStillProtected(unittest.TestCase):
    def test_the_same_song_key_change_is_held(self):
        state = blue_bossa_take()
        asked = request_switch(state, kind=KIND_PRACTICE_KEY, target="C",
                               revert={"display_key": "Bb"},
                               owner=(owner_key("catalog", BLUE_BOSSA_PICK),))
        self.assertFalse(asked["allowed"])
        self.assertTrue(switch_is_pending(state))

    def test_the_global_song_owner_matches_the_recording(self):
        state = blue_bossa_take(studio_page="practice")
        with mock.patch("songs.practice_key_state.creative_jam_owns_practice_settings",
                        return_value=False), \
             mock.patch("generated_jam_key_context.generated_jam_owns_practice_key",
                        return_value=False), \
             mock.patch("song_coach_context.source_owner", return_value="catalog"), \
             mock.patch("song_coach_context.global_song_identity",
                        return_value=f"catalog|{BLUE_BOSSA_PICK}"), \
             mock.patch("recording_analysis_context.resolve_active_song_source",
                        return_value={"song_source_type": "Catalog Song",
                                      "song_source_id": BLUE_BOSSA_PICK}):
            owner = practice_key_owner(state, "display_key")
        self.assertIn(f"catalog|{BLUE_BOSSA_PICK}", owner)
        self.assertTrue(recording_owned_by(state, owner))

    def test_a_mission_key_belongs_to_its_underlying_song_not_a_jam(self):
        """Missions write the underlying song's key, so they never count as a jam."""
        state = blue_bossa_take(studio_page="creative")
        with mock.patch("songs.practice_key_state.creative_jam_owns_practice_settings",
                        return_value=True), \
             mock.patch("song_coach_context.source_owner", return_value="catalog"), \
             mock.patch("song_coach_context.global_song_identity",
                        return_value=f"catalog|{BLUE_BOSSA_PICK}"), \
             mock.patch("recording_analysis_context.resolve_active_song_source",
                        return_value={}):
            owner = practice_key_owner(state, "display_key_mission_backing")
        self.assertEqual(owner, (f"catalog|{BLUE_BOSSA_PICK}",))
        self.assertTrue(recording_owned_by(state, owner))

    def test_an_unknown_recording_owner_is_held(self):
        state = blue_bossa_take()
        state.pop("mt_activity_source_context")
        state.pop("mt_recording_identity")
        self.assertTrue(recording_owned_by(state, (STYLE_JAM,)))
        asked = request_switch(state, kind=KIND_PRACTICE_KEY, target="C", owner=(STYLE_JAM,))
        self.assertFalse(asked["allowed"])

    def test_an_unknown_current_owner_is_held(self):
        state = blue_bossa_take()
        self.assertTrue(recording_owned_by(state, ()))
        asked = request_switch(state, kind=KIND_PRACTICE_KEY, target="C", owner=())
        self.assertFalse(asked["allowed"])

    def test_no_owner_argument_keeps_the_old_behaviour(self):
        state = blue_bossa_take()
        self.assertFalse(request_switch(state, kind=KIND_PRACTICE_KEY, target="C")["allowed"])

    def test_a_saved_project_is_never_at_risk_whatever_the_owner(self):
        state = blue_bossa_take(multitrack_catalog_active_id="mt-1")
        mark_project_saved(state)
        guard = switch_guard(state, owner=(STYLE_JAM,))
        self.assertTrue(guard["allowed"])
        self.assertFalse(guard["other_owner"])


class TheMessagesNameTheRecordingsOwnSong(unittest.TestCase):
    def test_the_heading_and_message_name_blue_bossa(self):
        state = blue_bossa_take(song="Style Jam")      # whatever is open now
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C")
        prompt = describe_pending(state)
        self.assertIn("Blue Bossa", prompt["heading"])
        self.assertIn("**C**", prompt["heading"])
        self.assertIn("Blue Bossa", prompt["message"])
        self.assertIn("never been saved", prompt["message"])
        self.assertNotIn("Style Jam", prompt["heading"])
        self.assertEqual(prompt["recording_title"], "Blue Bossa")

    def test_an_unnamed_recording_still_reads_sensibly(self):
        state = {"mt_tracks": {SLOT: WAV}}
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C")
        self.assertIn("unsaved Multitrack recording", describe_pending(state)["heading"])

    def test_the_recording_title_comes_from_the_frozen_identity_when_needed(self):
        state = blue_bossa_take()
        state.pop("mt_activity_source_context")
        self.assertEqual(recording_song_title(state), "Blue Bossa")


class SaveAsNewIsFiledUnderTheRecordingsSong(unittest.TestCase):
    def _save(self, state, *, page_song):
        captured = {}

        def fake_save(session_state, **kwargs):
            captured.update(kwargs)
            return True, "mt-new", ""

        with mock.patch("media_multitrack_catalog.save_multitrack_session_with_notes",
                        side_effect=fake_save), \
             mock.patch("multitrack_mixer_state.commit_all_multitrack_mixer_widgets"), \
             mock.patch("multitrack_session_persistence.flush_multitrack_workspace_snapshot"):
            ok = ui._save_action(None, state, save_mode="new", song_title=page_song)()
        return ok, captured

    def test_the_song_and_default_name_are_the_recordings(self):
        state = blue_bossa_take()
        ok, captured = self._save(state, page_song="Autumn Leaves")
        self.assertEqual(ok, (True, ""))
        self.assertEqual(captured["song_title"], "Blue Bossa")
        self.assertTrue(captured["project_name"].startswith("Blue Bossa — "))
        self.assertEqual(captured["save_mode"], "new")
        self.assertEqual(state["multitrack_catalog_active_id"], "mt-new")

    def test_a_default_name_seeded_for_another_song_is_replaced(self):
        state = blue_bossa_take(
            mt_history_save_name="Autumn Leaves — 1 layer(s) — 2026-11-30 09:00")
        _ok, captured = self._save(state, page_song="Autumn Leaves")
        self.assertTrue(captured["project_name"].startswith("Blue Bossa — "))

    def test_a_name_the_musician_typed_is_kept(self):
        state = blue_bossa_take(mt_history_save_name="My bossa take")
        _ok, captured = self._save(state, page_song="Autumn Leaves")
        self.assertEqual(captured["project_name"], "My bossa take")


class DiscardForgetsOnlyThisTake(unittest.TestCase):
    def test_discard_clears_the_takes_identity_but_not_saved_projects(self):
        from media_persistence import _CATALOG_SESSION_KEY

        catalog = {"multitrack_sessions": [{"item_key": "mt-1", "title": "Blue Bossa Bb"}]}
        state = blue_bossa_take(**{_CATALOG_SESSION_KEY: catalog})
        ui._discard_action(state)()
        self.assertNotIn("mt_recording_identity", state)
        self.assertNotIn("mt_layer_recording_keys", state)
        self.assertNotIn("mt_activity_source_context", state)
        self.assertFalse(any(state["mt_tracks"].values()))
        self.assertEqual(state[_CATALOG_SESSION_KEY], catalog)

    def test_the_discard_label_names_what_is_thrown_away(self):
        state = blue_bossa_take()
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C")
        label = ui.choice_button_label(CHOICE_DISCARD, describe_pending(state))
        self.assertIn("Blue Bossa", label)
        self.assertIn("unsaved", label)
        help_text = ui.choice_help(CHOICE_DISCARD, describe_pending(state))
        self.assertIn("not touched", help_text)


class ContinueEditingGoesBackToTheRecording(unittest.TestCase):
    def test_continue_editing_navigates_to_multitrack(self):
        state = blue_bossa_take(studio_page="creative", display_key_style_jam_backing="C")
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C",
                       revert={"display_key_style_jam_backing": "F"})
        with mock.patch("app_ui.navigate_studio_page", return_value=True) as nav:
            outcome = resolve_choice(state, CHOICE_CONTINUE_EDITING,
                                     continue_editing=ui._continue_editing_action(state))
        nav.assert_called_once_with(state, "multitrack")
        self.assertEqual(outcome["status"], "stayed")
        self.assertTrue(outcome["navigated"])
        self.assertEqual(state["display_key_style_jam_backing"], "F")   # reverted
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_on_multitrack_continue_editing_simply_stays(self):
        state = blue_bossa_take(studio_page="multitrack")
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C")
        with mock.patch("app_ui.navigate_studio_page") as nav:
            resolve_choice(state, CHOICE_CONTINUE_EDITING,
                           continue_editing=ui._continue_editing_action(state))
        nav.assert_not_called()

    def test_cancel_does_not_navigate(self):
        state = blue_bossa_take(studio_page="creative")
        request_switch(state, kind=KIND_PRACTICE_KEY, target="C",
                       revert={"display_key": "Bb"})
        went = []
        outcome = resolve_choice(state, CHOICE_CANCEL,
                                 continue_editing=lambda: went.append(1))
        self.assertEqual(went, [])
        self.assertEqual(outcome["status"], "stayed")
        self.assertFalse(outcome["navigated"])
        self.assertFalse(switch_is_pending(state))


class EveryButtonHasAnIconAndTheSameValue(unittest.TestCase):
    def test_choice_values_are_unchanged(self):
        self.assertEqual(
            (CHOICE_SAVE_CHANGES, CHOICE_SAVE_AS_NEW, CHOICE_CONTINUE_EDITING,
             CHOICE_DISCARD, CHOICE_CANCEL),
            ("Save Changes", "Save as New Project", "Continue Editing", "Discard", "Cancel"),
        )

    def test_labels_carry_the_shared_icons(self):
        from music_feature_icons import ACTION_ICONS

        record = {"recording_title": "Blue Bossa", "state": "unsaved_take"}
        expected = {
            CHOICE_SAVE_CHANGES: ACTION_ICONS["save"],
            CHOICE_SAVE_AS_NEW: ACTION_ICONS["save"],
            CHOICE_CONTINUE_EDITING: ACTION_ICONS["edit"],
            CHOICE_DISCARD: ACTION_ICONS["delete"],
            CHOICE_CANCEL: ACTION_ICONS["cancel"],
        }
        for choice, icon in expected.items():
            with self.subTest(choice=choice):
                label = ui.choice_button_label(choice, record)
                self.assertTrue(label.startswith(icon + " "), label)
                self.assertTrue(ui.choice_help(choice, record))

    def test_a_pressed_icon_button_still_answers_with_the_plain_value(self):
        state = blue_bossa_take(studio_page="multitrack")
        # 12-05: a Practice Key change never asks any more; opening a project still does.
        ui.register_applier(state, KIND_LOAD_PROJECT,
                            lambda: self.fail("applied on Cancel"))
        request_switch(state, kind=KIND_LOAD_PROJECT, target="E",
                       revert={"display_key": "Bb"})
        seen = {}

        class St:
            session_state = state

            def container(self, *_a, **_k):
                return self

            def __enter__(self):
                return self

            def __exit__(self, *_e):
                return False

            def warning(self, *_a):
                pass

            caption = error = warning

            def button(self, label, **k):
                seen.setdefault("labels", []).append(label)
                return str(k.get("key", "")).endswith("_cancel")

            def rerun(self):
                raise RuntimeError("rerun")

        real = ui.resolve_choice
        with mock.patch.object(ui, "resolve_choice",
                               side_effect=lambda ss, choice, **kw: (
                                   seen.__setitem__("choice", choice) or real(ss, choice, **kw))):
            with self.assertRaises(RuntimeError):
                ui.render_switch_prompt(St(), state, where="library")
        self.assertEqual(seen["choice"], CHOICE_CANCEL)
        self.assertTrue(any("Blue Bossa" in label for label in seen["labels"]))


class TheAppAsksWhoOwnsTheKey(unittest.TestCase):
    """Source pins: the Practice Key callback compares owners before asking."""

    def test_the_practice_key_callbacks_no_longer_ask(self):
        """User 12-05: the key changes freely; the owner check went with the question."""
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertNotIn("_mt_pk_owner(st.session_state, _pk_widget_key)", app)
        self.assertIn("a Practice Key change never asks about Multitrack", app)

    def test_a_song_change_is_not_held_on_other_pages(self):
        """Owner refinement 2026-12-13 (replaces "the song change guard is still in place"):
        a song change never asks on other pages. The take is protected when Multitrack next
        opens with the other song (multitrack_session_context), not by holding the pick."""
        from multitrack_navigation_guard import hold_song_commit_if_needed
        from multitrack_switch_intent import switch_is_pending

        state = blue_bossa_take(active_catalog_pick_key=BLUE_BOSSA_PICK)
        held = hold_song_commit_if_needed(state, pick_key=AUTUMN_PICK, reason="song_pick",
                                          song_title="Autumn Leaves")
        self.assertFalse(held)
        self.assertFalse(switch_is_pending(state))
        self.assertEqual(recording_song_title(state), "Blue Bossa")   # the take keeps its song


if __name__ == "__main__":
    unittest.main()
