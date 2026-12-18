"""Remove an instrument from the current Multitrack project: a trash can beside Record / Record again.

Owner 12-17: an instrument the musician never meant to record (a suggested Piano) must go with one press; one
that holds a recording asks first. The whole layer goes: its recording, mixer channel (volume / mute / solo),
name, Align and take status, so Step 2 and Step 3 both lose it. Nothing is restored behind the musician's back
(``emptied_by_user`` is remembered for this project), and the instrument can be added again from
"Add another instrument". Only the CURRENT project is changed; saved projects are rewritten only when the
musician presses Save.
"""
from __future__ import annotations

from typing import Any, MutableMapping, Sequence

PENDING_PREFIX = "_mt_remove_pending_"
EMPTIED_KEY = "_mt_emptied_by_user"
_SLOT_KEYS = ("mt_take_saved_", "mt_vol_slider_", "mt_delay_slider_", "mt_place_restore_", "mt_place_measured_",
              "mt_place_keep_", "mt_draft_restored_", "mt_asset_skip_", "mt_asset_retry_")


def has_recording(session_state: Any, slot: str) -> bool:
    tracks = session_state.get("mt_tracks")
    return bool(isinstance(tracks, dict) and tracks.get(slot))


def _context(session_state: Any) -> str:
    """Song + saved project: stable across reruns (position_context carries a lazily made token that is not)."""
    get = session_state.get
    return "|".join(str(get(k) or "") for k in ("active_song_title", "multitrack_catalog_active_id", "_last_catalog_multitrack_id"))


def emptied_by_user(session_state: Any) -> bool:
    """True when the musician removed every instrument of the working project (none is suggested again).

    Cleared when they add one, and with the project itself (multitrack_session_persistence's reset)."""
    return bool(session_state.get(EMPTIED_KEY))


def remove_layer(session_state: MutableMapping[str, Any], slot: str, slots: Sequence[str]) -> dict[str, Any]:
    """Take the instrument and everything that belongs to it out of the current project."""
    from multitrack_instruments import added_slots, remove_instrument

    had_take = has_recording(session_state, slot)
    if had_take:
        from multitrack_take_removal import remove_take

        remove_take(session_state, slot, slots=slots)
    remove_instrument(session_state, slot)
    for prefix in _SLOT_KEYS:
        session_state.pop(f"{prefix}{slot}", None)
    session_state.pop(f"{PENDING_PREFIX}{slot}", None)
    # Coaching context follows the layer: its saved stem / layer analysis is rebuilt from what remains.
    for key in ("mt_layer_analysis", "_mt_stem_manifest"):
        value = session_state.get(key)
        if isinstance(value, dict):
            value.pop(slot, None)
    if not added_slots(session_state, slots):
        session_state[EMPTIED_KEY] = True
    try:  # the working project keeps the removal across a refresh
        import streamlit as st
        from music_persistent_state import force_save_music_state

        force_save_music_state(st, reason="multitrack_remove_instrument")
    except Exception:
        pass
    return {"removed": True, "had_recording": had_take, "slot": slot}


def ask_or_remove(session_state: MutableMapping[str, Any], slot: str, slots: Sequence[str]) -> None:
    """Trash pressed: nothing recorded -> gone now; a recording -> ask first."""
    if has_recording(session_state, slot):
        session_state[f"{PENDING_PREFIX}{slot}"] = True
    else:
        remove_layer(session_state, slot, slots)


def cancel(session_state: MutableMapping[str, Any], slot: str) -> None:
    session_state.pop(f"{PENDING_PREFIX}{slot}", None)


def confirm(session_state: MutableMapping[str, Any], slot: str, slots: Sequence[str]) -> None:
    remove_layer(session_state, slot, slots)


def is_pending(session_state: Any, slot: str) -> bool:
    return bool(session_state.get(f"{PENDING_PREFIX}{slot}")) and has_recording(session_state, slot)


def trash_button(container: Any, session_state: MutableMapping[str, Any], slot: str, name: str,
                 slots: Sequence[str]) -> None:
    """The visible trash can (call inside the row's column)."""
    container.button("\U0001F5D1\uFE0F", key=f"mt_trash_{slot}", use_container_width=True,
                     help=f"Remove {name} from this project", on_click=ask_or_remove,
                     args=(session_state, slot, slots))


def confirm_block(st_module: Any, session_state: MutableMapping[str, Any], slot: str, name: str,
                  slots: Sequence[str]) -> None:
    """Under the row, only while a removal waits for a yes."""
    if not is_pending(session_state, slot):
        return
    st_module.warning(f"Remove {name} and its recording from this project? "
                      "Other saved projects and recordings are not touched. "
                      "Your saved copy of this project changes only when you press Save.")
    yes, no = st_module.columns(2)
    yes.button(f"\U0001F5D1\uFE0F Yes, remove {name}", key=f"mt_trash_yes_{slot}", type="primary",
               use_container_width=True, on_click=confirm, args=(session_state, slot, slots))
    no.button("Keep it", key=f"mt_trash_no_{slot}", use_container_width=True, on_click=cancel,
              args=(session_state, slot))
