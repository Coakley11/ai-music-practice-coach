"""Backing widget writes never push an OLDER value back into the musician's browser (user, 2026-12-03).

User report (Dev, phone and desktop, one device at a time): "Every time I tried to increase the BPM, it would
eventually change back" -- Custom songs and jams reverted to an earlier tempo / Feel. Reproduced locally in one
browser session (fake-cloud harness): the tempo was stepped to 137, and ~48 s later, on the next interaction, the
slider's OWN on_change reported 131, an older intermediate value; Backing saved it as the musician's edit.

Cause (Streamlit 1.61, ``SessionState._get_widget_value_changed`` -> ``is_new_state_value``): when app code ASSIGNS
a widget's key in a run before the widget is drawn -- even to the value it already holds -- Streamlit marks that
run's widget message ``set_value`` and the browser is forced to the value the key had at the START of that run.
Backing re-assigns its controls on almost every rerun (play-session projection writes every tempo key whose value
equals the current BPM; restore / seed paths re-write Feel, loops, scope, meter). A Backing rerun takes 2-5 s (more
on a phone): a change the musician made while it ran was undone when its message landed, the browser then held the
older value and sent it as a change on the next interaction -> recorded as ``backing_edit`` -> saved -> restored on
the next device.

Rule: an assignment to a Backing widget key that would not change its value is skipped. A real change is still
written (restores, source switches and resets still reach the screen). One choke point instead of ~130 call sites,
so a new writer cannot reintroduce the snap-back. Only the live Streamlit session proxy is affected; plain dicts
(tests, helpers) behave as before.
"""
from __future__ import annotations

from typing import Any

# The Backing controls bound to session keys (app: Quick BPM slider, Feel, Loops, Scope, meter).
GUARDED_KEYS = frozenset({
    "backing_groove_style",
    "backing_track_loops",
    "backing_track_scope",
    "backing_time_signature",
    "backing_time_signature_override",
})
GUARDED_PREFIXES = ("backing_track_bpm::", "backing_groove_style::")

_STATS_KEY = "_backing_widget_noop_writes_skipped"


def is_guarded_key(key: Any) -> bool:
    k = str(key)
    return k in GUARDED_KEYS or k.startswith(GUARDED_PREFIXES)


def _same(current: Any, value: Any) -> bool:
    try:
        return type(current) is type(value) and current == value
    except Exception:  # noqa: BLE001 - incomparable values are never "the same"
        return False


def install() -> bool:
    """Wrap ``SessionStateProxy.__setitem__`` once. Returns True when the guard is (now) active."""
    try:
        from streamlit.runtime.state.session_state_proxy import SessionStateProxy
    except Exception:  # noqa: BLE001 - no Streamlit: nothing to guard
        return False
    if getattr(SessionStateProxy, "_backing_noop_write_guard", False):
        return True
    original = SessionStateProxy.__setitem__

    def __setitem__(self, key, value):  # noqa: N807
        if is_guarded_key(key):
            try:
                if key in self and _same(self[key], value):
                    try:
                        stats = self[_STATS_KEY] if _STATS_KEY in self else 0
                        original(self, _STATS_KEY, int(stats or 0) + 1)
                    except Exception:  # noqa: BLE001
                        pass
                    return None
            except Exception:  # noqa: BLE001 - when in doubt, behave as before
                pass
        return original(self, key, value)

    __setitem__.__doc__ = original.__doc__
    __setitem__._backing_original = original  # type: ignore[attr-defined]
    SessionStateProxy.__setitem__ = __setitem__
    SessionStateProxy._backing_noop_write_guard = True
    return True


def uninstall() -> None:
    """Tests only: restore Streamlit's own ``__setitem__``."""
    try:
        from streamlit.runtime.state.session_state_proxy import SessionStateProxy
    except Exception:  # noqa: BLE001
        return
    original = getattr(SessionStateProxy.__setitem__, "_backing_original", None)
    if original is not None:
        SessionStateProxy.__setitem__ = original
    SessionStateProxy._backing_noop_write_guard = False


__all__ = ["GUARDED_KEYS", "GUARDED_PREFIXES", "install", "is_guarded_key", "uninstall"]
