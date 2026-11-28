"""A generated jam's chords are shown once, in the notation the musician plays (user, 2026-11-28, mobile screenshot of
a Bossa Nova jam in D♭ major: the section boxes, then "Practice concert key: Db" and "Concert Practice Key
Progression: Ebm7 · Ab7 · Dbmaj7 · Dbmaj7" under every section).

Concert-pitch instrument: the large boxes only; the concert key once, in the key summary. Transposing instrument with
written charts: the large boxes are the WRITTEN chords, labelled, with the written key and the instrument's icon; a
compact concert reference where it differs. Guitar Shape Mode: the large boxes are the SHAPES, labelled, with shape key
and capo, the sounding key named apart, and a compact concert reference.
"""

from __future__ import annotations

import copy
import re
from pathlib import Path

import jam_card_art as jam_art
from jam_notation import concert_reference_html, jam_notation, key_summary_html, key_summary_lines

DB_JAM = {"A (Bossa Nova)": ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7"], "B (Bossa Nova)": ["Ebm7", "Ab7", "Fm7", "Bb7"]}
C_JAM = {"Verse": ["Dm7", "G7", "Cmaj7"], "Bridge": ["Am7", "D7/F#", "Gmaj7"]}
UI = Path(__file__).resolve().parents[1] / "improvisation_intelligence_ui.py"

PIANO = {"instrument": "Piano"}
TENOR = {"instrument": "Saxophone", "selected_transposing_instrument": "Tenor saxophone (Bb)",
         "saxophone_type": "Tenor saxophone (Bb)", "show_chart_in_instrument_key": True}
ALTO = {"instrument": "Saxophone", "selected_transposing_instrument": "Alto saxophone (Eb)",
        "saxophone_type": "Alto saxophone (Eb)", "show_chart_in_instrument_key": True}
SHAPES_A = {"instrument": "Guitar", "guitar_capo_enabled": True, "guitar_capo_shape_key": "A"}


def _text(html: str) -> str:
    text = re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", re.sub(r"<svg.*?</svg>", " ", html, flags=re.S))).strip()
    return text.replace(" ,", ",")


def _card(nota: dict, sections: dict) -> str:
    """The whole jam result as the Creative page draws it: key summary, then each section card."""
    out = key_summary_html(nota)
    for i, (sec, chs) in enumerate(sections.items()):
        out += jam_art.section_head_html(sec, nota["main"].get(sec, chs), i, label=nota["label"],
                                         reference_html=concert_reference_html(nota, sec))
    return out


# 1. concert pitch: one progression, the key once ---------------------------------------------------------------------


def test_concert_pitch_shows_each_progression_once_and_the_key_once():
    nota = jam_notation(PIANO, DB_JAM, concert_key="Db")
    assert nota["mode"] == "concert" and nota["label"] == "" and nota["reference"] == {}
    assert nota["main"] == DB_JAM
    text = _text(_card(nota, DB_JAM))
    assert text.count("Ebm7 Ab7 Dbmaj7 Dbmaj7") == 1  # the boxes only
    assert "Ebm7 · Ab7" not in text and "Progression" not in text and "Concert chords" not in text
    assert text.count("Concert Practice Key: Db major") == 1


# 2 / 3. transposing instruments: written chords in the boxes, a compact concert reference ----------------------------


def test_tenor_sax_boxes_are_written_chords_with_a_concert_reference():
    nota = jam_notation(TENOR, C_JAM, concert_key="C")
    assert nota["mode"] == "written" and nota["label"] == "Written chords" and nota["playing_key"] == "D"
    assert nota["main"]["Verse"] == ["Em7", "A7", "Dmaj7"]
    assert nota["main"]["Bridge"] == ["Bm7", "E7/G#", "Amaj7"]  # extensions and slash chords kept
    text = _text(_card(nota, C_JAM))
    assert "Concert chords: Dm7 · G7 · Cmaj7" in text and text.count("Concert chords") == 2
    assert "Written key: D major" in text and "Concert Practice Key: C major" in text
    assert "🎷" in key_summary_html(nota)


def test_tenor_sax_on_the_screenshot_jam():
    nota = jam_notation(TENOR, DB_JAM, concert_key="Db")
    assert nota["main"]["A (Bossa Nova)"] == ["Fm7", "Bb7", "Ebmaj7", "Ebmaj7"]
    assert nota["reference"]["A (Bossa Nova)"] == DB_JAM["A (Bossa Nova)"]


def test_alto_sax_is_an_eb_transposition():
    nota = jam_notation(ALTO, C_JAM, concert_key="C")
    assert nota["playing_key"] == "A" and nota["main"]["Verse"] == ["Bm7", "E7", "Amaj7"]
    assert "Concert chords: Dm7 · G7 · Cmaj7" in _text(_card(nota, C_JAM))


def test_written_charts_off_show_concert_chords_once():
    nota = jam_notation({**TENOR, "show_chart_in_instrument_key": False}, C_JAM, concert_key="C")
    assert nota["mode"] == "concert" and nota["main"] == C_JAM and nota["reference"] == {}


# 4. Guitar Shape Mode ------------------------------------------------------------------------------------------------


def test_guitar_shape_mode_boxes_are_shapes_with_capo_and_sounding_key():
    jam = {"Verse": ["C", "F", "G", "C"]}
    nota = jam_notation(SHAPES_A, jam, concert_key="C")
    assert nota["mode"] == "shape" and nota["label"] == "Guitar shapes"
    assert nota["main"]["Verse"] == ["A", "D", "E", "A"] and (nota["shape"], nota["capo"]) == ("A", 3)
    text = _text(_card(nota, jam))
    assert "Concert chords: C · F · G · C" in text
    assert "Guitar shapes: A shapes, capo 3" in text and "Sounding key (Concert Practice Key): C major" in text
    assert "🎸" in key_summary_html(nota)


# 5. switching instrument / key: the jam is never changed; the view follows --------------------------------------------


def test_switching_instruments_and_keys_only_changes_the_view():
    jam = copy.deepcopy(C_JAM)
    views = [jam_notation(s, jam, concert_key=k)["main"]["Verse"] for s, k in
             ((PIANO, "C"), (TENOR, "C"), (ALTO, "C"), (SHAPES_A, "C"), (TENOR, "Eb"), (PIANO, "C"))]
    assert views[0] == views[-1] == ["Dm7", "G7", "Cmaj7"]
    assert views[1] == ["Em7", "A7", "Dmaj7"] and views[2] == ["Bm7", "E7", "Amaj7"] and views[3] == ["Bm7", "E7", "Amaj7"]
    assert jam == C_JAM  # the jam's own (concert) chords are untouched
    lines = key_summary_lines(jam_notation(TENOR, jam, concert_key="Eb"))
    assert "Concert Practice Key: <strong>Eb major</strong>" in lines[1]


# both Creative modes use it; nothing repeats the progression under a section -----------------------------------------


def test_both_creative_jam_modes_draw_sections_through_jam_notation():
    src = UI.read_text(encoding="utf-8")
    assert src.count("_nota = jam_notation(session_state, gen)") == 1
    assert src.count("_nota = jam_notation(session_state, _jam_sections)") == 1
    assert src.count("st.markdown(key_summary_html(_nota), unsafe_allow_html=True)") == 2
    for block_start, block_end in (("_nota = jam_notation(session_state, gen)", "apply_style_to_playback()"),
                                   ("_nota = jam_notation(session_state, _jam_sections)", "_render_open_practice_backing_row(")):
        i = src.index(block_start)
        block = src[i:src.index(block_end, i)]
        assert "render_creative_progression_block" not in block


def test_the_section_card_escapes_and_keeps_the_label_short():
    html = jam_art.section_head_html("A <x>", ["Dm7"], 0, label="Written chords",
                                     reference_html='<p class="jc-concert-ref">Concert chords: Cm7</p>')
    assert "A &lt;x&gt;" in html and 'class="jc-sec-notation">Written chords<' in html and "Concert chords: Cm7" in html
