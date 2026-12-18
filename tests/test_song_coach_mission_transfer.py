"""The normal Mission UI passes a dataclass, unlike the span UI's dictionary."""
import copy
import json
from improvisation_missions import MissionExample, _fallback_chord_insight
from song_coach_idea import capture_idea, mission_constraints
from song_coach_development import source_events


def test_actual_mission_example_dataclass_is_lossless_json_and_decodable():
    objective = "Improvise using only chord tones"
    motif = {"notes":["C","E","G"], "midi":[60,64,67], "rhythm_symbols":["♩"]*3}
    example = MissionExample(mission=objective, variant="normal", chord="Cmaj7", section="A",
        song_title="Test song", display_key="C", instrument="Piano", level="Intermediate",
        focus="Melodic Phrasing", motif=motif, abc="original ABC", tab="", piano_html="",
        why="original explanation", practice_steps=["Keep the chord tones"],
        insight=_fallback_chord_insight("Cmaj7"), show_tab=False, show_piano=False, concert_key="C")
    before = copy.deepcopy(example)
    idea = capture_idea("mission", example, title=objective, objective=objective, key="C",
                        constraints=mission_constraints(objective))
    assert json.loads(json.dumps(idea.to_dict()))["original"]["motif"] == motif
    assert idea.original["abc"] == "original ABC"
    assert idea.original["why"] == "original explanation"
    assert idea.constraints == {"chord_tones_only":True}
    assert [e.midi for e in source_events(idea,4) if not e.is_rest] == [60,64,67]
    idea.original["motif"]["midi"][0] = 99
    assert example == before
