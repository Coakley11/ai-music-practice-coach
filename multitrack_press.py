"""A press on a Multitrack button is never lost while the page is still updating.

Streamlit tells the page about a button press in ONE run only. Multitrack's recorder and mixer also talk to the
page on their own (the recorder reports when the backing track has finished loading; the mixer sends a moved
slider a moment later), and each of those messages cancels the run in progress and starts another - in which the
button no longer looks pressed. With long recordings the run takes several seconds, so "Send to AI Coaching",
"Save project" and the others could be pressed and do nothing at all (found 2026-12-17).

So the press is written down by the button's click callback, which runs before anything else in that run, and it
stays written down until its work is finished (``done``). A run that was cancelled half way is simply followed by
one that still finds the press. Each press is carried out once, only on the Multitrack page, only for the song it
was made on, and never long after it was made.

Nothing here is saved with a project or sent anywhere.
"""

from __future__ import annotations

import time
from typing import Any

__all__ = ["PRESSES_KEY", "button", "done", "pending", "press"]

PRESSES_KEY = "_mt_presses"
#: A press older than this is forgotten: acting on it would be a surprise.
MAX_AGE_SECONDS = 120.0
#: How many runs may take it up. One is normal, two or three when the page was interrupted.
MAX_RUNS = 6


def _song(ss: Any) -> str:
    try:
        return str(ss.get("active_catalog_pick_key") or "")
    except Exception:
        return ""


def _presses(ss: Any) -> dict[str, Any]:
    try:
        stored = ss.get(PRESSES_KEY)
    except Exception:
        return {}
    return dict(stored) if isinstance(stored, dict) else {}


def _store(ss: Any, presses: dict[str, Any]) -> None:
    try:
        if presses:
            ss[PRESSES_KEY] = presses
        else:
            ss.pop(PRESSES_KEY, None)
    except Exception:
        pass


def press(ss: Any, name: str, note: str = "", st: Any = None, *, now: float | None = None) -> None:
    """The button's click callback: write the press down and say at once that it was noticed."""
    presses = _presses(ss)
    presses[str(name)] = {"at": time.time() if now is None else float(now), "song": _song(ss), "runs": 0}
    _store(ss, presses)
    if note and st is not None:
        try:
            st.toast(note)
        except Exception:
            pass


def pending(ss: Any, name: str, *, now: float | None = None) -> bool:
    """True while this press still has work to do. Counts the run that takes it up."""
    presses = _presses(ss)
    record = presses.get(str(name))
    if not isinstance(record, dict):
        return False
    page = ""
    try:
        page = str(ss.get("studio_page") or "").strip().lower()
        age = (time.time() if now is None else float(now)) - float(record.get("at") or 0.0)
    except Exception:
        age = MAX_AGE_SECONDS + 1
    runs = int(record.get("runs") or 0) + 1
    if not 0 <= age <= MAX_AGE_SECONDS or runs > MAX_RUNS or record.get("song") != _song(ss) or page not in ("", "multitrack"):
        presses.pop(str(name), None)
        _store(ss, presses)
        return False
    presses[str(name)] = {**record, "runs": runs}
    _store(ss, presses)
    return True


def done(ss: Any, name: str) -> None:
    """The work of this press is finished (or cannot be done): it must not be taken up again."""
    presses = _presses(ss)
    if str(name) in presses:
        presses.pop(str(name), None)
        _store(ss, presses)


def button(container: Any, label: str, *, ss: Any, key: str, note: str = "", st: Any = None, **kwargs: Any) -> bool:
    """``container.button`` whose press survives an interrupted run. The caller MUST call ``done(ss, key)`` as soon
    as the work is finished, before drawing anything else."""
    clicked = container.button(label, key=key, on_click=press, args=(ss, key, note, st or container), **kwargs)
    if kwargs.get("disabled"):
        done(ss, key)                     # it can no longer be done; the page says why next to the button
        return False
    return pending(ss, key) or bool(clicked)
