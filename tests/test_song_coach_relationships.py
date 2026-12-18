"""Relationship studies must produce audible relationships, not just labels."""
import pytest
from tests.test_song_coach_development import build, context
from song_coach_development import check_saved_development
from song_coach_relationships import INTERVALS, PATTERNS
from song_coach_idea import capture_idea


@pytest.mark.parametrize("instrument", ["Piano", "Flute", "Tenor Saxophone", "Bass Guitar"])
@pytest.mark.parametrize("name", list(INTERVALS))
def test_interval_study_demonstrates_relationship_without_losing_harmony(instrument, name):
    ctx = context()
    result = build(ctx, focus="Interval Development: " + name, instrument=instrument)
    check_saved_development(result, ctx, None)
    for phrase in result.phrases:
        notes = [e for e in phrase.events if not e.is_rest]
        assert any(abs(a.midi - b.midi) in INTERVALS[name] for a, b in zip(notes, notes[1:]))
        assert any("semitones" in line for line in phrase.decisions)


@pytest.mark.parametrize("name", list(PATTERNS))
@pytest.mark.parametrize("groove", ["Jazz swing", "Bossa nova", "Ballad", "Funk", "Samba"])
def test_pattern_study_retains_opening_on_extension(name, groove):
    ctx = context()
    first = build(ctx, end=8, focus="Pattern Development: " + name, groove=groove)
    result = build(ctx, focus=first.focus, groove=groove, previous=first)
    assert result.phrases[:len(first.phrases)] == first.phrases
    check_saved_development(result, ctx, None)
    assert any("contour" in line for line in result.phrases[-1].decisions)


def test_relationship_study_explicitly_refuses_unimplemented_mission_combination():
    idea = capture_idea("mission", {}, title="Chord tones", constraints={"chord_tones_only": True})
    with pytest.raises(ValueError, match="no requirements have been discarded"):
        build(focus="Interval Development: Thirds", idea=idea)
