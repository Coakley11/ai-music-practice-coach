"""The practice-routine editor's state, as operations rather than as widgets.

Requirement 8 of the expanded brief is a list of things a teacher must be able to do to a routine:
add, remove, reorder, replace, retime, change songs and keys and tempos, adjust difficulty, change
objectives, add instructions, change completion requirements, require a recording or a review, save
as a template, duplicate, assign to many students, and build different routines for different days.
"Teachers should retain complete control over the final practice routine."

All of that is state manipulation, and none of it needs Streamlit. Keeping it here means every one
of those operations is tested directly, instead of being inferred from a screenshot -- which matters
because the interface is the part no automated test has yet exercised in a browser.

The draft wraps a ``Routine``. The interface reads ``steps``, ``allocated_minutes`` and
``balance_note()`` to draw itself, and calls these methods when the teacher does something. The
running total is therefore always a property of the state, never a number the interface maintains
separately and might forget to refresh.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import edu_activity_registry as registry
import edu_routine_generator as gen
import edu_selection as sel


class BuilderError(ValueError):
    """An edit that would make the routine mean something false."""


@dataclass
class RoutineDraft:
    """An editable practice routine. Nothing here is assigned to anyone."""

    routine: gen.Routine
    pinned: set[str] = field(default_factory=set)
    source_template: str = ""
    is_template: bool = False

    # -- construction ------------------------------------------------------------------
    @classmethod
    def from_template(cls, template_key: str, **kwargs: Any) -> "RoutineDraft":
        import edu_templates as templates
        routine = templates.get(template_key).instantiate(**kwargs)
        return cls(routine=routine, source_template=template_key)

    @classmethod
    def generated(cls, **kwargs: Any) -> "RoutineDraft":
        return cls(routine=gen.generate(**kwargs))

    @classmethod
    def empty(cls, *, title: str = "New practice routine", total_minutes: int = 60,
              level: str = gen.INTERMEDIATE) -> "RoutineDraft":
        return cls(routine=gen.Routine(title=title, steps=[], total_minutes=int(total_minutes),
                                       level=level, generated=False))

    # -- reading -----------------------------------------------------------------------
    @property
    def steps(self) -> list[gen.RoutineStep]:
        return self.routine.steps

    @property
    def allocated_minutes(self) -> int:
        return self.routine.allocated_minutes

    @property
    def total_minutes(self) -> int:
        return int(self.routine.total_minutes)

    @property
    def difference(self) -> int:
        """Positive when the routine is longer than the session the teacher asked for."""
        return self.allocated_minutes - self.total_minutes

    @property
    def balanced(self) -> bool:
        return self.difference == 0

    def balance_note(self) -> str:
        """The live total, in the words shown beside the builder as the teacher edits."""
        allocated = self.allocated_minutes
        target = self.total_minutes
        if not self.steps:
            return f"No activities yet. Session length: {target} minutes."
        if self.balanced:
            return f"{allocated} of {target} minutes allocated."
        if self.difference > 0:
            return (f"{allocated} of {target} minutes allocated — "
                    f"{self.difference} minutes over.")
        return (f"{allocated} of {target} minutes allocated — "
                f"{-self.difference} minutes still to allocate.")

    def evidence_note(self) -> str:
        return self.routine.evidence_summary()

    def _index(self, index: int) -> int:
        if not -len(self.steps) <= index < len(self.steps):
            raise BuilderError(f"there is no activity at position {index}")
        return index % max(1, len(self.steps))

    # -- structure ---------------------------------------------------------------------
    def add_activity(self, activity_kind: str, *, minutes: int = 0,
                     position: int | None = None) -> gen.RoutineStep:
        """Add an activity. Defaults to this level's suggested settings for it."""
        kind = registry.get(activity_kind)                 # raises on a fiction
        step = gen.RoutineStep(
            activity_kind=kind.key,
            minutes=int(minutes or gen.MIN_ACTIVITY_MINUTES),
            settings=gen._step_settings(
                kind.key, level=self.routine.level, genre=self.routine.genre,
                instrument=self.routine.instrument, song="", song_choices=()),
            requirements=gen._step_requirements(
                kind.key, int(minutes or gen.MIN_ACTIVITY_MINUTES), level=self.routine.level),
            objective=gen._OBJECTIVES.get(kind.key, ""),
        )
        if position is None:
            self.steps.append(step)
        else:
            self.steps.insert(max(0, min(int(position), len(self.steps))), step)
        return step

    def remove_activity(self, index: int) -> gen.RoutineStep:
        index = self._index(index)
        removed = self.steps.pop(index)
        self.pinned.discard(removed.activity_kind)
        return removed

    def move_activity(self, index: int, delta: int) -> None:
        """Reorder by hand. Musical order is a default, not a rule -- a teacher may have a reason
        to record before improvising."""
        index = self._index(index)
        target = max(0, min(index + int(delta), len(self.steps) - 1))
        if target == index:
            return
        self.steps.insert(target, self.steps.pop(index))

    def replace_activity(self, index: int, activity_kind: str) -> gen.RoutineStep:
        """Swap one activity for another, keeping its minutes, objective and instructions.

        Settings are rebuilt, not carried: a Key Cycling step's required keys mean nothing on a
        Composition step, and silently keeping them would store settings the activity never
        declared.
        """
        index = self._index(index)
        kind = registry.get(activity_kind)
        old = self.steps[index]
        self.steps[index] = gen.RoutineStep(
            activity_kind=kind.key,
            minutes=old.minutes,
            settings=gen._step_settings(
                kind.key, level=self.routine.level, genre=self.routine.genre,
                instrument=self.routine.instrument, song="", song_choices=()),
            requirements=gen._step_requirements(kind.key, old.minutes, level=self.routine.level),
            objective=old.objective or gen._OBJECTIVES.get(kind.key, ""),
            instructions=old.instructions,
        )
        return self.steps[index]

    def sort_musically(self) -> None:
        self.steps.sort(key=lambda s: (gen.SEQUENCE_RANK.get(s.activity_kind, 999),
                                       s.activity_kind))

    # -- durations ----------------------------------------------------------------------
    def set_minutes(self, index: int, minutes: int) -> None:
        index = self._index(index)
        value = int(minutes)
        if value < 1:
            raise BuilderError("an activity needs at least a minute, or remove it")
        step = self.steps[index]
        step.minutes = value
        if "minutes" in registry.get(step.activity_kind).requirement_fields:
            step.requirements["minutes"] = value

    def set_total_minutes(self, minutes: int) -> None:
        value = int(minutes)
        if value < gen.MIN_ACTIVITY_MINUTES:
            raise BuilderError(
                f"a session shorter than {gen.MIN_ACTIVITY_MINUTES} minutes cannot hold an activity")
        self.routine.total_minutes = value

    def pin(self, activity_kind: str, pinned: bool = True) -> None:
        """A pinned activity keeps its minutes when the rest are rebalanced."""
        if pinned:
            self.pinned.add(activity_kind)
        else:
            self.pinned.discard(activity_kind)

    def rebalance(self) -> None:
        """Offered, never imposed: bring the routine back to the requested session length.

        The teacher stretches one block and may then ask the others to absorb it. Raises rather
        than quietly shrinking anything below the floor.
        """
        if not self.steps:
            raise BuilderError("there is nothing to rebalance")
        current = {s.activity_kind: s.minutes for s in self.steps}
        if len(current) != len(self.steps):
            raise BuilderError(
                "two steps use the same activity, so minutes cannot be redistributed by activity; "
                "set them by hand")
        rebalanced = gen.redistribute(
            current, total_minutes=self.total_minutes,
            pinned=tuple(k for k in self.pinned if k in current))
        for step in self.steps:
            if step.activity_kind in rebalanced:
                self.set_minutes(self.steps.index(step), rebalanced[step.activity_kind])

    # -- settings and requirements --------------------------------------------------------
    def set_setting(self, index: int, field_name: str, spec: sel.SelectionSpec | Any) -> None:
        """Prescribe a setting, at any width from exact to the student's free choice."""
        index = self._index(index)
        step = self.steps[index]
        declared = registry.get(step.activity_kind).setting_fields
        if field_name not in declared:
            raise BuilderError(
                f"{registry.get(step.activity_kind).label} has no {field_name!r} setting; it "
                f"declares {sorted(declared)}")
        if isinstance(spec, sel.SelectionSpec):
            step.settings[field_name] = spec.to_json()
        elif spec is None or spec == "":
            step.settings.pop(field_name, None)
        else:
            step.settings[field_name] = spec

    def clear_setting(self, index: int, field_name: str) -> None:
        self.steps[self._index(index)].settings.pop(field_name, None)

    def set_requirement(self, index: int, field_name: str, value: Any) -> None:
        index = self._index(index)
        step = self.steps[index]
        declared = registry.get(step.activity_kind).requirement_fields
        if field_name not in declared:
            raise BuilderError(
                f"{registry.get(step.activity_kind).label} has no {field_name!r} requirement; it "
                f"declares {sorted(declared)}")
        if value in (None, ""):
            step.requirements.pop(field_name, None)
        else:
            step.requirements[field_name] = value
            if field_name == "minutes":
                step.minutes = int(value)

    def set_objective(self, index: int, text: str) -> None:
        self.steps[self._index(index)].objective = str(text or "")

    def set_instructions(self, index: int, text: str) -> None:
        self.steps[self._index(index)].instructions = str(text or "")

    def set_level(self, level: str) -> None:
        """Change the difficulty the routine is pitched at. Existing settings are left alone --
        the teacher's own adjustments outrank the level default, so nothing they typed is
        overwritten."""
        if level not in gen.LEVELS:
            raise BuilderError(f"unknown level {level!r}")
        self.routine.level = level

    def apply_level_defaults(self, index: int) -> None:
        """Re-derive one step's settings from the current level, when the teacher asks for it."""
        index = self._index(index)
        step = self.steps[index]
        step.settings = gen._step_settings(
            step.activity_kind, level=self.routine.level, genre=self.routine.genre,
            instrument=self.routine.instrument, song="", song_choices=())
        step.requirements = gen._step_requirements(
            step.activity_kind, step.minutes, level=self.routine.level)

    # -- completion rule ------------------------------------------------------------------
    def completion_rule(self, *, require_recording: bool = False, require_ai_report: bool = False,
                        require_teacher_review: bool = True,
                        min_credited_minutes: int = 0) -> dict[str, Any]:
        """What must be true for the session to count as done.

        An AI report cannot be required while nothing produces one: requiring evidence the system
        cannot generate would leave every assignment permanently incomplete through no fault of the
        student.
        """
        if require_ai_report:
            raise BuilderError(
                "AI-assisted assessment cannot be required yet: no authorised analysis path "
                "produces one, so the requirement could never be met. Require a recording or your "
                "own review instead.")
        return {
            "require_recording": bool(require_recording),
            "require_ai_report": False,
            "require_teacher_review": bool(require_teacher_review),
            "min_credited_minutes": int(min_credited_minutes),
            "min_verification_level": "self_reported",
        }

    # -- validation and saving ---------------------------------------------------------------
    def problems(self) -> list[str]:
        """Everything that would make this routine wrong to assign. Empty means it is safe."""
        issues: list[str] = []
        if not self.steps:
            issues.append("The routine has no activities yet.")
        if not str(self.routine.title or "").strip():
            issues.append("The routine needs a name.")
        if not self.balanced:
            issues.append(self.balance_note())
        for position, step in enumerate(self.steps, start=1):
            try:
                kind = registry.get(step.activity_kind)
            except ValueError:
                issues.append(f"Activity {position} is not a real Music Practice Coach feature.")
                continue
            if step.minutes < 1:
                issues.append(f"{kind.label} has no duration.")
            stray = set(step.settings) - set(kind.setting_fields)
            if stray:
                issues.append(
                    f"{kind.label} carries settings it does not have: {sorted(stray)}.")
            for name, value in step.settings.items():
                try:
                    spec = sel.from_json(name, value)
                except sel.SpecError as exc:
                    issues.append(f"{kind.label}: {exc}")
                    continue
                if spec.mode == sel.FILTER and spec.field_name == "song":
                    if not sel.resolve_options(spec):
                        issues.append(
                            f"{kind.label}: no song in the catalog matches "
                            f"'{sel.describe(spec)}', so the student would have nothing to choose "
                            "from.")
        return issues

    @property
    def ready(self) -> bool:
        return not self.problems()

    def to_payload(self, *, is_template: bool | None = None) -> dict[str, Any]:
        import edu_templates as templates
        if not self.ready:
            raise BuilderError("; ".join(self.problems()))
        return templates.routine_to_program_payload(
            self.routine,
            is_template=bool(self.is_template if is_template is None else is_template),
            source_template=self.source_template,
        )

    def duplicate(self, *, title: str = "") -> "RoutineDraft":
        """Copy the draft, for another student or another day, without touching this one."""
        copied = gen.Routine(
            title=title or f"{self.routine.title} (copy)",
            steps=[gen.RoutineStep(
                activity_kind=s.activity_kind, minutes=s.minutes,
                settings=dict(s.settings), requirements=dict(s.requirements),
                objective=s.objective, instructions=s.instructions) for s in self.steps],
            total_minutes=self.routine.total_minutes,
            level=self.routine.level,
            focuses=self.routine.focuses,
            instrument=self.routine.instrument,
            genre=self.routine.genre,
            objective=self.routine.objective,
            generated=False,
        )
        return RoutineDraft(routine=copied, pinned=set(self.pinned),
                            source_template=self.source_template, is_template=self.is_template)


# --- a week of routines ------------------------------------------------------------------

WEEKDAY_NAMES: tuple[str, ...] = (
    "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")


@dataclass
class WeeklyPlan:
    """Which routine runs on which day.

    Two shapes, both from the brief: the same routine on several days, or a different routine per
    day. One draft shared by Monday, Wednesday and Friday is the first; three drafts is the second.
    """

    drafts: dict[int, RoutineDraft] = field(default_factory=dict)

    def set_day(self, weekday: int, draft: RoutineDraft) -> None:
        if not 0 <= int(weekday) <= 6:
            raise BuilderError("a weekday is 0 (Monday) to 6 (Sunday)")
        self.drafts[int(weekday)] = draft

    def clear_day(self, weekday: int) -> None:
        self.drafts.pop(int(weekday), None)

    def same_routine_on(self, weekdays: Iterable[int], draft: RoutineDraft) -> None:
        """One routine, several days -- stored once, so editing it changes every day it runs on."""
        for day in weekdays:
            self.set_day(day, draft)

    @property
    def days(self) -> list[int]:
        return sorted(self.drafts)

    @property
    def weekly_minutes(self) -> int:
        return sum(self.drafts[d].allocated_minutes for d in self.drafts)

    @property
    def distinct_routines(self) -> int:
        """How many separate routines the teacher is actually maintaining."""
        return len({id(d) for d in self.drafts.values()})

    def summary(self) -> str:
        if not self.drafts:
            return "No practice days set."
        names = ", ".join(WEEKDAY_NAMES[d] for d in self.days)
        per_day = {self.drafts[d].allocated_minutes for d in self.days}
        if len(per_day) == 1:
            each = per_day.pop()
            return (f"{names} — {each} minutes each, {self.weekly_minutes} minutes a week.")
        return f"{names} — {self.weekly_minutes} minutes a week."

    def problems(self) -> list[str]:
        issues: list[str] = []
        if not self.drafts:
            issues.append("No practice days are set.")
        seen: set[int] = set()
        for day in self.days:
            draft = self.drafts[day]
            if id(draft) in seen:
                continue                       # a shared routine is only worth reporting once
            seen.add(id(draft))
            for problem in draft.problems():
                issues.append(f"{WEEKDAY_NAMES[day]}: {problem}")
        return issues
