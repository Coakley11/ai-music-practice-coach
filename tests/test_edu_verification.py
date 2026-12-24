"""Honest accounting: a mount is not a pass, presence is not practice, activity is not performance."""

from __future__ import annotations

import pytest

from edu_verification import (
    AttemptAccounting,
    CompletedPass,
    DEFAULT_IDLE_CUTOFF_SECONDS,
    ObservedEvent,
    activity_label,
    attained_level,
    completion_percentage,
    credited_seconds,
    interaction_window_seconds,
    pass_seconds,
    step_is_complete,
    step_requirements_met,
)


def a_pass(bars=32, beats=4, bpm=120, key="C", ref="") -> CompletedPass:
    return CompletedPass(bars=bars, beats_per_bar=beats, bpm=bpm, key=key, ref=ref)


# --- completed passes ---------------------------------------------------------


def test_pass_duration_is_computed_from_the_arrangement():
    # 32 bars x 4 beats at 120bpm = 128 beats = 64 seconds
    assert a_pass().seconds == pytest.approx(64.0)


@pytest.mark.parametrize(
    "bad", [dict(bars=0), dict(beats=0), dict(bpm=0), dict(bars=-4), dict(bpm=-120)]
)
def test_a_nonsensical_arrangement_credits_nothing(bad):
    assert a_pass(**bad).seconds == 0.0


def test_only_completed_passes_are_in_the_list_so_a_mount_credits_nothing():
    """An unfinished pass is never constructed; the empty list is the mounted-but-unfinished case."""
    assert pass_seconds([]) == 0.0
    assert credited_seconds(passes=[], events=[]) == 0


# --- interaction windows -------------------------------------------------------


def test_two_interactions_within_the_cutoff_credit_their_span():
    events = [ObservedEvent("transport_play", 0.0), ObservedEvent("transport_stop", 90.0)]
    assert interaction_window_seconds(events) == pytest.approx(90.0)


def test_a_gap_longer_than_the_cutoff_credits_nothing_at_all():
    events = [
        ObservedEvent("transport_play", 0.0),
        ObservedEvent("transport_stop", DEFAULT_IDLE_CUTOFF_SECONDS + 1.0),
    ]
    assert interaction_window_seconds(events) == 0.0


def test_an_over_cutoff_gap_does_not_credit_the_cutoff_itself():
    events = [ObservedEvent("transport_play", 0.0), ObservedEvent("transport_stop", 10_000.0)]
    assert interaction_window_seconds(events) == 0.0


def test_presence_events_are_never_credited():
    events = [
        ObservedEvent("page_entered", 0.0),
        ObservedEvent("audio_mounted", 30.0),
        ObservedEvent("page_left", 240.0),
    ]
    assert interaction_window_seconds(events) == 0.0


def test_presence_events_do_not_bridge_two_real_interactions():
    """A long idle span stays uncredited even if a page view sits in the middle of it."""
    events = [
        ObservedEvent("transport_play", 0.0),
        ObservedEvent("page_entered", 400.0),
        ObservedEvent("transport_stop", 800.0),
    ]
    assert interaction_window_seconds(events) == 0.0


def test_a_single_interaction_credits_nothing():
    assert interaction_window_seconds([ObservedEvent("transport_play", 0.0)]) == 0.0


def test_events_out_of_order_are_sorted_not_trusted():
    events = [ObservedEvent("transport_stop", 60.0), ObservedEvent("transport_play", 0.0)]
    assert interaction_window_seconds(events) == pytest.approx(60.0)


def test_a_zero_cutoff_disables_window_credit_entirely():
    events = [ObservedEvent("transport_play", 0.0), ObservedEvent("transport_stop", 60.0)]
    assert interaction_window_seconds(events, idle_cutoff_seconds=0) == 0.0


def test_credited_seconds_is_never_negative():
    assert credited_seconds(passes=[a_pass(bars=-1)], events=[]) == 0


# --- banking, pause and resume ---------------------------------------------------


def test_banked_time_survives_a_pause_and_accumulates_on_resume():
    acc = AttemptAccounting()
    acc.bank_pass(a_pass(ref="p1"))
    before = acc.banked_seconds
    # (pause happens here — the object is reloaded from edu_attempt.resume_state)
    resumed = AttemptAccounting(banked_seconds=before, counted_refs={"p1"}, pass_count=1)
    resumed.bank_pass(a_pass(ref="p2"))
    assert resumed.banked_seconds == before * 2
    assert resumed.pass_count == 2


def test_the_same_pass_cannot_be_banked_twice_on_a_rerun():
    acc = AttemptAccounting()
    assert acc.bank_pass(a_pass(ref="pass-7")) is True
    assert acc.bank_pass(a_pass(ref="pass-7")) is False
    assert acc.pass_count == 1


def test_completed_keys_are_recorded_once_each_in_order():
    acc = AttemptAccounting()
    for i, key in enumerate(["C", "F", "Bb", "F"]):
        acc.bank_pass(a_pass(key=key, ref=f"r{i}"))
    assert acc.completed_keys == ["C", "F", "Bb"]


def test_a_zero_length_pass_is_not_banked():
    acc = AttemptAccounting()
    assert acc.bank_pass(a_pass(bpm=0, ref="r1")) is False
    assert acc.banked_seconds == 0


# --- requirements ------------------------------------------------------------------


def test_minutes_requirement():
    acc = AttemptAccounting(banked_seconds=14 * 60)
    assert step_requirements_met({"minutes": 15}, accounting=acc) is False
    acc.bank_window_seconds(60)
    assert step_requirements_met({"minutes": 15}, accounting=acc) is True


def test_repetitions_requirement():
    acc = AttemptAccounting()
    for i in range(3):
        acc.bank_pass(a_pass(ref=f"r{i}"))
    assert step_requirements_met({"passes": 4}, accounting=acc) is False
    acc.bank_pass(a_pass(ref="r3"))
    assert step_requirements_met({"passes": 4}, accounting=acc) is True


def test_required_keys_must_all_be_completed():
    acc = AttemptAccounting()
    for i, key in enumerate(["C", "F", "Bb", "Eb"]):
        acc.bank_pass(a_pass(key=key, ref=f"r{i}"))
    six = {"required_keys": ["C", "F", "Bb", "Eb", "Ab", "Db"]}
    assert step_requirements_met(six, accounting=acc) is False
    acc.bank_pass(a_pass(key="Ab", ref="r4"))
    acc.bank_pass(a_pass(key="Db", ref="r5"))
    assert step_requirements_met(six, accounting=acc) is True


def test_required_keys_match_case_insensitively():
    acc = AttemptAccounting()
    acc.bank_pass(a_pass(key="bb", ref="r0"))
    assert step_requirements_met({"required_keys": ["Bb"]}, accounting=acc) is True


def test_no_requirements_means_met():
    assert step_requirements_met({}, accounting=AttemptAccounting()) is True


# --- completion ----------------------------------------------------------------------


def _complete(levels, rule=None, req=None, seconds=20 * 60):
    return step_is_complete(
        requirements=req or {},
        completion_rule=rule or {},
        accounting=AttemptAccounting(banked_seconds=seconds),
        evidence_levels=levels,
    )


def test_automatic_activity_alone_does_not_complete_a_default_assignment():
    """Default minimum is self_reported; auto_tracked sits below it."""
    assert _complete(["auto_tracked"]) is False


def test_self_report_completes_a_default_assignment():
    assert _complete(["self_reported"]) is True


def test_a_required_recording_is_not_satisfied_by_a_self_report():
    rule = {"require_recording": True}
    assert _complete(["self_reported"], rule) is False
    assert _complete(["self_reported", "recording_submitted"], rule) is True


def test_a_required_ai_report_is_not_satisfied_by_a_recording_alone():
    rule = {"require_ai_report": True}
    assert _complete(["recording_submitted"], rule) is False
    assert _complete(["recording_submitted", "ai_analyzed"], rule) is True


def test_a_required_teacher_review_cannot_be_met_by_the_app():
    rule = {"require_teacher_review": True}
    assert _complete(["auto_tracked", "self_reported", "recording_submitted", "ai_analyzed"], rule) is False
    assert _complete(["teacher_reviewed"], rule) is True


def test_min_credited_minutes_is_enforced():
    rule = {"min_credited_minutes": 20}
    assert _complete(["self_reported"], rule, seconds=19 * 60) is False
    assert _complete(["self_reported"], rule, seconds=20 * 60) is True


def test_no_evidence_at_all_is_never_complete():
    assert _complete([]) is False


def test_requirements_gate_applies_before_the_verification_level():
    assert _complete(["teacher_reviewed"], req={"minutes": 30}, seconds=5 * 60) is False


# --- display ---------------------------------------------------------------------------


def test_attained_level_reports_the_highest_present():
    assert attained_level(["auto_tracked", "teacher_reviewed", "self_reported"]) == "teacher_reviewed"
    assert attained_level(["auto_tracked"]) == "auto_tracked"
    assert attained_level([]) == ""
    assert attained_level(["nonsense"]) == ""


def test_labels_never_claim_mastery():
    for level in ["auto_tracked", "self_reported", "recording_submitted", "ai_analyzed"]:
        text = activity_label(level).lower()
        assert "master" not in text and "passed" not in text and "complete" not in text


def test_missing_assessment_is_stated_explicitly():
    assert activity_label("") == "No performance assessment"
    assert activity_label("nonsense") == "No performance assessment"


def test_auto_tracked_label_says_recorded_not_practised():
    assert activity_label("auto_tracked") == "Practice activity recorded"


# --- percentages -------------------------------------------------------------------------


def test_completion_percentage_is_weighted_by_required_minutes():
    assert completion_percentage([(15, True), (20, False)]) == 43
    assert completion_percentage([(15, True), (20, True)]) == 100
    assert completion_percentage([(15, False), (20, False)]) == 0


def test_untimed_steps_are_weighted_equally():
    assert completion_percentage([(0, True), (0, False)]) == 50


def test_no_steps_is_zero_not_an_error():
    assert completion_percentage([]) == 0
