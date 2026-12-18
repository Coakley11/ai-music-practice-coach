"""AMI M3 A2 (owner 2026-12-13): "Give me a lyrical improvisation over the bridge of I'll Remember April" is a singable line.

Musicianship checks, independent of the generator: chord formulas and the chart (with its split last bar) are written here by hand;
pitches are recomputed from the stored spelled notes; rhythm is read from the stored beats and durations.
"""

from __future__ import annotations

import json
import re

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_theory import midi_from_spelled_note

BRIDGE = ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7",
          "Am7|D7"]
IRA = {"A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"], "Bridge": BRIDGE}
BLUE_BOSSA = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7b9", "Cm7", "Cm7"],
              "B": ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7b9", "Cm7", "Dm7b5|G7b9"]}
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_FORMULA = {"m7": (0, 3, 7, 10), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7b5": (0, 3, 6, 10), "7b9": (0, 4, 7, 10, 1)}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _chord_pcs(chord: str) -> set[int]:
    m = re.match(r"([A-G])([#b]?)(.*)$", chord)
    root = (_PC[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12
    return {(root + s) % 12 for s in _FORMULA[m.group(3)]}


def _chart_chord(bars: list[str], bar: int, beat: float) -> str:
    token = bars[bar]
    if "|" in token:
        first, second = token.split("|")
        return first if beat < 2 else second
    return token


def _run(q, *, sections, key, instrument="Tenor Saxophone", sub="Tenor saxophone (Bb)", level="Intermediate", title="I'll Remember April"):
    ctx = {"instrument": instrument, "level": level, "bpm": 140, "display_key": key,
           "active_song": {"title": title, "key": key, "default_key": key}, "chart_sections": sections, "chart_sections_key": key}
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": key, "instrument": "Saxophone",
         "selected_transposing_instrument": sub, "level": level}
    _, r = run_coach_submit(q, s, ami_ctx=json.loads(json.dumps(ctx)))
    return s, r, cs.current_version(s)["exercise"]


def _events(ex, domain="concert"):
    return list(ex["provenance"][f"{domain}_events"])


def _notes(ex, domain="concert"):
    return [e for e in _events(ex, domain) if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _m(e):
    return int(midi_from_spelled_note(e["spelled"], octave=int(e["octave"])))


@pytest.fixture(scope="module")
def bridge():
    import music_coach_ami.claude_client as cc

    orig = cc.AnthropicTransport.complete
    cc.AnthropicTransport.complete = lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL"))
    try:
        return _run("Give me a lyrical improvisation over the bridge of I'll Remember April.", sections=IRA, key="G")
    finally:
        cc.AnthropicTransport.complete = orig


def test_it_is_the_bridge_and_every_note_sits_under_the_chart_chord_at_its_beat(bridge):
    _, _, ex = bridge
    assert ex["provenance"]["section"] == "Bridge" and int(ex["bars"]) == 16
    for e in _events(ex):
        assert e["chord"] == _chart_chord(BRIDGE, int(e["bar_index"]), float(e["beat"])), (e["bar_index"], e["beat"], e["chord"])


def test_it_moves_like_a_melody_steps_and_thirds_with_every_leap_recovered(bridge):
    _, _, ex = bridge
    mids = [_m(e) for e in _notes(ex)]
    iv = [b - a for a, b in zip(mids, mids[1:])]
    assert sum(1 for x in iv if abs(x) <= 4) / len(iv) >= 0.85
    assert all(abs(x) < 12 for x in iv)
    for j, x in enumerate(iv[:-1]):
        if abs(x) >= 5:                                                  # a leap is followed by a step back the other way
            assert iv[j + 1] * x < 0 and abs(iv[j + 1]) <= 2, (j, x, iv[j + 1])
    assert max(mids) - min(mids) >= 9                                    # it is a line that goes somewhere, not one pitch
    assert sum(1 for x in iv if x == 0) / len(iv) <= 0.1


def test_strong_beats_land_on_chord_tones_and_chord_changes_on_guide_tones(bridge):
    _, _, ex = bridge
    notes = _notes(ex)
    strong = [e for e in notes if float(e["beat"]) in (0.0, 2.0)]
    hits = sum(1 for e in strong if _m(e) % 12 in _chord_pcs(e["chord"]))
    assert hits / len(strong) >= 0.9
    arrivals, prev = [], None
    for e in notes:
        if e["chord"] != prev:
            arrivals.append(e)
        prev = e["chord"]
    def third_or_seventh(e):
        m = re.match(r"([A-G])([#b]?)(.*)$", e["chord"])
        root = (_PC[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) % 12
        f = _FORMULA[m.group(3)]
        return _m(e) % 12 in {(root + f[1]) % 12, (root + f[3]) % 12}
    assert sum(1 for e in arrivals if third_or_seventh(e)) / len(arrivals) >= 0.7


def test_it_breathes_every_phrase_and_develops_a_motif(bridge):
    _, _, ex = bridge
    evs = _events(ex)
    for phrase in range(4):                                              # a rest in every four-bar phrase
        assert any(str(e["duration"]).startswith("rest") for e in evs if phrase * 4 <= int(e["bar_index"]) < phrase * 4 + 4)
    rhythm = lambda bar: [(float(e["beat"]), e["duration"]) for e in evs if int(e["bar_index"]) == bar]
    repeats = sum(1 for p in range(4) if rhythm(4 * p) == rhythm(4 * p + 1))
    assert repeats >= 3                                                  # the answer bar restates the statement's rhythm


def test_tenor_reads_it_in_its_home_register_a_major_ninth_above_concert(bridge):
    _, _, ex = bridge
    w = [_m(e) for e in _notes(ex, "written")]
    c = [_m(e) for e in _notes(ex, "concert")]
    assert 58 <= min(w) and max(w) <= 77                                 # B-flat 3 .. F 5 written: no altissimo, no growl range
    assert all(a - b == 14 for a, b in zip(w, c))


def test_a_lyrical_line_is_not_the_bebop_line_renamed():
    s1, _, lyr = _run("Give me a lyrical improvisation over the bridge of I'll Remember April.", sections=IRA, key="G")
    s2, _, bop = _run("Give me an advanced bebop improvisation over the bridge", sections=IRA, key="G")
    assert [_m(e) for e in _notes(lyr)] != [_m(e) for e in _notes(bop)]
    long_notes = lambda ex: sum(1 for e in _notes(ex) if e["duration"] in ("quarter", "half", "whole"))
    assert long_notes(lyr) > long_notes(bop)
    assert any(str(e["duration"]).startswith("rest") for e in _events(lyr))


def test_blue_bossa_on_alto_follows_the_d_flat_modulation_with_chord_tones():
    _, _, ex = _run("Give me a lyrical improvisation over the B section", sections=BLUE_BOSSA, key="Cm", instrument="Alto Saxophone",
                    sub="Alto saxophone (Eb)", title="Blue Bossa")
    notes = _notes(ex)
    db = [e for e in notes if e["chord"] == "Dbmaj7" and float(e["beat"]) in (0.0, 2.0)]
    assert db and all(_m(e) % 12 in _chord_pcs("Dbmaj7") for e in db)
    w, c = [_m(e) for e in _notes(ex, "written")], [_m(e) for e in notes]
    assert all(a - b == 9 for a, b in zip(w, c))


def test_a_beginner_line_uses_quarters_and_halves_and_no_chromatic_notes():
    _, _, ex = _run("Give me an easy improvisation over the bridge", sections=IRA, key="G", level="Beginner")
    durs = {str(e["duration"]).replace("rest_", "") for e in _events(ex)}
    assert durs <= {"quarter", "half", "whole"}
    for e in _notes(ex):
        assert e.get("tone_role") != "approach"


def test_a_section_with_a_split_bar_keeps_its_own_bar_count():
    """Blue Bossa's B section is 8 bars; its last bar holds two chords. The chord list has 9 names - that is not 9 bars."""
    _, r, ex = _run("Give me a lyrical improvisation over the B section", sections=BLUE_BOSSA, key="Cm", instrument="Alto Saxophone",
                    sub="Alto saxophone (Eb)", title="Blue Bossa")
    assert int(ex["bars"]) == 8 and "8-bar" in r.direct_answer
    assert max(int(e["bar_index"]) for e in _events(ex)) == 7
    last = [e for e in _events(ex) if int(e["bar_index"]) == 7]
    assert {e["chord"] for e in last} == {"Dm7b5", "G7b9"}
