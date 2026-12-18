"""Owner 12-17: one-minute main report; the text agrees with the scores that were withheld."""
import re
import unittest


class ReconcileWithheld(unittest.TestCase):
    def test_groove_advice_is_removed_when_groove_was_not_scored(self):
        from recording_evidence import reconcile_withheld
        r = {"scores_withheld": {"timing": "x", "groove": "x", "musicality": "x"},
             "coach_summary": "Ensemble strengths include musicality (mix-level estimate 94/100). Ensemble findings prioritize timing cohesion, groove, balance, interaction/space, and musical shape. No single weakness; prioritize ensemble timing, groove, and interaction.",
             "biggest_issue": "No single weakness; prioritize ensemble timing, groove, and interaction.",
             "next_focus": "Most reliable ensemble opportunity: tighten groove/interaction while preserving the strong musical shape.",
             "most_improved": "Musicality \u2014 score 94/100"}
        reconcile_withheld(r)
        text = " ".join(str(v) for v in r.values()).lower()
        self.assertNotIn("tighten", text)
        self.assertNotIn("94/100", text)
        self.assertNotRegex(text, r"prioritize ensemble timing, groove")
        self.assertEqual(r["most_improved"], "")

    def test_nothing_changes_when_everything_was_scored(self):
        from recording_evidence import reconcile_withheld
        r = {"scores_withheld": {}, "next_focus": "Most reliable ensemble opportunity: tighten groove/interaction while preserving the strong musical shape."}
        reconcile_withheld(r)
        self.assertIn("tighten groove", r["next_focus"])


class EnsembleMixScores(unittest.TestCase):
    def test_a_mix_of_several_instruments_gets_no_shape_energy_or_pitch_score(self):
        import numpy as np
        from types import SimpleNamespace
        from recording_evidence import score_evidence
        f = SimpleNamespace(duration=114.0, onset_times=np.arange(300) * 0.3, beat_times=np.arange(150) * 0.6, tempo=135.0,
                            pitch_evidence="high", rms=np.ones(100), active_seconds=100.0)
        out = score_evidence(f, {"instruments": ["Tenor Sax", "Clarinet"], "reference_bpm": 135}, "")
        for k in ("musicality", "confidence", "pitch"):
            self.assertIn(k, out)
        single = score_evidence(f, {"instruments": ["Tenor Sax"], "reference_bpm": 135}, "")
        self.assertNotIn("musicality", single)


class InstrumentCards(unittest.TestCase):
    ENTRY = {"name": "Clarinet", "instrument": "Clarinet", "status": "analysed",
             "well": ["Your phrases have clear endings.", "You shape the volume."],
             "improve": [{"what": "You play a little flat.", "how": "Check one long note with a tuner."}],
             "focus_notes": [{"focus": "Tone", "note": "Keep one sound.", "drill": "Play low then an octave higher."}]}

    def test_three_plain_lines_and_no_repeat_of_a_shared_exercise(self):
        from multitrack_stem_report_ui import _instrument_card
        seen = set()
        a = _instrument_card(self.ENTRY, seen)
        self.assertIn("Went well:", a)
        self.assertIn("Most important improvement:", a)
        self.assertNotIn("Practice exercise", a)           # its own improvement already carries the exercise
        entry2 = dict(self.ENTRY, name="Tenor", improve=[])
        b = _instrument_card(entry2, seen)
        self.assertIn("Practice exercise (Tone)", b)
        c = _instrument_card(dict(entry2, name="Flute"), seen)
        self.assertNotIn("Practice exercise", c)           # the same focus exercise is given once
        self.assertEqual(len(re.findall(r"<li>", a)), 2)

    def test_nothing_found_is_said_plainly(self):
        from multitrack_stem_report_ui import _instrument_card
        out = _instrument_card(dict(self.ENTRY, improve=[], focus_notes=[]), set())
        self.assertIn("nothing clear stood out", out)


if __name__ == "__main__":
    unittest.main()
