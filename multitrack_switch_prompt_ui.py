"""Issue 64 slice 4: the prompt that stands between a take and losing it.

Rendered wherever the musician can be when a guarded move was held - the sidebar, so it
cannot be missed by being on another page, and the Multitrack page itself. It renders
from the held request alone, so a refresh re-renders the same question rather than
dropping it.

Each button does exactly one thing and reports whether it worked. Save goes through the
same ``save_multitrack_session_with_notes`` the Project Library uses - not a second save
path that could succeed where the real one fails. Discard clears only this session's
working layers; saved Project Library rows are not touched, because the thing being
thrown away is the unsaved take, not the musician's history.

**The applier is supplied by whoever held the move**, registered on the session each
render. A held Practice Key change replays the page's own ``on_change`` callback; a held
project load replays the Library's own loader. Replaying the real path is the only way
the move that finally happens is the move that was asked for.
"""

from __future__ import annotations

from typing import Any, Callable

from multitrack_switch_intent import (
    CHOICE_CANCEL,
    CHOICE_CONTINUE_EDITING,
    CHOICE_DISCARD,
    CHOICE_SAVE_AND_START_NEW,
    CHOICE_SAVE_AS_NEW,
    CHOICE_SAVE_CHANGES,
    CHOICE_START_NEW_WITHOUT_SAVING,
    KIND_LOAD_PROJECT,
    KIND_NEW_PROJECT,
    KIND_PRACTICE_KEY,
    KIND_SONG,
    clear_pending,
    describe_pending,
    pending_switch,
    resolve_choice,
    switch_is_pending,
)

__all__ = [
    "APPLIER_KEYS",
    "choice_button_label",
    "choice_help",
    "register_applier",
    "render_switch_prompt",
]

#: Where each kind of held move leaves the function that performs it.
APPLIER_KEYS = {
    KIND_PRACTICE_KEY: "_mt_apply_practice_key",
    KIND_LOAD_PROJECT: "_mt_apply_project_load",
    KIND_NEW_PROJECT: "_mt_apply_new_project",
}

#: The icon verb for each answer (``music_feature_icons.ACTION_ICONS``). Icons supplement
#: the words; the choice VALUE (``CHOICE_*``) that ``resolve_choice`` matches on never
#: changes - only the label the musician sees does.
_CHOICE_VERBS = {
    CHOICE_SAVE_CHANGES: "save",
    CHOICE_SAVE_AS_NEW: "save",
    CHOICE_CONTINUE_EDITING: "edit",
    CHOICE_DISCARD: "delete",
    CHOICE_CANCEL: "cancel",
    CHOICE_SAVE_AND_START_NEW: "save",
    CHOICE_START_NEW_WITHOUT_SAVING: "new",
}


def _icon_label(choice: str, text: str) -> str:
    try:
        from music_feature_icons import action_label

        return action_label(_CHOICE_VERBS.get(choice, ""), text)
    except ImportError:
        return text


def choice_button_label(choice: str, record: dict[str, Any] | None = None) -> str:
    """What the button for ``choice`` says. Discard names exactly what it throws away."""
    record = record or {}
    title = str(record.get("recording_title") or "").strip()
    state = str(record.get("state") or "")
    text = choice
    if choice == CHOICE_DISCARD:
        if state == "loaded_with_changes":
            text = "Discard unsaved changes"
        elif title:
            text = f"Discard unsaved {title} recording"
        else:
            text = "Discard unsaved recording"
    return _icon_label(choice, text)


def choice_help(choice: str, record: dict[str, Any] | None = None) -> str:
    """One plain sentence per button: what it does, and what it leaves alone."""
    record = record or {}
    title = str(record.get("recording_title") or "").strip()
    take = f"the {title} recording" if title else "this recording"
    named_for = title or "its song"
    on_multitrack = bool(record.get("_on_multitrack"))
    if choice == CHOICE_SAVE_AND_START_NEW:
        if str(record.get("state") or "") == "loaded_with_changes":
            return ("Save your changes into the project you have open, then start an empty "
                    "recording.")
        return (f"Keep {take} as a new saved project, then start an empty recording. "
                "If saving does not work, nothing is replaced.")
    if choice == CHOICE_START_NEW_WITHOUT_SAVING:
        if str(record.get("state") or "") == "loaded_with_changes":
            return ("Leave out the changes made since the project was last saved and start an "
                    "empty recording. The saved version is kept.")
        return (f"Start an empty recording without keeping {take}. "
                "Projects you already saved are not touched.")
    if choice == CHOICE_SAVE_CHANGES:
        return ("Save these changes into the project you have open, "
                "then carry on with the change you asked for.")
    if choice == CHOICE_SAVE_AS_NEW:
        return (f"Save {take} as its own new project (named for "
                f"{named_for}), then carry on with the change you asked for. "
                "Existing projects are not overwritten.")
    if choice == CHOICE_CONTINUE_EDITING:
        if on_multitrack:
            return f"Undo the change you asked for and keep working on {take} here."
        return (f"Undo the change you asked for and go back to Multitrack to keep "
                f"working on {take}.")
    if choice == CHOICE_DISCARD:
        if str(record.get("state") or "") == "loaded_with_changes":
            return ("Throw away only the changes made since the project was last saved, "
                    "then carry on. The saved version is kept.")
        return (f"Throw away {take} (its recordings, mix and backing track), then carry "
                "on. Projects you already saved are not touched.")
    if choice == CHOICE_CANCEL:
        return ("Undo the change you asked for and stay on this page. The recording "
                "stays exactly as it is.")
    return ""


def register_applier(session_state: Any, kind: str, fn: Callable[[], Any]) -> None:
    """Leave the function that performs a held move of this kind, for the prompt to call."""
    key = APPLIER_KEYS.get(kind)
    if not key:
        return
    try:
        session_state[key] = fn
    except Exception:
        pass


def _site_owns_the_prompt(session_state: Any, where: str) -> bool:
    """Which of the two render sites should draw the question on this page."""
    try:
        page = str(session_state.get("studio_page") or "").strip().lower()
    except Exception:
        page = ""
    if where == "library":
        return page == "multitrack"
    if where == "sidebar":
        return page != "multitrack"
    return True


def _applier(session_state: Any, record: dict[str, Any]) -> Callable[[], Any] | None:
    kind = str(record.get("kind") or "")
    if kind == KIND_SONG:
        return _song_applier(session_state, record)
    key = APPLIER_KEYS.get(kind)
    fn = session_state.get(key) if key else None
    return fn if callable(fn) else None


def _song_applier(session_state: Any, record: dict[str, Any]) -> Callable[[], Any] | None:
    """Replay the exact commit that was held, with a one-shot permission."""
    payload = record.get("payload")
    if not isinstance(payload, dict):
        return None
    replay = payload.get("replay")
    pick_key = str(payload.get("pick_key") or "")
    if not isinstance(replay, dict) or not replay.get("st") or not pick_key:
        return None

    def apply() -> None:
        from multitrack_navigation_guard import approve_song_commit
        from songs.music_source import commit_catalog_active_song

        approve_song_commit(session_state, pick_key)
        commit_catalog_active_song(**replay)

    return apply


def _recording_title(session_state: Any) -> str:
    try:
        from multitrack_work_state import recording_song_title

        return recording_song_title(session_state)
    except Exception:
        return ""


def _is_default_name_for_other_song(name: str, *, own_title: str, page_title: str) -> bool:
    """An automatic "<song> — n layer(s) — date" name made for a different song.

    The Project Library seeds its name box from the song open at the time. When that
    was not the recording's song, keeping it would file a Blue Bossa take under another
    title. A name the musician typed is never replaced.
    """
    own = str(own_title or "").strip()
    page = str(page_title or "").strip()
    if not own or not page or own == page:
        return False
    return name.startswith(f"{page} — ") and not name.startswith(f"{own} — ")


def _save_action(st_obj: Any, session_state: Any, *, save_mode: str, song_title: str):
    """The Project Library's own save, reporting failure as failure."""

    def run() -> tuple[bool, str]:
        from media_multitrack_catalog import save_multitrack_session_with_notes
        from multitrack_work_state import mark_project_saved

        try:
            from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
            from multitrack_session_persistence import flush_multitrack_workspace_snapshot

            commit_all_multitrack_mixer_widgets(session_state)
            flush_multitrack_workspace_snapshot(session_state, st=st_obj)
        except ImportError:
            pass
        # The project belongs to the song the take was recorded for, not to whatever
        # song or jam is open when the question is answered.
        own_title = _recording_title(session_state) or song_title
        name = str(session_state.get("mt_history_save_name") or "").strip()
        if name and save_mode == "new" and _is_default_name_for_other_song(
            name, own_title=own_title, page_title=song_title
        ):
            name = ""
        if not name:
            try:
                from multitrack_history import default_project_name

                name = default_project_name(session_state, song_title=own_title)
            except Exception:
                name = "My project"
        # 2026-12-13: the project's key fields are the workspace's own (the key its instruments
        # were recorded in), not whatever the sidebar says when the question is answered.
        extra: dict[str, Any] = {}
        try:
            from multitrack_session_context import CONTEXT_KEY, workspace_save_key_fields

            # Only with a recorded context: a workspace from before it existed has no key fields
            # of its own, and the live sidebar is still the best source for it.
            if isinstance(session_state.get(CONTEXT_KEY), dict):
                own_keys = workspace_save_key_fields(session_state)
                if own_keys:
                    extra["key_fields"] = own_keys
        except Exception:
            pass
        ok, item_key, err = save_multitrack_session_with_notes(
            session_state,
            project_name=name,
            notes=str(session_state.get("mt_history_save_notes") or ""),
            song_title=own_title,
            st=st_obj,
            save_mode=save_mode,
            **extra,
        )
        if not ok:
            return False, str(err or "The project could not be saved.")
        session_state["mt_hist_active_item"] = item_key
        session_state["multitrack_catalog_active_id"] = item_key
        session_state["_last_catalog_multitrack_id"] = item_key
        mark_project_saved(session_state)
        return True, ""

    return run


def _discard_action(session_state: Any):
    """Throw away this session's working layers. Saved library rows are untouched."""

    def run() -> None:
        from multitrack_session_persistence import (
            clear_working_recording_ownership,
            reset_multitrack_working_session,
        )
        from multitrack_work_state import mark_project_saved

        reset_multitrack_working_session(session_state)
        # The take's recording-time identity goes with it: ``freeze_recording_identity`` is
        # idempotent, so the next take would otherwise inherit the discarded take's song, key
        # and level. The reset already does this through the same shared helper New Project
        # uses; it is said again so Discard never depends on what that reset happens to clear.
        clear_working_recording_ownership(session_state)
        # That helper leaves the prepared-backing stamp, which on its own still counts
        # as saveable content - so a discard would come back still "at risk".
        for key in ("mt_backing_prepared_at", "multitrack_catalog_active_id",
                    "mt_hist_active_item", "_last_catalog_multitrack_id"):
            session_state.pop(key, None)
        mark_project_saved(session_state)      # nothing left to be at risk

    return run


def _on_multitrack(session_state: Any) -> bool:
    try:
        return str(session_state.get("studio_page") or "").strip().lower() == "multitrack"
    except Exception:
        return False


def _continue_editing_action(session_state: Any):
    """Take the musician back to the recording: the Multitrack page.

    Already there, it does nothing - staying is the whole answer. Otherwise it uses
    the same navigation entry point as the page buttons. A session that has no studio
    page yet has no page to come back from, so it stays too.
    """

    def run() -> bool:
        if _on_multitrack(session_state):
            return True
        try:
            page = str(session_state.get("studio_page") or "").strip()
        except Exception:
            page = ""
        if not page:
            return False
        try:
            from app_ui import navigate_studio_page
        except Exception:
            from studio_nav_history import navigate_studio_page
        navigate_studio_page(session_state, "multitrack")
        return True

    return run


def render_switch_prompt(
    st_obj: Any,
    session_state: Any,
    *,
    song_title: str = "",
    where: str = "page",
) -> bool:
    """Render the held question, if there is one. True when it rendered."""
    if not switch_is_pending(session_state):
        return False
    if str(pending_switch(session_state).get("kind") or "") == KIND_SONG:
        # 2026-12-13 (owner): a song change never asks on other pages any more; Multitrack settles
        # the previous recording when it next opens. A held song question left in the session
        # is dropped - the song change was never applied, so nothing else changes.
        clear_pending(session_state)
        return False
    if str(pending_switch(session_state).get("kind") or "") == KIND_PRACTICE_KEY:
        # 12-05: a Practice Key change no longer asks. A question held from before that change
        # (restored with the session) is dropped; the sidebar already shows the key it kept.
        clear_pending(session_state)
        try:
            session_state.pop("_mt_pk_held_target", None)
        except Exception:
            pass
        return False
    if not _site_owns_the_prompt(session_state, where):
        # Two render sites, one question. On the Multitrack page the inline copy is the
        # one that is actually in front of the musician; everywhere else the sidebar is
        # the only place that is. Rendering both put the question on screen twice and
        # duplicated every choice.
        return False
    record = describe_pending(session_state)
    if not record:
        return False

    token = str(record.get("token") or "")
    container = st_obj.container(border=True) if hasattr(st_obj, "container") else st_obj
    with container:
        st_obj.warning(record.get("heading") or "Unsaved recording")
        if record.get("message"):
            st_obj.caption(str(record["message"]))
        if record.get("error"):
            st_obj.error(str(record["error"]))

        choices = [c for c in record.get("choices") or []]
        applier = _applier(session_state, record)
        if applier is None and record.get("kind") != KIND_NEW_PROJECT:
            # Without a way to carry out the move, offering to continue would be a lie.
            choices = [c for c in choices
                       if c in (CHOICE_CONTINUE_EDITING, CHOICE_CANCEL)]
            st_obj.caption(
                "The destination is no longer available — your recording is unchanged."
            )

        label_record = {**record, "_on_multitrack": _on_multitrack(session_state)}
        for choice in choices:
            if st_obj.button(
                choice_button_label(choice, label_record),
                key=f"mt_switch_{where}_{token}_{choice.replace(' ', '_').lower()}",
                use_container_width=True,
                type="primary" if choice.startswith("Save") else "secondary",
                help=choice_help(choice, label_record),
            ):
                outcome = resolve_choice(
                    session_state,
                    choice,
                    save_changes=_save_action(st_obj, session_state,
                                              save_mode="update", song_title=song_title),
                    save_as_new=_save_action(st_obj, session_state,
                                             save_mode="new", song_title=song_title),
                    discard=_discard_action(session_state),
                    apply_switch=applier,
                    continue_editing=_continue_editing_action(session_state),
                )
                if outcome.get("status") == "failed":
                    st_obj.error(outcome.get("error") or "That did not work.")
                st_obj.rerun()
    return True
