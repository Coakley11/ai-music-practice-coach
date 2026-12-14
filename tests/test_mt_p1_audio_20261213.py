"""Package 1 (owner 2026-12-13): chords follow the recording, honest Mute / Without backing wording,
and a kept copy of the mix is labelled by what it contains."""

from __future__ import annotations

import unittest
from pathlib import Path

from multitrack_layer_chords import layer_chord_strip_html

CELLS = [{"chord": "G", "start": 0.0, "end": 2.0, "bar": 1}, {"chord": "Gm7", "start": 2.0, "end": 4.0, "bar": 2}]


class ChordFollowTests(unittest.TestCase):
    def test_the_recording_layer_registers_with_the_page_follow_controller(self):
        h = layer_chord_strip_html(CELLS, layer_id="Sax / winds", key_label="A", instrument="Tenor", follow_page=True)
        self.assertIn('id: "mt-record-chords"', h)
        self.assertIn('c.src === "rec"', h)                 # only while a take records, never during Play mix
        self.assertIn("ctl.notVisible(wrap)", h)            # a visible strip is never nudged
        self.assertIn("__lsFollow", h)
        self.assertNotIn("scrollIntoView", h)
        self.assertNotIn(".focus(", h)

    def test_other_strips_do_not_follow(self):
        h = layer_chord_strip_html(CELLS, layer_id="Guitar", key_label="G", instrument="Guitar")
        self.assertNotIn("CONTROLLER_VERSION", h)
        self.assertIn("if (false)", h)

    def test_the_hold_is_three_seconds(self):
        from lead_sheet_page_follow import HOLD_MS

        self.assertEqual(HOLD_MS, 3000)

    def test_recorder_marks_its_clock(self):
        src = Path("mission_recorder_component/index.html").read_text(encoding="utf-8")
        self.assertIn('src: "rec"', src)
        mixer = Path("multitrack_mixer_component/index.html").read_text(encoding="utf-8")
        self.assertNotIn('src: "rec"', mixer)

    def test_the_active_layer_asks_for_it(self):
        app = Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn("follow_page=True", app)


class MuteWordingTests(unittest.TestCase):
    def test_notes(self):
        from multitrack_mixer_state import BLEED_NOTE

        self.assertEqual(BLEED_NOTE, "For a cleaner recording, use headphones so your microphone doesn't pick up the backing track.")
        app = Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn("st.caption(_MT_BLEED_NOTE)", app)
        self.assertIn("+ _MT_BLEED_NOTE_REC)", app)
        self.assertNotIn("WITHOUT_BACKING_NOTE", app)
        self.assertNotIn("Mute cannot", app)


class KeptCopyLabelTests(unittest.TestCase):
    def test_copy_remembers_what_it_was_made_with(self):
        from multitrack_session_persistence import MT_COPY_INCLUDE_BACKING_KEY

        app = Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn("st.session_state[MT_COPY_INCLUDE_BACKING_KEY] = bool(_mt_include)", app)
        self.assertIn("include_backing=_mt_copy_inc,", app)
        from music_persistent_state import _PERSIST_KEYS

        self.assertIn(MT_COPY_INCLUDE_BACKING_KEY, _PERSIST_KEYS)    # survives a refresh with the copy

    def test_resets_forget_the_label(self):
        from multitrack_session_persistence import MT_COPY_INCLUDE_BACKING_KEY, reset_multitrack_working_session

        ss = {"mixed_track_wav": b"RIFF", MT_COPY_INCLUDE_BACKING_KEY: True, "mt_tracks": {}}
        try:
            reset_multitrack_working_session(ss)
        except Exception:
            pass
        self.assertNotIn(MT_COPY_INCLUDE_BACKING_KEY, ss)


if __name__ == "__main__":
    unittest.main()
