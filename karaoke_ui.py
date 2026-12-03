"""UI helpers for Vocal Performance / Karaoke Mode.

This module renders the user-facing parts of karaoke mode while keeping
the underlying state machine in :mod:`karaoke_mode`. The rendering
helpers accept ``ALL_SONG_RECORDS`` as a parameter (rather than importing
the catalog directly) so this module stays decoupled from the main app
and is safe to import from any page.

Layering:

* :mod:`karaoke_mode`  - pure state + queue logic, no Streamlit imports.
* :mod:`karaoke_ui`    - Streamlit-aware rendering helpers (this module).
* ``streamlit_music_practice_app.py`` calls into both.
"""

from __future__ import annotations

import html
from collections.abc import Mapping, Sequence
from typing import Any, Callable, Iterable

from music_feature_icons import FEATURE_ICONS, action_label, feature_label
from songs.music_source import SOURCE_CATALOG, SOURCE_COMPOSITION, SOURCE_CUSTOM

import karaoke_mode as km
from backing_transport_intent import begin_playback, continue_playback, stop_playback

# One durable-save path for every setlist mutation. The generic end-of-run
# autosave is not enough: buttons rerun before it, and startup save suppression
# treated setlist-only edits as "unchanged".
KARAOKE_SETLIST_SAVE_REASON = "karaoke_setlist_edit"


def persist_karaoke_setlist(st: Any, *, deliberate: bool = True) -> bool:
    """Durably save the Karaoke setlist right after a user mutation, and say where it landed.

    ``deliberate`` stamps the setlist as the singer's latest choice first, which is what lets it
    replace an older stored copy and stops anything that is not a deliberate edit from replacing
    it (karaoke_setlist_durability). Returns True only when the save is confirmed where it has to
    be: in the cloud when cloud storage is on, on this server when it is not.
    """
    ss = st.session_state
    try:
        from karaoke_setlist_durability import record_save_status, stamp_deliberate_edit

        if deliberate:
            stamp_deliberate_edit(ss)
    except ImportError:
        record_save_status = None  # type: ignore[assignment]
    ok = False
    try:
        from music_persistent_state import force_save_music_state

        ok = bool(force_save_music_state(st, reason=KARAOKE_SETLIST_SAVE_REASON))
    except Exception:
        ok = False
    try:
        from suite_storage_config import cloud_storage_enabled

        cloud_on = bool(cloud_storage_enabled())
    except Exception:
        cloud_on = False
    cloud_ok = bool(ss.get("_suite_persist_last_save_cloud"))
    if record_save_status is not None:
        try:
            record_save_status(
                ss,
                ok=ok,
                cloud_enabled=cloud_on,
                cloud_ok=cloud_ok,
                reason=str(ss.get("_music_force_save_blocked_reason") or ss.get("_music_last_cloud_write_error") or ""),
            )
        except Exception:
            pass
    confirmed = bool(ok and (cloud_ok or not cloud_on))
    if confirmed:
        # The stored setlist is now this one: the next edit starts from it.
        try:
            from karaoke_setlist_durability import META_KEY, QUEUE_KEY, note_synced

            meta = ss.get(META_KEY)
            if isinstance(meta, dict):
                meta = dict(meta)
                meta.pop("unsynced", None)
                ss[META_KEY] = meta
            note_synced(ss, (ss.get(QUEUE_KEY), ss.get(META_KEY)))
        except ImportError:
            pass
    return confirmed


CLEAR_CONFIRM_KEY = "_karaoke_clear_setlist_confirm_pending"
KARAOKE_POSITION_SAVE_REASON = "karaoke_set_position"


def persist_karaoke_set_position(st: Any) -> bool:
    """Save where the set is (Now Singing, index, active, plays left) right after it changes.

    User contract 2026-12-02: a reload without End Set keeps the selected song. Start / Next /
    Previous / natural advance / Stop / End Set wrote the position only through the passive autosave,
    which strict egress skips and the duplicate planner skipped (the position was not fingerprinted),
    so a reload restored song 1. Best effort: never raises, returns whether the save went through.
    """
    try:
        from music_persistent_state import force_save_music_state

        return bool(force_save_music_state(st, reason=KARAOKE_POSITION_SAVE_REASON))
    except Exception:
        return False


def render_setlist_save_status(st: Any) -> None:
    """The truth about the last setlist save, with a retry when it did not reach its storage."""
    try:
        from karaoke_setlist_durability import SAVE_STATUS_KEY, save_status_message
    except ImportError:
        return
    level, text = save_status_message(st.session_state.get(SAVE_STATUS_KEY))
    if not text:
        return
    with st.container(key="karaoke_setlist_save_status"):
        if level == "success":
            st.caption(f"✓ {text}")
        elif level == "info":
            st.caption(text)
        else:
            st.error(text)
            stale = str((st.session_state.get(SAVE_STATUS_KEY) or {}).get("reason") or "") == "stale_revision_conflict"
            if not stale and st.button("Retry saving setlist", key="karaoke_setlist_save_retry"):
                persist_karaoke_setlist(st, deliberate=False)
                st.rerun()

__all__ = (
    "render_karaoke_setlist_panel",
    "render_add_to_queue_button",
    "render_karaoke_status_pill",
    "render_karaoke_skip_controls",
    "render_karaoke_now_singing_banner",
    "render_karaoke_queue_preview",
    "render_karaoke_missing_lyrics_cta",
    "render_karaoke_setlist_missing_lyrics_cta",
    "render_karaoke_transition_card",
    "lookup_pick_key_label",
    "build_karaoke_audio_bridge_script",
    "build_karaoke_countdown_script",
    "KARAOKE_SKIP_BUTTON_TEXT",
)


# Stable label text the JS audio-ended bridge searches for in the parent
# DOM. Keep this constant so the bridge and the button stay in sync.
KARAOKE_SKIP_BUTTON_TEXT = "Skip to next song"


# ---------------------------------------------------------------------------
# Pick-key -> "Title — Artist" resolver
# ---------------------------------------------------------------------------


def lookup_pick_key_label(
    pick_key: str,
    *,
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None],
    all_records: Iterable[dict],
    session_state: Mapping[str, Any] | None = None,
) -> tuple[str, str]:
    """Resolve a pick_key to ``(title, artist)``.

    Falls back to ``parse_pick_key``-style label parsing if the catalog
    lookup fails (e.g. catalog reload after queue was saved).
    """
    rec = record_for_pick_key(all_records, pick_key) if pick_key else None
    if rec:
        return (str(rec.get("title", "") or ""), str(rec.get("artist", "") or ""))
    if pick_key.startswith("custom::") and session_state is not None:
        from songs.music_source import (
            custom_display_artist_for_pick_key,
            custom_display_title_for_pick_key,
        )

        return (
            custom_display_title_for_pick_key(session_state, pick_key),
            custom_display_artist_for_pick_key(session_state, pick_key),
        )
    if pick_key.startswith("composition::") and session_state is not None:
        from composition_songs_bridge import (
            composition_display_artist_for_pick_key,
            composition_display_title_for_pick_key,
        )

        return (
            composition_display_title_for_pick_key(session_state, pick_key),
            composition_display_artist_for_pick_key(session_state, pick_key),
        )
    # Best-effort fallback: pick_key is "genre\x1ftitle — artist"
    label = pick_key.split("\x1f", 1)[-1] if "\x1f" in pick_key else pick_key
    if label.startswith("custom::"):
        label = label.removeprefix("custom::").replace("_", " ")
    if label.startswith("composition::"):
        label = "Composition song"
    if " — " in label:
        title, artist = label.split(" — ", 1)
        return (title.strip(), artist.strip())
    return (label, "")


# ---------------------------------------------------------------------------
# "Add to Karaoke Queue" button (used inside the active-song card actions)
# ---------------------------------------------------------------------------


def render_add_to_queue_button(
    st: Any,
    *,
    pick_key: str,
    title: str = "",
    artist: str = "",
    key_suffix: str = "active",
    use_container_width: bool = True,
) -> bool:
    """Render an "Add to Karaoke Queue" button. Returns ``True`` if clicked.

    Karaoke UI is voice-only. Duplicate songs are allowed — each add creates
    a new setlist entry that snapshots the current Practice Key.
    """
    if not km.is_voice_mode(st.session_state):
        return False
    copies = km.count_pick_key_in_queue(st.session_state, pick_key)
    if copies:
        label = feature_label("karaoke", f"Add again ({copies} in set)")
    else:
        label = feature_label("karaoke", "Add to Karaoke Set")
    clicked = st.button(
        label,
        key=f"karaoke_add_{key_suffix}",
        use_container_width=use_container_width,
        type="primary",
        help=(
            "Add another copy of this song. The current sidebar Practice Key "
            "is saved with this setlist entry."
            if copies
            else f"Queue '{title}' for your karaoke setlist. "
            "The current Practice Key is saved with this entry."
        ),
    )
    if clicked:
        display_title = str(title or "").strip()
        display_artist = str(artist or "").strip()
        if pick_key.startswith("custom::"):
            from songs.music_source import (
                custom_display_artist_for_pick_key,
                custom_display_title_for_pick_key,
            )

            display_title = custom_display_title_for_pick_key(
                st.session_state,
                pick_key,
                fallback_title=display_title,
            )
            display_artist = custom_display_artist_for_pick_key(
                st.session_state,
                pick_key,
                fallback_artist=display_artist,
            )
        elif pick_key.startswith("composition::"):
            from composition_songs_bridge import (
                composition_display_artist_for_pick_key,
                composition_display_title_for_pick_key,
            )

            display_title = composition_display_title_for_pick_key(
                st.session_state,
                pick_key,
                fallback_title=display_title,
            )
            display_artist = composition_display_artist_for_pick_key(
                st.session_state,
                pick_key,
                fallback_artist=display_artist,
            )
        entry = km.add_to_queue(
            st.session_state,
            pick_key,
            title=display_title,
            artist=display_artist,
        )
        if entry:
            st.session_state[km.KARAOKE_EDITING_PICK_KEY] = pick_key
            st.session_state[km.KARAOKE_EDITING_ENTRY_ID_KEY] = str(entry.get("entry_id") or "")
            persist_karaoke_setlist(st)
        if entry and display_title:
            key_txt = str(entry.get("practice_key") or "?").strip()
            st.toast(
                f"Added '{display_title}' (Practice Key: {key_txt}) to the karaoke setlist.",
                icon=FEATURE_ICONS["karaoke"],
            )
    return bool(clicked)


# ---------------------------------------------------------------------------
# Setlist panel for the Song Selection page
# ---------------------------------------------------------------------------


#: Part 7: the three kinds of material a setlist can hold, each with its own colour class
#: and its own spoken name. Keyed on the entry's stored ``source``, which
#: ``karaoke_mode._infer_source`` derives from the pick key - so it cannot be fooled by a
#: title. Catalog is red here and purple elsewhere: Karaoke's whole stage is purple, so a
#: purple row would read as "this is Karaoke", not "this came from the Catalog".
_SOURCE_ROW_STYLES: dict[str, tuple[str, str]] = {
    SOURCE_CATALOG: ("src-catalog", "Catalog"),
    SOURCE_CUSTOM: ("src-custom", "Custom"),
    SOURCE_COMPOSITION: ("src-composition", "Composition"),
}


def _entry_source_style(entry: Mapping[str, Any] | None) -> tuple[str, str]:
    """``(css class, readable name)`` for a setlist entry's kind of material.

    Reads the entry's stored ``source`` first and falls back to re-deriving it from the pick
    key, so an entry saved before that field existed is still coloured correctly rather than
    silently painted as a Catalog song.
    """
    if not isinstance(entry, Mapping):
        return "", ""
    source = str(entry.get("source") or "").strip()
    if source not in _SOURCE_ROW_STYLES:
        # Re-derive from the pick key, but only when there IS one. _infer_source answers
        # "catalog_song" for an empty string, and an entry with neither a source nor an
        # identity is not a Catalog song - it is an entry we know nothing about, and saying
        # "Catalog" about it would be a guess dressed as a fact.
        pick = str(entry.get("pick_key") or "").strip()
        if not pick:
            return "", ""
        try:
            source = str(km._infer_source(pick) or "")
        except Exception:
            source = ""
    return _SOURCE_ROW_STYLES.get(source, ("", ""))


def render_karaoke_setlist_panel(
    st: Any,
    *,
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None],
    all_records: Iterable[dict],
    navigate_to_backing: Callable[[], None] | None = None,
    on_pick_song: Callable[[str], None] | None = None,
    on_activate_entry: Callable[[dict], None] | None = None,
) -> None:
    """Render the Performance Setlist UI on the Song Selection page.

    ``on_activate_entry`` is the app's single Karaoke selection path: a row
    click makes that entry the global active song at its own Practice Key.

    Lets the user reorder / remove queued songs and start the karaoke
    session. ``navigate_to_backing`` is called when the user clicks
    "Start Karaoke Set" so the parent page can route to Backing Track.

    ``on_pick_song`` is invoked with the row's ``pick_key`` when the
    user clicks a song title in the setlist. This makes the clicked
    song the **active editing/viewing song** (lyrics editor, song
    card, backing defaults, karaoke preview all switch to it) without
    touching the queue order or any active karaoke session position -
    the user can prep multiple songs without re-arranging the set.
    Callers should typically wire this to ``apply_pick_key`` from
    ``songs.state`` so the rest of the app (Practice, Backing Track,
    Lyrics editor) follows along.

    Voice-only: when the active instrument is anything other than
    Voice / Vocals / Singer, the panel hides itself so instrumentalists
    don't see a karaoke setlist on their Song Selection page.
    """
    if not km.is_voice_mode(st.session_state):
        return
    queue = km.get_queue(st.session_state)
    pos, total = km.session_position(st.session_state)
    title = km.voice_wording("queue_section_title", voice=True)

    # Wrap the entire setlist in a keyed container so the karaoke-
    # themed CSS (deep purple background, magenta accents, neon-pink
    # active highlight) can scope to ``.st-key-karaoke_stage ...``.
    # Without this scope the dark vocal-stage styling would bleed onto
    # the regular musician buttons elsewhere on the page.
    stage = st.container(key="karaoke_stage")
    with stage:
        st.markdown(
            f'<div class="ui-karaoke-setlist">'
            f'<p class="ui-karaoke-setlist-kicker">'
            f'<span class="ui-karaoke-setlist-dot" aria-hidden="true"></span>'
            f"Vocal Performance"
            f"</p>"
            f'<p class="ui-karaoke-setlist-title">{html.escape(feature_label("karaoke", title))}'
            + (
                f' <small class="ui-karaoke-setlist-count">'
                f"({total} queued)"
                "</small>"
                if total
                else ""
            )
            + "</p></div>",
            unsafe_allow_html=True,
        )

        if not queue:
            st.markdown(
                '<p class="ui-karaoke-setlist-empty">'
                + html.escape(km.voice_wording("queue_empty_caption", voice=True))
                + "</p>",
                unsafe_allow_html=True,
            )
            return

        # Plain st.caption() here rendered in the stage's light-on-dark
        # caption color (meant for captions sitting on the dark purple
        # card above), but these two lines land on the page's normal
        # white background below that card - nearly invisible. Use a
        # dedicated class so only these two get a dark, readable color,
        # without touching the broad .st-key-karaoke_stage caption rule
        # that other captions on the dark card still rely on.
        st.markdown(
            '<p class="ui-karaoke-setlist-help">'
            "<strong>Practice Key:</strong> Use the Practice Key control in the left sidebar "
            "before adding a song. The current Practice Key is saved with that Karaoke entry."
            "</p>",
            unsafe_allow_html=True,
        )
        st.markdown(
            '<p class="ui-karaoke-setlist-help">'
            "Click a song to make it the active editing/viewing song "
            "(lyrics, song card, backing defaults switch to it). "
            "Queue order and karaoke state stay untouched."
            "</p>",
            unsafe_allow_html=True,
        )

        # The "active editing/viewing" song = the master selection. We
        # surface a visual indicator next to whichever queue row matches
        # so the user always knows which row their edits will land on.
        session_active_id = km.now_singing_entry_id(st.session_state)
        session_active_pk = km.now_singing_pick_key(st.session_state)
        selected_pk = ""
        try:
            selected_pk = str(
                (st.session_state.get("selected_song") or {}).get("pick_key") or ""
            )
        except Exception:
            selected_pk = ""
        editing_entry_id = str(
            st.session_state.get(km.KARAOKE_EDITING_ENTRY_ID_KEY) or ""
        )
        # Now editing = the global active song at the global Practice Key
        # (song pick + tonic/mode). Identical duplicates match together; the
        # same song in another key does not.
        now_editing_ids = km.now_editing_entry_ids(st.session_state)

        for idx, entry in enumerate(queue):
            pick_key = str(entry.get("pick_key") or "")
            entry_id = str(entry.get("entry_id") or f"idx{idx}")
            t, a = lookup_pick_key_label(
                pick_key,
                record_for_pick_key=record_for_pick_key,
                all_records=all_records,
                session_state=st.session_state,
            )
            if entry.get("title"):
                t = str(entry.get("title") or t)
            if entry.get("artist"):
                a = str(entry.get("artist") or a)
            practice_key = str(entry.get("practice_key") or "").strip() or "?"
            try:
                play_count = max(1, int(entry.get("play_count") or 1))
            except (TypeError, ValueError):
                play_count = 1
            if on_activate_entry is not None:
                # Independent markers: Now Editing = the global song at the global
                # Practice Key; Now Singing = the set's current entry.
                is_editing = entry_id in now_editing_ids
                is_now_singing = bool(session_active_id and entry_id == session_active_id)
            else:
                is_now_singing = bool(session_active_id and entry_id == session_active_id)
                if editing_entry_id:
                    is_editing = entry_id == editing_entry_id
                else:
                    is_editing = bool(selected_pk and pick_key == selected_pk)

            if is_now_singing and is_editing:
                marker_text = "Now Singing · Now editing"
                marker_cls = "marker-singing"
                wrap_state = "is-singing"
            elif is_now_singing:
                marker_text = "Now Singing"
                marker_cls = "marker-singing"
                wrap_state = "is-singing"
            elif is_editing:
                marker_text = "Now editing"
                marker_cls = "marker-editing"
                wrap_state = "is-editing"
            else:
                marker_text = ""
                marker_cls = ""
                wrap_state = "is-idle"

            # Part 7: which of the three kinds of material this entry is, taken from the
            # entry's own stored metadata and never from its title - a Catalog song called
            # "A Minor Progression" would otherwise be painted as a Custom one. Catalog is
            # red *inside Karaoke* because Karaoke's own theme is the purple that Catalog
            # wears elsewhere, so purple here would say "Karaoke", not "Catalog".
            source_cls, source_name = _entry_source_style(entry)
            # The name is rendered as well as the colour, so the distinction does not depend
            # on seeing colour at all.
            source_html = (
                f'<span class="ui-karaoke-row-source {source_cls}">'
                f"{html.escape(source_name)}"
                "</span>"
                if source_name
                else ""
            )
            marker_html = source_html + (
                f'<span class="ui-karaoke-row-marker {marker_cls} {source_cls}">'
                f"{html.escape(marker_text)}"
                "</span>"
                if marker_text
                else ""
            )

            # Keyed row container: phone CSS (app_ui) keeps the song on its own
            # line and the count stepper + move/remove buttons on one compact row
            # instead of Streamlit stacking every column full-width.
            with st.container(key=f"karaoke_setlist_row_{idx}"):
                c_pick, c_plays, c_up, c_dn, c_rm = st.columns([6.5, 1.5, 1, 1, 1])
                with c_pick:
                    st.markdown(
                        f'<div class="ui-karaoke-pick-wrap {wrap_state} {source_cls}" '
                        f'data-row="{idx}" data-source="{html.escape(source_name.lower())}">'
                        f"{marker_html}</div>",
                        unsafe_allow_html=True,
                    )
                    # Primary row label includes the entry's saved Practice Key so
                    # duplicate titles (same song, different keys) are distinguishable
                    # while managing / reordering / removing.
                    pick_label = f"{idx + 1:>2}.  {km.entry_display_line(entry, title_override=t)}"
                    if st.button(
                        pick_label,
                        key=f"karaoke_pick_{idx}_{entry_id}",
                        use_container_width=True,
                        type="primary" if is_editing else "secondary",
                        help=(
                            f"Saved Practice Key: {practice_key}. "
                            "Make this the active editing/viewing song "
                            "(lyrics, song card, backing defaults switch to it). "
                            "Queue position stays unchanged."
                        ),
                        disabled=on_pick_song is None and on_activate_entry is None,
                    ):
                        if on_activate_entry is not None:
                            if not is_editing:
                                # Now Editing only: the set position (Now
                                # Singing) does not move.
                                on_activate_entry(entry)
                            st.rerun()
                        elif on_pick_song is not None and not is_editing:
                            try:
                                on_pick_song(pick_key)
                            except Exception:
                                st.session_state["selected_song"] = {
                                    "pick_key": pick_key,
                                    "title": t,
                                    "artist": a,
                                }
                            st.session_state[km.KARAOKE_EDITING_ENTRY_ID_KEY] = entry_id
                            st.session_state[km.KARAOKE_EDITING_PICK_KEY] = pick_key
                            st.session_state["_pending_matching_song_dropdown"] = pick_key
                            km.apply_entry_practice_key(st.session_state, entry)
                            if entry.get("practice_key"):
                                _ek = str(entry["practice_key"]).strip()
                                st.session_state["_pending_display_key"] = _ek
                                st.session_state["practice_concert_key"] = _ek
                            st.rerun()
                with c_plays:
                    new_plays = st.number_input(
                        "×",
                        min_value=1,
                        max_value=8,
                        value=play_count,
                        key=f"karaoke_plays_{idx}_{entry_id}",
                        label_visibility="collapsed",
                        help="How many times to play this entry before advancing",
                    )
                    if int(new_plays) != play_count:
                        km.set_entry_play_count(st.session_state, entry_id, int(new_plays))
                        persist_karaoke_setlist(st)
                        st.rerun()
                with c_up:
                    st.markdown(
                        '<div class="ui-karaoke-ctrl-wrap" data-action="up"></div>',
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        "↑",
                        key=f"karaoke_up_{idx}_{entry_id}",
                        use_container_width=True,
                        disabled=idx == 0,
                        help="Move earlier in the setlist",
                    ):
                        km.move_entry_at(st.session_state, idx, -1)
                        persist_karaoke_setlist(st)
                        st.rerun()
                with c_dn:
                    st.markdown(
                        '<div class="ui-karaoke-ctrl-wrap" data-action="down"></div>',
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        "↓",
                        key=f"karaoke_dn_{idx}_{entry_id}",
                        use_container_width=True,
                        disabled=idx == len(queue) - 1,
                        help="Move later in the setlist",
                    ):
                        km.move_entry_at(st.session_state, idx, +1)
                        persist_karaoke_setlist(st)
                        st.rerun()
                with c_rm:
                    st.markdown(
                        '<div class="ui-karaoke-ctrl-wrap" data-action="remove"></div>',
                        unsafe_allow_html=True,
                    )
                    if st.button(
                        "✕",
                        key=f"karaoke_rm_{idx}_{entry_id}",
                        use_container_width=True,
                        help="Remove this setlist entry",
                    ):
                        km.remove_entry_at(st.session_state, idx)
                        persist_karaoke_setlist(st)
                        st.rerun()

        # Setlist actions
        active = km.is_karaoke_session_active(st.session_state)
        with st.container(key="karaoke_setlist_actions"):
            c_start, c_stop, c_clear, c_auto = st.columns([2, 2, 2, 3])
            with c_start:
                if st.button(
                    action_label("play", km.voice_wording("start_session_button", voice=True)),
                    key="karaoke_start_session",
                    disabled=active or not queue,
                    type="primary",
                    use_container_width=True,
                ):
                    started = km.start_session(st.session_state)
                    if started:
                        _invalidate_stale_backing_for_karaoke_transition(st.session_state)
                        # Starting the set is the performance's Play: the first
                        # song starts by itself and the card offers Stop.
                        begin_playback(st.session_state, reason="karaoke_start")
                        persist_karaoke_set_position(st)
                        if navigate_to_backing is not None:
                            navigate_to_backing()
                    st.rerun()
            with c_stop:
                if st.button(
                    action_label("stop", km.voice_wording("stop_session_button", voice=True)),
                    key="karaoke_stop_session",
                    disabled=not active,
                    use_container_width=True,
                ):
                    end_karaoke_set(st.session_state)
                    persist_karaoke_set_position(st)
                    st.rerun()
            with c_clear:
                # Two steps: Clear Setlist only asks. It sits beside End Karaoke Set, and one
                # mis-tap used to erase the whole setlist durably.
                if st.button(
                    action_label("delete", "Clear Setlist"),
                    key="karaoke_clear_queue",
                    use_container_width=True,
                    disabled=not queue,
                ):
                    st.session_state[CLEAR_CONFIRM_KEY] = True
                    st.rerun()
            with c_auto:
                current_auto = km.auto_advance_enabled(st.session_state)
                new_auto = st.toggle(
                    "Auto-advance between songs",
                    value=current_auto,
                    key="karaoke_auto_advance_toggle",
                    help="When a song finishes, automatically load the next karaoke song.",
                )
                if new_auto != current_auto:
                    st.session_state[km.KARAOKE_AUTO_ADVANCE_KEY] = bool(new_auto)

        if st.session_state.get(CLEAR_CONFIRM_KEY) and queue:
            with st.container(key="karaoke_clear_confirm"):
                n = len(queue)
                st.warning(
                    f"Erase all {n} song{'s' if n != 1 else ''} from this setlist, with their order "
                    "and saved keys? This cannot be undone."
                )
                c_yes, c_no = st.columns(2)
                with c_yes:
                    if st.button("Yes, erase the setlist", key="karaoke_clear_confirm_yes", type="primary",
                                 use_container_width=True):
                        st.session_state.pop(CLEAR_CONFIRM_KEY, None)
                        km.clear_queue(st.session_state)
                        persist_karaoke_setlist(st)
                        st.rerun()
                with c_no:
                    if st.button("Keep the setlist", key="karaoke_clear_confirm_no", use_container_width=True):
                        st.session_state.pop(CLEAR_CONFIRM_KEY, None)
                        st.rerun()
        elif st.session_state.get(CLEAR_CONFIRM_KEY):
            st.session_state.pop(CLEAR_CONFIRM_KEY, None)
        render_setlist_save_status(st)

        with st.container(key="karaoke_countdown_controls"):
            cc_left, cc_right = st.columns([3, 4])
            with cc_left:
                cur_cd = km.countdown_enabled(st.session_state)
                new_cd = st.toggle(
                    "Countdown before each song",
                    value=cur_cd,
                    key="karaoke_countdown_toggle",
                    help="Show a 5-4-3-2-1 pre-roll before the backing track starts.",
                )
                if new_cd != cur_cd:
                    st.session_state[km.KARAOKE_COUNTDOWN_KEY] = bool(new_cd)
            with cc_right:
                cur_seconds = km.countdown_seconds(st.session_state)
                new_seconds = st.slider(
                    "Countdown length",
                    min_value=1,
                    max_value=10,
                    value=cur_seconds,
                    step=1,
                    key="karaoke_countdown_seconds_slider",
                    help="How long the pre-roll countdown lasts (in seconds).",
                    disabled=not new_cd,
                )
                if int(new_seconds) != cur_seconds:
                    st.session_state[km.KARAOKE_COUNTDOWN_SECONDS_KEY] = int(new_seconds)

        # Karaoke display options - chords toggle + lyric color picker.
        # Both write straight to session_state so the Backing Track
        # page picks them up on the next render with no extra plumbing.
        disp_left, disp_right = st.columns([3, 4])
        with disp_left:
            cur_show = km.show_chords_enabled(st.session_state)
            new_show = st.toggle(
                "Show chords while singing",
                value=cur_show,
                key="karaoke_show_chords_toggle",
                help=(
                    "When on, the chord strip is rendered under the lyrics "
                    "and the current chord highlights in sync with the "
                    "backing track. Turn off for a lyrics-only sing-along."
                ),
            )
            if bool(new_show) != cur_show:
                st.session_state[km.KARAOKE_SHOW_CHORDS_KEY] = bool(new_show)
        with disp_right:
            _color_options = ["white", "gold", "cyan", "cream"]
            _color_labels = {
                "white": "White (highest contrast)",
                "gold": "Soft gold",
                "cyan": "Cyan",
                "cream": "Warm cream",
            }
            cur_color = km.lyric_color(st.session_state)
            try:
                _idx = _color_options.index(cur_color)
            except ValueError:
                _idx = 0
            new_color = st.selectbox(
                "Lyric color",
                options=_color_options,
                index=_idx,
                format_func=lambda v: _color_labels.get(v, v.title()),
                key="karaoke_lyric_color_picker",
                help=(
                    "Color used for lyrics on the karaoke black screen. "
                    "Choose what's easiest to read from a distance."
                ),
            )
            if str(new_color) != cur_color:
                st.session_state[km.KARAOKE_LYRIC_COLOR_KEY] = str(new_color)

        if active:
            cur_t, cur_a = lookup_pick_key_label(
                session_active_pk or "",
                record_for_pick_key=record_for_pick_key,
                all_records=all_records,
                session_state=st.session_state,
            )
            st.caption(
                f"Karaoke set in progress · **{pos} of {total}** · "
                f"Now singing **{cur_t}** — {cur_a}"
            )


# ---------------------------------------------------------------------------
# Backing Track page: status pill + transition card
# ---------------------------------------------------------------------------


def render_karaoke_status_pill(st: Any) -> None:
    """Show a "Karaoke Set: 2 of 5" pill above the Backing Track player.

    Voice-only - non-voice instruments never see this pill even if a
    stale session is still active in session_state.
    """
    if not km.is_voice_mode(st.session_state):
        return
    if not km.is_karaoke_session_active(st.session_state):
        return
    pos, total = km.session_position(st.session_state)
    if total <= 0:
        return
    st.markdown(
        f'<span class="ui-karaoke-now-singing">Karaoke Set · '
        f"Song {pos} of {total}</span>",
        unsafe_allow_html=True,
    )


def _invalidate_stale_backing_for_karaoke_transition(session_state: dict) -> None:
    """Clear previous song's backing state so the new karaoke entry starts clean."""
    session_state.pop("_last_backing_wav", None)
    session_state.pop("_last_backing_wav_b64", None)
    session_state.pop("_last_backing_wav_path", None)
    session_state.pop("_last_backing_signature", None)
    # A background build for the outgoing entry must not install after Next.
    session_state.pop("_backing_wav_building_signature", None)
    km.bump_karaoke_playback_generation(session_state)
    session_state.pop(km.KARAOKE_GENERATION_ATTEMPT_KEY, None)
    session_state.pop("_backing_preserve_generated_wav", None)
    session_state.pop("_backing_transport_user_stopped", None)
    session_state.pop("_kc_current_static_url", None)
    session_state.pop("_kc_arrangement_url", None)
    session_state["_pending_backing_scope"] = "Full song"
    # Every entry starts at Repeat 1 (user rule 2026-11-21): the Loop Count widget still held the outgoing
    # entry's count - or ordinary Backing's 2 at Start - and the new play session read it back as the singer's
    # override, so Blackbird opened a set at Repeat 2 and a Repeat 2 chosen for one song carried to the next
    # (measured on dev f1e8941a, 390 px). Applied to the widget before it renders, like the scope above.
    session_state["_pending_backing_loops"] = km.KARAOKE_SET_LOOPS_DEFAULT
    session_state.pop("_pending_backing_single_section", None)
    session_state.pop("_pending_backing_multi_sections", None)
    session_state.pop("backing_track_single_section", None)
    session_state.pop("_practice_loop_backing", None)
    # A Now Singing change is a song change for the Backing transport. Without
    # ending the play session, the outgoing song's tempo stayed in it as an
    # "override" and every destination played at the previous song's BPM
    # (Love Story at Perfect's 95 instead of its own 119).
    try:
        from backing_play_session import expire_backing_play_session

        expire_backing_play_session(session_state, song_changed=True)
    except ImportError:
        pass
    for _bpm_key in [k for k in list(session_state.keys()) if str(k).startswith("backing_track_bpm::")]:
        session_state.pop(_bpm_key, None)
    session_state.pop("backing_track_bpm", None)
    session_state[km.KARAOKE_TEMPO_RESET_PENDING_KEY] = True
    try:
        from backing_source_navigation import BACKING_CONTEXT_KEY
        session_state.pop(BACKING_CONTEXT_KEY, None)
    except ImportError:
        session_state.pop("backing_context", None)
    # Rendered chart artifacts from the previous entry. Without these the old
    # chart survives under the new entry's title: the Backing page deliberately
    # keeps the "audible arrangement" chart (_kc_audible_chart_html) until Play
    # applies a replace, which is right for a tempo/feel tweak inside one song
    # but wrong for a karaoke song change. Observed as a The Scientist title
    # above Perfect's G progression, with the chord buttons showing a different
    # transposition of the same Perfect chart.
    session_state.pop("_kc_audible_chart_html", None)
    session_state.pop("_kc_last_open_chart_html", None)
    session_state.pop("_kc_arrangement_reload", None)
    try:
        from songs.session_cache import invalidate_session_cache

        for _cache_name in (
            "chart_bundle",
            "backing_chart_html",
            "practice_chart_html",
        ):
            invalidate_session_cache(session_state, _cache_name)
    except ImportError:
        for _cache_name in (
            "_session_cache_chart_bundle",
            "_session_cache_backing_chart_html",
            "_session_cache_practice_chart_html",
        ):
            session_state.pop(_cache_name, None)
    # Render generation: entry id + saved key. Bumped on every transition so any
    # component keyed by it remounts instead of reusing the previous entry's
    # mounted state. Never derived from the global Active Song.
    try:
        _gen_entry = km.current_session_entry(session_state) or {}
        session_state[km.KARAOKE_RENDER_GENERATION_KEY] = "{}::{}::{}::{}".format(
            str(_gen_entry.get("entry_id") or ""),
            str(_gen_entry.get("practice_key") or ""),
            int(session_state.get(km.KARAOKE_SESSION_INDEX_KEY) or 0),
            # A Repeat's next play is a new take (see km.entry_play_marker).
            km.entry_play_marker(session_state),
        )
    except Exception:
        pass
    # Autoplay must NOT be pre-armed here. The backing generator treats a set
    # autoplay flag as proof that a previous take is still playing
    # (_prior_wav_present) and then renders the new song on a background
    # thread, returning zero bytes for this run on the premise that the old
    # audio keeps the page alive. We just deleted that audio, so nothing plays
    # and the WAV comes back empty. Autoplay is armed after a successful
    # generate instead, on the _karaoke_auto_gen path.
    session_state.pop("_backing_autoplay", None)


_TRANSITION_SOURCE_LABELS = {
    "custom_progression": "Custom progression",
    "composition_song": "Composition",
}


def karaoke_transition_dest_marker(direction: str, entry: Mapping[str, Any]) -> str:
    """Hidden marker naming where Next / Previous lands, read by the card transport.

    A Skip run first does seconds of page work before it reaches the card, and
    the outgoing song stayed on screen meanwhile. The card transport shows this
    entry the moment Next / Previous is pressed and drops it when the server's
    render for ``data-entry`` arrives. Next skips repeats (``advance_session``
    with ``skip_repeats``), so both directions are the neighbouring entry.
    """
    attrs = {
        "data-dir": direction,
        "data-entry": str(entry.get("entry_id") or ""),
        "data-title": str(entry.get("title") or ""),
        "data-artist": str(entry.get("artist") or ""),
        "data-key": str(entry.get("practice_key") or ""),
        "data-bpm": str(int(entry.get("bpm") or 0) or ""),
        "data-source": _TRANSITION_SOURCE_LABELS.get(str(entry.get("source") or ""), "Catalog song"),
    }
    body = " ".join(f'{k}="{html.escape(v, quote=True)}"' for k, v in attrs.items())
    return f'<span class="ui-karaoke-transition-dest" hidden {body}></span>'


def render_karaoke_performance_chord_controls(st: Any) -> bool:
    """Offer "Show chords while singing" where the singing happens.

    The preference itself is not new and neither is its consumer: the performance renderer reads
    :func:`karaoke_mode.show_chords_enabled` and fills the lyric panel's chord lists from it. What
    was new to nobody is that the only way to reach it was the setlist panel on the Songs page -
    so during a performance there was no way to turn chord hints on or off without leaving the
    performance.

    This writes the same ``KARAOKE_SHOW_CHORDS_KEY`` the Songs-page toggle writes, so there is one
    preference with two places to reach it rather than two settings that can disagree. Streamlit
    will not allow two widgets to share a widget key, so this one has its own and assigns the
    shared state key explicitly - exactly as the Songs-page toggle already does.

    Returns the setting as it now stands.

    It is deliberately NOT the Lead Sheet switch. Three separate things are on this page: the
    lyrics (always open while singing), the chord hints under them (this), and the optional full
    chord chart (the card's Lead Sheet). A singer must be able to have hints without opening the
    whole chart.
    """
    current = km.show_chords_enabled(st.session_state)
    with st.container(key="karaoke_performance_chord_controls"):
        new_show = st.toggle(
            "Show chords while singing",
            value=current,
            key="karaoke_show_chords_performance_toggle",
            help=(
                "Chord hints under the lyrics, highlighting in time with the backing track. "
                "The optional full chord chart is the Lead sheet button on the card."
            ),
        )
    if bool(new_show) != bool(current):
        st.session_state[km.KARAOKE_SHOW_CHORDS_KEY] = bool(new_show)
        return bool(new_show)
    return bool(current)


def render_karaoke_skip_controls(
    st: Any,
    *,
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None],
    all_records: Iterable[dict],
) -> None:
    """Render Skip / End controls above the player during a karaoke set.

    Voice-only - the controls only render when the active instrument is
    Voice / Vocals / Singer so non-voice instruments never see karaoke
    skip/end buttons mid-page.

    The "Skip to next song" button label is the JS bridge's auto-click
    target (see :data:`KARAOKE_SKIP_BUTTON_TEXT`). The button is visible
    so the singer can skip manually at any time.
    """
    if not km.is_voice_mode(st.session_state):
        return
    if not km.is_karaoke_session_active(st.session_state):
        return
    nxt = km.next_session_pick_key(st.session_state)
    prv = km.previous_session_pick_key(st.session_state)
    if nxt:
        t, a = lookup_pick_key_label(
            nxt,
            record_for_pick_key=record_for_pick_key,
            all_records=all_records,
            session_state=st.session_state,
        )
        next_caption = f"Next: **{t}** — {a}"
    else:
        next_caption = "Last song in the setlist."
    _queue = km.get_queue(st.session_state)
    _idx = int(st.session_state.get(km.KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    _dest_markers = "".join(
        karaoke_transition_dest_marker(direction, _queue[i])
        for direction, i in (("next", _idx + 1), ("previous", _idx - 1))
        if 0 <= i < len(_queue)
    )

    # Next / Previous move Now Singing in an on_click callback, before the
    # script runs. Handled inline, the click run first rendered the whole page
    # for the outgoing song and only then reran: measured on a Cloud-like
    # server, the old song stayed on screen 10-17 s after Skip.
    def _transition(direction: str) -> None:
        transition_karaoke_performance(
            st,
            direction=direction,
            record_for_pick_key=record_for_pick_key,
            all_records=all_records,
        )

    with st.container(key="karaoke_session_transport"):
        c_prev, c_skip, c_end, _spacer = st.columns([2, 3, 2, 3])
        with c_prev:
            st.button(
                action_label("previous", " Previous song"),
                key="karaoke_previous_song",
                use_container_width=True,
                help="Step back to the previous song in your karaoke set.",
                disabled=prv is None,
                on_click=_transition,
                args=("previous",),
            )
        with c_skip:
            st.button(
                action_label("next", f" {KARAOKE_SKIP_BUTTON_TEXT}"),
                key="karaoke_skip_to_next",
                use_container_width=True,
                help="Advance to the next song in your karaoke set.",
                disabled=nxt is None,
                on_click=_transition,
                args=("next",),
            )
        with c_end:
            clicked_end = st.button(
                action_label("stop", "End karaoke set"),
                key="karaoke_inline_end_set",
                use_container_width=True,
                help="Stop the karaoke session (your setlist stays saved).",
            )
        if _dest_markers:
            st.markdown(_dest_markers, unsafe_allow_html=True)
    st.caption(next_caption)

    if clicked_end:
        end_karaoke_set(st.session_state)
        st.rerun()


def end_karaoke_set(session_state: dict) -> None:
    """End Karaoke Set: the same transport ending as Stop Backing Track.

    Playback stops, nothing pending may start it again, Now Singing returns to
    the first entry (stop_session) and the setlist stays. Now Editing -- the
    global active song -- is not touched.
    """
    stop_playback(session_state, reason="karaoke_end_set")
    session_state.pop(km.PENDING_KARAOKE_AUTO_GENERATE_KEY, None)
    session_state.pop("_backing_play_request", None)
    session_state.pop("_backing_wav_building_signature", None)
    session_state["_backing_autoplay"] = False
    session_state["_backing_transport_user_stopped"] = True
    session_state["backing_transport_status"] = "stopped"
    try:
        from backing_key_cycle import (
            hard_stop_key_cycle_audio,
            is_cycle_active,
            rewind_key_cycle_to_first_key,
        )

        if is_cycle_active(session_state):
            hard_stop_key_cycle_audio(session_state)
            rewind_key_cycle_to_first_key(session_state)
    except Exception:
        pass
    km.stop_session(session_state)


def transition_karaoke_performance(
    st: Any,
    *,
    direction: str = "next",
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None] | None = None,
    all_records: Iterable[dict] | None = None,
) -> str | None:
    """Move Now Singing. Next, Previous, and natural auto-advance all use this.

    Retires the outgoing take and loads the destination entry. Does not write
    Now Editing. The caller reruns.
    """
    which = str(direction or "next").strip().lower()
    if which == "previous":
        new_pk = km.regress_session(st.session_state)
    else:
        # Next is "Skip to next song": the caption names the next entry, so it
        # must land there. Replaying the entry's remaining plays left the card
        # on the same song (same render generation, nothing remounted).
        new_pk = km.advance_session(st.session_state, skip_repeats=(which == "next"))
    st.session_state["_karaoke_last_transition"] = "previous" if which == "previous" else (
        "auto" if which == "auto" else "next"
    )
    if not new_pk:
        st.session_state[km.KARAOKE_TRANSITION_LABEL_KEY] = "Karaoke set complete"
        # The final entry finished (or Next past it): playback stops, the set stays on that song and
        # nothing repeats it (user contract 2026-12-02; only End Karaoke Set returns to song 1).
        stop_playback(st.session_state, reason=f"karaoke_{which}_set_complete")
        persist_karaoke_set_position(st)
        return None
    # Next / Previous / natural advance continue the set: the destination plays
    # by itself, also when the outgoing song was paused.
    continue_playback(st.session_state, reason=f"karaoke_{which}")
    _invalidate_stale_backing_for_karaoke_transition(st.session_state)
    persist_karaoke_set_position(st)
    title = ""
    if record_for_pick_key is not None and all_records is not None:
        title, _artist = lookup_pick_key_label(
            new_pk,
            record_for_pick_key=record_for_pick_key,
            all_records=all_records,
            session_state=st.session_state,
        )
    if not title:
        title = str((km.current_session_entry(st.session_state) or {}).get("title") or "")
    st.session_state[km.KARAOKE_TRANSITION_LABEL_KEY] = f"Now Singing: {title or 'next song'}"
    return new_pk


def advance_karaoke_set(
    st: Any,
    *,
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None],
    all_records: Iterable[dict],
) -> str | None:
    """Next / natural auto-advance. Same authority as Previous."""
    return transition_karaoke_performance(
        st,
        direction="next",
        record_for_pick_key=record_for_pick_key,
        all_records=all_records,
    )


def render_karaoke_now_singing_banner(st: Any) -> None:
    """One-shot "Now Singing: <title>" banner shown right after a transition.

    Voice-only - the banner suppresses (and silently drops any stale
    flag) when the active instrument isn't Voice / Vocals / Singer.

    Consumes the :data:`karaoke_mode.KARAOKE_TRANSITION_LABEL_KEY` flag
    so the banner only appears on the rerun immediately after a skip.
    """
    if not km.is_voice_mode(st.session_state):
        # Drop any stale label so it can't surface later when the user
        # flips back to Voice mode.
        st.session_state.pop(km.KARAOKE_TRANSITION_LABEL_KEY, None)
        return
    label = st.session_state.pop(km.KARAOKE_TRANSITION_LABEL_KEY, None)
    if not label:
        return
    st.markdown(
        f'<span class="ui-karaoke-now-singing">{html.escape(label)}</span>',
        unsafe_allow_html=True,
    )


#: Set by the sidebar when an explicit key change re-keyed the song being sung.
KARAOKE_RETUNE_NOTICE_KEY = "_karaoke_retune_notice"


def render_karaoke_retune_notice(st: Any) -> bool:
    """Say that the performance moved key, or that it could not. One shot.

    Issue 69C. A re-key retires the take that was playing, so between the change and the
    new key's take there is a moment with no audio. Silence under a different key on the
    sidebar is exactly the state a musician cannot interpret, so it is named.

    A failure is reported as one, and by then the performance is already back in its
    previous key: the sidebar must never be left claiming D while the performance is
    quietly still in C.
    """
    if not km.is_voice_mode(st.session_state):
        st.session_state.pop(KARAOKE_RETUNE_NOTICE_KEY, None)
        return False
    notice = st.session_state.pop(KARAOKE_RETUNE_NOTICE_KEY, None)
    if not isinstance(notice, Mapping):
        return False
    to_key = str(notice.get("to") or "").strip()
    from_key = str(notice.get("from") or "").strip()
    error = str(notice.get("error") or "").strip()
    if error:
        back = f" Still performing in {from_key}." if from_key else ""
        st.error(
            f"Could not move the performance to {to_key or 'that key'}.{back} {error}".strip()
        )
        return True
    if not to_key:
        return False
    moved = f"from {from_key} " if from_key else ""
    st.info(f"Performance moved {moved}to {to_key}. Rebuilding the backing in {to_key}.")
    return True


def render_karaoke_transition_card(
    st: Any,
    *,
    record_for_pick_key: Callable[[Iterable[dict], str], dict | None],
    all_records: Iterable[dict],
    on_continue: Callable[[], None],
) -> None:
    """Render the "Next Song" transition card after audio ends.

    Only shows when:

    * The active instrument is Voice / Vocals / Singer (karaoke-only).
    * A karaoke session is active.
    * The audio of the current song fired the ``ended`` event (sticky
      flag :data:`karaoke_mode.KARAOKE_SONG_ENDED_KEY`).

    ``on_continue`` is invoked when the user clicks the prominent
    "Continue to next song" button.
    """
    if not km.is_voice_mode(st.session_state):
        return
    if not km.is_karaoke_session_active(st.session_state):
        return
    if not st.session_state.get(km.KARAOKE_SONG_ENDED_KEY):
        return

    nxt = km.next_session_pick_key(st.session_state)
    pos, total = km.session_position(st.session_state)
    if nxt:
        t, a = lookup_pick_key_label(
            nxt,
            record_for_pick_key=record_for_pick_key,
            all_records=all_records,
            session_state=st.session_state,
        )
        kicker = "Next on your setlist"
        title = t
        meta = f"{a} · Song {min(pos + 1, total)} of {total}"
    else:
        kicker = "Setlist complete"
        title = "End of karaoke set"
        meta = f"Played {total} of {total} songs"

    st.markdown(
        f'<div class="ui-karaoke-transition">'
        f'<div class="ui-karaoke-transition-icon">\U0001F3A4</div>'
        f"<div>"
        f'<p class="ui-karaoke-transition-kicker">{html.escape(kicker)}</p>'
        f'<p class="ui-karaoke-transition-title">{html.escape(title)}</p>'
        f'<p class="ui-karaoke-transition-meta">{html.escape(meta)}</p>'
        "</div></div>",
        unsafe_allow_html=True,
    )

    if nxt is not None:
        c1, c2 = st.columns([3, 2])
        with c1:
            # NOTE: button label must contain "Continue to next song" so the
            # JS bridge in `build_karaoke_audio_bridge_script` can locate
            # and auto-click it after a short delay (auto-advance mode).
            # A callback, like Skip: the click run renders the next song.
            st.button(
                "▶  Continue to next song",
                key="karaoke_continue_next",
                type="primary",
                use_container_width=True,
                on_click=on_continue,
            )
        with c2:
            if st.button(
                "End karaoke set",
                key="karaoke_end_set",
                use_container_width=True,
            ):
                km.stop_session(st.session_state)
                st.rerun()
    else:
        if st.button(
            "Return to Song Selection",
            key="karaoke_finished_return",
            type="primary",
        ):
            km.stop_session(st.session_state)
            st.rerun()


# ---------------------------------------------------------------------------
# JS bridge: auto-click the "Continue" button after audio ends
# ---------------------------------------------------------------------------


def build_karaoke_audio_bridge_script(
    *,
    auto_advance: bool,
    delay_ms: int = 4000,
    continue_button_text: str = KARAOKE_SKIP_BUTTON_TEXT,
) -> str:
    """Return a JS snippet to splice into the live-follow-along component.

    The snippet does three things when the embedded audio finishes:

    1. Writes a sticky ``karaoke_song_ended = true`` flag into the parent
       window's ``sessionStorage`` so reloads still know the song ended.
    2. Updates the user-facing detail line so the singer sees "Track
       ended - next song loading...".
    3. If ``auto_advance`` is enabled, asks the Backing card transport to
       report ``ended``. That component already watches the real audio
       element. Button-label scraping is not the authority.

    The caller (``live_follow_along_component_html``) is responsible for
    invoking this snippet from inside the existing ``audio.addEventListener
    ("ended", ...)`` callback.
    """
    auto = "true" if auto_advance else "false"
    btn_text = continue_button_text.replace("'", "\\'")
    return f"""
      try {{
        const KARAOKE_AUTO = {auto};
        const KARAOKE_DELAY_MS = {int(delay_ms)};
        const KARAOKE_BUTTON_TEXT = '{btn_text}';
        try {{ window.parent.sessionStorage.setItem('karaoke_song_ended', '1'); }} catch (e) {{}}
        if (typeof detailEl !== 'undefined' && detailEl) {{
          detailEl.textContent = KARAOKE_AUTO
            ? 'Track ended - loading next song in your karaoke set...'
            : 'Track ended. Press Continue to advance to the next song.';
        }}
        if (KARAOKE_AUTO) {{
          try {{
            if (typeof window.parent.__backingReportKaraokeEnded === 'function') {{
              window.parent.__backingReportKaraokeEnded();
            }} else {{
              console.warn('karaoke auto-advance: audio ended before transport was ready');
            }}
          }} catch (err) {{
            console.warn('karaoke auto-advance failed', err);
          }}
        }}
      }} catch (err) {{
        console.warn('karaoke audio bridge failed', err);
      }}
    """


# ---------------------------------------------------------------------------
# Pre-roll countdown JS (5-4-3-2-1 overlay before backing audio plays)
# ---------------------------------------------------------------------------


def build_karaoke_countdown_script(
    *,
    enabled: bool,
    seconds: int = 5,
) -> str:
    """Return a JS snippet that runs a 5-4-3-2-1 pre-roll inside the audio iframe.

    When ``enabled`` is ``True``:

    * The embedded audio is paused immediately on load.
    * A fullscreen overlay shows the countdown (5, 4, 3, 2, 1).
    * After the countdown ends, ``audio.play()`` is invoked.
    * A "Skip countdown" button inside the overlay starts playback at
      once and removes the overlay.

    The caller injects this snippet at the *top* of the audio-player
    initialisation block in :func:`live_follow_along_component_html`. It
    expects ``audio`` (the ``<audio>`` element) to be in scope.
    """
    if not enabled:
        return ""
    safe_seconds = max(1, min(10, int(seconds)))
    return f"""
      try {{ karaokeCountdown: {{
        const KARAOKE_COUNTDOWN_SECONDS = {safe_seconds};
        // Pause (user contract 2026-12-03): a paused song stays paused until the singer resumes, stops or
        // changes songs. The card publishes its intent every tick with ``at``; a record older than that is
        // a card that is gone, never a Pause.
        const transportPaused = () => {{
          try {{
            const ts = window.parent.__backingTransportState;
            return !!(ts && ts.transport === 'paused' && Date.now() - Number(ts.at || 0) < 2500);
          }} catch (e) {{ return false; }}
        }};
        if (transportPaused()) {{
          // Created while paused (a rerun re-created this frame): no count-in, no return to 0:00, no play.
          // Resume continues the paused take from its place (the card transport).
          if (audio) {{ audio.autoplay = false; try {{ audio.pause(); }} catch (e) {{}} }}
          break karaokeCountdown;
        }}
        if (audio) {{
          try {{ audio.pause(); audio.currentTime = 0; }} catch (e) {{}}
          audio.autoplay = false;
        }}
        const overlay = document.createElement('div');
        overlay.className = 'karaoke-countdown-overlay';
        overlay.innerHTML = `
          <div class="karaoke-countdown-kicker">Get ready to sing</div>
          <div class="karaoke-countdown-number" id="karaokeCountNum">${{KARAOKE_COUNTDOWN_SECONDS}}</div>
          <button type="button" class="karaoke-countdown-skip" id="karaokeCountSkip">Skip countdown</button>
        `;
        document.body.appendChild(overlay);
        let remaining = KARAOKE_COUNTDOWN_SECONDS;
        let cancelled = false;
        const countdownStartedAt = Date.now();
        // Karaoke stabilization 2026-12-02: Stop pressed during the countdown cancels it - no
        // playback starts and nothing advances. The card records each click page-wide with its time.
        const stoppedSinceStart = () => {{
          try {{
            const s = window.parent.__backingTransportLocal;
            return !!(s && s.intent === 'stopped' && Number(s.at || 0) >= countdownStartedAt);
          }} catch (e) {{ return false; }}
        }};
        const numEl = overlay.querySelector('#karaokeCountNum');
        const skipEl = overlay.querySelector('#karaokeCountSkip');
        const cleanup = () => {{
          try {{ overlay.remove(); }} catch (e) {{}}
        }};
        const startPlayback = () => {{
          cancelled = true;
          cleanup();
          if (stoppedSinceStart()) return;  // Stop won: no playback, no advance
          if (audio) {{
            try {{ audio.play(); }} catch (e) {{
              console.warn('karaoke countdown play failed', e);
            }}
          }}
        }};
        if (skipEl) {{
          skipEl.addEventListener('click', startPlayback);
        }}
        const tick = () => {{
          if (cancelled) return;
          if (stoppedSinceStart()) {{ cancelled = true; cleanup(); return; }}
          // Pause during the count-in holds it; Resume continues it.
          if (transportPaused()) {{ window.setTimeout(tick, 250); return; }}
          remaining -= 1;
          if (remaining <= 0) {{
            startPlayback();
            return;
          }}
          if (numEl) numEl.textContent = String(remaining);
          numEl && numEl.classList.remove('pulse');
          // re-trigger CSS animation
          void (numEl && numEl.offsetWidth);
          numEl && numEl.classList.add('pulse');
          window.setTimeout(tick, 1000);
        }};
        numEl && numEl.classList.add('pulse');
        window.setTimeout(tick, 1000);
      }} }} catch (err) {{
        console.warn('karaoke countdown failed', err);
        if (audio) {{ try {{ audio.play(); }} catch (e) {{}} }}
      }}
    """


# ---------------------------------------------------------------------------
# Queue preview shown on the Backing Track page during a karaoke set
# ---------------------------------------------------------------------------


def render_karaoke_queue_preview(
    st: Any,
    *,
    record_for_pick_key: Callable[[str], Mapping[str, Any] | None] | None = None,
    all_records: Sequence[Mapping[str, Any]] | None = None,
    max_upcoming: int = 3,
) -> None:
    """Render a compact "Now Singing / Next / 3rd" queue preview.

    Voice-only - hides immediately when the active instrument isn't
    Voice / Vocals / Singer. Designed to live above the chord chart
    on the Backing Track page so the singer always knows what's
    coming next.
    """
    if not km.is_voice_mode(st.session_state):
        return
    if not km.is_karaoke_session_active(st.session_state):
        return

    cur_entry = km.current_session_entry(st.session_state)
    upcoming = km.upcoming_session_entries(st.session_state, limit=max_upcoming)
    pos, total = km.session_position(st.session_state)
    if not cur_entry and not upcoming:
        return

    ordinals = ("Next", "3rd", "4th", "5th", "6th")

    rows_html: list[str] = []

    def _row(label: str, entry: dict, *, current: bool = False) -> str:
        pk = str(entry.get("pick_key") or "")
        t, a = lookup_pick_key_label(
            pk,
            record_for_pick_key=record_for_pick_key,
            all_records=all_records,
            session_state=st.session_state,
        )
        if entry.get("title"):
            t = str(entry.get("title") or t)
        key_txt = str(entry.get("practice_key") or "").strip()
        title_bit = t
        if key_txt:
            title_bit = f"{t} · {key_txt}"
        cls = "ui-karaoke-preview-row" + (" current" if current else "")
        return (
            f'<div class="{cls}">'
            f'<span class="ui-karaoke-preview-label">{html.escape(label)}</span>'
            f'<span class="ui-karaoke-preview-title">{html.escape(title_bit)}</span>'
            f'<span class="ui-karaoke-preview-artist">{html.escape(a)}</span>'
            "</div>"
        )

    if cur_entry:
        rows_html.append(_row("Now Singing", cur_entry, current=True))
    for i, entry in enumerate(upcoming):
        label = ordinals[i] if i < len(ordinals) else f"#{pos + i + 1}"
        rows_html.append(_row(label, entry))

    header = feature_label("karaoke", f"Karaoke Setlist · {pos} of {total}")
    st.markdown(
        '<div class="ui-karaoke-preview">'
        f'<div class="ui-karaoke-preview-header">{html.escape(header)}</div>'
        + "".join(rows_html)
        + "</div>",
        unsafe_allow_html=True,
    )


# ---------------------------------------------------------------------------
# Missing-lyrics CTA shown when the active karaoke song has no lyric data
# ---------------------------------------------------------------------------


def render_karaoke_missing_lyrics_cta(
    st: Any,
    *,
    song_data: Mapping[str, Any] | None,
    active_song_title: str | None = None,
    on_open_editor: Callable[[], None] | None = None,
    editor_unavailable_note: str = "",
) -> bool:
    """Show a friendly card when the active karaoke song has no lyrics.

    ``editor_unavailable_note``: this song's source has no lyrics editor (Custom songs today), so
    the card says so instead of offering a button that would open nothing.

    Returns ``True`` when the CTA was rendered (so the caller can skip
    rendering instrument-focused analysis below it). The CTA only
    appears in voice mode.

    ``on_open_editor`` is invoked when the user clicks the "Open Lyrics
    & Cues editor" button. The caller should navigate the user to the
    Song Selection / Lyrics editor page (or trigger an inline editor).
    """
    if not km.is_voice_mode(st.session_state):
        return False
    if not isinstance(song_data, Mapping):
        return False

    section_lyrics_user: dict = {}
    lyric_cues_user: dict = {}
    if hasattr(st, "session_state"):
        try:
            from songs.user_lyrics_runtime import (
                hydrate_user_lyrics_session,
                resolve_user_lyrics_and_cues,
            )

            _title = str(song_data.get("title", "") or "")
            _artist = str(song_data.get("artist", "") or "")
            hydrate_user_lyrics_session(st.session_state, title=_title, artist=_artist)
            section_lyrics_user, lyric_cues_user, _notes = resolve_user_lyrics_and_cues(
                st.session_state,
                title=_title,
                artist=_artist,
                song_data=dict(song_data),
            )
        except Exception:
            section_lyrics_user = {}
            lyric_cues_user = {}
    if isinstance(lyric_cues_user, Mapping) and any(
        (str(v) or "").strip() for v in lyric_cues_user.values()
    ):
        return False
    if isinstance(section_lyrics_user, Mapping) and any(
        (str(v) or "").strip() for v in section_lyrics_user.values()
    ):
        return False

    title = active_song_title or song_data.get("title") or "this song"
    st.markdown(
        '<div class="ui-karaoke-missing-lyrics">'
        '<div class="ui-karaoke-missing-icon">\U0001F3A4</div>'
        "<div>"
        '<p class="ui-karaoke-missing-kicker">No lyrics or cues yet</p>'
        f'<p class="ui-karaoke-missing-title">Add lyrics &amp; cues for {html.escape(str(title))}</p>'
        '<p class="ui-karaoke-missing-meta">Singer-friendly lyrics + phrasing cues unlock the full karaoke flow.</p>'
        "</div></div>",
        unsafe_allow_html=True,
    )
    if editor_unavailable_note:
        st.caption(editor_unavailable_note)
        return True
    if st.button(
        feature_label("karaoke", "Open Lyrics & Cues editor"),
        key="karaoke_open_lyrics_editor",
        type="primary",
    ):
        if on_open_editor:
            on_open_editor()
        else:
            # Fall back: jump the user back to Song Selection where the
            # Lyrics & Cues editor lives on the active song card, and
            # queue a scroll anchor so they land at the editor instead
            # of the top of the page.
            try:
                from studio_nav_history import navigate_studio_page
                from studio_scroll_anchors import (
                    ANCHOR_LYRICS_EDITOR,
                    set_pending_anchor,
                )

                set_pending_anchor(st.session_state, ANCHOR_LYRICS_EDITOR)
                navigate_studio_page(st.session_state, "picker")
            except Exception:
                # Last-resort legacy fallback so the button is never a no-op.
                st.session_state["studio_page"] = "picker"
            from picker_song_editor import open_picker_editor

            open_picker_editor(st.session_state, "Lyrics & Cues")
            try:
                st.rerun()
            except Exception:
                pass
    return True


def _canonical_song_identity_for_entry(entry: dict) -> tuple[str, str]:
    """Canonical (title, artist) for a queue entry, derived from its pick_key.

    Saved lyrics belong to a song, not to a karaoke entry or a transposed key,
    so availability must be resolved from canonical identity. Queue entries
    carry no artist and their title is often the combined catalog label
    ("Perfect - Ed Sheeran"), which does not match how lyrics are stored
    (title "Perfect", artist "Ed Sheeran") -- so Perfect/A was prompted again
    even though Perfect/G already had saved lyrics. Both entries share one
    pick_key, so deriving from it makes duplicates agree by construction.
    """
    pick_key = str(entry.get("pick_key") or "").strip()
    title = str(entry.get("title") or "").strip()
    artist = str(entry.get("artist") or "").strip()
    if pick_key:
        try:
            from song_catalog.catalog import parse_pick_key

            _genre, label = parse_pick_key(pick_key)
            label = str(label or "").strip()
            if label:
                c_title, _sep, c_artist = label.partition(" — ")
                c_title = c_title.strip()
                c_artist = c_artist.strip()
                if c_title:
                    title = c_title
                    if c_artist:
                        artist = c_artist
        except Exception:
            pass
    # A combined label that never got split still must not be used verbatim.
    if not artist and " — " in title:
        t2, _s, a2 = title.partition(" — ")
        if t2.strip():
            title, artist = t2.strip(), a2.strip()
    return title, artist


def _entry_has_lyrics(st: Any, entry: dict) -> bool:
    """Return True if a queue entry's song has any lyrics or cues.

    Keyed on canonical song identity, never on the entry's karaoke key or
    entry_id, so two entries of one song at different keys share lyrics.
    """
    title, artist = _canonical_song_identity_for_entry(entry)
    if not title:
        return False
    try:
        from songs.user_lyrics_runtime import (
            hydrate_user_lyrics_session,
            resolve_user_lyrics_and_cues,
        )

        hydrate_user_lyrics_session(st.session_state, title=title, artist=artist)
        section_lyrics, lyric_cues, _notes = resolve_user_lyrics_and_cues(
            st.session_state,
            title=title,
            artist=artist,
        )
        if isinstance(lyric_cues, Mapping) and any(
            (str(v) or "").strip() for v in lyric_cues.values()
        ):
            return True
        if isinstance(section_lyrics, Mapping) and any(
            (str(v) or "").strip() for v in section_lyrics.values()
        ):
            return True
    except Exception:
        pass
    return False


def render_karaoke_setlist_missing_lyrics_cta(
    st: Any,
    *,
    on_open_editor: Callable[[str, str], None] | None = None,
) -> bool:
    """Show a prompt for the first upcoming entry missing lyrics.

    Scans from the current performance position forward so previously
    performed songs are never prompted.  ``on_open_editor(pick_key,
    entry_id)`` is called when the user clicks the prompt.

    Returns ``True`` when a prompt was rendered.
    """
    if not km.is_voice_mode(st.session_state):
        return False
    queue = km.get_queue(st.session_state)
    if not queue:
        return False

    if km.is_karaoke_session_active(st.session_state):
        start_idx = int(st.session_state.get(km.KARAOKE_SESSION_INDEX_KEY, 0) or 0)
    else:
        start_idx = 0

    missing_entry = None
    for entry in queue[start_idx:]:
        if not _entry_has_lyrics(st, entry):
            missing_entry = entry
            break

    if missing_entry is None:
        return False

    title = str(missing_entry.get("title") or "this song")
    pick_key = str(missing_entry.get("pick_key") or "")
    entry_id = str(missing_entry.get("entry_id") or "")

    st.markdown("---")
    st.markdown(
        '<div class="ui-karaoke-missing-lyrics">'
        '<div class="ui-karaoke-missing-icon">\U0001F3A4</div>'
        "<div>"
        '<p class="ui-karaoke-missing-kicker">No lyrics or cues yet</p>'
        f'<p class="ui-karaoke-missing-title">Add lyrics &amp; cues for {html.escape(str(title))}</p>'
        "</div></div>",
        unsafe_allow_html=True,
    )
    if st.button(
        feature_label("karaoke", f"Add lyrics & cues for {title}"),
        key="karaoke_setlist_open_lyrics_editor",
        type="primary",
    ):
        st.session_state[km.KARAOKE_EDITING_PICK_KEY] = pick_key
        st.session_state[km.KARAOKE_EDITING_ENTRY_ID_KEY] = entry_id
        if on_open_editor:
            on_open_editor(pick_key, entry_id)
        else:
            st.session_state[km.PENDING_KARAOKE_LYRICS_NAV_KEY] = {
                "pick_key": pick_key,
                "entry_id": entry_id,
                "target_page": "picker",
                "practice_key": str(missing_entry.get("practice_key") or ""),
                "title": str(missing_entry.get("title") or ""),
                "genre": str(missing_entry.get("genre") or ""),
            }
            try:
                st.rerun()
            except Exception:
                pass
    return True
