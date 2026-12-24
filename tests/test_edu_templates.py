"""The built-in template library: all fourteen the owner listed, each genuinely adaptable."""

import pytest

import edu_activity_registry as registry
import edu_routine_generator as gen
import edu_selection as sel
import edu_templates as tpl


OWNER_NAMES = [
    "Beginner Fundamentals", "Balanced Daily Practice", "Intermediate Musicianship",
    "Intermediate Jazz", "Advanced Jazz Improvisation", "Technical Development",
    "Tone and Articulation Development", "Scales and Arpeggios", "Harmony and Chord Changes",
    "Repertoire and Song Preparation", "Motif Development", "Composition and Songwriting",
    "Performance Preparation", "Recording and Self-Evaluation",
]


def test_every_template_the_owner_listed_exists_by_that_name():
    assert [t.name for t in tpl.BUILT_INS] == OWNER_NAMES


def test_template_keys_are_unique():
    assert len(tpl.BY_KEY) == len(tpl.BUILT_INS)


def test_unknown_template_is_refused():
    with pytest.raises(ValueError):
        tpl.get("does_not_exist")


@pytest.mark.parametrize("key", tpl.keys())
def test_every_template_instantiates_at_its_suggested_length(key):
    template = tpl.get(key)
    routine = template.instantiate()
    assert routine.allocated_minutes == template.suggested_minutes
    assert routine.steps
    for step in routine.steps:
        registry.get(step.activity_kind)          # raises if the template names a fiction


@pytest.mark.parametrize("key", tpl.keys())
@pytest.mark.parametrize("minutes", [20, 45, 90, 120])
def test_every_template_adapts_to_any_session_length_exactly(key, minutes):
    template = tpl.get(key)
    if minutes < template.min_minutes:
        pytest.skip("below this template's honest minimum")
    routine = template.instantiate(total_minutes=minutes)
    assert routine.allocated_minutes == minutes


@pytest.mark.parametrize("key", tpl.keys())
def test_every_template_adapts_to_any_level(key):
    for level in gen.LEVELS:
        routine = tpl.get(key).instantiate(level=level, total_minutes=60)
        assert routine.allocated_minutes == 60
        assert routine.level == level


def test_a_template_refuses_a_session_too_short_to_be_worth_assigning():
    with pytest.raises(gen.GenerationError):
        tpl.get("advanced_jazz_improvisation").instantiate(total_minutes=5)


def test_instrument_and_genre_reach_the_routine():
    routine = tpl.get("intermediate_jazz").instantiate(
        total_minutes=75, instrument="Alto Saxophone")
    assert routine.instrument == "Alto Saxophone"
    assert routine.genre == "Jazz", "the template carries its own genre"


def test_the_teachers_genre_overrides_the_templates():
    routine = tpl.get("intermediate_jazz").instantiate(total_minutes=60, genre="Blues")
    assert routine.genre == "Blues"


def test_beginner_fundamentals_excludes_charts_and_key_cycling():
    kinds = {s.activity_kind for s in tpl.get("beginner_fundamentals").instantiate().steps}
    assert "lead_sheet" not in kinds and "key_cycling" not in kinds


def test_scales_template_is_dominated_by_scales():
    routine = tpl.get("scales_arpeggios").instantiate(total_minutes=30)
    minutes = {s.activity_kind: s.minutes for s in routine.steps}
    assert minutes["warmup_scales"] == max(minutes.values())


def test_composition_template_actually_composes():
    routine = tpl.get("composition_songwriting").instantiate(total_minutes=60)
    minutes = {s.activity_kind: s.minutes for s in routine.steps}
    assert minutes["composition"] == max(minutes.values())


def test_recording_templates_say_what_a_recording_proves():
    assert "not that it was" in tpl.describe("recording_self_evaluation")


def test_templates_can_be_filtered_by_level_for_a_picker():
    beginner = dict(tpl.choices(level=gen.BEGINNER))
    assert "beginner_fundamentals" in beginner
    assert "advanced_jazz_improvisation" not in beginner
    assert len(dict(tpl.choices())) == 14


# --- storage shape ------------------------------------------------------------------------

def test_a_routine_converts_to_a_storable_payload_and_back():
    routine = tpl.get("intermediate_jazz").instantiate(
        total_minutes=75, instrument="Alto Saxophone")
    payload = tpl.routine_to_program_payload(routine, is_template=True,
                                             source_template="intermediate_jazz")
    assert payload["is_template"] is True
    assert payload["source_template"] == "intermediate_jazz"
    assert payload["session"]["total_minutes"] == 75
    assert len(payload["steps"]) == len(routine.steps)

    rebuilt = tpl.routine_from_steps(
        payload["name"], payload["steps"], total_minutes=75,
        level=payload["level"], instrument=payload["instrument"], genre=payload["genre"])
    assert rebuilt.allocated_minutes == routine.allocated_minutes
    assert [s.activity_kind for s in rebuilt.steps] == [s.activity_kind for s in routine.steps]
    assert rebuilt.generated is False, "a reopened routine is not a fresh generation"


def test_a_rebuilt_routine_keeps_its_selection_specs_readable():
    routine = tpl.get("advanced_jazz_improvisation").instantiate(total_minutes=90)
    payload = tpl.routine_to_program_payload(routine)
    rebuilt = tpl.routine_from_steps(payload["name"], payload["steps"], total_minutes=90)
    cycling = next(s for s in rebuilt.steps if s.activity_kind == "key_cycling")
    spec = sel.from_json("required_keys", cycling.settings["required_keys"])
    assert set(spec.values) == set(sel.ALL_KEYS)


def test_payload_minutes_survive_a_round_trip_even_without_a_minutes_requirement():
    # Some activities carry no 'minutes' requirement field; the step's own minutes must still hold.
    routine = tpl.get("tone_articulation").instantiate(total_minutes=30)
    payload = tpl.routine_to_program_payload(routine)
    rebuilt = tpl.routine_from_steps("x", payload["steps"])
    assert rebuilt.allocated_minutes == 30
