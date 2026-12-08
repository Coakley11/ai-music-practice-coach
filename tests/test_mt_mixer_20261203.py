"""Multitrack Listen and Mix (2026-12-03 redesign): the Python side of the live mixer.

The mixer component sends each change back; ``apply_mixer_value`` writes it into the session keys the rest of
Multitrack already reads (mt_vol_/mt_mute_/mt_solo_, mt_backing_volume) plus the backing's new Mute / Solo, so the
saved project and the download follow what the musician set while listening.
"""

from __future__ import annotations

import unittest

import multitrack_mixer as mm
from multitrack_mixer_state import (
    apply_multitrack_transport_fields,
    gather_multitrack_transport_fields,
)


def _value(mount="m1", seq=1, **controls):
    return {"mount": mount, "seq": seq, "controls": controls, "metronome": False}


class ListeningRule(unittest.TestCase):
    def test_everything_is_heard_by_default(self):
        c = {"backing": {"volume": 0.75}, "Guitar": {"volume": 1.0}, "Bass": {"volume": 1.0}}
        self.assertEqual(mm.heard_ids(c), ["backing", "Guitar", "Bass"])

    def test_mute_wins_even_over_solo(self):
        c = {"Guitar": {"volume": 1.0, "mute": True, "solo": True}, "Bass": {"volume": 1.0}}
        self.assertEqual(mm.heard_ids(c), [])

    def test_solo_silences_everything_else_including_the_backing(self):
        c = {"backing": {"volume": 0.75}, "Guitar": {"volume": 1.0, "solo": True}, "Bass": {"volume": 1.0}}
        self.assertEqual(mm.heard_ids(c), ["Guitar"])

    def test_several_tracks_can_be_soloed_together_backing_too(self):
        c = {"backing": {"volume": 0.75, "solo": True}, "Guitar": {"volume": 1.0, "solo": True}, "Bass": {"volume": 1.0}}
        self.assertEqual(mm.heard_ids(c), ["backing", "Guitar"])

    def test_volume_zero_is_silent(self):
        self.assertEqual(mm.heard_ids({"Guitar": {"volume": 0.0}}), [])


class ApplyingChanges(unittest.TestCase):
    SLOTS = ["Guitar", "Bass", "Sax / winds"]

    def test_a_change_is_written_into_the_existing_keys(self):
        ss = {mm.MIXER_KEY: _value(Guitar={"volume": 0.5, "mute": True, "solo": False},
                                   backing={"volume": 1.2, "mute": False, "solo": True})}
        self.assertTrue(mm.apply_mixer_value(ss, self.SLOTS))
        self.assertEqual(ss["mt_vol_Guitar"], 0.5)
        self.assertTrue(ss["mt_mute_Guitar"])
        self.assertFalse(ss["mt_solo_Guitar"])
        self.assertEqual(ss["mt_backing_volume"], 1.2)
        self.assertFalse(ss["mt_backing_mute"])
        self.assertTrue(ss["mt_backing_solo"])

    def test_each_change_is_applied_once(self):
        ss = {mm.MIXER_KEY: _value(Guitar={"volume": 0.5})}
        self.assertTrue(mm.apply_mixer_value(ss, self.SLOTS))
        ss["mt_vol_Guitar"] = 0.9   # e.g. a project was loaded since
        self.assertFalse(mm.apply_mixer_value(ss, self.SLOTS))
        self.assertEqual(ss["mt_vol_Guitar"], 0.9, "an old change must never overwrite a newer value")

    def test_a_remounted_mixer_starts_a_new_sequence_that_still_applies(self):
        ss = {mm.MIXER_KEY: _value(mount="a", seq=9, Guitar={"volume": 0.5})}
        mm.apply_mixer_value(ss, self.SLOTS)
        ss[mm.MIXER_KEY] = _value(mount="b", seq=1, Guitar={"volume": 0.25})
        self.assertTrue(mm.apply_mixer_value(ss, self.SLOTS))
        self.assertEqual(ss["mt_vol_Guitar"], 0.25)

    def test_unknown_tracks_and_bad_values_are_ignored_or_clamped(self):
        ss = {mm.MIXER_KEY: _value(Nope={"volume": 1.0}, Guitar={"volume": 9.0}, Bass={"volume": "x"},
                                   backing={"volume": -3})}
        mm.apply_mixer_value(ss, self.SLOTS)
        self.assertNotIn("mt_vol_Nope", ss)
        self.assertEqual(ss["mt_vol_Guitar"], mm.LAYER_VOLUME_MAX)
        self.assertEqual(ss["mt_vol_Bass"], 1.0)
        self.assertEqual(ss["mt_backing_volume"], 0.0)

    def test_nothing_to_apply(self):
        self.assertFalse(mm.apply_mixer_value({}, self.SLOTS))
        self.assertFalse(mm.apply_mixer_value({mm.MIXER_KEY: "junk"}, self.SLOTS))

    def test_the_click_setting_follows_the_player(self):
        ss = {mm.MIXER_KEY: {"mount": "m", "seq": 1, "controls": {}, "metronome": True}}
        mm.apply_mixer_value(ss, self.SLOTS)
        self.assertTrue(ss["mt_metronome_playback"])


class WhatTheMixerIsGiven(unittest.TestCase):
    def test_layers_go_by_url_with_their_values_and_the_shared_placement(self):
        ss = {"mt_vol_Guitar": 0.6, "mt_mute_Guitar": True, "mt_solo_Guitar": False}
        items = [{"slot": "Guitar", "name": "Guitar 1", "audio_bytes": b"RIFF" + b"\0" * 600, "filename": "g.wav",
                  "delay": -0.5, "timing": {}}]
        seen = []
        out = mm.layer_payloads(ss, items, url_for=lambda d, m, c: seen.append((m, c)) or "/media/x.wav")
        self.assertEqual(len(out), 1)
        p = out[0]
        self.assertEqual((p["id"], p["name"], p["url"]), ("Guitar", "Guitar 1", "/media/x.wav"))
        self.assertEqual((p["volume"], p["mute"], p["solo"]), (0.6, True, False))
        # A negative Align starts part-way into the take - the same schedule the download uses.
        self.assertEqual((p["startDelaySec"], p["bufferOffsetSec"]), (0.0, 0.5))
        self.assertNotIn("b64", p)
        self.assertEqual(seen[0][0], "audio/wav")

    def test_no_backing_means_no_backing_row(self):
        self.assertIsNone(mm.backing_payload({}, None))
        b = mm.backing_payload({"mt_backing_volume": 0.5, "mt_backing_mute": True}, b"RIFFxxxx", duration_sec=12.0,
                               url_for=lambda d, m, c: "/media/b.wav")
        self.assertEqual((b["url"], b["volume"], b["mute"], b["solo"], b["duration_sec"]), ("/media/b.wav", 0.5, True, False, 12.0))


class SavedProjects(unittest.TestCase):
    def test_the_backing_mute_and_solo_are_saved_and_reopened(self):
        ss = {"mt_backing_mute": True, "mt_backing_solo": True}
        row = gather_multitrack_transport_fields(ss)
        self.assertTrue(row["mixer_backing_mute"])
        self.assertTrue(row["mixer_backing_solo"])
        fresh = {"mt_backing_mute": False}
        apply_multitrack_transport_fields(fresh, row)
        self.assertTrue(fresh["mt_backing_mute"])
        self.assertTrue(fresh["mt_backing_solo"])

    def test_an_older_project_opens_with_the_backing_heard(self):
        ss = {"mt_backing_mute": True, "mt_backing_solo": True}   # left over from the previous project
        apply_multitrack_transport_fields(ss, {"transport_include_backing_in_mix": True})
        self.assertFalse(ss["mt_backing_mute"])
        self.assertFalse(ss["mt_backing_solo"])

    def test_the_saved_row_keeps_the_new_fields(self):
        from media_state import migrate_multitrack_session

        row = migrate_multitrack_session({"multitrack_id": "m1", "mixer_backing_mute": True, "mixer_backing_solo": False})
        self.assertTrue(row["mixer_backing_mute"])
        self.assertFalse(row["mixer_backing_solo"])
        old = migrate_multitrack_session({"multitrack_id": "m2"})
        self.assertFalse(old["mixer_backing_mute"])


class TheDownload(unittest.TestCase):
    G = {"id": "Guitar", "name": "Guitar", "volume": 1.0, "mute": False, "solo": False}
    C = {"id": "Sax / winds", "name": "Clarinet", "volume": 0.5, "mute": False, "solo": False}
    BK = {"volume": 0.75, "mute": False, "solo": False}

    def rows(self, *inst, backing=BK, include=True):
        return mm.download_contents(inst, backing, include_backing=include)

    def test_with_backing_everything_is_listed_with_its_volume(self):
        rows, notes = self.rows(self.G, self.C)
        self.assertEqual([(r["name"], r["included"], r["volume"]) for r in rows],
                         [("Backing track", True, 0.75), ("Guitar", True, 1.0), ("Clarinet", True, 0.5)])
        self.assertEqual(notes, [])

    def test_without_backing_says_so_and_notes_the_difference_from_what_is_heard(self):
        rows, notes = self.rows(self.G, self.C, include=False)
        self.assertEqual((rows[0]["included"], rows[0]["why"]), (False, "left out"))
        self.assertEqual(notes, ["You hear the backing track, but your finished recording leaves it out."])

    def test_a_muted_instrument_is_left_out(self):
        rows, _ = self.rows(dict(self.G, mute=True), self.C)
        self.assertEqual((rows[1]["included"], rows[1]["why"]), (False, "muted, left out"))

    def test_solo_among_instruments_follows_the_mixer(self):
        rows, notes = self.rows(self.G, dict(self.C, solo=True))
        self.assertEqual([r["included"] for r in rows], [True, False, True])
        self.assertEqual(rows[1]["why"], "not soloed, left out")
        self.assertEqual(notes, ["The backing track is in your finished recording, but you have it silenced by Solo while listening."])

    def test_a_muted_backing_is_still_downloaded_when_with_is_chosen_and_that_is_said(self):
        _, notes = self.rows(self.G, backing=dict(self.BK, mute=True))
        self.assertEqual(notes, ["The backing track is in your finished recording, but you have it muted while listening."])

    def test_backing_solo_silences_instruments_only_while_listening(self):
        rows, notes = self.rows(self.G, backing=dict(self.BK, solo=True))
        self.assertTrue(rows[1]["included"])
        self.assertEqual(notes, ["Guitar is in your finished recording, but Solo on the backing track silences it while you listen."])

    def test_no_backing_in_the_session(self):
        rows, notes = self.rows(self.G, backing=None, include=False)
        self.assertEqual([r["name"] for r in rows], ["Guitar"])
        self.assertEqual(notes, [])



class LeavingNoBackingTrack(unittest.TestCase):
    """12-05 browser finding: switching from "No backing track" back to a song crashed the page.

    The earlier backing choices are given back by writing their session values, and Streamlit refuses that once
    the widget showing the value has been drawn in the same run. So the give-back must come before Step 2's
    "Hear the backing track while recording" checkbox and Step 5's With / Without choice.
    """

    def test_choices_are_given_back_before_their_widgets_are_drawn(self):
        from pathlib import Path

        src = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        give_back = src.find("_mt_restore_after_free(st.session_state")
        self.assertGreater(give_back, 0, "the early give-back call is missing")
        for widget_key in ('key="mt_use_backing_monitor"', 'key="include_backing_mix"'):
            drawn = src.find(widget_key)
            self.assertGreater(drawn, 0, widget_key)
            self.assertLess(give_back, drawn, f"{widget_key} is drawn before the choices are given back")

    def test_leaving_gives_the_choices_back_once(self):
        from multitrack_mixer_state import remember_transport_choices, restore_choices_after_free_layering

        ss = {"include_backing_mix": True, "mt_use_backing_monitor": True, "mt_loop_backing": True}
        remember_transport_choices(ss)
        restore_choices_after_free_layering(ss, free_layering=True)
        ss.update(include_backing_mix=False, mt_use_backing_monitor=False, mt_loop_backing=False)  # the guard
        self.assertTrue(restore_choices_after_free_layering(ss, free_layering=False))
        self.assertEqual((ss["include_backing_mix"], ss["mt_use_backing_monitor"]), (True, True))
        self.assertFalse(restore_choices_after_free_layering(ss, free_layering=False), "a second call does nothing")


class TransportWords(unittest.TestCase):
    """12-05 beginner review: Restart and Stop were icons only (their names only in hover tooltips, which phones
    never show). Every transport button now says what it does."""

    def test_restart_stop_and_metronome_are_words(self):
        import re
        from pathlib import Path

        html = (Path(__file__).resolve().parents[1] / "multitrack_mixer_component" / "index.html").read_text(encoding="utf-8")
        for bid, word in (("restart", "Restart"), ("stop", "Stop"), ("click", "Metronome"), ("play", "Play mix")):
            m = re.search(rf'<button[^>]*id="{bid}"[^>]*>([^<]*)</button>', html)
            self.assertIsNotNone(m, bid)
            self.assertIn(word, m.group(1), bid)
        self.assertIn('"⏸ Pause"', html, "Play mix turns into Pause while the mix plays")

if __name__ == "__main__":
    unittest.main()
