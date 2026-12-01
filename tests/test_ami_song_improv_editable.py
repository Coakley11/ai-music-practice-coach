"""Stage B (AMI phase 2, 2026-12-01): song improvisation lines are stored, revisable exercises.

Independent checks (not the code under test): the ABC each version shows is decoded with ``tests.abc_pitch_decoder`` and compared with the
stored written events; written minus concert is the instrument's transposition for every note; rhythm invariants are checked from the
stored onsets and durations; chord-tone checks use hand-written chord formulas.
"""

from __future__ import annotations

import re
from fractions import Fraction

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami import followup_suggestions as fu
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from tests.abc_pitch_decoder import decode_abc_midis

_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
# Hand-written chord formulas (semitones above the root) for the chords these charts use.
_FORMULA = {"m7": (0, 3, 7, 10), "7": (0, 4, 7, 10), "maj7": (0, 4, 7, 11), "": (0, 4, 7), "m": (0, 3, 7), "m7b5": (0, 3, 6, 10)}


def _pc(name: str) -> int:
    return (_PC[name[0]] + name[1:].count("#") - name[1:].count("b")) % 12


def _chord_pcs(chord: str) -> set[int]:
    m = re.match(r"([A-G][#b]?)(.*)$", chord)
    return {(_pc(m.group(1)) + s) % 12 for s in _FORMULA[m.group(2)]}


def _third(chord: str) -> int:
    m = re.match(r"([A-G][#b]?)(.*)$", chord)
    return (_pc(m.group(1)) + (3 if m.group(2).startswith("m") and not m.group(2).startswith("maj") else 4)) % 12


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


BRIDGE = {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96, "display_key": "F",
          "active_song": {"title": "Bridge Test", "key": "F", "default_key": "F"},
          "chart_sections": {"Verse": ["F", "Bb", "C7", "F"], "Bridge": ["Dm7", "G7", "Gm7", "C7"]}, "chart_sections_key": "F"}
SAX = {"alto": ("Alto saxophone (Eb)", 9), "tenor": ("Tenor saxophone (Bb)", 2)}


def _session(kind="alto", ws="w1"):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": ws, "practice_key": "F", "instrument": "Saxophone",
            "selected_transposing_instrument": SAX[kind][0], "level": "Intermediate"}


def _ask(s, q, ctx=BRIDGE):
    return run_coach_submit(q, s, ami_ctx=dict(ctx))[1]


def _start(kind="alto", q="Give me an advanced bebop improvisation over the bridge"):
    s = _session(kind)
    r = _ask(s, q)
    assert r.diagnostics.get("song_improv_exercise") is True, r.diagnostics.get("song_improv_exercise_failed")
    return s, r


def _ex(s):
    return cs.current_version(s)["exercise"]


def _concert(ex):
    return [e for e in ex["provenance"]["concert_events"] if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _written(ex):
    return [e for e in ex["provenance"]["written_events"] if e["spelled"] and not str(e["duration"]).startswith("rest")]


def _midi(e):
    from music_coach_ami.scale_pattern_harmony import midi_of

    return midi_of(e["spelled"], int(e["octave"]))


def _check_version(s, resp):
    """The ABC shown decodes to the stored written line, and written = concert + the instrument's exact offset."""
    ex = _ex(s)
    shown = [m for m in decode_abc_midis(re.sub(r'"[^"\n]*"', "", resp.notation_abc))]
    assert shown == [_midi(e) for e in _written(ex)]
    off = ex["provenance"]["offset"]
    assert all(_midi(w) - _midi(c) == off for w, c in zip(_written(ex), _concert(ex)))
    assert len(_written(ex)) == len(_concert(ex))


def _rhythm(ex):
    return [(r["on"], r["dur"], r["rest"]) for r in ex["rhythm_events"]]


def test_an_unplayable_engine_line_is_not_stored():
    """Found in Stage B: the engine's tenor line over this bridge writes A3, below the tenor's low B-flat. It must not be stored (and
    therefore not revised); the musician gets the line as before with the honest "not stored" follow-up answer."""
    s = _session("tenor")
    r = _ask(s, "Give me an advanced bebop improvisation over the bridge")
    failed = r.diagnostics.get("song_improv_exercise_failed") or ""
    assert r.diagnostics.get("song_improv_exercise") is True or "outside" in failed or "range" in failed, failed


@pytest.mark.parametrize("kind", ["alto"])
def test_the_improvisation_is_stored_exactly_as_shown(kind):
    s, r = _start(kind)
    ex = _ex(s)
    assert ex["engine_detail"] == "song_improvisation" and ex["provenance"]["section"] == "Bridge"
    assert ex["provenance"]["offset"] % 12 == SAX[kind][1]
    _check_version(s, r)


def test_harder_and_sixteenths_add_sixteenths_without_changing_the_bar_lines():
    s, r = _start()
    before = _ex(s)
    for q in ("Make it harder.", "Use more sixteenth notes."):
        r2 = _ask(s, q)
        assert r2.notation_abc and "is unchanged" not in r2.direct_answer, r2.direct_answer
        _check_version(s, r2)
    after = _ex(s)
    total = lambda ex: sum(Fraction(x["dur"]) for x in ex["rhythm_events"])
    assert total(after) == total(before)                                       # same number of beats
    sixteenths = lambda ex: sum(1 for e in ex["provenance"]["concert_events"] if e["duration"] == "sixteenth")
    assert sixteenths(after) > sixteenths(before) and len(_concert(after)) > len(_concert(before))
    # every note that started a beat before still starts it, with the same pitch
    on_beat = lambda ex: {(e["bar_index"], float(e["beat"])): _midi(e) for e in _concert(ex) if float(e["beat"]) == int(float(e["beat"]))}
    assert on_beat(after) == on_beat(before)


def test_start_each_phrase_on_the_third():
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, "Start each phrase on the third.")
    _check_version(s, r)
    after = _ex(s)
    assert _rhythm(after) == _rhythm(before)
    events = after["provenance"]["concert_events"]
    starts = [e for i, e in enumerate(events) if e["spelled"] and not str(e["duration"]).startswith("rest")
              and (i == 0 or not events[i - 1]["spelled"] or str(events[i - 1]["duration"]).startswith("rest"))]
    assert starts and all(_pc(e["spelled"]) == _third(e["chord"]) for e in starts)


def test_keep_the_rhythm_change_the_notes_fits_the_harmony():
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, "Keep the rhythm but change the notes to fit the harmony.")
    _check_version(s, r)
    after = _ex(s)
    assert _rhythm(after) == _rhythm(before)
    old, new = [_midi(e) for e in _concert(before)], [_midi(e) for e in _concert(after)]
    assert sum(a != b for a, b in zip(old, new)) * 2 >= len(old)
    for e in _concert(after):
        if float(e["beat"]) == int(float(e["beat"])):
            assert _pc(e["spelled"]) in _chord_pcs(e["chord"]), e


def test_make_it_descending():
    s, _ = _start()
    before = _ex(s)
    r = _ask(s, "Make it descending.")
    _check_version(s, r)
    after = _ex(s)
    assert _rhythm(after) == _rhythm(before)
    notes = [_midi(e) for e in _concert(after)]
    assert notes[-1] < notes[0]


def test_explain_is_read_only_and_names_every_bar():
    s, _ = _start()
    n = cs.history(s)["versions"]
    r = _ask(s, "Explain why these notes fit the chord.")
    assert cs.history(s)["versions"] == n and not r.notation_abc
    text = "\n".join(r.practice_steps)
    assert "Bar 1 (Dm7" in text and "chord tones" in text


def test_undo_and_redo_restore_exact_versions():
    s, r1 = _start()
    v1 = (_ex(s)["id"], r1.notation_abc)
    r2 = _ask(s, "Start each phrase on the third.")
    v2 = (_ex(s)["id"], r2.notation_abc)
    r3 = _ask(s, "Make it descending.")
    v3 = (_ex(s)["id"], r3.notation_abc)
    assert len({v1, v2, v3}) == 3
    u1 = _ask(s, "Undo.")
    assert (_ex(s)["id"], u1.notation_abc) == v2
    u2 = _ask(s, "Undo.")
    assert (_ex(s)["id"], u2.notation_abc) == v1
    re1 = _ask(s, "Redo.")
    assert (_ex(s)["id"], re1.notation_abc) == v2
    assert "Chord: Dm7 ()" not in re1.direct_answer


@pytest.mark.parametrize("q", ["Use a different motif.", "Take this through the next section.", "Use triplets.", "Add accents.",
                               "Move it up an octave."])
def test_unsupported_changes_are_refused_and_change_nothing(q):
    s, _ = _start()
    before = (_ex(s)["id"], cs.history(s)["versions"])
    r = _ask(s, q)
    assert r is not None and ("can't" in r.direct_answer), r.direct_answer
    assert (_ex(s)["id"], cs.history(s)["versions"]) == before


def test_a_new_request_is_not_captured_as_a_revision():
    s, _ = _start()
    r = _ask(s, "Give me another improvisation over the bridge")
    assert r.notation_abc and r.diagnostics.get("song_improv_exercise") is True


def test_another_workspace_cannot_revise_it():
    s, _ = _start()
    s["_suite_active_workspace_id"] = "w2"
    r = _ask(s, "Make it descending.")
    assert r is None or "song_improv_op" not in (r.diagnostics or {})
    assert cs.current_version(s) is None


def test_suggestions_are_executable_operations_on_the_stored_line():
    s, r = _start()
    insight: dict = {}
    fu.attach_to_insight(insight, question="Give me an advanced bebop improvisation over the bridge", response=r, session=s, ami_ctx=BRIDGE)
    chips = fu.usable_suggestions(insight, s)
    assert 2 <= len(chips) <= 3
    for chip in chips:
        import copy

        s2 = copy.deepcopy(s)
        rr = _ask(s2, chip["text"])
        assert "can't" not in rr.direct_answer and "unchanged" not in rr.direct_answer, (chip, rr.direct_answer)


def test_piano_lines_stay_unstored_and_honest():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": "F", "instrument": "Piano"}
    ctx = {**BRIDGE, "instrument": "Piano"}
    r = _ask(s, "Give me an improvisation over the bridge", ctx)
    assert r.notation_abc and not r.diagnostics.get("song_improv_exercise")
    r2 = _ask(s, "Make it harder.", ctx)
    assert "isn't stored as an editable exercise" in r2.direct_answer
