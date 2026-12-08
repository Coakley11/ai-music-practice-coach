"""Multitrack "Record Your Instruments" (2026-12-03 redesign): instruments, not slots."""

from __future__ import annotations

import unittest

import multitrack_instruments as mi

SLOTS = ["Guitar", "Bass", "Piano / Keys", "Vocals", "Sax / winds", "Extra layer"]


class Adding(unittest.TestCase):
    def test_a_new_project_starts_with_the_musicians_own_instrument(self):
        ss = {}
        mi.ensure_first_instrument(ss, SLOTS, "Alto Sax")
        self.assertEqual(ss[mi.ADDED_KEY], ["Sax / winds"])
        self.assertEqual(ss["mt_name_Sax / winds"], "Alto Sax")
        self.assertEqual(ss["mt_layer_instrument_Sax / winds"], "Alto saxophone (Eb)")
        self.assertEqual(mi.active_slot(ss, SLOTS), "Sax / winds")

    def test_the_same_instrument_twice_is_numbered(self):
        ss = {}
        a = mi.add_instrument(ss, "Alto saxophone (Eb)", SLOTS)
        b = mi.add_instrument(ss, "Alto saxophone (Eb)", SLOTS)
        self.assertNotEqual(a, b)
        self.assertEqual((ss[f"mt_name_{a}"], ss[f"mt_name_{b}"]), ("Alto Sax 1", "Alto Sax 2"))
        c = mi.add_instrument(ss, "Alto saxophone (Eb)", SLOTS)
        self.assertEqual(ss[f"mt_name_{c}"], "Alto Sax 3")
        self.assertEqual(ss[mi.ACTIVE_KEY], c, "the instrument just added is the one to record")

    def test_a_name_the_musician_typed_is_never_renumbered(self):
        ss = {}
        a = mi.add_instrument(ss, "Guitar", SLOTS)
        ss[f"mt_name_{a}"] = "Rhythm"
        b = mi.add_instrument(ss, "Guitar", SLOTS)
        self.assertEqual((ss[f"mt_name_{a}"], ss[f"mt_name_{b}"]), ("Rhythm", "Guitar"))

    def test_six_at_most(self):
        ss = {}
        for _ in range(6):
            self.assertIsNotNone(mi.add_instrument(ss, "Bb Clarinet", SLOTS))
        self.assertIsNone(mi.add_instrument(ss, "Bb Clarinet", SLOTS))
        self.assertEqual(len(ss[mi.ADDED_KEY]), 6)

    def test_an_instrument_takes_its_natural_slot_when_free(self):
        ss = {}
        self.assertEqual(mi.add_instrument(ss, "Bass", SLOTS), "Bass")
        self.assertEqual(mi.add_instrument(ss, "Bass", SLOTS), "Guitar", "then any free slot")


class WhatIsShown(unittest.TestCase):
    def test_a_slot_with_audio_is_always_shown(self):
        ss = {"mt_tracks": {"Vocals": b"x" * 600}}   # e.g. an older project
        self.assertEqual(mi.added_slots(ss, SLOTS), ["Vocals"])

    def test_empty_slots_are_not_shown(self):
        self.assertEqual(mi.added_slots({"mt_tracks": {s: None for s in SLOTS}}, SLOTS), [])

    def test_removing_an_instrument(self):
        ss = {}
        a = mi.add_instrument(ss, "Guitar", SLOTS)
        b = mi.add_instrument(ss, "Bass", SLOTS)
        ss["mt_track_controls"] = {a: {"layer_name": "Guitar"}}
        mi.remove_instrument(ss, a)
        self.assertEqual(ss[mi.ADDED_KEY], [b])
        self.assertNotIn(f"mt_name_{a}", ss)
        self.assertNotIn(a, ss["mt_track_controls"])
        self.assertEqual(mi.active_slot(ss, SLOTS), b)

    def test_the_open_instrument_defaults_to_the_first_still_to_record(self):
        ss = {"mt_tracks": {"Guitar": b"x" * 600}, mi.ADDED_KEY: ["Guitar", "Bass"]}
        self.assertEqual(mi.active_slot(ss, SLOTS), "Bass")


class Editors(unittest.TestCase):
    def test_an_editor_starts_from_the_saved_value_and_writes_back_to_it(self):
        ss = {"mt_name_Guitar": "Lead"}
        key = mi.sync_editor(ss, "mt_name_", "Guitar", "Guitar")
        self.assertEqual(ss[key], "Lead")
        ss[key] = "Lead guitar"
        mi.commit_editor(ss, "mt_name_", "Guitar")
        self.assertEqual(ss["mt_name_Guitar"], "Lead guitar")

    def test_numbering(self):
        self.assertEqual(mi.numbered_names([], "Alto Sax"), ("Alto Sax", {}))
        self.assertEqual(mi.numbered_names(["Alto Sax"], "Alto Sax"), ("Alto Sax 2", {0: "Alto Sax 1"}))
        self.assertEqual(mi.numbered_names(["Alto Sax 1", "Alto Sax 2"], "Alto Sax"), ("Alto Sax 3", {}))
        self.assertEqual(mi.numbered_names(["Guitar"], "Alto Sax"), ("Alto Sax", {}))

    def test_practice_instruments_map_to_chartable_ones(self):
        self.assertEqual(mi.instrument_for_practice("Tenor Sax"), "Tenor saxophone (Bb)")
        self.assertEqual(mi.instrument_for_practice("Electric Guitar"), "Guitar")
        self.assertEqual(mi.instrument_for_practice("Clarinet"), "Bb Clarinet")
        self.assertEqual(mi.instrument_for_practice(""), "Guitar")


class TimingNote(unittest.TestCase):
    """The line under a take says, in a musician's words, whether it lines up with the backing."""

    JARGON = ("clock", "Align control", "compatibility", "NOT time-aligned", "kHz", "layer")

    def _note(self, source):
        from multitrack_live_recorder import record_unsynchronized_take, take_timing

        state: dict = {}
        record_unsynchronized_take(state, "Guitar", source=source)
        return mi.plain_timing_note(take_timing(state, "Guitar"))

    def test_an_older_project_with_no_timing_says_nothing(self):
        self.assertEqual(mi.plain_timing_note({}), ("", ""))
        self.assertEqual(mi.plain_timing_note(None), ("", ""))

    def test_unmeasured_takes_warn_and_point_at_fine_tune_timing(self):
        from multitrack_live_recorder import SOURCE_BASIC_RECORDER, SOURCE_UPLOAD

        for source in (SOURCE_UPLOAD, SOURCE_BASIC_RECORDER):
            level, text = self._note(source)
            self.assertEqual(level, "warn", source)
            self.assertIn("Fine-tune timing", text)
            for word in self.JARGON:
                self.assertNotIn(word, text, (source, word))

    def test_a_lined_up_take_says_so_briefly(self):
        from unittest import mock

        with mock.patch("multitrack_live_recorder.sync_state", return_value={"synchronized": True}):
            level, text = mi.plain_timing_note({"source": "shared-clock"})
        self.assertEqual(level, "ok")
        self.assertEqual(text, "Lined up with the backing automatically.")


if __name__ == "__main__":
    unittest.main()
