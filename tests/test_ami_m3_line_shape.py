"""AMI M3 (owner 2026-12-13): a generated line keeps its melodic shape when it is written for a transposing instrument.

Independent checks: intervals are recomputed from the stored spelled notes with ``music_theory``; the tenor's playable written range
(B-flat 3 up) and the I'll Remember April bridge chords are written here by hand.
"""

from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

from music_coach_ami import conversation_state as cs
from music_coach_ami.claude_client import AnthropicTransport
from music_coach_ami.musical_line_placement import place_line_by_intervals
from music_coach_ami.pipeline import run_coach_submit
from music_theory import midi_from_spelled_note

IRA = {
    "A": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
    "Bridge": ["Cm7", "F7", "Bbmaj7", "Bbmaj7", "Cm7", "F7", "Bbmaj7", "Bbmaj7", "Am7", "D7", "Gmaj7", "Gmaj7", "F#m7", "B7",
               "Emaj7", "Am7|D7"],
    "A2": ["Gmaj7"] * 4 + ["Gm7"] * 4 + ["Am7", "D7", "Bm7b5", "E7b9", "Am7", "D7", "Gmaj7", "Gmaj7"],
}
CTX = {"instrument": "Tenor Saxophone", "level": "Intermediate", "bpm": 160, "display_key": "G",
       "active_song": {"title": "I'll Remember April", "key": "G", "default_key": "G"}, "chart_sections": IRA,
       "chart_sections_key": "G"}
TENOR_LOW_WRITTEN = 58          # B-flat 3


@pytest.fixture(autouse=True)
def _no_live_api(monkeypatch):
    monkeypatch.setattr(AnthropicTransport, "complete", lambda self, **kw: (_ for _ in ()).throw(AssertionError("LIVE API CALL")))


def _session():
    return {"_suite_auth_user_id": "u1", "_suite_active_workspace_id": "w1", "practice_key": "G", "instrument": "Saxophone",
            "selected_transposing_instrument": "Tenor saxophone (Bb)", "level": "Intermediate"}


def _notes(ex, domain):
    rows = ex["provenance"][f"{domain}_events"]
    return [r for r in rows if r["spelled"] and not str(r["duration"]).startswith("rest")]


def _m(r):
    return int(midi_from_spelled_note(r["spelled"], octave=int(r["octave"])))


def _ev(name, octave, bar=0):
    return SimpleNamespace(spelled=name, octave=octave, duration="eighth", bar_index=bar)


def test_a_falling_scale_stays_a_falling_scale_when_written_for_tenor():
    line = [_ev(n, o) for n, o in (("G", 4), ("F#", 4), ("Eb", 4), ("D", 4), ("C", 4), ("Bb", 3), ("A", 3))]
    placed = place_line_by_intervals(line, steps=2, low=58, high=74)
    concert = [int(midi_from_spelled_note(e.spelled, octave=e.octave)) for e in line]
    written = [placed[i] for i in range(len(line))]
    assert [b - a for a, b in zip(written, written[1:])] == [b - a for a, b in zip(concert, concert[1:])]
    assert all(58 <= w <= 74 for w in written) and all((w - c) % 12 == 2 for w, c in zip(written, concert))


def test_a_line_wider_than_the_window_is_split_only_where_it_must_be():
    rising = [_ev(n, o, bar=b) for b, (n, o) in enumerate([("C", 4), ("E", 4), ("G", 4), ("C", 5), ("E", 5), ("G", 5), ("C", 6)])]
    placed = place_line_by_intervals(rising, steps=0, low=60, high=76)
    written = [placed[i] for i in range(len(rising))]
    concert = [int(midi_from_spelled_note(e.spelled, octave=e.octave)) for e in rising]
    assert all(60 <= w <= 76 for w in written)
    changed = sum(1 for j in range(len(written) - 1) if written[j + 1] - written[j] != concert[j + 1] - concert[j])
    assert 1 <= changed <= 2                                           # 24 semitones into a 16-semitone window: one or two folds


def test_the_bridge_improvisation_for_tenor_moves_mostly_by_step_and_never_zigzags_by_octaves():
    s = _session()
    run_coach_submit("Give me a lyrical improvisation over the bridge of I'll Remember April.", s, ami_ctx=json.loads(json.dumps(CTX)))
    ex = cs.current_version(s)["exercise"]
    written = [_m(r) for r in _notes(ex, "written")]
    concert = [_m(r) for r in _notes(ex, "concert")]
    iv = [abs(b - a) for a, b in zip(written, written[1:])]
    assert len(written) == len(concert) > 40
    assert min(written) >= TENOR_LOW_WRITTEN and max(written) <= TENOR_LOW_WRITTEN + 19      # B-flat 3 .. F 5: the tenor's home register
    assert sum(iv) / len(iv) < 3.0                                     # was 6.6 semitones (a tritone) on Dev 424bbe19
    assert sum(1 for x in iv if x >= 12) <= 2                          # was 18 octave-or-wider jumps
    assert sum(1 for x in iv if x <= 2) / len(iv) >= 0.7               # was 39 % steps
    assert all(w - c == 14 for w, c in zip(written, concert))          # tenor: written a major ninth above concert
