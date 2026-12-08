"""MT-2: where one Multitrack layer is placed, decided once for playback, overdub monitors and export.

The recorder measures where bar 1 beat 1 lands inside a take (``music_offset_sec``: the scheduled
musical zero plus output and input latency, from the capture's own frame counter). Before MT-2 that
measurement was stored and shown in a caption, and nothing placed the take with it: transport, overdub
monitors and the exported mix all used the manual Align slider alone, so a take recorded after a
two-bar count-in played its count-in as music unless the musician dragged Align to undo it by hand.

**Timing versions.** Only a take recorded after this change is placed by its measurement automatically.

* ``timing_version`` 2 with ``placement == "measured"`` - the take is a synchronized shared-clock
  recording made under MT-2. Its placement is ``Align - music_offset_sec``: the measured pre-roll is
  skipped and Align is a fine adjustment on top (0 = exactly as measured).
* anything else - an upload, a compatibility-recorder take, an unsynchronized take, or ANY take
  recorded before MT-2 - keeps the Align-only placement it always had. An older take's Align may
  already compensate the pre-roll by hand; applying the measurement as well would move it twice.

An older take that was measured can be switched to measured placement, but only by the musician
(``choose_measured_placement``), and the choice is kept with the take - in the session, in the draft,
and in the saved project - so it is offered once. Switching never discards the old Align value: it is
kept as ``align_before_choice`` and ``restore_manual_align`` puts it back.

Pure Python over plain mappings (no Streamlit), so it is unit-testable on its own.
"""

from __future__ import annotations

from typing import Any, Mapping, MutableMapping

from multitrack_align_contract import LayerSchedule, resolve, transport_payload

TIMING_VERSION = 2
PLACEMENT_MEASURED = "measured"
PLACEMENT_ALIGN_ONLY = "align_only"

#: Fields MT-2 adds to a take's timing record. ``normalize_timing`` keeps the recorder's fields; these
#: are the placement decision that travels with them.
PLACEMENT_FIELDS = ("timing_version", "placement", "placement_choice", "align_before_choice")

_CHOICE_MEASURED = "measured"
_CHOICE_KEEP_ALIGN = "keep_align"


def _f(value: Any) -> float | None:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return None
    if out != out or out in (float("inf"), float("-inf")):
        return None
    return out


def _timing(timing: Mapping[str, Any] | None) -> Mapping[str, Any]:
    return timing if isinstance(timing, Mapping) else {}


def measured_offset_sec(timing: Mapping[str, Any] | None) -> float | None:
    """Where bar 1 beat 1 sits inside the take, when it was really measured; else None."""
    data = _timing(timing)
    if not data:
        return None
    try:
        from multitrack_live_recorder import sync_state

        if not sync_state(data)["synchronized"]:
            return None
    except ImportError:
        return None
    offset = _f(data.get("music_offset_sec"))
    if offset is None or offset < 0:
        return None
    return offset


def is_legacy_timing(timing: Mapping[str, Any] | None) -> bool:
    """A take recorded before MT-2 (no timing version), whatever was measured for it."""
    data = _timing(timing)
    return int(_f(data.get("timing_version")) or 0) < TIMING_VERSION


def placement_mode(timing: Mapping[str, Any] | None) -> str:
    """``measured`` only when the take says so AND its measurement is valid; otherwise Align-only."""
    data = _timing(timing)
    if str(data.get("placement") or "") == PLACEMENT_MEASURED and measured_offset_sec(data) is not None:
        return PLACEMENT_MEASURED
    return PLACEMENT_ALIGN_ONLY


def placement_delay(align: Any, timing: Mapping[str, Any] | None) -> float:
    """The one offset every surface applies, in the Align contract's terms (seconds from bar 1)."""
    a = _f(align)
    a = 0.0 if a is None else a
    if placement_mode(timing) == PLACEMENT_MEASURED:
        return a - float(measured_offset_sec(timing) or 0.0)
    return a


def schedule(align: Any, timing: Mapping[str, Any] | None) -> LayerSchedule:
    return resolve(placement_delay(align, timing))


def stamp_new_take_timing(timing: MutableMapping[str, Any]) -> MutableMapping[str, Any]:
    """Mark a take recorded now: measured placement when it is synchronized, Align-only otherwise."""
    timing["timing_version"] = TIMING_VERSION
    timing["placement"] = (
        PLACEMENT_MEASURED if measured_offset_sec(timing) is not None else PLACEMENT_ALIGN_ONLY
    )
    return timing


def needs_placement_choice(timing: Mapping[str, Any] | None) -> bool:
    """An older take that WAS measured, and whose owner has not yet said how to place it."""
    data = _timing(timing)
    if not data or not is_legacy_timing(data):
        return False
    if str(data.get("placement_choice") or ""):
        return False
    return measured_offset_sec(data) is not None


# ------------------------------------------------------------------------------- session helpers
def _store(session_state: MutableMapping[str, Any]) -> dict[str, Any] | None:
    try:
        from multitrack_live_recorder import TAKE_TIMING_KEY
    except ImportError:
        TAKE_TIMING_KEY = "mt_take_timing"  # type: ignore[misc]
    store = session_state.get(TAKE_TIMING_KEY)
    return store if isinstance(store, dict) else None


def slot_timing(session_state: Mapping[str, Any], slot: str) -> dict[str, Any]:
    try:
        from multitrack_live_recorder import take_timing

        return take_timing(session_state, slot)
    except ImportError:
        return {}


def slot_align(session_state: Mapping[str, Any], slot: str) -> float:
    """The Align value the musician set for this layer (the canonical control, then the widget)."""
    try:
        from multitrack_mixer_state import resolve_slot_control

        return float(_f(resolve_slot_control(session_state, slot).get("delay")) or 0.0)  # type: ignore[arg-type]
    except Exception:
        return float(_f(session_state.get(f"mt_delay_{slot}")) or 0.0)


def slot_placement_delay(session_state: Mapping[str, Any], slot: str, align: Any = None) -> float:
    a = slot_align(session_state, slot) if align is None else align
    return placement_delay(a, slot_timing(session_state, slot))


def slot_transport_payload(session_state: Mapping[str, Any], slot: str, align: Any = None) -> dict[str, float]:
    return transport_payload(slot_placement_delay(session_state, slot, align))


def _set_align(session_state: MutableMapping[str, Any], slot: str, value: float) -> None:
    """Write Align to the canonical control and the widget key. Call before the slider renders
    (a button ``on_click`` callback or a pending load), never after it in the same run."""
    session_state[f"mt_delay_{slot}"] = float(value)
    try:
        from multitrack_mixer_state import resolve_slot_control

        ctrl = resolve_slot_control(session_state, slot)  # type: ignore[arg-type]
        ctrl["delay"] = float(value)
        controls = session_state.get("mt_track_controls")
        if isinstance(controls, dict):
            controls[slot] = ctrl
    except Exception:
        pass


def align_for_new_take(
    session_state: MutableMapping[str, Any],
    slot: str,
    *,
    previous_timing: Mapping[str, Any] | None,
    new_timing: Mapping[str, Any] | None,
) -> dict[str, Any]:
    """When a measured take replaces one that was placed by Align alone, start its Align at 0.

    The old value was set for the OLD take, very likely to undo its pre-roll by hand; carried over it
    would shift the new, already-measured take a second time. A fine adjustment made on a measured
    take is kept for the next measured take in that slot. Returns what happened, for a notice.
    """
    if placement_mode(new_timing) != PLACEMENT_MEASURED:
        return {"reset": False}
    if placement_mode(previous_timing) == PLACEMENT_MEASURED:
        return {"reset": False}
    before = slot_align(session_state, slot)
    if abs(before) < 1e-9:
        return {"reset": False}
    _set_align(session_state, slot, 0.0)
    return {"reset": True, "previous_align": before}


def choose_measured_placement(session_state: MutableMapping[str, Any], slot: str) -> bool:
    """The musician chose measured timing for an older take. Align becomes a fine adjustment at 0;
    the old value is kept so it can be put back."""
    store = _store(session_state)
    timing = store.get(slot) if store else None
    if not isinstance(timing, dict) or measured_offset_sec(timing) is None:
        return False
    timing["align_before_choice"] = slot_align(session_state, slot)
    timing["placement"] = PLACEMENT_MEASURED
    timing["placement_choice"] = _CHOICE_MEASURED
    _set_align(session_state, slot, 0.0)
    return True


def keep_manual_align(session_state: MutableMapping[str, Any], slot: str) -> bool:
    """The musician chose to keep this older take's manual Align. Nothing moves; asked only once."""
    store = _store(session_state)
    timing = store.get(slot) if store else None
    if not isinstance(timing, dict):
        return False
    timing["placement"] = PLACEMENT_ALIGN_ONLY
    timing["placement_choice"] = _CHOICE_KEEP_ALIGN
    return True


def restore_manual_align(session_state: MutableMapping[str, Any], slot: str) -> bool:
    """Undo ``choose_measured_placement``: Align-only placement with the musician's old Align value."""
    store = _store(session_state)
    timing = store.get(slot) if store else None
    if not isinstance(timing, dict) or "align_before_choice" not in timing:
        return False
    before = float(_f(timing.get("align_before_choice")) or 0.0)
    timing["placement"] = PLACEMENT_ALIGN_ONLY
    timing["placement_choice"] = _CHOICE_KEEP_ALIGN
    _set_align(session_state, slot, before)
    return True


def can_restore_manual_align(timing: Mapping[str, Any] | None) -> bool:
    data = _timing(timing)
    return (
        str(data.get("placement_choice") or "") == _CHOICE_MEASURED
        and "align_before_choice" in data
        and is_legacy_timing(data)
    )


def placement_caption(align: Any, timing: Mapping[str, Any] | None) -> str:
    """One sentence on where this layer lands, from the same numbers playback and export use."""
    offset = measured_offset_sec(timing)
    sched = schedule(align, timing)
    a = _f(align) or 0.0
    if placement_mode(timing) == PLACEMENT_MEASURED and offset is not None:
        # 12-05 wording: no "measured timing" / "latency" / "Align" (the control is Fine-tune timing now).
        base = f"Lined up automatically: the first {offset:.3f}s of this take (the count-in) is skipped, so bar 1 lines up."
        if abs(a) >= 1e-9:
            base += f" Fine-tune timing adds {a:+.2f}s on top."
        return base + " Your recording itself is unchanged."
    try:
        from multitrack_align_contract import describe

        return describe(sched.delay)
    except ImportError:
        return ""


__all__ = [
    "PLACEMENT_ALIGN_ONLY",
    "PLACEMENT_FIELDS",
    "PLACEMENT_MEASURED",
    "TIMING_VERSION",
    "align_for_new_take",
    "can_restore_manual_align",
    "choose_measured_placement",
    "is_legacy_timing",
    "keep_manual_align",
    "measured_offset_sec",
    "needs_placement_choice",
    "placement_caption",
    "placement_delay",
    "placement_mode",
    "restore_manual_align",
    "schedule",
    "slot_align",
    "slot_placement_delay",
    "slot_timing",
    "slot_transport_payload",
    "stamp_new_take_timing",
]
