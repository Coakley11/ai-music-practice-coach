"""A temporary jam on Backing never becomes the Active Song (user design 2026-11-30).

Browser QA: Blue Bossa (C minor) is the Active Song; a C-major Jazz Swing Style Jam generated on Backing made
``display_key`` / ``concert_key`` alternate between "C" and "Cm" on every rerun. The SBI "Active song" restore
(``restore_sbi_active_catalog_identity_before_widgets``) runs from the pre-widget bootstrap whenever the stored SBI
preview source is "Active song" -- which is its default -- so it engaged on Backing although no Song-Based
Improvisation session existed, wrote Blue Bossa's Cm, and the Backing owner bind wrote the jam's C back.

Pinned here:

* consecutive reruns of the pre-widget key functions keep each context's key stable (no ping-pong);
* Practice reads the Active Song's key and tempo while a jam exists;
* jam key / BPM edits never touch the Active Song's key, its visit BPM or the Multitrack recording owner;
* the Jam Session Generator behaves the same;
* the Practice Melody "Practice with Backing" handoff opens the Active Song's backing with that melody ready;
* a jam key change with an unsaved Active Song take asks nothing, an Active Song key change still asks.
"""

from __future__ import annotations

import pytest

from backing_context import get_backing_context, open_backing_from_creative
from backing_practice_key_control import (
    WIDGET_JAM_GENERATOR,
    WIDGET_STYLE_JAM,
    backing_practice_key_widget_id,
    commit_backing_practice_key,
    seed_backing_practice_key_widget,
)
from sbi_active_catalog_practice_key import (
    persist_sbi_active_sidebar_commit_before_render,
    prepare_sbi_active_catalog_practice_key,
    sbi_active_catalog_owns_practice_key,
)
from session_widget_safe import apply_pending_widget_hydrates
from tests.song_fixtures import song_session
from songs.practice_key_state import get_practice_concert_key, set_practice_concert_key
from source_session_state import (
    bind_sidebar_practice_key_to_backing_owner,
    install_sbi_custom_identity_before_widgets,
    restore_sbi_active_catalog_identity_before_widgets,
    sbi_should_install_active_catalog_identity,
    temporary_jam_owns_key_surface,
)

ACTIVE_PK = "Cm"
JAM_PK = "C"


def _blue_bossa() -> dict:
    s = song_session("Blue Bossa", instrument="Piano", sax=None)
    s["studio_page"] = "practice"
    pick = s["active_catalog_pick_key"]
    set_practice_concert_key(s, ACTIVE_PK, pick_key=pick, allow_restore_original=True)
    s["display_key"] = s["concert_key"] = ACTIVE_PK
    return s


def _style_jam_on_backing(s: dict | None = None) -> dict:
    s = s or _blue_bossa()
    s.update(
        {
            "studio_page": "creative",
            "improv_intelligence_tab": "Entry & Jam",
            "improv_entry_mode": "Style Jam Mode",
            "improv_style": "Jazz Swing",
            "improv_style_bpm": 140,
            "improv_style_key": JAM_PK,
            "improv_generated_sections": {"Style Jam": ["Cmaj7", "A7", "Dm7", "G7"]},
            "display_key": JAM_PK,
            "concert_key": JAM_PK,
        }
    )
    open_backing_from_creative(s, source="entry_jam")
    s["studio_page"] = "backing"
    return s


def _generator_jam_on_backing(s: dict | None = None) -> dict:
    s = s or _blue_bossa()
    s.update(
        {
            "studio_page": "creative",
            "improv_intelligence_tab": "Entry & Jam",
            "improv_entry_mode": "Jam Session Generator",
            "improv_jam_style": "Jazz Swing",
            "improv_jam_key": JAM_PK,
            "improv_jam_bpm": 132,
            "improv_jam_mood": "Bright",
            "improv_jam_session": {"title": "Jam", "sections": {"Jazz (Jam)": ["Cmaj7", "A7", "Dm7", "G7"]}},
            "display_key": JAM_PK,
            "concert_key": JAM_PK,
        }
    )
    open_backing_from_creative(s, source="entry_jam")
    s["studio_page"] = "backing"
    return s


def _pre_widget_rerun(s: dict) -> None:
    """The pre-widget key functions the app runs on every rerun, in the app's order."""
    install_sbi_custom_identity_before_widgets(s)
    if sbi_should_install_active_catalog_identity(s):
        restore_sbi_active_catalog_identity_before_widgets(s)
    apply_pending_widget_hydrates(s)
    persist_sbi_active_sidebar_commit_before_render(s)
    prepare_sbi_active_catalog_practice_key(s)
    if str(s.get("studio_page") or "") == "backing":
        bind_sidebar_practice_key_to_backing_owner(None, s)
        seed_backing_practice_key_widget(s)


def _pick(s: dict) -> str:
    return s["active_catalog_pick_key"]


# ---- the jam owns its surface; the SBI Active-song restore stays off it --------------------------------------------


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_a_jam_on_backing_owns_its_surface_and_the_sbi_restore_stays_off(make):
    s = make()
    assert get_backing_context(s).source == "entry_jam"
    assert temporary_jam_owns_key_surface(s)
    assert not sbi_should_install_active_catalog_identity(s)
    assert not sbi_active_catalog_owns_practice_key(s)
    # Called directly (install_sbi_custom_identity_before_widgets does), it writes nothing either.
    before = (s.get("display_key"), s.get("concert_key"), s.get("_pending_display_key"))
    assert restore_sbi_active_catalog_identity_before_widgets(s) == ""
    assert (s.get("display_key"), s.get("concert_key"), s.get("_pending_display_key")) == before


def test_practice_with_the_active_song_still_restores_its_key():
    s = _blue_bossa()
    assert not temporary_jam_owns_key_surface(s)
    assert sbi_should_install_active_catalog_identity(s)  # the Active Song's own restore, unchanged


@pytest.mark.parametrize("make,widget", [(_style_jam_on_backing, WIDGET_STYLE_JAM),
                                          (_generator_jam_on_backing, WIDGET_JAM_GENERATOR)],
                         ids=["style", "generator"])
def test_no_ping_pong_across_consecutive_reruns(make, widget):
    s = make()
    assert backing_practice_key_widget_id(s) == widget
    seen = []
    for _ in range(4):
        _pre_widget_rerun(s)
        seen.append((s.get("display_key"), s.get("concert_key"), s.get(widget)))
    assert seen == [(JAM_PK, JAM_PK, JAM_PK)] * 4, seen
    # Blue Bossa's own key never moved.
    assert get_practice_concert_key(s, _pick(s)) == ACTIVE_PK


# ---- leaving Backing: Practice / Multitrack read the Active Song ----------------------------------------------------


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
@pytest.mark.parametrize("page", ["practice", "multitrack"])
def test_practice_and_multitrack_read_the_active_song_key_while_a_jam_exists(make, page):
    s = make()
    for _ in range(2):
        _pre_widget_rerun(s)
    s["studio_page"] = page
    for _ in range(2):
        _pre_widget_rerun(s)
        assert s.get("display_key") == ACTIVE_PK
        assert s.get("concert_key") == ACTIVE_PK
    # And back on Backing the jam is still the jam.
    s["studio_page"] = "backing"
    for _ in range(2):
        _pre_widget_rerun(s)
        assert s.get("display_key") == JAM_PK
    assert get_practice_concert_key(s, _pick(s)) == ACTIVE_PK


# ---- jam edits stay in the jam --------------------------------------------------------------------------------------


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_a_jam_key_edit_never_changes_the_active_songs_key(make):
    s = make()
    _pre_widget_rerun(s)
    assert commit_backing_practice_key(s, "D") == "D"
    for _ in range(3):
        _pre_widget_rerun(s)
        assert s.get("display_key") == "D"
    assert get_practice_concert_key(s, _pick(s)) == ACTIVE_PK
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    assert s.get("display_key") == ACTIVE_PK


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_a_jam_tempo_never_becomes_the_active_songs_visit_bpm(make):
    from song_visit_bpm import note_song_visit_bpm, practice_tempo, song_visit_bpm

    s = make()
    _pre_widget_rerun(s)
    s["backing_track_bpm"] = 150
    assert note_song_visit_bpm(s, 150) is False
    assert song_visit_bpm(s) == 0
    # While the jam holds Backing, a caller's default (often read from the jam's transport keys) gives way to the
    # song's own tempo.
    assert practice_tempo(s, 150) == _song_bpm_and_groove()[0]


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_the_jam_never_becomes_the_recording_owner(make):
    from multitrack_work_state import owner_key, practice_key_owner

    s = make()
    _pre_widget_rerun(s)
    widget = backing_practice_key_widget_id(s)
    jam_owner = practice_key_owner(s, widget)
    assert jam_owner and all(k.startswith("creative|") for k in jam_owner)
    assert owner_key("catalog", _pick(s)) not in jam_owner


# ---- Multitrack guard ----------------------------------------------------------------------------------------------


def _unsaved_blue_bossa_take(s: dict) -> None:
    from multitrack_slots import MULTITRACK_SLOTS

    slot = MULTITRACK_SLOTS[0]
    s.update(
        {
            "mt_tracks": {slot: b"RIFF" + bytes(2048)},
            "mt_track_filenames": {},
            "mt_activity_source_context": {"source_type": "catalog", "source_id": _pick(s), "song": "Blue Bossa"},
            "mt_recording_identity": {
                "recording_concert_key": ACTIVE_PK,
                "song_source_type": "Catalog Song",
                "song_source_id": _pick(s),
                "song_source_name": "Blue Bossa",
            },
            "mt_layer_recording_keys": {slot: ACTIVE_PK},
        }
    )


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_a_jam_key_change_raises_no_recording_warning(make):
    from multitrack_work_state import practice_key_owner, recording_owned_by, work_is_at_risk

    s = make()
    _unsaved_blue_bossa_take(s)
    _pre_widget_rerun(s)
    assert work_is_at_risk(s)
    owner = practice_key_owner(s, backing_practice_key_widget_id(s))
    assert not recording_owned_by(s, owner)


def test_an_active_song_key_change_still_asks_while_a_jam_exists():
    from multitrack_work_state import practice_key_owner, recording_owned_by, work_is_at_risk

    s = _style_jam_on_backing()
    _unsaved_blue_bossa_take(s)
    _pre_widget_rerun(s)
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    assert work_is_at_risk(s)
    owner = practice_key_owner(s, "display_key")
    assert owner and recording_owned_by(s, owner)


# ---- Practice Melody handoff ----------------------------------------------------------------------------------------


def test_practice_melody_handoff_opens_the_active_songs_backing_with_the_melody():
    from backing_context import active_creative_backing_context
    from backing_source_navigation import begin_practice_loop_backing_handoff
    from practice_melody_backing import (
        begin_practice_melody_backing_handoff,
        consume_pending_practice_melody_handoff,
    )
    from practice_melody_model import PracticeMelody
    from songs.music_source import resolve_active_song_identity

    s = _style_jam_on_backing()
    _pre_widget_rerun(s)
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    identity = resolve_active_song_identity(s)
    melody = PracticeMelody.__new__(PracticeMelody)  # identity-only stand-in; consume never inspects the notes
    object.__setattr__(melody, "key_center", ACTIVE_PK)
    object.__setattr__(melody, "melody_id", "bb-1")

    begin_practice_loop_backing_handoff(s, loops=4)
    begin_practice_melody_backing_handoff(s, melody=melody, song_identity=identity)
    s["studio_page"] = "backing"

    ctx = get_backing_context(s)
    assert ctx is None or ctx.source != "entry_jam"  # the temporary jam was released
    assert active_creative_backing_context(s) is None
    assert not temporary_jam_owns_key_surface(s)
    got = consume_pending_practice_melody_handoff(s, current_song_identity=resolve_active_song_identity(s))
    assert got is melody
    assert get_practice_concert_key(s, _pick(s)) == ACTIVE_PK


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
@pytest.mark.parametrize("page", ["practice", "multitrack"])
def test_a_practice_key_edit_off_backing_is_the_active_songs(make, page):
    """A live jam Creative session made creative_jam_owns_practice_settings answer True on Practice, so Blue Bossa's
    sidebar key edit was routed into the Style Jam's slot (and the Multitrack guard skipped Blue Bossa's take)."""
    from songs.practice_key_state import creative_jam_owns_practice_settings, resolve_settings_pick_for_write

    s = make()
    _pre_widget_rerun(s)
    assert creative_jam_owns_practice_settings(s)  # on Backing the jam owns its own settings
    s["studio_page"] = page
    _pre_widget_rerun(s)
    assert not creative_jam_owns_practice_settings(s)
    assert resolve_settings_pick_for_write(s) == _pick(s)


# ---- tempo and Feel: a jam's never become the Active Song's (browser QA 2026-11-30, round 2) ------------------------
#
# Style Jam at 82 BPM -> Practice -> "Practice with Backing" opened Blue Bossa's Backing at 82; after a Generator jam
# at 112 the Practice header read 112. Both read Backing's shared transport keys (backing_track_bpm / bpm /
# backing_groove_style), which hold the jam's values while the jam is Backing's context, and the jam's id stayed in the
# cached active-song BPM sync id, so the song's Backing reused the jam's play session.

JAM_BPM = 82


def _blue_bossa_song_data() -> dict:
    from song_catalog.catalog import load_song_catalog

    lib, *_ = load_song_catalog()
    data = dict(lib["Jazz"]["Blue Bossa"])
    data.setdefault("title", "Blue Bossa")
    return data


def _practice_sync(s: dict) -> tuple[int, str]:
    """The Practice / Multitrack page's own sync of the active song's tempo and Feel, as the app calls it."""
    import types

    from backing_audio import infer_groove_style
    from songs.playback_defaults import (
        canonical_active_song_bpm,
        default_groove_for_song,
        playback_song_id,
        sync_playback_defaults_for_active_song,
    )

    data = _blue_bossa_song_data()
    return sync_playback_defaults_for_active_song(
        types.SimpleNamespace(session_state=s),
        song_id=playback_song_id(is_custom=False, song_title="Blue Bossa", song_artist=str(data.get("artist", ""))),
        default_bpm=canonical_active_song_bpm(data),
        default_groove=default_groove_for_song(data, infer_fn=infer_groove_style),
        song_data=data,
        infer_fn=infer_groove_style,
        pick_key=s["active_catalog_pick_key"],
    )


def _song_bpm_and_groove() -> tuple[int, str]:
    from backing_audio import infer_groove_style
    from songs.playback_defaults import canonical_active_song_bpm, default_groove_for_song

    data = _blue_bossa_song_data()
    return canonical_active_song_bpm(data), default_groove_for_song(data, infer_fn=infer_groove_style)


def _jam_round(make) -> dict:
    """Blue Bossa stamped on Practice, then a jam on Backing whose tempo the musician set to 82, then Backing is left."""
    from backing_play_session import (
        capture_backing_play_session_overrides,
        expire_backing_play_session_on_page_exit,
        sync_backing_play_session_on_backing_page,
    )

    s = _blue_bossa()
    s.pop("backing_track_bpm", None)
    _practice_sync(s)
    s = make(s)
    _pre_widget_rerun(s)
    sync_backing_play_session_on_backing_page(s)
    s["backing_track_bpm"] = s["bpm"] = JAM_BPM
    capture_backing_play_session_overrides(s, bpm=JAM_BPM)
    expire_backing_play_session_on_page_exit(s, previous_page="backing", new_page="practice")
    return s


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
@pytest.mark.parametrize("page", ["practice", "multitrack"])
def test_practice_and_multitrack_use_the_songs_own_tempo_and_feel_after_a_jam(make, page):
    from song_visit_bpm import practice_tempo, song_visit_bpm

    song_bpm, song_groove = _song_bpm_and_groove()
    assert song_bpm != JAM_BPM
    s = _jam_round(make)
    s["studio_page"] = page
    _pre_widget_rerun(s)
    bpm, groove = _practice_sync(s)
    assert (bpm, groove) == (song_bpm, song_groove)
    assert song_visit_bpm(s) == 0
    assert practice_tempo(s, bpm) == song_bpm
    # The Multitrack page's new-project default reads ``bpm`` -- the jam's -- as its fallback.
    assert practice_tempo(s, int(s.get("bpm") or 0)) == song_bpm
    # The jam's own values are left where the jam keeps them.
    assert s["backing_track_bpm"] == JAM_BPM


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_a_tempo_chosen_for_the_song_still_wins_after_a_jam(make):
    from active_song_transition import active_song_activation_epoch
    from song_visit_bpm import SONG_VISIT_BPM_KEY, practice_tempo

    s = _jam_round(make)
    s[SONG_VISIT_BPM_KEY] = {"epoch": int(active_song_activation_epoch(s) or 0), "bpm": 120}
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    bpm, _groove = _practice_sync(s)
    assert bpm == 120 and practice_tempo(s, bpm) == 120


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_the_jam_keeps_its_own_tempo_after_backing_practice_backing(make):
    from backing_play_session import apply_backing_play_session_to_widgets, sync_backing_play_session_on_backing_page

    s = _jam_round(make)
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    _practice_sync(s)
    s["studio_page"] = "backing"
    _pre_widget_rerun(s)
    sync_backing_play_session_on_backing_page(s)
    apply_backing_play_session_to_widgets(s)
    assert s["backing_track_bpm"] == JAM_BPM
    assert get_backing_context(s).source == "entry_jam"
    assert s["display_key"] == JAM_PK


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
def test_practice_with_backing_opens_the_song_at_its_own_tempo_and_feel(make):
    from backing_play_session import apply_backing_play_session_to_widgets, sync_backing_play_session_on_backing_page
    from backing_source_navigation import begin_practice_loop_backing_handoff, hydrate_backing_source_for_page

    song_bpm, song_groove = _song_bpm_and_groove()
    s = _jam_round(make)
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    _practice_sync(s)
    snap = begin_practice_loop_backing_handoff(s, loops=4)
    assert snap["bpm"] == song_bpm
    s["studio_page"] = "backing"
    hydrate_backing_source_for_page(s, st_like=None)
    assert get_backing_context(s).source == "regular_song"
    sync_backing_play_session_on_backing_page(s)  # the app's pre-widget order
    apply_backing_play_session_to_widgets(s)
    assert s["backing_track_bpm"] == song_bpm
    assert s["backing_groove_style"] == song_groove
    assert s["display_key"] == ACTIVE_PK


# ---- the same for a Custom and a Composition Active Song (browser QA 2026-11-30, round 3) --------------------------
#
# A Composition at 96 BPM opened from "Practice with Backing" after a Style Jam at 82 played at 82 and then Practice
# showed 82: the release dropped the jam's cached BPM sync id but re-derived only a Catalog / Custom id, so the
# Composition's Backing had an empty source identity, which matched the jam's play session (its 82 override, and the
# jam's Current-tempo lock re-created it). The jam's play session and lock now go with the jam, and every owner's own
# id is derived again.

def _composition_active(bpm: int = 96) -> dict:
    from composition_document import apply_section_chords, new_composition_document, parse_chord_paste
    from composition_session_state import save_document_to_library
    from composition_songs_bridge import composition_pick_key_for
    from songs.music_source import ACTIVE_MUSIC_SOURCE_KEY, EXPLICIT_MUSIC_SOURCE_CHOICE_KEY, SOURCE_COMPOSITION
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    doc = new_composition_document(title="A short flute line")
    doc["id"] = "comp-flute"
    doc["global"]["original_key_center"] = "C"
    doc["global"]["bpm"] = bpm
    order = list((doc.get("form") or {}).get("section_order") or [])
    apply_section_chords(doc, order[0], parse_chord_paste("D G A D"))
    s = {"instrument": "Piano", "level": "Intermediate", "studio_page": "practice", "practice_key_by_source": {}}
    save_document_to_library(s, doc)
    pick = composition_pick_key_for(doc)
    s.update({
        ACTIVE_CATALOG_PICK_KEY: pick,
        ACTIVE_MUSIC_SOURCE_KEY: SOURCE_COMPOSITION,
        EXPLICIT_MUSIC_SOURCE_CHOICE_KEY: SOURCE_COMPOSITION,
        SELECTED_SONG_STATE_KEY: {"pick_key": pick, "title": "A short flute line", "source": SOURCE_COMPOSITION,
                                  "is_composition": True, "key": "C"},
        "active_song_state": {"pick_key": pick, "music_source": SOURCE_COMPOSITION},
        "display_key": "C", "concert_key": "C", "backing_track_bpm": bpm, "bpm": bpm,
    })
    return s


def _custom_active(bpm: int = 120) -> dict:
    from types import SimpleNamespace

    from custom_progression_lab import CPL_ACTIVE_KEY, default_active_progression
    from songs.music_source import commit_custom_active_song

    s: dict = {"instrument": "Piano", "level": "Intermediate", "studio_page": "practice"}
    active = default_active_progression()
    active.update({"id": "tune-1", "name": "My Custom Tune", "original_key_center": "Cm", "bpm": bpm,
                   "user_locked_home_key": True})
    active["original_sections"]["Verse"] = [{"chord": c, "bars": 1} for c in ("Cm", "Fm", "G7", "Cm")]
    s[CPL_ACTIVE_KEY] = active
    commit_custom_active_song(SimpleNamespace(session_state=s), active, invalidate_backing=lambda *a, **k: None)
    s["studio_page"] = "practice"
    s["backing_track_bpm"] = s["bpm"] = bpm
    return s


def _jam_round_for(s: dict, make) -> dict:
    from backing_play_session import (
        capture_backing_play_session_overrides,
        expire_backing_play_session_on_page_exit,
        sync_backing_play_session_on_backing_page,
    )
    from backing_track_state import commit_backing_state_from_session

    s = make(s)
    _pre_widget_rerun(s)
    sync_backing_play_session_on_backing_page(s)
    s["backing_track_bpm"] = s["bpm"] = JAM_BPM
    capture_backing_play_session_overrides(s, bpm=JAM_BPM)
    commit_backing_state_from_session(s)  # the jam's autosaved Backing record
    expire_backing_play_session_on_page_exit(s, previous_page="backing", new_page="practice")
    s["studio_page"] = "practice"
    _pre_widget_rerun(s)
    return s


@pytest.mark.parametrize("make", [_style_jam_on_backing, _generator_jam_on_backing], ids=["style", "generator"])
@pytest.mark.parametrize("song,own_bpm,want_source", [(_composition_active, 96, "composition_song"),
                                                       (_custom_active, 120, "custom_progression")],
                         ids=["composition", "custom"])
def test_practice_with_backing_opens_a_custom_or_composition_at_its_own_tempo(make, song, own_bpm, want_source):
    from backing_play_session import (
        apply_backing_play_session_to_widgets,
        get_backing_play_session,
        sync_backing_play_session_on_backing_page,
    )
    from backing_source_navigation import begin_practice_loop_backing_handoff, hydrate_backing_source_for_page
    from backing_track_state import canonical_backing_filters, prepare_backing_bpm_for_widget
    from song_visit_bpm import practice_tempo

    s = _jam_round_for(song(own_bpm), make)
    assert practice_tempo(s, int(s.get("bpm") or 0)) == own_bpm
    snap = begin_practice_loop_backing_handoff(s, loops=4)
    assert snap["bpm"] == own_bpm
    s["studio_page"] = "backing"
    hydrate_backing_source_for_page(s, st_like=None)
    assert get_backing_context(s).source == want_source
    sync_backing_play_session_on_backing_page(s)
    apply_backing_play_session_to_widgets(s)
    bag = get_backing_play_session(s) or {}
    assert not str(bag.get("source_identity") or "").startswith("creative:")
    assert "bpm" not in (bag.get("overrides") or {})
    assert s["backing_track_bpm"] == own_bpm
    assert int((canonical_backing_filters(s) or {}).get("backing_track_bpm") or own_bpm) == own_bpm
    assert prepare_backing_bpm_for_widget(s, default_bpm=own_bpm) == own_bpm
    # Back on Practice the song's live Backing tempo is its own.
    s["studio_page"] = "practice"
    assert practice_tempo(s, int(s.get("bpm") or 0)) == own_bpm
