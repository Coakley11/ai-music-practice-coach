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
        self.assertIn("refresh_new_project_name(", block)
        self.assertIn("classify_work(ss) != WORK_NONE", block, "the takes' own song only while there are takes")

    def test_it_runs_before_the_name_box_is_drawn(self):
        self.assertLess(self.src.index("refresh_new_project_name("), self.src.index('"Project name",'))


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

    def test_nothing_to_send(self):
        import multitrack_export_ui as ui

        self.assertEqual(ui.send_finished_mix_to_coaching(None, {}, b"", song_title="x", track_items=[],
                                                          include_backing=False, backing_volume=0.75)[0], False)


class Step5Layout(unittest.TestCase):
    def setUp(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.step5 = src[src.index('key="multitrack_export_panel"'):src.index('with st.expander("Technical details"')]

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

    def test_sending_opens_upload_analysis(self):
        self.assertIn('navigate_studio_page(st.session_state, "analysis")', self.step5)


if __name__ == "__main__":
    unittest.main()
