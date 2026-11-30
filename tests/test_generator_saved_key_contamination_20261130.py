"""A Catalog song's key is never saved as the Jam Session Generator's (user, 2026-11-30).

Traced (G minor Generator jam, Recorda Me the active Catalog song): when Backing switched its source back to the Catalog
song, reconcile_practice_key_after_active_source_change wrote Recorda Me's Am with pick_key=<Recorda Me>, but
set_practice_concert_key redirected the song pick to the jam's slot (the jam still owned the practice settings at that
moment), so practice_key_by_source['creative::jam_session_generator'] became 'Am'. The song a source switch reconciles
is now the destination of the write (destination_pick); edits made inside a jam still reach the jam's own slot.
"""
import pytest

import songs.practice_key_state as pks
from songs.practice_key_state import PRACTICE_KEY_BY_SOURCE_KEY, set_practice_concert_key

JAM = "creative::jam_session_generator"


def _catalog_pick(title="Recorda Me", genre="Jazz"):
    from song_catalog.catalog import load_song_catalog

    labels = load_song_catalog()[1][genre]
    label = next(k for k in labels if k.startswith(title))
    return f"{genre}\x1f{label}"


@pytest.fixture
def jam_owns(monkeypatch):
    monkeypatch.setattr(pks, "creative_jam_owns_practice_settings", lambda s: True)
    monkeypatch.setattr(pks, "resolve_creative_settings_pick", lambda s: JAM)
    return JAM


def _store(s):
    return dict(s.get(PRACTICE_KEY_BY_SOURCE_KEY) or {})


def test_a_song_named_as_the_destination_keeps_its_key_out_of_the_jams_slot(jam_owns):
    pick = _catalog_pick()
    s = {PRACTICE_KEY_BY_SOURCE_KEY: {JAM: "Gm"}}
    set_practice_concert_key(s, "Am", pick_key=pick, destination_pick=True)
    st = _store(s)
    assert st[JAM] == "Gm"  # the jam keeps its own key
    assert "Am" in [v for k, v in st.items() if not k.startswith("creative::")]  # the song has its key


def test_an_edit_inside_the_jam_still_reaches_the_jams_own_slot(jam_owns):
    # Unchanged behaviour: while the jam owns the settings, an ordinary write (no destination) is the jam's.
    s = {PRACTICE_KEY_BY_SOURCE_KEY: {JAM: "Gm"}}
    set_practice_concert_key(s, "F#m", pick_key=_catalog_pick())
    assert _store(s)[JAM] == "F#m"


def test_the_source_switch_reconcile_never_writes_the_song_key_into_the_jam(jam_owns):
    from music_workflow_song_practice import reconcile_practice_key_after_active_source_change

    pick = _catalog_pick()
    s = {PRACTICE_KEY_BY_SOURCE_KEY: {JAM: "Gm"}, "active_catalog_pick_key": pick,
         "selected_song": {"title": "Recorda Me", "key": "Am"}, "display_key": "Gm", "concert_key": "Gm"}
    reconcile_practice_key_after_active_source_change(s, pick_key=pick, original_key="Am", previous_pick_key=JAM,
                                                      source="pre_hydrate_source_commit", force_source_change=True)
    assert _store(s).get(JAM) == "Gm"


def test_destination_pick_is_ignored_for_a_creative_pick(jam_owns):
    # A creative:: pick is the jam's own namespace: destination_pick changes nothing for it.
    s = {PRACTICE_KEY_BY_SOURCE_KEY: {JAM: "Gm"}}
    set_practice_concert_key(s, "Cm", pick_key=JAM, destination_pick=True)
    assert _store(s)[JAM] == "Cm"
