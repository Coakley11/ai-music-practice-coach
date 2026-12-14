"""Coming back to Multitrack in a different key (user decisions 2026-12-05).

The Practice Key now changes freely on every page; it never asks about Multitrack. A
recording is audio, and each instrument keeps the Concert Key it was played in
(``mt_layer_recording_keys``), so nothing about the recording moves with the sidebar.

What *can* go wrong is quieter: back on Multitrack in B flat with a C major recording, a
new instrument would be played over B flat chords into a C major mix. So when the two
differ the page says which key the recording was made in and offers three choices:

* **Continue recording in C major** - the song's Practice Key goes back to the
  recording's key, through the same commit that opening a saved project uses. Backing's
  own tempo, Feel and time signature are never written.
* **Start a new recording in B flat major** - the existing "Start a new project" path,
  with its one short question when there is unsaved work.
* **Open a saved project** - the saved projects list, this song's projects first.

The recording itself is never transposed or relabelled here.

**2026-12-13 / 12-14 (owner).** Each song + Practice Key is its own recording: opening Multitrack
in another key, or changing the Practice Key while on it, gives a clean workspace (asking first
over unsaved work), settled by ``multitrack_session_context`` before this card is reached. The
card is no longer the answer to a key change; it can still appear for a project opened whose
recorded key could not be restored (another song's project, or one with mixed keys).
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

__all__ = [
    "OPEN_LIBRARY_KEY",
    "continue_in_recorded_key",
    "key_return_state",
    "recording_pick_key",
    "render_key_return_card",
    "working_recording_keys",
]

#: Asks Step 4 to show the saved projects list open.
OPEN_LIBRARY_KEY = "_mt_open_library"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _words(token: str) -> str:
    try:
        from multitrack_project_key_restore import _key_words

        return _key_words(token)
    except Exception:
        return _text(token)


def working_recording_keys(session_state: Mapping[str, Any]) -> tuple[list[str], int]:
    """Distinct known keys of the instruments that hold audio, and how many have no key."""
    try:
        from multitrack_recording_identity import layer_recording_keys

        per_slot = layer_recording_keys(session_state)
    except Exception:
        return [], 0
    known: list[str] = []
    unknown = 0
    for key in per_slot.values():
        key = _text(key)
        if not key:
            unknown += 1
        elif key not in known:
            known.append(key)
    return known, unknown


def _owned_by_current_song(session_state: Any) -> bool:
    try:
        from multitrack_work_state import _song_owner_keys, recording_owned_by

        return bool(recording_owned_by(session_state, _song_owner_keys(session_state)))
    except Exception:
        return True


def key_return_state(session_state: Any, current_key: str) -> dict[str, Any]:
    """Whether to show the card, and what it says. Never a guess about the recording's key."""
    current = _text(current_key)
    state: dict[str, Any] = {"show": False, "current_key": current,
                             "current_words": _words(current) if current else ""}
    if not current:
        return state
    try:
        from multitrack_session_persistence import session_has_layer_audio

        if not session_has_layer_audio(session_state):
            return state
    except Exception:
        return state
    try:
        from multitrack_switch_intent import switch_is_pending

        if switch_is_pending(session_state):
            return state                # the open question comes first
    except Exception:
        pass
    try:
        from multitrack_session_context import PENDING_KEY as _SESSION_PENDING, REVERT_KEY

        # 12-14 (owner): a Practice Key changed on Multitrack is a new session, settled by its
        # own question - never by this card, not even while Cancel is putting the key back.
        if session_state.get(_SESSION_PENDING) or session_state.get(REVERT_KEY):
            return state
    except Exception:
        pass
    known, _unknown = working_recording_keys(session_state)
    if not known or known == [current]:
        return state
    if not _owned_by_current_song(session_state):
        return state                    # another song's recording: its own notice covers it
    mixed = len(known) > 1
    state.update({
        "show": True,
        "mixed": mixed,
        "recorded_keys": known,
        "recorded_key": "" if mixed else known[0],
        "recorded_words": " and ".join(_words(k) for k in known),
    })
    return state


def recording_pick_key(session_state: Mapping[str, Any]) -> str:
    """The song pick the working recording belongs to, as the Practice Key store names it."""
    try:
        from multitrack_project_key_restore import _pick_key_for
    except Exception:
        return ""
    ctx = session_state.get("mt_activity_source_context")
    if isinstance(ctx, Mapping):
        pick = _pick_key_for(_text(ctx.get("source_type")), _text(ctx.get("source_id")))
        if pick:
            return pick
    identity = session_state.get("mt_recording_identity")
    if isinstance(identity, Mapping):
        return _pick_key_for(_text(identity.get("song_source_type")),
                             _text(identity.get("song_source_id")))
    return ""


def continue_in_recorded_key(session_state: Any, recorded_key: str) -> tuple[bool, str]:
    """Put the song's Practice Key back to the recording's key. Backing settings untouched."""
    key = _text(recorded_key)
    pick = recording_pick_key(session_state)
    if not key or not pick:
        return False, ("The Practice Key could not be changed here. Choose "
                       f"{_words(key) or 'the recording key'} in the sidebar instead.")
    try:
        from multitrack_project_key_restore import (
            commit_project_practice_key,
            key_restored_note,
            set_key_note,
        )
    except Exception:
        return False, "The Practice Key could not be changed here."
    applied = commit_project_practice_key(session_state, pick_key=pick, key=key)
    if not applied:
        return False, ("The Practice Key could not be changed here. Choose "
                       f"{_words(key)} in the sidebar instead.")
    try:
        set_key_note(session_state, key_restored_note(applied), applied)
    except Exception:
        pass
    return True, ""


def render_key_return_card(
    st_obj: Any,
    session_state: Any,
    *,
    current_key: str,
    start_new: Callable[[], bool],
) -> bool:
    """Show the restored-key note and, when the keys differ, the three choices.

    ``start_new`` runs the page's own "Start a new project" path (with its question) and
    returns True when it asked rather than started. Returns True when the card rendered.
    """
    try:
        from multitrack_project_key_restore import visible_key_note

        # Stays while the key it names is still the Practice Key (up to a minute): the
        # automatic rerun after opening a project used to take it away unread (12-06).
        note = visible_key_note(session_state, current_key)
    except Exception:
        note = ""
    if note:
        st_obj.success(note)
    state = key_return_state(session_state, current_key)
    if not state.get("show"):
        try:
            session_state.pop(OPEN_LIBRARY_KEY, None)
        except Exception:
            pass
        return False
    recorded = state["recorded_words"]
    current = state["current_words"]
    with st_obj.container(border=True, key="mt_key_return_card"):
        if state["mixed"]:
            st_obj.markdown(f"**Your recording has instruments in {recorded}.** "
                            f"Your Practice Key is now **{current}**.")
        else:
            st_obj.markdown(f"**Your recording is in {recorded}.** "
                            f"Your Practice Key is now **{current}**.")
        st_obj.caption("Your recording stays exactly as you played it. Choose how to carry on.")
        cols = st_obj.columns(3 if not state["mixed"] else 2)
        i = 0
        if not state["mixed"]:
            with cols[i]:
                if st_obj.button(f"Continue recording in {recorded}", key="mt_key_return_continue",
                                 type="primary", use_container_width=True,
                                 help=f"Changes your Practice Key back to {recorded}, the key of "
                                      "this recording."):
                    ok, msg = continue_in_recorded_key(session_state, state["recorded_key"])
                    if not ok:
                        st_obj.error(msg)
                    else:
                        st_obj.rerun()
            i += 1
        with cols[i]:
            if st_obj.button(f"Start a new recording in {current}", key="mt_key_return_new",
                             use_container_width=True,
                             help="Starts an empty recording. If this one is not saved yet, "
                                  "you are asked first."):
                start_new()
                st_obj.rerun()
        with cols[i + 1]:
            if st_obj.button("Open a saved project", key="mt_key_return_open",
                             use_container_width=True,
                             help="Opens your saved projects in Step 4, this song's first."):
                session_state[OPEN_LIBRARY_KEY] = True
        if session_state.get(OPEN_LIBRARY_KEY):
            st_obj.info("Your saved projects are open in **Step 4** below, "
                        "with this song's projects first.")
    return True
