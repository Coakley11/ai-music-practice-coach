"""Multitrack "Listen and Mix": one interactive mixer with the player directly above it (2026-12-03 redesign).

The old player was a one-way ``components.html`` page: it could only *show* volume, mute and solo (as disabled
inputs), and changing the real controls rebuilt it, which stopped the music. This is a declared, two-way
component: volume, mute and solo change the running mix immediately (Web Audio gain), and each change is sent
back here and written into the SAME session keys the rest of Multitrack already reads - ``mt_vol_<slot>``,
``mt_mute_<slot>``, ``mt_solo_<slot>``, ``mt_backing_volume`` - so saving, reopening and the downloaded mix keep
working unchanged. The backing gets its own Mute and Solo (``mt_backing_mute`` / ``mt_backing_solo``).

Listening rule (approved 2026-12-03): Mute always wins; when any track is soloed - the backing included - only
soloed tracks are heard; several tracks can be soloed together. The download follows the same rule for the
recorded instruments, and its own With / Without backing choice decides the backing.

Audio is passed by media URL, not embedded: the old player re-sent the backing and every layer as base64 on
every page update.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, MutableMapping

MIXER_KEY = "mt_mixer"
APPLIED_KEY = "_mt_mixer_applied"
BACKING_ID = "backing"
BACKING_VOLUME_KEY = "mt_backing_volume"
BACKING_MUTE_KEY = "mt_backing_mute"
BACKING_SOLO_KEY = "mt_backing_solo"
METRONOME_KEY = "mt_metronome_playback"
#: Slider ranges, in the units the session keys use (1.0 = 100 %).
LAYER_VOLUME_MAX = 2.0
BACKING_VOLUME_MAX = 1.5
DEFAULT_BACKING_VOLUME = 0.75

_COMPONENT = None


def _component():
    global _COMPONENT
    if _COMPONENT is None:
        import streamlit.components.v1 as components

        _COMPONENT = components.declare_component(
            "multitrack_mixer", path=str(Path(__file__).resolve().parent / "multitrack_mixer_component")
        )
    return _COMPONENT


# --------------------------------------------------------------------------- the listening rule
def heard_ids(controls: Mapping[str, Mapping[str, Any]]) -> list[str]:
    """Ids audible under the mixer rule: mute wins; any solo (backing included) limits playback to solos."""
    any_solo = any(bool(c.get("solo")) for c in controls.values())
    out = []
    for tid, c in controls.items():
        if c.get("mute") or float(c.get("volume", 1.0) or 0.0) <= 0.0:
            continue
        if any_solo and not c.get("solo"):
            continue
        out.append(tid)
    return out


def _clamp(value: Any, hi: float, default: float) -> float:
    try:
        v = float(value)
    except (TypeError, ValueError):
        return default
    if v != v:  # NaN
        return default
    return max(0.0, min(hi, v))


# --------------------------------------------------------------------------- the download
def download_contents(
    instruments: Iterable[Mapping[str, Any]],
    backing: Mapping[str, Any] | None,
    *,
    include_backing: bool,
) -> tuple[list[dict[str, Any]], list[str]]:
    """What the download will hold, line by line, and how that differs from what is heard now.

    ``instruments``: ``{"name", "volume", "mute", "solo"}`` per recorded instrument (volume 1.0 = 100 %).
    ``backing``: ``{"volume", "mute", "solo"}`` or None when the session has no backing track.
    The download follows ``mix_multitrack``: instruments by Mute, then Solo among the instruments, then volume;
    the backing only by the With / Without choice (at its mixer volume).
    """
    instruments = [dict(i) for i in instruments]
    rows: list[dict[str, Any]] = []
    inst_solo = any(bool(i.get("solo")) for i in instruments)
    if backing is not None:
        vol = float(backing.get("volume", DEFAULT_BACKING_VOLUME) or 0.0)
        inside = bool(include_backing) and vol > 0
        why = "" if inside else ("left out" if not include_backing else "volume 0%, left out")
        rows.append({"id": BACKING_ID, "name": "Backing track", "included": inside, "volume": vol, "why": why})
    for i in instruments:
        vol = float(i.get("volume", 1.0) or 0.0)
        if i.get("mute"):
            why = "muted, left out"
        elif inst_solo and not i.get("solo"):
            why = "not soloed, left out"
        elif vol <= 0:
            why = "volume 0%, left out"
        else:
            why = ""
        rows.append({"id": str(i.get("id") or i.get("name")), "name": str(i.get("name") or ""), "included": not why,
                     "volume": vol, "why": why})

    # What is heard now, by the mixer's own rule (which also lets the backing's Mute / Solo count).
    heard_now: dict[str, Mapping[str, Any]] = {}
    if backing is not None:
        heard_now[BACKING_ID] = backing
    for r, i in zip([r for r in rows if r["id"] != BACKING_ID], instruments):
        heard_now[r["id"]] = i
    heard = set(heard_ids(heard_now))
    notes: list[str] = []
    for r in rows:
        audible = r["id"] in heard
        if r["included"] and not audible:
            if r["id"] == BACKING_ID:
                notes.append("The backing track is in your finished recording, but you have it "
                             + ("muted" if backing and backing.get("mute") else "silenced by Solo") + " while listening.")
            else:
                notes.append(f"{r['name']} is in your finished recording, but Solo on the backing track silences it while you listen.")
        elif audible and not r["included"]:
            if r["id"] == BACKING_ID:
                notes.append("You hear the backing track, but your finished recording leaves it out.")
            else:
                notes.append(f"You hear {r['name']}, but your finished recording leaves it out.")
    return rows, notes


# --------------------------------------------------------------------------- changes coming back from the mixer
def apply_mixer_value(session_state: MutableMapping[str, Any], slots: Iterable[str]) -> bool:
    """Write the mixer's latest change into the session keys. Call EARLY in the page run.

    The component's value is in ``session_state[MIXER_KEY]`` before the component is drawn, so applying it at
    the top of the run means the layer list, the saved project and the download built further down already see
    the change. Each change is applied once: ``(mount, seq)`` identifies it, and a remounted mixer starts a new
    sequence. Returns True when something changed.
    """
    value = session_state.get(MIXER_KEY)
    if not isinstance(value, Mapping):
        return False
    mount = str(value.get("mount") or "")
    try:
        seq = int(value.get("seq") or 0)
    except (TypeError, ValueError):
        return False
    applied = session_state.get(APPLIED_KEY)
    applied = dict(applied) if isinstance(applied, Mapping) else {}
    if not mount or (applied.get("mount") == mount and int(applied.get("seq") or 0) >= seq):
        return False
    session_state[APPLIED_KEY] = {"mount": mount, "seq": seq}
    controls = value.get("controls")
    controls = controls if isinstance(controls, Mapping) else {}
    known = set(slots)
    changed = False

    def put(key: str, new: Any) -> None:
        nonlocal changed
        if session_state.get(key) != new:
            session_state[key] = new
            changed = True

    for tid, raw in controls.items():
        if not isinstance(raw, Mapping):
            continue
        if tid == BACKING_ID:
            put(BACKING_VOLUME_KEY, _clamp(raw.get("volume"), BACKING_VOLUME_MAX, DEFAULT_BACKING_VOLUME))
            put(BACKING_MUTE_KEY, bool(raw.get("mute")))
            put(BACKING_SOLO_KEY, bool(raw.get("solo")))
        elif tid in known:
            put(f"mt_vol_{tid}", _clamp(raw.get("volume"), LAYER_VOLUME_MAX, 1.0))
            put(f"mt_mute_{tid}", bool(raw.get("mute")))
            put(f"mt_solo_{tid}", bool(raw.get("solo")))
    if "metronome" in value:
        put(METRONOME_KEY, bool(value.get("metronome")))
    return changed


# --------------------------------------------------------------------------- what the mixer is given
def media_url(data: bytes, mime: str, coordinates: str) -> str:
    """A same-origin URL for this audio (re-registered every run: Streamlit drops media a run did not add)."""
    try:
        from streamlit.runtime import Runtime

        return str(Runtime.instance().media_file_mgr.add(bytes(data), mime, coordinates))
    except Exception:
        import base64

        return f"data:{mime};base64," + base64.b64encode(bytes(data)).decode("ascii")


def audio_mime(filename: str) -> str:
    name = str(filename or "").lower()
    if name.endswith(".mp3"):
        return "audio/mpeg"
    if name.endswith(".ogg"):
        return "audio/ogg"
    if name.endswith((".m4a", ".mp4")):
        return "audio/mp4"
    if name.endswith(".webm"):
        return "audio/webm"
    if name.endswith(".flac"):
        return "audio/flac"
    return "audio/wav"


def fingerprint(data: bytes) -> str:
    return hashlib.sha1(bytes(data)).hexdigest()[:16]


def layer_payloads(
    session_state: Mapping[str, Any],
    track_items: Iterable[Mapping[str, Any]],
    *,
    url_for: Callable[[bytes, str, str], str] = media_url,
    key: str = MIXER_KEY,
) -> list[dict[str, Any]]:
    """One entry per recorded instrument: its audio URL, its mixer values, and where it starts.

    Placement is the shared rule (``multitrack_take_placement`` -> ``multitrack_align_contract``) that the
    download and the overdub monitors use, so the mixer plays each take exactly where the file puts it.
    """
    from multitrack_align_contract import transport_payload

    try:
        from multitrack_take_placement import placement_delay
    except ImportError:  # pragma: no cover
        placement_delay = None  # type: ignore[assignment]

    try:
        from multitrack_icons import layer_icon_payload
    except ImportError:  # pragma: no cover
        layer_icon_payload = None  # type: ignore[assignment]

    out: list[dict[str, Any]] = []
    for item in track_items:
        slot = str(item.get("slot") or item.get("name") or "")
        data = item.get("audio_bytes")
        if not slot or not data:
            continue
        fp = fingerprint(data)
        mime = audio_mime(str(item.get("filename") or ""))
        # The item's own Align value - the one mix_multitrack places the download with.
        align = float(item.get("delay", session_state.get(f"mt_delay_{slot}", 0.0)) or 0.0)
        place = placement_delay(align, item.get("timing")) if placement_delay else align
        out.append(
            {
                "id": slot,
                "name": str(item.get("name") or slot),
                "url": url_for(bytes(data), mime, f"{key}.{slot}.{fp}"),
                "fp": fp,
                "volume": _clamp(session_state.get(f"mt_vol_{slot}", item.get("volume", 1.0)), LAYER_VOLUME_MAX, 1.0),
                "mute": bool(session_state.get(f"mt_mute_{slot}", item.get("mute", False))),
                "solo": bool(session_state.get(f"mt_solo_{slot}", item.get("solo", False))),
                # The instrument's own icon beside its name (display only).
                "icon": layer_icon_payload(session_state, slot) if layer_icon_payload else {},
                **transport_payload(place),
            }
        )
    return out


def backing_payload(
    session_state: Mapping[str, Any],
    backing_wav: bytes | None,
    *,
    duration_sec: float = 0.0,
    url_for: Callable[[bytes, str, str], str] = media_url,
    key: str = MIXER_KEY,
) -> dict[str, Any] | None:
    if not backing_wav:
        return None
    fp = fingerprint(backing_wav)
    try:
        from multitrack_icons import backing_source_icon

        icon = backing_source_icon(session_state)
    except Exception:  # display only
        icon = {}
    return {
        # The song source's logo (Catalog / Custom / Composition) beside "Backing track".
        "icon": icon,
        "url": url_for(bytes(backing_wav), "audio/wav", f"{key}.backing.{fp}"),
        "fp": fp,
        "duration_sec": float(duration_sec or 0.0),
        "volume": _clamp(session_state.get(BACKING_VOLUME_KEY, DEFAULT_BACKING_VOLUME), BACKING_VOLUME_MAX,
                         DEFAULT_BACKING_VOLUME),
        "mute": bool(session_state.get(BACKING_MUTE_KEY, False)),
        "solo": bool(session_state.get(BACKING_SOLO_KEY, False)),
    }


def render_multitrack_mixer(
    session_state: MutableMapping[str, Any],
    *,
    track_items: Iterable[Mapping[str, Any]],
    backing_wav: bytes | None,
    backing_duration_sec: float,
    bpm: float,
    beats_per_bar: int,
    bar_duration: float,
    count_in_bars: float,
    loop_backing: bool,
    position_context: str,
    position_token: Any,
    key: str = MIXER_KEY,
) -> None:
    args = {
        "tracks": layer_payloads(session_state, track_items, key=key),
        "backing": backing_payload(session_state, backing_wav, duration_sec=backing_duration_sec, key=key),
        "bpm": float(bpm or 100),
        "beats_per_bar": int(beats_per_bar or 4),
        "bar_duration": float(bar_duration or 0.0),
        "count_in_bars": float(count_in_bars or 0),
        "loop_backing": bool(loop_backing),
        "metronome": bool(session_state.get(METRONOME_KEY, False)),
        "position_context": str(position_context or "multitrack"),
        "position_token": str(position_token or 0),
        "clock_key": "__mtClock",
        "applied": dict(session_state.get(APPLIED_KEY) or {}),
    }
    _component()(key=key, default=None, **args)


__all__ = [
    "APPLIED_KEY",
    "BACKING_ID",
    "BACKING_MUTE_KEY",
    "BACKING_SOLO_KEY",
    "BACKING_VOLUME_KEY",
    "MIXER_KEY",
    "apply_mixer_value",
    "audio_mime",
    "download_contents",
    "backing_payload",
    "fingerprint",
    "heard_ids",
    "layer_payloads",
    "media_url",
    "render_multitrack_mixer",
]
