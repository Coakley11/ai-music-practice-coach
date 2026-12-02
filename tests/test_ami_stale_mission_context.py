"""A Mission the musician has left must not appear in AMI answers about another song.

Found 2026-11-30: ``context_reader`` copied ``improv_active_mission`` and ``ii_selected_chord`` straight from
session_state, where they stay after the musician leaves Missions. On Practice with Autumn Leaves loaded, "How do I
improvise better?" answered "... over Autumn Leaves · Mission: Blue Bossa guide tones mission". The exercise path
already guarded this with ``exercise_context.mission_authority``; the coach context now uses the same test.
"""

from __future__ import annotations

import pytest

from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_coach_ami.router import route_question

AUTUMN = {"instrument": "Saxophone", "level": "Intermediate", "bpm": 96, "active_song": {"title": "Autumn Leaves", "key": "Gm"},
          "chart_sections": {"A": ["Cm7", "F7", "Bbmaj7", "Ebmaj7"]}, "chart_sections_key": "Gm", "display_key": "Gm"}
LEFTOVER = {"improv_active_mission": "Blue Bossa guide tones mission", "ii_selected_chord": "Dm7b5"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _session(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Saxophone", "display_key": "Gm", **kw}


@pytest.mark.parametrize("page", ["practice", "backing", "karaoke"])
def test_a_left_mission_and_its_chord_are_not_in_the_coach_context(page):
    ctx = route_question("How do I improvise better?", _session(studio_page=page, **LEFTOVER), ami_ctx=dict(AUTUMN)).context
    assert ctx.active_mission == "" and ctx.current_chord == ""


def test_a_left_mission_is_not_named_in_the_answer():
    resp = run_coach_submit("How do I improvise better?", _session(studio_page="practice", **LEFTOVER), ami_ctx=dict(AUTUMN))[1]
    assert "Autumn Leaves" in resp.direct_answer
    assert "Blue Bossa guide tones mission" not in resp.direct_answer and "Dm7b5" not in resp.direct_answer


def test_an_engaged_mission_is_still_used():
    live = _session(studio_page="creative", improv_intelligence_tab="Missions",
                    improv_mission_example={"mission": "Blue Bossa guide tones mission"}, **LEFTOVER)
    ctx = route_question("How do I improvise better?", live, ami_ctx=dict(AUTUMN)).context
    assert ctx.active_mission == "Blue Bossa guide tones mission" and ctx.current_chord == "Dm7b5"


def test_the_improvisation_page_keeps_the_chord_the_musician_selected_there():
    ctx = route_question("How do I improvise better?", _session(studio_page="creative", ii_selected_chord="F7"), ami_ctx=dict(AUTUMN)).context
    assert ctx.current_chord == "F7" and ctx.active_mission == ""
