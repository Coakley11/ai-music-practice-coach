"""Reset to default is paused while a safe replacement is built.

The current reset clears this device before it knows whether the cloud accepted the change, and it can replace newer
work saved by another device. Hiding the button is not enough: a browser tab that was already showing the confirmation
when the app was updated still holds the previous version of the reset functions. The first thing those do, before
they delete or clear anything, is import ``karaoke_setlist_durability.forget_disk_file`` - which now stops here.
"""
from __future__ import annotations

import re
from typing import Any, NoReturn

PAUSED_MESSAGE = "Reset to default is temporarily unavailable. Nothing was reset or deleted."


class ResetPausedError(RuntimeError):
    """A reset was attempted while Reset to default is paused; nothing was changed."""


def is_music_state_file(path_key: str) -> bool:
    return re.split(r"[\\/]", str(path_key))[-1].startswith("music")


def refuse_reset(st: Any = None) -> NoReturn:
    """Abort the reset that is about to start. Never returns."""
    try:
        if st is None:
            import streamlit as st
        st.session_state["_suite_persist_invalid_warn"] = PAUSED_MESSAGE  # shown by show_persistence_messages
        rerun = st.rerun
    except Exception:
        rerun = None
    if rerun is not None:
        rerun()  # inside a button callback this ends the callback and the page then draws normally
    raise ResetPausedError(PAUSED_MESSAGE)
