"""Rule-based practice routine generation.

The owner's requirement: a teacher states instrument, level, genre, focus and a total session
length, and gets a sensible routine back -- logical musical sequencing, appropriate difficulty,
reasonable allocations, **durations adding up exactly to the requested length** -- as an editable
draft awaiting approval. Rule-based wherever practical, to avoid AI API cost.

So this module is deterministic and costs nothing to run. The same inputs give the same routine
twice, which also makes it testable: every claim below is checked in
``tests/test_edu_routine_generator.py`` against the real registry and the real catalog.

Three pieces, kept separate because they fail differently:

  ``LEVEL_ACTIVITIES``  what a level should contain at all, taken from the owner's own lists.
  ``FOCUS_WEIGHTS``     how a focus shifts emphasis among those activities.
  ``allocate()``        turns weights into minutes that sum exactly, with a floor per activity.

What this does NOT do: judge a student, or claim the routine is right for them. It is a draft. The
teacher's professional judgment is the thing being served, not replaced -- so nothing is assigned
until a teacher approves it, and every field stays editable.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable, Mapping, Sequence

import edu_activity_registry as registry
import edu_selection as sel

# --- levels and focuses --------------------------------------------------------------------

BEGINNER = "beginner"
INTERMEDIATE = "intermediate"
ADVANCED = "advanced"
LEVELS: tuple[str, ...] = (BEGINNER, INTERMEDIATE, ADVANCED)

# The chart level each student level is offered. The catalog's chart_versions use these words.
LEVEL_CHART: dict[str, str] = {
    BEGINNER: "Beginner", INTERMEDIATE: "Intermediate", ADVANCED: "Advanced",
}

FOCUSES: tuple[str, ...] = (
    "balanced", "improvisation", "harmony", "technique", "tone", "repertoire",
    "composition", "performance", "reading",
)

FOCUS_LABELS: dict[str, str] = {
    "balanced": "Balanced practice",
    "improvisation": "Improvisation",
    "harmony": "Harmony and chord changes",
    "technique": "Technical development",
    "tone": "Tone and articulation",
    "repertoire": "Repertoire and song preparation",
    "composition": "Composition and songwriting",
    "performance": "Performance preparation",
    "reading": "Reading and melodic accuracy",
}

# What each level contains, and its baseline emphasis. Straight from the owner's brief:
#
#   Beginner  -- basic warmups, tone, simple scales and arpeggios, beginner practice melodies,
#                beginner motifs, beginner missions, simple backing tracks. Deliberately no lead
#                sheets and no key cycling: "do not assume that a beginner can already read complex
#                notation, understand advanced harmony or improvise through chord changes."
#   Intermediate -- repertoire, Song-Aware Coaching, Key Cycling, scales and arpeggios, chord
#                changes, improvisation, motif development, missions, lead sheets, recording.
#   Advanced  -- advanced harmony, improvisation through all 12 keys, complex progressions,
#                advanced motifs and missions, composition, performance preparation, recording.
LEVEL_ACTIVITIES: dict[str, dict[str, float]] = {
    BEGINNER: {
        "warmup_scales": 3.0,
        "practice_melody": 2.5,
        "backing_track": 2.0,
        "song_aware_coaching": 1.5,
        "motif_improvisation": 1.0,
        "practice_mission": 1.0,
    },
    INTERMEDIATE: {
        "warmup_scales": 2.0,
        "key_cycling": 2.0,
        "song_aware_coaching": 2.5,
        "practice_melody": 1.5,
        "lead_sheet": 1.5,
        "backing_track": 2.0,
        "motif_improvisation": 1.5,
        "practice_mission": 1.0,
        "multitrack_recording": 0.5,
    },
    ADVANCED: {
        "warmup_scales": 1.5,
        "key_cycling": 2.5,
        "song_aware_coaching": 2.0,
        "lead_sheet": 1.5,
        "backing_track": 2.0,
        "motif_improvisation": 2.5,
        "practice_mission": 1.5,
        "composition": 1.5,
        "multitrack_recording": 1.0,
    },
}

# How a focus shifts the emphasis. Absent means 1.0. Several focuses multiply, so the owner's
# "improvisation and harmonic development" raises both improvisation and key cycling.
FOCUS_WEIGHTS: dict[str, dict[str, float]] = {
    "balanced": {},
    "improvisation": {
        "motif_improvisation": 3.0, "backing_track": 2.0, "key_cycling": 1.5,
        "practice_mission": 1.5, "lead_sheet": 0.5,
    },
    "harmony": {
        "key_cycling": 3.0, "song_aware_coaching": 2.0, "lead_sheet": 1.5,
        "warmup_scales": 0.75,
    },
    "technique": {
        "warmup_scales": 3.5, "key_cycling": 1.5, "practice_melody": 1.25,
        "motif_improvisation": 0.5, "composition": 0.25,
    },
    "tone": {
        "warmup_scales": 3.0, "practice_melody": 1.5, "multitrack_recording": 1.5,
        "motif_improvisation": 0.5,
    },
    "repertoire": {
        "song_aware_coaching": 3.0, "lead_sheet": 1.5, "practice_melody": 1.5,
        "backing_track": 1.25, "composition": 0.25,
    },
    "composition": {
        "composition": 4.0, "motif_improvisation": 1.5, "lead_sheet": 1.25,
        "warmup_scales": 0.5, "key_cycling": 0.5,
    },
    "performance": {
        "song_aware_coaching": 2.0, "multitrack_recording": 2.5, "backing_track": 1.5,
        "warmup_scales": 0.75,
    },
    "reading": {
        "lead_sheet": 3.0, "practice_melody": 2.0, "motif_improvisation": 0.5,
    },
}

# Musical order within a session: warm up, build technique, read, work harmony, play repertoire,
# improvise over it, create, then record. Not alphabetical and not the registry's priority order.
SEQUENCE_RANK: dict[str, int] = {
    "warmup_scales": 10,
    "practice_melody": 20,
    "lead_sheet": 25,
    "key_cycling": 30,
    "song_aware_coaching": 40,
    "backing_track": 50,
    "motif_improvisation": 60,
    "practice_mission": 70,
    "composition": 80,
    "multitrack_recording": 90,
}

# Tempo bands offered per level, as a recommendation rather than a rule. A teacher overrides.
LEVEL_TEMPO: dict[str, tuple[int, int]] = {
    BEGINNER: (60, 88), INTERMEDIATE: (90, 140), ADVANCED: (120, 220),
}

# How many keys a level is asked to cycle. Twelve is the owner's advanced requirement.
LEVEL_KEY_COUNT: dict[str, int] = {BEGINNER: 0, INTERMEDIATE: 4, ADVANCED: 12}

MIN_ACTIVITY_MINUTES = 5
DEFAULT_GRANULARITY = 5


class GenerationError(ValueError):
    """A request that cannot produce an honest routine."""


# --- exact-sum allocation --------------------------------------------------------------------

def allocate(total_minutes: int, weights: Mapping[str, float], *,
             granularity: int = DEFAULT_GRANULARITY,
             minimum: int = MIN_ACTIVITY_MINUTES) -> dict[str, int]:
    """Split ``total_minutes`` across weighted activities so the parts sum **exactly** to it.

    Largest-remainder on a grid, with a floor per activity. If the floors cannot all fit, the
    lowest-weighted activities are dropped until they can -- a routine with four real blocks is
    worth more than nine two-minute ones.

    The grid is ``granularity`` when the total divides by it (90, 60, 45, 30 all do) and one minute
    otherwise, so an unusual total like 50 still lands exactly rather than being rounded away.
    """
    total = int(total_minutes)
    if total < minimum:
        raise GenerationError(
            f"a {total}-minute session cannot hold an activity of at least {minimum} minutes")
    positive = {k: float(v) for k, v in weights.items() if float(v) > 0}
    if not positive:
        raise GenerationError("no activities to allocate")

    grid = granularity if granularity > 0 and total % granularity == 0 else 1
    units_total = total // grid
    min_units = max(1, -(-minimum // grid))  # ceil, so a 5-minute floor survives a 1-minute grid

    ordered = sorted(positive.items(), key=lambda kv: (-kv[1], SEQUENCE_RANK.get(kv[0], 999), kv[0]))
    while ordered and len(ordered) * min_units > units_total:
        ordered.pop()                      # drop the lowest-weighted until the floors fit
    if not ordered:
        raise GenerationError(
            f"{total} minutes cannot hold even one activity of {minimum} minutes")

    keys = [k for k, _ in ordered]
    vals = [v for _, v in ordered]
    weight_sum = sum(vals)
    spare = units_total - len(keys) * min_units

    exact = [spare * v / weight_sum for v in vals]
    floors = [int(e) for e in exact]
    remainder = spare - sum(floors)
    # Hand the leftover units to the largest fractional parts; ties go to the heavier weight.
    order = sorted(range(len(keys)), key=lambda i: (-(exact[i] - floors[i]), -vals[i], keys[i]))
    for i in order[:remainder]:
        floors[i] += 1

    out = {keys[i]: (min_units + floors[i]) * grid for i in range(len(keys))}
    assert sum(out.values()) == total, (out, total)   # the property this function exists for
    return out


def redistribute(minutes: Mapping[str, int], *, total_minutes: int,
                 pinned: Iterable[str] = (),
                 granularity: int = DEFAULT_GRANULARITY,
                 minimum: int = MIN_ACTIVITY_MINUTES) -> dict[str, int]:
    """Offered, never imposed: re-balance the unpinned activities back to ``total_minutes``.

    The teacher changes one block from 15 to 20 minutes and may then ask for the rest to absorb it.
    Pinned activities keep their minutes exactly; the others are reallocated in their existing
    proportions.
    """
    current = {k: int(v) for k, v in minutes.items()}
    held = {k: current[k] for k in pinned if k in current}
    fixed_total = sum(held.values())
    free_total = int(total_minutes) - fixed_total
    free_keys = [k for k in current if k not in held]
    if not free_keys:
        if fixed_total != int(total_minutes):
            raise GenerationError(
                f"every activity is pinned at {fixed_total} minutes, which is not {total_minutes}")
        return dict(held)
    if free_total < len(free_keys) * minimum:
        # Honest failure rather than silently shrinking blocks below the floor.
        raise GenerationError(
            f"{free_total} minutes left for {len(free_keys)} unpinned activities cannot keep a "
            f"{minimum}-minute floor; unpin something or raise the total")
    weights = {k: max(float(current[k]), 0.1) for k in free_keys}
    out = dict(held)
    out.update(allocate(free_total, weights, granularity=granularity, minimum=minimum))
    return out


# --- the routine ------------------------------------------------------------------------------

@dataclass
class RoutineStep:
    """One activity in a generated draft. Every field is meant to be edited."""

    activity_kind: str
    minutes: int
    settings: dict[str, Any] = field(default_factory=dict)
    requirements: dict[str, Any] = field(default_factory=dict)
    objective: str = ""
    instructions: str = ""

    @property
    def label(self) -> str:
        return registry.get(self.activity_kind).label

    @property
    def evidence_level(self) -> str:
        return registry.get(self.activity_kind).evidence_level

    def describe_settings(self) -> list[str]:
        out = []
        for name, value in sorted(self.settings.items()):
            try:
                out.append(sel.describe(sel.from_json(name, value)))
            except sel.SpecError:
                continue
        return out


@dataclass
class Routine:
    """A draft practice session. Not an assignment until a teacher approves it."""

    title: str
    steps: list[RoutineStep]
    total_minutes: int
    level: str = INTERMEDIATE
    focuses: tuple[str, ...] = ("balanced",)
    instrument: str = ""
    genre: str = ""
    objective: str = ""
    generated: bool = True

    @property
    def allocated_minutes(self) -> int:
        """What the steps actually add up to. The interface shows this live as the teacher edits."""
        return sum(int(s.minutes) for s in self.steps)

    @property
    def balanced(self) -> bool:
        return self.allocated_minutes == int(self.total_minutes)

    @property
    def automatically_tracked_minutes(self) -> int:
        """Minutes the application can actually MEASURE.

        Deliberately not "minutes of automatically tracked activities": an activity whose only
        signal confirms that the tool was used cannot measure a minute, and counting its block here
        would tell a teacher their routine is measurable when it is not.
        """
        return sum(int(s.minutes) for s in self.steps
                   if registry.get(s.activity_kind).measures_duration)

    @property
    def confirmable_minutes(self) -> int:
        """Minutes in activities the application can confirm were used, but cannot time."""
        return sum(int(s.minutes) for s in self.steps
                   if not registry.get(s.activity_kind).measures_duration
                   and registry.get(s.activity_kind).all_signals)

    def evidence_summary(self) -> str:
        auto = self.automatically_tracked_minutes
        confirmable = self.confirmable_minutes
        total = self.allocated_minutes
        if not total:
            return "No activities yet"
        tail = ""
        if confirmable:
            tail = (f" The application can confirm that {confirmable} of those minutes' activities "
                    "were used, without timing them.")
        if auto == 0:
            return (f"All {total} minutes rely on the student reporting their practice." + tail)
        return (f"{auto} of {total} minutes can be measured by the application; "
                f"the remaining {total - auto} rely on the student reporting them." + tail)


# --- settings per activity ---------------------------------------------------------------------

def _song_spec(activity: str, *, genre: str, level: str, song: str,
               song_choices: Sequence[str]) -> Any:
    """How repertoire is prescribed, in the owner's modes A, C, D and F.

    A named song is exact. A list is the student's choice from the teacher's list. A genre becomes a
    catalog filter at the level's chart complexity -- and only when the filter actually matches
    something, because offering a student an empty choice is worse than leaving it open.
    """
    if song:
        return sel.exact("song", song).to_json()
    if song_choices:
        return sel.any_of("song", song_choices).to_json()
    chart = LEVEL_CHART.get(level, "")
    if genre:
        spec = sel.by_filter("song", genre=genre, chart_level=chart)
        if sel.resolve_options(spec):
            return spec.to_json()
        spec = sel.by_filter("song", genre=genre)          # the genre exists, the chart does not
        if sel.resolve_options(spec):
            return spec.to_json()
    return sel.student_choice("song", note="a piece you are currently working on").to_json()


def _step_settings(activity: str, *, level: str, genre: str, instrument: str, song: str,
                   song_choices: Sequence[str]) -> dict[str, Any]:
    kind = registry.get(activity)
    settings: dict[str, Any] = {}
    fields = set(kind.setting_fields)

    if "song" in fields:
        settings["song"] = _song_spec(activity, genre=genre, level=level, song=song,
                                      song_choices=song_choices)
    if "instrument" in fields and instrument:
        settings["instrument"] = sel.exact("instrument", instrument).to_json()
    if "tempo_bpm" in fields:
        low, high = LEVEL_TEMPO[level]
        settings["tempo_bpm"] = sel.in_range(
            "tempo_bpm", low, high, strength=sel.RECOMMENDED).to_json()
    if "required_keys" in fields:
        count = LEVEL_KEY_COUNT.get(level, 0)
        if count >= 12:
            settings["required_keys"] = sel.all_twelve_keys().to_json()
        elif count:
            settings["required_keys"] = sel.any_n_keys(count).to_json()
    if "key" in fields and "required_keys" not in settings:
        if level == BEGINNER:
            # A beginner gets one key to settle in, not a choice they have no basis to make.
            settings["key"] = sel.exact("key", "C", strength=sel.RECOMMENDED).to_json()
        elif "song" not in fields:
            # Scales and warmups have no song to take a key from, so the key is the choice.
            settings["key"] = sel.any_n_keys(1).to_json()
        # Otherwise leave it unset: the piece has a key, and asking a student to choose one for a
        # song that already has one is a worse default than saying nothing. A teacher who wants a
        # specific key sets it in the builder, which is one control.
    if "section" in fields and level != BEGINNER:
        settings["section"] = sel.student_choice(
            "section", note="whichever section needs the work").to_json()
    if "scale_type" in fields:
        settings["scale_type"] = sel.exact(
            "scale_type",
            "major and minor" if level == BEGINNER else
            "major, minor and dominant" if level == INTERMEDIATE else
            "modes, altered and diminished",
            strength=sel.RECOMMENDED).to_json()
    return settings


def _step_requirements(activity: str, minutes: int, *, level: str) -> dict[str, Any]:
    kind = registry.get(activity)
    out: dict[str, Any] = {}
    if "minutes" in kind.requirement_fields:
        out["minutes"] = int(minutes)
    if "required_keys" in kind.requirement_fields and LEVEL_KEY_COUNT.get(level, 0) >= 12:
        out["required_keys"] = 12
    return out


_OBJECTIVES: dict[str, str] = {
    "warmup_scales": "Even tone and clean articulation before anything else",
    "practice_melody": "Play the melody accurately and in time",
    "lead_sheet": "Read the chart without stopping",
    "key_cycling": "Hold the changes in every key, not only the comfortable ones",
    "song_aware_coaching": "Work the piece with the coach's guidance",
    "backing_track": "Play in time with the band, all the way through",
    "motif_improvisation": "Develop an idea rather than running patterns",
    "practice_mission": "Complete the mission's musical goal",
    "composition": "Write something and finish it",
    "multitrack_recording": "Record a take and listen back critically",
}


# --- the entry point --------------------------------------------------------------------------

def generate(*, total_minutes: int, level: str = INTERMEDIATE,
             focuses: Sequence[str] = ("balanced",), instrument: str = "", genre: str = "",
             song: str = "", song_choices: Sequence[str] = (),
             prefer: Sequence[str] = (), exclude: Sequence[str] = (),
             objective: str = "", title: str = "",
             granularity: int = DEFAULT_GRANULARITY) -> Routine:
    """Build an editable draft routine. Deterministic: same inputs, same routine."""
    level = str(level or INTERMEDIATE).lower()
    if level not in LEVELS:
        raise GenerationError(f"unknown level {level!r}; known: {list(LEVELS)}")
    chosen = tuple(f for f in (focuses or ("balanced",)) if f)
    unknown = [f for f in chosen if f not in FOCUS_WEIGHTS]
    if unknown:
        raise GenerationError(f"unknown focus {unknown}; known: {list(FOCUSES)}")

    weights = dict(LEVEL_ACTIVITIES[level])

    # A preferred activity the level does not normally include is still honoured -- the teacher's
    # judgment outranks the level table, which is only a default.
    for key in prefer:
        if key not in registry.BY_KEY:
            raise GenerationError(f"unknown activity {key!r}")
        weights[key] = weights.get(key, 1.0) * 2.5
    for focus in chosen:
        for key, factor in FOCUS_WEIGHTS[focus].items():
            if key in weights:
                weights[key] *= factor
    for key in exclude:
        weights.pop(key, None)
    if not weights:
        raise GenerationError("every activity for this level was excluded")

    minutes = allocate(total_minutes, weights, granularity=granularity)

    steps: list[RoutineStep] = []
    for key in sorted(minutes, key=lambda k: (SEQUENCE_RANK.get(k, 999), k)):
        steps.append(RoutineStep(
            activity_kind=key,
            minutes=minutes[key],
            settings=_step_settings(key, level=level, genre=genre, instrument=instrument,
                                    song=song, song_choices=song_choices),
            requirements=_step_requirements(key, minutes[key], level=level),
            objective=_OBJECTIVES.get(key, ""),
        ))

    focus_text = ", ".join(FOCUS_LABELS.get(f, f) for f in chosen)
    auto_title = title or (
        f"{level.capitalize()} {genre} — {focus_text}".replace(" — Balanced practice", "")
        if genre else f"{level.capitalize()} {focus_text}")
    return Routine(
        title=auto_title.strip(" —"),
        steps=steps,
        total_minutes=int(total_minutes),
        level=level,
        focuses=chosen,
        instrument=instrument,
        genre=genre,
        objective=objective or f"{focus_text} at {level} level",
    )
