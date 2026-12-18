"""AMI M2 (owner 2026-12-05) on AMI-GENERATED improvisations: easier, chromatic approaches, another variation, transposition (line and
chords together), and "play this with the backing track". Independent checks: decoded ABC equals the stored written line; chord
formulas are hand-written; rhythm and bar fill are recomputed from the stored events."""

from __future__ import annotations

from fractions import Fraction

import pytest

import ami_backing_exercise as abe
from music_coach_ami import conversation_state as cs
from tests.test_ami_song_improv_editable import (BRIDGE, _ask, _chord_pcs, _concert, _ex, _midi, _no_live_api, _start,  # noqa: F401
                                                 _written)


def _dur(e):
    return Fraction(str(e["duration_beats"])) if "duration_beats" in e else None


def _fill(ex):
    from music_coach_ami.exercise_song_improv import _fill_check, events_from

    return _fill_check(events_from(ex["provenance"]["concert_events"]), ex.get("meter") or "4/4", int(ex["bars"]))[0]


def test_easier_has_fewer_longer_notes_on_the_same_chords_and_bars():
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, "Make it easier")
    assert r.direct_answer.startswith("**An easier version**"), r.direct_answer[:160]
    after = _ex(s)
    assert len(_concert(after)) < len(_concert(before)) and _fill(after)
    assert [e["chord"] for e in _concert(after)][0] == [e["chord"] for e in _concert(before)][0]
    # M3 (owner 2026-12-13) "easier" also simplifies pitch choices: beats 1 and 3 are chord tones, and a beat-1/3 note that already was
    # one keeps its pitch class (the idea's skeleton); before M3 every on-beat note was kept exactly, awkward or not.
    was = {(e["bar_index"], float(e["beat"])): _midi(e) for e in _concert(before)}
    for e in _concert(after):
        if float(e["beat"]) in (0.0, 2.0):
            assert _midi(e) % 12 in _chord_pcs(e["chord"])
            orig = was.get((e["bar_index"], float(e["beat"])))
            if orig is not None and orig % 12 in _chord_pcs(e["chord"]):
                assert _midi(e) % 12 == orig % 12


def test_chromatic_approaches_lean_into_the_next_chord_by_a_half_step():
    s, _ = _start()
    r = _ask(s, "Add chromatic approach notes")
    if r.direct_answer.startswith("I can't make that change"):
        assert "chromatic approach" in r.direct_answer
        return
    ex = _ex(s)
    notes = _concert(ex)
    approaches = [(a, b) for a, b in zip(notes, notes[1:]) if a.get("tone_role") == "approach" and a["chord"] != b["chord"]]
    assert approaches and all(abs(_midi(a) - _midi(b)) == 1 for a, b in approaches)
    assert _fill(ex)


def test_another_variation_is_a_revision_not_a_new_request():
    s, _ = _start()
    before = [_midi(e) for e in _concert(_ex(s))]
    r = _ask(s, "Make another variation")
    assert r.direct_answer.startswith("**Same rhythm, new notes**"), r.direct_answer[:160]
    assert [_midi(e) for e in _concert(_ex(s))] != before


@pytest.mark.parametrize("q, semis", [("Transpose this exercise to G major", 2), ("Move it up a whole step", 2),
                                      ("Transpose it to E-flat major", -2)])
def test_transposition_moves_the_line_and_its_chords_together(q, semis):
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, q)
    assert r.direct_answer.startswith("**Transposed**"), r.direct_answer[:200]
    after = _ex(s)
    b, a = _concert(before), _concert(after)
    assert len(a) == len(b) and _fill(after)
    moved = {(_midi(y) - _midi(x)) for x, y in zip(b, a)}
    assert len(moved) == 1 and next(iter(moved)) % 12 == semis % 12          # every note by the same interval
    for x, y in zip(b, a):                                                    # chords moved by the same interval, same quality
        bx, by = _chord_pcs(x["chord"]), _chord_pcs(y["chord"])
        assert {(p + semis) % 12 for p in bx} == by
    w = _written(after)
    off = int(after["provenance"]["offset"])
    assert all(_midi(wv) - _midi(cv) == off for wv, cv in zip(w, a))
    assert "Written in" not in (after["provenance"].get("title") or "") or "Written in F" not in after["provenance"]["title"]
    ask_undo = _ask(s, "Undo")
    assert [_midi(e) for e in _concert(_ex(s))] == [_midi(e) for e in b]


def test_twelve_keys_at_once_points_to_key_cycling():
    s, _ = _start()
    r = _ask(s, "Move it through the circle of fourths")
    assert "Key Cycling" in r.direct_answer and r.diagnostics.get("exercise_revision_failed")


def test_play_with_the_backing_track_offers_the_cards_button(monkeypatch):
    s, _ = _start()
    monkeypatch.setattr(abe, "_active_song_title", lambda session: "Bridge Test")
    r = _ask(s, "Play this exercise with the backing track")
    assert r.direct_answer.startswith("**Ready for Backing:**") and "Practice with Backing" in r.direct_answer
    assert r.diagnostics["generated_exercise"]["id"] == _ex(s)["id"]          # the card gets its button for THIS exercise
    monkeypatch.setattr(abe, "_active_song_title", lambda session: "Some Other Song")
    r = _ask(s, "Play this exercise with the backing track")
    assert r.direct_answer.startswith("Not yet:") and r.diagnostics.get("exercise_revision_failed")


def test_a_longer_generated_line_is_refused_with_the_way_to_get_one():
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, "Extend it to sixteen bars")
    assert "no more bars" in r.direct_answer and r.diagnostics.get("exercise_revision_failed")   # the 4-bar Bridge is already full
    assert any("Create a sixteen-bar improvisation over the" in x for x in r.practice_steps)
    assert _ex(s) == before


def test_a_mode_the_line_is_not_in_is_said_when_transposing():
    s, _ = _start()                                                   # Bridge Test: F major
    r = _ask(s, "Transpose this exercise to D minor")
    assert any("changing major to minor is not a transposition" in x for x in r.practice_steps), r.practice_steps[:1]


RM_HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
           "Fmaj7", "E7#9"]
RM = {"instrument": "Alto Saxophone", "level": "Advanced", "bpm": 180, "display_key": "Am",
      "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"}, "chart_sections": {"Head": RM_HEAD},
      "chart_sections_key": "Am"}


def _rm_session():
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": "Am", "instrument": "Saxophone",
            "selected_transposing_instrument": "Alto saxophone (Eb)", "level": "Advanced"}


def _bar_midis(ex, bar):
    return [_midi(e) for e in _concert(ex) if int(e["bar_index"]) == bar]


def test_a_generated_line_grows_into_more_bars_of_the_real_chart():
    s = _rm_session()
    _ask(s, "Create a four-bar improvisation over the Head", RM)
    before = _ex(s)
    r = _ask(s, "Extend this four-bar improvisation to eight bars", RM)
    assert r.direct_answer.startswith("**Longer phrase**"), r.direct_answer[:160]
    after = _ex(s)
    assert int(after["bars"]) == 8 and _fill(after)
    for b in range(4):                                                     # the original bars: same notes, same rhythm
        assert _bar_midis(after, b) == _bar_midis(before, b)
    for e in _concert(after):                                              # every chord is the chart's chord at that bar
        bar = int(e["bar_index"]) + 1
        assert e["chord"] in RM_HEAD[bar - 1].split("|")
    new_chords = {e["chord"] for e in _concert(after) if int(e["bar_index"]) >= 4}
    cmap = after["provenance"]["chord_map"]
    assert new_chords and all(cmap[c] != c for c in new_chords)           # written (alto) names, not concert names
    last = [e for e in _concert(after) if not str(e["duration"]).startswith("rest")][-1]
    root_third = {(_chord_pcs(last["chord"]) and sorted(_chord_pcs(last["chord"])))[0]}
    assert _midi(last) % 12 in _chord_pcs(last["chord"])                  # ends on a chord tone
    _ask(s, "Undo", RM)
    assert int(_ex(s)["bars"]) == 4


def test_a_passage_lick_grows_backwards_and_keeps_its_resolution_last():
    s = _rm_session()
    _ask(s, "Give me a lick over the ii-V-I in bar 12", RM)
    before = _ex(s)
    assert before["provenance"]["passage"]["first_bar"] == 12
    r = _ask(s, "Extend it to eight bars", RM)
    assert r.direct_answer.startswith("**Longer phrase**"), r.direct_answer[:160]
    after = _ex(s)
    p = after["provenance"]["passage"]
    assert (p["first_bar"], p["last_bar"], int(after["bars"])) == (6, 13, 8) and p["tokens"] == RM_HEAD[5:13]
    assert _bar_midis(after, 6) == _bar_midis(before, 0) and _bar_midis(after, 7) == _bar_midis(before, 1)
    assert abe.practice_target(after)


def test_longer_is_not_slower_and_no_room_is_said():
    s = _rm_session()
    _ask(s, "Give me a lick over the ii-V-I in bar 12", RM)
    _ask(s, "Turn this lick into a sixteen-bar solo", RM)                  # 13 bars: the Head up to the resolution
    assert int(_ex(s)["bars"]) == 13
    r = _ask(s, "Make it longer", RM)
    assert r.direct_answer.startswith("I can't make that change") and "no more bars" in r.direct_answer
    r = _ask(s, "Make it slower", RM)
    assert "BPM" in r.direct_answer and int(_ex(s)["bars"]) == 13
