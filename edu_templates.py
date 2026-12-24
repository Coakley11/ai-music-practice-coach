"""The practice template library: fourteen built-in routines, plus whatever a teacher saves.

The requirement this serves: "A teacher managing 30 students should not have to recreate the same
practice program 30 times", and a complete customised 90-minute routine in about a minute.

A built-in template is **not** a stored routine. It is a short recipe -- level, focus, emphasis,
exclusions -- that the generator turns into a routine at the duration, instrument, level and genre
the teacher asks for. That is why fourteen templates cover every instrument and every session
length without fourteen times three times N stored copies, and why a template adapts instead of
needing one per case.

A teacher's own template is an ``edu_program`` with ``is_template`` set. Saving a routine as a
template and assigning one are therefore the same structures, so the editor, the scheduler and the
history all work on a template with no special cases.

Nothing here is assigned to anybody. A template produces a draft; a teacher approves it.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Mapping, Sequence

import edu_routine_generator as gen


@dataclass(frozen=True)
class BuiltInTemplate:
    """A recipe. ``instantiate`` turns it into an editable draft routine."""

    key: str
    name: str
    description: str
    level: str = gen.INTERMEDIATE
    focuses: tuple[str, ...] = ("balanced",)
    prefer: tuple[str, ...] = ()
    exclude: tuple[str, ...] = ()
    genre: str = ""
    suggested_minutes: int = 60
    min_minutes: int = 15
    note: str = ""

    def __post_init__(self) -> None:
        if self.level not in gen.LEVELS:
            raise ValueError(f"template {self.key!r} has unknown level {self.level!r}")
        for focus in self.focuses:
            if focus not in gen.FOCUS_WEIGHTS:
                raise ValueError(f"template {self.key!r} has unknown focus {focus!r}")
        for activity in self.prefer + self.exclude:
            import edu_activity_registry as registry
            if activity not in registry.BY_KEY:
                raise ValueError(f"template {self.key!r} names unknown activity {activity!r}")

    def instantiate(self, *, total_minutes: int | None = None, level: str = "",
                    instrument: str = "", genre: str = "", song: str = "",
                    song_choices: Sequence[str] = (), title: str = "") -> gen.Routine:
        """Adapt the recipe. Anything the teacher passes wins over the template's default."""
        minutes = int(total_minutes or self.suggested_minutes)
        if minutes < self.min_minutes:
            raise gen.GenerationError(
                f"{self.name} needs at least {self.min_minutes} minutes to be worth assigning; "
                f"{minutes} was requested")
        routine = gen.generate(
            total_minutes=minutes,
            level=(level or self.level),
            focuses=self.focuses,
            instrument=instrument,
            genre=(genre or self.genre),
            song=song,
            song_choices=song_choices,
            prefer=self.prefer,
            exclude=self.exclude,
            title=title or self.name,
            objective=self.description,
        )
        return routine


# The owner's fourteen, in the order they were listed.
BUILT_INS: tuple[BuiltInTemplate, ...] = (
    BuiltInTemplate(
        key="beginner_fundamentals",
        name="Beginner Fundamentals",
        description="Tone, simple scales and a melody played accurately",
        level=gen.BEGINNER,
        focuses=("technique", "tone"),
        exclude=("lead_sheet", "key_cycling", "composition"),
        suggested_minutes=30,
        note="Deliberately no chart reading and no key cycling: a beginner is not assumed to read "
             "complex notation or improvise through changes.",
    ),
    BuiltInTemplate(
        key="balanced_daily",
        name="Balanced Daily Practice",
        description="A little of everything, in musical order",
        focuses=("balanced",),
        suggested_minutes=60,
    ),
    BuiltInTemplate(
        key="intermediate_musicianship",
        name="Intermediate Musicianship",
        description="Repertoire, harmony and improvisation together",
        focuses=("repertoire", "harmony"),
        suggested_minutes=60,
    ),
    BuiltInTemplate(
        key="intermediate_jazz",
        name="Intermediate Jazz",
        description="Standards, changes in several keys, and improvising over them",
        focuses=("repertoire", "improvisation"),
        genre="Jazz",
        suggested_minutes=75,
    ),
    BuiltInTemplate(
        key="advanced_jazz_improvisation",
        name="Advanced Jazz Improvisation",
        description="Improvising through all twelve keys over real changes",
        level=gen.ADVANCED,
        focuses=("improvisation", "harmony"),
        genre="Jazz",
        suggested_minutes=90,
    ),
    BuiltInTemplate(
        key="technical_development",
        name="Technical Development",
        description="Scales, arpeggios and clean execution under the metronome",
        focuses=("technique",),
        exclude=("composition",),
        suggested_minutes=45,
    ),
    BuiltInTemplate(
        key="tone_articulation",
        name="Tone and Articulation Development",
        description="Long tones, attack and release, listened back to",
        focuses=("tone",),
        prefer=("multitrack_recording",),
        suggested_minutes=30,
        note="Recording is included so the student hears their own tone. The recording is theirs; "
             "it reaches a teacher only if the student submits it.",
    ),
    BuiltInTemplate(
        key="scales_arpeggios",
        name="Scales and Arpeggios",
        description="Systematic coverage, slowly and in time",
        focuses=("technique",),
        exclude=("composition", "multitrack_recording", "practice_mission"),
        suggested_minutes=30,
        min_minutes=10,
    ),
    BuiltInTemplate(
        key="harmony_changes",
        name="Harmony and Chord Changes",
        description="Hearing and playing the changes, not only the scale",
        focuses=("harmony",),
        prefer=("key_cycling",),
        suggested_minutes=60,
    ),
    BuiltInTemplate(
        key="repertoire_preparation",
        name="Repertoire and Song Preparation",
        description="Learn the piece properly: melody, chart, and playing it through",
        focuses=("repertoire",),
        suggested_minutes=60,
    ),
    BuiltInTemplate(
        key="motif_development",
        name="Motif Development",
        description="Take one idea and develop it rather than running patterns",
        focuses=("improvisation",),
        prefer=("motif_improvisation",),
        exclude=("lead_sheet",),
        suggested_minutes=45,
    ),
    BuiltInTemplate(
        key="composition_songwriting",
        name="Composition and Songwriting",
        description="Write something, and finish it",
        level=gen.ADVANCED,
        focuses=("composition",),
        suggested_minutes=60,
    ),
    BuiltInTemplate(
        key="performance_preparation",
        name="Performance Preparation",
        description="Run the set the way it will be played, then listen back",
        level=gen.ADVANCED,
        focuses=("performance",),
        suggested_minutes=90,
    ),
    BuiltInTemplate(
        key="recording_self_evaluation",
        name="Recording and Self-Evaluation",
        description="Record a take, listen critically, play it again better",
        focuses=("performance", "tone"),
        prefer=("multitrack_recording",),
        suggested_minutes=45,
        note="Self-evaluation, not assessment. A recording proves a take exists, not that it was "
             "played well -- a teacher's review is a separate level of evidence.",
    ),
)

BY_KEY: dict[str, BuiltInTemplate] = {t.key: t for t in BUILT_INS}


def get(key: str) -> BuiltInTemplate:
    try:
        return BY_KEY[str(key)]
    except KeyError:
        raise ValueError(f"unknown template {key!r}; known: {sorted(BY_KEY)}") from None


def keys() -> tuple[str, ...]:
    return tuple(t.key for t in BUILT_INS)


def choices(*, level: str = "") -> tuple[tuple[str, str], ...]:
    """(key, name) pairs for a picker, optionally narrowed to a level's own templates."""
    items = BUILT_INS if not level else tuple(t for t in BUILT_INS if t.level == level)
    return tuple((t.key, t.name) for t in items)


def describe(key: str) -> str:
    template = get(key)
    bits = [template.description]
    if template.note:
        bits.append(template.note)
    return " — ".join(bits)


# --- turning a routine into something storable, and back ---------------------------------------

def routine_to_program_payload(routine: gen.Routine, *, is_template: bool = False,
                               source_template: str = "") -> dict[str, Any]:
    """The fields ``edu_store.create_program`` and ``add_program_session`` need.

    Kept here rather than in the store so that generating, saving a template and saving a program
    all produce the same shape, and the store stays a thin database layer.
    """
    return {
        "name": routine.title,
        "description": routine.objective,
        "cadence": "weekly",
        "is_template": bool(is_template),
        "source_template": str(source_template or ""),
        "level": routine.level,
        "focus": ",".join(routine.focuses),
        "instrument": routine.instrument,
        "genre": routine.genre,
        "session": {
            "title": routine.title,
            "objective": routine.objective,
            "total_minutes": routine.allocated_minutes,
        },
        "steps": [
            {
                "activity_kind": step.activity_kind,
                "settings": dict(step.settings),
                "requirements": dict(step.requirements),
                "objective": step.objective,
                "instructions": step.instructions,
                "minutes": int(step.minutes),
            }
            for step in routine.steps
        ],
    }


def routine_from_steps(title: str, steps: Sequence[Mapping[str, Any]], *,
                       total_minutes: int | None = None, level: str = gen.INTERMEDIATE,
                       instrument: str = "", genre: str = "",
                       objective: str = "") -> gen.Routine:
    """Rebuild an editable routine from stored steps, so a saved template or program re-opens in
    the same editor a generated draft does."""
    built = [
        gen.RoutineStep(
            activity_kind=str(step["activity_kind"]),
            minutes=int(step.get("minutes") or (step.get("requirements") or {}).get("minutes") or 0),
            settings=dict(step.get("settings") or {}),
            requirements=dict(step.get("requirements") or {}),
            objective=str(step.get("objective") or ""),
            instructions=str(step.get("instructions") or ""),
        )
        for step in steps
    ]
    return gen.Routine(
        title=title,
        steps=built,
        total_minutes=int(total_minutes if total_minutes is not None
                          else sum(s.minutes for s in built)),
        level=level,
        instrument=instrument,
        genre=genre,
        objective=objective,
        generated=False,
    )
