"""The workspace a My Uploaded Melodies (song document) operation may touch - or a refusal.

Before 2026-12-02 the uploads code resolved the workspace with ``except Exception: return "daniel"``: when the active workspace
could not be established, documents were listed from, written to and deleted in the shared default workspace. Now:

* the workspace comes from the app's own resolver (``suite_workspace.resolve_workspace_id``), and
* it must be one this session may use (``suite_workspace_registry.workspace_access_allowed``: an authenticated account's own
  workspaces; the local presets only when sign-in is not in use),

and anything else raises ``WorkspaceUnavailable``. Callers turn that into an honest error (``workspace_unavailable``) and touch
nothing - no read, no write, no delete in some other workspace.

Rows are checked as well as sessions: a document row is usable only when its own ``workspace_id`` is the authorized workspace,
so knowing another workspace's document id is never enough to read, rename, retag or delete it.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any, Mapping

WORKSPACE_UNAVAILABLE = "workspace_unavailable"


class WorkspaceUnavailable(RuntimeError):
    """The session's authorized workspace could not be established; the operation must not proceed."""


def _session_and_st(st: Any | None) -> tuple[Any | None, Any | None]:
    """(session_state mapping, an object with ``.session_state``) for whatever the caller passed: ``st``, or a session mapping."""
    if st is None:
        try:
            import streamlit as _st

            return _st.session_state, _st
        except Exception:
            return None, None
    if hasattr(st, "session_state"):
        return st.session_state, st
    if isinstance(st, Mapping) or (hasattr(st, "get") and hasattr(st, "__getitem__")):
        return st, SimpleNamespace(session_state=st)
    return None, None


def authorized_workspace_id(st: Any | None = None) -> str:
    """The workspace this session is authorized to use, or ``WorkspaceUnavailable``. Never a default stand-in."""
    session, st_like = _session_and_st(st)
    if st_like is None:
        raise WorkspaceUnavailable("no session to resolve the workspace from")
    try:
        from suite_workspace import resolve_workspace_id

        ws = str(resolve_workspace_id(st=st_like) or "").strip()
    except Exception as exc:          # the old code answered "daniel" here
        raise WorkspaceUnavailable(f"the active workspace could not be resolved ({type(exc).__name__})") from exc
    if not ws:
        raise WorkspaceUnavailable("the active workspace is empty")
    try:
        from suite_workspace_registry import workspace_access_allowed

        allowed = bool(workspace_access_allowed(ws, session_state=session))
    except Exception as exc:
        raise WorkspaceUnavailable(f"workspace access could not be checked ({type(exc).__name__})") from exc
    if not allowed:
        raise WorkspaceUnavailable(f"this session may not use workspace {ws!r}")
    return ws


def row_in_workspace(row: Any, workspace_id: str) -> bool:
    """A document row belongs to exactly this workspace (a row without one belongs to none)."""
    if not isinstance(row, Mapping) or not workspace_id:
        return False
    return str(row.get("workspace_id") or "").strip() == str(workspace_id).strip()
