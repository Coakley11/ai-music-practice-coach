"""Stage E3: adapting an imported lick to a song's REAL chords - passages (ii-V-I) and whole sections, at exact beats.

Fixture ii_v_i_lick_c_major.musicxml (concert C major, 4/4), written by hand over Dm7 G7 | Cmaj7:
    bar 1: F4 A4 C5 E5 (Dm7) D5 B4 G4 F4 (G7) - eighths
    bar 2: E4 q, G4 e, F#4 e (a chromatic approach into G), G4 h (Cmaj7)
Recorda Me's Head (concert A minor) has ii-V-Is at bars 8-9 (Cm7|F7 -> Bbmaj7), 10-11, 12-13, 14-15.
Blue Bossa's A (concert C minor) has the minor ii-V-i Dm7b5 | G7 | Cm7 at bars 5-7 (one chord a bar).
"""

from __future__ import annotations

from fractions import Fraction as F
from pathlib import Path

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import imported_adapt as ad
from music_coach_ami import musicxml_import as mx
from music_coach_ami import scale_pattern_harmony as sph
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

FIX = Path(__file__).parent / "fixtures" / "musicxml"
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
RECORDA = {"Intro": ["Am7", "Bm7", "Am7", "Bm7", "Am7", "C7/G", "Fmaj7", "Bbmaj7", "Am7|G", "Am7"], "Head": HEAD}
BOSSA = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7", "Cm7", "Cm7", "Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7", "Cm7", "Cm7"]}
FLUTE = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Flute"}


def ctx(song):
    chart, key = (RECORDA, "Am") if song == "Recorda Me" else (BOSSA, "Cm")
    return {"level": "Intermediate", "bpm": 96, "display_key": key, "active_song": {"title": song, "key": key, "default_key": key},
            "chart_sections": chart, "chart_sections_key": key, "instrument": "Flute"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def accepted(song="Recorda Me", session=None):
    s = dict(session or FLUTE)
    sc = mx.parse_musicxml((FIX / "ii_v_i_lick_c_major.musicxml").read_bytes()).score
    exd = ei.build_exercise(sc, source={"document_id": "lick", "filename": "lick.musicxml", "song_title": song, "title": "ii-V-I lick"},
                            session=s, corrected=False)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    return s, exd


def ask(s, q, song="Recorda Me"):
    return run_coach_submit(q, s, ami_ctx=ctx(song))[1]


def cur(s):
    return ei.score_of(cs.current_version(s)["exercise"])


def notes(sc):
    return [f"{n.name}{n.octave}" if not n.rest else "rest" for n in sc.notes]


def chord_of(sc, n):
    marks = sorted(((h["measure"], F(h["beat"])), h["text"]) for h in sc.harmonies)
    return [c for (m, b), c in marks if (m, b) <= (n.measure, n.beat)][-1]


def assert_fits(sc):
    """Every note on a beat is a chord tone of the chord sounding there (the module's own verify, re-checked from the score). Chord
    symbols move with the notes on a transposing instrument's page, so both are compared as written."""
    for n in sc.notes:
        if n.rest or n.tie_stop or n.beat.denominator != 1:
            continue
        roles = sph.chord_tone_roles(chord_of(sc, n))
        assert n.midi % 12 in roles, (n, chord_of(sc, n))


def test_a_lick_over_its_own_ii_v_i_fits_after_transposition_alone():
    s, _ = accepted()
    r = ask(s, "Adapt this lick to the ii–V–I in the current song")
    sc = cur(s)
    assert notes(sc) == ["Eb4", "G4", "Bb4", "D5", "C5", "A4", "F4", "Eb4", "D4", "F4", "E4", "F4"]      # C major down a whole step
    assert [(h["measure"], F(h["beat"]), h["text"]) for h in sc.harmonies] == [(0, F(0), "Cm7"), (0, F(2), "F7"), (1, F(0), "Bbmaj7")]
    steps = "\n".join(r.practice_steps)
    assert "Step 1 — transposed down 2 semitones so the melody's key centre is Bb" in steps
    assert "0 of 12 notes changed" in steps and "Other ii–V–Is in this chart: Head bars 10–11" in steps
    # the split bar: the notes on beats 3 and 4 of bar 8 sit on F7 (C = its 5th, F = its root), the E-natural approach is kept
    assert [chord_of(sc, n) for n in sc.notes[4:8]] == ["F7"] * 4
    assert sc.notes[10].name == "E" and sc.notes[10].beat == F(3, 2) and sc.notes[11].name == "F"
    assert sc.measures[0].label == "8" and cs.current_version(s)["exercise"]["provenance"]["state"]["adapt"]["first_bar"] == 8
    assert_fits(sc)
    abc = cs.current_version(s)["abc"]
    assert '"Cm7"E2G2 B2d2 "F7"c2A2 F2E2 | "Bbmaj7"D4 F2=E2 F8 |]' in abc


def test_a_named_occurrence_and_a_minor_ii_v_i_that_needs_real_adaptation():
    s, _ = accepted()
    ask(s, "Adapt it to the ii-V-I in bar 12")
    assert cur(s).harmonies[0]["text"] == "Abm7" and cur(s).measures[0].label == "12"
    s, _ = accepted("Blue Bossa")
    r = ask(s, "Adapt this lick to the ii-V-i in this song", "Blue Bossa")
    sc = cur(s)
    steps = "\n".join(r.practice_steps)
    # 2 bars of lick over a 3-bar ii-V-i: placed to resolve where the song resolves (bar 7, Cm7), bar 5 rest
    assert notes(sc) == ["rest", "F4", "A4", "B4", "Eb5", "D5", "B4", "G4", "E4", "Eb4", "G4", "Gb4", "G4"]
    assert "it is placed to finish where the passage finishes" in steps
    assert ("Changed: bar 6 beat 2: C5 → B4 over G7 (a chord tone on the beat); bar 6 beat 2.5: E5 → Eb5 over G7 (in the chord's scale); "
            "bar 6 beat 4.5: F4 → E4 over G7 (a half-step approach into the next note); bar 7 beat 1: E4 → Eb4 over Cm7 (a chord tone on "
            "the beat).") in steps
    assert sc.notes[9].name == "Eb" and chord_of(sc, sc.notes[9]) == "Cm7"         # resolves to the 3rd of the i chord
    assert_fits(sc)


def test_through_a_whole_section_and_on_every_chord():
    s, _ = accepted("Blue Bossa")
    ask(s, "Take this lick through the whole A section", "Blue Bossa")
    sc = cur(s)
    assert len(sc.measures) == 16 and [h["text"] for h in sc.harmonies] == BOSSA["A"]
    assert_fits(sc)
    lo, hi = min(n.midi for n in sc.notes if not n.rest), max(n.midi for n in sc.notes if not n.rest)
    assert 60 <= lo and hi <= 96                                                       # a flute can play every note
    ask(s, "Adapt this motif to every chord in the current section", "Blue Bossa")
    assert_fits(cur(s))
    ask(s, "Start each phrase on the third", "Blue Bossa")
    sc = cur(s)
    firsts = [next(n for n in sc.notes if n.measure == m.index and not n.rest) for m in sc.measures]
    assert all(sph.chord_tone_roles(chord_of(sc, n)).get(n.midi % 12) == "3" for n in firsts)
    assert "each phrase starting on the third" in cs.current_version(s)["exercise"]["provenance"]["derived"]


def _root_pcs(exd):
    names = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
    out = []
    for h in ei.score_of(exd).harmonies:
        t = str(h["text"])
        out.append((names[t[0]] + {"#": 1, "b": -1}.get(t[1:2], 0)) % 12)
    return out


def test_an_adapted_version_transposes_with_its_chords_from_the_original():
    """2026-12-05 (owner): transposing an adapted version moves the line AND the song's chords together - it never leaves the harmony."""
    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    before = cs.current_version(s)["exercise"]
    pcs0 = _root_pcs(before)
    r = ask(s, "Move it up a whole step")
    assert r.direct_answer.startswith("**Moved up a whole step — the line and"), r.direct_answer[:160]
    up2 = cs.current_version(s)["exercise"]
    assert _root_pcs(up2) == [(p + 2) % 12 for p in pcs0]
    assert len(ei.score_of(up2).measures) == len(ei.score_of(before).measures)   # same bars, same rhythm
    assert [n.duration for n in ei.score_of(up2).notes] == [n.duration for n in ei.score_of(before).notes]
    r = ask(s, "Transpose it to D minor")                                        # always from the original, not stacked
    # 2026-12-07 (owner): Practice with Backing now SETS the Practice Key to the exercise's key (it no longer tells the player to)
    assert "to Dm (concert)" in r.direct_answer and "sets the Practice Key to Dm" in " ".join(r.practice_steps + [r.direct_answer])
    dm = cs.current_version(s)["exercise"]
    r2 = ask(s, "Move it through the circle of fourths")                         # twelve keys = Key Cycling's job on Backing
    assert r2.direct_answer.startswith("I can't do that exactly") and "Key Cycling" in r2.direct_answer
    assert cs.current_version(s)["exercise"] == dm
    ask(s, "Undo")
    assert _root_pcs(cs.current_version(s)["exercise"]) == [(p + 2) % 12 for p in pcs0]
    ask(s, "Show me the original")
    r = ask(s, "Transpose it to D major")                                        # the melody itself still transposes
    assert r.direct_answer.startswith("**Moved to D major")


def test_backing_projection_ignores_the_shown_move_and_follows_backing_key():
    import ami_backing_exercise as abe

    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    plain = cs.current_version(s)["exercise"]
    ask(s, "Move it up a minor third")
    moved = cs.current_version(s)["exercise"]
    key = plain["provenance"]["state"]["adapt"]["song_key"]
    assert abe.project(moved, key)["written_events"] == abe.project(plain, key)["written_events"]


def test_what_cannot_be_adapted_is_said_and_nothing_changes():
    s, exd = accepted("Blue Bossa")
    assert "has no verse; its sections are A" in ask(s, "Take this lick through the verse", "Blue Bossa").direct_answer
    assert "load Autumn Leaves first" in ask(s, "Fit the same motif to Autumn Leaves", "Blue Bossa").direct_answer
    assert "first (for example" in ask(s, "Use chromatic approaches", "Blue Bossa").direct_answer
    assert cs.current_version(s)["exercise"]["id"] == exd["id"]


def test_undo_redo_and_the_original_is_never_replaced():
    s, exd = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    v1 = cs.current_version(s)
    ask(s, "Make it sixteenth notes")                      # a rhythm change on top of the adaptation: refitted, still fits
    assert_fits(cur(s))
    ask(s, "Undo")
    assert cs.current_version(s)["exercise"] == v1["exercise"]
    ask(s, "Redo")
    assert cs.current_version(s)["exercise"]["provenance"]["origin_score"] == exd["provenance"]["score"]
    r = ask(s, "Explain the harmony")
    assert "Bar 8 — Cm7: " in "\n".join(r.practice_steps) and "Bar 8 beat 3 — F7: " in "\n".join(r.practice_steps)
    assert cs.history(s)["versions"] == 3


def test_for_the_alto_the_adapted_line_is_written_for_the_horn_and_playable():
    s, _ = accepted(session={**FLUTE, "instrument": "Saxophone", "selected_transposing_instrument": "Alto saxophone (Eb)"})
    ask(s, "Make it suitable for alto saxophone")
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    sc = cur(s)
    assert sc.sounding_shift == -9 and sc.key_label == "G"                             # Bb concert = G major written for alto
    assert [h["text"] for h in sc.harmonies] == ["Am7", "D7", "Gmaj7"]                 # Cm7 F7 Bbmaj7 as the alto reads them
    assert notes(sc)[:4] == ["C5", "E5", "G5", "B5"]
    assert all(58 <= n.midi <= 89 for n in sc.notes if not n.rest)
    assert_fits(sc)


@pytest.mark.parametrize("q", ["Give me a C major scale", "Give me a lick over the ii-V-I in this song", "What is a ii-V-I?",
                               "Give me a five-minute warmup"])
def test_ordinary_requests_are_not_taken_by_the_imported_melody(q):
    s, _ = accepted()
    r = ask(s, q)
    assert not str((r.diagnostics if r else {}).get("exercise_revision_kind") or "").startswith("imported")
