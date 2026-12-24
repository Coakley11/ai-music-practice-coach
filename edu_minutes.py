"""Practice minutes: what was assigned, what was measured, what was reported, and what counts.

This is the module behind the teacher's dashboard figures, and it is where the owner's
double-counting requirement is actually enforced:

    "if a student completes 90 minutes of assigned activities and subsequently enters those same 90
     minutes into a practice log, the system must not report 180 minutes."

It is deliberately pure -- it takes evidence rows and returns totals, with no database and no
session. That is what lets the reconciliation rule be tested directly instead of inferred from a
dashboard screenshot.

Four rules hold everywhere in here.

**Only two levels carry minutes.** ``auto_tracked`` carries measured time; ``self_reported`` carries
asserted time. A submitted recording, an AI analysis and a teacher's review are evidence *about*
practice, not a quantity of it -- adding them to a duration would be inventing time. So they are
counted as events and never as minutes.

**Measured and reported are never added blind.** Reported minutes for a step are reconciled against
what was already measured for that same step on that same day, and only the excess is added. A
student who practises 20 measured minutes and reports 20 minutes has done 20, not 40.

**The method travels with the number.** Every total states how it was produced, because a figure
like "215 minutes" is a claim about a person and a later reader must be able to see what it rests
on.

**Lesson time is not homework.** Activity done with the teacher present is recorded, and kept out of
the homework rollup, so a lesson is not counted twice as practice the student did alone.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Any, Iterable, Mapping, Sequence

AUTO_TRACKED = "auto_tracked"
SELF_REPORTED = "self_reported"
RECORDING_SUBMITTED = "recording_submitted"
AI_ANALYZED = "ai_analyzed"
TEACHER_REVIEWED = "teacher_reviewed"
#: Seen, but not timed. Deliberately absent from DURATION_LEVELS below.
CONFIRMED_UNTIMED = "confirmed_untimed"

#: The only two levels that may contribute a duration. The rest are events about practice.
DURATION_LEVELS: frozenset[str] = frozenset({AUTO_TRACKED, SELF_REPORTED})

#: ``confirmed_untimed`` is excluded from DURATION_LEVELS on purpose, and that exclusion is the
#: whole mechanism: ``row_minutes`` returns 0.0 for any level outside the set before it ever looks
#: at ``metrics``. A confirmation therefore cannot contribute minutes even if a caller mistakenly
#: attaches ``credited_seconds`` to one, which is a stronger guarantee than trusting every call site
#: to leave the key out.

#: Evidence recorded while the teacher was present. Kept out of homework totals.
SCOPE_LESSON = "lesson"
SCOPE_HOMEWORK = "homework"

LEVEL_LABELS: dict[str, str] = {
    AUTO_TRACKED: "Measured by the application",
    CONFIRMED_UNTIMED: "Confirmed by the application, not timed",
    SELF_REPORTED: "Reported by the student",
    RECORDING_SUBMITTED: "Recording submitted",
    AI_ANALYZED: "AI-assisted assessment",
    TEACHER_REVIEWED: "Teacher reviewed",
}

#: What a measured minute does and does not establish. Shown wherever measured time is shown.
MEASURED_MEANS = (
    "Time the application observed: accompaniment audio reached the end of a pass. "
    "It is not evidence that the student played their instrument, and says nothing about how it "
    "sounded."
)
REPORTED_MEANS = "Practice the student reported. The application did not observe it."
RECONCILED_METHOD = (
    "Measured minutes, plus only the reported minutes that exceed what was already measured for "
    "the same activity on the same day. Overlapping time is counted once."
)


# --- reading a row ----------------------------------------------------------------------------

def _as_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str) and value:
        try:
            return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
        except ValueError:
            return None
    return None


def _metrics(row: Mapping[str, Any]) -> Mapping[str, Any]:
    metrics = row.get("metrics")
    return metrics if isinstance(metrics, Mapping) else {}


def row_minutes(row: Mapping[str, Any]) -> float:
    """The duration a single evidence row contributes. Zero for levels that carry no duration."""
    level = str(row.get("level") or "")
    if level not in DURATION_LEVELS:
        return 0.0
    metrics = _metrics(row)
    if level == AUTO_TRACKED:
        seconds = metrics.get("credited_seconds")
        if seconds is None:
            return 0.0
        try:
            return max(0.0, float(seconds) / 60.0)
        except (TypeError, ValueError):
            return 0.0
    minutes = metrics.get("minutes")
    try:
        return max(0.0, float(minutes or 0))
    except (TypeError, ValueError):
        return 0.0


def row_scope(row: Mapping[str, Any]) -> str:
    """Homework unless the evidence says it was done in a lesson."""
    scope = str(_metrics(row).get("scope") or row.get("scope") or "").lower()
    return SCOPE_LESSON if scope == SCOPE_LESSON else SCOPE_HOMEWORK


def _bucket_key(row: Mapping[str, Any]) -> tuple[str, str]:
    """What a reported duration is reconciled against: the same step, or the same assignment when
    the report is not step-specific."""
    return (str(row.get("assignment_id") or ""), str(row.get("step_id") or ""))


# --- the reconciliation -------------------------------------------------------------------------

@dataclass(frozen=True)
class Reconciliation:
    """One day's minutes for one student, with the overlap taken out exactly once."""

    measured: int = 0
    reported: int = 0
    reported_counted: int = 0
    overlap_removed: int = 0
    lesson: int = 0

    @property
    def credited(self) -> int:
        """Homework minutes that may be reported to a teacher as practice done."""
        return self.measured + self.reported_counted

    @property
    def method(self) -> str:
        return RECONCILED_METHOD

    def as_dict(self) -> dict[str, Any]:
        return {
            "measured_minutes": self.measured,
            "reported_minutes": self.reported,
            "reported_counted_minutes": self.reported_counted,
            "overlap_removed_minutes": self.overlap_removed,
            "lesson_minutes": self.lesson,
            "credited_minutes": self.credited,
            "method": self.method,
        }


def reconcile(rows: Iterable[Mapping[str, Any]]) -> Reconciliation:
    """Measured and reported minutes for one period, with overlap counted once.

    The rule, per step: a student's reported minutes for a step are reduced by the minutes already
    measured for that same step. Reporting 20 minutes of Key Cycling the application already saw 20
    minutes of adds nothing; reporting 30 adds 10. A report with no step -- "I practised for an
    hour" -- is reconciled against the whole assignment.
    """
    measured_by_bucket: dict[tuple[str, str], float] = {}
    reported_by_bucket: dict[tuple[str, str], float] = {}
    measured_by_assignment: dict[str, float] = {}
    lesson_total = 0.0

    for row in rows:
        minutes = row_minutes(row)
        if minutes <= 0:
            continue
        if row_scope(row) == SCOPE_LESSON:
            lesson_total += minutes
            continue
        level = str(row.get("level") or "")
        bucket = _bucket_key(row)
        if level == AUTO_TRACKED:
            measured_by_bucket[bucket] = measured_by_bucket.get(bucket, 0.0) + minutes
            assignment = bucket[0]
            measured_by_assignment[assignment] = measured_by_assignment.get(assignment, 0.0) + minutes
        elif level == SELF_REPORTED:
            reported_by_bucket[bucket] = reported_by_bucket.get(bucket, 0.0) + minutes

    measured_total = sum(measured_by_bucket.values())
    reported_total = sum(reported_by_bucket.values())

    counted = 0.0
    for bucket, reported in reported_by_bucket.items():
        assignment, step_id = bucket
        if step_id:
            already = measured_by_bucket.get(bucket, 0.0)
        else:
            # An assignment-wide report is reconciled against everything measured for it.
            already = measured_by_assignment.get(assignment, 0.0)
        counted += max(0.0, reported - already)

    return Reconciliation(
        measured=int(round(measured_total)),
        reported=int(round(reported_total)),
        reported_counted=int(round(counted)),
        overlap_removed=int(round(reported_total - counted)),
        lesson=int(round(lesson_total)),
    )


# --- rollups ----------------------------------------------------------------------------------

@dataclass
class DayRollup:
    day: date
    assigned_minutes: int = 0
    reconciliation: Reconciliation = field(default_factory=Reconciliation)
    events: dict[str, int] = field(default_factory=dict)
    #: Automatically observed facts carrying no duration, by signal name.
    confirmations: dict[str, int] = field(default_factory=dict)

    @property
    def credited_minutes(self) -> int:
        return self.reconciliation.credited

    @property
    def remaining_minutes(self) -> int:
        return max(0, self.assigned_minutes - self.credited_minutes)

    @property
    def duration_target_met(self) -> bool:
        """Whether the assigned duration was reached. **Not** whether the work was satisfactory --
        a required review or recording is a separate question, deliberately."""
        return self.assigned_minutes > 0 and self.credited_minutes >= self.assigned_minutes

    def summary(self) -> str:
        """The owner's dashboard wording: assigned, recorded, remaining."""
        if not self.assigned_minutes:
            if not self.credited_minutes:
                return "No practice assigned"
            return f"Recorded: {self.credited_minutes} minutes (none assigned)"
        if self.duration_target_met:
            return (f"Assigned: {self.assigned_minutes} minutes. "
                    f"Recorded: {self.credited_minutes} minutes. Daily duration target met.")
        return (f"Assigned: {self.assigned_minutes} minutes. "
                f"Recorded: {self.credited_minutes} minutes. "
                f"Remaining: {self.remaining_minutes} minutes.")


@dataclass
class PeriodRollup:
    start: date
    end: date
    days: list[DayRollup] = field(default_factory=list)

    @property
    def assigned_minutes(self) -> int:
        return sum(d.assigned_minutes for d in self.days)

    @property
    def measured_minutes(self) -> int:
        return sum(d.reconciliation.measured for d in self.days)

    @property
    def reported_minutes(self) -> int:
        return sum(d.reconciliation.reported_counted for d in self.days)

    @property
    def lesson_minutes(self) -> int:
        return sum(d.reconciliation.lesson for d in self.days)

    @property
    def credited_minutes(self) -> int:
        return sum(d.credited_minutes for d in self.days)

    @property
    def remaining_minutes(self) -> int:
        return max(0, self.assigned_minutes - self.credited_minutes)

    @property
    def days_target_met(self) -> int:
        return sum(1 for d in self.days if d.duration_target_met)

    @property
    def confirmations(self) -> dict[str, int]:
        """Automatically observed facts with no duration, across the period."""
        totals: dict[str, int] = {}
        for day in self.days:
            for name, count in day.confirmations.items():
                totals[name] = totals.get(name, 0) + count
        return totals

    def summary(self) -> str:
        return (f"Assigned: {self.assigned_minutes} minutes. "
                f"Recorded: {self.credited_minutes} minutes. "
                f"Remaining: {self.remaining_minutes} minutes.")

    def breakdown(self) -> dict[str, Any]:
        """Measured and reported stated apart, never as one number."""
        return {
            "measured_minutes": self.measured_minutes,
            "measured_means": MEASURED_MEANS,
            "reported_minutes": self.reported_minutes,
            "reported_means": REPORTED_MEANS,
            "credited_minutes": self.credited_minutes,
            "credited_method": RECONCILED_METHOD,
            "lesson_minutes": self.lesson_minutes,
            "lesson_note": "Practised with the teacher present; not counted as homework.",
        }


def _event_counts(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    """Levels that are events rather than durations, counted as events."""
    counts: dict[str, int] = {}
    for row in rows:
        level = str(row.get("level") or "")
        if level and level not in DURATION_LEVELS:
            counts[level] = counts.get(level, 0) + 1
    return counts


def is_engagement(row: Mapping[str, Any]) -> bool:
    """An automatically observed fact that carries no duration.

    The coach built a plan, a composition was saved, a mission was started. These are real -- the
    application saw them -- but they answer "did they do this?", never "for how long?". They are
    counted as confirmations and must never reach a minute total.
    """
    level = str(row.get("level") or "")
    if level == CONFIRMED_UNTIMED:
        return True
    # Rows banked before the confirmed_untimed level existed were stored as auto_tracked with
    # carries_duration false. They are still read back here so old evidence keeps its meaning.
    if level != AUTO_TRACKED:
        return False
    metrics = _metrics(row)
    if metrics.get("carries_duration") is False:
        return True
    return metrics.get("credited_seconds") in (None, 0) and bool(metrics.get("signal"))


def _confirmation_counts(rows: Iterable[Mapping[str, Any]]) -> dict[str, int]:
    counts: dict[str, int] = {}
    for row in rows:
        if is_engagement(row):
            name = str(_metrics(row).get("signal") or row.get("source") or "observed")
            counts[name] = counts.get(name, 0) + 1
    return counts


#: What each engagement signal establishes, for a teacher reading a confirmation.
CONFIRMATION_LABELS: dict[str, str] = {
    "song_coaching_used": "The coach built a practice plan for this song",
    "composition_saved": "A composition was saved to the library",
    "mission_started": "A mission was started (begun, not finished)",
}


def describe_confirmation(signal: str) -> str:
    try:
        import edu_activity_registry as registry
        declared = registry.SIGNALS.get(str(signal))
        if declared is not None:
            return CONFIRMATION_LABELS.get(str(signal)) or declared.means
    except Exception:                                   # noqa: BLE001
        pass
    return CONFIRMATION_LABELS.get(str(signal), str(signal).replace("_", " "))


def day_rollup(day: date, rows: Iterable[Mapping[str, Any]], *,
               assigned_minutes: int = 0) -> DayRollup:
    rows = list(rows)
    return DayRollup(day=day, assigned_minutes=int(assigned_minutes),
                     reconciliation=reconcile(rows), events=_event_counts(rows),
                     confirmations=_confirmation_counts(rows))


def period_rollup(start: date, end: date, evidence_rows: Iterable[Mapping[str, Any]], *,
                  assigned_by_day: Mapping[date, int] | None = None) -> PeriodRollup:
    """One rollup per day between ``start`` and ``end`` inclusive.

    Every day in the range appears, including days with nothing on them, because "Friday: assigned
    90, recorded 45" is only legible beside the days that were met.
    """
    assigned = dict(assigned_by_day or {})
    by_day: dict[date, list[Mapping[str, Any]]] = {}
    for row in evidence_rows:
        observed = _as_date(row.get("observed_at"))
        if observed is None or observed < start or observed > end:
            continue
        by_day.setdefault(observed, []).append(row)

    days: list[DayRollup] = []
    cursor = start
    while cursor <= end:
        days.append(day_rollup(cursor, by_day.get(cursor, ()),
                               assigned_minutes=int(assigned.get(cursor, 0))))
        cursor += timedelta(days=1)
    return PeriodRollup(start=start, end=end, days=days)


def week_bounds(any_day: date) -> tuple[date, date]:
    """Monday to Sunday containing ``any_day``. The owner's examples are Monday-based weeks."""
    monday = any_day - timedelta(days=any_day.weekday())
    return monday, monday + timedelta(days=6)


def week_rollup(any_day: date, evidence_rows: Iterable[Mapping[str, Any]], *,
                assigned_by_day: Mapping[date, int] | None = None) -> PeriodRollup:
    start, end = week_bounds(any_day)
    return period_rollup(start, end, evidence_rows, assigned_by_day=assigned_by_day)


# --- requirement satisfaction, kept separate from duration ---------------------------------------

@dataclass(frozen=True)
class RequirementState:
    """Whether an assignment's completion rule is satisfied.

    Deliberately independent of duration. The owner was explicit: "A student reaching the assigned
    duration should not automatically be marked as having satisfied a required musical assessment or
    teacher review." So a day can read "90 of 90 minutes" and "review outstanding" at once, and
    neither statement softens the other.
    """

    duration_met: bool
    recording_required: bool = False
    recording_present: bool = False
    review_required: bool = False
    review_present: bool = False
    ai_required: bool = False
    ai_present: bool = False

    @property
    def outstanding(self) -> tuple[str, ...]:
        missing = []
        if self.recording_required and not self.recording_present:
            missing.append("recording")
        if self.ai_required and not self.ai_present:
            missing.append("AI assessment")
        if self.review_required and not self.review_present:
            missing.append("teacher review")
        return tuple(missing)

    @property
    def complete(self) -> bool:
        return self.duration_met and not self.outstanding

    def summary(self) -> str:
        if self.complete:
            return "Complete"
        bits = []
        if not self.duration_met:
            bits.append("duration not yet met")
        bits.extend(f"{item} outstanding" for item in self.outstanding)
        return "; ".join(bits).capitalize()


def requirement_state(completion_rule: Mapping[str, Any], rows: Iterable[Mapping[str, Any]], *,
                      duration_met: bool) -> RequirementState:
    levels = {str(r.get("level") or "") for r in rows}
    rule = completion_rule or {}
    return RequirementState(
        duration_met=bool(duration_met),
        recording_required=bool(rule.get("require_recording")),
        recording_present=RECORDING_SUBMITTED in levels,
        review_required=bool(rule.get("require_teacher_review")),
        review_present=TEACHER_REVIEWED in levels,
        ai_required=bool(rule.get("require_ai_report")),
        ai_present=AI_ANALYZED in levels,
    )


# --- per-activity detail, so a teacher can look past the total -------------------------------

@dataclass
class ActivityRollup:
    activity_kind: str
    label: str
    assigned_minutes: int
    reconciliation: Reconciliation
    settings_activity: list[dict[str, Any]] = field(default_factory=list)

    @property
    def credited_minutes(self) -> int:
        return self.reconciliation.credited


def activity_rollups(steps: Sequence[Mapping[str, Any]],
                     evidence_rows: Iterable[Mapping[str, Any]]) -> list[ActivityRollup]:
    """"The teacher should be able to examine the individual activities rather than seeing only a
    total number of minutes."""
    import edu_activity_registry as registry

    rows = list(evidence_rows)
    by_step: dict[str, list[Mapping[str, Any]]] = {}
    for row in rows:
        by_step.setdefault(str(row.get("step_id") or ""), []).append(row)

    out: list[ActivityRollup] = []
    for step in steps:
        step_id = str(step.get("id") or "")
        kind = str(step.get("activity_kind") or "")
        try:
            label = registry.get(kind).label
        except ValueError:
            label = kind.replace("_", " ").title()
        step_rows = by_step.get(step_id, [])
        comparisons = [
            dict(_metrics(r).get("settings_activity") or {})
            for r in step_rows if _metrics(r).get("settings_activity")
        ]
        # Prefer the step's own minutes. Reading only requirements['minutes'] reported zero for
        # every activity that declares no 'minutes' requirement -- Lead Sheet and Composition among
        # them -- so a real 20-minute block showed as "0 assigned".
        assigned = int(step.get("minutes") or 0) or int(
            (step.get("requirements") or {}).get("minutes") or 0)
        out.append(ActivityRollup(
            activity_kind=kind,
            label=label,
            assigned_minutes=assigned,
            reconciliation=reconcile(step_rows),
            settings_activity=comparisons,
        ))
    return out
