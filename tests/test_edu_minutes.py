"""Practice minutes: the double-counting rule, and keeping the levels apart.

The owner's worked example is the headline test: Monday 90/80, Wednesday 90/90, Friday 90/45,
weekly 270/215/55.
"""

from datetime import date, datetime, timedelta, timezone

import edu_minutes as m


def auto(day, minutes, *, assignment="a1", step="s1", scope="homework", ref=""):
    return {
        "assignment_id": assignment, "step_id": step, "level": m.AUTO_TRACKED,
        "observed_at": datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc),
        "source": "audio_pass_finished", "source_ref": ref or f"p-{minutes}",
        "metrics": {"credited_seconds": int(minutes * 60), "scope": scope},
    }


def reported(day, minutes, *, assignment="a1", step="s1", scope="homework"):
    return {
        "assignment_id": assignment, "step_id": step, "level": m.SELF_REPORTED,
        "observed_at": datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc),
        "source": "practice_log",
        "metrics": {"minutes": int(minutes), "scope": scope},
    }


def event(day, level, *, assignment="a1", step="s1"):
    return {
        "assignment_id": assignment, "step_id": step, "level": level,
        "observed_at": datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc),
        "metrics": {},
    }


MONDAY = date(2026, 12, 21)
WEDNESDAY = MONDAY + timedelta(days=2)
FRIDAY = MONDAY + timedelta(days=4)


# --- only two levels carry minutes ------------------------------------------------------------

def test_measured_minutes_come_from_credited_seconds():
    assert m.row_minutes(auto(MONDAY, 20)) == 20.0


def test_reported_minutes_come_from_the_students_number():
    assert m.row_minutes(reported(MONDAY, 35)) == 35.0


def test_a_recording_a_review_and_an_analysis_carry_no_minutes():
    # Evidence ABOUT practice is not a quantity of practice. Adding them would invent time.
    for level in (m.RECORDING_SUBMITTED, m.AI_ANALYZED, m.TEACHER_REVIEWED):
        assert m.row_minutes(event(MONDAY, level)) == 0.0


def test_events_are_counted_as_events_not_folded_into_duration():
    rollup = m.day_rollup(MONDAY, [auto(MONDAY, 30),
                                   event(MONDAY, m.TEACHER_REVIEWED),
                                   event(MONDAY, m.RECORDING_SUBMITTED)],
                          assigned_minutes=30)
    assert rollup.credited_minutes == 30
    assert rollup.events == {m.TEACHER_REVIEWED: 1, m.RECORDING_SUBMITTED: 1}


def test_missing_or_broken_metrics_contribute_nothing_rather_than_guessing():
    assert m.row_minutes({"level": m.AUTO_TRACKED, "metrics": {}}) == 0.0
    assert m.row_minutes({"level": m.AUTO_TRACKED, "metrics": {"credited_seconds": "nonsense"}}) == 0.0
    assert m.row_minutes({"level": m.SELF_REPORTED, "metrics": {"minutes": None}}) == 0.0


# --- THE double-counting rule --------------------------------------------------------------

def test_ninety_measured_plus_ninety_reported_for_the_same_work_is_ninety():
    # The owner's exact objection: "the system must not report 180 minutes".
    result = m.reconcile([auto(MONDAY, 90), reported(MONDAY, 90)])
    assert result.measured == 90
    assert result.reported == 90
    assert result.credited == 90
    assert result.overlap_removed == 90


def test_reporting_more_than_was_measured_adds_only_the_excess():
    result = m.reconcile([auto(MONDAY, 20), reported(MONDAY, 30)])
    assert result.credited == 30
    assert result.reported_counted == 10


def test_reporting_less_than_was_measured_adds_nothing():
    result = m.reconcile([auto(MONDAY, 40), reported(MONDAY, 15)])
    assert result.credited == 40
    assert result.reported_counted == 0


def test_reconciliation_is_per_step_not_across_the_whole_day():
    # Measured Key Cycling must not cancel reported practice of a different activity.
    rows = [auto(MONDAY, 20, step="cycling"), reported(MONDAY, 20, step="melody")]
    result = m.reconcile(rows)
    assert result.credited == 40, "different activities are different practice"


def test_an_assignment_wide_report_reconciles_against_everything_measured_for_it():
    # "I practised for an hour" with no step named, against 45 measured minutes across two steps.
    rows = [auto(MONDAY, 25, step="s1"), auto(MONDAY, 20, step="s2"),
            reported(MONDAY, 60, step=None)]
    result = m.reconcile(rows)
    assert result.measured == 45
    assert result.credited == 60, "45 measured plus the 15 that exceed it"


def test_practice_for_a_different_assignment_is_not_reconciled_away():
    rows = [auto(MONDAY, 30, assignment="a1"), reported(MONDAY, 30, assignment="a2", step="s9")]
    assert m.reconcile(rows).credited == 60


def test_reported_only_is_credited_in_full():
    result = m.reconcile([reported(MONDAY, 45)])
    assert result.measured == 0 and result.credited == 45


def test_the_total_states_its_own_method():
    assert "counted once" in m.reconcile([auto(MONDAY, 10)]).method


# --- lesson time is not homework ---------------------------------------------------------

def test_lesson_minutes_are_recorded_but_kept_out_of_homework():
    rows = [auto(MONDAY, 30, scope="lesson"), auto(MONDAY, 20)]
    result = m.reconcile(rows)
    assert result.lesson == 30
    assert result.measured == 20
    assert result.credited == 20, "a lesson is not homework the student did alone"


def test_lesson_scope_is_read_from_the_row_as_well_as_the_metrics():
    row = dict(auto(MONDAY, 15))
    row["metrics"] = {"credited_seconds": 900}
    row["scope"] = "lesson"
    assert m.row_scope(row) == m.SCOPE_LESSON


def test_anything_unmarked_is_homework():
    assert m.row_scope({"metrics": {}}) == m.SCOPE_HOMEWORK


# --- the owner's dashboard example ----------------------------------------------------------

def test_the_owners_monday_wednesday_friday_example():
    assigned = {MONDAY: 90, WEDNESDAY: 90, FRIDAY: 90}
    rows = [auto(MONDAY, 80, ref="mon"), auto(WEDNESDAY, 90, ref="wed"), auto(FRIDAY, 45, ref="fri")]
    week = m.week_rollup(MONDAY, rows, assigned_by_day=assigned)

    by_day = {d.day: d for d in week.days}
    assert by_day[MONDAY].summary() == (
        "Assigned: 90 minutes. Recorded: 80 minutes. Remaining: 10 minutes.")
    assert by_day[WEDNESDAY].summary() == (
        "Assigned: 90 minutes. Recorded: 90 minutes. Daily duration target met.")
    assert by_day[FRIDAY].summary() == (
        "Assigned: 90 minutes. Recorded: 45 minutes. Remaining: 45 minutes.")

    assert week.assigned_minutes == 270
    assert week.credited_minutes == 215
    assert week.remaining_minutes == 55
    assert week.summary() == (
        "Assigned: 270 minutes. Recorded: 215 minutes. Remaining: 55 minutes.")
    assert week.days_target_met == 1


def test_a_week_covers_monday_to_sunday_and_includes_empty_days():
    start, end = m.week_bounds(FRIDAY)
    assert start == MONDAY and end == MONDAY + timedelta(days=6)
    week = m.week_rollup(MONDAY, [auto(MONDAY, 30)], assigned_by_day={MONDAY: 30})
    assert len(week.days) == 7
    assert week.days[-1].summary() == "No practice assigned"


def test_evidence_outside_the_period_is_ignored():
    rows = [auto(MONDAY - timedelta(days=3), 60), auto(MONDAY, 20)]
    week = m.week_rollup(MONDAY, rows)
    assert week.credited_minutes == 20


def test_a_string_timestamp_is_understood():
    row = dict(auto(MONDAY, 25))
    row["observed_at"] = "2026-12-21T10:30:00Z"
    week = m.week_rollup(MONDAY, [row])
    assert week.credited_minutes == 25


def test_the_weekly_breakdown_keeps_measured_and_reported_apart():
    rows = [auto(MONDAY, 60), reported(WEDNESDAY, 45, step="s2")]
    week = m.week_rollup(MONDAY, rows)
    breakdown = week.breakdown()
    assert breakdown["measured_minutes"] == 60
    assert breakdown["reported_minutes"] == 45
    assert breakdown["credited_minutes"] == 105
    assert "not evidence that the student played" in breakdown["measured_means"]
    assert "did not observe it" in breakdown["reported_means"]


def test_recorded_with_nothing_assigned_is_reported_honestly():
    rollup = m.day_rollup(MONDAY, [auto(MONDAY, 20)], assigned_minutes=0)
    assert rollup.summary() == "Recorded: 20 minutes (none assigned)"
    assert rollup.duration_target_met is False, "no target cannot be met"


def test_overshooting_leaves_no_negative_remainder():
    rollup = m.day_rollup(MONDAY, [auto(MONDAY, 120)], assigned_minutes=90)
    assert rollup.remaining_minutes == 0
    assert rollup.duration_target_met


# --- duration is not the same as satisfying the assignment ----------------------------------

def test_reaching_the_duration_does_not_satisfy_a_required_review():
    # "A student reaching the assigned duration should not automatically be marked as having
    #  satisfied a required musical assessment or teacher review."
    state = m.requirement_state({"require_teacher_review": True}, [auto(MONDAY, 90)],
                                duration_met=True)
    assert state.duration_met is True
    assert state.complete is False
    assert state.outstanding == ("teacher review",)
    assert state.summary() == "Teacher review outstanding"


def test_all_three_extra_requirements_are_tracked_independently():
    rule = {"require_recording": True, "require_ai_report": True, "require_teacher_review": True}
    state = m.requirement_state(rule, [event(MONDAY, m.RECORDING_SUBMITTED)], duration_met=True)
    assert state.outstanding == ("AI assessment", "teacher review")


def test_an_assignment_with_no_extra_requirements_is_complete_on_duration():
    state = m.requirement_state({}, [auto(MONDAY, 90)], duration_met=True)
    assert state.complete and state.summary() == "Complete"


def test_an_unmet_duration_is_reported_even_when_review_is_done():
    state = m.requirement_state({"require_teacher_review": True},
                                [event(MONDAY, m.TEACHER_REVIEWED)], duration_met=False)
    assert "duration not yet met" in state.summary().lower()
    assert state.complete is False


# --- per-activity detail -----------------------------------------------------------------------

def test_a_teacher_can_look_past_the_total_to_the_activities():
    steps = [
        {"id": "s1", "activity_kind": "key_cycling", "requirements": {"minutes": 15}},
        {"id": "s2", "activity_kind": "song_aware_coaching", "requirements": {"minutes": 20}},
    ]
    rows = [auto(MONDAY, 15, step="s1"), reported(MONDAY, 12, step="s2")]
    rollups = m.activity_rollups(steps, rows)
    assert [r.label for r in rollups] == ["Key Cycling", "Song-Aware Coaching"]
    assert rollups[0].credited_minutes == 15 and rollups[0].assigned_minutes == 15
    assert rollups[1].credited_minutes == 12 and rollups[1].assigned_minutes == 20


def test_activity_rollups_surface_the_assigned_versus_used_comparison():
    steps = [{"id": "s1", "activity_kind": "key_cycling", "requirements": {"minutes": 15}}]
    row = dict(auto(MONDAY, 15, step="s1"))
    row["metrics"] = dict(row["metrics"])
    row["metrics"]["settings_activity"] = {"tempo_bpm": {"assigned": 120, "used": 100}}
    rollups = m.activity_rollups(steps, [row])
    assert rollups[0].settings_activity == [{"tempo_bpm": {"assigned": 120, "used": 100}}]


def test_an_unknown_activity_kind_still_gets_a_readable_label():
    rollups = m.activity_rollups([{"id": "s1", "activity_kind": "future_feature"}], [])
    assert rollups[0].label == "Future Feature"


def test_a_steps_own_minutes_are_used_when_it_declares_no_minutes_requirement():
    # Lead Sheet and Composition carry no 'minutes' requirement field, so reading only
    # requirements['minutes'] reported a real 20-minute block as "0 assigned".
    steps = [{"id": "s1", "activity_kind": "lead_sheet", "minutes": 20, "requirements": {}}]
    rollups = m.activity_rollups(steps, [auto(MONDAY, 12, step="s1")])
    assert rollups[0].assigned_minutes == 20


def test_the_requirement_still_wins_when_the_step_carries_no_minutes():
    steps = [{"id": "s1", "activity_kind": "key_cycling", "requirements": {"minutes": 15}}]
    rollups = m.activity_rollups(steps, [])
    assert rollups[0].assigned_minutes == 15


# --- engagement: real, observed, and never a minute ---------------------------------------

def engagement(day, signal="song_coaching_used", *, assignment="a1", step="s1", ref="e1"):
    return {
        "assignment_id": assignment, "step_id": step, "level": m.AUTO_TRACKED,
        "observed_at": datetime.combine(day, datetime.min.time(), tzinfo=timezone.utc),
        "source": signal, "source_ref": ref,
        "metrics": {"signal": signal, "carries_duration": False,
                    "means": "the coach built a practice plan for this song"},
    }


def test_an_engagement_row_is_recognised_as_carrying_no_duration():
    assert m.is_engagement(engagement(MONDAY)) is True
    assert m.is_engagement(auto(MONDAY, 20)) is False
    assert m.is_engagement(reported(MONDAY, 20)) is False


def test_an_engagement_row_contributes_zero_minutes():
    # The whole point: "they used the coach" must not become practice time.
    assert m.row_minutes(engagement(MONDAY)) == 0.0
    result = m.reconcile([engagement(MONDAY), engagement(MONDAY, "composition_saved", ref="e2")])
    assert result.measured == 0 and result.credited == 0


def test_engagement_is_counted_as_a_confirmation_instead():
    rollup = m.day_rollup(MONDAY, [
        engagement(MONDAY, "song_coaching_used", ref="e1"),
        engagement(MONDAY, "composition_saved", ref="e2"),
        engagement(MONDAY, "composition_saved", ref="e3"),
    ], assigned_minutes=60)
    assert rollup.confirmations == {"song_coaching_used": 1, "composition_saved": 2}
    assert rollup.credited_minutes == 0
    assert rollup.duration_target_met is False, (
        "confirming the tool was used must not satisfy a duration")


def test_measured_minutes_and_confirmations_coexist_without_mixing():
    rollup = m.day_rollup(MONDAY, [auto(MONDAY, 30), engagement(MONDAY)], assigned_minutes=30)
    assert rollup.credited_minutes == 30
    assert rollup.confirmations == {"song_coaching_used": 1}
    assert rollup.duration_target_met


def test_confirmations_total_across_a_week():
    rows = [engagement(MONDAY, ref="e1"), engagement(WEDNESDAY, ref="e2"),
            engagement(FRIDAY, "mission_started", ref="e3")]
    week = m.week_rollup(MONDAY, rows)
    assert week.confirmations == {"song_coaching_used": 2, "mission_started": 1}
    assert week.credited_minutes == 0


def test_a_confirmation_explains_itself_in_a_teachers_words():
    assert m.describe_confirmation("song_coaching_used") == (
        "The coach built a practice plan for this song")
    assert "begun, not finished" in m.describe_confirmation("mission_started")


def test_an_unknown_signal_still_describes_readably():
    assert m.describe_confirmation("future_signal") == "future signal"


def test_an_auto_row_with_a_signal_and_no_seconds_counts_as_engagement():
    # Older rows may predate the carries_duration flag; a named signal with no seconds is still
    # an interaction rather than a measurement.
    row = engagement(MONDAY)
    row["metrics"] = {"signal": "song_coaching_used"}
    assert m.is_engagement(row) is True
    assert m.row_minutes(row) == 0.0
