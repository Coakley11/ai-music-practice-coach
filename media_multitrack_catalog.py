"""Multitrack sessions ↔ canonical media catalog (Step D)."""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from media_persistence import (
    add_multitrack_session,
    delete_multitrack_session,
    load_media_catalog,
    save_media_catalog,
    update_multitrack_session,
)
from media_state import (
    is_real_multitrack_track,
    migrate_multitrack_session,
    new_track_id,
    normalize_multitrack_sessions,
    real_multitrack_tracks,
)
from media_storage import (
    PLAYBACK_METADATA_ONLY,
    PLAYBACK_MISSING_FILE,
    PLAYBACK_PLAYABLE,
    PLAYBACK_UPLOAD_FAILED,
    backing_media_relpath,
    backing_playback_status,
    delete_multitrack_session_files,
    load_backing_audio,
    load_track_audio,
    persist_backing_audio,
    persist_track_audio,
    playback_status_label,
    recording_local_abs_path,
    track_playback_status,
)
from multitrack_history import (
    apply_multitrack_history,
    build_multitrack_history_payload,
    list_multitrack_history,
)
from multitrack_slots import MULTITRACK_SLOTS

_MIGRATION_FLAG = "_media_multitrack_history_migrated"
_LAST_CATALOG_MULTITRACK_KEY = "_last_catalog_multitrack_id"
_ACTIVE_CATALOG_MULTITRACK_KEY = "multitrack_catalog_active_id"

_MT_COUNT_IN_LABELS = ("None", "1 bar", "2 bars")
_MT_COUNT_IN_MAP = {"None": 0, "1 bar": 1, "2 bars": 2}
_MT_COUNT_IN_REVERSE = {0: "None", 1: "1 bar", 2: "2 bars"}


def active_catalog_multitrack_id(session_state: dict[str, Any]) -> str:
    """Resolved loaded/saved multitrack project id (one active project at a time)."""
    return str(
        session_state.get(_LAST_CATALOG_MULTITRACK_KEY)
        or session_state.get(_ACTIVE_CATALOG_MULTITRACK_KEY)
        or session_state.get("multitrack_catalog_active_id")
        or ""
    ).strip()


def _backing_bytes_from_session(session_state: dict[str, Any]) -> bytes | None:
    raw = session_state.get("multitrack_backing_music_wav")
    if isinstance(raw, bytearray):
        return bytes(raw) if raw else None
    if isinstance(raw, bytes) and raw:
        return raw
    return None


def _backing_bytes_from_local_path(
    workspace_id: str,
    local_path: str,
) -> bytes | None:
    rel = str(local_path or "").strip()
    if not rel:
        return None
    try:
        path = recording_local_abs_path(workspace_id, rel)
        if path.is_file() and path.stat().st_size > 0:
            return path.read_bytes()
    except Exception:
        return None
    return None


def resolve_multitrack_slot_bytes(session_state: dict[str, Any], slot: str) -> bytes | None:
    try:
        from multitrack_session_persistence import resolve_multitrack_slot_bytes as _resolve

        return _resolve(session_state, slot)
    except ImportError:
        return None


def session_has_saveable_multitrack_content(session_state: dict[str, Any]) -> bool:
    """True when the session has layer audio, a mix, or prepared backing to save."""
    try:
        from multitrack_session_persistence import session_has_layer_audio
    except ImportError:
        session_has_layer_audio = lambda _ss, **kw: False  # type: ignore[assignment]

    if session_has_layer_audio(session_state):
        return True
    if isinstance(session_state.get("mixed_track_wav"), (bytes, bytearray)) and session_state.get("mixed_track_wav"):
        return True
    if _backing_bytes_from_session(session_state):
        return True
    if str(session_state.get("mt_backing_prepared_at") or "").strip():
        return True
    return False


def resolve_multitrack_backing_bytes(
    session_state: dict[str, Any],
    multitrack_id: str,
    *,
    existing_session: dict[str, Any] | None = None,
    workspace_id: str = "daniel",
) -> bytes | None:
    """Resolve prepared monitor backing bytes from session or durable local cache."""
    live = _backing_bytes_from_session(session_state)
    if live:
        return live
    ws = str(workspace_id or "daniel").strip() or "daniel"
    mid = str(multitrack_id or "").strip()
    row = migrate_multitrack_session(existing_session) if isinstance(existing_session, dict) else {}
    for rel in (
        str(row.get("backing_local_path") or "").strip(),
        backing_media_relpath(mid) if mid else "",
    ):
        cached = _backing_bytes_from_local_path(ws, rel)
        if not cached:
            continue
        # Issue 77A: a cached backing was accepted on file size alone, so a truncated or
        # non-audio file became the monitor backing and then stopped every layer recording,
        # because each recorder has to decode it before it will arm. A readable WAV header is
        # the cheap, honest check here (these files are written as WAV by this app).
        #
        # A file that fails is NOT deleted or replaced: it stays on disk, it is simply not
        # adopted as this session's monitor backing, and the reason is recorded so the page can
        # say so through the notice it already has for unplayable saved backing.
        if not _cached_backing_is_readable(cached):
            session_state["_mt_backing_load_error"] = "cached_backing_not_readable"
            continue
        session_state["multitrack_backing_music_wav"] = cached
        return cached
    return None


def _cached_backing_is_readable(data: Any) -> bool:
    """False only for a file that CLAIMS to be a WAV and cannot be read as one.

    Deliberately narrow. Rejecting anything that is not a parseable WAV would turn away audio in
    other containers, and would break the long-standing contract that whatever is cached on disk is
    handed back to the session - a stored placeholder is not this function's business. What it does
    catch is the measured failure: a file whose RIFF/WAVE header is present but truncated or
    corrupt, which used to become the monitor backing and then stop every layer from recording.
    """
    if not isinstance(data, (bytes, bytearray, memoryview)):
        return True
    raw = bytes(data)
    claims_wav = len(raw) >= 12 and raw[0:4] == b"RIFF" and raw[8:12] == b"WAVE"
    if not claims_wav:
        return True
    try:
        from multitrack_monitor_assets import wav_duration_sec
    except ImportError:
        return True        # cannot check here; the recorder still reports a failure honestly
    try:
        duration = wav_duration_sec(raw)
    except Exception:
        return True
    return duration is not None and duration > 0.0


def _record_backing_upload_diag(session_state: dict[str, Any], store: dict[str, Any]) -> None:
    err = str(store.get("cloud_error") or store.get("storage_error") or store.get("error") or "").strip()
    session_state["_mt_backing_last_upload_error"] = err or None
    session_state["_mt_backing_last_upload_ok"] = bool(store.get("ok"))
    session_state["_mt_backing_last_upload_cloud_ok"] = bool(store.get("cloud_ok"))
    session_state["_mt_backing_last_upload_storage_ref"] = store.get("storage_ref")


def _record_backing_load_diag(
    session_state: dict[str, Any],
    *,
    status: str,
    error: str = "",
    byte_count: int = 0,
) -> None:
    session_state["_mt_backing_playback_status"] = status
    session_state["_mt_backing_load_error"] = str(error or "").strip() or None
    session_state["_mt_backing_bytes_in_session"] = byte_count
    if error:
        session_state["_mt_backing_last_download_error"] = error


def _normalize_mt_backing_volume(val: Any, *, default: float = 0.75) -> float:
    try:
        from backing_track_state import normalize_backing_volume

        return normalize_backing_volume(val, default=default)
    except ImportError:
        try:
            n = float(val)
        except (TypeError, ValueError):
            return default
        return max(0.0, min(1.5, round(n, 2)))


def gather_multitrack_backing_fields(session_state: dict[str, Any]) -> dict[str, Any]:
    """Collect multitrack session backing settings from live widget/session keys."""
    count_label = str(session_state.get("mt_count_in_bars") or "1 bar")
    count_bars = _MT_COUNT_IN_MAP.get(count_label, 1)
    multi = session_state.get("mt_multi_sections")
    return {
        "backing_volume": _normalize_mt_backing_volume(session_state.get("mt_backing_volume")),
        "backing_scope": str(session_state.get("mt_playback_scope") or "Full song").strip(),
        "backing_single_section": str(session_state.get("mt_single_section") or "").strip(),
        "backing_multi_sections": [str(x).strip() for x in multi if str(x).strip()]
        if isinstance(multi, list)
        else [],
        "backing_loops": int(session_state.get("mt_section_loops") or 2),
        "backing_groove": str(session_state.get("mt_groove_style") or "Auto").strip(),
        "backing_meter": str(session_state.get("mt_time_signature") or session_state.get("backing_time_signature") or "").strip(),
        "backing_count_in_bars": count_bars,
        "backing_use_monitor": bool(session_state.get("mt_use_backing_monitor", True)),
        "backing_include_in_mix": bool(session_state.get("include_backing_mix", False)),
        "backing_metronome": bool(session_state.get("mt_metronome_playback", False)),
        "backing_loop_section": bool(session_state.get("mt_loop_backing", True)),
        "backing_scope_label": str(session_state.get("mt_backing_scope") or "").strip(),
        "backing_prepared_at": str(session_state.get("mt_backing_prepared_at") or "").strip() or None,
    }


def apply_multitrack_backing_fields(session_state: dict[str, Any], row: dict[str, Any]) -> None:
    """Restore multitrack backing widget keys from a catalog row before widgets render."""
    migrated = migrate_multitrack_session(row)
    if "backing_volume" in migrated:
        session_state["mt_backing_volume"] = _normalize_mt_backing_volume(migrated.get("backing_volume"))
    scope = str(migrated.get("backing_scope") or "").strip()
    if scope:
        session_state["mt_playback_scope"] = scope
    single = str(migrated.get("backing_single_section") or "").strip()
    if single:
        session_state["mt_single_section"] = single
    multi = migrated.get("backing_multi_sections")
    if isinstance(multi, list):
        session_state["mt_multi_sections"] = [str(x).strip() for x in multi if str(x).strip()]
    if "backing_loops" in migrated:
        session_state["mt_section_loops"] = int(migrated.get("backing_loops") or 2)
    groove = str(migrated.get("backing_groove") or "").strip()
    if groove:
        session_state["mt_groove_style"] = groove
    meter = str(migrated.get("backing_meter") or "").strip()
    if meter:
        session_state["mt_time_signature"] = meter
    if "backing_count_in_bars" in migrated:
        session_state["mt_count_in_bars"] = _MT_COUNT_IN_REVERSE.get(int(migrated.get("backing_count_in_bars") or 0), "1 bar")
    if "backing_use_monitor" in migrated:
        session_state["mt_use_backing_monitor"] = bool(migrated.get("backing_use_monitor"))
    if "backing_include_in_mix" in migrated:
        session_state["include_backing_mix"] = bool(migrated.get("backing_include_in_mix"))
    if "backing_metronome" in migrated:
        session_state["mt_metronome_playback"] = bool(migrated.get("backing_metronome"))
    if "backing_loop_section" in migrated:
        session_state["mt_loop_backing"] = bool(migrated.get("backing_loop_section"))
    # MT-2 D7: what a loaded project says is the musician's choice from here on, so a later rerun that
    # drops the widget state brings THIS back, not the default.
    try:
        from multitrack_mixer_state import remember_transport_choices

        remember_transport_choices(session_state)
    except ImportError:
        pass
    scope_label = str(migrated.get("backing_scope_label") or "").strip()
    if scope_label:
        session_state["mt_backing_scope"] = scope_label
    prepared_at = str(migrated.get("backing_prepared_at") or "").strip()
    if prepared_at:
        session_state["mt_backing_prepared_at"] = prepared_at
    elif "backing_prepared_at" in migrated:
        session_state.pop("mt_backing_prepared_at", None)
    if "bpm" in migrated and migrated.get("bpm") is not None:
        session_state["multitrack_bpm"] = int(migrated.get("bpm"))


def multitrack_has_saved_backing(row: dict[str, Any]) -> bool:
    migrated = migrate_multitrack_session(row)
    return bool(
        str(migrated.get("backing_storage_ref") or "").strip()
        or str(migrated.get("backing_local_path") or "").strip()
    )


def seed_multitrack_backing_volume(session_state: dict[str, Any]) -> None:
    if "mt_backing_volume" in session_state:
        return
    session_state["mt_backing_volume"] = _normalize_mt_backing_volume(
        session_state.get("backing_volume"),
        default=0.75,
    )


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _session_state(st: Any | None) -> dict[str, Any] | None:
    if st is None:
        return None
    try:
        ss = st.session_state if hasattr(st, "session_state") else st
        return ss if isinstance(ss, dict) else None
    except Exception:
        return None


def _gather_key_fields(session_state: dict[str, Any]) -> dict[str, str]:
    try:
        from practice_log_state import gather_practice_log_keys

        return gather_practice_log_keys(session_state)
    except ImportError:
        return {}


def _gather_instrument(session_state: dict[str, Any]) -> tuple[str, str]:
    try:
        from practice_setup_globals import get_active_instrument, get_active_instrument_display_name

        family = str(get_active_instrument(session_state) or "").strip()
        display = str(get_active_instrument_display_name(session_state) or family).strip()
        return display, family
    except ImportError:
        instrument = str(session_state.get("instrument") or "").strip()
        return instrument, instrument


def catalog_row_to_history_payload(session: dict[str, Any]) -> dict[str, Any]:
    """Convert a canonical catalog row into legacy multitrack_history payload shape."""
    row = migrate_multitrack_session(session)
    tracks_meta: list[dict[str, Any]] = []
    for track in row.get("tracks") or []:
        if not isinstance(track, dict) or track.get("deleted"):
            continue
        if not is_real_multitrack_track(track):
            continue
        slot = str(track.get("slot") or "")
        if slot not in MULTITRACK_SLOTS:
            continue
        summary = track.get("analysis_summary") if isinstance(track.get("analysis_summary"), dict) else {}
        has_ref = bool(track.get("storage_ref") or track.get("local_path"))
        has_audio = bool(summary.get("has_audio") or has_ref)
        tracks_meta.append(
            {
                "slot": slot,
                "layer_name": str(track.get("name") or slot),
                "filename": str(track.get("name") or f"{slot.replace(' ', '_').lower()}.wav")[:200],
                "volume": float(summary.get("volume", 1.0)),
                "delay": float(summary.get("delay", 0.0)),
                "mute": bool(summary.get("mute", False)),
                "solo": bool(summary.get("solo", False)),
                "has_audio": has_audio,
                "audio_embedded": False,
            }
        )

    track_controls = session.get("track_controls")
    if not isinstance(track_controls, dict):
        track_controls = {}

    return {
        "version": 1,
        "workspace_id": row.get("workspace_id"),
        "saved_at": row.get("updated_at") or row.get("created_at"),
        "project_name": row.get("title"),
        "song_title": row.get("song"),
        "notes": row.get("notes"),
        "tracks": tracks_meta,
        "track_controls": track_controls,
        "embedded_tracks": {},
        "mixed_preview_b64": None,
        "session_bpm": row.get("bpm"),
        # The project's own identity travels with the load, so the working session takes
        # this project's song / key / tempo facts rather than keeping the previous ones.
        "recording_identity": dict(row.get("recording_identity") or {})
        if isinstance(row.get("recording_identity"), dict)
        else {},
        "activity_source_context": dict(row.get("activity_source_context") or {})
        if isinstance(row.get("activity_source_context"), dict)
        else {},
        "analysis_summary": row.get("analysis_summary"),
        "backing_settings": {
            k: row.get(k)
            for k in (
                "backing_volume",
                "backing_scope",
                "backing_single_section",
                "backing_multi_sections",
                "backing_loops",
                "backing_groove",
                "backing_meter",
                "backing_count_in_bars",
                "backing_use_monitor",
                "backing_include_in_mix",
                "backing_metronome",
                "backing_loop_section",
                "backing_scope_label",
                "backing_prepared_at",
            )
            if row.get(k) is not None or k in row
        },
    }


def build_multitrack_catalog_fields(
    session_state: dict[str, Any],
    *,
    project_name: str,
    notes: str = "",
    song_title: str = "",
    st: Any | None = None,
    key_fields: Mapping[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Build canonical multitrack_sessions fields from the live session (metadata only).

    ``key_fields`` (2026-12-13): the project's own key fields, used instead of the live sidebar's.
    Saving a workspace after the musician moved to another song or key must file it under the
    key it was recorded in, never the key now open.
    """
    payload, _build_err = build_multitrack_history_payload(
        session_state,
        project_name=project_name,
        notes=notes,
        song_title=song_title,
        st=st,
    )
    if not payload:
        return None

    key_fields = (
        {str(k): str(v or "") for k, v in key_fields.items()}
        if isinstance(key_fields, Mapping)
        else _gather_key_fields(session_state)
    )
    instrument, instrument_family = _gather_instrument(session_state)
    song = str(song_title or payload.get("song_title") or session_state.get("active_song_title") or "").strip()

    # What each layer was actually recorded with, rather than what the sidebar happens
    # to say now. Issue 62 already captures both of these as the layers arrive; until
    # now only the exported mix kept them, so a saved project relabelled every take
    # with the current instrument and lost the key each was played in.
    try:
        from multitrack_recording_identity import (
            layer_recording_keys,
            recorded_slot_instruments,
            recording_identity_for_export,
        )

        recording_identity = recording_identity_for_export(session_state)
        slot_instruments = recorded_slot_instruments(session_state)
        slot_keys = layer_recording_keys(session_state, list(slot_instruments.keys()))
    except Exception:
        recording_identity, slot_instruments, slot_keys = {}, {}, {}

    # What counts as "this session really recorded that slot".
    #
    # Not ``slot in slot_instruments``: layer_instrument_for_slot always answers, falling
    # back to the slot's default - "Sax / winds" reads as an alto saxophone whether or
    # not anyone chose it. Treating that as a stamp let a default overwrite a stored
    # Flute on re-save, which is the bug this whole change exists to stop. Only an
    # explicit instrument pick or a recorded-key stamp is evidence.
    try:
        from multitrack_layer_chords import LAYER_INSTRUMENT_KEY_PREFIX

        # MT-2: a pick that a project load merely restored (and nobody changed since) is the saved
        # value coming back, not new evidence about the take.
        _restored = session_state.get(RESTORED_CHART_PICKS_KEY)
        _restored = _restored if isinstance(_restored, dict) else {}
        chosen_slots = {
            slot for slot in MULTITRACK_SLOTS
            if str(session_state.get(f"{LAYER_INSTRUMENT_KEY_PREFIX}{slot}") or "").strip()
            and str(session_state.get(f"{LAYER_INSTRUMENT_KEY_PREFIX}{slot}") or "").strip()
            != str(_restored.get(slot) or "").strip()
        }
    except Exception:
        chosen_slots = set()
    stamped_slots = chosen_slots | {s for s, k in (slot_keys or {}).items() if str(k or "").strip()}

    source_ctx = session_state.get("mt_activity_source_context")
    source_ctx = dict(source_ctx) if isinstance(source_ctx, dict) else {}

    tracks: list[dict[str, Any]] = []
    controls = payload.get("track_controls") if isinstance(payload.get("track_controls"), dict) else {}
    for row in payload.get("tracks") or []:
        if not isinstance(row, dict):
            continue
        slot = str(row.get("slot") or "")
        if slot not in MULTITRACK_SLOTS:
            continue
        ctrl = controls.get(slot) if isinstance(controls.get(slot), dict) else {}
        if not ctrl:
            layer_name = str(row.get("layer_name") or slot)
            ctrl = controls.get(layer_name) if isinstance(controls.get(layer_name), dict) else {}
        if not row.get("has_audio"):
            continue
        tracks.append(
            {
                "track_id": str(row.get("track_id") or "").strip() or new_track_id(),
                "slot": slot,
                "name": str(row.get("layer_name") or slot)[:120],
                # The recorded instrument, falling back to the sidebar only when this
                # layer was never stamped - never overriding a stamp with it.
                "instrument": str(
                    slot_instruments.get(slot)
                    or session_state.get("instrument")
                    or ""
                ).strip(),
                "recording_concert_key": str(slot_keys.get(slot) or "").strip(),
                "recording_written_key": str(
                    (key_fields or {}).get("written_key") or ""
                ).strip(),
                "recording_source_type": str(source_ctx.get("source_type") or "").strip(),
                "recording_source_id": str(source_ctx.get("source_id") or "").strip(),
                # MT-2: the take's measured timing and placement travel with the project, so a
                # reopened project is placed exactly as it was heard.
                "take_timing": _session_take_timing(session_state, slot),
                "chart_instrument": _session_chart_instrument(session_state, slot),
                _IDENTITY_STAMPED: slot in stamped_slots,
                "role": slot,
                "duration_seconds": None,
                "local_path": None,
                "storage_ref": None,
                "playback_status": PLAYBACK_METADATA_ONLY if row.get("has_audio") else "",
                "analysis_summary": {
                    "volume": float(row.get("volume", ctrl.get("volume", 1.0))),
                    "delay": float(row.get("delay", ctrl.get("delay", 0.0))),
                    "mute": bool(row.get("mute", ctrl.get("mute", False))),
                    "solo": bool(row.get("solo", ctrl.get("solo", False))),
                    "has_audio": bool(row.get("has_audio")),
                },
            }
        )

    slot_controls: dict[str, dict[str, Any]] = {}
    for slot in MULTITRACK_SLOTS:
        ctrl = controls.get(slot) if isinstance(controls.get(slot), dict) else {}
        if not ctrl:
            layer_name = str(session_state.get(f"mt_name_{slot}") or slot)
            ctrl = controls.get(layer_name) if isinstance(controls.get(layer_name), dict) else {}
        slot_controls[slot] = {
            "volume": float(session_state.get(f"mt_vol_{slot}", ctrl.get("volume", 1.0))),
            "delay": float(session_state.get(f"mt_delay_{slot}", ctrl.get("delay", 0.0))),
            "mute": bool(session_state.get(f"mt_mute_{slot}", ctrl.get("mute", False))),
            "solo": bool(session_state.get(f"mt_solo_{slot}", ctrl.get("solo", False))),
        }

    try:
        from studio_history_cloud import active_workspace_id

        workspace_id = active_workspace_id(st=st)
    except ImportError:
        workspace_id = "daniel"

    try:
        from multitrack_project_tempo import project_tempo_unknown

        _tempo_unknown = project_tempo_unknown(session_state)
    except ImportError:
        _tempo_unknown = False
    # A loaded project that never stored a tempo keeps "unknown" until the musician sets one:
    # the stand-in the control shows is not written into the project as if it were true.
    bpm = None if _tempo_unknown else (
        payload.get("session_bpm") or session_state.get("multitrack_bpm") or session_state.get("backing_track_bpm")
    )
    backing_fields = gather_multitrack_backing_fields(session_state)
    try:
        from multitrack_mixer_state import gather_multitrack_transport_fields

        transport_fields = gather_multitrack_transport_fields(session_state)
    except ImportError:
        transport_fields = {}

    return {
        "workspace_id": workspace_id,
        "title": str(payload.get("project_name") or project_name or "Multitrack session").strip()[:120],
        "activity_source_context": dict(session_state.get("mt_activity_source_context") or {}),
        "recording_identity": dict(recording_identity),
        "song": song,
        "instrument": instrument,
        "instrument_family": instrument_family,
        "practice_concert_key": str(key_fields.get("practice_concert_key") or key_fields.get("display_key") or "").strip(),
        "written_key": str(key_fields.get("written_key") or "").strip(),
        "shape_key": str(key_fields.get("guitar_shape_key") or "").strip(),
        "original_key": str(key_fields.get("original_key") or "").strip(),
        "bpm": bpm,
        "tracks": tracks,
        "track_controls": slot_controls,
        "mix_storage_ref": None,
        "mix_local_path": None,
        **backing_fields,
        **transport_fields,
        "analysis_summary": payload.get("analysis_summary") if isinstance(payload.get("analysis_summary"), dict) else {},
        "notes": str(notes or payload.get("notes") or "").strip()[:2000],
    }


#: Marks a track built from a slot the musician really recorded in this session, so the
#: merge can tell a fresh stamp from a fallback. Never stored: migrate_track_entry
#: rebuilds the row from known fields and drops anything else.
_IDENTITY_STAMPED = "_identity_stamped"


def _merge_track_ids(fields: dict[str, Any], existing_session: dict[str, Any] | None) -> None:
    if not existing_session:
        return
    by_slot: dict[str, str] = {}
    by_slot_track: dict[str, dict[str, Any]] = {}
    for track in existing_session.get("tracks") or []:
        if isinstance(track, dict):
            slot = str(track.get("slot") or "")
            tid = str(track.get("track_id") or "")
            if slot and tid:
                by_slot[slot] = tid
            if slot:
                by_slot_track[slot] = track
    for track in fields.get("tracks") or []:
        if not isinstance(track, dict):
            continue
        slot = str(track.get("slot") or "")
        if slot in by_slot:
            track["track_id"] = by_slot[slot]
        existing = by_slot_track.get(slot)
        if not isinstance(existing, dict):
            continue
        for key in ("local_path", "storage_ref", "playback_status"):
            if not track.get(key) and existing.get(key):
                track[key] = existing.get(key)
        # Recorded identity belongs to the take, not to the save. Re-saving a resumed
        # project in a fresh session has no stamps for layers nobody re-recorded, and
        # the instrument would otherwise fall back to whatever the sidebar says now -
        # relabelling a flute take as piano. So the stored value wins unless this slot
        # was actually re-recorded in this session.
        stamped = bool(track.get(_IDENTITY_STAMPED))
        for key in ("instrument", "recording_concert_key", "recording_written_key",
                    "recording_source_type", "recording_source_id"):
            if existing.get(key) and (not stamped or not track.get(key)):
                track[key] = existing.get(key)
        # MT-2: every take that lands in a session gets a timing record (measured, upload or
        # compatibility), so a slot with none here was not re-recorded in this session and keeps the
        # timing it was saved with.
        if not track.get("take_timing") and existing.get("take_timing"):
            track["take_timing"] = copy.deepcopy(existing.get("take_timing"))
        if not track.get("chart_instrument") and existing.get("chart_instrument"):
            track["chart_instrument"] = existing.get("chart_instrument")


def _session_take_timing(session_state: dict[str, Any], slot: str) -> dict[str, Any]:
    try:
        from multitrack_live_recorder import take_timing

        return take_timing(session_state, slot)
    except Exception:
        return {}


#: ``{slot: pick}`` restored by a project load, so a re-save can tell it from a pick made since.
RESTORED_CHART_PICKS_KEY = "_mt_restored_chart_picks"


def _session_chart_instrument(session_state: dict[str, Any], slot: str) -> str:
    """The musician's explicit "Chart this layer for" pick for this slot, or "" (default)."""
    try:
        from multitrack_layer_chords import LAYER_INSTRUMENT_KEY_PREFIX, layer_instrument_options

        chosen = str(session_state.get(f"{LAYER_INSTRUMENT_KEY_PREFIX}{slot}") or "").strip()
        return chosen if chosen in layer_instrument_options() else ""
    except Exception:
        return ""


def restore_chart_instruments_from_row(
    session_state: dict[str, Any],
    row: dict[str, Any],
    *,
    only_missing: bool = False,
    slots: Any = None,
) -> int:
    """MT-2: put each saved "Chart this layer for" pick back. Returns how many were restored.

    Must run before the selectors render (a pending project load, or the automatic restore at the
    top of the Multitrack page), like every other widget value a load restores. A saved value that
    is not one of the current options is skipped, leaving the slot's existing default.
    """
    try:
        from multitrack_layer_chords import LAYER_INSTRUMENT_KEY_PREFIX, layer_instrument_options

        options = set(layer_instrument_options())
    except Exception:
        return 0
    restored = 0
    picks = session_state.get(RESTORED_CHART_PICKS_KEY)
    picks = dict(picks) if isinstance(picks, dict) and only_missing else {}
    for track in (row or {}).get("tracks") or []:
        if not isinstance(track, dict) or track.get("deleted"):
            continue
        slot = str(track.get("slot") or "")
        if slot not in MULTITRACK_SLOTS or (slots is not None and slot not in slots):
            continue
        value = str(track.get("chart_instrument") or "").strip()
        if not value or value not in options:
            continue
        key = f"{LAYER_INSTRUMENT_KEY_PREFIX}{slot}"
        if only_missing and str(session_state.get(key) or "").strip():
            continue
        session_state[key] = value
        picks[slot] = value
        restored += 1
    session_state[RESTORED_CHART_PICKS_KEY] = picks
    return restored


def restore_take_timing_from_row(session_state: dict[str, Any], row: dict[str, Any], *, only_missing: bool = False) -> int:
    """MT-2: put each saved take's timing back. Returns how many slots got timing.

    A full project load replaces the whole record (``only_missing=False``): timing left from the
    previous workspace would otherwise describe a different take. The automatic restore of missing
    layers fills only slots with no timing of their own.
    """
    try:
        from multitrack_live_recorder import TAKE_TIMING_KEY
    except ImportError:
        TAKE_TIMING_KEY = "mt_take_timing"  # type: ignore[misc]
    saved: dict[str, dict[str, Any]] = {}
    for track in (row or {}).get("tracks") or []:
        if not isinstance(track, dict) or track.get("deleted"):
            continue
        slot = str(track.get("slot") or "")
        timing = track.get("take_timing")
        if slot in MULTITRACK_SLOTS and isinstance(timing, dict) and timing:
            saved[slot] = copy.deepcopy(timing)
    store = session_state.get(TAKE_TIMING_KEY)
    if only_missing:
        store = store if isinstance(store, dict) else {}
        added = 0
        for slot, timing in saved.items():
            if not store.get(slot):
                store[slot] = timing
                added += 1
        session_state[TAKE_TIMING_KEY] = store
        return added
    session_state[TAKE_TIMING_KEY] = saved
    return len(saved)


def _merge_track_refs(fields: dict[str, Any], existing_session: dict[str, Any] | None) -> None:
    """Preserve durable layer refs when re-saving without live session bytes."""
    _merge_track_ids(fields, existing_session)


def _track_has_durable_ref(track: dict[str, Any]) -> bool:
    return bool(str(track.get("storage_ref") or "").strip() or str(track.get("local_path") or "").strip())


def _catalog_track_is_playable(
    track: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> bool:
    """True when layer audio was saved durably (refs) or is locally playable."""
    if _track_has_durable_ref(track):
        return True
    ws = str(session_workspace or "daniel")
    return track_playback_status(track, session_workspace=ws, st=st) == PLAYBACK_PLAYABLE


def _catalog_track_audio_missing(
    track: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> bool:
    """True when metadata says audio exists but no durable ref/playable file."""
    if _catalog_track_is_playable(track, session_workspace=session_workspace, st=st):
        return False
    summary = track.get("analysis_summary") if isinstance(track.get("analysis_summary"), dict) else {}
    return bool(summary.get("has_audio"))


def _saved_slot_audio_matcher(
    previous_session: dict[str, Any] | None, *, st: Any | None = None
) -> Callable[[str, bytes], bool]:
    """True when ``data`` IS the previous project's own saved recording for ``slot``."""
    prev = previous_session if isinstance(previous_session, dict) else {}
    by_slot = {
        str(t.get("slot") or ""): t for t in (prev.get("tracks") or []) if isinstance(t, dict)
    }
    ctx = {"workspace_id": str(prev.get("workspace_id") or ""), "multitrack_id": ""}

    def _belongs(slot: str, data: bytes) -> bool:
        track = by_slot.get(str(slot))
        if not isinstance(track, dict):
            return False                         # the project has no recording in that slot
        try:
            from media_storage import load_track_audio

            saved, _err = load_track_audio(track, session=ctx, st=st)
        except Exception:
            saved = None
        if not saved:
            return True                          # cannot tell: leave it with that project
        return bytes(saved) == bytes(data)

    return _belongs


def _refile_drafts_into_saved_project(
    session_state: dict[str, Any],
    previous_identity: dict[str, str] | None,
    previous_session: dict[str, Any] | None,
    *,
    stored_slots: set[str] | None = None,
    st: Any | None = None,
) -> None:
    """The takes were saved into a different project than the one their drafts are filed under."""
    if not previous_identity:
        return
    try:
        from multitrack_draft_store import refile_drafts_after_save

        report = refile_drafts_after_save(
            session_state,
            previous_identity,
            MULTITRACK_SLOTS,
            belongs_to_previous=(
                _saved_slot_audio_matcher(previous_session, st=st) if previous_session else None
            ),
            stored_slots=stored_slots,
            st=st,
        )
        session_state["_mt_last_draft_refile"] = report
    except Exception as exc:
        session_state["_mt_last_draft_refile"] = {"error": f"{type(exc).__name__}: {str(exc)[:120]}"}


def _track_ref_is_own(track: dict[str, Any], multitrack_id: str) -> bool:
    """The track's stored audio lives in THIS project's own folder (local or cloud)."""
    mid = str(multitrack_id or "").strip()
    if not mid:
        return False
    own = f"multitrack/{mid}/"
    local = str(track.get("local_path") or "")
    ref = str(track.get("storage_ref") or "")
    return (bool(local) and own in local) or (bool(ref) and own in ref)


def _persist_session_tracks(
    st: Any | None,
    session_state: dict[str, Any],
    multitrack_id: str,
    fields: dict[str, Any],
    *,
    shared_refs: frozenset[str] = frozenset(),
) -> dict[str, Any]:
    """Upload each live layer blob to durable storage; update track refs on fields.

    ``shared_refs``: files OTHER projects point at. A project saved as new before 12-06 could point
    at its original's file; writing this project's take over that file would change the other
    project, so such a take goes to a new file and the old one stays where it is.
    """
    mid = str(multitrack_id or "").strip()
    ws = str(fields.get("workspace_id") or "daniel").strip()
    mt_tracks = session_state.get("mt_tracks") if isinstance(session_state.get("mt_tracks"), dict) else {}
    filenames = session_state.get("mt_track_filenames") if isinstance(session_state.get("mt_track_filenames"), dict) else {}
    updated_tracks: list[dict[str, Any]] = []

    for track in fields.get("tracks") or []:
        if not isinstance(track, dict):
            continue
        slot = str(track.get("slot") or "")
        tid = str(track.get("track_id") or "").strip() or new_track_id()
        track["track_id"] = tid
        audio = resolve_multitrack_slot_bytes(session_state, slot)
        inherited: tuple[Any, Any] | None = None
        if not audio and _track_has_durable_ref(track) and not _track_ref_is_own(track, mid):
            # Save as a new project with this layer not loaded in the session: the row would point
            # at the ORIGINAL project's file, and re-recording that layer there would then change
            # this project too. Give this project its own copy.
            inherited = (track.get("local_path"), track.get("storage_ref"))
            try:
                from media_storage import load_track_audio

                audio, _err = load_track_audio(
                    track, session={"workspace_id": ws, "multitrack_id": ""}, st=st
                )
            except Exception:
                audio = None
            if audio:
                track["local_path"] = None
                track["storage_ref"] = None
        if not audio:
            summary = track.get("analysis_summary") if isinstance(track.get("analysis_summary"), dict) else {}
            if _track_has_durable_ref(track):
                track["playback_status"] = track.get("playback_status") or PLAYBACK_PLAYABLE
                summary["has_audio"] = True
            else:
                summary["has_audio"] = False
                track["playback_status"] = ""
            track["analysis_summary"] = summary
            updated_tracks.append(track)
            continue
        filename = str(filenames.get(slot) or f"{slot.replace(' ', '_').lower()}.wav")
        if shared_refs and any(f"multitrack/{mid}/{tid}" in ref for ref in shared_refs):
            tid = new_track_id()
            track["track_id"] = tid
        store = persist_track_audio(
            st,
            mid,
            tid,
            bytes(audio),
            filename=filename,
            workspace_id=ws,
        )
        if store.get("local_path"):
            track["local_path"] = store.get("local_path")
        if store.get("storage_ref"):
            track["storage_ref"] = store.get("storage_ref")
        if inherited and not track.get("local_path") and not track.get("storage_ref"):
            # The copy could not be stored: keep pointing at the audio rather than losing it.
            track["local_path"], track["storage_ref"] = inherited
        track["cloud_verified"] = bool(store.get("cloud_verified"))
        track["playback_status"] = store.get("playback_status") or PLAYBACK_METADATA_ONLY
        if store.get("storage_error"):
            track["storage_error"] = store.get("storage_error")
        summary = track.get("analysis_summary") if isinstance(track.get("analysis_summary"), dict) else {}
        summary["has_audio"] = True
        track["analysis_summary"] = summary
        updated_tracks.append(track)

    fields["tracks"] = updated_tracks
    return fields


def _persist_session_backing(
    st: Any | None,
    session_state: dict[str, Any],
    multitrack_id: str,
    fields: dict[str, Any],
    *,
    audio: bytes | None = None,
    existing_session: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Upload prepared monitor backing to durable storage; update refs on fields."""
    mid = str(multitrack_id or "").strip()
    ws = str(fields.get("workspace_id") or "daniel").strip()
    data = audio if isinstance(audio, (bytes, bytearray)) and audio else None
    if data is None:
        data = resolve_multitrack_backing_bytes(
            session_state,
            mid,
            existing_session=existing_session,
            workspace_id=ws,
        )
    versions = _known_backing_versions(session_state, mid, fields, existing_session)
    if not data:
        if fields.get("backing_prepared_at"):
            fields["backing_playback_status"] = PLAYBACK_METADATA_ONLY
        _persist_referenced_backing_versions(st, session_state, mid, ws, fields, versions)
        return fields

    # MT-2: stored under its own fingerprint, so this preparation never overwrites another one - in
    # particular not the backing.wav of a project saved before MT-2.
    data_fp = ""
    try:
        from multitrack_backing_versions import fingerprint as _backing_fp

        data_fp = _backing_fp(data)
    except ImportError:
        pass
    store = persist_backing_audio(st, mid, bytes(data), workspace_id=ws, version_fp=data_fp)
    _record_backing_upload_diag(session_state, store)
    if store.get("local_path"):
        fields["backing_local_path"] = store.get("local_path")
    if store.get("storage_ref"):
        fields["backing_storage_ref"] = store.get("storage_ref")
        fields["backing_cloud_verified"] = bool(store.get("cloud_verified"))
    elif fields.get("backing_prepared_at"):
        fields.pop("backing_storage_ref", None)
    if not fields.get("backing_prepared_at"):
        fields["backing_prepared_at"] = _utc_now_iso()
    fields["backing_playback_status"] = store.get("playback_status") or (
        PLAYBACK_PLAYABLE if store.get("ok") else PLAYBACK_UPLOAD_FAILED
    )
    err = str(store.get("cloud_error") or store.get("storage_error") or store.get("error") or "").strip()
    fields["backing_storage_error"] = err
    if store.get("ok"):
        session_state["multitrack_backing_music_wav"] = bytes(data)
        if data_fp:
            fields["backing_fp"] = data_fp
            versions[data_fp] = _version_refs(store, fields.get("backing_prepared_at"))
    _persist_referenced_backing_versions(st, session_state, mid, ws, fields, versions)
    return fields


def _version_refs(store: dict[str, Any], prepared_at: Any = None) -> dict[str, Any]:
    return {
        "local_path": store.get("local_path") or None,
        "storage_ref": store.get("storage_ref") or None,
        "cloud_verified": bool(store.get("cloud_verified")),
        "playback_status": str(store.get("playback_status") or ""),
        "prepared_at": str(prepared_at or _utc_now_iso()),
    }


def _known_backing_versions(
    session_state: dict[str, Any],
    mid: str,
    fields: dict[str, Any],
    existing_session: dict[str, Any] | None,
) -> dict[str, dict[str, Any]]:
    """Every stored version this project already has. Nothing is ever dropped from this list.

    The session's record of a loaded project's versions counts only for that same project: another
    project's files are copied into this one when needed, never referenced across projects.
    """
    versions: dict[str, dict[str, Any]] = {}
    for source in (
        (existing_session or {}).get("backing_versions"),
        fields.get("backing_versions"),
    ):
        if isinstance(source, dict):
            versions.update({str(k): dict(v) for k, v in source.items() if isinstance(v, dict)})
    try:
        from multitrack_backing_versions import PROJECT_VERSIONS_KEY, PROJECT_VERSIONS_MID_KEY

        if str(session_state.get(PROJECT_VERSIONS_MID_KEY) or "") == mid:
            known = session_state.get(PROJECT_VERSIONS_KEY)
            if isinstance(known, dict):
                for fp, refs in known.items():
                    if isinstance(refs, dict):
                        versions.setdefault(str(fp), dict(refs))
    except ImportError:
        pass
    return versions


def _persist_referenced_backing_versions(
    st: Any | None,
    session_state: dict[str, Any],
    mid: str,
    ws: str,
    fields: dict[str, Any],
    versions: dict[str, dict[str, Any]],
) -> None:
    """MT-2: store every backing a saved take was recorded with, if this project lacks it yet."""
    try:
        from multitrack_backing_versions import (
            PROJECT_VERSIONS_KEY,
            PROJECT_VERSIONS_MID_KEY,
            recorded_backing_fp,
            version_bytes,
        )
    except ImportError:
        return
    own = "/multitrack/" + mid + "/"
    wanted: list[str] = []
    for track in fields.get("tracks") or []:
        if not isinstance(track, dict) or track.get("deleted"):
            continue
        timing = track.get("take_timing") if isinstance(track.get("take_timing"), dict) else {}
        fp = recorded_backing_fp(timing)
        if fp and fp not in wanted:
            wanted.append(fp)
    missing: list[str] = []
    for fp in wanted:
        refs = versions.get(fp) or {}
        local = "/" + str(refs.get("local_path") or "")
        remote = str(refs.get("storage_ref") or "")
        if (own in local) or (remote and own in remote):
            continue
        data, _where = version_bytes(session_state, fp, st=st)
        if not data:
            missing.append(fp)
            continue
        store = persist_backing_audio(st, mid, bytes(data), workspace_id=ws, version_fp=fp)
        if store.get("ok"):
            versions[fp] = _version_refs(store)
        else:
            missing.append(fp)
    fields["backing_versions"] = versions
    if missing:
        fields["backing_versions_missing"] = missing
    else:
        fields.pop("backing_versions_missing", None)
    session_state[PROJECT_VERSIONS_KEY] = {k: dict(v) for k, v in versions.items()}
    session_state[PROJECT_VERSIONS_MID_KEY] = mid


def _merge_backing_refs(fields: dict[str, Any], existing_session: dict[str, Any] | None) -> None:
    """Preserve durable refs only when the live session has no newer prepared backing."""
    if not existing_session:
        return
    if fields.get("backing_prepared_at") and str(fields.get("backing_prepared_at")) >= str(
        existing_session.get("backing_prepared_at") or ""
    ):
        return
    for key in ("backing_storage_ref", "backing_local_path", "backing_prepared_at", "backing_playback_status"):
        if not fields.get(key) and existing_session.get(key):
            fields[key] = existing_session.get(key)


def persist_prepared_multitrack_backing(
    session_state: dict[str, Any],
    monitor_wav: bytes,
    *,
    st: Any | None = None,
    scope_label: str = "",
) -> tuple[bool, str]:
    """Store prepared backing in session; update active catalog project when one is loaded."""
    # 12-14: a link to a project this workspace was detached from (a new song / key session) is
    # not "the project that is loaded" - never write this workspace's backing into it.
    try:
        from multitrack_session_context import guard_detached_project_link, guard_save_target

        guard_detached_project_link(session_state, where="prepare_backing")
        guard_save_target(session_state, st=st, where="prepare_backing")
    except ImportError:
        pass
    # MT-2: a layer recorded against the backing being replaced keeps that exact audio.
    try:
        from multitrack_backing_versions import retain_current_before_replacing

        retain_current_before_replacing(session_state)
    except ImportError:
        pass
    session_state["multitrack_backing_music_wav"] = monitor_wav
    session_state["mt_backing_prepared_at"] = _utc_now_iso()
    if scope_label:
        session_state["mt_backing_scope"] = scope_label

    active_mid = active_catalog_multitrack_id(session_state)
    if not active_mid:
        session_state.pop("_mt_loaded_backing_project_id", None)
        return True, "session_only"

    catalog = load_media_catalog(st=st)
    rows = catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    existing: dict[str, Any] | None = None
    for row in rows:
        if isinstance(row, dict) and str(row.get("multitrack_id") or "") == active_mid:
            existing = migrate_multitrack_session(row)
            break

    fields = gather_multitrack_backing_fields(session_state)
    if existing:
        fields = {**existing, **fields, "updated_at": _utc_now_iso()}
    else:
        fields["updated_at"] = _utc_now_iso()
    fields = _persist_session_backing(
        st,
        session_state,
        active_mid,
        fields,
        audio=monitor_wav,
        existing_session=existing,
    )
    row = update_multitrack_session(st, active_mid, fields)
    if not row:
        return False, "catalog_update_failed"
    session_state[_LAST_CATALOG_MULTITRACK_KEY] = active_mid
    session_state[_ACTIVE_CATALOG_MULTITRACK_KEY] = active_mid
    return True, "updated_project"


def save_multitrack_session_with_notes(
    session_state: dict[str, Any],
    *,
    project_name: str,
    notes: str = "",
    song_title: str = "",
    st: Any | None = None,
    save_mode: str = "auto",
    key_fields: Mapping[str, Any] | None = None,
    drafts_filed_under: Mapping[str, str] | None = None,
) -> tuple[bool, str, str]:
    """Save current multitrack project to catalog; optionally mirror legacy cloud history.

    save_mode: auto | update | new

    ``key_fields`` / ``drafts_filed_under`` (2026-12-13): the workspace's own key fields and the
    identity its drafts were filed under, for a save made after the musician moved to another
    song or key (``multitrack_session_context``). Omitted, both are read from the live session.
    """
    # 12-14: a new song / key workspace was detached from the project it replaced; a link to that
    # project that came back by any other route than opening it must not turn this save into an
    # update of it. Saving the new workspace creates a new, independent project.
    try:
        from multitrack_session_context import guard_detached_project_link, guard_save_target

        guard_detached_project_link(session_state, where="save")
        # 12-14: and never into a project of another song or key, whatever the entry check did -
        # the link is dropped and this save creates a new project.
        before = active_catalog_multitrack_id(session_state)
        if guard_save_target(session_state, st=st, where="save",
                             key_fields=key_fields if isinstance(key_fields, Mapping) else None):
            # 12-17: a new project must not carry the name of the one it was kept out of.
            rows = load_media_catalog(st=st).get("multitrack_sessions") or []
            old = next((str(r.get("title") or "") for r in rows
                        if isinstance(r, dict) and str(r.get("multitrack_id") or "") == before), "")
            if old and str(project_name or "").strip() == old.strip():
                from multitrack_history import default_project_name

                project_name = default_project_name(session_state, song_title=song_title)
                # The name box is usually on the page already, so it takes the new name before it is drawn again.
                session_state["_mt_project_name_next"] = project_name
    except ImportError:
        pass
    fields = build_multitrack_catalog_fields(
        session_state,
        project_name=project_name,
        notes=notes,
        song_title=song_title,
        st=st,
        key_fields=key_fields,
    )
    if not fields:
        if not session_has_saveable_multitrack_content(session_state):
            return False, "", "nothing_to_save"
        try:
            from studio_history_cloud import active_workspace_id
        except ImportError:
            active_workspace_id = lambda *, st=None: "daniel"  # type: ignore[assignment]
        fields = {
            "workspace_id": active_workspace_id(st=st),
            "title": str(project_name or "Multitrack session").strip()[:120],
            "song": str(song_title or session_state.get("active_song_title") or "").strip(),
            "tracks": [],
            "track_controls": {},
            **gather_multitrack_backing_fields(session_state),
        }
        try:
            from multitrack_mixer_state import gather_multitrack_transport_fields

            fields.update(gather_multitrack_transport_fields(session_state))
        except ImportError:
            pass

    active_mid = active_catalog_multitrack_id(session_state)
    # Where this session's drafts are filed BEFORE the save: a save into another project takes
    # them along (refile_drafts_after_save below).
    try:
        from multitrack_draft_store import draft_identity as _draft_identity

        if isinstance(drafts_filed_under, Mapping) and drafts_filed_under:
            drafts_filed_under = {str(k): str(v) for k, v in drafts_filed_under.items()}
        else:
            drafts_filed_under = _draft_identity(session_state)
    except Exception:
        drafts_filed_under = None
    existing_session: dict[str, Any] | None = None
    shared_refs: set[str] = set()
    if active_mid:
        catalog = load_media_catalog(st=st)
        rows = catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
        for row in rows:
            if isinstance(row, dict) and str(row.get("multitrack_id") or "") == active_mid:
                existing_session = migrate_multitrack_session(row)
                break
        _merge_track_ids(fields, existing_session)
        _merge_backing_refs(fields, existing_session)
        try:
            from media_storage import multitrack_session_file_refs

            for other in rows:
                if isinstance(other, dict) and str(other.get("multitrack_id") or "") != active_mid:
                    shared_refs |= multitrack_session_file_refs(migrate_multitrack_session(other))
        except ImportError:
            pass

    save_title = str(fields.get("title") or project_name or "").strip()
    existing_title = str(existing_session.get("title") or "").strip() if existing_session else ""
    mode = str(save_mode or "auto").strip().lower()
    if mode == "new":
        save_as_new = True
    elif mode == "update":
        save_as_new = False
    else:
        save_as_new = bool(active_mid and existing_title and save_title and save_title != existing_title)

    if active_mid and not save_as_new:
        row = update_multitrack_session(st, active_mid, fields)
        if not row:
            row = add_multitrack_session(st, fields)
    else:
        row = add_multitrack_session(st, fields)

    mid = str(row.get("multitrack_id") or "")
    if mid:
        fields = _persist_session_tracks(
            st, session_state, mid, dict(row),
            shared_refs=frozenset(shared_refs) if mid == active_mid else frozenset(),
        )
        fields = _persist_session_backing(
            st,
            session_state,
            mid,
            fields,
            existing_session=existing_session if active_mid == mid else migrate_multitrack_session(dict(row)),
        )
        row = update_multitrack_session(st, mid, fields)
        try:
            from media_persistence import last_media_catalog_save_ok

            catalog_stored = bool(row) and last_media_catalog_save_ok()
        except ImportError:
            catalog_stored = bool(row)
        if not catalog_stored:
            # The library did not take it: nothing moves, and the session stays on what it had open.
            for key in (_LAST_CATALOG_MULTITRACK_KEY, _ACTIVE_CATALOG_MULTITRACK_KEY,
                        "multitrack_catalog_active_id"):
                if active_mid:
                    session_state[key] = active_mid
                else:
                    session_state.pop(key, None)
            return False, "", "catalog_save_failed"
        try:
            from multitrack_project_audio_restore import note_project_saved, record_project_save_status

            note_project_saved(session_state, mid)
            record_project_save_status(session_state, fields)
        except ImportError:
            pass
        session_state[_LAST_CATALOG_MULTITRACK_KEY] = mid
        session_state[_ACTIVE_CATALOG_MULTITRACK_KEY] = mid
        session_state["multitrack_catalog_active_id"] = mid
        try:
            # 12-14: the workspace is this project now, in the song + key it was saved in.
            from multitrack_session_context import bind_project

            bind_project(session_state, mid,
                         key_fields=key_fields if isinstance(key_fields, Mapping) else None)
        except ImportError:
            pass
        try:
            from multitrack_mixer_state import claim_reverb_for_project

            claim_reverb_for_project(session_state, mid)   # the reverb just saved is this project's
        except ImportError:
            pass
        if mid != active_mid:
            _refile_drafts_into_saved_project(
                session_state, drafts_filed_under, existing_session if active_mid else None,
                stored_slots={
                    str(t.get("slot") or "") for t in (fields.get("tracks") or [])
                    if isinstance(t, dict) and _track_ref_is_own(t, mid)
                },
                st=st,
            )

    legacy_ok, legacy_key, legacy_err = (False, "", "cloud_disabled")
    try:
        from studio_history_cloud import cloud_enabled
        from multitrack_history import save_multitrack_to_history

        if cloud_enabled():
            legacy_ok, legacy_key, legacy_err = save_multitrack_to_history(
                session_state,
                project_name=project_name,
                notes=notes,
                song_title=song_title,
                st=st,
            )
            if legacy_ok and legacy_key and mid:
                update_multitrack_session(st, mid, {"legacy_item_key": legacy_key, "updated_at": _utc_now_iso()})
    except ImportError:
        pass

    if mid:
        return True, mid, legacy_err if not legacy_ok else ""
    return False, "", "catalog_save_failed"


def migrate_legacy_multitrack_history(*, st: Any | None = None) -> int:
    """Import legacy multitrack_history saved_items into the media catalog once per session."""
    ss = _session_state(st)
    if ss is not None and ss.get(_MIGRATION_FLAG):
        return 0

    rows, _err = list_multitrack_history(st=st)
    if not rows:
        if ss is not None:
            ss[_MIGRATION_FLAG] = True
        return 0

    catalog = load_media_catalog(st=st)
    existing = catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    known_legacy = {
        str(r.get("legacy_item_key") or "")
        for r in existing
        if isinstance(r, dict) and str(r.get("legacy_item_key") or "").strip()
    }
    known_ids = {str(r.get("multitrack_id") or "") for r in existing if isinstance(r, dict)}

    imported: list[dict[str, Any]] = []
    for row in rows:
        if not isinstance(row, dict):
            continue
        item_key = str(row.get("item_key") or "").strip()
        if item_key and item_key in known_legacy:
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        merged = {**payload, "item_key": item_key}
        migrated = migrate_multitrack_session(merged)
        mid = str(migrated.get("multitrack_id") or "")
        if mid in known_ids:
            continue
        if item_key:
            migrated["legacy_item_key"] = item_key
        if payload.get("track_controls"):
            migrated["track_controls"] = payload.get("track_controls")
        imported.append(migrated)
        known_ids.add(mid)

    if not imported:
        if ss is not None:
            ss[_MIGRATION_FLAG] = True
        return 0

    catalog["multitrack_sessions"] = list(existing) + imported
    save_media_catalog(catalog, st=st)
    if ss is not None:
        ss[_MIGRATION_FLAG] = True
    return len(imported)


def list_catalog_multitrack_sessions(*, st: Any | None = None) -> tuple[list[dict[str, Any]], str | None]:
    migrate_legacy_multitrack_history(st=st)
    catalog = load_media_catalog(st=st)
    visible = normalize_multitrack_sessions(
        catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    )
    rows: list[dict[str, Any]] = []
    for session in visible:
        mid = str(session.get("multitrack_id") or "")
        if not mid:
            continue
        rows.append(
            {
                "item_key": mid,
                "title": session.get("title") or "Multitrack session",
                "updated_at": session.get("updated_at") or session.get("created_at"),
                "payload": session,
                "track_count": len(
                    real_multitrack_tracks(
                        session.get("tracks") if isinstance(session.get("tracks"), list) else []
                    )
                ),
                "storage_ref_count": sum(
                    1
                    for t in session.get("tracks") or []
                    if isinstance(t, dict) and not t.get("deleted") and t.get("storage_ref")
                ),
                "backing_storage_ref": str(session.get("backing_storage_ref") or "").strip() or None,
                "backing_playable": backing_playback_status(session, session_workspace=str(session.get("workspace_id") or "daniel"), st=st)
                == PLAYBACK_PLAYABLE,
            }
        )
    rows.sort(key=lambda r: str(r.get("updated_at") or ""), reverse=True)
    return rows, None


def multitrack_layer_status_counts(
    payload: dict[str, Any],
    *,
    session_workspace: str = "",
    st: Any | None = None,
) -> tuple[int, int]:
    """Return (playable_layers, missing_audio_layers) for saved project summary."""
    ws = str(session_workspace or payload.get("workspace_id") or "daniel")
    tracks = real_multitrack_tracks(payload.get("tracks") if isinstance(payload.get("tracks"), list) else [])
    playable = 0
    missing = 0
    for track in tracks:
        if _catalog_track_is_playable(track, session_workspace=ws, st=st):
            playable += 1
        elif _catalog_track_audio_missing(track, session_workspace=ws, st=st):
            missing += 1
    return playable, missing


def _backing_in_mix_words(payload: dict[str, Any]) -> str:
    """Owner 12-17: a backing track AVAILABLE in the project is not the same as one INCLUDED in the finished mix."""
    return ("backing track available · in the finished mix" if payload.get("backing_include_in_mix")
            else "backing track available · not in the finished mix")


def _multitrack_backing_summary_part(payload: dict[str, Any], *, session_workspace: str = "", st: Any | None = None) -> str:
    if multitrack_has_saved_backing(payload):
        return _backing_in_mix_words(payload)
    has_settings = bool(
        payload.get("backing_prepared_at")
        or payload.get("backing_volume") is not None
        or str(payload.get("backing_scope") or "").strip()
        or payload.get("backing_loops") is not None
    )
    if not has_settings:
        return ""
    if str(payload.get("backing_storage_ref") or "").strip() or str(payload.get("backing_local_path") or "").strip():
        return _backing_in_mix_words(payload)
    return "backing settings saved · backing audio missing"


def catalog_multitrack_row_summary(row: dict[str, Any]) -> str:
    """Status-only summary; title/song/timestamp are composed by the history list UI."""
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    ws = str(payload.get("workspace_id") or "daniel")
    playable, missing = multitrack_layer_status_counts(payload, session_workspace=ws)
    bits: list[str] = []
    try:
        # Song source logo + each recorded instrument's icon (display only).
        from multitrack_icons import project_icon_strip

        strip = project_icon_strip(payload)
    except Exception:
        strip = ""
    if strip:
        bits.append(strip)
    if playable:
        bits.append(f"{playable} playable")
    if missing:
        bits.append(f"{missing} recorded layer(s) · audio missing")
    if not playable and not missing:
        bits.append("0 recorded layers")
    backing_part = _multitrack_backing_summary_part(payload, session_workspace=ws)
    if backing_part:
        bits.append(backing_part)
    # What the layers were actually recorded in. A project is never labelled with the
    # key the sidebar happens to show, a project whose layers disagree says so instead
    # of passing as a single-key one, and a row saved before identity existed says its
    # key is unknown rather than borrowing the project's Practice Key.
    try:
        from multitrack_project_discovery import (
            KEY_STATUS_MIXED,
            layer_key_lines,
            project_key_label,
            project_key_status,
        )

        bits.insert(0, project_key_label(payload))
        if project_key_status(payload)[0] == KEY_STATUS_MIXED:
            lines = layer_key_lines(payload)
            if lines:
                bits.append("; ".join(lines))
    except Exception:
        pass
    return " · ".join(bits)


def multitrack_session_stats(session: dict[str, Any], *, st: Any | None = None) -> dict[str, int]:
    row = migrate_multitrack_session(session)
    ws = str(row.get("workspace_id") or "daniel")
    tracks = real_multitrack_tracks(row.get("tracks") if isinstance(row.get("tracks"), list) else [])
    return {
        "track_count": len(tracks),
        "storage_ref_count": sum(1 for t in tracks if t.get("storage_ref")),
        "local_path_count": sum(1 for t in tracks if t.get("local_path")),
        "playable_count": sum(1 for t in tracks if track_playback_status(t, session_workspace=ws, st=st) == PLAYBACK_PLAYABLE),
        "metadata_only_count": sum(1 for t in tracks if track_playback_status(t, session_workspace=ws, st=st) == PLAYBACK_METADATA_ONLY),
    }


def clear_multitrack_page_snapshot_backing(session_state: dict[str, Any]) -> None:
    """Drop stale monitor backing bytes from the stored multitrack page snapshot only."""
    store = session_state.get("_studio_page_snapshots")
    if not isinstance(store, dict):
        return
    snap = store.get("multitrack")
    if not isinstance(snap, dict):
        return
    updated = dict(snap)
    updated.pop("multitrack_backing_music_wav", None)
    store["multitrack"] = updated


def _catalog_row_load_eligibility(row: dict[str, Any]) -> tuple[bool, str, dict[str, Any]]:
    """Return whether a catalog row can be applied and a short reason if not."""
    migrated = migrate_multitrack_session(row)
    mid = str(migrated.get("multitrack_id") or "").strip()
    if not mid:
        return False, "missing_multitrack_id", migrated
    payload = catalog_row_to_history_payload(migrated)
    has_tracks = bool(payload.get("tracks"))
    has_backing = multitrack_has_saved_backing(migrated) or bool(migrated.get("backing_prepared_at"))
    has_meta = bool(
        str(migrated.get("title") or "").strip()
        or str(migrated.get("notes") or "").strip()
        or str(migrated.get("song") or "").strip()
        or migrated.get("track_controls")
        or migrated.get("bpm") is not None
        or migrated.get("backing_volume") is not None
        or migrated.get("transport_loop_backing") is not None
        or migrated.get("transport_metronome") is not None
    )
    raw_tracks = migrated.get("tracks") if isinstance(migrated.get("tracks"), list) else []
    if has_tracks or has_backing or has_meta or raw_tracks:
        return True, "", migrated
    return False, "nothing_to_load", migrated


def apply_multitrack_catalog_ui_state(session_state: dict[str, Any], row: dict[str, Any]) -> None:
    """Restore Project Library form fields and active-project markers after load."""
    migrated = migrate_multitrack_session(row)
    mid = str(migrated.get("multitrack_id") or "").strip()
    title = str(migrated.get("title") or "").strip()
    notes = str(migrated.get("notes") or "").strip()
    if title:
        session_state["mt_history_save_name"] = title
    session_state["mt_history_save_notes"] = notes
    session_state["multitrack_history_loaded_notes"] = notes
    song = str(migrated.get("song") or "").strip()
    if song:
        session_state["active_song_title"] = song
        session_state["_mt_loaded_project_song"] = song
    if mid:
        session_state[_ACTIVE_CATALOG_MULTITRACK_KEY] = mid
        session_state[_LAST_CATALOG_MULTITRACK_KEY] = mid
        session_state["multitrack_catalog_active_id"] = mid
        session_state["mt_hist_active_item"] = mid
    # Issue 64 G26: bring back the key this project was recorded in, so a B flat take
    # does not reopen under the E minor the musician happened to be in. Only a key the
    # project's own layers attest to, committed the way a sidebar key change commits -
    # never written straight into session state, which the ownership and hydration rules
    # would either undo or let trample someone else's live key.
    # The project's own original key decides which key options the confirmation offers,
    # so a minor song is not offered major keys.
    _orig = str(migrated.get("original_key") or "").strip()
    if _orig:
        session_state["_mt_loaded_project_original_key"] = _orig
    try:
        from multitrack_project_key_restore import restore_practice_key_for_project

        restore_practice_key_for_project(session_state, migrated)
    except ImportError:
        pass
    # A freshly loaded project matches what is on disk. Stamping here is what makes a
    # later overdub register as an unsaved change rather than looking already-saved.
    # After the key commit, so restoring the key is never itself an "unsaved change".
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(session_state)
    except ImportError:
        pass
    # 2026-12-13: an opened project is a deliberate choice of song and key. The next Multitrack
    # check adopts it, rather than treating its song or its restored key as a reason to clear it.
    try:
        from multitrack_session_context import note_project_loaded

        note_project_loaded(session_state, mid)
    except ImportError:
        pass


def active_project_title(session_state: dict[str, Any], *, st: Any | None = None) -> str:
    """The stored title of the saved project open in this session, or "" when none is open.

    MT-2 D5: the Project name field's widget state can be dropped by Streamlit (a run that does not
    reach the Library panel removes it). It must then come back as the project's OWN name - an
    automatic "<song> - n layer(s) - <date>" name is for a genuinely new project only, and Save
    Changes would otherwise rename the user's project to it.
    """
    mid = str(
        session_state.get("multitrack_catalog_active_id")
        or session_state.get("_last_catalog_multitrack_id")
        or ""
    ).strip()
    if not mid:
        return ""
    try:
        catalog = load_media_catalog(st=st)
        rows = normalize_multitrack_sessions(
            catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
        )
    except Exception:
        return ""
    row = next((r for r in rows if str(r.get("multitrack_id") or "") == mid and not r.get("deleted")), None)
    return str((row or {}).get("title") or "").strip()


def loaded_multitrack_project_banner(session_state: dict[str, Any], *, st: Any | None = None) -> str:
    """Human-readable label for the currently loaded multitrack project."""
    mid = active_catalog_multitrack_id(session_state)
    if not mid:
        return ""
    catalog = load_media_catalog(st=st)
    rows = normalize_multitrack_sessions(
        catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    )
    row = next((r for r in rows if str(r.get("multitrack_id") or "") == mid), None)
    if not isinstance(row, dict):
        return f"Loaded project: {mid}"
    title = str(row.get("title") or "Multitrack session").strip()
    song = str(row.get("song") or "").strip()
    status = catalog_multitrack_row_summary({"payload": row, "title": title})
    parts = [f"Loaded project: {title}"]
    if song and song.lower() not in title.lower():
        parts.append(song)
    if status:
        parts.append(status)
    return " · ".join(parts)


def apply_catalog_multitrack_to_session(
    session_state: dict[str, Any],
    session: dict[str, Any],
    *,
    st: Any | None = None,
    load_audio: bool = True,
) -> tuple[bool, str]:
    """Restore multitrack metadata; optionally lazy-load track audio blobs."""
    eligible, reason, row = _catalog_row_load_eligibility(session)
    if not eligible:
        return False, reason

    # A legacy project has unknown source ownership; never borrow the current song.
    session_state["mt_activity_source_context"] = dict(row.get("activity_source_context") or {})
    session_state.pop("mt_activity_mix_snapshot", None)
    payload = catalog_row_to_history_payload(row)
    has_tracks = bool(payload.get("tracks"))
    has_backing = multitrack_has_saved_backing(row) or bool(row.get("backing_prepared_at"))

    mid = str(row.get("multitrack_id") or "")
    session_state.pop("multitrack_backing_music_wav", None)
    session_state.pop("_mt_loaded_backing_project_id", None)
    clear_multitrack_page_snapshot_backing(session_state)

    apply_multitrack_backing_fields(session_state, row)
    try:
        from multitrack_mixer_state import apply_multitrack_transport_fields

        apply_multitrack_transport_fields(session_state, row)
    except ImportError:
        pass
    apply_multitrack_history(session_state, payload)
    # Once more with the full row (and the row as it was passed in), so every tempo the
    # project itself stored is considered before a stand-in is used. Never the current
    # song's tempo; recorded layers are not touched.
    try:
        from multitrack_project_tempo import apply_loaded_project_tempo

        apply_loaded_project_tempo(session_state, row, session)
    except ImportError:
        pass
    row_controls = row.get("track_controls")
    if isinstance(row_controls, dict) and row_controls:
        session_state["mt_track_controls"] = copy.deepcopy(row_controls)
    apply_multitrack_catalog_ui_state(session_state, row)
    # MT-2: each take's measured timing and placement, so the project is placed as it was heard.
    restore_take_timing_from_row(session_state, row)
    restore_chart_instruments_from_row(session_state, row)
    try:
        from multitrack_mixer_state import sync_mixer_widgets_from_canonical

        sync_mixer_widgets_from_canonical(session_state)
    except ImportError:
        pass
    # 2026-12-03: the instrument picks and mixer values above are the project's own, restored after the
    # stamp in apply_multitrack_catalog_ui_state; stamp again so the page says "Saved", not "Unsaved changes".
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(session_state)
    except ImportError:
        pass
    if mid:
        session_state[_ACTIVE_CATALOG_MULTITRACK_KEY] = mid
        session_state[_LAST_CATALOG_MULTITRACK_KEY] = mid
        session_state["multitrack_catalog_active_id"] = mid

    loaded = 0
    missing = 0
    _mt_loaded_backing: bytes | None = None
    ws = str(row.get("workspace_id") or "daniel")
    if load_audio and has_tracks:
        if "mt_tracks" not in session_state or not isinstance(session_state.get("mt_tracks"), dict):
            session_state["mt_tracks"] = {slot: None for slot in MULTITRACK_SLOTS}

        for track in row.get("tracks") or []:
            if not isinstance(track, dict) or track.get("deleted"):
                continue
            if not is_real_multitrack_track(track):
                continue
            slot = str(track.get("slot") or "")
            if slot not in MULTITRACK_SLOTS:
                continue
            status = track_playback_status(track, session_workspace=ws, st=st)
            if not status:
                continue
            if status != PLAYBACK_PLAYABLE:
                if status == PLAYBACK_METADATA_ONLY:
                    missing += 1
                session_state["mt_tracks"][slot] = None
                continue
            audio, err = load_track_audio(track, session=row, st=st)
            if audio:
                session_state["mt_tracks"][slot] = audio
                loaded += 1
            else:
                session_state["mt_tracks"][slot] = None
                missing += 1
    elif not load_audio:
        session_state["_mt_catalog_metadata_only"] = True

    session_state.pop("_mt_catalog_metadata_only", None)

    backing_ref = str(row.get("backing_storage_ref") or "").strip()
    backing_local = str(row.get("backing_local_path") or "").strip()
    has_backing_meta = bool(row.get("backing_prepared_at") or backing_ref or backing_local)
    if load_audio and has_backing_meta:
        status = backing_playback_status(row, session_workspace=ws, st=st)
        if backing_ref or backing_local:
            audio, err = load_backing_audio(row, st=st)
            if audio:
                session_state["multitrack_backing_music_wav"] = audio
                session_state["_mt_loaded_backing_project_id"] = mid
                _record_backing_load_diag(session_state, status=PLAYBACK_PLAYABLE, byte_count=len(audio))
                _mt_loaded_backing = audio
            else:
                session_state.pop("multitrack_backing_music_wav", None)
                if mid:
                    session_state["_mt_loaded_backing_project_id"] = mid
                load_status = PLAYBACK_METADATA_ONLY if status == PLAYBACK_METADATA_ONLY else PLAYBACK_MISSING_FILE
                _record_backing_load_diag(session_state, status=load_status, error=err or "missing_file")
        elif row.get("backing_prepared_at"):
            session_state.pop("multitrack_backing_music_wav", None)
            if mid:
                session_state["_mt_loaded_backing_project_id"] = mid
            _record_backing_load_diag(session_state, status=PLAYBACK_METADATA_ONLY, error="no_backing_ref")
    elif mid:
        session_state["_mt_loaded_backing_project_id"] = mid

    session_state["_mt_session_backing_storage_ref"] = backing_ref
    # MT-2: where this project's stored backing versions are (downloaded only when a mix needs one).
    try:
        from multitrack_backing_versions import CHOICE_KEY, VERSIONS_KEY, register_project_versions

        session_state.pop(VERSIONS_KEY, None)
        session_state.pop(CHOICE_KEY, None)
        register_project_versions(session_state, row, loaded_backing=_mt_loaded_backing)
    except ImportError:
        pass
    try:
        from multitrack_project_load_trace import record_load_stage

        record_load_stage(
            session_state,
            "apply_catalog_complete",
            multitrack_id=mid,
            backing_ref=backing_ref,
            loaded_layers=loaded,
            missing_layers=missing,
        )
    except ImportError:
        pass

    if loaded:
        try:
            from multitrack_take_removal import clear_deliberately_empty

            clear_deliberately_empty(session_state)
        except ImportError:
            pass

    if not has_tracks and not (load_audio and has_backing_meta):
        return True, "metadata_only"
    if loaded == 0 and missing > 0:
        return True, "metadata_only"
    if missing:
        return True, f"loaded_{loaded}_missing_{missing}"
    return True, ""


def _record_multitrack_catalog_load_diag(
    session_state: dict[str, Any],
    *,
    requested_id: str,
    loaded_row: dict[str, Any] | None,
    ok: bool,
    message: str,
    snapshot_flushed: bool,
) -> None:
    """Legacy compact diag (also mirrored from project load trace)."""
    row = migrate_multitrack_session(loaded_row) if isinstance(loaded_row, dict) else {}
    mid = str(row.get("multitrack_id") or "")
    session_state["_mt_catalog_load_diag"] = {
        "requested_multitrack_id": str(requested_id or ""),
        "loaded_multitrack_id": mid,
        "active_catalog_multitrack_id": active_catalog_multitrack_id(session_state),
        "loaded_backing_storage_ref": str(row.get("backing_storage_ref") or ""),
        "session_backing_project_id": str(session_state.get("_mt_loaded_backing_project_id") or ""),
        "notes_loaded": str(row.get("notes") or session_state.get("mt_history_save_notes") or ""),
        "song_loaded": str(row.get("song") or ""),
        "backing_volume_loaded": session_state.get("mt_backing_volume"),
        "transport_loop_backing": session_state.get("mt_loop_backing"),
        "transport_metronome": session_state.get("mt_metronome_playback"),
        "transport_use_backing_monitor": session_state.get("mt_use_backing_monitor"),
        "track_controls_slots": sorted((session_state.get("mt_track_controls") or {}).keys())
        if isinstance(session_state.get("mt_track_controls"), dict)
        else [],
        "layer_count": sum(
            1 for v in (session_state.get("mt_tracks") or {}).values() if v
        )
        if isinstance(session_state.get("mt_tracks"), dict)
        else 0,
        "backing_bytes": len(session_state["multitrack_backing_music_wav"])
        if isinstance(session_state.get("multitrack_backing_music_wav"), (bytes, bytearray))
        else 0,
        "snapshot_flushed": snapshot_flushed,
        "ok": ok,
        "message": message,
    }


PENDING_CATALOG_LOAD_ID_KEY = "_pending_multitrack_project_load_id"
PENDING_CATALOG_LOAD_META_KEY = "_pending_multitrack_project_load_meta"


def queue_multitrack_project_catalog_load(
    session_state: dict[str, Any],
    multitrack_id: str,
    *,
    clicked_meta: dict[str, Any] | None = None,
) -> None:
    """Defer catalog load until the next rerun, before Project Library widgets render."""
    mid = str(multitrack_id or "").strip()
    if not mid:
        return
    session_state[PENDING_CATALOG_LOAD_ID_KEY] = mid
    if isinstance(clicked_meta, dict):
        session_state[PENDING_CATALOG_LOAD_META_KEY] = copy.deepcopy(clicked_meta)
    else:
        session_state.pop(PENDING_CATALOG_LOAD_META_KEY, None)


def apply_pending_multitrack_catalog_load(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
) -> tuple[bool, str]:
    """Apply a queued catalog load (must run before widget keys are instantiated)."""
    mid = session_state.pop(PENDING_CATALOG_LOAD_ID_KEY, None)
    meta = session_state.pop(PENDING_CATALOG_LOAD_META_KEY, None)
    if not mid:
        return False, ""
    mid = str(mid).strip()
    if not mid:
        return False, ""

    if isinstance(meta, dict):
        try:
            from multitrack_project_load_trace import begin_project_load_trace

            begin_project_load_trace(
                session_state,
                clicked_project_id=mid,
                clicked_project_title=str(meta.get("clicked_project_title") or ""),
                clicked_project_updated_at=str(meta.get("clicked_project_updated_at") or ""),
                payload_multitrack_id=str(meta.get("payload_multitrack_id") or mid),
            )
        except ImportError:
            pass

    try:
        ok, msg = load_multitrack_project_from_catalog(session_state, mid, st=st, load_audio=True)
    except Exception as exc:
        ok, msg = False, f"{exc.__class__.__name__}:{exc}"

    if ok:
        session_state["multitrack_catalog_active_id"] = mid
        session_state["_last_catalog_multitrack_id"] = mid
        session_state["mt_hist_active_item"] = mid
        try:
            from multitrack_history import FLASH_KEY as MT_FLASH_KEY

            if msg == "metadata_only":
                session_state[MT_FLASH_KEY] = (
                    "Loaded project metadata — track audio not stored for this session."
                )
            elif msg.startswith("loaded_"):
                session_state[MT_FLASH_KEY] = f"Loaded multitrack project ({msg.replace('_', ' ')})."
            else:
                session_state[MT_FLASH_KEY] = "Loaded multitrack project with audio."
            from multitrack_open_song import opened_song_note

            _song_note = opened_song_note(session_state)
            if _song_note:
                session_state[MT_FLASH_KEY] = f"{session_state[MT_FLASH_KEY]} {_song_note}"
        except ImportError:
            pass
        try:
            from music_persistent_state import force_save_music_state

            if st is not None:
                force_save_music_state(st, reason="history_load")
        except Exception:
            pass
    else:
        try:
            from multitrack_history import FLASH_KEY as MT_FLASH_KEY

            session_state[MT_FLASH_KEY] = f"Could not load project: {msg or 'unknown error'}"
        except ImportError:
            pass
    return ok, msg


def load_multitrack_project_from_catalog(
    session_state: dict[str, Any],
    multitrack_id: str,
    *,
    st: Any | None = None,
    load_audio: bool = True,
) -> tuple[bool, str]:
    """Reload catalog from cloud/disk and restore one saved multitrack project."""
    mid = str(multitrack_id or "").strip()
    row: dict[str, Any] | None = None
    ok = False
    msg = ""
    snapshot_flushed = False
    snapshot_restore_skipped = False
    layer_restore_skipped = False

    def _stage(name: str, **kw: Any) -> None:
        try:
            from multitrack_project_load_trace import record_load_stage

            record_load_stage(session_state, name, **kw)
        except ImportError:
            pass

    def _finalize() -> None:
        session_state["_mt_last_catalog_load_error"] = "" if ok else msg
        try:
            from multitrack_project_load_trace import finalize_project_load_trace

            finalize_project_load_trace(
                session_state,
                catalog_row=row,
                ok=ok,
                message=msg,
                snapshot_flushed=snapshot_flushed,
                snapshot_restore_skipped=snapshot_restore_skipped,
                layer_restore_skipped=layer_restore_skipped,
            )
        except Exception as exc:
            _stage("finalize_trace_error", error=str(exc))
            try:
                _record_multitrack_catalog_load_diag(
                    session_state,
                    requested_id=mid,
                    loaded_row=row,
                    ok=ok,
                    message=msg or str(exc),
                    snapshot_flushed=snapshot_flushed,
                )
            except Exception:
                pass

    if not mid:
        msg = "missing_multitrack_id"
        _stage("error", reason=msg)
        _finalize()
        return False, msg

    try:
        _stage("catalog_reload_start", requested_id=mid)
        catalog = load_media_catalog(st=st)
        rows = normalize_multitrack_sessions(
            catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
        )
        row = next((r for r in rows if str(r.get("multitrack_id") or "") == mid), None)
        _stage(
            "catalog_reload_done",
            requested_id=mid,
            found=isinstance(row, dict),
            visible_row_count=len(rows),
        )
        if not isinstance(row, dict):
            msg = "not_found"
            _stage("error", reason=msg)
            return False, msg

        eligible, eligibility_reason, migrated = _catalog_row_load_eligibility(row)
        _stage(
            "row_selected",
            multitrack_id=str(migrated.get("multitrack_id") or ""),
            title=str(migrated.get("title") or ""),
            song=str(migrated.get("song") or ""),
            eligible=eligible,
            reason=eligibility_reason,
        )
        if not eligible:
            msg = eligibility_reason or "invalid_row"
            _stage("error", reason=msg)
            return False, msg

        try:
            from multitrack_session_persistence import reset_multitrack_working_session

            reset_multitrack_working_session(session_state)
            _stage("reset_working_session")
        except Exception as exc:
            _stage("reset_working_session_error", error=str(exc))
            try:
                from multitrack_history import clear_multitrack_widget_keys

                clear_multitrack_widget_keys(session_state)
            except ImportError:
                pass

        _stage("apply_catalog_start", multitrack_id=mid)
        try:
            ok, msg = apply_catalog_multitrack_to_session(session_state, row, st=st, load_audio=load_audio)
            _stage("apply_catalog_done", ok=ok, message=msg)
        except Exception as exc:
            ok = False
            msg = f"apply_exception:{exc.__class__.__name__}:{exc}"
            _stage("apply_catalog_exception", error=msg)
            return False, msg

        if ok:
            session_state["_mt_skip_snapshot_restore_count"] = 3
            session_state["_mt_skip_layer_restore_count"] = 3
            snapshot_restore_skipped = True
            layer_restore_skipped = True
            _stage("set_skip_restore_counters", count=3)
            try:
                from multitrack_mixer_state import (
                    prepare_multitrack_transport_widgets,
                    sync_mixer_widgets_from_canonical,
                )

                sync_mixer_widgets_from_canonical(session_state)
                prepare_multitrack_transport_widgets(session_state)
                _stage("mixer_transport_sync_done")
            except Exception as exc:
                _stage("mixer_transport_sync_error", error=str(exc))
            try:
                from studio_page_persistence import save_page_snapshot

                save_page_snapshot(session_state, "multitrack")
                snapshot_flushed = True
                session_state["_mt_workspace_snapshot_saved_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                _stage("save_page_snapshot", page="multitrack")
            except Exception as exc:
                _stage("save_page_snapshot_error", error=str(exc))
            try:
                from studio_page_persistence import flush_current_page_snapshot

                flush_current_page_snapshot(session_state)
                snapshot_flushed = True
                _stage("flush_current_page_snapshot")
            except Exception as exc:
                _stage("flush_snapshot_error", error=str(exc))
            # 12-06: the "this is what is saved" stamps above are taken before the project's audio is in
            # the session (measured: the stamp held "Piano / Keys:0", the session the Piano take), so every
            # reopened project read as changed and the next Open asked about changes it never had. Now
            # the session IS the saved project: stamp it here.
            try:
                from multitrack_work_state import mark_project_saved

                mark_project_saved(session_state)
                _stage("work_stamp_after_load")
            except Exception as exc:
                _stage("work_stamp_after_load_error", error=str(exc))
        _stage("load_complete", ok=ok, message=msg)
        return ok, msg
    finally:
        _finalize()


def delete_catalog_multitrack_session(multitrack_id: str, *, st: Any | None = None) -> tuple[bool, str]:
    mid = str(multitrack_id or "").strip()
    if not mid:
        return False, "missing_multitrack_id"
    catalog = load_media_catalog(st=st)
    rows = catalog.get("multitrack_sessions") if isinstance(catalog.get("multitrack_sessions"), list) else []
    existing = next((r for r in rows if isinstance(r, dict) and str(r.get("multitrack_id") or "") == mid), None)
    if isinstance(existing, dict):
        # Audio another saved project still points at is not this project's to delete.
        in_use: set[str] = set()
        for other in rows:
            if not isinstance(other, dict) or str(other.get("multitrack_id") or "") == mid:
                continue
            try:
                from media_storage import multitrack_session_file_refs

                in_use |= multitrack_session_file_refs(migrate_multitrack_session(other))
            except ImportError:
                pass
    # The row goes first and the files only once that is stored: an interrupted or failed delete
    # can leave an unused file, never a project whose audio is gone.
    ok = delete_multitrack_session(st, mid)
    if ok and isinstance(existing, dict):
        from media_file_use import files_in_use

        # Read again after the removal, and across every kind of entry, not only the projects listed above.
        used_now = files_in_use(st)
        if used_now is not None:
            delete_multitrack_session_files(existing, st=st, keep_refs=frozenset(in_use | used_now))
    if ok:
        return True, ""
    from media_file_use import NOT_CONFIRMED

    return False, NOT_CONFIRMED
