"""Dashboards must not let a confirmation read as measured practice.

Verification item 5 of the 2026-12-22 request, for the parts that are pure computation. The
database-backed half (what a teacher, a student and a school administrator can actually *see*) is in
edu/tests/run_edu_013_upgrade.py, because only a real policy can answer that.

Scope note, stated rather than quietly skipped: there are no music-school practice reports to check.
By decision D4 a school administrator sees participation only, and their evidence query returns zero
rows under RLS. Institutional progress reporting is a Phase 4 item and is not built, so there is
nothing there that could misrepresent measured practice yet. What is asserted below is the teacher
dashboard, the student dashboard and the per-assignment reporting that do exist.
"""

from __future__ import annotations

from datetime import date

import edu_minutes
import edu_program_ui as ui
import edu_activity_registry as registry

ASSIGNMENT = "c0000000-0000-4000-8000-000000000001"


def _rows() -> list[dict]:
    """One real measured pass, two confirmations, one self-report. A realistic mixed day."""
    return [
        {"level": edu_minutes.AUTO_TRACKED, "source": "audio_pass_finished",
         "assignment_id": ASSIGNMENT, "observed_at": "2026-12-22T10:00:00+00:00",
         "metrics": {"credited_seconds": 1200, "signal": "audio_pass_finished"}},
        {"level": edu_minutes.CONFIRMED_UNTIMED, "source": "composition_saved",
         "assignment_id": ASSIGNMENT, "observed_at": "2026-12-22T10:30:00+00:00",
         "metrics": {"carries_duration": False, "signal": "composition_saved"}},
        {"level": edu_minutes.CONFIRMED_UNTIMED, "source": "song_coaching_used",
         "assignment_id": ASSIGNMENT, "observed_at": "2026-12-22T10:40:00+00:00",
         "metrics": {"carries_duration": False, "signal": "song_coaching_used"}},
        {"level": edu_minutes.SELF_REPORTED, "source": "practice_log",
         "assignment_id": ASSIGNMENT, "observed_at": "2026-12-22T11:00:00+00:00",
         "metrics": {"minutes": 25}},
    ]


def test_a_mixed_day_reports_measured_and_confirmed_as_different_things():
    day = edu_minutes.day_rollup(date(2026, 12, 22), _rows(), assigned_minutes=90)
    detail = day.reconciliation.as_dict()

    # Twenty measured minutes from the one pass. The two confirmations add nothing to it.
    assert detail["measured_minutes"] == 20, detail
    assert sum(day.confirmations.values()) == 2, day.confirmations

    # And the confirmations are not silently dropped either -- suppressed minutes, visible evidence.
    assert set(day.confirmations) == {"composition_saved", "song_coaching_used"}


def test_adding_confirmations_never_moves_the_measured_figure():
    """The property that matters, stated as a comparison rather than a fixed number."""
    base = _rows()
    measured_before = edu_minutes.day_rollup(date(2026, 12, 22), base).reconciliation.measured

    noisy = base + [
        {"level": edu_minutes.CONFIRMED_UNTIMED, "source": "mission_started",
         "assignment_id": ASSIGNMENT, "observed_at": "2026-12-22T12:00:00+00:00",
         # credited_seconds deliberately present, as the owner asked be tested
         "metrics": {"credited_seconds": 5400, "signal": "mission_started"}}
        for _ in range(20)
    ]
    measured_after = edu_minutes.day_rollup(date(2026, 12, 22), noisy).reconciliation.measured

    assert measured_after == measured_before == 20
    assert edu_minutes.day_rollup(date(2026, 12, 22), noisy).reconciliation.credited == \
        edu_minutes.day_rollup(date(2026, 12, 22), base).reconciliation.credited


def test_every_level_a_teacher_can_see_has_its_own_words():
    labels = edu_minutes.LEVEL_LABELS
    for level in (edu_minutes.AUTO_TRACKED, edu_minutes.CONFIRMED_UNTIMED,
                  edu_minutes.SELF_REPORTED):
        assert level in labels, level
    assert len(set(labels.values())) == len(labels), "two levels share a label"
    # The one that matters most: measured and confirmed must not both read as measured.
    assert labels[edu_minutes.AUTO_TRACKED] != labels[edu_minutes.CONFIRMED_UNTIMED]
    assert "easure" in labels[edu_minutes.AUTO_TRACKED]
    assert "not timed" in labels[edu_minutes.CONFIRMED_UNTIMED].lower()


def test_each_confirmation_signal_can_be_described_without_claiming_duration():
    for name, signal in registry.SIGNALS.items():
        text = edu_minutes.describe_confirmation(name)
        assert text and text != name, name
        if not signal.credits_minutes:
            lowered = text.lower()
            assert "minute" not in lowered or "not" in lowered, (name, text)


def test_the_four_evidence_captions_remain_mutually_distinguishable():
    captions = {a.key: ui.evidence_caption(a) for a in registry.ACTIVITIES}
    measured = {k for k, v in captions.items() if v.startswith("Automatically measured")}
    confirmed = {k for k, v in captions.items() if v.startswith("Confirmed, but not timed:")}
    reported = {k for k, v in captions.items() if v.startswith("Student-reported")}

    assert confirmed == {"song_aware_coaching", "practice_mission", "composition"}
    assert measured == {"key_cycling", "backing_track", "practice_melody"}
    # The guarded one is distinguishable from the two unguarded ones even within "measured",
    # because "measured" and "measured only when practised a particular way" are different claims.
    guarded = {k for k in measured if "with a limit" in captions[k]}
    assert guarded == {"practice_melody"}, guarded
    assert measured | confirmed | reported == {a.key for a in registry.ACTIVITIES}
    assert not (measured & confirmed) and not (confirmed & reported)
    for key in confirmed:
        assert "student-reported" in captions[key].lower(), key
