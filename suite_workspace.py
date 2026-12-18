"""
Suite workspace profiles.

Which workspace a session may use is decided in ``suite_workspace_access`` (server side). With sign-in on it is the
account's own; with sign-in off every browser session gets its own temporary one. The presets, the global pointer file
and the ``?suite_workspace=`` choice between presets exist only in local single-user mode and for admins.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import time
from pathlib import Path
from typing import Any


def _resolve_data_dir() -> Path:
    """Allow proof/human runtimes to isolate via MUSIC_APP_DATA_DIR."""
    override = str(os.environ.get("MUSIC_APP_DATA_DIR") or "").strip()
    if override:
        return Path(override).expanduser().resolve()
    return Path(__file__).resolve().parent / "data"


DATA_DIR = _resolve_data_dir()

DEFAULT_WORKSPACE_ID = "daniel"
SESSION_KEY = "_suite_active_workspace_id"
_INITIALIZED_KEY = "_suite_workspace_initialized"
WORKSPACE_SELECTOR_WIDGET_KEY = "_suite_workspace_selector_widget"
_QUERY_PARAM = "suite_workspace"
_PERSISTED_FILE = DATA_DIR / "suite_active_workspace.json"

WORKSPACE_PRESETS: tuple[dict[str, str], ...] = (
    {"id": "daniel", "label": "Daniel"},
    {"id": "ariel", "label": "Ariel"},
    {"id": "guest", "label": "Guest"},
    {"id": "test_user", "label": "Test User"},
)

_VALID_IDS = frozenset(p["id"] for p in WORKSPACE_PRESETS)

_SUITE_STORAGE_APP_IDS: tuple[str, ...] = (
    "music",
    "investment",
    "baseball",
    "nba",
    "applied_intelligence",
    "future_lens",
)


def normalize_workspace_id(raw: str | None) -> str:
    text = str(raw or "").strip().lower()
    text = re.sub(r"[^a-z0-9_]+", "_", text)
    text = re.sub(r"_+", "_", text).strip("_")
    if not text:
        return DEFAULT_WORKSPACE_ID
    aliases = {
        "test": "test_user",
        "testuser": "test_user",
        "default": DEFAULT_WORKSPACE_ID,
    }
    text = aliases.get(text, text)
    if text in _VALID_IDS:
        return text
    # Auth-scoped profile ids (e.g. coakley11) — do not fall back to shared daniel default.
    if re.fullmatch(r"[a-z0-9_]+", text):
        return text
    return DEFAULT_WORKSPACE_ID


def workspace_label(workspace_id: str) -> str:
    wid = normalize_workspace_id(workspace_id)
    from suite_workspace_access import NO_WORKSPACE_ID, VISITOR_LABEL, is_visitor_workspace_id

    if is_visitor_workspace_id(wid):
        return VISITOR_LABEL  # the id itself is never shown
    if wid == NO_WORKSPACE_ID:
        return "Not signed in"
    for preset in WORKSPACE_PRESETS:
        if preset["id"] == wid:
            return preset["label"]
    return wid.replace("_", " ").title()


def workspace_dir(workspace_id: str | None = None, *, session_state: Any = None) -> Path:
    """The folder of a workspace THIS session may use (``suite_workspace_access.authorize_workspace_id``).

    Raises ``WorkspaceAccessDenied`` (a ``PermissionError``) for any other one. ``session_state`` matters only outside a
    script run; inside one the run's own session decides.
    """
    from suite_workspace_access import authorize_workspace_id, touch_visitor_folder

    ws = authorize_workspace_id(workspace_id, session_state=session_state)
    touch_visitor_folder(ws)
    return DATA_DIR / "workspaces" / ws


def _load_legacy_persisted_workspace_id(session_state: Any = None) -> str:
    """Global workspace pointer: local single-user mode only. Everyone else gets their own workspace or none."""
    from suite_workspace_access import shared_files_allowed

    if not shared_files_allowed():
        return _session_workspace_or_none(session_state)
    raw = _read_json(_PERSISTED_FILE)
    if isinstance(raw, dict):
        return normalize_workspace_id(str(raw.get("workspace_id") or raw.get("active_workspace_id") or ""))
    return DEFAULT_WORKSPACE_ID


def _session_workspace_or_none(session_state: Any, explicit: Any = None) -> str:
    """``authorize_workspace_id`` with ``NO_WORKSPACE_ID`` instead of an error when the session has no workspace."""
    from suite_workspace_access import NO_WORKSPACE_ID, WorkspaceAccessDenied, authorize_workspace_id

    try:
        return authorize_workspace_id(explicit, session_state=session_state)
    except WorkspaceAccessDenied:
        return NO_WORKSPACE_ID


# --- restart-safe workspace preference (cloud) -------------------------------------------
# The local file above lives on the app server's disk, which a hosted restart wipes; the
# workspace then silently falls back to the default and saved songs look missing. The last
# explicitly chosen workspace is therefore also kept in the signed-in account's own cloud rows.
# It is only a *preference*: it never grants access (``workspace_access_allowed`` still gates
# it), it is read per account (``user_id``), and it is never written from a failed read.
_CLOUD_PREF_APP = "_workspace_pref__global"  # "__" keeps it out of per-workspace re-scoping
_CLOUD_PREF_TYPE = "workspace_pref"
_CLOUD_PREF_KEY = "active_workspace"
_CLOUD_PREF_SESSION_KEY = "_suite_workspace_cloud_pref"


def _mutable_session(session_state: Any) -> bool:
    return session_state is not None and hasattr(session_state, "get") and hasattr(session_state, "__setitem__")


def _pref_identity() -> str:
    """Whose preference this is. A cache made before sign-in must not be reused after it."""
    try:
        from suite_user import get_external_user_id

        return str(get_external_user_id() or "")
    except Exception:
        return ""


#: Seconds to wait before a failed preference read is tried again (1st, 2nd, ... failure; then the last value).
CLOUD_PREF_RETRY_DELAYS: tuple[float, ...] = (5.0, 10.0, 20.0, 40.0, 60.0)


def cloud_workspace_pref(session_state: Any) -> dict[str, Any]:
    """``{"ok": bool, "value": str | None}`` — what the cloud remembers for this account.

    ``ok`` is False when cloud storage is unconfigured or the read failed; ``value`` is only
    meaningful when ``ok``. A successful read is cached on the session (one read per session).

    Outage safety:
    * The read itself resolves the workspace (``load_saved_items`` -> ``workspace_storage_app_keys`` ->
      ``resolve_workspace_id``), which can call back here before the first read has answered. While a read is in
      progress the session holds a ``reading`` marker, and a nested call gets "not known" (``ok`` False) at once
      instead of starting another read. Without it the calls nested ~140 deep and, with the database down, each
      level waited for its own failed read (20-35 minutes before the page appeared).
    * A failed read is "not known", never "nothing remembered", and it is not retried on every call: the next read
      waits ``CLOUD_PREF_RETRY_DELAYS`` (5 s, 10 s, 20 s, 40 s, then every 60 s). A later successful read replaces it.
    """
    if not _mutable_session(session_state):
        return {"ok": False, "value": None}
    identity = _pref_identity()
    cached = session_state.get(_CLOUD_PREF_SESSION_KEY)
    failures = 0
    if isinstance(cached, dict) and cached.get("identity") == identity:
        if cached.get("ok") or cached.get("reading") or not cached.get("unavailable"):
            return cached  # read, being read, or nothing to read (not configured / not signed in): as before
        failures = int(cached.get("failures") or 0)
        if failures and time.time() < float(cached.get("retry_at") or 0):
            return cached
    reading = {"ok": False, "value": None, "identity": identity, "reading": True, "failures": failures}
    session_state[_CLOUD_PREF_SESSION_KEY] = reading
    result: dict[str, Any] | None = None
    finished = False
    try:
        try:
            from custom_song_library import cloud_storage_status
        except ImportError:  # an app without Music's library (shared-module copy): nothing to read, as before
            cloud_storage_status = lambda: {"durable": False, "state": "not_configured"}  # noqa: E731

        status = cloud_storage_status()
        if not status.get("durable"):
            if not (status.get("state") == "identity_unavailable" and _account_lookup_error(session_state)):
                # Not configured, or not signed in: there is nothing to read (unchanged behaviour). Only an account
                # lookup that FAILED (the database did not answer) is an outage, handled below like a failed read.
                result = {"ok": False, "value": None, "identity": identity}
        else:
            from suite_account import load_saved_items

            rows = load_saved_items(app=_CLOUD_PREF_APP, item_type=_CLOUD_PREF_TYPE, limit=5)
            value = None
            for row in rows or []:
                if str(row.get("item_key") or "") == _CLOUD_PREF_KEY:
                    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
                    raw = str(payload.get("workspace_id") or "").strip()
                    value = normalize_workspace_id(raw) if raw else None
                    break
            result = {"ok": True, "value": value, "identity": identity}
        finished = True
    except Exception:
        finished = True  # the read (or the account lookup) failed: handled below
    finally:
        mine = session_state.get(_CLOUD_PREF_SESSION_KEY) is reading  # never replace what a nested call stored
        if not finished:  # interrupted (e.g. a rerun): not an outage, the next run simply reads again
            if mine:
                session_state.pop(_CLOUD_PREF_SESSION_KEY, None)
        else:
            if result is None:  # the read failed, or the account lookup failed: not known; wait before retrying
                n = failures + 1
                delay = CLOUD_PREF_RETRY_DELAYS[min(n, len(CLOUD_PREF_RETRY_DELAYS)) - 1]
                result = {"ok": False, "value": None, "identity": identity, "failures": n,
                          "retry_at": time.time() + delay, "unavailable": True}
            if mine:
                session_state[_CLOUD_PREF_SESSION_KEY] = result
    return result  # type: ignore[return-value]


def _account_lookup_error(session_state: Any) -> str:
    """Why this session's account could not be looked up ("" when it was not looked up at all).

    The failure record in suite_user is shared by the whole server process and is only cleared by a later
    successful lookup. With sign-in enabled, a visitor who is not signed in is never looked up, so a failure left
    over from a signed-in session must not count for them: they need the sign-in screen, not the outage screen
    (otherwise nobody could sign in again after the database recovers).
    """
    try:
        from suite_auth import is_auth_enabled, is_authenticated

        if is_auth_enabled() and not is_authenticated(session_state):
            return ""
    except ImportError:
        pass
    except Exception:
        return ""
    try:
        from suite_user import last_account_error

        return str(last_account_error() or "")
    except Exception:
        return ""


#: Set when this session's workspace was resolved while the account's remembered workspace could not be read.
_PREF_UNAVAILABLE_USED_KEY = "_suite_workspace_pref_unavailable"


def workspace_identification_unavailable(session_state: Any) -> bool:
    """True while this session has no workspace yet because the account's remembered one could not be read.

    The database did not answer, so which workspace is this account's is not known. That is not "no workspace
    remembered": the caller must not fall back to a default and save or show it as the account's.
    """
    return bool(
        _mutable_session(session_state)
        and session_state.get(_PREF_UNAVAILABLE_USED_KEY)
        and SESSION_KEY not in session_state
    )


def cloud_pref_next_retry_at(session_state: Any) -> float:
    """When the remembered-workspace read may be tried again (0 when it may be tried now)."""
    cached = session_state.get(_CLOUD_PREF_SESSION_KEY) if _mutable_session(session_state) else None
    if isinstance(cached, dict) and cached.get("unavailable"):
        return float(cached.get("retry_at") or 0)
    return 0.0


def cloud_workspace_pref_allowed(session_state: Any) -> str:
    """The remembered workspace if this session may use it, else ``""``."""
    pref = cloud_workspace_pref(session_state)
    if pref.get("unavailable") and _mutable_session(session_state):
        session_state[_PREF_UNAVAILABLE_USED_KEY] = True
    value = str(pref.get("value") or "") if pref.get("ok") else ""
    if not value:
        return ""
    try:
        from suite_workspace_registry import workspace_access_allowed

        if not workspace_access_allowed(value, session_state=session_state):
            return ""
    except ImportError:
        pass
    return value


def _remember_workspace_in_cloud(ws: str, session_state: Any, *, explicit: bool) -> None:
    """Best-effort write of the chosen workspace; never raises, never blocks the UI.

    Written only after a *successful* cloud read this session (so a failed read can never
    overwrite the real preference with a fallback default) or on an explicit user switch.
    """
    if not _mutable_session(session_state):
        return
    pref = cloud_workspace_pref(session_state)
    if not explicit:
        if not pref.get("ok"):
            return
        if not pref.get("value") and ws == DEFAULT_WORKSPACE_ID:
            return  # nothing worth remembering
    if pref.get("ok") and pref.get("value") == ws:
        return
    try:
        from custom_song_library import cloud_storage_status

        if not cloud_storage_status().get("durable"):
            return
        from suite_account import remember_saved_item

        result = remember_saved_item(
            _CLOUD_PREF_APP,
            _CLOUD_PREF_TYPE,
            _CLOUD_PREF_KEY,
            title="Active workspace",
            payload={"workspace_id": ws},
        )
        if isinstance(result, dict) and str(result.get("write_mode") or "") == "skipped":
            return
        session_state[_CLOUD_PREF_SESSION_KEY] = {"ok": True, "value": ws, "identity": _pref_identity()}
    except Exception:
        return


def load_persisted_workspace_id(*, session_state: dict[str, Any] | None = None) -> str:
    """
    Resolve persisted workspace.

    Authenticated: delegates once to the account-owned path (which reads the
    account file directly and does NOT call back here). Unauthenticated/demo:
    resolves the legacy global workspace file with no delegation.
    """
    try:
        from suite_auth import is_auth_enabled, is_authenticated

        from music_session_mapping import as_session_mapping

        account_aware = (
            session_state is not None
            and as_session_mapping(session_state) is session_state
            and is_auth_enabled()
            and is_authenticated(session_state)
        )
    except ImportError:
        account_aware = False

    if account_aware:
        try:
            from suite_workspace_registry import load_persisted_workspace_for_account

            return load_persisted_workspace_for_account(session_state=session_state)
        except ImportError:
            pass
    from suite_workspace_access import shared_files_allowed

    if not shared_files_allowed():
        return _session_workspace_or_none(session_state)
    remembered = cloud_workspace_pref_allowed(session_state)
    if remembered:
        return remembered
    return _load_legacy_persisted_workspace_id()


def persist_active_workspace_id(
    workspace_id: str, *, session_state: dict[str, Any] | None = None, explicit: bool = False
) -> bool:
    ws = normalize_workspace_id(workspace_id)
    ok = _persist_active_workspace_local(ws, session_state=session_state)
    _remember_workspace_in_cloud(ws, session_state, explicit=explicit)
    return ok


def _persist_active_workspace_local(ws: str, *, session_state: dict[str, Any] | None = None) -> bool:
    try:
        from suite_workspace_registry import persist_active_workspace_for_account

        if persist_active_workspace_for_account(ws, session_state=session_state):
            return True
    except ImportError:
        pass
    from suite_workspace_access import shared_files_allowed

    if not shared_files_allowed():
        return False
    payload = {
        "workspace_id": ws,
        "label": workspace_label(ws),
    }
    return _write_json(_PERSISTED_FILE, payload)


def resolve_workspace_id(*, st: Any | None = None, explicit: str | None = None) -> str:
    """The workspace this session uses; ``NO_WORKSPACE_ID`` when it has none.

    Outside local single-user mode ``explicit`` and the session's active id are only requests: the answer is always a
    workspace the session owns. An explicit id that a signed-in account does not own raises ``WorkspaceAccessDenied``.
    """
    from suite_workspace_access import MODE_ACCOUNT, MODE_LOCAL, access_mode, authorize_workspace_id

    mode = access_mode()
    if mode != MODE_LOCAL:
        passed = getattr(st, "session_state", None) if st is not None else None
        if mode != MODE_ACCOUNT:
            return _session_workspace_or_none(passed)
        if explicit not in (None, ""):
            return authorize_workspace_id(explicit, session_state=passed)
        return _account_active_workspace_id(passed)
    if explicit not in (None, ""):
        return normalize_workspace_id(explicit)
    ss: dict[str, Any] | None = None
    if st is not None:
        ss = st.session_state
        raw = ss.get(SESSION_KEY)
        if raw not in (None, ""):
            return normalize_workspace_id(str(raw))
    try:
        import streamlit as st_module  # noqa: WPS433

        if ss is None:
            ss = st_module.session_state
        raw = ss.get(SESSION_KEY)
        if raw not in (None, ""):
            return normalize_workspace_id(str(raw))
    except Exception:
        ss = None
    return load_persisted_workspace_id(session_state=ss)


def _account_active_workspace_id(passed: Any) -> str:
    """Sign-in on: the session's chosen workspace when the account may use it, else its own one, else none."""
    from suite_workspace_access import NO_WORKSPACE_ID, allowed_workspace_ids, server_session_state

    ss = server_session_state(passed)
    allowed = allowed_workspace_ids(ss)
    if not allowed:
        return NO_WORKSPACE_ID
    raw = str(ss.get(SESSION_KEY) or "").strip()
    if not raw:
        raw = str(load_persisted_workspace_id(session_state=ss) or "").strip()
    if raw and normalize_workspace_id(raw) in allowed:
        return normalize_workspace_id(raw)
    return _session_workspace_or_none(ss)


def get_active_workspace_id(st: Any | None = None) -> str:
    return resolve_workspace_id(st=st)


def _sync_workspace_selector_widget(st: Any, workspace_id: str) -> None:
    """Keep sidebar selectbox aligned with SESSION_KEY (widget key can desync after auth clamp)."""
    try:
        st.session_state[WORKSPACE_SELECTOR_WIDGET_KEY] = workspace_label(workspace_id)
    except Exception:
        pass


def set_active_workspace_id(st: Any, workspace_id: str) -> str:
    from suite_workspace_access import MODE_VISITOR, NO_WORKSPACE_ID, access_mode, allowed_workspace_ids

    mode = access_mode()
    if mode == MODE_VISITOR:
        workspace_id = _session_workspace_or_none(st.session_state)
    if workspace_id == NO_WORKSPACE_ID or not allowed_workspace_ids(st.session_state):
        st.session_state.pop(SESSION_KEY, None)  # nothing is chosen and nothing is written before sign-in
        return NO_WORKSPACE_ID
    ws = normalize_workspace_id(workspace_id)
    try:
        from suite_workspace_registry import workspace_access_allowed

        if not workspace_access_allowed(ws, session_state=st.session_state):
            from suite_workspace_registry import get_owned_workspace_id

            owned = get_owned_workspace_id(st.session_state)
            if owned:
                ws = normalize_workspace_id(owned)
    except ImportError:
        pass
    prev_raw = st.session_state.get(SESSION_KEY)
    prev = normalize_workspace_id(str(prev_raw)) if prev_raw not in (None, "") else None
    st.session_state[SESSION_KEY] = ws
    persist_active_workspace_id(
        ws, session_state=st.session_state, explicit=prev is not None and prev != ws
    )
    _sync_workspace_selector_widget(st, ws)
    if prev is not None and prev != ws:
        _on_active_workspace_changed(st)
    return ws


def _on_active_workspace_changed(st: Any) -> None:
    """Drop Command Center aggregation caches when the active profile changes."""
    ss = st.session_state
    for key in list(ss.keys()):
        sk = str(key)
        if sk.startswith(("_cc_", "_ami_", "activity_", "_suite_activity")):
            ss.pop(key, None)
        elif sk.startswith(("_suite_ai_", "ps_")) or sk in ("view_mode", "ps_library_problem"):
            ss.pop(key, None)
    for key in DEVELOPER_SESSION_FLAG_KEYS:
        ss.pop(key, None)
    try:
        import streamlit as st_module

        st_module.cache_data.clear()
    except Exception:
        pass


def logical_storage_app_key(storage_app: str) -> str:
    """Map cloud row key ``baseball__ariel`` → ``baseball`` for CC aggregation."""
    base = str(storage_app or "").strip()
    if base == "math":
        base = "applied_intelligence"
    if "__" in base:
        base = base.split("__", 1)[0]
    return base


def workspace_storage_app_keys(workspace_id: str | None = None) -> frozenset[str]:
    """Scoped Supabase ``app`` keys for the active (or given) workspace profile."""
    ws = normalize_workspace_id(
        workspace_id if workspace_id not in (None, "") else resolve_workspace_id()
    )
    return frozenset(scoped_cloud_app_id(app, ws) for app in _SUITE_STORAGE_APP_IDS)


def storage_app_in_workspace(storage_app: str, workspace_id: str | None = None) -> bool:
    return str(storage_app or "").strip() in workspace_storage_app_keys(workspace_id)


DEVELOPER_QUERY_PARAM = "dev"
DEVELOPER_SESSION_FLAG_KEYS: tuple[str, ...] = (
    "_suite_dev_mode",
    "cc_developer_mode",
    "app_developer_mode",
    "developer_mode",
    "investment_show_dev_diagnostics",
    "investment_pr1_diagnostics_enabled",
    "dev_lab_enabled",
)


def is_developer_workspace(*, st: Any | None = None, workspace_id: str | None = None) -> bool:
    """Legacy helper — Daniel workspace id. Prefer :func:`is_admin_session` for auth gates."""
    wid = workspace_id if workspace_id not in (None, "") else resolve_workspace_id(st=st)
    return normalize_workspace_id(wid) == DEFAULT_WORKSPACE_ID


def _session_state_from_st(st: Any | None = None) -> Any | None:
    try:
        if st is not None and hasattr(st, "session_state"):
            ss = st.session_state
            return ss if hasattr(ss, "get") else None
        import streamlit as st_module  # noqa: WPS433

        ss = st_module.session_state
        return ss if hasattr(ss, "get") else None
    except Exception:
        return None


def is_admin_session(*, st: Any | None = None) -> bool:
    """True when the current Streamlit session is an authorized admin account."""
    try:
        from suite_workspace_registry import is_admin_user

        return is_admin_user(session_state=_session_state_from_st(st))
    except Exception:
        return False


def _developer_query_enabled(st: Any | None = None) -> bool:
    val = _qp_get(st, DEVELOPER_QUERY_PARAM) if st is not None else ""
    if not val:
        try:
            import streamlit as st_module  # noqa: WPS433

            raw = st_module.query_params.get(DEVELOPER_QUERY_PARAM)
            if raw is None:
                return False
            val = str(raw[0] if isinstance(raw, list) else raw).strip()
        except Exception:
            return False
    return val.lower() in ("1", "true", "yes", "on")


# Legacy session keys some trace modules read directly. They are not part of the
# request check above, but a non-admin session must never carry them either.
_DEVELOPER_SESSION_EXTRA_KEYS: tuple[str, ...] = (
    "dev_mode",
    "_dev_mode",
    "_music_dev_mode",
    # Paid AI enrichment is a developer control; never left on for a non-admin.
    "_ami_claude_dev_mode",
    "_ami_claude_dev_enabled",
)


def is_developer_mode_requested(*, st: Any | None = None) -> bool:
    """True when ``?dev=1`` or a developer-mode session flag asks for developer mode.

    A request is NOT an authorization: use :func:`is_developer_mode_enabled`
    (admin-only) to decide whether developer tools may render or run.
    """
    if _developer_query_enabled(st):
        return True
    try:
        import streamlit as st_module  # noqa: WPS433

        ss = st.session_state if st is not None else st_module.session_state
        for key in DEVELOPER_SESSION_FLAG_KEYS:
            if ss.get(key):
                return True
    except Exception:
        pass
    return False


def is_developer_mode_enabled(*, st: Any | None = None) -> bool:
    """True only for an authorized admin session that asked for developer mode.

    The cheap request check runs first, so ordinary sessions never pay for the
    admin lookup. Fail-safe: any error in the admin check means "not enabled".
    """
    if not is_developer_mode_requested(st=st):
        return False
    return is_admin_session(st=st)


def can_show_developer_tools(*, st: Any | None = None) -> bool:
    """
    Admin accounts only, with explicit developer mode enabled.

    Fail-safe: non-admins never see developer / diagnostics / deploy tools,
    even if ``?dev=1`` or a session toggle is set.
    """
    return is_developer_mode_enabled(st=st)


def sync_developer_mode_session_flags(st: Any) -> bool:
    """Keep the session developer flags admin-only; return whether developer mode is on.

    Admin + ``?dev=1``: sets ``developer_mode`` (legacy readers check it directly).
    Anyone else: removes every developer flag from the session, so stale or
    injected flags cannot switch on panels or trace writers that read the
    session directly. Ordinary sessions with no flag and no query param return
    without an admin lookup.
    """
    try:
        ss = st.session_state
    except Exception:
        return False
    flag_keys = DEVELOPER_SESSION_FLAG_KEYS + _DEVELOPER_SESSION_EXTRA_KEYS
    try:
        query_on = _developer_query_enabled(st)
        flags_on = any(ss.get(key) for key in flag_keys)
    except Exception:
        return False
    if not query_on and not flags_on:
        return False
    if is_admin_session(st=st):
        if query_on:
            ss["developer_mode"] = True
        return True
    for key in flag_keys:
        try:
            ss.pop(key, None)
        except Exception:
            pass
    return False


def _qp_get(st: Any, name: str) -> str:
    try:
        raw = st.query_params.get(name)
    except Exception:
        return ""
    if raw is None:
        return ""
    if isinstance(raw, list):
        return str(raw[0] or "").strip()
    return str(raw).strip()


def bootstrap_suite_workspace(st: Any) -> str:
    """
    Restore authenticated account identity before workspace selection.

    Prevents a signed-in user from briefly loading another profile's persisted
    workspace (e.g. coakley11 seeing daniel) during app startup.
    """
    try:
        from suite_auth import enforce_workspace_ownership, is_auth_enabled, restore_auth_session

        if is_auth_enabled():
            restore_auth_session(st.session_state, st=st)
            if st.session_state.get("_suite_auth_session"):
                enforce_workspace_ownership(st.session_state)
    except ImportError:
        pass
    return init_suite_workspace(st)


def _signed_in(session_state: Any) -> bool:
    try:
        from suite_auth import is_authenticated

        return bool(is_authenticated(session_state))
    except Exception:
        return False


def init_suite_workspace(st: Any) -> str:
    """
    Apply ?suite_workspace=, else session/persisted choice.
    Call once near app startup before restore/autosave.
    """
    try:
        from suite_auth import enforce_workspace_ownership, is_auth_enabled, is_authenticated

        if is_auth_enabled() and is_authenticated(st.session_state):
            enforce_workspace_ownership(st.session_state)
    except ImportError:
        pass
    from suite_workspace_access import (
        MODE_ACCOUNT,
        MODE_LOCAL,
        NO_WORKSPACE_ID,
        access_mode,
        cleanup_visitor_folders,
        visitor_workspace_id,
    )

    mode = access_mode()
    if mode not in (MODE_ACCOUNT, MODE_LOCAL):
        # Sign-in is off: this session's own temporary workspace. The URL and any stored id are not consulted.
        own = visitor_workspace_id(st.session_state)
        st.session_state[SESSION_KEY] = own
        st.session_state[_INITIALIZED_KEY] = True
        cleanup_visitor_folders(own=own)
        return own
    if mode == MODE_ACCOUNT and not _signed_in(st.session_state):
        st.session_state.pop(SESSION_KEY, None)
        return NO_WORKSPACE_ID
    from_url = _qp_get(st, _QUERY_PARAM)
    if from_url:
        incoming = normalize_workspace_id(from_url)
        allowed_incoming = True
        try:
            from suite_workspace_registry import workspace_access_allowed

            allowed_incoming = workspace_access_allowed(incoming, session_state=st.session_state)
        except ImportError:
            pass
        current = normalize_workspace_id(
            str(st.session_state.get(SESSION_KEY) or load_persisted_workspace_id(session_state=st.session_state))
        )
        if allowed_incoming and incoming != current:
            set_active_workspace_id(st, incoming)
            st.session_state[_INITIALIZED_KEY] = True
            return incoming
        if not allowed_incoming:
            try:
                from suite_auth import enforce_workspace_ownership

                enforce_workspace_ownership(st.session_state)
            except ImportError:
                pass

    if st.session_state.get(_INITIALIZED_KEY):
        return get_active_workspace_id(st)

    if SESSION_KEY not in st.session_state:
        st.session_state.pop(_PREF_UNAVAILABLE_USED_KEY, None)
        resolved = load_persisted_workspace_id(session_state=st.session_state)
        if workspace_identification_unavailable(st.session_state):
            # The account's remembered workspace could not be read (database unavailable). Do not settle on a
            # fallback: nothing is stored, persisted or marked initialised, so the next run asks again (after the
            # back-off in cloud_workspace_pref) and picks the account's real workspace once the database answers.
            return resolved
        set_active_workspace_id(st, resolved)
    else:
        ws = normalize_workspace_id(str(st.session_state.get(SESSION_KEY) or ""))
        st.session_state[SESSION_KEY] = ws
        persist_active_workspace_id(ws, session_state=st.session_state)

    st.session_state[_INITIALIZED_KEY] = True
    try:
        from suite_auth import enforce_workspace_ownership, is_auth_enabled, is_authenticated

        if is_auth_enabled() and is_authenticated(st.session_state):
            enforce_workspace_ownership(st.session_state)
    except ImportError:
        pass
    return get_active_workspace_id(st)


def legacy_state_file_path(app_id: str) -> Path:
    safe = "".join(c if c.isalnum() or c in "-_" else "_" for c in str(app_id or "app"))
    return DATA_DIR / f"{safe}_user_state.json"


def migrate_legacy_app_state_to_daniel(app_id: str) -> bool:
    """Copy legacy flat file into Daniel workspace once (never for a visitor: ``workspace_dir`` is their own)."""
    from suite_workspace_access import visitor_mode

    if visitor_mode():
        return False
    legacy = legacy_state_file_path(app_id)
    if not legacy.is_file():
        return False
    target = workspace_dir("daniel") / legacy.name
    if target.is_file():
        return False
    try:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(legacy, target)
        return True
    except OSError:
        return False


def append_suite_workspace_param(url: str, workspace_id: str | None = None) -> str:
    from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

    base = str(url or "").strip()
    if not base:
        return ""
    from suite_workspace_access import NO_WORKSPACE_ID, is_visitor_workspace_id, visitor_mode

    parsed = urlparse(base)
    params = parse_qs(parsed.query, keep_blank_values=True)
    ws = normalize_workspace_id(workspace_id if workspace_id not in (None, "") else load_persisted_workspace_id())
    if visitor_mode() or ws == NO_WORKSPACE_ID or is_visitor_workspace_id(ws):
        params.pop(_QUERY_PARAM, None)  # a temporary workspace is never named in a link
    else:
        params[_QUERY_PARAM] = [ws]
    new_query = urlencode(params, doseq=True)
    return urlunparse((parsed.scheme, parsed.netloc, parsed.path, parsed.params, new_query, parsed.fragment))


def _workspace_presets_for_session(st: Any) -> tuple[dict[str, str], ...]:
    from suite_workspace_access import MODE_ACCOUNT, MODE_LOCAL, MODE_VISITOR, access_mode, allowed_workspace_ids

    mode = access_mode()
    allowed_now = () if mode == MODE_LOCAL else allowed_workspace_ids(st.session_state)
    if mode == MODE_VISITOR or (mode == MODE_ACCOUNT and not allowed_now):
        return tuple({"id": w, "label": workspace_label(w)} for w in allowed_now)
    presets: tuple[dict[str, str], ...] = WORKSPACE_PRESETS
    try:
        from suite_auth import allowed_workspaces_for_session, is_auth_enabled, is_authenticated

        if is_auth_enabled() and is_authenticated(st.session_state):
            allowed_ids = allowed_workspaces_for_session(st.session_state)
            allowed = frozenset(normalize_workspace_id(w) for w in allowed_ids)
            filtered = tuple(p for p in WORKSPACE_PRESETS if p["id"] in allowed)
            known = {p["id"] for p in filtered}
            extras = tuple(
                {"id": normalize_workspace_id(wid), "label": workspace_label(wid)}
                for wid in allowed_ids
                if normalize_workspace_id(wid) not in known
            )
            if extras:
                filtered = filtered + extras
            elif not filtered and allowed_ids:
                filtered = tuple(
                    {"id": normalize_workspace_id(wid), "label": workspace_label(wid)}
                    for wid in allowed_ids
                )
            if filtered:
                presets = filtered
    except ImportError:
        pass
    return presets


def build_workspace_ownership_diagnostics(*, st: Any) -> dict[str, Any]:
    """Dev diagnostics for account-owned workspace isolation."""
    ss = st.session_state
    diag: dict[str, Any] = {
        "suite_auth_enabled": False,
        "signed_in": False,
        "signed_in_email": "",
        "auth_external_id": "",
        "owner_user_id": "",
        "allowed_workspaces": [],
        "owned_workspace_id": "",
        "active_workspace_id": get_active_workspace_id(st),
        "can_switch_workspaces": False,
        "workspace_picker_visible": False,
        "workspace_picker_reason": "Not checked",
        "deploy_commit": "unknown",
        "deploy_branch": "unknown",
    }
    try:
        from suite_auth import (
            AUTH_USER_ID_KEY,
            allowed_workspaces_for_session,
            current_auth_email,
            is_auth_enabled,
            is_authenticated,
            resolve_auth_external_id,
        )

        diag["suite_auth_enabled"] = is_auth_enabled()
        if diag["suite_auth_enabled"]:
            diag["signed_in"] = is_authenticated(ss)
            if diag["signed_in"]:
                diag["signed_in_email"] = current_auth_email(ss)
                diag["auth_external_id"] = resolve_auth_external_id(ss)
                diag["owner_user_id"] = str(ss.get(AUTH_USER_ID_KEY) or "").strip()
                diag["allowed_workspaces"] = list(allowed_workspaces_for_session(ss))
    except ImportError:
        pass
    try:
        from suite_workspace_registry import can_switch_workspaces, get_owned_workspace_id

        diag["owned_workspace_id"] = get_owned_workspace_id(ss)
        diag["can_switch_workspaces"] = can_switch_workspaces(session_state=ss)
        diag["workspace_picker_visible"] = bool(diag["can_switch_workspaces"])
        if diag["workspace_picker_visible"]:
            diag["workspace_picker_reason"] = "Admin/dev multi-workspace picker enabled"
        else:
            diag["workspace_picker_reason"] = (
                "Account-owned workspace — picker hidden for non-admin accounts"
            )
    except ImportError:
        pass
    try:
        from suite_deploy_marker import resolve_git_branch, resolve_git_commit_short

        diag["deploy_commit"] = resolve_git_commit_short()
        diag["deploy_branch"] = resolve_git_branch()
    except ImportError:
        pass
    return diag


def render_workspace_ownership_diagnostics(st: Any, *, sidebar: bool = False) -> None:
    """Dev panel: auth/workspace ownership state for live isolation debugging."""
    try:
        from suite_workspace import can_show_developer_tools

        if not can_show_developer_tools(st=st):
            return
    except ImportError:
        return
    ui = st.sidebar if sidebar else st
    diag = build_workspace_ownership_diagnostics(st=st)
    with ui.expander("Workspace ownership (dev)", expanded=False):
        ui.markdown(
            f"| Field | Value |\n|---|---|\n"
            f"| **suite_auth_enabled** | `{diag.get('suite_auth_enabled')}` |\n"
            f"| **signed_in** | `{diag.get('signed_in')}` |\n"
            f"| **signed_in_email** | `{diag.get('signed_in_email') or '—'}` |\n"
            f"| **auth_external_id** | `{diag.get('auth_external_id') or '—'}` |\n"
            f"| **owner_user_id** | `{diag.get('owner_user_id') or '—'}` |\n"
            f"| **allowed_workspaces** | `{diag.get('allowed_workspaces')}` |\n"
            f"| **owned_workspace_id** | `{diag.get('owned_workspace_id') or '—'}` |\n"
            f"| **active_workspace_id** | `{diag.get('active_workspace_id') or '—'}` |\n"
            f"| **workspace_picker_visible** | `{diag.get('workspace_picker_visible')}` |\n"
            f"| **workspace_picker_reason** | {diag.get('workspace_picker_reason') or '—'} |\n"
            f"| **deploy_commit** | `{diag.get('deploy_commit')}` |\n"
            f"| **deploy_branch** | `{diag.get('deploy_branch')}` |"
        )


def render_workspace_selector_sidebar(st: Any) -> str:
    """Command Center sidebar profile selector. Returns active workspace id."""
    bootstrap_suite_workspace(st)
    try:
        from suite_auth import enforce_workspace_ownership

        enforce_workspace_ownership(st.session_state)
    except ImportError:
        pass
    current = get_active_workspace_id(st)
    try:
        from suite_workspace_registry import can_switch_workspaces

        if not can_switch_workspaces(session_state=st.session_state):
            _sync_workspace_selector_widget(st, current)
            st.caption(f"Active workspace: **{workspace_label(current)}**")
            return current
    except ImportError:
        pass
    presets = _workspace_presets_for_session(st)
    labels = [p["label"] for p in presets]
    ids = [p["id"] for p in presets]
    idx = ids.index(current) if current in ids else 0
    choice = st.selectbox(
        "Workspace profile",
        labels,
        index=idx,
        key=WORKSPACE_SELECTOR_WIDGET_KEY,
        help="Apps opened from Command Center use this profile. Each profile keeps separate saved state.",
    )
    selected = ids[labels.index(choice)]
    if selected != current:
        set_active_workspace_id(st, selected)
        current = selected
        try:
            st.rerun()
        except Exception:
            pass
    elif st.session_state.get(WORKSPACE_SELECTOR_WIDGET_KEY) != workspace_label(current):
        _sync_workspace_selector_widget(st, current)
    if can_show_developer_tools(st=st):
        st.caption(f"Active profile: **{workspace_label(current)}** (`{current}`)")
    else:
        st.caption(f"Active profile: **{workspace_label(current)}**")
    return current


def workspace_badge_html(workspace_id: str | None = None) -> str:
    ws = normalize_workspace_id(workspace_id or load_persisted_workspace_id())
    return f'Profile: {workspace_label(ws)}'


def scoped_cloud_app_id(app_id: str, workspace_id: str | None = None) -> str:
    """
    Supabase ``app`` row key namespaced by workspace.

    Daniel keeps the legacy unscoped key (``investment``) for phone/Dell continuity.
    Other profiles use ``{app}__{workspace_id}`` (e.g. ``investment__ariel``).
    """
    base = str(app_id or "").strip()
    if base == "math":
        base = "applied_intelligence"
    ws = normalize_workspace_id(
        workspace_id if workspace_id not in (None, "") else resolve_workspace_id()
    )
    if ws == DEFAULT_WORKSPACE_ID:
        return base
    return f"{base}__{ws}"


def workspace_restore_cloud_first(*, has_disk_state: bool) -> bool:
    """
    Phase 1 workspace isolation: prefer workspace-local disk when it exists.

    Prevents a shared legacy cloud row from overwriting another profile's saved state.
    """
    if has_disk_state:
        return False
    return True


def workspace_persistence_meta(
    app_id: str,
    *,
    st: Any | None = None,
    workspace_id: str | None = None,
) -> dict[str, str]:
    """Diagnostic fields for save/restore traces (workspace_id, paths, cloud key)."""
    ws = normalize_workspace_id(
        workspace_id if workspace_id not in (None, "") else get_active_workspace_id(st)
    )
    try:
        from suite_user_persistence import state_file_path

        local_path = str(state_file_path(app_id, ws))
    except Exception:
        local_path = str(workspace_dir(ws) / f"{app_id}_user_state.json")
    return {
        "active_workspace_id": ws,
        "local_state_path": local_path,
        "cloud_app_key": scoped_cloud_app_id(app_id, ws),
    }


def _read_json(path: Path) -> dict[str, Any] | None:
    if not path.is_file():
        return None
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    return raw if isinstance(raw, dict) else None


def _write_json(path: Path, payload: dict[str, Any]) -> bool:
    try:
        DATA_DIR.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        tmp.replace(path)
        return True
    except OSError:
        return False
