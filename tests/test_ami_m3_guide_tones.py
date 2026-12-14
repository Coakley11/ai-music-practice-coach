"""AMI M3 guide-tone decision (owner 2026-12-13).

1. "A guide-tone exercise over <a song section>" is real notation: the third and seventh of every charted chord (a chord entering in
   the middle of a bar gets its own), connected by smooth voice leading, inside the instrument's range - not the 10-minute warm-up.
2. A warm-up / routine wording still gets the warm-up engine; a span wording ("the next two chords") still gets the span engine.
3. "An improvisation emphasising guide tones" is a lyrical line, not a drill.
4. "Make the guide-tone line smoother" / "Now use roots and fifths instead" revise the current exercise as new versions (Undo/Redo).
5. A short lick's answer states its real bar count.

Independent checks: chord formulas, the chart (split bars included) and degrees are written by hand in the shared M3 helpers; pitches
come from the stored spelled notes; rhythm totals are recomputed from stored beats and durations.
"""

from __future__ import annotations

import json
import re

import pytest

import ami_backing_exercise as abe
from music_coach_ami import chord_tone_exercise as cte
from music_coach_ami import conversation_state as cs
from music_coach_ami.pipeline import run_coach_submit
from tests.test_ami_m3_intents_and_styles import (BLUE, BLUE_B, BRIDGE, IRA, _bar_totals, _chart_chord, _deg, _evs, _m, _no_live_api,  # noqa: F401
                                                  _notes, _run)

GT = "Give me a guide-tone exercise over the bridge"


def _session(key="G", kind="tenor"):
    sub = {"tenor": "Tenor saxophone (Bb)", "alto": "Alto saxophone (Eb)"}[kind]
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": key, "instrument": "Saxophone",
            "selected_transposing_instrument": sub, "level": "Intermediate"}


def _ask(s, q, *, sections=IRA, key="G", kind="tenor"):
    inst = {"tenor": "Tenor Saxophone", "alto": "Alto Saxophone"}[kind]
    ctx = {"instrument": inst, "level": "Intermediate", "bpm": 140, "display_key": key, "active_song": {"title": "Song", "key": key, "default_key": key},
           "chart_sections": sections, "chart_sections_key": key}
    _, r = run_coach_submit(q, s, ami_ctx=json.loads(json.dumps(ctx)))
    return r, ((cs.current_version(s) or {}).get("exercise"))


def _intervals(ex):
    mids = [_m(e) for e in _notes(ex)]
    return [abs(b - a) for a, b in zip(mids, mids[1:])]


def _on_degrees(ex, bars, degrees):
    first = int((ex["provenance"].get("passage") or {}).get("first_bar") or 1)
    for e in _notes(ex):
        chord = _chart_chord(bars, first - 1 + int(e["bar_index"]), float(e["beat"]))
        assert e["chord"] == chord, (e["bar_index"], e["beat"], e["chord"], chord)
        assert _m(e) % 12 in {_deg(chord, d) for d in degrees}, (e["bar_index"], e["beat"], e["spelled"], chord, degrees)


def _rhythm(ex):
    return [(int(e["bar_index"]), float(e["beat"]), str(e["duration"])) for e in _evs(ex)]


# ------------------------------------------------------------------------------------------------- 1. the notated exercise
@pytest.mark.parametrize("kind, offset", [("tenor", 14), ("alto", 9)])
def test_a_guide_tone_exercise_over_the_bridge_is_thirds_and_sevenths_of_every_charted_chord(kind, offset):
    s = _session(kind=kind)
    r, ex = _ask(s, GT, kind=kind)
    assert r.source_solver != "AdaptiveWarmup" and "10-minute" not in r.direct_answer and r.notation_abc
    assert ex["provenance"]["object_type"] == "exercise" and ex["provenance"]["style"] == "chord_tone_exercise:guide_tones"
    _on_degrees(ex, BRIDGE, "37")
    # the D7 entering on beat 3 of the last bar has its own guide tones
    assert any(e["chord"] == "D7" and int(e["bar_index"]) == 15 and float(e["beat"]) == 2.0 for e in _notes(ex))
    assert all(t == 4 for t in _bar_totals(ex).values()) and len(_bar_totals(ex)) == 16
    # smooth voice leading: no leap wider than a fifth, mostly half and whole steps or held common tones
    iv = _intervals(ex)
    assert max(iv) <= 7 and sum(iv) / len(iv) <= 4.0, iv
    # written = concert + the instrument's interval, inside a playable written range
    w, c = [_m(e) for e in _notes(ex, "written")], [_m(e) for e in _notes(ex)]
    assert all(a - b == offset for a, b in zip(w, c))
    assert min(w) >= 56 and max(w) <= 81, (min(w), max(w))
    # it belongs to the active song's section, so Practice with Backing is offered
    assert abe.practice_target(ex) and abe.eligibility(ex, active_song_title="Song") == (True, "")


def test_a_split_bar_gives_each_half_bar_chord_its_own_guide_tones():
    r, ex = _ask(_session(key="Cm", kind="alto"), "Give me a guide-tone exercise over the B section", sections=BLUE, key="Cm", kind="alto")
    assert int(ex["bars"]) == 8
    _on_degrees(ex, BLUE_B, "37")
    last = [e for e in _notes(ex) if int(e["bar_index"]) == 7]
    assert {e["chord"] for e in last} == {"Dm7b5", "G7b9"}


# ------------------------------------------------------------------------------------------- 2. warm-up and span wording
@pytest.mark.parametrize("q", ["Give me a 10-minute guide-tone warm-up over the bridge", "Give me a guide-tone warmup over the bridge",
                               "Give me a guide-tone routine for the bridge"])
def test_a_warm_up_or_routine_wording_still_gets_the_warm_up_engine(q):
    r, _ = _run(q)
    assert r.source_solver == "AdaptiveWarmup", (q, r.source_solver)


@pytest.mark.parametrize("q", ["Give me a guide-tone exercise over the next two chords.", "Give me a guide-tone exercise over Dm7 to G7",
                               "Give me a guide-tone exercise over E7.", "Create a guide-tone exercise over the next three chords.",
                               "Give me a guide-tone exercise followed by arpeggios.", "Give me a guide-tone exercise over these chords",
                               "Give me a tenor sax articulation exercise using guide tones over the A3 section."])
def test_span_and_other_wordings_are_not_claimed_as_a_section_exercise(q):
    assert cte.detect(q) is None, q


@pytest.mark.parametrize("q", [GT, "Give me a guide tone exercise over the A section", "Write a thirds and sevenths exercise over the bridge",
                               "Give me a guide-tone drill over the chorus"])
def test_section_wordings_are_claimed(q):
    assert (cte.detect(q) or {}).get("pattern") == "guide_tones", q


# ----------------------------------------------------------------------------------- 3. an improvisation emphasising them
@pytest.mark.parametrize("q", ["Give me an improvisation emphasizing guide tones over the bridge", "Give me an improvisation using guide tones over the bridge"])
def test_an_improvisation_emphasising_guide_tones_is_a_lyrical_line_not_a_drill(q):
    r, ex = _run(q)
    assert r.source_solver != "AdaptiveWarmup" and ex is not None
    assert ex["provenance"]["object_type"] == "improvisation" and not str(ex["provenance"].get("style") or "").startswith("chord_tone_exercise")
    evs = _evs(ex)
    assert any(str(e["duration"]).startswith("rest") for e in evs)                       # it breathes
    assert len({str(e["duration"]) for e in _notes(ex)}) >= 2                            # rhythmic variety
    strong = [e for e in _notes(ex) if float(e["beat"]) in (0.0, 2.0)]
    gt = [e for e in strong if _m(e) % 12 in {_deg(_chart_chord(BRIDGE, int(e["bar_index"]), float(e["beat"])), d) for d in "37"}]
    assert len(gt) / len(strong) >= 0.4                                                  # guide tones land on the strong beats
    assert len(set(_m(e) for e in _notes(ex))) >= 8                                      # a line, not two notes alternating


# -------------------------------------------------------------------------------------------------------- 4. revisions
def test_revising_the_guide_tone_exercise_keeps_it_an_exercise_with_undo_and_redo():
    s = _session()
    _, v1 = _ask(s, GT)
    # the first line is already as smooth as two guide tones per chord allow, so "smoother" gives the classic guide-tone LINE:
    # one guide tone per chord, held for the chord (the D7 on beat 3 of the last bar keeps its own note), with smaller moves
    r2, v2 = _ask(s, "Make the guide-tone line smoother.")
    assert v2["id"] != v1["id"] and "one third or seventh per chord" in r2.direct_answer + " ".join(r2.practice_steps or [])
    _on_degrees(v2, BRIDGE, "37")
    per_chord = [(int(e["bar_index"]), e["chord"]) for e in _notes(v2)]
    assert len(per_chord) == len(set(per_chord)) == 17                     # 15 one-chord bars + the split last bar
    assert {str(e["duration"]) for e in _notes(v2)} <= {"whole", "half"}
    assert all(t == 4 for t in _bar_totals(v2).values()) and len(_bar_totals(v2)) == 16
    assert sum(_intervals(v2)) / len(_intervals(v2)) < sum(_intervals(v1)) / len(_intervals(v1))
    assert max(_intervals(v2)) <= 2 or sum(1 for x in _intervals(v2) if x > 2) <= 2
    r3, v3 = _ask(s, "Now use roots and fifths instead.")
    assert v3["id"] != v2["id"] and v3["provenance"]["style"] == "chord_tone_exercise:root_fifth"
    _on_degrees(v3, BRIDGE, "R5")                    # EVERY note, not just the strong beats - it is still an exercise
    assert _rhythm(v3) == _rhythm(v2)                # the revision changes notes, not the rhythm it was given
    r4, v4 = _ask(s, "Make it smoother.")
    if v4["id"] != v3["id"]:
        _on_degrees(v4, BRIDGE, "R5")                # smoother keeps the NEW pattern's degrees
    _, back = _ask(s, "undo")
    assert back["id"] == (v3["id"] if v4["id"] != v3["id"] else v2["id"])
    _, fwd = _ask(s, "redo")
    assert fwd["id"] == v4["id"]


# ------------------------------------------------------------------------------------------------------ 5. lick label
def test_a_short_lick_says_its_real_bar_count():
    r, ex = _run("Give me a jazz lick over the bridge")
    bars = int(ex["bars"])
    assert 2 <= bars <= 4
    text = r.direct_answer + "\n" + "\n".join(r.practice_steps or [])
    assert f"{bars}-bar lick over Bridge" in text and "Core lick" not in text
    m = re.search(r"bars (\d+)–(\d+)", r.direct_answer)
    assert m and int(m.group(2)) - int(m.group(1)) + 1 == bars
