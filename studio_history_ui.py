"""Streamlit UI for Upload + Multitrack cloud history libraries."""

from __future__ import annotations

from typing import Any, Callable

from music_feature_icons import action_label, semantic_action_icon

from multitrack_history import (
    FLASH_KEY as MT_FLASH_KEY,
    default_project_name,
)
from media_multitrack_catalog import (
    apply_catalog_multitrack_to_session,
    catalog_multitrack_row_summary,
    delete_catalog_multitrack_session,
    list_catalog_multitrack_sessions,
    loaded_multitrack_project_banner,
    save_multitrack_session_with_notes,
)
from studio_history_cloud import (
    cloud_block_reason,
    cloud_enabled,
    format_saved_at,
    widget_key_suffix,
)
from upload_history import (
    FLASH_KEY as UPLOAD_FLASH_KEY,
    default_upload_title,
)
from media_upload_catalog import (
    active_catalog_recording_id,
    apply_catalog_recording_to_session,
    catalog_upload_row_summary,
    delete_catalog_upload_recording,
    list_catalog_upload_recordings,
    loaded_upload_recording_banner,
    load_upload_recording_from_catalog,
    save_upload_recording_with_notes,
)


def _audio_note(err: str) -> str:
    return (" Its audio could not be uploaded, so it may stop playing after the app restarts."
            if err == "audio_not_uploaded" else "")


def _format_save_error(err: str) -> str:
    code = str(err or "").strip()
    mapping = {
        "cloud_disabled": "Saving to your account isn't available right now.",
        "no_analysis_result": "No analysis result in session — analyze a take first.",
        "analysis_failed": "The last analysis failed — run a successful analysis before saving.",
        "analysis_not_serializable": "Could not serialize the analysis result for cloud save.",
        "missing_title": "Title is required.",
        "missing_item_key": "Something went wrong while saving. Please try again.",
        "cloud_write_skipped": "Your account didn't accept the save. Check the project name and try again.",
        "no_layers_or_mix": "Record at least one instrument before saving.",
        "build_failed": "The project couldn't be prepared for saving. Please try again.",
    }
    return mapping.get(code, code or "Unknown save error.")


def _after_history_load(session_state: dict[str, Any], st_obj: Any, *, page: str) -> None:
    try:
        if page == "analysis":
            from analysis_session_persistence import save_analysis_session
            from music_persistent_state import force_save_music_state

            save_analysis_session(session_state, st=st_obj)
            force_save_music_state(st_obj, reason="history_load")
        elif page == "multitrack":
            from music_persistent_state import force_save_music_state

            force_save_music_state(st_obj, reason="history_load")
    except Exception:
        pass


def _compose_history_row_label(
    row: dict[str, Any],
    summary: str,
    *,
    item_type: str,
) -> str:
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    title = str(row.get("title") or payload.get("title") or payload.get("project_name") or "Saved item").strip()
    updated = format_saved_at(str(payload.get("saved_at") or row.get("updated_at") or ""))
    parts = [title[:120]]
    if item_type == "multitrack_session":
        song = str(payload.get("song") or payload.get("song_title") or "").strip()
        if song and song.lower() not in title.lower():
            parts.append(song[:40])
    summary = str(summary or "").strip()
    if summary:
        parts.append(summary)
    if updated and updated != "Unknown date":
        parts.append(f"updated {updated}")
    return " · ".join(parts)


def _history_row_notes(row: dict[str, Any]) -> str:
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    return str(payload.get("notes") or row.get("notes") or "").strip()


def upload_recording_detail_lines(row: dict[str, Any], *, notes: str = "") -> list[str]:
    """Ordered detail lines for Upload Analysis saved rows (Song/Title before Notes)."""
    payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
    row_notes = notes or _history_row_notes(row)
    song = str(payload.get("song") or payload.get("filename") or row.get("title") or "").strip()
    recording_type = str(payload.get("legacy_recording_type") or payload.get("recording_type") or "").strip()
    source = str(payload.get("source") or "").strip()
    saved_at = format_saved_at(str(payload.get("saved_at") or row.get("updated_at") or ""))
    lines: list[str] = []
    if song:
        lines.append(f"**Song / Title:** {song}")
    if row_notes:
        lines.append(f"**Notes:** {row_notes[:500]}")
    if recording_type:
        lines.append(f"**Recording type:** {recording_type}")
    if source:
        lines.append(f"**Source:** {source}")
    if saved_at and saved_at != "Unknown date":
        lines.append(f"**Saved:** {saved_at}")
    return lines


def _render_history_list(
    st_obj: Any,
    *,
    item_type: str,
    rows: list[dict[str, Any]],
    list_error: str | None,
    summary_fn: Callable[[dict[str, Any]], str],
    on_load: Callable[..., tuple[bool, str]],
    on_delete: Callable[[str], tuple[bool, str]],
    key_prefix: str,
    active_item_key: str = "",
    load_button_label: str = "Load",
    guard_load: Callable[..., bool] | None = None,
) -> None:
    if list_error:
        st_obj.error(f"Could not load history: {list_error}")
    if not rows:
        st_obj.caption("No saved items yet.")
        return

    st_obj.markdown(
        '<style>'
        f"div[data-testid='stVerticalBlock']:has(.{key_prefix}-hist-row) "
        "div[data-testid='column'] {padding-top:0;padding-bottom:0;}"
        f".{key_prefix}-hist-load .stButton > button "
        "{padding:0.18rem 0.45rem;font-size:0.82rem;line-height:1.25;}"
        f".{key_prefix}-hist-del .stButton > button "
        "{padding:0.12rem 0.35rem;min-width:2rem;}"
        "</style>",
        unsafe_allow_html=True,
    )

    for row in rows:
        item_key = str(row.get("item_key") or "")
        if not item_key:
            continue
        payload = row.get("payload") if isinstance(row.get("payload"), dict) else {}
        summary = summary_fn(row)
        suffix = widget_key_suffix(item_key)
        is_active = bool(active_item_key and item_key == active_item_key)
        row_label = _compose_history_row_label(row, summary, item_type=item_type)
        notes = _history_row_notes(row)

        row_cols = st_obj.columns([10, 2, 1])
        with row_cols[0]:
            st_obj.markdown(f'<div class="{key_prefix}-hist-row"></div>', unsafe_allow_html=True)
            if is_active:
                st_obj.caption(f"▸ Currently loaded · {row_label}")
            else:
                st_obj.caption(row_label)
            detail_bits: list[str] = []
            if item_type == "uploaded_recording":
                detail_bits = upload_recording_detail_lines(row, notes=notes)
            elif notes:
                detail_bits.append(f"**Notes:** {notes[:500]}")
            if detail_bits:
                with st_obj.expander("Details", expanded=is_active and bool(notes)):
                    st_obj.markdown("\n\n".join(detail_bits))
        with row_cols[1]:
            st_obj.markdown(f'<div class="{key_prefix}-hist-load"></div>', unsafe_allow_html=True)
            if not is_active and st_obj.button(
                action_label("load", load_button_label),
                key=f"{key_prefix}_load_{suffix}",
                use_container_width=True,
            ):
                # Issue 64: loading replaces the working layers, mixer and backing, so
                # an unsaved take must be answered for first. The guard reruns to show
                # the question; nothing here runs until it is answered.
                if guard_load is not None and guard_load(payload, row=row):
                    st_obj.rerun()
                    return              # st.rerun() raises, but never rely on that here
                ok, msg = on_load(payload, list_row=row)
                if ok:
                    st_obj.session_state[f"{key_prefix}_flash"] = msg
                    st_obj.session_state[f"{key_prefix}_active_item"] = item_key
                    st_obj.rerun()
                else:
                    st_obj.error(msg)
        with row_cols[2]:
            st_obj.markdown(f'<div class="{key_prefix}-hist-del"></div>', unsafe_allow_html=True)
            # One glyph wide either way, but the shared wastebasket reads as "delete"
            # where a bare ✕ reads as "close".
            if st_obj.button(
                semantic_action_icon("delete") or "✕",
                key=f"{key_prefix}_del_{suffix}",
                help="Delete",
            ):
                ok, err = on_delete(item_key)
                if ok:
                    st_obj.session_state[f"{key_prefix}_flash"] = "Deleted from history."
                    if st_obj.session_state.get(f"{key_prefix}_active_item") == item_key:
                        st_obj.session_state.pop(f"{key_prefix}_active_item", None)
                    st_obj.rerun()
                else:
                    st_obj.error(_format_save_error(err))


def render_upload_history_panel(st_obj: Any) -> None:
    ss = st_obj.session_state
    raw_result = ss.get("last_analysis_result")
    has_result = isinstance(raw_result, dict) and bool(raw_result) and raw_result.get("ok") is not False

    flash = ss.pop(UPLOAD_FLASH_KEY, None) or ss.pop("upload_hist_flash", None)

    with st_obj.expander("Upload History", expanded=False):
        if flash:
            st_obj.success(str(flash))
        if not cloud_enabled():
            st_obj.caption(
                cloud_block_reason()
                or "Cloud storage is disabled — saved uploads use local media catalog on this device."
            )

        if has_result:
            editing_saved = bool(active_catalog_recording_id(ss))
            st_obj.markdown(
                "##### Update saved analysis" if editing_saved else "##### Save current analysis"
            )
            if editing_saved:
                edit_title = str(ss.get("upload_history_save_title") or "Saved analysis").strip()
                st_obj.info(f"Editing saved analysis: **{edit_title}**")
            title_default = default_upload_title(ss)
            if "upload_history_save_title" not in ss:
                ss["upload_history_save_title"] = title_default
            title = st_obj.text_input(
                "Song / Title",
                key="upload_history_save_title",
            )
            notes = st_obj.text_area(
                "Notes (optional)",
                key="upload_history_save_notes",
                height=68,
                placeholder="Piano version of Say, tenor sax with backing track, full multitrack mix, etc.",
            )
            save_cols = st_obj.columns([1, 1] if editing_saved else [1])
            with save_cols[0]:
                save_label = "Save Changes" if editing_saved else "Save to History"
                if st_obj.button(
                    action_label("save", save_label),
                    type="primary",
                    key="upload_history_save_btn",
                    use_container_width=True,
                ):
                    ok, item_key, err = save_upload_recording_with_notes(
                        ss,
                        title=title,
                        notes=notes,
                        st=st_obj,
                        save_mode="update" if editing_saved else "new",
                    )
                    if ok:
                        ss[UPLOAD_FLASH_KEY] = (
                            f"Updated saved analysis ({item_key})."
                            if editing_saved
                            else f"Saved to media catalog ({item_key})."
                        ) + _audio_note(err)
                        ss["upload_hist_active_item"] = item_key
                        ss["upload_catalog_active_recording_id"] = item_key
                        st_obj.rerun()
                    else:
                        st_obj.error(_format_save_error(err))
            if editing_saved:
                with save_cols[1]:
                    if st_obj.button(
                        action_label("save", "Save as New Copy"),
                        key="upload_history_save_as_new_btn",
                        use_container_width=True,
                    ):
                        ok, item_key, err = save_upload_recording_with_notes(
                            ss,
                            title=title,
                            notes=notes,
                            st=st_obj,
                            save_mode="new",
                        )
                        if ok:
                            ss[UPLOAD_FLASH_KEY] = f"Saved new copy ({item_key})." + _audio_note(err)
                            ss["upload_hist_active_item"] = item_key
                            ss["upload_catalog_active_recording_id"] = item_key
                            st_obj.rerun()
                        else:
                            st_obj.error(_format_save_error(err))

        st_obj.markdown("##### Saved analyses")

        banner = loaded_upload_recording_banner(ss, st=st_obj)
        if banner:
            st_obj.info(banner)

        rows, list_err = list_catalog_upload_recordings(st=st_obj)
        active_key = str(
            ss.get("upload_catalog_active_recording_id")
            or ss.get("upload_hist_active_item")
            or ss.get("upload_history_loaded_item_key")
            or ""
        )

        def _load_upload(payload: dict[str, Any], *, list_row: dict[str, Any] | None = None) -> tuple[bool, str]:
            rid = str(payload.get("recording_id") or payload.get("item_key") or "")
            try:
                ok, msg = load_upload_recording_from_catalog(ss, rid, st=st_obj)
            except ImportError:
                ok, msg = apply_catalog_recording_to_session(ss, payload, st=st_obj)
            if ok:
                if rid:
                    ss["upload_catalog_active_recording_id"] = rid
                    ss["upload_hist_active_item"] = rid
                _after_history_load(ss, st_obj, page="analysis")
                playback = str(ss.get("upload_catalog_playback_status") or "")
                if playback == "metadata_only":
                    return True, "Loaded analysis metadata only — audio file not stored for this recording."
                if playback == "missing_file":
                    return True, "Loaded analysis metadata, but the audio file is missing."
                if msg:
                    return True, f"Loaded saved upload. {msg}"
                return True, "Loaded saved upload analysis with audio."
            return False, msg or "Could not load recording metadata."

        def _delete_upload(item_key: str) -> tuple[bool, str]:
            return delete_catalog_upload_recording(item_key, st=st_obj)

        _render_history_list(
            st_obj,
            item_type="uploaded_recording",
            rows=rows,
            list_error=list_err,
            summary_fn=catalog_upload_row_summary,
            on_load=_load_upload,
            on_delete=_delete_upload,
            key_prefix="upload_hist",
            active_item_key=active_key,
        )


def _render_project_key_question(st_obj: Any, ss: Any) -> bool:
    """Ask what key a legacy project was recorded in, rather than guessing.

    Only reached for a project whose layers carry no recorded key at all. The current
    sidebar is not evidence about a take made last month, so nothing is assumed; the
    musician's answer is, and it is recorded on the layers that had no key.
    """
    try:
        from multitrack_project_key_restore import (
            clear_key_confirmation,
            confirm_project_recording_key,
            pending_key_confirmation,
        )
    except ImportError:
        return False
    pending = pending_key_confirmation(ss)
    if not pending:
        return False

    title = str(pending.get("title") or "this project").strip()
    with st_obj.container(border=True):
        st_obj.warning(f"**{title}** does not say which key it was recorded in.")
        st_obj.caption(
            "Saved before recording keys were stored. Charts and backing need a key, "
            "and the key you are in now is not evidence about this take - so please say "
            "which key you recorded it in, or leave it unknown."
        )
        for line in (pending.get("layer_lines") or [])[:6]:
            st_obj.caption(f"- {line}")

        try:
            from music_theory import display_key_options

            options = list(display_key_options(
                str(ss.get("_mt_loaded_project_original_key") or "C")))
        except Exception:
            options = ["C", "Db", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]

        pick_col, confirm_col, skip_col = st_obj.columns([2, 1, 1])
        with pick_col:
            chosen = st_obj.selectbox(
                "Recorded in",
                options,
                key="mt_project_key_confirm_pick",
                label_visibility="collapsed",
            )
        with confirm_col:
            if st_obj.button("Set key", key="mt_project_key_confirm_btn",
                             type="primary", use_container_width=True):
                out = confirm_project_recording_key(ss, str(chosen or ""))
                if out.get("applied"):
                    ss[MT_FLASH_KEY] = (
                        f"Recorded key set to {out.get('key')} for "
                        f"{len(out.get('stamped') or [])} "
                        f"{'instrument' if len(out.get('stamped') or []) == 1 else 'instruments'}."
                    )
                else:
                    st_obj.error("That key could not be applied.")
                st_obj.rerun()
        with skip_col:
            if st_obj.button("Leave unknown", key="mt_project_key_skip_btn",
                             use_container_width=True):
                clear_key_confirmation(ss)
                st_obj.rerun()
    return True


def _guard_mt_switch(ss: Any, *, kind: str, apply: Callable[[], Any],
                     target: str = "", payload: Any = None) -> bool:
    """Hold a move that would replace the working recording. True when it was held.

    The caller must stop immediately on True: the question renders on the next rerun,
    and the move is carried out from the answer, not from here.
    """
    try:
        from multitrack_switch_intent import request_switch, switch_is_pending
        from multitrack_switch_prompt_ui import register_applier
    except ImportError:
        return False
    if switch_is_pending(ss):
        return True
    register_applier(ss, kind, apply)
    asked = request_switch(ss, kind=kind, target=target, reason=kind, payload=payload)
    return not asked.get("allowed", True)


def request_start_new_project(ss: Any, *, song_title: str = "") -> bool:
    """Start an empty recording, asking first when unsaved work would be replaced.

    The one start-new path: Step 4's button (through its click callback) and the key card's
    "Start a new recording" both come here. True when the question was raised; False when the new
    project was started straight away because nothing unsaved was at risk.
    """
    try:
        from multitrack_session_persistence import start_new_multitrack_project
    except ImportError:
        ss[MT_FLASH_KEY] = "Could not reset workspace."
        ss["_mt_flash_level"] = "error"
        return False

    def _start_new() -> None:
        start_new_multitrack_project(ss, song_title=song_title)
        ss[MT_FLASH_KEY] = "Started a new project. Your saved projects are unchanged."

    # Issue 64: starting a new project clears the working layers, so an unsaved take is
    # answered for before anything is cleared (one short question, user 2026-12-05).
    if _guard_mt_switch(ss, kind="new_project", apply=_start_new):
        return True
    _start_new()
    return False


def start_new_project_clicked(ss: Any, *, song_title: str = "") -> bool:
    """Step 4's "Start a new project" button callback.

    A callback runs at the start of the next run, BEFORE the Project name box exists. Done inline (after
    the box was drawn), starting a new project reset that box's name, Streamlit refused it, and the error
    was swallowed half way (12-06): the recordings were cleared but the old name stayed, no rerun came
    and "Open a saved project" was not drawn.
    """
    return request_start_new_project(ss, song_title=song_title)


#: What the musician typed into Project name / Notes, and for which project (a plain session value,
#: not widget state - MT-2 D5/D7).
_PROJECT_TEXT_KEY = "_mt_project_text_choices"


def render_multitrack_history_panel(st_obj: Any, *, song_title: str = "") -> None:
    ss = st_obj.session_state
    # 12-14: never mark (or save into) a project a new song / key workspace was detached from.
    try:
        from multitrack_session_context import guard_detached_project_link

        guard_detached_project_link(ss, where="library")
    except ImportError:
        pass
    # Issue 64: a held move is asked about outside the expander, so the question cannot
    # be missed by the Project Library being collapsed.
    try:
        from multitrack_switch_prompt_ui import render_switch_prompt

        render_switch_prompt(st_obj, ss, song_title=song_title, where="library")
    except ImportError:
        pass
    # A legacy project with no recorded key asks here, outside the expander, for the
    # same reason: a question nobody sees protects nobody.
    _render_project_key_question(st_obj, ss)
    mt = ss.get("mt_tracks") if isinstance(ss.get("mt_tracks"), dict) else {}
    try:
        from media_multitrack_catalog import session_has_saveable_multitrack_content

        has_saveable = session_has_saveable_multitrack_content(ss)
    except ImportError:
        has_saveable = bool(any(mt.get(slot) for slot in mt) or ss.get("mixed_track_wav"))

    flash = ss.pop(MT_FLASH_KEY, None) or ss.pop("mt_hist_flash", None)

    flash_level = ss.pop("_mt_flash_level", "success")
    # 2026-12-03 redesign: Step 4 "Save Your Project" - name and Save in view; the list of saved projects
    # is under "Open a saved project".
    with st_obj.container():
        if flash:
            if flash_level == "error":
                st_obj.error(str(flash))
            elif flash_level == "info":
                st_obj.info(str(flash))
            else:
                st_obj.success(str(flash))
        if not cloud_enabled():
            try:
                from multitrack_save_status import project_status as _mt_project_status

                _mt_said = _mt_project_status(ss).get("state") == "saved_here"
            except Exception:
                _mt_said = False
            if not _mt_said:   # once saved here, the status above already says it (12-05: no repeats)
                st_obj.caption("Saving to your account isn't available right now, so projects are kept in this "
                               "app only.")
        active_catalog_id = str(
            ss.get("multitrack_catalog_active_id")
            or ss.get("_last_catalog_multitrack_id")
            or ""
        )
        # MT-2 D5/D7: Streamlit drops these fields' widget state after a run ended by st.rerun() above
        # this panel (a landed take, Save Layer, Discard). Bring back what the musician typed for THIS
        # project; otherwise an open saved project keeps its own name; only a new project gets an
        # automatic one.
        if str(ss.get("_mt_project_name_next") or "").strip():
            # 12-17: the last save became a new project of its own; the box shows that project's name.
            ss["mt_history_save_name"] = str(ss.pop("_mt_project_name_next"))
            ss.pop(_PROJECT_TEXT_KEY, None)
        _typed = ss.get(_PROJECT_TEXT_KEY) if isinstance(ss.get(_PROJECT_TEXT_KEY), dict) else {}
        if str(_typed.get("project") or "") == active_catalog_id:
            if "mt_history_save_name" not in ss and str(_typed.get("name") or "").strip():
                ss["mt_history_save_name"] = str(_typed["name"])
            if "mt_history_save_notes" not in ss and _typed.get("notes") is not None:
                ss["mt_history_save_notes"] = str(_typed["notes"])
        if not str(ss.get("mt_history_save_name") or "").strip():
            own_title = ""
            if active_catalog_id:
                try:
                    from media_multitrack_catalog import active_project_title

                    own_title = active_project_title(ss, st=st_obj)
                except Exception:
                    own_title = ""
            ss["mt_history_save_name"] = own_title or default_project_name(ss, song_title=song_title)
        if not active_catalog_id:
            # A new project: an automatic name names ITS song and today, never one kept from an
            # earlier song (12-05: "Blue Bossa — 2026-11-21" on a Two Five One session). The takes'
            # own song first while there ARE takes, so they are never filed under a song opened since
            # (with none, a leftover record of an earlier take must not name the project).
            try:
                from multitrack_history import project_song_for_name, refresh_new_project_name

                refresh_new_project_name(ss, song_title=project_song_for_name(ss, song_title))
            except Exception:
                pass
        if active_catalog_id:
            editing_title = str(ss.get("mt_history_save_name") or "My project").strip()
            st_obj.caption(f"Open project: **{editing_title}**")

        project_name = st_obj.text_input(
            "Project name",
            key="mt_history_save_name",
        )
        _more_save = st_obj.expander("More save options", expanded=False)
        notes = _more_save.text_area(
            "Notes (optional)",
            key="mt_history_save_notes",
            height=68,
            placeholder="Ideas for the arrangement, the mix, …",
        )
        ss[_PROJECT_TEXT_KEY] = {"project": active_catalog_id, "name": str(project_name or ""),
                                 "notes": str(notes or "")}
        if not has_saveable:
            st_obj.caption("Record an instrument first. Then you can save your project.")

        # A press made while the page is still updating is carried out, not lost (multitrack_press).
        from multitrack_press import button as press_button, done as press_done

        def _commit_and_save(save_mode: str, success_label: str) -> None:
            try:
                from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
                from multitrack_session_persistence import flush_multitrack_workspace_snapshot

                commit_all_multitrack_mixer_widgets(ss)
                flush_multitrack_workspace_snapshot(ss, st=st_obj)
            except ImportError:
                pass
            ok, item_key, err = save_multitrack_session_with_notes(
                ss,
                project_name=project_name,
                notes=notes,
                song_title=song_title,
                st=st_obj,
                save_mode=save_mode,
            )
            for _saved_by in ("mt_history_save_changes_btn", "mt_history_save_new_btn", "mt_history_save_as_new_btn"):
                press_done(ss, _saved_by)          # carried out once, before anything else is drawn
            if ok:
                try:
                    from multitrack_project_audio_restore import SAVE_STATUS_KEY, project_save_message

                    _lvl, _msg = project_save_message(ss.get(SAVE_STATUS_KEY), success_label)
                except ImportError:
                    _lvl, _msg = "success", success_label
                ss[MT_FLASH_KEY] = _msg
                ss["_mt_flash_level"] = _lvl
                ss["mt_hist_active_item"] = item_key
                ss["multitrack_catalog_active_id"] = item_key
                ss["_last_catalog_multitrack_id"] = item_key
                # The save result above belongs to THIS project (the status pill reads it).
                ss["_mt_save_status_for"] = item_key
                ss.pop("_mt_editing_new_project", None)
                # The session and the stored project now agree; anything after this
                # counts as an unsaved change (multitrack_work_state).
                try:
                    from multitrack_work_state import mark_project_saved

                    mark_project_saved(ss)
                except ImportError:
                    pass
                st_obj.rerun()
            else:
                st_obj.error(_format_save_error(err))

        save_cols = st_obj.columns([1, 1])
        with save_cols[0]:
            if active_catalog_id:
                if press_button(
                    st_obj,
                    action_label("save", "Save project"),
                    ss=ss,
                    note="Saving your project.",
                    type="primary",
                    key="mt_history_save_changes_btn",
                    use_container_width=True,
                    disabled=not has_saveable,
                ):
                    _commit_and_save("update", "Saved")
            else:
                if press_button(
                    st_obj,
                    action_label("save", "Save project"),
                    ss=ss,
                    note="Saving your project.",
                    type="primary",
                    key="mt_history_save_new_btn",
                    use_container_width=True,
                    disabled=not has_saveable,
                ):
                    _commit_and_save("new", "Saved")
        with _more_save:
            if active_catalog_id and press_button(
                st_obj,
                action_label("save", "Save as a new project"),
                ss=ss,
                note="Saving a new project.",
                key="mt_history_save_as_new_btn",
                use_container_width=True,
                disabled=not has_saveable,
                help="Keeps the project you opened as it is and saves this as a separate one.",
            ):
                _commit_and_save("new", "Saved as a new project")
        with save_cols[1]:
            # 12-06: as a click callback, which runs at the start of the next run - BEFORE the Project
            # name box exists. Done inline (after the box was drawn), starting a new project reset that
            # box's name, Streamlit refused it, and the error was swallowed half way: the recordings were
            # cleared but the old name stayed, no rerun came and "Open a saved project" was not drawn.
            st_obj.button(action_label("new", "Start a new project"), key="mt_new_project_btn", use_container_width=True,
                          help="Starts empty. Your saved projects are not changed.",
                          on_click=start_new_project_clicked, args=(ss,), kwargs={"song_title": song_title})


        # "Open a saved project" on the key card (multitrack_key_return) opens this list.
        with st_obj.expander("Open a saved project",
                             expanded=bool(ss.get("_mt_open_library"))):

            banner = loaded_multitrack_project_banner(ss, st=st_obj)
            if banner:
                st_obj.info(banner)

            rows, list_err = list_catalog_multitrack_sessions(st=st_obj)
            active_key = str(
                ss.get("multitrack_catalog_active_id")
                or ss.get("mt_hist_active_item")
                or ss.get("multitrack_history_loaded_item_key")
                or ""
            )

            def _load_mt(payload: dict[str, Any], *, list_row: dict[str, Any] | None = None) -> tuple[bool, str]:
                mid = str(payload.get("multitrack_id") or payload.get("item_key") or "")
                if not mid:
                    return False, "missing_multitrack_id"
                list_row = list_row if isinstance(list_row, dict) else {}
                clicked_title = str(list_row.get("title") or payload.get("title") or "")
                clicked_updated = str(
                    list_row.get("updated_at")
                    or payload.get("updated_at")
                    or payload.get("created_at")
                    or ""
                )
                try:
                    from media_multitrack_catalog import queue_multitrack_project_catalog_load

                    queue_multitrack_project_catalog_load(
                        ss,
                        mid,
                        clicked_meta={
                            "clicked_project_title": clicked_title,
                            "clicked_project_updated_at": clicked_updated,
                            "payload_multitrack_id": str(payload.get("multitrack_id") or ""),
                        },
                    )
                    return True, "Loading project…"
                except ImportError:
                    pass
                try:
                    from media_multitrack_catalog import load_multitrack_project_from_catalog

                    ok, msg = load_multitrack_project_from_catalog(ss, mid, st=st_obj, load_audio=True)
                except ImportError:
                    ok, msg = apply_catalog_multitrack_to_session(ss, payload, st=st_obj, load_audio=True)
                if ok:
                    if mid:
                        ss["multitrack_catalog_active_id"] = mid
                        ss["_last_catalog_multitrack_id"] = mid
                        ss["mt_hist_active_item"] = mid
                    _after_history_load(ss, st_obj, page="multitrack")
                    if msg == "metadata_only":
                        return True, "The project opened, but its recordings could not be brought back."
                    if msg.startswith("loaded_"):
                        return True, "Project opened."
                    return True, "Project opened."
                return False, msg or "The project could not be opened. Try again."

            def _delete_mt(item_key: str) -> tuple[bool, str]:
                return delete_catalog_multitrack_session(item_key, st=st_obj)

            # Matching projects first. Ranked by the saved song identity and the key the
            # layers were recorded in, never by title - a Catalog song and a Composition of
            # the same name are different songs and must not offer each other's takes.
            # Nothing is hidden: other keys and rows with incomplete identity follow.
            try:
                from multitrack_project_discovery import rank_library_rows

                rows, match_note = rank_library_rows(rows, ss)
                if match_note:
                    st_obj.caption(match_note)
            except Exception:
                pass

            try:
                from multitrack_project_discovery import render_all_projects_view

                render_all_projects_view(st_obj, rows)
            except Exception:
                pass

            def _guard_mt_load(payload: dict[str, Any], row: dict[str, Any] | None = None) -> bool:
                info = row if isinstance(row, dict) else {}
                return _guard_mt_switch(
                    ss,
                    kind="load_project",
                    apply=lambda p=payload, r=row: _load_mt(p, list_row=r),
                    target=str(info.get("title") or "").strip()
                    or str(payload.get("multitrack_id") or payload.get("item_key") or ""),
                    payload={"multitrack_id": str(payload.get("multitrack_id") or "")},
                )

            _render_history_list(
                st_obj,
                item_type="multitrack_session",
                rows=rows,
                list_error=list_err,
                summary_fn=catalog_multitrack_row_summary,
                on_load=_load_mt,
                on_delete=_delete_mt,
                key_prefix="mt_hist",
                active_item_key=active_key,
                load_button_label="Open",
                guard_load=_guard_mt_load,
            )

            try:
                from multitrack_project_load_trace import render_project_load_debug_panel

                render_project_load_debug_panel(st_obj, ss)
            except ImportError:
                pass
            try:
                from multitrack_project_load_trace import render_workspace_persistence_panel

                render_workspace_persistence_panel(st_obj, ss)
            except ImportError:
                pass
