"""Selection specs: the range between 'play exactly this' and 'choose whatever you like'.

These tests check the two properties the owner's brief turns on: that a difference from a
requirement is distinguished from a difference from a suggestion, and that difficulty is never
fabricated -- it is chart-version availability, read from the real catalog.
"""

import pytest

import edu_selection as sel


# --- construction refuses specs that cannot mean anything ---------------------------------------

def test_exact_takes_one_value():
    with pytest.raises(sel.SpecError):
        sel.SelectionSpec("song", sel.EXACT, ("Autumn Leaves", "Blue Bossa"))


def test_inverted_range_is_refused():
    with pytest.raises(sel.SpecError):
        sel.in_range("tempo_bpm", 160, 120)


def test_range_on_a_non_numeric_field_is_refused():
    with pytest.raises(sel.SpecError):
        sel.SelectionSpec("song", sel.RANGE, low=1, high=5)


def test_filter_refuses_a_field_the_catalog_does_not_carry():
    with pytest.raises(sel.SpecError) as exc:
        sel.SelectionSpec("song", sel.FILTER, filters={"mood": "sad"})
    assert "genre and chart_versions" in str(exc.value)


def test_filter_refuses_an_invented_chart_level():
    with pytest.raises(sel.SpecError):
        sel.by_filter("song", chart_level="Expert")


def test_unrestricted_choice_cannot_be_required():
    # There is nothing to require, so calling it 'required' would be a claim about nothing.
    with pytest.raises(sel.SpecError) as exc:
        sel.SelectionSpec("song", sel.ANY, strength=sel.REQUIRED)
    assert "nothing to require" in str(exc.value)


def test_cannot_ask_for_more_choices_than_offered():
    with pytest.raises(sel.SpecError):
        sel.any_of("song", ["Autumn Leaves", "Blue Bossa"], choose=3)


# --- a bare scalar keeps meaning what it always meant -------------------------------------------

def test_scalar_reads_as_exact_and_required():
    spec = sel.from_json("key", "Bb")
    assert spec.mode == sel.EXACT and spec.strength == sel.REQUIRED
    assert spec.values == ("Bb",)


def test_list_reads_as_all_of():
    spec = sel.from_json("required_keys", ["C", "F", "Bb"])
    assert spec.mode == sel.ALL_OF and spec.values == ("C", "F", "Bb")


def test_round_trips_through_json():
    spec = sel.any_of("song", ["Autumn Leaves", "Blue Bossa", "All of Me"], choose=2)
    again = sel.from_json("song", spec.to_json())
    assert again == spec


# --- the seven song modes the owner listed -------------------------------------------------------

def test_mode_a_specific_song():
    assert sel.describe(sel.exact("song", "Autumn Leaves")) == "Song: Autumn Leaves"


def test_mode_b_several_required_songs():
    spec = sel.all_of("song", ["Autumn Leaves", "Blue Bossa", "All of Me"])
    text = sel.describe(spec)
    assert "all required" in text and "Blue Bossa" in text


def test_mode_c_student_picks_from_the_teachers_list():
    spec = sel.any_of("song", ["Autumn Leaves", "Blue Bossa", "All of Me", "Take Five",
                               "So What"], choose=1)
    assert sel.describe(spec).startswith("Student chooses from:")
    assert sel.selectable_count(spec) == 5


def test_mode_d_by_genre_resolves_against_the_real_catalog():
    spec = sel.by_filter("song", genre="Jazz")
    options = sel.resolve_options(spec)
    assert len(options) > 20, "the catalog really does carry a large jazz set"
    assert "Student chooses a Jazz song" in sel.describe(spec)


def test_mode_e_difficulty_is_described_as_a_chart_not_as_the_song():
    # The honesty requirement: the catalog has no difficulty rating, only chart versions.
    spec = sel.by_filter("song", chart_level="Intermediate")
    text = sel.describe(spec)
    assert "has an Intermediate chart" in text
    assert "intermediate song" not in text.lower()
    assert "has a Beginner chart" in sel.describe(sel.by_filter("song", chart_level="Beginner"))
    assert "has an Advanced chart" in sel.describe(sel.by_filter("song", chart_level="Advanced"))


def test_mode_f_combined_filters_narrow_the_set():
    jazz = set(sel.resolve_options(sel.by_filter("song", genre="Jazz")))
    jazz_intermediate = set(sel.resolve_options(
        sel.by_filter("song", genre="Jazz", chart_level="Intermediate")))
    assert jazz_intermediate <= jazz
    assert jazz_intermediate, "jazz songs with an intermediate chart exist"


def test_songs_without_chart_versions_are_excluded_not_guessed():
    from song_catalog.catalog import curated_song_records
    records = list(curated_song_records())
    chartless = {str(r.get("title")) for r in records if not (r.get("chart_versions") or {})}
    assert chartless, "the catalog really does contain songs with no chart versions"
    for level in sel.CHART_LEVELS:
        selected = set(sel.catalog_songs(chart_level=level))
        assert not (selected & chartless), (
            f"a song with no chart versions was offered as {level}")


def test_mode_g_unrestricted_exposes_no_library_contents():
    spec = sel.student_choice("song", note="anything you are working on")
    # The teacher building the assignment must not receive a listing of the student's own songs.
    assert sel.resolve_options(spec) == ()
    assert sel.selectable_count(spec) is None
    assert "their own library" in sel.describe(spec)


def test_only_a_song_comes_from_a_library():
    # A section, a tempo or a groove belongs to the piece, not to a library, so the song wording
    # must not be reused for them.
    assert sel.describe(sel.student_choice("section")) == "Student chooses the section"
    assert sel.describe(sel.student_choice("feel")) == "Student chooses the groove"
    assert "library" not in sel.describe(sel.student_choice("tempo_bpm"))


def test_a_single_free_key_is_not_spelled_out_as_twelve():
    assert sel.describe(sel.any_n_keys(1)) == "Any key — student chooses"


# --- settings get the same range ------------------------------------------------------------------

def test_all_twelve_keys_reads_as_itself():
    assert sel.describe(sel.all_twelve_keys()) == "All 12 keys"


def test_any_three_keys_is_the_students_choice():
    spec = sel.any_n_keys(3)
    assert sel.describe(spec) == "Any 3 of the 12 keys — student chooses"
    assert spec.strength == sel.STUDENT_CHOICE


def test_tempo_band():
    assert sel.describe(sel.in_range("tempo_bpm", 100, 120)) == "Tempo: between 100 and 120 BPM"


# --- the verdict distinction this whole module exists for --------------------------------------

def test_meeting_a_requirement_is_satisfied():
    c = sel.compare(sel.exact("key", "Bb"), "Bb")
    assert c.verdict == sel.SATISFIED


def test_breaking_a_requirement_is_a_violation():
    c = sel.compare(sel.exact("key", "Bb", strength=sel.REQUIRED), "C")
    assert c.verdict == sel.VIOLATION and c.is_violation


def test_differing_from_a_recommendation_is_not_a_failure():
    c = sel.compare(sel.exact("key", "Bb", strength=sel.RECOMMENDED), "C")
    assert c.verdict == sel.DIFFERS
    assert not c.is_violation


def test_a_free_choice_is_never_a_difference():
    # The student was asked to choose. They chose. There is nothing to report as wrong.
    c = sel.compare(sel.student_choice("song"), "Blue Bossa")
    assert c.verdict == sel.OPEN
    assert c.used == "Blue Bossa"


def test_choosing_off_the_approved_list_is_caught():
    spec = sel.any_of("song", ["Autumn Leaves", "Blue Bossa"], strength=sel.REQUIRED)
    c = sel.compare(spec, "Giant Steps")
    assert c.verdict == sel.VIOLATION
    assert "not on the approved list" in c.detail


def test_choosing_too_few_from_the_list_is_caught():
    spec = sel.any_of("required_keys", list(sel.ALL_KEYS), choose=3, strength=sel.REQUIRED)
    c = sel.compare(spec, ["C", "F"])
    assert c.verdict == sel.VIOLATION
    assert "2 of 3" in c.detail


def test_tempo_outside_the_band_is_caught_and_inside_is_not():
    spec = sel.in_range("tempo_bpm", 100, 120)
    assert sel.compare(spec, 160).verdict == sel.VIOLATION
    assert sel.compare(spec, 110).verdict == sel.SATISFIED
    assert sel.compare(spec, 100).verdict == sel.SATISFIED  # inclusive at both ends
    assert sel.compare(spec, 120).verdict == sel.SATISFIED


def test_a_missing_value_is_unreported_not_a_violation():
    # An activity that reports nothing has not broken a rule; we simply do not know.
    c = sel.compare(sel.exact("key", "Bb"), None)
    assert c.verdict == sel.UNREPORTED
    assert not c.is_violation


def test_missing_required_songs_are_named():
    spec = sel.all_of("song", ["Autumn Leaves", "Blue Bossa", "All of Me"])
    c = sel.compare(spec, ["Autumn Leaves"])
    assert c.verdict == sel.VIOLATION
    assert "Blue Bossa" in c.detail and "All of Me" in c.detail


def test_compare_all_reports_every_setting_and_filters_violations():
    settings = {
        "key": "Bb",
        "tempo_bpm": sel.in_range("tempo_bpm", 100, 120).to_json(),
        "song": sel.student_choice("song").to_json(),
    }
    used = {"key": "C", "tempo_bpm": 110, "song": "Blue Bossa"}
    comparisons = sel.compare_all(settings, used)
    assert len(comparisons) == 3
    bad = sel.violations(comparisons)
    assert [c.field_name for c in bad] == ["key"]


def test_strength_note_explains_what_a_difference_would_mean():
    assert sel.strength_note(sel.exact("key", "C")) == "Required"
    assert "not marked wrong" in sel.strength_note(
        sel.exact("key", "C", strength=sel.RECOMMENDED))
    assert "recorded for the teacher" in sel.strength_note(sel.student_choice("song"))
