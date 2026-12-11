"""Media catalog — local JSON cache + Supabase saved_item (metadata only, no blobs in envelope)."""

from __future__ import annotations

import threading
import json
import os
from typing import Any

from media_state import (
    MEDIA_CATALOG_VERSION,
    build_media_ami_payload_from_catalog,
    is_multitrack_export_tombstone,
    is_multitrack_tombstone,
    is_recording_tombstone,
    is_song_document_tombstone,
    is_tone_take_tombstone,
    merge_catalog,
    migrate_multitrack_export,
    migrate_multitrack_session,
    migrate_song_document,
    migrate_tone_take,
    migrate_uploaded_recording,
    new_multitrack_export_id,
    new_multitrack_id,
    new_recording_id,
    new_song_document_id,
    new_tone_take_id,
    normalize_multitrack_exports,
    normalize_multitrack_sessions,
    normalize_song_documents,
    normalize_tone_takes,
    normalize_uploaded_recordings,
    _utc_now_iso,
)

APP_ID = "music"
MEDIA_ITEM_TYPE = "music_media"
MEDIA_ITEM_KEY = "workspace_media_catalog"
MEDIA_PERSIST_VERSION = "media-persist-v1-2026-06-27"
_TRACE_KEY = "_media_persist_trace"
_CATALOG_SESSION_KEY = "_media_catalog_cache"


def _resolve_workspace_id(*, st: Any | None = None, strict: bool = False) -> str:
    """The active workspace. ``strict`` (every song-document path): the session's AUTHORIZED workspace or
    ``upload_workspace_guard.WorkspaceUnavailable`` - never a stand-in. Non-strict callers (recordings, multitrack, tone takes)
    keep their existing behaviour."""
    if strict:
        from upload_workspace_guard import authorized_workspace_id

        return authorized_workspace_id(st)
    try:
        from suite_workspace import resolve_workspace_id
        from upload_workspace_guard import _session_and_st

        # A session mapping (not ``st``) used to raise inside the resolver and land on "daniel" - the catalog FILE then came
        # from the shared default workspace while the row named the real one (2026-12-02).
        _session, st_like = _session_and_st(st) if st is not None else (None, None)
        return resolve_workspace_id(st=st_like if st_like is not None else st)
    except Exception:
        return "daniel"


def _cloud_authoritative() -> bool:
    try:
        from studio_history_cloud import cloud_enabled

        return bool(cloud_enabled())
    except Exception:
        return False


def _local_path(*, st: Any | None = None):
    from music_workspace_paths import music_data_path

    ws = _resolve_workspace_id(st=st)
    return music_data_path("media_catalog", ws)


def _empty_catalog(*, workspace_id: str) -> dict[str, Any]:
    return {
        "version": MEDIA_CATALOG_VERSION,
        "workspace_id": workspace_id,
        "updated_at": _utc_now_iso(),
        "uploaded_recordings": [],
        "multitrack_sessions": [],
        "tone_takes": [],
        "multitrack_exports": [],
        "song_documents": [],
    }


def _append_trace(st: Any | None, event: dict[str, Any]) -> None:
    if st is None:
        return
    try:
        ss = st.session_state if hasattr(st, "session_state") else st
        if not isinstance(ss, dict):
            return
        trace = ss.get(_TRACE_KEY)
        if not isinstance(trace, list):
            trace = []
        trace.append(dict(event))
        ss[_TRACE_KEY] = trace[-12:]
    except Exception:
        pass


def _load_local_catalog(*, st: Any | None = None) -> dict[str, Any]:
    path = _local_path(st=st)
    if not path.exists():
        return {}
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        return {}
    return raw if isinstance(raw, dict) else {}


def _save_local_catalog(catalog: dict[str, Any], *, st: Any | None = None) -> tuple[bool, str]:
    path = _local_path(st=st)
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = json.dumps(catalog, indent=2)
        path.write_text(payload, encoding="utf-8")
        try:
            with path.open("r+", encoding="utf-8") as handle:
                handle.flush()
                os.fsync(handle.fileno())
        except Exception:
            pass
        readback = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(readback, dict):
            return False, "local_readback_not_dict"
        return True, ""
    except Exception as exc:
        return False, str(exc)


def _load_cloud_catalog(*, st: Any | None = None) -> tuple[dict[str, Any], str | None]:
    """This workspace's catalog row, read by its own key: ``(payload, None)``, ``({}, None)`` when there is no row,
    or ``({}, error)`` when what the cloud holds cannot be determined.

    It used to list the newest 10 rows of the type and look for the key, so a row outside them read as "no catalog"
    with no error, and the next save replaced it (2026-11-25). An error here makes a save keep its change locally
    instead of writing (``save_media_catalog``).
    """
    try:
        from studio_history_cloud import active_workspace_id, cloud_enabled

        if not cloud_enabled():
            return {}, None
        from suite_account import load_saved_item_state

        row = load_saved_item_state(MEDIA_ITEM_TYPE, MEDIA_ITEM_KEY, app=APP_ID)
        if row is None or not row.get("valid", True):
            return {}, None  # no catalog yet, or one deliberately removed: nothing to keep
        payload = row.get("payload")
        if not isinstance(payload, dict):
            return {}, "cloud_catalog_unreadable"
        row_ws = str(payload.get("workspace_id") or "daniel").strip().lower()
        if row_ws != str(active_workspace_id(st=st) or "daniel").strip().lower():
            return {}, "cloud_catalog_other_workspace"
        return payload, None
    except Exception as exc:
        return {}, str(exc) or type(exc).__name__


def _save_cloud_catalog(catalog: dict[str, Any], *, st: Any | None = None) -> tuple[bool, str]:
    """Merge the catalog onto a fresh read of the stored one and write it only if that has not changed meanwhile
    (saved_list_store): a recording or Tone take another device saved at the same moment is kept."""
    try:
        from saved_list_store import store_merged
        from studio_history_cloud import active_workspace_id, cloud_enabled

        if not cloud_enabled():
            return False, "cloud_disabled"
        store_merged(
            item_type=MEDIA_ITEM_TYPE,
            item_key=MEDIA_ITEM_KEY,
            title="Music media catalog",
            workspace_id=str(catalog.get("workspace_id") or active_workspace_id(st=st)),
            merge=lambda stored: {**merge_catalog(stored, catalog), "workspace_id": catalog.get("workspace_id"),
                                  "updated_at": catalog.get("updated_at")} if stored else catalog,
        )
        return True, ""
    except Exception as exc:
        return False, str(exc)


def load_media_catalog(*, st: Any | None = None) -> dict[str, Any]:
    """Load merged media catalog from local cache and cloud saved_item."""
    ws = _resolve_workspace_id(st=st)
    local = _load_local_catalog(st=st)
    cloud, cloud_load_err = _load_cloud_catalog(st=st)

    # Empty cloud must not erase local-only data on merge.
    if not cloud and local:
        merged = merge_catalog(local, _empty_catalog(workspace_id=ws))
    else:
        merged = merge_catalog(local, cloud)

    if not merged.get("workspace_id"):
        merged["workspace_id"] = ws

    uploads_raw = merged.get("uploaded_recordings") if isinstance(merged.get("uploaded_recordings"), list) else []
    mt_raw = merged.get("multitrack_sessions") if isinstance(merged.get("multitrack_sessions"), list) else []
    tone_raw = merged.get("tone_takes") if isinstance(merged.get("tone_takes"), list) else []
    tomb_rec = sum(1 for row in uploads_raw if isinstance(row, dict) and is_recording_tombstone(row))
    tomb_mt = sum(1 for row in mt_raw if isinstance(row, dict) and is_multitrack_tombstone(row))
    tomb_tone = sum(1 for row in tone_raw if isinstance(row, dict) and is_tone_take_tombstone(row))

    cloud_enabled_flag = False
    cloud_block = None
    try:
        from studio_history_cloud import cloud_block_reason, cloud_enabled

        cloud_enabled_flag = bool(cloud_enabled())
        cloud_block = cloud_block_reason()
    except Exception:
        pass

    _append_trace(
        st,
        {
            "phase": "load",
            "persist_version": MEDIA_PERSIST_VERSION,
            "workspace_id": ws,
            "local_path": str(_local_path(st=st)),
            "local_upload_count": len(local.get("uploaded_recordings") or []) if isinstance(local.get("uploaded_recordings"), list) else 0,
            "local_multitrack_count": len(local.get("multitrack_sessions") or []) if isinstance(local.get("multitrack_sessions"), list) else 0,
            "local_tone_take_count": len(local.get("tone_takes") or []) if isinstance(local.get("tone_takes"), list) else 0,
            "cloud_upload_count": len(cloud.get("uploaded_recordings") or []) if isinstance(cloud.get("uploaded_recordings"), list) else 0,
            "cloud_multitrack_count": len(cloud.get("multitrack_sessions") or []) if isinstance(cloud.get("multitrack_sessions"), list) else 0,
            "cloud_tone_take_count": len(cloud.get("tone_takes") or []) if isinstance(cloud.get("tone_takes"), list) else 0,
            "cloud_load_error": cloud_load_err,
            "cloud_enabled": cloud_enabled_flag,
            "cloud_block_reason": cloud_block,
            "merged_upload_count": len(uploads_raw),
            "merged_multitrack_count": len(mt_raw),
            "merged_tone_take_count": len(tone_raw),
            "visible_upload_count": len(normalize_uploaded_recordings(uploads_raw)),
            "visible_multitrack_count": len(normalize_multitrack_sessions(mt_raw)),
            "visible_tone_take_count": len(normalize_tone_takes(tone_raw)),
            "tombstone_recording_count": tomb_rec,
            "tombstone_multitrack_count": tomb_mt,
            "tombstone_tone_take_count": tomb_tone,
        },
    )

    if st is not None:
        try:
            ss = st.session_state if hasattr(st, "session_state") else st
            if isinstance(ss, dict):
                ss[_CATALOG_SESSION_KEY] = merged
        except Exception:
            pass

    return merged


#: The outcome of this thread's most recent catalog write. A Streamlit run is one thread, so a
#: caller can ask whether the write it just made was stored without changing every signature.
_LAST_SAVE = threading.local()


def last_media_catalog_save_ok() -> bool:
    """Whether this thread's most recent ``save_media_catalog`` was stored (True if none ran)."""
    return bool(getattr(_LAST_SAVE, "ok", True))


#: Shown instead of "saved" when the account did not confirm the save.
NOT_IN_ACCOUNT = "It is not in your account yet. Please try saving again in a moment, before closing this page."
AUDIO_NOT_UPLOADED = "audio_not_uploaded"


def audio_is_in_account(row: dict[str, Any] | None, *, has_audio: bool | None = None) -> bool:
    """Whether the audio itself is stored in the account (a file on the app's server is only temporary). True when
    there is no audio to store; ``has_audio`` says so when the row alone cannot."""
    r = row or {}
    if has_audio is None:
        has_audio = bool(r.get("local_path") or r.get("storage_error"))
    return bool(r.get("storage_ref")) or not has_audio or not _cloud_authoritative()


def save_media_catalog(catalog: dict[str, Any], *, st: Any | None = None) -> dict[str, Any]:
    """Persist catalog to local cache and cloud; merge with existing local and cloud rows first.

    The cloud holds the whole catalog as one record, so a write replaces every row in it. What is there now is
    therefore read and merged first, and when it cannot be read it is not replaced: the change is kept locally,
    reported as not saved to the cloud, and reaches it with the next save that can read (2026-11-25).
    """
    ws = _resolve_workspace_id(st=st)
    local_before = _load_local_catalog(st=st)
    incoming = dict(catalog or {})
    incoming.setdefault("workspace_id", ws)
    incoming.setdefault("version", MEDIA_CATALOG_VERSION)
    incoming["updated_at"] = _utc_now_iso()

    safe = merge_catalog(local_before, incoming)
    cloud_read_err: str | None = None
    if _cloud_authoritative():
        cloud_now, cloud_read_err = _load_cloud_catalog(st=st)
        if cloud_now and not cloud_read_err:
            safe = merge_catalog(cloud_now, safe)  # on equal times this save wins
    safe["workspace_id"] = ws
    safe["updated_at"] = _utc_now_iso()

    local_ok, local_err = _save_local_catalog(safe, st=st)
    if cloud_read_err:
        cloud_ok, cloud_err = False, f"cloud_unreadable: {cloud_read_err}"
    else:
        cloud_ok, cloud_err = _save_cloud_catalog(safe, st=st)

    if _cloud_authoritative():
        overall_ok = bool(cloud_ok)
        overall_err = cloud_err or ("" if overall_ok else "cloud_save_failed")
    else:
        overall_ok = bool(local_ok)
        overall_err = local_err or (cloud_err if not cloud_ok and cloud_err else "")

    _append_trace(
        st,
        {
            "phase": "save",
            "persist_version": MEDIA_PERSIST_VERSION,
            "workspace_id": ws,
            "local_path": str(_local_path(st=st)),
            "local_ok": local_ok,
            "local_error": local_err or None,
            "cloud_ok": cloud_ok,
            "cloud_error": cloud_err or None,
            "overall_ok": overall_ok,
            "overall_error": overall_err or None,
            "upload_count": len(safe.get("uploaded_recordings") or []),
            "multitrack_count": len(safe.get("multitrack_sessions") or []),
        },
    )

    _LAST_SAVE.ok = bool(overall_ok)
    if st is not None:
        try:
            ss = st.session_state if hasattr(st, "session_state") else st
            if isinstance(ss, dict):
                ss[_CATALOG_SESSION_KEY] = safe
                ss["_media_last_save_ok"] = overall_ok
                ss["_media_last_save_error"] = overall_err or None
        except Exception:
            pass

    return {
        "ok": overall_ok,
        "error": overall_err,
        "catalog": safe,
        "local_ok": local_ok,
        "cloud_ok": cloud_ok,
    }


def _catalog_from_st(st: Any | None, catalog: dict[str, Any] | None) -> dict[str, Any]:
    if isinstance(catalog, dict) and catalog:
        return catalog
    if st is not None:
        try:
            ss = st.session_state if hasattr(st, "session_state") else st
            if isinstance(ss, dict):
                cached = ss.get(_CATALOG_SESSION_KEY)
                if isinstance(cached, dict) and cached:
                    return cached
        except Exception:
            pass
    return load_media_catalog(st=st)


def _replace_song_document(catalog: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    out = dict(catalog)
    rows = list(out.get("song_documents") or [])
    did = str(row.get("document_id") or "")
    rows = [r for r in rows if str(r.get("document_id") or "") != did]
    rows.append(row)
    out["song_documents"] = rows
    return out


def _song_document_workspace(st: Any | None) -> str:
    """The authorized workspace for a song-document operation (raises ``WorkspaceUnavailable``; never a default stand-in).

    The catalog file is read and written through the ordinary resolver; if that would name a different workspace than the
    authorized one, the operation is refused rather than reading or writing someone else's catalog."""
    from upload_workspace_guard import WorkspaceUnavailable

    ws = _resolve_workspace_id(st=st, strict=True)
    if _resolve_workspace_id(st=st) != ws:
        raise WorkspaceUnavailable("the catalog would be read from another workspace")
    return ws


def add_song_document(st: Any | None, fields: dict[str, Any]) -> dict[str, Any]:
    """Insert one document row and persist. Returns ``(row, result)`` via ``_saved``."""
    from upload_workspace_guard import WORKSPACE_UNAVAILABLE, WorkspaceUnavailable

    try:
        ws = _song_document_workspace(st)
    except WorkspaceUnavailable:
        return {"row": {}, "ok": False, "error": WORKSPACE_UNAVAILABLE}
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    row = migrate_song_document(
        {
            **dict(fields or {}),
            "document_id": str((fields or {}).get("document_id") or "").strip()
            or new_song_document_id(),
            "created_at": now,
            "updated_at": now,
            "workspace_id": ws,
            "deleted": False,
        }
    )
    result = save_media_catalog(_replace_song_document(catalog, row), st=st)
    # The caller has to be able to tell a saved document from one that only looks saved,
    # so the persistence result travels with the row rather than being discarded.
    return {"row": row, "ok": bool(result.get("ok")), "error": str(result.get("error") or "")}


def update_song_document(
    st: Any | None,
    document_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    from upload_workspace_guard import WORKSPACE_UNAVAILABLE, WorkspaceUnavailable, row_in_workspace

    did = str(document_id or "").strip()
    if not did:
        return {"row": {}, "ok": False, "error": "missing_document_id"}
    try:
        ws = _song_document_workspace(st)
    except WorkspaceUnavailable:
        return {"row": {}, "ok": False, "error": WORKSPACE_UNAVAILABLE}
    # Only a row this workspace owns (its own workspace_id, or none - then the catalog holding it is its workspace).
    existing = next((r for r in list_song_documents(st=st) if str(r.get("document_id") or "") == did), None)
    if not existing or not row_in_workspace(existing, ws) or is_song_document_tombstone(existing):
        return {"row": {}, "ok": False, "error": "document_not_found"}
    catalog = _catalog_from_st(st, None)
    merged = {
        **existing,
        **dict(updates or {}),
        "document_id": did,
        "workspace_id": ws,          # an update never moves a row into another workspace
        "updated_at": _utc_now_iso(),
    }
    row = migrate_song_document(merged)
    result = save_media_catalog(_replace_song_document(catalog, row), st=st)
    return {"row": row, "ok": bool(result.get("ok")), "error": str(result.get("error") or "")}


def delete_song_document(st: Any | None, document_id: str) -> dict[str, Any]:
    from upload_workspace_guard import WORKSPACE_UNAVAILABLE, WorkspaceUnavailable, row_in_workspace

    did = str(document_id or "").strip()
    if not did:
        return {"ok": False, "error": "missing_document_id"}
    try:
        ws = _song_document_workspace(st)
    except WorkspaceUnavailable:
        return {"ok": False, "error": WORKSPACE_UNAVAILABLE}
    existing = next((r for r in list_song_documents(st=st) if str(r.get("document_id") or "") == did), None)
    if not existing or not row_in_workspace(existing, ws):
        return {"ok": False, "error": "document_not_found"}
    catalog = _catalog_from_st(st, None)
    tomb = {
        "document_id": did,
        "deleted": True,
        "updated_at": _utc_now_iso(),
        "workspace_id": ws,
    }
    result = save_media_catalog(_replace_song_document(catalog, tomb), st=st)
    return {"ok": bool(result.get("ok")), "error": str(result.get("error") or "")}


def list_song_documents(*, st: Any | None = None) -> list[dict[str, Any]]:
    """Every visible document in this workspace, newest first.

    Empty when the session's authorized workspace cannot be established. A row that names no workspace belongs to the catalog
    that holds it (this workspace's own file); a row naming another workspace is never listed here.
    """
    from upload_workspace_guard import WorkspaceUnavailable

    try:
        ws = _song_document_workspace(st)
    except WorkspaceUnavailable:
        return []
    catalog = load_media_catalog(st=st)
    rows = catalog.get("song_documents") if isinstance(catalog.get("song_documents"), list) else []
    out = []
    for row in normalize_song_documents(rows):
        if not str(row.get("workspace_id") or "").strip():
            row = {**row, "workspace_id": ws}
        if str(row.get("workspace_id") or "").strip() == ws:
            out.append(row)
    return out


def _replace_recording(catalog: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    out = dict(catalog)
    rows = list(out.get("uploaded_recordings") or [])
    rid = str(row.get("recording_id") or "")
    rows = [r for r in rows if str(r.get("recording_id") or "") != rid]
    rows.append(row)
    out["uploaded_recordings"] = rows
    return out


def _replace_multitrack(catalog: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    out = dict(catalog)
    rows = list(out.get("multitrack_sessions") or [])
    mid = str(row.get("multitrack_id") or "")
    rows = [r for r in rows if str(r.get("multitrack_id") or "") != mid]
    rows.append(row)
    out["multitrack_sessions"] = rows
    return out


def _replace_tone_take(catalog: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    out = dict(catalog)
    rows = list(out.get("tone_takes") or [])
    tid = str(row.get("tone_take_id") or "")
    rows = [r for r in rows if str(r.get("tone_take_id") or "") != tid]
    rows.append(row)
    out["tone_takes"] = rows
    return out


def _replace_multitrack_export(catalog: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    out = dict(catalog)
    rows = list(out.get("multitrack_exports") or [])
    eid = str(row.get("export_id") or "")
    rows = [r for r in rows if str(r.get("export_id") or "") != eid]
    rows.append(row)
    out["multitrack_exports"] = rows
    return out


def add_uploaded_recording(st: Any | None, fields: dict[str, Any]) -> dict[str, Any]:
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    ws = _resolve_workspace_id(st=st)
    row = migrate_uploaded_recording(
        {
            **dict(fields or {}),
            "recording_id": new_recording_id(),
            "created_at": now,
            "updated_at": now,
            "workspace_id": ws,
            "deleted": False,
        }
    )
    updated = _replace_recording(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def update_uploaded_recording(
    st: Any | None,
    recording_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    rid = str(recording_id or "").strip()
    if not rid:
        return {}
    catalog = _catalog_from_st(st, None)
    rows = catalog.get("uploaded_recordings") if isinstance(catalog.get("uploaded_recordings"), list) else []
    existing = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("recording_id") or "") == rid:
            existing = migrate_uploaded_recording(row)
            break
    if not existing or is_recording_tombstone(existing):
        return {}
    merged = {**existing, **dict(updates or {}), "recording_id": rid, "updated_at": _utc_now_iso()}
    row = migrate_uploaded_recording(merged)
    updated = _replace_recording(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def delete_uploaded_recording(st: Any | None, recording_id: str) -> bool:
    rid = str(recording_id or "").strip()
    if not rid:
        return False
    catalog = _catalog_from_st(st, None)
    tomb = {
        "recording_id": rid,
        "deleted": True,
        "updated_at": _utc_now_iso(),
        "workspace_id": _resolve_workspace_id(st=st),
    }
    updated = _replace_recording(catalog, tomb)
    result = save_media_catalog(updated, st=st)
    return bool(result.get("ok"))


def add_multitrack_session(st: Any | None, fields: dict[str, Any]) -> dict[str, Any]:
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    ws = _resolve_workspace_id(st=st)
    row = migrate_multitrack_session(
        {
            **dict(fields or {}),
            "multitrack_id": new_multitrack_id(),
            "created_at": now,
            "updated_at": now,
            "workspace_id": ws,
            "deleted": False,
        }
    )
    updated = _replace_multitrack(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def update_multitrack_session(
    st: Any | None,
    multitrack_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    mid = str(multitrack_id or "").strip()
    if not mid:
        return {}
    catalog = _catalog_from_st(st, None)
    rows = catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    existing = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("multitrack_id") or "") == mid:
            existing = migrate_multitrack_session(row)
            break
    if not existing or is_multitrack_tombstone(existing):
        return {}
    merged = {**existing, **dict(updates or {}), "multitrack_id": mid, "updated_at": _utc_now_iso()}
    row = migrate_multitrack_session(merged)
    updated = _replace_multitrack(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def delete_multitrack_session(st: Any | None, multitrack_id: str) -> bool:
    mid = str(multitrack_id or "").strip()
    if not mid:
        return False
    catalog = _catalog_from_st(st, None)
    tomb = {
        "multitrack_id": mid,
        "deleted": True,
        "updated_at": _utc_now_iso(),
        "workspace_id": _resolve_workspace_id(st=st),
    }
    updated = _replace_multitrack(catalog, tomb)
    result = save_media_catalog(updated, st=st)
    return bool(result.get("ok"))


def add_tone_take(st: Any | None, fields: dict[str, Any]) -> dict[str, Any]:
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    ws = _resolve_workspace_id(st=st)
    row = migrate_tone_take(
        {
            **dict(fields or {}),
            "tone_take_id": new_tone_take_id(),
            "created_at": now,
            "updated_at": now,
            "workspace_id": ws,
            "deleted": False,
        }
    )
    updated = _replace_tone_take(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def update_tone_take(
    st: Any | None,
    tone_take_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    tid = str(tone_take_id or "").strip()
    if not tid:
        return {}
    catalog = _catalog_from_st(st, None)
    rows = catalog.get("tone_takes") if isinstance(catalog.get("tone_takes"), list) else []
    existing = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("tone_take_id") or "") == tid:
            existing = migrate_tone_take(row)
            break
    if not existing or is_tone_take_tombstone(existing):
        return {}
    merged = {**existing, **dict(updates or {}), "tone_take_id": tid, "updated_at": _utc_now_iso()}
    row = migrate_tone_take(merged)
    updated = _replace_tone_take(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def delete_tone_take(st: Any | None, tone_take_id: str) -> bool:
    tid = str(tone_take_id or "").strip()
    if not tid:
        return False
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    tomb = {
        "tone_take_id": tid,
        "deleted": True,
        "deleted_at": now,
        "updated_at": now,
        "workspace_id": _resolve_workspace_id(st=st),
    }
    updated = _replace_tone_take(catalog, tomb)
    result = save_media_catalog(updated, st=st)
    return bool(result.get("ok"))


def add_multitrack_export(st: Any | None, fields: dict[str, Any]) -> dict[str, Any]:
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    ws = _resolve_workspace_id(st=st)
    row = migrate_multitrack_export(
        {
            **dict(fields or {}),
            "export_id": new_multitrack_export_id(),
            "created_at": now,
            "updated_at": now,
            "workspace_id": ws,
            "deleted": False,
        }
    )
    updated = _replace_multitrack_export(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def update_multitrack_export(
    st: Any | None,
    export_id: str,
    updates: dict[str, Any],
) -> dict[str, Any]:
    eid = str(export_id or "").strip()
    if not eid:
        return {}
    catalog = _catalog_from_st(st, None)
    rows = catalog.get("multitrack_exports") if isinstance(catalog.get("multitrack_exports"), list) else []
    existing = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("export_id") or "") == eid:
            existing = migrate_multitrack_export(row)
            break
    if not existing or is_multitrack_export_tombstone(existing):
        return {}
    merged = {**existing, **dict(updates or {}), "export_id": eid, "updated_at": _utc_now_iso()}
    row = migrate_multitrack_export(merged)
    updated = _replace_multitrack_export(catalog, row)
    save_media_catalog(updated, st=st)
    return row


def delete_multitrack_export(st: Any | None, export_id: str) -> bool:
    eid = str(export_id or "").strip()
    if not eid:
        return False
    catalog = _catalog_from_st(st, None)
    now = _utc_now_iso()
    tomb = {
        "export_id": eid,
        "deleted": True,
        "deleted_at": now,
        "updated_at": now,
        "workspace_id": _resolve_workspace_id(st=st),
    }
    updated = _replace_multitrack_export(catalog, tomb)
    result = save_media_catalog(updated, st=st)
    return bool(result.get("ok"))


def build_media_ami_payload(
    st: Any | None,
    catalog: dict[str, Any] | None = None,
    *,
    window_days: int = 30,
) -> dict[str, Any]:
    cat = _catalog_from_st(st, catalog)
    return build_media_ami_payload_from_catalog(cat, window_days=window_days)


# Re-export merge for tests
from media_state import merge_media_records  # noqa: E402

__all__ = [
    "MEDIA_ITEM_TYPE",
    "MEDIA_ITEM_KEY",
    "MEDIA_PERSIST_VERSION",
    "load_media_catalog",
    "save_media_catalog",
    "add_uploaded_recording",
    "update_uploaded_recording",
    "delete_uploaded_recording",
    "add_multitrack_session",
    "update_multitrack_session",
    "delete_multitrack_session",
    "add_tone_take",
    "update_tone_take",
    "delete_tone_take",
    "add_multitrack_export",
    "update_multitrack_export",
    "delete_multitrack_export",
    "build_media_ami_payload",
    "merge_media_records",
]
