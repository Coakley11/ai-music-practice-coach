"""Which workspace the current browser session may use. Every workspace path is resolved here, on the server.

Three modes (``access_mode``):

* ``account`` - sign-in is on. The session may use the workspaces of its authenticated account and nothing else;
  a session that is not signed in has no workspace at all.
* ``visitor`` - sign-in is off (not set, switched off, or it cannot be checked). Each browser session gets its
  own temporary workspace, ``visitor_<32 hex>``. This is the default.
* ``local`` - one person on their own machine, only by explicit opt-in: ``MUSIC_LOCAL_SINGLE_USER=1`` (see
  ``suite_storage_config.local_single_user_mode``). Keeps the persistent ``daniel`` workspace and the presets.

``authorize_workspace_id`` turns "the workspace that was asked for" into "the workspace this session owns". A
visitor always gets its own one, whatever was asked for. A signed-in session that asks by name for a workspace it
does not own is refused (``WorkspaceAccessDenied``). The answer comes from the server's own session, never from a
URL, a saved payload or a value someone put into ``_suite_active_workspace_id``.

The visitor id is 128 random bits made on the server. It is held in ``session_state`` as an object, not as text, so
nothing that restores saved data can produce one. It is not written to a URL, a log or a widget. A page refresh
starts a new session and therefore a new, empty workspace; nothing is kept between visits.

A visitor's folder is removed after its Streamlit session has ended and the folder was idle for
``VISITOR_GRACE_SECONDS``, or sooner when visitor folders together exceed ``VISITOR_MAX_FOLDERS`` or
``VISITOR_MAX_BYTES``. Only folders named exactly ``visitor_<32 hex>`` directly under the workspaces root are ever
removed, and links are never followed.
"""

from __future__ import annotations

import json
import os
import re
import secrets
import shutil
import threading
import time
from pathlib import Path
from typing import Any

MODE_ACCOUNT, MODE_VISITOR, MODE_LOCAL = "account", "visitor", "local"

#: What ``resolve_workspace_id`` answers when the session has no workspace. It opens no folder and no cloud row.
NO_WORKSPACE_ID = "signed_out"
VISITOR_SESSION_KEY = "_suite_visitor_workspace"
VISITOR_LABEL = "Temporary workspace"
VISITOR_MARKER_FILE = ".visitor_session"
VISITOR_GRACE_SECONDS = 2 * 60 * 60
VISITOR_PRESSURE_GRACE_SECONDS = 10 * 60
VISITOR_MAX_FOLDERS = 200
VISITOR_MAX_BYTES = 1024 * 1024 * 1024
_MARKER_REFRESH_SECONDS = 5 * 60
_CLEANUP_INTERVAL_SECONDS = 5 * 60
_VISITOR_ID_RE = re.compile(r"visitor_[0-9a-f]{32}")

TEMPORARY_WORK_NOTICE = (
    "Cloud saving is off: sign-in is not set up for this app. Your work in this tab is temporary and is lost when "
    "you refresh, close the tab, or the server restarts."
)

_LOCK = threading.Lock()
_last_cleanup = 0.0


class WorkspaceAccessDenied(PermissionError):
    """This session may not use the workspace it asked for, or has none."""


class VisitorWorkspaceToken:
    """Holds a visitor's workspace id in ``session_state``. Printing it never shows the id."""

    __slots__ = ("workspace_id",)

    def __init__(self) -> None:
        self.workspace_id = "visitor_" + secrets.token_hex(16)

    def __repr__(self) -> str:
        return "<temporary workspace>"

    def __copy__(self) -> "VisitorWorkspaceToken":
        return self

    def __deepcopy__(self, memo: Any) -> "VisitorWorkspaceToken":
        return self


def is_visitor_workspace_id(value: Any) -> bool:
    return bool(_VISITOR_ID_RE.fullmatch(str(value or "")))


# ------------------------------------------------------------------------------------------------ mode and session
def _remember_for_run(name: str, key: Any, compute: Any) -> Any:
    """Keep an answer for this script run, for at most a second: one page asks these questions many times and each
    answer reads the app's settings. Never shared between sessions; nothing is kept outside a script run."""
    ctx = _run_context()
    if ctx is None:
        return compute()
    store = ctx.__dict__.setdefault("_suite_workspace_access", {})
    hit = store.get(name)
    now = time.monotonic()
    if hit is not None and hit[0] == key and now - hit[1] < 1.0:
        return hit[2]
    value = compute()
    store[name] = (key, now, value)
    return value


def access_mode() -> str:
    """``account``, ``visitor`` or ``local``. Anything that cannot be checked counts as ``visitor``."""
    return _remember_for_run("mode", None, _access_mode_now)


def _access_mode_now() -> str:
    try:
        from suite_auth import is_auth_enabled

        if is_auth_enabled():
            return MODE_ACCOUNT
        from suite_storage_config import local_single_user_mode

        return MODE_LOCAL if local_single_user_mode() else MODE_VISITOR
    except Exception:
        return MODE_VISITOR


def shared_files_allowed() -> bool:
    """May the files that belong to no workspace (global pointer, legacy JSON files) be read or written?"""
    return access_mode() == MODE_LOCAL


def _run_context() -> Any | None:
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        return get_script_run_ctx(suppress_warning=True)
    except Exception:
        return None


def server_session_state(passed: Any = None) -> Any | None:
    """The session that is really asking.

    Inside a script run this is always the run's own session, whatever was passed. Without one, the passed mapping
    is used (tests, scripts); a background thread of a running server has no session and gets ``None``.
    """
    try:
        import streamlit as st  # noqa: WPS433

        if _run_context() is not None:
            return st.session_state
        if passed is not None:
            return passed if hasattr(passed, "get") else None
        from streamlit.runtime import Runtime

        return None if Runtime.exists() else st.session_state
    except Exception:
        return None


# ------------------------------------------------------------------------------------------------------ the decision
def visitor_workspace_id(session_state: Any = None) -> str:
    """This session's own temporary workspace id, made on first use; ``""`` when there is no session."""
    session = server_session_state(session_state)
    if session is None:
        return ""
    token = session.get(VISITOR_SESSION_KEY)
    # By name as well as by class: an in-place code update re-imports this module and must not move a live visitor.
    if type(token).__name__ == VisitorWorkspaceToken.__name__ and is_visitor_workspace_id(
        getattr(token, "workspace_id", "")
    ):
        return token.workspace_id
    token = VisitorWorkspaceToken()
    session[VISITOR_SESSION_KEY] = token
    return token.workspace_id


def allowed_workspace_ids(session_state: Any = None) -> tuple[str, ...]:
    """Every workspace this session may use; empty when it has none. First entry: its own."""
    mode = access_mode()
    if mode == MODE_VISITOR:
        own = visitor_workspace_id(session_state)
        return (own,) if own else ()
    if mode == MODE_LOCAL:
        from suite_workspace import WORKSPACE_PRESETS

        return tuple(p["id"] for p in WORKSPACE_PRESETS)
    session = server_session_state(session_state)
    if session is None:
        return ()
    from suite_auth import AUTH_SESSION_KEY, AUTH_USER_ID_KEY, allowed_workspaces_for_session
    from suite_workspace import normalize_workspace_id

    def compute() -> tuple[str, ...]:
        return tuple(normalize_workspace_id(w) for w in allowed_workspaces_for_session(session) if str(w or "").strip())

    signed_in_as = (bool(session.get(AUTH_SESSION_KEY)), str(session.get(AUTH_USER_ID_KEY) or ""))
    return _remember_for_run("allowed", signed_in_as, compute)


def authorize_workspace_id(asked: Any = None, *, session_state: Any = None) -> str:
    """The workspace to use for this request; raises ``WorkspaceAccessDenied`` when there is none.

    ``asked`` empty means "this session's own".
    """
    from suite_workspace import DEFAULT_WORKSPACE_ID, normalize_workspace_id

    mode = access_mode()
    blank = not str(asked or "").strip()
    if mode == MODE_LOCAL:
        return DEFAULT_WORKSPACE_ID if blank else normalize_workspace_id(str(asked))
    allowed = allowed_workspace_ids(session_state)
    if not allowed:
        raise WorkspaceAccessDenied("this session has no workspace")
    if mode == MODE_VISITOR:
        return allowed[0]
    if blank:
        return own_account_workspace_id(session_state, allowed)
    wanted = normalize_workspace_id(str(asked))
    if wanted not in allowed:
        raise WorkspaceAccessDenied("this account may not use the requested workspace")
    return wanted


def own_account_workspace_id(session_state: Any, allowed: tuple[str, ...]) -> str:
    """The signed-in account's own workspace (an admin's list starts with the presets, not with its own)."""
    from suite_auth import resolve_auth_external_id
    from suite_workspace import normalize_workspace_id

    own = str(resolve_auth_external_id(server_session_state(session_state)) or "")
    own = normalize_workspace_id(own) if own else ""
    return own if own in allowed else allowed[0]


def visitor_mode() -> bool:
    return access_mode() == MODE_VISITOR


def signed_out(st: Any) -> bool:
    """Sign-in is on and this session is not signed in (or that cannot be checked)."""
    if access_mode() != MODE_ACCOUNT:
        return False
    try:
        from suite_auth import is_authenticated

        return not is_authenticated(st.session_state)
    except Exception:
        return True


# ---------------------------------------------------------------------------------------------------------- notice
def render_temporary_work_notice(st: Any) -> bool:
    """The one place that tells a visitor that nothing is kept. Not shown locally or with sign-in on."""
    if not visitor_mode():
        return False
    st.warning(TEMPORARY_WORK_NOTICE)
    return True


# --------------------------------------------------------------------------------------------------- folder clean-up
def _workspaces_root() -> Path:
    import suite_workspace

    return Path(suite_workspace.DATA_DIR) / "workspaces"


def touch_visitor_folder(workspace_id: str) -> None:
    """Renew the folder's idle clock and note which Streamlit session uses it. Creates nothing for a visitor that
    has not saved anything yet."""
    if not is_visitor_workspace_id(workspace_id):
        return
    folder = _workspaces_root() / workspace_id
    if not folder.is_dir():
        return
    marker = folder / VISITOR_MARKER_FILE
    try:
        if time.time() - marker.stat().st_mtime < _MARKER_REFRESH_SECONDS:
            return
    except OSError:
        pass
    try:
        marker.write_text(
            json.dumps({"session": str(getattr(_run_context(), "session_id", "") or "")}), encoding="utf-8"
        )
    except OSError:
        pass


def _session_active(session_id: str) -> bool:
    """True while Streamlit still has the session connected. Unknown counts as connected."""
    if not session_id:
        return False
    try:
        from streamlit.runtime import Runtime

        return bool(Runtime.exists() and Runtime.instance().is_active_session(session_id))
    except Exception:
        return True


def _is_plain_folder(path: Path) -> bool:
    """A real directory: not a symbolic link and not a Windows junction."""
    try:
        info = os.lstat(path)
    except OSError:
        return False
    reparse = getattr(info, "st_file_attributes", 0) & 0x400  # FILE_ATTRIBUTE_REPARSE_POINT
    return bool(not reparse and not path.is_symlink() and path.is_dir())


def _folder_state(folder: Path) -> tuple[float, str, int]:
    """(last use, Streamlit session id, bytes). Links inside the folder are not followed."""
    last, session_id, size = folder.stat().st_mtime, "", 0
    marker = folder / VISITOR_MARKER_FILE
    try:
        last = max(last, marker.stat().st_mtime)
        session_id = str(json.loads(marker.read_text(encoding="utf-8")).get("session") or "")
    except (OSError, ValueError, AttributeError):
        pass
    for base, _dirs, files in os.walk(folder, followlinks=False):
        for name in files:
            try:
                size += os.lstat(os.path.join(base, name)).st_size
            except OSError:
                continue
    return last, session_id, size


def cleanup_visitor_folders(*, own: str = "", force: bool = False) -> list[str]:
    """Remove the folders of visitors who left. Returns the removed names. Never raises."""
    global _last_cleanup
    now = time.time()
    with _LOCK:
        if not force and now - _last_cleanup < _CLEANUP_INTERVAL_SECONDS:
            return []
        _last_cleanup = now
    root = _workspaces_root()
    entries: list[tuple[float, str, int, Path]] = []
    try:
        children = list(root.iterdir())
    except OSError:
        return []
    for child in children:
        if not is_visitor_workspace_id(child.name) or not _is_plain_folder(child):
            continue
        try:
            last, session_id, size = _folder_state(child)
        except OSError:
            continue
        entries.append((last, session_id, size, child))
    count, total = len(entries), sum(e[2] for e in entries)
    removed: list[str] = []
    for last, session_id, size, folder in sorted(entries, key=lambda e: e[0]):
        if folder.name == own or _session_active(session_id):
            continue
        over = count > VISITOR_MAX_FOLDERS or total > VISITOR_MAX_BYTES
        if now - last < (VISITOR_PRESSURE_GRACE_SECONDS if over else VISITOR_GRACE_SECONDS):
            continue
        shutil.rmtree(folder, ignore_errors=True)
        if folder.exists():
            continue
        removed.append(folder.name)
        count, total = count - 1, total - size
        try:
            from karaoke_setlist_durability import _DISK_SETLIST

            _DISK_SETLIST.pop(str(folder / "music_user_state.json"), None)
        except Exception:
            pass
    return removed
