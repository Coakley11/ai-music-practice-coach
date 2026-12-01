"""Two defects found in the 2026-12-01 real-browser round (desktop1).

1. "Give me an E major scale" on alto drew a Db-major staff (K:Db, the practical enharmonic) but the text said
   "written key C#". The label now names the key the staff uses, with the enharmonic in brackets.
2. "Start the exercise on the third" with a jazz lick cell on screen answered "There's no exercise from this
   conversation to change yet" - false. When a lick / scale / warmup IS stored, the reply now names it and says only
   that change is unavailable; with nothing stored the original reply stays.
"""

from __future__ import annotations

import re

import pytest

from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

ALTO = {"instrument": "Alto Saxophone", "level": "Intermediate", "bpm": 96}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _session():
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}


def test_the_written_key_label_matches_the_staff_key_signature():
    resp = run_coach_submit("Give me an E major scale", _session(), ami_ctx=dict(ALTO))[1]
    assert re.search(r"^K:Db ", resp.notation_abc, re.M)
    assert "written key Db (enharmonic C#)" in resp.direct_answer
    plain = run_coach_submit("Give me an A major scale", _session(), ami_ctx=dict(ALTO))[1]
    assert re.search(r"^K:F# ", plain.notation_abc, re.M) and "written key F#." in plain.direct_answer


def test_an_unsupported_change_names_the_exercise_on_screen_instead_of_denying_it():
    s = _session()
    run_coach_submit("Give me a four-note jazz lick", s, ami_ctx=dict(ALTO))
    resp = run_coach_submit("Start the exercise on the third", s, ami_ctx=dict(ALTO))[1]
    assert "no exercise from this conversation" not in resp.direct_answer
    assert "the exercise on screen" in resp.direct_answer and "4-note jazz cell" in resp.direct_answer
    assert resp.diagnostics.get("exercise_revision_failed")


def test_with_nothing_stored_the_original_reply_stays():
    resp = run_coach_submit("Start the exercise on the third", _session(), ami_ctx=dict(ALTO))[1]
    assert "There's no exercise from this conversation to change yet" in resp.direct_answer
