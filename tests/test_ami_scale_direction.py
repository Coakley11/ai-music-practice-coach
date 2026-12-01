"""AMI single scales / arpeggios: "ascending and descending" means up AND down.

Found 2026-11-30: the builder already supported an "up and down" direction, but neither the request nor the revision
parser ever chose it, so "Make it ascending and descending" (which contains "descending") produced a DESCENDING-only
scale with no notice.
"""

from __future__ import annotations

import pytest

from music_coach_ami import flexible_single as fs
from music_coach_ami import warmup_plan as wp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

CTX = {"instrument": "Flute", "level": "Intermediate", "bpm": 90}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


@pytest.mark.parametrize("q, direction", [
    ("make it ascending and descending", "up and down"), ("give me a c major scale up and down", "up and down"),
    ("go up and back down", "up and down"), ("make it descending", "descending"), ("make it ascending", "ascending"),
    ("make it slower", ""),
])
def test_direction_words(q, direction):
    assert fs._direction_in(q) == direction


def _notes(session):
    return wp.current(session)["items"][0]["written_midi"]


def test_up_and_down_goes_up_then_back_down_through_the_same_notes():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    run_coach_submit("Give me a G major scale", s, ami_ctx=dict(CTX))
    up = _notes(s)
    resp = run_coach_submit("Make it ascending and descending", s, ami_ctx=dict(CTX))[1]
    assert "(up and down)" in resp.direct_answer
    assert _notes(s) == up + up[-2::-1]
    run_coach_submit("Make it descending", s, ami_ctx=dict(CTX))
    assert _notes(s) == up[::-1]


def test_an_arpeggio_request_can_ask_for_both_directions_at_once():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    run_coach_submit("Give me an A minor arpeggio ascending and descending", s, ami_ctx=dict(CTX))
    assert _notes(s) == [69, 72, 76, 81, 76, 72, 69]
