"""MT-2 D7 (browser 2026-12-02): "Include backing in exported mix" switched itself off after an overdub landed.

Root cause, proven against Streamlit 1.61 itself (the AppTest cases below): a run ended by ``st.rerun()``
counts as a COMPLETED run (``exec_code``: RerunException -> premature_stop = False), so
``SessionState._remove_stale_widgets`` drops the state of every widget that run did not reach. Multitrack's
take-landing, Save Layer and Discard paths rerun from inside the layer loop, above Step 3 - so the Step 3
settings and the Library panel's Project name / Notes came back at their defaults (D7, and D5's trigger).

Fix: the musician's explicit choices live in a plain session value that Streamlit never removes, and the
seeding restores the last choice instead of the default. Both ON and OFF are kept.
"""

from __future__ import annotations

import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# A Multitrack-shaped page: a take can land ABOVE Step 3 and rerun from there.
_PAGE = '''
import streamlit as st
from multitrack_mixer_state import (
    prepare_multitrack_transport_widgets,
    remember_transport_choices,
    restore_choices_after_free_layering,
)
USE_FIX = {use_fix}
if USE_FIX:
    prepare_multitrack_transport_widgets(st.session_state)
elif "include_backing_mix" not in st.session_state:
    st.session_state["include_backing_mix"] = False   # the old seeding: the default
free = st.session_state.get("mt_playback_scope") == "Free layering (no backing)"
if st.session_state.get("land_take"):                 # a take lands in the layer loop...
    st.session_state["land_take"] = False
    st.rerun()                                        # ...and the page reruns from there
if USE_FIX:
    restore_choices_after_free_layering(st.session_state, free_layering=free)
if free:
    st.session_state["include_backing_mix"] = False   # the Free Layering guard
st.checkbox("Include backing in exported mix", key="include_backing_mix", disabled=free)
if USE_FIX:
    remember_transport_choices(st.session_state, free_layering=free)
'''


def _app(use_fix: bool):
    from streamlit.testing.v1 import AppTest

    return AppTest.from_string(_PAGE.format(use_fix=use_fix), default_timeout=30).run()


def _land_take(at):
    at.session_state["land_take"] = True
    return at.run()


class D7_TheStreamlitMechanism(unittest.TestCase):
    def test_without_the_fix_a_landed_take_turns_backing_off(self):
        at = _app(use_fix=False)
        at.checkbox(key="include_backing_mix").check().run()
        self.assertTrue(at.checkbox(key="include_backing_mix").value)
        _land_take(at)
        self.assertFalse(at.checkbox(key="include_backing_mix").value, "the defect, reproduced")

    def test_with_the_fix_on_stays_on_through_takes_and_reruns(self):
        at = _app(use_fix=True)
        at.checkbox(key="include_backing_mix").check().run()
        for _ in range(3):  # first layer, overdub, another overdub
            _land_take(at)
            self.assertTrue(at.checkbox(key="include_backing_mix").value)
        at.run()
        self.assertTrue(at.checkbox(key="include_backing_mix").value)

    def test_a_deliberate_layers_only_choice_stays_off(self):
        at = _app(use_fix=True)
        at.checkbox(key="include_backing_mix").check().run()
        at.checkbox(key="include_backing_mix").uncheck().run()
        _land_take(at)
        self.assertFalse(at.checkbox(key="include_backing_mix").value, "never forced ON")
        at.checkbox(key="include_backing_mix").check().run()
        _land_take(at)
        self.assertTrue(at.checkbox(key="include_backing_mix").value)

    def test_free_layering_forces_off_and_leaving_it_gives_the_choice_back(self):
        at = _app(use_fix=True)
        at.checkbox(key="include_backing_mix").check().run()
        at.session_state["mt_playback_scope"] = "Free layering (no backing)"
        at.run()
        self.assertFalse(at.checkbox(key="include_backing_mix").value)
        _land_take(at)
        self.assertFalse(at.checkbox(key="include_backing_mix").value)
        at.session_state["mt_playback_scope"] = "Full song"
        at.run()
        self.assertTrue(at.checkbox(key="include_backing_mix").value, "the musician's ON comes back")

    def test_leaving_free_layering_keeps_a_layers_only_choice_off(self):
        at = _app(use_fix=True)
        at.run()  # default OFF, never ticked
        at.session_state["mt_playback_scope"] = "Free layering (no backing)"
        at.run()
        at.session_state["mt_playback_scope"] = "Full song"
        at.run()
        self.assertFalse(at.checkbox(key="include_backing_mix").value)


class D7_TheChoiceStore(unittest.TestCase):
    def test_a_missing_value_is_seeded_from_the_last_choice_not_the_default(self):
        from multitrack_mixer_state import prepare_multitrack_transport_widgets, remember_transport_choices

        for chosen in (True, False):
            with self.subTest(chosen=chosen):
                ss = {"include_backing_mix": chosen, "mt_loop_backing": not chosen, "mt_metronome_playback": chosen,
                      "mt_use_backing_monitor": not chosen, "mt_backing_volume": 0.4}
                remember_transport_choices(ss)
                for key in list(ss):
                    if not key.startswith("_"):
                        ss.pop(key)  # what Streamlit's stale-widget cleanup does
                prepare_multitrack_transport_widgets(ss)
                self.assertEqual(ss["include_backing_mix"], chosen)
                self.assertEqual(ss["mt_loop_backing"], not chosen)
                self.assertEqual(ss["mt_metronome_playback"], chosen)
                self.assertEqual(ss["mt_use_backing_monitor"], not chosen)
                self.assertEqual(ss["mt_backing_volume"], 0.4)

    def test_a_first_visit_still_gets_the_defaults(self):
        from multitrack_mixer_state import prepare_multitrack_transport_widgets

        ss: dict = {}
        prepare_multitrack_transport_widgets(ss)
        self.assertFalse(ss["include_backing_mix"])
        self.assertTrue(ss["mt_loop_backing"])
        self.assertTrue(ss["mt_use_backing_monitor"])
        self.assertNotIn("mt_backing_volume", ss, "its first value keeps coming from the Backing level")

    def test_free_layerings_forced_values_are_not_taken_as_choices(self):
        from multitrack_mixer_state import TRANSPORT_CHOICES_KEY, remember_transport_choices

        ss = {"include_backing_mix": True}
        remember_transport_choices(ss)
        ss["include_backing_mix"] = False  # forced by Free Layering
        remember_transport_choices(ss, free_layering=True)
        self.assertTrue(ss[TRANSPORT_CHOICES_KEY]["include_backing_mix"])

    def test_a_loaded_project_s_settings_become_the_choices(self):
        from multitrack_mixer_state import (
            apply_multitrack_transport_fields,
            prepare_multitrack_transport_widgets,
            remember_transport_choices,
        )

        ss = {"include_backing_mix": True}
        remember_transport_choices(ss)
        apply_multitrack_transport_fields(ss, {"transport_include_backing_in_mix": False})
        ss.pop("include_backing_mix")  # dropped by a later st.rerun()
        prepare_multitrack_transport_widgets(ss)
        self.assertFalse(ss["include_backing_mix"], "the loaded project's choice, not the previous one")

    def test_the_backing_fields_load_path_records_them_too(self):
        src = (ROOT / "media_multitrack_catalog.py").read_text(encoding="utf-8")
        block = src[src.index('if "backing_loop_section" in migrated:'):]
        self.assertIn("remember_transport_choices(session_state)", block[:600])


class D7_ThePageIsWired(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.app = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")

    def test_choices_are_remembered_right_after_the_step3_widgets(self):
        # 2026-12-03: the With / Without choice is a Download control now (after the mixer). It is still
        # remembered on every run that gets past the layers, before any later rerun could drop it.
        i_box = self.app.index('key="include_backing_mix",')
        i_keep = self.app.index("remember_transport_choices(st.session_state, free_layering=_free_layering)")
        i_layers_end = self.app.index("if commit_all_multitrack_mixer_widgets is not None:")
        self.assertLess(i_layers_end, i_keep)
        self.assertLess(i_keep, i_box)

    def test_leaving_free_layering_is_handled_before_the_guard(self):
        i_back = self.app.index("restore_choices_after_free_layering(st.session_state, free_layering=_free_layering)")
        i_guard = self.app.index("apply_multitrack_free_layering_guard(st.session_state)", i_back - 2000)
        self.assertLess(i_back, i_guard)

    def test_the_seeding_runs_before_the_layers(self):
        i_seed = self.app.index("prepare_multitrack_transport_widgets(st.session_state)")
        i_layers = self.app.index('with st.container(key=f"mt_inst_{_mt_css_slot(slot)}"')
        self.assertLess(i_seed, i_layers)


class D5_D7_ProjectNameAndNotes(unittest.TestCase):
    def test_typed_text_is_kept_per_project_and_restored_only_for_that_project(self):
        src = (ROOT / "studio_history_ui.py").read_text(encoding="utf-8")
        restore = src[src.index("MT-2 D5/D7"):src.index('st_obj.caption(f"Open project:')]
        self.assertIn('str(_typed.get("project") or "") == active_catalog_id', restore)
        self.assertIn('"mt_history_save_name" not in ss', restore)
        self.assertIn('"mt_history_save_notes" not in ss', restore)
        keep = src[src.index('key="mt_history_save_notes",'):]
        self.assertIn('ss[_PROJECT_TEXT_KEY] = {"project": active_catalog_id', keep[:500])


if __name__ == "__main__":
    unittest.main()
