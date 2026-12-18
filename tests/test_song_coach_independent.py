"""Independent continuation preserves the opening and the real harmonic timeline."""
import json
from dataclasses import replace

import pytest

from tests.test_song_coach_development import build, context
from song_coach_development import Development, check_saved_development, independent_continuation
from song_coach_development_notation import development_abc


@pytest.mark.parametrize("level,opening,end", [("Beginner",4,8), ("Intermediate",8,16), ("Advanced",16,32)])
def test_independent_continuation_keeps_written_music_and_survives_save(level, opening, end):
    ctx = context(order=["A","B","A","B"])
    first = build(ctx, level=level, end=opening)
    result = independent_continuation(ctx, first, end=end)
    assert result.phrases[:-1] == first.phrases
    assert result.start == first.start and result.end == end
    assert result.signature == first.signature
    assert all(e.is_rest and e.midi is None for e in result.phrases[-1].events)
    restored = Development.from_dict(json.loads(json.dumps(result.to_dict())))
    check_saved_development(restored, ctx, None)
    abc = development_abc([e.to_dict() for e in restored.phrases[-1].events],
        [e.chord for e in restored.phrases[-1].events], key="Bm", meter="4/4",
        bpm=100, title="Your continuation", clef="treble")
    assert '"' + restored.phrases[-1].events[0].chord + '"z8' in abc


def test_independent_continuation_cannot_bypass_advanced_minimum_or_contain_notes():
    ctx = context()
    first = build(ctx, end=8)
    with pytest.raises(ValueError, match="at least 16"):
        independent_continuation(ctx, first, end=12)
    result = independent_continuation(ctx, first, end=16)
    phrase = result.phrases[-1]
    corrupted = replace(phrase, events=(replace(phrase.events[0], is_rest=False, midi=60),) + phrase.events[1:])
    with pytest.raises(ValueError, match="silent chord timeline"):
        check_saved_development(replace(result, phrases=result.phrases[:-1] + (corrupted,)), ctx, None)


def test_independent_continuation_preserves_repeated_form_occurrences_and_split_chords():
    ctx = context({"A": ["Dm7"] * 8, "B": ["G7:2|Cmaj7:2"] * 8}, order=["A", "B", "A"])
    first = build(ctx, end=8)
    second = independent_continuation(ctx, first, end=16)
    third = independent_continuation(ctx, second, end=24)
    assert third.phrases[:-1] == second.phrases
    assert len(second.phrases[-1].events) == 16
    assert all(e.duration_beats == 2 for e in second.phrases[-1].events)
    assert all(e.chord == "Dm7" for e in third.phrases[-1].events)


def test_actual_melody_audio_is_silent_during_independent_bars():
    import numpy as np
    from song_coach_development_audio import form_demonstration
    from song_coach_backing import decode_wav
    ctx = context()
    first = build(ctx, level="Beginner", end=4)
    result = independent_continuation(ctx, first, end=8)
    loop = form_demonstration(ctx, result, bpm=160, mode="Melody")
    samples, rate = decode_wav(loop.wav)
    assert np.max(np.abs(samples[:int(4 * 4 * 60 / 160 * rate)])) > .01
    # Allow the existing synth release after the written phrase ends.
    assert np.max(np.abs(samples[int((4 * 4 * 60 / 160 + 1) * rate):])) < .001
    assert abs(loop.loop_seconds - 8 * 4 * 60 / 160) < 1 / rate


def test_written_and_independent_versions_cannot_reuse_same_audio_revision():
    ctx = context()
    first = build(ctx, end=8)
    written = build(ctx, previous=first, end=16)
    independent = independent_continuation(ctx, first, end=16)
    assert written.signature == independent.signature  # same settings and source
    assert (written.start, written.end) == (independent.start, independent.end)
    assert written.content_signature != independent.content_signature
    restored = Development.from_dict(json.loads(json.dumps(independent.to_dict())))
    assert restored.content_signature == independent.content_signature
