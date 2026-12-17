"""Normal Motif source symbols decode exactly without changing the source."""
import copy
import pytest
from song_coach_idea import capture_idea
from song_coach_development import source_events
from song_coach_development_audio import original_demonstration


def test_actual_single_chord_motif_format_is_audible_and_preserves_notes():
    original = {"notes": ["F#", "G", "D", "C", "D"], "midi": [66,67,62,60,62],
                "rhythm_key": "quarter-quarter-quarter", "rhythm_symbols": ["♩"] * 5}
    idea = capture_idea("motif", original, title="Selected Motif", key="Em")
    before = copy.deepcopy(idea.to_dict())
    events = source_events(idea, 4)
    assert [e.midi for e in events if not e.is_rest] == original["midi"]
    assert [(e.measure, e.beat, e.duration_beats) for e in events if not e.is_rest] == [
        (0,0,1), (0,1,1), (0,2,1), (0,3,1), (1,0,1)]
    assert events[-1].is_rest and events[-1].duration_beats == 3
    assert original_demonstration(idea, bpm=100).startswith(b"RIFF")
    assert idea.to_dict() == before


def test_registered_symbols_follow_existing_notation_padding_policy():
    idea = capture_idea("motif", {"midi":[60,64,67], "rhythm_symbols":["♩.","𝅗","♩"]}, title="Padded")
    events = source_events(idea, 4)
    assert [(e.measure,e.beat,e.duration_beats,e.is_rest) for e in events] == [
        (0,0,1.5,False),(0,1.5,2,False),(0,3.5,.5,True),(1,0,1,False),(1,1,3,True)]


def test_unknown_or_missing_symbols_are_not_given_guessed_durations():
    idea = capture_idea("motif", {"midi":[60], "rhythm_symbols":["mystery"]}, title="Unknown")
    with pytest.raises(ValueError, match="without guessing"):
        source_events(idea, 4)
    untimed = capture_idea("motif", {"midi":[60]}, title="Untimed")
    assert source_events(untimed,4) == ()
