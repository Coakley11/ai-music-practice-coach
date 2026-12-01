"""Lick cells: a change the engine cannot make is never reported as "already stored".

Found 2026-11-30: "Make it more chromatic", "Add chromatic approaches", "Make it easier" and "Change the rhythm" on a
four-note jazz cell all answered "Those musical settings are already stored; no new version was needed" although
none of them had been applied - the engine has no transform for them. A request it understood and that is already
in place ("Use eighth notes" on an eighth-note cell) keeps that wording.
"""

from __future__ import annotations

import pytest

from music_coach_ami import warmup_plan as wp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

CTX = {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


@pytest.fixture
def lick():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    run_coach_submit("Give me a four-note jazz lick", s, ami_ctx=dict(CTX))
    return s


@pytest.mark.parametrize("q", ["Make it more chromatic", "Add chromatic approaches", "Make it easier", "Change the rhythm"])
def test_an_unavailable_change_is_said_plainly_and_changes_nothing(lick, q):
    plan, hist = wp.current(lick), wp.history(lick)
    resp = run_coach_submit(q, lick, ami_ctx=dict(CTX))[1]
    assert "already stored" not in resp.direct_answer
    assert "I can't make that change to this exact lick cell" in resp.direct_answer and "unchanged" in resp.direct_answer
    assert wp.current(lick) == plan and wp.history(lick)["versions"] == hist["versions"]


def test_a_setting_that_really_is_in_place_keeps_the_already_stored_answer(lick):
    resp = run_coach_submit("Use eighth notes", lick, ami_ctx=dict(CTX))[1]
    assert "already stored" in resp.direct_answer
