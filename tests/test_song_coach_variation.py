import io
import wave
from dataclasses import replace

import pytest

from practice_melody_model import MelodyEvent
from song_coach_variation import develop_reference
from song_coach_development import build_development
from song_coach_development_audio import form_demonstration, original_demonstration
from song_coach_idea import capture_idea, mission_constraints
from tests.test_song_coach_development import context


def varied(**kwargs):
    source = tuple(MelodyEvent(0, i * .5, .5, False, midi=60 + i * 2) for i in range(5))
    return develop_reference(source, **{"bars": 4, "beats": 4, "role": "develop", "level": "Advanced",
        "groove": "Jazz swing", "tempo": 100, "anchor": 60, "instrument": "Piano", "ordinal": 1, **kwargs})


def test_each_bar_does_something_to_the_idea_and_says_what():
    events, decisions = varied()
    attacks = [e for e in events if not e.is_rest]
    assert [e.beat for e in attacks[:5]] == [0, .5, 1, 1.5, 2]
    assert [e.midi for e in attacks[:5]] == [60, 62, 64, 66, 68]
    shapes = [tuple((e.beat, e.duration_beats, e.midi) for e in attacks if e.measure == bar) for bar in range(4)]
    assert len(set(shapes)) == 4
    assert all(word in decisions[0] for word in ("Bar 1 plays the idea", "bar 2", "bar 3", "bar 4"))
    for bar in range(4):
        assert sum(e.duration_beats for e in events if e.measure == bar) == 4


def test_ballad_and_wind_use_real_space_and_longer_notes():
    events, _ = varied(groove="Ballad", instrument="Tenor Sax")
    assert events[-1].is_rest and events[-1].duration_beats >= .5
    assert sum(e.duration_beats for e in events if e.is_rest) >= 1
    # Advanced ballad development may augment the opening; sophistication is
    # expressed through placement and longer gestures, not a fixed first value.
    sounding = [e for e in events if not e.is_rest]
    assert any(e.duration_beats >= 2 for e in sounding)
    assert len(sounding) < 4 * 5, "a ballad says more with fewer notes"


def test_periodic_mission_is_enforced_across_phrase_boundaries():
    idea = capture_idea("mission", {}, title="Rest", objective="Rest every 2 bars",
                        constraints=mission_constraints("Rest every 2 bars"))
    result = build_development(context(), start=1, end=16, level="Intermediate",
                              focus="Melodic Phrasing", groove="Jazz swing", idea=idea)
    for phrase in result.phrases:
        for e in phrase.events:
            if (phrase.start + e.measure) % 2 == 0 and e.beat + e.duration_beats > 3:
                assert e.is_rest


def test_connected_preview_has_exact_duration_and_all_chord_cues(monkeypatch):
    import song_coach_development_audio as engine
    # Force multiple chunks using real note synthesis, without expensive backing.
    monkeypatch.setattr(engine, "MAX_CLIP_SECONDS", 5)
    ctx = context({"Test": ["Em7", "A7", "Dmaj7", "Gmaj7"]*2})
    result = build_development(ctx, start=1, end=8, level="Intermediate",
                              focus="Melodic Phrasing", groove="Bossa nova")
    clip = form_demonstration(ctx, result, bpm=100, mode="Melody")
    with wave.open(io.BytesIO(clip.wav)) as wav:
        assert wav.getnframes() / wav.getframerate() == pytest.approx(19.2)
    assert clip.loop_seconds == pytest.approx(19.2)
    assert len(clip.events) == 8


def test_original_audition_keeps_original_pitch_and_does_not_mutate():
    raw = {"midi": [60], "rhythm_events": [{"on": 0, "dur": 1, "n": 0}]}
    idea = capture_idea("motif", raw, title="Original")
    before = idea.to_dict()
    audio = original_demonstration(idea, bpm=100)
    changed = capture_idea("motif", {**raw, "midi": [67]}, title="Other")
    assert audio != original_demonstration(changed, bpm=100)
    assert idea.to_dict() == before


def test_connected_backing_preserves_useful_refusal():
    ctx = context({"Test": ["Em7:2|A7:2", "Dmaj7"]*2})
    result = build_development(ctx, start=1, end=4, level="Beginner",
                              focus="Melodic Phrasing", groove="Ballad")
    with pytest.raises(ValueError, match="middle of the bar"):
        form_demonstration(ctx, result, bpm=100, mode="Melody and backing")
