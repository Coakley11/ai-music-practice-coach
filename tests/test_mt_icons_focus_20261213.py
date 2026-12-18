"""Owner 2026-12-13, Package 2: instrument icons in Multitrack, song-source logo on the backing row,
💾 Save session, an analysis icon on Analyze ensemble, per-instrument Practice Focus defaults."""

from __future__ import annotations

import unittest
from pathlib import Path

from multitrack_layer_chords import LAYER_INSTRUMENT_KEY_PREFIX, layer_instrument_options
from music_feature_icons import (
    CLARINET_ICON_SVG,
    INSTRUMENT_ICONS,
    NEUTRAL_INSTRUMENT_ICON,
    TROMBONE_ICON_SVG,
    instrument_icon_or_neutral,
    instrument_icon_text,
)

PIANO = INSTRUMENT_ICONS["Piano"]


class InstrumentIconMapTests(unittest.TestCase):
    EXPECTED = {
        "Piano": "🎹",
        "Guitar": "🎸",
        "Bass": "🎸",
        "Voice": "🎤",
        "Flute": "🪈",
        "Violin": "🎻",
        "Drums": "🥁",
        "Alto saxophone (Eb)": "🎷",
        "Tenor saxophone (Bb)": "🎷",
        "Soprano saxophone (Bb)": "🎷",
        "Baritone saxophone (Eb)": "🎷",
        "Bb Trumpet": "🎺",
        "Bb Clarinet": CLARINET_ICON_SVG,
    }

    def test_every_multitrack_instrument_has_its_own_icon(self) -> None:
        for name in layer_instrument_options():
            with self.subTest(name=name):
                self.assertIn(name, self.EXPECTED, "new instrument needs an expected icon")
                self.assertEqual(instrument_icon_or_neutral(name), self.EXPECTED[name])

    def test_only_piano_wears_the_piano(self) -> None:
        for name in layer_instrument_options():
            if name != "Piano":
                self.assertNotEqual(instrument_icon_or_neutral(name), PIANO, name)
        self.assertEqual(instrument_icon_or_neutral("Keyboard"), PIANO)

    def test_other_supported_instruments(self) -> None:
        self.assertEqual(instrument_icon_or_neutral("Trombone"), TROMBONE_ICON_SVG)
        self.assertEqual(instrument_icon_or_neutral("Cello"), "🎻")
        self.assertEqual(instrument_icon_or_neutral("Bass drum"), "🥁")
        self.assertEqual(instrument_icon_or_neutral("Percussion"), "🥁")

    def test_unknown_instrument_is_neutral_never_another_instrument(self) -> None:
        for name in ("", "Theremin", "Extra layer", "Other"):
            self.assertEqual(instrument_icon_or_neutral(name), NEUTRAL_INSTRUMENT_ICON, name)
        self.assertNotIn(NEUTRAL_INSTRUMENT_ICON, set(INSTRUMENT_ICONS.values()))

    def test_text_contexts_never_get_markup(self) -> None:
        self.assertEqual(instrument_icon_text("Bb Clarinet"), NEUTRAL_INSTRUMENT_ICON)
        self.assertEqual(instrument_icon_text("Trombone"), NEUTRAL_INSTRUMENT_ICON)
        self.assertEqual(instrument_icon_text("Drums"), "🥁")


class LayerIconTests(unittest.TestCase):
    def test_icon_follows_the_chosen_instrument_not_the_slot(self) -> None:
        from multitrack_icons import layer_icon

        ss = {f"{LAYER_INSTRUMENT_KEY_PREFIX}Piano / Keys": "Drums"}
        self.assertEqual(layer_icon(ss, "Piano / Keys"), "🥁")
        ss = {f"{LAYER_INSTRUMENT_KEY_PREFIX}Guitar": "Flute"}
        self.assertEqual(layer_icon(ss, "Guitar"), "🪈")

    def test_icon_updates_when_the_instrument_changes(self) -> None:
        from multitrack_icons import layer_icon

        ss = {f"{LAYER_INSTRUMENT_KEY_PREFIX}Sax / winds": "Tenor saxophone (Bb)"}
        self.assertEqual(layer_icon(ss, "Sax / winds"), "🎷")
        ss[f"{LAYER_INSTRUMENT_KEY_PREFIX}Sax / winds"] = "Bb Clarinet"
        self.assertEqual(layer_icon(ss, "Sax / winds"), CLARINET_ICON_SVG)

    def test_older_projects_without_a_pick(self) -> None:
        from multitrack_icons import layer_icon

        self.assertEqual(layer_icon({}, "Guitar"), "🎸")
        self.assertEqual(layer_icon({}, "Vocals"), "🎤")
        # The catch-all slot says nothing about the instrument: neutral, not the piano.
        self.assertEqual(layer_icon({}, "Extra layer"), NEUTRAL_INSTRUMENT_ICON)

    def test_dropdown_labels(self) -> None:
        from multitrack_icons import instrument_option_label

        self.assertEqual(instrument_option_label("Drums"), "🥁 Drums")
        self.assertEqual(instrument_option_label("Tenor saxophone (Bb)"), "🎷 Tenor saxophone (Bb)")
        # 2026-12-17: dropdowns draw the clarinet's own glyph (a one-glyph font made from the app's SVG).
        self.assertEqual(instrument_option_label("Bb Clarinet"), f"{chr(0x266A)} Bb Clarinet")

    def test_heading_uses_the_layer_icon(self) -> None:
        src = Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn("_mt_layer_icon_html(st.session_state, slot)", src)
        self.assertNotIn("format_icon_html(instrument_icon(slot))", src)
        self.assertIn("format_func=_mt_inst_label", src)
        self.assertIn("format_func=_mt_add_label", src)


class MixerIconTests(unittest.TestCase):
    def _payloads(self, ss):
        from multitrack_mixer import layer_payloads

        items = [{"slot": "Piano / Keys", "name": "Drums", "audio_bytes": b"RIFF....", "filename": "d.wav"}]
        return layer_payloads(ss, items, url_for=lambda *_a: "u")

    def test_layer_rows_carry_the_instrument_icon(self) -> None:
        out = self._payloads({f"{LAYER_INSTRUMENT_KEY_PREFIX}Piano / Keys": "Drums"})
        self.assertEqual(out[0]["icon"]["icon"], "🥁")
        self.assertEqual(out[0]["icon"]["svg"], "")

    def test_clarinet_row_sends_the_app_svg(self) -> None:
        out = self._payloads({f"{LAYER_INSTRUMENT_KEY_PREFIX}Piano / Keys": "Bb Clarinet"})
        self.assertEqual(out[0]["icon"]["svg"], CLARINET_ICON_SVG)

    def test_backing_row_wears_the_project_song_source(self) -> None:
        from multitrack_mixer import backing_payload

        for source, icon in (("catalog", "🎵"), ("custom", "✍️"), ("composition", "🪶")):
            ss = {"mt_activity_source_context": {"source_type": source, "source_id": "x"}}
            out = backing_payload(ss, b"RIFF", url_for=lambda *_a: "u")
            self.assertEqual(out["icon"]["icon"], icon, source)
            self.assertEqual(out["icon"]["source"], source)

    def test_component_draws_icons_and_redraws_them_without_stopping(self) -> None:
        html = Path("multitrack_mixer_component/index.html").read_text(encoding="utf-8")
        self.assertIn("function setName(", html)
        self.assertIn("renameRows(); refresh();", html)
        self.assertIn(".who .ico.src-catalog", html)
        # Icons never take part in the audio identity (a rename must not stop playback).
        shape_line = next(line for line in html.splitlines() if "const shape =" in line)
        self.assertNotIn("icon", shape_line)


class SavedProjectIconTests(unittest.TestCase):
    def test_project_strip(self) -> None:
        from multitrack_icons import project_icon_strip

        payload = {
            "activity_source_context": {"source_type": "custom", "source_id": "c1"},
            "tracks": [
                {"chart_instrument": "Flute"},
                {"chart_instrument": "Drums"},
                {"instrument": "Tenor saxophone (Bb)"},
                {"chart_instrument": "Flute"},
            ],
        }
        # 12-17: each icon now carries its instrument's name, once per instrument.
        self.assertEqual(project_icon_strip(payload), "✍️ 🪈 Flute · 🥁 Drums · 🎷 Tenor saxophone (Bb)")
        clar = project_icon_strip({"tracks": [{"chart_instrument": "Clarinet"}]})
        self.assertIn("Clarinet", clar)
        self.assertNotIn("\U0001F3B6", clar)      # never the generic note for a clarinet


class ButtonIconTests(unittest.TestCase):
    def test_save_session_has_the_floppy(self) -> None:
        src = Path("practice_log_ui.py").read_text(encoding="utf-8")
        self.assertIn('action_label("save", submit_label)', src)
        from music_feature_icons import action_label

        self.assertEqual(action_label("save", "Save session"), "💾 Save session")

    def test_analyze_ensemble_has_the_analysis_icon(self) -> None:
        src = Path("streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertIn('action_label("analyze", "Analyze ensemble")', src)
        self.assertIn('action_label("analyze", "Run AI coach analysis")', src)


class PracticeFocusTests(unittest.TestCase):
    def test_drums_default_to_rhythm_and_never_melody(self) -> None:
        from practice_setup_controls import focus_options_for_instrument

        opts = focus_options_for_instrument("Drums")
        self.assertEqual(opts[0], "Rhythm")
        for want in ("Groove", "Timing", "Dynamics", "Coordination", "Technique", "Fills"):
            self.assertIn(want, opts)
        self.assertNotIn("Melody", opts)
        self.assertNotIn("Harmony", opts)

    def test_written_names_use_their_family(self) -> None:
        from practice_setup_controls import focus_options_for_instrument

        self.assertEqual(focus_options_for_instrument("Bb Trumpet")[0], "Tone")
        self.assertEqual(focus_options_for_instrument("Bb Clarinet")[0], "Tone")
        self.assertEqual(focus_options_for_instrument("Tenor saxophone (Bb)")[0], "Tone")
        self.assertIn("Intonation", focus_options_for_instrument("Flute"))
        self.assertIn("Bebop Phrasing", focus_options_for_instrument("Tenor saxophone (Bb)"))
        self.assertEqual(focus_options_for_instrument("Violin")[0], "Intonation")

    def test_existing_defaults_unchanged(self) -> None:
        from practice_setup_controls import focus_options_for_instrument

        for inst, first in (("Piano", "Voicings"), ("Guitar", "Strumming"), ("Bass", "Groove"),
                            ("Flute", "Tone"), ("Saxophone", "Tone"), ("Voice", "Breath Control"),
                            ("Other", "Melody")):
            self.assertEqual(focus_options_for_instrument(inst)[0], first, inst)

    def test_new_labels_map_to_real_categories(self) -> None:
        from practice_focus_policy import CATEGORY_GENERAL, category_for_focus

        for label in ("Intonation", "Coordination", "Fills", "Bowing", "Chord Accuracy"):
            self.assertNotEqual(category_for_focus(label), CATEGORY_GENERAL, label)

    def test_multitrack_handoff_defaults_per_instrument(self) -> None:
        from multitrack_recording_identity import _instrument_focus_defaults

        out = _instrument_focus_defaults(
            ["Flute", "Drums", "Tenor saxophone (Bb)"],
            {"primary_instrument": "Saxophone", "recording_focuses": ["Bebop Phrasing"]},
        )
        self.assertEqual(out["Drums"], ["Rhythm"])
        self.assertEqual(out["Flute"], ["Tone"])
        # The sidebar's "Saxophone" is the tenor layer's player: their own focus is kept.
        self.assertEqual(out["Tenor saxophone (Bb)"], ["Bebop Phrasing"])


if __name__ == "__main__":
    unittest.main()
