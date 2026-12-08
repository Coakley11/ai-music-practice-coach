"""Multitrack project status (2026-12-03): "Not saved yet" / "Unsaved changes" / "Saved", from the actual state."""

from __future__ import annotations

import unittest
from unittest import mock

import multitrack_save_status as ss_mod
from multitrack_work_state import mark_project_saved, work_fingerprint

TAKE = b"RIFF" + b"\x01" * 4000


def session(**kw):
    s = {"mt_tracks": {"Guitar": TAKE, "Bass": None, "Piano / Keys": None, "Vocals": None, "Sax / winds": None,
                       "Extra layer": None}}
    s.update(kw)
    return s


def status(s):
    with mock.patch("multitrack_work_state._has_content", lambda st: any(v for v in st["mt_tracks"].values())):
        return ss_mod.project_status(s)


class Status(unittest.TestCase):
    def test_a_recording_in_no_project_is_not_saved_yet(self):
        self.assertEqual(status(session())["label"], "Not saved yet")

    def test_saved_then_changed(self):
        s = session(multitrack_catalog_active_id="p1")
        mark_project_saved(s)
        self.assertEqual(status(s)["label"], "Saved")
        s["mt_vol_Guitar"] = 0.5
        self.assertEqual(status(s)["label"], "Unsaved changes")

    def test_backing_and_download_choices_are_changes_too(self):
        s = session(multitrack_catalog_active_id="p1")
        mark_project_saved(s)
        s["mt_backing_mute"] = True
        self.assertEqual(status(s)["label"], "Unsaved changes")
        s["mt_backing_mute"] = False
        s["include_backing_mix"] = True
        self.assertEqual(status(s)["label"], "Unsaved changes")

    def test_a_project_just_opened_reads_saved_before_its_mixer_values_are_seeded(self):
        # A load stores the project's controls; the live keys are filled on the next run.
        s = session(multitrack_catalog_active_id="p1",
                    mt_track_controls={"Guitar": {"volume": 0.8, "mute": True, "solo": False, "delay": 0.1}})
        mark_project_saved(s)
        s.update({"mt_vol_Guitar": 0.8, "mt_mute_Guitar": True, "mt_solo_Guitar": False, "mt_delay_Guitar": 0.1})
        self.assertEqual(status(s)["label"], "Saved")

    def test_recordings_that_did_not_reach_the_account_are_not_called_saved(self):
        s = session(multitrack_catalog_active_id="p1", _mt_save_status_for="p1",
                    _mt_project_save_status={"cloud_enabled": True, "layers": {"Guitar": "server_only"}, "backing": ""})
        mark_project_saved(s)
        st = status(s)
        self.assertEqual((st["label"], st["tone"]), ("Not fully saved", "warn"))
        self.assertIn("Press Save project again", st["detail"])

    def test_no_account_storage_is_said_plainly(self):
        s = session(multitrack_catalog_active_id="p1", _mt_save_status_for="p1",
                    _mt_project_save_status={"cloud_enabled": False, "layers": {"Guitar": "server_only"}})
        mark_project_saved(s)
        self.assertEqual(status(s)["label"], "Saved in this app only")

    def test_another_projects_save_result_does_not_colour_this_one(self):
        s = session(multitrack_catalog_active_id="p2", _mt_save_status_for="p1",
                    _mt_project_save_status={"cloud_enabled": True, "layers": {"Guitar": "server_only"}})
        mark_project_saved(s)
        self.assertEqual(status(s)["label"], "Saved")

    def test_nothing_to_save_shows_nothing(self):
        s = session(); s["mt_tracks"]["Guitar"] = None
        self.assertEqual(status(s)["state"], "none")
        self.assertEqual(ss_mod.status_chip_html(status(s)), "")

    def test_the_fingerprint_is_stable_for_equal_values(self):
        a = session(mt_vol_Guitar=1)
        b = session(mt_vol_Guitar=1.0)
        self.assertEqual(work_fingerprint(a), work_fingerprint(b))


class SaveMessages(unittest.TestCase):
    def test_messages_name_the_instruments_and_say_what_to_do(self):
        from multitrack_project_audio_restore import project_save_message

        lvl, text = project_save_message({"cloud_enabled": True, "layers": {"Sax / winds": "server_only"},
                                          "names": {"Sax / winds": "Alto Sax 2"}}, "Saved")
        self.assertEqual(lvl, "error")
        self.assertIn("Alto Sax 2", text)
        self.assertIn("Press Save project again", text)
        lvl, text = project_save_message({"cloud_enabled": True, "layers": {"Guitar": "account"}}, "Saved")
        self.assertEqual(lvl, "success")
        for word in ("server", "cloud", "catalog", "session"):
            self.assertNotIn(word, text.lower())



class PlainWordsStep4And5(unittest.TestCase):
    """12-05 screenshot review: Step 5's backing-version choice used storage words and slot names, and Step 4
    repeated the same "can be lost if the app restarts" warning three times after a save."""

    JARGON = ("layer", "preparation", "export", "untick", "sax / winds")

    def test_the_backing_choice_names_the_instruments_in_plain_words(self):
        from multitrack_backing_versions import NO_BACKING, STATUS_CONFLICT, conflict_options, resolution_message

        ss = {"mt_name_Guitar": "Guitar", "mt_name_Sax / winds": "Alto Sax"}
        res = {"status": STATUS_CONFLICT, "slots_by_fp": {"fpA": ["Guitar"], "fpB": ["Sax / winds"]}}
        labels = dict(conflict_options(res, ss))
        self.assertEqual(labels["fpA"], "The one Guitar was recorded with")
        self.assertEqual(labels["fpB"], "The one Alto Sax was recorded with")
        self.assertEqual(labels[NO_BACKING], "No backing track")
        level, text = resolution_message(res, ss)
        self.assertEqual(level, "warning")
        for word in self.JARGON:
            self.assertNotIn(word, text.lower())
            for label in labels.values():
                self.assertNotIn(word, label.lower())

    def test_a_missing_backing_points_at_the_without_choice_not_an_old_checkbox(self):
        from multitrack_backing_versions import STATUS_MISSING, resolution_message

        res = {"status": STATUS_MISSING, "fp": "fpA", "slots_by_fp": {"fpA": ["Sax / winds"]}}
        _level, text = resolution_message(res, {"mt_name_Sax / winds": "Alto Sax"})
        self.assertIn("Alto Sax was recorded", text)
        self.assertIn("Without backing track", text)
        for word in self.JARGON:
            self.assertNotIn(word, text.lower())

    def test_saved_in_this_app_is_said_once(self):
        from multitrack_project_audio_restore import project_save_message

        level, text = project_save_message({"cloud_enabled": False, "layers": {"Guitar": "server_only"}}, "Project saved")
        self.assertEqual((level, text), ("info", "Project saved in this app."))   # the status above explains it

if __name__ == "__main__":
    unittest.main()
