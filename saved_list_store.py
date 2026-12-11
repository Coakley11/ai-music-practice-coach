"""Safe saving for lists kept in ONE cloud record (the Practice Log; the recordings index with its Tone takes).

Saving such a list replaces all of it, so a save must never start from a guess about what the cloud holds:
* the record is read fresh, not from this session's read cache, and an unreadable record is never replaced;
* this device's rows are merged onto what was read;
* the write lands only if the record is still exactly as it was read; otherwise another device saved in between,
  and the record is read and merged again.
"""
from __future__ import annotations

import random
import time
from datetime import datetime, timezone
from typing import Any, Callable

APP_ID = "music"
ATTEMPTS = 5


class SavedListUnreadable(RuntimeError):
    """What the cloud holds could not be determined, so it was not replaced."""


def _stamp() -> str:
    # Microseconds: the next writer compares this value to learn whether the record changed since it was read.
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _key_params(item_type: str, item_key: str) -> dict[str, str]:
    import suite_storage_supabase as s

    return {"user_id": f"eq.{s._scoped_user_id()}", "app": f"eq.{s._scoped_storage_app(APP_ID)}",
            "item_type": f"eq.{item_type}", "item_key": f"eq.{item_key}"}


def read_record(item_type: str, item_key: str) -> dict[str, Any] | None:
    """The stored record read fresh (``payload``, ``valid``, ``updated_at``), or None when there is none.
    Raises ``SavedListUnreadable`` for anything else."""
    import suite_storage_supabase as s

    try:
        params = {"select": "payload,valid,updated_at", **_key_params(item_type, item_key), "limit": "2"}
        cache_key = s._cache_key("GET", s._TABLE_SAVED, params)
        s._read_cache_bucket().pop(cache_key, None)
        try:
            rows = s._request("GET", s._TABLE_SAVED, params=params, prefer="return=representation")
        finally:
            s._read_cache_bucket().pop(cache_key, None)
    except Exception as exc:
        raise SavedListUnreadable(f"{type(exc).__name__}: {exc}"[:200]) from exc
    if not isinstance(rows, list) or len(rows) > 1 or (rows and not isinstance(rows[0], dict)):
        raise SavedListUnreadable("unexpected answer from the cloud")
    if rows and not isinstance(rows[0].get("payload"), dict):
        raise SavedListUnreadable("the stored record is not readable")
    return rows[0] if rows else None


def store_merged(
    *,
    item_type: str,
    item_key: str,
    title: str,
    workspace_id: str,
    merge: Callable[[dict[str, Any]], dict[str, Any]],
    holds_all: Callable[[dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    """Merge this device's rows onto the stored record and save. Returns the payload that is now stored.

    ``merge(stored_payload)`` must return the complete new payload; it is called again after a concurrent save.
    ``holds_all(stored_payload)`` tells whether this device's rows are all stored; it settles a write whose answer was
    lost when another device has saved since.
    Raises ``SavedListUnreadable`` (record untouched) or ``RuntimeError`` (not stored, or not confirmed).
    """
    import suite_storage_supabase as s
    from studio_history_cloud import json_safe

    last_error = ""
    for attempt in range(ATTEMPTS):
        if attempt:
            time.sleep(random.uniform(0.02, 0.08) * attempt)
        row = read_record(item_type, item_key)
        live = row is not None and row.get("valid", True)
        stored = row["payload"] if live else {}
        owner = str(stored.get("workspace_id") or "").strip().lower()
        if owner and owner != str(workspace_id).strip().lower():
            raise SavedListUnreadable("the stored record belongs to another workspace")
        payload = json_safe(merge(stored))
        stamp = _stamp()
        body = {"title": title[:120], "payload": payload, "valid": True, "updated_at": stamp}
        keys = _key_params(item_type, item_key)
        try:
            if row is None:
                rows = s._request("POST", s._TABLE_SAVED, params={"on_conflict": s._SAVED_ITEM_CONFLICT_COLS, "select": "item_key"},
                                  json_body={**{k: v[3:] for k, v in keys.items()}, **body},
                                  prefer="resolution=ignore-duplicates,return=representation")
            else:
                seen = row.get("updated_at")
                rows = s._request("PATCH", s._TABLE_SAVED, json_body=body, prefer="return=representation",
                                  params={**keys, "updated_at": f"eq.{seen}" if seen else "is.null", "select": "item_key"})
        except Exception as exc:
            # The write may have landed although its answer was lost: only the record itself can tell.
            last_error = f"{type(exc).__name__}: {exc}"[:200]
            now = read_record(item_type, item_key)
            if now is not None and _same_time(now.get("updated_at"), stamp):
                return payload
            if now is not None and now.get("valid", True) and holds_all is not None and holds_all(now["payload"]):
                return now["payload"]
            raise RuntimeError(f"not saved to the cloud ({last_error})") from exc
        if isinstance(rows, list) and rows:
            return payload
        last_error = "another device kept saving at the same moment"
    raise RuntimeError(f"not saved to the cloud ({last_error})")


def _same_time(a: Any, b: Any) -> bool:
    try:
        return datetime.fromisoformat(str(a)) == datetime.fromisoformat(str(b))
    except ValueError:
        return False
