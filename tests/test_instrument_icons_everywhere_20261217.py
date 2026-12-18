"""Owner 2026-12-17: the instrument's own icon in EVERY instrument dropdown, in the list and in the closed
value, while the stored value stays the plain instrument name."""

from __future__ import annotations

import ast
import unittest
from pathlib import Path

from music_feature_icons import (
    CLARINET_OPTION_GLYPH,
    NEUTRAL_INSTRUMENT_ICON,
    instrument_option_label,
    render_instrument_option_font,
)

ROOT = Path(__file__).resolve().parents[1]
WIDGETS = {"selectbox", "multiselect", "radio", "segmented_control", "pills"}
# Labels under which the app lets someone choose an instrument.
LABELS = ("Instrument", "Saxophone type", "Transposing instrument", "Layer being analyzed",
          "Instrument to evaluate", "Project instruments", "Add another instrument")


def instrument_selectors() -> list[tuple[str, int, str, bool]]:
    found = []
    for path in sorted(ROOT.glob("*.py")):
        src = path.read_text(encoding="utf-8")
        if not any(label in src for label in LABELS):
            continue
        for node in ast.walk(ast.parse(src)):
            if not (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in WIDGETS and node.args):
                continue
            texts = [n.value for n in ast.walk(node.args[0]) if isinstance(n, ast.Constant) and isinstance(n.value, str)]
            if any(t in LABELS for t in texts):
                found.append((path.name, node.lineno, texts[0], any(k.arg == "format_func" for k in node.keywords)))
    return found


class LabelTests(unittest.TestCase):
    def test_every_offered_instrument_has_an_icon_and_keeps_its_name(self):
        from multitrack_layer_chords import layer_instrument_options
        from practice_setup_controls import DEFAULT_INSTRUMENT_OPTIONS, instrument_options_for_upload

        names = set(DEFAULT_INSTRUMENT_OPTIONS) | set(instrument_options_for_upload()) | set(layer_instrument_options())
        for name in sorted(names):
            icon, _, rest = instrument_option_label(name).partition(" ")
            self.assertEqual(rest, name)
            self.assertNotEqual(icon, NEUTRAL_INSTRUMENT_ICON, name)
            self.assertNotIn("<", icon)

    def test_families(self):
        for name, icon in (("Piano", "🎹"), ("Guitar", "🎸"), ("Tenor Saxophone", "🎷"), ("Flute", "🪈"), ("Bb Trumpet", "🎺"),
                           ("Voice", "🎤"), ("Drums", "🥁"), ("Violin", "🎻"), ("Bb Clarinet", CLARINET_OPTION_GLYPH), ("Other", "✨")):
            self.assertEqual(instrument_option_label(name), f"{icon} {name}")

    def test_filters_empty_and_unknown(self):
        self.assertEqual(instrument_option_label("All instruments"), "All instruments")
        self.assertEqual(instrument_option_label(""), "")
        self.assertEqual(instrument_option_label(None), "")
        self.assertEqual(instrument_option_label("Theremin"), f"{NEUTRAL_INSTRUMENT_ICON} Theremin")

    def test_multitrack_uses_the_same_label(self):
        from multitrack_icons import instrument_option_label as mt

        self.assertEqual(mt("Bb Clarinet"), instrument_option_label("Bb Clarinet"))


class FontTests(unittest.TestCase):
    def test_one_glyph_font_is_embedded_and_leaves_other_text_alone(self):
        sent = []
        render_instrument_option_font(type("S", (), {"html": staticmethod(sent.append)}))
        self.assertEqual(len(sent), 1)
        self.assertIn("unicode-range:U+266A", sent[0])
        self.assertIn("'Source Sans'", sent[0])          # the app's own font still draws every name
        self.assertNotIn("http", sent[0])                # nothing is downloaded

    def test_glyph_exists_in_the_font(self):
        raw = (ROOT / "static/instrument_icons/clarinet.ttf").read_bytes()
        try:
            from fontTools.ttLib import TTFont
        except ImportError:
            self.skipTest("fontTools not installed")
        import io

        self.assertIn(0x266A, TTFont(io.BytesIO(raw)).getBestCmap())

    def test_the_app_renders_it_before_the_first_instrument_dropdown(self):
        src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
        self.assertLess(src.index("render_instrument_option_font(st)"), src.index('    "Instrument",\n    _instrument_options,'))


class EverySelectorTests(unittest.TestCase):
    def test_no_instrument_selector_is_missing_its_icons(self):
        found = instrument_selectors()
        self.assertGreaterEqual(len(found), 12, found)
        self.assertEqual([f for f in found if not f[3]], [])


class StoredValueTests(unittest.TestCase):
    def test_the_widget_stores_the_plain_name(self):
        from streamlit.testing.v1 import AppTest

        def app():
            import streamlit as st
            from music_feature_icons import instrument_option_label, render_instrument_option_font

            render_instrument_option_font(st)
            st.selectbox("Instrument", ["Piano", "Clarinet", "Drums"], key="instrument", format_func=instrument_option_label)
            st.multiselect("Parts", ["Piano", "Clarinet"], default=["Clarinet"], key="parts", format_func=instrument_option_label)

        at = AppTest.from_function(app).run()
        self.assertFalse(at.exception)
        self.assertEqual(at.selectbox(key="instrument").options[2], "🥁 Drums")
        at.selectbox(key="instrument").set_value("Clarinet").run()
        self.assertEqual(at.session_state["instrument"], "Clarinet")
        self.assertEqual(at.session_state["parts"], ["Clarinet"])


if __name__ == "__main__":
    unittest.main()


class SendToCoachingIconTests(unittest.TestCase):
    """Owner 2026-12-17: Send to AI Coaching opens Upload Analysis, so it wears that page's icon, not the Practice target."""

    def test_every_send_button_uses_the_upload_icon(self):
        from music_feature_icons import FEATURE_ICONS, action_label

        self.assertEqual(action_label("send_to_analysis", "Send to AI Coaching"), f"{FEATURE_ICONS['upload_analysis']} Send to AI Coaching")
        for name in ("streamlit_music_practice_app.py", "multitrack_export_ui.py"):
            src = (ROOT / name).read_text(encoding="utf-8")
            self.assertIn('action_label("send_to_analysis", "Send to AI Coaching")', src, name)
            self.assertNotIn('action_label("analyze", "Send to AI Coaching")', src, name)
