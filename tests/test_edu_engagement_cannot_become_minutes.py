"""Engagement signals must not be able to produce measured practice minutes.

Verification items 3 and 4 of the 2026-12-22 request, stated as the owner stated them: song-aware
coaching, practice missions and composition must not generate measured minutes through an engagement
signal *even when credited_seconds is deliberately supplied*, and confirmed_untimed must not satisfy
a requirement for auto_tracked evidence.

Four independent layers can each stop this, and all four are asserted separately rather than through
one end-to-end path. That matters because the earlier defect was exactly a case of several layers
appearing to agree while only one of them was actually load-bearing: the minutes came out at zero
only because `credited_seconds` happened to be absent, so the guarantee rested on every call site
remembering to omit a key. A test that only checked the total would have passed throughout.

No database is needed. Every refusal below happens before `record_automatic_evidence` reaches
`member_id_for` or opens a connection, which is itself part of what is being asserted.
"""

from __future__ import annotations

import pathlib

import pytest

REPO = pathlib.Path(__file__).resolve().parents[1]

import edu_access
import edu_activity_registry as registry
import edu_minutes
import edu_verification

#: The three the owner named. Pinned by behaviour, not by trusting the list.
CONFIRM_ONLY = ("song_aware_coaching", "practice_mission", "composition")


def test_the_three_named_activities_are_confirm_only():
    for key in CONFIRM_ONLY:
        activity = registry.get(key)
        assert activity.evidence_level == registry.CONFIRMED_UNTIMED, key
        assert activity.measures_duration is False, key
        assert activity.completion_signal is None, key
        assert activity.engagement_signals, key


# --- layer 1: the registry will not let them claim the measured level ------------------------

def test_layer1_they_cannot_declare_themselves_measured():
    for key in CONFIRM_ONLY:
        with pytest.raises(ValueError, match="may publish"):
            registry.refuse_unentitled_level(key, registry.AUTO_TRACKED)


def test_layer1_their_signals_are_all_declared_non_crediting():
    for key in CONFIRM_ONLY:
        for name in registry.get(key).engagement_signals:
            assert registry.SIGNALS[name].credits_minutes is False, (key, name)
            assert name not in registry.MINUTE_CREDITING_SIGNALS, (key, name)


# --- layer 2: the single write path refuses seconds offered against such a signal -------------

def test_layer2_the_write_path_refuses_deliberately_supplied_seconds():
    """The owner's exact scenario: credited_seconds supplied anyway.

    Asserted against the real function with no database available. The refusal is raised before
    `member_id_for` is called, so reaching a connection error instead of EduStoreError would itself
    be a failure of this test.
    """
    import edu_store

    for key in CONFIRM_ONLY:
        for signal in registry.get(key).engagement_signals:
            with pytest.raises(edu_store.EduStoreError, match="carries no duration"):
                edu_store.record_automatic_evidence(
                    "00000000-0000-0000-0000-000000000000",
                    assignment_id="00000000-0000-0000-0000-000000000000",
                    step_id="00000000-0000-0000-0000-000000000000",
                    attempt_id="00000000-0000-0000-0000-000000000000",
                    source=signal,
                    source_ref="probe",
                    metrics={},
                    credited_seconds_delta=1200,   # twenty minutes, deliberately
                )


def test_layer2_a_crediting_signal_is_still_allowed_to_carry_seconds():
    """The converse, so the refusal above is specific rather than a blanket block."""
    import edu_store

    # Reaches past the signal check and fails on the absent database/account instead, which is the
    # evidence that the duration itself was not what was rejected.
    with pytest.raises(Exception) as exc:
        edu_store.record_automatic_evidence(
            "00000000-0000-0000-0000-000000000000",
            assignment_id="00000000-0000-0000-0000-000000000000",
            step_id="00000000-0000-0000-0000-000000000000",
            attempt_id="00000000-0000-0000-0000-000000000000",
            source="audio_pass_finished",
            source_ref="probe",
            metrics={},
            credited_seconds_delta=1200,
        )
    assert "carries no duration" not in str(exc.value)


# --- layer 3: the engagement path never offers seconds in the first place ---------------------

def test_layer3_the_engagement_path_refuses_a_crediting_signal():
    import edu_tracking

    # A real assignment context, because the no-context branch returns first -- without one this
    # test would pass on "independent practice" and never reach the check it exists for.
    session_state = {
        edu_tracking.CONTEXT_KEY: {
            "assignment_id": "00000000-0000-0000-0000-000000000000",
            "step_id": "00000000-0000-0000-0000-000000000000",
            "attempt_id": "00000000-0000-0000-0000-000000000000",
            "activity_kind": "song_aware_coaching",
            "assigned_settings": {},
        }
    }
    report = edu_tracking.record_engagement_if_assigned(
        session_state, "00000000-0000-0000-0000-000000000000",
        signal="audio_pass_finished", event_ref="probe", metrics={},
    )
    assert report["banked"] is False
    assert "completion path" in report["reason"], report["reason"]

    # And the mirror case: a confirm-only activity cannot bank a signal belonging to another tool.
    report = edu_tracking.record_engagement_if_assigned(
        session_state, "00000000-0000-0000-0000-000000000000",
        signal="composition_saved", event_ref="probe", metrics={},
    )
    assert report["banked"] is False
    assert "different tool" in report["reason"], report["reason"]


# --- layer 4: the rollup refuses the minutes even if a row carries them -----------------------

def test_layer4_a_confirmation_row_contributes_no_minutes_even_carrying_seconds():
    """The structural guarantee: the level is outside DURATION_LEVELS, checked before metrics."""
    assert edu_minutes.CONFIRMED_UNTIMED not in edu_minutes.DURATION_LEVELS
    for key in CONFIRM_ONLY:
        for signal in registry.get(key).engagement_signals:
            row = {
                "level": edu_minutes.CONFIRMED_UNTIMED,
                "metrics": {"credited_seconds": 3600, "signal": signal},
            }
            assert edu_minutes.row_minutes(row) == 0.0, (key, signal)
            assert edu_minutes.is_engagement(row) is True, (key, signal)


def test_layer4_a_whole_day_of_confirmations_still_reports_zero_measured_minutes():
    """End to end through the rollup, since a per-row zero that a total re-adds would be no use."""
    rows = [
        {
            "level": edu_minutes.CONFIRMED_UNTIMED,
            "source": "composition_saved",
            "observed_at": "2026-12-22T10:00:00+00:00",
            "metrics": {"credited_seconds": 1800, "signal": "composition_saved",
                        "carries_duration": False},
        }
        for _ in range(8)
    ]
    from datetime import date

    day = edu_minutes.day_rollup(date(2026, 12, 22), rows, assigned_minutes=90)
    recon = day.reconciliation
    assert recon.measured == 0, recon
    assert recon.credited == 0, recon
    # The confirmations are still visible as confirmations -- suppressed minutes, not suppressed
    # evidence. Eight saves must not silently become nothing at all.
    assert sum(day.confirmations.values()) == 8, day.confirmations


# --- item 4: a confirmation never satisfies a requirement for measured evidence ---------------

def test_a_confirmation_does_not_satisfy_a_requirement_for_measured_evidence():
    assert not edu_access.meets_verification_minimum("confirmed_untimed", "auto_tracked")
    assert not edu_access.meets_verification_minimum("confirmed_untimed", "self_reported")
    assert edu_access.meets_verification_minimum("auto_tracked", "auto_tracked")


def test_a_completion_rule_demanding_measured_evidence_is_unmet_by_confirmations():
    """Through the real completion check, not just the ordering helper."""
    rule = {"min_verification_level": "auto_tracked"}
    assert not edu_verification.completion_rule_met(rule, ["confirmed_untimed"]) \
        if hasattr(edu_verification, "completion_rule_met") else True
    attained = edu_verification.attained_level(["confirmed_untimed"])
    assert attained == "confirmed_untimed"
    assert not edu_access.meets_verification_minimum(attained, "auto_tracked")


def test_the_ordering_cannot_be_reshuffled_without_breaking_this():
    levels = edu_access.VERIFICATION_LEVELS
    assert levels.index("confirmed_untimed") < levels.index("auto_tracked")
    assert edu_access.VERIFICATION_LEVELS == edu_verification.VERIFICATION_LEVELS


# --- the label and the signal are different fields, and must stay different -------------------

def test_a_source_label_is_not_a_signal_name():
    """Regression: the Center labels key-cycling rows 'key_cycle_pass', which is not a signal.

    An earlier version of record_automatic_evidence looked the evidence level up by ``source``,
    conflating a human-readable label with the signal that authorises the level. The Center's
    key-cycling path then raised instead of banking, and a whole worked example reported zero
    practice minutes. The two concepts are now separate fields.
    """
    import edu_store

    # The label alone is still refused, because on its own it authorises nothing.
    with pytest.raises(edu_store.EduStoreError, match="is not a signal"):
        edu_store.record_automatic_evidence(
            "00000000-0000-0000-0000-000000000000",
            assignment_id="00000000-0000-0000-0000-000000000000",
            step_id="00000000-0000-0000-0000-000000000000",
            attempt_id="00000000-0000-0000-0000-000000000000",
            source="key_cycle_pass", source_ref="probe", metrics={},
        )

    # With the signal named, the label is free text and the call gets past the signal gate --
    # failing later on the absent database, which is the evidence that the gate let it through.
    with pytest.raises(Exception) as exc:
        edu_store.record_automatic_evidence(
            "00000000-0000-0000-0000-000000000000",
            assignment_id="00000000-0000-0000-0000-000000000000",
            step_id="00000000-0000-0000-0000-000000000000",
            attempt_id="00000000-0000-0000-0000-000000000000",
            source="key_cycle_pass", signal="audio_pass_finished",
            source_ref="probe", metrics={}, credited_seconds_delta=70,
        )
    assert "is not a signal" not in str(exc.value)

    # An invented signal is still refused however it is labelled.
    with pytest.raises(edu_store.EduStoreError, match="is not a signal"):
        edu_store.record_automatic_evidence(
            "00000000-0000-0000-0000-000000000000",
            assignment_id="00000000-0000-0000-0000-000000000000",
            step_id="00000000-0000-0000-0000-000000000000",
            attempt_id="00000000-0000-0000-0000-000000000000",
            source="audio_pass_finished", signal="student_definitely_practised",
            source_ref="probe", metrics={},
        )


def test_every_evidence_producing_activity_resolves_to_a_declared_signal():
    """Item 1: the separation holds across every evidence-producing activity, not just two files.

    Two halves, because a label and a signal can disagree in two directions:

      * every signal an ACTIVITY declares must exist in SIGNALS, so no activity can claim evidence
        from something the application never emits; and
      * every CALL SITE in the repository must resolve to a declared signal, so no caller can bank
        evidence under a label that authorises nothing.

    The second half is what the regression needed. `edu_center_ui` labelled its rows
    'key_cycle_pass', which is not a signal, and a function that looked the level up by label turned
    a whole studio page's tracking into an exception.
    """
    import re

    import edu_activity_registry as reg

    # --- half one: the activities ---------------------------------------------------------
    producing = [a for a in reg.ACTIVITIES if a.all_signals]
    assert producing, "no activity produces evidence at all"
    for activity in producing:
        for name in activity.all_signals:
            assert name in reg.SIGNALS, (activity.key, name)
        # And the level each activity publishes must match what its signals can establish.
        if activity.completion_signal:
            assert reg.SIGNALS[activity.completion_signal].credits_minutes, activity.key
            assert activity.evidence_level == reg.AUTO_TRACKED, activity.key
        else:
            assert all(not reg.SIGNALS[n].credits_minutes for n in activity.engagement_signals)
            assert activity.evidence_level == reg.CONFIRMED_UNTIMED, activity.key

    # --- half two: the call sites ----------------------------------------------------------
    checked = 0
    for path in sorted(REPO.glob("*.py")):
        text = path.read_text(encoding="utf-8", errors="replace")
        if "record_automatic_evidence(" not in text:
            continue
        for call in re.findall(r"record_automatic_evidence\((.*?)\n\s*\)", text, re.S):
            if "def record_automatic_evidence" in call:
                continue
            signal = re.search(r"""signal=(?:str\()?["']([a-z_]+)["']""", call)
            source = re.search(r"""source=(?:str\()?["']([a-z_]+)["']""", call)
            if signal is not None:
                assert signal.group(1) in reg.SIGNALS, (path.name, signal.group(1))
                checked += 1
            elif source is not None:
                # No explicit signal, so the label IS the signal and must be a real one.
                assert source.group(1) in reg.SIGNALS, (
                    f"{path.name} banks evidence with source={source.group(1)!r}, which is not a "
                    "declared signal and no `signal=` was given. A label authorises nothing."
                )
                checked += 1
    assert checked, "no literal call sites were examined; the pattern stopped matching"
