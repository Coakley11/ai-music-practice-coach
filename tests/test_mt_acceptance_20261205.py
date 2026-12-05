"""Multitrack acceptance fixes (user phone test on Cloud, 2026-12-05).

1. A new project's automatic name named an earlier song ("Blue Bossa — 2026-11-21 02:36" on a
   "Two Five One practice" session): the name box is kept with the page and was only ever filled
   when empty.
2. Step 5 is "Your Finished Recording" with two visible actions on the same finished mix:
   Download recording and Send to AI Coaching (straight to Upload Analysis, no file round trip).
"""

from __future__ import annotations

import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

import multitrack_history as mh

ROOT = Path(__file__).resolve().parents[1]


def _today() -> str:
    return mh._now_local().strftime("%Y-%m-%d")


class AutomaticProjectName(unittest.TestCase):
    def test_the_default_names_the_song_and_now_without_developer_words(self):
        name = mh.default_project_name({"mt_tracks": {"Guitar": b"x" * 600}}, song_title="Two Five One practice")
        self.assertTrue(name.startswith("Two Five One practice — " + _today()), name)
        self.assertNotIn("layer", name)
        self.assertEqual(mh.automatic_name_parts(name), ("Two Five One practice", _today()))

    def test_the_time_is_eastern_like_the_rest_of_the_app(self):
        fixed = datetime(2026, 11, 21, 2, 36, tzinfo=timezone.utc)   # 21:36 the evening before, in New York
        with mock.patch.object(mh, "datetime", wraps=datetime) as dt:
            dt.now.return_value = fixed
            self.assertEqual(mh.default_project_name({}, song_title="Blue Bossa"), "Blue Bossa — 2026-11-20 21:36")

    def test_the_user_report_an_old_name_for_another_song_is_replaced(self):
        ss = {"mt_history_save_name": "Blue Bossa — 2026-11-21 02:36"}
        self.assertTrue(mh.refresh_new_project_name(ss, song_title="Two Five One practice"))
        self.assertTrue(ss["mt_history_save_name"].startswith("Two Five One practice — " + _today()))

    def test_an_older_automatic_name_with_layers_is_recognised(self):
        ss = {"mt_history_save_name": "Autumn Leaves — 2 layer(s) — 2026-11-30 09:00"}
        self.assertTrue(mh.refresh_new_project_name(ss, song_title="Blue Bossa"))
        self.assertTrue(ss["mt_history_save_name"].startswith("Blue Bossa — "))

    def test_the_same_song_on_another_day_gets_today(self):
        ss = {"mt_history_save_name": "Blue Bossa — 2026-11-21 02:36"}
        self.assertTrue(mh.refresh_new_project_name(ss, song_title="Blue Bossa"))
        self.assertTrue(ss["mt_history_save_name"].startswith("Blue Bossa — " + _today()))

    def test_todays_name_for_this_song_is_left_alone(self):
        name = f"Blue Bossa — {_today()} 07:00"
        ss = {"mt_history_save_name": name}
        self.assertFalse(mh.refresh_new_project_name(ss, song_title="Blue Bossa"))
        self.assertEqual(ss["mt_history_save_name"], name)

    def test_a_name_the_musician_typed_is_never_replaced(self):
        for typed in ("My bossa take", "Blue Bossa", "Gig — final", "Blue Bossa — take 2"):
            ss = {"mt_history_save_name": typed}
            self.assertFalse(mh.refresh_new_project_name(ss, song_title="Two Five One practice"), typed)
            self.assertEqual(ss["mt_history_save_name"], typed)

    def test_an_empty_box_is_filled(self):
        ss = {"mt_history_save_name": "  "}
        self.assertTrue(mh.refresh_new_project_name(ss, song_title="Gravity"))
        self.assertTrue(ss["mt_history_save_name"].startswith("Gravity — "))

    def test_no_song_known_changes_nothing(self):
        ss = {"mt_history_save_name": "Blue Bossa — 2026-11-21 02:36"}
        self.assertFalse(mh.refresh_new_project_name(ss, song_title=""))

    def test_a_song_title_with_a_dash_in_it(self):
        self.assertEqual(mh.automatic_name_parts("Foo — Bar — 2026-12-05 07:00"), ("Foo — Bar", "2026-12-05"))


class Step4UsesItOnlyForNewProjects(unittest.TestCase):
    """An open saved project keeps its own name: the refresh runs only with no project open."""

    def setUp(self):
        self.src = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")

    def test_the_refresh_is_inside_the_no_project_branch(self):
        block = self.src[self.src.index("if not active_catalog_id:\n            # A new project"):
                         self.src.index('st_obj.caption(f"Open project:')]
        self.assertIn("refresh_new_project_name(ss, song_title=project_song_for_name(ss, song_title))", block)

    def test_it_runs_before_the_name_box_is_drawn(self):
        self.assertLess(self.src.index("refresh_new_project_name("), self.src.index('"Project name",'))


class TheRecordingsOwnSong(unittest.TestCase):
    """Automatic naming never names a project after a song its recordings were not made for."""

    def _takes_for(self, song):
        return {
            "mt_tracks": {"Guitar": b"RIFF" + b"\0" * 4000},
            "mt_activity_source_context": {"song": song, "source_type": "catalog", "source_id": song.lower()},
        }

    def test_with_takes_the_name_follows_the_song_they_were_recorded_for(self):
        ss = self._takes_for("Let It Be")
        self.assertEqual(mh.project_song_for_name(ss, "Blue Bossa"), "Let It Be")
        ss["mt_history_save_name"] = f"Blue Bossa — {_today()} 07:00"     # seeded while Blue Bossa was open
        mh.refresh_new_project_name(ss, song_title=mh.project_song_for_name(ss, "Blue Bossa"))
        self.assertTrue(ss["mt_history_save_name"].startswith("Let It Be — "), ss["mt_history_save_name"])

    def test_with_no_takes_a_leftover_record_of_an_old_take_is_ignored(self):
        ss = {"mt_tracks": {"Guitar": None},
              "mt_activity_source_context": {"song": "Blue Bossa", "source_type": "catalog", "source_id": "bb"}}
        self.assertEqual(mh.project_song_for_name(ss, "Two Five One practice"), "Two Five One practice")

    def test_no_takes_and_no_record_uses_the_open_song(self):
        self.assertEqual(mh.project_song_for_name({}, "Gravity"), "Gravity")


class UploadPageSummary(unittest.TestCase):
    def _loaded(self, handoff_id="exp-1"):
        import media_multitrack_export_catalog as c

        return c, {
            c.ANALYSIS_EXPORT_HANDOFF_ID_KEY: handoff_id,
            c.ANALYSIS_EXPORT_IDENTITY_KEY: {"song_source_name": "Let It Be", "recording_concert_key_label": "C",
                                             "bpm": 84, "instruments": ["Guitar", "Bb Clarinet"]},
            c.ANALYSIS_EXPORT_HANDOFF_META_KEY: {"song_title": "Let It Be", "bpm": 84,
                                                 "mix_settings": {"include_backing_in_mix": True, "reverb_applied": True}},
        }

    def test_the_musician_sees_what_came_over_before_starting(self):
        c, ss = self._loaded()
        line = c.multitrack_handoff_summary(ss)
        for part in ("Let It Be", "recorded in C", "84 BPM", "Guitar, Bb Clarinet", "with backing track", "reverb added",
                     "start the analysis when you are ready"):
            self.assertIn(part, line)

    def test_nothing_loaded_says_nothing(self):
        import media_multitrack_export_catalog as c

        self.assertEqual(c.multitrack_handoff_summary({}), "")
        self.assertIsNone(c.multitrack_handoff_tempo({}))

    def test_the_coach_gets_the_tempo_it_was_played_at(self):
        c, ss = self._loaded()
        self.assertEqual(c.multitrack_handoff_tempo(ss), 84)
        src = (ROOT / "recording_analysis_context.py").read_text(encoding="utf-8")
        i = src.index('snap["practice_bpm"] = song_ctx.get("bpm")')
        self.assertIn("multitrack_handoff_tempo(session_state)", src[i:i + 600])

    def test_a_recording_without_a_kept_copy_says_so_plainly(self):
        c, ss = self._loaded("unsaved-0123456789ab")
        note = c.multitrack_handoff_not_kept_note(ss)
        self.assertIn("couldn't keep a copy", note)
        self.assertIn("download it", note)
        for word in ("export", "handoff", "session", "cache"):
            self.assertNotIn(word, note.lower())
        self.assertEqual(c.multitrack_handoff_not_kept_note(self._loaded("exp-1")[1]), "")


class SendToAICoaching(unittest.TestCase):
    def _call(self, *, saved=(True, "exp-1", ""), sent=(True, "")):
        import multitrack_export_ui as ui

        ss: dict = {}
        with mock.patch.object(ui, "save_multitrack_export_from_session", return_value=saved) as save, \
                mock.patch.object(ui, "send_export_to_upload_analysis", return_value=sent) as send, \
                mock.patch("media_multitrack_export_catalog.replace_upload_analysis_with_multitrack_export",
                           return_value=(True, "")) as direct, \
                mock.patch("media_multitrack_export_catalog.build_multitrack_export_fields",
                           return_value={"export_name": "Two Five One practice mix"}):
            ok, msg = ui.send_finished_mix_to_coaching(
                None, ss, b"RIFF" + b"\0" * 100, song_title="Two Five One practice",
                track_items=[{"slot": "Guitar", "name": "Guitar", "volume": 1.0}],
                include_backing=True, backing_volume=0.5,
            )
        return ss, ok, msg, save, send, direct

    def test_the_finished_mix_is_kept_and_handed_to_upload_analysis(self):
        ss, ok, msg, save, send, direct = self._call()
        self.assertEqual((ok, msg), (True, ""))
        self.assertEqual(save.call_args.kwargs["include_backing"], True)
        self.assertEqual(save.call_args.kwargs["backing_volume"], 0.5)
        self.assertEqual(send.call_args.args[1], "exp-1")
        direct.assert_not_called()
        self.assertEqual(ss["_mt_send_to_coaching_status"]["kept"], True)

    def test_if_the_copy_cannot_be_kept_the_recording_still_goes_for_this_visit(self):
        ss, ok, _msg, _save, send, direct = self._call(saved=(False, "", "audio_not_stored"))
        self.assertTrue(ok)
        send.assert_not_called()
        meta = direct.call_args.args[1]
        self.assertTrue(meta["export_id"].startswith("unsaved-"), "Upload Analysis needs an id to recognise it")
        self.assertEqual(ss["_mt_send_to_coaching_status"]["kept"], False)

    def test_sending_never_saves_or_renames_a_project(self):
        import inspect
        import multitrack_export_ui as ui

        body = inspect.getsource(ui.send_finished_mix_to_coaching)
        self.assertNotIn("save_multitrack_session", body)
        self.assertNotIn("mt_history_save_name", body)

    def test_nothing_to_send(self):
        import multitrack_export_ui as ui

        self.assertEqual(ui.send_finished_mix_to_coaching(None, {}, b"", song_title="x", track_items=[],
                                                          include_backing=False, backing_volume=0.75)[0], False)


class Step5Layout(unittest.TestCase):
    def setUp(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        start = src.index('key="multitrack_export_panel"')
        self.step5 = src[start:src.index('with st.expander("Technical details"', start)]

    def test_the_step_is_your_finished_recording(self):
        self.assertIn("Step 5 · Your Finished Recording", self.step5)
        self.assertNotIn("Download Your Recording", self.step5)

    def test_both_actions_are_in_view_not_in_a_panel(self):
        dl = self.step5.index('"Download recording"')
        send = self.step5.index('"Send to AI Coaching"')
        panel = self.step5.index('st.expander("Saved mixes"')
        self.assertLess(dl, panel)
        self.assertLess(send, panel)
        self.assertNotIn("Saved mixes and coaching", self.step5)

    def test_reverb_is_chosen_before_either_action(self):
        rv = self.step5.index('"Add a little reverb"')
        self.assertLess(rv, self.step5.index('"Download recording"'))
        self.assertLess(rv, self.step5.index("_mt_frozen = {"), "the reverb setting is read into the finished mix")

    def test_both_actions_use_the_same_finished_mix(self):
        self.assertIn("data=_mt_download_data,", self.step5)
        self.assertIn("_mt_download_data(),", self.step5)

    def test_it_says_nothing_is_analysed_until_the_musician_starts_it(self):
        self.assertIn("Nothing is analysed", self.step5)

    def test_sending_opens_upload_analysis(self):
        self.assertIn('navigate_studio_page(st.session_state, "analysis")', self.step5)



class ReverbSurvivesTheTripToAICoaching(unittest.TestCase):
    """Browser accept5 (12-05): reverb was on, Send to AI Coaching, back to Multitrack -> reverb off,
    so sending the same mix again made a second saved copy. The backing choice already survived."""

    def test_reverb_is_kept_like_the_backing_choice(self):
        import studio_page_persistence as spp

        ss = {"mt_mix_reverb_on": True, "mt_mix_reverb_amount": 0.4, "include_backing_mix": True}
        spp.save_page_snapshot(ss, "multitrack")
        # Streamlit drops the widget keys once Upload Analysis is drawn instead of Multitrack;
        # the page transition then snapshots Multitrack again.
        for key in ("mt_mix_reverb_on", "mt_mix_reverb_amount", "include_backing_mix"):
            ss.pop(key)
        spp.save_page_snapshot(ss, "multitrack")
        spp.restore_page_snapshot(ss, "multitrack")
        self.assertIs(ss.get("include_backing_mix"), True)
        self.assertIs(ss.get("mt_mix_reverb_on"), True)
        self.assertEqual(ss.get("mt_mix_reverb_amount"), 0.4)

    def test_both_reverb_keys_are_multitrack_page_keys(self):
        import studio_page_persistence as spp
        from multitrack_audio_polish import REVERB_AMOUNT_KEY, REVERB_ENABLED_KEY

        keys = spp._PAGE_LOCAL_KEYS["multitrack"]
        self.assertIn(REVERB_ENABLED_KEY, keys)
        self.assertIn(REVERB_AMOUNT_KEY, keys)


if __name__ == "__main__":
    unittest.main()
