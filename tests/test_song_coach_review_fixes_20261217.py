"""Fixes from the 2026-12-17 review of Song-Aware Coaching: written charts, idea ownership, kept choices, passage."""
from types import SimpleNamespace

import pytest

from song_coach_development import source_events
from song_coach_development_ui import keep_choice, remember_choice, song_token
from song_coach_passage_controls import first_choice


def _idea(motif, key):
    return SimpleNamespace(original={"motif": motif}, key=key)


def _rows(n):
    return [{"on": i, "dur": 1, "n": i} for i in range(n)]


@pytest.mark.parametrize("written,shift", [("D", 2), ("A", 9), ("Bb", -2)])
def test_an_example_shown_in_a_written_key_is_sent_at_its_sounding_pitch(written, shift):
    concert = [60, 64, 67]                                             # C E G in concert C
    motif = {"midi": [m + shift for m in concert], "_concert_notes": ["C", "E", "G"], "_projected_display_key": written,
             "rhythm_events": _rows(3), "meter": "4/4"}
    got = [e.midi for e in source_events(_idea(motif, "C"), 4) if not e.is_rest]
    assert [m % 12 for m in got] == [0, 4, 7]
    assert [b - a for a, b in zip(got, got[1:])] == [4, 3]
    assert abs(got[0] - 60) in (0, 12)


def test_pitches_that_disagree_with_their_concert_names_are_still_refused():
    motif = {"midi": [62, 66, 70], "_concert_notes": ["C", "E", "G"], "_projected_display_key": "D", "rhythm_events": _rows(3)}
    with pytest.raises(ValueError, match="concert"):
        source_events(_idea(motif, "C"), 4)
    motif.pop("_concert_notes")
    with pytest.raises(ValueError, match="concert"):
        source_events(_idea(motif, "C"), 4)


def test_the_first_passage_is_a_real_section_not_the_intro():
    song = [(1, 2, "Intro"), (3, 10, "Verse 1"), (11, 26, "Chorus"), (27, 28, "Outro"), (1, 28, "Entire Song")]
    assert first_choice(song, 16) == (11, 26, "Chorus")
    assert first_choice(song, 8) == (3, 10, "Verse 1")
    assert first_choice([(1, 2, "Intro"), (3, 6, "A"), (1, 6, "Entire Song")], 16) == (1, 6, "Entire Song")
    assert first_choice([(1, 4, "Intro")], 16) == (1, 4, "Intro")
    assert first_choice([(1, 8, "A"), (9, 16, "B"), (1, 32, "Entire Song")], 16) == (1, 8, "A")


def test_choices_survive_leaving_the_page_and_a_key_change():
    key = "song_coach_dev_" + song_token("catalog|Blue Bossa") + "_focus"
    session = {}
    remember_choice(session, key, "Dynamics")
    session.pop(key, None)                                             # Streamlit forgets an undrawn widget
    keep_choice(session, key, ["Use Practice Focus", "Dynamics"])
    assert session[key] == "Dynamics"
    other = "song_coach_dev_" + song_token("catalog|Autumn Leaves") + "_focus"
    keep_choice(session, other, ["Use Practice Focus", "Dynamics"])
    assert other not in session, "another song starts with its own choices"
    keep_choice(session, key, ["Use Practice Focus"])
    assert key not in session, "a choice that no longer exists is dropped, not shown as an error"


def test_guided_lessons_ignore_an_idea_from_another_song(monkeypatch):
    import song_coach_development as dev
    import song_coach_development_ui as ui
    import song_coach_guided_music as guided
    from song_coach_idea import MusicalIdea

    seen = {}

    def build(ctx, **kw):
        seen["idea"] = kw["idea"]
        raise ValueError("stop here")
    monkeypatch.setattr(guided, "guided_form_ranges", lambda ctx, scope: [(1, 4)])
    monkeypatch.setattr(dev, "build_development", build)
    monkeypatch.setattr(ui, "generation_instrument", lambda s, c: ("Piano", 0))
    monkeypatch.setattr("song_coach_settings.effective_groove", lambda s, c: "Jazz swing")
    idea = SimpleNamespace(song_identity="catalog|A", title="My idea", idea_id="x")
    monkeypatch.setattr(MusicalIdea, "from_dict", classmethod(lambda cls, d: idea))
    from song_coach_plan import FOCUS_LABELS

    rec = SimpleNamespace(scope=None, plan=SimpleNamespace(plan_id="p", level="Beginner", focus=next(iter(FOCUS_LABELS))),
                          state=SimpleNamespace(idea={"x": 1}))
    st = SimpleNamespace(info=lambda *a, **k: None, caption=lambda *a, **k: None)
    guided.render_guided_music(st, {}, SimpleNamespace(identity="catalog|B", projection_fingerprint="f"), rec)
    assert seen["idea"] is None
    guided.render_guided_music(st, {}, SimpleNamespace(identity="catalog|A", projection_fingerprint="f"), rec)
    assert seen["idea"] is idea
