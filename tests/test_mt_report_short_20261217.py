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
        self.assertNotIn("General exercise", a)           # its own improvement already carries the exercise
        entry2 = dict(self.ENTRY, name="Tenor", improve=[])
        b = _instrument_card(entry2, seen)
        self.assertIn("General exercise for your Tone focus", b)
        c = _instrument_card(dict(entry2, name="Flute"), seen)
        self.assertNotIn("General exercise", c)           # the same focus exercise is given once
        self.assertEqual(len(re.findall(r"<li>", a)), 2)

    def test_nothing_found_is_said_plainly(self):
        from multitrack_stem_report_ui import _instrument_card
        out = _instrument_card(dict(self.ENTRY, improve=[], focus_notes=[]), set())
        self.assertIn("nothing clear stood out", out)


if __name__ == "__main__":
    unittest.main()


class Refinements1218(unittest.TestCase):
    def test_a_balance_finding_is_said_once(self):
        from multitrack_stem_report_ui import render_stem_sections_html
        stem = {"available": True, "instruments": [],
                "ensemble": {"findings": ["Clarinet is hard to hear next to Tenor Sax. Raise it in the mixer.",
                                          "The band gets softer towards the end - fine for a fade."]}}
        out = render_stem_sections_html(stem, already_said=["Tenor Sax is much louder than the others. Turn it down, or bring the others up."])
        self.assertNotIn("hard to hear", out)
        self.assertIn("softer towards the end", out)

    def test_swing_pulses_count_as_the_project_tempo(self):
        from recording_evidence import tempo_agrees
        self.assertTrue(tempo_agrees(178.2, 135))        # Blue Bossa: 4:3 pulse
        self.assertTrue(tempo_agrees(89.1, 135))         # 2:3
        self.assertFalse(tempo_agrees(144, 82))          # a real mismatch stays one

    def test_stems_that_agree_replace_the_mix_tempo_complaint(self):
        from recording_evidence import explain_mix_tempo_with_stems
        r = {"scores_withheld": {"timing": "Not scored: the beat heard in this recording (about 178 BPM) does not match the project's tempo (135 BPM), so poor timing cannot be told from a different tempo."},
             "coach_summary": "x The beat heard in this recording (about 178 bpm) does not match the project's tempo (135 bpm), so poor timing cannot be told from a different tempo. y",
             "stem_analysis": {"available": True, "instruments": [{"status": "analysed", "measures": {"tempo_difference_pct": -2.0}}]}}
        explain_mix_tempo_with_stems(r)
        self.assertTrue(r["mix_tempo_unreliable"])
        self.assertNotIn("178", r["coach_summary"])

    def test_silence_after_the_last_note_is_not_counted(self):
        import numpy as np
        from recording_analysis import _trim_trailing_silence
        sr = 22050
        y = np.concatenate([np.sin(np.arange(sr * 30) * 0.05) * 0.3, np.zeros(sr * 60)]).astype(np.float32)
        z, removed = _trim_trailing_silence(y, sr)
        self.assertLess(len(z) / sr, 33)
        self.assertGreater(removed, 55)
        self.assertEqual(_trim_trailing_silence(y[: sr * 32], sr)[1], 0.0)

    def test_general_exercise_is_labelled_as_general(self):
        from multitrack_stem_report_ui import _instrument_card
        out = _instrument_card({"name": "Tenor", "status": "analysed", "well": ["Steady."], "improve": [],
                                "focus_notes": [{"focus": "Tone", "note": "n", "drill": "d"}]}, set())
        self.assertIn("not a fault found in this take", out)


class RelatedTempoDoesNotHide(unittest.TestCase):
    def test_a_related_ratio_is_named_not_hidden(self):
        from recording_evidence import tempo_relation_note
        self.assertIn("4:3", tempo_relation_note(178, 135))
        self.assertEqual(tempo_relation_note(136, 135), "")
        self.assertEqual(tempo_relation_note(144, 82), "")          # unrelated: still withheld elsewhere


class ClarinetGlyphOutsideDropdowns(unittest.TestCase):
    def test_text_label_uses_the_clarinet_glyph_and_the_font_carries_it(self):
        from music_feature_icons import instrument_text_label, CLARINET_TEXT_GLYPH
        self.assertTrue(instrument_text_label("Bb Clarinet").startswith(CLARINET_TEXT_GLYPH))
        self.assertNotIn("\U0001F3B6", instrument_text_label("Bb Clarinet"))
        from fontTools.ttLib import TTFont
        from pathlib import Path
        cmap = TTFont(Path(__file__).resolve().parents[1] / "static" / "instrument_icons" / "clarinet.ttf").getBestCmap()
        self.assertIn(ord(CLARINET_TEXT_GLYPH), cmap)
