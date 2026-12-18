"""A Multitrack mix sent to AI Coaching keeps its own audio, whatever happens to the analysis (synthetic data only).

Owner's requirements of 2026-12-11, end to end through the real save and delete code; only the database, the file store
and the audio upload are stand-ins:
1. the mix keeps its audio after it is sent to AI Coaching and the analysis is saved;
2. deleting the analysis never deletes the mix's audio;
3. a failed copy of the audio never leaves the analysis owning the mix's file (each of the three ways a copy can fail);
4. deleting the mix keeps audio an older analysis still refers to;
5. an analysis with its own copy is deleted with that copy, as normal;
6. a file is deleted only when no current entry refers to it, including one another device saved meanwhile.
"""
from __future__ import annotations

from unittest import mock

import media_multitrack_export_catalog as ex
import media_persistence as media
import media_upload_catalog as up
import suite_workspace as sw
import tests.test_deleting_never_removes_shared_audio as shared  # module import: pytest would collect an imported class again

MIX = shared.MIX

AUDIO = b"RIFF synthetic mix audio"


def own_copy(rid: str) -> str:
    return f"bucket/recordings/{rid}.wav"


class MixSentToAiCoaching(shared.Deleting):
    # The shared Deleting tests are not repeated here.
    for _name in [n for n in dir(shared.Deleting) if n.startswith("test_")]:
        locals()[_name] = None
    del _name

    def setUp(self) -> None:
        super().setUp()
        # every layer names the account's rows the same, whatever workspace an earlier test file left on disk
        p = mock.patch.object(sw, "scoped_cloud_app_id", lambda app_id, workspace_id=None: app_id)
        p.start()
        self.addCleanup(p.stop)
        self.library(multitrack_exports=[self.export("mix-1", MIX)])
        self.copy_fails = ""  # "", "account" (the server keeps a temporary copy) or "both"

        def persist(st, rid, audio, **kwargs):  # the shapes media_storage.persist_recording_audio returns
            local = f"/srv/data/ws1/recordings/{rid}.wav"
            if self.copy_fails == "both":
                return {"ok": False, "local_path": None, "storage_ref": None, "storage_error": "disk full",
                        "playback_status": "upload_failed"}
            self.files.add(local)
            if self.copy_fails == "account":
                return {"ok": True, "local_path": local, "storage_ref": None, "storage_error": "Storage upload failed (503)",
                        "playback_status": "playable"}
            ref = own_copy(rid)
            self.files.add(ref)
            return {"ok": True, "local_path": local, "storage_ref": ref, "storage_error": None, "playback_status": "playable"}
        p = mock.patch.object(up, "persist_recording_audio", persist)
        p.start()
        self.addCleanup(p.stop)
        p = mock.patch.object(up, "_save_legacy_upload_history", lambda *a, **k: (True, "", ""))
        p.start()
        self.addCleanup(p.stop)

    # -- helpers ---------------------------------------------------------------------------------------------------
    def session(self, *, with_audio: bool = True) -> dict:
        ss = {"last_analysis_result": {"ok": True, "score": 1}, "last_analysis_source_label": "mix-1.wav",
              ex.ANALYSIS_EXPORT_HANDOFF_META_KEY: {"source": "multitrack_export", "export_id": "mix-1", "storage_ref": MIX,
                                                    "song_title": "Synthetic Song", "format": "wav"}}
        if with_audio:
            ss["last_analysis_audio"] = AUDIO
        return ss

    def save_analysis(self, **kwargs) -> tuple[bool, str, str]:
        ss = self.session(**kwargs)
        self.st.session_state = ss
        return up.save_upload_recording_with_notes(ss, title="Synthetic Song", st=self.st, save_mode="new")

    def stored(self, kind: str, ident: str) -> dict:
        key = {"uploaded_recordings": "recording_id", "multitrack_exports": "export_id"}[kind]
        rows = [r for r in self.db.rows[0]["payload"].get(kind) or [] if r.get(key) == ident and not r.get("deleted")]
        return rows[0] if rows else {}

    def assert_mix_intact(self) -> None:
        self.assertIn(MIX, self.files, "the mix's audio was deleted")
        self.assertEqual(self.stored("multitrack_exports", "mix-1").get("storage_ref"), MIX, "the mix entry lost its audio")

    # -- 1, 2, 5 ---------------------------------------------------------------------------------------------------
    def test_sending_a_mix_to_ai_coaching_leaves_the_mix_untouched(self) -> None:
        ok, rid, msg = self.save_analysis()
        self.assertEqual((ok, msg), (True, ""))
        self.assert_mix_intact()
        self.assertEqual(self.stored("uploaded_recordings", rid).get("storage_ref"), own_copy(rid),
                         "the analysis must refer to its own copy, never to the mix's file")

    def test_deleting_that_analysis_removes_its_own_copy_and_never_the_mix(self) -> None:
        _, rid, _ = self.save_analysis()
        self.assertEqual(up.delete_catalog_upload_recording(rid, st=self.st), (True, ""))
        self.assertEqual(self.stored("uploaded_recordings", rid), {})
        self.assertNotIn(own_copy(rid), self.files, "the analysis's own copy should go with it")
        self.assert_mix_intact()

    # -- 3: the three ways the copy can fail --------------------------------------------------------------------------
    def test_copy_cannot_be_stored_anywhere_the_analysis_does_not_take_the_mixs_file(self) -> None:
        self.copy_fails = "both"
        ok, rid, msg = self.save_analysis()
        self.assertEqual((ok, msg), (True, media.AUDIO_NOT_UPLOADED), "the user must be told the audio is not uploaded")
        self.assertNotEqual(self.stored("uploaded_recordings", rid).get("storage_ref"), MIX)
        self.assertEqual(up.delete_catalog_upload_recording(rid, st=self.st), (True, ""))
        self.assert_mix_intact()

    def test_copy_not_uploaded_to_the_account_the_analysis_does_not_take_the_mixs_file(self) -> None:
        self.copy_fails = "account"
        ok, rid, msg = self.save_analysis()
        self.assertEqual((ok, msg), (True, media.AUDIO_NOT_UPLOADED), "the user must be told the audio is not uploaded")
        self.assertNotEqual(self.stored("uploaded_recordings", rid).get("storage_ref"), MIX)
        self.assertEqual(up.delete_catalog_upload_recording(rid, st=self.st), (True, ""))
        self.assertNotIn(f"/srv/data/ws1/recordings/{rid}.wav", self.files, "its own temporary copy goes with it")
        self.assert_mix_intact()

    def test_no_audio_in_the_session_the_analysis_does_not_take_the_mixs_file(self) -> None:
        ok, rid, _ = self.save_analysis(with_audio=False)
        self.assertTrue(ok)
        self.assertNotEqual(self.stored("uploaded_recordings", rid).get("storage_ref"), MIX)
        self.assertEqual(up.delete_catalog_upload_recording(rid, st=self.st), (True, ""))
        self.assert_mix_intact()

    def test_first_save_reaches_the_account_and_the_second_does_not(self) -> None:
        # the entry is saved, then saving its own copy's reference fails: the account keeps the first version only
        self.db.before_write = [lambda: None, lambda: setattr(self.db, "fail_writes", 99)]
        ok, rid, msg = self.save_analysis()
        self.db.fail_writes = 0
        self.assertEqual((ok, msg), (False, media.NOT_IN_ACCOUNT))
        self.assertNotEqual(self.stored("uploaded_recordings", rid).get("storage_ref"), MIX,
                            "the account's copy of the analysis refers to the mix's file")
        self.use("B")  # another server, whose disk never had the analysis's own copy
        self.st.session_state = {}
        self.assertEqual(up.delete_catalog_upload_recording(rid, st=self.st), (True, ""))
        self.assert_mix_intact()

    # -- 4, 6 -------------------------------------------------------------------------------------------------------
    def test_deleting_the_mix_keeps_the_file_an_older_analysis_still_uses(self) -> None:
        self.library(multitrack_exports=[self.export("mix-1", MIX)], uploaded_recordings=[self.upload("older", MIX)])
        self.db.rows = self.db.rows[-1:]
        self.assertTrue(ex.delete_multitrack_export_entry(self.st, "mix-1"))
        self.assertEqual(self.stored("multitrack_exports", "mix-1"), {})
        self.assertEqual(self.stored("uploaded_recordings", "older").get("storage_ref"), MIX)
        self.assertIn(MIX, self.files, "the older analysis can no longer play")

    def test_a_mix_used_by_nothing_else_is_deleted_with_its_audio(self) -> None:
        self.assertTrue(ex.delete_multitrack_export_entry(self.st, "mix-1"))
        self.assertEqual(self.stored("multitrack_exports", "mix-1"), {})
        self.assertNotIn(MIX, self.files)

    def test_an_analysis_another_device_saved_meanwhile_keeps_the_mixs_file(self) -> None:
        real = media.save_media_catalog

        def other_device_saves_one(*a, **k):
            out = real(*a, **k)
            payload = self.db.rows[0]["payload"]
            payload.setdefault("uploaded_recordings", []).append(self.upload("elsewhere", MIX))
            self.db.rows[0]["updated_at"] = "2026-12-11T00:00:00+00:00"
            return out
        with mock.patch.object(media, "save_media_catalog", other_device_saves_one):
            self.assertTrue(ex.delete_multitrack_export_entry(self.st, "mix-1"))
        self.assertIn(MIX, self.files, "a file another device's analysis refers to was deleted")
