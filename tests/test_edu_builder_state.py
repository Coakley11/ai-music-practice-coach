"""The routine editor's operations -- every customisation requirement 8 lists.

These run against the real registry and the real catalog, with no Streamlit, so the behaviour the
interface depends on is proved here rather than inferred from a screenshot.
"""

import pytest

import edu_builder_state as builder
import edu_routine_generator as gen
import edu_selection as sel


def draft_90():
    return builder.RoutineDraft.generated(
        total_minutes=90, level="intermediate", genre="Jazz", instrument="Alto Saxophone",
        focuses=("improvisation", "harmony"))


# --- the owner's one-minute path -----------------------------------------------------------

def test_a_template_becomes_an_editable_draft():
    d = builder.RoutineDraft.from_template("intermediate_jazz", total_minutes=90,
                                           instrument="Alto Saxophone")
    assert d.source_template == "intermediate_jazz"
    assert d.allocated_minutes == 90 and d.balanced
    assert d.ready, d.problems()


def test_a_generated_routine_is_ready_to_assign_without_further_editing():
    d = draft_90()
    assert d.ready, d.problems()
    assert d.balance_note() == "90 of 90 minutes allocated."


def test_an_empty_draft_is_honest_about_being_empty():
    d = builder.RoutineDraft.empty(total_minutes=60)
    assert not d.ready
    assert "no activities" in d.balance_note().lower()
    assert any("no activities" in p.lower() for p in d.problems())


# --- add, remove, reorder, replace ---------------------------------------------------------

def test_add_remove_and_the_total_follows():
    d = builder.RoutineDraft.empty(total_minutes=60)
    d.add_activity("warmup_scales", minutes=20)
    d.add_activity("key_cycling", minutes=40)
    assert d.allocated_minutes == 60 and d.balanced
    d.remove_activity(1)
    assert d.allocated_minutes == 20
    assert "40 minutes still to allocate" in d.balance_note()


def test_adding_an_activity_that_does_not_exist_is_refused():
    d = builder.RoutineDraft.empty()
    with pytest.raises(ValueError):
        d.add_activity("telepathy_drills")


def test_insert_at_a_position():
    d = builder.RoutineDraft.empty()
    d.add_activity("key_cycling")
    d.add_activity("warmup_scales", position=0)
    assert [s.activity_kind for s in d.steps] == ["warmup_scales", "key_cycling"]


def test_reorder_moves_one_step():
    d = draft_90()
    kinds = [s.activity_kind for s in d.steps]
    d.move_activity(0, 2)
    moved = [s.activity_kind for s in d.steps]
    assert moved != kinds
    assert moved.index(kinds[0]) == 2
    assert sorted(moved) == sorted(kinds), "reordering must not lose or add an activity"


def test_reorder_clamps_at_the_ends_instead_of_wrapping():
    d = draft_90()
    first = d.steps[0].activity_kind
    d.move_activity(0, -5)
    assert d.steps[0].activity_kind == first


def test_sort_musically_restores_the_default_order():
    d = draft_90()
    d.move_activity(0, 3)
    d.sort_musically()
    ranks = [gen.SEQUENCE_RANK[s.activity_kind] for s in d.steps]
    assert ranks == sorted(ranks)


def test_replace_keeps_the_minutes_and_rebuilds_the_settings():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "key_cycling")
    minutes = d.steps[index].minutes
    d.replace_activity(index, "composition")
    step = d.steps[index]
    assert step.activity_kind == "composition"
    assert step.minutes == minutes, "the slot keeps its length"
    # Required keys mean nothing on a composition step and must not be carried across.
    assert "required_keys" not in step.settings
    assert d.allocated_minutes == 90


def test_replace_keeps_an_objective_the_teacher_wrote():
    d = draft_90()
    d.set_objective(0, "Specifically: even subdivision at slow tempo")
    d.replace_activity(0, "practice_mission")
    assert d.steps[0].objective == "Specifically: even subdivision at slow tempo"


def test_operating_on_a_position_that_does_not_exist_is_refused():
    d = builder.RoutineDraft.empty()
    d.add_activity("key_cycling")
    with pytest.raises(builder.BuilderError):
        d.set_minutes(5, 10)


# --- durations and redistribution -----------------------------------------------------------

def test_changing_a_duration_updates_the_total_immediately():
    # "If the teacher changes a 15-minute activity to 20 minutes, the interface should immediately
    #  update the total duration."
    d = draft_90()
    before = d.allocated_minutes
    d.set_minutes(0, d.steps[0].minutes + 5)
    assert d.allocated_minutes == before + 5
    assert d.difference == 5
    assert "5 minutes over" in d.balance_note()


def test_changing_a_duration_also_moves_the_requirement():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "minutes" in s.requirements)
    d.set_minutes(index, 25)
    assert d.steps[index].requirements["minutes"] == 25


def test_a_zero_duration_is_refused_rather_than_stored():
    d = draft_90()
    with pytest.raises(builder.BuilderError):
        d.set_minutes(0, 0)


def test_rebalance_restores_the_requested_total():
    d = draft_90()
    d.set_minutes(0, d.steps[0].minutes + 20)
    assert not d.balanced
    d.rebalance()
    assert d.balanced and d.allocated_minutes == 90


def test_rebalance_respects_a_pinned_activity():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "key_cycling")
    d.set_minutes(index, 40)
    d.pin("key_cycling")
    d.rebalance()
    assert d.balanced
    assert d.steps[index].minutes == 40, "a pinned block keeps exactly what the teacher set"


def test_changing_the_session_length_is_reflected_before_rebalancing():
    d = draft_90()
    d.set_total_minutes(120)
    assert d.difference == -30
    assert "30 minutes still to allocate" in d.balance_note()
    d.rebalance()
    assert d.allocated_minutes == 120


def test_an_impossibly_short_session_is_refused():
    d = draft_90()
    with pytest.raises(builder.BuilderError):
        d.set_total_minutes(2)


def test_rebalancing_an_empty_routine_fails_loudly():
    with pytest.raises(builder.BuilderError):
        builder.RoutineDraft.empty().rebalance()


# --- settings: the full range, and nothing a feature does not have ---------------------------

def test_prescribing_a_specific_song():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "song" in s.settings)
    d.set_setting(index, "song", sel.exact("song", "Autumn Leaves"))
    spec = sel.from_json("song", d.steps[index].settings["song"])
    assert spec.mode == sel.EXACT and spec.values == ("Autumn Leaves",)


def test_prescribing_a_teacher_approved_list():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "song" in s.settings)
    d.set_setting(index, "song", sel.any_of(
        "song", ["Autumn Leaves", "Blue Bossa", "All of Me", "Take Five", "So What"]))
    assert "Student chooses from" in sel.describe(
        sel.from_json("song", d.steps[index].settings["song"]))


def test_prescribing_a_tempo_band_and_all_twelve_keys():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "key_cycling")
    d.set_setting(index, "tempo_bpm", sel.in_range("tempo_bpm", 100, 120))
    d.set_setting(index, "required_keys", sel.all_twelve_keys())
    described = d.steps[index].describe_settings()
    assert "Tempo: between 100 and 120 BPM" in described
    assert "All 12 keys" in described


def test_a_setting_the_activity_does_not_declare_is_refused():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "warmup_scales")
    with pytest.raises(builder.BuilderError) as exc:
        d.set_setting(index, "mission", sel.exact("mission", "Blues in 12"))
    assert "has no 'mission' setting" in str(exc.value)


def test_clearing_a_setting_leaves_it_to_the_student():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "tempo_bpm" in s.settings)
    d.clear_setting(index, "tempo_bpm")
    assert "tempo_bpm" not in d.steps[index].settings


def test_a_requirement_the_activity_does_not_declare_is_refused():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "song_aware_coaching")
    with pytest.raises(builder.BuilderError):
        d.set_requirement(index, "takes", 3)


def test_requiring_more_passes_is_accepted_where_the_activity_measures_them():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "key_cycling")
    d.set_requirement(index, "passes", 12)
    assert d.steps[index].requirements["passes"] == 12


def test_difficulty_can_be_changed_and_defaults_reapplied_on_request():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if s.activity_kind == "key_cycling")
    d.set_level("advanced")
    d.apply_level_defaults(index)
    spec = sel.from_json("required_keys", d.steps[index].settings["required_keys"])
    assert set(spec.values) == set(sel.ALL_KEYS)


def test_changing_the_level_does_not_silently_overwrite_the_teachers_own_settings():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "song" in s.settings)
    d.set_setting(index, "song", sel.exact("song", "Autumn Leaves"))
    d.set_level("beginner")
    spec = sel.from_json("song", d.steps[index].settings["song"])
    assert spec.values == ("Autumn Leaves",), "the teacher's choice outranks a level default"


def test_an_unknown_level_is_refused():
    with pytest.raises(builder.BuilderError):
        draft_90().set_level("expert")


# --- completion requirements ------------------------------------------------------------------

def test_a_recording_or_a_review_can_be_required():
    rule = draft_90().completion_rule(require_recording=True, require_teacher_review=True)
    assert rule["require_recording"] is True and rule["require_teacher_review"] is True


def test_an_ai_report_cannot_be_required_while_nothing_produces_one():
    # Requiring evidence the system cannot generate would leave the student permanently incomplete
    # through no fault of their own.
    with pytest.raises(builder.BuilderError) as exc:
        draft_90().completion_rule(require_ai_report=True)
    assert "could never be met" in str(exc.value)


# --- validation catches what would be wrong to assign ------------------------------------------

def test_an_unbalanced_routine_is_not_ready():
    d = draft_90()
    d.set_minutes(0, d.steps[0].minutes + 10)
    assert not d.ready
    assert any("over" in p for p in d.problems())


def test_a_nameless_routine_is_not_ready():
    d = draft_90()
    d.routine.title = "   "
    assert any("needs a name" in p for p in d.problems())


def test_a_song_filter_matching_nothing_is_caught_before_a_student_sees_it():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "song" in s.settings)
    d.set_setting(index, "song", sel.by_filter("song", genre="Klezmer", chart_level="Advanced"))
    problems = d.problems()
    assert any("nothing to choose from" in p for p in problems), problems


def test_a_valid_filter_passes_validation():
    d = draft_90()
    index = next(i for i, s in enumerate(d.steps) if "song" in s.settings)
    d.set_setting(index, "song", sel.by_filter("song", genre="Jazz", chart_level="Intermediate"))
    assert d.ready, d.problems()


def test_payload_is_refused_while_the_routine_is_wrong():
    d = draft_90()
    d.set_minutes(0, 1)
    with pytest.raises(builder.BuilderError):
        d.to_payload()


def test_payload_round_trips_when_the_routine_is_ready():
    d = draft_90()
    payload = d.to_payload(is_template=True)
    assert payload["is_template"] is True
    assert sum(s["minutes"] for s in payload["steps"]) == 90


# --- duplicating for another student ---------------------------------------------------------

def test_duplicating_does_not_touch_the_original():
    d = draft_90()
    copy = d.duplicate(title="For Jamie")
    copy.set_minutes(0, copy.steps[0].minutes + 10)
    copy.set_setting(0, "instrument", sel.exact("instrument", "Trumpet"))
    assert d.allocated_minutes == 90, "the original routine is unchanged"
    assert d.steps[0].settings.get("instrument") != copy.steps[0].settings.get("instrument")
    assert copy.routine.title == "For Jamie"


def test_a_duplicate_carries_the_pins_but_as_its_own_set():
    d = draft_90()
    d.pin("key_cycling")
    copy = d.duplicate()
    copy.pin("key_cycling", False)
    assert "key_cycling" in d.pinned and "key_cycling" not in copy.pinned


# --- the weekly plan: same routine on several days, or different ones -------------------------

def test_the_same_routine_on_monday_wednesday_and_friday():
    # The owner's example: 90 minutes three times a week, 270 a week, built once.
    plan = builder.WeeklyPlan()
    routine = draft_90()
    plan.same_routine_on([0, 2, 4], routine)
    assert plan.days == [0, 2, 4]
    assert plan.weekly_minutes == 270
    assert plan.distinct_routines == 1, "built once, not three times"
    assert plan.summary() == "Monday, Wednesday, Friday — 90 minutes each, 270 minutes a week."
    assert not plan.problems()


def test_editing_a_shared_routine_changes_every_day_it_runs_on():
    plan = builder.WeeklyPlan()
    routine = builder.RoutineDraft.generated(total_minutes=60, level="intermediate")
    plan.same_routine_on([0, 2, 4], routine)
    routine.set_total_minutes(75)
    routine.rebalance()
    assert plan.weekly_minutes == 225


def test_different_routines_on_different_days():
    plan = builder.WeeklyPlan()
    plan.set_day(0, builder.RoutineDraft.from_template("technical_development",
                                                       total_minutes=45))
    plan.set_day(2, builder.RoutineDraft.from_template("harmony_changes", total_minutes=60))
    plan.set_day(4, builder.RoutineDraft.from_template("intermediate_jazz", total_minutes=75))
    assert plan.distinct_routines == 3
    assert plan.weekly_minutes == 180
    assert "180 minutes a week" in plan.summary()


def test_a_day_can_be_cleared():
    plan = builder.WeeklyPlan()
    plan.same_routine_on([0, 2, 4], draft_90())
    plan.clear_day(2)
    assert plan.days == [0, 4] and plan.weekly_minutes == 180


def test_an_impossible_weekday_is_refused():
    with pytest.raises(builder.BuilderError):
        builder.WeeklyPlan().set_day(9, draft_90())


def test_an_empty_plan_says_so():
    plan = builder.WeeklyPlan()
    assert plan.summary() == "No practice days set."
    assert plan.problems() == ["No practice days are set."]


def test_a_shared_routines_problem_is_reported_once_per_day_it_affects():
    plan = builder.WeeklyPlan()
    broken = draft_90()
    broken.set_minutes(0, broken.steps[0].minutes + 10)
    plan.same_routine_on([0, 2], broken)
    problems = plan.problems()
    assert len(problems) == 1, problems
    assert problems[0].startswith("Monday:")


# --- what the teacher is told about evidence before assigning ----------------------------------

def test_the_draft_states_how_much_of_itself_can_be_measured():
    note = draft_90().evidence_note()
    assert "can be measured by the application" in note
