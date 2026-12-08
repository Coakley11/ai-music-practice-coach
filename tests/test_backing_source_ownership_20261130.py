"""A source's groove and tempo are its own (user, 2026-11-30).

Cloud reports on Dev e2bfbda8: a Jazz Swing jam played "Ballad · 100 BPM"; a Custom "Blues in F minor" with Blues
chosen turned to Ballad; after Blue Bossa the same Custom song showed Bossa nova. Causes pinned here:
  * a new Custom / Composition / Song-Based Improv / Mission backing took its DEFAULT Feel and tempo from the live
    Backing widgets (the previous song's), and ``_default_bpm`` returned 100 whenever ``backing_track_bpm`` was empty;
  * an "Auto" groove was inferred from the active CATALOG song's chart for every source except jams;
  * the saved Backing settings were one record for every source, and their Feel overrode the Feel control at Play;
  * a play session left by the previous source was re-stamped as the new one's when the launch id matched.
Rules: leaving Backing keeps the Feel and BPM the musician chose for this song (user, 2026-12-04, replacing the
2026-11-30 Feel reset) and returns Scope to Full song, for every song and generated session; a Mission's Backing
still ends with the visit.
"""
from __future__ import annotations

from types import SimpleNamespace

import pytest

import backing_play_session as bps
import backing_track_state as bts
from backing_context import _default_bpm, source_owned_default_bpm, source_owned_default_groove
from backing_groove_ledger import LEDGER_KEY, last_change, ledger_lines, record


# --- a source's own default Feel / tempo ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("kw", "want"),
    [
        ({"groove": "Auto", "style": "", "title": "Blues in F minor"}, "Blues groove"),
        ({"groove": "", "style": "Blues", "title": "My song"}, "Blues groove"),
        ({"groove": "Medium", "style": "Jazz Swing"}, "Jazz swing"),  # a jam's intensity is not a groove
        ({"groove": "Ballad"}, "Ballad"),
        ({"groove": "Auto", "style": "Custom", "title": "Untitled"}, "Pop groove"),
        ({"groove": "", "fallback": "Bossa nova"}, "Bossa nova"),
        ({"groove": "Heavy", "style": "Light"}, "Pop groove"),
    ],
)
def test_a_source_names_its_own_groove(kw, want):
    assert source_owned_default_groove(**kw) == want


def test_the_source_default_never_reads_the_feel_control():
    # The widget's value is not an input at all: the helper has no session.
    assert "session" not in source_owned_default_groove.__code__.co_varnames


def test_a_source_tempo_is_its_own_or_neutral():
    assert source_owned_default_bpm(None, 0, "132") == 132
    assert source_owned_default_bpm() == 100


def test_default_bpm_tries_every_key():
    # It used to return 100 on the first empty key and never look at the others.
    assert _default_bpm({"backing_track_bpm": 0, "active_song_bpm": 132}) == 132
    assert _default_bpm({"bpm": 87}) == 87
    assert _default_bpm({}) == 100


def test_play_session_defaults_for_a_custom_song_ignore_the_previous_songs_feel(monkeypatch):
    ctx = SimpleNamespace(source="custom_progression", style="", groove="", song_title="Blues in F minor",
                          bpm=96, meter="4/4", active_song_id="custom::x")
    import backing_context

    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: ctx)
    monkeypatch.setattr(bps, "_custom_document_source_bpm", lambda s, c=None: 96)
    session = {"backing_groove_style": "Bossa nova", "backing_track_bpm": 140}
    d = bps._source_defaults_from_session(session)
    assert d["groove"] == "Blues groove" and d["bpm"] == 96


def test_play_session_defaults_for_a_jam_use_its_style_not_its_intensity(monkeypatch):
    ctx = SimpleNamespace(source="entry_jam", style="Jazz Swing", groove="Medium", song_title="", bpm=112,
                          meter="4/4", active_song_id="")
    import backing_context

    monkeypatch.setattr(backing_context, "get_backing_context", lambda s: ctx)
    monkeypatch.setattr(bps, "_generated_source_bpm", lambda s, c=None: 112)
    d = bps._source_defaults_from_session({"backing_groove_style": "Ballad", "backing_track_bpm": 100})
    assert d["groove"] == "Jazz swing" and d["bpm"] == 112


# --- the saved Backing settings belong to one source -------------------------------------------------------------


@pytest.fixture
def owner(monkeypatch):
    live = {"id": "cat::Let It Be::The Beatles"}
    monkeypatch.setattr(bps, "resolve_backing_source_identity", lambda s: live["id"])
    return live


def _saved(groove="Ballad", bpm=100, who="cat::Let It Be::The Beatles"):
    return {bts.BACKING_STATE_KEY: {"backing_groove_style": groove, "backing_track_bpm": bpm,
                                    "backing_track_scope": "Full song", bts.BACKING_STATE_OWNER_FIELD: who}}


def test_saved_settings_of_another_source_are_not_seen(owner):
    s = _saved()
    assert bts.canonical_backing_filters(s)["backing_groove_style"] == "Ballad"
    owner["id"] = "creative:entry_jam:abc"
    assert bts.canonical_backing_filters(s) is None
    owner["id"] = "custom:custom::blues-f-minor"
    assert bts.canonical_backing_filters(s) is None


def test_every_launch_of_a_jam_is_one_owner(owner):
    owner["id"] = "creative:entry_jam:launch1"
    s = {}
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Jazz swing", "backing_track_bpm": 112})
    owner["id"] = "creative:entry_jam:launch2"
    assert bts.canonical_backing_filters(s)["backing_groove_style"] == "Jazz swing"


def test_unknown_owner_keeps_the_previous_behaviour(owner):
    s = _saved(who="")  # a blob saved before owners existed
    owner["id"] = "creative:entry_jam:abc"
    assert bts.canonical_backing_filters(s) is not None
    owner["id"] = ""  # the active source is not known yet (first run)
    assert bts.canonical_backing_filters(_saved()) is not None


def test_writes_stamp_the_active_owner(owner):
    s = {}
    bts.write_canonical_backing_state(s, {"backing_groove_style": "Ballad", "backing_track_bpm": 100}, reason="t")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == "cat::Let It Be::The Beatles"
    owner["id"] = "cat::Recorda Me::Joe Henderson"
    bts.commit_backing_canonical_blob_only(s, reason="t2")
    # v2 (2026-12-04): an ordinary save never re-stamps another song's saved settings as the new song's...
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == "cat::Let It Be::The Beatles"
    bts.note_backing_controls_drawn(s)  # ...until the controls on screen are the new song's own
    bts.commit_backing_canonical_blob_only(s, reason="t3")
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == "cat::Recorda Me::Joe Henderson"


def test_restored_settings_keep_the_owner_they_were_saved_for(owner, monkeypatch):
    owner["id"] = "creative:entry_jam:abc"  # a jam is active when the saved Let It Be settings come back
    s = {}
    assert bts.apply_cloud_backing_state_if_allowed(s, _saved()) is True
    assert s[bts.BACKING_STATE_KEY][bts.BACKING_STATE_OWNER_FIELD] == "cat::Let It Be::The Beatles"
    assert bts.canonical_backing_filters(s) is None  # so the jam never takes Ballad / 100 from them


def test_widgets_are_not_seeded_from_another_sources_settings(owner):
    s = _saved()
    s[bts.BACKING_RESTORED_KEY] = True
    s["backing_groove_style"] = "Jazz swing"
    s["backing_track_bpm"] = 112
    owner["id"] = "creative:entry_jam:abc"
    bts.prepare_backing_page(s)
    assert s["backing_groove_style"] == "Jazz swing" and s["backing_track_bpm"] == 112


# --- a play session belongs to its source ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("a", "b", "changed"),
    [
        ("cat::Blue Bossa::Kenny Dorham", "creative:entry_jam:L1", True),
        ("creative:entry_jam:L1", "custom:custom::blues", True),
        ("creative:entry_jam:L1", "creative:song_improv:x", True),
        ("cat::A::B", "cat::C::D", False),
        ("custom:custom::a", "custom:custom::b", False),
    ],
)
def test_identity_families(a, b, changed):
    assert (bps._identity_family(a) != bps._identity_family(b)) is changed


def test_a_different_kind_of_source_ends_the_play_session_even_with_the_same_launch(monkeypatch):
    s = {bps.BACKING_PLAY_SESSION_KEY: {"source_identity": "cat::Let It Be::The Beatles", "launch_id": "L1",
                                         "overrides": {"groove": "Ballad", "bpm": 100}, "defaults": {}}}
    monkeypatch.setattr(bps, "_ctx_launch_id", lambda s: "L1")
    monkeypatch.setattr(bps, "resolve_backing_source_identity", lambda s: "creative:entry_jam:L1")
    monkeypatch.setattr(bps, "follow_active_song_activation", lambda s: False)
    try:
        bps.sync_backing_play_session_on_backing_page(s)
    except Exception:
        pass  # the rest of the refresh needs a full app session; the expiry decision comes first
    # The old bag ended; whatever bag exists now is the jam's own, with none of Let It Be's knobs.
    assert not bps.backing_play_session_has_override(s, "groove")
    assert not bps.backing_play_session_has_override(s, "bpm")
    assert (bps.get_backing_play_session(s) or {}).get("source_identity") != "cat::Let It Be::The Beatles"


def test_play_session_belongs_to():
    from songs.playback_defaults import _play_session_belongs_to

    s = {bps.BACKING_PLAY_SESSION_KEY: {"source_identity": "cat::Let It Be::The Beatles"}}
    assert not _play_session_belongs_to(s, "creative:entry_jam:L2")
    assert _play_session_belongs_to(s, "cat::Let It Be::The Beatles")
    assert _play_session_belongs_to({}, "creative:entry_jam:L2")  # unknown counts as yes


# --- leaving Backing ------------------------------------------------------------------------------------------------


def _bag(groove="Rock groove", bpm=100):
    return {"source_identity": "x", "launch_id": "L", "expired": False,
            "defaults": {"groove": "Jazz swing", "bpm": 120}, "overrides": {"groove": groove, "bpm": bpm}}


@pytest.mark.parametrize("kind", ["regular_song", "custom_progression", "song_improv", "entry_jam"])
@pytest.mark.parametrize("new_page", ["practice", "composition", "multitrack", "songs", "creative"])
def test_leaving_backing_keeps_the_chosen_feel_and_bpm(monkeypatch, kind, new_page):
    """User 2026-12-04: a manual Feel / BPM persists for the song; no page resets it (replaces the 11-30 Feel reset)."""
    monkeypatch.setattr(bps, "_backing_source_kind", lambda s: kind)
    s = {bps.BACKING_PLAY_SESSION_KEY: _bag(), "backing_groove_style": "Rock groove", "backing_track_bpm": 100,
         bts.BACKING_STATE_KEY: {"backing_groove_style": "Rock groove", "backing_track_bpm": 100}}
    assert bps.expire_backing_play_session_on_page_exit(s, previous_page="backing", new_page=new_page)
    assert s["backing_groove_style"] == "Rock groove"
    assert s[bts.BACKING_STATE_KEY]["backing_groove_style"] == "Rock groove"
    ov = s[bps.BACKING_PLAY_SESSION_KEY]["overrides"]
    assert ov["groove"] == "Rock groove" and ov["bpm"] == 100  # both stay for the song
    assert not s[bps.BACKING_PLAY_SESSION_KEY].get("expired")
    assert s["backing_track_scope"] == "Full song"


def test_a_missions_backing_still_ends_with_the_visit(monkeypatch):
    monkeypatch.setattr(bps, "_backing_source_kind", lambda s: "mission")
    called = []
    monkeypatch.setattr(bps, "expire_backing_play_session", lambda s, **k: called.append(k))
    s = {bps.BACKING_PLAY_SESSION_KEY: _bag()}
    assert bps.expire_backing_play_session_on_page_exit(s, previous_page="backing", new_page="missions")
    assert called == [{}]


def test_staying_on_backing_changes_nothing(monkeypatch):
    s = {bps.BACKING_PLAY_SESSION_KEY: _bag(), "backing_groove_style": "Rock groove"}
    assert not bps.expire_backing_play_session_on_page_exit(s, previous_page="backing", new_page="backing")
    assert s["backing_groove_style"] == "Rock groove"


# --- the Developer ledger -------------------------------------------------------------------------------------------


def test_ledger_names_the_component_and_values(monkeypatch):
    monkeypatch.setattr(bts, "backing_state_owner", lambda s: "cat::Jazz\x1fRecorda Me")
    s = {"backing_groove_style": "Jazz swing", "backing_track_bpm": 112}
    record(s, "take_rendered", reason="generate", groove="Ballad", bpm=100)
    record(s, "take_rendered", reason="generate", groove="Ballad", bpm=100)  # identical rerun: one row
    assert len(s[LEDGER_KEY]) == 1
    g = last_change(s, "groove")
    assert g["component"] == "take_rendered" and g["groove"] == ("Jazz swing", "Ballad")
    assert last_change(s, "bpm")["bpm"] == (112, 100)
    line = ledger_lines(s)[0]
    assert "groove Jazz swing → Ballad" in line and "BPM 112 → 100" in line and "\x1f" not in line


def test_ledger_is_bounded():
    s = {}
    for i in range(100):
        record(s, f"c{i}", groove=str(i), before=("", 0))
    assert len(s[LEDGER_KEY]) == 40


def test_the_app_wires_the_ledger_and_the_source_owned_auto_groove():
    src = open("streamlit_music_practice_app.py", encoding="utf-8").read()
    assert src.count('"take_rendered"') == 2
    assert "Developer · Groove/BPM ledger" in src
    i = src.index("Every non-Catalog source's \"Auto\" groove is its OWN Feel")
    block = src[i - 900:i]
    assert 'not in ("", "regular_song")' in block
