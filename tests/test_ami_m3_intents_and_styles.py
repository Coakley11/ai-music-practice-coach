"""AMI M3 (owner 2026-12-13, 2nd brief): improvisation styles differ, and exercise / lick / warm-up / improvisation are separate intents.

Independent checks: chord formulas, degrees and the chart (including split bars) are written here by hand; pitches come from the
stored spelled notes; rhythm totals are recomputed from stored beats and durations; written - concert is the instrument's interval.
"""

from __future__ import annotations

import json
import re
from fractions import Fraction

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_theory import midi_from_spelled_note

BRIDGE = ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7",
          "Am7|D7"]
IRA = {"A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"], "Bridge": BRIDGE}
BLUE_B = ["Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7b9", "Cm7", "Dm7b5|G7b9"]
BLUE = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7b9", "Cm7", "Cm7"], "B": BLUE_B}
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
_FORMULA = {"m7": (0, 3, 7, 10), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "m7b5": (0, 3, 6, 10), "7b9": (0, 4, 7, 10)}
_DEG = {"R": 0, "3": 1, "5": 2, "7": 3}
_BEATS = {"whole": 4, "half": 2, "quarter": 1, "eighth": Fraction(1, 2), "sixteenth": Fraction(1, 4)}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _deg(chord, d):
    m = re.match(r"([A-G])([#b]?)(.*)$", chord)
    return ((_PC[m.group(1)] + {"#": 1, "b": -1, "": 0}[m.group(2)]) + _FORMULA[m.group(3)][_DEG[d]]) % 12


def _chart_chord(bars, bar, beat):
    tok = bars[bar]
    return (tok.split("|")[0] if beat < 2 else tok.split("|")[1]) if "|" in tok else tok


def _run(q, *, sections=IRA, key="G", kind="tenor", level="Intermediate"):
    sub, inst = {"tenor": ("Tenor saxophone (Bb)", "Tenor Saxophone"), "alto": ("Alto saxophone (Eb)", "Alto Saxophone")}[kind]
    ctx = {"instrument": inst, "level": level, "bpm": 140, "display_key": key, "active_song": {"title": "Song", "key": key, "default_key": key},
           "chart_sections": sections, "chart_sections_key": key}
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": key, "instrument": "Saxophone",
         "selected_transposing_instrument": sub, "level": level}
    _, r = run_coach_submit(q, s, ami_ctx=json.loads(json.dumps(ctx)))
    ver = cs.current_version(s)
    return r, (ver or {}).get("exercise")


def _evs(ex, dom="concert"):
    return list(ex["provenance"][f"{dom}_events"])


def _notes(ex, dom="concert"):
    return [e for e in _evs(ex, dom) if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _m(e):
    return int(midi_from_spelled_note(e["spelled"], octave=int(e["octave"])))


def _bar_totals(ex):
    tot = {}
    for e in _evs(ex):
        tot[int(e["bar_index"])] = tot.get(int(e["bar_index"]), 0) + _BEATS[str(e["duration"]).replace("rest_", "")]
    return tot


def _hist(ex):
    mids = [_m(e) for e in _notes(ex)]
    iv = [abs(b - a) for a, b in zip(mids, mids[1:])]
    n = len(iv)
    return {"step": sum(1 for x in iv if 1 <= x <= 2) / n, "skip": sum(1 for x in iv if 3 <= x <= 4) / n,
            "leap": sum(1 for x in iv if 5 <= x <= 11) / n, "octave": sum(1 for x in iv if x >= 12)}


# ------------------------------------------------------------------------------------------------------ improvisation styles
STYLE_ASKS = {"lyrical": "Give me a lyrical improvisation over the bridge", "swing": "Give me an improvisation over the bridge",
              "angular": "Give me an angular improvisation over the bridge", "scalar": "Give me a scalar improvisation over the bridge",
              "bebop": "Give me an advanced bebop improvisation over the bridge"}


@pytest.fixture(scope="module")
def styles():
    import music_coach_ami.claude_client as cc

    orig = cc.AnthropicTransport.complete
    cc.AnthropicTransport.complete = lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL"))
    try:
        return {k: _run(q)[1] for k, q in STYLE_ASKS.items()}
    finally:
        cc.AnthropicTransport.complete = orig


def test_each_style_has_its_own_interval_habits(styles):
    h = {k: _hist(ex) for k, ex in styles.items()}
    assert h["scalar"]["step"] >= 0.9                                           # runs
    assert h["lyrical"]["step"] > h["swing"]["step"] > h["angular"]["step"]     # steps give way to thirds, then fourths and wider
    assert h["swing"]["skip"] >= 0.25 and h["angular"]["leap"] >= 0.15          # meaningful thirds; real fourths/fifths when angular
    assert h["lyrical"]["step"] <= 0.9                                          # not forced into almost only steps
    for k, x in h.items():
        assert x["octave"] <= 1, k


def test_no_two_styles_are_the_same_line(styles):
    lines = {k: tuple(_m(e) for e in _notes(ex)) for k, ex in styles.items()}
    assert len(set(lines.values())) == len(lines)


def test_phrases_do_not_all_follow_one_template(styles):
    for k in ("lyrical", "swing"):
        evs = _evs(styles[k])
        rhythm = lambda bars: tuple((int(e["bar_index"]) - bars[0], float(e["beat"]), e["duration"]) for e in evs if int(e["bar_index"]) in bars)
        phrases = {rhythm(range(4 * p, 4 * p + 4)) for p in range(4)}
        assert len(phrases) >= 2, k                                             # at least two different phrase rhythms


@pytest.mark.parametrize("k", list(STYLE_ASKS))
def test_every_style_keeps_its_chords_bars_and_register(styles, k):
    ex = styles[k]
    for e in _evs(ex):
        assert e["chord"] == _chart_chord(BRIDGE, int(e["bar_index"]), float(e["beat"]))
    assert all(t == 4 for t in _bar_totals(ex).values()) and len(_bar_totals(ex)) == 16
    w, c = [_m(e) for e in _notes(ex, "written")], [_m(e) for e in _notes(ex)]
    assert all(a - b == 14 for a, b in zip(w, c)) and min(w) >= 58 and max(w) <= 77
    strong = [e for e in _notes(ex) if float(e["beat"]) in (0.0, 2.0)]
    tones = lambda e: {_deg(e["chord"], d) for d in "R357"}
    assert sum(1 for e in strong if _m(e) % 12 in tones(e)) / len(strong) >= (0.6 if k in ("scalar", "bebop") else 0.85)


# ----------------------------------------------------------------------------------------------------------------- exercises
@pytest.mark.parametrize("q, degrees", [("Give me an exercise over the bridge", "R357"),
                                        ("Give me an exercise using the roots and fifths of every chord over the bridge", "R5"),
                                        ])
def test_an_exercise_over_the_bridge_is_real_notation_with_exactly_those_chord_tones(q, degrees):
    r, ex = _run(q)
    assert r.notation_abc and ex is not None and ex["provenance"]["object_type"] == "exercise"
    assert "warmup" not in (r.source_solver or "").lower()
    notes = _notes(ex)
    for e in notes:
        assert _m(e) % 12 in {_deg(e["chord"], d) for d in degrees}, (e["bar_index"], e["beat"], e["chord"], e["spelled"])
        assert e["chord"] == _chart_chord(BRIDGE, int(e["bar_index"]), float(e["beat"]))
    # the first note of every chord - including D7 entering on beat 3 of the last bar - is the pattern's first degree
    prev = None
    for e in notes:
        if e["chord"] != prev:
            assert _m(e) % 12 == _deg(e["chord"], degrees[0]), (e["bar_index"], e["beat"], e["chord"])
        prev = e["chord"]
    assert any(e["chord"] == "D7" and int(e["bar_index"]) == 15 and float(e["beat"]) == 2.0 for e in notes)
    assert all(t == 4 for t in _bar_totals(ex).values()) and len(_bar_totals(ex)) == 16
    assert max(abs(b - a) for a, b in zip([_m(e) for e in notes], [_m(e) for e in notes][1:])) <= 9


def test_blue_bossa_exercise_on_alto_keeps_the_split_bar_and_the_written_interval():
    r, ex = _run("Give me an exercise using the roots and fifths of every chord over the B section", sections=BLUE, key="Cm", kind="alto")
    notes = _notes(ex)
    assert int(ex["bars"]) == 8
    last = [e for e in notes if int(e["bar_index"]) == 7]
    assert [e["chord"] for e in last][0] == "Dm7b5" and [e["chord"] for e in last][-1] == "G7b9"
    assert _m(next(e for e in last if e["chord"] == "G7b9")) % 12 == _deg("G7b9", "R")
    w = [_m(e) for e in _notes(ex, "written")]
    assert all(a - b == 9 for a, b in zip(w, [_m(e) for e in notes]))


def test_a_warm_up_is_still_a_warm_up_and_an_exercise_is_not():
    r, _ = _run("Give me a warm-up for the bridge of I'll Remember April")
    assert "warmup" in r.direct_answer.lower()
    r2, ex = _run("Give me an arpeggio exercise over the bridge")
    assert "warmup" not in r2.direct_answer.lower() and ex["provenance"]["object_type"] == "exercise"
    # owner 2026-12-13 (guide-tone decision): a guide-tone EXERCISE over a section is notation over its chords, not the 10-minute warm-up;
    # asking for a warm-up still gets the warm-up engine (tests/test_ami_m3_guide_tones.py has the detail)
    r3, ex3 = _run("Give me a guide-tone exercise over the bridge")
    assert r3.source_solver != "AdaptiveWarmup" and r3.notation_abc and ex3["provenance"]["object_type"] == "exercise"
    r4, _ = _run("Give me a 10-minute guide-tone warm-up over the bridge")
    assert r4.source_solver == "AdaptiveWarmup"


# --------------------------------------------------------------------------------------------------------------------- licks
def test_a_lick_is_a_short_idea_over_an_exact_passage():
    r, ex = _run("Give me a jazz lick over the bridge")
    assert 2 <= int(ex["bars"]) <= 4
    passage = ex["provenance"].get("passage") or {}
    assert passage.get("section") == "Bridge" and passage["last_bar"] - passage["first_bar"] + 1 == int(ex["bars"])
    for e in _evs(ex):
        assert e["chord"] == _chart_chord(BRIDGE, passage["first_bar"] - 1 + int(e["bar_index"]), float(e["beat"]))
    assert all(t == 4 for t in _bar_totals(ex).values())


def test_a_lick_with_a_named_length_keeps_it():
    _, ex = _run("Give me a 16-bar lick over the bridge")
    assert int(ex["bars"]) == 16
