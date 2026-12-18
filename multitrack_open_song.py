"""Opening a saved Multitrack project also opens its song (owner 2026-12-17).

A saved project must come back with its recordings, instruments, song and key. Opening one while another song was
active brought back everything except the song: the page went on showing the other song and its key, and a new take
was then rightly kept out of the opened project, because it belonged to that other song.

So the project's own song becomes the active song, through the app's one activation entry
(``songs.state.activate_active_song_by_pick_key``, also used by Resume) - Catalog, Custom and Composition alike. It
runs at the same point Resume does: after a refresh has finished restoring, before any widget of this run exists, and
before the project itself is loaded, so the project's own key, tempo, mixer and backing are applied last and win.

Never a guess: the song is the one the project stored by identity, not by title. A project without one, or whose song
has been deleted, still opens; the active song is then left alone and the page says so.
"""

from __future__ import annotations

from typing import Any, Mapping

__all__ = ["OPENED_SONG_NOTE_KEY", "activate_opened_project_song", "opened_song_note", "project_pick"]

#: One sentence for the line shown after opening ("... is now your active song.").
OPENED_SONG_NOTE_KEY = "_mt_opened_song_note"
MISSING_SONG_NOTE = "Its song is no longer in your library, so your active song has not changed."


def _text(value: Any) -> str:
    return str(value or "").strip()


def project_pick(row: Mapping[str, Any]) -> str:
    """The pick key of the song this project was recorded for, or ""."""
    try:
        from multitrack_project_key_restore import project_key_restore_plan

        return _text(project_key_restore_plan(row).get("pick_key"))
    except Exception:
        return ""


def _queued_row(ss: Any, st: Any) -> dict[str, Any]:
    from media_multitrack_catalog import PENDING_CATALOG_LOAD_ID_KEY
    from multitrack_session_context import _project_row

    mid = _text(ss.get(PENDING_CATALOG_LOAD_ID_KEY))
    return dict(_project_row(mid, st) or {}) if mid else {}


def _song_exists(ss: Any, pick: str, catalog: Any) -> bool:
    if pick.startswith("custom::"):
        from songs.music_source import custom_progression_for_pick_key

        return custom_progression_for_pick_key(ss, pick) is not None
    if pick.startswith("composition::"):
        from composition_songs_bridge import find_composition_document

        return bool(find_composition_document(ss, pick))
    from songs.state import resolve_pick_key

    return resolve_pick_key(pick, song_picker_catalog=catalog or {}) == pick


def activate_opened_project_song(st: Any, catalog: Any, library: Any = None) -> bool:
    """If a saved project is about to be opened on Multitrack, make its song the active one. True when it changed."""
    ss = st.session_state
    try:
        from media_multitrack_catalog import PENDING_CATALOG_LOAD_ID_KEY

        if not ss.get(PENDING_CATALOG_LOAD_ID_KEY) or _text(ss.get("studio_page")).lower() != "multitrack":
            return False
        ss.pop(OPENED_SONG_NOTE_KEY, None)
        from multitrack_session_context import _restore_in_progress

        if _restore_in_progress(ss):           # a refresh is still bringing the song and key back
            return False
        row = _queued_row(ss, st)
        pick = project_pick(row)
        if not pick or pick == _text(ss.get("active_catalog_pick_key")):
            return False
        if not _song_exists(ss, pick, catalog):
            ss[OPENED_SONG_NOTE_KEY] = MISSING_SONG_NOTE
            return False
        try:
            from backing_transport_intent import stop_playback

            stop_playback(ss, reason="multitrack_project_open")
        except Exception:
            pass
        if not pick.startswith(("custom::", "composition::")):
            # Opening the project is an explicit choice of its song, like a pick on the Songs page.
            from songs.music_source import begin_explicit_catalog_selection

            begin_explicit_catalog_selection(ss)
        from songs.state import activate_active_song_by_pick_key

        selected = activate_active_song_by_pick_key(st, pick, catalog or {}, song_library=library, origin="user")
        if not selected or _text(ss.get("active_catalog_pick_key")) != pick:
            ss[OPENED_SONG_NOTE_KEY] = MISSING_SONG_NOTE
            return False
        title = _text(row.get("song")) or _text((selected or {}).get("title"))
        ss[OPENED_SONG_NOTE_KEY] = f"{title} is now your active song." if title else ""
        return True
    except Exception:
        return False


def restore_returned_song(st: Any, catalog: Any, library: Any = None) -> bool:
    """"Return to <project>" on the switch question: make the previous song (and its Practice Key) active again.

    Runs at the same pre-widget boundary as opening a saved project. True when something changed."""
    ss = st.session_state
    try:
        from multitrack_session_context import RETURN_SONG_KEY

        req = ss.pop(RETURN_SONG_KEY, None)
        if not isinstance(req, dict) or not _text(req.get("pick")):
            return False
        pick, key = _text(req.get("pick")), _text(req.get("key"))
        try:
            from backing_transport_intent import stop_playback

            stop_playback(ss, reason="multitrack_return_to_project")
        except Exception:
            pass
        if pick != _text(ss.get("active_catalog_pick_key")):
            if not pick.startswith(("custom::", "composition::")):
                from songs.music_source import begin_explicit_catalog_selection

                begin_explicit_catalog_selection(ss)
            from songs.state import activate_active_song_by_pick_key

            activate_active_song_by_pick_key(st, pick, catalog or {}, song_library=library, origin="user")
        if key:
            try:
                from multitrack_project_key_restore import commit_project_practice_key

                commit_project_practice_key(ss, pick_key=pick, key=key)
            except Exception:
                pass
        return True
    except Exception:
        return False


def opened_song_note(ss: Any) -> str:
    """The sentence to add to the "opened" line. Read once."""
    try:
        return _text(ss.pop(OPENED_SONG_NOTE_KEY, ""))
    except Exception:
        return ""
