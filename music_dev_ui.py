"""Central developer-mode gate for Music UI surfaces."""

from __future__ import annotations

from typing import Any


def music_dev_mode_enabled(*, st: Any | None = None) -> bool:
    """
    True only for an authorized admin session that asked for developer mode.

    ``?dev=1`` or a session dev flag (``developer_mode``, etc.) is a request,
    not a grant: non-admin and signed-out sessions always get False.
    """
    try:
        from suite_workspace import is_developer_mode_enabled

        return is_developer_mode_enabled(st=st)
    except ImportError:
        # Fail closed: without the admin check, developer mode stays off.
        return False
