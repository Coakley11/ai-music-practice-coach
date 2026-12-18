"""Package 4c (2026-12-17): what a recorded line does with the song's own chords.

Lines are built note by note over a known chart, so what is true of them is known: a line that leads into the
chords, the same line over the wrong chords, long notes that fit nothing, an idea that returns, two players
answering each other. Nothing may be claimed about a chart the line was not recorded to."""

from __future__ import annotations

import re
import unittest

import numpy as np

import multitrack_song_coaching as song
from coach_report_summary import attach_musician_report, build_stem_report, render_musician_report_html

BPM = 120
BEAT = 0.5
BARS = ["Dm7", "G7", "Cmaj7", "Cmaj7", "Fm7", "Bb7", "Ebmaj7", "Ebmaj7",
        "Am7", "D7", "Gmaj7", "Gmaj7", "Em7", "A7", "Dm7|G7", "Cmaj7"]


def sig(rows, **over):
    """rows: (beat, beats, midi)."""
    notes = [{"t": b * BEAT, "dur": d * BEAT, "midi": float(m), "cents": 0.0, "wobble": 8.0, "level_db": -20.0}
             for b, d, m in sorted(rows)]
    out = {"kind": "lead", "instrument": "Flute", "name": "Flute", "notes": notes, "placement_sec": 0.0}
    out.update(over)
    return out


def leading_line(chart, *, loops=2):
    """Steps into the 3rd or 7th of each new chord, chord notes on strong beats, a rest every fourth bar."""
    h, rows, m = chart.harmony, [], 72
    for i, start in enumerate(chart.starts):
        stop = chart.starts[i + 1] if i + 1 < len(chart.starts) else chart.end
        guide = min((x for x in range(60, 85) if x % 12 in h.guide(i)), key=lambda x: abs(x - m))
        rows.append((start, .9, guide))
        m = guide
        for b in np.arange(start + 1, stop - 1, 1.0):
            m = min((x for x in range(60, 85) if x % 12 in h.concert[i].chord_pcs and x != m), key=lambda x: abs(x - m))
            rows.append((b, .9, m))
        if i + 1 < len(chart.starts):
            nxt = min((x for x in range(60, 85) if x % 12 in h.guide(i + 1)), key=lambda x: abs(x - m))
            rows.append((stop - 1, .9, nxt + (1 if m >= nxt else -1)))
            m = nxt
    return rows


class AnotherTempo(unittest.TestCase):
    def test_a_line_at_another_tempo_is_never_compared_with_the_chords(self):
        from multitrack_time_feel import TimeFeel

        chart = song.build_chart(BARS, key="C", loops=2, meter="4/4")
        row = sig(leading_line(chart), feel=TimeFeel(True, notes=90, beats=120.0, other_tempo=True))
        facts = song.line_facts(row, chart, BPM)
        self.assertFalse(facts.ok)
        self.assertEqual(song.harmony_lines(facts, level="Advanced"), ([], []))

    def test_the_report_opens_with_what_could_not_be_compared(self):
        line = "These recordings do not follow the project's tempo (160 BPM), so timing is not judged."
        stem = {"available": True, "level": "Intermediate", "other_tempo": ["Flute", "Drums"],
                "instruments": [{"name": "Flute", "instrument": "Flute", "status": "analysed", "well": [], "improve": [], "focus_notes": []}],
                "ensemble": {"well": [], "improve": [line], "findings": [line]}}
        rep = build_stem_report({"ok": True, "level": "Intermediate", "reference_bpm": 160, "practice_bpm": 160}, stem)
        html = render_musician_report_html(rep)
        self.assertIn("not follow the project", html)
        self.assertNotIn("Work on this together first", html)
        self.assertNotIn("Recorded at", html)


class TheChart(unittest.TestCase):
    def test_bars_split_bars_and_repeats(self):
        chart = song.build_chart(BARS, key="C", loops=2, meter="4/4")
        self.assertEqual(chart.end, 2 * 16 * 4)
        self.assertEqual(chart.form_bars, 16)
        self.assertIn(58.0, chart.starts.tolist(), "the second chord of a split bar starts on beat 3")
        self.assertEqual(chart.chords[0], "Dm7")

    def test_a_tenor_reads_its_own_chords(self):
        concert = {"bars": BARS, "key": "C", "loops": 1, "meter": "4/4"}
        chart = song.chart_for_player(concert, "Tenor saxophone (Bb)")
        self.assertEqual(chart.chords[0], "Dm7")
        self.assertEqual(chart.shown[0], "Em7")
        self.assertEqual(chart.harmony.name(5, 0), "G")          # concert F is written G for a tenor

    def test_no_chart_for_a_take_in_another_key_or_an_unreadable_chart(self):
        concert = {"bars": BARS, "key": "C", "loops": 1, "meter": "4/4"}
        self.assertIsNone(song.chart_for_player(concert, "Flute", recorded_key="D"))
        self.assertIsNotNone(song.chart_for_player(concert, "Flute", recorded_key="C"))
        self.assertIsNone(song.build_chart(["", ""], key="C"))

    def test_the_chart_goes_with_the_send_only_for_the_recordings_own_song(self):
        from unittest import mock

        state = {}
        song.remember_chart(state, BARS, key="C", loops=2, meter="4/4")
        with mock.patch("multitrack_work_state.recording_owned_by", return_value=True):
            self.assertEqual(song.chart_for_send(state)["bars"], BARS)
        with mock.patch("multitrack_work_state.recording_owned_by", return_value=False):
            self.assertEqual(song.chart_for_send(state), {})


class TheLineAgainstTheChords(unittest.TestCase):
    def setUp(self):
        self.chart = song.build_chart(BARS, key="C", loops=2, meter="4/4")
        self.rows = leading_line(self.chart)

    def test_a_line_that_leads_into_the_chords_is_recognised_with_the_place(self):
        facts = song.line_facts(sig(self.rows), self.chart, BPM)
        self.assertTrue(facts.ok and facts.follows)
        self.assertGreaterEqual(len(facts.arrivals), 5)
        good, work = song.harmony_lines(facts, level="Advanced")
        self.assertRegex(good[0], r"at \d:\d\d, .* resolves to .*, the (3rd|7th|major 7th) of ")
        self.assertFalse([w for w in work if w["key"] != "rhythm"], work)     # (it is all quarter notes)

    def test_nothing_is_claimed_over_the_wrong_chords(self):
        from music_theory import transpose_chord

        for steps in (1, 6):
            wrong = song.build_chart(["|".join(transpose_chord(c, steps) for c in b.split("|")) for b in BARS], key="C",
                                     loops=2, meter="4/4")
            facts = song.line_facts(sig(self.rows), wrong, BPM)
            self.assertFalse(facts.follows)
            for level in ("Beginner", "Intermediate", "Advanced"):
                text = " ".join(song.harmony_lines(facts, level=level)[0])
                self.assertNotRegex(text, r"fit the chords|follow|chords change\.|lead into|carries", level)

    def test_long_notes_that_fit_nothing(self):
        rows = [r for r in self.rows if not (16 <= r[0] < 20 or 80 <= r[0] < 84)]
        rows += [(16, 2.5, 78), (80, 2.5, 78)]                    # F sharp held over F minor 7, then left by a leap
        facts = song.line_facts(sig(rows), self.chart, BPM)
        self.assertGreaterEqual(len(facts.stuck), 2)
        _, work = song.harmony_lines(facts, level="Intermediate")
        self.assertRegex(work[0]["what"], r"at 0:\d\d")
        _, work = song.harmony_lines(facts, level="Beginner")
        self.assertIsNone(re.search(r"[A-G][b#♭♯]?(m|maj)?7", work[0]["what"] + work[0]["how"]), work)

    def test_a_tension_that_resolves_is_not_a_mistake(self):
        rows = [r for r in self.rows if not (16 <= r[0] < 20 or 80 <= r[0] < 84)]
        rows += [(16, 1.9, 78), (18, 1.8, 77), (80, 1.9, 78), (82, 1.8, 77)]
        self.assertEqual(song.line_facts(sig(rows), self.chart, BPM).stuck, [])

    def test_an_idea_that_comes_back(self):
        cell = [(0, .9, 0), (1.5, .4, 2), (2, .4, 4), (2.5, .9, 7), (4, 1.5, 5)]
        rows = [(s + b, d, 67 + k + m) for s, k in ((0, 0), (8, 2), (16, 5), (24, 3), (32, 0), (40, 2)) for b, d, m in cell]
        facts = song.line_facts(sig(rows), self.chart, BPM)
        self.assertTrue(facts.ideas)
        self.assertIn(facts.ideas[0]["how"], ("moved", "varied"))
        self.assertIn("bring it back", " ".join(song.harmony_lines(facts, level="Beginner")[0]))

    def test_too_few_notes_says_nothing(self):
        facts = song.line_facts(sig(self.rows[:10]), self.chart, BPM)
        self.assertFalse(facts.ok)
        self.assertEqual(song.harmony_lines(facts, level="Advanced"), ([], []))

    def test_only_the_part_before_the_player_leaves_the_tempo_is_compared(self):
        from multitrack_time_feel import TimeFeel

        lost = TimeFeel(True, confident=True, tempo_track=tuple((float(t), 0.0 if t < 40 else -8.0) for t in range(0, 65, 2)))
        facts = song.line_facts(sig(self.rows, feel=lost), self.chart, BPM)
        self.assertTrue(facts.ok)
        self.assertLess(max(a["t"] for a in facts.arrivals), 52.0)
        gone = TimeFeel(True, confident=True, tempo_track=((0.0, -8.0), (64.0, -8.0)))
        self.assertFalse(song.line_facts(sig(self.rows, feel=gone), self.chart, BPM).ok)


class TwoPlayersTalking(unittest.TestCase):
    def test_answers_are_noticed_and_playing_together_is_not(self):
        phrase = [(0, .9, 72), (1, .9, 74), (2, .9, 76), (3, 1.5, 74), (5, .9, 72)]
        a = sig([(s + b, d, m) for s in (0, 16, 32, 48) for b, d, m in phrase], name="Flute")
        b = sig([(s + b, d, m - 12) for s in (8, 24, 40, 56) for b, d, m in phrase], name="Tenor")
        lines = song.conversation_lines([a, b], level="Intermediate", bpm=BPM)
        self.assertIn("answer each other", lines[0])
        same = sig([(s + b, d, m - 12) for s in (0, 16, 32, 48) for b, d, m in phrase], name="Tenor")
        self.assertEqual(song.conversation_lines([a, same], level="Intermediate", bpm=BPM), [])


class OneReport(unittest.TestCase):
    STEM = {
        "available": True, "level": "Intermediate",
        "instruments": [
            {"name": "Flute", "instrument": "Flute", "status": "analysed", "well": ["Your notes are in tune and held steady."],
             "improve": [], "song_well": ["Your strong notes follow the chords of the song."],
             "focus_notes": [{"focus": "Tone", "note": "Keep the same sound.", "drill": "Match the sound."}]},
            {"name": "Tenor", "instrument": "Tenor saxophone (Bb)", "status": "analysed", "well": [],
             "improve": [{"key": "time", "what": "The tempo drops from about 0:31.", "how": "Use the click on 2 and 4."}],
             "focus_notes": []},
        ],
        "ensemble": {"well": ["Flute and Drums held the same pulse through the take."],
                     "improve": ["Tenor moves behind Drums from about 0:44. Loop that spot together."],
                     "findings": ["Flute and Drums held the same pulse through the take.",
                                  "Tenor moves behind Drums from about 0:44. Loop that spot together."]},
    }

    def _html(self, level="Intermediate"):
        from multitrack_stem_report_ui import render_stem_sections_html

        stem = dict(self.STEM, level=level)
        result = attach_musician_report({"ok": True, "reference_bpm": 130, "level": level, "stem_analysis": stem})
        rep = result["musician_report"]
        return rep, render_musician_report_html(rep, stems_html=render_stem_sections_html(stem, already_said=rep["band_said"]))

    def test_measured_parts_replace_the_guessed_ones_and_nothing_is_said_twice(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            rep, html = self._html(level)
            self.assertTrue(rep["stems"])
            for line in (*self.STEM["ensemble"]["findings"], self.STEM["instruments"][1]["improve"][0]["how"]):
                self.assertEqual(html.count(line), 1, (level, line))
            self.assertIn("Tenor: start with the metronome exercise.", html)
            self.assertNotIn("practice ideas", html)

    def test_dashboard_has_the_sections_once(self):
        from recording_analysis_ui import render_analysis_dashboard

        result = attach_musician_report({"ok": True, "reference_bpm": 130, "scores": {}, "categories": {}, "coach_summary": "Mix.",
                                         "stem_analysis": self.STEM})
        html = render_analysis_dashboard(result)
        self.assertEqual(html.count("Individual instruments (from your separate recordings)"), 1)
        self.assertLess(html.index("Overall performance"), html.index("Individual instruments"))
        self.assertLess(html.index("Individual instruments"), html.index("Detailed analysis"))

    def test_without_separate_recordings_the_report_is_the_usual_one(self):
        result = attach_musician_report({"ok": True, "instruments": ["Flute"], "level": "Beginner",
                                         "stem_analysis": {"available": False, "reason": "x"}})
        self.assertNotIn("stems", result["musician_report"])

    def test_nothing_wrong_is_not_filled_with_something(self):
        stem = {"available": True, "instruments": [dict(self.STEM["instruments"][0])], "ensemble": {"well": [], "improve": []}}
        rep = build_stem_report({"ok": True, "level": "Advanced"}, stem)
        self.assertIn("Nothing big stood out", rep["overall"])


if __name__ == "__main__":
    unittest.main()
