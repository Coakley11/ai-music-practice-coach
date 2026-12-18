"""Multitrack Export Library UI — compact rows near Step 4."""

from __future__ import annotations

import html
from music_feature_icons import action_label
import io
from typing import Any

from media_multitrack_export_catalog import (
    _LAST_EXPORT_SAVE_STATUS_KEY,
    delete_multitrack_export_entry,
    export_save_message,
    export_catalog_diagnostics,
    export_row_summary,
    list_multitrack_exports,
    load_export_for_playback,
    playback_label_for_export,
    save_multitrack_export_from_session,
    send_export_to_upload_analysis,
    suggest_export_name,
)
from media_state import migrate_multitrack_export
from multitrack_session_persistence import resolve_mixed_export_wav_bytes

MT_EXPORT_SAVE_NAME_KEY = "mt_export_save_name"
MT_MIXED_EXPORT_SIG_KEY = "_mt_mixed_export_sig"
MT_EXPORT_SAVE_FLASH_KEY = "_mt_export_save_flash"


def _dev_mode(st: Any, session_state: dict[str, Any]) -> bool:
    try:
        from music_dev_ui import music_dev_mode_enabled

        return music_dev_mode_enabled(st=st)
    except ImportError:
        return bool(session_state.get("developer_mode"))


def _mixed_export_signature(mixed: bytes, song_title: str) -> tuple[Any, ...]:
    head = mixed[:32]
    return (str(song_title or "").strip(), len(mixed), head)


def ensure_mixed_export_save_name(
    session_state: dict[str, Any],
    *,
    song_title: str,
    mixed: bytes,
) -> str:
    """Initialize or refresh the Save Export name field when a new mix is ready."""
    sig = _mixed_export_signature(mixed, song_title)
    if session_state.get(MT_MIXED_EXPORT_SIG_KEY) != sig:
        session_state[MT_MIXED_EXPORT_SIG_KEY] = sig
        session_state[MT_EXPORT_SAVE_NAME_KEY] = suggest_export_name(song_title=song_title)
    elif MT_EXPORT_SAVE_NAME_KEY not in session_state:
        session_state[MT_EXPORT_SAVE_NAME_KEY] = suggest_export_name(song_title=song_title)
    return str(session_state.get(MT_EXPORT_SAVE_NAME_KEY) or "")


def render_step4_save_export_panel(
    st_module: Any,
    session_state: dict[str, Any],
    *,
    song_title: str,
    track_items_for_mix: list[dict[str, Any]],
    include_backing: bool,
    backing_volume: float,
    mixed_wav: bytes | None = None,
) -> None:
    """Save Export controls shown when a mixed WAV exists in session."""
    mixed = mixed_wav if mixed_wav is not None else resolve_mixed_export_wav_bytes(session_state)
    if not mixed:
        return

    ensure_mixed_export_save_name(session_state, song_title=song_title, mixed=mixed)

    st_module.markdown("##### Save Export")

    # Never write a silent or front-trimmed export without saying so.
    try:
        from multitrack_capture_quality import mix_contribution_warnings

        for _warning in mix_contribution_warnings(track_items_for_mix):
            st_module.warning(_warning)
    except Exception:
        pass

    # MT-1: the outcome of the last press, shown after its rerun. "Export saved" used to appear for any
    # ok - including no stored audio - and the rerun wiped it straight away.
    _flash = session_state.pop(MT_EXPORT_SAVE_FLASH_KEY, None)
    if isinstance(_flash, (list, tuple)) and len(_flash) == 2:
        {"success": st_module.success, "error": st_module.error}.get(str(_flash[0]), st_module.warning)(str(_flash[1]))

    export_name = st_module.text_input("Export name", key=MT_EXPORT_SAVE_NAME_KEY)
    if st_module.button(action_label("save", "Save Export"), key="mt_export_save_btn", type="primary", use_container_width=True):
        ok, eid, err = save_multitrack_export_from_session(
            session_state,
            mixed,
            export_name=str(export_name or ""),
            song_title=song_title,
            track_items=track_items_for_mix,
            include_backing=include_backing,
            backing_volume=backing_volume,
            st=st_module,
        )
        _status = session_state.get(_LAST_EXPORT_SAVE_STATUS_KEY)
        try:
            _status = getattr(st_module, "session_state", {}).get(_LAST_EXPORT_SAVE_STATUS_KEY) or _status
        except Exception:
            pass
        if not isinstance(_status, dict):
            _status = {"ok": bool(ok), "where": "none" if not ok else "", "error": err}
        session_state[MT_EXPORT_SAVE_FLASH_KEY] = list(
            export_save_message(_status, str(_status.get("export_name") or export_name or ""))
        )
        st_module.rerun()


def render_multitrack_export_library(
    st_module: Any,
    session_state: dict[str, Any],
    *,
    song_title: str = "",
) -> None:
    rows = list_multitrack_exports(st=st_module, song_title=song_title or "")
    if song_title:
        all_rows = list_multitrack_exports(st=st_module)
        if not rows and all_rows:
            rows = all_rows

    st_module.markdown("---")
    st_module.markdown("##### Export Library")
    if not rows:
        st_module.caption("No saved exports yet — create a mix above and tap **Save Export**.")
        return

    for row in rows[:20]:
        row = migrate_multitrack_export(row)
        eid = str(row.get("export_id") or "")
        summary = export_row_summary(row)
        playback = playback_label_for_export(row, st=st_module)

        with st_module.expander(f"{summary} · {html.escape(playback)}"):
            st_module.markdown(f"**Export:** {html.escape(str(row.get('export_name') or '—'))}")
            song = str(row.get("song") or row.get("song_title") or "—")
            st_module.markdown(f"**Song:** {html.escape(song)}")
            st_module.markdown(
                f"**Tracks:** {int(row.get('track_count') or 0)} · "
                f"**Format:** {html.escape(str(row.get('format') or 'wav').upper())} · "
                f"**Playback:** {html.escape(playback)}"
            )
            included = row.get("included_tracks") if isinstance(row.get("included_tracks"), list) else []
            if included:
                names = ", ".join(html.escape(str(t.get("name") or "")) for t in included[:8] if isinstance(t, dict))
                if names:
                    st_module.markdown(f"**Included:** {names}")

            # What this export will tell Upload Analysis about itself — shown before the
            # handoff so the musician can see which take and which key they are sending.
            try:
                from multitrack_recording_identity import identity_gaps, upload_analysis_identity

                ident = upload_analysis_identity(row)
                if ident.get("recording_key_known"):
                    st_module.markdown(
                        f"**Recorded in:** {html.escape(str(ident.get('recording_concert_key_label') or ''))}"
                    )
                elif ident.get("key_conflict_note"):
                    # Two keys in one mix: say so rather than naming either of them.
                    st_module.warning(str(ident["key_conflict_note"]))
                instruments = ident.get("instruments") or []
                if instruments:
                    st_module.markdown(
                        "**Recorded instruments:** "
                        + ", ".join(html.escape(str(i)) for i in instruments[:8])
                    )
                if ident.get("level"):
                    st_module.markdown(f"**Level when recorded:** {html.escape(str(ident['level']))}")
                gaps = identity_gaps(ident)
                if gaps:
                    st_module.caption(
                        "This export was saved before its full details were recorded, so "
                        + ", ".join(gaps)
                        + " will need checking on the Analysis page."
                    )
                st_module.caption(
                    "Sent as one mixed WAV — the coach grades the ensemble, not separate "
                    "instrument stems."
                )
                _stems = ident.get("stems") or {}
                if isinstance(_stems, dict) and _stems.get("reverb_note"):
                    st_module.caption(str(_stems["reverb_note"]))
            except Exception:
                pass

            bc1, bc2, bc3, bc4 = st_module.columns(4)
            with bc1:
                if st_module.button(action_label("play", "Play"), key=f"mt_export_play_{eid}"):
                    data, err, _ = load_export_for_playback(eid, st=st_module)
                    if data:
                        st_module.audio(io.BytesIO(data), format="audio/wav")
                    else:
                        st_module.warning(f"Audio unavailable: {err or 'missing file'}")
            with bc2:
                dl_cache_key = f"_mt_export_dl_cache_{eid}"
                if st_module.button(action_label("download", "Download"), key=f"mt_export_dl_{eid}"):
                    data_dl, err_dl, _ = load_export_for_playback(eid, st=st_module)
                    if data_dl:
                        session_state[dl_cache_key] = data_dl
                    else:
                        session_state.pop(dl_cache_key, None)
                        st_module.warning(f"Audio unavailable: {err_dl or 'missing file'}")
                cached = session_state.get(dl_cache_key)
                if cached:
                    st_module.download_button(
                        action_label("download", "Download WAV"),
                        cached,
                        file_name=f"{str(row.get('export_name') or 'export').replace(' ', '_')}.wav",
                        mime="audio/wav",
                        key=f"mt_export_dl_file_{eid}",
                        use_container_width=True,
                    )
            with bc3:
                from multitrack_press import button as press_button, done as press_done

                if press_button(st_module, action_label("send_to_analysis", "Send to AI Coaching"), ss=session_state,
                                key=f"mt_export_analyze_{eid}", note="Opening your recording in Upload Analysis."):
                    ok, err = send_export_to_upload_analysis(session_state, eid, st=st_module)
                    press_done(session_state, f"mt_export_analyze_{eid}")
                    if ok:
                        try:
                            from studio_nav_history import navigate_studio_page

                            navigate_studio_page(session_state, "analysis")
                        except ImportError:
                            session_state["studio_page"] = "analysis"
                        st_module.rerun()
                    else:
                        st_module.warning(f"Could not prepare analysis: {err or 'missing audio'}")
            with bc4:
                if st_module.button(action_label("delete", "Delete"), key=f"mt_export_del_{eid}"):
                    if delete_multitrack_export_entry(st_module, eid, row=row):
                        st_module.success("Export deleted.")
                        st_module.rerun()
                    else:
                        from media_file_use import NOT_CONFIRMED

                        st_module.error(NOT_CONFIRMED)

    if _dev_mode(st_module, session_state):
        diag = export_catalog_diagnostics(session_state, st=st_module)
        with st_module.expander("Export library diagnostics (?dev=1)", expanded=False):
            for key, val in diag.items():
                st_module.markdown(f"**{key}:** `{html.escape(str(val))}`")


#: What the last Send to AI Coaching did, for Technical details and tests.
MT_SEND_TO_COACHING_STATUS_KEY = "_mt_send_to_coaching_status"


def send_finished_mix_to_coaching(
    st_module: Any,
    session_state: dict[str, Any],
    wav_bytes: bytes,
    *,
    song_title: str,
    track_items: list[dict[str, Any]],
    include_backing: bool,
    backing_volume: float,
) -> tuple[bool, str]:
    """Step 5 "Send to AI Coaching" (12-05): the finished mix goes straight to Upload Analysis.

    Reuses what the Export Library's own send already does - no second coaching path: the mix is kept as a
    saved mix (the same row Save Export makes; the same mix twice is one row), then that row is handed to
    Upload Analysis, which can reload it after a refresh. If the copy cannot be stored, the recording is still
    handed over for this visit. The Multitrack project itself is written first, so the musician can come back
    to it. Returns ``(ok, message)``; the caller navigates.
    """
    if not wav_bytes:
        return False, "There is no finished recording yet."
    try:
        from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
        from multitrack_session_persistence import flush_multitrack_workspace_snapshot

        commit_all_multitrack_mixer_widgets(session_state)
        flush_multitrack_workspace_snapshot(session_state, st=st_module)
    except Exception:
        pass
    try:
        from multitrack_activity import capture_mix

        capture_mix(session_state, wav_bytes, track_items, include_backing=include_backing)
    except Exception:
        pass
    saved, eid, save_err = save_multitrack_export_from_session(
        session_state,
        wav_bytes,
        song_title=song_title,
        track_items=track_items,
        include_backing=include_backing,
        backing_volume=backing_volume,
        st=st_module,
    )
    if saved and eid:
        ok, err = send_export_to_upload_analysis(session_state, eid, st=st_module)
        if ok:
            session_state[MT_SEND_TO_COACHING_STATUS_KEY] = {"ok": True, "export_id": eid, "kept": True}
            _write_stem_manifest(session_state, track_items, export_id=eid, mix_wav=wav_bytes,
                                 include_backing=include_backing)
            return True, ""
        save_err = err or save_err
    # The copy could not be kept: hand the same audio over for this visit only.
    from media_multitrack_export_catalog import (
        build_multitrack_export_fields,
        replace_upload_analysis_with_multitrack_export,
    )

    fields = build_multitrack_export_fields(
        session_state,
        wav_bytes,
        song_title=song_title,
        track_items=track_items,
        include_backing=include_backing,
        backing_volume=backing_volume,
        st=st_module,
    )
    # A session-only id: Upload Analysis recognises the handoff by it (and, with no saved copy behind it,
    # simply cannot reload it after a refresh).
    import hashlib

    fields["export_id"] = "unsaved-" + hashlib.sha256(bytes(wav_bytes)).hexdigest()[:12]
    ok, err = replace_upload_analysis_with_multitrack_export(session_state, fields, audio=wav_bytes)
    session_state[MT_SEND_TO_COACHING_STATUS_KEY] = {"ok": bool(ok), "export_id": fields["export_id"], "kept": False,
                                                     "error": str(save_err or err or "")}
    if not ok:
        return False, "Your recording could not be prepared for AI Coaching. Try again, or download it instead."
    _write_stem_manifest(session_state, track_items, export_id=fields["export_id"], mix_wav=wav_bytes,
                         include_backing=include_backing)
    return True, ""


def _write_stem_manifest(
    session_state: dict[str, Any],
    track_items: list[dict[str, Any]],
    *,
    export_id: str,
    mix_wav: bytes,
    include_backing: bool,
) -> None:
    """Package 4: note which separate recordings this mix was made from (session only, no audio copied),
    so Analyze ensemble can coach each instrument from its own recording. Never blocks the send."""
    try:
        from multitrack_stem_manifest import write_send_manifest

        write_send_manifest(session_state, track_items, export_id=export_id, mix_wav=mix_wav,
                            include_backing=include_backing)
    except Exception:
        pass
