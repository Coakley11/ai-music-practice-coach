"""The registry drives the assignment builder, and the evidence wording stays honest."""

from __future__ import annotations

from typing import Any

import pytest

import edu_activity_registry as registry
from edu_center_ui import (
    _REQUIREMENT_WIDGETS,
    _SETTING_WIDGETS,
    _evidence_note,
    _render_step_fields,
)


class StubColumn:
    def __init__(self, sink: list[str]) -> None:
        self.sink = sink

    def text_input(self, label, value="", **k):
        self.sink.append(str(label))
        return value

    def number_input(self, label, lo=0, hi=0, value=0, **k):
        self.sink.append(str(label))
        return value


class StubSt:
    def __init__(self) -> None:
        self.labels: list[str] = []

    def columns(self, n):
        count = n if isinstance(n, int) else len(n)
        return [StubColumn(self.labels) for _ in range(count)]


def test_every_registry_setting_has_a_widget():
    """A field an activity prescribes but the builder cannot render would silently vanish."""
    for activity in registry.ACTIVITIES:
        for field in activity.setting_fields:
            assert field in _SETTING_WIDGETS, f"{activity.key} prescribes {field} with no widget"


def test_every_registry_requirement_has_a_widget():
    for activity in registry.ACTIVITIES:
        for field in activity.requirement_fields:
            if field == "required_keys":
                continue  # taken from the settings, not asked for twice
            assert field in _REQUIREMENT_WIDGETS, (
                f"{activity.key} requires {field} with no widget"
            )


@pytest.mark.parametrize("key", registry.keys())
def test_a_step_renders_exactly_the_fields_its_activity_declares(key):
    activity = registry.get(key)
    st = StubSt()
    settings, requirements = _render_step_fields(st, activity, 0)
    expected = {
        _SETTING_WIDGETS[f]["label"] for f in activity.setting_fields if f in _SETTING_WIDGETS
    }
    expected |= {
        _REQUIREMENT_WIDGETS[f]["label"]
        for f in activity.requirement_fields if f in _REQUIREMENT_WIDGETS
    }
    assert set(st.labels) == expected, f"{key} rendered {set(st.labels) ^ expected} unexpectedly"


def test_key_cycling_carries_required_keys_into_its_requirements():
    settings, requirements = _render_step_fields(StubSt(), registry.get("key_cycling"), 0)
    assert requirements["required_keys"] == ["C", "F", "Bb", "Eb", "Ab", "Db"]


def test_self_reported_activities_say_the_app_cannot_tell():
    note = _evidence_note(registry.get("song_aware_coaching"))
    assert "Student-reported" in note
    assert "cannot tell" in note


def test_automatic_tracking_is_never_described_as_verified_performance():
    """The owner's standing requirement, asserted as text rather than trusted to reviewers."""
    note = _evidence_note(registry.get("key_cycling"))
    assert "accompaniment audio reaches" in note
    assert "not evidence that they played their instrument" in note
    lowered = note.lower()
    for forbidden in ("verified performance", "played correctly", "performed correctly",
                      "proves", "confirms the student played"):
        assert forbidden not in lowered, f"evidence note claims too much: {forbidden!r}"


def test_no_activity_note_overclaims():
    for activity in registry.ACTIVITIES:
        lowered = f"{activity.note} {_evidence_note(activity)}".lower()
        for forbidden in ("verified performance", "proof that the student played",
                          "played correctly"):
            assert forbidden not in lowered, f"{activity.key}: {forbidden!r}"
