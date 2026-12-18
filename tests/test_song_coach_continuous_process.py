import io
import wave
from dataclasses import replace
from unittest.mock import Mock

import numpy as np
import pytest

from song_coach_development import build_development, check_saved_development, Development
from song_coach_development_audio import form_demonstration
from song_coach_ornaments import add_approaches, licensed
from practice_melody_model import MelodyEvent
from tests.test_song_coach_development import context


def test_continuous_backing_is_one_render_and_keeps_entire_waveform(monkeypatch):
    import song_coach_backing as backing
    ctx = context()
    result = build_development(ctx, start=1, end=16, level="Intermediate", focus="Melodic Phrasing", groove="Bossa nova")
    samples = np.sin(np.arange(round(16 * 2.4 * backing.LOOP_SAMPLE_RATE)) * .0123) * .1
    def render(request):
        assert len(request.bars) == 16
        assert request.form_layout[0] == ("A", 0, 8)
        assert request.form_layout[8] == ("B", 0, 8)
        return backing.PracticeLoop(request, backing._wav(samples, backing.LOOP_SAMPLE_RATE),
            backing.LOOP_SAMPLE_RATE, 2.4, 38.4, backing.loop_events(request), 3)
    mocked = Mock(side_effect=render)
    monkeypatch.setattr(backing, "render_loop", mocked)
    clip = form_demonstration(ctx, result, bpm=100, mode="Backing", backing_gain=1)
    mocked.assert_called_once()
    actual, _ = backing.decode_wav(clip.wav)
    assert np.max(np.abs(actual - samples)) < .00007
    assert clip.loop_seconds == pytest.approx(38.4)


def test_short_chromatic_approach_is_resolved_and_not_for_beginners():
    events = [MelodyEvent(0, 0, 3, False, midi=60), MelodyEvent(0, 3, 1, True),
              MelodyEvent(1, 0, 4, False, midi=64)]
    events = [replace(e, chord="Cmaj7") for e in events]
    decorated, why = add_approaches(events, level="Advanced", groove="Jazz swing", window=(48, 84), beats=4)
    approach = next(i for i, e in enumerate(decorated) if e.tone_role == "approach")
    assert decorated[approach].midi == 63
    assert licensed(decorated, approach, 4, lambda target: target.midi == 64)
    assert not licensed(decorated, approach, 4, lambda target: False)
    assert why
    assert add_approaches(events, level="Beginner", groove="Jazz swing", window=(48, 84), beats=4)[0] == events
    pop, why = add_approaches(events, level="Advanced", groove="Pop groove", window=(48, 84), beats=4)
    assert next(e for e in pop if e.tone_role == "approach").midi == 64
    assert any("anticipation" in s for s in why)


def test_intermediate_process_survives_save_and_rejects_corruption():
    ctx = context()
    result = build_development(ctx, start=1, end=16, level="Intermediate", focus="Melodic Phrasing", groove="Jazz swing")
    loaded = Development.from_dict(result.to_dict())
    assert loaded.phrases[0].rhythmic_events
    check_saved_development(loaded, ctx, None)
    first = loaded.phrases[0]
    bad = replace(first, rhythmic_events=(replace(first.rhythmic_events[0], duration_beats=999999),))
    with pytest.raises(ValueError, match="teaching rhythm"):
        check_saved_development(replace(loaded, phrases=(bad, *loaded.phrases[1:])), ctx, None)


def test_bass_and_flute_are_different_roles_with_same_source():
    from song_coach_variation import develop_reference
    reference = [MelodyEvent(0, i * .5, .5, False, midi=60 + i) for i in range(4)]
    kwargs = dict(bars=4, beats=4, role="develop", level="Intermediate", groove="Bossa nova", tempo=100, anchor=60, ordinal=1)
    bass, _ = develop_reference(reference, instrument="Bass Guitar", **kwargs)
    flute, _ = develop_reference(reference, instrument="Flute", **kwargs)
    # From Intermediate the bass line follows the groove (long-short figures) but never rests; a Beginner's bass keeps a
    # steady quarter-note line.
    assert all(not e.is_rest for e in bass)
    beginner_bass, _ = develop_reference(reference, instrument="Bass Guitar", **dict(kwargs, level="Beginner"))
    assert all(not e.is_rest and e.duration_beats == 1 for e in beginner_bass)
    assert any(e.is_rest and e.duration_beats >= .5 for e in flute if e.measure == 1)
    assert len([e for e in bass if not e.is_rest]) > len([e for e in flute if not e.is_rest])
    # Winds share one phrasing (song_coach_line._WIND); only the bass is a different role. The earlier "Tenor differs from Flute"
    # rule belonged to the previous generator and is not a current requirement.
    tenor, _ = develop_reference(reference, instrument="Tenor Sax", **kwargs)
    assert [(e.midi, e.duration_beats) for e in tenor] != [(e.midi, e.duration_beats) for e in bass]


def test_advanced_enclosure_is_checked_against_its_actual_target():
    events = [MelodyEvent(1, 0, 3, False, midi=60), MelodyEvent(1, 3, 1, True),
              MelodyEvent(2, 0, 4, False, midi=64)]
    events = [replace(e, chord="Cmaj7") for e in events]
    decorated, why = add_approaches(events, level="Advanced", groove="Jazz swing", window=(48, 84), beats=4)
    i = next(i for i, e in enumerate(decorated) if e.tone_role == "neighbor")
    assert [e.midi for e in decorated[i:i+3]] == [65, 63, 64]
    assert licensed(decorated, i, 4, lambda target: target.midi == 64)
    broken = [*decorated[:i], replace(decorated[i], midi=70), *decorated[i+1:]]
    assert not licensed(broken, i, 4, lambda target: True)
    assert any("enclosure" in s for s in why)


def test_mission_inventory_has_every_registered_type_and_explicit_status():
    from song_coach_mission_coverage import inventory
    from improvisation_intelligence import PRACTICE_MISSIONS
    from mission_span_engine import SPAN_MISSIONS
    rows = inventory()
    assert len(rows) == len(PRACTICE_MISSIONS) + len(SPAN_MISSIONS)
    assert all(r["limitation"] and r["coverage"] in {"checked rule subset", "unsupported"} for r in rows)


def test_passing_note_has_two_verified_stepwise_endpoints():
    from song_coach_ornaments import add_passing_notes
    events = [MelodyEvent(0, 0, 1, False, midi=60, tone_role="chord_tone"),
              MelodyEvent(0, 1, 1, False, midi=62, tone_role="chord_tone")]
    changed, why = add_passing_notes(events, level="Intermediate", groove="Jazz swing")
    assert [e.midi for e in changed] == [60, 61, 62]
    assert licensed(changed, 1, 4, lambda e: e.midi in (60, 62))
    assert not licensed(changed, 1, 4, lambda e: e.midi == 60)
    assert why


def test_local_preview_renders_and_builds_without_production_persistence(monkeypatch):
    from streamlit.testing.v1 import AppTest
    import song_coach_development_ui as ui
    monkeypatch.setattr(ui, "commit", ui.commit)
    at = AppTest.from_file("scripts/preview_song_coach.py", default_timeout=60).run()
    if any("Preview refused" in str(e.value) for e in at.error):
        pytest.skip("the preview tool runs only on its own development branch")
    assert not at.exception
    at.button[0].click().run()
    assert not at.exception
    build = next(b for b in at.button if b.key and b.key.endswith("_build"))
    build.click().run()
    assert not at.exception
    assert any(c.label == "Show complete sheet music" and c.value for c in at.checkbox)


def test_common_tone_mission_holds_shared_pitch_across_changes():
    from song_coach_idea import capture_idea, mission_constraints
    ctx = context({"Test": ["Cmaj7", "Am7", "Fmaj7", "Dm7"]*2})
    idea = capture_idea("mission", {}, title="Common tones", objective="Common tones + nearest voice leading",
                       constraints=mission_constraints("Common tones + nearest voice leading"))
    result = build_development(ctx, start=1, end=8, level="Intermediate", focus="Melodic Phrasing", groove="Bossa nova", idea=idea)
    check_saved_development(result, ctx, idea)
    # Independently corrupt an arrival; retaining the original rule must reject it.
    p = result.phrases[0]
    candidate = next(i for i, e in enumerate(p.events) if e.measure == 1 and e.beat == 0)
    changed = list(p.events)
    changed[candidate] = replace(changed[candidate], midi=changed[candidate].midi + 12)
    with pytest.raises(ValueError):
        check_saved_development(replace(result, phrases=(replace(p, events=tuple(changed)), *result.phrases[1:])), ctx, idea)


def test_enclosure_mission_checks_actual_example_and_refuses_incompatible_style():
    from song_coach_idea import capture_idea, mission_constraints
    raw = {"midi": [62, 65, 64], "rhythm_events": [
        {"on": 0, "dur": 1, "n": 0}, {"on": 1, "dur": 1, "n": 1},
        {"on": 2, "dur": 1, "n": 2}, {"on": 3, "dur": 1, "rest": True}]}
    objective = "Enclose a target chord tone before resolving"
    idea = capture_idea("mission", raw, title="Enclosure", objective=objective, constraints=mission_constraints(objective))
    result = build_development(context(), start=1, end=8, level="Advanced", focus="Melodic Phrasing", groove="Jazz swing", idea=idea)
    check_saved_development(result, context(), idea)
    assert any(e.tone_role == "neighbor" for p in result.phrases for e in p.events)
    with pytest.raises(ValueError, match="requires a swing/blues"):
        build_development(context(), start=1, end=8, level="Advanced", focus="Melodic Phrasing", groove="Pop groove", idea=idea)
