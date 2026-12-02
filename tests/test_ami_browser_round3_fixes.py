"""Defects found in the 2026-12-01 real-browser page tour (desktop4: Say / Piano, then Voice).

1. With a warmup open, NEW non-warmup requests were refused as impossible warmup changes ("I can't make that change to
   the warmup in this first version") - five times: composition, uploaded melody, recording, an interval exercise in
   the song's key, an arpeggio exercise over each chord.
2. Questions no handler answered went to the Command Center hand-off with no answer on the page; they now get an
   honest on-page answer: uploaded melody / recording (AMI cannot read them), composition (which chart is used),
   a Mission when none is open, the backing tempo (chart tempo; the player's setting is not visible), "what key am I
   singing in?".
"""

from __future__ import annotations

import pytest

from music_coach_ami import followup_suggestions as fu
from music_coach_ami import warmup_plan as wp
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

SAY = {"instrument": "Piano", "level": "Intermediate", "bpm": 92, "display_key": "Bb",
       "active_song": {"title": "Say", "key": "Bb", "default_key": "Bb"},
       "chart_sections": {"Verse": ["Bb", "Gm7", "Ebmaj7", "F"]}, "chart_sections_key": "Bb"}


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _s(**kw):
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Piano", "display_key": "Bb", **kw}


def _ask(s, q, ctx=SAY):
    return run_coach_submit(q, s, ami_ctx=dict(ctx))[1]


@pytest.fixture
def warm():
    s = _s()
    _ask(s, "Give me a ten-minute piano warmup")
    assert wp.is_active(s)
    return s


# ---- 1. a warmup no longer captures new, unrelated requests

@pytest.mark.parametrize("q", ["Give me an interval exercise in the song's key", "Give me an arpeggio exercise over each chord",
                               "Give me an exercise over the chords of my composition",
                               "Give me a practice exercise using my uploaded melody",
                               "Give me an exercise over the chords of this recording"])
def test_a_new_request_is_not_refused_as_a_warmup_change(warm, q):
    plan = wp.current(warm)
    resp = _ask(warm, q)
    assert resp is None or "change to the warmup" not in resp.direct_answer
    assert wp.current(warm) == plan                    # the warmup itself is untouched


def test_real_warmup_changes_and_new_warmups_still_go_to_the_warmup(warm):
    assert "Advanced" in _ask(warm, "Make it advanced").direct_answer
    assert "5-minute" in _ask(warm, "Give me a five-minute piano warmup").direct_answer


# ---- 2. honest on-page answers instead of the hand-off

@pytest.mark.parametrize("q, must", [
    ("Give me a practice exercise using my uploaded melody", "can't read uploaded melodies"),
    ("Give me an exercise over the chords of this recording", "can't listen to or analyze recordings"),
    ("Give me an exercise over the chords of my composition", "active song"),
])
def test_what_ami_cannot_see_is_said_and_the_chart_options_follow(q, must):
    s = _s()
    req, resp = run_coach_submit(q, s, ami_ctx=dict(SAY))
    assert resp is not None and must in resp.direct_answer and "**Say**" in resp.direct_answer
    chips = [c["text"] for c in fu.build_suggestions(q, resp, s, fu.song_context_from_request(req))]
    assert "Give me guide tones through the changes" in chips


def test_backing_tempo_question_is_answered_without_claiming_to_see_the_player():
    resp = _ask(_s(), "What tempo is the backing track?")
    assert resp is not None and "92 BPM" in resp.direct_answer and "can't see the Backing player" in resp.direct_answer


def test_a_mission_request_with_no_mission_open_says_so():
    resp = _ask(_s(studio_page="creative"), "Give me a motif for the current Mission")
    assert resp is not None and "no Mission open" in resp.direct_answer


def test_what_key_am_i_singing_in():
    resp = _ask(_s(instrument="Voice"), "What key am I singing in?", {**SAY, "instrument": "Voice"})
    assert resp is not None and "Practice Key: Bb major" in resp.direct_answer
