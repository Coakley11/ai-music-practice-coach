"""Stage E2: rhythm and note transformations of an imported melody - always from the original, never confused with tempo.

c_major_steps_4_4: C4 D4 E4 F4 (quarters) | G4 (half), quarter rest, C5 (quarter)     - 7 events, 8 beats, 2 bars
bb_pickup_ties_3_4: pickup F4 | Bb4 dq C5 e D5 q~ | D5 e (16 rest) Eb5 16 E5 q F5 q | Bb4 h
"""

from __future__ import annotations

from fractions import Fraction as F
from pathlib import Path

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import imported_transform as tx
from music_coach_ami import musicxml_import as mx
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

FIX = Path(__file__).parent / "fixtures" / "musicxml"
FLUTE = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Flute"}
CTX = {"level": "Intermediate", "bpm": 96, "display_key": "C", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
       "instrument": "Flute"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def score(name):
    return mx.parse_musicxml((FIX / name).read_bytes()).score


def accepted(name):
    s = dict(FLUTE)
    exd = ei.build_exercise(score(name), source={"document_id": "d", "filename": name, "song_title": "Recorda Me", "title": "Line"},
                            session=s, corrected=False)
    cs.push_version(s, exd, tempo_bpm=96, abc=ei.render(exd))
    return s, exd


def ask(s, q):
    return run_coach_submit(q, s, ami_ctx=CTX)[1]


def cur(s):
    return ei.score_of(cs.current_version(s)["exercise"])


def events(sc):
    return [("rest" if n.rest else f"{n.name}{n.octave}", n.duration, n.tie_start) for n in sc.notes]


def test_eighth_notes_keep_the_notes_and_the_rests_and_say_the_new_length():
    s, _ = accepted("c_major_steps_4_4.musicxml")
    r = ask(s, "Make this exercise eighth notes")
    sc = cur(s)
    assert events(sc) == [("C4", F(1, 2), False), ("D4", F(1, 2), False), ("E4", F(1, 2), False), ("F4", F(1, 2), False),
                          ("G4", F(1, 2), False), ("rest", F(1), False), ("C5", F(1, 2), False)]
    assert len(sc.measures) == 1 and sc.measures[0].filled == F(4)
    text = r.direct_answer + "\n".join(r.practice_steps)
    assert "the notes are the same, the rhythm is new" in text and "The line takes 1 bar (the original took 2)" in text


def test_sixteenths_tie_across_the_bar_line_and_the_bar_is_completed():
    s, _ = accepted("bb_pickup_ties_3_4.musicxml")
    ask(s, "Make it sixteenth notes")
    sc = cur(s)
    # pickup (1 beat) holds four sixteenths; the tied D5 of the original sounds once
    assert [e[0] for e in events(sc)][:4] == ["F4", "Bb4", "C5", "D5"] and sc.measures[0].pickup
    notes = [e for e in events(sc) if e[0] != "rest"]
    assert [e[0] for e in notes] == ["F4", "Bb4", "C5", "D5", "Eb5", "E5", "F5", "Bb4"]
    assert all(e[1] == F(1, 4) for e in notes)
    assert all(m.filled == m.expected for m in sc.measures[1:]) and sum(1 for e in events(sc) if e[2]) == 0


def test_augmentation_doubles_exactly_and_is_said():
    s, _ = accepted("bb_pickup_ties_3_4.musicxml")
    r = ask(s, "Double the note values")
    orig = tx.sounding_events(score("bb_pickup_ties_3_4.musicxml"))
    new = tx.sounding_events(cur(s))
    assert [p for p, _d in new if p] == [p for p, _d in orig if p]
    assert sum(d for p, d in new if p) == 2 * sum(d for p, d in orig if p)
    assert "(augmentation)" in r.direct_answer


def test_long_short_and_syncopated_patterns():
    s, _ = accepted("c_major_steps_4_4.musicxml")
    ask(s, "Keep the notes but change the rhythm")
    assert [d for _n, d, _t in events(cur(s)) if _n != "rest"][:4] == [F(3, 4), F(1, 4), F(3, 4), F(1, 4)]
    r = ask(s, "Give me a more advanced rhythmic variation")
    ev = events(cur(s))
    assert ev[0] == ("rest", F(1, 2), False) and [d for n, d, _t in ev if n != "rest"][:4] == [F(1, 2), F(1), F(1, 2), F(1)]
    assert "starting on the and of 1" in r.direct_answer


def test_keep_the_rhythm_change_the_notes_is_a_diatonic_inversion():
    s, _ = accepted("c_major_steps_4_4.musicxml")
    ask(s, "Keep the rhythm but change the notes")
    sc = cur(s)
    assert tx.same_rhythm(sc, score("c_major_steps_4_4.musicxml"))
    # mirrored around C, in C major: C B A G F (rest) C - then placed an octave up for the flute (lowest written C4)
    assert [e[0] for e in events(sc)] == ["C5", "B4", "A4", "G4", "F4", "rest", "C4"]


def test_tuplets_are_refused_not_faked_and_tempo_is_not_rhythm():
    s, exd = accepted("c_major_steps_4_4.musicxml")
    r = ask(s, "Make it triplets")
    assert "won't write ordinary eighth notes and call them triplets" in r.direct_answer
    assert cs.current_version(s)["exercise"]["id"] == exd["id"]
    before = events(cur(s))
    r = ask(s, "Make this pattern slower")
    assert r.direct_answer.startswith("**Slower: 96 →") and events(cur(s)) == before
    assert "Q:1/4=86" in cs.current_version(s)["abc"]


def test_rhythm_then_transposition_are_both_from_the_original_and_undo_is_exact():
    s, _ = accepted("c_major_steps_4_4.musicxml")
    ask(s, "Make this exercise eighth notes")
    v1 = cs.current_version(s)
    ask(s, "Transpose it to D major")
    sc = cur(s)
    assert [e[0] for e in events(sc)] == ["D4", "E4", "F#4", "G4", "A4", "rest", "D5"] and sc.key_label == "D"
    assert all(d == F(1, 2) for n, d, _t in events(sc) if n != "rest")
    ask(s, "Undo")
    assert cs.current_version(s)["exercise"] == v1["exercise"]
    ask(s, "Back to the original rhythm")
    assert events(cur(s)) == events(score("c_major_steps_4_4.musicxml"))
