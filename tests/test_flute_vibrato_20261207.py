"""BE2 (user-approved 2026-12-07): the flute's recorded vibrato sustain, used selectively (backing_horns.choose_vibrato).

The selection tests skip while the flute pack has no vibrato zones (``tools/prepare_wind_packs.py flute`` adds them);
one test always runs: a pack without vibrato plays a "vibrato" note exactly as its plain sustain (nothing changes).
"""

from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest

import backing_horns as bh

FLUTE = pathlib.Path(__file__).resolve().parents[1] / "assets" / "instruments" / "flute" / "manifest.json"


def _flute_has_vibrato() -> bool:
    try:
        m = json.loads(FLUTE.read_text(encoding="utf-8"))
    except Exception:
        return False
    return bool((m.get("articulations") or {}).get("vibrato"))


needs_vibrato = pytest.mark.skipif(not _flute_has_vibrato(), reason="the flute pack has no vibrato zones yet")
BEAT = 0.75  # 80 BPM


@pytest.fixture
def horns_on(monkeypatch):
    monkeypatch.setenv("MUSIC_HORNS", "1")
    yield


def _pad(n=6, dur=3.0, velocity=0.6, gap=0.04, start=0.0):
    """A held line: ``n`` notes of ``dur`` seconds, tongued (one phrase)."""
    out, t = [], start
    for i in range(n):
        out.append(bh.HornNote(t, dur, 72 + (i % 3), velocity, "sustain"))
        t += dur + gap
    return out


def _marked(notes):
    return [i for i, n in enumerate(notes) if n.articulation == "vibrato"]


def test_a_pack_without_vibrato_plays_exactly_as_before(horns_on):
    if not bh.available("tenor"):
        pytest.skip("tenor pack not here")
    assert not bh.has_vibrato("tenor") and "vibrato" not in bh._pack("tenor")
    plain = [bh.HornNote(0.0, 1.6, 60, 0.6, "sustain"), bh.HornNote(1.8, 0.2, 62, 0.8, "staccato")]
    vib = [bh.HornNote(0.0, 1.6, 60, 0.6, "vibrato"), bh.HornNote(1.8, 0.2, 62, 0.8, "staccato")]
    a = bh.render_line(plain, 44100, seconds=2.5, seed="same", instrument="tenor")
    b = bh.render_line(vib, 44100, seconds=2.5, seed="same", instrument="tenor")
    assert np.array_equal(a, b)
    # And the rule never marks a note for a style or part it does not suit, pack or no pack.
    assert _marked(bh.choose_vibrato(_pad(), style="Funk groove", part="wind_pad", beat_sec=BEAT)) == []


@needs_vibrato
def test_the_flute_pack_has_a_vibrato_articulation(horns_on):
    assert bh.has_vibrato("flute")
    vib = bh._pack("flute")["vibrato"]
    keys = [z["key"] for z in vib.zones]
    low, high = bh.pack_range("flute")
    assert keys == sorted(set(keys)) and low <= keys[0] and keys[-1] <= high
    y = bh.render_line([bh.HornNote(0.0, 2.0, 74, 0.55, "vibrato")], 44100, seconds=2.6, seed="v", instrument="flute")
    assert y is not None and np.isfinite(y).all() and float(np.abs(y).max()) > 1e-4


@needs_vibrato
def test_short_notes_never_sing():
    short = [bh.HornNote(i * 0.5, 0.45, 74, 0.55, "sustain") for i in range(8)]  # under 1.2 beats / 0.8 s
    assert _marked(bh.choose_vibrato(short, style="Ballad", part="wind_pad", beat_sec=BEAT)) == []
    # Long enough in seconds but not in beats (a slow beat), and long in beats but not in seconds (a fast beat).
    assert _marked(bh.choose_vibrato(_pad(dur=1.0), style="Ballad", part="wind_pad", beat_sec=1.0)) == []
    assert _marked(bh.choose_vibrato(_pad(dur=0.7), style="Ballad", part="wind_pad", beat_sec=0.3)) == []
    # Staccato notes are never touched.
    stac = [bh.HornNote(i * 3.0, 2.5, 74, 0.55, "staccato") for i in range(4)]
    assert _marked(bh.choose_vibrato(stac, style="Ballad", part="wind_pad", beat_sec=BEAT)) == []


@needs_vibrato
@pytest.mark.parametrize("style", ["Funk groove", "Rock groove", "Funk"])
def test_funk_and_rock_never(style):
    for bpm_beat in (BEAT, 1.0):  # even slow
        assert _marked(bh.choose_vibrato(_pad(), style=style, part="wind_pad", beat_sec=bpm_beat)) == []


@needs_vibrato
@pytest.mark.parametrize("part", ["wind_fill", "riff", "wind_response", "stabs", "line", "answer"])
def test_fills_riffs_and_answers_never(part):
    assert _marked(bh.choose_vibrato(_pad(), style="Ballad", part=part, beat_sec=BEAT)) == []


@needs_vibrato
@pytest.mark.parametrize("style,part", [("Ballad", "wind_pad"), ("Bossa nova", "counter"), ("Jewish ballad", "moving_pad")])
def test_a_ballad_pads_long_notes_may_sing_but_not_all(style, part):
    notes = _pad(n=6, dur=3.0)
    marked = _marked(bh.choose_vibrato(notes, style=style, part=part, beat_sec=BEAT, seed=11))
    assert marked, "a ballad pad's long notes may sing"
    assert len(marked) <= int(len(notes) * bh.VIBRATO_SHARE) < len(notes)  # never every note
    # Loud notes stay straight.
    assert _marked(bh.choose_vibrato(_pad(velocity=0.9), style=style, part=part, beat_sec=BEAT)) == []


@needs_vibrato
def test_only_the_longer_notes_of_a_phrase():
    # One phrase: long and medium notes mixed; only notes at or above the phrase's median length may sing.
    durs = [3.0, 1.0, 3.2, 1.0, 2.8, 1.0, 3.1]
    notes, t = [], 0.0
    for d in durs:
        notes.append(bh.HornNote(t, d, 74, 0.55, "sustain"))
        t += d + 0.04
    out = bh.choose_vibrato(notes, style="Ballad", part="wind_pad", beat_sec=0.6, seed=3)
    median = sorted(durs)[len(durs) // 2]
    assert all(notes[i].dur_sec >= median for i in _marked(out))
    # A slow tune of another style may use it; the same tune fast may not.
    assert _marked(bh.choose_vibrato(_pad(), style="Jewish groove", part="wind_pad", beat_sec=0.8, seed=5))
    assert not _marked(bh.choose_vibrato(_pad(), style="Jewish groove", part="wind_pad", beat_sec=0.4, seed=5))


@needs_vibrato
def test_deterministic():
    notes = _pad(n=10, dur=2.5) + _pad(n=5, dur=2.0, start=40.0)
    a = bh.choose_vibrato(notes, style="Ballad", part="wind_pad", beat_sec=BEAT, seed="song-1")
    b = bh.choose_vibrato(notes, style="Ballad", part="wind_pad", beat_sec=BEAT, seed="song-1")
    assert a == b and [n.start_sec for n in a] == [n.start_sec for n in notes]
    assert [replace_art(n) for n in a] == [replace_art(n) for n in notes]  # only the articulation changes


def replace_art(n):
    from dataclasses import replace

    return replace(n, articulation=None)
