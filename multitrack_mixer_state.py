"""Canonical per-slot multitrack mixer state shared by Step 2 and Step 3."""

from __future__ import annotations

import copy
from typing import Any

from multitrack_slots import MULTITRACK_SLOTS

DEFAULT_SLOT_CONTROL: dict[str, Any] = {
    "volume": 1.0,
    "mute": False,
    "solo": False,
    "delay": 0.0,
}

CONTROLS_KEY = "mt_track_controls"


def _controls_map(session_state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    raw = session_state.get(CONTROLS_KEY)
    if not isinstance(raw, dict):
        raw = {}
        session_state[CONTROLS_KEY] = raw
    return raw


def slot_has_audio(session_state: dict[str, Any], slot: str) -> bool:
    mt = session_state.get("mt_tracks")
    if not isinstance(mt, dict):
        return False
    audio = mt.get(slot)
    return bool(audio) and isinstance(audio, (bytes, bytearray))


def slots_with_audio(session_state: dict[str, Any]) -> list[str]:
    return [slot for slot in MULTITRACK_SLOTS if slot_has_audio(session_state, slot)]


def _normalize_control(raw: dict[str, Any] | None) -> dict[str, Any]:
    src = raw if isinstance(raw, dict) else {}
    out = {
        "volume": float(src.get("volume", 1.0)),
        "delay": float(src.get("delay", 0.0)),
        "mute": bool(src.get("mute", False)),
        "solo": bool(src.get("solo", False)),
    }
    # The layer's name is saved layer data, so it must survive normalization and merging - dropping it
    # here is what let a renamed layer come back as its bare slot label.
    name = str(src.get("layer_name") or "").strip()
    if name:
        out["layer_name"] = name[:120]
    return out


def resolve_slot_control(
    session_state: dict[str, Any],
    slot: str,
    *,
    layer_name: str | None = None,
) -> dict[str, Any]:
    """Return canonical mixer control for a slot, migrating legacy layer-name keys."""
    controls = _controls_map(session_state)
    if isinstance(controls.get(slot), dict):
        return _normalize_control(controls[slot])
    name = str(layer_name or session_state.get(f"mt_name_{slot}") or slot).strip()
    if name and isinstance(controls.get(name), dict):
        normalized = _normalize_control(controls[name])
        controls[slot] = normalized
        return normalized
    normalized = _normalize_control(DEFAULT_SLOT_CONTROL)
    controls[slot] = normalized
    return normalized


def _seed_widget_key(session_state: dict[str, Any], key: str, value: Any) -> None:
    if key not in session_state:
        session_state[key] = value


def prepare_multitrack_mixer_widgets(
    session_state: dict[str, Any],
    *,
    slots: list[str] | None = None,
    force: bool = False,
) -> None:
    """Seed widget keys from canonical slot controls before widgets render."""
    target_slots = slots if slots is not None else list(MULTITRACK_SLOTS)
    for slot in target_slots:
        has_audio = slot_has_audio(session_state, slot)
        ctrl = resolve_slot_control(session_state, slot)
        # The layer NAME is saved layer data, not just a widget value: a layer renamed on one device
        # must come back named on the next one, and a slot labelled before anything was recorded into
        # it keeps that label. Seeded for every slot; the mixer values still follow the recording.
        _saved_name = str(ctrl.get("layer_name") or "").strip()
        if _saved_name and (force or f"mt_name_{slot}" not in session_state):
            session_state[f"mt_name_{slot}"] = _saved_name
        if not has_audio and not force:
            continue
        if force or f"mt_vol_{slot}" not in session_state:
            session_state[f"mt_vol_{slot}"] = float(ctrl["volume"])
        if force or f"mt_delay_{slot}" not in session_state:
            session_state[f"mt_delay_{slot}"] = float(ctrl["delay"])
        if force or f"mt_mute_{slot}" not in session_state:
            session_state[f"mt_mute_{slot}"] = bool(ctrl["mute"])
        if force or f"mt_solo_{slot}" not in session_state:
            session_state[f"mt_solo_{slot}"] = bool(ctrl["solo"])
    if force:
        session_state.pop("_mt_mixer_force_seed", None)


def sync_mixer_widgets_from_canonical(session_state: dict[str, Any], *, slots: list[str] | None = None) -> None:
    """Push canonical slot controls into widget keys (after project load)."""
    prepare_multitrack_mixer_widgets(session_state, slots=slots, force=True)


#: Step 3 transport / export settings and their defaults for a fresh workspace.
TRANSPORT_WIDGET_DEFAULTS: dict[str, Any] = {
    "mt_loop_backing": True,
    "mt_metronome_playback": False,
    "mt_use_backing_monitor": True,
    "include_backing_mix": False,
    "mt_backing_volume": 0.75,
    # 2026-12-03 mixer: the backing's own Mute and Solo (listening only; the download's With / Without
    # backing choice is include_backing_mix).
    "mt_backing_mute": False,
    "mt_backing_solo": False,
}
#: The musician's last explicit choice for each of them. A plain session value, NOT widget state.
TRANSPORT_CHOICES_KEY = "_mt_transport_choices"
#: What Free Layering forces off (and gives back when the musician leaves it).
FREE_LAYERING_FORCED = ("include_backing_mix", "mt_use_backing_monitor", "mt_loop_backing")
_FREE_LAYERING_PREV_KEY = "_mt_free_layering_prev"
#: Settings with their own first-value rule elsewhere: only an explicit choice is restored here.
_CHOICE_ONLY = frozenset({"mt_backing_volume"})


def _choices(session_state: Any) -> dict[str, Any]:
    raw = session_state.get(TRANSPORT_CHOICES_KEY)
    return dict(raw) if isinstance(raw, dict) else {}


def prepare_multitrack_transport_widgets(session_state: dict[str, Any]) -> None:
    """Seed the Step 3 settings without overwriting user/session values.

    MT-2 D7: a missing value is seeded from the musician's last explicit choice, not the default.
    Streamlit 1.61 treats a run ended by st.rerun() as complete and removes the state of every widget
    it did not reach - and the take-landing, Save Layer and Discard paths rerun from inside the layer
    loop, above Step 3. "Include backing in exported mix" then came back OFF and the next export
    silently left the backing out. A first visit (no choice yet) still gets the defaults.
    """
    choices = _choices(session_state)
    for key, default in TRANSPORT_WIDGET_DEFAULTS.items():
        if key in _CHOICE_ONLY and key not in choices:
            continue  # its first value comes from seed_multitrack_backing_volume, as before
        _seed_widget_key(session_state, key, choices.get(key, default))


def remember_transport_choices(session_state: Any, *, free_layering: bool = False) -> None:
    """After the Step 3 widgets render: keep what they now say as the musician's choice.

    In Free Layering the forced-off settings are not the musician's choice, so they are not kept.
    """
    choices = _choices(session_state)
    for key in TRANSPORT_WIDGET_DEFAULTS:
        if key not in session_state or (free_layering and key in FREE_LAYERING_FORCED):
            continue
        choices[key] = session_state.get(key)
    session_state[TRANSPORT_CHOICES_KEY] = choices


def restore_choices_after_free_layering(session_state: Any, *, free_layering: bool) -> bool:
    """Leaving Free Layering gives the forced-off settings back as the musician last chose them."""
    was = bool(session_state.get(_FREE_LAYERING_PREV_KEY))
    session_state[_FREE_LAYERING_PREV_KEY] = bool(free_layering)
    if not was or free_layering:
        return False
    choices = _choices(session_state)
    restored = False
    for key in FREE_LAYERING_FORCED:
        if key in choices:
            session_state[key] = choices[key]
            restored = True
    return restored


def gather_multitrack_transport_fields(session_state: dict[str, Any]) -> dict[str, Any]:
    return {
        "transport_loop_backing": bool(session_state.get("mt_loop_backing", True)),
        "transport_metronome": bool(session_state.get("mt_metronome_playback", False)),
        "transport_use_backing_monitor": bool(session_state.get("mt_use_backing_monitor", True)),
        "transport_include_backing_in_mix": bool(session_state.get("include_backing_mix", False)),
        "mixer_backing_mute": bool(session_state.get("mt_backing_mute", False)),
        "mixer_backing_solo": bool(session_state.get("mt_backing_solo", False)),
        # Step 5 reverb is this project's own choice (12-06), not a setting that follows the
        # musician from one project into the next.
        "mix_reverb_on": bool(session_state.get("mt_mix_reverb_on", False)),
        "mix_reverb_amount": _reverb_amount_or_none(session_state.get("mt_mix_reverb_amount")),
    }


#: Which project the reverb in the session belongs to (12-06). Reverb is a project setting: it must
#: not follow the musician into another project, however that project was reached (a song switch
#: as well as Start a new project / Open).
REVERB_PROJECT_KEY = "_mt_reverb_project"


def _working_project(session_state: Any) -> str:
    try:
        from multitrack_draft_store import draft_identity

        return str(draft_identity(session_state).get("project") or "")
    except Exception:
        return ""


def claim_reverb_for_project(session_state: Any, project: str = "") -> None:
    """The reverb now in the session IS this project's (it was just opened or saved)."""
    try:
        session_state[REVERB_PROJECT_KEY] = str(project or _working_project(session_state))
    except Exception:
        pass


def reverb_follows_project(session_state: Any) -> bool:
    """Run before the reverb control. A different project's reverb is reset. True when reset."""
    now = _working_project(session_state)
    owner = session_state.get(REVERB_PROJECT_KEY)
    if owner is None:
        claim_reverb_for_project(session_state, now)      # first sight (e.g. after a restart): keep
        return False
    if str(owner) == now:
        return False
    reset_reverb(session_state)
    claim_reverb_for_project(session_state, now)
    return True


#: The Step 5 reverb control's own default amount.
REVERB_DEFAULT_AMOUNT = 0.25


def reset_reverb(session_state: Any) -> None:
    """Reverb off, amount back to its default. SET, not removed: a removed checkbox value comes
    straight back from the browser on the next run (12-06 browser run: a new project kept reverb)."""
    try:
        session_state["mt_mix_reverb_on"] = False
        session_state["mt_mix_reverb_amount"] = REVERB_DEFAULT_AMOUNT
    except Exception:
        pass


def _reverb_amount_or_none(value: Any) -> float | None:
    try:
        return None if value is None else max(0.0, min(1.0, float(value)))
    except (TypeError, ValueError):
        return None


def apply_multitrack_transport_fields(session_state: dict[str, Any], row: dict[str, Any]) -> None:
    if "transport_loop_backing" in row:
        session_state["mt_loop_backing"] = bool(row.get("transport_loop_backing"))
    if "transport_metronome" in row:
        session_state["mt_metronome_playback"] = bool(row.get("transport_metronome"))
    if "transport_use_backing_monitor" in row:
        session_state["mt_use_backing_monitor"] = bool(row.get("transport_use_backing_monitor"))
    if "transport_include_backing_in_mix" in row:
        session_state["include_backing_mix"] = bool(row.get("transport_include_backing_in_mix"))
    # A project saved before the backing had its own Mute / Solo opens with the backing heard and not soloed,
    # never with whatever the previous project left behind.
    session_state["mt_backing_mute"] = bool(row.get("mixer_backing_mute", False))
    session_state["mt_backing_solo"] = bool(row.get("mixer_backing_solo", False))
    # The project's own reverb choice; one saved before reverb was kept opens dry.
    session_state["mt_mix_reverb_on"] = bool(row.get("mix_reverb_on") or False)
    if str(row.get("multitrack_id") or ""):
        claim_reverb_for_project(session_state, str(row.get("multitrack_id")))
    amount = _reverb_amount_or_none(row.get("mix_reverb_amount"))
    session_state["mt_mix_reverb_amount"] = REVERB_DEFAULT_AMOUNT if amount is None else amount
    # A loaded project's settings ARE the musician's choices from here on (MT-2 D7).
    remember_transport_choices(session_state)


def _widget_volume(session_state: dict[str, Any], slot: str) -> float:
    for key in (f"mt_vol_{slot}", f"mt_vol_slider_{slot}"):
        val = session_state.get(key)
        if val is not None:
            return float(val)
    return 1.0


def _widget_delay(session_state: dict[str, Any], slot: str) -> float:
    for key in (f"mt_delay_{slot}", f"mt_delay_slider_{slot}"):
        val = session_state.get(key)
        if val is not None:
            return float(val)
    return 0.0


def commit_multitrack_mixer_widget(
    session_state: dict[str, Any],
    slot: str,
    *,
    layer_name: str | None = None,
) -> dict[str, Any]:
    """Write live widget keys back into canonical slot control."""
    if not slot_has_audio(session_state, slot):
        # Mixer values belong to a recording, but the NAME is layer metadata: a musician can label a
        # slot before recording into it, and that label has to survive leaving the page.
        empty = resolve_slot_control(session_state, slot, layer_name=layer_name)
        early_name = str(layer_name or session_state.get(f"mt_name_{slot}") or "").strip()
        if early_name and early_name != slot:
            empty["layer_name"] = early_name[:120]
            _controls_map(session_state)[slot] = empty
        return empty
    ctrl = resolve_slot_control(session_state, slot, layer_name=layer_name)
    ctrl["volume"] = _widget_volume(session_state, slot)
    ctrl["delay"] = _widget_delay(session_state, slot)
    ctrl["mute"] = bool(session_state.get(f"mt_mute_{slot}", False))
    ctrl["solo"] = bool(session_state.get(f"mt_solo_{slot}", False))
    name = str(layer_name or session_state.get(f"mt_name_{slot}") or "").strip()
    if name:
        ctrl["layer_name"] = name[:120]
    _controls_map(session_state)[slot] = ctrl
    return ctrl


def commit_all_multitrack_mixer_widgets(session_state: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Commit mixer widget values for every slot with audio."""
    out: dict[str, dict[str, Any]] = {}
    # Every slot is committed, not only the recorded ones: an empty slot can still carry a name the
    # musician typed before recording, and that name must be saved with the project.
    for slot in MULTITRACK_SLOTS:
        layer_name = str(session_state.get(f"mt_name_{slot}") or slot)
        ctrl = commit_multitrack_mixer_widget(session_state, slot, layer_name=layer_name)
        if slot_has_audio(session_state, slot):
            out[slot] = ctrl
    session_state[CONTROLS_KEY] = copy.deepcopy(_controls_map(session_state))
    return out


def ensure_multitrack_track_controls(
    session_state: dict[str, Any],
    *,
    slots: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    """Ensure canonical slot controls exist for active layers."""
    controls = _controls_map(session_state)
    for slot in slots if slots is not None else slots_with_audio(session_state):
        resolve_slot_control(session_state, slot)
    return controls


def control_for_track_item(
    session_state: dict[str, Any],
    *,
    slot: str,
    layer_name: str,
) -> dict[str, Any]:
    """Resolve mixer control for Step 3 payloads using slot first, then layer name."""
    controls = _controls_map(session_state)
    if isinstance(controls.get(slot), dict):
        return _normalize_control(controls[slot])
    if isinstance(controls.get(layer_name), dict):
        return _normalize_control(controls[layer_name])
    return resolve_slot_control(session_state, slot, layer_name=layer_name)


def merge_mt_track_controls(
    snapshot_controls: Any,
    live_controls: Any,
) -> dict[str, dict[str, Any]]:
    """Merge page snapshot controls with live session controls; live wins for active slots."""
    merged: dict[str, dict[str, Any]] = {}
    snap = snapshot_controls if isinstance(snapshot_controls, dict) else {}
    live = live_controls if isinstance(live_controls, dict) else {}
    for slot in MULTITRACK_SLOTS:
        live_ctrl = live.get(slot) if isinstance(live.get(slot), dict) else None
        snap_ctrl = snap.get(slot) if isinstance(snap.get(slot), dict) else None
        if live_ctrl:
            merged[slot] = _normalize_control(live_ctrl)
        elif snap_ctrl:
            merged[slot] = _normalize_control(snap_ctrl)
    for key, val in live.items():
        if key in MULTITRACK_SLOTS:
            continue
        if isinstance(val, dict):
            merged[str(key)] = _normalize_control(val)
    for key, val in snap.items():
        if key in merged or key in MULTITRACK_SLOTS:
            continue
        if isinstance(val, dict):
            merged[str(key)] = _normalize_control(val)
    return merged


# Owner 2026-12-13: "I pressed Mute and still heard the backing." The mixer and the export leave the separate
# backing track out completely (measured by sound on the cloud VM). What they cannot remove is backing the
# microphone heard from the speakers while recording: that sound is part of the recording itself.
BLEED_NOTE = (
    "Mute silences the backing track completely. If you recorded without headphones, your microphone may also "
    "have picked up the backing from your speakers. That part is inside your recording, so Mute cannot remove "
    "it. Your recordings are never changed. Use headphones to keep the backing out of new recordings."
)
WITHOUT_BACKING_NOTE = (
    "Without backing leaves the backing track out of the file. Backing your microphone picked up from the "
    "speakers while recording stays in that recording."
)
