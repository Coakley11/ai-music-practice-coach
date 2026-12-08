"""Stage C2 (AMI phase 2): exact passages (a ii-V-I) of a verified chart, the lick over them, and Backing looping just those bars."""

from __future__ import annotations

import re

import pytest

import ami_backing_exercise as abe
import backing_bar_range as bbr
from music_coach_ami import conversation_state as cs
from music_coach_ami import song_passages as sp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

# Recorda Me (concert A minor) - the catalog's own bar grid ("|" = two beats each).
HEAD = ["Am7", "Am7", "Am7", "Am7", "Cm7", "Cm7", "Cm7", "Cm7|F7", "Bbmaj7", "Bbm7|Eb7", "Abmaj7", "Abm7|Db7", "Gbmaj7", "Gm7|C7",
        "Fmaj7", "E7#9"]
RECORDA = {"Intro": ["Am7", "Bm7", "Am7", "Bm7", "Am7", "C7/G", "Fmaj7", "Bbmaj7", "Am7|G", "Am7"], "Head": HEAD, "Solo Form": HEAD,
           "Head Out": HEAD}
# A minor ii-V-i and a major ii-V-I a key away, whole bars.
BOSSA_LIKE = {"A": ["Cm7", "Cm7", "Fm7", "Fm7", "Dm7b5", "G7", "Cm7", "Cm7", "Ebm7", "Ab7", "Dbmaj7", "Dbmaj7", "Dm7b5", "G7", "Cm7", "Cm7"]}
RM_CTX = {"level": "Advanced", "bpm": 112, "display_key": "Am", "active_song": {"title": "Recorda Me", "key": "Am", "default_key": "Am"},
          "chart_sections": RECORDA, "chart_sections_key": "Am"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


# ------------------------------------------------------------------------------------------------------- finding passages
def test_recorda_head_has_exactly_its_four_ii_v_is_with_exact_beats():
    head = [p for p in sp.find_ii_v_i(RECORDA) if p.section == "Head"]
    assert [(p.first_bar, p.last_bar) for p in head] == [(8, 9), (10, 11), (12, 13), (14, 15)]
    first = head[0]
    assert [(x["chord"], x["bar"], x["beat"], x["beats"]) for x in first.progression] == [
        ("Cm7", 8, 0.0, 2.0), ("F7", 8, 2.0, 2.0), ("Bbmaj7", 9, 0.0, 4.0)]
    assert first.tokens == ["Cm7|F7", "Bbmaj7"]


def test_minor_and_major_progressions_and_whole_bars():
    found = sp.find_ii_v_i(BOSSA_LIKE)
    assert [(p.first_bar, p.last_bar, p.minor) for p in found] == [(5, 7, True), (9, 11, False), (13, 15, True)]
    assert found[1].progression[0]["chord"] == "Ebm7" and found[1].progression[2]["chord"] == "Dbmaj7"


def test_no_false_matches():
    assert sp.find_ii_v_i({"A": ["Dm7", "G7", "Am7", "Am7"]}) == []          # the "I" is minor 7: not a major ii-V-I
    assert sp.find_ii_v_i({"A": ["Dm7", "C7", "Fmaj7"]}) == []               # wrong root motion
    assert sp.find_ii_v_i({"A": ["C", "F", "G", "C"]}) == []


def test_choosing_an_occurrence():
    occ = sp.find_ii_v_i(RECORDA)
    assert sp.choose(occ, "over the ii-V-I in bar 12")[0].first_bar == 12
    assert sp.choose(occ, "over the second ii-V-I")[0].first_bar == 10
    assert sp.choose(occ, "over the last ii-V-I", section="Head")[0].first_bar == 14
    assert sp.choose(occ, "over the ii-V-I")[0].first_bar == 8


def test_chord_at_each_beat():
    assert [sp.chord_at(["Cm7|F7", "Bbmaj7"], 0, b) for b in (0, 1, 1.5, 2, 3.5)] == ["Cm7", "Cm7", "Cm7", "F7", "F7"]
    assert sp.chord_at(["C:3|G:1"], 0, 3) == "G"


# --------------------------------------------------------------------------------------------------------- the bar range
def test_range_applies_only_to_its_song_and_its_one_section():
    s: dict = {}
    bbr.begin(s, song_identity="catalog|recorda", section="Head", first_bar=8, last_bar=9)
    assert bbr.active(s, song_identity="catalog|recorda", selected_section_names=["Head"])
    assert bbr.active(s, song_identity="catalog|recorda", selected_section_names=["Head", "Solo Form"]) is None   # musician edited
    assert bbr.RANGE_KEY in s
    assert bbr.active(s, song_identity="catalog|blue", selected_section_names=["Head"]) is None                   # other song
    assert bbr.RANGE_KEY not in s


def test_slicing_and_signature():
    events = [{"chord": c, "section": "Head", "bar_in_section": i, "section_bars": 16} for i, c in enumerate(HEAD)]
    rng = {"section": "Head", "first_bar": 8, "last_bar": 9}
    assert [e["chord"] for e in bbr.slice_events(events, rng)] == ["Cm7|F7", "Bbmaj7"]
    assert bbr.scope_signature(["Head"], None) == ("Head",)                 # unchanged without a passage
    assert bbr.scope_signature(["Head"], rng) == ("Head", ("bars", 8, 9))
    assert bbr.label(rng) == "bars 8–9 of Head"


# ---------------------------------------------------------------------------------------------------- the lick and hand-off
def _alto(kind="Alto saxophone (Eb)"):
    return {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Saxophone", "selected_transposing_instrument": kind}


@pytest.mark.parametrize("kind", ["Alto saxophone (Eb)", "Tenor saxophone (Bb)"])
def test_the_lick_is_built_over_exactly_the_passage(kind):
    s = _alto(kind)
    r = run_coach_submit("Give me an advanced sixteenth-note bebop lick over the ii–V–I in this song", s,
                         ami_ctx={**RM_CTX, "instrument": "Saxophone"})[1]
    assert r.diagnostics.get("song_improv_exercise") is True, r.diagnostics.get("song_improv_exercise_failed")
    assert "Cm7 (bar 8, 2 beats) → F7 (bar 8 beat 3, 2 beats) → Bbmaj7 (bar 9, 4 beats)" in "\n".join(r.practice_steps)
    ex = cs.current_version(s)["exercise"]
    assert ex["bars"] == 2 and ex["provenance"]["passage"]["first_bar"] == 8 and ex["chords"] == ["Cm7", "F7", "Bbmaj7"]
    f7 = {5, 9, 0, 3}                                          # F A C Eb
    for e in ex["provenance"]["concert_events"]:
        if e["spelled"] and not str(e["duration"]).startswith("rest") and e["bar_index"] == 0 and float(e["beat"]) >= 2:
            assert e["chord"] == "F7"
            if float(e["beat"]) == int(float(e["beat"])):
                from music_coach_ami.scale_pattern_harmony import pc_of

                assert pc_of(e["spelled"]) in f7, e
    entries = abe.measure_sync_entries(ex["provenance"]["written_events"], section="Head", first_bar=8)
    assert [x["bar_in_section"] for x in entries] == [8, 9]


def test_handoff_sets_the_exact_bars_and_clearing_removes_them():
    s = _alto()
    run_coach_submit("Give me a lick over the ii-V-I in bar 12", s, ami_ctx={**RM_CTX, "instrument": "Saxophone"})
    ex = cs.current_version(s)["exercise"]
    abe.begin_handoff(s, exercise=ex, song_identity="catalog|recorda", tempo_bpm=112)
    assert s[bbr.RANGE_KEY]["first_bar"] == 12 and s[bbr.RANGE_KEY]["last_bar"] == 13 and s[abe.PENDING_KEY]["section"] == "Head"
    abe.clear(s)
    assert bbr.RANGE_KEY not in s


def test_a_section_exercise_clears_an_old_passage():
    s = _alto()
    s[bbr.RANGE_KEY] = {"song_identity": "x", "section": "Head", "first_bar": 8, "last_bar": 9}
    abe.begin_handoff(s, exercise={"id": "e", "provenance": {"section": "Head"}}, song_identity="x", tempo_bpm=96)
    assert bbr.RANGE_KEY not in s


@pytest.mark.parametrize("key", ["Am", "Dm", "Gm", "Cm", "Fm", "Bbm", "Ebm", "G#m", "C#m", "F#m", "Bm", "Em"])
def test_the_passage_lick_follows_key_cycling(key):
    s = _alto()
    run_coach_submit("Give me a lick over the ii-V-I in this song", s, ami_ctx={**RM_CTX, "instrument": "Saxophone"})
    ex = cs.current_version(s)["exercise"]
    view = abe.project(ex, key)
    from music_coach_ami.scale_engine import abc_pitch_classes

    base = abc_pitch_classes(abe.project(ex, "Am")["abc"])
    moved = abc_pitch_classes(view["abc"])
    assert len(base) == len(moved) and {(b - a) % 12 for a, b in zip(base, moved)} == {view["semitones"] % 12}


@pytest.mark.parametrize(("question", "passage"), [
    ("Give me an advanced sixteenth-note bebop lick over the ii–V–I in this song", True),
    ("Give me a lick over the ii-V-I in bar 12", True),
    ("Give me a bebop-style phrase through this ii–V–I.", False),       # the span Mission engine's own request
    ("Show me voice leading through this ii–V–I.", False),
    ("Give me a guide tone line over the ii-V-I", False),
])
def test_passages_and_the_span_engine_keep_their_own_requests(question, passage):
    s = _alto()
    r = run_coach_submit(question, s, ami_ctx={**RM_CTX, "instrument": "Saxophone"})[1]
    steps = "\n".join(r.practice_steps)
    assert ("**Passage:**" in steps) is passage, steps[:300]


def test_a_piano_lick_is_stored_in_the_clef_it_was_shown_in_and_cycles_keys():
    # The right-hand lick is shown in treble clef; re-rendering used the piano profile's default clef and refused to store it
    # (found at 390 px, 2026-12-02). The clef is now part of what is stored.
    s = {"_suite_auth_user_id": "u", "_suite_active_workspace_id": "w", "instrument": "Piano"}
    r = run_coach_submit("Give me an advanced sixteenth-note bebop lick over the ii–V–I in this song", s,
                         ami_ctx={**RM_CTX, "instrument": "Piano"})[1]
    assert r.diagnostics.get("song_improv_exercise") is True, r.diagnostics.get("song_improv_exercise_failed")
    ex = cs.current_version(s)["exercise"]
    assert ex["provenance"]["clef"] == "treble" and "clef=treble" in abe.project(ex, "Am")["abc"]
    for key in ("Bbm", "Ebm", "F#m"):
        assert "clef=treble" in abe.project(ex, key)["abc"]


def test_the_loop_badge_names_the_bars_only_while_the_passage_plays(monkeypatch):
    import songs.music_source as ms

    monkeypatch.setattr(ms, "resolve_active_song_identity", lambda session, **kw: session.get("_id", ""))
    s = {"_id": "catalog|recorda"}
    bbr.begin(s, song_identity="catalog|recorda", section="Head", first_bar=8, last_bar=9)
    say = lambda **kw: bbr.loop_summary(s, "Looping: Head ×4", loops=4, **kw)
    assert say(scope="Selected sections", selected_section_names=["Head"]) == "Looping: bars 8–9 of Head ×4"
    assert say(scope="Full song", selected_section_names=["Head"]) == "Looping: Head ×4"
    assert say(scope="Selected sections", selected_section_names=["Head", "Solo Form"]) == "Looping: Head ×4"
    s["_id"] = "catalog|blue"
    assert say(scope="Selected sections", selected_section_names=["Head"]) == "Looping: Head ×4"
    assert bbr.RANGE_KEY not in s                       # another song: the range is gone for good
