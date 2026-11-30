"""Backing page "How to Play Along" tips for Beginners (user, 2026-11-30).

Pure tests of backing_play_along_tips plus a source-level check that the Backing page shows them only to
Beginners and no longer shows the old "Quick coaching" expander.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

from backing_play_along_tips import (
    _third,
    beginner_play_along_tips,
    chords_in_scope,
    play_along_title,
    project_chords,
)
from instrument_transposition import written_key_for_type
from music_theory import pitch_class_from_spelled_note, spell_chord_tones
from song_card_guidance import BEGINNER_FORBIDDEN

ROOT = Path(__file__).resolve().parents[1]
JAZZ_BLUES_CONCERT = ["Bb7", "Eb7", "Bb7", "F7"]


def _tips(**kw):
    base = dict(
        instrument="Flute",
        transposing_type="",
        focus="Tone",
        groove="Pop groove",
        concert_key="C",
        written_key="C",
        bpm=90,
        meter="4/4",
        scope_label="Verse",
        chords_written=["C", "F", "G"],
    )
    base.update(kw)
    return beginner_play_along_tips(**base)


def _text(tips) -> str:
    return " ".join(tips)


def _ascii(note: str) -> str:
    return note.replace("♭", "b").replace("♯", "#")


class TransposedNoteNames(unittest.TestCase):
    def _sax(self, t_type: str):
        written = written_key_for_type("Bb", t_type)
        chords = project_chords(JAZZ_BLUES_CONCERT, from_key="Bb", to_key=written)
        return written, _tips(
            instrument="Saxophone",
            transposing_type=t_type,
            focus="Tone",
            groove="Jazz swing",
            concert_key="Bb",
            written_key=written,
            scope_label="A",
            chords_written=chords,
        )

    def test_bb_tenor_in_concert_bb_names_written_c_roots(self):
        written, tips = self._sax("Tenor saxophone (Bb)")
        self.assertEqual(written, "C")
        first = tips[0]
        self.assertIn("C (for C7), F (for F7) and G (for G7)", first)
        self.assertIn("written notes for your tenor sax", first)
        self.assertNotIn("B♭", first)

    def test_eb_alto_in_concert_bb_names_written_g_roots(self):
        written, tips = self._sax("Alto saxophone (Eb)")
        self.assertEqual(written, "G")
        self.assertIn("G (for G7), C (for C7) and D (for D7)", tips[0])
        self.assertIn("written notes for your alto sax", tips[0])
        self.assertIn("B (for G7)", tips[1])  # the written third, not concert D

    def test_concert_instruments_name_concert_roots(self):
        for inst in ("Flute", "Violin"):
            tips = _tips(instrument=inst, concert_key="Bb", written_key="Bb", chords_written=JAZZ_BLUES_CONCERT)
            self.assertIn("B♭ (for B♭7), E♭ (for E♭7) and F (for F7)", tips[0], inst)
            self.assertNotIn("written notes", _text(tips))


class ThirdsAreChordThirds(unittest.TestCase):
    def test_third_matches_quality(self):
        cases = {
            "C": "E", "Cm": "E♭", "C7": "E", "Cm7": "E♭", "Cmaj7": "E", "Bm7b5": "D", "Bdim": "D",
            "Bø7": "D", "F#7": "A♯", "Ebm6": "G♭", "Db9": "F", "Am": "C", "CmMaj7": "E♭",
        }
        for chord, third in cases.items():
            self.assertEqual(_third(chord), third, chord)

    def test_chords_without_a_third_name_none(self):
        for chord in ("Csus4", "G7sus4", "Csus2", "C5"):
            self.assertEqual(_third(chord), "", chord)

    def test_tip_thirds_for_minor_major_dom7_half_dim(self):
        tips = _tips(chords_written=["Dm7", "G7", "Cmaj7", "Bm7b5"])
        second = tips[1]
        for expected in ("F (for Dm7)", "B (for G7)", "E (for Cmaj7)", "D (for Bm7♭5)"):
            self.assertIn(expected, second)

    def test_every_named_note_is_a_tone_of_its_chord(self):
        """No tip names a note that clashes with the chord it is paired with."""
        chords = ["Dm7", "G7", "Cmaj7", "Bm7b5", "E7#9", "Am", "Fmaj7", "Bb7", "C/E", "Gsus4"]
        for fam_inst, focus in (("Flute", "Tone"), ("Saxophone", "Improvisation"), ("Bass", "Groove")):
            for start in range(0, len(chords), 4):
                tips = _tips(instrument=fam_inst, focus=focus, chords_written=chords[start:start + 4])
                for note, chord in re.findall(r"([A-G][♭♯]?) \(for ([^)]+)\)", _text(tips)):
                    tones = {pitch_class_from_spelled_note(t) for t in spell_chord_tones(_ascii(chord))}
                    if "/" in chord:
                        tones.add(pitch_class_from_spelled_note(_ascii(chord).split("/", 1)[1]))
                    self.assertIn(pitch_class_from_spelled_note(_ascii(note)), tones, (fam_inst, note, chord))


class KindOfTip(unittest.TestCase):
    def test_guitar_rock_strums(self):
        tips = _tips(instrument="Guitar", focus="Strumming", groove="Rock groove", chords_written=["G", "D", "Em", "C"])
        self.assertIn("strumming down on beats 1 and 3", tips[0])
        self.assertIn("G, D, Em and C", tips[0])
        self.assertIn("2 and 4", tips[1])

    def test_voice_ballad_sings_and_breathes(self):
        tips = _tips(instrument="Voice", focus="Breath Control", groove="Ballad", bpm=68, voice_mode=True)
        text = _text(tips).lower()
        self.assertIn("sing", text)
        self.assertIn("breathe", text)
        self.assertNotIn("strum", text)

    def test_piano_blues_uses_both_hands(self):
        tips = _tips(instrument="Piano", focus="Voicings", groove="Blues shuffle", chords_written=["F7", "Bb7", "C7"])
        text = _text(tips)
        self.assertIn("right hand", text)
        self.assertIn("left hand on beat 1", text)
        self.assertIn("F7, B♭7 and C7", text)

    def test_flute_with_practice_melody_practises_the_melody(self):
        tips = _tips(instrument="Flute", focus="Phrasing", has_practice_melody=True, scope_label="Chorus")
        text = _text(tips)
        self.assertIn("Practice Melody", text)
        self.assertIn("first two bars of the chorus", text)
        self.assertIn("steady breath", text)

    def test_wind_without_melody_starts_on_roots(self):
        tips = _tips(instrument="Trumpet", transposing_type="", focus="Tone")
        self.assertIn("root note of each chord", tips[0])
        self.assertIn("third of each chord", tips[1])

    def test_improvisation_focus_makes_up_ideas_from_chord_notes(self):
        tips = _tips(instrument="Guitar", focus="Soloing", chords_written=["Am", "G"])
        self.assertIn("one note at a time", tips[0])
        self.assertIn("Make up short ideas", tips[1])

    def test_bass_plays_roots_and_slash_bass(self):
        tips = _tips(instrument="Bass", focus="Groove", chords_written=["C", "C/E", "F"])
        self.assertIn("C, E (for C/E) and F", tips[0])


class RhythmAndTempo(unittest.TestCase):
    def test_six_eight_counts_six_with_two_big_beats(self):
        tips = _tips(instrument="Guitar", focus="Strumming", meter="6/8", bpm=60)
        self.assertIn("1-2-3-4-5-6", _text(tips))
        self.assertIn("beats 1 and 4", _text(tips))

    def test_three_four(self):
        tips = _tips(instrument="Bass", focus="Groove", meter="3/4")
        self.assertIn("Count 1-2-3", _text(tips))

    def test_slower_tempo_only_when_fast(self):
        self.assertNotIn("BPM", _text(_tips(bpm=96)))
        fast = _text(_tips(bpm=150))
        self.assertIn("about 105 BPM", fast)
        # Compound meter BPM counts the big beat: 96 in 6/8 is already quick.
        self.assertIn("BPM", _text(_tips(meter="6/8", bpm=96)))


class ScopeAndTitle(unittest.TestCase):
    def test_scope_label_in_title_and_tip(self):
        self.assertEqual(play_along_title("Chorus"), "🎯 How to Play Along — Chorus")
        self.assertEqual(play_along_title(""), "🎯 How to Play Along — Full song")
        self.assertIn("Sing Along", play_along_title("Verse", voice_mode=True))
        self.assertIn("the chorus", _tips(scope_label="Chorus")[0])
        self.assertIn("the A section", _tips(scope_label="A")[0])
        self.assertIn("the song", _tips(scope_label="Full song")[0])
        self.assertIn("these sections", _tips(scope_label="Verse + Chorus")[0])

    def test_chords_in_scope_uses_every_selected_section(self):
        sections = {
            "Intro": ["C:2|G:2", "N.C."],
            "Verse": ["Am", "F", "C", "G"],
            "Chorus": ["F", "G", "Em", "Am"],
        }
        self.assertEqual(chords_in_scope(sections, ["Chorus", "Verse"]), ["F", "G", "Em", "Am", "C"])
        self.assertEqual(chords_in_scope(sections, [], ["Verse", "Intro", "Chorus"]), ["Am", "F", "C", "G", "Em"])
        self.assertEqual(chords_in_scope(sections, ["Intro"]), ["C", "G"])


class LanguageAndDeterminism(unittest.TestCase):
    INSTRUMENTS = ("Guitar", "Piano", "Bass", "Voice", "Saxophone", "Flute", "Trumpet", "Clarinet", "Violin")
    FOCUSES = ("Tone", "Strumming", "Voicings", "Groove", "Improvisation", "Melody", "Pitch Accuracy",
               "Harmony Singing", "Guide Tones", "Bebop Phrasing", "Pentatonics", "Ear Training", "")
    GROOVES = ("Pop groove", "Rock groove", "Funk groove", "Jazz swing", "Bossa nova", "Ballad", "Blues shuffle")

    def test_no_jargon_and_one_or_two_tips(self):
        for inst in self.INSTRUMENTS:
            for focus in self.FOCUSES:
                for groove in self.GROOVES:
                    for meter in ("4/4", "3/4", "6/8"):
                        for pm in (False, True):
                            tips = _tips(
                                instrument=inst, focus=focus, groove=groove, meter=meter, has_practice_melody=pm,
                                voice_mode=inst == "Voice", chords_written=["Dm7", "G7", "Cmaj7", "A7"], bpm=140,
                            )
                            self.assertTrue(1 <= len(tips) <= 2, (inst, focus, groove, meter))
                            self.assertTrue(all(t.strip() for t in tips))
                            low = _text(tips).lower()
                            for word in BEGINNER_FORBIDDEN:
                                self.assertNotIn(word, low, (inst, focus, groove, meter, word))

    def test_deterministic(self):
        kw = dict(instrument="Saxophone", transposing_type="Tenor saxophone (Bb)", focus="Improvisation",
                  groove="Jazz swing", concert_key="Bb", written_key="C", chords_written=["C7", "F7", "G7"])
        self.assertEqual(_tips(**kw), _tips(**kw))

    def test_no_chords_still_gives_a_tip(self):
        tips = _tips(chords_written=[])
        self.assertTrue(tips and tips[0])


class BackingPageSource(unittest.TestCase):
    def _backing_block(self) -> str:
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        start = src.index('elif _studio_page == "backing":')
        anchor = src.index("beginner_play_along_tips(", start)
        return src[start:anchor + 4000], src

    def test_backing_shows_play_along_only_for_beginners(self):
        block, _src = self._backing_block()
        self.assertNotIn("Quick coaching", block.replace('"Quick coaching" expander', ""))
        self.assertNotIn("_section_overlay(", block)
        gate = block.index('if str(level or "").strip().lower().startswith("beg"):')
        self.assertLess(gate, block.index("beginner_play_along_tips("))
        self.assertLess(gate, block.index("play_along_title("))

    def test_practice_page_coaching_kept(self):
        _block, src = self._backing_block()
        # The Practice page's chord chart still builds its coaching box with the shared overlay.
        self.assertIn("section_overlay_html as _section_overlay", src)
        self.assertIn("{_section_overlay(instrument, focus, chords,", src)


if __name__ == "__main__":
    unittest.main()
