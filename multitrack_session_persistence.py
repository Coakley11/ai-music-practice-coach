"""Multitrack working-session persistence (layer audio + filenames)."""

from __future__ import annotations

import base64
import copy
from datetime import datetime, timezone
from typing import Any

from studio_page_persistence import _B64_MARKER, _decode_snapshot_value, _encode_snapshot_value

MAX_MT_TRACK_BYTES = 2_097_152
MAX_MT_MIXED_BYTES = 2_621_440
DIAG_KEY = "_multitrack_persist_diag"
MT_WORKSPACE_PERSIST_DIAG_KEY = "_mt_workspace_persist_diag"
MT_WORKSPACE_WATCH_KEYS = (
    "multitrack_bpm",
    "mt_groove_style",
    "mt_section_loops",
    "mt_playback_scope",
    "mt_single_section",
    "mt_multi_sections",
    "mt_history_save_notes",
    "mt_history_save_name",
    "mt_backing_volume",
    "mt_time_signature",
    "mt_loop_backing",
    "mt_metronome_playback",
    "mt_use_backing_monitor",
    "include_backing_mix",
    "mt_backing_mute",
    "mt_backing_solo",
)

FREE_LAYERING_SCOPE = "Free layering (no backing)"
BACKING_SCOPES = (
    "Full song",
    "Single section (verse, chorus, solo, …)",
    "Multiple sections",
    FREE_LAYERING_SCOPE,
)



# Whether the kept copy of the mix (``mixed_track_wav``) was made with the backing track. The copy is
# labelled and saved by what it contains, never by the With/Without choice made after it.
MT_COPY_INCLUDE_BACKING_KEY = "_mt_copy_include_backing"

def multitrack_is_free_layering_mode(session_state: dict[str, Any]) -> bool:
    return str(session_state.get("mt_playback_scope") or "") == FREE_LAYERING_SCOPE


def multitrack_step3_backing_controls_disabled(session_state: dict[str, Any]) -> bool:
    """Step 3 backing/mix widgets are disabled only in Free Layering mode."""
    return multitrack_is_free_layering_mode(session_state)


def apply_multitrack_free_layering_guard(session_state: dict[str, Any]) -> bool:
    """Force backing transport/export flags off in Free Layering mode."""
    if not multitrack_is_free_layering_mode(session_state):
        return False
    session_state["include_backing_mix"] = False
    session_state["mt_use_backing_monitor"] = False
    session_state["mt_loop_backing"] = False
    return True


def reset_mt_workspace_run_diag(session_state: dict[str, Any]) -> None:
    """Reset per-script-run workspace persistence counters (not cross-run snapshot data)."""
    diag = session_state.get(MT_WORKSPACE_PERSIST_DIAG_KEY)
    if not isinstance(diag, dict):
        return
    diag["restore_count_this_run"] = 0
    diag["flush_count_this_run"] = 0
    diag.pop("active_song_overwrites", None)
    diag.pop("widget_changes_this_run", None)


def _mt_workspace_persist_diag(session_state: dict[str, Any]) -> dict[str, Any]:
    raw = session_state.get(MT_WORKSPACE_PERSIST_DIAG_KEY)
    if not isinstance(raw, dict):
        raw = {}
        session_state[MT_WORKSPACE_PERSIST_DIAG_KEY] = raw
    return raw


def record_mt_workspace_restore_keys(
    session_state: dict[str, Any],
    *,
    source: str,
    keys: list[str],
) -> None:
    diag = _mt_workspace_persist_diag(session_state)
    diag["restore_count_this_run"] = int(diag.get("restore_count_this_run") or 0) + 1
    diag["last_restore_source"] = str(source or "")
    diag["last_restored_keys"] = list(keys)


def record_mt_workspace_flush_keys(session_state: dict[str, Any], *, keys: list[str]) -> None:
    diag = _mt_workspace_persist_diag(session_state)
    diag["flush_count_this_run"] = int(diag.get("flush_count_this_run") or 0) + 1
    diag["last_flushed_keys"] = list(keys)
    diag["last_flushed_values"] = {
        key: copy.deepcopy(session_state.get(key))
        for key in MT_WORKSPACE_WATCH_KEYS
        if key in session_state
    }


def record_mt_workspace_restore_values(session_state: dict[str, Any], *, source: str) -> None:
    diag = _mt_workspace_persist_diag(session_state)
    diag["last_restored_values"] = {
        key: copy.deepcopy(session_state.get(key))
        for key in MT_WORKSPACE_WATCH_KEYS
        if key in session_state
    }
    diag["last_restore_source_detail"] = str(source or "")


def record_mt_active_song_overwrite(
    session_state: dict[str, Any],
    *,
    key: str,
    previous: Any,
    new: Any,
) -> None:
    diag = _mt_workspace_persist_diag(session_state)
    overwrites = diag.setdefault("active_song_overwrites", [])
    if not isinstance(overwrites, list):
        overwrites = []
        diag["active_song_overwrites"] = overwrites
    overwrites.append({"key": key, "previous": previous, "new": new})


def record_mt_widget_change(
    session_state: dict[str, Any],
    *,
    key: str,
    previous: Any,
    new: Any,
    flushed: bool = False,
) -> None:
    diag = _mt_workspace_persist_diag(session_state)
    changes = diag.setdefault("widget_changes_this_run", [])
    if not isinstance(changes, list):
        changes = []
        diag["widget_changes_this_run"] = changes
    changes.append({"key": key, "previous": previous, "new": new, "flushed": flushed})


def _track_has_audio(value: Any) -> bool:
    return bool(value) and isinstance(value, (bytes, bytearray))


def count_mt_layers(mt: dict[str, Any] | None) -> int:
    if not isinstance(mt, dict):
        return 0
    return sum(1 for v in mt.values() if _track_has_audio(v))


def resolve_multitrack_slot_bytes(session_state: dict[str, Any], slot: str) -> bytes | None:
    """Resolve one layer's audio bytes from live session, persist blob, or page snapshot."""
    def _bytes_from_map(mt: Any) -> bytes | None:
        if not isinstance(mt, dict):
            return None
        raw = mt.get(slot)
        if _track_has_audio(raw):
            return bytes(raw)
        decoded = decode_mt_tracks_from_persist(mt)
        if isinstance(decoded, dict):
            cached = decoded.get(slot)
            if _track_has_audio(cached):
                return bytes(cached)
        return None

    live = _bytes_from_map(session_state.get("mt_tracks"))
    if live:
        return live
    blob = _bytes_from_map(session_state.get("_mt_tracks_persist_blob"))
    if blob:
        return blob
    store = session_state.get("_studio_page_snapshots")
    if isinstance(store, dict):
        snap = store.get("multitrack")
        if isinstance(snap, dict):
            cached = _bytes_from_map(snap.get("mt_tracks"))
            if cached:
                return cached
    return None


def session_has_layer_audio(session_state: dict[str, Any], *, slots: tuple[str, ...] | None = None) -> bool:
    try:
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = ()  # type: ignore[assignment]
    target = slots if slots is not None else MULTITRACK_SLOTS
    return any(resolve_multitrack_slot_bytes(session_state, slot) for slot in target)


def clear_working_recording_ownership(session_state: Any) -> None:
    """Forget who the working take belongs to: its source context, frozen identity, layer keys
    and the loaded project's tempo provenance.

    The one place every "fresh working session" path (New Project, Discard, Clear all layers,
    and the reset before loading a different project) drops them together. Leaving any behind
    let the next take - recorded for the current song - inherit the previous song's song,
    source, key and level, because ``freeze_recording_identity`` never overwrites an identity
    that is already there. Saved Project Library rows are never touched.
    """
    for key in ("mt_activity_source_context", "mt_activity_mix_snapshot"):
        try:
            session_state.pop(key, None)
        except Exception:
            pass
    try:
        from multitrack_recording_identity import clear_recording_identity

        clear_recording_identity(session_state)
    except ImportError:
        for key in ("mt_recording_identity", "mt_layer_recording_keys"):
            session_state.pop(key, None)
    try:
        from multitrack_project_tempo import clear_project_tempo_state

        clear_project_tempo_state(session_state)
    except ImportError:
        pass


def reset_multitrack_working_session(session_state: dict[str, Any]) -> None:
    """Clear live multitrack layers/mixer widgets before loading a different saved project."""
    try:
        from multitrack_history import clear_multitrack_widget_keys
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = ()  # type: ignore[assignment]
        clear_multitrack_widget_keys = lambda _ss: None  # type: ignore[assignment]
    clear_multitrack_widget_keys(session_state)
    session_state["mt_tracks"] = {slot: None for slot in MULTITRACK_SLOTS}
    session_state["mt_track_filenames"] = {
        slot: f"{slot.replace(' ', '_').lower()}.wav" for slot in MULTITRACK_SLOTS
    }
    session_state["mixed_track_wav"] = None
    session_state.pop(MT_COPY_INCLUDE_BACKING_KEY, None)
    clear_working_recording_ownership(session_state)
    session_state.pop("mt_export_save_name", None)
    session_state.pop("_mt_mixed_export_sig", None)
    session_state["mt_track_controls"] = {}
    session_state.pop("multitrack_history_loaded_notes", None)
    session_state.pop("multitrack_backing_music_wav", None)
    session_state.pop("_mt_loaded_backing_project_id", None)
    session_state.pop("_mt_tracks_persist_blob", None)
    # Issue 77B: a different working project begins here, so the remembered transport position of
    # the one before it must not apply to it. Its identity token goes with it.
    try:
        from multitrack_take_removal import clear_working_project_token

        clear_working_project_token(session_state)
    except ImportError:
        pass
    session_state.pop("_mt_backing_playback_status", None)
    session_state.pop("_mt_backing_load_error", None)
    # MT-2 D3/D4: the next project's saved context is registered afresh.
    session_state.pop("_mt_project_context_mid", None)
    for key in list(session_state.keys()):
        if key.startswith(("mt_vol_", "mt_delay_", "mt_name_", "mt_mute_", "mt_solo_", "_mt_remove_pending_")):
            session_state.pop(key, None)
    # 2026-12-03: which instruments are on the page, which one is open, and the backing's own Mute / Solo
    # belong to the project being replaced (a loaded project brings its own back).
    for key in ("mt_added_slots", "mt_active_slot", "mt_backing_mute", "mt_backing_solo", "_mt_emptied_by_user"):
        session_state.pop(key, None)
    # Step 5 reverb belongs to the project too (12-06); a loaded one brings its own. Set, not
    # removed: a removed checkbox value comes back from the browser on the next run.
    try:
        from multitrack_mixer_state import reset_reverb

        reset_reverb(session_state)
    except ImportError:
        pass
    try:
        clear_multitrack_page_snapshot(session_state)
    except Exception:
        pass


def start_new_multitrack_project(session_state: dict[str, Any], *, song_title: str = "") -> None:
    """Clear the working multitrack session without deleting saved Project Library rows."""
    reset_multitrack_working_session(session_state)
    for key in (
        "multitrack_catalog_active_id",
        "_last_catalog_multitrack_id",
        "mt_hist_active_item",
        "multitrack_history_loaded_item_key",
        "_mt_loaded_backing_project_id",
        "_mt_session_backing_storage_ref",
        "_mt_loaded_project_song",
        "_mt_last_catalog_load_error",
    ):
        session_state.pop(key, None)
    try:
        from multitrack_history import default_project_name

        session_state["mt_history_save_name"] = default_project_name(session_state, song_title=song_title)
    except ImportError:
        session_state["mt_history_save_name"] = str(song_title or "Multitrack").strip() or "Multitrack"
    session_state["mt_history_save_notes"] = ""
    session_state.pop("multitrack_history_loaded_notes", None)
    session_state["_mt_editing_new_project"] = True
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session_state, "multitrack")
        session_state["_mt_workspace_snapshot_saved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    except ImportError:
        pass


def record_multitrack_workspace_restore(session_state: dict[str, Any], *, source: str) -> None:
    session_state["_mt_workspace_snapshot_loaded_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
    session_state["_mt_workspace_restore_source"] = str(source or "")
    record_mt_workspace_restore_values(session_state, source=source)
    try:
        from multitrack_project_load_trace import record_restore_event

        record_restore_event(session_state, "workspace_restore", source=source)
    except ImportError:
        pass


def flush_multitrack_workspace_snapshot(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
) -> bool:
    """Persist current multitrack page-local workspace to session + durable disk/cloud."""
    durable_ok = False
    try:
        from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
        from studio_page_persistence import capture_page_snapshot, flush_current_page_snapshot

        commit_all_multitrack_mixer_widgets(session_state)
        pre_flush = capture_page_snapshot(session_state, "multitrack")
        flush_current_page_snapshot(session_state)
        record_mt_workspace_flush_keys(
            session_state,
            keys=sorted(pre_flush.keys()) if isinstance(pre_flush, dict) else [],
        )
        session_state["_mt_workspace_snapshot_saved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
        diag = _mt_workspace_persist_diag(session_state)
        if st is not None:
            try:
                from music_persistent_state import force_save_music_state

                durable_ok = bool(
                    force_save_music_state(st, reason="multitrack_workspace_flush")
                )
                diag["last_flush_target"] = "disk+cloud" if durable_ok else "session_only"
                diag["last_flush_durable_ok"] = durable_ok
                if durable_ok:
                    session_state["_mt_durable_snapshot_updated_at"] = session_state[
                        "_mt_workspace_snapshot_saved_at"
                    ]
            except ImportError:
                diag["last_flush_target"] = "session_only"
                diag["last_flush_durable_ok"] = False
        else:
            diag["last_flush_target"] = "session_only"
            diag["last_flush_durable_ok"] = False
    except ImportError:
        pass
    return durable_ok


def clear_multitrack_page_snapshot(session_state: dict[str, Any]) -> None:
    """Replace the multitrack page snapshot with an empty working session."""
    try:
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = ()  # type: ignore[assignment]
    store = session_state.get("_studio_page_snapshots")
    if not isinstance(store, dict):
        session_state["_studio_page_snapshots"] = {}
        store = session_state["_studio_page_snapshots"]
    store["multitrack"] = {
        "mt_tracks": {slot: None for slot in MULTITRACK_SLOTS},
        "mt_track_filenames": {
            slot: f"{slot.replace(' ', '_').lower()}.wav" for slot in MULTITRACK_SLOTS
        },
        "mt_track_controls": {},
        "mixed_track_wav": None,
    }
    store["multitrack"].pop("multitrack_backing_music_wav", None)


def encode_mt_tracks_for_persist(mt: dict[str, Any] | None) -> tuple[dict[str, Any], dict[str, Any]]:
    """Encode ``mt_tracks`` slot map for JSON/cloud save with size guards."""
    diag: dict[str, Any] = {
        "tracks_before": 0,
        "tracks_persisted": 0,
        "audio_persisted": False,
        "skipped_due_to_size": [],
    }
    if not isinstance(mt, dict):
        return {}, diag
    out: dict[str, Any] = {}
    for slot, raw in mt.items():
        if not _track_has_audio(raw):
            out[str(slot)] = None
            continue
        diag["tracks_before"] += 1
        data = bytes(raw)
        if len(data) > MAX_MT_TRACK_BYTES:
            # Formerly replaced by None here: a long take silently vanished from the saved workspace. It is now kept
            # and stored by reference (music_audio_refs.persist_audio_refs); if that fails it stays embedded.
            diag["over_inline_size"] = diag.get("over_inline_size", []) + [{"slot": str(slot), "bytes": len(data)}]
        out[str(slot)] = _encode_snapshot_value(data)
        diag["tracks_persisted"] += 1
    diag["audio_persisted"] = diag["tracks_persisted"] > 0
    return out, diag


def decode_mt_tracks_from_persist(encoded: Any) -> dict[str, Any | None]:
    if not isinstance(encoded, dict):
        return {}
    out: dict[str, Any | None] = {}
    for slot, raw in encoded.items():
        if raw is None:
            out[str(slot)] = None
            continue
        decoded = _decode_snapshot_value(raw)
        out[str(slot)] = decoded if _track_has_audio(decoded) else None
    return out


def encode_mixed_track_for_persist(data: Any) -> tuple[Any, dict[str, Any]]:
    if not _track_has_audio(data):
        return None, {"mixed_persisted": False, "mixed_skipped_bytes": 0}
    raw = bytes(data)
    # Formerly a mix over MAX_MT_MIXED_BYTES was replaced by None (silently lost). It is now kept and stored by
    # reference (music_audio_refs.persist_audio_refs); if that fails it stays embedded.
    return _encode_snapshot_value(raw), {"mixed_persisted": True, "mixed_skipped_bytes": 0,
                                         "over_inline_size": len(raw) > MAX_MT_MIXED_BYTES}


def decode_mixed_track_from_persist(value: Any) -> bytes | None:
    if value is None:
        return None
    decoded = _decode_snapshot_value(value)
    return bytes(decoded) if _track_has_audio(decoded) else None


def resolve_mixed_export_wav_bytes(session_state: dict[str, Any]) -> bytes | None:
    """Normalized mixed WAV bytes for Step 4 download + Save Export (handles persist encoding)."""
    raw = session_state.get("mixed_track_wav")
    if _track_has_audio(raw):
        return bytes(raw)
    decoded = decode_mixed_track_from_persist(raw)
    if _track_has_audio(decoded):
        session_state["mixed_track_wav"] = decoded
        return decoded
    return None


def mixed_export_is_ready(session_state: dict[str, Any]) -> bool:
    """True when Step 4 can offer direct download and Save Export for the current mix."""
    return resolve_mixed_export_wav_bytes(session_state) is not None


def record_multitrack_persist_diag(session_state: dict[str, Any], diag: dict[str, Any]) -> None:
    prior = session_state.get(DIAG_KEY) if isinstance(session_state.get(DIAG_KEY), dict) else {}
    merged = dict(prior)
    merged.update(diag)
    merged["mt_tracks_count_after_save"] = count_mt_layers(session_state.get("mt_tracks"))
    session_state[DIAG_KEY] = merged


def record_multitrack_restore_diag(session_state: dict[str, Any], *, source: str) -> None:
    session_state[DIAG_KEY] = {
        "restore_source": source,
        "mt_tracks_count_after_restore": count_mt_layers(session_state.get("mt_tracks")),
        "mixed_track_restored": bool(session_state.get("mixed_track_wav")),
    }


def restore_multitrack_session_if_needed(session_state: dict[str, Any]) -> bool:
    """Apply top-level persisted multitrack blobs when slots are empty after refresh."""
    mt = session_state.get("mt_tracks")
    if count_mt_layers(mt) > 0 or session_state.get("mixed_track_wav"):
        record_multitrack_restore_diag(session_state, source="session_already_hydrated")
        return False
    encoded = session_state.get("_mt_tracks_persist_blob")
    if isinstance(encoded, dict) and encoded:
        session_state["mt_tracks"] = decode_mt_tracks_from_persist(encoded)
        record_multitrack_restore_diag(session_state, source="mt_tracks_persist_blob")
        return True
    return False


#: MT-2 D: what links this workspace to a saved project. Clear All removes the LINK, never the project.
_ACTIVE_PROJECT_LINK_KEYS = (
    "_last_catalog_multitrack_id",
    "multitrack_catalog_active_id",
    "mt_hist_active_item",
    "multitrack_history_loaded_item_key",
    "_mt_loaded_backing_project_id",
    "_mt_session_backing_storage_ref",
)


def _discard_workspace_drafts(session_state: dict[str, Any], slots: Any) -> None:
    """The workspace's unsaved-take files. Run BEFORE the project link and working token are cleared:
    a draft is filed under them, and afterwards it could no longer be found - only reappear later."""
    try:
        from multitrack_draft_store import discard_draft
    except ImportError:
        return
    for slot in slots:
        try:
            discard_draft(session_state, slot)
        except Exception:
            pass


def clear_multitrack_persisted_state(session_state: dict[str, Any], *, discard_drafts: bool = True) -> None:
    """Clear live multitrack layers and persisted blobs so stale audio cannot restore.

    MT-2: Clear All empties the WORKSPACE only. It also drops every source a cleared layer used to come
    back from - drafts, the project audio cache, take timing, the active-project link (live and in the
    page snapshot) - and records that the workspace is deliberately empty, so the automatic restore
    and the workspace save respect it. It never deletes a saved project or its stored audio: the
    project stays in the Library and can be loaded again.

    ``discard_drafts=False`` (2026-12-13, a new song / key workspace): the caller has already dealt
    with the drafts under the identity they were filed under; looking them up here would use the
    song open NOW.
    """
    try:
        from multitrack_history import clear_multitrack_widget_keys
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = (  # type: ignore[misc, assignment]
            "Guitar",
            "Bass",
            "Piano / Keys",
            "Vocals",
            "Sax / winds",
            "Extra layer",
        )
        clear_multitrack_widget_keys = lambda _ss: None  # type: ignore[misc, assignment]

    if discard_drafts:
        _discard_workspace_drafts(session_state, MULTITRACK_SLOTS)
    clear_multitrack_widget_keys(session_state)
    session_state["mt_tracks"] = {slot: None for slot in MULTITRACK_SLOTS}
    session_state["mt_track_filenames"] = {
        slot: f"{slot.replace(' ', '_').lower()}.wav" for slot in MULTITRACK_SLOTS
    }
    session_state["mixed_track_wav"] = None
    session_state.pop(MT_COPY_INCLUDE_BACKING_KEY, None)
    clear_working_recording_ownership(session_state)
    session_state.pop("mt_export_save_name", None)
    session_state.pop("_mt_mixed_export_sig", None)
    session_state.pop("multitrack_backing_music_wav", None)
    session_state.pop("mt_backing_prepared_at", None)
    session_state.pop("mt_backing_volume", None)
    session_state["mt_track_controls"] = {}
    session_state.pop("_mt_tracks_persist_blob", None)
    # Issue 77B: a different working project begins here, so the remembered transport position of
    # the one before it must not apply to it. Its identity token goes with it.
    try:
        from multitrack_take_removal import clear_working_project_token

        clear_working_project_token(session_state)
    except ImportError:
        pass

    for key in list(session_state.keys()):
        if key.startswith(("mt_vol_", "mt_delay_", "mt_name_", "mt_mute_", "mt_solo_", "mt_layer_instrument_")):
            session_state.pop(key, None)

    # MT-2 D: the other places a cleared layer used to come back from.
    session_state.pop("mt_take_timing", None)
    session_state.pop("_mt_restored_chart_picks", None)
    session_state.pop("_mt_clear_all_confirm", None)
    for key in _ACTIVE_PROJECT_LINK_KEYS:
        session_state.pop(key, None)
    try:
        from multitrack_project_audio_restore import ATTEMPT_KEY, CACHE_KEY, CONTEXT_KEY, REPORT_KEY

        for key in (CACHE_KEY, ATTEMPT_KEY, REPORT_KEY, CONTEXT_KEY):
            session_state.pop(key, None)
    except ImportError:
        pass
    try:
        from multitrack_backing_versions import clear_session_versions

        clear_session_versions(session_state)
    except ImportError:
        pass
    try:
        from multitrack_take_removal import mark_layers_deliberately_empty

        mark_layers_deliberately_empty(session_state, MULTITRACK_SLOTS)
    except ImportError:
        pass

    store = session_state.get("_studio_page_snapshots")
    if isinstance(store, dict) and isinstance(store.get("multitrack"), dict):
        snap = dict(store["multitrack"])
        snap["mt_tracks"] = {slot: None for slot in MULTITRACK_SLOTS}
        snap.pop("mixed_track_wav", None)
        snap.pop("multitrack_backing_music_wav", None)
        # MT-2 D6: the session drops the prepared-backing marker above; the snapshot must too, or a
        # fresh session hydrates it back and an EMPTY workspace counts as unsaved work (a false
        # "your unsaved recording would be lost" on the next Load).
        snap.pop("mt_backing_prepared_at", None)
        snap.pop("_mt_tracks_persist_blob", None)
        # MT-2 D: a refresh must not re-link the cleared workspace to the project it showed.
        snap.pop("mt_take_timing", None)
        for key in _ACTIVE_PROJECT_LINK_KEYS:
            snap.pop(key, None)
        for key in list(snap.keys()):
            if str(key).startswith("mt_layer_instrument_"):
                snap.pop(key, None)
        store["multitrack"] = snap


def restore_multitrack_layer_names_from_snapshot(session_state: dict[str, Any]) -> int:
    """Bring saved per-layer names (and mixer controls) back when layers are hydrated from a sync payload.

    Layer audio arrives through the persisted blob, but the layer's NAME lives in the multitrack page
    snapshot that travels with the same payload. Restoring only the audio left a layer renamed on one
    device showing its generic slot label ("Extra layer") on the next one. Never overwrites a name that
    is already live in this session, so a rename in progress is not clobbered.
    """
    from multitrack_slots import MULTITRACK_SLOTS

    store = session_state.get("_studio_page_snapshots")
    snap = store.get("multitrack") if isinstance(store, dict) else None
    if not isinstance(snap, dict):
        return 0
    restored = 0
    controls = snap.get("mt_track_controls")
    if isinstance(controls, dict) and controls:
        try:
            from multitrack_mixer_state import merge_mt_track_controls

            session_state["mt_track_controls"] = merge_mt_track_controls(
                controls, session_state.get("mt_track_controls")
            )
        except ImportError:
            pass
    for slot in MULTITRACK_SLOTS:
        key = f"mt_name_{slot}"
        if key in session_state:
            continue
        name = str(snap.get(key) or "").strip()
        if not name:
            ctrl = (session_state.get("mt_track_controls") or {}).get(slot)
            if isinstance(ctrl, dict):
                name = str(ctrl.get("layer_name") or "").strip()
        if name and name != slot:
            session_state[key] = name
            restored += 1
    return restored


def restore_multitrack_layers_from_workspace(session_state: dict[str, Any]) -> bool:
    """Hydrate multitrack layers from cloud/disk payload (top-level blob or page snapshot)."""
    skip_count = session_state.get("_mt_skip_layer_restore_count")
    if isinstance(skip_count, int) and skip_count > 0:
        session_state["_mt_skip_layer_restore_count"] = skip_count - 1
        try:
            from multitrack_project_load_trace import record_restore_event

            record_restore_event(
                session_state,
                "restore_multitrack_layers_skipped",
                remaining=skip_count - 1,
            )
        except ImportError:
            pass
        return False
    if count_mt_layers(session_state.get("mt_tracks")) > 0 or session_state.get("mixed_track_wav"):
        record_multitrack_restore_diag(session_state, source="session_already_hydrated")
        return False
    if restore_multitrack_session_if_needed(session_state):
        restore_multitrack_layer_names_from_snapshot(session_state)
        try:
            from multitrack_project_load_trace import record_restore_event

            record_restore_event(session_state, "restore_multitrack_layers_from_persist_blob")
        except ImportError:
            pass
        return True

    store = session_state.get("_studio_page_snapshots")
    snap = store.get("multitrack") if isinstance(store, dict) else None
    if isinstance(snap, dict):
        mt = snap.get("mt_tracks")
        if isinstance(mt, dict):
            decoded = decode_mt_tracks_from_persist(mt)
            if count_mt_layers(decoded) > 0:
                session_state["mt_tracks"] = decoded
                filenames = snap.get("mt_track_filenames")
                if isinstance(filenames, dict):
                    session_state["mt_track_filenames"] = copy.deepcopy(filenames)
                restore_multitrack_layer_names_from_snapshot(session_state)
                record_multitrack_restore_diag(session_state, source="multitrack_page_snapshot")
                record_multitrack_workspace_restore(session_state, source="multitrack_page_snapshot")
                try:
                    from multitrack_project_load_trace import record_restore_event

                    record_restore_event(session_state, "restore_multitrack_layers_from_page_snapshot")
                except ImportError:
                    pass
                return True
    return False
