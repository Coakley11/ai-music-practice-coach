"""The rule-based routine generator.

The owner's worked example is the headline test: alto saxophone, intermediate, jazz, 90 minutes,
Monday/Wednesday/Friday, focused on improvisation and harmonic development. The rest check the
properties the brief states as requirements -- exact duration sums, genuinely different routines
per level, and a beginner who is not assumed to read charts or improvise through changes.
"""

import itertools

import pytest

import edu_activity_registry as registry
import edu_routine_generator as gen
import edu_selection as sel


# --- the property the allocator exists for -------------------------------------------------

def test_allocation_sums_exactly_across_many_shapes():
    # "The durations should add up exactly to the requested session length."
    weights = {"warmup_scales": 2.0, "key_cycling": 3.0, "song_aware_coaching": 2.5,
               "backing_track": 1.5, "motif_improvisation": 4.0, "lead_sheet": 0.5}
    for total in (15, 20, 25, 30, 35, 40, 45, 50, 60, 75, 90, 120, 150, 180):
        for count in range(1, len(weights) + 1):
            subset = dict(itertools.islice(weights.items(), count))
            out = gen.allocate(total, subset)
            assert sum(out.values()) == total, (total, subset, out)


def test_allocation_keeps_a_floor_and_drops_rather_than_slicing_thin():
    # Nine activities will not fit in 20 minutes at a 5-minute floor; four of them do.
    weights = {k: 1.0 for k in gen.SEQUENCE_RANK}
    out = gen.allocate(20, weights)
    assert sum(out.values()) == 20
    assert len(out) == 4
    assert all(v >= gen.MIN_ACTIVITY_MINUTES for v in out.values())


def test_allocation_lands_exactly_on_an_awkward_total():
    # 50 does not divide by 5, so the grid drops to one minute rather than rounding the total away.
    out = gen.allocate(50, {"a": 1.0, "b": 2.0, "c": 3.0})
    assert sum(out.values()) == 50


def test_allocation_refuses_an_impossible_session():
    with pytest.raises(gen.GenerationError):
        gen.allocate(3, {"warmup_scales": 1.0})


def test_heavier_weight_never_gets_fewer_minutes():
    out = gen.allocate(90, {"motif_improvisation": 4.0, "warmup_scales": 1.0})
    assert out["motif_improvisation"] > out["warmup_scales"]


# --- the owner's worked example ----------------------------------------------------------

def test_the_owners_ninety_minute_intermediate_jazz_example():
    routine = gen.generate(
        total_minutes=90, level="intermediate", instrument="Alto Saxophone", genre="Jazz",
        focuses=("improvisation", "harmony"),
    )
    assert routine.allocated_minutes == 90
    assert routine.balanced
    assert len(routine.steps) >= 5, "90 minutes should hold a real routine, not two long blocks"

    kinds = [s.activity_kind for s in routine.steps]
    # Both focuses had to shift emphasis, not just the first.
    improv = next(s for s in routine.steps if s.activity_kind == "motif_improvisation")
    harmony = next(s for s in routine.steps if s.activity_kind == "key_cycling")
    warmup = next(s for s in routine.steps if s.activity_kind == "warmup_scales")
    assert improv.minutes > warmup.minutes
    assert harmony.minutes > warmup.minutes

    # The instrument reaches every step that can carry one.
    for step in routine.steps:
        if "instrument" in registry.get(step.activity_kind).setting_fields:
            spec = sel.from_json("instrument", step.settings["instrument"])
            assert spec.values == ("Alto Saxophone",)

    # Repertoire is prescribed by genre at the level's chart complexity, from the real catalog.
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    song_spec = sel.from_json("song", coaching.settings["song"])
    assert song_spec.mode == sel.FILTER
    assert song_spec.filters["genre"] == "Jazz"
    assert sel.resolve_options(song_spec), "the filter must actually match catalog songs"


def test_generation_is_deterministic():
    kwargs = dict(total_minutes=90, level="intermediate", genre="Jazz",
                  focuses=("improvisation", "harmony"), instrument="Alto Saxophone")
    first = gen.generate(**kwargs)
    second = gen.generate(**kwargs)
    assert [(s.activity_kind, s.minutes) for s in first.steps] == \
           [(s.activity_kind, s.minutes) for s in second.steps]


# --- levels genuinely differ -----------------------------------------------------------------

def test_the_three_levels_produce_different_routines():
    routines = {lvl: gen.generate(total_minutes=90, level=lvl, genre="Jazz") for lvl in gen.LEVELS}
    shapes = {lvl: tuple((s.activity_kind, s.minutes) for s in r.steps)
              for lvl, r in routines.items()}
    assert len(set(shapes.values())) == 3, "a beginner routine must not equal an advanced one"
    for routine in routines.values():
        assert routine.allocated_minutes == 90


def test_a_beginner_is_not_asked_to_read_charts_or_cycle_keys():
    # "Do not assume that a beginner can already read complex notation, understand advanced
    #  harmony or improvise through chord changes."
    routine = gen.generate(total_minutes=90, level="beginner", genre="Jazz")
    kinds = {s.activity_kind for s in routine.steps}
    assert "lead_sheet" not in kinds
    assert "key_cycling" not in kinds


def test_a_beginner_gets_one_settled_key_not_a_choice():
    routine = gen.generate(total_minutes=60, level="beginner")
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    spec = sel.from_json("key", coaching.settings["key"])
    assert spec.mode == sel.EXACT


def test_an_advanced_routine_requires_all_twelve_keys():
    # "Improvisation through all 12 keys" is the owner's advanced requirement.
    routine = gen.generate(total_minutes=90, level="advanced")
    cycling = next(s for s in routine.steps if s.activity_kind == "key_cycling")
    spec = sel.from_json("required_keys", cycling.settings["required_keys"])
    assert set(spec.values) == set(sel.ALL_KEYS)
    assert cycling.requirements["required_keys"] == 12


def test_beginner_tempo_band_sits_below_the_advanced_one():
    beginner = gen.generate(total_minutes=60, level="beginner")
    advanced = gen.generate(total_minutes=60, level="advanced")
    b = sel.from_json("tempo_bpm", next(
        s for s in beginner.steps if "tempo_bpm" in s.settings).settings["tempo_bpm"])
    a = sel.from_json("tempo_bpm", next(
        s for s in advanced.steps if "tempo_bpm" in s.settings).settings["tempo_bpm"])
    assert b.high <= a.low
    assert b.strength == sel.RECOMMENDED, "a tempo band is advice, not a rule"


# --- focuses genuinely differ ----------------------------------------------------------------

def test_a_composition_routine_differs_from_an_improvisation_one():
    comp = gen.generate(total_minutes=90, level="advanced", focuses=("composition",))
    improv = gen.generate(total_minutes=90, level="advanced", focuses=("improvisation",))
    comp_minutes = {s.activity_kind: s.minutes for s in comp.steps}
    improv_minutes = {s.activity_kind: s.minutes for s in improv.steps}
    assert comp_minutes["composition"] > improv_minutes.get("composition", 0)
    assert improv_minutes["motif_improvisation"] > comp_minutes.get("motif_improvisation", 0)


def test_a_technical_routine_leads_with_technique():
    routine = gen.generate(total_minutes=90, level="intermediate", focuses=("technique",))
    minutes = {s.activity_kind: s.minutes for s in routine.steps}
    assert minutes["warmup_scales"] == max(minutes.values())


def test_a_reading_routine_leads_with_the_chart():
    routine = gen.generate(total_minutes=90, level="intermediate", focuses=("reading",))
    minutes = {s.activity_kind: s.minutes for s in routine.steps}
    assert minutes["lead_sheet"] == max(minutes.values())


def test_unknown_level_and_focus_are_refused():
    with pytest.raises(gen.GenerationError):
        gen.generate(total_minutes=60, level="virtuoso")
    with pytest.raises(gen.GenerationError):
        gen.generate(total_minutes=60, focuses=("vibes",))


# --- the teacher stays in control --------------------------------------------------------------

def test_excluding_an_activity_removes_it():
    routine = gen.generate(total_minutes=90, level="intermediate",
                           exclude=("warmup_scales", "multitrack_recording"))
    kinds = {s.activity_kind for s in routine.steps}
    assert "warmup_scales" not in kinds and "multitrack_recording" not in kinds
    assert routine.allocated_minutes == 90


def test_preferring_an_activity_the_level_omits_still_includes_it():
    # The teacher's judgment outranks the level table.
    routine = gen.generate(total_minutes=90, level="beginner", prefer=("lead_sheet",))
    assert "lead_sheet" in {s.activity_kind for s in routine.steps}


def test_excluding_everything_fails_loudly():
    with pytest.raises(gen.GenerationError):
        gen.generate(total_minutes=90, level="beginner",
                     exclude=tuple(gen.LEVEL_ACTIVITIES["beginner"]))


def test_a_named_song_overrides_the_genre_filter():
    routine = gen.generate(total_minutes=60, level="intermediate", genre="Jazz",
                           song="Autumn Leaves")
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    spec = sel.from_json("song", coaching.settings["song"])
    assert spec.mode == sel.EXACT and spec.values == ("Autumn Leaves",)


def test_a_teacher_song_list_becomes_the_students_choice():
    routine = gen.generate(total_minutes=60, level="intermediate",
                           song_choices=("Autumn Leaves", "Blue Bossa", "All of Me"))
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    spec = sel.from_json("song", coaching.settings["song"])
    assert spec.mode == sel.ANY_OF and len(spec.values) == 3


def test_an_unmatched_genre_leaves_the_choice_open_rather_than_offering_nothing():
    routine = gen.generate(total_minutes=60, level="beginner", genre="Klezmer")
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    spec = sel.from_json("song", coaching.settings["song"])
    assert spec.mode == sel.ANY, "an empty filter must not be handed to a student"


# --- musical sequencing ------------------------------------------------------------------------

def test_steps_come_out_in_musical_order():
    routine = gen.generate(total_minutes=120, level="advanced", focuses=("performance",))
    ranks = [gen.SEQUENCE_RANK[s.activity_kind] for s in routine.steps]
    assert ranks == sorted(ranks)
    kinds = [s.activity_kind for s in routine.steps]
    assert kinds[0] == "warmup_scales", "warm up first"
    if "multitrack_recording" in kinds:
        assert kinds[-1] == "multitrack_recording", "record at the end"


# --- what the teacher is told before assigning ---------------------------------------------------

def test_the_routine_states_how_much_of_it_can_actually_be_measured():
    routine = gen.generate(total_minutes=90, level="intermediate", focuses=("improvisation",))
    auto = routine.automatically_tracked_minutes
    assert 0 < auto < routine.allocated_minutes
    summary = routine.evidence_summary()
    assert "can be measured by the application" in summary
    assert "rely on the student reporting them" in summary


def test_a_routine_with_no_measurable_activity_says_so_plainly():
    routine = gen.generate(total_minutes=60, level="intermediate",
                           exclude=("key_cycling", "backing_track", "practice_melody"))
    assert routine.automatically_tracked_minutes == 0
    assert routine.evidence_summary().startswith("All 60 minutes rely on")


def test_settings_describe_themselves_for_the_interface():
    routine = gen.generate(total_minutes=90, level="advanced", genre="Jazz")
    cycling = next(s for s in routine.steps if s.activity_kind == "key_cycling")
    assert "All 12 keys" in cycling.describe_settings()


# --- redistribution: offered, never imposed ------------------------------------------------------

def test_redistribution_restores_the_requested_total():
    routine = gen.generate(total_minutes=90, level="intermediate")
    minutes = {s.activity_kind: s.minutes for s in routine.steps}
    minutes["key_cycling"] = minutes["key_cycling"] + 15        # the teacher stretched one block
    assert sum(minutes.values()) == 105
    rebalanced = gen.redistribute(minutes, total_minutes=90, pinned=("key_cycling",))
    assert sum(rebalanced.values()) == 90
    assert rebalanced["key_cycling"] == minutes["key_cycling"], "a pinned block is untouched"


def test_redistribution_fails_honestly_rather_than_shrinking_below_the_floor():
    minutes = {"warmup_scales": 10, "key_cycling": 10, "backing_track": 10, "lead_sheet": 10}
    with pytest.raises(gen.GenerationError) as exc:
        gen.redistribute(minutes, total_minutes=20,
                         pinned=("warmup_scales", "key_cycling"))
    assert "floor" in str(exc.value)


def test_pinning_everything_is_consistent_or_refused():
    minutes = {"warmup_scales": 30, "key_cycling": 60}
    assert gen.redistribute(minutes, total_minutes=90,
                            pinned=minutes.keys()) == minutes
    with pytest.raises(gen.GenerationError):
        gen.redistribute(minutes, total_minutes=120, pinned=minutes.keys())


# --- every generated step is a real registry activity ----------------------------------------

def test_every_generated_activity_exists_in_the_registry():
    for level in gen.LEVELS:
        for focus in gen.FOCUSES:
            routine = gen.generate(total_minutes=90, level=level, focuses=(focus,))
            for step in routine.steps:
                kind = registry.get(step.activity_kind)       # raises if unknown
                assert set(step.settings) <= set(kind.setting_fields)
                assert set(step.requirements) <= set(kind.requirement_fields)
            assert routine.allocated_minutes == 90, (level, focus)


def test_measurable_minutes_exclude_activities_that_can_only_be_confirmed():
    # Song-Aware Coaching emits a real signal but carries no duration. Counting its block as
    # measurable would tell a teacher their routine is timed when it is not.
    routine = gen.generate(total_minutes=90, level="intermediate", focuses=("repertoire",))
    coaching = next(s for s in routine.steps if s.activity_kind == "song_aware_coaching")
    assert coaching.minutes > 0
    measuring = sum(s.minutes for s in routine.steps
                    if registry.get(s.activity_kind).measures_duration)
    assert routine.automatically_tracked_minutes == measuring
    assert coaching.minutes not in (routine.automatically_tracked_minutes,) or measuring == 0
    assert routine.confirmable_minutes >= coaching.minutes


def test_the_summary_separates_measured_from_merely_confirmed():
    routine = gen.generate(total_minutes=90, level="intermediate", focuses=("repertoire",))
    summary = routine.evidence_summary()
    assert "can be measured by the application" in summary
    assert "were used, without timing them" in summary
