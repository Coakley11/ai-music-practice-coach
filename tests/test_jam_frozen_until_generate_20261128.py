"""A generated jam keeps what it was generated with until the next Generate (user decision 2026-11-28, "Freeze all").

The Jam Session Generator / Entry & Style Jam forms define the NEXT jam: editing them never changes the existing
jam's original settings, chords, title or audio. Practising the existing jam is Backing's job: its Practice Key
transposes the current jam (the original key is kept), and BPM / groove / scope / repeats / Key Cycling are play
settings. The Backing card keeps "Generated" and "Practising now" apart.
"""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

import backing_jam_card as card
import jam_card_art as jam_art
from jam_generation_form import FORM_KEYS, generated_configuration, generation_form_values, seed_generation_form
from music_workflow_pending_generated_progression import consume_pending_generated_progression

try:
    from music_theory import display_key_label
except ImportError:  # pragma: no cover
    display_key_label = str

GEN, SJ = "jam_session_generator", "style_jam"
GF, SF = FORM_KEYS[GEN], FORM_KEYS[SJ]
UI = Path(__file__).resolve().parents[1] / "improvisation_intelligence_ui.py"

# A form change after Generate, per setting: (Generator form value, Style Jam form value)
LATER = {"key": ("E", "Bb"), "mood": ("Dark", "Dark"), "intensity": ("Light", "Light"), "bpm": (88, 150),
         "style": ("Funk", "Blues"), "level": ("Advanced", "Advanced")}


def _generated_generator() -> dict:
    s = {
        "studio_page": "creative", "improv_entry_mode": "Jam Session Generator",
        GF["ensemble"]: "Latin quartet", GF["style"]: "Latin", GF["key"]: "C", GF["level"]: "Intermediate",
        GF["bpm"]: 130, GF["mood"]: "Bright", GF["intensity"]: "Heavy",
    }
    from improvisation_intelligence_ui import _queue_jam_session_generation_intent

    _queue_jam_session_generation_intent(s)
    consume_pending_generated_progression(s)
    return s


def _generated_style_jam() -> dict:
    s = {
        "studio_page": "creative", "improv_entry_mode": "Style Jam Mode",
        SF["style"]: "Funk", SF["key"]: "E", SF["level"]: "Beginner", SF["mood"]: "Bright", SF["bpm"]: 104,
        SF["intensity"]: "Heavy",
    }
    from improvisation_intelligence_ui import _queue_style_jam_generation_intent

    _queue_style_jam_generation_intent(s)
    consume_pending_generated_progression(s)
    return s


def _next_runs(s: dict, owner: str, n: int = 3) -> None:
    """What the page does on the following runs before and while the form is drawn."""
    from improv_jam_session_projection import sync_improv_jam_session_from_active_blob
    from jam_control_ownership import seed_jam_controls_before_mount

    for _ in range(n):
        seed_jam_controls_before_mount(s, owner)
        seed_generation_form(s, owner)
        sync_improv_jam_session_from_active_blob(s, writer="test", phase=owner)


def _jam_snapshot(s: dict, owner: str) -> dict:
    from backing_context import build_entry_jam_context
    from jam_control_ownership import CONTROL_KEYS

    ctx = build_entry_jam_context(s)
    jam = s.get("improv_jam_session") if owner == GEN else None
    return {
        "config": generated_configuration(s, owner),
        "jam_keys": {k: s.get(v) for k, v in CONTROL_KEYS[owner].items()},
        "key": s.get("improv_jam_key" if owner == GEN else "improv_style_key"),
        "record": copy.deepcopy({k: jam.get(k) for k in ("title", "key", "sections", "style", "mood", "intensity",
                                                         "difficulty", "bpm", "ensemble")}) if jam else None,
        "sections": copy.deepcopy(s.get("improv_generated_sections")) if owner == SJ else None,
        "ctx": (getattr(ctx, "style", None), getattr(ctx, "mood", None), getattr(ctx, "bpm", None),
                getattr(ctx, "key", None), getattr(ctx, "groove_intensity", None), getattr(ctx, "difficulty", None))
        if ctx is not None else None,
    }


@pytest.mark.parametrize("playing", [False, True], ids=["stopped", "playing"])
@pytest.mark.parametrize("setting", list(LATER))
@pytest.mark.parametrize("owner", [GEN, SJ])
def test_a_form_change_after_generate_leaves_the_jam_as_generated(owner, setting, playing):
    s = _generated_generator() if owner == GEN else _generated_style_jam()
    if playing:
        from backing_transport_intent import begin_playback

        begin_playback(s)
    _next_runs(s, owner, 1)
    before = _jam_snapshot(s, owner)
    assert before["config"], "the generated jam has a record"
    form = (GF if owner == GEN else SF)[setting]
    s[form] = LATER[setting][0 if owner == GEN else 1]  # the musician's edit of the form control
    from jam_generation_form import on_generation_form_change

    on_generation_form_change()  # the control's own callback
    _next_runs(s, owner)
    assert _jam_snapshot(s, owner) == before
    assert s[form] == LATER[setting][0 if owner == GEN else 1]  # ... and the form keeps the next jam's choice


def test_the_form_controls_never_reach_the_record_writing_callbacks():
    src = UI.read_text(encoding="utf-8")
    for old in ("on_improv_jam_setting_change", "on_improv_style_jam_setting_change", "on_improv_jam_key_change",
                "on_improv_style_key_change"):
        assert old not in src
    # 14 since 2026-11-30: the Style Jam "Horn section" control joined the form (same callback, never the record).
    assert src.count("on_change=on_generation_form_change,") == 14


def test_the_form_starts_from_the_existing_jam_and_keeps_its_own_choice():
    s = {"improv_jam_style": "Latin", "improv_jam_key": "C", "improv_jam_bpm": 130, "improv_jam_mood": "Bright"}
    seed_generation_form(s, GEN)
    assert (s[GF["style"]], s[GF["key"]], s[GF["bpm"]], s[GF["mood"]]) == ("Latin", "C", 130, "Bright")
    s[GF["style"]] = "Funk"
    seed_generation_form(s, GEN)
    assert s[GF["style"]] == "Funk" and generation_form_values(s, GEN)["style"] == "Funk"


def test_the_form_key_is_the_next_jams_only():
    s = _generated_generator()
    s[GF["key"]] = "E"
    _next_runs(s, GEN)
    assert str(s["improv_jam_key"]).startswith("C")
    assert generated_configuration(s, GEN)["key"].startswith("C")
    note = jam_art.settings_changed_note({**s["improv_jam_session"], "original_key": "C"}, s, GEN)
    assert note.startswith("Settings changed")
    from improvisation_intelligence_ui import _queue_jam_session_generation_intent

    _queue_jam_session_generation_intent(s)  # Generate: the next jam is in E
    consume_pending_generated_progression(s)
    assert str(s["improv_jam_session"]["key"]).startswith("E")
    assert generated_configuration(s, GEN)["key"].startswith("E")


def _on_backing(s: dict) -> dict:
    from backing_context import build_entry_jam_context, set_backing_context

    ctx = build_entry_jam_context(s)
    set_backing_context(s, ctx, trace_caller="test")
    s["studio_page"] = "backing"
    return s


def test_backings_practice_key_transposes_the_current_jam_and_keeps_its_original_key():
    from creative_key_sync import apply_specialized_jam_practice_key

    s = _on_backing(_generated_generator())
    before_chords = copy.deepcopy(s["improv_jam_session"]["sections"])
    applied = apply_specialized_jam_practice_key(s, "D")
    assert str(applied).startswith("D")
    from music_workflow_pending_generated_key_edit import consume_pending_generated_key_edit

    consume_pending_generated_key_edit(s)
    from improv_jam_session_projection import sync_improv_jam_session_from_active_blob

    sync_improv_jam_session_from_active_blob(s, writer="test", phase=GEN)
    jam = s["improv_jam_session"]
    assert str(jam["key"]).startswith("D")
    assert jam["sections"] != before_chords  # transposed
    assert generated_configuration(s, GEN)["key"].startswith("C")  # the original key stays
    view = {**jam, "original_key": generated_configuration(s, GEN)["key"]}
    line = jam_art.generator_summary(view, key_label=display_key_label)["line"]
    assert "in C major" in line and "practised in D major" in line
    assert jam_art.settings_changed_note(view, s, GEN) == ""  # the form was not touched: nothing to regenerate


def test_the_backing_card_names_the_generated_and_the_practice_settings_apart():
    facts = {
        "generated": {"key": "C", "style": "Latin", "bpm": 130, "mood": "Bright", "intensity": "Heavy",
                      "level": "Intermediate"},
        "practice_key": "D", "bpm": 112, "groove": "Rock groove",
    }
    gen, now = card.jam_config_lines(facts)
    assert gen == "C major · Latin · 130 BPM · Bright atmosphere · Heavy groove intensity · Intermediate"
    assert now == "D major (Practice Key) · 112 BPM · Rock groove"
    html = card.jam_config_html(facts)
    assert 'data-jam-config="generated"' in html and 'data-jam-config="practising"' in html
    facts["practice_key"] = "C"
    assert card.jam_config_lines(facts)[1].startswith("C major · 112 BPM")  # same key: no Practice Key mark
    assert card.jam_config_html({"generated": {}}) == ""  # nothing generated: no rows
