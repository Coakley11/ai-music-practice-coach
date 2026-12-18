"""A Multitrack button press is carried out even when the page restarts while it is working (found 2026-12-17)."""
import unittest
from pathlib import Path

import multitrack_press as mp

ROOT = Path(__file__).resolve().parents[1]


class PressRecordTests(unittest.TestCase):
    def setUp(self):
        self.ss = {"active_catalog_pick_key": "Jazz\x1fA", "studio_page": "multitrack"}

    def test_it_stays_until_done_and_happens_once(self):
        mp.press(self.ss, "send", now=100)
        self.assertTrue(mp.pending(self.ss, "send", now=101))
        self.assertTrue(mp.pending(self.ss, "send", now=106), "a cancelled run leaves the press for the next one")
        mp.done(self.ss, "send")
        self.assertFalse(mp.pending(self.ss, "send", now=107))
        self.assertNotIn(mp.PRESSES_KEY, self.ss)

    def test_two_different_presses_are_both_kept(self):
        mp.press(self.ss, "save", now=100); mp.press(self.ss, "send", now=101)
        mp.done(self.ss, "save")
        self.assertTrue(mp.pending(self.ss, "send", now=102))

    def test_another_song_another_page_or_a_long_wait_forgets_it(self):
        for change, now in (({"active_catalog_pick_key": "Jazz\x1fB"}, 101), ({"studio_page": "practice"}, 101), ({}, 100 + mp.MAX_AGE_SECONDS + 1)):
            ss = dict(self.ss); mp.press(ss, "send", now=100); ss.update(change)
            self.assertFalse(mp.pending(ss, "send", now=now), change)
            self.assertNotIn(mp.PRESSES_KEY, ss)

    def test_it_is_never_taken_up_for_ever(self):
        mp.press(self.ss, "send", now=100)
        self.assertEqual(sum(mp.pending(self.ss, "send", now=101) for _ in range(20)), mp.MAX_RUNS)

    def test_a_button_that_cannot_be_pressed_any_more_forgets_it(self):
        class C:
            def button(self, *a, **k):
                return False

        mp.press(self.ss, "send")
        self.assertFalse(mp.button(C(), "Send", ss=self.ss, key="send", disabled=True))
        self.assertNotIn(mp.PRESSES_KEY, self.ss)


def _page(protected):
    import streamlit as st

    import multitrack_press as mp

    st.session_state.setdefault("log", [])
    st.session_state.setdefault("interruptions_left", 2)
    if protected:
        go = mp.button(st, "Send", ss=st.session_state, key="send", note="Preparing")
    else:
        go = st.button("Send", key="send")
    if go:
        if st.session_state["interruptions_left"]:        # another part of the page speaks up while this works
            st.session_state["interruptions_left"] -= 1
            st.rerun()
        st.session_state["log"].append("sent")
        mp.done(st.session_state, "send")


class InterruptedPageTests(unittest.TestCase):
    def _run(self, protected):
        from streamlit.testing.v1 import AppTest

        at = AppTest.from_function(_page, args=(protected,), default_timeout=20).run()
        at.button(key="send").click().run()
        at.run()
        self.assertFalse(at.exception)
        return at.session_state["log"]

    def test_the_plain_button_loses_the_press(self):
        self.assertEqual(self._run(False), [])

    def test_the_protected_button_does_its_work_exactly_once(self):
        self.assertEqual(self._run(True), ["sent"])


class WiringTests(unittest.TestCase):
    def test_send_save_and_copy_are_protected(self):
        app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        i = app.index("_mt_send_clicked = _mt_press_button(")
        block = app[i:i + 3600]
        self.assertIn('key="mt_send_coaching_btn"', block)
        self.assertIn('_mt_press_done(st.session_state, "mt_send_coaching_btn")', block)
        self.assertLess(block.index("navigate_studio_page(st.session_state"), block.index('_mt_press_done(st.session_state, "mt_send_coaching_btn")'))
        self.assertIn('key="mt_make_copy_btn", note=', app)
        hist = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")
        self.assertEqual(hist.count("press_button("), 3)

    def test_send_wears_the_upload_page_icon(self):
        from music_feature_icons import FEATURE_ICONS, action_label

        self.assertTrue(action_label("send_to_analysis", "Send to AI Coaching").startswith(FEATURE_ICONS["upload_analysis"]))
        for name in ("streamlit_music_practice_app.py", "multitrack_export_ui.py"):
            self.assertNotIn('action_label("analyze", "Send to AI Coaching")', (ROOT / name).read_text(encoding="utf-8"), name)


if __name__ == "__main__":
    unittest.main()
