"""The registry of assignable activities.

Adding a new assignable feature should be a **declaration**, not a new code path. Everything
downstream reads this: the assignment builder renders its fields from it, ``edu_launch`` maps the
page and resume kind from it, the evidence helper refuses a level a kind is not entitled to claim,
and the interface labels come from it.

The property that makes honesty structural:

    completion_signal is None  =>  evidence_level must be 'self_reported'

A feature cannot claim automatically tracked completion unless it names a real signal that the
application actually emits. This is enforced in ``__post_init__``, so it is not something anyone has
to remember, and ``edu/tests/test_edu_activity_registry.py`` checks every declared page, resume kind
and signal against the real application rather than against this file's own idea of them.

What a registry entry is NOT: it is not a copy of the feature. The Center stores an activity key and
a settings payload; the exercise itself stays where it already lives.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

# The six levels, in the order they are shown. Only the first three can ever be produced by the
# application on its own; the rest require a person or a recording.
AUTO_TRACKED = "auto_tracked"
SELF_REPORTED = "self_reported"
#: The application saw the student use the tool, but cannot say for how long. This is a level in its
#: own right because the alternative -- storing it as ``auto_tracked`` and leaving ``credited_seconds``
#: out -- makes "no minutes" depend on every call site remembering to omit a key, and makes a row that
#: means "a mission was started" indistinguishable from one that means "we measured 20 minutes".
CONFIRMED_UNTIMED = "confirmed_untimed"

# ---------------------------------------------------------------------------------------------
# Signals
# ---------------------------------------------------------------------------------------------
#
# Two kinds, and conflating them would be the dishonesty this module exists to prevent.
#
# A COMPLETION signal carries a measurable quantity, so it can credit practice minutes. Today there
# is exactly one: a finished audio pass, whose length comes from the arrangement (bars x beats /
# tempo) rather than from a clock.
#
# An ENGAGEMENT signal establishes that the student genuinely used the tool -- the coach built a
# plan for this song, a composition was saved to the library -- but carries no duration. It cannot
# credit a single minute, and a dashboard that let it would be inventing time. It answers "did they
# do this?", never "for how long?".
#
# The owner's instruction was that activities must not stay permanently student-reported merely
# because they emit no completion event. Engagement signals are how that is honoured without
# pretending an interaction is a measurement.


@dataclass(frozen=True)
class CompletionSignal:
    """One signal the application genuinely emits, and exactly what it establishes."""

    name: str
    emitter: str
    means: str
    credits_minutes: bool
    #: True when the signal fires on starting something rather than finishing it. Such a signal may
    #: never mark a step complete -- only that it was begun.
    is_start_only: bool = False


SIGNALS: dict[str, CompletionSignal] = {
    "audio_pass_finished": CompletionSignal(
        name="audio_pass_finished",
        emitter="backing_key_cycle.note_backing_pass_finished(pass_signature=...)",
        means="accompaniment audio reached the end of a pass; not instrumental performance",
        credits_minutes=True,
    ),
    "song_coaching_used": CompletionSignal(
        name="song_coaching_used",
        emitter="music_progress_activity.report_coaching_used (once per song/instrument/key visit, "
                "after a successful plan build)",
        means="the coach built a practice plan for this song; the student opened and used the tool, "
              "which is not a measure of how long they practised or of how they played",
        credits_minutes=False,
    ),
    "composition_saved": CompletionSignal(
        name="composition_saved",
        emitter="music_progress_activity.report_composition_saved (explicit library save only; "
                "autosaves never call it)",
        means="a composition was deliberately saved to the library; an artefact exists, which says "
              "nothing about how long it took or how it sounds",
        credits_minutes=False,
    ),
    "mission_started": CompletionSignal(
        name="mission_started",
        emitter="music_progress_activity.report_mission_started",
        means="a Practice Mission example was generated; the mission was BEGUN and nothing more",
        credits_minutes=False,
        is_start_only=True,
    ),
}

#: Backwards-compatible name. Every signal a registry entry may name.
KNOWN_COMPLETION_SIGNALS: frozenset[str] = frozenset(SIGNALS)

#: Signals that may contribute practice minutes. Checked by edu_minutes, not by convention.
MINUTE_CREDITING_SIGNALS: frozenset[str] = frozenset(
    name for name, signal in SIGNALS.items() if signal.credits_minutes)

# Guards that narrow a signal to the route it actually observes.
#
# One signal can serve more than one activity, but not blindly. A finished backing pass happens on
# the Backing page whether the student is playing a plain backing track or working a Practice
# Melody that was handed over to that page. Crediting a Practice Melody step for a pass with no
# melody loaded would be crediting the wrong thing, so the activity names a condition that must
# hold at the moment the signal fires, and ``edu_tracking`` evaluates it against the live session.
#
#   melody_loaded_on_backing -> practice_melody_backing.BACKING_MELODY_KEY holds a melody
KNOWN_SIGNAL_GUARDS: frozenset[str] = frozenset({"melody_loaded_on_backing"})

# Settings a teacher can prescribe. The assignment builder renders exactly the fields a kind lists.
SETTING_FIELDS: frozenset[str] = frozenset({
    "song", "section", "key", "tempo_bpm", "feel", "instrument", "bars", "beats_per_bar",
    "required_keys", "exercise", "scale_type", "melody_mode", "mission", "take_count",
})

REQUIREMENT_FIELDS: frozenset[str] = frozenset({
    "minutes", "passes", "required_keys", "repetitions", "takes", "submissions",
})


@dataclass(frozen=True)
class ActivityKind:
    key: str
    label: str
    studio_page: str
    resume_kind: str
    setting_fields: tuple[str, ...]
    requirement_fields: tuple[str, ...]
    completion_signal: str | None
    evidence_level: str
    #: Signals that confirm the student used the tool but carry no duration.
    engagement_signals: tuple[str, ...] = ()
    settings_activity_fields: tuple[str, ...] = ()
    #: A condition that must hold when the signal fires, when the signal alone is too broad.
    signal_guard: str = ""
    #: What the signal does and does not cover, in words a teacher reads. Required with a guard,
    #: because "automatically tracked" and "automatically tracked when practised this way" are
    #: different statements about a student.
    signal_scope: str = ""
    note: str = ""
    extras: dict[str, Any] = field(default_factory=dict)

    @property
    def all_signals(self) -> tuple[str, ...]:
        """Every signal this activity names, completion first."""
        head = (self.completion_signal,) if self.completion_signal else ()
        return head + tuple(self.engagement_signals)

    @property
    def measures_duration(self) -> bool:
        """Whether the application can put a number of minutes on this activity at all.

        False for an activity that can only confirm it was used. The distinction has to be visible
        everywhere a teacher sees a total, because "we know they used it" and "we know they
        practised 20 minutes" are different claims.
        """
        return self.evidence_level == AUTO_TRACKED

    def __post_init__(self) -> None:
        if not self.all_signals and self.evidence_level != SELF_REPORTED:
            raise ValueError(
                f"activity {self.key!r} claims evidence level {self.evidence_level!r} with no "
                "signal at all. A feature that emits nothing can only be self-reported — "
                "the application has no way to know the student played anything."
            )
        for name in self.all_signals:
            if name not in SIGNALS:
                raise ValueError(
                    f"activity {self.key!r} names signal {name!r}, which the application does "
                    f"not emit. Known signals: {sorted(SIGNALS)}"
                )
        if self.completion_signal is not None:
            if not SIGNALS[self.completion_signal].credits_minutes:
                raise ValueError(
                    f"activity {self.key!r} names {self.completion_signal!r} as its completion "
                    "signal, but that signal carries no duration. Declare it under "
                    "engagement_signals instead: an interaction is not a measurement."
                )
        for name in self.engagement_signals:
            if SIGNALS[name].credits_minutes:
                raise ValueError(
                    f"activity {self.key!r} lists {name!r} as engagement, but it carries a "
                    "duration and belongs under completion_signal"
                )
        if self.completion_signal is not None and self.evidence_level != AUTO_TRACKED:
            raise ValueError(
                f"activity {self.key!r} names completion signal {self.completion_signal!r}, which "
                f"carries a duration, but claims {self.evidence_level!r}; it produces "
                f"{AUTO_TRACKED!r}"
            )
        if (
            self.completion_signal is None
            and self.engagement_signals
            and self.evidence_level != CONFIRMED_UNTIMED
        ):
            raise ValueError(
                f"activity {self.key!r} has only engagement signals but claims "
                f"{self.evidence_level!r}. An interaction the application noticed is "
                f"{CONFIRMED_UNTIMED!r}: claiming {AUTO_TRACKED!r} would tell a teacher the "
                "student's minutes were measured when nothing measured them."
            )
        # An activity with only engagement signals cannot measure duration, and must say so in the
        # words a teacher reads, because "automatically tracked" would otherwise be heard as
        # "we know how long they practised".
        if self.all_signals and self.completion_signal is None and not self.signal_scope:
            raise ValueError(
                f"activity {self.key!r} can confirm that the student used the tool but cannot "
                "measure how long for, and must say so in signal_scope"
            )
        if self.signal_guard:
            if self.completion_signal is None:
                raise ValueError(
                    f"activity {self.key!r} names guard {self.signal_guard!r} but no signal to "
                    "guard"
                )
            if self.signal_guard not in KNOWN_SIGNAL_GUARDS:
                raise ValueError(
                    f"activity {self.key!r} names signal guard {self.signal_guard!r}, which "
                    f"nothing evaluates. Known: {sorted(KNOWN_SIGNAL_GUARDS)}"
                )
            if not self.signal_scope:
                raise ValueError(
                    f"activity {self.key!r} has a guarded signal but does not say what it covers; "
                    "a partial measurement presented as a whole one is the thing this registry "
                    "exists to prevent"
                )
        unknown = set(self.setting_fields) - SETTING_FIELDS
        if unknown:
            raise ValueError(f"activity {self.key!r} declares unknown settings: {sorted(unknown)}")
        unknown_req = set(self.requirement_fields) - REQUIREMENT_FIELDS
        if unknown_req:
            raise ValueError(
                f"activity {self.key!r} declares unknown requirements: {sorted(unknown_req)}"
            )
        stray = set(self.settings_activity_fields) - set(self.setting_fields)
        if stray:
            raise ValueError(
                f"activity {self.key!r} would report assigned-vs-used for settings it does not "
                f"prescribe: {sorted(stray)}"
            )


# The owner's Phase 2 priority order. Melodies and lead sheets are listed together in the priority
# list but are separate activities, so they are separate entries.
ACTIVITIES: tuple[ActivityKind, ...] = (
    ActivityKind(
        key="key_cycling",
        label="Key Cycling",
        studio_page="backing",
        resume_kind="backing",
        setting_fields=("song", "required_keys", "tempo_bpm", "feel", "instrument", "bars",
                        "beats_per_bar"),
        requirement_fields=("required_keys", "passes", "minutes"),
        completion_signal="audio_pass_finished",
        evidence_level=AUTO_TRACKED,
        settings_activity_fields=("tempo_bpm", "feel", "instrument"),
        note="The one activity with real automatic evidence today: a pass is counted only when the "
             "audio actually reached the end of the cycle.",
    ),
    ActivityKind(
        key="song_aware_coaching",
        label="Song-Aware Coaching",
        studio_page="practice",
        resume_kind="practice",
        setting_fields=("song", "section", "key", "tempo_bpm", "instrument"),
        requirement_fields=("minutes",),
        completion_signal=None,
        evidence_level=CONFIRMED_UNTIMED,
        engagement_signals=("song_coaching_used",),
        settings_activity_fields=("key", "tempo_bpm", "section"),
        signal_scope="The application can confirm the coach built a practice plan for this song, "
                     "once per song, instrument and key. It cannot measure how long the student "
                     "worked, so the minutes remain student-reported.",
        note="The coach emits a real, deduplicated event when a plan is built successfully. That "
             "is evidence the tool was used on this song -- not a duration, and not a judgment of "
             "the playing.",
    ),
    ActivityKind(
        key="backing_track",
        label="Backing Track practice",
        studio_page="backing",
        resume_kind="backing",
        setting_fields=("song", "section", "key", "tempo_bpm", "feel", "instrument"),
        requirement_fields=("passes", "minutes"),
        completion_signal="audio_pass_finished",
        evidence_level=AUTO_TRACKED,
        settings_activity_fields=("key", "tempo_bpm", "feel"),
        note="A finished pass counts. A track left playing does not: mounting the page emits no "
             "count, by existing design in music_activity.observe_backing_practice.",
    ),
    ActivityKind(
        key="practice_melody",
        label="Practice Melody",
        studio_page="practice",
        resume_kind="practice",
        setting_fields=("song", "section", "key", "tempo_bpm", "melody_mode", "instrument"),
        requirement_fields=("minutes", "repetitions"),
        completion_signal="audio_pass_finished",
        evidence_level=AUTO_TRACKED,
        settings_activity_fields=("key", "tempo_bpm", "melody_mode"),
        signal_guard="melody_loaded_on_backing",
        signal_scope="Measured only when the melody is practised on the Backing page, where the "
                     "transport emits a finished pass. A melody worked through on the Practice "
                     "page emits nothing, and that practice is student-reported.",
        note="No new signal and no new hook: a Practice Melody handed over to Backing already runs "
             "through the same transport, so the existing pass signal covers that route. The guard "
             "is what keeps a plain backing pass from being credited as melody practice.",
    ),
    ActivityKind(
        key="lead_sheet",
        label="Lead Sheet",
        studio_page="practice",
        resume_kind="practice",
        setting_fields=("song", "section", "key", "instrument"),
        requirement_fields=("minutes",),
        completion_signal=None,
        evidence_level=SELF_REPORTED,
        settings_activity_fields=("key", "section"),
    ),
    ActivityKind(
        key="motif_improvisation",
        label="Motifs & Improvisation",
        studio_page="creative",
        resume_kind="creative",
        setting_fields=("song", "key", "tempo_bpm", "exercise", "instrument"),
        requirement_fields=("minutes", "repetitions"),
        completion_signal=None,
        evidence_level=SELF_REPORTED,
        settings_activity_fields=("key", "tempo_bpm"),
    ),
    ActivityKind(
        key="practice_mission",
        label="Practice Mission",
        studio_page="creative",
        resume_kind="creative",
        setting_fields=("mission", "song", "key", "tempo_bpm"),
        requirement_fields=("minutes",),
        completion_signal=None,
        evidence_level=CONFIRMED_UNTIMED,
        engagement_signals=("mission_started",),
        settings_activity_fields=("key", "tempo_bpm"),
        signal_scope="The application can confirm a mission was STARTED -- an example was "
                     "generated. It cannot tell whether the student finished it or how long they "
                     "spent, so completion and minutes remain student-reported.",
        note="The app's own comment on this event is 'a generated Mission example is a start, "
             "never proof of completion', and that is exactly how it is used here.",
    ),
    ActivityKind(
        key="warmup_scales",
        label="Warmups, Scales & Arpeggios",
        studio_page="practice",
        resume_kind="tone",
        setting_fields=("exercise", "scale_type", "key", "tempo_bpm", "instrument"),
        requirement_fields=("minutes", "repetitions"),
        completion_signal=None,
        evidence_level=SELF_REPORTED,
        settings_activity_fields=("key", "tempo_bpm", "scale_type"),
        note="The existing warmup plan is AMI-conversation-scoped and has no addressable exercise "
             "object, so an assignment names the exercise in text until one exists.",
    ),
    ActivityKind(
        key="composition",
        label="Composition",
        studio_page="composer",
        resume_kind="creative",
        setting_fields=("song", "key", "tempo_bpm", "feel", "exercise"),
        requirement_fields=("minutes", "submissions"),
        completion_signal=None,
        evidence_level=CONFIRMED_UNTIMED,
        engagement_signals=("composition_saved",),
        settings_activity_fields=("key", "tempo_bpm", "feel"),
        signal_scope="The application can confirm a composition was deliberately saved to the "
                     "library -- an artefact exists. It cannot measure how long the writing took, "
                     "so the minutes remain student-reported.",
        note="Only an explicit, confirmed save emits this; autosaves never do. Composition Studio "
             "has no resume kind of its own, so 'creative' is the nearest and the launch builder "
             "falls back to page navigation.",
    ),
    ActivityKind(
        key="multitrack_recording",
        label="Multitrack Recording",
        studio_page="multitrack",
        resume_kind="multitrack",
        setting_fields=("song", "section", "key", "tempo_bpm", "instrument", "take_count"),
        requirement_fields=("takes", "submissions", "minutes"),
        completion_signal=None,
        evidence_level=SELF_REPORTED,
        settings_activity_fields=("key", "tempo_bpm", "section"),
        note="A submitted recording is a separate evidence level, not automatic completion. "
             "Recording that something happened is not assessing how it sounded.",
    ),
)

BY_KEY: dict[str, ActivityKind] = {a.key: a for a in ACTIVITIES}


def get(key: str) -> ActivityKind:
    try:
        return BY_KEY[str(key)]
    except KeyError:
        raise ValueError(f"unknown activity {key!r}; known: {sorted(BY_KEY)}") from None


def keys() -> tuple[str, ...]:
    return tuple(a.key for a in ACTIVITIES)


def choices() -> tuple[tuple[str, str], ...]:
    """(key, label) pairs in the owner's priority order, for a picker."""
    return tuple((a.key, a.label) for a in ACTIVITIES)


def permitted_evidence_level(key: str) -> str:
    """The highest level this activity's own signal may claim. Never more."""
    return get(key).evidence_level


def refuse_unentitled_level(key: str, level: str) -> None:
    """Raise if an activity is about to publish a level it is not entitled to produce.

    Teacher review, a submitted recording and an AI assessment are published by those paths, not by
    an activity's own signal, so an activity claiming them would be the system asserting something
    nobody did.
    """
    activity = get(key)
    publishable = (AUTO_TRACKED, SELF_REPORTED, CONFIRMED_UNTIMED)
    if level in publishable and level != activity.evidence_level:
        raise ValueError(
            f"activity {key!r} may publish {activity.evidence_level!r}, not {level!r}"
        )
    if level not in publishable:
        raise ValueError(
            f"{level!r} is not something an activity publishes: it comes from a recording, an AI "
            "assessment or a teacher's review"
        )
