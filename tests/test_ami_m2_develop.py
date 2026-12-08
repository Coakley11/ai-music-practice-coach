"""AMI M2 (owner 2026-12-05): longer phrases over the song's real chords, variations, and rising / falling versions of an imported idea.

"Extend this four-bar lick to eight bars" must be a musically coherent phrase over the chart's bars - not the old bars stretched -
with exact beat counts, every note fitted to the chord at its beat, ending where the song resolves, and loopable on Backing.
"""

from __future__ import annotations

from fractions import Fraction as F

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from music_coach_ami import exercise_imported as ei
from music_coach_ami import imported_adapt as ad
from music_coach_ami import imported_ops as ops
from tests.test_ami_imported_e3_adapt import HEAD, _no_live_api, accepted, ask, cur  # noqa: F401  (autouse fixture re-used)


def _bars(sc):
    return len([m for m in sc.measures if not m.pickup])


def _pcs(sc):
    return [(n.midi % 12) for n in sc.notes if not n.rest]


def test_parse_tells_longer_phrases_apart_from_slower_notes_and_tempo():
    assert ops.parse("Take this four-bar lick and extend it to eight bars") == {"kind": "develop", "bars": 8}
    assert ops.parse("Develop this two-bar idea into a complete eight-bar improvisation") == {"kind": "develop", "bars": 8}
    assert ops.parse("Extend it to 12 bars") == {"kind": "develop", "bars": 12}
    assert ops.parse("Make this phrase longer") == {"kind": "develop", "bars": None}
    assert ops.parse("Make another variation of the same idea") == {"kind": "variation"}
    assert ops.parse("Make it descend") == {"kind": "direction", "dir": "down"}
    assert ops.parse("Make every note twice as long")["kind"] == "rhythm"         # longer NOTES, not a longer phrase
    assert ops.parse("Make it slower")["kind"] == "tempo"                         # slower TEMPO


def test_extending_an_adapted_lick_to_eight_bars_ends_where_the_ii_v_i_resolves():
    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    first = cs.current_version(s)["exercise"]["provenance"]["state"]["adapt"]
    end = int(first["last_bar"])
    r = ask(s, "Take this lick and extend it to eight bars")
    assert r.direct_answer.startswith("**Developed into 8 bars"), r.direct_answer[:200]
    exd = cs.current_version(s)["exercise"]
    plan = exd["provenance"]["state"]["adapt"]
    assert (plan["first_bar"], plan["last_bar"]) == (end - 7, end) and plan["tokens"] == HEAD[end - 8:end]
    sc = ei.score_of(exd)
    assert _bars(sc) == 8 and sum((m.filled for m in sc.measures), F(0)) == 32           # exact beat count
    assert [h["text"] for h in sc.harmonies][-1].startswith("Bbmaj7")                    # chords from the chart, at their bars
    line = [{"midi": n.midi, "dur": n.duration, "onset": None} for n in sc.notes]
    assert line
    last = [n for n in sc.notes if not n.rest][-1]
    assert last.midi % 12 in ad._core("Bbmaj7")                                          # resolves on a chord tone of the I chord
    # Backing loops exactly these bars
    assert exd["provenance"]["passage"]["first_bar"] == end - 7 and abe.practice_target(exd)
    view = abe.project(exd, "Am")
    assert view["written_events"] and view["written_events"][0].get("bar_number") in (end - 7, None)


def test_a_longer_phrase_without_a_number_and_the_section_limit():
    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    r = ask(s, "Make this phrase longer")
    assert r.direct_answer.startswith("**Developed into"), r.direct_answer[:160]
    r = ask(s, "Extend it to 32 bars")                                                   # more than the Head holds before bar 9
    assert "a phrase stays inside one section" in " ".join(r.practice_steps + [r.direct_answer])
    assert cs.current_version(s)["exercise"]["provenance"]["state"]["adapt"]["first_bar"] == 1


def test_a_phrase_shorter_than_the_idea_is_refused_and_nothing_changes():
    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    before = cs.current_version(s)["exercise"]
    r = ask(s, "Extend it to 1 bar")
    assert r.direct_answer.startswith("I can't do that exactly") and "would cut it short" in r.direct_answer
    assert cs.current_version(s)["exercise"] == before


def test_variations_change_the_notes_over_the_same_chords_and_undo_restores():
    s, _ = accepted()
    ask(s, "Adapt this lick to the ii–V–I in the current song")
    ask(s, "Extend it to eight bars")
    a = ei.score_of(cs.current_version(s)["exercise"])
    r = ask(s, "Make another variation of the same idea")
    assert r.direct_answer.startswith("**Another variation"), r.direct_answer[:160]
    b = ei.score_of(cs.current_version(s)["exercise"])
    assert [h["text"] for h in a.harmonies] == [h["text"] for h in b.harmonies] and _bars(a) == _bars(b)
    assert _pcs(a) != _pcs(b)
    ask(s, "Undo")
    assert _pcs(ei.score_of(cs.current_version(s)["exercise"])) == _pcs(a)


def test_a_variation_needs_the_song_first_and_says_so():
    s, _ = accepted()
    before = cs.current_version(s)["exercise"]
    r = ask(s, "Make another variation")
    assert r.direct_answer.startswith("I can't do that exactly") and "adapt it to a passage" in r.direct_answer
    assert cs.current_version(s)["exercise"] == before


def test_make_it_descend_and_ascend_keep_the_rhythm():
    s, _ = accepted()
    orig = cur(s)
    durs = [n.duration for n in orig.notes]
    for word, down in (("descend", True), ("ascend", False)):
        r = ask(s, f"Make it {word}")
        sc = cur(s)
        ms = [n.midi for n in sc.notes if not n.rest]
        if r.direct_answer.startswith("I can't do that exactly"):
            assert "already" in r.direct_answer
            ms0 = ms
        else:
            assert (ms[-1] < ms[0]) == down, (word, ms)
            assert [n.duration for n in sc.notes] == durs
