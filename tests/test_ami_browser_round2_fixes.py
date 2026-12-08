"""Defects found in the 2026-12-01 real-browser round (desktop2), each reproduced as the browser saw it.

1. Stale song plan: after Blue Bossa -> Autumn Leaves, "Give me an exercise for this song" was refused as a change to
   the Blue Bossa exercise; its chips also stayed on screen.
2. "Explain the Dorian mode" with a scale on screen was answered with the scale's note list.
3. "Adapt it to Blue Bossa" and "Explain the harmony" on a lick cell fell off the page (Command Center hand-off).
4. "Explain why these notes fit the chords" right after a song improvisation line said there was no exercise at all.
"""

from __future__ import annotations

import pytest

from music_coach_ami import followup_suggestions as fu
from music_coach_ami import warmup_plan as wp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

BB = {"instrument": "Alto Saxophone", "level": "Advanced", "bpm": 96, "display_key": "Cm",
      "active_song": {"title": "Blue Bossa", "key": "Cm", "default_key": "Cm"},
      "chart_sections": {"A": ["Cm7", "Fm7", "Dm7b5", "G7"]}, "chart_sections_key": "Cm"}
AL = {**BB, "display_key": "Gm", "active_song": {"title": "Autumn Leaves", "key": "Gm", "default_key": "Gm"},
      "chart_sections": {"A": ["Cm7", "F7", "Bbmaj7", "Ebmaj7"]}, "chart_sections_key": "Gm"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _s(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Saxophone", **kw}


def _ask(s, q, ctx):
    return run_coach_submit(q, s, ami_ctx=dict(ctx))[1]


# ---- 1. stale song plan

def _blue_bossa_exercise(s):
    resp = _ask(s, "Give me an advanced alto sax arpeggio permutation over Blue Bossa.", BB)
    assert "Blue Bossa" in resp.direct_answer and wp.is_active(s)
    return resp


def test_a_new_request_after_a_song_change_is_not_taken_as_a_change_to_the_old_song():
    s = _s(display_key="Cm")
    _blue_bossa_exercise(s)
    s["display_key"] = "Gm"
    resp = _ask(s, "Give me an exercise for this song", AL)
    assert resp is not None and "I can't make that change to the warmup" not in resp.direct_answer
    assert "Blue Bossa" not in resp.direct_answer


def test_a_change_request_after_a_song_change_is_refused_with_the_reason():
    s = _s(display_key="Cm")
    _blue_bossa_exercise(s)
    before = wp.current(s)
    resp = _ask(s, "Make it slower", AL)
    assert "built for **Blue Bossa**" in resp.direct_answer and "**Autumn Leaves**" in resp.direct_answer
    assert wp.current(s) == before                           # nothing changed


def test_the_same_song_still_revises_normally():
    s = _s(display_key="Cm")
    _blue_bossa_exercise(s)
    resp = _ask(s, "Make it slower", BB)
    assert "Updated jazz exercise 1 only" in resp.direct_answer


def test_song_plan_chips_are_withheld_after_the_song_changes():
    s = _s(display_key="Cm")
    resp = run_coach_submit("Give me an advanced alto sax arpeggio permutation over Blue Bossa.", s, ami_ctx=dict(BB))
    card = {"insight_id": "x"}
    fu.attach_to_insight(card, question="q", response=resp[1], session=s, ami_ctx=fu.song_context_from_request(resp[0]))
    assert fu.usable_suggestions(card, s)
    s["active_catalog_pick_key"] = "catalog::autumn-leaves"       # the musician picks another song
    assert fu.usable_suggestions(card, s) == []


# ---- 2. a theory question is not "explain this exercise"

def test_a_theory_question_is_not_answered_with_the_scale_on_screen():
    s = _s(instrument="Flute")
    ctx = {"instrument": "Flute", "level": "Intermediate", "bpm": 90}
    _ask(s, "Give me a G major scale", ctx)
    resp = _ask(s, "Explain the Dorian mode", ctx)
    assert resp is None or "These are the written notes" not in resp.direct_answer
    assert "These are the written notes" in _ask(s, "Explain this exercise", ctx).direct_answer


# ---- 3. lick cell: adapt-to-song and explain-the-harmony get an answer on the page

def _lick(s):
    _ask(s, "Give me a four-note jazz lick", {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96})


def test_adapting_a_lick_cell_to_a_song_is_answered_honestly():
    s = _s()
    _lick(s)
    plan = wp.current(s)
    resp = _ask(s, "Adapt it to Blue Bossa", {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96})
    assert resp is not None and "song harmony" in resp.direct_answer
    assert wp.current(s) == plan


def test_explain_the_harmony_of_a_lick_cell_is_a_read_only_answer():
    s = _s()
    _lick(s)
    plan, hist = wp.current(s), wp.history(s)
    resp = _ask(s, "Explain the harmony", {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96})
    assert resp is not None and "Read-only explanation" in resp.direct_answer
    assert wp.current(s) == plan and wp.history(s)["versions"] == hist["versions"]


# ---- 4. after an improvisation line, the reply tells the truth

def test_a_follow_up_on_an_improvisation_line_says_it_is_not_editable_rather_than_absent():
    s = _s(display_key="Cm")
    improv = _ask(s, "Give me an advanced improvisation exercise for Blue Bossa", BB)
    assert improv.notation_abc or improv.notation_abc_sections
    resp = _ask(s, "Explain why these notes fit the chords", BB)
    assert "no exercise from this conversation" not in resp.direct_answer
    # Stage B (2026-12-01): a verifiable line is now stored and explained note by note; one that can't be verified stays honest.
    stored = (improv.diagnostics or {}).get("song_improv_exercise")
    assert ("Why these notes fit" in resp.direct_answer) if stored else ("isn't stored as an editable exercise" in resp.direct_answer)


def test_with_nothing_shown_the_original_reply_stays():
    resp = _ask(_s(), "Explain why these notes fit the chords", BB)
    assert resp is None or "isn't stored as an editable exercise" not in resp.direct_answer


# ---- 5. "Give me an exercise for this song" is answered with what AMI can build for that song

def test_a_generic_song_exercise_request_gets_the_song_menu_with_executable_chips():
    s = _s(display_key="Gm")
    req, resp = run_coach_submit("Give me an exercise for this song", s, ami_ctx=dict(AL))
    assert resp is not None and resp.source_solver == "SongExerciseMenu" and "Autumn Leaves" in resp.direct_answer
    chips = [c["text"] for c in fu.build_suggestions("Give me an exercise for this song", resp, s, fu.song_context_from_request(req))]
    assert "Give me guide tones through the changes" in chips and any(" over " in c for c in chips)


def test_without_a_song_the_menu_stays_out_of_the_way():
    resp = run_coach_submit("Give me an exercise for this song", _s(), ami_ctx={"instrument": "Flute", "level": "Beginner"})[1]
    assert resp is None or resp.source_solver != "SongExerciseMenu"
