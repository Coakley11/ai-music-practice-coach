"""Musical contracts: occurrence identity, extension, sources and timed harmony."""
import copy
import json
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from song_coach_context import build_song_coach_context
from song_coach_development import Development, build_development, generation_signature, source_events
from song_coach_form import default_range, development_path, form_bars, section_passages
from song_coach_idea import MusicalIdea, capture_idea, identity_features
from song_coach_state import CoachState, parse_state, reconcile

A = ["Em7", "A7", "Dmaj7", "Gmaj7", "C#m7b5", "F#7", "Bm", "Bm"]
B = ["Dm7", "G7", "Cmaj7", "Cmaj7", "Gm7", "C7", "Fmaj7", "Fmaj7"]


def context(sections=None, order=None, meter="4/4"):
    return build_song_coach_context(identity="custom|development-test", source_kind="custom",
        concert_sections=sections or {"A": A, "B": B}, concert_key="Bm", section_order=order,
        meter=meter, bpm=100, instrument="Piano")


def build(ctx=None, **kwargs):
    return build_development(ctx or context(), **{"start": 1, "end": 16, "level": "Advanced",
        "focus": "Melodic Phrasing", "groove": "Bossa nova", **kwargs})


class FormTests(unittest.TestCase):
    def test_repeated_occurrences_are_not_deduplicated(self):
        ctx = context(order=["A", "B", "A"])
        self.assertEqual(len(form_bars(ctx)), 24)
        self.assertEqual([(p.start, p.end) for p in section_passages(ctx)], [(1, 8), (9, 16), (17, 24)])
        self.assertEqual(form_bars(ctx)[16].occurrence, 2)

    def test_level_defaults_and_units_differ(self):
        ctx = context()
        self.assertEqual(default_range(ctx, "Beginner"), (1, 4))
        self.assertEqual(default_range(ctx, "Intermediate"), (1, 8))
        self.assertTrue(all(p.end - p.start >= 3 for p in development_path(ctx, 1, 16, "Beginner")))
        self.assertEqual(development_path(ctx, 1, 16, "Advanced")[1].role, "contrast")

    def test_harmonic_boundary_is_not_fixed_grid(self):
        ctx = context({"Passage": ["Dm7"] * 3 + ["G7", "Cmaj7", "Cmaj7", "Am7", "D7", "Gmaj7"]})
        path = development_path(ctx, 1, 9, "Advanced")
        self.assertEqual(path[0].end, 9)  # do not create undersized Advanced units
        self.assertEqual(path[0].reason, "Chart section boundary")


class SourceTests(unittest.TestCase):
    def motif(self):
        return {"notes": ["D", "C#", "B"], "midi": [62, 61, 59], "articulation": ["accent"],
                "rhythm_events": [{"on": "0", "dur": "1", "n": 0}, {"on": "1", "dur": "1", "n": 1},
                                  {"on": "2", "dur": "1", "n": 2}, {"on": "3", "dur": "1", "rest": True}]}

    def test_capture_and_json_roundtrip_are_lossless(self):
        raw = self.motif()
        idea = capture_idea("motif", raw, title="My idea", key="D")
        raw["midi"][0] = 99
        restored = MusicalIdea.from_dict(json.loads(json.dumps(idea.to_dict())))
        self.assertEqual(restored.original["midi"], [62, 61, 59])
        self.assertEqual(identity_features(restored)["intervals"], [-1, -2])

    def test_import_survives_application_and_extension(self):
        idea = capture_idea("motif", self.motif(), title="My idea", key="D")
        before = copy.deepcopy(idea.to_dict())
        first = build(end=8, idea=idea)
        extended = build(idea=idea, previous=first)
        self.assertEqual(extended.phrases[:len(first.phrases)], first.phrases)
        self.assertEqual(idea.to_dict(), before)
        self.assertEqual(sum(e.duration_beats for e in source_events(idea, 4)), 4)

    def test_unknown_mission_is_never_silently_relaxed(self):
        idea = capture_idea("mission", self.motif(), title="Enclosures", objective="Enclose every target",
                            constraints={"enclose_every_target": True})
        with self.assertRaisesRegex(ValueError, "cannot enforce"):
            build(idea=idea)

    def test_source_has_size_and_format_boundaries(self):
        with self.assertRaises(ValueError):
            capture_idea("motif", {"x": "x" * 300000}, title="Too big")
        with self.assertRaises(ValueError):
            MusicalIdea.from_dict({"version": 999})
        huge = capture_idea("motif", {"midi": [60], "rhythm_events": [{"on": 0, "dur": 1e12, "n": 0}]}, title="Oversized duration")
        with self.assertRaisesRegex(ValueError, "musical span"):
            source_events(huge, 4)

    def test_legacy_and_new_state_roundtrip(self):
        old, status = parse_state({"identity": "test"})
        self.assertEqual(status, "")
        self.assertEqual(old.idea, {})
        idea = capture_idea("rhythm", {}, title="Space", objective="Leave space")
        state = replace(old, idea=idea.to_dict())
        self.assertEqual(CoachState.from_dict(state.to_dict()), state)
        rec = reconcile({"song_coach_session": state.to_dict()}, context(), level="Advanced", focus="motif_development")
        self.assertEqual(rec.state.idea, state.idea)
        self.assertFalse(rec.state.development)


class MusicTests(unittest.TestCase):
    def test_all_levels_fill_selected_harmonic_timeline(self):
        for level in ("Beginner", "Intermediate", "Advanced"):
            music = build(level=level)
            self.assertEqual(sum(e.duration_beats for p in music.phrases for e in p.events), 64)
            self.assertEqual(Development.from_dict(json.loads(json.dumps(music.to_dict()))), music)

    def test_cross_section_more_than_sixteen_bars(self):
        ctx = context(order=["A", "B", "A"])
        music = build(ctx, start=5, end=24)
        self.assertEqual((music.start, music.end), (5, 24))
        self.assertEqual(sum(e.duration_beats for p in music.phrases for e in p.events), 80)

    def test_extension_keeps_even_a_partial_prior_phrase_exactly(self):
        first = build(end=8)
        extended = build(previous=first)
        self.assertEqual(extended.phrases[0], first.phrases[0])
        self.assertEqual(sum(e.duration_beats for p in extended.phrases for e in p.events), 64)

    def test_real_grooves_change_rhythmic_content(self):
        a, b = build(groove="Jazz swing"), build(groove="Bossa nova")
        self.assertNotEqual([(e.beat, e.duration_beats) for e in a.phrases[0].events],
                            [(e.beat, e.duration_beats) for e in b.phrases[0].events])

    def test_exact_split_bar_harmony_and_no_chord_space(self):
        ctx = context({"Test": ["Dm7:1|G7:3", "Cmaj7", "N.C.", "F#7b9"]*2})
        result = build(ctx, end=8, level="Intermediate")
        self.assertTrue(any(e.chord == "G7" and e.beat == 1 for p in result.phrases for e in p.events))
        self.assertTrue(all(e.is_rest for p in result.phrases for e in p.events if p.start + e.measure == 3))

    def test_quarter_note_constraint_is_checked_after_transformation(self):
        idea = capture_idea("mission", {}, title="Quarter notes only", objective="Quarter notes only",
                            constraints={"quarter_notes_only": True})
        result = build(idea=idea)
        self.assertTrue(all(e.duration_beats == 1 for p in result.phrases for e in p.events))
        ctx = context({"Test": ["C:0.5|G:3.5"]*4})
        with self.assertRaisesRegex(ValueError, "quarter-note rule"):
            build(ctx, end=4, idea=idea, level="Beginner")

    def test_instrument_profiles_change_actual_sounding_register(self):
        flute = build(instrument="Flute")
        bass = build(instrument="Bass", written_offset=12)
        self.assertGreater(min(e.midi for p in flute.phrases for e in p.events if not e.is_rest),
                           max(e.midi for p in bass.phrases for e in p.events if not e.is_rest))

    def test_changed_settings_do_not_reuse_prior_music(self):
        first = build(end=8)
        changed = build(groove="Funk groove", previous=first)
        self.assertNotEqual(first.signature, changed.signature)

    def test_contrast_and_space_are_musical_changes(self):
        plain = build()
        contrast = build(direction="Contrast")
        space = build(direction="More space")
        self.assertEqual(contrast.phrases[1].role, "contrast")
        self.assertGreater(sum(e.duration_beats for p in space.phrases for e in p.events if e.is_rest),
                           sum(e.duration_beats for p in plain.phrases for e in p.events if e.is_rest))

    def test_corrupt_saved_note_events_are_not_trusted(self):
        from song_coach_development import check_saved_development
        good = build()
        first = good.phrases[0]
        events = list(first.events)
        index = next(i for i, e in enumerate(events) if not e.is_rest)
        events[index] = replace(events[index], midi=127)
        bad = replace(good, phrases=(replace(first, events=tuple(events)), *good.phrases[1:]))
        with self.assertRaisesRegex(ValueError, "rebuilding"):
            check_saved_development(bad, context(), None)


if __name__ == "__main__":
    unittest.main()
