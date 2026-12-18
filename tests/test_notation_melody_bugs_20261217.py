"""2026-12-17: plain defects in Practice Notation and Practice Melody (no change of musical style).

- the default difficulty printed 4/4 bars holding three beats (wind, voice, piano);
- a split bar (Dm7|G7) showed the second chord over the first chord's notes;
- altered dominants got the natural 5th their symbol denies (melody, bass, piano voicings);
- a Pentatonics focus in Auto ran the seven-note scale; Voice and Other sat around C3 on a treble staff."""

from __future__ import annotations

import random
import re
import unittest
from fractions import Fraction

import practice_melody_composer as composer
import practice_notation as pn
from chord_navigation_notation import build_bass_line, build_connected_piano_voicings
from notation_exercise_patterns import bar_chords, bar_rhythm, build_exercise_events, chord_tone_pcs, pentatonic_pcs

SEMITONE = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def notation(instrument, difficulty="medium", mode="auto", chords=("Dm7", "G7", "Cmaj7", "A7"), focus="", groove="Jazz swing"):
    return pn.generate_practice_notation(
        song_title="T", artist="", display_key="C", original_key="C", bpm=120, groove_style=groove, instrument=instrument,
        focus=focus, section_focus="A", sections={"A": list(chords)}, difficulty=difficulty, exercise_mode=mode)


def music(abc: str) -> str:
    body = " ".join(ln for ln in abc.splitlines() if not re.match(r"^[A-Za-z]:", ln) and not ln.startswith("%"))
    return re.sub(r"![^!]*!", "", body)


def bar_totals(abc: str) -> list[Fraction]:
    totals = []
    for bar in re.sub(r'"[^"]*"', "", music(abc)).split("|"):
        bar = re.sub(r"\[([^\]]+)\]", "C", bar)               # a chord counts once, with the length written after it
        if bar.strip():
            totals.append(sum((Fraction(n or 1) for n in re.findall(r"[_=^]*[A-Ga-gz][,']*(\d*)", bar)), Fraction(0)))
    return totals


def printed_midis(abc: str) -> list[int]:
    return [60 + SEMITONE[n.upper()] + 12 * n.islower() + 12 * o.count("'") - 12 * o.count(",") + a.count("^") - a.count("_")
            for a, n, o in re.findall(r"([_=^]*)([A-Ga-g])([,']*)", re.sub(r'"[^"]*"', "", music(abc)))]


class FullBarTests(unittest.TestCase):
    def test_every_bar_holds_four_beats(self):
        songs = (("Dm7", "G7", "Cmaj7", "A7"), ("Dm7b5|G7b9", "Cm7"), ("C|F|G", "C"), ("Em:3.5|G:0.5p", "C"), ("C|F|G|Am", "C"))
        for instrument in ("Flute", "Tenor Saxophone", "Trumpet", "Clarinet", "Voice", "Other", "Piano", "Bass"):
            for difficulty in ("easy", "medium", "advanced"):
                for mode in ("auto", "scales", "arpeggios"):
                    for chords in songs:
                        abc = notation(instrument, difficulty, mode, chords).abc
                        self.assertEqual(set(bar_totals(abc)), {Fraction(8)}, (instrument, difficulty, mode, chords, abc))

    def test_rhythm(self):
        self.assertEqual(bar_rhythm(6), [0.5, 0.5, 1.0, 0.5, 0.5, 1.0])
        self.assertEqual(bar_rhythm(4), [1.0] * 4)
        self.assertEqual(bar_rhythm(8), [0.5] * 8)
        for count in range(1, 9):
            self.assertAlmostEqual(sum(bar_rhythm(count)), 4.0)

    def test_piano_keeps_its_own_comping_rhythm(self):
        self.assertIn("]3 ", notation("Piano", "medium").abc)       # dotted-quarter hits, not three equal ones


class SplitBarTests(unittest.TestCase):
    def test_chord_starts(self):
        self.assertEqual(bar_chords("Dm7|G7"), [(0.0, "Dm7"), (2.0, "G7")])
        self.assertEqual(bar_chords("Em:3.5|G:0.5p"), [(0.0, "Em"), (3.5, "G")])
        self.assertEqual(bar_chords("Cmaj7"), [(0.0, "Cmaj7")])

    def test_each_half_uses_its_own_chord(self):
        events, _ = build_exercise_events(["Dm7b5|G7b9", "Cm7"], level="Intermediate", instrument="Flute", mode="arpeggios")
        for e in (e for e in events if e.measure == 0):
            chord = "Dm7b5" if e.beat < 2 else "G7b9"
            self.assertEqual(e.chord, chord)
            self.assertIn(e.midi % 12, chord_tone_pcs(chord))

    def test_bass_plays_the_root_where_each_chord_starts(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            for groove in ("Jazz swing", "Bossa nova", "Jazz ballad", "Pop"):
                events = build_bass_line(["Dm7|G7", "Cmaj7"], level=level, groove_style=groove)
                second = [e for e in events if e.measure == 0 and not e.is_rest and abs(e.beat - 2.0) < 1e-6]
                self.assertEqual([e.midi % 12 for e in second], [7], (level, groove))
                self.assertAlmostEqual(sum(e.duration_beats for e in events if e.measure == 0), 4.0)

    def test_piano_voices_both_chords(self):
        hits = [v for v in build_connected_piano_voicings(["Dm7|G7"], level="Intermediate")]
        self.assertEqual([(v.beat, v.chord) for v in hits], [(0.0, "Dm7"), (2.0, "G7")])


class AlteredFifthTests(unittest.TestCase):
    PROGRESSION = ["Dm7", "G7alt", "Cm7", "F7#5"]

    def test_melody_never_rests_on_the_natural_fifth(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            for intent in ("", "pentatonics"):
                for seed in range(12):
                    events, _ = composer.compose_section(
                        chords=self.PROGRESSION, key_center="C", level=level, tempo_bpm=120, beats_per_measure=4,
                        rng=random.Random(seed), start_midi=67, style="swing", intent=intent)
                    notes = [e for e in events if not e.is_rest]
                    for now, after in zip(notes, notes[1:] + [None]):
                        if (now.measure % 4, now.midi % 12) in ((1, 2), (3, 0)):
                            # only as a half-step approach that resolves into the next bar
                            self.assertTrue(after and after.measure > now.measure and abs(after.midi - now.midi) == 1, (level, seed, now))

    def test_bass_and_piano(self):
        for e in build_bass_line(["G7alt", "Cm7"], level="Beginner"):
            self.assertFalse(e.measure == 0 and e.midi % 12 == 2)
        for v in build_connected_piano_voicings(["G7alt"], level="Intermediate"):
            self.assertNotIn(2, [m % 12 for m in v.midis])

    def test_plain_chords_are_untouched(self):
        for chord, tones in (("G7", [7, 11, 2, 5]), ("G7b9", [7, 11, 2, 5]), ("Dm7b5", [2, 5, 8, 0]), ("Cmaj7", [0, 4, 7, 11])):
            self.assertEqual(composer._pcs(chord), tones)


class PentatonicTests(unittest.TestCase):
    def test_pools(self):
        self.assertEqual(pentatonic_pcs("Cmaj7"), [0, 2, 4, 7, 9])
        self.assertEqual(pentatonic_pcs("Am7"), [9, 0, 2, 4, 7])
        for chord, natural_fifth in (("Bm7b5", 6), ("G7alt", 2), ("C7#5", 7), ("C7b5", 7), ("Cdim7", 7)):
            self.assertNotIn(natural_fifth, pentatonic_pcs(chord), chord)

    def test_auto_and_scales_run_five_notes(self):
        for mode in ("auto", "scales"):
            pcs = {m % 12 for m in printed_midis(notation("Flute", "medium", mode, ("Cmaj7",), "Pentatonics").abc)}
            self.assertLessEqual(pcs, {0, 2, 4, 7, 9}, mode)


class RegisterTests(unittest.TestCase):
    def test_voice_and_other_sit_on_the_treble_staff(self):
        for instrument, low, high in (("Voice", 57, 79), ("Other", 57, 81)):
            for difficulty in ("easy", "medium", "advanced"):
                for mode in ("auto", "scales", "arpeggios"):
                    notes = printed_midis(notation(instrument, difficulty, mode).abc)
                    self.assertGreaterEqual(min(notes), low, (instrument, difficulty, mode))
                    self.assertLessEqual(max(notes), high, (instrument, difficulty, mode))


if __name__ == "__main__":
    unittest.main()
