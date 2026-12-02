"""Warmup: a spelled-out exercise number targets that exercise, and "explain exercise N" is a read-only answer.

Found in browser-style QA on 2026-11-30: "Make exercise two harder" fell through to the WHOLE-plan "harder" (every
exercise rebuilt, level raised to Advanced) because only digits and ordinals were read as references, and
"Explain exercise two" / "What does exercise three develop?" were refused as unsupported changes.
"""

from __future__ import annotations

import pytest

from music_coach_ami import warmup_plan as wp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

CTX = {"instrument": "Alto Saxophone", "level": "Intermediate", "focus": "Technique", "bpm": 96}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


@pytest.fixture
def warm():
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1"}
    run_coach_submit("Give me a ten-minute saxophone warmup", s, ami_ctx=dict(CTX))
    return s


def _items(s):
    return [(i["uid"], i["abc"], i["bpm"], i["reps"]) for i in wp.current(s)["items"]]


@pytest.mark.parametrize("q, op, index", [
    ("Make exercise two harder", "item_faster", 2), ("Make exercise 2 harder", "item_faster", 2),
    ("Make exercise three easier", "item_slower", 3), ("Make exercise two slower", "item_slower", 2),
    ("Remove exercise two", "remove_item", 2), ("go to exercise two", "goto", 2), ("show exercise three", "goto", 3),
])
def test_number_words_are_exercise_references(q, op, index):
    rev = wp.parse_revision(q)
    assert rev["op"] == op
    assert rev.get("index", (rev.get("ref") or {}).get("index")) == index


@pytest.mark.parametrize("q", ["Add a two-note articulation exercise", "Make it harder", "Give me a ten-minute warmup"])
def test_number_words_do_not_invent_references(q):
    rev = wp.parse_revision(q) or {}
    assert "ref" not in rev and "index" not in rev


def test_keep_exercise_three_is_still_a_preservation_not_a_target():
    assert wp.parse_revision("Make exercise two slower but keep exercise three as it is") == {"op": "item_slower", "ref": {"index": 2}}


def test_changing_exercise_two_leaves_every_other_exercise_exactly_as_it_was(warm):
    before = _items(warm)
    level = wp.current(warm)["level"]
    resp = run_coach_submit("Make exercise two harder", warm, ami_ctx=dict(CTX))[1]
    after = _items(warm)
    assert not resp.diagnostics.get("warmup_failed")
    assert wp.current(warm)["level"] == level                    # not the whole plan
    assert [i for i, (a, b) in enumerate(zip(before, after)) if a != b] == [1]
    assert after[1][2] > before[1][2]                            # exercise 2 is faster


@pytest.mark.parametrize("q, index", [("Explain exercise two", 2), ("What does exercise three develop?", 3), ("Explain exercise 2", 2)])
def test_explaining_one_exercise_is_read_only_and_about_that_exercise(warm, q, index):
    before, hist = _items(warm), wp.history(warm)
    resp = run_coach_submit(q, warm, ami_ctx=dict(CTX))[1]
    title = wp.current(warm)["items"][index - 1]["title"]
    assert not resp.diagnostics.get("warmup_failed")
    assert f"Why these notes work — {title}" in resp.direct_answer
    assert _items(warm) == before and wp.history(warm)["versions"] == hist["versions"]


def test_explaining_a_missing_exercise_is_an_honest_refusal(warm):
    before = _items(warm)
    resp = run_coach_submit("Explain exercise 12", warm, ami_ctx=dict(CTX))[1]
    assert "there is no exercise 12" in resp.direct_answer and "unchanged" in resp.direct_answer
    assert _items(warm) == before
