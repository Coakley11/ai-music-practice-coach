"""The builder interface's own logic -- the parts that are decisions rather than widgets.

The interface is the one piece no automated test has driven in a browser yet, so everything in it
that could be wrong *without* being visibly broken is pulled out and checked here: which selection
modes a field may offer, how a stored spec maps back onto a control, and above all the wording that
tells a teacher what an activity's evidence actually proves.
"""

import pytest

import edu_activity_registry as registry
import edu_program_ui as ui
import edu_selection as sel


# --- the mode table and the registry must not drift apart --------------------------------

def test_every_registry_setting_field_has_a_mode_table_and_no_others():
    declared: set[str] = set()
    for activity in registry.ACTIVITIES:
        declared |= set(activity.setting_fields)
    assert set(ui._FIELD_MODES) == declared, (
        "a field with no entry would render as plain text with no choice of latitude, and an entry "
        "for a field nothing declares is dead weight")


def test_every_offered_mode_is_one_the_selection_module_understands():
    known = set(ui._MODE_LABELS)
    for field_name, modes in ui._FIELD_MODES.items():
        assert set(modes) <= known, field_name
        assert modes, f"{field_name} offers no modes at all"


def test_fields_that_cannot_vary_offer_only_an_exact_value():
    # A tempo has a range; an instrument does not. Offering "student's choice" of instrument
    # would be offering something the assignment cannot mean.
    assert ui._FIELD_MODES["instrument"] == ("exact",)
    assert "range" in ui._FIELD_MODES["tempo_bpm"]
    assert "filter" in ui._FIELD_MODES["song"]
    assert "range" not in ui._FIELD_MODES["song"]


def test_required_keys_offers_all_twelve():
    assert "all_twelve" in ui._FIELD_MODES["required_keys"]


# --- a stored spec maps back onto the control that produced it ----------------------------

@pytest.mark.parametrize("spec,expected", [
    (sel.exact("song", "Autumn Leaves"), "exact"),
    (sel.all_of("song", ["Autumn Leaves", "Blue Bossa"]), "all_of"),
    (sel.any_of("song", ["Autumn Leaves", "Blue Bossa"]), "any_of"),
    (sel.by_filter("song", genre="Jazz"), "filter"),
    (sel.student_choice("song"), "any"),
])
def test_a_song_spec_reopens_on_the_control_that_made_it(spec, expected):
    assert ui._current_ui_mode(spec, "song", ui._FIELD_MODES["song"]) == expected


def test_all_twelve_keys_reopens_as_all_twelve_not_as_a_long_list():
    mode = ui._current_ui_mode(sel.all_twelve_keys(), "required_keys",
                               ui._FIELD_MODES["required_keys"])
    assert mode == "all_twelve"


def test_a_shorter_key_list_reopens_as_a_list():
    spec = sel.all_of("required_keys", ["C", "F", "Bb"])
    assert ui._current_ui_mode(spec, "required_keys",
                               ui._FIELD_MODES["required_keys"]) == "all_of"


def test_a_tempo_range_reopens_as_a_range():
    assert ui._current_ui_mode(sel.in_range("tempo_bpm", 100, 120), "tempo_bpm",
                               ui._FIELD_MODES["tempo_bpm"]) == "range"


def test_an_unset_setting_falls_back_to_the_first_mode():
    assert ui._current_ui_mode(None, "song", ui._FIELD_MODES["song"]) == "exact"


def test_a_mode_the_field_cannot_offer_falls_back_rather_than_crashing():
    # An instrument spec stored as a free choice by some older path must still render.
    spec = sel.student_choice("instrument")
    assert ui._current_ui_mode(spec, "instrument", ui._FIELD_MODES["instrument"]) == "exact"


# --- changing strength changes only strength ------------------------------------------------

def test_restating_strength_preserves_everything_else():
    spec = sel.any_of("song", ["Autumn Leaves", "Blue Bossa", "All of Me"], choose=2)
    changed = ui._with_strength(spec, sel.REQUIRED)
    assert changed.strength == sel.REQUIRED
    assert changed.values == spec.values
    assert changed.choose_count == spec.choose_count
    assert changed.mode == spec.mode


def test_restating_strength_on_a_range_keeps_its_bounds():
    changed = ui._with_strength(sel.in_range("tempo_bpm", 100, 120), sel.RECOMMENDED)
    assert (changed.low, changed.high) == (100, 120)
    assert changed.strength == sel.RECOMMENDED


def test_restating_strength_on_a_filter_keeps_its_filters():
    changed = ui._with_strength(sel.by_filter("song", genre="Jazz", chart_level="Advanced"),
                                sel.STUDENT_CHOICE)
    assert changed.filters == {"genre": "Jazz", "chart_level": "Advanced"}


# --- the wording: what the teacher is told evidence proves -----------------------------------

def test_an_activity_with_no_signal_is_described_as_student_reported():
    # Chosen by the property under test, not by name. This test used to hard-code song-aware
    # coaching, which has since gained an engagement signal -- so the test was asserting
    # "student-reported" about an activity the application had learned to confirm.
    signal_less = [a for a in registry.ACTIVITIES if not a.all_signals]
    assert signal_less, "the fixture is meaningless if every activity emits something"
    for activity in signal_less:
        caption = ui.evidence_caption(activity)
        assert caption.startswith("Student-reported"), activity.key
        assert "what the student says they did" in caption, activity.key


def test_an_unguarded_signal_says_what_it_observed_and_what_it_did_not():
    caption = ui.evidence_caption(registry.get("key_cycling"))
    assert "reaches the end" in caption
    assert "not evidence the student played their instrument" in caption
    assert "nothing about how it sounded" in caption


def test_a_guarded_signal_states_its_limit_rather_than_claiming_the_whole_activity():
    caption = ui.evidence_caption(registry.get("practice_melody"))
    assert "with a limit" in caption
    assert "Backing page" in caption


def test_no_caption_anywhere_claims_the_student_performed_correctly():
    forbidden = ("played correctly", "performed correctly", "verified performance",
                 "proves the student", "confirms the student")
    for activity in registry.ACTIVITIES:
        caption = ui.evidence_caption(activity).lower()
        for phrase in forbidden:
            assert phrase not in caption, (activity.key, phrase)


# --- the student's one-line view of a step ------------------------------------------------

def test_a_step_summary_names_the_activity_its_minutes_and_its_settings():
    step = {
        "activity_kind": "key_cycling",
        "minutes": 15,
        "settings": {
            "song": sel.exact("song", "Blue Bossa").to_json(),
            "required_keys": sel.all_twelve_keys().to_json(),
        },
    }
    summary = ui._step_summary(step)
    assert summary.startswith("Key Cycling - 15 min")
    assert "Blue Bossa" in summary
    assert "All 12 keys" in summary


def test_a_step_summary_falls_back_to_the_requirement_when_minutes_are_not_set():
    step = {"activity_kind": "lead_sheet", "requirements": {"minutes": 20}, "settings": {}}
    assert "20 min" in ui._step_summary(step)


def test_a_step_summary_survives_an_activity_the_registry_does_not_know():
    assert ui._step_summary({"activity_kind": "future_feature"}).startswith("future_feature")


def test_a_step_summary_shows_a_free_choice_as_a_choice():
    step = {"activity_kind": "song_aware_coaching", "minutes": 20,
            "settings": {"song": sel.student_choice(
                "song", note="whatever you are working on").to_json()}}
    summary = ui._step_summary(step)
    assert "Student chooses any song" in summary


# --- the module must not need Streamlit just to be imported --------------------------------

def test_the_module_imports_without_a_streamlit_runtime():
    # Streamlit is fetched inside _st(), so importing the module -- which the app does at startup
    # before any page renders -- cannot depend on a running script context.
    import importlib
    importlib.reload(ui)
    assert callable(ui.render_program_builder)


# --- recording submission: offered only for a recording the app actually knows about -----------

def test_no_recording_means_no_submission_control():
    # There is deliberately no free-text box for a pointer: a student typing an arbitrary
    # reference would be submitting something nobody can verify is theirs.
    assert ui._available_recording({}) == {}
    assert ui._available_recording({ui.RECORDING_CONTEXT_KEY: {}}) == {}
    assert ui._available_recording({ui.RECORDING_CONTEXT_KEY: "not a dict"}) == {}


def test_a_context_with_no_recording_id_is_not_submittable():
    session = {ui.RECORDING_CONTEXT_KEY: {"filename": "take-1.wav", "song": "Blue Bossa"}}
    assert ui._available_recording(session) == {}


def test_the_students_own_recording_is_offered():
    session = {ui.RECORDING_CONTEXT_KEY: {
        "recording_id": "abc123", "filename": "take-1.wav", "song": "Blue Bossa",
        "display_key": "Cm"}}
    found = ui._available_recording(session)
    assert found["recording_id"] == "abc123"
    assert found["filename"] == "take-1.wav"
    assert found["song"] == "Blue Bossa"


def test_an_activity_that_can_be_confirmed_but_not_timed_says_exactly_that():
    confirmable = [
        a for a in registry.ACTIVITIES
        if a.all_signals and a.completion_signal is None
    ]
    assert confirmable, "the fixture is meaningless if nothing is confirm-only"
    for activity in confirmable:
        caption = ui.evidence_caption(activity)
        assert caption.startswith("Confirmed, but not timed:"), activity.key
        # Assert the claim, not the phrasing. An earlier version of this test required the literal
        # "cannot measure", which a reworded -- and more accurate -- caption failed while saying the
        # same thing. What must hold is that the caption disclaims timing and hands the minutes back
        # to the student, however it chooses to word it.
        assert "student-reported" in caption.lower(), activity.key
        assert any(
            phrase in caption.lower()
            for phrase in ("cannot measure", "cannot tell", "how long")
        ), activity.key
        assert "measured" not in caption.lower().split("student-reported")[0], activity.key


def test_the_four_evidence_cases_are_all_distinguishable():
    captions = {
        "measured": ui.evidence_caption(registry.get("key_cycling")),
        "measured_limited": ui.evidence_caption(registry.get("practice_melody")),
        "confirmed": ui.evidence_caption(registry.get("song_aware_coaching")),
        "reported": ui.evidence_caption(registry.get("lead_sheet")),
    }
    assert len(set(captions.values())) == 4
    assert captions["reported"].startswith("Student-reported")
    assert "with a limit" in captions["measured_limited"]
