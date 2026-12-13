"""AMI M3 B (owner 2026-12-13): musical revisions change the actual notes the way a musician means them.

Independent checks: chord formulas, chord timing (including the mid-bar change in Blue Bossa's last bar) and degrees are written here
by hand; pitches are recomputed from the stored spelled notes; rhythm is read from stored beats and durations.
"""

from __future__ import annotations

import json
import re

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_theory import midi_from_spelled_note

IRA = {"A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
       "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7",
                  "Am7|D7"]}
BLUE_B = ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7b9", "Cm7", "Dm7b5|G7b9"]
BLUE = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7b9", "Cm7", "Cm7"], "B": BLUE_B}
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_FORMULA = {"m7": (0, 3, 7, 10), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7b5": (0, 3, 6, 10), "7b9": (0, 4, 7, 10, 1)}
_DEG = {"R": 0, "3": 1, "5": 2, "7": 3}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _parse(chord):
    m = re.match(r"([A-G])([#b]?)(.*)$", chord)
    return (_PC[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12, _FORMULA[m.group(3)]


def _deg(chord, d):
    root, f = _parse(chord)
    return (root + f[_DEG[d]]) % 12


def _tones(chord):
    root, f = _parse(chord)
    return {(root + x) % 12 for x in f}


def _start(q, *, sections=IRA, key="G", kind="tenor"):
    sub, inst = {"tenor": ("Tenor saxophone (Bb)", "Tenor Saxophone"), "alto": ("Alto saxophone (Eb)", "Alto Saxophone")}[kind]
    ctx = {"instrument": inst, "level": "Intermediate", "bpm": 140, "display_key": key,
           "active_song": {"title": "Song", "key": key, "default_key": key}, "chart_sections": sections, "chart_sections_key": key}
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": key, "instrument": "Saxophone",
         "selected_transposing_instrument": sub, "level": "Intermediate"}
    ask = lambda text: run_coach_submit(text, s, ami_ctx=json.loads(json.dumps(ctx)))[1]
    ask(q)
    return s, ask


def _ex(s):
    return cs.current_version(s)["exercise"]


def _evs(ex):
    return list(ex["provenance"]["concert_events"])


def _notes(ex):
    return [e for e in _evs(ex) if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _m(e):
    return int(midi_from_spelled_note(e["spelled"], octave=int(e["octave"])))


def _rhythm(ex):
    return [(int(e["bar_index"]), float(e["beat"]), e["duration"]) for e in _evs(ex)]


def _arrivals(ex):
    out, prev = [], None
    for e in _notes(ex):
        if e["chord"] != prev:
            out.append(e)
        prev = e["chord"]
    return out


def _iv(ex):
    mids = [_m(e) for e in _notes(ex)]
    return [b - a for a, b in zip(mids, mids[1:])]


def test_make_it_smoother_removes_the_jumps_and_keeps_the_rhythm_and_harmony():
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    before = _ex(s)
    r = ask("Make it smoother.")
    assert r.direct_answer.startswith("**Smoother**"), r.direct_answer[:200]
    after = _ex(s)
    assert _rhythm(after) == _rhythm(before)
    big = lambda ex: sum(1 for x in _iv(ex) if abs(x) >= 5)
    assert big(after) < big(before) and max(abs(x) for x in _iv(after)) <= 7
    assert sum(1 for x in _iv(after) if x == 0) <= sum(1 for x in _iv(before) if x == 0)      # smoother is not "repeat one note"
    assert max(_m(e) for e in _notes(after)) - min(_m(e) for e in _notes(after)) >= 7
    for e in _arrivals(after):
        assert _m(e) % 12 in _tones(e["chord"])
    ask("undo")
    assert [_m(e) for e in _notes(_ex(s))] == [_m(e) for e in _notes(before)]


@pytest.mark.parametrize("q, degree", [("Make the first note of every chord start on the third.", "3"),
                                       ("Use the fifth as the starting note on every chord.", "5"),
                                       ("Start every chord on its seventh", "7")])
def test_the_first_note_under_every_chord_is_that_degree_including_a_mid_bar_change(q, degree):
    s, ask = _start("Give me an improvisation over the B section", sections=BLUE, key="Cm", kind="alto")
    before = _ex(s)
    ask(q)
    ex = _ex(s)
    assert _rhythm(ex) == _rhythm(before)
    chart_changes = []
    for bar, token in enumerate(BLUE_B):
        for part, beat in zip(token.split("|"), (0.0, 2.0)):
            chart_changes.append((bar, beat, part))
    arrivals = _arrivals(ex)
    by_chord_start = {}
    for e in arrivals:
        by_chord_start[(int(e["bar_index"]), e["chord"])] = e
    # the G7b9 that enters on beat 3 of the last bar is reached by its own first note, which is its own degree
    last = [e for e in _notes(ex) if int(e["bar_index"]) == 7 and float(e["beat"]) >= 2.0]
    if last:
        assert last[0]["chord"] == "G7b9" and _m(last[0]) % 12 == _deg("G7b9", degree)
    for e in arrivals:
        assert _m(e) % 12 == _deg(e["chord"], degree), (e["bar_index"], e["beat"], e["chord"], e["spelled"])
    share = sum(1 for e in _notes(ex) if _m(e) % 12 == _deg(e["chord"], degree)) / len(_notes(ex))
    assert share < 0.6                                                      # NOT every note of the phrase


def test_only_chord_tones_puts_every_note_on_its_chord():
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    ask("Use only chord tones.")
    for e in _notes(_ex(s)):
        assert _m(e) % 12 in _tones(e["chord"]), (e["chord"], e["spelled"])


def test_thirds_and_sevenths_target_the_guide_tones_and_only_means_every_note():
    s, ask = _start("Give me an improvisation over the bridge")
    ask("Use thirds and sevenths.")
    ex = _ex(s)
    guide = lambda e: _m(e) % 12 in {_deg(e["chord"], "3"), _deg(e["chord"], "7")}
    for e in _arrivals(ex) + [e for e in _notes(ex) if float(e["beat"]) in (0.0, 2.0)]:
        assert guide(e), (e["bar_index"], e["beat"], e["chord"], e["spelled"])
    assert not all(guide(e) for e in _notes(ex))                           # the notes between still connect by step
    ask("Use only thirds and sevenths.")
    assert all(guide(e) for e in _notes(_ex(s)))


def test_ascend_through_the_chords_rises_inside_every_phrase():
    s, ask = _start("Give me an improvisation over the bridge")
    before = _ex(s)
    ask("Make the line ascend through the chords.")
    ex = _ex(s)
    assert _rhythm(ex) == _rhythm(before)
    ups = downs = 0
    prev = None
    for e in _evs(ex):
        if not e["spelled"] or str(e["duration"]).startswith("rest"):
            prev = None                                                    # a breath may restart the climb
            continue
        if prev is not None:
            d = _m(e) - prev
            ups += d > 0
            downs += d < 0
        prev = _m(e)
    assert ups >= 4 * downs


def test_simpler_means_simpler_notes_not_only_fewer_notes():
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    before = _ex(s)
    r = ask("Make it simpler.")
    assert r.direct_answer.startswith("**An easier version**"), r.direct_answer[:160]
    ex = _ex(s)
    assert len(_notes(ex)) < len(_notes(before))
    for e in _notes(ex):
        if float(e["beat"]) in (0.0, 2.0):
            assert _m(e) % 12 in _tones(e["chord"])
        assert e.get("tone_role") != "approach"
    assert sum(1 for x in _iv(ex) if abs(x) >= 7) <= sum(1 for x in _iv(before) if abs(x) >= 7)


def test_outside_tension_slips_a_half_step_and_resolves_by_a_half_step():
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    before = _ex(s)
    r = ask("Give me something more outside the changes.")
    if r.direct_answer.startswith("I can't"):
        assert "outside" in r.direct_answer and _ex(s) == before
        return
    ex = _ex(s)
    out = [e for e in _notes(ex) if e.get("tone_role") == "outside"]
    assert out
    notes = _notes(ex)
    for k, e in enumerate(notes[:-1]):
        if e.get("tone_role") == "outside" and notes[k + 1].get("tone_role") != "outside":
            nxt = notes[k + 1]
            assert float(nxt["beat"]) == 0.0 and _m(nxt) % 12 in _tones(nxt["chord"]) and abs(_m(nxt) - _m(e)) == 1


def test_successive_changes_each_work_on_the_current_version_and_undo_walks_back_exactly():
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    seen = [[_m(e) for e in _notes(_ex(s))]]
    for q in ("Make it smoother.", "Now start each chord on its third.", "Now add some sixteenth notes.", "Now make it a little easier."):
        r = ask(q)
        assert not r.direct_answer.startswith("I can't"), (q, r.direct_answer[:200])
        seen.append([_m(e) for e in _notes(_ex(s))])
    assert len({tuple(x) for x in seen}) == len(seen)
    for want in reversed(seen[:-1]):
        ask("undo")
        assert [_m(e) for e in _notes(_ex(s))] == want


@pytest.mark.parametrize("q", ["Connect these notes better.", "Use smoother voice leading.", "Use thirds and sevenths.",
                               "Use only chord tones.", "Give me something more outside the changes."])
def test_these_requests_reach_ami_instead_of_falling_through(q):
    s, ask = _start("Give me an advanced bebop improvisation over the bridge")
    r = ask(q)
    assert r is not None and r.direct_answer
