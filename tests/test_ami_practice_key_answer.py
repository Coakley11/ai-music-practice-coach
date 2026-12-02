""""What key am I practicing in?" gets an answer on the page, from the session's own Practice Key (read-only).

Before 2026-11-30 these questions fell through every solver to the Command Center hand-off, so the musician saw "Question
sent to Command Center" instead of an answer the coach context already held.
"""

from __future__ import annotations

import copy

import pytest

from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit
from music_coach_ami.practice_key_answer import is_key_question

BB = {"instrument": "Saxophone", "level": "Intermediate", "bpm": 96, "active_song": {"title": "Blue Bossa", "key": "Cm"},
      "chart_sections": {"A": ["Cm7", "Fm7", "Dm7b5", "G7"]}, "chart_sections_key": "Cm", "display_key": "Cm"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _session(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Saxophone", "display_key": "Cm", **kw}


@pytest.mark.parametrize("q", ["What key am I practicing in?", "what key am i playing in", "Which key am I in?", "What key is this song in?",
                               "What is my practice key?", "What's the practice key?", "What key should I read in?", "What key are we in right now?"])
def test_key_questions_are_recognised(q):
    assert is_key_question(q)


@pytest.mark.parametrize("q", ["What key should I practice Blue Bossa in?", "Give me a scale in the key I am practicing in",
                               "What keys are good for beginners?", "Transpose this to the key of D", "What is a key signature?"])
def test_other_key_talk_is_left_to_the_other_solvers(q):
    assert not is_key_question(q)


@pytest.mark.parametrize("sax, written", [("Alto saxophone (Eb)", "A minor"), ("Tenor saxophone (Bb)", "D minor")])
def test_answer_gives_concert_written_and_original_key(sax, written):
    s = _session(selected_transposing_instrument=sax)
    before = copy.deepcopy(s)
    resp = run_coach_submit("What key am I practicing in?", s, ami_ctx=dict(BB))[1]
    assert resp is not None and resp.source_solver == "PracticeKeyFacts"
    assert "Practice Key: C minor" in resp.direct_answer and f"**{written}** written" in resp.direct_answer
    assert "Blue Bossa" in resp.direct_answer and "original key" in resp.direct_answer
    musical = ("instrument", "display_key", "selected_transposing_instrument", "practice_key", "concert_practice_key", "level")
    assert {k: s.get(k) for k in musical} == {k: before.get(k) for k in musical}   # nothing musical is written


def test_a_concert_instrument_gets_no_written_key_line():
    resp = run_coach_submit("What key am I practicing in?", _session(instrument="Flute"), ami_ctx={**BB, "instrument": "Flute"})[1]
    assert "Practice Key: C minor" in resp.direct_answer and "written" not in resp.direct_answer
