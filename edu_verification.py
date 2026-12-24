"""Credited active practice time, the six verification levels, and completion.

This is the honest-accounting module. The requirement it serves: *"Simply leaving a backing track
playing should not be represented as proof that a student actually played their instrument"*, and
distinguishing active practice from idle application time **without intrusive monitoring**.

The application already takes this position. ``music_activity.observe_backing_practice`` records that
a backing session began and says, in its own comment, *"Counts/duration are deliberately omitted: a
mount is not a completed pass."* Nothing here relaxes that. What it adds is a way to credit time that
the app can actually stand behind.

What counts
-----------
1. **Completed passes.** When audio reaches the end of a pass the app knows it
   (``backing_key_cycle.note_backing_pass_finished`` with ``audio_ended::<token>``) and it knows the
   arrangement exactly, so the elapsed musical time is *computed*, not estimated.
2. **Interaction-bracketed windows.** A span between two real events counts only if it both opens and
   closes with an event and is no longer than the idle cutoff. A window that ends in silence is
   truncated at its last event, not at the page close.

What never counts: a mounted-but-unfinished pass, a page left open, a span longer than the cutoff, or
any inference from the microphone, the keyboard, the screen or the camera. None of those signals are
read, now or later.

Nothing here touches the database or Streamlit; it is arithmetic over observed facts so that it can
be tested exhaustively.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

#: Default cutoff for an interaction-bracketed window. Server-side configuration in the real system;
#: a constant here only so the model has a documented default.
DEFAULT_IDLE_CUTOFF_SECONDS = 300

#: Events that are real evidence a person acted. Page views are NOT in this set: presence is not
#: practice.
INTERACTION_EVENTS: frozenset[str] = frozenset(
    {
        "transport_play",
        "transport_stop",
        "pass_finished",
        "key_cycle_advanced",
        "loop_changed",
        "scope_changed",
        "section_changed",
        "key_changed",
        "tempo_changed",
        "recording_started",
        "recording_saved",
        "take_submitted",
    }
)

#: Observed-but-weak events: recorded for the teacher's context, never credited as time.
PRESENCE_EVENTS: frozenset[str] = frozenset(
    {"page_entered", "page_left", "session_started", "audio_mounted"}
)

VERIFICATION_LEVELS: tuple[str, ...] = (
    # Weakest first, and confirmed_untimed is weakest of all: it says a tool was used, not for how
    # long and not that an instrument was played. It must sit BELOW auto_tracked, because the test
    # is index(attained) >= index(minimum) -- placed any higher, a completion rule demanding
    # measured practice would be satisfied by a bare confirmation.
    "confirmed_untimed",
    "auto_tracked",
    "self_reported",
    "recording_submitted",
    "ai_analyzed",
    "teacher_reviewed",
)


@dataclass(frozen=True)
class CompletedPass:
    """One pass of an arrangement that audio actually played to the end.

    ``bars`` and ``beats_per_bar`` come from the arrangement the app generated, so the duration is a
    fact about what was played, not a guess about what was watched.
    """

    bars: int
    beats_per_bar: int
    bpm: int
    key: str = ""
    source: str = ""
    ref: str = ""

    @property
    def seconds(self) -> float:
        if self.bars <= 0 or self.beats_per_bar <= 0 or self.bpm <= 0:
            return 0.0
        return (self.bars * self.beats_per_bar) * 60.0 / float(self.bpm)


@dataclass(frozen=True)
class ObservedEvent:
    """A factual event with a monotonic timestamp in seconds."""

    name: str
    at: float

    @property
    def is_interaction(self) -> bool:
        return self.name in INTERACTION_EVENTS


def pass_seconds(passes: Iterable[CompletedPass]) -> float:
    """Exact musical duration of completed passes. An unfinished pass is simply not in the list."""
    return sum(max(0.0, p.seconds) for p in passes or ())


def interaction_window_seconds(
    events: Sequence[ObservedEvent],
    *,
    idle_cutoff_seconds: int = DEFAULT_IDLE_CUTOFF_SECONDS,
) -> float:
    """Credited seconds from spans bracketed by two real interactions.

    A span counts only when both ends are interaction events and the span is within the cutoff. Gaps
    longer than the cutoff contribute nothing at all — not the cutoff, not a fraction of it — because
    the app has no idea what happened in them.
    """
    cutoff = max(0, int(idle_cutoff_seconds))
    if cutoff <= 0:
        return 0.0
    interactions = sorted(
        (e for e in events or () if e.is_interaction), key=lambda e: float(e.at)
    )
    total = 0.0
    for earlier, later in zip(interactions, interactions[1:]):
        span = float(later.at) - float(earlier.at)
        if 0 < span <= cutoff:
            total += span
    return total


def credited_seconds(
    *,
    passes: Iterable[CompletedPass] = (),
    events: Sequence[ObservedEvent] = (),
    idle_cutoff_seconds: int = DEFAULT_IDLE_CUTOFF_SECONDS,
) -> int:
    """Total credited ACTIVE practice seconds. Always an integer, never negative.

    Note the two contributions are summed, not max()'d: a completed pass is time the student's audio
    demonstrably ran, and an interaction window is time they demonstrably acted. They are different
    evidence of the same minute only when they overlap, which the caller prevents by passing events
    from outside the passes it also passes. Where that cannot be guaranteed, pass one or the other.
    """
    total = pass_seconds(passes) + interaction_window_seconds(
        events, idle_cutoff_seconds=idle_cutoff_seconds
    )
    return max(0, int(round(total)))


@dataclass
class AttemptAccounting:
    """Accumulated credit for one student on one assignment step, across pauses and resumes.

    ``banked_seconds`` survives a pause; a resumed attempt adds to it rather than restarting. Facts
    are deduplicated by reference so a Streamlit rerun that replays a hook cannot bank the same pass
    twice — the same guarantee the ``edu_evidence`` unique index gives in the database.
    """

    banked_seconds: int = 0
    counted_refs: set[str] = field(default_factory=set)
    completed_keys: list[str] = field(default_factory=list)
    pass_count: int = 0

    def bank_pass(self, completed: CompletedPass) -> bool:
        """Add one completed pass. Returns False when it was already counted."""
        ref = str(completed.ref or "").strip()
        if ref and ref in self.counted_refs:
            return False
        if ref:
            self.counted_refs.add(ref)
        seconds = int(round(max(0.0, completed.seconds)))
        if seconds <= 0:
            return False
        self.banked_seconds += seconds
        self.pass_count += 1
        key = str(completed.key or "").strip()
        if key and key not in self.completed_keys:
            self.completed_keys.append(key)
        return True

    def bank_window_seconds(self, seconds: float) -> None:
        self.banked_seconds += max(0, int(round(seconds)))

    @property
    def credited_minutes(self) -> int:
        return self.banked_seconds // 60


def attained_level(evidence_levels: Iterable[str]) -> str:
    """The highest level present. "" when there is none.

    This is the level a submission *displays*. It never replaces the individual evidence rows: the
    teacher sees both, because "80% complete (self-reported)" and "80% complete (teacher reviewed)"
    are not the same statement.
    """
    best = -1
    for raw in evidence_levels or ():
        level = str(raw or "").strip().lower()
        if level in VERIFICATION_LEVELS:
            best = max(best, VERIFICATION_LEVELS.index(level))
    return VERIFICATION_LEVELS[best] if best >= 0 else ""


def step_requirements_met(
    requirements: dict[str, Any],
    *,
    accounting: AttemptAccounting,
) -> bool:
    """Did the observed work meet what the teacher asked for on this step?"""
    req = dict(requirements or {})

    min_minutes = int(req.get("minutes") or 0)
    if min_minutes > 0 and accounting.credited_minutes < min_minutes:
        return False

    min_passes = int(req.get("passes") or req.get("repetitions") or 0)
    if min_passes > 0 and accounting.pass_count < min_passes:
        return False

    required_keys = [str(k).strip() for k in (req.get("required_keys") or []) if str(k).strip()]
    if required_keys:
        done = {k.strip().lower() for k in accounting.completed_keys}
        if not {k.lower() for k in required_keys}.issubset(done):
            return False

    return True


def step_is_complete(
    *,
    requirements: dict[str, Any],
    completion_rule: dict[str, Any],
    accounting: AttemptAccounting,
    evidence_levels: Iterable[str],
) -> bool:
    """Complete only when the teacher's own bar is met — never by automatic activity alone."""
    rule = dict(completion_rule or {})
    levels = [str(level or "").strip().lower() for level in evidence_levels or ()]

    if not step_requirements_met(requirements, accounting=accounting):
        return False

    min_credited = int(rule.get("min_credited_minutes") or 0)
    if min_credited > 0 and accounting.credited_minutes < min_credited:
        return False

    if rule.get("require_recording") and "recording_submitted" not in levels:
        return False
    if rule.get("require_ai_report") and "ai_analyzed" not in levels:
        return False
    if rule.get("require_teacher_review") and "teacher_reviewed" not in levels:
        return False

    minimum = str(rule.get("min_verification_level") or "self_reported").strip().lower()
    attained = attained_level(levels)
    if not attained or minimum not in VERIFICATION_LEVELS:
        return False
    return VERIFICATION_LEVELS.index(attained) >= VERIFICATION_LEVELS.index(minimum)


def completion_percentage(step_results: Sequence[tuple[int, bool]]) -> int:
    """Weighted completion across an assignment's steps.

    ``step_results`` is (required_minutes, complete) per step. Steps with no required minutes are
    weighted equally at 1 so an assignment of untimed steps still reports sensibly. Returns 0-100.
    """
    if not step_results:
        return 0
    total = 0
    done = 0
    for minutes, complete in step_results:
        weight = max(1, int(minutes or 0))
        total += weight
        if complete:
            done += weight
    if total <= 0:
        return 0
    return max(0, min(100, int(round(100.0 * done / total))))


def activity_label(level: str) -> str:
    """The words the UI is allowed to use. Nothing here ever says "mastered" or "passed"."""
    return {
        "auto_tracked": "Practice activity recorded",
        "confirmed_untimed": "Tool use confirmed, duration not measured",
        "self_reported": "Student reported",
        "recording_submitted": "Recording submitted",
        "ai_analyzed": "AI analysis of submitted take",
        "teacher_reviewed": "Teacher reviewed",
    }.get(str(level or "").strip().lower(), "No performance assessment")


__all__ = [
    "AttemptAccounting",
    "CompletedPass",
    "DEFAULT_IDLE_CUTOFF_SECONDS",
    "INTERACTION_EVENTS",
    "ObservedEvent",
    "PRESENCE_EVENTS",
    "VERIFICATION_LEVELS",
    "activity_label",
    "attained_level",
    "completion_percentage",
    "credited_seconds",
    "interaction_window_seconds",
    "pass_seconds",
    "step_is_complete",
    "step_requirements_met",
]
