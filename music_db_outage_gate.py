"""Music: what the page shows while the account database cannot be read at startup.

When the database does not answer, ``suite_workspace`` does not know which workspace is this account's and leaves the
session unidentified (it never falls back to a default). This module then shows a plain message instead of a page that
never finishes loading, and stops the run before anything is restored, shown as empty, reset or saved.

Retries reuse the read's own back-off (``suite_workspace.CLOUD_PREF_RETRY_DELAYS``: 5, 10, 20, 40, then every 60 s):
pressing "Try again" early, or the automatic check, never sends an extra database request. When a read succeeds the
next run continues normally.
"""

from __future__ import annotations

import time
from typing import Any

#: How often the open page checks whether the next retry is due (no database request unless it is).
_CHECK_EVERY_SECONDS = 5

MESSAGE_TITLE = "Your saved music can't be opened right now"
MESSAGE_BODY = (
    "The app can't reach your account's database at the moment, so it can't tell which workspace is yours or open "
    "your saved songs, compositions, recordings and practice log.\n\n"
    "This does **not** mean your library is empty. While the database can't be read, this page won't show, change, "
    "reset or save anything in your account.\n\n"
    "Changes that weren't confirmed as saved before this happened may not have reached your account."
)


def database_unavailable_at_startup(session_state: Any) -> bool:
    try:
        from suite_workspace import workspace_identification_unavailable

        return bool(workspace_identification_unavailable(session_state))
    except Exception:
        return False


def seconds_until_retry(session_state: Any, *, now: float | None = None) -> int:
    try:
        from suite_workspace import cloud_pref_next_retry_at

        due = float(cloud_pref_next_retry_at(session_state) or 0)
    except Exception:
        return 0
    left = due - (time.time() if now is None else now)
    return max(0, int(left + 0.999))


def render_database_unavailable_and_stop(st: Any) -> None:
    """If the account database could not be read at startup, show why and stop this run; otherwise do nothing."""
    ss = st.session_state
    if not database_unavailable_at_startup(ss):
        return
    ss["_music_db_unavailable_screens"] = int(ss.get("_music_db_unavailable_screens") or 0) + 1
    st.error(f"**{MESSAGE_TITLE}**")
    st.markdown(MESSAGE_BODY)

    def _status() -> None:
        left = seconds_until_retry(ss)
        if left > 0:
            st.caption(f"The app will check again in about {left} seconds. You can leave this page open.")
            return
        st.caption("Checking again…")
        st.rerun()  # the next run makes one read; the back-off stops it from asking more often

    try:
        st.fragment(run_every=_CHECK_EVERY_SECONDS)(_status)()
    except Exception:
        _status()
    if st.button("Try again", key="_music_db_unavailable_retry", type="primary"):
        left = seconds_until_retry(ss)
        if left > 0:
            st.info(f"Please wait about {left} seconds before trying again, so the database isn't asked too often.")
    st.stop()
