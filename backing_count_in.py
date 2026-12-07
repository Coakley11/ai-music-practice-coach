"""M3: a two-bar count-in before a fresh Backing start.

The card's Play (and a Resume that restarts a changed selection) arms it in the browser; the first Backing
player that starts from the top is held at 0:00 until it can play, then two bars of clicks at the selected tempo
and meter sound and the take starts on what would be the next downbeat. Resume never arms it, so a paused take
just continues. Key Cycling (its own dual-buffer start) and Karaoke (its own countdown) are left alone.

The clicks are Web Audio in the page; the take is not changed, so its follow timeline, the highlight and every
cached take stay exactly as they are (the player sits at 0:00 = bar 1 during the count-in).
"""

from __future__ import annotations

from typing import Any

COUNT_IN_BARS = 2  # the default
# User 2026-12-07: Off / One bar / Two bars (default two).
COUNT_IN_CHOICES: tuple[int, ...] = (0, 1, 2)
COUNT_IN_LABELS = {0: "Off", 1: "1 bar", 2: "2 bars"}
# The choice (plain session keys, never a widget key: Streamlit drops / resets an unrendered widget's value)
# and the Advanced-settings control that edits it. ``backing_count_in_on`` is the earlier On / Off choice: an
# Off made there still reads as Off.
COUNT_IN_SETTING_KEY = "backing_count_in_on"
COUNT_IN_BARS_KEY = "backing_count_in_bars"
COUNT_IN_WIDGET_KEY = "backing_count_in_widget"


def count_in_bars(session: Any) -> int:
    """Bars of count-in before a fresh Play: 0 (Off), 1 or 2 (the default)."""
    try:
        s = session or {}
        raw = s.get(COUNT_IN_BARS_KEY)
        if raw is None:
            return COUNT_IN_BARS if bool(s.get(COUNT_IN_SETTING_KEY, True)) else 0
        n = int(raw)
        return n if n in COUNT_IN_CHOICES else COUNT_IN_BARS
    except Exception:
        return COUNT_IN_BARS


def set_count_in_bars(session: Any, bars: Any) -> None:
    """Record the choice where no widget cleanup can reach it (both keys, so older readers agree)."""
    try:
        n = int(bars)
    except Exception:
        n = COUNT_IN_BARS
    if n not in COUNT_IN_CHOICES:
        n = COUNT_IN_BARS
    session[COUNT_IN_BARS_KEY] = n
    session[COUNT_IN_SETTING_KEY] = n > 0


def count_in_label(session: Any) -> str:
    return COUNT_IN_LABELS.get(count_in_bars(session), COUNT_IN_LABELS[COUNT_IN_BARS])


def count_in_enabled(session: Any) -> bool:
    """On unless the person chose Off (Advanced playback settings)."""
    return count_in_bars(session) > 0


def set_count_in_enabled(session: Any, on: bool) -> None:
    """Earlier On / Off choice: On = the default two bars."""
    set_count_in_bars(session, COUNT_IN_BARS if on else 0)


def count_in_spec(*, bpm: Any, time_signature: Any, bars: int = COUNT_IN_BARS) -> dict[str, Any] | None:
    """What the browser needs to count in: pulses per bar, pulse length, compound grouping.

    4/4 = 4 quarter clicks a bar; 3/4 = 3; 6/8 = 6 eighth clicks a bar with the dotted-quarter pulses (1 and 4)
    marked, the bar's first click accented in every meter. Same grid as songs.meter.meter_timing, which the
    renderer uses for the take itself.
    """
    try:
        from songs.meter import meter_timing

        b = int(round(float(bpm)))
        if b <= 0:
            return None
        t = meter_timing(b, str(time_signature or "4/4"))
    except Exception:
        return None
    return {
        "bars": int(bars),
        "pulses": int(t.pulses_per_bar),
        "pulse_sec": float(t.pulse_sec),
        "bar_sec": float(t.bar_sec),
        "compound": bool(t.compound),
        "bpm": int(b),
        "meter": str(t.time_signature),
    }


def backing_count_in_for_card(session: Any, *, karaoke: bool, cycle_active: bool) -> dict[str, Any] | None:
    """The count-in the card arms on Play, or None (off, Karaoke, Key Cycling, no tempo)."""
    bars = count_in_bars(session)
    if karaoke or cycle_active or bars <= 0:
        return None
    s = session or {}
    return count_in_spec(bpm=s.get("backing_track_bpm") or s.get("bpm"),
                         time_signature=s.get("backing_time_signature") or "4/4", bars=bars)
