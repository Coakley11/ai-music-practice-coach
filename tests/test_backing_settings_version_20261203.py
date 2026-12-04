"""Backing settings carry a VERSION that only the musician raises; older copies never replace newer edits (2026-12-03).

User reports (Dev, phone then computer, one device at a time): Custom songs / jams kept reverting to Ballad 100 and
BPM increases "eventually changed back". Their ledger showed cloud_restore 2-3 s after each edit (one restoring an
OLDER 139 over a newer 133), session_backing_wins writing another source's Ballad into a Custom song, and
backing_edit recording programmatic resets. Rules pinned here (user, 2026-12-03):
  * only a genuine user edit (a Backing control's own on_change) raises the settings version; every saved record
    carries it; programmatic reconciles do not raise it;
  * a saved / cloud copy is applied only when its version is NEWER than this session's - the app's own writes
    coming back (same version), delayed / out-of-order / older copies are ignored; a fresh session restores;
  * clock-independent: save timestamps are never consulted;
  * controls still holding another source's values never become this source's settings;
  * with the write guard active, a correction right after Play is never reverted as "remount noise".
"""
from __future__ import annotations

import pathlib

import pytest

import backing_play_session as bps
import backing_track_state as bts

ROOT = pathlib.Path(__file__).resolve().parents[1]
CUSTOM = "custom:custom::b65b1836"
MISTY = "pk::Jazz\x1fMisty — Erroll Garner"


@pytest.fixture
def owner(monkeypatch):
    live = {"id": CUSTOM}
    monkeypatch.setattr(bps, "resolve_backing_source_identity", lambda s: live["id"])
    return live


def _record(groove: str, bpm: int, rev: int | None, who: str = CUSTOM) -> dict:
    rec = {"backing_groove_style": groove, "backing_track_bpm": bpm, "backing_track_scope": "Full song",
           bts.BACKING_STATE_OWNER_FIELD: who}
    if rev is not None:
        rec[bts.BACKING_SETTINGS_REV_FIELD] = rev
    return rec


def test_only_a_genuine_edit_raises_the_version(owner):
    s: dict = {}
    bts.mark_backing_user_edit(s)
    bts.mark_backing_user_edit(s)
    assert bts.backing_settings_rev(s) == 2
    assert s[bts.BACKING_USER_EDIT_OWNER_KEY] == CUSTOM
    bts.mark_backing_user_edit(s, genuine=False)  # a reconcile still marks the change to save, no version bump
    assert bts.backing_settings_rev(s) == 2
    assert bts.is_backing_user_dirty(s)


def test_every_saved_record_carries_the_version(owner):
    s: dict = {}
    bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 137}, reason="t")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_SETTINGS_REV_FIELD] == 1


@pytest.mark.parametrize("payload_rev", [None, 0, 2, 3])
def test_the_apps_own_or_an_older_copy_never_replaces_a_newer_edit(owner, payload_rev):
    s: dict = {}
    for _ in range(3):  # the musician moved the tempo three times: 139, 133, 137
        bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 137}, reason="t")
    bts.clear_backing_local_edit(s)  # the autosave succeeded: the old dirty guard is gone
    applied = bts.apply_cloud_backing_state_if_allowed(s, {bts.BACKING_STATE_KEY: _record("Jazz swing", 139, payload_rev)})
    assert applied is False
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 137
    assert s["_backing_restore_skipped_reason"] == "not_newer_than_local"


def test_a_newer_copy_applies_and_the_session_continues_from_it(owner):
    s: dict = {}
    bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 137}, reason="t")
    bts.clear_backing_local_edit(s)
    assert bts.apply_cloud_backing_state_if_allowed(s, {bts.BACKING_STATE_KEY: _record("Jazz swing", 141, 5)}) is True
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 141
    assert bts.backing_settings_rev(s) == 5
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_SETTINGS_REV_FIELD] == 5


def test_a_fresh_session_restores_the_saved_settings_on_another_device(owner):
    s: dict = {}  # the computer, opened after the phone
    assert bts.apply_cloud_backing_state_if_allowed(s, {bts.BACKING_STATE_KEY: _record("Jazz swing", 137, 7)}) is True
    assert bts.canonical_backing_filters(s)["backing_track_bpm"] == 137
    assert bts.backing_settings_rev(s) == 7
    # and a legacy copy without a version still restores into a fresh session
    s2: dict = {}
    assert bts.apply_cloud_backing_state_if_allowed(s2, {bts.BACKING_STATE_KEY: _record("Jazz swing", 120, None)}) is True


def test_the_decision_never_reads_a_timestamp():
    src = (ROOT / "backing_track_state.py").read_text(encoding="utf-8")
    i = src.index("def backing_payload_not_newer_than_local")
    body = src[i:src.index("\ndef ", i + 10)]
    for word in ("updated_at", "saved_at", "_ts", "time", "datetime"):
        assert word not in body, word


def test_foreign_control_values_never_become_this_sources_settings(owner, monkeypatch):
    s: dict = {bts.BACKING_STATE_KEY: _record("Jazz swing", 139, 1)}
    s["backing_groove_style"] = "Ballad"   # still showing Misty's Ballad
    s["backing_track_bpm"] = 100
    s["backing_track_loops"] = 3            # not plain song defaults: the session_backing_wins branch is taken
    s[bts.BACKING_USER_EDIT_OWNER_KEY] = MISTY  # the last genuine edit was made for Misty, not this song
    out = bts.prepare_backing_page(s)
    assert out["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["last_write_reason"] == "canonical_over_foreign_controls"


def test_the_musicians_own_edit_for_this_source_still_wins(owner):
    s: dict = {bts.BACKING_STATE_KEY: _record("Jazz swing", 139, 1)}
    s["backing_groove_style"] = "Jazz swing"
    s["backing_track_bpm"] = 133
    s["backing_track_loops"] = 3
    bts.mark_backing_user_edit(s)  # the slider's own on_change for THIS song
    out = bts.prepare_backing_page(s)
    assert out["backing_track_bpm"] == 133
    # a dirty session keeps the musician's controls through either branch
    assert s[bts.BACKING_STATE_KEY]["last_write_reason"] in ("session_backing_wins", "local_edit_preserve")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 133


def test_the_restore_skips_backing_settings_that_are_not_newer():
    src = (ROOT / "music_persistent_state.py").read_text(encoding="utf-8")
    i = src.index("def apply_music_disk_state(")
    body = src[i:src.index("\ndef ", i + 10)]
    assert 'if key == "backing_track_state" and _backing_payload_stale:' in body
    # v2 (2026-12-04): the jam context and play session are skipped too, and the loose Feel / tempo / meter keys are
    # never restored on their own (only through the active source's own record).
    assert "if _backing_payload_stale and key in (BACKING_RESTORABLE_PLAIN_KEYS | _V2_SOURCE_STATE_KEYS):" in body
    assert "if key in _V2_RECORD_ONLY_BACKING_KEYS:" in body
    for k in ("backing_groove_style", "backing_track_bpm", "backing_time_signature", "backing_track_loops"):
        assert k in bts.BACKING_RESTORABLE_PLAIN_KEYS


def test_remount_noise_revert_is_retired_while_the_write_guard_is_active():
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = src.index("_kc_noise = _feel_click and settings_change_is_remount_noise(st.session_state)")
    block = src[i:i + 900]
    assert '_backing_noop_write_guard' in block and "_kc_noise = False" in block


# --- one owner per kind of generated jam and its own groove (user, 2026-12-03) ----------------------------------------
from types import SimpleNamespace  # noqa: E402

import backing_context  # noqa: E402


@pytest.fixture
def jam(monkeypatch):
    state = {"launch": "creative:entry_jam:launch-1", "ctx": None}
    monkeypatch.setattr(bps, "resolve_backing_source_identity", lambda s: state["launch"])
    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: state["ctx"])
    return state


def _jam_ctx(mode: str, style: str, groove: str = "Medium"):
    return SimpleNamespace(source="entry_jam", entry_mode=mode, style=style, groove=groove)


def test_a_style_jam_and_a_generator_jam_are_different_owners(jam):
    jam["ctx"] = _jam_ctx("Jam Session Generator", "Jazz Swing")
    gen = bts.backing_state_owner({})
    jam["ctx"] = _jam_ctx("Style Jam Mode", "Blues")
    style = bts.backing_state_owner({})
    assert gen != style
    # Backing state v2 (2026-12-04): a jam's owner is its INSTANCE (generation id), never its groove; these legacy
    # contexts (no generation id) fall back to one owner per jam kind.
    assert gen.startswith("entry_jam:") and style.startswith("entry_jam:")


def test_every_launch_of_one_jam_stays_one_owner(jam):
    jam["ctx"] = _jam_ctx("Jam Session Generator", "Jazz Swing")
    first = bts.backing_state_owner({})
    jam["launch"] = "creative:entry_jam:launch-2"
    assert bts.backing_state_owner({}) == first


def test_a_style_label_spelling_change_does_not_split_one_jam(jam):
    jam["ctx"] = _jam_ctx("Style Jam Mode", "Jazz Swing")
    a = bts.backing_state_owner({})
    jam["ctx"] = _jam_ctx("Style Jam Mode", "Jazz swing")
    assert bts.backing_state_owner({}) == a


def test_a_style_jam_blues_never_sees_a_generator_jazz_jams_settings(jam):
    jam["ctx"] = _jam_ctx("Jam Session Generator", "Jazz Swing")
    s: dict = {}
    bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 140}, reason="t")
    assert bts.canonical_backing_filters(s)["backing_track_bpm"] == 140
    jam["ctx"] = _jam_ctx("Style Jam Mode", "Blues")
    jam["launch"] = "creative:entry_jam:launch-9"
    assert bts.canonical_backing_filters(s) is None  # the Style Jam uses its own Blues defaults


# --- the edit belongs to the source whose controls were DRAWN, not the one that just became active ------------------
def test_a_stale_value_arriving_after_a_source_switch_is_not_the_new_songs_edit(owner):
    """-92's trap: a callback runs at the start of the run AFTER a switch has moved the current owner."""
    owner["id"] = MISTY
    s: dict = {bts.BACKING_STATE_KEY: _record("Ballad", 100, 1, who=MISTY)}
    bts.note_backing_controls_drawn(s)          # the controls on screen were Misty's
    owner["id"] = CUSTOM                        # the switch to the Custom song happened...
    s[bts.BACKING_STATE_KEY] = _record("Jazz swing", 139, 1, who=CUSTOM)
    s["backing_groove_style"] = "Ballad"        # ...and the browser re-sent Misty's Feel through the callback
    s["backing_track_bpm"] = 100
    s["backing_track_loops"] = 3
    bts.mark_backing_user_edit(s)
    assert s[bts.BACKING_USER_EDIT_OWNER_KEY] == MISTY
    bts.clear_backing_local_edit(s)
    out = bts.prepare_backing_page(s)
    assert out["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["last_write_reason"] == "canonical_over_foreign_controls"


def test_an_edit_on_the_songs_own_controls_is_stamped_for_that_song(owner):
    s: dict = {}
    bts.note_backing_controls_drawn(s)          # drawn for the Custom song
    bts.mark_backing_user_edit(s)
    assert s[bts.BACKING_USER_EDIT_OWNER_KEY] == CUSTOM


def test_the_page_records_whose_controls_it_drew():
    src = (ROOT / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = src.index("on_change=_on_bpm_slider_change,")
    assert "note_backing_controls_drawn(st.session_state)" in src[i:i + 900]


# --- the PENDING (dirty, unsaved) edit is guarded like the live controls ----------------------------------------------
def _pending_misty_ballad_then_switch(owner) -> dict:
    """The musician chose Ballad 100 on Misty; before it was saved they switched to the Custom song."""
    owner["id"] = MISTY
    s: dict = {bts.BACKING_STATE_KEY: _record("Ballad", 100, 1, who=MISTY)}
    bts.note_backing_controls_drawn(s)
    s["backing_groove_style"] = "Ballad"
    s["backing_track_bpm"] = 100
    s["backing_track_loops"] = 3
    bts.mark_backing_user_edit(s)               # pending: dirty, owned by Misty
    owner["id"] = CUSTOM                        # the switch
    s[bts.BACKING_STATE_KEY] = _record("Jazz swing", 139, 1, who=CUSTOM)
    return s


def test_a_pending_edit_from_the_previous_source_is_not_saved_by_the_page(owner):
    s = _pending_misty_ballad_then_switch(owner)
    assert bts.is_backing_user_dirty(s) and bts.backing_pending_edit_is_foreign(s)
    out = bts.prepare_backing_page(s)
    assert out["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 139
    assert s[bts.BACKING_STATE_KEY]["last_write_reason"] != "local_edit_preserve"
    assert not bts.is_backing_user_dirty(s)
    assert s["_backing_foreign_pending_dropped"]["pending_owner"] == MISTY


def test_a_pending_edit_from_the_previous_source_is_not_saved_by_the_flush(owner):
    s = _pending_misty_ballad_then_switch(owner)
    out = bts.flush_backing_edits(s, reason="backing_edit")
    assert out["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 139
    assert not bts.is_backing_user_dirty(s)


@pytest.mark.parametrize("reason", ["stop", "play", "backing_edit"])
def test_no_flush_reason_saves_a_foreign_pending_edit(owner, reason):
    s = _pending_misty_ballad_then_switch(owner)
    bts.flush_backing_edits(s, reason=reason)
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Jazz swing"


def test_the_musicians_own_pending_edit_is_still_saved_by_the_flush(owner):
    s: dict = {bts.BACKING_STATE_KEY: _record("Jazz swing", 139, 1)}
    bts.note_backing_controls_drawn(s)          # drawn for the Custom song
    s["backing_groove_style"] = "Jazz swing"
    s["backing_track_bpm"] = 133
    bts.mark_backing_user_edit(s)
    assert not bts.backing_pending_edit_is_foreign(s)
    bts.flush_backing_edits(s, reason="backing_edit")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 133
    assert s[bts.BACKING_STATE_KEY]["last_write_reason"] == "backing_edit"


def test_a_reconcile_mark_belongs_to_the_active_source_even_with_stale_drawn_controls(owner):
    owner["id"] = MISTY
    s: dict = {}
    bts.note_backing_controls_drawn(s)          # last drawn for Misty
    owner["id"] = CUSTOM
    bts.mark_backing_user_edit(s, genuine=False)  # rendered_widget_wins wrote the Custom song's record
    assert s[bts.BACKING_DIRTY_OWNER_KEY] == CUSTOM
    assert not bts.backing_pending_edit_is_foreign(s)


def test_clearing_the_pending_edit_clears_its_owner(owner):
    s: dict = {}
    bts.mark_backing_user_edit(s)
    bts.clear_backing_local_edit(s)
    assert bts.BACKING_DIRTY_OWNER_KEY not in s
    assert not bts.backing_pending_edit_is_foreign(s)


# --- a workspace save never writes controls last drawn for another source ---------------------------------------------
GEN = "entry_jam:Jam Session Generator:Jazz swing"
STYLE_BLUES = "entry_jam:Style Jam Mode:Blues groove"


def _generator_controls_then_style_jam(owner) -> dict:
    """Controls drawn for the Generator jam (Jazz swing 140); the Style Jam Blues then set its own record."""
    owner["id"] = GEN
    s: dict = {"backing_groove_style": "Jazz swing", "backing_track_bpm": 140}
    bts.note_backing_controls_drawn(s)
    owner["id"] = STYLE_BLUES
    s[bts.BACKING_STATE_KEY] = _record("Blues groove", 136, 0, who=STYLE_BLUES)
    return s


@pytest.fixture
def jam_owner(monkeypatch):
    live = {"id": GEN}
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: live["id"])
    return live


@pytest.mark.parametrize("reason", ["page_change", "autosave", "song_edit", "force_autosave"])
def test_a_save_after_a_switch_keeps_the_new_sources_own_record(jam_owner, reason):
    s = _generator_controls_then_style_jam(jam_owner)
    assert bts.backing_controls_are_foreign(s)
    out = bts.commit_backing_state_from_session(s, reason=reason)
    assert out["backing_groove_style"] == "Blues groove"
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Blues groove"
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 136


def test_a_save_with_no_record_for_the_new_source_writes_nothing_for_it(jam_owner):
    s = _generator_controls_then_style_jam(jam_owner)
    s.pop(bts.BACKING_STATE_KEY)
    assert bts.commit_backing_state_from_session(s, reason="page_change") == {}
    assert bts.BACKING_STATE_KEY not in s


def test_once_the_page_draws_the_new_sources_controls_saves_resume(jam_owner):
    s = _generator_controls_then_style_jam(jam_owner)
    s["backing_groove_style"] = "Blues groove"
    s["backing_track_bpm"] = 128               # the musician's tempo on the Style Jam's own controls
    bts.note_backing_controls_drawn(s)
    assert not bts.backing_controls_are_foreign(s)
    # v2 (2026-12-04): the tempo reaches the record through the slider's own edit (a page change only persists).
    bts.note_backing_edit_fields(s, "backing_track_bpm")
    bts.mark_backing_user_edit(s)
    bts.flush_backing_edits(s, reason="backing_edit")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 128
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Blues groove"
    bts.commit_backing_state_from_session(s, reason="page_change")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 128


def test_a_session_that_never_drew_the_controls_saves_as_before(jam_owner):
    jam_owner["id"] = STYLE_BLUES
    s: dict = {"backing_groove_style": "Blues groove", "backing_track_bpm": 120}
    assert not bts.backing_controls_are_foreign(s)
    bts.commit_backing_state_from_session(s, reason="page_change")
    assert s[bts.BACKING_STATE_KEY]["backing_track_bpm"] == 120
