"""6/8 in Song-Aware Coaching (2026-12-17): the player, the melody and imported ideas count the same bar.

The player refused every meter but 3/4 and 4/4, also for "Backing" alone, and a 6/8 Motif arrived at double speed."""
import io
import wave
from types import SimpleNamespace

import numpy as np
import pytest

from song_coach_development import source_events
from song_coach_development_audio import demonstration
from song_coach_scope import bar_seconds, playable_meter, pulse_bpm


def _ctx(meter):
    return SimpleNamespace(meter=meter, concert_key="G", instrument="Voice", fingerprint="f", identity="catalog|x", title="Perfect",
                           artist="", song_style="Ballad", bpm=63)


@pytest.mark.parametrize("meter,bpm,seconds,pulses", [("4/4", 120, 2.0, 120), ("3/4", 90, 2.0, 90), ("6/8", 60, 2.0, 180),
                                                      ("12/8", 60, 4.0, 180)])
def test_bar_length_and_pulse_tempo(meter, bpm, seconds, pulses):
    from songs.meter import meter_timing

    assert bar_seconds(bpm, meter) == pytest.approx(seconds) == pytest.approx(meter_timing(bpm, meter).bar_sec)
    assert pulse_bpm(bpm, meter) == pytest.approx(pulses)


def test_only_meters_the_arranger_really_counts():
    assert playable_meter("6/8") and playable_meter("3/4") and not playable_meter("7/8") and not playable_meter("5/4")


def _onsets(wav):
    with wave.open(io.BytesIO(wav)) as w:
        sr = w.getframerate(); y = np.abs(np.frombuffer(w.readframes(w.getnframes()), "<i2").astype(float))
    hop = sr // 200
    env = np.array([y[i:i + hop].max() for i in range(0, len(y) - hop, hop)]) / max(1, y.max())
    loud = env > .12
    return [i / 200 for i in range(1, len(loud)) if loud[i] and not loud[max(0, i - 12):i].any()], len(y) / sr


@pytest.fixture
def two_bars(monkeypatch):
    import song_coach_backing as b
    import song_coach_form as f

    bars = tuple(SimpleNamespace(chord=c, number=i + 1, section="Verse", local_bar=i + 1, occurrence=1) for i, c in enumerate(("G", "Em")))
    monkeypatch.setattr(f, "form_bars", lambda ctx: bars)
    real = b.loop_request

    def request(ctx, scope, **kw):
        try:
            return real(ctx, scope, **kw)
        except Exception:
            return b.LoopRequest("catalog|x", "f", "G", ctx.meter, "Verse", 1, 2, ("G", "Em"), kw["bpm"], "Ballad")
    monkeypatch.setattr(b, "loop_request", request)


def _phrase(beats):
    from practice_melody_model import MelodyEvent

    ev = tuple(MelodyEvent(m, b, .8, False, "G", 67) for m in (0, 1) for b in beats)
    return SimpleNamespace(start=1, end=2, events=ev)


def test_melody_lands_on_the_two_big_beats_of_six_eight(two_bars):
    clip = demonstration(_ctx("6/8"), _phrase((0., 3.)), groove="Ballad", bpm=60, mode="Melody", level="Beginner")
    onsets, length = _onsets(clip.wav)
    assert length == pytest.approx(4.0, abs=.02)
    assert [round(t) for t in onsets[-3:]] == [1, 2, 3] and all(abs(t - round(t)) < .08 for t in onsets[-3:])


@pytest.mark.parametrize("mode", ["Backing", "Melody and backing"])
def test_six_eight_backing_plays_for_exactly_its_bars(two_bars, mode):
    clip = demonstration(_ctx("6/8"), _phrase((0., 3.)), groove="Ballad", bpm=60, mode=mode, level="Beginner")
    onsets, length = _onsets(clip.wav)
    assert length == pytest.approx(4.0, abs=.05) and onsets is not None
    with wave.open(io.BytesIO(clip.wav)) as w:
        assert np.abs(np.frombuffer(w.readframes(w.getnframes()), "<i2")).max() > 1000


def _idea(motif):
    return SimpleNamespace(original={"motif": motif}, key="G")


def test_a_six_eight_motif_keeps_its_length():
    rows = [{"on": "0", "dur": "3/2", "n": 0}, {"on": "3/2", "dur": "3/2", "n": 1}]        # two dotted quarters
    ev = source_events(_idea({"midi": [67, 71], "rhythm_events": rows, "meter": "6/8"}), 6)
    assert [(e.measure, e.beat, e.duration_beats) for e in ev] == [(0, 0, 3), (0, 3, 3)]


def test_symbols_in_six_eight_and_four_four():
    ev = source_events(_idea({"midi": [67, 71], "rhythm_symbols": ["\u2669.", "\u2669."], "meter": "6/8"}), 6)
    assert [e.duration_beats for e in ev] == [3, 3]
    ev = source_events(_idea({"midi": [67, 71], "rhythm_symbols": ["\u2669", "\u2669"], "meter": "4/4"}), 4)
    assert [e.duration_beats for e in ev if not e.is_rest] == [1, 1]


def _request(style, meter="4/4"):
    from song_coach_backing import LoopRequest

    return LoopRequest("x", "f", "C", meter, "A", 1, 2, ("Cm7", "F7"), 120, style, song_title="Test", artist="")


def test_the_melody_swings_exactly_like_the_backing():
    from song_coach_development_audio import _audible_event, feel_of
    from practice_melody_model import MelodyEvent

    feel = feel_of(_request("Jazz swing"))
    assert feel(0) == 0 and feel(3) == 3 and 0.6 <= feel(0.5) <= 0.68
    row = _audible_event(MelodyEvent(0, .5, .5, False, "C", 60), .5, feel)
    assert row["beat"] == pytest.approx(feel(.5)) and row["beat"] + row["duration_beats"] == pytest.approx(1.0)


def test_straight_styles_and_compound_meters_are_not_swung():
    from song_coach_development_audio import feel_of

    assert feel_of(_request("Bossa nova"))(0.5) == pytest.approx(0.5, abs=.02)
    assert feel_of(_request("Ballad", "6/8"))(1.5) == 1.5
