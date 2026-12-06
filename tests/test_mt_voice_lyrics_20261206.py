"""Voice layer lyrics (user, 12-06): the song's lyrics with concert-key chords under Record / Stop,
following the recording / playback clock where timing is reliable, readable when it is not."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import multitrack_voice_lyrics as vl  # noqa: E402
from multitrack_layer_chords import concert_bar_chords, concert_bar_sections  # noqa: E402

SECTIONS = {"Verse": ["C", "Am", "F", "G"], "Chorus": ["F", "G", "C", "C"]}
LYRICS = {"Verse": "First line of the verse\nSecond line", "Chorus": "Sing the chorus"}


class TheSongsOwnLyrics(unittest.TestCase):
    def test_page_lyrics_become_lines_per_part(self):
        out = vl.lyrics_by_section(LYRICS, {})
        self.assertEqual(out["Verse"], ["First line of the verse", "Second line"])
        self.assertEqual(out["Chorus"], ["Sing the chorus"])

    def test_empty_parts_are_left_out(self):
        self.assertEqual(vl.lyrics_by_section({"Bridge": "  \n "}, {}), {})

    def test_a_custom_songs_own_lyrics_are_used_only_while_it_is_the_song(self):
        with mock.patch("songs.music_source.custom_progression_is_active", return_value=False):
            self.assertEqual(vl.custom_song_lyrics({"cpl_active_progression": {"lyrics_by_section": {"A": "x"}}}), {})
        with mock.patch("songs.music_source.custom_progression_is_active", return_value=True), \
                mock.patch("songs.cpl_lyrics_runtime.resolve_cpl_section_lyrics", return_value={"A": "own words"}):
            got = vl.lyrics_by_section({}, {"cpl_active_progression": {"name": "Two Five One"}})
        self.assertEqual(got, {"A": ["own words"]})

    def test_the_page_lyrics_win_over_custom_ones_for_the_same_part(self):
        with mock.patch("songs.music_source.custom_progression_is_active", return_value=True), \
                mock.patch("songs.cpl_lyrics_runtime.resolve_cpl_section_lyrics", return_value={"Verse": "other"}):
            got = vl.lyrics_by_section(LYRICS, {"cpl_active_progression": {}})
        self.assertEqual(got["Verse"][0], "First line of the verse")


class PartsInPlayedOrder(unittest.TestCase):
    def test_each_played_part_is_its_own_block(self):
        blocks = vl.section_blocks(["Verse"] * 2 + ["Chorus"] * 2 + ["Verse"] * 2, list("CAFGCA"))
        self.assertEqual([b["name"] for b in blocks], ["Verse", "Chorus", "Verse"])
        self.assertEqual([b["first_bar"] for b in blocks], [0, 2, 4])
        self.assertEqual(blocks[1]["bars"], ["F", "G"])

    def test_bar_sections_follow_the_bar_chords_exactly(self):
        names = ["Verse", "Chorus"]
        with mock.patch("improvisation_motif.concert_song_sections_from_session", return_value=SECTIONS):
            chords = concert_bar_chords({}, chart_sections=SECTIONS, section_names=names)
            parts = concert_bar_sections({}, chart_sections=SECTIONS, section_names=names)
            only_chorus = concert_bar_sections({}, chart_sections=SECTIONS, selected_sections=["Chorus"],
                                               section_names=names)
        self.assertEqual(len(chords), len(parts))
        self.assertEqual(parts, ["Verse"] * 4 + ["Chorus"] * 4)
        self.assertEqual(only_chorus, ["Chorus"] * 4)

    def test_a_part_without_lyrics_is_marked_instrumental_not_given_other_words(self):
        model = vl.voice_panel_model(["Intro"] * 2 + ["Verse"] * 4, ["C"] * 6, vl.lyrics_by_section(LYRICS, {}))
        self.assertEqual(model["blocks"][0]["lyrics"], [])
        self.assertTrue(model["has_lyrics"])
        self.assertIn("(instrumental)", vl.voice_lyrics_panel_html(model, bar_duration=2.0))

    def test_lyrics_without_chords_in_range_are_still_shown_readable(self):
        model = vl.voice_panel_model([], [], vl.lyrics_by_section(LYRICS, {}))
        self.assertTrue(model["has_lyrics"])
        self.assertTrue(model.get("static"))
        html = vl.voice_lyrics_panel_html(model, bar_duration=2.0)
        self.assertIn("First line of the verse", html)
        self.assertIn('"total": 0', html)              # nothing to follow: no invented timing

    def test_no_lyrics_at_all_is_said_plainly(self):
        model = vl.voice_panel_model(["Verse"] * 4, ["C"] * 4, {})
        self.assertFalse(model["has_lyrics"])
        self.assertIn("Custom Progression", vl.no_lyrics_message(True))
        self.assertIn("Lyrics & Cues", vl.no_lyrics_message(False))


class ThePanel(unittest.TestCase):
    def setUp(self):
        self.model = vl.voice_panel_model(["Verse"] * 4 + ["Chorus"] * 4, SECTIONS["Verse"] + SECTIONS["Chorus"],
                                          vl.lyrics_by_section(LYRICS, {}))
        self.html = vl.voice_lyrics_panel_html(self.model, bar_duration=2.0, loops=2, count_in_sec=4.0,
                                               key_label="Chords in concert key · C")

    def test_shows_lyrics_and_the_concert_chords(self):
        for text in ("First line of the verse", "Sing the chorus", ">Am<", ">F<", "concert key"):
            self.assertIn(text, self.html)

    def test_follows_the_shared_recording_clock_with_bar_maths(self):
        self.assertIn('window.parent["__mtClock"]', self.html)
        self.assertIn('"countIn": 4.0', self.html)
        self.assertIn('"loops": 2', self.html)
        self.assertIn('"total": 8', self.html)

    def test_scrolls_only_inside_its_own_box(self):
        self.assertIn("box.scrollTo(", self.html)
        self.assertNotIn("scrollIntoView", self.html)

    def test_lyrics_are_escaped(self):
        model = vl.voice_panel_model(["V"], ["C"], {"V": ["<b>loud</b>"]})
        self.assertIn("&lt;b&gt;loud&lt;/b&gt;", vl.voice_lyrics_panel_html(model, bar_duration=2.0))


class OnThePage(unittest.TestCase):
    def test_the_panel_sits_under_record_and_stop(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        recorder = src.index("_mt_live_take = _mt_live_fn(")
        panel = src.index("voice_lyrics_panel_html as _vl_html")
        take = src.index("                            recorded = None\n", panel)
        self.assertLess(recorder, panel)
        self.assertLess(panel, take)

    def test_only_a_voice_layer_gets_it(self):
        self.assertTrue(vl.is_voice_layer("Voice"))
        self.assertFalse(vl.is_voice_layer("Tenor saxophone (Bb)"))


if __name__ == "__main__":
    unittest.main()
