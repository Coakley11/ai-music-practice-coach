"""Stage E1: transposing an imported, reviewed MusicXML melody - always from the original, spelled by letter + semitone.

Fixtures (tests/fixtures/musicxml): alto_fsharp_minor_6_8.mxl = alto part, written F# minor (concert A minor):
    F#4 dq, G#4 e, A4 e, B4 e | E#4 q, F#4 e, (e rest), C#5 q
bb_pickup_ties_3_4.musicxml = concert Bb major 3/4, pickup F4 | Bb4 dq C5 e D5 q~ | D5 e (16 rest) Eb5 16 E5 q F5 q | Bb4 h
Expected notes below are worked out by hand from the music.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import imported_ops as ops
from music_coach_ami import imported_transform as tx
from music_coach_ami import musicxml_import as mx
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

FIX = Path(__file__).parent / "fixtures" / "musicxml"
ALTO = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Saxophone",
        "selected_transposing_instrument": "Alto saxophone (Eb)"}
RM = {"level": "Intermediate", "bpm": 96, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
      "instrument": "Saxophone"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def score(name):
    return mx.parse_musicxml((FIX / name).read_bytes()).score


def accepted(name="alto_fsharp_minor_6_8.mxl", session=None):
    s = dict(session or ALTO)
    exd = ei.build_exercise(score(name), source={"document_id": "doc1", "filename": name, "song_title": "Recorda Me", "title": "Line"},
                            session=s, corrected=False)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    return s, exd


def ask(s, q):
    return run_coach_submit(q, s, ami_ctx=RM)[1]


def pitches(sc):
    return [f"{n.name}{n.octave}" if not n.rest else "rest" for n in sc.notes]


def current(s):
    return ei.score_of(cs.current_version(s)["exercise"])


# ------------------------------------------------------------------------------------------------------------ spelling
def test_letter_and_semitone_together_keep_the_spelling():
    assert tx.shift_pitch("F", 1, 4, 1, 2) == ("G", 1, 4)            # F#4 up a whole step: G#4, not Ab4
    assert tx.shift_pitch("E", 1, 4, 1, 2) == ("F", 2, 4)            # E#4 up a whole step: F##4 (the leading tone of G# minor)
    assert tx.shift_pitch("B", 0, 4, 1, 1) == ("C", 0, 5)            # B4 up a half step crosses into octave 5
    with pytest.raises(tx.Untransposable):
        tx.shift_pitch("B", 2, 4, 0, 2)                              # B## + 2 would need a triple sharp


def test_to_a_key_is_concert_and_keeps_the_mode():
    s, _ = accepted()
    r = ask(s, "Transpose this lick to C major")
    sc = current(s)
    assert (sc.key_label, ei.concert_key_of(sc)) == ("Am", "Cm")      # alto written A minor = concert C minor
    assert pitches(sc) == ["A4", "B4", "C5", "D5", "G#4", "A4", "rest", "E5"]
    assert "This melody is in a minor key, so it goes to C minor" in "\n".join(r.practice_steps)


def test_interval_moves_add_up_from_the_original_and_never_drift():
    s, exd = accepted()
    for _ in range(12):
        ask(s, "Move this exercise up a half step")
    sc = current(s)
    # twelve half steps from the original = one octave up (placed back in range by whole octaves if needed): same letters
    assert [p[:-1] for p in pitches(sc)] == [p[:-1] for p in pitches(score("alto_fsharp_minor_6_8.mxl"))]
    assert cs.current_version(s)["exercise"]["provenance"]["state"]["transpose"][1] == 12       # exact total from the original
    assert current(s).key_label == "F#m"                                                         # spelled readably, not D####m
    assert cs.current_version(s)["exercise"]["provenance"]["origin_score"] == exd["provenance"]["score"]


@pytest.mark.parametrize("tonic", ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"])
def test_every_key_independently(tonic):
    s, _ = accepted()
    ask(s, f"Transpose this to {tonic} minor")
    sc, orig = current(s), score("alto_fsharp_minor_6_8.mxl")
    assert tx.same_rhythm(sc, orig)                                   # durations, rests, ties, bars untouched
    assert tx.contour(sc) == tx.contour(orig)                         # same melodic shape, semitone for semitone
    assert abs(sc.key_fifths) <= 7 and ei.concert_key_of(sc).rstrip("m") in (tonic, tx.readable_tonic(tx.PC[tonic[0]] + {"": 0, "#": 1, "b": -1}[tonic[1:]], "minor"))
    lo, hi = tx.written_range(sc)
    assert 58 <= lo and hi <= 89                                      # inside the alto's written range
    letters = {(tx.LETTERS.index(a.step) - tx.LETTERS.index(b.step)) % 7 for a, b in zip(sc.notes, orig.notes) if not a.rest}
    assert len(letters) == 1                                          # every note moved by the same letter distance


def test_twelve_keys_and_the_circle_of_fourths_each_from_the_original():
    s, _ = accepted()
    r = ask(s, "Move it through the circle of fourths")
    sets = cs.current_version(s)["exercise"]["provenance"]["set"]
    assert [x["label"] for x in sets] == ["Am (concert)", "Dm (concert)", "Gm (concert)", "Cm (concert)", "Fm (concert)", "Bbm (concert)",
                                          "Ebm (concert)", "G#m (concert)", "C#m (concert)", "F#m (concert)", "Bm (concert)", "Em (concert)"]
    assert len(r.notation_abc_sections) == 12
    orig = score("alto_fsharp_minor_6_8.mxl")
    for x in sets:
        sc = mx.ImportedScore.from_dict(x["score"])
        assert tx.same_rhythm(sc, orig) and tx.contour(sc) == tx.contour(orig) and abs(sc.key_fifths) <= 6
    # G# minor concert for an alto would be written in E# minor (eight sharps): written as F minor instead
    g_sharp = mx.ImportedScore.from_dict(sets[7]["score"])
    assert g_sharp.key_label == "Fm" and pitches(g_sharp)[:4] == ["F4", "G4", "Ab4", "Bb4"]
    r = ask(s, "Transpose this exercise chromatically")
    labels = [x["label"] for x in cs.current_version(s)["exercise"]["provenance"]["set"]]
    assert labels[:4] == ["Am (concert)", "Bbm (concert)", "Bm (concert)", "Cm (concert)"]


def test_concert_pitch_and_other_instrument_views():
    s, _ = accepted()
    ask(s, "Show me the concert-pitch version")
    sc = current(s)
    assert (sc.key_label, sc.sounding_shift) == ("Am", 0)
    assert pitches(sc) == ["A3", "B3", "C4", "D4", "G#3", "A3", "rest", "E4"]          # a major 6th below the alto's page
    ask(s, "Make it suitable for tenor saxophone")
    sc = current(s)
    assert (sc.key_label, sc.sounding_shift) == ("Bm", -14)
    assert pitches(sc) == ["B4", "C#5", "D5", "E5", "A#4", "B4", "rest", "F#5"]        # tenor reads a major 9th above concert
    ask(s, "Make it suitable for alto saxophone")
    assert pitches(current(s)) == pitches(score("alto_fsharp_minor_6_8.mxl"))         # back to the file's own page


def test_ties_rests_pickup_and_chord_symbols_move_correctly():
    s, _ = accepted("bb_pickup_ties_3_4.musicxml", {**ALTO, "instrument": "Flute", "selected_transposing_instrument": ""})
    ask(s, "Transpose it to D major")
    sc = current(s)
    assert sc.key_label == "D" and tx.same_rhythm(sc, score("bb_pickup_ties_3_4.musicxml"))
    assert pitches(sc) == ["A4", "D5", "E5", "F#5", "F#5", "rest", "G5", "G#5", "A5", "D5"]
    assert sc.measures[0].pickup and [n.tie_start for n in sc.notes][3] and [n.tie_stop for n in sc.notes][4]
    assert [h["text"] for h in sc.harmonies] == ["D", "A7"]
    abc = ei.render(cs.current_version(s)["exercise"])
    assert '"D"d6 e2 f4- | "A7"f2 zg ^g4 a4' in abc                  # natural E became G#: still marked, tie still across the bar


def test_a_range_that_does_not_fit_is_refused_or_moved_by_octaves_and_said():
    wide = score("c_major_steps_4_4.musicxml")
    for n in wide.notes:
        if not n.rest and n.name == "C" and n.octave == 5:
            n.octave = 7                                               # C4 ... C7: three octaves, wider than any sax can read
    s = dict(ALTO)
    exd = ei.build_exercise(wide, source={"document_id": "w", "filename": "wide.musicxml", "song_title": "Recorda Me"}, session=s,
                            corrected=True)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    r = ask(s, "Make it suitable for alto saxophone")
    assert r.direct_answer.startswith("I can't do that exactly") and "written range" in r.direct_answer
    assert cs.current_version(s)["exercise"]["id"] == exd["id"]                       # nothing unplayable was written
    s2, _ = accepted("c_major_steps_4_4.musicxml", {**ALTO, "instrument": "Flute", "selected_transposing_instrument": ""})
    r = ask(s2, "Make it suitable for baritone saxophone")       # C4..C5 concert reads A5..A6 on a bari: an octave lower fits
    assert "Placed an octave lower" in "\n".join(r.practice_steps)
    assert pitches(current(s2))[0] == "A4"
    lo, hi = tx.written_range(current(s2))
    assert 58 <= lo and hi <= 89


def test_undo_redo_restore_exact_versions_and_the_original_is_kept():
    s, exd = accepted()
    ask(s, "Transpose it to D minor")
    v2 = cs.current_version(s)
    ask(s, "Show me the concert-pitch version")
    v3 = cs.current_version(s)
    ask(s, "Undo")
    assert cs.current_version(s)["exercise"] == v2["exercise"] and cs.current_version(s)["abc"] == v2["abc"]
    ask(s, "Undo")
    assert cs.current_version(s)["exercise"]["id"] == exd["id"]
    ask(s, "Redo")
    ask(s, "Redo")
    assert cs.current_version(s)["exercise"] == v3["exercise"]
    r = ask(s, "Show me the original")
    assert pitches(current(s)) == pitches(score("alto_fsharp_minor_6_8.mxl")) and "exactly as you imported it" in r.direct_answer


def test_explaining_a_derived_version_is_read_only_and_names_the_original():
    s, _ = accepted()
    ask(s, "Transpose it to D minor")
    before = (cs.current_version(s)["exercise"]["id"], cs.history(s)["versions"], cs.history(s)["cursor"])
    r = ask(s, "Explain the intervals in this melody")
    assert (cs.current_version(s)["exercise"]["id"], cs.history(s)["versions"], cs.history(s)["cursor"]) == before
    assert "Moved to D minor (concert), worked out from the original you imported" in "\n".join(r.practice_steps)
    assert "B4 → A#4" not in "\n".join(r.practice_steps) and "E5 → A#4: diminished 5th down" in "\n".join(r.practice_steps)


@pytest.mark.parametrize("q", ["Give me a C major scale", "Give me an interval exercise in the song's key", "What is a ii-V-I?",
                               "Give me a five-minute warmup"])
def test_ordinary_requests_are_not_taken_by_the_imported_melody(q):
    s, exd = accepted()
    r = ask(s, q)
    assert not str(r.diagnostics.get("exercise_revision_kind") or "").startswith("imported")


def test_pickup_bars_are_numbered_as_the_musician_reads_them():
    from music_coach_ami.note_name_display import format_rows

    s, _ = accepted("bb_pickup_ties_3_4.musicxml", {**ALTO, "instrument": "Flute", "selected_transposing_instrument": ""})
    ask(s, "Explain the notes in this melody")
    r = ask(s, "What are the notes in bar 1")
    rows = r.diagnostics.get("note_name_rows") or []
    assert [x["name"] for x in rows] == ["Bb4", "C5", "D5"]                        # bar 1 is the first FULL bar, after the pickup
    r = ask(s, "Show me the note names")
    lines = format_rows(r.diagnostics.get("note_name_rows") or [])
    assert lines[0].startswith("Pickup: beat 1: F4") and lines[1].startswith("Bar 1: beat 1 (Bb): Bb4")
