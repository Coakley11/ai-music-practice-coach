"""AMI M3 (owner 2026-12-13): tempo commands on Backing go to Backing's own tempo helper; AMI keeps no tempo state.

Backing's helper (request_ami_backing_bpm) is not written yet - its agreed interface is stood in for here by a fake that records
calls. Checks: which sentences reach the band, with which request; the exercise's notes and rhythm never change for a tempo change;
its tempo marking follows the applied BPM; wording that names the material, density wording, and anything off Backing never call
the helper; Backing's state words (applied / preparing / restart, stopped = next Play) are reported, not embellished.
"""

from __future__ import annotations

import copy
import json

import pytest

import ami_backing_exercise as abe
from music_coach_ami import backing_tempo_request as btr
from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

IRA = {"A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"], "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7", "Emaj7",
                  "Am7|D7"]}
TITLE = "I'll Remember April"
CTX = {"instrument": "Tenor Saxophone", "level": "Intermediate", "bpm": 160, "display_key": "G",
       "active_song": {"title": TITLE, "key": "G", "default_key": "G"}, "chart_sections": IRA, "chart_sections_key": "G"}


class FakeBacking:
    def __init__(self, state="preparing", bpm=160, default=160):
        self.calls, self.state, self.bpm, self.default = [], state, bpm, default

    def __call__(self, session, request, *, reason):
        self.calls.append((dict(request), reason))
        prev = self.bpm
        if "bpm" in request:
            new = request["bpm"]
        elif "delta" in request:
            new = prev + request["delta"]
        elif "factor" in request:
            new = round(prev * request["factor"])
        else:
            new = self.default
        clamped = not 20 <= new <= 240
        self.bpm = max(20, min(240, new))
        msg = "It plays at that tempo on the next Play." if self.state == "applied_stopped" else ""
        return {"applied_bpm": self.bpm, "previous_bpm": prev, "clamped": clamped,
                "state": "applied" if self.state == "applied_stopped" else self.state, "message": msg}


@pytest.fixture(autouse=True)
def _env(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))
    monkeypatch.setattr(abe, "_active_song_title", lambda session: TITLE)


def _start(on_backing=True):
    s = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "instrument": "Saxophone", "practice_key": "G",
         "selected_transposing_instrument": "Tenor saxophone (Bb)", "level": "Intermediate", "studio_page": "practice",
         "backing_track_bpm": 160}
    run_coach_submit("Give me an improvisation over the bridge of I'll Remember April", s, ami_ctx=json.loads(json.dumps(CTX)))
    if on_backing:
        abe.begin_handoff(s, exercise=cs.current_version(s)["exercise"], song_identity="catalog:ira", tempo_bpm=160)
        abe.consume(s, current_song_identity="catalog:ira")
        s["studio_page"] = "backing"
    return s


def _ask(s, q):
    return run_coach_submit(q, s, ami_ctx=json.loads(json.dumps(CTX)))[1]


def _notes(s):
    ex = cs.current_version(s)["exercise"]
    return [(e["bar_index"], e["beat"], e["duration"], e["spelled"], e["octave"]) for e in ex["provenance"]["concert_events"]]


@pytest.mark.parametrize("q, want", [("Slow it down.", {"delta": -10}), ("Make it faster.", {"delta": 10}),
                                        ("Set it to 120 BPM.", {"bpm": 120}), ("Slow the band down by 10 BPM.", {"delta": -10})])
def test_band_tempo_commands_on_backing_go_to_backings_helper(monkeypatch, q, want):
    fake = FakeBacking()
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    s = _start()
    before = _notes(s)
    r = _ask(s, q)
    assert fake.calls == [(want, "ami_tempo_command")], (q, fake.calls)
    assert r.direct_answer.startswith("**Band tempo 160 →"), r.direct_answer[:120]
    assert "being prepared" in r.direct_answer                                # Backing's own state, not "seamless"
    assert _notes(s) == before                                                # a tempo change never changes notes or rhythm
    assert cs.current_version(s)["tempo_bpm"] == fake.bpm                     # the marking follows the band
    assert s["backing_track_bpm"] == 160                                      # AMI wrote no Backing state itself


@pytest.mark.parametrize("q, want", [("Play it at half speed.", {"factor": 0.5}), ("Back to the original tempo.", {"default": True})])
def test_half_speed_and_original_tempo_are_backings_maths(monkeypatch, q, want):
    fake = FakeBacking(bpm=150, default=160)
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    assert btr.parse(q) == {"target": "band", "request": want}


def test_a_stopped_band_is_not_described_as_playing(monkeypatch):
    fake = FakeBacking(state="applied_stopped")
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    s = _start()
    r = _ask(s, "Set it to 120 BPM.")
    assert "next Play" in r.direct_answer and "applied" in r.direct_answer


def test_key_cycling_restart_is_said_and_the_marking_still_follows(monkeypatch):
    fake = FakeBacking(state="restart")
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    s = _start()
    r = _ask(s, "Slow it down.")
    assert "restarts the current key" in r.direct_answer and cs.current_version(s)["tempo_bpm"] == 150


@pytest.mark.parametrize("q", ["Slow the lick down.", "Make the exercise slower."])
def test_naming_the_material_changes_only_the_exercise_marking(monkeypatch, q):
    fake = FakeBacking()
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    assert btr.parse(q)["target"] == "material"
    s = _start()
    _ask(s, q)
    assert fake.calls == []


@pytest.mark.parametrize("q", ["Make the solo rhythmically busier.", "Add a sixteenth-note run.", "Make the notes easier."])
def test_density_is_never_tempo(q):
    assert btr.parse(q) is None


def test_off_backing_nothing_calls_backing(monkeypatch):
    fake = FakeBacking()
    monkeypatch.setattr(btr, "backing_helper", lambda: fake)
    s = _start(on_backing=False)
    r = _ask(s, "Slow it down.")
    assert fake.calls == [] and r.direct_answer.startswith("**Slower:")


def test_without_backings_helper_the_answer_says_to_use_backings_bpm_control(monkeypatch):
    monkeypatch.setattr(btr, "backing_helper", lambda: None)
    s = _start()
    r = _ask(s, "Slow it down.")
    assert r.direct_answer.startswith("**Slower:") and any("Backing's BPM control" in x for x in r.practice_steps)


def test_on_backing_a_tempo_command_means_the_exercise_shown_not_a_newer_request(monkeypatch):
    """Cloud browser run 12-13: after a new request for the A section, "Slow it down" on Backing re-marked the A-section exercise
    while Backing kept showing the bridge one."""
    monkeypatch.setattr(btr, "backing_helper", lambda: None)
    s = _start()
    shown = s[abe.ACTIVE_KEY]["exercise"]["id"]
    run_coach_submit("Give me an improvisation over the A section", s, ami_ctx=json.loads(json.dumps(CTX)))
    assert cs.current_version(s)["exercise"]["id"] != shown
    _ask(s, "Slow it down.")
    assert cs.current_version(s)["exercise"]["id"] == shown and cs.current_version(s)["tempo_bpm"] < 160


def test_backing_redraws_the_exercise_with_the_new_tempo_marking(monkeypatch):
    """Cloud browser run 12-13: after "Slow it down", Backing kept drawing the exercise with Q:160 (same exercise id, new marking)."""
    monkeypatch.setattr(btr, "backing_helper", lambda: None)
    s = _start()
    _ask(s, "Slow it down.")
    active = abe.consume(s, current_song_identity="catalog:ira")
    shown = abe.follow_current_version(s, active) or active
    assert int(shown["exercise"]["tempo_bpm"]) == int(cs.current_version(s)["tempo_bpm"]) < 160
    assert shown["exercise"]["provenance"]["concert_events"] == cs.current_version(s)["exercise"]["provenance"]["concert_events"]
