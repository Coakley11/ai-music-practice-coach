"""Each song + Practice Key is its own Multitrack recording (owner decision 2026-12-13).

The owner recorded I'll Remember April in G major, changed songs, and Multitrack still showed the
G major tracks. Wanted, and pinned here:

1. Same song + same key on return: the workspace is kept untouched.
2. Another song, or the same song in another Practice Key: a clean workspace with the normal
   defaults - silently when nothing is unsaved.
3. Unsaved work: one question on Multitrack, before the workspace is drawn or cleared -
   "Save and start new" / "Start new without saving" / "Cancel".
4. Save and start new saves the previous project under ITS song and recorded key (not the
   sidebar's new key) before clearing; a failed save changes nothing and keeps asking.
5. Start new without saving drops only unsaved work (the previous workspace's draft files);
   saved projects are never touched. Cancel keeps everything and says so.
6. Opening a saved project (even another song's, and the key restore that follows it one run
   later) is accepted, never wiped.
7. Other pages never ask: the commit-time song guard no longer holds a song pick.

Synthetic data only; no browser, no Streamlit runtime.
"""

from __future__ import annotations

import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import multitrack_session_context as ctx
from multitrack_history import FLASH_KEY
from multitrack_slots import MULTITRACK_SLOTS
from multitrack_work_state import mark_project_saved

ROOT = Path(__file__).resolve().parents[1]
APP = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

SLOT = MULTITRACK_SLOTS[4]
WAV = b"RIFF" + bytes(4096)
APRIL = "JazzI'll Remember April - Gene de Paul"
APRIL_OWNER = f"catalog|{APRIL}"
BOSSA = "JazzBlue Bossa - Kenny Dorham"
BOSSA_OWNER = f"catalog|{BOSSA}"
APRIL_KEYS = {"original_key": "G", "display_key": "G", "practice_concert_key": "G",
              "written_key": "", "guitar_shape_key": ""}


def april_take(**over) -> dict:
    """An unsaved I'll Remember April take in G major, with a backing, a mix and mixer settings."""
    state = {
        "_suite_active_workspace_id": "ws-test",
        "active_catalog_pick_key": APRIL,
        "active_song_title": "I'll Remember April",
        "mt_tracks": {SLOT: WAV},
        "mt_layer_recording_keys": {SLOT: "G"},
        "mt_activity_source_context": {"source_type": "catalog", "source_id": APRIL,
                                       "song": "I'll Remember April", "practice_key": "G"},
        "mixed_track_wav": b"RIFFmix" + bytes(64),
        "multitrack_backing_music_wav": b"RIFFbacking" + bytes(64),
        "mt_backing_prepared_at": "2026-12-13T10:00:00",
        "_mt_tracks_persist_blob": {SLOT: None},
        f"mt_vol_{SLOT}": 0.4,
        f"mt_name_{SLOT}": "My flute",
        f"mt_layer_instrument_{SLOT}": "Flute",
        "mt_history_save_name": "April take",
        "mt_playback_scope": "Multiple sections",
        "mt_multi_sections": ["A1", "B"],
        "mt_take_timing": {SLOT: {"offset": 0.1}},
    }
    state.update(over)
    return state


def enter(state: dict, *, owner: str, key: str, song: str, fields: dict | None = None) -> dict:
    """One Multitrack run with ``owner`` / ``key`` in front of the musician."""
    return ctx.enforce_session_context(
        state, song_title=song, current_key=key, owner_keys=[owner],
        key_fields=fields if fields is not None else
        {"original_key": key, "practice_concert_key": key, "display_key": key},
    )


def leave_to(state: dict, page: str = "backing", *, pick: str = "") -> None:
    """A run of another page; optionally the musician picks another song there."""
    ctx.note_studio_page_run(state, page)
    if pick:
        state["active_catalog_pick_key"] = pick
        state["active_song_title"] = "Blue Bossa" if pick == BOSSA else state.get("active_song_title", "")


def on_april(state: dict | None = None) -> dict:
    """The take as it stands after a Multitrack run on April in G (its context recorded)."""
    state = state if state is not None else april_take()
    out = enter(state, owner=APRIL_OWNER, key="G", song="I'll Remember April", fields=APRIL_KEYS)
    assert out["action"] in ("keep", "accept"), out
    return state


def saved(state: dict, mid: str = "mt-april") -> dict:
    state["multitrack_catalog_active_id"] = mid
    state["mt_hist_active_item"] = mid
    state["_last_catalog_multitrack_id"] = mid
    mark_project_saved(state)
    return state


def assert_clean(test: unittest.TestCase, state: dict) -> None:
    """Nothing of the previous recording survives into the new workspace."""
    test.assertFalse(any(state["mt_tracks"].values()))
    test.assertIsNone(state.get("mixed_track_wav"))
    for key in ("multitrack_backing_music_wav", "mt_backing_prepared_at", "_mt_tracks_persist_blob",
                "multitrack_catalog_active_id", "mt_hist_active_item", "_last_catalog_multitrack_id",
                "mt_activity_source_context", "mt_recording_identity", "mt_layer_recording_keys",
                f"mt_vol_{SLOT}", f"mt_name_{SLOT}", f"mt_layer_instrument_{SLOT}",
                "mt_playback_scope", "mt_multi_sections", "mt_take_timing"):
        test.assertNotIn(key, state, key)
    snap = state.get("_studio_page_snapshots", {}).get("multitrack", {})
    test.assertFalse(any((snap.get("mt_tracks") or {}).values()))
    test.assertFalse(snap.get("mixed_track_wav"))
    test.assertNotIn("multitrack_backing_music_wav", snap)


class SameSongAndKeyKeepsTheWorkspace(unittest.TestCase):
    def test_returning_with_the_same_song_and_key_keeps_everything(self):
        state = on_april()
        leave_to(state)
        out = enter(state, owner=APRIL_OWNER, key="G", song="I'll Remember April")
        self.assertEqual(out["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["mt_history_save_name"], "April take")
        self.assertFalse(ctx.pending_entry_switch(state))

    def test_an_enharmonic_spelling_is_the_same_key(self):
        state = april_take(mt_layer_recording_keys={SLOT: "Bb"})
        enter(state, owner=APRIL_OWNER, key="Bb", song="I'll Remember April")
        leave_to(state)
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="A#",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_ordinary_runs_on_multitrack_change_nothing(self):
        state = on_april()
        before = dict(state[ctx.CONTEXT_KEY])
        for _ in range(3):
            self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                                   song="I'll Remember April")["action"], "keep")
        self.assertEqual(state[ctx.CONTEXT_KEY], before)


class NothingUnsavedStartsCleanWithoutAsking(unittest.TestCase):
    def test_another_song_over_a_saved_project_starts_clean(self):
        state = saved(on_april())
        leave_to(state, pick=BOSSA)
        out = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        self.assertEqual(out["action"], "reset")
        self.assertFalse(ctx.pending_entry_switch(state))
        assert_clean(self, state)
        self.assertTrue(state["mt_history_save_name"].startswith("Blue Bossa — "))
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [BOSSA_OWNER])
        self.assertEqual(state[ctx.CONTEXT_KEY]["key"], "F")

    def test_another_key_of_the_same_song_starts_clean(self):
        state = saved(on_april())
        leave_to(state)
        out = enter(state, owner=APRIL_OWNER, key="Bb", song="I'll Remember April")
        self.assertEqual(out["action"], "reset")
        assert_clean(self, state)
        self.assertEqual(state[ctx.CONTEXT_KEY]["key"], "Bb")

    def test_a_backing_with_no_instrument_is_not_unsaved_work(self):
        state = on_april(april_take(mt_tracks={SLOT: None}, mt_layer_recording_keys={},
                                    _mt_tracks_persist_blob=None))
        leave_to(state, pick=BOSSA)
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "reset")
        self.assertNotIn("multitrack_backing_music_wav", state)

    def test_the_new_workspace_is_kept_on_the_next_runs(self):
        state = saved(on_april())
        leave_to(state, pick=BOSSA)
        enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        state["mt_tracks"][SLOT] = WAV                     # a new Blue Bossa take
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)


class UnsavedWorkIsAskedAboutFirst(unittest.TestCase):
    def _switched(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        out = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        return state, out

    def test_another_song_over_an_unsaved_take_asks_and_changes_nothing(self):
        state, out = self._switched()
        self.assertEqual(out["action"], "ask")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["multitrack_backing_music_wav"][:11], b"RIFFbacking")
        self.assertEqual(state["mt_history_save_name"], "April take")
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [APRIL_OWNER])   # not adopted

    def test_another_key_over_an_unsaved_take_asks(self):
        state = on_april()
        leave_to(state)
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="Bb",
                               song="I'll Remember April")["action"], "ask")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_question_names_the_previous_song_and_key_and_the_new_one(self):
        state, _ = self._switched()
        prompt = ctx.describe_entry_prompt(state)
        self.assertIn("I'll Remember April", prompt["heading"])
        self.assertIn("G major", prompt["heading"])
        self.assertIn("is not saved", prompt["heading"])
        self.assertIn("Blue Bossa", prompt["message"])
        self.assertIn("F major", prompt["message"])
        self.assertIn("starts a new recording", prompt["message"])
        self.assertEqual(prompt["choices"], [ctx.CHOICE_SAVE_AND_START_NEW,
                                             ctx.CHOICE_START_NEW_WITHOUT_SAVING,
                                             ctx.CHOICE_CANCEL])

    def test_an_open_project_with_changes_is_named(self):
        state = saved(on_april())
        state[f"mt_vol_{SLOT}"] = 0.9                       # an unsaved change
        leave_to(state, pick=BOSSA)
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "ask")
        heading = ctx.describe_entry_prompt(state)["heading"]
        self.assertIn("April take", heading)
        self.assertIn("changes that are not saved", heading)

    def test_the_question_survives_a_rerun(self):
        state, out = self._switched()
        token = out["pending"]["token"]
        again = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        self.assertEqual(again["action"], "ask")
        self.assertEqual(again["pending"]["token"], token)
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_prompt_draws_three_buttons_that_act_in_callbacks(self):
        state, _ = self._switched()
        st = FakeSt()
        self.assertTrue(ctx.render_entry_prompt(st, state))
        self.assertEqual([b["label"] for b in st.buttons],
                         ["💾 Save and start new", "Start new without saving", "Cancel"])
        for b in st.buttons:
            self.assertIs(b["on_click"], ctx.resolve_entry_choice)
            self.assertTrue(b["use_container_width"])
        self.assertTrue(st.warnings and "I'll Remember April" in st.warnings[0])

    def test_the_page_stops_before_the_workspace_is_drawn(self):
        hydrate = APP.index('mark_page_snapshot_hydrated(st.session_state, "multitrack")')
        check = APP.index("_mt_enforce_ctx(", hydrate)
        stop = APP.index("st.stop()", check)
        self.assertIn("_mt_render_entry_prompt(st, st.session_state)", APP[check:stop])
        for later in ("prepare_multitrack_mixer_widgets(st.session_state)",
                      "restore_multitrack_layers_from_workspace(st.session_state)",
                      "restore_drafts(st.session_state, MT_SLOTS, st=st)",
                      "restore_active_project_audio(st.session_state, MT_SLOTS, st=st)",
                      "render_key_return_card("):
            self.assertLess(stop, APP.index(later, hydrate), later)


class SaveAndStartNew(unittest.TestCase):
    def _ask(self, **over):
        state = on_april(april_take(**over))
        leave_to(state, pick=BOSSA)
        out = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        self.assertEqual(out["action"], "ask")
        return state, out["pending"]["token"]

    def _answer_with_real_save_path(self, state, token, result=(True, "mt-new", "")):
        captured = {}

        def fake_save(session_state, **kwargs):
            captured.update(kwargs)
            captured["tracks_at_save"] = dict(session_state["mt_tracks"])
            return result

        with mock.patch("media_multitrack_catalog.save_multitrack_session_with_notes",
                        side_effect=fake_save), \
                mock.patch("multitrack_mixer_state.commit_all_multitrack_mixer_widgets"), \
                mock.patch("multitrack_session_persistence.flush_multitrack_workspace_snapshot"), \
                mock.patch("practice_log_state.gather_practice_log_keys",
                           return_value={"practice_concert_key": "F", "display_key": "F",
                                         "original_key": "F"}):
            out = ctx.resolve_entry_choice(state, ctx.CHOICE_SAVE_AND_START_NEW, token=token)
        return out, captured

    def test_the_previous_project_is_saved_under_its_own_song_and_key_then_cleared(self):
        state, token = self._ask()
        out, captured = self._answer_with_real_save_path(state, token)
        self.assertEqual(out["status"], "started")
        self.assertEqual(captured["song_title"], "I'll Remember April")
        self.assertEqual(captured["key_fields"]["practice_concert_key"], "G")   # not the sidebar's F
        self.assertEqual(captured["key_fields"]["original_key"], "G")
        self.assertEqual(captured["drafts_filed_under"]["song_pick"], APRIL)
        self.assertEqual(captured["project_name"], "April take")
        self.assertEqual(captured["save_mode"], "new")
        self.assertEqual(captured["tracks_at_save"][SLOT], WAV)            # saved BEFORE clearing
        assert_clean(self, state)
        self.assertFalse(ctx.pending_entry_switch(state))
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [BOSSA_OWNER])
        self.assertIn("Blue Bossa", state[FLASH_KEY])

    def test_an_open_project_with_changes_is_saved_into_itself(self):
        state = saved(on_april())
        state[f"mt_vol_{SLOT}"] = 0.9
        leave_to(state, pick=BOSSA)
        token = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["pending"]["token"]
        _out, captured = self._answer_with_real_save_path(state, token, (True, "mt-april", ""))
        self.assertEqual(captured["save_mode"], "update")

    def test_a_key_moved_on_multitrack_does_not_relabel_the_take(self):
        """Recorded in G, the Practice Key then moved to Bb while staying on Multitrack: the
        project is still filed as G, the key the instrument was played in."""
        state = on_april()
        enter(state, owner=APRIL_OWNER, key="Bb", song="I'll Remember April",
              fields={"original_key": "G", "practice_concert_key": "Bb", "display_key": "Bb",
                      "written_key": "C"})
        leave_to(state, pick=BOSSA)
        token = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["pending"]["token"]
        _out, captured = self._answer_with_real_save_path(state, token)
        self.assertEqual(captured["key_fields"]["practice_concert_key"], "G")
        self.assertEqual(captured["key_fields"]["written_key"], "")
        self.assertEqual(state.get("mt_layer_recording_keys"), None)       # cleared, not rewritten

    def test_a_failed_save_keeps_everything_and_still_asks(self):
        state, token = self._ask()
        out, _ = self._answer_with_real_save_path(state, token, (False, "", "catalog_save_failed"))
        self.assertEqual(out["status"], "failed")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["multitrack_backing_music_wav"][:11], b"RIFFbacking")
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [APRIL_OWNER])
        pending = ctx.pending_entry_switch(state)
        self.assertTrue(pending)
        self.assertIn("nothing was changed", pending["error"])
        self.assertIn("could not be updated", pending["error"])
        self.assertIn("nothing was changed", ctx.describe_entry_prompt(state)["error"])

    def test_a_save_that_raises_is_a_failed_save(self):
        state, token = self._ask()

        def boom(_ss, _record):
            raise RuntimeError("Disk full")

        out = ctx.resolve_entry_choice(state, ctx.CHOICE_SAVE_AND_START_NEW, token=token, save=boom)
        self.assertEqual(out["status"], "failed")
        self.assertIn("Disk full", ctx.pending_entry_switch(state)["error"])
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_an_old_or_double_click_does_nothing(self):
        state, token = self._ask()
        self.assertEqual(ctx.resolve_entry_choice(state, ctx.CHOICE_START_NEW_WITHOUT_SAVING,
                                                  token="not-this-one")["status"], "stale")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)


class StartNewWithoutSaving(unittest.TestCase):
    def test_it_clears_the_workspace_and_its_drafts_but_never_a_saved_project(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        token = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["pending"]["token"]
        draft_token = state.get("_mt_working_project_token")
        self.assertTrue(draft_token)                # minted when the question captured the identity
        with mock.patch("multitrack_draft_store.discard_drafts_for_identity",
                        return_value=1) as drafts, \
                mock.patch("media_multitrack_catalog.delete_catalog_multitrack_session") as del_row, \
                mock.patch("media_persistence.delete_multitrack_session") as del_store:
            out = ctx.resolve_entry_choice(state, ctx.CHOICE_START_NEW_WITHOUT_SAVING, token=token)
        self.assertEqual(out["status"], "started")
        identity = drafts.call_args.args[0]
        self.assertEqual(identity["song_pick"], APRIL)                     # the OLD song's drafts
        self.assertEqual(identity["song_title"], "I'll Remember April")
        self.assertEqual(identity["project"], f"new:{draft_token}")
        self.assertFalse(drafts.call_args.kwargs["unsaved_only"])          # all unsaved work
        del_row.assert_not_called()
        del_store.assert_not_called()
        assert_clean(self, state)
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [BOSSA_OWNER])
        self.assertIn("saved projects are not changed", state[FLASH_KEY])

    def test_the_draft_files_of_the_old_identity_are_deleted_and_others_kept(self):
        import multitrack_draft_store as store

        with tempfile.TemporaryDirectory() as tmp:
            def contained(ws, rel):
                return Path(tmp) / str(ws) / rel

            with mock.patch("media_storage.workspace_contained_path", side_effect=contained), \
                    mock.patch.object(store, "_workspace_id", return_value="ws-test"):
                old = april_take(multitrack_catalog_active_id="")
                old["_mt_working_project_token"] = "tok1"
                self.assertTrue(store.write_draft(old, SLOT, WAV)["ok"])
                other = dict(old, active_catalog_pick_key=BOSSA, active_song_title="Blue Bossa")
                self.assertTrue(store.write_draft(other, SLOT, WAV)["ok"])

                removed = store.discard_drafts_for_identity(store.draft_identity(old), [SLOT])
                self.assertEqual(removed, 1)
                self.assertIsNone(store.read_draft(old, SLOT)[0])
                self.assertEqual(store.read_draft(other, SLOT)[0], WAV)   # another song's: kept

    def test_under_a_saved_project_a_draft_marked_saved_is_kept(self):
        """It can be the saved project's own copy of a layer: never deleted for a new recording."""
        import multitrack_draft_store as store

        with tempfile.TemporaryDirectory() as tmp:
            def contained(ws, rel):
                return Path(tmp) / str(ws) / rel

            with mock.patch("media_storage.workspace_contained_path", side_effect=contained), \
                    mock.patch.object(store, "_workspace_id", return_value="ws-test"):
                proj = april_take(multitrack_catalog_active_id="mt-april")
                self.assertTrue(store.write_draft(proj, SLOT, WAV)["ok"])
                self.assertTrue(store.mark_draft_saved(proj, SLOT))
                identity = store.draft_identity(proj)
                self.assertEqual(ctx._discard_drafts_of(identity), 0)
                self.assertEqual(store.read_draft(proj, SLOT)[0], WAV)
                unsaved = dict(proj, mt_tracks={SLOT: None})
                other_slot = MULTITRACK_SLOTS[5]
                self.assertTrue(store.write_draft(unsaved, other_slot, WAV)["ok"])
                self.assertEqual(ctx._discard_drafts_of(identity), 1)       # the unsaved take goes
                self.assertIsNone(store.read_draft(proj, other_slot)[0])
                self.assertEqual(store.read_draft(proj, SLOT)[0], WAV)


class Cancel(unittest.TestCase):
    def test_cancel_keeps_the_recording_untouched_and_says_so(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        token = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["pending"]["token"]
        went = []
        out = ctx.resolve_entry_choice(state, ctx.CHOICE_CANCEL, token=token,
                                       navigate=lambda ss: went.append(True))
        self.assertEqual(out["status"], "cancelled")
        self.assertEqual(went, [True])
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["mt_history_save_name"], "April take")
        self.assertEqual(state[ctx.CONTEXT_KEY]["owner_keys"], [APRIL_OWNER])
        self.assertFalse(ctx.pending_entry_switch(state))
        notice = state[ctx.NOTICE_KEY]
        self.assertIn("Switch cancelled", notice)
        self.assertIn("I'll Remember April", notice)
        self.assertIn("G major", notice)
        self.assertIn("ask again", notice)
        st = FakeSt()
        self.assertTrue(ctx.render_switch_notice(st, state))
        self.assertEqual(st.infos, [notice])
        self.assertFalse(ctx.render_switch_notice(FakeSt(), state))    # shown once

    def test_coming_back_with_the_other_song_asks_again(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        token = enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["pending"]["token"]
        ctx.resolve_entry_choice(state, ctx.CHOICE_CANCEL, token=token, navigate=lambda ss: None)
        leave_to(state)
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "ask")

    def test_cancel_goes_back_to_the_page_the_musician_came_from(self):
        state = on_april()
        state["studio_nav_back"] = [{"page": "picker", "snapshot": {}},
                                    {"page": "backing", "snapshot": {}}]
        seen = []
        fake = types.ModuleType("app_ui")
        fake.navigate_studio_page = lambda ss, page: seen.append(page) or True
        with mock.patch.dict(sys.modules, {"app_ui": fake}):
            self.assertEqual(ctx._navigate_back(state), "backing")
        self.assertEqual(seen, ["backing"])
        state["studio_nav_back"] = []
        with mock.patch.dict(sys.modules, {"app_ui": fake}):
            self.assertEqual(ctx._navigate_back(state), "home")

    def test_leaving_multitrack_without_answering_drops_the_question_only(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        leave_to(state, "practice")
        self.assertFalse(ctx.pending_entry_switch(state))
        self.assertEqual(state["mt_tracks"][SLOT], WAV)


class OpeningASavedProjectIsNeverWiped(unittest.TestCase):
    def _load_april_project(self, state, *, mid="mt-april"):
        """What a project load leaves: the project's own layers, owner and link, then the hook."""
        state.update(april_take())
        saved(state, mid)
        ctx.note_project_loaded(state)

    def test_a_project_of_another_song_opened_on_multitrack_stays(self):
        state = {"active_catalog_pick_key": BOSSA, "mt_tracks": {SLOT: None}}
        enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")
        state["active_catalog_pick_key"] = BOSSA
        self._load_april_project(state)
        state["active_catalog_pick_key"] = BOSSA       # opening a project does not change the song
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "accept")
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        # Later the musician picks that project's song, in its key: still the same recording.
        leave_to(state, pick=APRIL)
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_key_restore_one_run_later_does_not_wipe_it(self):
        state = {"active_catalog_pick_key": APRIL, "mt_tracks": {SLOT: None}}
        enter(state, owner=APRIL_OWNER, key="Bb", song="I'll Remember April")
        self._load_april_project(state)
        state["active_catalog_pick_key"] = APRIL
        # The load run: the sidebar still says Bb.
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="Bb",
                               song="I'll Remember April")["action"], "accept")
        # The next run: the project's G has reached the sidebar.
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)
        self.assertEqual(state["multitrack_catalog_active_id"], "mt-april")

    def test_a_project_opened_from_another_page_is_accepted_on_entry(self):
        state = {"active_catalog_pick_key": APRIL, "mt_tracks": {SLOT: None}}
        enter(state, owner=APRIL_OWNER, key="Bb", song="I'll Remember April")
        leave_to(state, "home")
        self._load_april_project(state)
        state["active_catalog_pick_key"] = APRIL
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="Bb",
                               song="I'll Remember April")["action"], "accept")
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_load_path_marks_the_open(self):
        src = (ROOT / "media_multitrack_catalog.py").read_text(encoding="utf-8")
        i = src.index("def apply_multitrack_catalog_ui_state(")
        j = src.index("\ndef ", i + 10)
        self.assertIn("note_project_loaded(session_state)", src[i:j])


class LegacyWorkspaces(unittest.TestCase):
    def test_a_workspace_from_before_the_record_is_read_from_its_own_recording(self):
        state = april_take()                                   # no context record
        leave_to(state, pick=BOSSA)
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "ask")
        self.assertIn("I'll Remember April", ctx.describe_entry_prompt(state)["heading"])

    def test_a_legacy_workspace_for_the_same_song_and_key_is_kept(self):
        state = april_take()
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_frozen_identity_names_the_song_when_the_source_context_is_gone(self):
        state = april_take()
        state.pop("mt_activity_source_context")
        state["mt_recording_identity"] = {"song_source_type": "catalog", "song_source_id": APRIL,
                                          "song_source_name": "I'll Remember April",
                                          "recording_concert_key": "G"}
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "ask")

    def test_an_unowned_or_empty_workspace_is_never_asked_about(self):
        state = {"mt_tracks": {SLOT: None}}
        self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "accept")
        unowned = {"mt_tracks": {SLOT: WAV}}
        self.assertEqual(enter(unowned, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                         "accept")
        self.assertEqual(unowned["mt_tracks"][SLOT], WAV)       # never cleared on a guess

    def test_nothing_is_decided_while_a_refresh_is_restoring(self):
        state = on_april()
        leave_to(state, pick=BOSSA)
        with mock.patch("music_restore_phase.authoritative_restore_in_progress", return_value=True):
            self.assertEqual(enter(state, owner=BOSSA_OWNER, key="F", song="Blue Bossa")["action"],
                             "deferred")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_an_unknown_song_or_key_changes_nothing(self):
        state = on_april()
        leave_to(state)
        out = ctx.enforce_session_context(state, song_title="", current_key="", owner_keys=[])
        self.assertEqual(out["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)


class CatalogCustomAndCompositionSongs(unittest.TestCase):
    OWNERS = {
        "catalog": ("catalog", APRIL, APRIL_OWNER),
        "custom": ("custom", "custom::c-123", "custom|c-123"),
        "composition": ("composition", "composition::d-456", "composition|d-456"),
    }

    def _take_for(self, kind):
        source_type, source_id, _owner = self.OWNERS[kind]
        return april_take(mt_activity_source_context={
            "source_type": source_type, "source_id": source_id, "song": f"My {kind} song",
            "practice_key": "G"})

    def test_each_kind_keeps_its_own_song_and_key(self):
        for kind, (_t, _sid, owner) in self.OWNERS.items():
            with self.subTest(kind=kind):
                state = self._take_for(kind)
                enter(state, owner=owner, key="G", song=f"My {kind} song")
                leave_to(state)
                self.assertEqual(enter(state, owner=owner, key="G",
                                       song=f"My {kind} song")["action"], "keep")
                self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_each_kind_starts_a_new_recording_for_another_song_or_key(self):
        kinds = list(self.OWNERS)
        for i, kind in enumerate(kinds):
            other_owner = self.OWNERS[kinds[(i + 1) % len(kinds)]][2]
            with self.subTest(kind=kind, change="song"):
                state = self._take_for(kind)
                enter(state, owner=self.OWNERS[kind][2], key="G", song=f"My {kind} song")
                leave_to(state)
                self.assertEqual(enter(state, owner=other_owner, key="G",
                                       song="Other")["action"], "ask")
            with self.subTest(kind=kind, change="key"):
                state = saved(self._take_for(kind))
                enter(state, owner=self.OWNERS[kind][2], key="G", song=f"My {kind} song")
                leave_to(state)
                self.assertEqual(enter(state, owner=self.OWNERS[kind][2], key="D",
                                       song=f"My {kind} song")["action"], "reset")


class OtherPagesNeverAsk(unittest.TestCase):
    def test_a_song_change_on_another_page_registers_no_question(self):
        from multitrack_navigation_guard import hold_song_commit_if_needed
        from multitrack_switch_intent import switch_is_pending

        state = on_april()
        leave_to(state, "picker")
        held = hold_song_commit_if_needed(state, pick_key=BOSSA, reason="song_pick",
                                          song_title="Blue Bossa")
        self.assertFalse(held)
        self.assertFalse(switch_is_pending(state))
        self.assertFalse(ctx.pending_entry_switch(state))
        self.assertEqual(state["mt_tracks"][SLOT], WAV)

    def test_the_question_is_only_drawn_by_the_multitrack_page(self):
        self.assertEqual(APP.count("render_entry_prompt(st, st.session_state)"), 1)
        self.assertNotIn("render_entry_prompt", (ROOT / "multitrack_switch_prompt_ui.py")
                         .read_text(encoding="utf-8"))
        # A page run that is not Multitrack only ever ends the visit.
        i = APP.index("_mt_note_page_run(st.session_state, _studio_page)")
        self.assertLess(i, APP.index('elif _studio_page == "multitrack":'))


class TheSaveCarriesTheWorkspacesOwnKeys(unittest.TestCase):
    def test_build_fields_uses_the_given_key_fields_not_the_sidebar(self):
        from media_multitrack_catalog import build_multitrack_catalog_fields

        state = {
            "mt_tracks": {slot: (WAV if slot == SLOT else None) for slot in MULTITRACK_SLOTS},
            "mt_track_filenames": {SLOT: "take.wav"},
            "active_song_title": "Blue Bossa",
        }
        with mock.patch("media_multitrack_catalog._gather_key_fields",
                        return_value={"practice_concert_key": "F", "original_key": "C"}):
            fields = build_multitrack_catalog_fields(
                state, project_name="April take", song_title="I'll Remember April",
                key_fields=APRIL_KEYS)
            plain = build_multitrack_catalog_fields(
                state, project_name="April take", song_title="I'll Remember April")
        self.assertEqual(fields["practice_concert_key"], "G")
        self.assertEqual(fields["original_key"], "G")
        self.assertEqual(fields["song"], "I'll Remember April")
        self.assertEqual(plain["practice_concert_key"], "F")          # unchanged without them

    def test_the_library_prompt_save_uses_the_workspaces_own_key_too(self):
        import multitrack_switch_prompt_ui as ui

        state = on_april()
        enter(state, owner=APRIL_OWNER, key="G", song="I'll Remember April")
        captured = {}

        def fake_save(session_state, **kwargs):
            captured.update(kwargs)
            return True, "mt-new", ""

        with mock.patch("media_multitrack_catalog.save_multitrack_session_with_notes",
                        side_effect=fake_save), \
                mock.patch("multitrack_mixer_state.commit_all_multitrack_mixer_widgets"), \
                mock.patch("multitrack_session_persistence.flush_multitrack_workspace_snapshot"):
            ok = ui._save_action(None, state, save_mode="new", song_title="I'll Remember April")()
        self.assertEqual(ok, (True, ""))
        self.assertEqual(captured["key_fields"]["practice_concert_key"], "G")


class TheContextSurvivesARefresh(unittest.TestCase):
    def test_the_record_is_persisted_with_the_user_state(self):
        from music_persistent_state import _PERSIST_KEYS

        self.assertIn(ctx.CONTEXT_KEY, _PERSIST_KEYS)
        for key in (ctx.PENDING_KEY, ctx.ON_PAGE_KEY, ctx.ACCEPT_NEXT_KEY):
            self.assertNotIn(key, _PERSIST_KEYS)

    def test_a_refresh_is_an_entry_that_finds_the_same_song_and_key(self):
        state = on_april()
        state.pop(ctx.ON_PAGE_KEY, None)                   # a new browser session
        self.assertEqual(enter(state, owner=APRIL_OWNER, key="G",
                               song="I'll Remember April")["action"], "keep")
        self.assertEqual(state["mt_tracks"][SLOT], WAV)


class FakeSt:
    """Just enough of Streamlit for the prompt and the notice."""

    def __init__(self):
        self.buttons: list[dict] = []
        self.warnings: list[str] = []
        self.markdowns: list[str] = []
        self.errors: list[str] = []
        self.infos: list[str] = []

    def container(self, *_a, **_k):
        return self

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def warning(self, text, *_a, **_k):
        self.warnings.append(str(text))

    def markdown(self, text, *_a, **_k):
        self.markdowns.append(str(text))

    def error(self, text, *_a, **_k):
        self.errors.append(str(text))

    def info(self, text, *_a, **_k):
        self.infos.append(str(text))

    def button(self, label, **kwargs):
        self.buttons.append({"label": label, **kwargs})
        return False


if __name__ == "__main__":
    unittest.main()


class OnPageKeyChangeTests(unittest.TestCase):
    """Browser run 12-13: a Practice Key changed ON Multitrack was accepted as the new context."""

    def test_a_key_changed_on_the_page_is_not_accepted_over_a_recording_in_another_key(self):
        import inspect
        import multitrack_session_context as msc

        src = inspect.getsource(msc.enforce_session_context)
        self.assertIn('if not _own_context(ss).get("keys") or _matches_own(ss, current):', src)
