"""Single master selected song for the whole Streamlit app."""

from __future__ import annotations

import copy

from typing import Any

from song_catalog import (
    first_valid_pick_key,
    format_pick_key,
    parse_pick_key,
    resolve_pick_key,
)

from .key_state import (
    BACKING_NEEDS_REGEN,
    IDENTITY_KEY,
    LAST_DISPLAY_KEY,
    PENDING_DISPLAY_KEY,
    invalidate_backing_cache,
)
from .playback_defaults import (
    active_song_sync_id,
    canonical_active_song_bpm,
    playback_song_id,
)

SELECTED_SONG_STATE_KEY = "selected_song"
ACTIVE_CATALOG_PICK_KEY = "active_catalog_pick_key"
PENDING_MATCHING_SONG_DROPDOWN = "_pending_matching_song_dropdown"
PENDING_CATALOG_PICK_KEY = "_pending_catalog_pick_key"
PICK_KEY_RECOVERY_NOTICE_KEY = "_pick_key_recovery_notice"
SELECT_SONG_PLACEHOLDER = "__select_a_song__"
_LAST_PICK_KEY = "_master_song_pick_key"
EXPLICIT_CATALOG_PICK_COMMITTED_KEY = "_explicit_catalog_pick_committed"
SUITE_LOCAL_STATE_RESTORED_KEY = "_suite_local_state_restored"


def is_select_song_placeholder(value: object) -> bool:
    text = str(value or "").strip()
    return text in {SELECT_SONG_PLACEHOLDER, "Select a song…", "Select a song..."}


def _trace_explicit_pick(session: dict[str, Any], **fields: Any) -> None:
    """Record one Songs explicit-pick event for first-click diagnosis."""
    buf = session.setdefault("_explicit_pick_trace", [])
    if not isinstance(buf, list):
        buf = []
        session["_explicit_pick_trace"] = buf
    entry = {str(k): str(v)[:160] if v is not None else "" for k, v in fields.items()}
    buf.append(entry)
    if len(buf) > 32:
        del buf[: len(buf) - 32]


def queue_pending_catalog_pick(st: Any, pick_key: str) -> None:
    """Queue a catalog pick for before-widget application on the next rerun."""
    pk = str(pick_key or "").strip()
    if pk:
        st.session_state[PENDING_CATALOG_PICK_KEY] = pk


def apply_explicit_catalog_dropdown_pick(
    st: Any,
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    song_library: dict[str, dict[str, dict]] | None = None,
) -> dict[str, Any]:
    """Atomic Songs picker commit: explicit catalog pick outranks owner / pin / pending."""
    from songs.music_source import begin_explicit_catalog_selection

    session = st.session_state
    requested = str(pick_key or "").strip()
    widget = str(session.get("matching_song_dropdown") or "").strip()
    _trace_explicit_pick(
        session,
        event="apply_explicit_begin",
        requested=requested,
        widget=widget,
        master=session.get(_LAST_PICK_KEY),
        live=session.get(ACTIVE_CATALOG_PICK_KEY),
        pending=session.get(PENDING_MATCHING_SONG_DROPDOWN),
        pin=session.get("_catalog_restore_pin_pick"),
        pk=session.get("display_key") or session.get("concert_key"),
    )
    begin_explicit_catalog_selection(session)
    session.pop(PENDING_CATALOG_PICK_KEY, None)
    try:
        from songs.music_source import PENDING_CATALOG_FROM_PICKER_KEY

        session.pop(PENDING_CATALOG_FROM_PICKER_KEY, None)
    except ImportError:
        pass
    live_before = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if live_before.startswith("custom::"):
        try:
            from songs.music_source import mark_catalog_switch_applied_this_run

            # Lagging Songs "Use Custom" radio must not reclaim Trial after this pick.
            mark_catalog_switch_applied_this_run(session)
        except ImportError:
            pass
    if requested and not requested.startswith("custom::"):
        session[EXPLICIT_CATALOG_PICK_COMMITTED_KEY] = requested
        try:
            from songs.music_source import CATALOG_DEFAULT_INIT_PICK_KEY

            session.pop(CATALOG_DEFAULT_INIT_PICK_KEY, None)
        except ImportError:
            session.pop("_catalog_default_init_pick_key", None)
    specialized_fresh = bool(
        session.get("_explicit_catalog_fresh_activation")
        or session.get("_pending_catalog_fresh_activation_after_specialized")
        or session.get("_backing_released_specialized_context")
    )
    if requested != live_before or specialized_fresh:
        session["_explicit_catalog_fresh_activation"] = True
        # Same-pick after Jam/Custom/other owner must still look like a new
        # activation so Original Key applies instead of leftover sticky Dm.
        if session.get(_LAST_PICK_KEY) == requested:
            session[_LAST_PICK_KEY] = live_before if requested != live_before else ""
    data = apply_pick_key(
        st,
        requested,
        song_picker_catalog,
        song_library=song_library,
        origin="user",
    )
    live = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if requested and live != requested:
        session["_explicit_catalog_fresh_activation"] = True
        session[_LAST_PICK_KEY] = live or ""
        data = apply_pick_key(
            st,
            requested,
            song_picker_catalog,
            song_library=song_library,
            origin="user",
        )
        live = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if requested and live != requested and not requested.startswith("custom::"):
        sync_catalog_pick_identity(session, requested, song_picker_catalog)
        live = str(session.get(ACTIVE_CATALOG_PICK_KEY) or requested).strip()
    if live and not live.startswith("custom::"):
        session[EXPLICIT_CATALOG_PICK_COMMITTED_KEY] = requested if live == requested else live
        try:
            from songs.music_source import pin_catalog_restore_identity

            sel = session.get(SELECTED_SONG_STATE_KEY)
            pin_catalog_restore_identity(
                session,
                live,
                sel if isinstance(sel, dict) else None,
                writer="apply_explicit_catalog_dropdown_pick",
            )
        except ImportError:
            pass
        session[PENDING_MATCHING_SONG_DROPDOWN] = live
    _trace_explicit_pick(
        session,
        event="apply_explicit_after",
        requested=pick_key,
        live=live,
        title=(data or {}).get("title") if isinstance(data, dict) else "",
        committed=session.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY),
        pk=session.get("display_key") or session.get("concert_key"),
    )
    return data if isinstance(data, dict) else {}


def _leftover_catalog_pick_while_custom(session: dict[str, Any]) -> str:
    """Catalog identity left behind when Custom became Global Active.

    Shared ``matching_song_dropdown`` still shows this pick after Set-as-Active.
    That leftover is not a new catalog click (gate 14 / Perfect G leak).
    """
    lock = str(session.get("_catalog_before_custom_lock_pick") or "").strip()
    if lock and not lock.startswith("custom::"):
        return lock
    for snap_key in (
        "_catalog_before_custom_state",
        "_last_catalog_song_state",
        "catalog_session",
    ):
        raw = session.get(snap_key)
        if not isinstance(raw, dict):
            continue
        pk = str(raw.get("pick_key") or "").strip()
        if pk and not pk.startswith("custom::"):
            return pk
    committed = str(session.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
    if committed and not committed.startswith("custom::"):
        return committed
    last = str(session.get(_LAST_PICK_KEY) or "").strip()
    if last and not last.startswith("custom::"):
        return last
    return ""


def consume_uncommitted_catalog_dropdown(
    st: Any,
    pick_options: list[str],
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    song_library: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Commit a Songs picker value that Streamlit did not fire on_change for.

    When the widget already shows Shape but Global Active is still Say, the
    dropdown on_change is skipped (same widget key) and the first click is lost.
    """
    widget = str(st.session_state.get("matching_song_dropdown") or "").strip()
    live = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    pending = str(st.session_state.get(PENDING_MATCHING_SONG_DROPDOWN) or "").strip()
    if pending and pending == live and pending != widget:
        return live
    if not widget or widget not in pick_options:
        return live
    resolved = resolve_pick_key(widget, song_picker_catalog=song_picker_catalog) or widget
    if not resolved or resolved == live:
        return live
    committed = str(st.session_state.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
    fallback = first_valid_pick_key(song_picker_catalog)
    if resolved == fallback and live and live != fallback:
        # The widget merely sits at the catalog's generic first-valid/default
        # entry (Say) -- Streamlit seeds a fresh selectbox mount to its first
        # option, and that initialization is indistinguishable from a real
        # value here. This used to only be treated as non-explicit while
        # ``live`` was a custom:: progression; a regular catalog song (e.g.
        # All the Things You Are) picked via any path OTHER than this exact
        # dropdown -- Practice's own song switch, a restore, a Practice Key
        # change that left EXPLICIT_CATALOG_PICK_COMMITTED_KEY stale -- hit
        # the same "widget==fallback" state and had no carve-out, so this
        # function committed the fallback (Say) over the real canonical
        # active song. A dropdown resting on the catalog default is never
        # by itself evidence of a genuine click, regardless of source type
        # or whether our own commit bookkeeping happens to be caught up.
        st.session_state[PENDING_MATCHING_SONG_DROPDOWN] = live
        _trace_explicit_pick(
            st.session_state,
            event="consume_skip_first_valid_fallback",
            widget=resolved,
            live=live,
            committed=committed,
        )
        return live
    if live.startswith("custom::"):
        leftover = _leftover_catalog_pick_while_custom(st.session_state)
        if leftover and resolved == leftover:
            # Leftover Perfect/Shape widget after Set-as-Active is not a new pick.
            # A genuine first catalog click is a *different* song (owner-switch Shape).
            _trace_explicit_pick(
                st.session_state,
                event="consume_skip_leftover_catalog_while_custom",
                widget=resolved,
                live=live,
                leftover=leftover,
            )
            return live
    _trace_explicit_pick(
        st.session_state,
        event="consume_uncommitted",
        widget=resolved,
        live=live,
        committed=committed,
    )
    apply_explicit_catalog_dropdown_pick(
        st,
        resolved,
        song_picker_catalog,
        song_library=song_library,
    )
    return str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or resolved)


def sync_catalog_pick_identity(
    session: dict[str, Any],
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]],
) -> bool:
    """Mirror one catalog pick_key into all session identity keys (no backing reset)."""
    resolved = resolve_pick_key(pick_key, song_picker_catalog=song_picker_catalog)
    if not resolved:
        return False
    genre, label = parse_pick_key(resolved)
    if genre not in song_picker_catalog or label not in song_picker_catalog[genre]:
        return False
    data = song_picker_catalog[genre][label]
    session[ACTIVE_CATALOG_PICK_KEY] = resolved
    session[SELECTED_SONG_STATE_KEY] = {
        "pick_key": resolved,
        "title": data["title"],
        "artist": str(data.get("artist") or ""),
        "genre": genre,
        "label": label,
        "key": str(data.get("key") or "C").strip() or "C",
    }
    session["active_genre"] = genre
    session["active_song_title"] = data["title"]
    session["song"] = data["title"]
    session[PENDING_MATCHING_SONG_DROPDOWN] = resolved
    session[_LAST_PICK_KEY] = resolved
    try:
        from music_state_writes import WriteOrigin, record_state_write_trace

        record_state_write_trace(
            session,
            key=ACTIVE_CATALOG_PICK_KEY,
            origin=WriteOrigin.RECONCILE,
            writer="sync_catalog_pick_identity",
            value=resolved,
        )
    except ImportError:
        pass
    return True


def reconcile_active_song_identity(
    session: dict[str, Any],
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Ensure ACTIVE, selected_song, and dropdown agree on one pick_key."""
    if not song_picker_catalog:
        return str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()

    try:
        from creative_key_sync import is_creative_catalog_pick_frozen
    except ImportError:
        is_creative_catalog_pick_frozen = lambda _s: False  # type: ignore[assignment,misc]

    try:
        from songs.music_source import USER_CATALOG_SOURCE_CHOICE_KEY, is_custom_progression

        if is_custom_progression(session) and not session.get(USER_CATALOG_SOURCE_CHOICE_KEY):
            return str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    except ImportError:
        pass

    active = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    sel = session.get(SELECTED_SONG_STATE_KEY)
    sel_pk = str(sel.get("pick_key") or "").strip() if isinstance(sel, dict) else ""
    dropdown = str(session.get("matching_song_dropdown") or "").strip()
    pending = str(session.get(PENDING_CATALOG_PICK_KEY) or "").strip()

    try:
        from songs.music_source import peek_catalog_restore_pin

        restore_pin = peek_catalog_restore_pin(session)
        if restore_pin and resolve_pick_key(restore_pin, song_picker_catalog=song_picker_catalog):
            committed = str(session.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
            if committed and resolve_pick_key(committed, song_picker_catalog=song_picker_catalog):
                if restore_pin != committed:
                    _trace_explicit_pick(
                        session,
                        event="reconcile_pin_blocked",
                        pin=restore_pin,
                        live=active,
                        committed=committed,
                    )
                    if active != committed or sel_pk != committed:
                        sync_catalog_pick_identity(session, committed, song_picker_catalog)
                    if dropdown and dropdown != committed:
                        session[PENDING_MATCHING_SONG_DROPDOWN] = committed
                    return committed
            if committed and committed == active and restore_pin != active:
                _trace_explicit_pick(
                    session,
                    event="reconcile_pin_blocked",
                    pin=restore_pin,
                    live=active,
                    committed=committed,
                )
                if dropdown and dropdown != active:
                    session[PENDING_MATCHING_SONG_DROPDOWN] = active
                return active
            if restore_pin != active or restore_pin != sel_pk:
                sync_catalog_pick_identity(session, restore_pin, song_picker_catalog)
            elif dropdown and dropdown != restore_pin:
                session[PENDING_MATCHING_SONG_DROPDOWN] = restore_pin
                session["matching_song_dropdown"] = restore_pin
            return restore_pin
    except ImportError:
        pass

    if is_creative_catalog_pick_frozen(session):
        master = active or sel_pk
        if master and resolve_pick_key(master, song_picker_catalog=song_picker_catalog):
            if master != active or master != sel_pk:
                sync_catalog_pick_identity(session, master, song_picker_catalog)
            elif dropdown and dropdown != master:
                session[PENDING_MATCHING_SONG_DROPDOWN] = master
                session["matching_song_dropdown"] = master
            return master
        return active or sel_pk

    master = active or sel_pk
    if pending and resolve_pick_key(pending, song_picker_catalog=song_picker_catalog):
        master = pending
    elif dropdown:
        resolved_dd = resolve_pick_key(dropdown, song_picker_catalog=song_picker_catalog)
        if resolved_dd and resolved_dd != master:
            try:
                from active_song_state import is_active_song_locally_dirty

                dirty = is_active_song_locally_dirty(session)
            except ImportError:
                dirty = False
            if dirty or resolved_dd == sel_pk or not master:
                master = resolved_dd

    if not master:
        return ""

    if master != active or master != sel_pk:
        sync_catalog_pick_identity(session, master, song_picker_catalog)
    elif dropdown and dropdown != master:
        session[PENDING_MATCHING_SONG_DROPDOWN] = master
    return master


def apply_pending_catalog_pick_before_widgets(
    st: Any,
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing,
) -> bool:
    """Apply queued catalog pick before sidebar/global widgets render."""
    try:
        from songs.music_source import (
            PENDING_CUSTOM_ACTIVE_SONG_KEY,
            PENDING_CUSTOM_LIBRARY_ACTION_KEY,
            is_custom_progression,
        )
    except ImportError:
        PENDING_CUSTOM_ACTIVE_SONG_KEY = "_pending_custom_active_song_activation"  # noqa: N806
        PENDING_CUSTOM_LIBRARY_ACTION_KEY = "_pending_custom_library_action"  # noqa: N806
        is_custom_progression = lambda _s: False  # type: ignore[assignment,misc]

    if st.session_state.get(PENDING_CUSTOM_ACTIVE_SONG_KEY):
        return False
    if st.session_state.get(PENDING_CUSTOM_LIBRARY_ACTION_KEY):
        return False
    committed = str(st.session_state.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
    if committed:
        st.session_state.pop(PENDING_CATALOG_PICK_KEY, None)
        return False
    if is_custom_progression(st.session_state) or st.session_state.get(
        "_custom_active_song_applied_this_run"
    ):
        st.session_state.pop(PENDING_CATALOG_PICK_KEY, None)
        return False

    pending = st.session_state.pop(PENDING_CATALOG_PICK_KEY, None)
    if not pending:
        return False
    apply_pick_key(
        st,
        str(pending),
        song_picker_catalog,
        song_library=song_library,
        skip_activity_log=True,
    )
    try:
        reconcile_active_song_identity(st.session_state, song_picker_catalog)
    except Exception:
        pass
    try:
        from songs.music_source import note_active_source_change

        note_active_source_change(st, invalidate_backing=invalidate_backing)
    except ImportError:
        pass
    return True


def build_music_local_state(st: Any) -> dict[str, str]:
    """Snapshot musician context for reload persistence."""
    ss = st.session_state
    sel = ss.get(SELECTED_SONG_STATE_KEY) or {}
    page = str(ss.get("studio_page") or ss.get("page") or "")
    return {
        "song": str(sel.get("title") or ss.get("active_song_title") or ""),
        "artist": str(sel.get("artist") or ""),
        "pick_key": str(ss.get(ACTIVE_CATALOG_PICK_KEY) or sel.get("pick_key") or ""),
        "page": page,
        "studio_page": page,
        "focus": str(ss.get("focus") or ""),
        "instrument": str(ss.get("instrument") or ""),
        "display_key": str(ss.get("display_key") or ""),
        "practice_focus_section": str(ss.get("practice_focus_section") or ""),
        "level": str(ss.get("level") or ""),
        "mode": str(ss.get("last_practice_mode") or ""),
    }


def persist_music_local_state(st: Any, **extra: Any) -> None:
    """Write disk + cloud session snapshot (Streamlit Cloud survives reboot via cloud)."""
    # Home historical Resume validates owner APIs in an isolated pre-widget stage.
    # Its successful complete state is persisted once, after publication.
    if st.session_state.get("_home_recent_resume_staging"):
        return
    save_reason = str(
        extra.pop("save_reason", None)
        or extra.pop("_persist_reason", None)
        or st.session_state.get("_music_persist_save_reason")
        or "song_edit"
    ).strip() or "song_edit"
    st.session_state.pop("_music_persist_save_reason", None)
    try:
        from music_startup_save_suppression import should_suppress_music_workspace_save, record_startup_save_suppressed

        suppress, why = should_suppress_music_workspace_save(st.session_state, save_reason)
        if suppress:
            record_startup_save_suppressed(st.session_state, why)
            return
    except ImportError:
        pass
    if extra:
        for key, value in extra.items():
            if value:
                st.session_state[key] = str(value)
    try:
        from music_persistent_state import flush_active_song_edits_and_save

        flush_active_song_edits_and_save(st, reason=save_reason)
        return
    except TypeError:
        try:
            from music_persistent_state import flush_active_song_edits_and_save

            flush_active_song_edits_and_save(st, reason="song_edit")
            return
        except ImportError:
            pass
    except ImportError:
        pass
    try:
        from music_persistent_state import autosave_music_state

        autosave_music_state(st)
    except Exception:
        try:
            from music_persistent_state import build_music_disk_state, persist_music_disk_state

            if extra:
                for key, value in extra.items():
                    if value:
                        st.session_state[key] = str(value)
            persist_music_disk_state(st)
        except Exception:
            try:
                from suite_activity_client import save_local_app_state

                payload = build_music_local_state(st)
                for key, value in extra.items():
                    if value:
                        payload[key] = str(value)
                save_local_app_state("music", payload)
            except Exception:
                pass


def _restored_custom_song_bpm(session: Any, pick_key: str, active: dict[str, Any], catalog_guess: Any) -> int:
    """A restored Custom song's tempo: its own saved Backing record, else the song's own tempo; never the Catalog
    card guess, which knows nothing of a Custom song and answered 100 for every one (2026-12-06: Return to Custom
    Song Backing after a jam showed the song's 120 on the slider but played 100)."""
    try:
        rec = session.get("backing_track_state") if hasattr(session, "get") else None
        if isinstance(rec, dict):
            owner = str(rec.get("source_owner") or "").strip()
            song_id = str(active.get("id") or "").strip()
            own = owner == f"custom:{pick_key}" or bool(song_id and owner.startswith("custom:") and owner.endswith("::" + song_id))
            bpm = int(rec.get("backing_track_bpm") or 0) if own else 0
            if 30 <= bpm <= 300:
                return bpm
    except (TypeError, ValueError):
        pass
    try:
        bpm = int(active.get("bpm") or 0)
        if 30 <= bpm <= 300:
            return bpm
    except (TypeError, ValueError):
        pass
    try:
        return int(catalog_guess(active) or 100)
    except Exception:  # noqa: BLE001
        return 100


def apply_saved_custom_pick_key_context(
    st: Any,
    pick_key: str,
    saved: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    saved_display_key: str = "",
) -> bool:
    """Restore a custom:: pick_key from CPL active/saved library after cloud restore."""
    from custom_progression_lab import (
        CPL_ACTIVE_KEY,
        default_active_progression,
        ensure_original_structure,
    )
    from songs.music_source import (
        ACTIVE_MUSIC_SOURCE_KEY,
        SOURCE_CATALOG,
        USER_CATALOG_SOURCE_CHOICE_KEY,
        _ignore_stale_custom_radio_after_catalog_switch,
        custom_pick_key_for,
        custom_selected_song_record,
        explicit_catalog_selection_is_authoritative,
        set_custom_source,
    )

    # Explicit Use Catalog / Catalog epoch outranks a stale disk custom:: core
    # pick (H7: Shape restored then finalize reclaimed My Progression).
    if (
        st.session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)
        or explicit_catalog_selection_is_authoritative(st.session_state)
        or _ignore_stale_custom_radio_after_catalog_switch(st.session_state)
        or str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CATALOG
    ):
        live_pick = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        if live_pick and not live_pick.startswith("custom::"):
            return False
        if str(st.session_state.get("song") or "").strip() and not str(
            st.session_state.get("song") or ""
        ).lower().startswith("my progression"):
            return False
    # Same rule for a genuine Composition activation made after the restore:
    # the stale disk custom:: core pick must not reclaim it on later runs.
    try:
        from songs.music_source import SOURCE_COMPOSITION, explicit_music_source_choice

        live_pick = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        if live_pick.startswith("composition::") and (
            explicit_music_source_choice(st.session_state) == SOURCE_COMPOSITION
        ):
            return False
    except ImportError:
        pass

    suffix = str(pick_key or "").strip().removeprefix("custom::").strip()
    if not suffix:
        return False
    # An explicit Custom selection made in this session outranks a restored pick for ANOTHER song while it is still the
    # live song: the restore must not swap the draft back and leave the new song's tokens on the old song.
    try:
        from songs.music_source import EXPLICIT_CUSTOM_APPLIED_PICK_KEY

        _explicit = str(st.session_state.get(EXPLICIT_CUSTOM_APPLIED_PICK_KEY) or "").strip()
        if _explicit and _explicit != str(pick_key or "").strip():
            _live = st.session_state.get(CPL_ACTIVE_KEY)
            if isinstance(_live, dict) and custom_pick_key_for(_live) == _explicit:
                return False
    except ImportError:
        pass

    active: dict[str, Any] | None = None
    cpl_active = st.session_state.get(CPL_ACTIVE_KEY)
    if isinstance(cpl_active, dict):
        cand = ensure_original_structure(cpl_active)
        if (
            custom_pick_key_for(cand) == pick_key
            or str(cand.get("id") or "").strip() == suffix
            or str(cand.get("name") or "").strip() == suffix
        ):
            active = cand

    if active is None:
        saved_lib = st.session_state.get("cpl_saved_progressions") or {}
        if isinstance(saved_lib, dict):
            def _label_matches(prog_row: Any, key: Any) -> bool:
                return str(key).strip() == suffix or str((prog_row or {}).get("name") or "").strip() == suffix

            _name_hits = sum(
                1 for k, v in saved_lib.items() if isinstance(v, dict) and _label_matches(v, k)
            )
            for name, prog in saved_lib.items():
                if not isinstance(prog, dict):
                    continue
                # A COPY: the draft must never be the stored library record itself.
                cand = ensure_original_structure(copy.deepcopy(prog))
                cand["base_updated_at"] = prog.get("updated_at")
                # The stable id decides. A title is only trusted when exactly one saved song carries it
                # (two songs titled alike must never be chosen by name).
                if (
                    custom_pick_key_for(cand) == pick_key
                    or str(cand.get("id") or "").strip() == suffix
                    or (_name_hits == 1 and _label_matches(cand, name))
                ):
                    active = cand
                    break

    if active is None:
        return False

    # Restoring the ACTIVE Custom song must not replace a different saved song the editor holds (Load selected): that draft is
    # kept; the active-song copy carries the restored song.
    _editor_now, _active_copy = st.session_state.get(CPL_ACTIVE_KEY), st.session_state.get("_active_custom_song_snapshot")
    _keep_editor = bool(
        isinstance(_editor_now, dict) and _editor_now and isinstance(_active_copy, dict) and _active_copy
        and custom_pick_key_for(_active_copy) == pick_key and custom_pick_key_for(_editor_now) != pick_key
    )
    if not _keep_editor:
        st.session_state[CPL_ACTIVE_KEY] = active
        st.session_state["_active_custom_song_snapshot"] = copy.deepcopy(active)
    set_custom_source(st.session_state)
    selected = custom_selected_song_record(active)
    st.session_state[SELECTED_SONG_STATE_KEY] = selected
    st.session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key

    try:
        from active_song_state import write_canonical_active_song_state, gather_active_song_context

        ctx = gather_active_song_context(st.session_state)
        write_canonical_active_song_state(st.session_state, ctx, reason="custom_pick_restore")
    except ImportError:
        pass

    display_key = saved_display_key or str(saved.get("display_key") or "").strip()

    try:
        from custom_progression_lab import cpl_draft_written_key
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        home_key_for_fixed = cpl_draft_written_key(active)
        if is_fixed_practice_key_mode(st.session_state):
            display_key = resolve_practice_concert_key_for_song(
                st.session_state,
                home_key_for_fixed,
                pick_key=pick_key,
                fallback=display_key or home_key_for_fixed,
            )
    except ImportError:
        pass

    if display_key:
        st.session_state[PENDING_DISPLAY_KEY] = display_key
    else:
        try:
            from custom_progression_lab import cpl_draft_written_key

            st.session_state[PENDING_DISPLAY_KEY] = cpl_draft_written_key(active)
        except ImportError:
            pass

    same_custom_backing = False
    try:
        from backing_context import get_backing_context

        live_ctx = get_backing_context(st.session_state)
        if live_ctx is not None and str(getattr(live_ctx, "source", "") or "") == "custom_progression":
            bound = str(
                getattr(live_ctx, "bound_pick_key", "")
                or getattr(live_ctx, "active_song_id", "")
                or ""
            ).strip()
            rev = str(getattr(live_ctx, "custom_revision_id", "") or "").strip()
            same_custom_backing = bool(
                (bound and bound == pick_key) or (rev and rev == suffix)
            )
    except ImportError:
        same_custom_backing = False

    try:
        from custom_progression_lab import cpl_draft_written_key
        from songs.music_source import (
            ACTIVE_SONG_IDENTITY_KEY,
            compute_active_song_identity,
            on_active_song_identity_changed,
        )
        from songs.key_state import invalidate_backing_cache
        from songs.playback_defaults import (
            active_song_sync_id,
            canonical_active_song_bpm,
            default_groove_for_song,
            get_song_default_meter,
            playback_song_id,
        )

        home_key = cpl_draft_written_key(active)
        title = str(selected.get("title") or active.get("name") or "Custom")
        artist = str(selected.get("artist") or "Custom progression")
        # The same playback id / sync id as choosing the song (commit_custom_active_song); without the song's name and
        # revision every Custom song shared the sync id "cpl::custom" and its slider key.
        _pid = playback_song_id(
            is_custom=True,
            song_title=title,
            song_artist=artist,
            custom_name=str(active.get("name", "") or ""),
            custom_revision=str(active.get("id", "") or ""),
        )
        _sync_id = active_song_sync_id(pick_key=pick_key, playback_song_id=_pid, is_custom=True)
        if same_custom_backing:
            # Refresh/reboot of the same Custom Backing visit is not a new song
            # selection — force_reset would expire Current BPM (104 → source default).
            st.session_state[ACTIVE_SONG_IDENTITY_KEY] = compute_active_song_identity(
                pick_key=pick_key,
                title=title,
                artist=artist,
                original_key=home_key,
                is_custom=True,
                custom_revision=str(active.get("id") or "").strip(),
            )
        else:
            on_active_song_identity_changed(
                st,
                pick_key=pick_key,
                title=title,
                artist=artist,
                original_key=home_key,
                is_custom=True,
                sync_id=_sync_id,
                default_bpm=_restored_custom_song_bpm(st.session_state, pick_key, active, canonical_active_song_bpm),
                default_groove=default_groove_for_song(active, infer_fn=lambda _rec, _fb: "Auto"),
                default_meter=get_song_default_meter(active),
                display_key=display_key or home_key,
                custom_revision=str(active.get("id") or "").strip(),
                invalidate_backing=invalidate_backing_cache,
                force_reset=True,
            )
    except Exception:
        pass

    st.session_state[SUITE_LOCAL_STATE_RESTORED_KEY] = True
    try:
        from music_persistent_state import clear_music_ephemeral_default_song

        clear_music_ephemeral_default_song(st.session_state)
    except ImportError:
        pass
    return True


def apply_saved_music_context(
    st: Any,
    saved: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
    apply_studio_page: bool = True,
    skip_catalog_pick_key: bool = False,
) -> bool:
    """Apply pick_key, instrument, studio page, and related fields from a snapshot dict."""
    if not isinstance(saved, dict) or not saved:
        return False

    saved_display_key = str(saved.get("display_key") or "").strip()
    try:
        from practice_setup_globals import (
            get_active_instrument,
            set_active_focus,
            set_active_instrument,
            set_active_level,
            valid_focus_for,
        )
        from studio_nav_history import STUDIO_PAGE_IDS

        instrument = str(saved.get("instrument") or "").strip()
        if instrument:
            set_active_instrument(st.session_state, instrument)

        level = str(saved.get("level") or "").strip()
        if level:
            set_active_level(st.session_state, level)

        focus = str(saved.get("focus") or "").strip()
        if focus:
            set_active_focus(
                st.session_state,
                valid_focus_for(get_active_instrument(st.session_state), focus),
            )

        if apply_studio_page:
            page = str(saved.get("studio_page") or saved.get("page") or "").strip()
            if page in STUDIO_PAGE_IDS:
                st.session_state["studio_page"] = page

        section = str(saved.get("practice_focus_section") or "").strip()
        if section:
            st.session_state["practice_focus_section"] = section

        mode = str(saved.get("mode") or "").strip()
        if mode:
            st.session_state["last_practice_mode"] = mode
    except Exception:
        pass

    pick_key = str(saved.get("pick_key") or "").strip()
    if not pick_key:
        title = str(saved.get("song") or "").strip()
        if title:
            pick_key = _recover_pick_key_by_title(
                {"title": title, "artist": str(saved.get("artist") or "")},
                song_picker_catalog,
            ) or ""

    if not pick_key:
        return False

    if pick_key.startswith("custom::"):
        return apply_saved_custom_pick_key_context(
            st,
            pick_key,
            saved,
            song_picker_catalog=song_picker_catalog,
            song_library=song_library,
            saved_display_key=saved_display_key,
        )

    if pick_key.startswith("composition::"):
        try:
            from composition_songs_bridge import (
                activate_composition_by_pick_key,
                ensure_composition_library_hydrated,
            )

            ensure_composition_library_hydrated(st.session_state)
            # Seed Practice Key store BEFORE activate/commit so force_reset
            # resolves E (not original C) for this composition pick.
            if saved_display_key:
                try:
                    from songs.practice_key_state import set_practice_concert_key

                    set_practice_concert_key(
                        st.session_state,
                        saved_display_key,
                        pick_key=pick_key,
                    )
                except ImportError:
                    pass
                st.session_state[PENDING_DISPLAY_KEY] = saved_display_key
            # Snapshot restore, not an explicit activation: keep the saved key.
            ok = activate_composition_by_pick_key(st, pick_key, restore=True)
            if ok and saved_display_key:
                st.session_state[PENDING_DISPLAY_KEY] = saved_display_key
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(
                        st.session_state,
                        saved_display_key,
                        widget_safe=True,
                        st_like=st,
                    )
                except ImportError:
                    st.session_state["display_key"] = saved_display_key
                    st.session_state["concert_key"] = saved_display_key
            return bool(ok)
        except ImportError:
            return False

    if skip_catalog_pick_key:
        return True

    # Explicit Custom Set-as-Active outranks a stale catalog snapshot on disk/cloud.
    try:
        from songs.music_source import explicit_custom_activation_is_authoritative

        if explicit_custom_activation_is_authoritative(st.session_state):
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="apply_saved_music_context_blocked",
                    reason="stale_catalog_snapshot",
                    new_pick=pick_key,
                )
            except ImportError:
                pass
            return False
    except ImportError:
        pass

    resolved = resolve_pick_key(pick_key, song_picker_catalog=song_picker_catalog)
    target = resolved or pick_key
    genre, label = parse_pick_key(target)
    in_catalog = (
        genre in song_picker_catalog
        and label in song_picker_catalog[genre]
    )

    if resolved or in_catalog:
        try:
            from songs.key_state import resolve_restore_display_key

            restore_dk = resolve_restore_display_key(
                st.session_state,
                override=saved_display_key,
                pick_key=target,
            )
            apply_pick_key(
                st,
                target,
                song_picker_catalog,
                song_library=song_library,
                skip_activity_log=True,
                origin="recovery",
                display_key_override=restore_dk or None,
            )
        except Exception:
            return False
        if instrument:
            set_active_instrument(st.session_state, instrument)
        if level:
            set_active_level(st.session_state, level)
        if focus:
            set_active_focus(
                st.session_state,
                valid_focus_for(get_active_instrument(st.session_state), focus),
            )
        if saved_display_key:
            st.session_state[PENDING_DISPLAY_KEY] = saved_display_key
        elif restore_dk:
            st.session_state[PENDING_DISPLAY_KEY] = restore_dk
        return True

    by_title = _recover_pick_key_by_title(
        {
            "title": str(saved.get("song") or ""),
            "artist": str(saved.get("artist") or ""),
        },
        song_picker_catalog,
    )
    if by_title:
        try:
            from songs.key_state import resolve_restore_display_key

            restore_dk = resolve_restore_display_key(
                st.session_state,
                override=saved_display_key,
                pick_key=by_title,
            )
            apply_pick_key(
                st,
                by_title,
                song_picker_catalog,
                song_library=song_library,
                skip_activity_log=True,
                origin="recovery",
                display_key_override=restore_dk or None,
            )
        except Exception:
            return False
        if instrument:
            set_active_instrument(st.session_state, instrument)
        if level:
            set_active_level(st.session_state, level)
        if focus:
            set_active_focus(
                st.session_state,
                valid_focus_for(get_active_instrument(st.session_state), focus),
            )
        if saved_display_key:
            st.session_state[PENDING_DISPLAY_KEY] = saved_display_key
        elif restore_dk:
            st.session_state[PENDING_DISPLAY_KEY] = restore_dk
        return True

    label = str(saved.get("song") or pick_key).strip() or "your last song"
    st.session_state[PICK_KEY_RECOVERY_NOTICE_KEY] = (
        f'Your last session song (“{label}”) is no longer available; showing the default catalog song.'
    )
    return False


def restore_saved_app_state_once(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
) -> None:
    """Restore last saved musician context once per browser session."""
    if st.session_state.get(SUITE_LOCAL_STATE_RESTORED_KEY):
        return
    st.session_state[SUITE_LOCAL_STATE_RESTORED_KEY] = True

    try:
        from suite_activity_client import load_local_app_state

        saved = load_local_app_state("music")
    except Exception:
        return

    apply_saved_music_context(
        st,
        saved,
        song_picker_catalog=song_picker_catalog,
        song_library=song_library,
    )


def sync_matching_song_dropdown_before_widget(
    st: Any,
    pick_options: list[str],
    fallback_pk: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Align the dropdown widget with ``ACTIVE_CATALOG_PICK_KEY`` before it is drawn.

    When the live active song is in the filtered options, keep it selected.
    When it is not, show a placeholder instead of silently selecting the first
    filtered result (so click/Enter on that result is a real selection).
    Never assign ``matching_song_dropdown`` after the selectbox exists — use pending
    values applied on the next run only. Never store ``custom::`` in the catalog
    selectbox — Streamlit ignores option clicks when the session value is not in
    ``pick_options``.
    """
    if not pick_options:
        return fallback_pk

    def _visual_catalog_option(candidate: str) -> str:
        visual = str(candidate or "").strip()
        if visual.startswith("custom::") or visual not in pick_options:
            visual = fallback_pk if fallback_pk in pick_options else pick_options[0]
        return visual

    live_pk = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    dropdown = str(st.session_state.get("matching_song_dropdown") or "").strip()
    try:
        from creative_key_sync import is_creative_catalog_pick_frozen

        if is_creative_catalog_pick_frozen(st.session_state) and live_pk:
            if (
                live_pk not in pick_options
                and song_picker_catalog
                and resolve_pick_key(live_pk, song_picker_catalog=song_picker_catalog)
            ):
                pick_options.insert(0, live_pk)
            if not str(live_pk).startswith("custom::"):
                st.session_state["matching_song_dropdown"] = live_pk
                return live_pk if live_pk in pick_options else live_pk
    except ImportError:
        pass
    # A stale ``matching_song_dropdown`` widget value must never overwrite a
    # valid canonical ``live_pk`` -- only the reverse (project canonical onto
    # the widget, below) is legitimate. This used to also fire whenever
    # ``is_active_song_locally_dirty()`` was true, which conflates two
    # unrelated things: "the active song has a pending local edit to
    # persist" (e.g. a chart tweak) vs. "trust this page's dropdown widget
    # over the canonical active-song identity". A Practice Key change also
    # marks the active song dirty (it needs its own persistence flush) but
    # is not a song-identity change at all, so visiting Songs afterward
    # with a dirty flag still set (dirty clears only on the next successful
    # autosave, which can lag or fail, e.g. with cloud sync unavailable)
    # could silently reverse-sync canonical identity to whatever stale
    # title the dropdown widget last happened to hold -- reproduced and
    # confirmed via direct instrumentation. Only fall back to the widget
    # when there is truly no canonical pick to project from.
    if (
        song_picker_catalog
        and dropdown
        and dropdown in pick_options
        and dropdown != live_pk
        and not live_pk
        and resolve_pick_key(dropdown, song_picker_catalog=song_picker_catalog)
        and not st.session_state.get(PENDING_MATCHING_SONG_DROPDOWN)
    ):
        sync_catalog_pick_identity(st.session_state, dropdown, song_picker_catalog)
        live_pk = dropdown

    if live_pk and live_pk not in pick_options and song_picker_catalog:
        if resolve_pick_key(live_pk, song_picker_catalog=song_picker_catalog):
            pick_options.insert(0, live_pk)

    fallback = fallback_pk if fallback_pk in pick_options else pick_options[0]
    active = live_pk or fallback
    if active not in pick_options:
        # Never silently promote pick_options[0] (often an unrelated catalog song
        # like Say) when live identity is a custom:: *preview* while Catalog still
        # owns Global Active (H5 after SBI Custom). Real Custom Global Active keeps
        # its custom:: pick.
        restored = ""
        custom_owns = False
        try:
            from songs.music_source import is_custom_progression, custom_progression_is_active

            custom_owns = bool(
                is_custom_progression(st.session_state) or custom_progression_is_active(st.session_state)
            )
        except ImportError:
            custom_owns = live_pk.startswith("custom::")
        # Prefer remembered Catalog / Global Active title over arbitrary first option
        # whenever the live pick is missing/invalid — including empty after Custom→Catalog.
        if not custom_owns:
            try:
                from songs.music_source import (
                    CATALOG_BEFORE_CUSTOM_KEY,
                    LAST_CATALOG_STATE_KEY,
                    restore_catalog_identity_from_snapshot,
                )

                if restore_catalog_identity_from_snapshot(st.session_state):
                    restored = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
                if not restored:
                    for snap_key in (LAST_CATALOG_STATE_KEY, CATALOG_BEFORE_CUSTOM_KEY, "catalog_session"):
                        raw = st.session_state.get(snap_key)
                        if isinstance(raw, dict):
                            pk = str(raw.get("pick_key") or "").strip()
                            if (
                                pk
                                and not pk.startswith("custom::")
                                and not pk.startswith("composition::")
                                and (
                                    pk in pick_options
                                    or (
                                        song_picker_catalog
                                        and resolve_pick_key(pk, song_picker_catalog=song_picker_catalog)
                                    )
                                )
                            ):
                                restored = pk
                                break
                if not restored:
                    title = str(
                        st.session_state.get("active_song_title")
                        or st.session_state.get("song")
                        or ""
                    ).strip()
                    if title and song_picker_catalog:
                        from song_catalog import format_pick_key

                        for genre, songs in (song_picker_catalog or {}).items():
                            if not isinstance(songs, dict):
                                continue
                            for song_name in songs:
                                label = str(song_name)
                                if (
                                    label.split(" — ")[0].strip().lower() == title.lower()
                                    or title.lower() in label.lower()
                                ):
                                    cand = format_pick_key(genre, song_name)
                                    if cand in pick_options or resolve_pick_key(
                                        cand, song_picker_catalog=song_picker_catalog
                                    ):
                                        restored = cand
                                        break
                            if restored:
                                break
            except ImportError:
                pass
        if restored:
            if restored not in pick_options:
                pick_options.insert(0, restored)
            active = restored
            try:
                from songs.music_source import set_catalog_source

                set_catalog_source(st.session_state)
            except ImportError:
                pass
        elif live_pk and song_picker_catalog and resolve_pick_key(
            live_pk, song_picker_catalog=song_picker_catalog
        ):
            pick_options.insert(0, live_pk)
            active = live_pk
        elif custom_owns and live_pk.startswith("custom::"):
            # Keep custom:: identity even when absent from catalog dropdown options.
            active = live_pk
        else:
            # Absolute last resort only when no remembered Catalog identity exists.
            active = fallback
        if active in pick_options or (custom_owns and str(active).startswith("custom::")):
            try:
                from music_state_writes import WriteOrigin, guarded_session_set

                guarded_session_set(
                    st.session_state,
                    ACTIVE_CATALOG_PICK_KEY,
                    active,
                    origin=WriteOrigin.WIDGET_SYNC,
                    writer="sync_matching_song_dropdown_before_widget",
                )
            except ImportError:
                st.session_state[ACTIVE_CATALOG_PICK_KEY] = active

    pending = st.session_state.pop(PENDING_MATCHING_SONG_DROPDOWN, None)
    if pending and is_select_song_placeholder(pending):
        pending = None
    widget = str(st.session_state.get("matching_song_dropdown") or "").strip()
    committed = str(st.session_state.get(EXPLICIT_CATALOG_PICK_COMMITTED_KEY) or "").strip()
    catalog_active = str(active or live_pk or "").strip()
    if (
        catalog_active
        and catalog_active in pick_options
        and not catalog_active.startswith("custom::")
        and not catalog_active.startswith("composition::")
    ):
        if pending in pick_options:
            if pending == catalog_active or pending == committed:
                st.session_state["matching_song_dropdown"] = pending
            elif widget in pick_options and widget != pending:
                # Keep the visible picker value. Stale pending is often first_valid
                # Say and must not overwrite an explicit Shape click.
                _trace_explicit_pick(
                    st.session_state,
                    event="sync_keep_widget",
                    widget=widget,
                    pending=pending,
                    active=catalog_active,
                )
            else:
                st.session_state["matching_song_dropdown"] = pending
        else:
            # No explicit pending pick is in flight -- the dropdown must
            # project the canonical active song. Assign it on EVERY draw, even
            # when the stored value already equals ``catalog_active``:
            # Streamlit only sends a selectbox's value to the browser when its
            # key was assigned in the current run. After the picker is
            # unmounted (another page) and redrawn, skipping this assignment
            # lets the browser rebuild the widget at its default option, and
            # the next unrelated interaction reports that option as a user
            # change -- firing ``_on_song_dropdown_change`` and committing a
            # song the user never picked.
            st.session_state["matching_song_dropdown"] = catalog_active
        return catalog_active

    if str(active).startswith("custom::") or str(live_pk).startswith("custom::"):
        if pending in pick_options:
            if pending == committed:
                st.session_state["matching_song_dropdown"] = pending
            elif widget in pick_options and widget != pending:
                _trace_explicit_pick(
                    st.session_state,
                    event="sync_keep_widget",
                    widget=widget,
                    pending=pending,
                    active=active,
                )
            else:
                st.session_state["matching_song_dropdown"] = pending
        elif st.session_state.get("matching_song_dropdown") not in pick_options:
            st.session_state["matching_song_dropdown"] = _visual_catalog_option(active)
        return active

    # Active song is outside this filter — do not pretend the first result is selected.
    if SELECT_SONG_PLACEHOLDER not in pick_options:
        pick_options.insert(0, SELECT_SONG_PLACEHOLDER)
    if pending in pick_options and not is_select_song_placeholder(pending):
        st.session_state["matching_song_dropdown"] = pending
    else:
        st.session_state["matching_song_dropdown"] = SELECT_SONG_PLACEHOLDER
    return live_pk or fallback_pk


def _label_for_library_entry(genre: str, title: str, song_library: dict) -> str:
    artist = song_library[genre][title]["artist"]
    return f"{title} — {artist}"


def resolve_library_song_data(
    song_library: dict[str, dict[str, dict]],
    *,
    genre: str,
    title: str,
    artist: str,
    fallback: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Resolve a catalog row from SONG_LIBRARY without title-only collisions.

    SONG_LIBRARY is keyed by title per genre; duplicate titles (e.g. two
    "Autumn Leaves" rows) must match artist or fall back to the picker row.
    """
    lib_row = (song_library.get(genre) or {}).get(title)
    if lib_row is not None and str(lib_row.get("artist") or "") == str(artist or ""):
        return lib_row
    if fallback is not None:
        return fallback
    return lib_row if lib_row is not None else {}


def load_catalog_song_record_by_pick_key(
    pick_key: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]],
) -> tuple[str, str, dict] | None:
    """Load complete catalog song_data for a pick key (genre, title, record)."""
    resolved = resolve_pick_key(pick_key, song_picker_catalog=song_picker_catalog)
    if not resolved:
        return None
    genre, label = parse_pick_key(resolved)
    built = _build_library_from_picker(genre, label, song_picker_catalog, song_library)
    if not built:
        return None
    title, song_data = built
    return genre, title, song_data


def _build_library_from_picker(
    genre: str,
    label: str,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]],
) -> tuple[str, dict] | None:
    """Resolve (title, song_data) from picker keys, with library fallback."""
    picker = (song_picker_catalog.get(genre) or {}).get(label)
    if not picker:
        return None
    title = picker["title"]
    artist = str(picker.get("artist") or "")
    song_data = resolve_library_song_data(
        song_library,
        genre=genre,
        title=title,
        artist=artist,
        fallback=picker,
    )
    return title, song_data


def _recover_pick_key_by_title(
    sel: dict[str, Any],
    song_picker_catalog: dict[str, dict[str, dict]],
) -> str | None:
    """Match a stale session row by stored title (and artist when unique)."""
    title = str(sel.get("title") or "").strip()
    artist = str(sel.get("artist") or "").strip()
    if not title:
        return None

    if artist:
        for g, labels in song_picker_catalog.items():
            for lab, data in labels.items():
                if data.get("title") == title and str(data.get("artist") or "") == artist:
                    return format_pick_key(g, lab)

    matches: list[str] = []
    for g, labels in song_picker_catalog.items():
        for lab, data in labels.items():
            if data.get("title") == title:
                matches.append(format_pick_key(g, lab))
    if len(matches) == 1:
        return matches[0]
    return None


def ensure_master_song_initialized(
    st: Any,
    *,
    all_records: list[dict[str, Any]],
    song_library: dict[str, dict[str, dict]],
    song_picker_catalog: dict[str, dict[str, dict]],
    origin: str = "default",
) -> None:
    """Pick a default song once; migrate legacy sidebar session keys if present."""
    ss = st.session_state
    try:
        from active_song_workspace_restore import should_defer_default_master_song_init

        if should_defer_default_master_song_init(ss):
            ss["_music_skip_master_song_init_reason"] = "cloud_song_pending_apply"
            return
    except ImportError:
        pass
    sel = ss.get(SELECTED_SONG_STATE_KEY) or {}
    if isinstance(sel, dict) and sel.get("pick_key"):
        return

    pending_pk = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if pending_pk and resolve_pick_key(pending_pk, song_picker_catalog=song_picker_catalog):
        apply_pick_key(
            st,
            pending_pk,
            song_picker_catalog,
            song_library=song_library,
            skip_activity_log=True,
            persist=False,
            origin=origin,
        )
        return

    if (
        SELECTED_SONG_STATE_KEY in st.session_state
        and st.session_state[SELECTED_SONG_STATE_KEY]
        and st.session_state[SELECTED_SONG_STATE_KEY].get("pick_key")
    ):
        return

    # Migrate from pre-refactor keys
    legacy_g = st.session_state.get("active_genre")
    legacy_t = st.session_state.get("active_song_title")
    if (
        legacy_g
        and legacy_t
        and legacy_g in song_library
        and legacy_t in song_library[legacy_g]
    ):
        label = _label_for_library_entry(legacy_g, legacy_t, song_library)
        if legacy_g in song_picker_catalog and label in song_picker_catalog[legacy_g]:
            apply_pick_key(st, format_pick_key(legacy_g, label), song_picker_catalog, persist=False, origin=origin)
            return

    r0 = all_records[0]
    label0 = f"{r0['title']} — {r0['artist']}"
    pk = format_pick_key(r0["genre"], label0)
    try:
        from songs.music_source import CATALOG_DEFAULT_INIT_PICK_KEY

        st.session_state[CATALOG_DEFAULT_INIT_PICK_KEY] = pk
    except ImportError:
        st.session_state["_catalog_default_init_pick_key"] = pk
    apply_pick_key(st, pk, song_picker_catalog, persist=False, origin=origin)
    st.session_state["_music_default_song_ephemeral"] = True


def activate_custom_by_pick_key(
    st: Any,
    pick_key: str,
    *,
    invalidate_backing=None,
) -> dict[str, Any] | None:
    """Load a saved Custom song by ``custom::`` pick_key and commit it as active."""
    from custom_progression_lab import (
        CPL_ACTIVE_KEY,
        default_active_progression,
        ensure_original_structure,
    )
    from songs.music_source import (
        commit_custom_active_song,
        custom_pick_key_for,
    )

    pk = str(pick_key or "").strip()
    if not pk.startswith("custom::"):
        return None
    suffix = pk.removeprefix("custom::").strip()
    if not suffix:
        return None

    active: dict[str, Any] | None = None
    cpl_active = st.session_state.get(CPL_ACTIVE_KEY)
    if isinstance(cpl_active, dict):
        cand = ensure_original_structure(cpl_active)
        if (
            custom_pick_key_for(cand) == pk
            or str(cand.get("id") or "").strip() == suffix
            or str(cand.get("name") or "").strip() == suffix
        ):
            active = cand

    if active is None:
        saved_lib = st.session_state.get("cpl_saved_progressions") or {}
        if isinstance(saved_lib, dict):
            for name, prog in saved_lib.items():
                if not isinstance(prog, dict):
                    continue
                cand = ensure_original_structure(prog)
                if (
                    custom_pick_key_for(cand) == pk
                    or str(name).strip() == suffix
                    or str(cand.get("id") or "").strip() == suffix
                    or str(cand.get("name") or "").strip() == suffix
                ):
                    active = cand
                    break

    if active is None:
        # Soft restore path may still sync identity without a full commit.
        ok = apply_saved_custom_pick_key_context(
            st,
            pk,
            {},
            song_picker_catalog={},
        )
        if not ok:
            return None
        restored = st.session_state.get(CPL_ACTIVE_KEY)
        return restored if isinstance(restored, dict) else None

    if invalidate_backing is None:
        try:
            from songs.key_state import invalidate_backing_cache

            invalidate_backing = invalidate_backing_cache
        except ImportError:
            invalidate_backing = lambda _st: None

    return commit_custom_active_song(
        st,
        active,
        invalidate_backing=invalidate_backing,
    )


def activate_active_song_by_pick_key(
    st: Any,
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    song_library: dict[str, dict[str, dict]] | None = None,
    invalidate_backing=None,
    origin: str = "user",
) -> dict[str, Any]:
    """Canonical active-song activation for Catalog, Custom, and Composition pick_keys.

    Karaoke and setlist click handlers must use this instead of bare
    ``apply_pick_key`` so ``custom::`` / ``composition::`` ownership is not
    silently ignored (catalog-only lookup).
    """
    pk = str(pick_key or "").strip()
    if not pk:
        existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
        return existing if isinstance(existing, dict) else {}

    if pk.startswith("custom::"):
        activated = activate_custom_by_pick_key(
            st,
            pk,
            invalidate_backing=invalidate_backing,
        )
        if isinstance(activated, dict):
            sel = st.session_state.get(SELECTED_SONG_STATE_KEY)
            return sel if isinstance(sel, dict) else {"pick_key": pk}
        return {}

    if pk.startswith("composition::"):
        try:
            from composition_songs_bridge import activate_composition_by_pick_key

            ok = activate_composition_by_pick_key(
                st,
                pk,
                invalidate_backing=invalidate_backing,
            )
        except ImportError:
            ok = False
        if ok:
            sel = st.session_state.get(SELECTED_SONG_STATE_KEY)
            return sel if isinstance(sel, dict) else {"pick_key": pk}
        return {}

    return apply_pick_key(
        st,
        pk,
        song_picker_catalog,
        song_library=song_library,
        origin=origin,
        persist=not st.session_state.get("_home_recent_resume_staging"),
        skip_activity_log=bool(st.session_state.get("_home_recent_resume_staging")),
    )


def apply_pick_key(
    st: Any,
    pick_key: str,
    song_picker_catalog: dict[str, dict[str, dict]],
    *,
    song_library: dict[str, dict[str, dict]] | None = None,
    skip_activity_log: bool = False,
    persist: bool = True,
    origin: str = "user",
    display_key_override: str | None = None,
) -> dict[str, Any]:
    try:
        from music_state_writes import WriteOrigin, may_write_contested, record_state_write_trace

        origin_enum = WriteOrigin(origin)
    except ImportError:
        origin_enum = None
        may_write_contested = None  # type: ignore[assignment,misc]
        record_state_write_trace = None  # type: ignore[assignment,misc]

    resolved = resolve_pick_key(pick_key, song_picker_catalog=song_picker_catalog)
    if not resolved:
        existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
        if isinstance(existing, dict) and existing.get("title"):
            return existing
        fallback = first_valid_pick_key(song_picker_catalog)
        if fallback:
            resolved = fallback
        else:
            return {}
    pick_key = resolved
    catalog_pick = not str(pick_key).startswith("custom::")
    raw_custom_owns = False
    explicit_catalog_switch = False
    # Explicit Custom ownership outranks accidental catalog apply (Say / first_valid
    # / widget lag) so reload cannot restamp _catalog_before_custom_state.
    # Explicit Use Catalog / Songs dropdown stamps USER_CATALOG + catalog epoch
    # before apply_pick_key (begin_explicit_catalog_selection).
    try:
        from songs.music_source import (
            ACTIVE_MUSIC_SOURCE_KEY,
            CATALOG_BEFORE_CUSTOM_LOCK_KEY,
            EXPLICIT_CATALOG_SELECTION_EPOCH_KEY,
            EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY,
            PENDING_CATALOG_FROM_PICKER_KEY,
            SOURCE_CUSTOM,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            CATALOG_PICKER_PENDING_EXPLICIT_KEY,
            explicit_catalog_selection_is_authoritative,
            explicit_custom_activation_is_authoritative,
        )

        raw_custom_owns = bool(
            str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
            == SOURCE_CUSTOM
            or str(st.session_state.get("song") or "")
            .strip()
            .lower()
            .startswith("my progression")
            or str(st.session_state.get("active_song_title") or "")
            .strip()
            .lower()
            .startswith("my progression")
            or str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "")
            .strip()
            .startswith("custom::")
            or (
                isinstance(st.session_state.get("active_song_state"), dict)
                and str(
                    (st.session_state.get("active_song_state") or {}).get("music_source")
                    or ""
                ).strip()
                == SOURCE_CUSTOM
            )
        )
        lock_pk = str(st.session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
        restoring_locked_catalog = bool(
            catalog_pick
            and lock_pk
            and str(pick_key).strip() == lock_pk
            and (
                # Lock alone must not defeat Custom — only an explicit Catalog
                # transition (Use Catalog / radio) may restore the locked pick (E5).
                st.session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                or explicit_catalog_selection_is_authoritative(st.session_state)
                or st.session_state.get(PENDING_CATALOG_FROM_PICKER_KEY)
            )
        )
        explicit_catalog_switch = bool(
            restoring_locked_catalog
            or st.session_state.get(PENDING_CATALOG_FROM_PICKER_KEY)
            or st.session_state.get(CATALOG_PICKER_PENDING_EXPLICIT_KEY)
            or (
                st.session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                and explicit_catalog_selection_is_authoritative(st.session_state)
            )
            or (
                # switch_to_catalog_from_custom stamps catalog epoch then apply_pick
                explicit_catalog_selection_is_authoritative(st.session_state)
                and not explicit_custom_activation_is_authoritative(st.session_state)
            )
        )
        if restoring_locked_catalog:
            # Selecting the locked Catalog→Custom return target is Use Catalog.
            try:
                import time as _time

                st.session_state[EXPLICIT_CATALOG_SELECTION_EPOCH_KEY] = float(_time.time())
            except Exception:
                st.session_state[EXPLICIT_CATALOG_SELECTION_EPOCH_KEY] = 1.0
            st.session_state[USER_CATALOG_SOURCE_CHOICE_KEY] = True
            st.session_state.pop(EXPLICIT_CUSTOM_ACTIVATION_EPOCH_KEY, None)
            st.session_state.pop(CATALOG_BEFORE_CUSTOM_LOCK_KEY, None)
        if catalog_pick and raw_custom_owns and not explicit_catalog_switch:
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="apply_pick_key_blocked",
                    reason=f"custom_owns_global origin={origin}",
                    new_pick=str(pick_key or ""),
                )
            except ImportError:
                pass
            existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
            return existing if isinstance(existing, dict) else {}

        if (
            explicit_custom_activation_is_authoritative(st.session_state)
            and origin in ("restore", "recovery")
            and catalog_pick
        ):
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="apply_pick_key_blocked",
                    reason=f"origin={origin}",
                    new_pick=str(pick_key or ""),
                )
            except ImportError:
                pass
            existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
            return existing if isinstance(existing, dict) else {}
    except ImportError:
        pass
    prev = st.session_state.get(_LAST_PICK_KEY)
    if origin_enum is not None and may_write_contested is not None:
        if prev and prev != pick_key and not may_write_contested(
            st.session_state, origin_enum, ACTIVE_CATALOG_PICK_KEY
        ):
            if record_state_write_trace is not None:
                record_state_write_trace(
                    st.session_state,
                    key=ACTIVE_CATALOG_PICK_KEY,
                    origin=origin_enum,
                    writer="apply_pick_key",
                    value=pick_key,
                    blocked=True,
                )
            existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
            return existing if isinstance(existing, dict) else {}
    if (
        prev
        and prev != pick_key
        and not str(prev).startswith("custom::")
        and not str(pick_key).startswith("custom::")
    ):
        try:
            from songs.music_source import snapshot_current_catalog_state

            snapshot_current_catalog_state(st.session_state)
        except ImportError:
            pass
    genre, label = parse_pick_key(pick_key)
    if genre not in song_picker_catalog or label not in song_picker_catalog[genre]:
        existing = st.session_state.get(SELECTED_SONG_STATE_KEY)
        return existing if isinstance(existing, dict) else {}
    data = song_picker_catalog[genre][label]
    selected_payload = {
        "pick_key": pick_key,
        "title": data["title"],
        "artist": data["artist"],
        "genre": genre,
        "label": label,
        "key": data.get("key") or "",
    }
    data_sections = data.get("sections")
    if isinstance(data_sections, dict) and data_sections:
        selected_payload["sections"] = {
            str(name): [str(c) for c in chords if str(c).strip()]
            for name, chords in data_sections.items()
            if isinstance(chords, list)
        }
    st.session_state[SELECTED_SONG_STATE_KEY] = selected_payload
    prev = st.session_state.get(_LAST_PICK_KEY)
    st.session_state[_LAST_PICK_KEY] = pick_key
    st.session_state["active_genre"] = genre
    st.session_state["active_song_title"] = data["title"]
    is_restore = origin in ("recovery", "restore")
    pick_changed = prev is not None and prev != pick_key
    if pick_changed:
        # Before anything reassigns it, the live key is still the previous song's (user, 2026-11-29).
        try:
            from songs.practice_key_state import note_song_change_live_key

            note_song_change_live_key(st.session_state, str(prev or ""), pick_key)
        except ImportError:
            pass
    catalog_owner_switch = bool(catalog_pick and raw_custom_owns)
    live_now = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    fresh_catalog = bool(
        not is_restore
        and not str(pick_key).startswith("custom::")
        and (
            st.session_state.get("_explicit_catalog_fresh_activation")
            or st.session_state.get("_pending_catalog_fresh_activation_after_specialized")
        )
    )
    apply_catalog_identity = bool(
        prev != pick_key or catalog_owner_switch or fresh_catalog or live_now != pick_key
    )
    if apply_catalog_identity:
        try:
            from picker_song_editor import (
                PICKER_EDITOR_NOTICE_KEY,
                PICKER_EDITOR_OPEN_KEY,
                PICKER_EDITOR_SONG_KEY,
                picker_editor_closes_for_song,
            )

            # Re-applying the song already being edited (owner switch, fresh
            # flag, pick-format drift) must not close the open editor mid-typing.
            if picker_editor_closes_for_song(st.session_state, pick_key, previous_pick=str(prev or "")):
                st.session_state[PICKER_EDITOR_OPEN_KEY] = False
                st.session_state.pop(PICKER_EDITOR_NOTICE_KEY, None)
                st.session_state.pop(PICKER_EDITOR_SONG_KEY, None)
                st.session_state["chart_edit_mode"] = False
        except Exception:
            pass
        # Assign live pick BEFORE set_catalog_source/sync so catalog_session
        # captures Shape (not stale Say leftover in BEFORE/LAST).
        st.session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key
        st.session_state[PENDING_MATCHING_SONG_DROPDOWN] = pick_key
        if str(pick_key).startswith("custom::"):
            from songs.music_source import USER_CATALOG_SOURCE_CHOICE_KEY, set_custom_source

            st.session_state.pop(USER_CATALOG_SOURCE_CHOICE_KEY, None)
            set_custom_source(st.session_state)
        else:
            from songs.music_source import begin_explicit_catalog_selection, set_catalog_source

            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    st.session_state,
                    writer="apply_pick_key",
                    reason=str(origin or ""),
                    new_pick=str(pick_key or ""),
                )
            except ImportError:
                pass
            if not is_restore:
                begin_explicit_catalog_selection(st.session_state)
            set_catalog_source(st.session_state)
        lib_record = data
        if song_library is not None:
            lib_record = resolve_library_song_data(
                song_library,
                genre=genre,
                title=str(data.get("title") or ""),
                artist=str(data.get("artist") or ""),
                fallback=data,
            )
        lib_sections = lib_record.get("sections") if isinstance(lib_record, dict) else None
        if isinstance(lib_sections, dict) and lib_sections:
            live_sel = dict(st.session_state.get(SELECTED_SONG_STATE_KEY) or selected_payload)
            live_sel["sections"] = {
                str(name): [str(c) for c in chords if str(c).strip()]
                for name, chords in lib_sections.items()
                if isinstance(chords, list)
            }
            if lib_record.get("key"):
                live_sel["key"] = str(lib_record.get("key") or live_sel.get("key") or "")
            st.session_state[SELECTED_SONG_STATE_KEY] = live_sel
        original_key = str(lib_record.get("key") or data.get("key") or "C").strip() or "C"
        default_bpm = canonical_active_song_bpm(lib_record)
        from songs.playback_defaults import default_groove_for_song, get_song_default_meter

        default_groove = default_groove_for_song(lib_record, infer_fn=lambda _rec, _fb: "Auto")
        default_meter = get_song_default_meter(lib_record)
        _pid = playback_song_id(
            is_custom=False,
            song_title=data["title"],
            song_artist=data.get("artist", ""),
        )
        _sync_id = active_song_sync_id(pick_key=pick_key, playback_song_id=_pid, is_custom=False)
        from songs.key_state import resolve_restore_display_key
        from songs.music_source import on_active_song_identity_changed

        restore_display_key = ""
        if is_restore:
            restore_display_key = resolve_restore_display_key(
                st.session_state,
                override=str(display_key_override or "").strip(),
                pick_key=pick_key,
            )
        effective_display_key = (
            restore_display_key if (is_restore and restore_display_key) else original_key
        )
        user_song_change = bool((pick_changed or catalog_owner_switch or fresh_catalog) and not is_restore)
        # Rule A (user, 2026-11-29): a pick made in a song-selection screen is a selection even when it is the same
        # song again, and it starts at the Original Key over a key saved earlier. A restore never is one.
        try:
            from songs.practice_key_state import song_selection_intent_for as _selection_intent_for

            _selection_intent = bool(not is_restore and _selection_intent_for(st.session_state, pick_key))
        except ImportError:
            _selection_intent = False
        if _selection_intent:
            user_song_change = True
        # An explicitly chosen per-song Practice Key is durable state. Activating
        # or re-activating that exact pick must restore it: "fresh activation =
        # Original" only governs a pick with no saved override. Dropping it here
        # meant a Custom -> Catalog return (catalog_owner_switch, not a restore)
        # erased Ipanema's saved G and re-derived Original F, which only came
        # back on refresh because the restore path skips this block.
        target_user_override = False
        saved_target_key = ""
        try:
            from songs.practice_key_state import (
                catalog_pick_has_user_practice_key_override,
                get_practice_concert_key,
            )

            target_user_override = bool(
                catalog_pick_has_user_practice_key_override(st.session_state, pick_key)
            )
            if target_user_override:
                saved_target_key = str(
                    get_practice_concert_key(st.session_state, pick_key, default="") or ""
                ).strip()
        except ImportError:
            target_user_override = False
        if _selection_intent:
            # The saved choice is not restored: the selection starts at the Original (the reset consumes the intent).
            target_user_override = False
            saved_target_key = ""
        if user_song_change:
            try:
                from songs.practice_key_state import (
                    catalog_pick_has_user_practice_key_override as _pick_is_owned,
                    clear_practice_concert_key,
                )

                if not target_user_override:
                    clear_practice_concert_key(st.session_state, pick_key)
                # Custom LAST_CUSTOM / Custom-page identity must not wipe the
                # previous catalog sticky (Shape Dm). Custom becoming Global
                # Active still forgets via forget_catalog_visit_practice_key.
                # Parked Custom Practice Keys are independent of Global Active —
                # never clear them when reclaiming a catalog song (Trial saved F
                # must survive Perfect reselect after Save). Composition stickies
                # still clear on genuine Catalog song switch.
                if (
                    prev
                    and str(prev) != str(pick_key)
                    and not str(prev).startswith(("custom::", "custom\x1f"))
                    # Song A -> Song B must not erase A's explicit choice, so
                    # A -> B -> A restores each song's own saved key.
                    and not _pick_is_owned(st.session_state, str(prev))
                ):
                    # Explicit song switch: drop the previous song's Practice sticky
                    # so returning later starts at that song's Original again.
                    clear_practice_concert_key(st.session_state, str(prev))
            except ImportError:
                pass
            effective_display_key = (
                saved_target_key if (target_user_override and saved_target_key) else original_key
            )
            st.session_state.pop("_explicit_catalog_fresh_activation", None)
            st.session_state.pop("_pending_catalog_fresh_activation_after_specialized", None)
            st.session_state.pop("_backing_released_specialized_context", None)
        try:
            from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

            if is_fixed_practice_key_mode(st.session_state):
                effective_display_key = resolve_practice_concert_key_for_song(
                    st.session_state,
                    original_key,
                    pick_key=pick_key,
                    fallback=effective_display_key,
                )
            elif user_song_change and target_user_override and saved_target_key:
                # This pick carries an explicit user choice — re-activating it
                # restores that choice instead of resetting to Original.
                effective_display_key = saved_target_key
            elif user_song_change:
                # Explicit Catalog song switch → that song's original key only.
                try:
                    from songs.practice_key_state import (
                        reset_practice_key_to_original_on_source_switch,
                    )

                    effective_display_key = reset_practice_key_to_original_on_source_switch(
                        st.session_state,
                        pick_key=pick_key,
                        original_key=original_key,
                    )
                except ImportError:
                    effective_display_key = original_key
        except ImportError:
            pass
        # Live pick must be catalog before identity/backing reset — otherwise
        # ``build_regular_song_context`` re-binds stale composition:: ids while
        # the title already shows the new catalog song (Gravity → My Composition).
        st.session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key
        st.session_state[PENDING_MATCHING_SONG_DROPDOWN] = pick_key
        on_active_song_identity_changed(
            st,
            pick_key=pick_key,
            title=str(data.get("title") or ""),
            artist=str(data.get("artist") or ""),
            original_key=original_key,
            is_custom=False,
            sync_id=_sync_id,
            default_bpm=default_bpm,
            default_groove=default_groove,
            default_meter=default_meter,
            display_key=effective_display_key,
            song_data=lib_record,
            invalidate_backing=invalidate_backing_cache,
            force_reset=user_song_change,
        )
        if is_restore and restore_display_key:
            from session_widget_safe import safe_assign_display_key

            safe_assign_display_key(
                st.session_state,
                restore_display_key,
                widget_safe=True,
                st_like=st,
            )
        st.session_state[BACKING_NEEDS_REGEN] = False
        st.session_state.pop("multitrack_backing_wav", None)
        st.session_state.pop("multitrack_backing_music_wav", None)
        st.session_state.pop("mixed_track_wav", None)
    elif "display_key" not in st.session_state:
        st.session_state[PENDING_DISPLAY_KEY] = data["key"]
    st.session_state[ACTIVE_CATALOG_PICK_KEY] = pick_key
    st.session_state[PENDING_MATCHING_SONG_DROPDOWN] = pick_key
    try:
        from songs.music_source import (
            LAST_CATALOG_STATE_KEY,
            _catalog_snapshot_from_session,
            _pick_key_is_catalog,
        )

        if _pick_key_is_catalog(pick_key):
            snap = _catalog_snapshot_from_session(st.session_state)
            if snap:
                st.session_state[LAST_CATALOG_STATE_KEY] = dict(snap)
            try:
                from songs.music_source import push_catalog_recent_pick_key

                # Keep prior catalog picks for previous-song restore even when
                # LAST is rewritten to the newly selected song.
                if prev and prev != pick_key and _pick_key_is_catalog(str(prev)):
                    push_catalog_recent_pick_key(st.session_state, str(prev))
                push_catalog_recent_pick_key(st.session_state, pick_key)
            except ImportError:
                pass
    except ImportError:
        pass
    # Keep Catalog→Custom return target aligned with the live Catalog owner.
    # Otherwise stale _catalog_before_custom_state (Say) survives Shape selection
    # and Use Catalog restores the wrong song after Custom (H1/H9).
    if not str(pick_key).startswith("custom::") and not str(pick_key).startswith("composition::"):
        try:
            from songs.music_source import (
                ACTIVE_MUSIC_SOURCE_KEY,
                CATALOG_BEFORE_CUSTOM_LOCK_KEY,
                SOURCE_CUSTOM,
                capture_catalog_before_custom,
            )

            # New catalog song selection — clear prior Custom-return lock so the
            # new live Catalog owner can become the return target. Do NOT clear
            # while Custom owns Global (reload/hydrate may re-apply a stale Say
            # pick without intending a new Catalog owner).
            custom_owns = (
                str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip()
                == SOURCE_CUSTOM
                or str(st.session_state.get("song") or "")
                .strip()
                .lower()
                .startswith("my progression")
                or str(pick_key).startswith("custom::")
            )
            prev_lock = str(st.session_state.get(CATALOG_BEFORE_CUSTOM_LOCK_KEY) or "").strip()
            if prev_lock and prev_lock != pick_key and not custom_owns:
                st.session_state.pop(CATALOG_BEFORE_CUSTOM_LOCK_KEY, None)
            capture_catalog_before_custom(st.session_state)
        except ImportError:
            pass
    if origin_enum is not None and record_state_write_trace is not None:
        record_state_write_trace(
            st.session_state,
            key=ACTIVE_CATALOG_PICK_KEY,
            origin=origin_enum,
            writer="apply_pick_key",
            value=pick_key,
            blocked=False,
        )
    if origin == "user" or (origin_enum is not None and origin_enum == WriteOrigin.USER):
        try:
            from active_song_state import mark_active_song_local_edit

            mark_active_song_local_edit(st.session_state)
        except ImportError:
            pass
    try:
        from songs.user_lyrics_runtime import hydrate_user_lyrics_session

        hydrate_user_lyrics_session(
            st.session_state,
            title=str(data.get("title", "")),
            artist=str(data.get("artist", "")),
            force=bool(prev is not None and prev != pick_key),
        )
    except Exception:
        pass
    if not skip_activity_log:
        try:
            from suite_activity_client import record_activity

            song_label = f"{data.get('title', '')} — {data.get('artist', '')}".strip(" —")
            local_state = build_music_local_state(st)
            record_activity(
                "music",
                "song_selected",
                page=str(st.session_state.get("studio_page") or "Song Picker"),
                metrics={
                    "song": str(data.get("title") or ""),
                    "artist": str(data.get("artist") or ""),
                    "genre": genre,
                    "pick_key": pick_key,
                    "focus": str(st.session_state.get("focus") or ""),
                    "instrument": local_state.get("instrument", ""),
                    "display_key": local_state.get("display_key", ""),
                },
                summary=f"Practice {song_label}" if song_label else "Music practice",
                resume_key=f"song:{pick_key}",
                resume_title=f"Continue: {data.get('title', 'song')}",
                resume_subtitle=str(data.get("artist") or ""),
                local_state=local_state,
            )
        except Exception:
            pass
    if persist:
        try:
            from music_workspace_restore_mode import (
                queue_pending_user_edit,
                user_edit_tracking_enabled,
            )

            if not user_edit_tracking_enabled(st.session_state):
                queue_pending_user_edit(st.session_state, "active_catalog_pick_key", reason="song_pick")
        except ImportError:
            pass
        try:
            from music_persistent_state import clear_music_ephemeral_default_song

            clear_music_ephemeral_default_song(st.session_state)
        except ImportError:
            pass
        persist_music_local_state(st)
    return data


def _pick_key_from_cloud_payload(session_state: dict[str, Any]) -> str:
    """Best-effort pick_key from last cloud/disk workspace blob (restore guard)."""
    payload = session_state.get("_suite_last_cloud_fetch_payload")
    if not isinstance(payload, dict) or not payload:
        return ""
    core = payload.get("core") if isinstance(payload.get("core"), dict) else {}
    pk = str(core.get("pick_key") or core.get("active_catalog_pick_key") or "").strip()
    if pk:
        return pk
    ws = payload.get("music_workspace_state")
    if isinstance(ws, dict):
        pk = str(ws.get("pick_key") or "").strip()
        if pk:
            return pk
        active = ws.get("active_song")
        if isinstance(active, dict):
            pk = str(active.get("pick_key") or "").strip()
            if pk:
                return pk
    extra = payload.get("session") if isinstance(payload.get("session"), dict) else {}
    pk = str(extra.get("active_catalog_pick_key") or "").strip()
    if pk:
        return pk
    sel = extra.get("selected_song")
    if isinstance(sel, dict):
        pk = str(sel.get("pick_key") or "").strip()
        if pk:
            return pk
    meta = payload.get("active_song_state")
    if isinstance(meta, dict):
        pk = str(meta.get("pick_key") or meta.get("active_catalog_pick_key") or "").strip()
        if pk:
            return pk
    ws = payload.get("music_workspace_state")
    if isinstance(ws, dict):
        active = ws.get("active_song")
        if isinstance(active, dict):
            pk = str(active.get("pick_key") or "").strip()
            if pk:
                return pk
    return ""


def _pick_key_from_canonical_session(session_state: dict[str, Any]) -> str:
    """Pick key from hydrated canonical/session restore before catalog default."""
    pk = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if pk:
        return pk
    sel = session_state.get(SELECTED_SONG_STATE_KEY) or {}
    pk = str(sel.get("pick_key") or "").strip()
    if pk:
        return pk
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY

        meta = session_state.get(ACTIVE_SONG_STATE_KEY)
        if isinstance(meta, dict):
            pk = str(meta.get("pick_key") or meta.get("active_catalog_pick_key") or "").strip()
            if pk:
                return pk
    except ImportError:
        pass
    return ""


def reconcile_active_pick_key(
    session_state: dict[str, Any],
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Best pick_key from workspace sources — never the catalog default."""
    pk = str(session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    if pk:
        return pk
    sel = session_state.get(SELECTED_SONG_STATE_KEY) or {}
    pk = str(sel.get("pick_key") or "").strip()
    if pk:
        return pk
    pk = _pick_key_from_canonical_session(session_state)
    if pk:
        return pk
    pk = _pick_key_from_cloud_payload(session_state)
    if not pk:
        return ""
    if song_picker_catalog is not None:
        resolved = resolve_pick_key(pk, song_picker_catalog=song_picker_catalog)
        return resolved or pk
    return pk


def _catalog_default_pick_key(
    song_picker_catalog: dict[str, dict[str, dict]] | None,
) -> str | None:
    return first_valid_pick_key(song_picker_catalog)


def _may_persist_pick_key_recovery(
    session_state: dict[str, Any],
    resolved_pk: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None,
) -> bool:
    """True when a recovery commit may be written to disk/cloud."""
    try:
        from music_restore_phase import (
            authoritative_restore_in_progress,
            music_restore_phase_complete,
            workspace_is_truly_empty,
        )
    except ImportError:
        return True

    if authoritative_restore_in_progress(session_state):
        return False
    default_pk = _catalog_default_pick_key(song_picker_catalog)
    if default_pk and resolved_pk == default_pk:
        if not music_restore_phase_complete(session_state):
            return False
        return workspace_is_truly_empty(session_state)
    return True


def apply_active_pick_key_reconciliation(
    st: Any,
    *,
    song_picker_catalog: dict[str, dict[str, dict]],
    song_library: dict[str, dict[str, dict]] | None = None,
) -> str:
    """Stamp session pick_key from cloud/canonical sources during startup restore."""
    ss = st.session_state
    try:
        from e5_reclaim_trace import note_e5_reclaim_sample

        note_e5_reclaim_sample(ss, phase="apply_active_pick_key_reconciliation")
    except ImportError:
        pass
    live = str(ss.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    try:
        from songs.music_source import explicit_custom_activation_is_authoritative

        if explicit_custom_activation_is_authoritative(ss) and (
            live.startswith("custom::")
            or str(ss.get("active_music_source") or "") == "custom_progression"
        ):
            try:
                from e5_reclaim_trace import note_e5_reclaim_writer

                note_e5_reclaim_writer(
                    ss,
                    writer="apply_active_pick_key_reconciliation_skipped",
                    reason="explicit_custom_epoch",
                )
            except ImportError:
                pass
            ss["_music_active_pick_key_reconciled"] = True
            return live
    except ImportError:
        pass
    candidate = reconcile_active_pick_key(ss, song_picker_catalog=song_picker_catalog)
    if not candidate:
        ss["_music_active_pick_key_reconciled"] = False
        return ""
    resolved = resolve_pick_key(candidate, song_picker_catalog=song_picker_catalog) or candidate
    live = str(ss.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    sel = ss.get(SELECTED_SONG_STATE_KEY) or {}
    sel_missing_key = isinstance(sel, dict) and not str(sel.get("key") or "").strip()
    if live == resolved:
        if sel_missing_key and resolved:
            apply_pick_key(
                st,
                resolved,
                song_picker_catalog,
                song_library=song_library,
                origin="restore",
                persist=False,
                skip_activity_log=True,
            )
        try:
            from studio_cache import invalidate_session_cache

            if sel_missing_key:
                invalidate_session_cache(ss, "chart_bundle")
        except ImportError:
            pass
        ss["_music_active_pick_key_reconciled"] = True
        return resolved
    persist = _may_persist_pick_key_recovery(
        ss,
        resolved,
        song_picker_catalog=song_picker_catalog,
    )
    apply_pick_key(
        st,
        resolved,
        song_picker_catalog,
        song_library=song_library,
        origin="restore",
        persist=persist,
    )
    try:
        from studio_cache import invalidate_session_cache

        invalidate_session_cache(ss, "chart_bundle")
    except ImportError:
        pass
    ss["_music_active_pick_key_reconciled"] = True
    return resolved


def get_song_context(
    st: Any,
    *,
    song_library: dict[str, dict[str, dict]],
    song_picker_catalog: dict[str, dict[str, dict]],
) -> tuple[str, str, dict]:
    """Return (genre, title, song_data) for the master selection.

    Never raises for stale/renamed/missing pick keys — falls back to title match,
    then the first catalog song, and stores a one-run recovery notice.
    """
    try:
        from songs.music_source import (
            ACTIVE_MUSIC_SOURCE_KEY,
            SOURCE_CATALOG,
            SOURCE_COMPOSITION,
            SOURCE_CUSTOM,
            USER_CATALOG_SOURCE_CHOICE_KEY,
            composition_song_context_from_session,
            composition_song_is_active,
            custom_song_context_from_session,
            explicit_catalog_selection_is_authoritative,
            explicit_music_source_choice,
            is_composition_song,
            is_custom_progression,
            picker_composition_mode,
            picker_custom_progression_mode,
        )
    except ImportError:
        is_custom_progression = lambda _s: False  # type: ignore[assignment,misc]
        custom_song_context_from_session = None  # type: ignore[assignment,misc]
        composition_song_context_from_session = None  # type: ignore[assignment,misc]
        composition_song_is_active = lambda _s: False  # type: ignore[assignment,misc]
        is_composition_song = lambda _s: False  # type: ignore[assignment,misc]
        picker_composition_mode = lambda _s: False  # type: ignore[assignment,misc]
        picker_custom_progression_mode = lambda _s: False  # type: ignore[assignment,misc]
        explicit_music_source_choice = lambda _s: ""  # type: ignore[assignment,misc]
        explicit_catalog_selection_is_authoritative = lambda _s: False  # type: ignore[assignment,misc]
        SOURCE_COMPOSITION = "composition_song"  # type: ignore[misc,assignment]
        SOURCE_CATALOG = "catalog_song"  # type: ignore[misc,assignment]
        SOURCE_CUSTOM = "custom_progression"  # type: ignore[misc,assignment]
        USER_CATALOG_SOURCE_CHOICE_KEY = "_user_chose_catalog_music_source"  # type: ignore[misc,assignment]
        ACTIVE_MUSIC_SOURCE_KEY = "active_music_source"  # type: ignore[misc,assignment]

    sel = st.session_state.get(SELECTED_SONG_STATE_KEY) or {}
    pk_early = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or sel.get("pick_key") or "").strip()
    explicit = explicit_music_source_choice(st.session_state)
    catalog_leave = (
        explicit == SOURCE_CATALOG
        or bool(st.session_state.get(USER_CATALOG_SOURCE_CHOICE_KEY))
        or str(st.session_state.get(ACTIVE_MUSIC_SOURCE_KEY) or "").strip() == SOURCE_CATALOG
    )
    catalog_wins = bool(
        catalog_leave
        or explicit_catalog_selection_is_authoritative(st.session_state)
    )
    custom_leave = explicit == SOURCE_CUSTOM or picker_custom_progression_mode(
        st.session_state
    )
    # Explicit Catalog/Custom leave outranks a stale composition:: pick or a
    # lagging Composition radio — otherwise Creative/Upload re-project My Composition.
    leave_composition = catalog_leave or custom_leave
    # Composition ownership outranks a lingering custom:: pick / CPL blob.
    if not leave_composition and (
        composition_song_is_active(st.session_state)
        or is_composition_song(st.session_state)
        or picker_composition_mode(st.session_state)
        or explicit == SOURCE_COMPOSITION
        or pk_early.startswith("composition::")
    ):
        if composition_song_context_from_session is not None:
            return composition_song_context_from_session(st.session_state)
    if not catalog_wins and (
        is_custom_progression(st.session_state) or pk_early.startswith("custom::")
    ):
        if custom_song_context_from_session is not None:
            return custom_song_context_from_session(st.session_state)
    if catalog_wins and pk_early.startswith("custom::"):
        # Explicit Catalog must not keep serving CPL identity from a stale custom:: pick.
        try:
            from songs.music_source import ensure_active_music_source

            ensure_active_music_source(st.session_state)
        except ImportError:
            pass
        pk_early = str(st.session_state.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        if pk_early.startswith("custom::"):
            st.session_state.pop(ACTIVE_CATALOG_PICK_KEY, None)

    pk = reconcile_active_pick_key(
        st.session_state,
        song_picker_catalog=song_picker_catalog,
    )

    def _restore_still_in_progress() -> bool:
        try:
            from music_restore_phase import (
                authoritative_restore_in_progress,
                music_restore_phase_complete,
            )

            if authoritative_restore_in_progress(st.session_state):
                return True
            if not music_restore_phase_complete(st.session_state):
                return True
        except ImportError:
            pass
        return False

    def _recovery_may_persist(resolved_pk: str) -> bool:
        return _may_persist_pick_key_recovery(
            st.session_state,
            resolved_pk,
            song_picker_catalog=song_picker_catalog,
        )

    def _may_apply_catalog_default() -> bool:
        try:
            from music_restore_phase import music_restore_phase_complete, workspace_is_truly_empty

            if not music_restore_phase_complete(st.session_state):
                return False
            return workspace_is_truly_empty(st.session_state)
        except ImportError:
            return True

    def _merge_sel_onto_canonical(canon: dict, overlay: dict) -> dict:
        try:
            from songs.chart_provenance import reconcile_snapshot

            overlay = reconcile_snapshot(
                overlay, canon, where="songs.state._merge_sel_onto_canonical",
                pick_key=str(overlay.get("pick_key") or "").strip(),
                session=st.session_state, stamp=False,
            )
        except Exception as exc:
            _chart_prov_failure(st.session_state, "songs.state._merge_sel_onto_canonical", exc)
        merged = dict(canon)
        for key, val in overlay.items():
            if key == "key":
                # Catalog/home Original Key is SSOT from the library record.
                # Never let a polluted session overlay (e.g. Custom C) overwrite Shape Bm.
                continue
            if val is None:
                continue
            if key == "sections" and not val and merged.get("sections"):
                continue
            merged[key] = val
        return merged

    def _context_from_sel_only() -> tuple[str, str, dict] | None:
        title = str(sel.get("title") or "").strip()
        if not title:
            return None
        genre = str(sel.get("genre") or "").strip()
        pk = str(
            sel.get("pick_key")
            or st.session_state.get(ACTIVE_CATALOG_PICK_KEY)
            or ""
        ).strip()
        if not pk:
            try:
                from active_song_state import ACTIVE_SONG_STATE_KEY

                meta = st.session_state.get(ACTIVE_SONG_STATE_KEY)
                if isinstance(meta, dict):
                    pk = str(
                        meta.get("pick_key") or meta.get("active_catalog_pick_key") or ""
                    ).strip()
            except ImportError:
                pass
        if pk and not pk.startswith("custom::"):
            loaded = load_catalog_song_record_by_pick_key(
                pk,
                song_picker_catalog=song_picker_catalog,
                song_library=song_library,
            )
            if loaded is not None:
                g, canon_title, canon_data = loaded
                merged = _merge_sel_onto_canonical(canon_data, dict(sel))
                return g or genre, canon_title or title, merged
        song_data = dict(sel)
        if song_data.get("key"):
            return genre, title, song_data
        if song_library and genre and title in (song_library.get(genre) or {}):
            return genre, title, dict(song_library[genre][title])
        if song_data.get("sections"):
            return None
        return genre, title, song_data

    def _commit(resolved_pk: str, *, notice: str | None = None) -> tuple[str, str, dict]:
        if notice:
            st.session_state[PICK_KEY_RECOVERY_NOTICE_KEY] = notice
        if resolved_pk != pk or not sel.get("title"):
            try:
                from songs.key_state import resolve_restore_display_key

                restore_dk = resolve_restore_display_key(st.session_state, pick_key=resolved_pk)
            except ImportError:
                restore_dk = ""
            apply_pick_key(
                st,
                resolved_pk,
                song_picker_catalog,
                song_library=song_library,
                origin="recovery",
                persist=_recovery_may_persist(resolved_pk),
                display_key_override=restore_dk or None,
            )
        genre, label = parse_pick_key(resolved_pk)
        resolved = _build_library_from_picker(genre, label, song_picker_catalog, song_library)
        if resolved is None:
            cloud_pk = _pick_key_from_cloud_payload(st.session_state)
            if cloud_pk and resolve_pick_key(cloud_pk, song_picker_catalog=song_picker_catalog):
                return _commit(
                    resolve_pick_key(cloud_pk, song_picker_catalog=song_picker_catalog) or cloud_pk,
                    notice=notice or "Restored song selection from saved workspace.",
                )
            fallback = first_valid_pick_key(song_picker_catalog)
            if not fallback:
                raise RuntimeError("Song catalog is empty — cannot select a default song.")
            if not _may_apply_catalog_default():
                deferred = _context_from_sel_only()
                if deferred is not None:
                    return deferred
                raise RuntimeError("Song catalog default blocked — workspace is not empty.")
            return _commit(
                fallback,
                notice=notice or "Restored default song selection.",
            )
        title, song_data = resolved
        return genre, title, song_data

    if not pk:
        cloud_pk = _pick_key_from_cloud_payload(st.session_state)
        if cloud_pk and resolve_pick_key(cloud_pk, song_picker_catalog=song_picker_catalog):
            resolved_cloud = resolve_pick_key(cloud_pk, song_picker_catalog=song_picker_catalog) or cloud_pk
            if _restore_still_in_progress():
                deferred = _context_from_sel_only()
                if deferred is not None:
                    st.session_state["_pick_key_recovery_deferred"] = cloud_pk
                    return deferred
            return _commit(resolved_cloud)
        if _restore_still_in_progress():
            deferred = _context_from_sel_only()
            if deferred is not None:
                st.session_state["_pick_key_recovery_deferred"] = cloud_pk or pk
                return deferred
        fallback = first_valid_pick_key(song_picker_catalog)
        if not fallback:
            raise RuntimeError("Master song not initialized — call ensure_master_song_initialized first.")
        if not _may_apply_catalog_default():
            deferred = _context_from_sel_only()
            if deferred is not None:
                return deferred
            raise RuntimeError("Master song not initialized — workspace restore pending.")
        # No notice here. This branch is already gated by _may_apply_catalog_default()
        # -> workspace_is_truly_empty(), so it runs only on a genuine first launch,
        # where there was no saved selection to lose. The other notices in this
        # module report something that actually changed - a song that went missing,
        # a catalog rename, a restore - and are left alone. Seeding the default song
        # is unchanged; only the warning about it is dropped.
        return _commit(fallback)

    resolved_pk = resolve_pick_key(pk, song_picker_catalog=song_picker_catalog)
    if resolved_pk:
        genre, label = parse_pick_key(resolved_pk)
        if genre in song_picker_catalog and label in song_picker_catalog[genre]:
            if resolved_pk != pk:
                old = sel.get("title") or pk
                return _commit(
                    resolved_pk,
                    notice=f'Updated song selection for "{old}" after a catalog change.',
                )
            return _commit(resolved_pk)

    by_title = _recover_pick_key_by_title(sel, song_picker_catalog)
    if by_title:
        old = sel.get("title") or pk
        return _commit(
            by_title,
            notice=f'"{old}" was moved or renamed in the catalog; selection updated.',
        )

    if _restore_still_in_progress():
        deferred = _context_from_sel_only()
        if deferred is not None:
            st.session_state["_pick_key_recovery_deferred"] = pk
            return deferred
        cloud_pk = _pick_key_from_cloud_payload(st.session_state)
        resolved_cloud = (
            resolve_pick_key(cloud_pk, song_picker_catalog=song_picker_catalog) if cloud_pk else None
        )
        if resolved_cloud:
            genre, label = parse_pick_key(resolved_cloud)
            built = _build_library_from_picker(genre, label, song_picker_catalog, song_library)
            if built is not None:
                title, song_data = built
                st.session_state["_pick_key_recovery_deferred"] = pk or cloud_pk
                return genre, title, song_data
    fallback = first_valid_pick_key(song_picker_catalog)
    if not fallback:
        raise RuntimeError("Song catalog is empty — cannot recover from stale pick key.")
    if not _may_apply_catalog_default():
        deferred = _context_from_sel_only()
        if deferred is not None:
            return deferred
        raise RuntimeError(f'Previous song "{sel.get("title") or pk}" is no longer in the catalog.')
    old = sel.get("title") or sel.get("label") or pk
    return _commit(
        fallback,
        notice=f'Previous song "{old}" is no longer in the catalog; switched to a default song.',
    )


def _chart_prov_failure(session: Any, where: str, exc: BaseException) -> None:
    """Log a swallowed chart-provenance failure (bounded _chart_provenance_log); never raises."""
    try:
        from songs.chart_provenance import log_failure

        log_failure(session, where, exc)
    except Exception:
        pass


# --- Diagnostic: which operation changed the active song (active_song_change_ledger) -------------
# The two song-activation entry points record a ledger row when they changed the active song. The
# wrapper only observes; the functions' behaviour and return values are unchanged.
def _ledger_observed(fn: Any, op: str) -> Any:
    import functools

    @functools.wraps(fn)
    def _observed(st: Any, *args: Any, **kwargs: Any) -> Any:
        result = fn(st, *args, **kwargs)
        try:
            from active_song_change_ledger import note_active_song

            note_active_song(getattr(st, "session_state", {}), op, origin=kwargs.get("origin"))
        except Exception:
            pass
        return result

    _observed.__wrapped_for_ledger__ = True  # type: ignore[attr-defined]
    return _observed


if not getattr(apply_explicit_catalog_dropdown_pick, "__wrapped_for_ledger__", False):
    apply_explicit_catalog_dropdown_pick = _ledger_observed(  # type: ignore[assignment]
        apply_explicit_catalog_dropdown_pick, "explicit_catalog_pick"
    )
if not getattr(activate_active_song_by_pick_key, "__wrapped_for_ledger__", False):
    activate_active_song_by_pick_key = _ledger_observed(  # type: ignore[assignment]
        activate_active_song_by_pick_key, "activate_by_pick_key"
    )
