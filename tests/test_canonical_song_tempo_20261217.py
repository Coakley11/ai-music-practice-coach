"""One canonical BPM for the active song's visit (owner, 2026-12-17).

The song's metadata gives the default. A tempo the musician chooses holds for the whole visit. Navigation, refresh,
playback expiry, page start-up and restore never overwrite it, and nothing but a real edit ever creates one: a widget, a
saved record, a lock or a rendered take is a view of the tempo, not an authority.

``backing_run`` is the tempo part of one Backing page run, in the app's own order.
"""
from __future__ import annotations

import json
from types import SimpleNamespace

import pytest

import backing_context as bc
import backing_play_session as bps
import backing_track_state as bts
import song_visit_bpm as svb
import song_visit_groove as svg
from active_song_transition import ACTIVE_SONG_ACTIVATION_EPOCH_KEY as EPOCH
from active_song_transition import ACTIVE_SONG_ACTIVATION_ID_KEY as IDENT
from songs.playback_defaults import (
    backing_bpm_slider_widget_key,
    canonicalize_backing_defaults_for_song,
    prime_active_song_bpm,
    resolve_backing_bpm_for_slider,
    retarget_backing_tempo_ownership,
    sync_backing_bpm_from_slider,
)
from songs.practice_key_state import FORCE_BPM_SYNC_ONCE_KEY, mark_force_bpm_sync

SAY, SHAPE = "Pop::Say", "Pop::Shape of You"
TRIAL, BLUES = "custom::trial", "custom::blues"
JAZZ, WALTZ = "composition::jazz", "composition::waltz"
DEFAULTS = {SAY: 82, SHAPE: 96, TRIAL: 104, BLUES: 72, JAZZ: 126, WALTZ: 90}
FEELS = {SAY: "Pop groove", SHAPE: "Pop groove", TRIAL: "Jazz swing", BLUES: "Blues groove", JAZZ: "Jazz swing",
         WALTZ: "Ballad"}
EVERY_KIND = pytest.mark.parametrize("song,other", [(SAY, SHAPE), (TRIAL, BLUES), (JAZZ, WALTZ), (SAY, TRIAL), (TRIAL, JAZZ),
                                                    (JAZZ, SAY)])


def _custom(pick: str) -> dict:
    style = {"Jazz swing": "Jazz", "Blues groove": "Blues"}[FEELS[pick]]
    return {"id": pick.split("::")[1], "name": pick.split("::")[1].title(), "bpm": DEFAULTS[pick], "progression_style": style}


@pytest.fixture(autouse=True)
def _catalog(monkeypatch):
    import songs.music_source as ms

    monkeypatch.setattr(ms, "catalog_transport_bpm_for_pick",
                        lambda s, pick, *a, **k: DEFAULTS[pick] if pick in (SAY, SHAPE) else 0)
    monkeypatch.setattr(bc, "catalog_default_groove_for_pick", lambda pick: FEELS.get(pick, "") if pick in (SAY, SHAPE) else "")
    monkeypatch.setattr(bc, "_composition_bpm_for_pick", lambda s, pick: DEFAULTS[pick] if pick in (JAZZ, WALTZ) else 0)
    monkeypatch.setattr(bc, "_composition_style_groove_for_pick",
                        lambda s, pick: (FEELS[pick], "") if pick in (JAZZ, WALTZ) else ("", ""))


def _sid(pick: str) -> str:
    return f"custom:{pick}" if pick.startswith("custom::") else f"pk::{pick}"


def open_song(pick: str, session: dict | None = None) -> dict:
    """The active song becomes ``pick``, the way the song-change path and the once-per-run stamp leave the session."""
    s = {} if session is None else session
    first = IDENT not in s
    s["active_catalog_pick_key"] = pick
    s["selected_song"] = {"pick_key": pick, "title": pick.split("::")[1]}
    s["cpl_saved_progressions"] = {p: _custom(p) for p in (TRIAL, BLUES)}
    if pick.startswith("custom::"):
        s["cpl_active_progression"] = _custom(pick)
    s[IDENT] = _sid(pick)
    s[EPOCH] = 0 if first else int(s[EPOCH]) + 1
    retarget_backing_tempo_ownership(s, _sid(pick))
    prime_active_song_bpm(_st(s), sync_id=_sid(pick), active_song_bpm=DEFAULTS[pick])
    return s


def _st(s: dict) -> SimpleNamespace:
    return SimpleNamespace(session_state=s)


def _slider_key(s: dict) -> str:
    from backing_practice_key_control import backing_bpm_control_owner

    return backing_bpm_slider_widget_key(_sid(s["active_catalog_pick_key"]), owner=backing_bpm_control_owner(s))


def backing_run(s: dict) -> int:
    pick = s["active_catalog_pick_key"]
    sid, default = _sid(pick), DEFAULTS[pick]
    s["studio_page"] = "backing"
    bps.sync_backing_play_session_on_backing_page(s)
    bps.capture_backing_play_session_overrides(s, skip_bpm=True)
    for key in ("_active_bpm_sync_id", "_backing_trace_sync_id", "_backing_page_bpm_sync_id"):
        s[key] = sid
    s["_backing_catalog_default_bpm"] = s["_backing_source_default_bpm"] = default
    bps.promote_live_slider_bpm_to_current(s, sync_id=sid)
    canon = canonicalize_backing_defaults_for_song(
        _st(s), sync_id=sid, active_song_bpm=default, active_song_groove=FEELS[pick], active_song_meter="4/4")
    bts.prepare_backing_bpm_for_widget(s, default_bpm=default)
    bts.coerce_backing_groove_for_widget(s, default_groove=FEELS[pick])
    key = _slider_key(s)
    widget = resolve_backing_bpm_for_slider(
        _st(s), sync_id=sid, default_bpm=default, song_just_reset=bool(canon["did_reset"]),
        owner=key.split("::")[1] if key.count("::") > 1 else "")
    bts.project_own_settings_onto_controls(s, slider_key=key, fields=("groove", "bpm"))
    s.setdefault(key, widget)
    return int(sync_backing_bpm_from_slider(_st(s), slider_bpm=int(s[key]), user_edit=False))


def move_slider(s: dict, bpm: int) -> int:
    """The musician moves Quick BPM: Streamlit writes the widget, runs the callback, then the page."""
    s[_slider_key(s)] = bpm
    bts.note_backing_edit_fields(s, "backing_track_bpm")
    sync_backing_bpm_from_slider(_st(s), slider_bpm=bpm)
    bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, bts.gather_backing_filters(s), reason="backing_edit", local_edit=True)
    return backing_run(s)


def choose_feel(s: dict, feel: str) -> str:
    """The musician picks a Feel: the control's callback (_on_backing_feel_change), then the page."""
    s["backing_groove_style"] = feel
    bts.note_backing_edit_fields(s, "backing_groove_style")
    svg.note_groove(s, feel)
    bts.mark_backing_user_edit(s)
    bts.write_canonical_backing_state(s, bts.gather_backing_filters(s), reason="backing_edit", local_edit=True)
    bps.capture_backing_play_session_overrides(s)
    backing_run(s)
    return s["backing_groove_style"]


def feels(s: dict) -> dict[str, str]:
    from practice_state import resolve_practice_groove_style

    saved = bts.canonical_backing_filters(s)
    return {"control": s["backing_groove_style"], "practice": resolve_practice_groove_style(dict(s), default_groove="Auto"),
            **({"saved record": saved["backing_groove_style"]} if saved else {}),
            "play": bps.effective_backing_play_overrides(s).get("groove")}


def feel_is(s: dict, feel: str) -> bool:
    got = feels(s)
    assert got == dict.fromkeys(got, feel)
    return True


def leave_backing(s: dict, page: str = "practice") -> None:
    s["studio_page"] = page
    bps.expire_backing_play_session(s)


def refresh(s: dict) -> dict:
    """A browser refresh: only what the workspace saves comes back (the active song through its own saved record)."""
    from music_persistent_state import _PERSIST_KEYS

    saved = set(_PERSIST_KEYS) | {"active_catalog_pick_key", "selected_song"}
    return json.loads(json.dumps({k: v for k, v in s.items() if k in saved}, default=str))


def every_reading(s: dict) -> dict[str, int]:
    """Every distinct place a page reads the tempo from."""
    default = DEFAULTS[s["active_catalog_pick_key"]]
    saved = bts.canonical_backing_filters(s)  # None: nothing saved for this song yet
    return {"current": int(bps.current_backing_play_bpm(s, default=default)),
            "practice": int(svb.practice_tempo(s, default)), "song": int(svb.active_song_own_bpm(s, default)),
            **({"saved record": int(saved["backing_track_bpm"])} if saved else {}),
            "slider": int(s[_slider_key(s)]), "backing_track_bpm": int(s["backing_track_bpm"]), "bpm": int(s["bpm"])}


def agree(s: dict, bpm: int) -> bool:
    readings = every_reading(s)
    assert readings == dict.fromkeys(readings, bpm)
    return True


# --- the song's own tempo, and a real edit -------------------------------------------------------------------------

def test_a_song_opens_at_its_own_tempo():
    s = open_song(SAY)
    assert backing_run(s) == 82
    assert agree(s, 82)
    assert svb.song_visit_bpm(s) == 0


def test_an_edit_is_the_tempo_everywhere_for_the_visit():
    s = open_song(SAY)
    backing_run(s)
    assert move_slider(s, 110) == 110
    assert agree(s, 110)
    for _ in range(3):
        assert backing_run(s) == 110


def test_the_slider_can_be_put_back_on_the_songs_own_tempo():
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    assert move_slider(s, 82) == 82
    assert backing_run(s) == 82
    assert agree(s, 82)


def test_the_edit_survives_leaving_backing_and_coming_back():
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    for page in ("practice", "multitrack", "creative", "custom"):
        leave_backing(s, page)
        assert svb.practice_tempo(s, 82) == 110
        assert backing_run(s) == 110


@pytest.mark.parametrize("page", ["backing", "practice"])
def test_the_edit_survives_a_refresh(page):
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    if page != "backing":
        leave_backing(s, page)
    s = refresh(s)
    assert svb.practice_tempo(s, 82) == 110
    assert backing_run(s) == 110
    s = refresh(s)
    assert backing_run(s) == 110


# --- another song ends the visit -----------------------------------------------------------------------------------

def test_another_song_and_coming_back_each_start_from_their_own_tempo():
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    open_song(SHAPE, s)
    assert backing_run(s) == 96
    move_slider(s, 140)
    open_song(SAY, s)
    assert backing_run(s) == 82
    assert agree(s, 82)


def test_an_edit_of_another_song_with_the_same_visit_number_never_applies():
    """Two devices / tabs can reach the same visit number on different songs."""
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    s["active_catalog_pick_key"], s[IDENT] = SHAPE, _sid(SHAPE)
    assert svb.song_visit_bpm(s) == 0


# --- a leftover is never an edit -----------------------------------------------------------------------------------

@pytest.mark.parametrize("leftover", [100, 133])
def test_a_leftover_slider_is_not_an_edit(leftover):
    s = open_song(SAY)
    backing_run(s)
    s[_slider_key(s)] = leftover
    s[backing_bpm_slider_widget_key(_sid(SAY))] = leftover
    assert backing_run(s) == 82
    assert svb.song_visit_bpm(s) == 0


def test_a_leftover_slider_does_not_replace_the_edit():
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    s[_slider_key(s)] = 133
    s[backing_bpm_slider_widget_key(_sid(SAY))] = 133
    assert backing_run(s) == 110
    assert svb.song_visit_bpm(s) == 110


def test_a_leftover_lock_or_shared_key_is_not_an_edit():
    s = open_song(SAY)
    backing_run(s)
    s["_backing_current_bpm_lock"] = s["backing_track_bpm"] = s["bpm"] = 133
    assert backing_run(s) == 82
    assert svb.song_visit_bpm(s) == 0


def test_a_restored_play_session_is_not_an_edit():
    s = open_song(SAY)
    backing_run(s)
    bag = dict(s[bps.BACKING_PLAY_SESSION_KEY])
    bag["overrides"] = {"bpm": 133}
    s[bps.BACKING_PLAY_SESSION_KEY] = bag
    assert backing_run(refresh(s)) == 82


def test_a_restored_settings_record_is_not_an_edit():
    s = open_song(SAY)
    backing_run(s)
    s[bts.BACKING_STATE_KEY] = {**dict(s.get(bts.BACKING_STATE_KEY) or {}), "backing_track_bpm": 133,
                                "backing_groove_style": "Pop groove",
                                bts.BACKING_STATE_OWNER_FIELD: bts.backing_state_owner(s)}
    assert backing_run(refresh(s)) == 82


def test_pressing_play_is_not_an_edit():
    s = open_song(SAY)
    bpm = backing_run(s)
    bps.capture_backing_play_session_overrides(s, bpm=bpm, groove="Pop groove")
    assert svb.song_visit_bpm(s) == 0


# --- the one-time reset --------------------------------------------------------------------------------------------

def test_the_reset_beats_a_leftover_and_is_used_once():
    s = open_song(SHAPE)
    s[backing_bpm_slider_widget_key(_sid(SHAPE))] = s["backing_track_bpm"] = s["bpm"] = 100
    mark_force_bpm_sync(s, _sid(SHAPE))
    assert resolve_backing_bpm_for_slider(_st(s), sync_id=_sid(SHAPE), default_bpm=96) == 96
    assert FORCE_BPM_SYNC_ONCE_KEY not in s


def test_an_old_reset_never_undoes_the_edit_and_is_retired():
    s = open_song(SHAPE)
    backing_run(s)
    mark_force_bpm_sync(s, _sid(SHAPE))
    move_slider(s, 110)
    assert backing_run(s) == 110
    assert FORCE_BPM_SYNC_ONCE_KEY not in s


# --- a jam / Mission keeps its own tempo ---------------------------------------------------------------------------

def test_a_jams_tempo_never_becomes_the_songs(monkeypatch):
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    monkeypatch.setattr(svb, "backing_plays_the_active_song", lambda _s: False)
    monkeypatch.setattr(svb, "backing_tempo_is_a_workflows", lambda _s: True)
    s["backing_track_bpm"] = s["bpm"] = 140
    assert svb.note_song_visit_bpm(s, 140) is False
    assert svb.practice_tempo(s, 140) == 110


# --- every kind of song, tempo and Feel ----------------------------------------------------------------------------

@EVERY_KIND
def test_tempo_and_feel_hold_for_the_visit_then_reset(song, other):
    s = open_song(song)
    assert backing_run(s) == DEFAULTS[song]
    assert agree(s, DEFAULTS[song]) and feel_is(s, FEELS[song])
    assert move_slider(s, 133) == 133
    assert choose_feel(s, "Funk groove") == "Funk groove"
    for page in ("practice", "multitrack", "creative"):
        leave_backing(s, page)
        assert svb.practice_tempo(s, DEFAULTS[song]) == 133
        assert backing_run(s) == 133 and agree(s, 133) and feel_is(s, "Funk groove")
    s = refresh(s)
    assert backing_run(s) == 133 and agree(s, 133) and feel_is(s, "Funk groove")
    open_song(other, s)
    assert backing_run(s) == DEFAULTS[other] and agree(s, DEFAULTS[other]) and feel_is(s, FEELS[other])
    open_song(song, s)
    assert backing_run(s) == DEFAULTS[song] and agree(s, DEFAULTS[song]) and feel_is(s, FEELS[song])


@EVERY_KIND
def test_a_restored_record_of_either_never_becomes_a_choice(song, other):
    s = open_song(song)
    backing_run(s)
    s[bts.BACKING_STATE_KEY] = {"backing_track_bpm": 133, "backing_groove_style": "Funk groove",
                                bts.BACKING_STATE_OWNER_FIELD: bts.backing_state_owner(s)}
    s["backing_groove_style"] = "Funk groove"
    s = refresh(s)
    assert backing_run(s) == DEFAULTS[song]
    assert agree(s, DEFAULTS[song]) and feel_is(s, FEELS[song])


def test_changing_only_the_feel_keeps_the_tempo_and_the_other_way_round():
    s = open_song(SAY)
    backing_run(s)
    choose_feel(s, "Funk groove")
    assert agree(s, 82)
    move_slider(s, 110)
    assert feel_is(s, "Funk groove")
    choose_feel(s, "Pop groove")  # the song's own Feel is a choice too
    assert agree(s, 110) and feel_is(s, "Pop groove")


# --- the Custom / Composition page is an editor, not the active song ------------------------------------------------

def _load_in_editor(s: dict) -> dict:
    leave_backing(s, "custom")
    s["cpl_active_progression"] = _custom(BLUES)  # Load, without Set as Active
    return refresh(s) | {"cpl_active_progression": _custom(BLUES)}


def test_opening_another_custom_song_for_editing_changes_nothing():
    s = open_song(SAY)
    backing_run(s)
    move_slider(s, 110)
    s = _load_in_editor(s)
    assert svb.practice_tempo(s, 82) == 110
    assert svg.original_groove(s) == FEELS[SAY]


def test_the_active_custom_songs_defaults_are_not_the_editors():
    s = _load_in_editor(open_song(TRIAL))
    assert svb.active_song_own_bpm(s) == DEFAULTS[TRIAL] and svg.original_groove(s) == FEELS[TRIAL]


@pytest.mark.xfail(strict=True, reason="Composition's fix: ensure_custom_active_song_identity takes the active Custom song's "
                                       "identity from the editor, so the load counts as a new visit")
def test_an_edit_on_a_custom_song_survives_loading_another_one_in_the_editor():
    from active_song_transition import note_active_song_activation

    s = open_song(TRIAL)
    s.update(active_music_source="custom", explicit_music_source_choice="custom", studio_page="practice")
    for key in (IDENT, EPOCH):
        s.pop(key)
    note_active_song_activation(s)
    assert svb.note_song_visit_bpm(s, 110)
    s = _load_in_editor(s)
    s["studio_page"] = "practice"
    note_active_song_activation(s)
    assert svb.song_visit_bpm(s) == 110


# --- what must not touch the song's tempo ---------------------------------------------------------------------------

@pytest.mark.parametrize("song", [SAY, TRIAL, JAZZ])
def test_an_old_workspace_opens_on_the_songs_own_tempo(song):
    """Saved before the visit record existed: the old per-song store, a play session and a lock, all at 97."""
    s = open_song(song)
    s.update({"bpm_by_source": {song: 97}, "backing_track_bpm": 97, "_backing_current_bpm_lock": 97,
              bps.BACKING_PLAY_SESSION_KEY: {"play_session_id": "old", "source_identity": _sid(song), "expired": False,
                                             "defaults": {"bpm": DEFAULTS[song]}, "overrides": {"bpm": 97}}})
    s = refresh(s)
    assert backing_run(s) == DEFAULTS[song] and agree(s, DEFAULTS[song])
    assert s["bpm_by_source"] == {song: 97}  # left as it was found
    assert svb.song_visit_bpm(s) == 0 and svb.SONG_VISIT_BPM_KEY not in s


@pytest.mark.parametrize("fields,feel", [
    ({"progression_style": "Pop", "groove_style": "Ballad"}, "Ballad"),  # a new song's Style is Pop: its own Groove wins
    ({"progression_style": "Jazz", "groove_style": "Bossa nova"}, "Bossa nova"),
    ({"progression_style": "Blues", "groove_style": "Auto"}, "Blues groove"),
    ({"progression_style": "Blues"}, "Blues groove"),
    ({"progression_style": "Custom", "groove_style": "Auto", "name": "Blues in F minor"}, "Blues groove"),
])
def test_a_custom_songs_feel_is_its_saved_groove_then_its_style(fields, feel):
    s = open_song(TRIAL)
    s["cpl_active_progression"] = {"id": "trial", "name": "Trial", "bpm": 104, **fields}
    assert svg.original_groove(s) == feel


@pytest.mark.parametrize("style,groove,feel", [
    ("Pop", "Ballad", "Ballad"), ("Jazz", "Bossa nova", "Bossa nova"),
    ("Jazz", "Auto", "Jazz swing"), ("Rock", "Auto", "Rock groove"), ("Blues", "Auto", "Blues groove"),
    ("Ballad", "Auto", "Ballad"), ("Jazz", None, "Jazz swing"), ("Blues", None, "Blues groove")])  # None: an older document
def test_a_compositions_feel_is_its_saved_groove_then_its_style(monkeypatch, style, groove, feel):
    from composition_document import playback_globals

    document = {"progression_style": style} | ({"groove_style": groove} if groove else {})
    saved = playback_globals({"global": document})
    monkeypatch.setattr(bc, "_composition_style_groove_for_pick", lambda s, pick: (saved["style"], saved["groove"]))
    assert svg.original_groove(open_song(JAZZ)) == feel


@pytest.mark.xfail(strict=True, reason="Composition's fix: Set as Active is stamped only when a page outside Custom / Composer / "
                                       "Creative opens, so the previous visit still applies there")
@pytest.mark.parametrize("new,page", [(TRIAL, "custom"), (JAZZ, "composer")])
def test_set_as_active_then_straight_to_creative_shows_the_new_songs_values(new, page):
    from active_song_transition import note_active_song_activation

    s = open_song(SAY)
    svb.note_song_visit_bpm(s, 110)
    s["studio_page"] = page
    s["active_catalog_pick_key"] = new
    s["selected_song"] = {"pick_key": new, "title": new}
    if new == TRIAL:
        s.update(cpl_active_progression=_custom(TRIAL), active_music_source="custom", explicit_music_source_choice="custom")
    note_active_song_activation(s)
    s["studio_page"] = "creative"
    note_active_song_activation(s)
    assert svb.song_visit_bpm(s) == 0 and svb.active_song_own_bpm(s) == DEFAULTS[new]


def test_an_edit_before_the_first_stamp_still_counts_after_it():
    """A first-ever session that starts on Creative, which never stamps the active song."""
    from active_song_transition import note_active_song_activation

    s = open_song(SAY)
    s["active_song_state"] = {"pick_key": SAY}
    for key in (IDENT, EPOCH):
        s.pop(key)
    s["studio_page"] = "creative"
    note_active_song_activation(s)
    assert IDENT not in s
    assert svb.note_song_visit_bpm(s, 110, active_song_edit=True) and svg.note_groove(s, "Ballad", active_song_edit=True)
    assert svb.practice_tempo(s, 82) == 110 and svg.active_groove(s) == "Ballad"
    s["studio_page"] = "practice"
    note_active_song_activation(s)
    assert s[IDENT] and svb.practice_tempo(s, 82) == 110 and svg.active_groove(s) == "Ballad"


def test_a_song_without_a_tempo_of_its_own_uses_its_cards_tempo(monkeypatch):
    monkeypatch.setattr(svb, "_catalog_card_bpm", lambda pick: 100)
    monkeypatch.setitem(DEFAULTS, SAY, 0)
    assert svb.active_song_own_bpm(open_song(SAY)) == 100


def test_a_song_edit_made_while_a_jam_holds_backing_leaves_the_jam_alone(monkeypatch):
    s = open_song(SAY)
    s["active_song_state"] = {"pick_key": SAY}
    backing_run(s)
    monkeypatch.setattr(svb, "backing_plays_the_active_song", lambda _s: False)
    monkeypatch.setattr(svg, "backing_plays_the_active_song", lambda _s: False)
    s["backing_track_bpm"], s["backing_groove_style"] = 140, "Funk groove"
    assert not svb.note_song_visit_bpm(s, 90) and not svg.note_groove(s, "Ballad")  # an edit on the jam's Backing
    assert svb.note_song_visit_bpm(s, 90, active_song_edit=True) and svg.note_groove(s, "Ballad", active_song_edit=True)
    assert svb.active_song_own_bpm(s) == 90 and svg.active_groove(s) == "Ballad"
    assert s["backing_track_bpm"] == 140 and s["backing_groove_style"] == "Funk groove"
    assert svg.project_filters(s, {"backing_track_bpm": 140}) == {"backing_track_bpm": 140}


def test_a_karaoke_sets_tempo_is_never_the_active_songs(monkeypatch):
    s = open_song(SAY)
    monkeypatch.setattr(bps, "_karaoke_voice_set_active", lambda _s: True)
    assert not svb.note_song_visit_bpm(s, 140) and not svg.note_groove(s, "Ballad")
    assert not svb.song_visit_governs_backing(s)
