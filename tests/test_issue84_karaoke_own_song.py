"""Issue 84: a Karaoke entry is charted from its own song or not at all - never from the active song."""
from __future__ import annotations

import copy
import os
import tempfile
from pathlib import Path

import pytest

os.environ.setdefault("SUITE_AUTH_ENABLED", "0")
os.environ.setdefault("MUSIC_APP_DATA_DIR", tempfile.mkdtemp(prefix="i84_"))

import backing_source_navigation as nav
import karaoke_mode as km
from backing_context import build_custom_progression_context, get_backing_context, set_backing_context
from composition_document import new_composition_document
from composition_session_state import COMPOSER_LIBRARY_KEY
from composition_songs_bridge import find_composition_document
from custom_progression_lab import ensure_original_structure
from music_theory import transpose_sections_dict
from songs import music_source as ms

try:
    from test_karaoke_composition_playback import RIVER_CHORDS, _flat, _singing_river
except ImportError:
    from tests.test_karaoke_composition_playback import RIVER_CHORDS, _flat, _singing_river

APP = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
BLUES = ensure_original_structure({
    "id": "blues-fm", "name": "Blues in F minor", "original_key_center": "Fm", "bpm": 100,
    "sections": {"Verse": [{"chord": c, "bars": 1} for c in ["Fm6", "Db7", "C7", "Fm7", "Bb7"]]},
})


def _session(*, drop_document=False):
    """Blues in F minor is the active Custom song; the Composition River Comp is Now Singing."""
    ss, doc, pick = _singing_river()
    ss.update({"cpl_active_progression": copy.deepcopy(BLUES), "active_music_source": "custom_progression",
               "active_catalog_pick_key": "custom::blues-fm", "explicit_music_source_choice": ms.SOURCE_CUSTOM})
    assert ms.custom_progression_is_active(ss) and km.current_session_pick_key(ss) == pick
    if drop_document:
        for k in (COMPOSER_LIBRARY_KEY, "composer_active_document", "composition_workspace_state",
                  "_studio_page_snapshots"):
            ss.pop(k, None)
    return ss, doc, pick


def _bundle(ss, *, key, pick, composition=None, custom=None):
    return ms.build_active_chart_bundle(
        ss, catalog_genre="Pop", catalog_song="x", catalog_song_data={}, level="Advanced", display_key=key,
        cpl_active_key="cpl_active_progression", sections_for_level=lambda s, _l: s.get("sections") or {},
        transpose_sections=lambda s, k: transpose_sections_dict(s.get("sections") or {}, str(s.get("key")), k),
        karaoke_composition=composition, karaoke_custom=custom, karaoke_entry_pick=pick)


# ---- the chart the take is built from ------------------------------------------------------------------------------

@pytest.mark.parametrize("key", ["D", "F", "C"])
def test_a_composition_entry_sings_its_own_chords_while_a_custom_song_is_active(key):
    ss, _doc, pick = _session()
    b = _bundle(ss, key=key, pick=pick, composition=find_composition_document(ss, pick))
    assert b["song"] == "River Comp"
    expected = _flat(transpose_sections_dict({"v": list(RIVER_CHORDS[:4])}, "D", key))
    assert _flat(b["sections"])[:4] == expected


@pytest.mark.parametrize("key", ["F", "C"])
def test_a_missing_composition_is_refused_never_replaced_by_the_active_custom_song(key):
    ss, _doc, pick = _session(drop_document=True)
    assert find_composition_document(ss, pick) is None
    before = copy.deepcopy(ss["cpl_active_progression"])
    with pytest.raises(ms.KaraokeEntrySongMissingError):
        _bundle(ss, key=key, pick=pick)
    assert ss["cpl_active_progression"] == before


def test_a_missing_custom_entry_is_refused_too():
    ss, _doc, _pick = _session()
    with pytest.raises(ms.KaraokeEntrySongMissingError):
        _bundle(ss, key="C", pick="custom::gone")


def test_a_custom_entry_sings_its_own_chart_not_the_active_one():
    ss, _doc, _pick = _session()
    other = ensure_original_structure({"id": "song-b", "name": "Song B", "original_key_center": "Em", "bpm": 140,
                                       "sections": {"Verse": [{"chord": c, "bars": 1} for c in ["Em", "Bm"]]}})
    b = _bundle(ss, key="Em", pick="custom::song-b", custom=other)
    assert b["song"] == "Song B" and ss["cpl_active_progression"]["id"] == "blues-fm"


def test_outside_a_set_the_active_custom_song_is_charted_as_before():
    ss, _doc, _pick = _session()
    assert _bundle(ss, key="Fm", pick="")["song"] == "Blues in F minor"


def test_the_app_entry_point_passes_the_entry_on():
    ss, _doc, pick = _session(drop_document=True)
    with pytest.raises(ms.KaraokeEntrySongMissingError):
        ms.build_active_chart_bundle_for_app(
            ss, catalog_genre="Pop", catalog_song="x", catalog_song_data={}, level="Advanced", display_key="F",
            cpl_active_key="cpl_active_progression", sections_for_level=lambda s, _l: {},
            transpose_sections=lambda s, k: {}, karaoke_entry_pick=pick)


# ---- retrieval -----------------------------------------------------------------------------------------------------

def _only_in_saved_workspace(ss, doc):
    ss[COMPOSER_LIBRARY_KEY] = {"other": new_composition_document(title="Other")}
    ss.pop("composer_active_document", None)
    ss["composition_workspace_state"] = {"library": {doc["id"]: copy.deepcopy(doc)}, "library_initialized": True}


def test_a_song_only_in_the_saved_workspace_library_is_found_without_changing_anything():
    ss, doc, pick = _session()
    _only_in_saved_workspace(ss, doc)
    before = copy.deepcopy(ss[COMPOSER_LIBRARY_KEY])
    found = find_composition_document(ss, pick)
    assert found and found["id"] == doc["id"]
    assert ss[COMPOSER_LIBRARY_KEY] == before
    assert _bundle(ss, key="F", pick=pick, composition=found)["song"] == "River Comp"


@pytest.mark.parametrize("where", ["session", "workspace"])
def test_a_deleted_song_never_comes_back(where):
    ss, doc, pick = _session()
    _only_in_saved_workspace(ss, doc)
    if where == "session":
        ss["composer_deleted_document_ids"] = [doc["id"]]
    else:
        ss["composition_workspace_state"]["deleted_document_ids"] = [doc["id"]]
    assert find_composition_document(ss, pick) is None


def test_a_library_row_stored_under_another_key_is_found_by_its_id():
    ss, doc, pick = _session()
    ss.pop("composer_active_document", None)
    ss[COMPOSER_LIBRARY_KEY] = {"River Comp": copy.deepcopy(doc)}
    assert find_composition_document(ss, pick)["id"] == doc["id"]


def test_the_app_reports_the_missing_song_before_any_recovery_into_another_one():
    refuse = APP.index("except KaraokeEntrySongMissingError:")
    recover = APP.index("except (MissingOriginalSongKeyError, ChartSongNotReadyError) as _chart_bundle_exc:")
    block = APP[refuse:recover]
    assert "karaoke_entry_pick=_kr_entry_pick" in APP and "    _kr_entry_pick,\n    json.dumps(" in APP
    assert "nothing is played for it" in block and 'reason="karaoke_entry_song_missing"' in block
    assert block.index("can_finalize_music_restore(") < block.index("st.error(")
    assert "run_chart_bundle_automatic_recovery" not in block


# ---- the card and the chords shown ---------------------------------------------------------------------------------

def test_the_entrys_own_context_owns_the_card_while_a_custom_song_is_active():
    ss, _doc, pick = _session()
    ctx = nav.bind_karaoke_singing_composition_backing(ss)
    assert ctx is not None and ctx.source == "composition_song"
    assert nav.karaoke_composition_owns_card(ss, get_backing_context(ss)) is True
    flat = [str(getattr(c, "chord", c.get("chord") if isinstance(c, dict) else c)) for c in ctx.progression]
    assert "Fm6" not in flat and "Db7" not in flat
    assert str(ctx.bound_pick_key) == pick


def test_a_custom_context_never_counts_as_the_composition_entrys():
    ss, _doc, _pick = _session()
    set_backing_context(ss, build_custom_progression_context(ss))
    assert nav.karaoke_composition_owns_card(ss, get_backing_context(ss)) is False


def test_outside_a_set_or_for_another_entry_nothing_changes():
    ss, _doc, _pick = _session()
    ctx = nav.bind_karaoke_singing_composition_backing(ss)
    other = copy.deepcopy(ctx)
    other.bound_pick_key = other.active_song_id = "composition::another"
    assert nav.karaoke_composition_owns_card(ss, other) is False
    ss["instrument"] = "Guitar"
    assert nav.karaoke_composition_owns_card(ss, ctx) is False


def test_the_card_skips_custom_only_for_the_entrys_own_context_and_creative_stays_first():
    custom = APP.index('_backing_card_kind = "custom"')
    start = APP.rindex("_backing_ctx_for_card = get_backing_context(st.session_state)", 0, custom)
    region = APP[start:custom]
    assert "and not _kr_comp_backing" in region
    assert region.index("if _creative_backing_ctx is not None:") < region.index("and not _kr_comp_backing")
    assert "bind_karaoke" not in region  # no late bind: card inputs are already resolved by then


# ---- a Composition entry without chords (QA 2026-11-26) --------------------------------------------------------------

def test_a_chordless_composition_entry_charts_nothing_never_the_global_composition():
    """Browser QA: Jazz tune (no chords) as Now Singing showed "My Composition" C Am F G - another song's chords."""
    from backing_context import sections_dict_from_backing_context
    from composition_document import apply_section_chords, parse_chord_paste
    from composition_session_state import set_active_document

    ss, doc, pick = _session()
    for sec in (doc.get("form") or {}).get("sections", {}).values():
        sec["chords"] = []                                   # Now Singing's own song has no chords at all
    lib = dict(ss.get(COMPOSER_LIBRARY_KEY) or {})
    lib[str(doc["id"])] = copy.deepcopy(doc)
    other = new_composition_document(title="My Composition")  # the globally open Composition, with chords
    other["global"]["original_key_center"] = "C"
    apply_section_chords(other, other["form"]["section_order"][0], parse_chord_paste("C Am F G"))
    lib[str(other["id"])] = copy.deepcopy(other)
    ss[COMPOSER_LIBRARY_KEY] = lib
    set_active_document(ss, copy.deepcopy(other))
    ss["instrument"] = "Voice"
    ctx = nav.bind_karaoke_singing_composition_backing(ss)
    assert ctx is not None and ctx.source == "composition_song" and ctx.bound_pick_key == pick
    secs = sections_dict_from_backing_context(ss, ctx)
    assert [c for row in secs.values() for c in row] == [], secs
