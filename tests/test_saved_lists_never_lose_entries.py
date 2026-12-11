"""The Practice Log and the recordings index (with Tone takes) are each ONE cloud record: a save must never lose rows.

Reproduced on Dev 11505e3f with synthetic data: one failed read and one save left 1 of 5 log entries; two devices
dropped each other's entries; a deleted entry came back. The app reported success each time. Every test checks what is
STORED. The fake applies the real filters, the unique key and this session's read cache.
"""
from __future__ import annotations

import copy
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import media_persistence as media
import practice_log_persistence as plog
import practice_log_state as pstate
import studio_history_cloud as hist
import suite_storage_supabase as s

UID = "u-synthetic-1"


class FakeSaved:
    def __init__(self) -> None:
        self.rows: list[dict] = []
        self.fail_gets = self.fail_writes = self.lose_replies = 0
        self.before_write: list = []

    def __call__(self, method, path, *, cfg=None, params=None, json_body=None, prefer=""):
        params, method = dict(params or {}), method.upper()
        if path != "suite_saved_items":
            return []
        bucket, key = s._read_cache_bucket(), s._cache_key(method, path, params)
        if method == "GET":
            if key in bucket:
                return copy.deepcopy(bucket[key][1])
            if self.fail_gets:
                self.fail_gets -= 1
                raise RuntimeError("Supabase GET suite_saved_items failed (503)")
            rows = [copy.deepcopy(r) for r in self.rows if self._match(r, params)][: int(params.get("limit", 99))]
            bucket[key] = (1, copy.deepcopy(rows))
            return rows
        if self.before_write:
            self.before_write.pop(0)()
        if self.fail_writes:
            self.fail_writes -= 1
            raise RuntimeError("Supabase write failed (503)")
        out = []
        if method == "PATCH":
            for r in self.rows:
                if self._match(r, params):
                    r.update(copy.deepcopy(json_body))
                    out.append(r)
        else:
            ident = ("user_id", "app", "item_type", "item_key")
            old = next((r for r in self.rows if all(r[k] == json_body[k] for k in ident)), None)
            if old is None:
                self.rows.append(copy.deepcopy(json_body))
                out = [self.rows[-1]]
            elif "merge-duplicates" in prefer:
                old.update(copy.deepcopy(json_body))
                out = [old]
        if self.lose_replies:
            self.lose_replies -= 1
            raise ConnectionError("reply lost")  # the cache is only cleared after a reply, as in _request
        s._invalidate_read_cache_for_table(path)
        return copy.deepcopy(out)

    @staticmethod
    def _match(row, params) -> bool:
        for k, cond in params.items():
            if k in ("select", "limit", "order", "offset", "on_conflict"):
                continue
            op, _, arg = cond.partition(".")
            v = row.get(k)
            if op == "eq" and not (str(v).lower() == arg if isinstance(v, bool) else v is not None and str(v) == arg):
                return False
            if op == "is" and v is not None:
                return False
        return True


def entry(n: int, **extra) -> dict:
    t = f"2026-12-{n:02d}T10:00:00+00:00"
    return {"session_id": f"s{n}", "date": t[:10], "active_song": f"Song {n}", "duration_minutes": 10,
            "notes": f"my own note {n}", "created_at": t, "updated_at": t, **extra}


class Base(unittest.TestCase):
    def setUp(self) -> None:
        self.db = FakeSaved()
        s._read_cache_bucket().clear()
        self.addCleanup(s._read_cache_bucket().clear)
        self.home = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.home, True)
        self.use("A")
        for target, name, value in (
                (s, "_request", self.db), (s, "_scoped_user_id", lambda: UID), (s, "_scoped_storage_app", lambda a: a),
                (hist, "cloud_enabled", lambda *a, **k: True), (hist, "active_workspace_id", lambda **k: "ws1"),
                (plog, "_resolve_workspace_id", lambda **k: "ws1"), (media, "_resolve_workspace_id", lambda **k: "ws1"),
                (plog, "_local_path", lambda **k: self.home / self.device / "log.json"),
                (media, "_local_path", lambda **k: self.home / self.device / "media.json"),
                (media, "_cloud_authoritative", lambda: True), (plog, "_cloud_authoritative", lambda: True)):
            p = mock.patch.object(target, name, value)
            p.start()
            self.addCleanup(p.stop)

    def use(self, device: str) -> None:
        """Continue as another device: its own disk, its own read cache."""
        self.device = device
        s._read_cache_bucket().clear()

    def seed(self, item_type: str, item_key: str, payload: dict) -> None:
        self.db.rows.append({"user_id": UID, "app": "music", "item_type": item_type, "item_key": item_key, "title": "t",
                             "payload": {"workspace_id": "ws1", **payload}, "valid": True,
                             "updated_at": "2026-12-09T00:00:00+00:00"})


class PracticeLog(Base):
    def start(self, *entries) -> None:
        self.seed(plog.PRACTICE_LOG_ITEM_TYPE, plog.PRACTICE_LOG_ITEM_KEY, {"entries": list(entries)})

    def stored(self) -> list[str]:
        self.assertEqual(len(self.db.rows), 1)
        return sorted(e["session_id"] + ("-deleted" if e.get("deleted") else "") for e in self.db.rows[0]["payload"]["entries"])

    def test_one_failed_read_cannot_replace_the_log(self) -> None:
        self.start(*[entry(n) for n in range(1, 6)])
        before, ss = copy.deepcopy(self.db.rows), {}
        self.db.fail_gets = 99
        with self.assertRaises(RuntimeError) as told:
            pstate.add_practice_log_entry(ss, entry(6))
        self.assertEqual(self.db.rows, before, "a save after a failed read changed the stored log")
        self.assertIn("left unchanged", str(told.exception))
        self.assertIn("not in your account yet", str(told.exception))
        self.assertTrue(ss[plog.LOAD_ERROR_KEY])
        self.db.fail_gets = 0
        pstate.load_entries(ss)  # the cloud answers again: the waiting entry is uploaded, with nothing lost
        self.assertEqual(self.stored(), ["s1", "s2", "s3", "s4", "s5", "s6"])
        self.assertFalse(ss[plog.LOAD_ERROR_KEY])

    def failed_save(self) -> None:
        self.start(entry(1), entry(2))
        self.db.fail_gets = 99
        self.assertFalse(plog.save_practice_logs([entry(6)], st=SimpleNamespace(session_state={}))[0])
        self.db.fail_gets = 0
        self.assertEqual(self.stored(), ["s1", "s2"])

    def test_a_new_session_uploads_what_an_earlier_one_could_not(self) -> None:
        self.failed_save()
        s._read_cache_bucket().clear()
        ss: dict = {}  # nothing carried over but the file on the server's disk
        self.assertEqual(len(pstate.load_entries(ss)), 3)
        self.assertEqual(self.stored(), ["s1", "s2", "s6"])

    def test_after_a_cleared_disk_nothing_stored_is_harmed(self) -> None:
        self.failed_save()
        self.use("restarted server")
        self.assertEqual(len(pstate.load_entries({})), 2)  # the unsent entry is gone, as the message warned
        self.assertEqual(self.stored(), ["s1", "s2"])

    def test_loading_does_not_write_when_everything_is_stored(self) -> None:
        self.start(entry(1), entry(9, deleted=True, updated_at="2026-12-20T10:00:00+00:00"))
        plog._save_local_logs([entry(1), entry(9)])  # an old local copy of a deleted entry is not "unsent"
        before = copy.deepcopy(self.db.rows)
        plog.load_practice_logs(st=SimpleNamespace(session_state={}))
        self.assertEqual(self.db.rows, before)

    QUICK = {"active_song": "Song Q", "date": "2026-12-10", "duration_minutes": 30, "notes": "Quick save"}

    def press_save(self, ss, **fields) -> dict:
        return pstate.add_practice_log_entry(ss, {**self.QUICK, **fields})

    def song_q(self) -> list[dict]:
        return [e for e in self.db.rows[0]["payload"]["entries"] if e.get("active_song") == "Song Q"]

    def test_pressing_save_again_after_a_failure_makes_one_entry(self) -> None:
        for reload_between in (False, True):
            with self.subTest(new_session=reload_between):
                self.db.rows.clear()
                shutil.rmtree(self.home / self.device, True)
                s._read_cache_bucket().clear()
                self.start(entry(1))
                ss: dict = {}
                self.db.fail_gets = 999
                for _ in range(3):
                    with self.assertRaises(RuntimeError):
                        self.press_save(ss)
                    ss = {} if reload_between else ss
                self.db.fail_gets = 0
                self.press_save(ss)
                self.assertEqual(len(self.song_q()), 1)
                self.assertNotIn(plog.UNSENT_FIELD, str(self.db.rows))

    def test_two_real_sessions_with_the_same_setup_are_both_kept(self) -> None:
        self.start(entry(1))
        ss: dict = {}
        self.press_save(ss)
        self.press_save(ss)
        self.assertEqual(len(self.song_q()), 2)
        self.db.fail_gets = 999
        with self.assertRaises(RuntimeError):
            self.press_save(ss)
        self.db.fail_gets = 0
        pstate.load_entries({})  # uploaded by itself: the next press is a new session again
        self.press_save({})
        self.assertEqual(len(self.song_q()), 4)

    def test_lost_reply_then_another_devices_save_is_still_a_success(self) -> None:
        self.start(entry(1))
        real, done = self.db.__call__, []

        def lose_reply_then_other_device(method, path, **kw):
            out = real(method, path, **kw)
            if method == "PATCH" and not done:
                done.append(1)
                self.use("B")
                with mock.patch.object(s, "_request", real):
                    self.assertTrue(plog.save_practice_logs([entry(7)])[0])
                self.device = "A"
                raise ConnectionError("reply lost")
            return out
        with mock.patch.object(s, "_request", lose_reply_then_other_device):
            self.press_save({})
        self.assertEqual((len(self.song_q()), len(self.stored())), (1, 3))

    def test_retry_does_not_undo_a_deletion_or_edit_made_elsewhere(self) -> None:
        for change in ({"deleted": True}, {"notes": "edited on the phone"}):
            with self.subTest(change=change):
                self.db.rows.clear()
                shutil.rmtree(self.home / self.device, True)
                s._read_cache_bucket().clear()
                self.start(entry(1))
                real = self.db.__call__

                def stored_but_reported_failed(method, path, **kw):
                    out = real(method, path, **kw)
                    if method == "PATCH":
                        self.db.fail_gets = 999  # the answer is lost and so is the connection
                        raise ConnectionError("reply lost")
                    return out
                with mock.patch.object(s, "_request", stored_but_reported_failed), self.assertRaises(RuntimeError):
                    self.press_save({})
                self.db.fail_gets = 0
                s._read_cache_bucket().clear()
                self.assertEqual(len(self.song_q()), 1)
                sid = self.song_q()[0]["session_id"]
                self.song_q()[0].update(change, updated_at="2099-01-01T00:00:00+00:00")  # the phone, later
                if "deleted" in change:
                    with self.assertRaisesRegex(RuntimeError, "deleted on another device"):
                        self.press_save({})
                else:
                    self.press_save({})
                now = self.db.rows[0]["payload"]["entries"]
                self.assertEqual(sorted(e["session_id"] for e in now), sorted(["s1", sid]))
                self.assertEqual({k: next(e for e in now if e["session_id"] == sid).get(k) for k in change}, change)

    def test_recovery_right_after_the_failure_is_reported_as_saved(self) -> None:
        self.start(entry(1))
        ss: dict = {}
        self.db.fail_writes = 1
        self.press_save(ss)  # the write fails once; the reload that follows uploads the entry
        self.assertTrue(ss["_practice_log_last_save_ok"])
        self.assertEqual(len(self.song_q()), 1)

    def test_read_that_recovers_before_the_save(self) -> None:
        self.start(*[entry(n) for n in range(1, 6)])
        self.db.fail_gets = 1
        logs = plog.load_practice_logs()
        self.assertEqual(logs, [])
        ok, _err = plog.save_practice_logs(logs + [entry(6)])
        self.assertTrue(ok)
        self.assertEqual(self.stored(), ["s1", "s2", "s3", "s4", "s5", "s6"])

    def test_two_devices_keep_each_others_entries(self) -> None:
        self.start(entry(1), entry(2))
        a = plog.load_practice_logs()
        self.use("B")
        self.assertTrue(plog.save_practice_logs(plog.load_practice_logs() + [entry(7)])[0])
        self.use("A")
        self.assertTrue(plog.save_practice_logs(a + [entry(8)])[0])
        self.assertEqual(self.stored(), ["s1", "s2", "s7", "s8"])

    def test_a_save_landing_between_read_and_write_is_kept(self) -> None:
        self.start(entry(1))

        def other_device():
            self.use("B")
            self.assertTrue(plog.save_practice_logs([entry(7)])[0])
            self.device = "A"
        self.db.before_write.append(other_device)
        self.assertTrue(plog.save_practice_logs([entry(8)])[0])
        self.assertEqual(self.stored(), ["s1", "s7", "s8"])

    def test_two_first_saves(self) -> None:
        def other_device():
            self.use("B")
            self.assertTrue(plog.save_practice_logs([entry(7)])[0])
            self.device = "A"
        self.db.before_write.append(other_device)
        self.assertTrue(plog.save_practice_logs([entry(8)])[0])
        self.assertEqual(self.stored(), ["s7", "s8"])

    def test_a_deleted_entry_stays_deleted(self) -> None:
        self.start(entry(1), entry(9, deleted=True, updated_at="2026-12-20T10:00:00+00:00"))
        self.use("B")
        plog._save_local_logs([entry(9)])  # this disk still has it from before the deletion
        self.use("A")
        self.db.fail_gets = 99
        with self.assertRaises(RuntimeError):
            pstate.add_practice_log_entry({}, entry(6))
        self.db.fail_gets = 0
        self.use("B")
        pstate.add_practice_log_entry({}, entry(7))
        self.assertIn("s9-deleted", self.stored())
        self.assertNotIn("s9", self.stored())

    def test_failed_write_is_reported_and_lost_reply_is_recognised(self) -> None:
        self.start(entry(1))
        before = copy.deepcopy(self.db.rows)
        self.db.fail_writes = 1
        ok, err = plog.save_practice_logs([entry(2)])
        self.assertFalse(ok)
        self.assertIn("not in your account yet", err)
        self.assertEqual(self.db.rows, before)
        self.db.lose_replies = 1
        self.assertEqual(plog.save_practice_logs([entry(2)]), (True, ""))
        self.assertEqual(self.stored(), ["s1", "s2"])

    def test_notes_and_unknown_fields_survive(self) -> None:
        self.start(entry(1, what_went_well="tone", what_was_hard="bar 5", next_step="slow", future_field={"x": 1}))
        self.db.rows[0]["payload"]["future"] = "kept"
        plog.save_practice_logs([entry(2)])
        kept = next(e for e in self.db.rows[0]["payload"]["entries"] if e["session_id"] == "s1")
        self.assertEqual([kept[k] for k in ("notes", "what_went_well", "what_was_hard", "next_step", "future_field")],
                         ["my own note 1", "tone", "bar 5", "slow", {"x": 1}])
        self.assertEqual(self.db.rows[0]["payload"]["future"], "kept")

    def test_another_workspaces_or_unreadable_log_is_never_replaced(self) -> None:
        for payload in ({"workspace_id": "someone-else", "entries": [entry(1)]}, {"entries": "damaged"}):
            with self.subTest(payload=list(payload)):
                self.db.rows.clear()
                self.start()
                self.db.rows[0]["payload"].update(payload)
                before = copy.deepcopy(self.db.rows)
                self.assertFalse(plog.save_practice_logs([entry(2)])[0])
                self.assertEqual(self.db.rows, before)


class RecordingsIndex(Base):
    @staticmethod
    def take(n: int) -> dict:
        t = f"2026-12-{n:02d}T10:00:00+00:00"
        return {"tone_take_id": f"t{n}", "name": f"Tone {n}", "storage_path": f"p/{n}.wav", "created_at": t, "updated_at": t}

    def stored(self) -> int:
        self.assertEqual(len(self.db.rows), 1)
        return len(self.db.rows[0]["payload"]["tone_takes"])

    def save(self, *takes) -> bool:
        media.save_media_catalog({"tone_takes": list(takes)}, st=SimpleNamespace(session_state={}))
        return media.last_media_catalog_save_ok()

    def test_tone_takes_saved_on_two_devices_at_once_are_both_kept(self) -> None:
        self.seed(media.MEDIA_ITEM_TYPE, media.MEDIA_ITEM_KEY, {"tone_takes": [self.take(1)]})

        def other_device():
            self.use("B")
            self.assertTrue(self.save(self.take(2)))
            self.device = "A"
        self.db.before_write.append(other_device)
        self.assertTrue(self.save(self.take(3)))
        self.assertEqual(self.stored(), 3)

    def test_failed_read_leaves_the_index_unchanged_and_is_reported(self) -> None:
        self.seed(media.MEDIA_ITEM_TYPE, media.MEDIA_ITEM_KEY, {"tone_takes": [self.take(1), self.take(2)]})
        before = copy.deepcopy(self.db.rows)
        self.db.fail_gets = 99
        self.assertFalse(self.save(self.take(3)))
        self.assertEqual(self.db.rows, before)



class Screen:
    """Just enough Streamlit to press one button and read what the user is told."""

    def __init__(self, ss: dict, press: str) -> None:
        self.session_state, self.press, self.told, self.reran = ss, press, [], False

    def button(self, label, key="", **_k):
        return self.press in str(key)

    def columns(self, spec, **_k):
        return [self] * (spec if isinstance(spec, int) else len(spec))

    def rerun(self, **_k):
        self.reran = True
        raise StopIteration

    def text_area(self, *_a, **_k):
        return ""

    def __enter__(self):
        return self

    def __exit__(self, *_a):
        return False

    def __getattr__(self, name):
        if name in ("success", "error", "warning", "info", "toast"):
            return lambda text, **_k: self.told.append((name, str(text)))
        return lambda *a, **k: self


class SavedIsOnlySaidWhenTheAccountHasIt(Base):
    def tone(self, ss: dict, audio: dict) -> Screen:
        import media_tone_catalog as tone
        import tone_take_history_ui as ui

        screen = Screen(ss, "tone_save_btn")
        with mock.patch.object(tone, "persist_tone_take_audio", lambda *a, **k: audio), \
                mock.patch.object(tone, "build_tone_take_fields", lambda *a, **k: {"instrument": "Trumpet", "note": "C4"}):
            try:
                ui.render_pending_tone_save(screen, ss, key_prefix="k", instrument="Trumpet", display_key="C")
            except StopIteration:
                pass
        return screen

    def takes(self) -> list:
        return [t for r in self.db.rows for t in r["payload"].get("tone_takes") or []]

    def test_tone_take(self) -> None:
        import media_tone_catalog as tone

        ss = {tone._PENDING_TONE_AUDIO_KEY: b"x", tone._PENDING_TONE_RESULT_KEY: {"median_note": "C4"}}
        stored = {"storage_ref": "bucket/x.wav", "local_path": "x.wav", "playback_status": "playable"}
        self.db.fail_gets = 999
        for _ in range(2):
            told = self.tone(ss, stored).told
            self.assertFalse([m for m in told if "saved to your library" in m[1]], told)
            self.assertTrue([m for m in told if m[0] == "error" and "not in your account yet" in m[1]], told)
            self.assertTrue(tone.pending_tone_take_ready(ss), "the unsaved take disappeared from the screen")
        self.db.fail_gets = 0
        screen = self.tone(ss, stored)
        self.assertIn(("success", "Tone take saved to your library."), screen.told)
        self.assertEqual(len(self.takes()), 1, "retrying made a second take")
        self.assertFalse(tone.pending_tone_take_ready(ss))

    def test_tone_take_whose_audio_was_not_uploaded(self) -> None:
        import media_tone_catalog as tone

        for audio in ({"local_path": "x.wav", "storage_error": "503"}, {"storage_error": "persist_failed"}):
            ss = {tone._PENDING_TONE_AUDIO_KEY: b"x", tone._PENDING_TONE_RESULT_KEY: {"median_note": "C4"}}
            told = self.tone(ss, audio).told
            self.assertTrue([m for m in told if m[0] == "warning" and "audio could not be uploaded" in m[1]], told)
            self.assertFalse([m for m in told if m[1] == "Tone take saved to your library."], told)

    def test_upload_analysis(self) -> None:
        import media_upload_catalog as up

        ss: dict = {}
        st = SimpleNamespace(session_state=ss)
        ref = {"storage_ref": "bucket/u.wav", "local_path": "u.wav"}

        def save():
            with mock.patch.object(up, "build_upload_recording_fields", lambda *a, **k: {"song": "S"}), \
                    mock.patch.object(up, "_save_legacy_upload_history", lambda *a, **k: (False, "", "")), \
                    mock.patch.object(up, "_apply_storage_fields_to_recording",
                                      lambda st_, rid, *a, **k: up.update_uploaded_recording(st_, rid, dict(ref))):
                return up.save_upload_recording_with_notes(ss, title="S", st=st, save_mode="new")
        rows = lambda: [u for r in self.db.rows for u in r["payload"].get("uploaded_recordings") or []]  # noqa: E731
        self.db.fail_gets = 999
        for _ in range(2):
            ok, _rid, err = save()
            self.assertFalse(ok)
            self.assertIn("not in your account yet", err)
        self.db.fail_gets = 0
        self.assertEqual((save()[0], len(rows())), (True, 1))
        self.assertEqual((save()[0], len(rows())), (True, 2))  # a deliberate second copy is still possible
        ref.clear()
        ref.update(local_path="u.wav", storage_error="503")
        self.assertEqual(save()[2], media.AUDIO_NOT_UPLOADED)

    def uploads(self):
        """(save, stored songs) for the upload page; ``analyse`` puts another recording on screen."""
        import media_upload_catalog as up

        ss: dict = {}
        st = SimpleNamespace(session_state=ss)

        def analyse(name: str) -> None:
            up.clear_upload_analysis_saved_edit_state(ss)
            ss.update(last_analysis_result={"ok": True, "score": name}, last_analysis_source_label=f"{name}.wav",
                      last_analysis_audio=name.encode())

        def save(mode: str = "new"):
            song = ss["last_analysis_result"]["score"]
            with mock.patch.object(up, "build_upload_recording_fields", lambda *a, **k: {"song": song}), \
                    mock.patch.object(up, "_save_legacy_upload_history", lambda *a, **k: (False, "", "")), \
                    mock.patch.object(up, "_apply_storage_fields_to_recording", lambda st_, rid, *a, **k:
                                      up.update_uploaded_recording(st_, rid, {"storage_ref": "bucket/" + song})):
                return up.save_upload_recording_with_notes(ss, title="", st=st, save_mode=mode)
        songs = lambda: sorted(u["song"] for r in self.db.rows for u in r["payload"].get("uploaded_recordings") or [])  # noqa: E731
        return ss, analyse, save, songs

    def test_a_different_recording_never_replaces_one_that_is_waiting(self) -> None:
        _ss, analyse, save, songs = self.uploads()
        analyse("A")
        self.db.fail_gets = 999
        self.assertFalse(save()[0])
        self.db.fail_gets = 0
        analyse("B")
        self.assertTrue(save()[0])
        self.assertEqual(songs(), ["A", "B"])
        analyse("A")  # A again: still the one that was waiting, not a third row
        self.assertTrue(save()[0])
        self.assertEqual(songs(), ["A", "B"])

    def test_a_failed_update_does_not_swallow_the_next_new_copy(self) -> None:
        ss, analyse, save, songs = self.uploads()
        analyse("A")
        self.assertTrue(save()[0])
        self.db.fail_gets = 999
        self.assertFalse(save("update")[0])
        self.db.fail_gets = 0
        self.assertTrue(save("new")[0])
        self.assertEqual(songs(), ["A", "A"])

    def test_loading_a_saved_recording_in_between_keeps_the_waiting_one(self) -> None:
        import media_upload_catalog as up

        ss, analyse, save, songs = self.uploads()
        analyse("Old")
        old = save()[1]
        analyse("A")
        self.db.fail_gets = 999
        self.assertFalse(save()[0])
        self.db.fail_gets = 0
        analyse("Old")
        ss[up._ACTIVE_CATALOG_RECORDING_KEY] = old  # the saved recording is opened
        self.assertTrue(save("update")[0])
        analyse("C")
        self.assertTrue(save()[0])
        self.assertEqual(songs(), ["A", "C", "Old"])

    def test_mix_export(self) -> None:
        import media_multitrack_export_catalog as ex

        ss: dict = {}
        st = SimpleNamespace(session_state=ss)
        stored = {"ok": True, "cloud_ok": True, "local_ok": True, "storage_ref": "bucket/m.wav", "local_path": "m.wav"}

        def save(audio=b"RIFFmix"):
            with mock.patch.object(ex, "persist_mix_export_audio", lambda *a, **k: stored), \
                    mock.patch.object(ex, "build_multitrack_export_fields", lambda *a, **k: {"export_name": "Mix"}), \
                    mock.patch("multitrack_activity.report_export_saved", lambda *a, **k: None), \
                    mock.patch("multitrack_activity.saved_mix_facts", lambda *a, **k: {}):
                ok = ex.save_multitrack_export_from_session(ss, st=st, audio_bytes=audio, export_name="Mix")[0]
            return ok, ex.export_save_message(ss[ex._LAST_EXPORT_SAVE_STATUS_KEY], "Mix")
        rows = lambda: [u for r in self.db.rows for u in r["payload"].get("multitrack_exports") or []]  # noqa: E731
        self.db.fail_gets = 999
        for _ in range(2):
            ok, (level, text) = save()
            self.assertEqual((ok, level), (False, "error"))
            self.assertIn("not in your account yet", text)
        self.db.fail_gets = 0
        ok, (level, _text) = save()
        self.assertEqual((ok, level, len(rows())), (True, "success", 1))

    def test_practice_log_deletion(self) -> None:
        self.seed(plog.PRACTICE_LOG_ITEM_TYPE, plog.PRACTICE_LOG_ITEM_KEY, {"entries": [entry(1), entry(2)]})
        ss: dict = {}
        pstate.load_entries(ss)
        before = copy.deepcopy(self.db.rows)
        self.db.fail_writes = 99
        self.assertFalse(pstate.delete_practice_log_entry(ss, "s1"), "a deletion the account did not accept was confirmed")
        self.assertEqual(self.db.rows, before)
        self.db.fail_writes = 0
        ss = {}
        self.assertEqual([e["session_id"] for e in pstate.load_entries(ss)], ["s2"])  # carried out on the next load
        self.assertTrue(next(e for e in self.db.rows[0]["payload"]["entries"] if e["session_id"] == "s1")["deleted"])
        self.assertTrue(pstate.delete_practice_log_entry(ss, "s2"))

    def test_practice_log_edit_when_cloud_and_disk_both_fail(self) -> None:
        self.seed(plog.PRACTICE_LOG_ITEM_TYPE, plog.PRACTICE_LOG_ITEM_KEY, {"entries": [entry(1)]})
        ss: dict = {}
        pstate.load_entries(ss)
        self.db.fail_writes = 1
        with mock.patch.object(plog, "_save_local_logs", lambda *a, **k: (0, "disk full")):
            pstate.update_practice_log_entry(ss, "s1", {"notes": "edited"})
        self.assertEqual(self.db.rows[0]["payload"]["entries"][0]["notes"], "my own note 1")
        self.assertIs(ss["_practice_log_last_save_ok"], False, "an edit stored nowhere was reported as saved")


if __name__ == "__main__":
    unittest.main()
