"""Practice Key and Multitrack, user decisions 2026-12-05.

1. Ordinary Practice Key changes never ask about Multitrack. Recordings keep their key, audio,
   backing and mix; nothing is changed behind the musician's back.
2. Starting a new recording over unsaved work asks one short question: Save and start new
   recording / Start new without saving / Cancel. A saved, unchanged project is not asked
   about. A failed save keeps the recording.
3. Opening a saved project restores its recorded key and says so ("Practice Key changed to C
   major to match your recording."); Backing's tempo, Feel and time signature are not written.
4. Back on Multitrack in another key (Tenor Madness in Bb, recording in C), three choices:
   Continue recording in C major / Start a new recording in Bb major / Open a saved project.
   (Refined 2026-12-13: on ENTRY a different key now means a new recording - see
   test_mt_session_by_song_key_20261213.py; the card stays for a key moved on Multitrack.)
5. A prepared backing track with no instrument recorded is not unsaved work.
"""

from __future__ import annotations

import unittest
from pathlib import Path
from unittest import mock

import multitrack_key_return as kr
import multitrack_project_key_restore as pkr
import multitrack_work_state as w
from multitrack_slots import MULTITRACK_SLOTS
from multitrack_switch_intent import (
    CHOICE_CANCEL,
    CHOICE_SAVE_AND_START_NEW,
    CHOICE_START_NEW_WITHOUT_SAVING,
    KIND_NEW_PROJECT,
    KIND_PRACTICE_KEY,
    PENDING_KEY,
    describe_pending,
    request_switch,
    resolve_choice,
    switch_is_pending,
)

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
HIST = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")
SLOT = MULTITRACK_SLOTS[4]
SLOT2 = MULTITRACK_SLOTS[5]
WAV = b"RIFF" + bytes(2048)
TENOR = "JazzTenor Madness - Sonny Rollins"
BACKING_SETTINGS = ("backing_track_bpm", "backing_groove_style", "backing_time_signature")


def _callback(name: str, size: int = 6000) -> str:
    i = APP.index(f"def {name}() -> None:")
    return APP[i:i + size]


def recorded_in(key: str = "C", **over) -> dict:
    state = {
        "mt_tracks": {SLOT: WAV},
        "mt_layer_recording_keys": {SLOT: key},
        "mt_activity_source_context": {"source_type": "catalog", "source_id": TENOR,
                                       "song": "Tenor Madness"},
    }
    state.update(over)
    return state


class Rerun(Exception):
    pass


class FakeSt:
    def __init__(self, session_state, press: str = ""):
        self.session_state = session_state
        self.press = press
        self.buttons: list[str] = []
        self.markdowns: list[str] = []
        self.successes: list[str] = []
        self.infos: list[str] = []
        self.errors: list[str] = []
        self.captions: list[str] = []

    def container(self, *_a, **_k):
        return self

    def columns(self, spec, **_k):
        return [self] * (spec if isinstance(spec, int) else len(spec))

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False

    def markdown(self, text, **_k):
        self.markdowns.append(str(text))

    def caption(self, text):
        self.captions.append(str(text))

    def success(self, text):
        self.successes.append(str(text))

    def info(self, text):
        self.infos.append(str(text))

    def error(self, text):
        self.errors.append(str(text))

    def warning(self, text):
        self.errors.append(str(text))

    def button(self, label, **k):
        self.buttons.append(str(label))
        return bool(self.press) and str(k.get("key")) == self.press

    def rerun(self):
        raise Rerun()


# ------------------------------------------------------------------ 1. no question on key change


class PracticeKeyChangesNeverAsk(unittest.TestCase):
    def test_the_sidebar_and_mission_control_has_no_multitrack_question(self):
        block = _callback("_on_mission_or_global_pk_change", 9000)
        self.assertNotIn("request_switch(", block)
        self.assertNotIn("KIND_PRACTICE_KEY", block)
        self.assertNotIn("_mt_pk_guard_bypass", block)

    def test_the_custom_control_has_no_multitrack_question(self):
        block = _callback("_on_custom_workspace_practice_key_change")
        self.assertNotIn("request_switch(", block)
        self.assertNotIn("KIND_PRACTICE_KEY", block)
        self.assertIn("set_practice_concert_key(", block)     # the key is still applied

    def test_nothing_is_held_back_or_replayed_any_more(self):
        for gone in ("_mt_pk_held_target", "_mt_apply_held_practice_key",
                     "_pk_widget_rendered_prior", "_pk_custom_widget_rendered_prior"):
            self.assertNotIn(gone, APP, gone)

    def test_the_only_remaining_asks_replace_the_recording(self):
        # Song change (navigation guard), opening another project and starting a new one.
        self.assertEqual(APP.count("request_switch("), 0)
        self.assertIn('kind="new_project"', HIST)
        self.assertIn('kind="load_project"', HIST)

    def test_a_question_held_from_before_is_dropped_and_the_key_left_alone(self):
        from multitrack_switch_prompt_ui import render_switch_prompt

        state = recorded_in(display_key="C")
        state[PENDING_KEY] = {"kind": KIND_PRACTICE_KEY, "target": "Bb", "token": "t",
                              "revert": {"display_key": "Bb"}, "pending": True,
                              "choices": ["Cancel"]}
        state["_mt_pk_held_target"] = "Bb"
        st = FakeSt(state)
        self.assertFalse(render_switch_prompt(st, state, where="sidebar"))
        self.assertFalse(switch_is_pending(state))
        self.assertNotIn("_mt_pk_held_target", state)
        self.assertEqual(state["display_key"], "C")           # no revert was replayed
        self.assertEqual(st.buttons, [])
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_a_recording_keeps_its_own_key_whatever_the_sidebar_says(self):
        from multitrack_recording_identity import layer_recording_keys

        state = recorded_in("C", display_key="Bb", concert_key="Bb")
        self.assertEqual(layer_recording_keys(state), {SLOT: "C"})


# ------------------------------------------------------------------ 5. backing alone


class ABackingTrackAloneIsNotUnsavedWork(unittest.TestCase):
    def test_prepared_backing_without_an_instrument_is_nothing_to_lose(self):
        state = {"mt_tracks": {}, "mt_backing_prepared_at": "2026-12-05T12:00:00+00:00",
                 "multitrack_backing_music_wav": WAV}
        self.assertEqual(w.classify_work(state), w.WORK_NONE)
        self.assertTrue(w.switch_guard(state)["allowed"])

    def test_an_instrument_still_counts(self):
        state = recorded_in(mt_backing_prepared_at="2026-12-05T12:00:00+00:00")
        self.assertEqual(w.classify_work(state), w.WORK_UNSAVED_TAKE)

    def test_an_open_project_is_still_judged_by_its_saved_fingerprint(self):
        state = {"mt_tracks": {}, "multitrack_catalog_active_id": "mt-1",
                 "mt_backing_prepared_at": "2026-12-05T12:00:00+00:00",
                 "multitrack_backing_music_wav": WAV}
        self.assertEqual(w.classify_work(state), w.WORK_LOADED_CHANGED)   # never stamped
        w.mark_project_saved(state)
        self.assertEqual(w.classify_work(state), w.WORK_SAVED_PROJECT)


# ------------------------------------------------------------------ 2. one short question


class StartingANewRecordingAsksOnce(unittest.TestCase):
    def test_three_choices_for_an_unsaved_recording(self):
        state = recorded_in()
        asked = request_switch(state, kind=KIND_NEW_PROJECT)
        self.assertFalse(asked["allowed"])
        d = describe_pending(state)
        self.assertEqual(d["choices"], [CHOICE_SAVE_AND_START_NEW,
                                        CHOICE_START_NEW_WITHOUT_SAVING, CHOICE_CANCEL])
        self.assertIn("Starting a new recording would replace", d["heading"])
        self.assertIn("Tenor Madness", d["heading"])

    def test_a_saved_unchanged_project_is_not_asked_about(self):
        state = recorded_in(multitrack_catalog_active_id="mt-1")
        w.mark_project_saved(state)
        self.assertTrue(request_switch(state, kind=KIND_NEW_PROJECT)["allowed"])
        self.assertFalse(switch_is_pending(state))

    def test_save_and_start_new_saves_a_new_project_first(self):
        state = recorded_in()
        request_switch(state, kind=KIND_NEW_PROJECT)
        calls = []
        out = resolve_choice(state, CHOICE_SAVE_AND_START_NEW,
                             save_changes=lambda: calls.append("update"),
                             save_as_new=lambda: calls.append("new"),
                             discard=lambda: calls.append("discard"),
                             apply_switch=lambda: calls.append("start"))
        self.assertEqual(calls, ["new", "start"])
        self.assertEqual(out["status"], "switched")

    def test_save_and_start_new_saves_into_the_open_project_not_a_duplicate(self):
        state = recorded_in(multitrack_catalog_active_id="mt-1")
        w.mark_project_saved(state)
        state["mt_tracks"] = {SLOT: WAV, SLOT2: WAV + b"x"}     # a new instrument since the save
        request_switch(state, kind=KIND_NEW_PROJECT)
        self.assertEqual(describe_pending(state)["state"], w.WORK_LOADED_CHANGED)
        calls = []
        resolve_choice(state, CHOICE_SAVE_AND_START_NEW,
                       save_changes=lambda: calls.append("update"),
                       save_as_new=lambda: calls.append("new"),
                       apply_switch=lambda: calls.append("start"))
        self.assertEqual(calls, ["update", "start"])

    def test_start_new_without_saving_discards_then_starts(self):
        state = recorded_in()
        request_switch(state, kind=KIND_NEW_PROJECT)
        calls = []
        resolve_choice(state, CHOICE_START_NEW_WITHOUT_SAVING,
                       save_as_new=lambda: calls.append("new"),
                       discard=lambda: calls.append("discard"),
                       apply_switch=lambda: calls.append("start"))
        self.assertEqual(calls, ["discard", "start"])

    def test_a_failed_save_keeps_the_recording_and_the_question(self):
        state = recorded_in()
        request_switch(state, kind=KIND_NEW_PROJECT)
        started = []
        out = resolve_choice(state, CHOICE_SAVE_AND_START_NEW,
                             save_as_new=lambda: (False, "The project could not be saved."),
                             apply_switch=lambda: started.append(1))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(started, [])
        self.assertTrue(switch_is_pending(state))
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_cancel_changes_nothing(self):
        state = recorded_in()
        request_switch(state, kind=KIND_NEW_PROJECT)
        out = resolve_choice(state, CHOICE_CANCEL, apply_switch=lambda: self.fail("started"))
        self.assertEqual(out["status"], "stayed")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_buttons_say_what_they_do(self):
        from multitrack_switch_prompt_ui import choice_button_label, choice_help

        self.assertIn("Save and start new recording", choice_button_label(CHOICE_SAVE_AND_START_NEW))
        self.assertIn("Start new without saving",
                      choice_button_label(CHOICE_START_NEW_WITHOUT_SAVING))
        self.assertIn("nothing is replaced", choice_help(CHOICE_SAVE_AND_START_NEW, {}))

    def test_step_4_and_the_key_card_share_one_start_new_path(self):
        self.assertIn("def request_start_new_project(", HIST)
        # Step 4's button (as a click callback, 12-06) and the key card share one path.
        self.assertIn("on_click=start_new_project_clicked", HIST)
        self.assertIn("return request_start_new_project(ss, song_title=song_title)", HIST)
        self.assertIn("_mt_request_new(st.session_state, song_title=str(song or \"\"))", APP)


# ------------------------------------------------------------------ 3. restored key note


class OpeningAProjectSaysWhichKey(unittest.TestCase):
    def test_the_note_names_the_restored_key(self):
        self.assertEqual(pkr.key_restored_note("C", "Bb"),
                         "Practice Key changed to C major to match your recording.")
        self.assertEqual(pkr.key_restored_note("Fm", ""),
                         "Practice Key changed to F minor to match your recording.")
        self.assertEqual(pkr.key_restored_note("C", "C"),
                         "Practice Key is C major, the key of your recording.")

    def test_restoring_a_project_leaves_the_note(self):
        row = {"multitrack_id": "mt-1", "title": "Tenor Madness take",
               "activity_source_context": {"source_type": "catalog", "source_id": TENOR},
               "tracks": [{"slot": SLOT, "recording_concert_key": "C"}]}
        state = {}
        with mock.patch.object(pkr, "commit_project_practice_key", return_value="C"), \
                mock.patch("songs.practice_key_state.get_practice_concert_key", return_value="Bb"):
            plan = pkr.restore_practice_key_for_project(state, row)
        self.assertEqual(plan["action"], pkr.RESTORE_RESTORE)
        self.assertEqual(state[pkr.KEY_NOTE_KEY],
                         "Practice Key changed to C major to match your recording.")
        self.assertEqual(pkr.pop_key_note(state),
                         "Practice Key changed to C major to match your recording.")
        self.assertEqual(pkr.pop_key_note(state), "")            # shown once

    def test_the_key_commit_never_writes_backing_settings(self):
        state = {"active_catalog_pick_key": TENOR, "original_key": "Bb"}
        pkr.commit_project_practice_key(state, pick_key=TENOR, key="C")
        for key in BACKING_SETTINGS:
            self.assertNotIn(key, state, key)


# ------------------------------------------------------------------ 4. back in another key


class BackOnMultitrackInAnotherKey(unittest.TestCase):
    """The key card's own rules (unchanged as a unit).

    Owner refinement 2026-12-13: coming BACK to Multitrack in another key no longer reaches this
    card - each song + Practice Key is its own recording, and the entry check
    (multitrack_session_context, pinned in tests/test_mt_session_by_song_key_20261213.py) gives a
    clean workspace, asking first over unsaved work, before the card is drawn. The card remains
    for a Practice Key moved while staying on Multitrack, which is what these tests now cover.
    """

    def setUp(self):
        owner = mock.patch.object(w, "_song_owner_keys", return_value=(f"catalog|{TENOR}",))
        owner.start()
        self.addCleanup(owner.stop)

    def test_no_card_without_a_recording(self):
        self.assertFalse(kr.key_return_state({"mt_tracks": {}}, "Bb")["show"])

    def test_no_card_when_the_keys_agree(self):
        self.assertFalse(kr.key_return_state(recorded_in("C"), "C")["show"])

    def test_the_tenor_madness_case(self):
        s = kr.key_return_state(recorded_in("C"), "Bb")
        self.assertTrue(s["show"])
        self.assertFalse(s["mixed"])
        self.assertEqual(s["recorded_key"], "C")
        self.assertEqual(s["recorded_words"], "C major")
        self.assertEqual(s["current_words"], "Bb major")

    def test_another_songs_recording_gets_no_card(self):
        with mock.patch.object(w, "_song_owner_keys", return_value=("catalog|JazzBlue Bossa",)):
            self.assertFalse(kr.key_return_state(recorded_in("C"), "Bb")["show"])

    def test_an_open_question_comes_first(self):
        state = recorded_in("C")
        request_switch(state, kind=KIND_NEW_PROJECT)
        self.assertFalse(kr.key_return_state(state, "Bb")["show"])

    def test_mixed_keys_are_named_and_not_continued(self):
        state = recorded_in("C", mt_tracks={SLOT: WAV, SLOT2: WAV},
                            mt_layer_recording_keys={SLOT: "C", SLOT2: "D"})
        s = kr.key_return_state(state, "Bb")
        self.assertTrue(s["mixed"])
        st = FakeSt(state)
        kr.render_key_return_card(st, state, current_key="Bb", start_new=lambda: False)
        self.assertIn("instruments in C major and D major", st.markdowns[0])
        self.assertFalse(any(b.startswith("Continue recording") for b in st.buttons))

    def test_the_card_offers_the_three_choices_and_names_the_recorded_key(self):
        state = recorded_in("C")
        st = FakeSt(state)
        self.assertTrue(kr.render_key_return_card(st, state, current_key="Bb",
                                                  start_new=lambda: False))
        self.assertIn("**Your recording is in C major.** Your Practice Key is now **Bb major**.",
                      st.markdowns)
        self.assertEqual(st.buttons, ["Continue recording in C major",
                                      "Start a new recording in Bb major",
                                      "Open a saved project"])

    def test_continue_puts_the_songs_key_back_without_touching_the_recording(self):
        state = recorded_in("C")
        with mock.patch.object(pkr, "commit_project_practice_key", return_value="C") as commit:
            st = FakeSt(state, press="mt_key_return_continue")
            with self.assertRaises(Rerun):
                kr.render_key_return_card(st, state, current_key="Bb", start_new=lambda: False)
        commit.assert_called_once_with(state, pick_key=TENOR, key="C")
        self.assertEqual(state[pkr.KEY_NOTE_KEY],
                         "Practice Key changed to C major to match your recording.")
        self.assertEqual(state["mt_layer_recording_keys"], {SLOT: "C"})
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        for key in BACKING_SETTINGS:
            self.assertNotIn(key, state)

    def test_continue_explains_when_the_key_cannot_be_changed(self):
        state = recorded_in("C")
        state.pop("mt_activity_source_context")
        ok, msg = kr.continue_in_recorded_key(state, "C")
        self.assertFalse(ok)
        self.assertIn("Choose C major in the sidebar", msg)

    def test_start_new_uses_the_page_path(self):
        state = recorded_in("C")
        asked = []
        st = FakeSt(state, press="mt_key_return_new")
        with self.assertRaises(Rerun):
            kr.render_key_return_card(st, state, current_key="Bb",
                                      start_new=lambda: asked.append(1) or True)
        self.assertEqual(asked, [1])
        self.assertEqual(state["mt_tracks"][SLOT], WAV)        # the question decides, not the card

    def test_open_a_saved_project_opens_the_list(self):
        state = recorded_in("C")
        st = FakeSt(state, press="mt_key_return_open")
        kr.render_key_return_card(st, state, current_key="Bb", start_new=lambda: False)
        self.assertTrue(state[kr.OPEN_LIBRARY_KEY])
        self.assertTrue(any("Step 4" in i for i in st.infos))
        self.assertIn('expanded=bool(ss.get("_mt_open_library"))', HIST)

    def test_a_note_from_older_code_shows_once_at_the_top(self):
        state = {"mt_tracks": {}, pkr.KEY_NOTE_KEY: "Practice Key changed to C major to match your recording."}
        st = FakeSt(state)
        kr.render_key_return_card(st, state, current_key="C", start_new=lambda: False)
        self.assertEqual(st.successes, ["Practice Key changed to C major to match your recording."])
        self.assertNotIn(pkr.KEY_NOTE_KEY, state)

    NOTE = "Practice Key changed to C major to match your recording."

    def test_the_note_survives_the_automatic_rerun_after_opening(self):
        # 12-06 browser run: run 60 showed the note, run 61 started by itself and it was gone.
        state = {"mt_tracks": {}}
        pkr.set_key_note(state, self.NOTE, "C", now=1000.0)
        for t in (1000.5, 1002.0, 1030.0):
            st = FakeSt(state)
            with mock.patch.object(pkr.time, "time", return_value=t):
                kr.render_key_return_card(st, state, current_key="C", start_new=lambda: False)
            self.assertEqual(st.successes, [self.NOTE], t)

    def test_the_note_goes_when_the_key_changes(self):
        state = {"mt_tracks": {}}
        pkr.set_key_note(state, self.NOTE, "C", now=1000.0)
        st = FakeSt(state)
        with mock.patch.object(pkr.time, "time", return_value=1001.0):
            kr.render_key_return_card(st, state, current_key="Bb", start_new=lambda: False)
        self.assertEqual(st.successes, [])
        self.assertNotIn(pkr.KEY_NOTE_KEY, state)
        self.assertNotIn(pkr.KEY_NOTE_META_KEY, state)

    def test_the_note_goes_after_a_minute(self):
        state = {"mt_tracks": {}}
        pkr.set_key_note(state, self.NOTE, "C", now=1000.0)
        self.assertEqual(pkr.visible_key_note(state, "C", now=1000.0 + pkr.KEY_NOTE_SECONDS + 1), "")
        self.assertNotIn(pkr.KEY_NOTE_KEY, state)

    def test_an_enharmonic_spelling_counts_as_the_same_key(self):
        state = {}
        pkr.set_key_note(state, "Practice Key changed to B flat major to match your recording.", "Bb", now=5.0)
        self.assertTrue(pkr.visible_key_note(state, "A#", now=6.0))

    def test_opening_a_project_records_the_key_the_note_is_about(self):
        row = {"multitrack_id": "mt-1", "title": "Tenor Madness take",
               "activity_source_context": {"source_type": "catalog", "source_id": TENOR},
               "tracks": [{"slot": SLOT, "recording_concert_key": "C"}]}
        state = {}
        with mock.patch.object(pkr, "commit_project_practice_key", return_value="C"), \
                mock.patch("songs.practice_key_state.get_practice_concert_key", return_value="Bb"):
            pkr.restore_practice_key_for_project(state, row)
        self.assertEqual(state[pkr.KEY_NOTE_META_KEY]["key"], "C")
        self.assertEqual(pkr.visible_key_note(state, "C"), self.NOTE)

    def test_the_card_sits_at_the_top_of_the_page(self):
        i = APP.index('render_multitrack_studio_panel_header(st, song_title=str(song or "Your song"))')
        j = APP.index("render_key_return_card(", i)
        k = APP.index('with st.container(key="multitrack_session_panel", border=False):', i)
        self.assertLess(j, k)
        self.assertIn("current_key=str(concert_key or \"\")", APP[j:j + 300])


if __name__ == "__main__":
    unittest.main()
