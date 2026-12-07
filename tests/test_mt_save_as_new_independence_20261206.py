"""Save as a new project: the original and the new project stay completely independent (12-06).

Found by the 12-06 Practice Key browser run: open "TM in Bb one" (Piano), record a Tenor take, Save as
a new project "TM in Bb two" - then reopen "TM in Bb one" and it showed the Tenor too, counted as an
unsaved change, and the next Open asked about changes it never had. The take's draft was filed under
the project that was open when it was recorded, and the save never moved it.

These tests drive the real save, load and draft code against a private temp library (no cloud, no
network) and pin every promise the musician was given:

  * saving as a new project does not modify the original;
  * new recordings and their drafts belong to the new project;
  * reopening the original brings back only its own recordings;
  * volume, mute, solo, backing and reverb stay per project;
  * several projects of the same song and key, and in different keys, stay apart;
  * a restart does not bring a recording back into the wrong project;
  * no recording is lost - not by the move, not by deleting the other project.
"""

from __future__ import annotations

import atexit
import io
import json
import math
import os
import shutil
import struct
import sys
import tempfile
import unittest
import wave
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# Resolved when the storage modules load: point it at a throwaway directory BEFORE any app import.
_DATA = tempfile.mkdtemp(prefix="mt-save-as-new-tests-")
os.environ["MUSIC_APP_DATA_DIR"] = _DATA
atexit.register(lambda: shutil.rmtree(_DATA, ignore_errors=True))

import multitrack_draft_store as drafts  # noqa: E402
from multitrack_slots import MULTITRACK_SLOTS  # noqa: E402

PIANO, SAX = "Piano / Keys", "Sax / winds"


def wav(hz: float, seconds: float = 0.5, sr: int = 22050) -> bytes:
    buf = io.BytesIO()
    frames = bytearray()
    for i in range(int(seconds * sr)):
        frames += struct.pack("<h", int(4000 * math.sin(2 * math.pi * hz * i / sr)))
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(bytes(frames))
    return buf.getvalue()


PIANO_TAKE, SAX_TAKE, SAX_TAKE_2, PIANO_TAKE_2 = wav(262), wav(466), wav(523), wav(294)


def _fake_library(tmp: str):
    """A private library: local catalog + local media in ``tmp``, no cloud, no network."""
    path = Path(tmp) / "media_catalog.json"
    ws_dir = Path(tmp) / "daniel"
    return [
        mock.patch("media_persistence._local_path", lambda *a, **k: path),
        mock.patch("media_persistence._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_persistence._load_cloud_catalog", lambda *, st=None: ({}, None)),
        mock.patch("media_persistence._save_cloud_catalog", lambda catalog, *, st=None: (True, "")),
        mock.patch("media_storage._resolve_workspace_id", lambda *, st=None: "daniel"),
        mock.patch("media_storage._cloud_storage_enabled", lambda: False),
        mock.patch("media_storage.recording_local_abs_path", lambda ws, rel: ws_dir / rel),
    ], ws_dir


class _Library(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        patches, self.ws_dir = _fake_library(self.tmp.name)
        for p in patches:
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        shutil.rmtree(Path(_DATA) / "workspaces", ignore_errors=True)

    # ---- the musician's actions, through the real code paths
    @staticmethod
    def fresh(song: str = "Tenor Madness") -> dict:
        return {
            "_suite_active_workspace_id": "daniel",
            "active_catalog_pick_key": f"Jazz\x1f{song}",
            "active_song_title": song,
            "mt_tracks": {slot: None for slot in MULTITRACK_SLOTS},
            "mt_track_filenames": {},
            "mt_track_controls": {},
        }

    @staticmethod
    def record(ss: dict, slot: str, take: bytes, *, key: str = "C", volume: float = 1.0,
               mute: bool = False, solo: bool = False) -> None:
        """A take lands: into the session, stamped, and kept as a draft - as the recorder does."""
        ss["mt_tracks"][slot] = take
        ss["mt_track_filenames"][slot] = f"{slot[:3].lower()}.wav"
        ss[f"mt_layer_instrument_{slot}"] = "Piano" if slot == PIANO else "Tenor saxophone (Bb)"
        ss.setdefault("mt_layer_recording_keys", {})[slot] = key
        for prefix, value in (("mt_vol_", volume), ("mt_mute_", mute), ("mt_solo_", solo)):
            ss[f"{prefix}{slot}"] = value
        ss["mt_track_controls"][slot] = {"volume": volume, "delay": 0.0, "mute": mute, "solo": solo}
        assert drafts.write_draft(ss, slot, take)["ok"]

    def save(self, ss: dict, name: str, mode: str) -> str:
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ok, mid, err = save_multitrack_session_with_notes(
            ss, project_name=name, song_title=ss["active_song_title"], save_mode=mode)
        self.assertTrue(ok, err)
        return mid

    def reopen(self, mid: str, song: str = "Tenor Madness") -> dict:
        """Open a saved project in a new session, then let the page restore drafts as it does."""
        from media_multitrack_catalog import load_multitrack_project_from_catalog

        ss = self.fresh(song)
        with mock.patch("multitrack_project_key_restore.restore_practice_key_for_project", lambda *a, **k: None):
            ok, msg = load_multitrack_project_from_catalog(ss, mid, load_audio=True)
        self.assertTrue(ok, msg)
        self.page_restores_layers(ss)
        return ss

    @staticmethod
    def page_restores_layers(ss: dict) -> None:
        """What the Multitrack page does on each run, in its order (app: restore_drafts ... adopt)."""
        from multitrack_takes import adopt_restored_layers_as_saved
        from multitrack_work_state import keep_saved_after_restore, stamp_is_current

        was_current = stamp_is_current(ss)
        drafts.restore_drafts(ss, MULTITRACK_SLOTS)
        adopt_restored_layers_as_saved(ss, MULTITRACK_SLOTS)
        keep_saved_after_restore(ss, was_current, MULTITRACK_SLOTS)

    @staticmethod
    def row(mid: str) -> dict:
        from media_persistence import load_media_catalog

        rows = load_media_catalog().get("multitrack_sessions") or []
        return next(r for r in rows if r.get("multitrack_id") == mid)

    @staticmethod
    def layers(ss: dict) -> dict:
        return {s: bytes(v) for s, v in (ss.get("mt_tracks") or {}).items() if v}

    def two_projects(self):
        """'One' = Piano in C. Then a Sax take, volume 40 %, reverb on, Save as a new project 'Two'."""
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE, volume=0.9)
        one = self.save(ss, "TM one", "new")
        self.record(ss, SAX, SAX_TAKE, volume=0.4, mute=True)
        ss["mt_mix_reverb_on"] = True
        ss["mt_mix_reverb_amount"] = 0.6
        ss["mt_backing_mute"] = True
        before = json.dumps(self.row(one), sort_keys=True, default=str)
        two = self.save(ss, "TM two", "new")
        return ss, one, two, before


class A_TheOriginalIsUnchanged(_Library):
    def test_saving_as_new_does_not_modify_the_original_row(self):
        _ss, one, two, before = self.two_projects()
        self.assertNotEqual(one, two)
        self.assertEqual(json.dumps(self.row(one), sort_keys=True, default=str), before)

    def test_reopening_the_original_brings_back_only_its_own_recording(self):
        _ss, one, _two, _ = self.two_projects()
        ss = self.reopen(one)
        self.assertEqual(self.layers(ss), {PIANO: PIANO_TAKE})

    def test_a_restored_unsaved_take_still_counts_as_a_change(self):
        from multitrack_work_state import WORK_LOADED_CHANGED, classify_work

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "TM one", "new")
        self.record(ss, SAX, SAX_TAKE)              # recorded, never saved; then the app restarts
        ss = self.reopen(one)
        self.assertEqual(self.layers(ss), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})
        self.assertEqual(classify_work(ss), WORK_LOADED_CHANGED)

    def test_the_reopened_original_has_no_unsaved_changes(self):
        from multitrack_work_state import WORK_SAVED_PROJECT, classify_work

        _ss, one, _two, _ = self.two_projects()
        ss = self.reopen(one)
        self.assertEqual(classify_work(ss), WORK_SAVED_PROJECT)

    def test_the_new_project_has_both_recordings(self):
        _ss, _one, two, _ = self.two_projects()
        ss = self.reopen(two)
        self.assertEqual(self.layers(ss), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})


class B_DraftsBelongToTheNewProject(_Library):
    def test_the_new_take_is_filed_under_the_new_project_and_saved(self):
        ss, one, two, _ = self.two_projects()
        raw, meta, why = drafts.read_draft(ss, SAX)          # ss is now 'Two'
        self.assertEqual(raw, SAX_TAKE, why)
        self.assertTrue(meta["saved"])
        self.assertEqual(meta["filed_from_project"], one)
        self.assertEqual(ss["_mt_last_draft_refile"]["removed"], [SAX])

    def test_the_original_keeps_its_own_saved_recording_draft(self):
        ss, one, _two, _ = self.two_projects()
        self.assertIn(PIANO, ss["_mt_last_draft_refile"]["kept"])
        orig = self.fresh()
        orig["multitrack_catalog_active_id"] = one
        raw, _meta, _why = drafts.read_draft(orig, PIANO)
        self.assertEqual(raw, PIANO_TAKE)
        self.assertEqual(drafts.read_draft(orig, SAX)[0], None)

    def test_a_restart_does_not_bring_the_take_back_into_the_original(self):
        _ss, one, _two, _ = self.two_projects()
        # A restart: nothing in the session but which project was open.
        restarted = self.fresh()
        restarted["multitrack_catalog_active_id"] = one
        drafts.restore_drafts(restarted, MULTITRACK_SLOTS)
        self.assertNotIn(SAX, self.layers(restarted))

    def test_a_restart_in_the_new_project_brings_its_take_back_saved(self):
        from multitrack_takes import is_take_saved

        _ss, _one, two, _ = self.two_projects()
        restarted = self.fresh()
        restarted["multitrack_catalog_active_id"] = two
        drafts.restore_drafts(restarted, MULTITRACK_SLOTS)
        self.assertEqual(self.layers(restarted).get(SAX), SAX_TAKE)
        self.assertTrue(is_take_saved(restarted, SAX))

    def test_the_first_save_of_a_new_recording_takes_its_drafts_along(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        unsaved_identity = drafts.draft_identity(ss)
        one = self.save(ss, "TM one", "new")
        self.assertEqual(drafts.read_draft(ss, PIANO)[0], PIANO_TAKE)
        leftover = drafts._paths_for(unsaved_identity, PIANO)
        self.assertFalse(leftover[0].exists())
        self.assertEqual(self.row(one)["title"], "TM one")

    def test_save_changes_moves_nothing(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "TM one", "new")
        ss.pop("_mt_last_draft_refile", None)
        self.record(ss, SAX, SAX_TAKE)
        self.assertEqual(self.save(ss, "TM one", "update"), one)
        self.assertNotIn("_mt_last_draft_refile", ss)
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})


class C_SettingsStayPerProject(_Library):
    def test_volume_mute_and_solo(self):
        _ss, one, two, _ = self.two_projects()
        a, b = self.reopen(one), self.reopen(two)
        self.assertAlmostEqual(float(a.get(f"mt_vol_{PIANO}", 1.0)), 0.9)
        self.assertNotIn(SAX, self.layers(a))
        self.assertAlmostEqual(float(b.get(f"mt_vol_{SAX}")), 0.4)
        self.assertTrue(bool(b.get(f"mt_mute_{SAX}")))

    def test_reverb(self):
        _ss, one, two, _ = self.two_projects()
        a, b = self.reopen(one), self.reopen(two)
        self.assertFalse(a.get("mt_mix_reverb_on"))
        self.assertTrue(b.get("mt_mix_reverb_on"))
        self.assertAlmostEqual(float(b.get("mt_mix_reverb_amount")), 0.6)
        self.assertAlmostEqual(float(a.get("mt_mix_reverb_amount")), 0.25)

    def test_backing_mute(self):
        _ss, one, two, _ = self.two_projects()
        self.assertFalse(self.reopen(one).get("mt_backing_mute"))
        self.assertTrue(self.reopen(two).get("mt_backing_mute"))

    def test_a_new_project_starts_dry(self):
        from multitrack_session_persistence import start_new_multitrack_project

        ss, _one, _two, _ = self.two_projects()
        start_new_multitrack_project(ss, song_title="Tenor Madness")
        self.assertIs(ss["mt_mix_reverb_on"], False)            # SET off: a removed value comes back
        self.assertAlmostEqual(ss["mt_mix_reverb_amount"], 0.25)

    def test_a_project_saved_before_reverb_was_kept_opens_dry(self):
        from multitrack_mixer_state import apply_multitrack_transport_fields

        ss = {"mt_mix_reverb_on": True, "mt_mix_reverb_amount": 0.8}
        apply_multitrack_transport_fields(ss, {"mix_reverb_on": None, "mix_reverb_amount": None})
        self.assertFalse(ss["mt_mix_reverb_on"])
        self.assertAlmostEqual(ss["mt_mix_reverb_amount"], 0.25)


class D_ManyProjects(_Library):
    def test_three_projects_of_the_same_song_and_key(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "one", "new")
        self.record(ss, SAX, SAX_TAKE)
        two = self.save(ss, "two", "new")
        self.record(ss, SAX, SAX_TAKE_2)
        three = self.save(ss, "three", "new")
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})
        self.assertEqual(self.layers(self.reopen(three)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE_2})

    def test_projects_in_different_keys_keep_their_own_keys(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE, key="C")
        in_c = self.save(ss, "in C", "new")
        self.record(ss, PIANO, PIANO_TAKE_2, key="Bb")
        in_bb = self.save(ss, "in Bb", "new")
        keys = {mid: {t["slot"]: t["recording_concert_key"] for t in self.row(mid)["tracks"]} for mid in (in_c, in_bb)}
        self.assertEqual(keys[in_c], {PIANO: "C"})
        self.assertEqual(keys[in_bb], {PIANO: "Bb"})
        self.assertEqual(self.layers(self.reopen(in_c)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(in_bb)), {PIANO: PIANO_TAKE_2})

    def test_re_recording_a_layer_then_saving_as_new_leaves_the_original_layer(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "one", "new")
        self.record(ss, PIANO, PIANO_TAKE_2)
        two = self.save(ss, "two", "new")
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE_2})


class E_NoRecordingIsLost(_Library):
    def test_each_project_has_its_own_audio_files(self):
        _ss, one, two, _ = self.two_projects()
        for mid in (one, two):
            for t in self.row(mid)["tracks"]:
                self.assertIn(f"multitrack/{mid}/", str(t.get("local_path") or ""), (mid, t["slot"]))

    def test_deleting_the_original_keeps_the_new_project_whole(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        _ss, one, two, _ = self.two_projects()
        ok, _ = delete_catalog_multitrack_session(one)
        self.assertTrue(ok)
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})

    def test_deleting_the_new_project_keeps_the_original_whole(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        _ss, one, two, _ = self.two_projects()
        self.assertTrue(delete_catalog_multitrack_session(two)[0])
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})

    def test_save_as_new_with_a_layer_not_loaded_stores_its_own_copy(self):
        import media_multitrack_catalog as cat

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        self.save(ss, "one", "new")
        self.record(ss, SAX, SAX_TAKE)
        real = cat.resolve_multitrack_slot_bytes
        # The project still lists the Piano layer, but its audio could not be read from the session.
        with mock.patch.object(cat, "resolve_multitrack_slot_bytes",
                               lambda ss_, slot: None if slot == PIANO else real(ss_, slot)):
            two = self.save(ss, "two", "new")
        piano = next(t for t in self.row(two)["tracks"] if t["slot"] == PIANO)
        self.assertIn(f"multitrack/{two}/", str(piano.get("local_path") or ""))
        self.assertEqual((self.ws_dir / piano["local_path"]).read_bytes(), PIANO_TAKE)

    def test_a_file_another_project_points_at_is_never_deleted(self):
        from media_storage import delete_multitrack_session_files

        shared = self.ws_dir / "media" / "multitrack" / "orig" / "t1.wav"
        shared.parent.mkdir(parents=True, exist_ok=True)
        shared.write_bytes(PIANO_TAKE)
        rel = "media/multitrack/orig/t1.wav"
        row = {"multitrack_id": "other", "workspace_id": "daniel",
               "tracks": [{"track_id": "t1", "slot": PIANO, "local_path": rel}]}
        delete_multitrack_session_files(row, keep_refs=frozenset({rel}))
        self.assertTrue(shared.exists())
        delete_multitrack_session_files(row)
        self.assertFalse(shared.exists())


class F_RefileRules(_Library):
    """The draft-store rule on its own."""

    def _two_identities(self):
        ss = self.fresh()
        ss["multitrack_catalog_active_id"] = "A"
        self.record(ss, SAX, SAX_TAKE)
        before = drafts.draft_identity(ss)
        ss["multitrack_catalog_active_id"] = "B"
        return ss, before

    def test_same_project_is_a_no_op(self):
        ss = self.fresh()
        ss["multitrack_catalog_active_id"] = "A"
        self.record(ss, SAX, SAX_TAKE)
        report = drafts.refile_drafts_after_save(ss, drafts.draft_identity(ss), MULTITRACK_SLOTS)
        self.assertEqual(report, {"filed": [], "kept": [], "removed": [], "left": []})

    def test_a_discarded_take_stays_discarded(self):
        ss = self.fresh()
        ss["multitrack_catalog_active_id"] = "A"
        self.record(ss, SAX, SAX_TAKE)
        drafts.discard_draft(ss, SAX)
        before = drafts.draft_identity(ss)
        ss["multitrack_catalog_active_id"] = "B"
        report = drafts.refile_drafts_after_save(ss, before, MULTITRACK_SLOTS)
        self.assertEqual(report["filed"], [])
        self.assertIsNone(drafts.read_draft(ss, SAX)[0])

    def test_a_draft_that_is_not_the_live_take_is_left_alone(self):
        ss, before = self._two_identities()
        ss["mt_tracks"][SAX] = SAX_TAKE_2
        report = drafts.refile_drafts_after_save(ss, before, MULTITRACK_SLOTS)
        self.assertEqual(report["left"], [SAX])
        self.assertTrue(drafts._paths_for(before, SAX)[0].exists())

    def test_when_ownership_cannot_be_checked_the_draft_is_kept(self):
        ss, before = self._two_identities()

        def boom(_slot, _raw):
            raise OSError("storage unreachable")

        report = drafts.refile_drafts_after_save(ss, before, MULTITRACK_SLOTS, belongs_to_previous=boom)
        self.assertEqual(report["kept"], [SAX])
        self.assertEqual(report["filed"], [SAX])
        self.assertTrue(drafts._paths_for(before, SAX)[0].exists())


class G_ReRecordingAfterSaveAsNew(_Library):
    def test_re_recording_in_the_original_leaves_the_new_project_unchanged(self):
        _ss, one, two, _ = self.two_projects()
        a = self.reopen(one)
        self.record(a, PIANO, PIANO_TAKE_2)
        self.assertEqual(self.save(a, "TM one", "update"), one)
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE_2})

    def test_re_recording_in_the_new_project_leaves_the_original_unchanged(self):
        _ss, one, two, _ = self.two_projects()
        b = self.reopen(two)
        self.record(b, PIANO, PIANO_TAKE_2)
        self.record(b, SAX, SAX_TAKE_2)
        self.assertEqual(self.save(b, "TM two", "update"), two)
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE_2, SAX: SAX_TAKE_2})

    def test_names_and_recorded_keys_stay_with_each_project(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE, key="C")
        one = self.save(ss, "TM in C", "new")
        self.record(ss, SAX, SAX_TAKE, key="Bb")
        two = self.save(ss, "TM in Bb", "new")
        self.assertEqual(self.row(one)["title"], "TM in C")
        self.assertEqual(self.row(two)["title"], "TM in Bb")
        self.assertEqual({t["slot"]: t["recording_concert_key"] for t in self.row(one)["tracks"]}, {PIANO: "C"})
        self.assertEqual({t["slot"]: t["recording_concert_key"] for t in self.row(two)["tracks"]},
                         {PIANO: "C", SAX: "Bb"})


class H_OlderProjectsThatAlreadyShareFiles(_Library):
    """A project saved as new before this fix may point at its original's audio file."""

    def legacy_pair(self):
        from media_persistence import add_multitrack_session

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "Old one", "new")
        copy = {k: v for k, v in self.row(one).items() if k not in ("multitrack_id", "created_at", "updated_at")}
        copy["title"] = "Old two"
        two = add_multitrack_session(None, copy)["multitrack_id"]
        shared = self.row(one)["tracks"][0]["local_path"]
        self.assertEqual(self.row(two)["tracks"][0]["local_path"], shared)   # the old shape
        return one, two, self.ws_dir / shared

    def test_both_still_open_with_their_audio(self):
        one, two, _f = self.legacy_pair()
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE})

    def test_re_recording_the_original_does_not_overwrite_the_shared_file(self):
        one, two, shared = self.legacy_pair()
        a = self.reopen(one)
        self.record(a, PIANO, PIANO_TAKE_2)
        self.save(a, "Old one", "update")
        self.assertEqual(shared.read_bytes(), PIANO_TAKE)
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE_2})

    def test_re_recording_the_copy_does_not_touch_the_original(self):
        one, two, shared = self.legacy_pair()
        b = self.reopen(two)
        self.record(b, PIANO, PIANO_TAKE_2)
        self.save(b, "Old two", "update")
        self.assertEqual(shared.read_bytes(), PIANO_TAKE)
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE_2})

    def test_deleting_the_original_keeps_the_shared_file_for_the_copy(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        one, two, shared = self.legacy_pair()
        self.assertTrue(delete_catalog_multitrack_session(one)[0])
        self.assertTrue(shared.exists())
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE})

    def test_deleting_the_copy_keeps_the_original_whole(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        one, two, shared = self.legacy_pair()
        self.assertTrue(delete_catalog_multitrack_session(two)[0])
        self.assertTrue(shared.exists())
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})

    def test_the_file_goes_only_when_no_project_uses_it(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        one, two, shared = self.legacy_pair()
        delete_catalog_multitrack_session(one)
        self.assertTrue(shared.exists())
        delete_catalog_multitrack_session(two)
        self.assertFalse(shared.exists())


class I_FailedAndInterruptedSaves(_Library):
    def _failing_catalog(self):
        import media_persistence as mp

        def fail(catalog, *, st=None):
            mp._LAST_SAVE.ok = False
            return {"ok": False, "error": "disk full"}

        self.addCleanup(lambda: setattr(mp._LAST_SAVE, "ok", True))
        return mock.patch("media_persistence.save_media_catalog", fail)

    def test_a_failed_save_as_new_says_so_and_moves_nothing(self):
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "TM one", "new")
        ss.pop("_mt_last_draft_refile", None)          # left by that first, successful save
        self.record(ss, SAX, SAX_TAKE)
        with self._failing_catalog():
            ok, mid, err = save_multitrack_session_with_notes(
                ss, project_name="TM two", song_title="Tenor Madness", save_mode="new")
        self.assertFalse(ok)
        self.assertEqual(err, "catalog_save_failed")
        self.assertEqual(ss["multitrack_catalog_active_id"], one)
        self.assertEqual(drafts.read_draft(ss, SAX)[0], SAX_TAKE)       # still this session's work
        self.assertNotIn("_mt_last_draft_refile", ss)
        self.assertEqual(self.layers(self.reopen(one)).get(PIANO), PIANO_TAKE)

    def test_a_failed_first_save_keeps_the_unsaved_recording(self):
        from media_multitrack_catalog import save_multitrack_session_with_notes

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        with self._failing_catalog():
            ok, _mid, _err = save_multitrack_session_with_notes(
                ss, project_name="TM one", song_title="Tenor Madness", save_mode="new")
        self.assertFalse(ok)
        self.assertNotIn("multitrack_catalog_active_id", ss)
        self.assertEqual(drafts.read_draft(ss, PIANO)[0], PIANO_TAKE)

    def test_an_interrupted_move_leaves_two_copies_never_none(self):
        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "TM one", "new")
        self.record(ss, SAX, SAX_TAKE)
        with mock.patch("multitrack_draft_store._remove", side_effect=RuntimeError("power cut")):
            two = self.save(ss, "TM two", "new")
        self.assertEqual(drafts.read_draft(ss, SAX)[0], SAX_TAKE)
        orig = self.fresh()
        orig["multitrack_catalog_active_id"] = one
        self.assertEqual(drafts.read_draft(orig, SAX)[0], SAX_TAKE)
        self.assertEqual(self.layers(self.reopen(two)), {PIANO: PIANO_TAKE, SAX: SAX_TAKE})

    def test_a_take_the_new_project_could_not_store_stays_unsaved_and_comes_back(self):
        import media_storage

        real = media_storage.persist_track_audio

        def sax_fails(st, mid, tid, audio, **kw):
            if bytes(audio) == SAX_TAKE:
                return {"ok": False, "error": "disk full", "playback_status": "upload_failed"}
            return real(st, mid, tid, audio, **kw)

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        self.save(ss, "TM one", "new")
        self.record(ss, SAX, SAX_TAKE)
        with mock.patch("media_multitrack_catalog.persist_track_audio", sax_fails):
            two = self.save(ss, "TM two", "new")
        _raw, meta, _why = drafts.read_draft(ss, SAX)
        self.assertFalse(meta["saved"])
        self.assertEqual(self.layers(self.reopen(two)).get(SAX), SAX_TAKE)

    def test_a_failed_delete_removes_no_audio(self):
        from media_multitrack_catalog import delete_catalog_multitrack_session

        ss = self.fresh()
        self.record(ss, PIANO, PIANO_TAKE)
        one = self.save(ss, "TM one", "new")
        path = self.ws_dir / self.row(one)["tracks"][0]["local_path"]
        with self._failing_catalog():
            ok, err = delete_catalog_multitrack_session(one)
        self.assertFalse(ok)
        self.assertTrue(path.exists())
        self.assertEqual(self.layers(self.reopen(one)), {PIANO: PIANO_TAKE})


class J_ARestartDoesNotMakeAProjectLookChanged(_Library):
    """A restart keeps only what is persisted: the page snapshot plus a few session keys."""

    PERSISTED_SESSION_KEYS = ("mt_tracks", "mt_track_filenames", "mixed_track_wav", "_mt_work_stamp")

    def restarted(self, ss: dict) -> dict:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(ss, "multitrack")
        snap = dict((ss.get("_studio_page_snapshots") or {}).get("multitrack") or {})
        fresh = self.fresh()
        fresh.update(snap)
        for key in self.PERSISTED_SESSION_KEYS:
            if key in ss:
                fresh[key] = ss[key]
        return fresh

    def test_a_reopened_project_still_reads_saved_after_a_restart(self):
        from multitrack_work_state import WORK_SAVED_PROJECT, classify_work

        _ss, _one, two, _ = self.two_projects()
        ss = self.reopen(two)
        self.assertEqual(classify_work(ss), WORK_SAVED_PROJECT)
        after = self.restarted(ss)
        self.page_restores_layers(after)
        self.assertEqual(classify_work(after), WORK_SAVED_PROJECT)

    def test_unsaved_work_still_reads_changed_after_a_restart(self):
        from multitrack_work_state import WORK_LOADED_CHANGED, classify_work

        _ss, _one, two, _ = self.two_projects()
        ss = self.reopen(two)
        self.record(ss, SAX, SAX_TAKE_2)
        after = self.restarted(ss)
        self.page_restores_layers(after)
        self.assertEqual(classify_work(after), WORK_LOADED_CHANGED)

    def test_each_layers_instrument_and_take_marks_are_kept_with_the_page(self):
        from studio_page_persistence import _PAGE_LOCAL_PREFIXES

        for prefix in ("mt_layer_instrument_", "mt_take_saved_", "mt_take_nonce_"):
            self.assertIn(prefix, _PAGE_LOCAL_PREFIXES["multitrack"])

class K_ReverbBelongsToItsProject(_Library):
    def test_a_project_reached_another_way_does_not_inherit_reverb(self):
        from multitrack_mixer_state import reverb_follows_project

        ss, _one, two, _ = self.two_projects()             # B is open with reverb on
        self.assertFalse(reverb_follows_project(ss))
        self.assertTrue(ss["mt_mix_reverb_on"])
        # A new working project (e.g. after a song switch): no saved project open any more.
        for key in ("multitrack_catalog_active_id", "_last_catalog_multitrack_id", "mt_hist_active_item"):
            ss.pop(key, None)
        self.assertTrue(reverb_follows_project(ss))
        self.assertIs(ss["mt_mix_reverb_on"], False)

    def test_opening_a_project_keeps_its_own_reverb(self):
        from multitrack_mixer_state import reverb_follows_project

        _ss, _one, two, _ = self.two_projects()
        b = self.reopen(two)
        self.assertFalse(reverb_follows_project(b))
        self.assertTrue(b["mt_mix_reverb_on"])

    def test_saving_as_new_keeps_the_reverb_just_chosen(self):
        from multitrack_mixer_state import reverb_follows_project

        ss, _one, _two, _ = self.two_projects()            # the save moved the session to B
        self.assertFalse(reverb_follows_project(ss))
        self.assertTrue(ss["mt_mix_reverb_on"])

    def test_after_a_restart_the_restored_reverb_is_kept(self):
        from multitrack_mixer_state import REVERB_PROJECT_KEY, reverb_follows_project

        ss, _one, _two, _ = self.two_projects()
        ss.pop(REVERB_PROJECT_KEY, None)                    # not persisted: first sight
        self.assertFalse(reverb_follows_project(ss))
        self.assertTrue(ss["mt_mix_reverb_on"])


if __name__ == "__main__":
    unittest.main()
