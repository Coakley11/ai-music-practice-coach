"""Run a function on the ACTIVE Custom song when the Custom editor holds a different saved song.

Loading a saved song in the Custom editor replaces the editor draft, never the active song (owner 2026-12-17). Code that
describes or plays the ACTIVE song still reads the editor draft slot; this decorator lets it see the active song there for the
duration of the call and puts the editor's song back afterwards. Without an active-song copy, or when the editor holds the active
song, nothing is swapped.
"""

from __future__ import annotations

import functools
from typing import Any, Callable


def on_active_custom_song(session_arg: int = 0) -> Callable[[Callable[..., Any]], Callable[..., Any]]:
    def decorate(fn: Callable[..., Any]) -> Callable[..., Any]:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            session = args[session_arg] if len(args) > session_arg else kwargs.get("session")
            session = getattr(session, "session_state", session)  # a Streamlit module / app object carries it
            if session is None or not hasattr(session, "get"):
                return fn(*args, **kwargs)
            try:
                from songs.music_source import active_song_in_editor_slot
            except ImportError:
                return fn(*args, **kwargs)
            with active_song_in_editor_slot(session):
                return fn(*args, **kwargs)

        return wrapper

    return decorate
