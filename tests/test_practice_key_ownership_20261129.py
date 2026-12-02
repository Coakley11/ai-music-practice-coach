"""A Catalog song's concert Practice Key belongs to that song (user, 2026-11-29).

Reported on Music Dev: after Perfect (A flat), Just the Two of Us (Original D flat) opened in A flat; choosing D flat on
Songs did not reach Backing, which kept A flat; Perfect itself (Original A flat) showed B flat with Guitar selected.

The live key (display_key / concert_key) is global, so on a song change it can still hold the previous song's key.
Render-time readers "healed" the song's saved key from it: the Catalog reconcile ranked the live key above the
song's own saved key, set_practice_concert_key let an automatic write replace a saved key equal to the Original
(the musician's own D flat), a restore took the previous song's active-song record, and the Backing control fell back
to the live key and kept an earlier visit's widget value over the saved key. B flat is the Original of Say, the
Catalog's first song and the app's fallback pick.

Now the live key fills or replaces a song's saved key only with evidence that it is that song's: a deliberate commit,
the musician's commit token for this pick, a queued edit, or the live-key owner tag. Instrument transposition is not
touched: these are concert keys.
"""

from __future__ import annotations

import pytest

from songs.practice_key_state import (
    LIVE_KEY_OWNER_KEY,
    note_song_change_live_key,
    automatic_write_copies_foreign_live_key,
    live_key_owned_by,
    mark_practice_key_user_override,
    saved_practice_concert_key,
    set_practice_concert_key,
)


def _pick(title: str) -> str:
    from song_catalog.catalog import format_pick_key, load_song_catalog

    lib = load_song_catalog()
    picker = next((x for x in lib if isinstance(x, dict)), {}) if isinstance(lib, tuple) else lib
    for genre, labels in (picker or {}).items():
        for label in labels:
            if str(label).split(" — ")[0].strip() == title:
                return format_pick_key(genre, label)
    pytest.skip(f"{title} not in the catalog")


@pytest.fixture(scope="module")
def picks():
    return {"perfect": _pick("Perfect"), "jt": _pick("Just the Two of Us"), "say": _pick("Say")}


def _pick_marked(s: dict, pick: str) -> bool:
    from songs.practice_key_state import _pick_marked_as_users_choice

    return _pick_marked_as_users_choice(s, pick)


def _song(pick: str, original: str, *, store=None, live: str = "", page: str = "backing", **extra) -> dict:
    s = {
        "studio_page": page,
        "active_music_source": "catalog_song",
        "active_catalog_pick_key": pick,
        "selected_song": {"pick_key": pick, "key": original},
        "backing_context": {"source": "regular_song", "bound_pick_key": pick, "active_song_id": pick},
        "practice_key_by_source": dict(store or {}),
    }
    if live:
        s.update(display_key=live, concert_key=live)
    s.update(extra)
    return s


# --- the reported failures -------------------------------------------------------------------------------------------


def test_just_the_two_of_us_does_not_inherit_perfects_a_flat(picks):
    """T1: the Catalog reconcile used to return and save the previous song's live A flat."""
    from music_workflow_song_practice import reconcile_catalog_practice_key_owner

    s = _song(picks["jt"], "Db", live="Ab")
    note_song_change_live_key(s, picks["perfect"], picks["jt"])  # Perfect -> Just the Two of Us
    got = reconcile_catalog_practice_key_owner(s)
    assert got == "Db"
    assert saved_practice_concert_key(s, picks["jt"]) in ("", "Db")


def test_a_chosen_d_flat_is_not_replaced_by_the_live_a_flat(picks):
    """T2: D flat (= the Original) chosen on Songs; an automatic write of the live A flat used to replace it."""
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="Ab")
    mark_practice_key_user_override(s, picks["jt"])
    set_practice_concert_key(s, "Ab", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "Db"


def test_a_chosen_d_flat_is_not_replaced_right_after_the_song_change_either(picks):
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="Ab")
    mark_practice_key_user_override(s, picks["jt"])
    note_song_change_live_key(s, picks["perfect"], picks["jt"])
    set_practice_concert_key(s, "Ab", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "Db"


def test_the_pending_overlay_reader_does_not_save_a_foreign_live_key(picks):
    from music_workflow_pending_song_practice_key_edit import overlay_destination_practice_key

    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="Ab")
    mark_practice_key_user_override(s, picks["jt"])
    note_song_change_live_key(s, picks["perfect"], picks["jt"])
    overlay_destination_practice_key(s)
    assert saved_practice_concert_key(s, picks["jt"]) == "Db"


def test_perfect_does_not_take_says_b_flat(picks):
    """Perfect with Guitar showed B flat: Say (the fallback song, Original B flat) left it in the live key."""
    from music_workflow_song_practice import reconcile_catalog_practice_key_owner

    s = _song(picks["perfect"], "Ab", live="Bb", instrument="Guitar")
    note_song_change_live_key(s, picks["say"], picks["perfect"])  # the fallback Say -> Perfect
    assert reconcile_catalog_practice_key_owner(s) == "Ab"
    assert saved_practice_concert_key(s, picks["perfect"]) in ("", "Ab")


def test_backing_reads_the_songs_original_not_a_foreign_live_key(picks):
    from backing_practice_key_control import OWNER_CATALOG, canonical_concert_key_for_owner

    s = _song(picks["jt"], "Db", live="Ab")
    note_song_change_live_key(s, picks["perfect"], picks["jt"])
    assert canonical_concert_key_for_owner(s, OWNER_CATALOG) == "Db"


def test_backing_seeds_the_saved_key_over_an_earlier_visits_widget_value(picks):
    """Example A, second half: D flat chosen on Songs; Backing kept the A flat its shared widget still held."""
    from backing_practice_key_control import (
        CATALOG_BACKING_PK_WIDGET_PICK_KEY,
        seed_backing_practice_key_widget,
    )

    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="Db")
    s["display_key_catalog_backing"] = "Ab"
    s[CATALOG_BACKING_PK_WIDGET_PICK_KEY] = picks["jt"]
    mark_practice_key_user_override(s, picks["jt"])
    assert seed_backing_practice_key_widget(s) == "Db"
    assert s["display_key"] == "Db"


def test_a_restore_takes_only_the_restored_songs_own_key(picks):
    from songs.key_state import resolve_restore_display_key

    s = _song(picks["perfect"], "Ab", store={picks["say"]: "Bb"}, live="Bb")
    s["active_song_state"] = {"pick_key": picks["say"], "display_key": "Bb"}
    s["_pending_display_key"] = "Bb"
    assert resolve_restore_display_key(s, pick_key=picks["perfect"]) == ""  # nothing of Perfect's: its Original applies
    s["practice_key_by_source"][picks["perfect"]] = "Eb"
    assert resolve_restore_display_key(s, pick_key=picks["perfect"]) == "Eb"  # rule B: its own last key


# --- deliberate choices still save -----------------------------------------------------------------------------------


def test_a_deliberate_commit_always_saves(picks):
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="Ab")
    set_practice_concert_key(s, "Ab", pick_key=picks["jt"], commit_catalog_practice_key=True)
    assert saved_practice_concert_key(s, picks["jt"]) == "Ab"


def test_the_musicians_commit_for_this_song_owns_the_live_key(picks):
    s = _song(picks["jt"], "Db", live="Eb", _pk_user_commit_token="Eb", _pk_user_commit_pick=picks["jt"])
    assert live_key_owned_by(s, picks["jt"], "Eb")
    set_practice_concert_key(s, "Eb", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "Eb"


def test_a_commit_for_the_previous_song_does_not_own_this_songs_key(picks):
    s = _song(picks["jt"], "Db", live="Ab", _pk_user_commit_token="Ab", _pk_user_commit_pick=picks["perfect"])
    note_song_change_live_key(s, picks["perfect"], picks["jt"])
    assert not live_key_owned_by(s, picks["jt"], "Ab")
    assert automatic_write_copies_foreign_live_key(s, picks["jt"], "Ab")


def test_the_owner_tag_names_the_song(picks):
    s = _song(picks["jt"], "Db", live="E")
    s[LIVE_KEY_OWNER_KEY] = {"pick": picks["jt"], "key": "E"}
    assert live_key_owned_by(s, picks["jt"], "E")
    assert not live_key_owned_by(s, picks["perfect"], "E")
    s["display_key"] = s["concert_key"] = "F"
    assert not live_key_owned_by(s, picks["jt"], "F")  # the tag is valid only for the value it names


def test_the_musicians_own_live_edit_for_the_active_song_still_saves(picks):
    """Sidebar / Songs-page edits put the musician's key in the live key and the sync saves it: unchanged."""
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="E")
    set_practice_concert_key(s, "E", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "E"


def test_once_the_previous_songs_key_is_claimed_for_this_song_it_saves(picks):
    s = _song(picks["jt"], "Db", live="Ab")
    note_song_change_live_key(s, picks["perfect"], picks["jt"])
    s.update(_pk_user_commit_token="Ab", _pk_user_commit_pick=picks["jt"])  # the musician picks A flat for it
    set_practice_concert_key(s, "Ab", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "Ab"


def test_harmless_writes_pass(picks):
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Ab"}, live="Ab")
    assert not automatic_write_copies_foreign_live_key(s, picks["jt"], "Ab")  # already the saved key
    s2 = _song(picks["jt"], "Db", live="Db")
    assert not automatic_write_copies_foreign_live_key(s2, picks["jt"], "Db")  # its own Original into an empty slot
    s3 = _song(picks["jt"], "Db", live="Ab")
    assert not automatic_write_copies_foreign_live_key(s3, picks["jt"], "E")  # not the live key: other guards judge it


@pytest.mark.parametrize("pick", ["custom::trial", "composition::abc", "creative::entry_style_jam"])
def test_custom_composition_and_jam_identities_keep_their_own_guards(pick):
    s = _song(pick, "C", live="Ab")
    assert not automatic_write_copies_foreign_live_key(s, pick, "Ab")


def test_an_unchosen_original_equal_key_may_still_move_when_the_new_key_is_this_songs(picks):
    """Only a MARKED Original-equal key is protected from automatic moves; the guard above still judges ownership."""
    s = _song(picks["jt"], "Db", store={picks["jt"]: "Db"}, live="E", _pk_user_commit_token="E",
              _pk_user_commit_pick=picks["jt"])
    set_practice_concert_key(s, "E", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "E"


# --- rule A: an explicit selection starts at the Original; rule B: a resume keeps the last key ----------------------


def test_picking_a_song_in_a_selection_screen_starts_at_its_original_over_a_saved_key(picks):
    from songs.practice_key_state import (
        reset_practice_key_to_original_on_source_switch,
        set_song_selection_intent,
        song_selection_intent_for,
    )

    s = _song(picks["perfect"], "Ab", store={picks["perfect"]: "Eb"}, live="Eb")
    mark_practice_key_user_override(s, picks["perfect"])
    set_song_selection_intent(s, picks["perfect"], "catalog")  # also: the same song picked again
    got = reset_practice_key_to_original_on_source_switch(s, pick_key=picks["perfect"], original_key="Ab")
    assert got == "Ab"
    # the earlier choice is forgotten, not replaced by a marked Original (the next deliberate change marks it)
    assert saved_practice_concert_key(s, picks["perfect"]) in ("", "Ab")
    assert not _pick_marked(s, picks["perfect"])
    assert not song_selection_intent_for(s, picks["perfect"])  # one-shot
    assert live_key_owned_by(s, picks["perfect"], "Ab")
    # ... and the musician's next change, even on a path without the commit flag, saves
    s.update(display_key="E", concert_key="E")
    set_practice_concert_key(s, "E", pick_key=picks["perfect"])
    assert saved_practice_concert_key(s, picks["perfect"]) == "E"


def test_resuming_a_song_keeps_its_last_chosen_key(picks):
    """Rule B: Use Last Catalog Song Backing, a handoff, a page change -- no selection intent -> the saved choice."""
    from songs.practice_key_state import reset_practice_key_to_original_on_source_switch

    s = _song(picks["perfect"], "Ab", store={picks["perfect"]: "Eb"}, live="Bb")
    mark_practice_key_user_override(s, picks["perfect"])
    assert reset_practice_key_to_original_on_source_switch(s, pick_key=picks["perfect"], original_key="Ab") == "Eb"


def test_a_change_after_the_selection_sticks(picks):
    from songs.practice_key_state import reset_practice_key_to_original_on_source_switch, set_song_selection_intent

    s = _song(picks["jt"], "Db", live="Ab")
    set_song_selection_intent(s, picks["jt"])
    reset_practice_key_to_original_on_source_switch(s, pick_key=picks["jt"], original_key="Db")
    # the musician then chooses E for it (a deliberate commit), and an automatic write of a stale key follows
    s.update(display_key="E", concert_key="E", _pk_user_commit_token="E", _pk_user_commit_pick=picks["jt"])
    set_practice_concert_key(s, "E", pick_key=picks["jt"], commit_catalog_practice_key=True)
    mark_practice_key_user_override(s, picks["jt"])  # as the Songs card / sidebar commit does (songs/key_state.py)
    s.update(display_key="Ab", concert_key="Ab")
    set_practice_concert_key(s, "Ab", pick_key=picks["jt"])
    assert saved_practice_concert_key(s, picks["jt"]) == "E"
    assert reset_practice_key_to_original_on_source_switch(s, pick_key=picks["jt"], original_key="Db") == "E"


def test_an_intent_for_another_song_does_not_reset_this_one(picks):
    from songs.practice_key_state import reset_practice_key_to_original_on_source_switch, set_song_selection_intent

    s = _song(picks["perfect"], "Ab", store={picks["perfect"]: "Eb"}, live="Eb")
    mark_practice_key_user_override(s, picks["perfect"])
    set_song_selection_intent(s, picks["jt"])
    assert reset_practice_key_to_original_on_source_switch(s, pick_key=picks["perfect"], original_key="Ab") == "Eb"


def test_every_selection_screen_sets_the_intent_and_every_gate_reads_it():
    from pathlib import Path

    root = Path(__file__).resolve().parents[1]
    app = (root / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index("def _apply_catalog_pick(raw_pick: str)")
    assert 'set_song_selection_intent(st.session_state, resolved_pick, "catalog")' in app[i:i + 2500]
    assert "clear_song_selection_intent(st.session_state)" in app[i:i + 6000]
    j = app.index("def _on_global_song_change()")
    assert "set_song_selection_intent(" in app[j:j + 900] and "clear_song_selection_intent(" in app[j:j + 1500]
    ms = (root / "songs" / "music_source.py").read_text(encoding="utf-8")
    assert 'payload["selection"] = True' in ms
    assert 'set_song_selection_intent(session, _applied_pick, "custom")' in ms
    assert "if explicit_pk_override and not _selection_intent:" in ms
    assert "if reason in _reset_reasons and (_pick_identity_changed or _selection_intent):" in ms
    assert ms.count("song_selection_intent_for") >= 3
    cb = (root / "composition_songs_bridge.py").read_text(encoding="utf-8")
    assert 'set_song_selection_intent(session, pick, "composition")' in cb
    st_ = (root / "songs" / "state.py").read_text(encoding="utf-8")
    assert "_selection_intent = bool(not is_restore and _selection_intent_for(st.session_state, pick_key))" in st_


def test_instrument_transposition_stays_separate(picks):
    """Concert A flat for Perfect; a B flat clarinet's written key is B flat. Neither is stored in place of the other."""
    s = _song(picks["perfect"], "Ab", store={picks["perfect"]: "Ab"}, live="Ab", instrument="Clarinet")
    mark_practice_key_user_override(s, picks["perfect"])
    set_practice_concert_key(s, "Bb", pick_key=picks["perfect"])  # an automatic write of a written-key value
    assert saved_practice_concert_key(s, picks["perfect"]) == "Ab"


# --- user decisions 2026-11-29: Songs chips = selection; Karaoke setlist = the song's own key ------------------------


def test_a_recently_selected_chip_on_songs_is_a_selection():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index('key=f"recent_pick_{pk}"')
    block = app[i:i + 900]
    assert 'set_song_selection_intent(st.session_state, pk, "catalog")' in block
    assert "clear_song_selection_intent(st.session_state)" in block


def test_the_genre_auto_pick_is_not_a_selection():
    from pathlib import Path

    app = (Path(__file__).resolve().parents[1] / "streamlit_music_practice_app.py").read_text(encoding="utf-8")
    i = app.index('st.session_state["global_quick_song"] = opts[0]')
    assert "set_song_selection_intent" not in app[i - 600:i + 400]


def test_a_karaoke_entry_for_another_song_does_not_take_the_live_key(picks):
    """Adding Just the Two of Us to a set while Perfect (A flat) is active: its own Original, never A flat."""
    import karaoke_mode as km

    s = _song(picks["perfect"], "Ab", store={picks["perfect"]: "Ab"}, live="Ab")
    assert km._snapshot_practice_key(s, picks["jt"]) == "Db"


def test_a_karaoke_entry_for_the_active_song_takes_its_live_key_but_not_the_previous_songs(picks):
    import karaoke_mode as km

    s = _song(picks["jt"], "Db", live="E")
    assert km._snapshot_practice_key(s, picks["jt"]) == "E"  # the musician's key for the active song
    s2 = _song(picks["jt"], "Db", live="Ab")
    note_song_change_live_key(s2, picks["perfect"], picks["jt"])
    assert km._snapshot_practice_key(s2, picks["jt"]) != "Ab"


def test_a_karaoke_entry_keeps_the_songs_own_saved_key(picks):
    import karaoke_mode as km

    s = _song(picks["perfect"], "Ab", store={picks["jt"]: "F"}, live="Ab")
    assert km._snapshot_practice_key(s, picks["jt"]) == "F"
