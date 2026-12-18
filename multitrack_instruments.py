"""Multitrack "Record Your Instruments" (2026-12-03 redesign): the musician adds instruments, not slots.

Storage keeps the six slots it always had (``MULTITRACK_SLOTS``: a saved project's tracks are keyed by slot), so
older projects open unchanged. The page shows only the instruments the musician has added, each with the name
and instrument they chose; the same instrument can be added more than once ("Alto Sax 1", "Alto Sax 2"). Six
recorded instruments at most (the backing does not count).

A layer's name (``mt_name_<slot>``), instrument (``mt_layer_instrument_<slot>``) and Align (``mt_delay_<slot>``)
are plain session values, not widget state: only the instrument being recorded shows its editors, and Streamlit
drops the state of a widget it did not draw - which would have reset every other instrument's name, chords and
timing. The editors use their own widget keys and copy into these values (``edit_key`` / ``sync_editor``).
"""

from __future__ import annotations

import re
from typing import Any, Iterable, MutableMapping, Sequence

ADDED_KEY = "mt_added_slots"
ACTIVE_KEY = "mt_active_slot"
NAME_PREFIX = "mt_name_"
INSTRUMENT_PREFIX = "mt_layer_instrument_"
DELAY_PREFIX = "mt_delay_"

#: The short name a new layer gets for each chartable instrument.
SHORT_NAMES: dict[str, str] = {
    "Piano": "Piano",
    "Guitar": "Guitar",
    "Bass": "Bass",
    "Voice": "Voice",
    "Flute": "Flute",
    "Violin": "Violin",
    "Drums": "Drums",
    "Alto saxophone (Eb)": "Alto Sax",
    "Tenor saxophone (Bb)": "Tenor Sax",
    "Soprano saxophone (Bb)": "Soprano Sax",
    "Baritone saxophone (Eb)": "Baritone Sax",
    "Bb Trumpet": "Trumpet",
    "Bb Clarinet": "Clarinet",
}

#: Which storage slot an instrument prefers (so icons and older code paths stay sensible); any free slot will do.
_PREFERRED_SLOT: dict[str, str] = {
    "Guitar": "Guitar",
    "Bass": "Bass",
    "Piano": "Piano / Keys",
    "Voice": "Vocals",
    "Alto saxophone (Eb)": "Sax / winds",
    "Tenor saxophone (Bb)": "Sax / winds",
    "Soprano saxophone (Bb)": "Sax / winds",
    "Baritone saxophone (Eb)": "Sax / winds",
    "Bb Trumpet": "Sax / winds",
    "Bb Clarinet": "Sax / winds",
    "Flute": "Sax / winds",
}


def short_name(instrument: str) -> str:
    return SHORT_NAMES.get(str(instrument or ""), str(instrument or "Instrument").split(" (")[0])


def _has_audio(session_state: Any, slot: str) -> bool:
    tracks = session_state.get("mt_tracks")
    return bool(isinstance(tracks, dict) and tracks.get(slot))


def added_slots(session_state: MutableMapping[str, Any], slots: Sequence[str]) -> list[str]:
    """The instruments on the page, in the order they were added. A slot holding audio always counts."""
    raw = session_state.get(ADDED_KEY)
    order = [s for s in (raw if isinstance(raw, list) else []) if s in slots]
    for s in slots:
        if s not in order and _has_audio(session_state, s):
            order.append(s)
    if order != raw:
        session_state[ADDED_KEY] = list(order)
    return order


def free_slots(session_state: MutableMapping[str, Any], slots: Sequence[str]) -> list[str]:
    taken = set(added_slots(session_state, slots))
    return [s for s in slots if s not in taken]


def numbered_names(names: Iterable[str], base: str) -> tuple[str, dict[int, str]]:
    """The name for one more ``base`` among ``names``, and renames {index: new} that keep the numbering clear.

    The first one is plain ("Alto Sax"); adding a second numbers both ("Alto Sax 1", "Alto Sax 2").
    Names the musician typed are never touched.
    """
    names = list(names)
    pat = re.compile(rf"^{re.escape(base)}(?: (\d+))?$")
    same = [(i, pat.match(n)) for i, n in enumerate(names)]
    same = [(i, m) for i, m in same if m]
    if not same:
        return base, {}
    renames = {i: f"{base} 1" for i, m in same if m.group(1) is None}
    used = {int(m.group(1)) for _i, m in same if m.group(1)} | ({1} if renames else set())
    n = 2
    while n in used:
        n += 1
    return f"{base} {n}", renames


def add_instrument(session_state: MutableMapping[str, Any], instrument: str, slots: Sequence[str]) -> str | None:
    """Add one instrument; returns its slot, or None when all six are in use."""
    free = free_slots(session_state, slots)
    if not free:
        return None
    preferred = _PREFERRED_SLOT.get(instrument)
    slot = preferred if preferred in free else free[0]
    order = added_slots(session_state, slots)
    base = short_name(instrument)
    new_name, renames = numbered_names([str(session_state.get(f"{NAME_PREFIX}{s}") or s) for s in order], base)
    for i, renamed in renames.items():
        session_state[f"{NAME_PREFIX}{order[i]}"] = renamed
    session_state[f"{NAME_PREFIX}{slot}"] = new_name
    session_state[f"{INSTRUMENT_PREFIX}{slot}"] = instrument
    session_state[ADDED_KEY] = order + [slot]
    session_state[ACTIVE_KEY] = slot
    session_state.pop("_mt_emptied_by_user", None)
    return slot


def remove_instrument(session_state: MutableMapping[str, Any], slot: str) -> None:
    """Take an instrument off the page (its audio is removed separately, by the take-removal lifecycle)."""
    order = [s for s in (session_state.get(ADDED_KEY) or []) if s != slot]
    session_state[ADDED_KEY] = order
    for prefix in (NAME_PREFIX, INSTRUMENT_PREFIX, DELAY_PREFIX, "mt_vol_", "mt_mute_", "mt_solo_"):
        session_state.pop(f"{prefix}{slot}", None)
    controls = session_state.get("mt_track_controls")
    if isinstance(controls, dict):
        controls.pop(slot, None)   # or the old name would be seeded back from it
    if session_state.get(ACTIVE_KEY) == slot:
        session_state[ACTIVE_KEY] = order[-1] if order else ""


def active_slot(session_state: MutableMapping[str, Any], slots: Sequence[str]) -> str:
    """The instrument whose recorder is open: the musician's choice, else the first one still to record."""
    order = added_slots(session_state, slots)
    chosen = str(session_state.get(ACTIVE_KEY) or "")
    if chosen in order:
        return chosen
    pick = next((s for s in order if not _has_audio(session_state, s)), order[-1] if order else "")
    session_state[ACTIVE_KEY] = pick
    return pick


def ensure_first_instrument(session_state: MutableMapping[str, Any], slots: Sequence[str], practice_instrument: str) -> None:
    """A new project starts with the musician's own instrument ready to record."""
    if added_slots(session_state, slots):
        return
    try:
        from multitrack_remove_ui import emptied_by_user

        if emptied_by_user(session_state):
            return   # the musician removed them all on purpose; never put one back
    except ImportError:
        pass
    add_instrument(session_state, instrument_for_practice(practice_instrument, session_state), slots)


def instrument_for_practice(practice_instrument: str, session_state: Any = None) -> str:
    text = str(practice_instrument or "").lower()
    if "sax" in text:
        try:
            from instrument_transposition import SELECTED_TRANSPOSING_INSTRUMENT_KEY

            picked = str((session_state or {}).get(SELECTED_TRANSPOSING_INSTRUMENT_KEY) or "").lower()
        except Exception:
            picked = ""
        for name in ("tenor", "soprano", "baritone"):
            if name in picked or name in text:
                return f"{name.capitalize()} saxophone ({'Eb' if name == 'baritone' else 'Bb'})"
        return "Alto saxophone (Eb)"
    for needle, inst in (("trumpet", "Bb Trumpet"), ("clarinet", "Bb Clarinet"), ("bass", "Bass"), ("guitar", "Guitar"),
                         ("piano", "Piano"), ("key", "Piano"), ("voice", "Voice"), ("vocal", "Voice"), ("sing", "Voice"),
                         ("flute", "Flute"), ("violin", "Violin"), ("drum", "Drums")):
        if needle in text:
            return inst
    return "Guitar"


# --------------------------------------------------------------------------- editors that never lose a value
def edit_key(prefix: str, slot: str) -> str:
    return f"_edit_{prefix}{slot}"


def sync_editor(session_state: MutableMapping[str, Any], prefix: str, slot: str, default: Any) -> str:
    """Put the saved value into its editor before the editor is drawn; returns the editor's key."""
    key = edit_key(prefix, slot)
    session_state[key] = session_state.get(f"{prefix}{slot}", default)
    return key


def commit_editor(session_state: MutableMapping[str, Any], prefix: str, slot: str) -> None:
    """on_change: the editor's value becomes the saved value."""
    session_state[f"{prefix}{slot}"] = session_state.get(edit_key(prefix, slot))


def set_active(session_state: MutableMapping[str, Any], slot: str) -> None:
    """on_click: open this instrument's recorder."""
    session_state[ACTIVE_KEY] = slot


def _icon(verb: str, text: str) -> str:
    """The app's shared button icons (music_feature_icons.action_label)."""
    try:
        from music_feature_icons import action_label

        return action_label(verb, text)
    except Exception:
        return text


def confirm_remove(container: Any, session_state: MutableMapping[str, Any], slot: str, name: str) -> bool:
    """A two-step "Remove this instrument": the first press asks, the second removes. True on the second."""
    pending_key = f"_mt_remove_pending_{slot}"
    if not session_state.get(pending_key):
        container.button(_icon("delete", f"Remove {name}"), key=f"mt_remove_ask_{slot}",
                         on_click=session_state.__setitem__, args=(pending_key, True))
        return False
    container.warning(f"Remove {name} and its recording from this project?")
    yes, no = container.columns(2)
    no.button("Keep it", key=f"mt_remove_cancel_{slot}", use_container_width=True,
              on_click=session_state.__setitem__, args=(pending_key, False))
    if yes.button(_icon("delete", f"Yes, remove {name}"), key=f"mt_remove_yes_{slot}", type="primary",
                  use_container_width=True):
        session_state.pop(pending_key, None)
        return True
    return False


def plain_timing_note(timing: Any) -> tuple[str, str]:
    """(level, text) about whether this take lines up with the backing, in a musician's words.

    ``multitrack_live_recorder.timing_caption`` is shared with Composition and stays as it is; the
    measured numbers it gives go to Technical details. ``level`` is "ok", "warn" or "" (say nothing:
    a project saved before timing was measured).
    """
    if not timing:
        return ("", "")
    try:
        from multitrack_live_recorder import SOURCE_BASIC_RECORDER, SOURCE_UPLOAD, sync_state

        verdict = sync_state(timing)
    except Exception:
        return ("", "")
    if verdict.get("synchronized"):
        return ("ok", "Lined up with the backing automatically.")
    source = verdict.get("source")
    if source == SOURCE_UPLOAD:
        return ("warn", "This is a recording file, so it isn't lined up automatically. If it sounds early "
                        "or late, use **Fine-tune timing** in More options.")
    if source == SOURCE_BASIC_RECORDER:
        return ("warn", "This take was made with the simple recorder (no count-in), so it isn't lined up "
                        "automatically. Use **Fine-tune timing** in More options, or record it again.")
    return ("warn", "We couldn't line this take up automatically. Record it again, or use "
                    "**Fine-tune timing** in More options.")


MAX_INSTRUMENTS = 6

__all__ = [
    "ACTIVE_KEY",
    "ADDED_KEY",
    "MAX_INSTRUMENTS",
    "active_slot",
    "add_instrument",
    "added_slots",
    "commit_editor",
    "edit_key",
    "ensure_first_instrument",
    "free_slots",
    "instrument_for_practice",
    "numbered_names",
    "plain_timing_note",
    "remove_instrument",
    "short_name",
    "sync_editor",
]
