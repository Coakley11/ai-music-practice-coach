"""Finishing pass 2026-12-01: music-theory answers, the mode root cause, and motifs over a named song section.

Defects (all present on dev 06142cd1):

1. "Show me the E phrygian scale" came back titled "E locrian": ``scale_engine._parse_scale_type`` returned "locrian" for
   Phrygian. The shared speller had no Phrygian entry either (E Phrygian was spelled as E MAJOR), Mixolydian took its
   own root as the parent key signature (G Mixolydian under a G-major signature), parent keys were spelled from the
   root's sharp/flat family (G Phrygian -> "K:D#", no such signature), "K:Cb" was read as B major, the ABC encoder wrote
   relative accidentals ("__D" for D-flat in C-flat major), "a C blues scale" was read as A blues, and the blues b5/5
   pair - spelled correctly - rendered as two G-flats because the encoder never restated an accidental within a bar.
   Now every shown scale is decoded and compared with the spelled scale before it is shown; modes that would need a
   theoretical key signature are refused honestly with the enharmonic spelling to ask for.
2. Every theory question got the same generic paragraph ("I = home, IV = lift ..."); "Explain the Dorian mode" got
   no answer at all (Command Center hand-off).
3. "Give me a motif for the bridge" got generic song advice; now it is the lick engine's core motif developed through
   the chart's real Bridge, or an honest list of the sections the chart has.
"""

from __future__ import annotations

import re

import pytest

from music_coach_ami import followup_suggestions as fu
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from tests.abc_pitch_decoder import decode_abc_midis

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# Independent of the code under test: pitch-class formulas written out by hand.
_FORMULAS = {
    "ionian": (0, 2, 4, 5, 7, 9, 11), "dorian": (0, 2, 3, 5, 7, 9, 10), "phrygian": (0, 1, 3, 5, 7, 8, 10),
    "lydian": (0, 2, 4, 6, 7, 9, 11), "mixolydian": (0, 2, 4, 5, 7, 9, 10), "aeolian": (0, 2, 3, 5, 7, 8, 10),
    "locrian": (0, 1, 3, 5, 6, 8, 10), "blues": (0, 3, 5, 6, 7, 10), "major pentatonic": (0, 2, 4, 7, 9),
    "minor pentatonic": (0, 3, 5, 7, 10),
}
_TONICS = ["C", "C#", "Db", "D", "Eb", "E", "F", "F#", "Gb", "G", "Ab", "A", "Bb", "B"]
_STANDARD_MAJORS = {"Cb", "Gb", "Db", "Ab", "Eb", "Bb", "F", "C", "G", "D", "A", "E", "B", "F#", "C#"}
_MODE_DEGREE = {"ionian": (0, 0), "dorian": (1, 2), "phrygian": (2, 4), "lydian": (3, 5), "mixolydian": (4, 7),
                "aeolian": (5, 9), "locrian": (6, 11)}


def _pc(name: str) -> int:
    return (_PC[name[0]] + name[1:].count("#") - name[1:].count("b")) % 12


def _parent_by_hand(tonic: str, mode: str) -> str:
    letters = "CDEFGAB"
    off, semis = _MODE_DEGREE[mode]
    letter = letters[(letters.index(tonic[0]) - off) % 7]
    diff = ((_pc(tonic) - semis) - _PC[letter]) % 12
    diff = diff - 12 if diff > 6 else diff
    return letter + ("#" * diff if diff > 0 else "b" * -diff)


def _decoded_pcs(abc: str) -> list[int]:
    return [m % 12 for m in decode_abc_midis(re.sub(r'"[^"\n]*"', "", abc))]


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _s(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", **kw}


def _ask(q, session=None, **ctx):
    session = _s() if session is None else session
    ctx = {"level": "Intermediate", **ctx}
    return run_coach_submit(q, session, ami_ctx=ctx)[1], session


# --------------------------------------------------------------------------------------------- 1. modes: root causes
def test_phrygian_is_parsed_as_phrygian_not_locrian():
    from music_coach_ami.scale_engine import _parse_scale_type

    assert _parse_scale_type("Show me the E phrygian scale") == "phrygian"
    assert _parse_scale_type("Show me the B locrian scale") == "locrian"
    assert _parse_scale_type("A aeolian") == "natural minor"


def test_speller_knows_phrygian_and_spells_blues_with_shared_letters():
    from improvisation_intelligence import spell_scale_notes

    assert spell_scale_notes("E", "phrygian", "E") == ["E", "F", "G", "A", "B", "C", "D"]
    assert spell_scale_notes("F", "blues", "F") == ["F", "Ab", "Bb", "B", "C", "Eb"]
    assert spell_scale_notes("C", "major blues", "C") == ["C", "D", "Eb", "E", "G", "A"]


@pytest.mark.parametrize("tonic,mode,parent", [("D", "dorian", "C"), ("E", "phrygian", "C"), ("F", "lydian", "C"),
                                                ("G", "mixolydian", "C"), ("B", "locrian", "C"), ("G", "phrygian", "Eb"),
                                                ("Bb", "mixolydian", "Eb"), ("Eb", "phrygian", "Cb"), ("F#", "locrian", "G")])
def test_mode_parent_key_is_spelled_by_letter(tonic, mode, parent):
    from music_theory import parent_major_root_for_mode

    assert parent_major_root_for_mode(tonic, mode) == parent


def test_abc_accidentals_are_absolute_and_c_flat_major_has_seven_flats():
    from music_theory import abc_accidental_prefix_for_key, abc_key_signature_letter_alterations

    assert abc_key_signature_letter_alterations("Cb") == {letter: -1 for letter in "BEADGCF"}
    assert abc_accidental_prefix_for_key("Db", "Cb") == ""      # was "__" (Cb read as B major + relative accidental)
    assert abc_accidental_prefix_for_key("Db", "D") == "_"      # absolute: D-flat is "_D" in any key
    assert abc_accidental_prefix_for_key("F", "G") == "="


def test_restated_accidental_keeps_a_shared_letter_in_one_bar():
    from music_coach_ami.scale_engine import abc_pitch_classes, restate_carried_accidentals

    abc = "X:1\nL:1/8\nK:C\nc _e f _g g _b c' |\n"
    fixed = restate_carried_accidentals(abc)
    assert "=g" in fixed
    assert abc_pitch_classes(fixed) == [0, 3, 5, 6, 7, 10, 0]
    assert _decoded_pcs(fixed) == [0, 3, 5, 6, 7, 10, 0]


@pytest.mark.parametrize("mode", list(_FORMULAS))
def test_every_shown_mode_scale_decodes_to_its_formula_or_is_refused_honestly(mode):
    for tonic in _TONICS:
        r, _ = _ask(f"Show me the {tonic} {mode} scale", instrument="Piano", display_key="C")
        assert r is not None
        want = {(_pc(tonic) + i) % 12 for i in _FORMULAS[mode]}
        if r.notation_abc:
            assert set(_decoded_pcs(r.notation_abc)) == want, (tonic, mode, r.notation_abc)
            if mode in ("phrygian", "blues"):
                assert mode in r.direct_answer.lower(), (tonic, mode, r.direct_answer)
        else:
            assert "can't notate" in r.direct_answer, (tonic, mode, r.direct_answer)
            if mode in _MODE_DEGREE:
                assert _parent_by_hand(tonic, mode) not in _STANDARD_MAJORS, (tonic, mode)


def test_the_article_a_is_not_read_as_the_tonic():
    r, _ = _ask("Show me a C blues scale", instrument="Piano", display_key="C")
    assert r.direct_answer.startswith("## C blues")
    assert set(_decoded_pcs(r.notation_abc)) == {0, 3, 5, 6, 7, 10}


def test_theoretical_mode_names_the_enharmonic_to_ask_for():
    r, _ = _ask("Show me the Db phrygian scale", instrument="Piano", display_key="C")
    assert not r.notation_abc
    assert "C# phrygian" in r.direct_answer


# ------------------------------------------------------------------------------------------------- 2. theory answers
def test_ii_v_i_is_explained_with_functions_and_a_checked_example():
    r, _ = _ask("What is a ii-V-I?", _s(instrument="Piano", practice_key="C"), instrument="Piano", display_key="C")
    assert r.source_solver == "TheoryConcepts"
    text = r.direct_answer + "\n".join(r.practice_steps)
    for must in ("Dm7", "G7", "Cmaj7", "predominant", "dominant", "tonic", "tritone", "Dm7♭5"):
        assert must in text, must
    assert _decoded_pcs(r.notation_abc) == [2, 5, 9, 0, 7, 11, 2, 5, 0, 4, 7, 11]
    assert "I = home" not in text    # the old generic paragraph


def test_ii_v_i_follows_the_practice_key_and_the_written_key_for_tenor():
    s = _s(instrument="Saxophone", selected_transposing_instrument="Tenor saxophone (Bb)", practice_key="Bb")
    r, _ = _ask("What is a ii-V-I?", s, instrument="Saxophone", display_key="Bb")
    steps = "\n".join(r.practice_steps)
    assert "Cm7 (C E♭ G B♭) → F7 (F A C E♭) → B♭maj7 (B♭ D F A)" in steps
    assert "Tenor Saxophone" in r.direct_answer and "Dm7 → G7 → Cmaj7" in r.direct_answer
    # written a major 9th above concert: Cm7 F7 Bbmaj7 -> Dm7 G7 Cmaj7 on the staff
    assert _decoded_pcs(r.notation_abc) == [2, 5, 9, 0, 7, 11, 2, 5, 0, 4, 7, 11]


def test_minor_practice_key_gets_the_minor_ii_v_i():
    s = _s(instrument="Piano", practice_key="Am")
    r, _ = _ask("What is a ii-V-I?", s, instrument="Piano", display_key="Am")
    steps = "\n".join(r.practice_steps)
    assert "Bm7♭5 (B D F A) → E7 (E G♯ B D) → Am7 (A C E G)" in steps
    assert _decoded_pcs(r.notation_abc) == [11, 2, 5, 9, 4, 8, 11, 2, 9, 0, 4, 7]


def test_dorian_mode_explained_with_formula_character_and_staff():
    r, _ = _ask("Explain the Dorian mode", _s(instrument="Piano", practice_key="Bb"), instrument="Piano", display_key="Bb")
    assert r.source_solver == "TheoryConcepts"
    text = r.direct_answer + "\n".join(r.practice_steps)
    for must in ("2nd mode", "1 2 ♭3 4 5 6 ♭7", "W H W W W H W", "natural 6th", "D E F G A B C D",
                 "B♭ Dorian = B♭ C D♭ E♭ F G A♭"):
        assert must in text, must
    assert _decoded_pcs(r.notation_abc) == [2, 4, 5, 7, 9, 11, 0, 2]


def test_mode_staff_is_written_for_alto():
    s = _s(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)", practice_key="C")
    r, _ = _ask("Explain the Dorian mode", s, instrument="Saxophone", display_key="C")
    assert "B Dorian" in r.direct_answer and "concert D Dorian" in r.direct_answer
    assert _decoded_pcs(r.notation_abc) == [11, 1, 2, 4, 6, 8, 9, 11]


@pytest.mark.parametrize("mode", ["ionian", "dorian", "phrygian", "lydian", "mixolydian", "aeolian", "locrian"])
def test_each_mode_step_pattern_and_white_note_example(mode):
    from music_coach_ami.theory_concepts import _MODE_ROWS, _spell, _steps

    row = _MODE_ROWS[mode]
    ivs = _FORMULAS[mode]
    full = list(ivs) + [12]
    assert _steps(row["ints"]) == " ".join("W" if b - a == 2 else "H" for a, b in zip(full, full[1:]))
    assert row["ints"] == ivs
    white = _spell(row["root"], row["ints"])
    assert all(len(n) == 1 for n in white)   # the white-note example has no accidentals
    for tonic in ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]:
        from music_coach_ami.theory_concepts import _practical

        root, notes = _practical(tonic, row["ints"])
        assert _pc(root) == _pc(tonic)
        assert [(_pc(n) - _pc(root)) % 12 for n in notes] == list(ivs)
        assert len({n[0] for n in notes}) == 7 and not any(len(n) > 2 for n in notes), (tonic, mode, notes)


@pytest.mark.parametrize("q", ["What is Fixed Key mode?", "Explain this arpeggio", "Give me a Dorian scale",
                               "Explain exercise 2", "Explain the harmony", "Give me a ii-V-I lick",
                               "What scale works over this chord?"])
def test_non_concept_questions_are_not_captured(q):
    from music_coach_ami.theory_concepts import concept_of

    assert concept_of(q) == ""


@pytest.mark.parametrize("q,concept", [("What is a ii-V-I?", "ii_v_i"), ("Explain the 2-5-1", "ii_v_i"),
                                       ("What are the modes?", "modes"), ("Explain E Phrygian", "mode"),
                                       ("What are guide tones?", "guide_tones"), ("What is a tritone substitution?", "tritone_sub"),
                                       ("What is the circle of fifths?", "circle_of_fifths"), ("What is syncopation?", "syncopation"),
                                       ("What is a motif?", "motif"), ("What does transposition mean?", "transposition"),
                                       ("What notes are in the G major scale?", "major_scale"), ("What is the blues scale?", "blues_scale")])
def test_concepts_are_recognised(q, concept):
    from music_coach_ami.theory_concepts import concept_of

    assert concept_of(q) == concept


def test_named_scale_is_spelled_in_the_answer():
    r, _ = _ask("What notes are in the G major scale?", instrument="Piano", display_key="C")
    assert "**G major:** G A B C D E F♯ G" in "\n".join(r.practice_steps)


def test_unknown_theory_topic_is_honest_not_generic():
    from music_coach_ami.solvers import solve_theory_explanation
    from music_coach_ami.router import route_question

    req = route_question("What is a Neapolitan sixth?", {})
    r = solve_theory_explanation(req)
    assert "I don't have a verified explanation" in r.direct_answer
    assert "I = home" not in r.direct_answer


def test_theory_chips_are_executable_concept_questions():
    for q in ("What is a ii-V-I?", "Explain the Dorian mode", "What are the modes?", "What are guide tones?"):
        s = _s(instrument="Piano", practice_key="C")
        r, _ = _ask(q, s, instrument="Piano", display_key="C")
        chips = fu.build_suggestions(q, r, s, {"level": "Intermediate"})
        assert len(chips) == 3, (q, chips)
        for chip in chips:
            rr, _ = _ask(chip["text"], _s(instrument="Piano", practice_key="C"), instrument="Piano", display_key="C")
            assert rr is not None and rr.source_solver == "TheoryConcepts", (q, chip)


def test_theory_question_leaves_the_exercise_on_screen_alone():
    s = _s(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)", practice_key="C")
    first, _ = _ask("Give me a G major scale", s, instrument="Saxophone", display_key="C")
    assert first.notation_abc
    from music_coach_ami import warmup_plan as wp

    before = wp.current(s)
    r, _ = _ask("Explain the Dorian mode", s, instrument="Saxophone", display_key="C")
    assert r.source_solver == "TheoryConcepts"
    assert wp.current(s) == before


# --------------------------------------------------------------------------------------------- 3. motif over a section
_BRIDGE = {"instrument": "Alto Saxophone", "bpm": 96, "display_key": "F", "active_song": {"title": "Bridge Test", "key": "F", "default_key": "F"},
           "chart_sections": {"Verse": ["F", "Bb", "C7", "F"], "Bridge": ["Dm7", "G7", "Gm7", "C7"]}, "chart_sections_key": "F"}
_NO_BRIDGE = {"instrument": "Alto Saxophone", "bpm": 96, "display_key": "Cm", "active_song": {"title": "Blue Bossa", "key": "Cm", "default_key": "Cm"},
              "chart_sections": {"A": ["Cm7", "Fm7", "Dm7b5", "G7"], "B": ["Ebm7", "Ab7", "Dbmaj7"]}, "chart_sections_key": "Cm"}


def _sax(pk):
    return _s(instrument="Saxophone", selected_transposing_instrument="Alto saxophone (Eb)", practice_key=pk)


def test_motif_for_the_bridge_uses_the_charts_bridge():
    r, _ = _ask("Give me a motif for the bridge", _sax("F"), **_BRIDGE)
    assert r.notation_abc
    assert r.diagnostics.get("display_song_section") == "Bridge"
    assert "Core motif" in r.direct_answer and "Bridge" in r.direct_answer


def test_motif_for_a_missing_bridge_names_the_real_sections():
    r, _ = _ask("Give me a motif for the bridge", _sax("Cm"), **_NO_BRIDGE)
    assert not r.notation_abc
    assert "doesn't have a section labeled **bridge**" in r.direct_answer
    assert "Part A" in r.direct_answer and "Part B" in r.direct_answer


# ----------------------------------------------------------------------------------- 4. follow-ups to a song improvisation
_IMPROV_FOLLOWUPS = ["Make this improvisation harder.", "Use more sixteenth notes.", "Start each phrase on the third.",
                     "Keep the rhythm but change the notes.", "Explain the harmony.", "Undo.", "Redo."]


# Stage B (2026-12-01) stores saxophone / trumpet / flute improvisation lines as editable exercises
# (tests/test_ami_song_improv_editable.py). A piano line (grand staff) is still shown unstored, so the honest
# answers below are checked on piano.
_PIANO_BRIDGE = {**_BRIDGE, "instrument": "Piano"}


def _improv_session():
    s = _s(instrument="Piano", practice_key="F")
    r, _ = _ask("Give me an improvisation over the bridge", s, **_PIANO_BRIDGE)
    assert r.notation_abc and r.diagnostics.get("musical_object") == "improvisation"
    return s


@pytest.mark.parametrize("q", _IMPROV_FOLLOWUPS)
def test_improvisation_followups_get_an_honest_answer_not_silence(q):
    s = _improv_session()
    r, _ = _ask(q, s, **_PIANO_BRIDGE)
    assert r is not None, q                     # 4 of these used to reach the Command Center with no answer
    assert "isn't stored as an editable exercise" in r.direct_answer, (q, r.direct_answer)
    assert "**Bridge**" in r.direct_answer
    assert "Dm7 – G7 – Gm7 – C7" in "\n".join(r.practice_steps)
    assert not r.notation_abc                   # nothing new or unrelated replaces the line


def test_honest_answer_survives_an_unrelated_question_in_between():
    s = _improv_session()
    _ask("What is a ii-V-I?", s, **_PIANO_BRIDGE)
    r, _ = _ask("Undo.", s, **_PIANO_BRIDGE)
    assert "can't undo the improvisation line" in r.direct_answer


def test_a_stored_exercise_after_the_line_is_revised_normally():
    s = _improv_session()
    g, _ = _ask("Give me a guide tone line over Dm7", s, **_PIANO_BRIDGE)
    assert g.notation_abc
    r, _ = _ask("Make it harder", s, **_PIANO_BRIDGE)
    assert "isn't stored" not in r.direct_answer and r.notation_abc


def test_improvisation_line_does_not_capture_new_requests_or_concepts():
    s = _improv_session()
    for q in ("Give me another improvisation over the bridge", "What is a ii-V-I?", "Give me a G major scale"):
        r, _ = _ask(q, s, **_PIANO_BRIDGE)
        assert "isn't stored as an editable exercise" not in (r.direct_answer if r else ""), q


# ------------------------------------------------------------------- 5. "Show me" scales are labelled concert pitch
def test_show_me_scale_tells_a_tenor_player_it_is_concert_pitch():
    s = _s(instrument="Saxophone", selected_transposing_instrument="Tenor saxophone (Bb)", practice_key="C")
    r, _ = _ask("Show me the D major scale", s, instrument="Saxophone", display_key="C")
    assert "concert pitch" in r.direct_answer and "written from **E**" in r.direct_answer
    assert "Give me a D major scale" in r.direct_answer


def test_show_me_scale_on_piano_has_no_concert_note():
    r, _ = _ask("Show me the D major scale", _s(instrument="Piano"), instrument="Piano", display_key="C")
    assert "concert pitch" not in r.direct_answer


# ------------------------------------------------------------------ 6. browser round 2026-12-01 (finishing pass)
_BB = {"instrument": "Saxophone", "display_key": "Cm", "active_song": {"title": "Blue Bossa", "key": "Cm", "default_key": "Cm"},
       "chart_sections": {"A": ["Cm9", "Fm7", "Dm7b5", "G7"]}, "chart_sections_key": "Cm"}


@pytest.mark.parametrize("q", ["Give me a guide tone line over the first chord of this song",
                               "Give me a guide tone line over the first chord of my progression"])
def test_a_guide_tone_line_over_one_chord_is_a_line_not_a_song_warmup(q):
    r, _ = _ask(q, _sax("Cm"), **_BB)
    assert r.source_solver != "AdaptiveWarmup", r.direct_answer[:120]
    assert "guide tones" in r.direct_answer and "Cm9" in r.direct_answer


def test_theory_abc_has_no_trailing_newline_so_the_card_draws_it_verbatim():
    r, _ = _ask("What is a ii-V-I?", _s(instrument="Piano", practice_key="C"), instrument="Piano", display_key="C")
    assert r.notation_abc == r.notation_abc.strip()
