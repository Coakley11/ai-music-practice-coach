"""Owner 2026-12-17: Intermediate and Advanced melodies must stop sounding like someone avoiding wrong notes.

Accented tensions that resolve, colours held at Advanced, enclosures (the point of Bebop Phrasing). Beginner unchanged."""

from __future__ import annotations

import hashlib
import random
import unittest

import practice_melody_composer as composer
from chord_scale_selection import chord_scale_pcs
from notation_exercise_patterns import chord_tone_pcs

SWING = (["Dm7", "G7", "Cmaj7", "A7", "Dm7", "G7", "Cmaj7", "Cmaj7"], "C", "swing")
BOSSA = (["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7alt", "Cm7", "Cm7"], "Cm", "bossa")
POP = (["G", "D", "Em", "C", "G", "D", "C", "C"], "G", "pop")
SEEDS = range(30)


def line(song, level, focus="", seed=0):
    chords, key, style = song
    events, _ = composer.compose_section(
        chords=chords, key_center=key, level=level, tempo_bpm=120, beats_per_measure=4, rng=random.Random(seed),
        start_midi=67, style=style, intent=composer.note_intent(focus))
    return events


def sounding(events):
    return [e for e in events if not e.is_rest]


def accented_share(level, focus=""):
    strong = inside = 0
    for song in (SWING, BOSSA, POP):
        for seed in SEEDS:
            for e in sounding(line(song, level, focus, seed)):
                if e.beat in (0.0, 2.0) or e.duration_beats >= 1.5:
                    strong += 1
                    inside += e.midi % 12 in chord_tone_pcs(song[0][e.measure], song[1])
    return inside / strong


class LevelTests(unittest.TestCase):
    def test_beginner_is_chord_tones_only_and_levels_open_up(self):
        self.assertEqual(accented_share("Beginner"), 1.0)
        intermediate, advanced = accented_share("Intermediate"), accented_share("Advanced")
        self.assertTrue(0.75 <= intermediate <= 0.95, intermediate)
        self.assertTrue(0.55 <= advanced <= 0.82, advanced)
        self.assertLess(advanced, intermediate - 0.05)

    def test_beginner_melodies_are_the_same_as_before(self):
        digest = hashlib.sha256()
        for song in (SWING, POP):
            for seed in SEEDS:
                digest.update(repr([(e.measure, e.beat, e.duration_beats, e.midi) for e in line(song, "Beginner", "", seed)]).encode())
        self.assertEqual(digest.hexdigest()[:16], "269558db9f2c03b3")


class PurposeTests(unittest.TestCase):
    def test_every_tension_resolves_or_belongs_on_the_chord(self):
        for song in (SWING, BOSSA, POP):
            chords, key, _ = song
            for level in ("Intermediate", "Advanced"):
                for focus in ("", "Bebop Phrasing", "Improvisation"):
                    for seed in SEEDS:
                        notes = sounding(line(song, level, focus, seed))
                        for e, after in zip(notes, notes[1:] + [None]):
                            if e.tone_role != "tension":
                                continue
                            chord = chords[e.measure]
                            self.assertIn(e.midi % 12, chord_scale_pcs(chord, key), (chord, e))
                            resolves = after is not None and abs(after.midi - e.midi) <= 2 and after.midi % 12 in chord_tone_pcs(chords[after.measure], key)
                            if not resolves:
                                self.assertEqual(level, "Advanced", (chord, e))
                                root = chord_tone_pcs(chord, key)[0]
                                self.assertIn((e.midi - root) % 12, {2, 5, 6, 9}, (chord, e))

    def test_a_natural_eleventh_never_sits_on_a_major_third(self):
        for seed in SEEDS:
            notes = sounding(line(SWING, "Advanced", "", seed))
            for e, after in zip(notes, notes[1:] + [None]):
                if e.measure == 2 and e.tone_role == "tension" and e.midi % 12 == 5:
                    self.assertTrue(after and abs(after.midi - e.midi) <= 2)

    def test_enclosures_land_on_their_target(self):
        seen = 0
        for seed in SEEDS:
            notes = sounding(line(SWING, "Advanced", "Bebop Phrasing", seed))
            for a, b, c in zip(notes, notes[1:], notes[2:]):
                if a.tone_role == b.tone_role == "enclosure":
                    seen += 1
                    self.assertEqual(c.tone_role, "chord_tone")
                    self.assertTrue(min(a.midi, b.midi) < c.midi < max(a.midi, b.midi), (a, b, c))
        self.assertGreater(seen, 20)

    def test_phrase_endings_stay_settled(self):
        for song in (SWING, BOSSA, POP):
            for level in ("Intermediate", "Advanced"):
                for seed in SEEDS:
                    last = sounding(line(song, level, "", seed))[-1]
                    self.assertIn(last.midi % 12, chord_tone_pcs(song[0][last.measure], song[1])[:2])


class FocusTests(unittest.TestCase):
    def test_bebop_is_not_the_same_as_no_focus(self):
        # An enclosure needs four notes in a row with room to circle the target: fewer places at Intermediate.
        for level, least in (("Intermediate", 18), ("Advanced", 25)):
            different = sum([e.midi for e in sounding(line(SWING, level, "Bebop Phrasing", s))] != [e.midi for e in sounding(line(SWING, level, "", s))] for s in SEEDS)
            self.assertGreaterEqual(different, least, level)

    def test_chord_tone_focuses_stay_on_chord_tones(self):
        for focus in ("Guide Tones", "Triads", "Walking Bass", "Pentatonics"):
            self.assertEqual(accented_share("Advanced", focus), 1.0, focus)

    def test_marking_focuses_still_leave_the_notes_alone(self):
        self.assertEqual(line(SWING, "Advanced", "Dynamics", 3), line(SWING, "Advanced", "", 3))


if __name__ == "__main__":
    unittest.main()
