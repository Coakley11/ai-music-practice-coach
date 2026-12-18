"""
Supabase PostgREST backend for cross-deployment suite activity.
"""

from __future__ import annotations

import copy
import json
import logging
from collections import deque
from activity_time import normalize_timestamp_iso, utc_now_iso
from datetime import datetime, timezone
from typing import Any

from suite_storage_config import SuiteCloudConfig, get_auth_api_key, get_cloud_config, reset_cloud_config_cache

MAX_EVENTS = 2000
ACTIVE_APP_KEYS = frozenset(
    {
        "music",
        "investment",
        "baseball",
        "nba",
        "applied_intelligence",
        "future_lens",
    }
)

_TABLE_USERS = "suite_users"
_TABLE_EVENTS = "suite_activity_events"
_TABLE_STATE = "suite_app_current_state"
_TABLE_RESUME = "suite_resume_items"
_TABLE_SAVED = "suite_saved_items"
_TABLE_SETTINGS = "suite_user_settings"
_SAVED_ITEM_CONFLICT_COLS = "user_id,app,item_type,item_key"
_FULL_SESSION_KEY = "full_session"
_READ_CACHE_KEY = "_suite_supabase_get_cache"
#: Highest workspace revision this row has ever held. Every write keeps it, so a row that once carried a
#: workspace can never look brand-new again (no adoption, no restart from revision 1).
HIGH_WATER_KEY = "workspace_revision_high_water"
_WRITER_SESSION_KEY = "writer_session"
#: Keys only a workspace (CAS) write may set; a page/activity save never carries them.
_WORKSPACE_ONLY_KEYS = frozenset({_FULL_SESSION_KEY, "workspace_revision", HIGH_WATER_KEY, _WRITER_SESSION_KEY})
_ACTIVITY_SAVE_ATTEMPTS = 3
_log = logging.getLogger(__name__)
#: Recent refused or skipped state writes (process-wide, newest last) for diagnostics and tests.
STATE_WRITE_REFUSALS: deque[dict[str, Any]] = deque(maxlen=100)


class StateRowReadError(RuntimeError):
    """The stored state row could not be read, so nothing may be written on top of it."""


def _record_state_write_refusal(app_key: str, reason: str, **detail: Any) -> dict[str, Any]:
    entry = {"app": app_key, "reason": reason, "at": datetime.now(timezone.utc).isoformat(timespec="seconds"), **detail}
    STATE_WRITE_REFUSALS.append(entry)
    _log.warning("suite state write refused: app=%s reason=%s detail=%s", app_key, reason, detail)
    return entry


def _read_cache_bucket() -> dict[tuple[str, str, tuple[tuple[str, str], ...]], tuple[int, Any]]:
    try:
        import streamlit as st  # noqa: WPS433

        raw = st.session_state.get(_READ_CACHE_KEY)
        if isinstance(raw, dict):
            return raw
        bucket: dict[tuple[str, str, tuple[tuple[str, str], ...]], tuple[int, Any]] = {}
        st.session_state[_READ_CACHE_KEY] = bucket
        return bucket
    except Exception:
        return {}


def _cache_key(method: str, path: str, params: dict[str, str] | None) -> tuple[str, str, tuple[tuple[str, str], ...]]:
    items = tuple(sorted((params or {}).items()))
    return (method.upper(), path, items)


def _invalidate_read_cache_for_table(table: str) -> None:
    bucket = _read_cache_bucket()
    if not bucket:
        return
    drop = [k for k in bucket if k[1] == table or k[1].startswith(f"{table}/")]
    for key in drop:
        bucket.pop(key, None)


def _row_to_state_dict(row: dict[str, Any], *, logical: str) -> dict[str, Any]:
    metrics = row.get("metrics")
    if not isinstance(metrics, dict):
        metrics = {}
    page = str(row.get("page") or "")
    if not page.strip():
        full_session = metrics.get(_FULL_SESSION_KEY)
        if isinstance(full_session, dict):
            page = str(full_session.get("view_mode") or full_session.get("page") or "")
    return {
        "page": page,
        "summary": str(row.get("summary") or ""),
        "metrics": metrics,
        "updated_at": str(row.get("updated_at") or "")[:19],
    }


def load_current_state_meta_for_app(app: str) -> dict[str, Any]:
    """Lightweight row metadata for one app (no metrics / full_session download)."""
    from suite_workspace import logical_storage_app_key

    storage_app = _scoped_storage_app(app)
    logical = logical_storage_app_key(storage_app)
    if logical not in ACTIVE_APP_KEYS:
        return {}
    params: dict[str, str] = {
        "select": "app,page,summary,updated_at",
        "app": f"eq.{storage_app}",
        "limit": "1",
    }
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    with _egress("load_current_state_meta_for_app"):
        rows = _request("GET", _TABLE_STATE, params=params, prefer="return=representation")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return {}
    row = rows[0]
    return {
        "app": logical,
        "page": str(row.get("page") or ""),
        "summary": str(row.get("summary") or ""),
        "updated_at": str(row.get("updated_at") or "")[:19],
    }


def load_current_state_for_app(app: str) -> dict[str, Any]:
    """Fetch one app's state row including metrics/full_session (not all apps)."""
    from suite_workspace import logical_storage_app_key

    storage_app = _scoped_storage_app(app)
    logical = logical_storage_app_key(storage_app)
    if logical not in ACTIVE_APP_KEYS:
        return {}
    params: dict[str, str] = {
        "select": "app,page,summary,metrics,updated_at",
        "app": f"eq.{storage_app}",
        "limit": "1",
    }
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    with _egress("load_current_state_for_app"):
        rows = _request("GET", _TABLE_STATE, params=params, prefer="return=representation")
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return {}
    return _row_to_state_dict(rows[0], logical=logical)


def load_current_states_summary() -> dict[str, dict[str, Any]]:
    """All workspace apps — page/summary/updated_at only (no metrics blobs)."""
    from suite_workspace import logical_storage_app_key

    allowed = frozenset(_workspace_storage_app_keys())  # only keys this session is authorised for
    if not allowed:  # nothing authorised: never fall back to an unfiltered query
        return {}
    params: dict[str, str] = {"select": "app,page,summary,updated_at"}
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    if allowed:
        params["app"] = f"in.({','.join(sorted(allowed))})"
    with _egress("load_current_states_summary"):
        rows = _request("GET", _TABLE_STATE, params=params, prefer="return=representation")
    if not isinstance(rows, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        storage_app = str(row.get("app") or "")
        if storage_app not in allowed:
            continue
        logical = logical_storage_app_key(storage_app)
        if logical not in ACTIVE_APP_KEYS:
            continue
        out[logical] = {
            "page": str(row.get("page") or ""),
            "summary": str(row.get("summary") or ""),
            "metrics": {},
            "updated_at": str(row.get("updated_at") or "")[:19],
        }
    return out


_UNREAD = object()


def _read_state_row_strict(scoped_app_key: str) -> dict[str, Any] | None:
    """Fresh read of the stored state row: ``{"metrics", "updated_at"}``, or ``None`` when no row exists.

    Never served from the per-session read cache (a cached copy can predate another device's save) and never
    fails open: any error, an unexpected response shape or an ambiguous match raises ``StateRowReadError``.
    """
    params: dict[str, str] = {
        "select": "metrics,updated_at",
        "app": f"eq.{scoped_app_key}",
        "limit": "2",
    }
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    cache_key = _cache_key("GET", _TABLE_STATE, params)
    _read_cache_bucket().pop(cache_key, None)
    try:
        rows = _request("GET", _TABLE_STATE, params=params, prefer="return=representation")
    except Exception as exc:  # network, HTTP error, auth, timeout
        raise StateRowReadError(f"state row read failed: {type(exc).__name__}: {exc}") from exc
    finally:
        _read_cache_bucket().pop(cache_key, None)
    if not isinstance(rows, list):
        raise StateRowReadError(f"state row read returned {type(rows).__name__}, not a list")
    if not rows:
        return None
    if len(rows) > 1:
        raise StateRowReadError("state row read matched more than one row")
    row = rows[0]
    if not isinstance(row, dict):
        raise StateRowReadError("state row read returned a non-object row")
    raw = row.get("metrics")
    if raw is not None and not isinstance(raw, dict):
        raise StateRowReadError("stored metrics is not an object")
    return {"metrics": dict(raw or {}), "updated_at": row.get("updated_at")}


def _revision_high_water(metrics: dict[str, Any] | None) -> int:
    """Highest revision the row has carried: the stored marker or the current revision, whichever is larger."""
    m = metrics if isinstance(metrics, dict) else {}
    try:
        marker = int(m.get(HIGH_WATER_KEY) or 0)
    except (TypeError, ValueError):
        marker = 0
    return max(marker, metrics_workspace_revision(m))


def _merge_state_metrics(
    scoped_app_key: str,
    incoming: dict[str, Any] | None,
    *,
    prior: Any = _UNREAD,
) -> dict[str, Any]:
    """Shallow-merge metrics onto the stored row; preserve ``full_session`` when incoming omits it.

    Fails closed: when the stored row cannot be read this raises ``StateRowReadError`` instead of returning
    the incoming metrics alone (which, written with merge-duplicates, replaced the whole stored workspace).
    """
    new_metrics = dict(incoming or {})
    if prior is _UNREAD:
        row = _read_state_row_strict(scoped_app_key)
        prior = (row or {}).get("metrics") or {}
    prior = prior if isinstance(prior, dict) else {}
    if not prior:
        return new_metrics
    merged = dict(prior)
    merged.update(new_metrics)
    if _FULL_SESSION_KEY not in new_metrics and _FULL_SESSION_KEY in prior:
        merged[_FULL_SESSION_KEY] = prior[_FULL_SESSION_KEY]
    return _keep_saved_karaoke_setlist(scoped_app_key, merged, prior)


def _now_iso() -> str:
    # UTC with an explicit offset. Naive local time was stored in timestamptz columns (read back as UTC),
    # skewing every cloud timestamp by the server's UTC offset and breaking cloud-vs-disk freshness.
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat(timespec="seconds")


def _headers(cfg: SuiteCloudConfig, *, prefer: str = "return=minimal") -> dict[str, str]:
    return {
        "apikey": cfg.key,
        "Authorization": f"Bearer {cfg.key}",
        "Content-Type": "application/json",
        "Prefer": prefer,
    }


def _egress(source: str):
    try:
        from suite_egress_trace import egress_source

        return egress_source(source)
    except ImportError:
        from contextlib import nullcontext

        return nullcontext()


def _request(
    method: str,
    path: str,
    *,
    cfg: SuiteCloudConfig | None = None,
    params: dict[str, str] | None = None,
    json_body: Any = None,
    prefer: str = "return=minimal",
) -> Any:
    import requests  # lazy import — available in all suite apps

    config = cfg or get_cloud_config()
    if config is None:
        raise RuntimeError("Supabase is not configured")

    table = str(path or "").split("/", 1)[0]
    method_u = method.upper()
    cache_key = _cache_key(method_u, table, params)
    cached = False
    if method_u == "GET":
        bucket = _read_cache_bucket()
        hit = bucket.get(cache_key)
        if hit is not None:
            cached = True
            try:
                from suite_egress_trace import record_egress

                record_egress(
                    method=method_u,
                    path=table,
                    bytes_in=hit[0],
                    cached=True,
                )
            except ImportError:
                pass
            return hit[1]

    url = f"{config.url}/rest/v1/{path}"
    response = requests.request(
        method,
        url,
        headers=_headers(config, prefer=prefer),
        params=params,
        json=json_body,
        timeout=15,
    )
    if response.status_code >= 400:
        detail = response.text[:500]
        raise RuntimeError(f"Supabase {method} {path} failed ({response.status_code}): {detail}")
    bytes_in = len(response.content or b"")
    bytes_out = 0
    if json_body is not None:
        try:
            bytes_out = len(json.dumps(json_body, default=str).encode("utf-8"))
        except Exception:
            bytes_out = 0
    try:
        from suite_egress_trace import record_egress

        record_egress(method=method_u, path=table, bytes_in=bytes_in, bytes_out=bytes_out, cached=False)
    except ImportError:
        pass
    if method_u != "GET":
        _invalidate_read_cache_for_table(table)
    if not response.content:
        return None
    try:
        parsed = response.json()
    except json.JSONDecodeError:
        parsed = None
    if method_u == "GET" and parsed is not None:
        _read_cache_bucket()[cache_key] = (bytes_in, parsed)
    return parsed


def normalize_app_key(app: str) -> str:
    cleaned = str(app or "").strip()
    if cleaned == "math":
        return "applied_intelligence"
    return cleaned


def _enforce_owned_app_key(app_key: str) -> str:
    """Refuse a workspace-scoped cloud key the signed-in user is not authorised for.

    Every table call here uses the service key, so row-level security never protects these rows: the
    application is the only gate. With sign-in enabled, a workspace key (``music``, ``music__<slug>``) is
    allowed only for an authenticated session whose allowed workspaces contain that slug (an ordinary
    user: exactly their own; an operator-authorised admin: the admin set). No session -> refused.
    Refused too when the check cannot be made, or when a store is configured without sign-in.
    Internal non-workspace apps (names starting with ``_``) are scoped by ``user_id`` and exempt.
    """
    if str(app_key or "").startswith("_"):
        return app_key
    try:
        import streamlit as st  # noqa: WPS433
        from suite_auth import allowed_workspaces_for_session, is_auth_enabled, is_authenticated
        from suite_storage_config import cloud_identity_misconfigured
        from suite_workspace import normalize_workspace_id
    except ImportError as exc:
        raise PermissionError("cloud state access could not be checked") from exc
    if not is_auth_enabled():
        if cloud_identity_misconfigured():
            raise PermissionError("cloud storage is off while sign-in is not enabled")
        return app_key
    ss = st.session_state
    if not is_authenticated(ss):
        raise PermissionError("cloud state access requires a signed-in account")
    suffix = app_key.split("__", 1)[1] if "__" in app_key else "daniel"
    allowed = {normalize_workspace_id(w) for w in allowed_workspaces_for_session(ss)}
    if normalize_workspace_id(suffix) not in allowed:
        raise PermissionError("cloud state key is outside the signed-in account's workspaces")
    return app_key


def _scoped_storage_app(app: str) -> str:
    """Workspace-scoped cloud key (Daniel keeps legacy unscoped); always authorisation-checked."""
    app_key = normalize_app_key(app)
    if "__" in app_key:
        return _enforce_owned_app_key(app_key)
    try:
        from suite_workspace import scoped_cloud_app_id

        scoped = scoped_cloud_app_id(app_key)
    except Exception:
        scoped = app_key
    return _enforce_owned_app_key(scoped)


def _workspace_storage_app_keys() -> list[str]:
    try:
        from suite_workspace import workspace_storage_app_keys

        keys = sorted(workspace_storage_app_keys())
    except Exception:
        keys = [normalize_app_key(app) for app in sorted(ACTIVE_APP_KEYS)]
    allowed: list[str] = []
    for key in keys:  # list queries only ever cover keys this session is authorised for
        try:
            allowed.append(_enforce_owned_app_key(key))
        except PermissionError:
            continue
    return allowed


def _scoped_user_id() -> str:
    from suite_user import get_account_user_id

    return get_account_user_id()


def _cloud_user_id() -> str | None:
    uid = _scoped_user_id()
    if not uid or uid.startswith("local:"):
        return None
    return uid


def _apply_user_scope_params(params: dict[str, str]) -> None:
    """
    Match activity rows written with cloud user_id or legacy null user_id rows.

    Single-tenant suite: null user_id rows are legacy writes before auth-scoped ids.
    """
    uid = _cloud_user_id()
    if uid:
        params["or"] = f"(user_id.eq.{uid},user_id.is.null)"
    else:
        params["user_id"] = "is.null"


def ensure_user_row(
    external_id: str,
    *,
    email: str = "",
    display_name: str = "",
) -> str:
    """Create or fetch suite_users row; returns Supabase UUID."""
    ext = str(external_id or "default").strip() or "default"
    existing = _request(
        "GET",
        _TABLE_USERS,
        params={
            "select": "id",
            "external_id": f"eq.{ext}",
            "limit": "1",
        },
        prefer="return=representation",
    )
    if isinstance(existing, list) and existing and isinstance(existing[0], dict):
        row_id = str(existing[0].get("id") or "").strip()
        if row_id:
            return row_id
    created = _request(
        "POST",
        _TABLE_USERS,
        json_body={
            "external_id": ext,
            "email": email or "",
            "display_name": display_name or ext.replace("_", " ").title(),
        },
        prefer="return=representation",
    )
    if isinstance(created, list) and created and isinstance(created[0], dict):
        row_id = str(created[0].get("id") or "").strip()
        if row_id:
            return row_id
    if isinstance(created, dict):
        row_id = str(created.get("id") or "").strip()
        if row_id:
            return row_id
    raise RuntimeError(f"Could not resolve suite_users row for external_id={ext!r}")


def ping() -> bool:
    cfg = get_cloud_config()
    if cfg is None:
        return False
    try:
        _request("GET", _TABLE_EVENTS, cfg=cfg, params={"select": "id", "limit": "1"})
        return True
    except Exception:
        return False


_supabase_client: Any | None = None


def get_supabase_client() -> Any:
    """
    Lazy Supabase Python client for Auth API (``client.auth``).

    Requires ``supabase`` package and ``supabase_url`` + auth API key in secrets.
    """
    global _supabase_client
    if _supabase_client is not None:
        return _supabase_client
    cfg = get_cloud_config()
    if cfg is None:
        raise RuntimeError(
            "Supabase is not configured — set supabase_url and supabase_key under [suite_activity]."
        )
    auth_key = get_auth_api_key()
    if not auth_key:
        raise RuntimeError(
            "Supabase Auth key missing — set supabase_anon_key under [suite_activity] "
            "(or SUITE_SUPABASE_ANON_KEY env)."
        )
    try:
        from supabase import create_client
    except ImportError as exc:
        raise RuntimeError(
            "Python package 'supabase' is not installed — add supabase>=2.0.0 to requirements.txt."
        ) from exc
    _supabase_client = create_client(cfg.url, auth_key)
    return _supabase_client


def reset_supabase_client_cache() -> None:
    global _supabase_client
    _supabase_client = None


def append_event(
    app: str,
    event: str,
    *,
    page: str = "",
    metrics: dict[str, Any] | None = None,
) -> str:
    app_key = _scoped_storage_app(app)
    if not app_key:
        return ""
    try:
        from suite_activity_namespace import stamp_activity_metrics

        stamped = stamp_activity_metrics(metrics)
    except ImportError:
        stamped = dict(metrics or {})
    body: dict[str, Any] = {
        "app": app_key,
        "event": event,
        "page": page or "",
        "timestamp": _now_iso(),
        "metrics": stamped,
    }
    uid = _cloud_user_id()
    if uid:
        body["user_id"] = uid
    rows = _request(
        "POST",
        _TABLE_EVENTS,
        json_body=body,
        prefer="return=representation",
    )
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        return str(rows[0].get("id") or "")
    if isinstance(rows, dict):
        return str(rows.get("id") or "")
    return ""


def _load_state_row_metrics(scoped_app_key: str, *, strict: bool = False) -> dict[str, Any]:
    """Stored metrics, ``{}`` when no row. ``strict=True`` (every write path) raises ``StateRowReadError`` on a
    failed read instead of returning ``{}``, which would look like an empty row."""
    if strict:
        row = _read_state_row_strict(scoped_app_key)
        return dict((row or {}).get("metrics") or {})
    params: dict[str, str] = {
        "select": "metrics",
        "app": f"eq.{scoped_app_key}",
        "limit": "1",
    }
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    try:
        rows = _request("GET", _TABLE_STATE, params=params, prefer="return=representation")
    except Exception:
        return {}
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return {}
    raw = rows[0].get("metrics")
    return dict(raw) if isinstance(raw, dict) else {}


def metrics_workspace_revision(metrics: dict[str, Any] | None) -> int:
    try:
        from music_metrics_logical_revision import metrics_logical_workspace_revision

        return metrics_logical_workspace_revision(metrics)
    except ImportError:
        if not isinstance(metrics, dict):
            return 0
        try:
            top = int(metrics.get("workspace_revision") or 0)
            if top > 0:
                return top
        except (TypeError, ValueError):
            pass
        full = metrics.get(_FULL_SESSION_KEY)
        if not isinstance(full, dict):
            return 0
        try:
            from workspace_revision import workspace_revision_from_blob

            return int(workspace_revision_from_blob(full))
        except ImportError:
            return 0


def cas_patch_revision_diagnostics(stored_metrics: dict[str, Any] | None) -> dict[str, Any]:
    try:
        from music_metrics_logical_revision import resolve_logical_stored_revision

        return resolve_logical_stored_revision(stored_metrics)
    except ImportError:
        return {
            "stored_top_level_workspace_revision": None,
            "stored_top_level_present": False,
            "stored_blob_workspace_revision": 0,
            "stored_logical_workspace_revision": metrics_workspace_revision(stored_metrics),
        }


def build_cas_patch_filter_params(
    stored_metrics: dict[str, Any] | None,
    expected_workspace_revision: int,
) -> tuple[dict[str, str], str]:
    from music_metrics_logical_revision import build_cas_patch_filter_params as _build

    params, field, _resolved = _build(stored_metrics, expected_workspace_revision)
    return params, field


def build_cas_patch_filter_params_with_resolution(
    stored_metrics: dict[str, Any] | None,
    expected_workspace_revision: int,
) -> tuple[dict[str, str], str, dict[str, Any]]:
    from music_metrics_logical_revision import build_cas_patch_filter_params as _build

    return _build(stored_metrics, expected_workspace_revision)


def describe_cas_patch_filter(
    stored_metrics: dict[str, Any] | None,
    expected_workspace_revision: int,
) -> str:
    from music_metrics_logical_revision import describe_cas_patch_filter as _describe

    return _describe(stored_metrics, expected_workspace_revision)


def _keep_saved_karaoke_setlist(scoped_app_key: str, merged: dict[str, Any], prior: dict[str, Any]) -> dict[str, Any]:
    """A music save replaces the stored full session; it may not take the saved setlist with it.

    The incoming session can come from a tab that never held the setlist, or from one restored
    off a server disk that had lost it. Only a newer deliberate setlist edit replaces the stored
    one (karaoke_setlist_durability).
    """
    try:
        from suite_workspace import logical_storage_app_key

        if logical_storage_app_key(scoped_app_key) != "music":
            return merged
        from karaoke_setlist_durability import merge_cloud_full_session
    except ImportError:
        return merged
    try:
        incoming_fs = merged.get(_FULL_SESSION_KEY)
        prior_fs = (prior or {}).get(_FULL_SESSION_KEY)
        if isinstance(incoming_fs, dict) and isinstance(prior_fs, dict):
            session = None
            try:
                import streamlit as _st

                session = _st.session_state
            except Exception:
                session = None
            merged = dict(merged)
            merged[_FULL_SESSION_KEY] = merge_cloud_full_session(incoming_fs, prior_fs, session=session)
    except Exception:
        pass
    return merged


def _metrics_for_conditional_write(
    scoped_app_key: str,
    incoming: dict[str, Any] | None,
    *,
    candidate_workspace_revision: int,
    prior: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if prior is None:
        prior = _load_state_row_metrics(scoped_app_key, strict=True)
    prior = dict(prior or {})
    merged = dict(prior)
    incoming_metrics = dict(incoming or {})
    if _FULL_SESSION_KEY in incoming_metrics:
        merged[_FULL_SESSION_KEY] = copy.deepcopy(incoming_metrics[_FULL_SESSION_KEY])
    for key, val in incoming_metrics.items():
        if key != _FULL_SESSION_KEY:
            merged[key] = val
    merged = _keep_saved_karaoke_setlist(scoped_app_key, merged, prior)
    try:
        from music_metrics_logical_revision import sync_metrics_revision_surfaces

        merged = sync_metrics_revision_surfaces(merged, int(candidate_workspace_revision))
    except ImportError:
        merged["workspace_revision"] = int(candidate_workspace_revision)
    high_water = max(_revision_high_water(prior), int(candidate_workspace_revision))
    if high_water > 0:
        merged[HIGH_WATER_KEY] = high_water
    return merged


def metrics_is_metadata_only(metrics: dict[str, Any] | None) -> bool:
    """True for a state row that never carried a workspace: no saved workspace blob, no revision, and no record
    of ever having held one (a row whose workspace was wiped keeps its high-water mark and is NOT adoptable)."""
    m = metrics if isinstance(metrics, dict) else {}
    return bool(m) and _FULL_SESSION_KEY not in m and _revision_high_water(m) <= 0


def save_current_state_conditional_cas(
    app: str,
    *,
    page: str = "",
    summary: str = "",
    metrics: dict[str, Any] | None = None,
    expected_workspace_revision: int,
    candidate_workspace_revision: int,
) -> dict[str, Any]:
    """
    Atomic compare-and-swap for suite_app_current_state.

    Succeeds only when stored metrics.workspace_revision equals expected_workspace_revision,
    or when inserting the first row (expected == 0 and no row exists).
    Never falls back to merge-duplicates upsert.
    Raises ``StateRowReadError`` (nothing written) when the stored row cannot be read.
    """
    logical_app = normalize_app_key(app)
    app_key = _scoped_storage_app(app)
    try:
        from suite_workspace import logical_storage_app_key

        logical_app = logical_storage_app_key(app_key)
    except ImportError:
        pass
    if logical_app not in ACTIVE_APP_KEYS:
        return {
            "accepted": False,
            "rows_affected": 0,
            "write_mode": "skipped",
            "conditional_write_attempted": False,
            "unconditional_upsert_attempted": False,
            "reason": "inactive_app",
        }

    expected = int(expected_workspace_revision or 0)
    candidate = int(candidate_workspace_revision or 0)
    uid = _cloud_user_id()
    try:
        # Fresh read for the diagnostics, the revision checks and the first-save branch below.
        stored_before = _load_state_row_metrics(app_key, strict=True)
    except StateRowReadError as exc:
        _record_state_write_refusal(app_key, "prior_read_failed", path="cas", error=str(exc)[:200],
                                    expected=expected, candidate=candidate)
        raise  # a connection problem, reported as one: calling it a conflict would blame another device
    rev_diag = cas_patch_revision_diagnostics(stored_before)
    high_water = _revision_high_water(stored_before)
    if expected > 0 and stored_before and candidate < max(high_water, expected):
        # Revisions only move forward: a write numbered below what the row holds (or once held) is stale.
        _record_state_write_refusal(app_key, "candidate_below_stored_revision", path="cas", expected=expected,
                                    candidate=candidate, stored_high_water=high_water)
        return {
            "accepted": False,
            "rows_affected": 0,
            "write_mode": "conflict",
            "conditional_write_attempted": False,
            "unconditional_upsert_attempted": False,
            "reason": "candidate_below_stored_revision",
            "expected_workspace_revision": expected,
            "candidate_workspace_revision": candidate,
            "stored_workspace_revision": metrics_workspace_revision(stored_before),
            "stored_high_water_revision": high_water,
            **rev_diag,
        }
    try:
        # Merge onto a second fresh read, as close to the PATCH as possible (the PATCH itself is revision-guarded).
        merged_metrics = _metrics_for_conditional_write(
            app_key,
            metrics,
            candidate_workspace_revision=candidate,
        )
    except StateRowReadError as exc:
        _record_state_write_refusal(app_key, "prior_read_failed", path="cas_merge", error=str(exc)[:200],
                                    expected=expected, candidate=candidate)
        raise  # a connection problem, reported as one: calling it a conflict would blame another device
    patch_body: dict[str, Any] = {
        "page": page or "",
        "summary": summary or "",
        "metrics": merged_metrics,
        "updated_at": _now_iso(),
    }

    base_result: dict[str, Any] = {
        "conditional_write_attempted": True,
        "unconditional_upsert_attempted": False,
        "expected_workspace_revision": expected,
        "candidate_workspace_revision": candidate,
        **rev_diag,
    }

    if expected <= 0:
        existing = stored_before
        if existing and metrics_is_metadata_only(existing):
            # A lightweight page/state save (login, navigation) created this row before any
            # workspace was ever saved. It holds no workspace, so the FIRST workspace save may
            # adopt it - guarded so it only succeeds while the row still has no workspace blob
            # (a concurrent first save by another session leaves 0 rows -> a normal conflict).
            adopt_params: dict[str, str] = {"app": f"eq.{app_key}", f"metrics->{_FULL_SESSION_KEY}": "is.null"}
            if uid:
                adopt_params["user_id"] = f"eq.{uid}"
            rows = _request(
                "PATCH",
                _TABLE_STATE,
                params=adopt_params,
                json_body={
                    "page": page or "",
                    "summary": summary or "",
                    "metrics": merged_metrics,
                    "updated_at": _now_iso(),
                },
                prefer="return=representation",
            )
            count = len(rows) if isinstance(rows, list) else 0
            return {
                **base_result,
                "accepted": count > 0,
                "rows_affected": count,
                "write_mode": "adopt_metadata_row" if count else "conflict",
                "reason": "adopt_metadata_row_ok" if count else "adopt_metadata_row_zero_rows",
            }
        if existing:
            stored = metrics_workspace_revision(existing)
            return {
                **base_result,
                "accepted": False,
                "rows_affected": 0,
                "write_mode": "conflict",
                "reason": "row_exists_expected_zero",
                "stored_workspace_revision": stored,
            }
        insert_body: dict[str, Any] = {
            "app": app_key,
            "page": page or "",
            "summary": summary or "",
            "metrics": merged_metrics,
            "updated_at": _now_iso(),
        }
        if uid:
            insert_body["user_id"] = uid
        try:
            rows = _request(
                "POST",
                _TABLE_STATE,
                json_body=insert_body,
                prefer="return=representation",
            )
        except RuntimeError as exc:
            if _is_duplicate_key_error(exc):
                return {
                    **base_result,
                    "accepted": False,
                    "rows_affected": 0,
                    "write_mode": "conflict",
                    "reason": "insert_duplicate_key",
                }
            raise
        count = len(rows) if isinstance(rows, list) else (1 if rows else 0)
        return {
            **base_result,
            "accepted": count > 0,
            "rows_affected": count,
            "write_mode": "insert",
            "reason": "insert_ok" if count else "insert_no_row",
        }

    filter_params, filter_field, filter_resolution = build_cas_patch_filter_params_with_resolution(
        stored_before, expected
    )
    base_result.update(
        {
            "logical_revision_source": filter_resolution.get("logical_revision_source"),
            "selected_cas_filter_path": filter_resolution.get("selected_cas_filter_path"),
        }
    )
    params: dict[str, str] = {
        "app": f"eq.{app_key}",
        **filter_params,
    }
    if uid:
        params["user_id"] = f"eq.{uid}"

    http_trace: dict[str, Any] = {
        "method": "PATCH",
        "rest_path": f"rest/v1/{_TABLE_STATE}",
        "query_params": dict(params),
        "cas_filter_field": filter_field,
        "logical_revision_source": filter_resolution.get("logical_revision_source"),
        "selected_cas_filter_path": filter_resolution.get("selected_cas_filter_path"),
        "patch_metrics_top_level_revision": merged_metrics.get("workspace_revision"),
    }

    rows = _request(
        "PATCH",
        _TABLE_STATE,
        params=params,
        json_body=patch_body,
        prefer="return=representation",
    )
    count = len(rows) if isinstance(rows, list) else 0
    http_trace["response_row_count"] = count
    if count == 0:
        stored_metrics = _load_state_row_metrics(app_key)
        return {
            **base_result,
            "accepted": False,
            "rows_affected": 0,
            "write_mode": "conflict",
            "reason": "conditional_patch_zero_rows",
            "stored_workspace_revision": metrics_workspace_revision(stored_metrics),
            "cas_http_trace": http_trace,
            "actual_conditional_filter": describe_cas_patch_filter(stored_before, expected),
        }
    return {
        **base_result,
        "accepted": True,
        "rows_affected": count,
        "write_mode": "conditional_patch",
        "reason": "conditional_patch_ok",
        "cas_http_trace": http_trace,
        "actual_conditional_filter": describe_cas_patch_filter(stored_before, expected),
    }


def save_current_state(
    app: str,
    *,
    page: str = "",
    summary: str = "",
    metrics: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Page / activity save (song picks, key changes, navigation, account sync).

    It can never replace newer saved work:
    * it writes only after a fresh, successful read of the stored row (a failed read skips the save);
    * the stored workspace, its revision, its high-water mark and its writer token are carried over exactly as
      read - a page save never sets, lowers or removes them;
    * the write is conditional on the row being unchanged since that read (same revision, same ``updated_at``);
      if another device saved in between, it re-reads and merges again, up to ``_ACTIVITY_SAVE_ATTEMPTS`` times;
    * a Music workspace (``full_session``) is never written here: that needs the compare-and-swap path.
    Skipped or refused writes are logged (``STATE_WRITE_REFUSALS``) and reported in the returned dict.
    """
    logical_app = normalize_app_key(app)
    app_key = _scoped_storage_app(app)
    try:
        from suite_workspace import logical_storage_app_key

        logical_app = logical_storage_app_key(app_key)
    except ImportError:
        pass
    if logical_app not in ACTIVE_APP_KEYS:
        return {"accepted": False, "write_mode": "skipped", "reason": "inactive_app"}
    incoming = dict(metrics or {})
    carries_workspace = _FULL_SESSION_KEY in incoming
    if carries_workspace and logical_app == "music":
        _record_state_write_refusal(app_key, "workspace_save_requires_cas", path="state")
        return {"accepted": False, "write_mode": "refused", "reason": "workspace_save_requires_cas"}
    if not carries_workspace:
        for key in _WORKSPACE_ONLY_KEYS:
            incoming.pop(key, None)
    uid = _cloud_user_id()
    reason = ""
    for attempt in range(1, _ACTIVITY_SAVE_ATTEMPTS + 1):
        try:
            row = _read_state_row_strict(app_key)
        except StateRowReadError as exc:
            _record_state_write_refusal(app_key, "prior_read_failed", path="state", error=str(exc)[:200])
            return {"accepted": False, "write_mode": "refused", "reason": "prior_read_failed", "attempts": attempt}
        now = _now_iso()
        if row is None:
            body: dict[str, Any] = {
                "app": app_key,
                "page": page or "",
                "summary": summary or "",
                "metrics": incoming,
                "updated_at": now,
            }
            if uid:
                body["user_id"] = uid
            rows = _request(
                "POST",
                _TABLE_STATE,
                json_body=body,
                prefer="resolution=ignore-duplicates,return=representation",
            )
            if isinstance(rows, list) and rows:
                return {"accepted": True, "write_mode": "insert", "reason": "insert_ok", "attempts": attempt}
            reason = "row_created_during_save"  # another session created it first: merge onto theirs
            continue
        prior = row["metrics"]
        if carries_workspace:
            # Apps without a compare-and-swap path: a workspace numbered below what the row holds is stale.
            incoming_rev = metrics_workspace_revision(incoming)
            stored_hw = _revision_high_water(prior)
            if stored_hw > 0 and incoming_rev < stored_hw:
                _record_state_write_refusal(app_key, "stale_workspace_revision", path="state",
                                            incoming_revision=incoming_rev, stored_high_water=stored_hw)
                return {"accepted": False, "write_mode": "refused", "reason": "stale_workspace_revision",
                        "attempts": attempt}
        merged = _merge_state_metrics(app_key, incoming, prior=prior)
        if not carries_workspace:
            for key in _WORKSPACE_ONLY_KEYS:
                if key in prior:
                    merged[key] = prior[key]
                else:
                    merged.pop(key, None)
        high_water = max(_revision_high_water(prior), _revision_high_water(merged))
        if high_water > 0:
            merged[HIGH_WATER_KEY] = high_water
        params: dict[str, str] = {"app": f"eq.{app_key}", **_unchanged_since_params(prior, row.get("updated_at"))}
        if uid:
            params["user_id"] = f"eq.{uid}"
        rows = _request(
            "PATCH",
            _TABLE_STATE,
            params=params,
            json_body={"page": page or "", "summary": summary or "", "metrics": merged, "updated_at": now},
            prefer="return=representation",
        )
        if isinstance(rows, list) and rows:
            return {"accepted": True, "write_mode": "conditional_patch", "reason": "patch_ok", "attempts": attempt}
        reason = "row_changed_during_save"
    _record_state_write_refusal(app_key, "conflict_retries_exhausted", path="state", last=reason,
                                attempts=_ACTIVITY_SAVE_ATTEMPTS)
    return {"accepted": False, "write_mode": "refused", "reason": "conflict_retries_exhausted",
            "attempts": _ACTIVITY_SAVE_ATTEMPTS}


def _unchanged_since_params(prior: dict[str, Any], updated_at: Any) -> dict[str, str]:
    """PATCH filter matching the row only while it is exactly as read: same workspace revision (or still no
    workspace) and the same ``updated_at``."""
    params: dict[str, str] = {}
    rev = metrics_workspace_revision(prior)
    if rev > 0:
        try:
            filter_params, _field = build_cas_patch_filter_params(prior, rev)
        except ImportError:
            filter_params = {"metrics->>workspace_revision": f"eq.{rev}"}
        params.update(filter_params)
    elif _FULL_SESSION_KEY not in prior:
        params[f"metrics->{_FULL_SESSION_KEY}"] = "is.null"
    params["updated_at"] = f"eq.{updated_at}" if updated_at else "is.null"
    return params


def upsert_resume_item(
    app: str,
    item_key: str,
    *,
    title: str,
    subtitle: str = "",
    action_url: str = "",
) -> None:
    logical_app = normalize_app_key(app)
    app_key = _scoped_storage_app(app)
    key = str(item_key or "").strip()
    title_clean = str(title or "").strip()
    if not app_key or not key or not title_clean:
        return
    if logical_app not in ACTIVE_APP_KEYS:
        return
    body: dict[str, Any] = {
        "app": app_key,
        "item_key": key,
        "title": title_clean,
        "subtitle": subtitle or "",
        "action_url": action_url or "",
        "valid": True,
        "updated_at": _now_iso(),
    }
    uid = _cloud_user_id()
    if uid:
        body["user_id"] = uid
    _request(
        "POST",
        _TABLE_RESUME,
        json_body=body,
        prefer="resolution=merge-duplicates,return=minimal",
    )


def invalidate_resume_item(app: str, item_key: str) -> None:
    app_key = _scoped_storage_app(app)
    key = str(item_key or "").strip()
    if not app_key or not key:
        return
    params: dict[str, str] = {"app": f"eq.{app_key}", "item_key": f"eq.{key}"}
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    _request(
        "PATCH",
        _TABLE_RESUME,
        params=params,
        json_body={"valid": False, "updated_at": _now_iso()},
    )


def invalidate_app_resume_items(app: str) -> None:
    app_key = _scoped_storage_app(app)
    if not app_key:
        return
    params: dict[str, str] = {"app": f"eq.{app_key}"}
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    _request(
        "PATCH",
        _TABLE_RESUME,
        params=params,
        json_body={"valid": False, "updated_at": _now_iso()},
    )


def load_events(limit: int = MAX_EVENTS) -> list[dict[str, Any]]:
    from suite_workspace import logical_storage_app_key

    allowed = frozenset(_workspace_storage_app_keys())  # only keys this session is authorised for
    if not allowed:  # nothing authorised: never fall back to an unfiltered query
        return []
    params: dict[str, str] = {
        "select": "app,event,page,timestamp,metrics",
        "order": "timestamp.desc",
        "limit": str(limit),
    }
    _apply_user_scope_params(params)
    if allowed:
        params["app"] = f"in.({','.join(sorted(allowed))})"
    with _egress("load_events"):
        rows = _request(
            "GET",
            _TABLE_EVENTS,
            params=params,
            prefer="return=representation",
        )
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in reversed(rows):
        if not isinstance(row, dict):
            continue
        storage_app = str(row.get("app") or "")
        if storage_app not in allowed:
            continue
        metrics = row.get("metrics")
        if not isinstance(metrics, dict):
            metrics = {}
        raw_ts = str(row.get("timestamp") or "")
        out.append(
            {
                "app": logical_storage_app_key(storage_app),
                "event": str(row.get("event") or ""),
                "page": str(row.get("page") or ""),
                "timestamp": normalize_timestamp_iso(raw_ts) or raw_ts,
                "metrics": metrics,
            }
        )
    return out


def load_current_states(*, include_metrics: bool = False) -> dict[str, dict[str, Any]]:
    """
    Load current app states for active workspace.

    Default is summary-only (no metrics/full_session) to limit Supabase egress.
    Pass ``include_metrics=True`` only when shallow resume hints inside metrics are required.
    """
    if not include_metrics:
        return load_current_states_summary()
    from suite_workspace import logical_storage_app_key

    allowed = frozenset(_workspace_storage_app_keys())  # only keys this session is authorised for
    if not allowed:  # nothing authorised: never fall back to an unfiltered query
        return {}
    params: dict[str, str] = {"select": "app,page,summary,metrics,updated_at"}
    uid = _cloud_user_id()
    if uid:
        params["user_id"] = f"eq.{uid}"
    if allowed:
        params["app"] = f"in.({','.join(sorted(allowed))})"
    with _egress("load_current_states"):
        rows = _request(
            "GET",
            _TABLE_STATE,
            params=params,
            prefer="return=representation",
        )
    if not isinstance(rows, list):
        return {}
    out: dict[str, dict[str, Any]] = {}
    for row in rows:
        if not isinstance(row, dict):
            continue
        storage_app = str(row.get("app") or "")
        if storage_app not in allowed:
            continue
        logical = logical_storage_app_key(storage_app)
        if logical not in ACTIVE_APP_KEYS:
            continue
        out[logical] = _row_to_state_dict(row, logical=logical)
    return out


def load_active_resume_items(limit: int = 8, *, app: str | None = None) -> list[dict[str, Any]]:
    from suite_workspace import logical_storage_app_key

    app_keys = [_scoped_storage_app(app)] if app else _workspace_storage_app_keys()
    if not app_keys:
        return []
    params: dict[str, str] = {"select": "app,item_key,title,subtitle,action_url,updated_at"}
    _apply_user_scope_params(params)
    with _egress("load_active_resume_items"):
        rows = _request(
            "GET",
            _TABLE_RESUME,
            params={
                **params,
                "valid": "eq.true",
                "order": "updated_at.desc",
                "limit": str(limit),
                "app": f"in.({','.join(app_keys)})",
            },
            prefer="return=representation",
        )
    if not isinstance(rows, list):
        return []
    return [
        {
            "app": logical_storage_app_key(str(row.get("app") or "")),
            "item_key": str(row.get("item_key") or ""),
            "title": str(row.get("title") or ""),
            "subtitle": str(row.get("subtitle") or ""),
            "action_url": str(row.get("action_url") or ""),
            "updated_at": str(row.get("updated_at") or "")[:19],
        }
        for row in rows
        if isinstance(row, dict)
    ]


def _is_duplicate_key_error(exc: BaseException) -> bool:
    msg = str(exc).lower()
    return "409" in str(exc) or "duplicate key" in msg or "unique constraint" in msg


def upsert_saved_item(
    app: str,
    item_type: str,
    item_key: str,
    *,
    title: str,
    payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Idempotent write for ``suite_saved_items``.

    Uses PostgREST upsert on ``(user_id, app, item_type, item_key)``; falls back to
  PATCH when a duplicate-key 409 still occurs (older PostgREST / missing on_conflict).
    """
    app_key = _scoped_storage_app(app)
    key = str(item_key or "").strip()
    title_clean = str(title or "").strip()
    itype = str(item_type or "item").strip() or "item"
    if not app_key or not key or not title_clean:
        return {"write_mode": "skipped", "duplicate_handled": False}
    uid = _scoped_user_id()
    row_body = {
        "user_id": uid,
        "app": app_key,
        "item_type": itype,
        "item_key": key,
        "title": title_clean,
        "payload": payload or {},
        "valid": True,
        "updated_at": _now_iso(),
    }
    patch_body = {
        "title": title_clean,
        "payload": payload or {},
        "valid": True,
        "updated_at": _now_iso(),
    }
    patch_params = {
        "user_id": f"eq.{uid}",
        "app": f"eq.{app_key}",
        "item_type": f"eq.{itype}",
        "item_key": f"eq.{key}",
    }
    try:
        _request(
            "POST",
            _TABLE_SAVED,
            params={"on_conflict": _SAVED_ITEM_CONFLICT_COLS},
            json_body=row_body,
            prefer="resolution=merge-duplicates,return=minimal",
        )
        return {"write_mode": "upsert", "duplicate_handled": False}
    except RuntimeError as exc:
        if not _is_duplicate_key_error(exc):
            raise
        _request(
            "PATCH",
            _TABLE_SAVED,
            params=patch_params,
            json_body=patch_body,
            prefer="return=minimal",
        )
        return {"write_mode": "update", "duplicate_handled": True}


_AUTH_BROWSER_APP = "_auth_browser"
_AUTH_SESSION_ITEM_TYPE = "browser_session"


def _browser_auth_bridge_enabled() -> bool:
    """URL sign-in restore is disabled (security hotfix 2026-11-23): no bridge token is read or written."""
    try:
        from suite_auth_browser import url_auth_restore_enabled

        return bool(url_auth_restore_enabled())
    except ImportError:
        return False


def save_browser_auth_session(
    session_id: str,
    *,
    user_id: str,
    tokens: dict[str, Any],
) -> None:
    """Persist refreshable auth tokens server-side; URL holds opaque session id only."""
    if not _browser_auth_bridge_enabled():
        return
    sid = str(session_id or "").strip()
    uid = str(user_id or "").strip()
    access = str((tokens or {}).get("access_token") or "").strip()
    refresh = str((tokens or {}).get("refresh_token") or "").strip()
    if not sid or not uid or not access or not refresh:
        return
    payload = {
        "access_token": access,
        "refresh_token": refresh,
        "expires_at": int((tokens or {}).get("expires_at") or 0),
    }
    row_body = {
        "user_id": uid,
        "app": _AUTH_BROWSER_APP,
        "item_type": _AUTH_SESSION_ITEM_TYPE,
        "item_key": sid,
        "title": "Browser auth session",
        "payload": payload,
        "valid": True,
        "updated_at": _now_iso(),
    }
    patch_body = {
        "title": "Browser auth session",
        "payload": payload,
        "valid": True,
        "updated_at": _now_iso(),
    }
    patch_params = {
        "user_id": f"eq.{uid}",
        "app": f"eq.{_AUTH_BROWSER_APP}",
        "item_type": f"eq.{_AUTH_SESSION_ITEM_TYPE}",
        "item_key": f"eq.{sid}",
    }
    try:
        _request(
            "POST",
            _TABLE_SAVED,
            params={"on_conflict": _SAVED_ITEM_CONFLICT_COLS},
            json_body=row_body,
            prefer="resolution=merge-duplicates,return=minimal",
        )
    except RuntimeError as exc:
        if not _is_duplicate_key_error(exc):
            raise
        _request(
            "PATCH",
            _TABLE_SAVED,
            params=patch_params,
            json_body=patch_body,
            prefer="return=minimal",
        )


def load_browser_auth_session(session_id: str) -> dict[str, Any] | None:
    """Load token bundle by opaque browser session id (capability URL)."""
    if not _browser_auth_bridge_enabled():
        return None
    sid = str(session_id or "").strip()
    if not sid:
        return None
    with _egress("load_browser_auth_session"):
        rows = _request(
            "GET",
            _TABLE_SAVED,
            params={
                "select": "payload,updated_at",
                "app": f"eq.{_AUTH_BROWSER_APP}",
                "item_type": f"eq.{_AUTH_SESSION_ITEM_TYPE}",
                "item_key": f"eq.{sid}",
                "valid": "eq.true",
                "limit": "1",
            },
            prefer="return=representation",
        )
    if not isinstance(rows, list) or not rows or not isinstance(rows[0], dict):
        return None
    payload = rows[0].get("payload")
    if not isinstance(payload, dict):
        return None
    access = str(payload.get("access_token") or "").strip()
    refresh = str(payload.get("refresh_token") or "").strip()
    if not access or not refresh:
        return None
    return {
        "access_token": access,
        "refresh_token": refresh,
        "expires_at": int(payload.get("expires_at") or 0),
    }


def invalidate_browser_auth_session(session_id: str) -> None:
    sid = str(session_id or "").strip()
    if not sid:
        return
    _request(
        "PATCH",
        _TABLE_SAVED,
        params={
            "app": f"eq.{_AUTH_BROWSER_APP}",
            "item_type": f"eq.{_AUTH_SESSION_ITEM_TYPE}",
            "item_key": f"eq.{sid}",
        },
        json_body={"valid": False, "payload": {"revoked": True}, "updated_at": _now_iso()},  # erase tokens
        prefer="return=minimal",
    )


def invalidate_saved_item(app: str, item_type: str, item_key: str) -> None:
    app_key = _scoped_storage_app(app)
    key = str(item_key or "").strip()
    itype = str(item_type or "item").strip() or "item"
    if not app_key or not key:
        return
    _request(
        "PATCH",
        _TABLE_SAVED,
        params={
            "user_id": f"eq.{_scoped_user_id()}",
            "app": f"eq.{app_key}",
            "item_type": f"eq.{itype}",
            "item_key": f"eq.{key}",
        },
        json_body={"valid": False, "updated_at": _now_iso()},
    )


def load_invalid_item_keys(*, app: str, item_type: str, limit: int = 1000) -> list[str]:
    """Read-only: ``item_key`` of this account's rows that were deleted (``valid`` = false).

    A delete only marks the row invalid. Any later upsert of the same key sets ``valid`` back to true, so a
    caller that re-uploads local songs must know which keys were deleted on purpose.
    """
    params = {
        "select": "item_key",
        "user_id": f"eq.{_scoped_user_id()}",
        "valid": "eq.false",
        "app": f"eq.{_scoped_storage_app(app)}",
        "item_type": f"eq.{item_type}",
        "order": "item_key.asc",
        "limit": str(int(limit)),
    }
    rows = _request("GET", _TABLE_SAVED, params=params, prefer="return=representation")
    if not isinstance(rows, list):
        raise RuntimeError("deleted-item listing unavailable")
    return [str(r.get("item_key") or "") for r in rows if isinstance(r, dict) and r.get("item_key")]


def load_saved_item_state(*, app: str, item_type: str, item_key: str) -> dict[str, Any] | None:
    """Read-only: one saved item's ``valid`` flag, row ``updated_at`` and payload, whether valid or deleted.

    ``None`` when the row does not exist. Used before a save so a stale session cannot overwrite (or
    resurrect) a row that was changed or deleted elsewhere.
    """
    params = {
        "select": "item_key,valid,updated_at,payload",
        "user_id": f"eq.{_scoped_user_id()}",
        "app": f"eq.{_scoped_storage_app(app)}",
        "item_type": f"eq.{item_type}",
        "item_key": f"eq.{item_key}",
        "limit": "1",
    }
    rows = _request("GET", _TABLE_SAVED, params=params, prefer="return=representation")
    if not isinstance(rows, list):
        raise RuntimeError("saved-item state unavailable")
    return rows[0] if rows and isinstance(rows[0], dict) else None


def load_saved_items(
    *,
    app: str | None = None,
    item_type: str | None = None,
    limit: int = 100,
    offset: int = 0,
    stable_order: bool = False,
) -> list[dict[str, Any]]:
    """Valid rows for this account, newest first.

    ``offset`` + ``stable_order`` let a caller page through a long list without skipping or
    repeating rows that share an ``updated_at`` (``item_key`` breaks ties).
    """
    from suite_workspace import logical_storage_app_key

    allowed = set(_workspace_storage_app_keys())
    params: dict[str, str] = {
        "select": "app,item_type,item_key,title,payload,updated_at",
        "user_id": f"eq.{_scoped_user_id()}",
        "valid": "eq.true",
        "order": "updated_at.desc,item_key.asc" if stable_order else "updated_at.desc",
        "limit": str(limit),
    }
    if offset:
        params["offset"] = str(int(offset))
    if app:
        params["app"] = f"eq.{_scoped_storage_app(app)}"
    elif allowed:
        params["app"] = f"in.({','.join(sorted(allowed))})"
    if item_type:
        params["item_type"] = f"eq.{item_type}"
    rows = _request("GET", _TABLE_SAVED, params=params, prefer="return=representation")
    if not isinstance(rows, list):
        return []
    out: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        storage_app = str(row.get("app") or "")
        if not app and storage_app not in allowed:
            continue
        payload = row.get("payload")
        if not isinstance(payload, dict):
            payload = {}
        out.append(
            {
                "app": logical_storage_app_key(storage_app),
                "item_type": str(row.get("item_type") or ""),
                "item_key": str(row.get("item_key") or ""),
                "title": str(row.get("title") or ""),
                "payload": payload,
                "updated_at": str(row.get("updated_at") or "")[:19],
            }
        )
    return out


def count_valid_items_by_app(item_type: str, *, app_prefix: str = "music", page: int = 1000) -> dict[str, int]:
    """Read-only: ``{storage app key: valid row count}`` for this account's ``item_type`` rows.

    Selects only the ``app`` column, so it is cheap. Used to tell the user that songs exist in
    a workspace other than the active one. Only the signed-in account's own rows are counted.
    """
    counts: dict[str, int] = {}
    offset = 0
    for _ in range(20):
        rows = _request(
            "GET",
            _TABLE_SAVED,
            params={
                "select": "app",
                "user_id": f"eq.{_scoped_user_id()}",
                "valid": "eq.true",
                "item_type": f"eq.{item_type}",
                "app": f"like.{app_prefix}*",
                "order": "item_key.asc",
                "limit": str(page),
                "offset": str(offset),
            },
            prefer="return=representation",
        )
        if not isinstance(rows, list) or not rows:
            break
        for row in rows:
            key = str((row or {}).get("app") or "")
            if key == app_prefix or key.startswith(f"{app_prefix}__"):
                counts[key] = counts.get(key, 0) + 1
        if len(rows) < page:
            break
        offset += page
    return counts


def save_user_settings(app: str, settings: dict[str, Any]) -> None:
    app_key = str(app or "_global").strip() or "_global"
    _request(
        "POST",
        _TABLE_SETTINGS,
        json_body={
            "user_id": _scoped_user_id(),
            "app": app_key,
            "settings": settings or {},
            "updated_at": _now_iso(),
        },
        prefer="resolution=merge-duplicates,return=minimal",
    )


def load_user_settings(app: str = "_global") -> dict[str, Any]:
    app_key = str(app or "_global").strip() or "_global"
    rows = _request(
        "GET",
        _TABLE_SETTINGS,
        params={
            "select": "settings,updated_at",
            "user_id": f"eq.{_scoped_user_id()}",
            "app": f"eq.{app_key}",
            "limit": "1",
        },
        prefer="return=representation",
    )
    if isinstance(rows, list) and rows and isinstance(rows[0], dict):
        settings = rows[0].get("settings")
        if isinstance(settings, dict):
            return settings
    return {}


def record_activity(
    app: str,
    event: str,
    *,
    page: str = "",
    metrics: dict[str, Any] | None = None,
    summary: str = "",
    resume_key: str = "",
    resume_title: str = "",
    resume_subtitle: str = "",
    action_url: str = "",
) -> str:
    # Applied-math insight events must not replace metrics.full_session (Test D portfolio).
    if str(event or "").strip() == "applied_math_insight":
        event_id = append_event(app, event, page=page, metrics=metrics)
        if resume_key and resume_title:
            upsert_resume_item(
                app,
                resume_key,
                title=resume_title,
                subtitle=resume_subtitle,
                action_url=action_url,
            )
        return event_id
    if summary or page or metrics:
        save_current_state(app, page=page, summary=summary, metrics=metrics)
    if resume_key and resume_title:
        upsert_resume_item(
            app,
            resume_key,
            title=resume_title,
            subtitle=resume_subtitle,
            action_url=action_url,
        )
    return append_event(app, event, page=page, metrics=metrics)
