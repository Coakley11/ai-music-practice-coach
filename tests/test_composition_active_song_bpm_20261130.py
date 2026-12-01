"""A Composition Active Song keeps its own tempo while a jam holds Backing (browser QA 2026-11-30).

A Composition at 96 BPM: after a Style Jam at 82, Practice showed 100 (the song's own tempo was unknown, so a neutral
fallback was used) and "Practice with Backing" opened the Composition at the jam's 82. The Composition document's
BPM is now the song's own tempo.
"""
from types import SimpleNamespace

import backing_context
import song_visit_bpm as svb
import songs.practice_key_state as pks

PICK = "composition::doc-123"


def _jam_holds_backing(monkeypatch):
    monkeypatch.setattr(pks, "resolve_practice_source_pick", lambda s: PICK)
    monkeypatch.setattr(backing_context, "_composition_bpm_for_pick", lambda s, p: 96 if p == PICK else 0)
    monkeypatch.setattr(backing_context, "get_backing_context",
                        lambda s: SimpleNamespace(source="entry_jam", bpm=82, style="Jazz Swing", groove=""))
    return {"backing_track_bpm": 82, "bpm": 82, "backing_groove_style": "Jazz swing"}


def test_the_composition_names_its_own_tempo(monkeypatch):
    s = _jam_holds_backing(monkeypatch)
    assert svb.active_song_own_bpm(s) == 96


def test_practice_uses_the_composition_tempo_not_the_jams(monkeypatch):
    s = _jam_holds_backing(monkeypatch)
    assert svb.backing_tempo_is_a_workflows(s)
    assert svb.practice_tempo(s, 82) == 96  # the caller's fallback (the jam's 82) gives way to the song's own


def test_a_chosen_visit_tempo_still_wins(monkeypatch):
    s = _jam_holds_backing(monkeypatch)
    s[svb.SONG_VISIT_BPM_KEY] = {"epoch": 0, "bpm": 110}
    assert svb.active_song_own_bpm(s) == 110
