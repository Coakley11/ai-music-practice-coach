"""The registry must describe the application that exists, not one we wish existed.

Every declared studio page, resume kind and completion signal is checked against the real
application constants. A registry entry that names something absent is a broken deep link or a
fabricated evidence claim waiting to happen, so it fails here instead.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest

import edu_activity_registry as registry

REPO = Path(__file__).resolve().parents[1]


def _studio_page_ids() -> set[str]:
    """Parsed from app_ui.py rather than imported: importing it pulls in the whole UI layer."""
    source = (REPO / "app_ui.py").read_text(encoding="utf-8", errors="replace")
    match = re.search(r"STUDIO_PAGE_META: dict\[str, dict\[str, str\]\] = \{(.*?)\n\}", source, re.S)
    assert match, "STUDIO_PAGE_META not found in app_ui.py"
    return set(re.findall(r'^\s*"([a-z_]+)":', match.group(1), re.M))


def test_every_activity_targets_a_real_studio_page():
    pages = _studio_page_ids()
    assert pages, "no studio pages parsed"
    for activity in registry.ACTIVITIES:
        assert activity.studio_page in pages, (
            f"{activity.key} targets page {activity.studio_page!r}, which the app does not have"
        )


def test_every_activity_uses_a_real_resume_kind():
    from music_resume_payload import MUSIC_RESUME_KINDS

    for activity in registry.ACTIVITIES:
        assert activity.resume_kind in MUSIC_RESUME_KINDS, (
            f"{activity.key} uses resume kind {activity.resume_kind!r}, which is not one of "
            f"{MUSIC_RESUME_KINDS}"
        )


def test_the_only_named_signal_exists_in_the_application():
    """`audio_pass_finished` must correspond to a real call site, not a hopeful string."""
    source = (REPO / "backing_key_cycle.py").read_text(encoding="utf-8", errors="replace")
    assert "note_backing_pass_finished" in source
    assert "pass_signature" in source
    for activity in registry.ACTIVITIES:
        if activity.completion_signal is not None:
            assert activity.completion_signal in registry.KNOWN_COMPLETION_SIGNALS


def test_the_evidence_level_follows_what_the_signals_can_actually_establish():
    """Three distinct claims, three distinct levels. Collapsing any two of them overstates one.

    This replaces an earlier two-way version of the test, which asserted that any activity without a
    completion signal must be ``self_reported``. That was true while the only signals in the
    application carried durations. It stopped being true when engagement signals arrived, and the
    honest reading is not that the rule relaxed but that it was always three rules.
    """
    for activity in registry.ACTIVITIES:
        if not activity.all_signals:
            assert activity.evidence_level == registry.SELF_REPORTED, activity.key
            assert not activity.measures_duration, activity.key
        elif activity.completion_signal is None:
            assert activity.evidence_level == registry.CONFIRMED_UNTIMED, activity.key
            assert not activity.measures_duration, activity.key
        else:
            assert activity.evidence_level == registry.AUTO_TRACKED, activity.key
            assert activity.measures_duration, activity.key


def test_a_confirmation_can_never_be_counted_as_practice_time():
    """The exclusion of confirmed_untimed from DURATION_LEVELS is the guarantee, so pin it.

    Pinned against edu_minutes rather than the registry because that is where a minute total is
    actually computed, and because the whole point of using a level -- rather than an absent
    ``credited_seconds`` key -- is that the zero does not depend on the caller.
    """
    import edu_minutes

    assert edu_minutes.CONFIRMED_UNTIMED not in edu_minutes.DURATION_LEVELS
    row = {
        "level": edu_minutes.CONFIRMED_UNTIMED,
        # Deliberately contradictory: a caller that wrongly attached twenty minutes to a
        # confirmation. The rollup must still refuse it.
        "metrics": {"credited_seconds": 1200, "signal": "mission_started"},
    }
    assert edu_minutes.row_minutes(row) == 0.0
    assert edu_minutes.is_engagement(row) is True


def test_evidence_banked_before_the_new_level_keeps_its_meaning():
    """Old confirmations were auto_tracked with carries_duration false. Still read as engagement."""
    import edu_minutes

    legacy = {
        "level": edu_minutes.AUTO_TRACKED,
        "metrics": {"carries_duration": False, "signal": "composition_saved"},
    }
    assert edu_minutes.is_engagement(legacy) is True
    assert edu_minutes.row_minutes(legacy) == 0.0


def test_a_kind_cannot_claim_automatic_completion_without_a_signal():
    with pytest.raises(ValueError, match="no signal at all"):
        registry.ActivityKind(
            key="wishful", label="Wishful", studio_page="practice", resume_kind="practice",
            setting_fields=(), requirement_fields=(), completion_signal=None,
            evidence_level=registry.AUTO_TRACKED,
        )


def test_a_kind_cannot_invent_a_signal():
    with pytest.raises(ValueError, match="does not emit"):
        registry.ActivityKind(
            key="invented", label="Invented", studio_page="practice", resume_kind="practice",
            setting_fields=(), requirement_fields=(), completion_signal="student_played_well",
            evidence_level=registry.AUTO_TRACKED,
        )


def test_settings_activity_cannot_report_a_setting_that_was_never_prescribed():
    with pytest.raises(ValueError, match="does not prescribe"):
        registry.ActivityKind(
            key="mismatched", label="Mismatched", studio_page="practice", resume_kind="practice",
            setting_fields=("key",), requirement_fields=(), completion_signal=None,
            evidence_level=registry.SELF_REPORTED, settings_activity_fields=("tempo_bpm",),
        )


def test_an_activity_cannot_publish_a_level_it_does_not_earn():
    # song-aware coaching can be confirmed but never timed, so auto_tracked -- which a teacher reads
    # as "measured" -- is exactly the claim it must not be able to make.
    with pytest.raises(ValueError, match="may publish"):
        registry.refuse_unentitled_level("song_aware_coaching", registry.AUTO_TRACKED)
    # ... and the converse: an activity that really does measure cannot downgrade to a confirmation
    # either, because that would hide a measurement the teacher is entitled to see.
    with pytest.raises(ValueError, match="may publish"):
        registry.refuse_unentitled_level("key_cycling", registry.CONFIRMED_UNTIMED)
    registry.refuse_unentitled_level("key_cycling", registry.AUTO_TRACKED)
    registry.refuse_unentitled_level("song_aware_coaching", registry.CONFIRMED_UNTIMED)


def test_an_activity_can_never_publish_a_human_or_recording_level():
    for level in ("recording_submitted", "ai_analyzed", "teacher_reviewed"):
        with pytest.raises(ValueError, match="not something an activity publishes"):
            registry.refuse_unentitled_level("key_cycling", level)


def test_the_owners_eight_priorities_are_all_present():
    expected = {
        "key_cycling", "song_aware_coaching", "backing_track", "practice_melody", "lead_sheet",
        "motif_improvisation", "practice_mission", "warmup_scales", "composition",
        "multitrack_recording",
    }
    assert set(registry.keys()) == expected


def test_priority_order_is_preserved():
    assert registry.keys()[0] == "key_cycling"
    assert registry.keys()[1] == "song_aware_coaching"
    assert registry.keys()[2] == "backing_track"


def test_only_activities_with_a_real_audio_signal_are_automatically_tracked():
    """Which activities may claim automatic tracking, and on what terms.

    This test used to pin the list to exactly Key Cycling and Backing Track, and it caught the
    third addition rather than letting it through quietly -- which is what it was for. Practice
    Melody now qualifies because a melody handed to the Backing page runs through the same
    transport and therefore emits the same real signal. The guarantee is restated, not relaxed:

      * every automatically tracked activity names a signal the application genuinely emits;
      * the only unguarded ones are the two whose whole activity happens on that transport;
      * anything else must carry a guard AND say what the signal does not cover.
    """
    auto = [a for a in registry.ACTIVITIES if a.evidence_level == registry.AUTO_TRACKED]
    # This pin NARROWED when the confirmed_untimed level arrived, from six keys to three. The three
    # that left did not lose a capability -- the application still notices them -- they stopped
    # claiming a kind of evidence they never had. Any future edit that puts a key back into this set
    # is asserting that the application can time that activity, so it needs the same scrutiny.
    assert {a.key for a in auto} == {
        "key_cycling", "backing_track", "practice_melody",
    }, "a new automatically tracked activity needs a deliberate decision, not a quiet edit"
    confirm_only = {
        a.key for a in registry.ACTIVITIES if a.evidence_level == registry.CONFIRMED_UNTIMED
    }
    assert confirm_only == {
        "song_aware_coaching", "practice_mission", "composition",
    }, "a new confirm-only activity needs a deliberate decision too"
    for activity in auto:
        assert activity.all_signals
        for name in activity.all_signals:
            assert name in registry.SIGNALS

    # The distinction that matters most: which of them can put a NUMBER OF MINUTES on practice.
    measuring = {a.key for a in auto if a.measures_duration}
    assert measuring == {"key_cycling", "backing_track", "practice_melody"}, (
        "only a signal carrying a real length may credit minutes"
    )

    unguarded = {a.key for a in auto if a.measures_duration and not a.signal_guard}
    assert unguarded == {"key_cycling", "backing_track"}, (
        "only an activity that happens entirely on the audio transport may claim the signal "
        "without a guard"
    )
    for activity in auto:
        if activity.signal_guard or not activity.measures_duration:
            assert activity.signal_scope, (
                f"{activity.key} cannot measure the whole activity and must say so")


def test_the_database_accepts_every_registry_activity_key():
    """The CHECK constraint on edu_assignment_step must cover every key the registry offers.

    001 pinned this list before the registry existed, and a step built from a registry key was
    refused by the database — found by the integrated launch test, not by reading the code. The two
    lists are maintained in different files, so this asserts they still agree.
    """
    sql = (REPO / "edu" / "migrations" / "004_edu_activity_kinds.sql").read_text(
        encoding="utf-8", errors="replace"
    )
    allowed = set(re.findall(r"'([a-z_]+)'", sql))
    missing = set(registry.keys()) - allowed
    assert not missing, f"the database would refuse these activity kinds: {sorted(missing)}"


# --- guarded signals: one signal, more than one activity, without over-claiming ----------------

def test_every_declared_guard_is_actually_evaluated():
    # A guard that is declared but never checked would mean an activity banking evidence on a
    # condition nobody tests. The two sets must match exactly.
    import edu_tracking

    assert set(edu_tracking.SIGNAL_GUARDS) == set(registry.KNOWN_SIGNAL_GUARDS)


def test_a_guarded_activity_must_say_what_its_signal_covers():
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal="audio_pass_finished", evidence_level=registry.AUTO_TRACKED,
            signal_guard="melody_loaded_on_backing",
        )
    assert "does not say what it covers" in str(exc.value)


def test_a_guard_with_no_signal_is_refused():
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal=None, evidence_level=registry.SELF_REPORTED,
            signal_guard="melody_loaded_on_backing", signal_scope="covered",
        )
    assert "no signal to guard" in str(exc.value)


def test_an_unevaluated_guard_name_is_refused():
    with pytest.raises(ValueError):
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal="audio_pass_finished", evidence_level=registry.AUTO_TRACKED,
            signal_guard="student_definitely_played", signal_scope="covered",
        )


def test_practice_melody_is_tracked_only_on_the_route_that_emits_a_signal():
    melody = registry.get("practice_melody")
    assert melody.completion_signal == "audio_pass_finished"
    assert melody.signal_guard == "melody_loaded_on_backing"
    assert "Backing page" in melody.signal_scope
    assert "student-reported" in melody.signal_scope


# --- engagement signals: real, but never minutes ----------------------------------------------

def test_a_minute_crediting_signal_cannot_be_declared_as_engagement():
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal=None, evidence_level=registry.AUTO_TRACKED,
            engagement_signals=("audio_pass_finished",), signal_scope="covered")
    assert "belongs under completion_signal" in str(exc.value)


def test_an_engagement_signal_cannot_be_declared_as_the_completion_signal():
    # This is the inversion that would turn "they opened the coach" into practice minutes.
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal="song_coaching_used", evidence_level=registry.AUTO_TRACKED)
    assert "an interaction is not a measurement" in str(exc.value)


def test_an_activity_that_cannot_time_itself_must_say_so():
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal=None, evidence_level=registry.CONFIRMED_UNTIMED,
            engagement_signals=("song_coaching_used",))
    assert "cannot measure how long for" in str(exc.value)


def test_an_engagement_only_activity_cannot_claim_the_measured_level():
    """The level check must fire before the signal_scope check, not instead of it.

    The test above builds its activity at confirmed_untimed deliberately: built at auto_tracked, as
    an earlier version did, this check fires first and the signal_scope invariant is never reached,
    so that test would pass while testing nothing.
    """
    with pytest.raises(ValueError) as exc:
        registry.ActivityKind(
            key="x", label="X", studio_page="practice", resume_kind="practice",
            setting_fields=("song",), requirement_fields=("minutes",),
            completion_signal=None, evidence_level=registry.AUTO_TRACKED,
            engagement_signals=("song_coaching_used",), signal_scope="covered")
    assert "minutes were measured when nothing measured them" in str(exc.value)


def test_an_unknown_signal_name_is_refused_in_either_slot():
    for kwargs in ({"completion_signal": "telepathy"},
                   {"completion_signal": None, "engagement_signals": ("telepathy",),
                    "signal_scope": "covered"}):
        with pytest.raises(ValueError):
            registry.ActivityKind(
                key="x", label="X", studio_page="practice", resume_kind="practice",
                setting_fields=("song",), requirement_fields=("minutes",),
                evidence_level=registry.AUTO_TRACKED, **kwargs)


def test_every_declared_signal_says_what_it_means_and_whether_it_carries_time():
    for name, signal in registry.SIGNALS.items():
        assert signal.name == name
        assert signal.emitter, f"{name} must name where it comes from"
        assert len(signal.means) > 30, f"{name} must say what it establishes, in plain words"
        assert isinstance(signal.credits_minutes, bool)


def test_only_the_audio_pass_carries_a_duration():
    assert registry.MINUTE_CREDITING_SIGNALS == {"audio_pass_finished"}


def test_the_mission_signal_is_marked_as_a_start_not_a_completion():
    # The application's own comment says a generated example is a start, never proof of completion.
    assert registry.SIGNALS["mission_started"].is_start_only is True
    assert "BEGUN and nothing more" in registry.SIGNALS["mission_started"].means


def test_an_activity_with_no_signals_at_all_stays_self_reported():
    for activity in registry.ACTIVITIES:
        if not activity.all_signals:
            assert activity.evidence_level == registry.SELF_REPORTED


def test_every_engagement_signal_an_activity_names_is_one_a_hook_can_raise():
    # All three pass through music_progress_activity._emit, which is where the hook lives.
    import edu_tracking  # noqa: F401  -- import proves the pairing module loads
    for activity in registry.ACTIVITIES:
        for name in activity.engagement_signals:
            assert registry.SIGNALS[name].credits_minutes is False


def test_a_confirmation_never_satisfies_a_rule_that_demands_measured_practice():
    """Where confirmed_untimed sits in the ordering is a safety property, not a presentation choice.

    ``meets_verification_minimum`` is ``index(attained) >= index(minimum)``. Put confirmed_untimed
    anywhere above auto_tracked and a completion rule asking for measured practice is satisfied by
    "the student opened the tool", which is the whole error this level exists to prevent.
    """
    import edu_access
    import edu_verification

    assert edu_access.VERIFICATION_LEVELS == edu_verification.VERIFICATION_LEVELS, (
        "the two copies of the ordering have drifted apart"
    )
    levels = edu_access.VERIFICATION_LEVELS
    assert levels.index("confirmed_untimed") < levels.index("auto_tracked")
    assert levels.index("confirmed_untimed") < levels.index("self_reported")

    assert not edu_access.meets_verification_minimum("confirmed_untimed", "auto_tracked")
    assert not edu_access.meets_verification_minimum("confirmed_untimed", "self_reported")
    assert edu_access.meets_verification_minimum("auto_tracked", "auto_tracked")

    # It must still be writable by the student's own account, or every confirmation the application
    # banks would be refused before it reached the database.
    assert "confirmed_untimed" in edu_access.STUDENT_WRITABLE_LEVELS

    # And it must have words to be shown with, in both presenters.
    import edu_center_ui
    assert "confirmed_untimed" in edu_center_ui.LEVEL_PRESENTATION
    assert edu_verification.activity_label("confirmed_untimed") != "No performance assessment"
