"""Multitrack Export Library — saved mix exports ↔ canonical media catalog."""

from __future__ import annotations

import hashlib
import io
import wave
from datetime import datetime, timezone
from typing import Any

from media_persistence import (
    NOT_IN_ACCOUNT,
    add_multitrack_export,
    delete_multitrack_export,
    last_media_catalog_save_ok,
    load_media_catalog,
    update_multitrack_export,
)
from media_state import migrate_multitrack_export, normalize_multitrack_exports
from media_storage import (
    PLAYBACK_METADATA_ONLY,
    PLAYBACK_PLAYABLE,
    delete_mix_export_files,
    load_mix_export_audio,
    mix_export_playback_status,
    persist_mix_export_audio,
    playback_status_label,
)

_LAST_EXPORT_SAVE_STATUS_KEY = "_multitrack_export_last_save_status"
_LAST_EXPORT_LOAD_STATUS_KEY = "_multitrack_export_last_load_status"
_LAST_EXPORT_PLAYBACK_STATUS_KEY = "_multitrack_export_last_playback_status"
_LAST_SEND_TO_ANALYSIS_STATUS_KEY = "_multitrack_export_last_send_analysis_status"
PENDING_EXPORT_ANALYSIS_KEY = "_pending_multitrack_export_analysis"
ANALYSIS_EXPORT_LOADED_LABEL_KEY = "analysis_multitrack_export_loaded_label"
ANALYSIS_EXPORT_HANDOFF_ID_KEY = "_analysis_export_handoff_id"
ANALYSIS_EXPORT_HANDOFF_META_KEY = "_analysis_export_handoff_meta"
ANALYSIS_EXPORT_AUDIO_SIG_KEY = "_analysis_export_audio_sig"
ANALYSIS_EXPORT_IDENTITY_KEY = "analysis_multitrack_export_identity"
ANALYSIS_RECORDING_TYPE_MULTITRACK_MIX = "Multitrack mix"
# A multitrack mix is analysed under the Multitrack workflow, whose allowed recording
# types are the only ones "Multitrack mix" belongs to.
ANALYSIS_WORKFLOW_MULTITRACK = "Multitrack recording"

_UPLOAD_ANALYSIS_STALE_KEYS: tuple[str, ...] = (
    "last_analysis_audio",
    "last_analysis_result",
    "last_analysis_source_label",
    "last_analysis_recording_type",
    "_analysis_prepared_upload",
    "_analysis_upload_prep_sig",
    "analysis_audio_upload",
    "analysis_audio_record",
    "upload_catalog_active_recording_id",
    "_last_catalog_recording_id",
    "upload_hist_active_item",
    "upload_history_loaded_item_key",
    "upload_history_loaded_notes",
    "upload_catalog_playback_status",
    "_analysis_session_restore_source",
    "_analysis_session_restored_at",
    ANALYSIS_EXPORT_LOADED_LABEL_KEY,
    ANALYSIS_EXPORT_HANDOFF_ID_KEY,
    ANALYSIS_EXPORT_HANDOFF_META_KEY,
    ANALYSIS_EXPORT_AUDIO_SIG_KEY,
    ANALYSIS_EXPORT_IDENTITY_KEY,
    "_analysis_export_handoff_name",
    "analysis_multitrack_stems",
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


def wav_duration_seconds(audio: bytes) -> float | None:
    try:
        with wave.open(io.BytesIO(audio), "rb") as wf:
            rate = wf.getframerate()
            if rate <= 0:
                return None
            return wf.getnframes() / float(rate)
    except Exception:
        return None


def wav_sample_rate(audio: bytes) -> int | None:
    try:
        with wave.open(io.BytesIO(audio), "rb") as wf:
            return int(wf.getframerate())
    except Exception:
        return None


def format_export_duration(seconds: float | None) -> str:
    if seconds is None or seconds <= 0:
        return "—"
    total = int(round(seconds))
    mins, secs = divmod(total, 60)
    if mins:
        return f"{mins}:{secs:02d}"
    return f"0:{secs:02d}"


def format_export_display_time(created_at: str) -> str:
    text = str(created_at or "").strip()
    if not text:
        return "—"
    # Stored UTC; shown in the account's zone (time standard 2026-12-07).
    from activity_time import format_display_datetime

    return format_display_datetime(text, fallback=text[:16])


def suggest_export_name(*, song_title: str = "", project_title: str = "") -> str:
    song = str(song_title or "").strip()
    project = str(project_title or "").strip()
    # Same "2026-12-07 9:05 AM" layout as before (it becomes the stored export name and the download file name);
    # only the zone changes: the account's, not the server's (UTC on Cloud).
    from activity_time import to_display

    stamp = to_display(datetime.now(timezone.utc)).strftime("%Y-%m-%d %I:%M %p").lstrip("0").replace(" 0", " ")
    if song:
        return f"{song} mix {stamp}"
    if project:
        return f"{project} export {stamp}"
    return f"Multitrack mix {stamp}"


def build_included_tracks_from_mix_items(
    track_items: list[dict[str, Any]],
    *,
    slot_instruments: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Rows describing each layer in the mix.

    ``slot_instruments`` names the instrument each slot was actually charted for, so a
    saved export records that a "Sax / winds" layer was an alto saxophone rather than
    leaving a later reader to guess from the generic slot name.
    """
    slot_instruments = dict(slot_instruments or {})
    included: list[dict[str, Any]] = []
    for item in track_items or []:
        if not isinstance(item, dict):
            continue
        slot = str(item.get("slot") or "")
        included.append(
            {
                "slot": slot,
                "name": str(item.get("name") or item.get("layer_name") or "")[:120],
                "instrument": str(
                    item.get("instrument") or slot_instruments.get(slot) or ""
                )[:120],
                "volume": float(item.get("volume", 1.0)),
                "delay": float(item.get("delay", 0.0)),
                "mute": bool(item.get("mute", False)),
                "solo": bool(item.get("solo", False)),
            }
        )
    return included


def build_multitrack_export_fields(
    session_state: dict[str, Any],
    audio_bytes: bytes,
    *,
    export_name: str = "",
    song_title: str = "",
    track_items: list[dict[str, Any]] | None = None,
    include_backing: bool = False,
    backing_volume: float = 0.75,
    st: Any | None = None,
) -> dict[str, Any]:
    # The take's own musical identity (recorded Concert Key, level, song, instruments).
    try:
        from multitrack_recording_identity import recording_identity_for_export

        recording_identity = recording_identity_for_export(session_state)
    except Exception:
        recording_identity = {}
    slot_instruments = recording_identity.get("slot_instruments")
    if not isinstance(slot_instruments, dict):
        slot_instruments = {}

    included = build_included_tracks_from_mix_items(
        track_items or [], slot_instruments=slot_instruments
    )
    if include_backing:
        included.append(
            {
                "slot": "backing",
                "name": "Backing track",
                "instrument": "",
                "volume": float(backing_volume),
                "delay": 0.0,
                "mute": False,
                "solo": False,
            }
        )

    multitrack_id = ""
    try:
        from media_multitrack_catalog import active_catalog_multitrack_id

        multitrack_id = active_catalog_multitrack_id(session_state)
    except ImportError:
        multitrack_id = str(session_state.get("multitrack_catalog_active_id") or "").strip()

    song = str(song_title or session_state.get("active_song_title") or "").strip()
    active_song_id = str(session_state.get("active_song_id") or session_state.get("selected_song_id") or "").strip()
    instrument = str(session_state.get("instrument") or "").strip()
    try:
        from multitrack_project_tempo import project_tempo_for_save

        # None while a loaded legacy project's tempo is unknown: a stand-in is not a fact.
        bpm = project_tempo_for_save(session_state)
    except ImportError:
        bpm = session_state.get("multitrack_bpm") or session_state.get("backing_track_bpm")

    snapshot: dict[str, Any] = {
        "multitrack_id": multitrack_id or None,
        "song": song,
        "bpm": bpm,
        "include_backing_in_mix": bool(include_backing),
        "backing_volume": float(backing_volume),
        "track_count": len(included),
    }

    # Reverb is a listening finish baked into the rendered WAV. The analyzer can only be
    # honest about dryness if the export records whether any was applied.
    reverb_amount = 0.0
    try:
        from multitrack_audio_polish import mix_reverb_amount

        reverb_amount = float(mix_reverb_amount(dict(session_state)) or 0.0)
    except Exception:
        reverb_amount = 0.0

    name = str(export_name or "").strip() or suggest_export_name(song_title=song)

    return {
        "export_name": name[:120],
        "multitrack_id": multitrack_id or None,
        "song": song,
        "song_title": song,
        "active_song_id": active_song_id or None,
        "instrument": instrument,
        "bpm": bpm,
        "duration_seconds": wav_duration_seconds(audio_bytes),
        "format": "wav",
        "sample_rate": wav_sample_rate(audio_bytes),
        "track_count": len(included),
        "included_tracks": included,
        "mix_settings": {
            "include_backing_in_mix": bool(include_backing),
            "backing_volume": float(backing_volume),
            "reverb_amount": reverb_amount,
            "reverb_applied": reverb_amount > 0.0,
        },
        "source_multitrack_snapshot": snapshot,
        "recording_identity": recording_identity,
        "analysis_status": "pending",
        "playback_status": PLAYBACK_METADATA_ONLY,
    }


def save_multitrack_export_from_session(
    session_state: dict[str, Any],
    audio_bytes: bytes,
    *,
    export_name: str = "",
    song_title: str = "",
    track_items: list[dict[str, Any]] | None = None,
    include_backing: bool = False,
    backing_volume: float = 0.75,
    st: Any | None = None,
) -> tuple[bool, str, str]:
    """Save the mixed WAV to the Export Library. ``ok`` only when its audio is really stored somewhere.

    MT-1. This used to return ``(True, eid, "")`` - and the UI said "Export saved" - when no audio was
    stored at all (the catalog row was already written), and a failed account upload was invisible.
    Now the status records WHERE the audio is (``where``: ``account`` = a size-verified upload,
    ``server_only`` = a file on this app's server, ``none``), a save that stored nothing leaves no
    usable library entry, and pressing Save Export again for the same mix re-stores that entry rather
    than adding a duplicate.
    """
    ss = _session_state(st) or session_state
    if not audio_bytes:
        ss[_LAST_EXPORT_SAVE_STATUS_KEY] = {"ok": False, "where": "none", "error": "missing_audio"}
        return False, "", "missing_audio"
    digest = hashlib.sha256(bytes(audio_bytes)).hexdigest()
    try:
        import media_storage as _ms

        cloud_on = bool(_ms._cloud_storage_enabled())
    except Exception:
        cloud_on = False

    prev = ss.get(_LAST_EXPORT_SAVE_STATUS_KEY)
    reused: dict[str, Any] | None = None
    if (isinstance(prev, dict) and (prev.get("ok") or prev.get("unconfirmed")) and prev.get("digest") == digest
            and prev.get("export_id")):
        reused = _live_export_row(str(prev["export_id"]), st=st)

    if reused is not None:
        row = reused
        eid = str(row.get("export_id") or "")
        name = str(row.get("export_name") or "export")
    else:
        fields = build_multitrack_export_fields(
            session_state,
            audio_bytes,
            export_name=export_name,
            song_title=song_title,
            track_items=track_items,
            include_backing=include_backing,
            backing_volume=backing_volume,
            st=st,
        )
        # Facts describe the rendered WAV, not edits made since it was mixed.
        from multitrack_activity import saved_mix_facts
        mix_facts = saved_mix_facts(session_state, audio_bytes)
        if mix_facts:
            fields.update({k: v for k, v in mix_facts.items() if k != "audio_digest"})
        row = add_multitrack_export(st, fields)
        eid = str(row.get("export_id") or "")
        name = str(fields.get("export_name") or "export")
        if not eid:
            ss[_LAST_EXPORT_SAVE_STATUS_KEY] = {"ok": False, "where": "none", "error": "catalog_save_failed",
                                                "digest": digest}
            return False, "", "catalog_save_failed"

    stored = persist_mix_export_audio(
        st,
        eid,
        audio_bytes,
        filename=f"{name or 'export'}.wav",
        mime_type="audio/wav",
    )
    if stored.get("cloud_ok"):
        where = "account"
    elif stored.get("local_ok") or (stored.get("ok") and stored.get("local_path")):
        where = "server_only"
    else:
        where = "none"

    if where == "none":
        err = str(stored.get("storage_error") or stored.get("error") or "audio_not_stored")
        if reused is None and _live_export_row(eid, st=st) is not None:
            # No usable Export Library entry may point at missing audio: retire the row this save made
            # (and any unverified upload it left), so the library and the Upload handoff never offer it.
            try:
                delete_multitrack_export_entry(
                    st,
                    eid,
                    row={**row, "local_path": stored.get("local_path"), "storage_ref": stored.get("storage_ref")},
                )
            except Exception:
                pass
        ss[_LAST_EXPORT_SAVE_STATUS_KEY] = {"ok": False, "where": "none", "error": err,
                                            "cloud_enabled": cloud_on, "digest": digest, "export_name": name}
        return False, "", err

    row = update_multitrack_export(
        st,
        eid,
        {
            "local_path": stored.get("local_path"),
            "storage_ref": stored.get("storage_ref"),
            "playback_status": stored.get("playback_status"),
            "storage_error": stored.get("storage_error") or "",
            "cloud_verified": where == "account",
            "updated_at": _utc_now_iso(),
        },
    ) or row
    if not last_media_catalog_save_ok():
        # The audio may be stored, but the library entry that points to it is not: pressing Save again retries this one.
        ss[_LAST_EXPORT_SAVE_STATUS_KEY] = {"ok": False, "unconfirmed": True, "export_id": eid, "export_name": name,
                                            "where": "none", "error": "not_in_account", "cloud_enabled": cloud_on,
                                            "digest": digest}
        return False, "", NOT_IN_ACCOUNT
    ss[_LAST_EXPORT_SAVE_STATUS_KEY] = {
        "ok": True,
        "export_id": eid,
        "export_name": name,
        "where": where,
        "cloud_enabled": cloud_on,
        "cloud_error": str(stored.get("cloud_error") or "") if where != "account" else "",
        "reused": reused is not None,
        "digest": digest,
        "playback_status": row.get("playback_status"),
        "storage_ref": bool(row.get("storage_ref")),
        "local_path": bool(row.get("local_path")),
    }
    if reused is None and stored.get("ok") and (row.get("local_path") or row.get("storage_ref")):
        from multitrack_activity import report_export_saved
        report_export_saved(st, session_state, row)
    return True, eid, ""


def _live_export_row(export_id: str, *, st: Any | None = None) -> dict[str, Any] | None:
    """The catalog row for ``export_id`` if it still exists (not deleted)."""
    eid = str(export_id or "").strip()
    if not eid:
        return None
    try:
        catalog = load_media_catalog(st=st)
    except Exception:
        return None
    for candidate in catalog.get("multitrack_exports") or []:
        if isinstance(candidate, dict) and str(candidate.get("export_id") or "") == eid:
            row = migrate_multitrack_export(candidate)
            return None if row.get("deleted") else row
    return None


def export_save_message(status: dict[str, Any] | None, export_name: str = "") -> tuple[str, str]:
    """(level, text) for the last Save Export. "success" only for a size-verified copy in the account."""
    name = f"**{export_name}**" if str(export_name or "").strip() else "The export"
    if not isinstance(status, dict):
        return ("warning", f"{name}: where it was stored could not be confirmed. The mix is still here - "
                           "use **Download mixed track WAV** to keep a copy, or press **Save Export** again.")
    if status.get("unconfirmed"):
        return ("error", f"{name} is not in your account yet. The mix is still here - use **Download mixed track WAV** "
                         "to keep a copy, then press **Save Export** again in a moment.")
    if not status.get("ok"):
        return ("error", f"Could not save {name.lower() if name == 'The export' else name} "
                         f"({status.get('error') or 'unknown error'}). Nothing was added to your Export Library. "
                         "The mix is still here - use **Download mixed track WAV** to keep a copy, then press **Save Export** again.")
    again = " It was already in your Export Library; its storage was checked again." if status.get("reused") else ""
    where = status.get("where")
    if where == "account":
        return ("success", f"{name} is saved to your Export Library and stored in your account.{again}")
    if status.get("cloud_enabled"):
        why = f" ({status.get('cloud_error')})" if status.get("cloud_error") else ""
        return ("warning", f"{name} is in your Export Library, but its audio did **not** reach your account "
                           f"storage{why}: it is kept on this app's server only, and a restart of the app can lose "
                           f"it. Use **Download mixed track WAV** to keep a copy, or press **Save Export** again to retry.{again}")
    return ("warning", f"{name} is in your Export Library on this app's server. Cloud storage is not set up for "
                       f"this app, so a restart of the app can lose it - use **Download mixed track WAV** to keep a copy.{again}")


def list_multitrack_exports(
    *,
    st: Any | None = None,
    song_title: str = "",
    multitrack_id: str = "",
) -> list[dict[str, Any]]:
    catalog = load_media_catalog(st=st)
    rows = normalize_multitrack_exports(
        catalog.get("multitrack_exports") if isinstance(catalog.get("multitrack_exports"), list) else []
    )
    if song_title:
        song_low = song_title.strip().lower()
        rows = [r for r in rows if str(r.get("song") or r.get("song_title") or "").strip().lower() == song_low]
    if multitrack_id:
        mid = multitrack_id.strip()
        rows = [r for r in rows if str(r.get("multitrack_id") or "") == mid]
    return rows


def export_row_summary(row: dict[str, Any]) -> str:
    row = migrate_multitrack_export(row)
    name = str(row.get("export_name") or "Export")
    song = str(row.get("song") or row.get("song_title") or "").strip()
    track_count = int(row.get("track_count") or 0)
    dur = format_export_duration(row.get("duration_seconds"))
    fmt = str(row.get("format") or "wav").upper()
    when = format_export_display_time(str(row.get("created_at") or ""))

    parts = [name]
    if song and song.lower() not in name.lower():
        parts.append(song)
    if track_count:
        parts.append(f"{track_count} track{'s' if track_count != 1 else ''}")
    parts.extend([dur, fmt, when])
    return " · ".join(parts)


def playback_label_for_export(row: dict[str, Any], *, st: Any | None = None) -> str:
    status = mix_export_playback_status(row, st=st)
    return playback_status_label(status)


def load_export_for_playback(
    export_id: str,
    *,
    st: Any | None = None,
) -> tuple[bytes | None, str, dict[str, Any]]:
    eid = str(export_id or "").strip()
    catalog = load_media_catalog(st=st)
    row: dict[str, Any] = {}
    for candidate in catalog.get("multitrack_exports") or []:
        if isinstance(candidate, dict) and str(candidate.get("export_id") or "") == eid:
            row = migrate_multitrack_export(candidate)
            break
    if not row or row.get("deleted"):
        ss = _session_state(st)
        if ss is not None:
            ss[_LAST_EXPORT_LOAD_STATUS_KEY] = {"ok": False, "export_id": eid, "error": "not_found"}
        return None, "not_found", {}

    data, err = load_mix_export_audio(row, st=st)
    ss = _session_state(st)
    if ss is not None:
        ss[_LAST_EXPORT_LOAD_STATUS_KEY] = {
            "ok": bool(data),
            "export_id": eid,
            "error": err or "",
            "bytes": len(data) if data else 0,
        }
        ss[_LAST_EXPORT_PLAYBACK_STATUS_KEY] = {
            "ok": bool(data),
            "export_id": eid,
            "playback_status": mix_export_playback_status(row, st=st),
        }
    return data, err or ("missing_file" if not data else ""), row


def delete_multitrack_export_entry(st: Any | None, export_id: str, *, row: dict[str, Any] | None = None) -> bool:
    eid = str(export_id or "").strip()
    if not eid:
        return False
    if row is None:
        catalog = load_media_catalog(st=st)
        for candidate in catalog.get("multitrack_exports") or []:
            if isinstance(candidate, dict) and str(candidate.get("export_id") or "") == eid:
                row = migrate_multitrack_export(candidate)
                break
    from media_file_use import delete_entry_then_files

    return delete_entry_then_files(row, st=st, remove_entry=lambda: delete_multitrack_export(st, eid),
                                   delete_files=lambda own: delete_mix_export_files(own, st=st))


def _export_filename_from_meta(meta: dict[str, Any]) -> str:
    name = str(meta.get("export_name") or "multitrack_export").strip()
    if not name.lower().endswith(".wav"):
        name = f"{name}.wav"
    return name


def _compact_export_handoff_meta(meta: dict[str, Any]) -> dict[str, Any]:
    return {
        "source": "multitrack_export",
        "export_id": meta.get("export_id"),
        "export_name": meta.get("export_name"),
        "song_title": meta.get("song_title") or meta.get("song"),
        "duration_seconds": meta.get("duration_seconds"),
        "format": meta.get("format"),
        "storage_ref": meta.get("storage_ref"),
        "track_count": meta.get("track_count"),
        "included_tracks": meta.get("included_tracks"),
        # The take's own musical identity travels with the handoff: a later rerun that
        # reloads the audio must restore the same song, key, level and instruments.
        "recording_identity": meta.get("recording_identity"),
        "workspace_id": meta.get("workspace_id"),
        "active_song_id": meta.get("active_song_id"),
        "instrument": meta.get("instrument"),
        "bpm": meta.get("bpm"),
        "mix_settings": meta.get("mix_settings"),
    }


def _upload_analysis_audio_hash(audio: bytes) -> str:
    raw = bytes(audio)
    return hashlib.sha256(raw[:65536] + str(len(raw)).encode()).hexdigest()[:20]


def _build_export_audio_sig(export_id: str, audio: bytes, filename: str) -> tuple[str, str, str]:
    eid = str(export_id or "").strip()
    name = str(filename or "").strip()
    return (eid, _upload_analysis_audio_hash(audio), name)


def _build_upload_prep_sig(audio: bytes, filename: str) -> tuple[str, str]:
    return (_upload_analysis_audio_hash(audio), str(filename or "").strip())


def clear_upload_analysis_prepared_recording(session_state: dict[str, Any]) -> None:
    """Remove stale Upload Analysis audio/upload widget state before export handoff."""
    for key in _UPLOAD_ANALYSIS_STALE_KEYS:
        session_state.pop(key, None)


def clear_multitrack_export_analysis_handoff(session_state: dict[str, Any]) -> None:
    """Clear export handoff markers when user chooses a different upload source."""
    session_state.pop(PENDING_EXPORT_ANALYSIS_KEY, None)
    session_state.pop(ANALYSIS_EXPORT_LOADED_LABEL_KEY, None)
    session_state.pop(ANALYSIS_EXPORT_HANDOFF_ID_KEY, None)
    session_state.pop(ANALYSIS_EXPORT_HANDOFF_META_KEY, None)
    session_state.pop(ANALYSIS_EXPORT_AUDIO_SIG_KEY, None)
    session_state.pop(ANALYSIS_EXPORT_IDENTITY_KEY, None)
    session_state.pop("_analysis_export_handoff_name", None)
    session_state.pop("analysis_multitrack_stems", None)


def upload_analysis_has_export_handoff(session_state: dict[str, Any]) -> bool:
    if session_state.get(PENDING_EXPORT_ANALYSIS_KEY):
        return True
    return bool(str(session_state.get(ANALYSIS_EXPORT_HANDOFF_ID_KEY) or "").strip())


def replace_upload_analysis_with_multitrack_export(
    session_state: dict[str, Any],
    meta: dict[str, Any],
    *,
    audio: bytes,
    keep_pending: bool = False,
) -> tuple[bool, str]:
    """Fully replace Upload Analysis prepared recording with one multitrack export."""
    if not audio:
        return False, "missing_audio"
    try:
        from upload_media import PreparedUpload
    except ImportError:
        return False, "upload_media_unavailable"

    clear_upload_analysis_prepared_recording(session_state)

    raw = bytes(audio)
    filename = _export_filename_from_meta(meta)
    export_id = str(meta.get("export_id") or "").strip()
    prepared = PreparedUpload(raw, filename)
    compact = _compact_export_handoff_meta(meta)
    audio_sig = _build_export_audio_sig(export_id, raw, filename)

    session_state["last_analysis_audio"] = raw
    session_state["last_analysis_source_label"] = filename
    # A multitrack mix belongs to the Multitrack workflow. Leaving the workflow on
    # "Single recording" made normalize_recording_type_for_workflow reject the
    # "Multitrack mix" recording type and silently reset it to "Practice take".
    session_state["analysis_mode"] = ANALYSIS_WORKFLOW_MULTITRACK
    session_state["analysis_recording_type"] = ANALYSIS_RECORDING_TYPE_MULTITRACK_MIX
    session_state["_analysis_prepared_upload"] = prepared
    session_state["_analysis_upload_prep_sig"] = _build_upload_prep_sig(raw, filename)
    session_state[ANALYSIS_EXPORT_AUDIO_SIG_KEY] = audio_sig
    session_state[ANALYSIS_EXPORT_LOADED_LABEL_KEY] = f"Loaded from Multitrack Export: {filename}"
    session_state[ANALYSIS_EXPORT_HANDOFF_ID_KEY] = export_id
    session_state["_analysis_export_handoff_name"] = str(meta.get("export_name") or "")
    session_state[ANALYSIS_EXPORT_HANDOFF_META_KEY] = compact

    # Seed the Upload setup from the export's own saved identity — its song, the Concert
    # Key it was recorded in, the level at the time and the instruments on it — so an old
    # export cannot inherit today's Active Song or sidebar key.
    try:
        from multitrack_recording_identity import (
            apply_identity_to_upload_analysis,
            upload_analysis_identity,
        )

        identity = upload_analysis_identity(meta)
        apply_identity_to_upload_analysis(session_state, identity)
        session_state[ANALYSIS_EXPORT_IDENTITY_KEY] = identity
    except Exception:
        # Identity seeding is additive: the audio handoff above must still succeed.
        pass

    if keep_pending:
        session_state[PENDING_EXPORT_ANALYSIS_KEY] = dict(meta)
    else:
        session_state.pop(PENDING_EXPORT_ANALYSIS_KEY, None)
    return True, ""


def apply_multitrack_export_analysis_handoff(
    session_state: dict[str, Any],
    meta: dict[str, Any],
    *,
    audio: bytes,
    keep_pending: bool = False,
) -> tuple[bool, str]:
    """Wire saved export audio into Upload Analysis session keys the UI already reads."""
    return replace_upload_analysis_with_multitrack_export(
        session_state,
        meta,
        audio=audio,
        keep_pending=keep_pending,
    )


def _handoff_prepared_matches(session_state: dict[str, Any], prepared: Any) -> bool:
    sig = session_state.get(ANALYSIS_EXPORT_AUDIO_SIG_KEY)
    handoff_id = str(session_state.get(ANALYSIS_EXPORT_HANDOFF_ID_KEY) or "").strip()
    if not isinstance(sig, tuple) or len(sig) != 3 or not handoff_id:
        return False
    if sig[0] != handoff_id:
        return False
    try:
        audio = bytes(prepared.getvalue())
    except Exception:
        return False
    filename = str(getattr(prepared, "name", None) or sig[2] or "")
    return _build_export_audio_sig(handoff_id, audio, filename) == sig


def resolve_upload_analysis_prepared_upload(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
) -> Any | None:
    """Return PreparedUpload for active export handoff; reload export audio when stale."""
    handoff_id = str(session_state.get(ANALYSIS_EXPORT_HANDOFF_ID_KEY) or "").strip()
    if not handoff_id:
        return session_state.get("_analysis_prepared_upload")

    prepared = session_state.get("_analysis_prepared_upload")
    if prepared is not None and _handoff_prepared_matches(session_state, prepared):
        return prepared

    meta = session_state.get(ANALYSIS_EXPORT_HANDOFF_META_KEY)
    if not isinstance(meta, dict):
        meta = {
            "source": "multitrack_export",
            "export_id": handoff_id,
            "export_name": session_state.get("_analysis_export_handoff_name") or "",
        }
    data, err, _row = load_export_for_playback(handoff_id, st=st)
    if not data:
        return None
    ok, _ = replace_upload_analysis_with_multitrack_export(
        session_state,
        meta,
        audio=bytes(data),
        keep_pending=bool(session_state.get(PENDING_EXPORT_ANALYSIS_KEY)),
    )
    if not ok:
        return None
    return session_state.get("_analysis_prepared_upload")


def resolve_upload_analysis_audio_bytes(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
) -> bytes | None:
    prepared = resolve_upload_analysis_prepared_upload(session_state, st=st)
    if prepared is not None:
        try:
            return bytes(prepared.getvalue())
        except Exception:
            pass
    raw = session_state.get("last_analysis_audio")
    if isinstance(raw, (bytes, bytearray)) and raw:
        return bytes(raw)
    return None


def apply_pending_multitrack_export_analysis(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
) -> tuple[bool, str]:
    """Apply pending export handoff on Upload Analysis page load."""
    pending = session_state.get(PENDING_EXPORT_ANALYSIS_KEY)
    if isinstance(pending, dict) and pending.get("source") == "multitrack_export":
        export_id = str(pending.get("export_id") or "").strip()
        if not export_id:
            return False, "missing_export_id"
        data, err, row = load_export_for_playback(export_id, st=st)
        if not data:
            return False, err or "missing_audio"
        meta = dict(pending)
        if isinstance(row, dict) and row:
            meta = {
                **meta,
                **_compact_export_handoff_meta(
                    {
                        **row,
                        "song_title": row.get("song") or row.get("song_title"),
                    }
                ),
            }
        return replace_upload_analysis_with_multitrack_export(
            session_state,
            meta,
            audio=bytes(data),
            keep_pending=False,
        )

    handoff_id = str(session_state.get(ANALYSIS_EXPORT_HANDOFF_ID_KEY) or "").strip()
    if handoff_id:
        prepared = resolve_upload_analysis_prepared_upload(session_state, st=st)
        if prepared is not None:
            return True, ""
        return False, "missing_audio"
    return False, "no_pending"


def loaded_multitrack_export_analysis_banner(session_state: dict[str, Any]) -> str:
    return str(session_state.get(ANALYSIS_EXPORT_LOADED_LABEL_KEY) or "").strip()


def analysis_export_handoff_ready(session_state: dict[str, Any]) -> bool:
    if not session_state.get(ANALYSIS_EXPORT_LOADED_LABEL_KEY):
        return False
    prepared = session_state.get("_analysis_prepared_upload")
    if prepared is None:
        return False
    return _handoff_prepared_matches(session_state, prepared)


def multitrack_handoff_ensemble_tracks(
    session_state: dict[str, Any],
    *,
    st: Any | None = None,
    instrument: str = "",
) -> list[dict[str, Any]]:
    """The handed-off export, shaped as the one ensemble track the analyzer consumes.

    A multitrack mix is analysed under the Multitrack workflow, whose Step 2 reads its own
    ensemble uploader. Send to Upload Analysis has already supplied the audio, so without
    this the musician would be asked to upload the very file they just sent. Returns an
    empty list when no export handoff is active, which leaves the uploader in charge.
    """
    if not upload_analysis_has_export_handoff(session_state):
        return []
    prepared = resolve_upload_analysis_prepared_upload(session_state, st=st)
    if prepared is None:
        return []
    try:
        data = bytes(prepared.getvalue())
    except Exception:
        return []
    if not data:
        return []
    name = str(getattr(prepared, "name", "") or "").strip() or "multitrack_export.wav"
    try:
        from upload_media import prepare_multitrack_track_payload

        return [prepare_multitrack_track_payload(data, name, instrument=instrument)]
    except Exception:
        return []


def send_export_to_upload_analysis(
    session_state: dict[str, Any],
    export_id: str,
    *,
    st: Any | None = None,
) -> tuple[bool, str]:
    data, err, row = load_export_for_playback(export_id, st=st)
    if not data:
        ss = _session_state(st) or session_state
        ss[_LAST_SEND_TO_ANALYSIS_STATUS_KEY] = {
            "ok": False,
            "export_id": export_id,
            "error": err or "missing_audio",
        }
        return False, err or "missing_audio"

    row = migrate_multitrack_export(row)
    meta = _compact_export_handoff_meta(
        {
            **row,
            "song_title": row.get("song") or row.get("song_title"),
        }
    )
    meta["created_at"] = row.get("created_at")
    meta["mix_settings"] = row.get("mix_settings")
    meta["multitrack_id"] = row.get("multitrack_id")
    meta["local_path"] = row.get("local_path")
    session_state[PENDING_EXPORT_ANALYSIS_KEY] = meta
    ok, err = replace_upload_analysis_with_multitrack_export(
        session_state,
        meta,
        audio=bytes(data),
        keep_pending=True,
    )
    if not ok:
        ss = _session_state(st) or session_state
        ss[_LAST_SEND_TO_ANALYSIS_STATUS_KEY] = {
            "ok": False,
            "export_id": export_id,
            "error": err or "handoff_failed",
        }
        return False, err or "handoff_failed"
    ss = _session_state(st) or session_state
    ss[_LAST_SEND_TO_ANALYSIS_STATUS_KEY] = {
        "ok": True,
        "export_id": export_id,
        "source": "multitrack_export",
    }
    return True, ""


def export_catalog_diagnostics(session_state: dict[str, Any], *, st: Any | None = None) -> dict[str, Any]:
    catalog = load_media_catalog(st=st)
    all_rows = catalog.get("multitrack_exports") if isinstance(catalog.get("multitrack_exports"), list) else []
    visible = list_multitrack_exports(st=st)
    deleted_count = sum(
        1
        for row in all_rows
        if isinstance(row, dict) and migrate_multitrack_export(row).get("deleted")
    )
    storage_ref_count = sum(1 for r in visible if r.get("storage_ref"))
    metadata_only = sum(1 for r in visible if not r.get("storage_ref") and not r.get("local_path"))
    missing_audio = sum(
        1 for r in visible if mix_export_playback_status(r, st=st) != PLAYBACK_PLAYABLE
    )
    ss = session_state or {}
    return {
        "export_count": len(visible),
        "deleted_tombstone_count": deleted_count,
        "storage_ref_count": storage_ref_count,
        "metadata_only_count": metadata_only,
        "missing_audio_count": missing_audio,
        "last_export_save_status": ss.get(_LAST_EXPORT_SAVE_STATUS_KEY),
        "last_export_load_status": ss.get(_LAST_EXPORT_LOAD_STATUS_KEY),
        "last_export_playback_status": ss.get(_LAST_EXPORT_PLAYBACK_STATUS_KEY),
        "last_send_to_upload_analysis_status": ss.get(_LAST_SEND_TO_ANALYSIS_STATUS_KEY),
        "ami_excludes_raw_audio": True,
    }


def multitrack_handoff_summary(session_state: dict[str, Any]) -> str:
    """One plain line on Upload Analysis: what came over from Multitrack (12-05), so the musician can check it
    before starting the analysis. Empty when no Multitrack recording is loaded."""
    if not upload_analysis_has_export_handoff(session_state):
        return ""
    ident = session_state.get(ANALYSIS_EXPORT_IDENTITY_KEY)
    ident = ident if isinstance(ident, dict) else {}
    meta = session_state.get(ANALYSIS_EXPORT_HANDOFF_META_KEY)
    meta = meta if isinstance(meta, dict) else {}
    bits: list[str] = []
    song = str(ident.get("song_source_name") or meta.get("song_title") or "").strip()
    if song:
        bits.append(song)
    key = str(ident.get("recording_concert_key_label") or "").strip()
    if key:
        bits.append(f"recorded in {key}")
    bpm = ident.get("bpm") or meta.get("bpm")
    try:
        if bpm not in (None, "") and float(bpm) > 0:
            bits.append(f"{int(round(float(bpm)))} BPM")
    except (TypeError, ValueError):
        pass
    instruments = [str(i).strip() for i in (ident.get("instruments") or []) if str(i).strip()]
    if instruments:
        bits.append(", ".join(instruments[:6]))
    mix = meta.get("mix_settings") if isinstance(meta.get("mix_settings"), dict) else {}
    if mix:
        bits.append("with backing track" if mix.get("include_backing_in_mix") else "without backing track")
        if mix.get("reverb_applied"):
            bits.append("reverb added")
    if not bits:
        return ""
    return "From Multitrack: " + " · ".join(bits) + ". Check the details below, then start the analysis when you are ready."


def multitrack_handoff_tempo(session_state: dict[str, Any]) -> int | None:
    """The tempo a Multitrack recording was played at (its backing's BPM), while one is loaded; else None."""
    if not upload_analysis_has_export_handoff(session_state):
        return None
    ident = session_state.get(ANALYSIS_EXPORT_IDENTITY_KEY)
    meta = session_state.get(ANALYSIS_EXPORT_HANDOFF_META_KEY)
    for src in (ident, meta):
        if isinstance(src, dict) and src.get("bpm") not in (None, ""):
            try:
                n = int(round(float(src["bpm"])))
            except (TypeError, ValueError):
                continue
            if n > 0:
                return n
    return None


#: A handoff with no saved copy behind it (Send to AI Coaching when the copy could not be stored).
UNSAVED_HANDOFF_PREFIX = "unsaved-"


def multitrack_handoff_not_kept_note(session_state: dict[str, Any]) -> str:
    """The plain limitation, while a recording WITHOUT a kept copy is loaded; else empty."""
    if not str(session_state.get(ANALYSIS_EXPORT_HANDOFF_ID_KEY) or "").startswith(UNSAVED_HANDOFF_PREFIX):
        return ""
    return ("We couldn't keep a copy of this recording in Saved mixes, so it stays here only until you reload "
            "or close the app. To keep it, go back to Multitrack and download it.")
