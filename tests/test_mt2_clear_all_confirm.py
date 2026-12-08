"""MT-2 safety: Clear All asks first and says what would be lost (synthetic session state only)."""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from multitrack_clear_all_confirm import (
    CONFIRM_KEY,
    cancel_clear_all,
    clear_all_pending,
    clear_all_warning,
    request_clear_all,
)

WAV = b"RIFF" + b"\x00" * 64


def _session(**over):
    ss = {"mt_tracks": {"Guitar": None, "Sax / winds": None}}
    ss.update(over)
    return ss


def _text(w):
    return "\n".join(w["lines"]).lower()


class ArmAndCancel(unittest.TestCase):
    def test_the_first_press_only_arms_the_confirmation(self):
        ss = _session()
        self.assertFalse(clear_all_pending(ss))
        request_clear_all(ss)
        self.assertTrue(clear_all_pending(ss))
        cancel_clear_all(ss)
        self.assertFalse(clear_all_pending(ss))
        self.assertNotIn(CONFIRM_KEY, ss)

    def test_the_clear_itself_disarms_it(self):
        from multitrack_session_persistence import clear_multitrack_persisted_state

        ss = _session()
        request_clear_all(ss)
        clear_multitrack_persisted_state(ss)
        self.assertFalse(clear_all_pending(ss))


class Wording(unittest.TestCase):
    def test_an_unsaved_take_is_named_and_called_permanent(self):
        ss = _session()
        ss["mt_tracks"]["Guitar"] = WAV
        w = clear_all_warning(ss)
        self.assertEqual(w["level"], "warning")
        self.assertEqual(w["layers"], ["Guitar"])
        t = _text(w)
        self.assertIn("aren't in any saved project: guitar", t)
        self.assertIn("deletes them for good", t)
        self.assertIn("save project", t)
        self.assertIn("never deletes a saved project", t)

    def test_a_save_layer_copy_of_an_unsaved_project_is_called_server_only(self):
        from multitrack_takes import mark_take_saved

        ss = _session()
        ss["mt_tracks"]["Sax / winds"] = WAV
        mark_take_saved(ss, "Sax / winds")
        t = _text(clear_all_warning(ss))
        self.assertIn("kept with keep take", t)
        self.assertIn("isn't saved for good until you save the project", t)

    def test_a_changed_loaded_project_says_the_saved_version_stays(self):
        ss = _session(multitrack_catalog_active_id="mt-1", mt_history_save_name="Blues take")
        ss["mt_tracks"]["Guitar"] = WAV  # no stamp from a save or load in this session: changed
        w = clear_all_warning(ss)
        self.assertEqual(w["level"], "warning")
        t = _text(w)
        # Restored without a save or load in this session: it cannot claim the changes exist.
        self.assertIn("“blues take” may have changes that are not saved", t)
        self.assertIn("last saved version of the project is kept", t)

    def test_a_project_changed_after_loading_says_so_plainly(self):
        from multitrack_work_state import mark_project_saved

        ss = _session(multitrack_catalog_active_id="mt-1", mt_history_save_name="Blues take")
        ss["mt_tracks"]["Guitar"] = WAV
        mark_project_saved(ss)
        ss["mt_tracks"]["Guitar"] = WAV + b"re-recorded"
        w = clear_all_warning(ss)
        self.assertEqual(w["level"], "warning")
        self.assertIn("“blues take” has changes that are not saved yet", _text(w))

    def test_a_saved_project_is_reassuring_and_flags_server_only_storage(self):
        from multitrack_project_audio_restore import SAVE_STATUS_KEY
        from multitrack_work_state import mark_project_saved

        ss = _session(multitrack_catalog_active_id="mt-1", mt_history_save_name="Blues take")
        ss["mt_tracks"]["Guitar"] = WAV
        mark_project_saved(ss)
        ss[SAVE_STATUS_KEY] = {"cloud_enabled": False, "layers": {"Guitar": "server_only"}, "backing": ""}
        w = clear_all_warning(ss)
        self.assertEqual(w["level"], "info")
        t = _text(w)
        self.assertIn("everything here is saved in “blues take”", t)
        self.assertIn("aren't in your account, so they can be lost if the app restarts", t)
        ss[SAVE_STATUS_KEY] = {"cloud_enabled": True, "layers": {"Guitar": "account"}, "backing": "account"}
        self.assertNotIn("aren't in your account", _text(clear_all_warning(ss)))

    def test_an_empty_workspace_is_not_alarming(self):
        w = clear_all_warning(_session())
        self.assertEqual(w["level"], "info")
        self.assertIn("nothing is recorded yet", _text(w))


class Wiring(unittest.TestCase):
    def test_the_clear_runs_only_behind_the_explicit_confirmation(self):
        text = (Path(__file__).resolve().parent.parent / "streamlit_music_practice_app.py").read_text(
            encoding="utf-8", errors="replace")
        self.assertEqual(text.count("clear_multitrack_persisted_state(st.session_state)"), 1)
        i_btn = text.index('action_label("delete", "Clear all recordings")')
        i_gate = text.index("if _mt_clear_confirmed:")
        i_clear = text.index("clear_multitrack_persisted_state(st.session_state)")
        self.assertLess(i_btn, i_gate)
        self.assertLess(i_gate, i_clear)
        between = text[i_btn:i_gate]
        self.assertIn("on_click=_mt_request_clear_all", between, "the first press only arms")
        self.assertNotRegex(between, re.compile(r"clear_multitrack_persisted_state\("))


if __name__ == "__main__":
    unittest.main()
