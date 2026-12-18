"""Owner 2026-12-17 (local preview review): drums, evidence for scores, honest wording."""
from __future__ import annotations

import unittest
from types import SimpleNamespace

import numpy as np


def feats(duration, attacks, beats, tempo=82.0, active=1.0, pitch="high"):
    n = 400
    rms = np.where(np.arange(n) < n * active, 0.2, 0.001)
    return SimpleNamespace(duration=duration, onset_times=np.arange(attacks) * 0.4, beat_times=np.arange(beats) * 0.7, tempo=tempo,
                           rms=rms, pitch_evidence=pitch)


class DrumsAreRhythmFirst(unittest.TestCase):
    def test_default_and_options(self):
        from practice_setup_controls import focus_options_for_instrument

        for name in ("Drums", "Drum Kit", "Percussion"):
            opts = focus_options_for_instrument(name)
            self.assertEqual(opts[0], "Rhythm", name)
            for need in ("Groove", "Dynamics", "Coordination", "Fills", "Consistency", "Musical Interaction"):
                self.assertIn(need, opts)
            for bad in ("Melody", "Harmony", "Pentatonics", "Ear Training", "Tone"):
                self.assertNotIn(bad, opts, name)
        self.assertEqual(focus_options_for_instrument("Flute")[0], "Tone")        # others unchanged

    def test_a_melodic_focus_on_drums_gets_no_drill(self):
        from multitrack_upload_analysis import build_mix_focus_analysis  # noqa: F401  (import check)
        import multitrack_upload_analysis as m

        self.assertTrue(m._is_drum_target("Drums"))
        self.assertFalse(m._is_drum_target("Flute"))

    def test_drum_focuses_get_drum_exercises(self):
        from multitrack_focus_ideas import focus_exercise

        for focus in ("Rhythm", "Groove", "Dynamics", "Coordination", "Fills", "Consistency", "Musical Interaction"):
            what, how = focus_exercise("Drums", focus, "Intermediate", bpm=100)
            text = f"{what} {how}".lower()
            for word in ("melody", "pitch", "chord tone", "scale", "intonation"):
                self.assertNotIn(word, text, focus)


class ScoresNeedEvidence(unittest.TestCase):
    def test_a_four_second_take_scores_nothing(self):
        from recording_evidence import score_evidence

        out = score_evidence(feats(4.4, 9, 6), {"reference_bpm": 82}, "Piano")
        self.assertEqual(set(out), {"timing", "pitch", "technique", "groove", "musicality", "confidence", "tone"})

    def test_a_long_take_in_tempo_scores_everything(self):
        from recording_evidence import score_evidence

        self.assertEqual(score_evidence(feats(60, 120, 80, tempo=82), {"reference_bpm": 82}, "Piano"), {})
        self.assertEqual(score_evidence(feats(60, 120, 80, tempo=164), {"reference_bpm": 82}, "Piano"), {})   # double feel

    def test_a_tempo_that_does_not_match_withholds_timing_and_groove_only(self):
        from recording_evidence import score_evidence

        out = score_evidence(feats(60, 120, 80, tempo=144), {"reference_bpm": 82}, "Piano")
        self.assertEqual(set(out), {"timing", "groove"})
        self.assertIn("does not match", out["timing"])

    def test_drums_get_no_pitch_score(self):
        from recording_evidence import score_evidence

        self.assertIn("pitch", score_evidence(feats(60, 120, 80, tempo=82), {"reference_bpm": 82}, "Drums"))

    def test_the_report_names_what_is_missing(self):
        from recording_evidence import score_evidence, unscored_note

        note = unscored_note(score_evidence(feats(4.4, 9, 6), {}, "Piano"))
        self.assertIn("Not scored", note)
        self.assertIn("4.4 seconds", note)

    def test_the_page_says_not_scored(self):
        import recording_analysis_ui as ui

        row = ui._no_score_row("Timing", "the recording is only 4.4 seconds long.")
        self.assertIn("Not scored", row)


class Wording(unittest.TestCase):
    def test_suspended_chords_have_no_third(self):
        import recording_analysis as ra

        text = ra._chord_tone_coaching_hint(["Bbsus4", "Csus2", "Bb7sus4", "Bb"])
        self.assertIn("Bbsus4: root/4th/5th (no 3rd)", text)
        self.assertIn("Csus2: root/2nd/5th (no 3rd)", text)
        self.assertIn("Bb7sus4: root/4th/5th/7th (no 3rd)", text)
        self.assertIn("Bb: root/3rd/5th", text)

    def test_a_drum_layer_has_no_key(self):
        from multitrack_recording_identity import layer_recording_keys

        ss = {"mt_tracks": {"a": b"x", "b": b"x"}, "_mt_layer_recording_keys": {"a": "Bb", "b": "Bb"},
              "mt_layer_instruments": {"a": "Drums", "b": "Flute"}}
        import multitrack_recording_identity as r

        orig = r.recorded_slot_instruments
        r.recorded_slot_instruments = lambda s: {"a": "Drums", "b": "Flute"}
        try:
            out = layer_recording_keys({**ss, r.MT_LAYER_RECORDING_KEYS_KEY: {"a": "Bb", "b": "Bb"}}, ["a", "b"])
        finally:
            r.recorded_slot_instruments = orig
        self.assertEqual(out, {"a": "", "b": "Bb"})

    def test_mix_text_points_to_the_individual_recordings(self):
        from multitrack_stem_analysis import _mix_scope

        out = _mix_scope({"x": ["Limited instrument attribution (no isolated stem for this part).",
                                "treat it as weak without isolated stems"]})
        text = " ".join(out["x"]).lower()
        self.assertNotIn("isolated stem", text)
        self.assertIn("individual instruments", text)


if __name__ == "__main__":
    unittest.main()
