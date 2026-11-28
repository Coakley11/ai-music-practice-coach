"""Generate Jam Session generates exactly what the form shows, and says so (user, 2026-11-27).

The user's case: Groove Style Latin, Concert Key C major, Intermediate, 130 BPM, Atmosphere Bright, Groove
Intensity Heavy -- generated and described as "Jazz trio · in D major · Latin · ~130 BPM · Mellow".
"""

from __future__ import annotations

from types import SimpleNamespace

import jam_card_art as jam_art
from music_workflow_pending_generated_progression import (
    PENDING_GENERATED_PROGRESSION_KEY,
    STYLE_JAM_GENERATED_SETTINGS_KEY,
    consume_pending_generated_progression,
    snapshot_generation_form,
)

try:
    from music_theory import display_key_label
except ImportError:  # pragma: no cover
    display_key_label = str


def _generator_form(**kw) -> dict:
    s = {
        "improv_entry_mode": "Jam Session Generator",
        "improv_ensemble": "Latin quartet",
        "improv_jam_style": "Latin",
        "improv_jam_key": "C",
        "improv_jam_difficulty": "Intermediate",
        "improv_jam_bpm": 130,
        "improv_jam_mood": "Bright",
        "improv_jam_intensity": "Heavy",
        # Style Jam's own controls hold other values: they must not leak into the Generator's jam.
        "improv_groove": "Light",
        "improv_mood": "Mellow",
    }
    s.update(kw)
    return s


def _press_generate(s: dict) -> None:
    from improvisation_intelligence_ui import _queue_jam_session_generation_intent

    _queue_jam_session_generation_intent(s)  # the button's on_click, with the form's values in session
    consume_pending_generated_progression(s)  # the next run's pre-widget consumer


def test_the_press_records_the_form_as_shown():
    s = _generator_form()
    form = snapshot_generation_form(s, "jam_session_generator")
    assert form == {"style": "Latin", "mood": "Bright", "intensity": "Heavy", "level": "Intermediate", "bpm": 130,
                    "ensemble": "Latin quartet", "key": "C"}


def test_a_stale_pending_key_does_not_beat_the_forms_key():
    s = _generator_form(_pending_improv_jam_key="D")  # queued by an earlier sidebar / hydrate path
    _press_generate(s)
    jam = s["improv_jam_session"]
    assert str(jam["key"]).startswith("C")
    assert (jam["style"], jam["bpm"], jam["mood"], jam["intensity"], jam["ensemble"]) == (
        "Latin", 130, "Bright", "Heavy", "Latin quartet")
    assert s["_pending_improv_jam_key"] == jam["key"]  # cannot re-key this jam on a later run


def test_the_summary_names_atmosphere_and_groove_intensity_apart():
    s = _generator_form()
    _press_generate(s)
    line = jam_art.generator_summary(s["improv_jam_session"], key_label=display_key_label)["line"]
    assert line.startswith("Latin quartet · in C major · Latin · ~130 BPM · Bright atmosphere · Heavy groove intensity")
    assert "Mellow" not in line and "Jazz trio" not in line


def test_a_later_form_change_is_noted_not_relabelled():
    s = _generator_form()
    _press_generate(s)
    jam = dict(s["improv_jam_session"])
    s["improv_jam_key"] = "D"
    s["improv_jam_mood"] = "Dark"
    line = jam_art.generator_summary(s["improv_jam_session"], key_label=display_key_label)["line"]
    assert "in C major" in line and "Bright atmosphere" in line  # still what was generated
    assert jam_art.settings_changed_note(jam, s, "jam_session_generator").startswith("Settings changed")
    s["improv_jam_key"], s["improv_jam_mood"] = "C major", "Bright"  # same key, other spelling
    assert jam_art.settings_changed_note(jam, s, "jam_session_generator") == ""


def test_a_jam_rebuilt_from_its_saved_record_keeps_its_own_choices():
    from improv_jam_session_projection import build_improv_jam_session_from_blob

    blob = SimpleNamespace(
        keys=SimpleNamespace(practice_tonic="C", practice_mode="major"), section_map={"A": ["C", "F"]},
        generated_session_id="g-1", style="Latin", tempo_bpm=130, mood="Bright", ensemble="Rock trio",
        play_intensity="Heavy", play_level="Intermediate",
    )
    jam = build_improv_jam_session_from_blob(blob, existing={})
    assert (jam["ensemble"], jam["mood"], jam["intensity"], jam["difficulty"]) == ("Rock trio", "Bright", "Heavy",
                                                                                    "Intermediate")
    assert jam["atmosphere"] == "daylight clarity, forward motion"  # the description, never the bare mood word
    line = jam_art.generator_summary(jam, key_label=display_key_label)["line"]
    assert "Mellow" not in line and "Jazz trio" not in line


def test_style_jam_heading_describes_what_was_generated():
    s = {
        "improv_entry_mode": "Style Jam Mode", "improv_style": "Funk", "improv_style_key": "E",
        "improv_difficulty": "Beginner", "improv_mood": "Bright", "improv_style_bpm": 104, "improv_groove": "Heavy",
        "_pending_improv_style_key": "G",
    }
    from improvisation_intelligence_ui import _queue_style_jam_generation_intent

    _queue_style_jam_generation_intent(s)
    assert s[PENDING_GENERATED_PROGRESSION_KEY]["form"]["key"] == "E"
    consume_pending_generated_progression(s)
    gen = s[STYLE_JAM_GENERATED_SETTINGS_KEY]
    assert (gen["style"], gen["key"], gen["mood"], gen["intensity"], gen["bpm"], gen["level"]) == (
        "Funk", "E", "Bright", "Heavy", 104, "Beginner")
    s["improv_mood"] = "Dark"
    assert jam_art.settings_changed_note(gen, s, "style_jam").startswith("Settings changed")


def test_one_press_generates_once(monkeypatch):
    # The pre-widget consumer handles the press; the in-tab "after click" step must not generate a second jam
    # (it used to queue a fresh request without the form and replace the first one).
    import improvisation_intelligence as ii
    from improvisation_intelligence_ui import _consume_generated_progression_after_click, _queue_jam_session_generation_intent

    calls = []
    real = ii.generate_jam_session
    monkeypatch.setattr(ii, "generate_jam_session", lambda **kw: calls.append(kw) or real(**kw))
    s = _generator_form()
    _queue_jam_session_generation_intent(s)
    consume_pending_generated_progression(s)  # pre-widget, same run
    first = dict(s["improv_jam_session"])
    _consume_generated_progression_after_click(s, owner="jam_session_generator")  # the button's True branch
    assert len(calls) == 1
    assert s["improv_jam_session"]["sections"] == first["sections"]


def test_a_control_change_keeps_the_title_in_step_with_the_record():
    from improv_jam_session_projection import sync_improv_jam_session_from_active_blob
    from music_workflow_generated_session import commit_style_jam_control_settings

    s = _generator_form(improv_ensemble="Jazz trio")
    _press_generate(s)
    before = dict(s["improv_jam_session"]["sections"])
    s["improv_jam_mood"] = "Dark"  # Atmosphere is a play setting: the jam's own record follows it
    commit_style_jam_control_settings(s, owner="jam_session_generator")
    sync_improv_jam_session_from_active_blob(s, writer="test", phase="jam_session_generator")
    jam = s["improv_jam_session"]
    assert jam["mood"] == "Dark" and jam["title"].startswith("Dark Latin")
    assert jam["sections"] == before  # the chords are not regenerated by a control change
    line = jam_art.generator_summary(jam, key_label=display_key_label)["line"]
    assert "Dark atmosphere" in line
