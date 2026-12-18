"""New Mission subsets require concrete musical outcomes and reject violations."""
from dataclasses import replace
import pytest
from tests.test_song_coach_development import build, context
from song_coach_development import check_saved_development
from song_coach_idea import capture_idea, mission_constraints
from song_coach_harmony import chord_facts


@pytest.mark.parametrize("level", ["Beginner", "Intermediate", "Advanced"])
def test_third_resolution_checked_in_every_phrase(level):
    objective = "Resolve convincingly to the chord's 3rd"
    idea = capture_idea("mission", {}, title=objective, objective=objective, constraints=mission_constraints(objective))
    ctx = context()
    result = build(ctx, level=level, idea=idea)
    check_saved_development(result, ctx, idea)
    for phrase in result.phrases:
        ending = next(e for e in reversed(phrase.events) if not e.is_rest)
        assert ending.midi % 12 in {t.pc for t in chord_facts(ending.chord).stable if t.engine_role == "3"}


def test_syncopated_mission_produces_offbeat_tied_across_a_beat_and_validator_rejects_removed_rule():
    objective = "Create a phrase using a syncopated rhythm"
    idea = capture_idea("mission", {}, title=objective, objective=objective, constraints=mission_constraints(objective))
    ctx = context()
    result = build(ctx, level="Intermediate", idea=idea)
    check_saved_development(result, ctx, idea)
    # A different valid melody with no syncopation cannot be relabelled as this Mission.
    plain = build(ctx, level="Intermediate", idea=capture_idea("mission", {}, title="quarters",
        constraints={"quarter_notes_only": True}))
    with pytest.raises(ValueError, match="offbeat attack"):
        check_saved_development(plain, ctx, idea)
