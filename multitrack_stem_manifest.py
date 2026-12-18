"""Package 4: which separate Multitrack recordings a finished mix was made from (session only).

At **Send to AI Coaching** the finished mix goes to Upload Analysis as one WAV. The individual layer
recordings stay where they already are, in ``st.session_state["mt_tracks"]``. This module writes a
small manifest beside the handoff describing each layer as it was in the mix - its slot, the instrument
it was charted for, a fingerprint of its audio, where it was placed on the song's timeline, its mixer
gain and whether Mute / Solo kept it out of the finished mix - so that pressing **Analyze ensemble** can
read each instrument's own recording back and check it is still the same take.

Nothing here is uploaded or stored outside the session: no extra storage, no egress, and the finished
mix itself is never touched. After an app restart the manifest is gone with the rest of the session,
and the coach says once that the report comes from the finished mix only.

Pure Python over plain mappings (no Streamlit), so it is unit-testable on its own.
"""

from __future__ import annotations

import hashlib
from typing import Any, Mapping, MutableMapping

#: Session key holding the manifest of the last Send to AI Coaching.
MT_STEM_MANIFEST_KEY = "_mt_stem_manifest"

STATUS_OK = "ok"
STATUS_CHANGED = "changed"
STATUS_MISSING = "missing"
STATUS_EXCLUDED = "excluded"

#: The one line shown instead of the per-instrument section when no separate recording can be used.
REASON_NOT_LOADED = (
    "Your separate instrument recordings are not loaded right now (for example after the app restarted), "
    "so this report comes from the finished mix only. To get feedback for each instrument, open the project "
    "in Multitrack and press Send to AI Coaching again."
)
REASON_OTHER_MIX = (
    "This mix was not sent from your current Multitrack session, so it is not linked to your separate "
    "instrument recordings. This report comes from the finished mix only."
)
REASON_NONE_MATCH = (
    "Your separate instrument recordings have changed since this mix was made (or are no longer loaded), "
    "so this report comes from the finished mix only. Send the new mix to AI Coaching to get feedback for "
    "each instrument."
)
REASON_NOTHING_IN_MIX = "No instrument recording is audible in this finished mix, so there is nothing to analyse separately."

#: Per-instrument fallback (fingerprint mismatch or bytes gone).
LAYER_UNAVAILABLE_LINE = (
    "Not available from the separate recording (it changed or is no longer loaded); "
    "feedback for it comes from the finished mix only."
)


def audio_fingerprint(data: Any) -> str:
    """Same rule as ``multitrack_mixer.fingerprint``: sha1 of the bytes, first 16 hex digits."""
    if not data:
        return ""
    try:
        return hashlib.sha1(bytes(data)).hexdigest()[:16]
    except Exception:
        return ""


def _f(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    if out != out or out in (float("inf"), float("-inf")):
        return default
    return out


def _text(value: Any) -> str:
    return str(value or "").strip()


def _layer_instrument(session_state: Mapping[str, Any] | None, slot: str, item: Mapping[str, Any]) -> str:
    named = _text(item.get("instrument"))
    if named:
        return named
    try:
        from multitrack_recording_identity import layer_instrument_for_slot

        return _text(layer_instrument_for_slot(session_state or {}, slot)) or slot
    except Exception:
        return slot


def _placement(item: Mapping[str, Any]) -> tuple[float, str]:
    """(seconds from bar 1 where the take's first sample sits, placement mode) - the mixer's own rule."""
    align = _f(item.get("delay"), 0.0)
    timing = item.get("timing") if isinstance(item.get("timing"), Mapping) else {}
    try:
        from multitrack_take_placement import placement_delay, placement_mode

        return float(placement_delay(align, timing)), str(placement_mode(timing))
    except Exception:
        return align, "align_only"


def in_mix_flags(track_items: list[Mapping[str, Any]]) -> list[tuple[bool, str]]:
    """Whether each instrument is in the finished mix - the export rule (Mute, then Solo, then volume)."""
    items = [i for i in (track_items or []) if isinstance(i, Mapping)]
    any_solo = any(bool(i.get("solo")) for i in items)
    out: list[tuple[bool, str]] = []
    for i in items:
        if i.get("mute"):
            out.append((False, "muted"))
        elif any_solo and not i.get("solo"):
            out.append((False, "not soloed"))
        elif _f(i.get("volume"), 1.0) <= 0.0:
            out.append((False, "volume 0%"))
        else:
            out.append((True, ""))
    return out


def build_stem_manifest(
    track_items: list[Mapping[str, Any]],
    session_state: Mapping[str, Any] | None = None,
    *,
    export_id: str,
    mix_wav: bytes | None = None,
    include_backing: bool = False,
    bpm: Any = None,
    meter: str = "",
) -> dict[str, Any]:
    """The manifest for one Send: one row per layer in the mix, no audio bytes."""
    items = [i for i in (track_items or []) if isinstance(i, Mapping)]
    layers: list[dict[str, Any]] = []
    for item, (in_mix, why) in zip(items, in_mix_flags(items)):
        slot = _text(item.get("slot"))
        if not slot or slot.lower() == "backing":
            continue
        timing = item.get("timing") if isinstance(item.get("timing"), Mapping) else {}
        placement_sec, mode = _placement(item)
        layers.append(
            {
                "slot": slot,
                "name": _text(item.get("name") or item.get("layer_name")) or slot,
                "instrument": _layer_instrument(session_state, slot, item),
                "fingerprint": audio_fingerprint(item.get("audio_bytes")),
                "filename": _text(item.get("filename")) or f"{slot}.wav",
                "align_sec": _f(item.get("delay"), 0.0),
                "placement_sec": float(placement_sec),
                "placement_mode": mode,
                # Parts heard through speakers while this take was recorded (backing and earlier layers).
                "monitor_count": int(_f(timing.get("monitor_count"), 0.0)),
                "gain": _f(item.get("volume"), 1.0),
                "mute": bool(item.get("mute", False)),
                "solo": bool(item.get("solo", False)),
                "in_mix": bool(in_mix),
                "excluded_reason": why,
            }
        )
    try:
        bpm_val = float(bpm) if bpm not in (None, "") else None
        if bpm_val is not None and bpm_val <= 0:
            bpm_val = None
    except (TypeError, ValueError):
        bpm_val = None
    return {
        "version": 1,
        "export_id": _text(export_id),
        "mix_fingerprint": audio_fingerprint(mix_wav),
        "include_backing": bool(include_backing),
        "bpm": bpm_val,
        "meter": _text(meter),
        "layers": layers,
    }


def record_stem_manifest(session_state: MutableMapping[str, Any], manifest: Mapping[str, Any]) -> None:
    session_state[MT_STEM_MANIFEST_KEY] = dict(manifest)


def write_send_manifest(
    session_state: MutableMapping[str, Any],
    track_items: list[Mapping[str, Any]],
    *,
    export_id: str,
    mix_wav: bytes,
    include_backing: bool,
) -> dict[str, Any]:
    """Called by Send to AI Coaching once the handoff exists. Never raises; never changes ``mix_wav``."""
    try:
        bpm: Any = None
        try:
            from multitrack_project_tempo import project_tempo_for_save

            bpm = project_tempo_for_save(session_state)
        except Exception:
            bpm = session_state.get("multitrack_bpm") or session_state.get("backing_track_bpm")
        manifest = build_stem_manifest(
            track_items,
            session_state,
            export_id=export_id,
            mix_wav=mix_wav,
            include_backing=include_backing,
            bpm=bpm,
            meter=_text(session_state.get("mt_time_signature")),
        )
        try:
            from multitrack_song_coaching import chart_for_send

            manifest["chart"] = chart_for_send(session_state)
            from multitrack_recording_identity import layer_recording_keys

            keys = layer_recording_keys(session_state, [row["slot"] for row in manifest["layers"]])
            for row in manifest["layers"]:
                row["recorded_key"] = _text(keys.get(row["slot"]))
        except Exception:
            manifest["chart"] = {}
        record_stem_manifest(session_state, manifest)
        return manifest
    except Exception:
        session_state.pop(MT_STEM_MANIFEST_KEY, None)
        return {}


def resolve_session_stems(
    session_state: Mapping[str, Any],
    *,
    export_id: str,
) -> dict[str, Any]:
    """Match the manifest against the recordings in this session.

    Returns ``{"available", "reason", "layers", "bpm", "meter", "include_backing"}``. Each layer row
    gains ``status`` (ok / changed / missing / excluded) and, only when ``ok``, ``audio_bytes`` - the
    session's own bytes, read, never copied anywhere else.
    """
    manifest = session_state.get(MT_STEM_MANIFEST_KEY)
    base = {"available": False, "reason": REASON_NOT_LOADED, "layers": [], "bpm": None, "meter": "",
            "include_backing": False}
    if not isinstance(manifest, Mapping) or not manifest.get("layers"):
        return base
    base.update(
        bpm=manifest.get("bpm"),
        meter=_text(manifest.get("meter")),
        include_backing=bool(manifest.get("include_backing")),
        chart=dict(manifest["chart"]) if isinstance(manifest.get("chart"), Mapping) else {},
    )
    if _text(manifest.get("export_id")) != _text(export_id) or not _text(export_id):
        base["reason"] = REASON_OTHER_MIX
        return base

    tracks = session_state.get("mt_tracks")
    tracks = tracks if isinstance(tracks, Mapping) else {}
    rows: list[dict[str, Any]] = []
    for layer in manifest.get("layers") or []:
        if not isinstance(layer, Mapping):
            continue
        row = dict(layer)
        row.pop("audio_bytes", None)
        if not row.get("in_mix"):
            row["status"] = STATUS_EXCLUDED
        else:
            data = tracks.get(_text(row.get("slot")))
            if not data:
                row["status"] = STATUS_MISSING
            elif audio_fingerprint(data) != _text(row.get("fingerprint")) or not _text(row.get("fingerprint")):
                row["status"] = STATUS_CHANGED
            else:
                row["status"] = STATUS_OK
                row["audio_bytes"] = data
        rows.append(row)
    base["layers"] = rows
    in_mix = [r for r in rows if r["status"] != STATUS_EXCLUDED]
    if not in_mix:
        base["reason"] = REASON_NOTHING_IN_MIX
        return base
    ok = [r for r in in_mix if r["status"] == STATUS_OK]
    if not ok:
        all_missing = all(r["status"] == STATUS_MISSING for r in in_mix)
        base["reason"] = REASON_NOT_LOADED if all_missing else REASON_NONE_MATCH
        return base
    base["available"] = True
    base["reason"] = ""
    return base


__all__ = [
    "LAYER_UNAVAILABLE_LINE",
    "MT_STEM_MANIFEST_KEY",
    "REASON_NONE_MATCH",
    "REASON_NOTHING_IN_MIX",
    "REASON_NOT_LOADED",
    "REASON_OTHER_MIX",
    "STATUS_CHANGED",
    "STATUS_EXCLUDED",
    "STATUS_MISSING",
    "STATUS_OK",
    "audio_fingerprint",
    "build_stem_manifest",
    "in_mix_flags",
    "record_stem_manifest",
    "resolve_session_stems",
    "write_send_manifest",
]
