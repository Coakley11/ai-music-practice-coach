"""Deleting one saved item never removes audio that another saved item still uses (synthetic data only).

Reproduced on Dev 11505e3f and on 297b5b00: deleting an AI Coaching analysis made from a Multitrack mix deleted the mix's
audio when the analysis had kept the mix's file reference. The rule now: remove the entry first (confirmed), then delete
only files that NO current entry of ANY kind refers to, on a fresh read. If that read fails, no file is deleted.
"""
from __future__ import annotations

import copy
from types import SimpleNamespace
from unittest import mock

try:
    import media_file_use as use
except ImportError:  # lets these tests run, and fail, on a version without the repair
    use = SimpleNamespace(NOT_CONFIRMED="(the repaired message)")
import media_multitrack_catalog as mtc
import media_multitrack_export_catalog as ex
import media_persistence as media
import media_storage as storage
import media_tone_catalog as tone
import media_upload_catalog as up
import song_document_catalog as docs
from tests.test_saved_lists_never_lose_entries import Base

MIX, OWN, SHARED = "bucket/exports/mix-1.wav", "bucket/recordings/own.wav", "bucket/shared/one.wav"


class Deleting(Base):
    def setUp(self) -> None:
        super().setUp()
        self.files = {MIX, OWN, SHARED, "bucket/t/track.wav", "bucket/d/doc.pdf"}
        gone = lambda ref, *a, **k: (self.files.discard(str(ref)), "")[1]  # noqa: E731
        for target, name, fn in ((storage, "delete_recording_cloud", gone), (storage, "delete_recording_local", lambda ws, p, *a, **k: gone(p)),
                                 (storage, "song_document_key_belongs_to", lambda *a, **k: True)):
            p = mock.patch.object(target, name, fn)
            p.start()
            self.addCleanup(p.stop)
        self.st = SimpleNamespace(session_state={})

    def library(self, **kinds) -> None:
        self.seed(media.MEDIA_ITEM_TYPE, media.MEDIA_ITEM_KEY, {k: copy.deepcopy(v) for k, v in kinds.items()})

    def current(self, kind: str) -> list[str]:
        return [r.get("recording_id") or r.get("tone_take_id") or r.get("export_id") or r.get("multitrack_id") or r.get("document_id")
                for r in self.db.rows[0]["payload"].get(kind) or [] if not r.get("deleted")]

    @staticmethod
    def upload(rid, ref):
        return {"recording_id": rid, "storage_ref": ref, "song": rid, "updated_at": "2026-12-01T00:00:00+00:00"}

    @staticmethod
    def export(eid, ref):
        return {"export_id": eid, "storage_ref": ref, "export_name": eid, "updated_at": "2026-12-01T00:00:00+00:00"}

    def test_an_analysis_that_points_at_its_mix_keeps_the_mix(self) -> None:
        self.library(uploaded_recordings=[self.upload("analysis", MIX)], multitrack_exports=[self.export("mix-1", MIX)])
        self.assertEqual(up.delete_catalog_upload_recording("analysis", st=self.st), (True, ""))
        self.assertEqual((self.current("uploaded_recordings"), self.current("multitrack_exports")), ([], ["mix-1"]))
        self.assertIn(MIX, self.files, "deleting the analysis deleted the mix's audio")

    def test_a_new_analysis_of_a_mix_no_longer_takes_the_mixs_file(self) -> None:
        ss = {"last_analysis_result": {"ok": True, "score": 1}, "last_analysis_source_label": "mix.wav",
              ex.ANALYSIS_EXPORT_HANDOFF_META_KEY: {"source": "multitrack_export", "export_id": "mix-1", "storage_ref": MIX}}
        fields = up.build_upload_recording_fields(ss, st=SimpleNamespace(session_state=ss))
        self.assertEqual(fields.get("export_id"), "mix-1")
        self.assertNotIn("storage_ref", fields)

    def test_deleting_the_mix_while_an_analysis_still_uses_its_file(self) -> None:
        self.library(uploaded_recordings=[self.upload("analysis", MIX)], multitrack_exports=[self.export("mix-1", MIX)])
        self.assertTrue(ex.delete_multitrack_export_entry(self.st, "mix-1"))
        self.assertIn(MIX, self.files)
        self.assertEqual(up.delete_catalog_upload_recording("analysis", st=self.st), (True, ""))
        self.assertNotIn(MIX, self.files, "the last user of the file is gone, so the file goes too")

    def test_separately_stored_audio_is_deleted_with_its_entry(self) -> None:
        self.library(uploaded_recordings=[self.upload("u", OWN)], tone_takes=[{"tone_take_id": "t", "storage_ref": SHARED}])
        self.assertEqual(up.delete_catalog_upload_recording("u", st=self.st), (True, ""))
        self.assertTrue(tone.delete_tone_take_entry(self.st, "t"))
        self.assertEqual((OWN in self.files, SHARED in self.files), (False, False))

    def test_a_file_shared_across_kinds_is_kept_until_its_last_user_goes(self) -> None:
        self.library(uploaded_recordings=[self.upload("u", SHARED)], tone_takes=[{"tone_take_id": "t", "storage_ref": SHARED}],
                     song_documents=[{"document_id": "d", "storage_ref": SHARED, "sha256": "x", "workspace_id": "ws1"}])
        self.assertTrue(tone.delete_tone_take_entry(self.st, "t"))
        self.assertIn(SHARED, self.files)
        self.assertEqual(up.delete_catalog_upload_recording("u", st=self.st), (True, ""))
        self.assertIn(SHARED, self.files, "a song document still uses it")

    def test_a_project_keeps_a_track_that_an_analysis_uses(self) -> None:
        track = "bucket/t/track.wav"
        self.library(multitrack_sessions=[{"multitrack_id": "p", "workspace_id": "ws1", "tracks": [{"slot": "1", "storage_ref": track}]}],
                     uploaded_recordings=[self.upload("u", track)])
        self.assertEqual(mtc.delete_catalog_multitrack_session("p", st=self.st), (True, ""))
        self.assertIn(track, self.files)

    def test_entry_not_removed_means_no_audio_removed_and_the_user_is_told(self) -> None:
        self.library(uploaded_recordings=[self.upload("u", OWN)])
        self.db.fail_writes = 99
        ok, err = up.delete_catalog_upload_recording("u", st=self.st)
        self.assertEqual((ok, err), (False, use.NOT_CONFIRMED))
        self.assertIn(OWN, self.files)
        self.db.fail_writes = 0
        self.assertEqual(self.current("uploaded_recordings"), ["u"])

    def test_library_unreadable_after_the_removal_means_no_audio_deleted(self) -> None:
        self.library(uploaded_recordings=[self.upload("u", OWN)], tone_takes=[{"tone_take_id": "t", "storage_ref": SHARED}])
        real = media.save_media_catalog

        def then_reads_fail(*a, **k):
            out = real(*a, **k)
            self.db.fail_gets = 99
            return out
        with mock.patch.object(media, "save_media_catalog", then_reads_fail):
            self.assertEqual(up.delete_catalog_upload_recording("u", st=self.st), (True, ""))
        self.assertEqual(self.current("uploaded_recordings"), [])
        self.assertIn(OWN, self.files, "audio was deleted without knowing whether anything else uses it")

    def test_song_document_saved_elsewhere_meanwhile_keeps_the_shared_file(self) -> None:
        doc = "bucket/d/doc.pdf"
        self.library(song_documents=[{"document_id": "d1", "storage_ref": doc, "sha256": "x", "workspace_id": "ws1", "song_owner": "o"}])
        real_list = media.list_song_documents

        def other_device_adds_one(*a, **k):
            rows = real_list(*a, **k)
            payload = self.db.rows[0]["payload"]
            if len(payload["song_documents"]) == 1:  # another device saves the same sheet for a second song
                payload["song_documents"].append({"document_id": "d2", "storage_ref": doc, "sha256": "x", "workspace_id": "ws1"})
                self.db.rows[0]["updated_at"] = "2026-12-11T00:00:00+00:00"
            return rows
        with mock.patch.object(media, "list_song_documents", other_device_adds_one), \
                mock.patch("upload_workspace_guard.row_in_workspace", lambda *a, **k: True), mock.patch.object(docs, "_workspace_id", lambda **k: "ws1"):
            self.assertTrue(docs.delete_song_document("d1", st=self.st)["ok"])
        self.assertIn(doc, self.files)

    def test_a_project_that_cannot_be_removed_keeps_its_audio_and_says_so(self) -> None:
        track = "bucket/t/track.wav"
        self.library(multitrack_sessions=[{"multitrack_id": "p", "workspace_id": "ws1", "tracks": [{"slot": "1", "storage_ref": track}]}])
        self.db.fail_writes = 99
        self.assertEqual(mtc.delete_catalog_multitrack_session("p", st=self.st), (False, use.NOT_CONFIRMED))
        self.assertIn(track, self.files)

    def test_a_song_document_that_cannot_be_removed_keeps_its_file_and_says_so(self) -> None:
        doc = "bucket/d/doc.pdf"
        self.library(song_documents=[{"document_id": "d1", "storage_ref": doc, "sha256": "x", "workspace_id": "ws1", "song_owner": "o"}])
        self.db.fail_writes = 99
        with mock.patch("upload_workspace_guard.row_in_workspace", lambda *a, **k: True), mock.patch.object(docs, "_workspace_id", lambda **k: "ws1"):
            self.assertEqual(docs.delete_song_document("d1", st=self.st), {"ok": False, "error": use.NOT_CONFIRMED})
        self.assertIn(doc, self.files)

    def test_a_removal_that_failed_goes_up_with_the_next_save_even_after_a_reload(self) -> None:
        self.library(uploaded_recordings=[self.upload("u", OWN)], tone_takes=[{"tone_take_id": "t", "storage_ref": SHARED}])
        self.db.fail_writes = 99
        self.assertEqual(up.delete_catalog_upload_recording("u", st=self.st), (False, use.NOT_CONFIRMED))
        self.db.fail_writes = 0
        self.assertEqual(self.current("uploaded_recordings"), ["u"], "the account still has it")
        self.use("A")  # a reload: the same server, a new browser session
        self.st = SimpleNamespace(session_state={})
        listed = [r.get("recording_id") for r in media.normalize_uploaded_recordings(media.load_media_catalog(st=self.st)["uploaded_recordings"])]
        self.assertNotIn("u", listed, "the reload showed the removed entry again")
        self.assertTrue(tone.delete_tone_take_entry(self.st, "t"))  # the next save, of something else
        self.assertEqual((self.current("uploaded_recordings"), self.current("tone_takes")), ([], []))
        self.use("B")  # another device now sees it removed too
        self.st = SimpleNamespace(session_state={})
        listed = [r.get("recording_id") for r in media.normalize_uploaded_recordings(media.load_media_catalog(st=self.st)["uploaded_recordings"])]
        self.assertEqual(listed, [])
        self.assertIn(OWN, self.files, "its audio is left behind (unused, harmless), never deleted unconfirmed")
