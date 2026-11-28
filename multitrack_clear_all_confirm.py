"""MT-2 safety: Clear All asks first, and says exactly what would be lost and what stays.

Clear All empties the Multitrack WORKSPACE: layers, their drafts, take timing, the prepared backing and
the mix. It never deletes a saved project or its stored audio. What a musician can lose is therefore
what is NOT in a saved project:

* a take that was never saved anywhere;
* a layer kept with **Save Layer** in a project that was never saved - that copy is a workspace draft
  on this server, not part of any project, and Clear All discards it;
* changes made to a loaded project since its last save.

The first press only arms the confirmation; the second, explicit press clears. The wording comes from
the same ``classify_work`` the project-switch guard uses, so the two cannot disagree about what is
saved.
"""

from __future__ import annotations

from typing import Any, Mapping

__all__ = ["CONFIRM_KEY", "cancel_clear_all", "clear_all_pending", "clear_all_warning", "request_clear_all"]

#: Armed by the first press of Clear All; consumed by Confirm or Cancel (and by the clear itself).
CONFIRM_KEY = "_mt_clear_all_confirm"

_KEEP_LINE = ("Clear All never deletes a saved project or its stored audio: saved projects stay in "
              "the Library and can be loaded again.")


def request_clear_all(session_state: Any) -> None:
    session_state[CONFIRM_KEY] = True


def cancel_clear_all(session_state: Any) -> None:
    session_state.pop(CONFIRM_KEY, None)


def clear_all_pending(session_state: Mapping[str, Any]) -> bool:
    return bool(session_state.get(CONFIRM_KEY))


def _layers_with_audio(session_state: Mapping[str, Any]) -> list[str]:
    tracks = session_state.get("mt_tracks")
    tracks = tracks if isinstance(tracks, Mapping) else {}
    try:
        from multitrack_slots import MULTITRACK_SLOTS

        order = list(MULTITRACK_SLOTS)
    except Exception:
        order = list(tracks)
    return [s for s in order if isinstance(tracks.get(s), (bytes, bytearray)) and tracks.get(s)]


def _kept_with_save_layer(session_state: Mapping[str, Any], slots: list[str]) -> list[str]:
    try:
        from multitrack_takes import is_take_saved
    except Exception:
        return []
    return [s for s in slots if is_take_saved(session_state, s)]  # type: ignore[arg-type]


def _names(slots: list[str]) -> str:
    return ", ".join(s.title() if s.islower() else s for s in slots)


def _project_name(session_state: Mapping[str, Any]) -> str:
    name = str(session_state.get("mt_history_save_name") or "").strip()
    return f"“{name}”" if name else "the open project"


def _session_saw_save_or_load(session_state: Mapping[str, Any]) -> bool:
    try:
        from multitrack_work_state import WORK_STAMP_KEY
    except Exception:
        return False
    return bool(str(session_state.get(WORK_STAMP_KEY) or "").strip())


def _server_only_note(session_state: Mapping[str, Any]) -> str:
    """The saved project's own recordings may still be server-only (MT-1): say so, without alarm."""
    try:
        from multitrack_project_audio_restore import SAVE_STATUS_KEY
    except Exception:
        return ""
    status = session_state.get(SAVE_STATUS_KEY)
    if not isinstance(status, Mapping):
        return ""
    layers = status.get("layers") if isinstance(status.get("layers"), Mapping) else {}
    if not status.get("cloud_enabled") or any(w != "account" for w in layers.values()) \
            or status.get("backing") == "server_only":
        return ("Note: this project's recordings are kept on this server only, not in your account, so "
                "a restart of the app can lose them. Clear All does not delete them.")
    return ""


def clear_all_warning(session_state: Mapping[str, Any]) -> dict[str, Any]:
    """``{"level": "warning" | "info", "state": ..., "layers": [...], "lines": [...]}`` for the confirm step."""
    try:
        from multitrack_work_state import (
            WORK_LOADED_CHANGED,
            WORK_NONE,
            WORK_UNSAVED_TAKE,
            classify_work,
        )

        state = classify_work(session_state)
    except Exception:
        WORK_NONE, WORK_UNSAVED_TAKE, WORK_LOADED_CHANGED = "none", "unsaved_take", "loaded_with_changes"
        state = WORK_UNSAVED_TAKE  # cannot tell: assume the worst and warn
    layers = _layers_with_audio(session_state)
    lines: list[str] = []
    level = "warning"
    if state == WORK_NONE or not layers:
        level = "info"
        lines.append("There are no recorded layers here. Clearing resets the workspace: the prepared "
                     "backing, the mix and the layer settings.")
    elif state == WORK_UNSAVED_TAKE:
        lines.append(f"**These recordings are not in any saved project: {_names(layers)}.** Clearing "
                     "deletes them permanently.")
        kept = _kept_with_save_layer(session_state, layers)
        if kept:
            lines.append(f"{_names(kept)} {'was' if len(kept) == 1 else 'were'} kept with Save Layer, but "
                         "that copy is only on this server until you save the project, so it is deleted too.")
        lines.append("To keep them, press Cancel and use **Save as New Project** first.")
    elif state == WORK_LOADED_CHANGED:
        if _session_saw_save_or_load(session_state):
            lines.append(f"**{_project_name(session_state)} has changes that are not saved yet.** Clearing "
                         "loses those changes - new or re-recorded layers and changed settings.")
        else:
            # Restored automatically (refresh / restart): nothing in this session confirms it matches the saved
            # version, so say "may" rather than claim changes that might not exist.
            lines.append(f"**{_project_name(session_state)} may have changes that are not saved** - this "
                         "session cannot confirm it still matches the saved version. Clearing loses any such "
                         "changes.")
        lines.append("The last saved version of the project stays in the Library. To keep the changes, "
                     "press Cancel and use **Save Changes** first.")
    else:
        level = "info"
        lines.append(f"Everything here is saved in {_project_name(session_state)}. Clearing only empties "
                     "the workspace.")
        note = _server_only_note(session_state)
        if note:
            lines.append(note)
    lines.append(_KEEP_LINE)
    return {"level": level, "state": state, "layers": layers, "lines": lines}
