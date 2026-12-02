"""AMI scale / arpeggio octave window (2026-11-30).

The default "middle" register is a 19-semitone slice of the level window, so a complete octave fitted only 7 of the 12
tonics: "Give me a D major scale" on an Intermediate alto (written B) and "F major" on an Intermediate flute were
refused although both lie well inside the player's level window. The fix lets the default middle register use the
level window itself - never wider - and picks the octave whose centre is nearest its middle.
"""

from __future__ import annotations

import pytest

from music_coach_ami import flexible_single as fs
from music_coach_ami import warmup_engine as we
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.pipeline import run_coach_submit

KEYS = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _spec(inst, key, family="scale", quality="major", level="Intermediate", register="middle"):
    return {"single": True, "instrument": inst, "concert_key": key, "family": family, "quality": quality, "level": level,
            "register": register, "direction": "ascending", "buster": False, "count": 3, "reps": 1, "bpm": 72, "articulation": "", "rhythm": ""}



@pytest.mark.parametrize("inst", ["alto", "tenor", "soprano", "baritone", "flute", "clarinet", "trumpet", "piano"])
@pytest.mark.parametrize("level", ["Intermediate", "Advanced"])
def test_every_key_builds_inside_the_level_window(inst, level):
    for family in ("scale", "arpeggio"):
        for quality in ("major", "minor"):
            for k in KEYS:
                key = k + ("m" if quality == "minor" else "")
                built = fs.build(_spec(inst, key, family, quality, level))
                player = we.make_player(inst, key)
                lo, hi = player.window(level)
                notes = list(built["items"][0]["written_midi"])
                assert notes, (inst, level, family, key)
                assert all(lo <= m <= hi and player.play_low <= m <= player.play_high for m in notes), (inst, level, family, key, notes)
                assert max(notes) - min(notes) == 12, (inst, level, family, key, notes)
                assert notes == sorted(notes) and len(set(notes)) == len(notes), (inst, level, family, key, notes)


@pytest.mark.parametrize("inst, key, expected", [
    ("alto", "D", (71, 83)),     # written B4-B5 (was refused)
    ("alto", "F", (62, 74)),     # written D4-D5 (was refused)
    ("flute", "F", (65, 77)),    # F4-F5 (was refused)
    ("flute", "D", (74, 86)),    # D5-D6, centre nearest the middle of G4..G6 (was refused)
    ("trumpet", "Eb", (65, 77)), # written F4-F5 (was refused)
    ("alto", "C", (69, 81)),     # written A4-A5: already fitted the middle slice - unchanged
])
def test_the_octave_chosen_is_the_one_nearest_the_middle(inst, key, expected):
    notes = list(fs.build(_spec(inst, key))["items"][0]["written_midi"])
    assert (min(notes), max(notes)) == expected


def test_beginner_policy_and_explicit_registers_are_unchanged():
    # A Beginner keeps its narrow comfort window: no octave of F fits a Beginner flute, so it is still refused.
    with pytest.raises(we.WarmupUnavailable, match="complete octave does not fit"):
        fs.build(_spec("flute", "F", level="Beginner"))
    # Explicit low/high registers keep their own windows.
    with pytest.raises(we.WarmupUnavailable):
        fs.build(_spec("flute", "F", level="Beginner", register="high"))


@pytest.mark.parametrize("q", ["Give me a D major scale", "Give me an E major scale", "Give me an F major scale", "Give me an Eb major arpeggio"])
def test_the_musicians_request_now_gets_a_scale(q):
    ctx = {"instrument": "Alto Saxophone", "level": "Intermediate", "focus": "Technique", "bpm": 96}
    session = {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w", "practice_key": "C"}
    resp = run_coach_submit(q, session, ami_ctx=ctx)[1]
    assert resp is not None and resp.notation_abc and not resp.diagnostics.get("single_exercise_failed"), resp.direct_answer


@pytest.mark.parametrize("inst, key, spelled", [
    ("flute", "Ebm", ["Eb5", "F5", "Gb5", "Ab5", "Bb5", "Cb6", "Db6", "Eb6"]),  # Cb6 = MIDI 83, not Cb5 = 71
    ("piano", "Ebm", None),
    ("flute", "Gb", None),     # Gb major: Cb in the scale
])
def test_cb_and_b_sharp_keep_their_octave(inst, key, spelled):
    """The octave number follows the letter. Spelling must never drop a Cb an octave below the line."""
    built = fs.build(_spec(inst, key, quality="minor" if key.endswith("m") else "major"))
    row = built["items"][0]
    notes = list(row["written_midi"])
    assert notes == sorted(notes) and max(notes) - min(notes) == 12, notes
    if spelled:
        assert row["written_notes"] == spelled
