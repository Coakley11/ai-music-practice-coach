"""Shared-setting ownership and exact timed demonstration contracts."""
import io
import wave
from dataclasses import replace

import pytest

from song_coach_development import build_development
from song_coach_development_audio import demonstration
from song_coach_settings import change_groove, current_groove
from tests.test_song_coach_development import context


def test_groove_only_edit_preserves_bpm_meter_and_cycle(monkeypatch):
    import backing_track_state as bts
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: "catalog|autumn")
    session = {"backing_track_bpm": 100, "backing_key_cycle_enabled": True}
    bts.write_canonical_backing_state(session, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 82,
          "backing_time_signature": "4/4"}, reason="backing_context_catalog")
    session["backing_track_bpm"] = 100  # stale hidden widget must not become the setting
    change_groove(session, "Bossa nova")
    record = session[bts.BACKING_STATE_KEY]
    assert record["backing_groove_style"] == "Bossa nova"
    assert record["backing_track_bpm"] == 82
    assert record["backing_time_signature"] == "4/4"
    assert session["backing_key_cycle_enabled"] is True
    assert current_groove(session, context()) == "Bossa nova"
    # A later non-user save must not restore the earlier groove.
    bts.write_canonical_backing_state(session, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 100}, reason="autosave")
    assert current_groove(session, context()) == "Bossa nova"


def test_unknown_owner_cannot_overwrite_known_settings(monkeypatch):
    import backing_track_state as bts
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: "")
    session = {bts.BACKING_STATE_KEY: {bts.BACKING_STATE_OWNER_FIELD: "other", "backing_groove_style": "Ballad"}}
    with pytest.raises(ValueError, match="not settled"):
        change_groove(session, "Bossa nova")
    assert session[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Ballad"


def test_melody_uses_exact_note_events_and_clip_duration():
    ctx = context({"Test": ["Em7", "A7"]*2})
    result = build_development(ctx, start=1, end=4, level="Beginner", focus="Melodic Phrasing", groove="Bossa nova")
    phrase = result.phrases[0]
    audio = demonstration(ctx, phrase, groove="Bossa nova", bpm=100, mode="Melody", level="Beginner")
    with wave.open(io.BytesIO(audio.wav)) as wav:
        assert wav.getnchannels() == 1
        assert wav.getnframes() / wav.getframerate() == pytest.approx(9.6)
    changed = replace(phrase, events=tuple(replace(e, midi=e.midi + 1) if e.midi is not None else e for e in phrase.events))
    altered = demonstration(ctx, changed, groove="Bossa nova", bpm=100, mode="Melody", level="Beginner")
    assert audio.wav != altered.wav
    assert audio.loop_seconds == altered.loop_seconds


def test_split_bar_allows_melody_but_refuses_inaccurate_backing():
    ctx = context({"Test": ["Em7:2|A7:2", "Dmaj7"]*2})
    phrase = build_development(ctx, start=1, end=4, level="Beginner", focus="Melodic Phrasing", groove="Ballad").phrases[0]
    assert demonstration(ctx, phrase, groove="Ballad", bpm=100, mode="Melody", level="Beginner").wav
    with pytest.raises(ValueError, match="middle of the bar"):
        demonstration(ctx, phrase, groove="Ballad", bpm=100, mode="Melody and backing", level="Beginner")


def test_audio_bounds_are_checked_before_rendering(monkeypatch):
    from unittest.mock import Mock
    import song_coach_backing
    render = Mock(side_effect=AssertionError("large audio must not render"))
    monkeypatch.setattr(song_coach_backing, "render_loop", render)
    ctx = context()
    phrase = build_development(ctx, start=1, end=16, level="Advanced", focus="Melodic Phrasing", groove="Ballad").phrases[0]
    with pytest.raises(ValueError, match="maximum 30 seconds"):
        demonstration(ctx, phrase, groove="Ballad", bpm=40, mode="Melody and backing", level="Advanced")
    render.assert_not_called()


def test_legacy_scope_handoff_keeps_proven_current_owner_groove(monkeypatch):
    import backing_track_state as bts
    monkeypatch.setattr(bts,"backing_state_owner",lambda s:"catalog|autumn")
    session={bts.BACKING_STATE_KEY:{"backing_groove_style":"Bossa nova"},
        bts.BACKING_USER_EDIT_OWNER_KEY:"catalog|autumn", "backing_groove_style":"Bossa nova"}
    assert current_groove(session,context()) == "Bossa nova"
    session[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD]="catalog|other"
    assert current_groove(session,context()) != "Bossa nova"
    session[bts.BACKING_STATE_KEY].pop(bts.BACKING_STATE_OWNER_FIELD)
    session[bts.BACKING_USER_EDIT_OWNER_KEY]="catalog|other"
    assert current_groove(session,context()) != "Bossa nova"


def test_coaching_edit_receipt_survives_legacy_marker_cleanup(monkeypatch):
    import backing_track_state as bts
    monkeypatch.setattr(bts,"backing_state_owner",lambda s:"catalog|autumn")
    ctx=context()
    session={bts.BACKING_STATE_KEY:{"backing_groove_style":"Funk groove"},
        "backing_groove_style":"Funk groove", "_song_coach_groove_edit_context":(str(ctx.identity),str(ctx.fingerprint))}
    assert current_groove(session,ctx)=="Funk groove"
    session["_song_coach_groove_edit_context"]=("other",str(ctx.fingerprint))
    assert current_groove(session,ctx)!="Funk groove"
