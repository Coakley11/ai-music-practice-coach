"""Assignment launch links: the student's own workspace, and never a foreign one.

The risk these cover: suite_deep_links.build_music_continue_url always writes suite_workspace, so a
naive assignment builder would bake the TEACHER's workspace into a link handed to a student.
"""

from __future__ import annotations

from urllib.parse import parse_qs, urlparse

import pytest

from edu_launch import (
    FORBIDDEN_PARAMS,
    LAUNCHABLE_ACTIVITY_KINDS,
    LaunchRefused,
    activity_page,
    build_assignment_launch_url,
    is_launchable,
    payload_is_workspace_free,
    sanitize_launch_payload,
)

STUDENT_WS = "u1a2b3c4d5e6f708192a3"
TEACHER_WS = "ub9c8d7e6f5a4938271b0"
BASE = "https://example.invalid/app"


def params_of(url: str) -> dict[str, list[str]]:
    return parse_qs(urlparse(url).query)


# --- sanitizing what gets stored -------------------------------------------------


def test_sanitize_strips_workspace_keys():
    payload = {"workspace_id": TEACHER_WS, "pick_key": "catalog::blue-bossa", "studio_page": "backing"}
    cleaned = sanitize_launch_payload(payload)
    assert "workspace_id" not in cleaned
    assert cleaned["pick_key"] == "catalog::blue-bossa"


def test_sanitize_strips_nested_workspace_keys():
    payload = {"backing": {"workspace_id": TEACHER_WS, "bpm": 120}}
    cleaned = sanitize_launch_payload(payload)
    assert cleaned["backing"] == {"bpm": 120}


def test_sanitize_tolerates_non_dicts():
    assert sanitize_launch_payload(None) == {}
    assert sanitize_launch_payload("nonsense") == {}
    assert sanitize_launch_payload(["a"]) == {}


def test_payload_is_workspace_free_detects_top_level_and_nested():
    assert payload_is_workspace_free({"bpm": 120}) is True
    assert payload_is_workspace_free({"workspace_id": TEACHER_WS}) is False
    assert payload_is_workspace_free({"backing": {"suite_workspace": TEACHER_WS}}) is False


def test_blank_workspace_value_does_not_trip_the_guard():
    assert payload_is_workspace_free({"workspace_id": ""}) is True


# --- refusing wrong launches -------------------------------------------------------


def test_launch_refuses_a_payload_that_still_names_a_workspace():
    with pytest.raises(LaunchRefused):
        build_assignment_launch_url(
            activity_kind="backing_track",
            launch_payload={"workspace_id": TEACHER_WS},
            student_workspace_id=STUDENT_WS,
            base_url=BASE,
        )


def test_launch_refuses_when_the_resolved_workspace_is_not_the_expected_one():
    with pytest.raises(LaunchRefused):
        build_assignment_launch_url(
            activity_kind="backing_track",
            student_workspace_id=TEACHER_WS,
            expected_workspace_id=STUDENT_WS,
            base_url=BASE,
        )


def test_launch_refuses_without_a_resolved_student_workspace():
    with pytest.raises(LaunchRefused):
        build_assignment_launch_url(
            activity_kind="backing_track", student_workspace_id="", base_url=BASE
        )


def test_matching_expected_workspace_is_allowed():
    url = build_assignment_launch_url(
        activity_kind="backing_track",
        student_workspace_id=STUDENT_WS,
        expected_workspace_id=STUDENT_WS,
        base_url=BASE,
    )
    assert url.startswith(BASE)


# --- what the URL may and may not carry ---------------------------------------------


def test_launch_url_never_carries_a_workspace_or_session_parameter():
    url = build_assignment_launch_url(
        activity_kind="key_cycling",
        launch_payload={"studio_page": "backing"},
        settings={"pick_key": "catalog::blue-bossa", "bpm": 120},
        student_workspace_id=STUDENT_WS,
        base_url=BASE,
    )
    keys = set(params_of(url))
    assert keys.isdisjoint(FORBIDDEN_PARAMS)
    assert STUDENT_WS not in url
    assert TEACHER_WS not in url


def test_prescribed_settings_reach_the_link():
    url = build_assignment_launch_url(
        activity_kind="song_coaching",
        settings={
            "pick_key": "catalog::blue-bossa",
            "display_key": "Cm",
            "bpm": 120,
            "section_focus": "verse",
            "instrument": "tenor saxophone",
        },
        student_workspace_id=STUDENT_WS,
        base_url=BASE,
    )
    p = params_of(url)
    assert p["suite_pick_key"] == ["catalog::blue-bossa"]
    assert p["suite_display_key"] == ["Cm"]
    assert p["suite_bpm"] == ["120"]
    assert p["suite_section_focus"] == ["verse"]
    assert p["suite_instrument"] == ["tenor saxophone"]
    assert p["suite_page"] == ["practice"]
    assert p["suite_entry_mode"] == ["assignment"]


def test_unknown_settings_are_dropped_not_passed_through():
    url = build_assignment_launch_url(
        activity_kind="backing_track",
        settings={"bpm": 100, "suite_workspace": TEACHER_WS, "evil": "x", "suite_sid": "abc"},
        student_workspace_id=STUDENT_WS,
        base_url=BASE,
    )
    p = params_of(url)
    assert p["suite_bpm"] == ["100"]
    assert "evil" not in p
    assert "suite_workspace" not in p
    assert "suite_sid" not in p


def test_assignment_and_step_ids_travel_for_attribution():
    url = build_assignment_launch_url(
        activity_kind="backing_track",
        student_workspace_id=STUDENT_WS,
        assignment_id="assign-1",
        step_id="step-2",
        base_url=BASE,
    )
    p = params_of(url)
    assert p["edu_assignment"] == ["assign-1"]
    assert p["edu_step"] == ["step-2"]


def test_empty_settings_are_omitted_rather_than_sent_blank():
    url = build_assignment_launch_url(
        activity_kind="backing_track",
        settings={"bpm": "", "groove": None, "mood": "   "},
        student_workspace_id=STUDENT_WS,
        base_url=BASE,
    )
    p = params_of(url)
    assert "suite_bpm" not in p
    assert "suite_groove" not in p
    assert "suite_mood" not in p


# --- activity kinds ------------------------------------------------------------------


def test_only_addressable_activity_kinds_are_launchable():
    assert is_launchable("key_cycling") is True
    assert is_launchable("song_coaching") is True
    # No addressable exercise object exists for these yet (plan §1.5).
    assert is_launchable("warmup") is False
    assert is_launchable("technique") is False
    assert is_launchable("") is False
    assert is_launchable("nonsense") is False


def test_unlaunchable_kind_returns_empty_rather_than_a_broken_link():
    assert (
        build_assignment_launch_url(
            activity_kind="warmup", student_workspace_id=STUDENT_WS, base_url=BASE
        )
        == ""
    )


def test_every_launchable_kind_has_a_page():
    for kind in LAUNCHABLE_ACTIVITY_KINDS:
        assert activity_page(kind), f"{kind} has no studio page"


def test_key_cycling_opens_on_backing_and_coaching_on_practice():
    assert activity_page("key_cycling") == "backing"
    assert activity_page("song_coaching") == "practice"
    assert activity_page("custom_progression") == "custom"
