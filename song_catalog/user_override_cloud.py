"""Cloud persistence for personal catalog-song overrides (chart edits and User Verified status).

An override is one user's private version of a shared catalog song. The shared catalog (Python source)
is never written. Overrides are stored per account in ``suite_saved_items`` (item_type ``chart_override``)
through the same account-scoped helpers custom songs use, so the existing user_id / workspace scoping,
conflict handling and soft-delete behaviour all apply.

Rules (see ``merge_overrides``):
  * the local JSON file stays the fast read path; the cloud row is the durable copy;
  * newer ``saved_at`` wins; a tie keeps the cloud copy;
  * a cloud read that fails or returns nothing NEVER removes a local entry;
  * only an explicit tombstone (the user's "Revert to catalog") removes an entry, and only when the
    tombstone is newer than the local edit;
  * every overwrite keeps the previous version in ``payload.previous`` and a tombstone keeps its payload,
    so one bad write or an accidental revert can be undone;
  * local-only entries (edits made before this feature) are uploaded, never discarded (migration).
"""

from __future__ import annotations

import copy
import json
import shutil
from datetime import datetime, timezone
from typing import Any

APP_ID = "music"
ITEM_TYPE = "chart_override"  # chart store (kept for callers/tests)
SCHEMA_VERSION = 1
KIND_CHART, KIND_CONTENT = "chart", "content"


def _kinds() -> dict[str, dict[str, Any]]:
    """The two personal per-song stores. ``content`` = lyrics, cues, section layout, notes, karaoke markers."""
    from song_catalog import user_overrides as uo
    from song_catalog import user_song_content as usc

    return {
        KIND_CHART: {"item_type": "chart_override", "doc_key": "overrides", "load": uo.load_overrides_document,
                     "save": uo.save_overrides_document, "path": uo.overrides_path,
                     "has_data": lambda e: bool(e.get("sections"))},
        KIND_CONTENT: {"item_type": "song_content", "doc_key": "songs", "load": usc.load_content_document,
                       "save": usc.save_content_document, "path": usc.user_content_path,
                       "has_data": lambda e: any(e.get(k) for k in ("section_lyrics", "lyric_cues", "section_layout",
                                                                    "performance_notes", "karaoke_markers"))},
    }
MAX_ROWS = 2000
_KEY_PREFIX = "ovr|"


def cloud_item_key(storage_key: str) -> str:
    """Item key for an override. Derived from the catalog identity ``title|artist`` (lower-cased)."""
    k = str(storage_key or "").strip().lower()
    return f"{_KEY_PREFIX}{k}" if k and "|" in k else ""


def _parse_ts(value: Any) -> float:
    if not value:
        return 0.0
    try:
        text = str(value).replace("Z", "+00:00")
        return datetime.fromisoformat(text).timestamp()
    except (TypeError, ValueError):
        return 0.0


def _cloud_available() -> bool:
    try:
        from studio_history_cloud import cloud_enabled

        return bool(cloud_enabled())
    except Exception:
        return False


def _durable() -> bool:
    try:
        from custom_song_library import cloud_storage_status

        return bool(cloud_storage_status().get("durable"))
    except Exception:
        return False


def _safe_entry(entry: dict[str, Any]) -> dict[str, Any]:
    return json.loads(json.dumps(entry, default=str))


def push_override(storage_key: str, entry: dict[str, Any], kind: str = KIND_CHART) -> tuple[bool, str | None]:
    """Upload one personal entry. Keeps the prior cloud version in ``previous``. Never raises."""
    item_key = cloud_item_key(storage_key)
    if not item_key:
        return False, "bad_key"
    cfg = _kinds().get(kind)
    if cfg is None:
        return False, "bad_kind"
    if not isinstance(entry, dict) or not cfg["has_data"](entry):
        return False, "empty_entry"  # never upload an empty chart / empty lyrics over a real one
    if not _cloud_available() or not _durable():
        return False, "cloud_unavailable"
    try:
        from suite_account import load_saved_item_state, remember_saved_item

        previous = None
        try:
            row = load_saved_item_state(cfg["item_type"], item_key, app=APP_ID)
        except Exception:
            row = None
        if isinstance(row, dict):
            old = (row.get("payload") or {}).get("entry")
            if isinstance(old, dict) and cfg["has_data"](old):
                previous = old
        payload = {
            "schema": SCHEMA_VERSION,
            "kind": kind,
            "key": storage_key,
            "entry": _safe_entry(entry),
            "previous": previous,
            "written_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        }
        title = f"{entry.get('title') or storage_key} — {entry.get('artist') or ''}".strip(" —")
        result = remember_saved_item(APP_ID, cfg["item_type"], item_key, title=title, payload=payload)
        if isinstance(result, dict) and result.get("write_mode") == "skipped":
            return False, "cloud_write_skipped"
        return True, None
    except Exception as exc:  # noqa: BLE001 - a failed cloud write must not break a local save
        return False, f"{type(exc).__name__}: {exc}"[:200]


def push_delete(storage_key: str, kind: str = KIND_CHART) -> tuple[bool, str | None]:
    """Tombstone one entry (``valid`` = false; the payload is kept so a revert can be undone)."""
    item_key = cloud_item_key(storage_key)
    cfg = _kinds().get(kind)
    if not item_key or cfg is None:
        return False, "bad_key"
    if not _cloud_available() or not _durable():
        return False, "cloud_unavailable"
    try:
        from suite_account import forget_saved_item

        forget_saved_item(APP_ID, cfg["item_type"], item_key)
        return True, None
    except Exception as exc:  # noqa: BLE001
        return False, f"{type(exc).__name__}: {exc}"[:200]


def _list_cloud_rows(item_type: str) -> list[dict[str, Any]]:
    from suite_account import load_saved_items

    return load_saved_items(app=APP_ID, item_type=item_type, limit=MAX_ROWS)


def _tombstones(item_type: str) -> dict[str, float]:
    """``storage_key -> time the entry was reverted``, for this account."""
    from suite_account import load_deleted_item_keys, load_saved_item_state

    out: dict[str, float] = {}
    for item_key in load_deleted_item_keys(item_type, app=APP_ID):
        row = load_saved_item_state(item_type, item_key, app=APP_ID) or {}
        key = str((row.get("payload") or {}).get("key") or item_key[len(_KEY_PREFIX):])
        out[key] = _parse_ts(row.get("updated_at"))
    return out


def merge_overrides(
    local: dict[str, dict[str, Any]],
    cloud: dict[str, dict[str, Any]],
    tombstones: dict[str, float],
) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Pure merge. Returns ``(merged, keys_to_upload)``. Never drops a local entry without a newer tombstone."""
    merged: dict[str, dict[str, Any]] = {}
    upload: list[str] = []
    for key in set(local) | set(cloud):
        l_entry, c_entry = local.get(key), cloud.get(key)
        l_ts = _parse_ts((l_entry or {}).get("saved_at"))
        c_ts = _parse_ts((c_entry or {}).get("saved_at"))
        dead_at = tombstones.get(key)
        if l_entry and c_entry:
            winner = l_entry if l_ts > c_ts else c_entry
            merged[key] = copy.deepcopy(winner)
            if winner is l_entry:
                upload.append(key)
        elif c_entry:
            merged[key] = copy.deepcopy(c_entry)
        elif l_entry:
            if dead_at is not None and dead_at >= l_ts:
                continue  # the user reverted this song after that local edit
            merged[key] = copy.deepcopy(l_entry)
            upload.append(key)  # pre-existing local edit: migrate it up
    return merged, sorted(upload)


def sync_overrides(*, backup: bool = True, kind: str = KIND_CHART) -> dict[str, Any]:
    """Merge the account's cloud entries of one store into its local file and upload local-only entries.

    Returns a small status dict. On any cloud read problem the local file is left untouched.
    """
    cfg = _kinds()[kind]
    status: dict[str, Any] = {"ok": False, "error": "", "pulled": 0, "pushed": 0, "dropped": 0, "kind": kind}
    if not _cloud_available() or not _durable():
        status["error"] = "cloud_unavailable"
        return status
    try:
        rows = _list_cloud_rows(cfg["item_type"])
        tombs = _tombstones(cfg["item_type"])
    except Exception as exc:  # noqa: BLE001
        status["error"] = f"cloud_read_failed: {type(exc).__name__}"
        return status  # fail closed: never merge from a failed read

    cloud: dict[str, dict[str, Any]] = {}
    for row in rows:
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        entry = payload.get("entry")
        key = str(payload.get("key") or "")
        if isinstance(entry, dict) and cfg["has_data"](entry) and key:
            cloud[key] = entry

    doc = cfg["load"]()
    local = dict(doc.get(cfg["doc_key"]) or {})
    merged, upload = merge_overrides(local, cloud, tombs)
    status["pulled"] = sum(1 for k in merged if k in cloud and merged[k] != local.get(k))
    status["dropped"] = len([k for k in local if k not in merged])

    if merged != local:
        path = cfg["path"]()
        if backup and path.is_file():
            shutil.copy2(path, path.with_suffix(".json.bak"))
        doc[cfg["doc_key"]] = merged
        cfg["save"](doc)

    pushed = 0
    for key in upload:
        ok, _err = push_override(key, merged[key], kind)
        pushed += 1 if ok else 0
    status["pushed"] = pushed
    status["ok"] = True
    return status


def sync_all() -> dict[str, dict[str, Any]]:
    """Both personal stores: chart overrides, then lyrics/cues/notes/karaoke content."""
    return {k: sync_overrides(kind=k) for k in (KIND_CHART, KIND_CONTENT)}


def restore_previous_version(storage_key: str, kind: str = KIND_CHART) -> dict[str, Any] | None:
    """The version saved before the latest write (or the reverted version itself after a revert). Read-only."""
    item_key = cloud_item_key(storage_key)
    cfg = _kinds().get(kind)
    if not item_key or cfg is None or not _cloud_available():
        return None
    try:
        from suite_account import load_saved_item_state

        row = load_saved_item_state(cfg["item_type"], item_key, app=APP_ID)
    except Exception:
        return None
    payload = (row or {}).get("payload") or {}
    if row and not row.get("valid"):
        return payload.get("entry")  # reverted: the reverted version itself
    return payload.get("previous")


def storage_note() -> str:
    """One honest sentence about how durable a personal save is right now (shown after a save)."""
    if _cloud_available() and _durable():
        return "Your edit is saved to your account and is kept across restarts and redeploys."
    return "Saved on this server only: a restart or redeploy can reset it, so export a backup."


_SYNCED_FLAG = "_chart_override_cloud_synced"


def ensure_overrides_synced(session_state: Any) -> dict[str, Any] | None:
    """Sync once per browser session (egress-friendly). ``None`` when already done or not applicable.

    The app builds its song catalog before this runs, so when the sync changed a local file the page that is
    about to render would still show the pre-sync chart or lyrics. In that case the catalog cache is dropped,
    the chart revision is bumped and the script is rerun once (the flag is set first, so it cannot loop).
    """
    try:
        if session_state.get(_SYNCED_FLAG):
            return None
        status = sync_all()
        if any(v.get("ok") for v in status.values()) or all(v.get("error") != "cloud_unavailable" for v in status.values()):
            session_state[_SYNCED_FLAG] = True  # a failed read retries on the next session, not every rerun
        changed = any(v.get("pulled") or v.get("dropped") for v in status.values())
        if changed:
            try:
                from song_catalog.catalog import clear_catalog_cache

                clear_catalog_cache()
            except Exception:  # noqa: BLE001
                pass
            session_state["_user_chart_overrides_revision"] = int(session_state.get("_user_chart_overrides_revision") or 0) + 1
            try:
                import streamlit as st  # noqa: WPS433

                st.rerun()  # raises Streamlit's control-flow exception; deliberately not swallowed
            except ImportError:
                pass
        return status
    except Exception:  # noqa: BLE001
        return None
