"""Each song + Practice Key is its own Multitrack recording (owner decision 2026-12-13).

After recording *I'll Remember April* in G major and moving to another song, Multitrack still
showed the G major tracks. Nothing compared the workspace's own song and key with the song and
key in front of the musician, so the old layers, backing, mixer and project link were simply
carried along.

**The rule.** The workspace remembers the song and Practice Key it was last used with (its
*context*). When Multitrack opens with a different song, or the same song in a different
Practice Key, the musician gets a clean workspace with the normal Multitrack defaults:

* nothing unsaved (a saved project with no changes, a backing track with no instrument, an
  empty workspace) - it starts clean straight away, without a question;
* unsaved recordings or changes - one question first, before anything is drawn or cleared:
  **Save and start new** / **Start new without saving** / **Cancel**.

**Only on Multitrack.** Changing songs or keys anywhere else never asks anything; the question
is settled the moment Multitrack opens. The commit-time song guard that used to hold a Catalog
pick on other pages no longer does (``multitrack_navigation_guard``).

**Opening a saved project is deliberate.** A load (including a project of another song, and
the Practice Key restore that follows it one run later) is accepted as the new context; it is
never wiped by this check. A workspace whose own song and recorded key match the song and key
now open is also kept.

**What a reset never touches.** Saved projects and their audio. "Start new without saving"
throws away the unsaved working changes and the unsaved take files (drafts) of the previous
workspace only. Recorded audio is never transposed or relabelled: "Save and start new" files
the project under its own song and the key it was recorded in, not the sidebar's new key.

Pure session logic plus two small render helpers; every rule is unit-testable with a dict.
"""

from __future__ import annotations

import time
import uuid
from typing import Any, Callable, Mapping

__all__ = [
    "ACCEPT_NEXT_KEY",
    "CHOICE_CANCEL",
    "CHOICE_SAVE_AND_START_NEW",
    "CHOICE_START_NEW_WITHOUT_SAVING",
    "CONTEXT_KEY",
    "NOTICE_KEY",
    "ON_PAGE_KEY",
    "PENDING_KEY",
    "describe_entry_prompt",
    "enforce_session_context",
    "live_key_fields",
    "note_project_loaded",
    "note_studio_page_run",
    "pending_entry_switch",
    "render_entry_prompt",
    "render_switch_notice",
    "reset_to_clean_workspace",
    "resolve_entry_choice",
    "workspace_context",
    "workspace_save_key_fields",
]

#: The song + Practice Key this workspace was last used with on Multitrack. Persisted with the
#: user state (``music_persistent_state._PERSIST_KEYS``) so a refresh is not a song change.
CONTEXT_KEY = "_mt_session_context"
#: The open question when Multitrack opened with another song or key over unsaved work. Its own
#: key, not ``multitrack_switch_intent.PENDING_KEY``: that one is also drawn in the sidebar of
#: every page, and this question must never appear anywhere but Multitrack.
PENDING_KEY = "_mt_session_switch_pending"
#: Set while the musician stays on Multitrack; dropped by the first run of any other page, so
#: the next Multitrack run is an *entry*.
ON_PAGE_KEY = "_mt_session_on_page"
#: One shot, set when a saved project is opened: the next check accepts the song and key in
#: front of the musician as this workspace's context.
ACCEPT_NEXT_KEY = "_mt_session_accept_next"
#: One line for the page the musician lands on after Cancel.
NOTICE_KEY = "_mt_session_switch_notice"

CHOICE_SAVE_AND_START_NEW = "Save and start new"
CHOICE_START_NEW_WITHOUT_SAVING = "Start new without saving"
CHOICE_CANCEL = "Cancel"
CHOICES = (CHOICE_SAVE_AND_START_NEW, CHOICE_START_NEW_WITHOUT_SAVING, CHOICE_CANCEL)

_KEY_FIELD_NAMES = ("original_key", "display_key", "practice_concert_key", "written_key",
                    "guitar_shape_key")


# ------------------------------------------------------------------------------ small helpers
def _text(value: Any) -> str:
    return str(value or "").strip()


def _get(ss: Any, key: str, default: Any = None) -> Any:
    try:
        return ss.get(key, default)
    except Exception:
        return default


def _set(ss: Any, key: str, value: Any) -> None:
    try:
        ss[key] = value
    except Exception:
        pass


def _pop(ss: Any, key: str) -> Any:
    try:
        return ss.pop(key, None)
    except Exception:
        return None


def _active_pick(ss: Any) -> str:
    try:
        from songs.state import ACTIVE_CATALOG_PICK_KEY
    except Exception:
        ACTIVE_CATALOG_PICK_KEY = "active_catalog_pick_key"
    return _text(_get(ss, ACTIVE_CATALOG_PICK_KEY))


def _same_key(a: Any, b: Any) -> bool:
    """Enharmonic spellings are the same key (Bb = A#). Unreadable tokens compare as text."""
    a, b = _text(a), _text(b)
    if a == b:
        return True
    try:
        from song_card_keys import same_key

        return bool(same_key(a, b))
    except Exception:
        return False


def _key_words(token: Any) -> str:
    try:
        from multitrack_project_key_restore import _key_words as words

        return _text(words(_text(token))) or _text(token)
    except Exception:
        return _text(token)


def _owner_keys(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value.strip()] if value.strip() else []
    try:
        return [_text(v) for v in (value or ()) if _text(v)]
    except TypeError:
        return []


def _same_owner(a: Any, b: Any) -> bool:
    """Both name the same song. Unknown on either side cannot prove a difference."""
    left, right = set(_owner_keys(a)), set(_owner_keys(b))
    if not left or not right:
        return True
    return bool(left & right)


def _current_owner_keys(ss: Any) -> list[str]:
    """The Global Active song, as owner keys (``catalog|<pick>``, ``custom|<id>``, ...)."""
    try:
        import multitrack_work_state as w

        return _owner_keys(w._song_owner_keys(ss))
    except Exception:
        return []


def _restore_in_progress(ss: Any) -> bool:
    """While a refresh is still putting the session back, the song in front of us may be a
    stand-in - deciding then could clear a workspace that belongs to the song about to return."""
    try:
        from music_restore_phase import authoritative_restore_in_progress

        return bool(authoritative_restore_in_progress(ss))
    except Exception:
        return False


# ------------------------------------------------------------------------ the workspace's own
def _own_recorded_key(ss: Any) -> tuple[str, list[str]]:
    """``(key, all_keys)``: the one key the recording was made in ("" when mixed or unknown)."""
    try:
        from multitrack_key_return import working_recording_keys

        known, _unknown = working_recording_keys(ss)
    except Exception:
        known = []
    if len(known) == 1:
        return known[0], list(known)
    if len(known) > 1:
        return "", list(known)
    identity = _get(ss, "mt_recording_identity")
    if isinstance(identity, Mapping) and _text(identity.get("recording_concert_key")):
        key = _text(identity.get("recording_concert_key"))
        return key, [key]
    ctx = _get(ss, "mt_activity_source_context")
    if isinstance(ctx, Mapping) and _text(ctx.get("practice_key")):
        key = _text(ctx.get("practice_key"))
        return key, [key]
    return "", []


def _own_context(ss: Any) -> dict[str, Any]:
    """Who the recording itself belongs to, read from what was frozen when it was made."""
    try:
        from multitrack_work_state import recording_owner

        owner = recording_owner(ss)
    except Exception:
        owner = {"keys": (), "title": "", "known": False}
    key, keys = _own_recorded_key(ss)
    return {"owner_keys": list(owner.get("keys") or ()), "song": _text(owner.get("title")),
            "key": key, "keys": keys}


def workspace_context(ss: Any) -> dict[str, Any]:
    """The context this workspace belongs to: the stored record, else what the recording names.

    A workspace from before this record existed is read from its own recording (the source
    context bound at the first layer, then the frozen recording identity). ``{}`` when nothing
    identifies it - an empty or unowned workspace, which is never asked about.
    """
    record = _get(ss, CONTEXT_KEY)
    if isinstance(record, Mapping) and (record.get("owner_keys") or _text(record.get("key"))):
        return dict(record)
    own = _own_context(ss)
    if not own["owner_keys"]:
        return {}
    return {"owner_keys": own["owner_keys"], "song": own["song"], "key": own["key"],
            "pick": "", "legacy": True}


def _matches(context: Mapping[str, Any], current: Mapping[str, Any]) -> bool:
    return _same_owner(context.get("owner_keys"), current.get("owner_keys")) and (
        not _text(context.get("key")) or _same_key(context.get("key"), current.get("key")))


def _matches_own(ss: Any, current: Mapping[str, Any]) -> bool:
    """The song and key now open ARE the recording's own (e.g. the song of a project opened
    from the library has since been chosen). Both sides must be known to count."""
    own = _own_context(ss)
    if not own["owner_keys"] or not own["key"]:
        return False
    if not current.get("owner_keys") or not _text(current.get("key")):
        return False
    return bool(set(own["owner_keys"]) & set(current["owner_keys"])) and _same_key(
        own["key"], current["key"])


def _accept(ss: Any, current: Mapping[str, Any]) -> None:
    """The workspace now belongs to ``current``. Written only when it changed."""
    record = {k: v for k, v in dict(current).items() if k != "at"}
    old = _get(ss, CONTEXT_KEY)
    if isinstance(old, Mapping) and {k: v for k, v in old.items() if k != "at"} == record:
        return
    record["at"] = int(time.time())
    _set(ss, CONTEXT_KEY, record)


def _resolve_key_fields(key_fields: Any, stored: Mapping[str, Any], *, pick: str,
                        current_key: str) -> dict[str, Any]:
    """The live key fields (original / practice / written / shape) for this song and key.

    ``key_fields`` may be a mapping or a zero-argument callable; the callable is only called when
    the song or key differs from the stored context, so an ordinary Multitrack run does not
    resolve keys again.
    """
    if (stored and _text(stored.get("pick")) == pick and _same_key(stored.get("key"), current_key)
            and isinstance(stored.get("key_fields"), Mapping)):
        return dict(stored["key_fields"])
    if callable(key_fields):
        try:
            key_fields = key_fields()
        except Exception:
            key_fields = None
    return dict(key_fields) if isinstance(key_fields, Mapping) else {}


def live_key_fields(ss: Any) -> dict[str, str]:
    """The key fields a save would read from the sidebar right now (``gather_practice_log_keys``)."""
    try:
        from practice_log_state import gather_practice_log_keys

        return dict(gather_practice_log_keys(ss))
    except Exception:
        return {}


def _current_record(ss: Any, *, owner_keys: list[str], song_title: str, current_key: str,
                    key_fields: Mapping[str, Any] | None, pick: str) -> dict[str, Any]:
    fields = {name: _text((key_fields or {}).get(name)) for name in _KEY_FIELD_NAMES}
    if not fields["practice_concert_key"]:
        fields["practice_concert_key"] = _text(current_key)
    if not fields["display_key"]:
        fields["display_key"] = _text(current_key)
    return {
        "owner_keys": list(owner_keys),
        "song": _text(song_title),
        "key": _text(current_key),
        "key_fields": fields,
        "pick": pick,
        # Drafts are filed under the active pick and title (multitrack_draft_store.draft_identity);
        # kept so the previous workspace's drafts can still be found after the song has changed.
        "draft_title": _text(_get(ss, "active_song_title")),
    }


# ------------------------------------------------------------------------------ the decision
def note_studio_page_run(ss: Any, page: str) -> None:
    """Called once per run with the page being drawn. Any other page ends the Multitrack visit:
    the next Multitrack run is an entry, and a question left open there is dropped (the
    workspace is untouched, and Multitrack asks again when it opens with another song or key)."""
    if _text(page).lower() == "multitrack":
        return
    _pop(ss, ON_PAGE_KEY)
    _pop(ss, PENDING_KEY)


def note_project_loaded(ss: Any) -> None:
    """A saved project was opened on purpose: accept the song and key it brings."""
    _set(ss, ACCEPT_NEXT_KEY, True)
    _pop(ss, PENDING_KEY)


def pending_entry_switch(ss: Any) -> dict[str, Any]:
    record = _get(ss, PENDING_KEY)
    return dict(record) if isinstance(record, Mapping) else {}


def _old_draft_identity(ss: Any, context: Mapping[str, Any]) -> dict[str, str]:
    """Where the previous workspace's unsaved takes are filed, captured before anything moves."""
    try:
        from multitrack_draft_store import draft_identity

        identity = dict(draft_identity(ss))
    except Exception:
        return {}
    if not context.get("legacy") and "pick" in context:
        identity["song_pick"] = _text(context.get("pick"))
        identity["song_title"] = _text(context.get("draft_title"))
    return identity


def workspace_save_key_fields(ss: Any, context: Mapping[str, Any] | None = None) -> dict[str, str] | None:
    """The key fields a save of THIS workspace must carry: its own, never the sidebar's now.

    The context's key fields (captured on Multitrack while the workspace was in use) with the
    Practice Key replaced by the key the instruments were actually recorded in when that is
    known and differs. ``None`` when the workspace has no context - the save then reads the
    live sidebar as it always did.
    """
    context = dict(context) if isinstance(context, Mapping) else workspace_context(ss)
    if not context:
        return None
    fields = {name: _text((context.get("key_fields") or {}).get(name)) for name in _KEY_FIELD_NAMES}
    if not fields["practice_concert_key"]:
        fields["practice_concert_key"] = _text(context.get("key"))
        fields["display_key"] = fields["display_key"] or _text(context.get("key"))
    own_key, _all = _own_recorded_key(ss)
    if own_key and not _same_key(own_key, fields["practice_concert_key"]):
        # The take was played in another key than the one the page was last on: label it with
        # the key it was played in. Written / shape keys belonged to the other key - unknown now.
        fields.update(practice_concert_key=own_key, display_key=own_key,
                      written_key="", guitar_shape_key="")
    loaded_original = _text(_get(ss, "_mt_loaded_project_original_key"))
    if loaded_original and _text(_get(ss, "multitrack_catalog_active_id")):
        fields["original_key"] = loaded_original
    if not any(fields.values()):
        return None
    return fields


def _project_name_if_open(ss: Any) -> str:
    if not _text(_get(ss, "multitrack_catalog_active_id") or _get(ss, "_last_catalog_multitrack_id")):
        return ""
    return _text(_get(ss, "mt_history_save_name"))


def enforce_session_context(
    ss: Any,
    *,
    song_title: str = "",
    current_key: str = "",
    key_fields: Mapping[str, Any] | Callable[[], Mapping[str, Any]] | None = None,
    owner_keys: Any = None,
    st: Any = None,
) -> dict[str, Any]:
    """Run at the top of the Multitrack page, before any Multitrack widget exists.

    Returns ``{"action": ...}``:

    ``keep``      same song and key (or nothing can be told yet): the workspace is untouched.
    ``accept``    a project was just opened, or the workspace had no context: it is adopted.
    ``reset``     another song or key, nothing unsaved: a clean workspace, no question.
    ``ask``       another song or key over unsaved work: the question is open
                  (``pending_entry_switch``) and the page must render it and stop.
    ``deferred``  a refresh is still restoring the session; nothing is decided this run.
    """
    if _restore_in_progress(ss):
        return {"action": "deferred"}
    entering = not bool(_get(ss, ON_PAGE_KEY))
    pending = pending_entry_switch(ss)
    if pending:
        if not entering:
            return {"action": "ask", "pending": pending}
        _pop(ss, PENDING_KEY)            # from an earlier visit: decide afresh

    pick = _active_pick(ss)
    stored = _get(ss, CONTEXT_KEY)
    stored = dict(stored) if isinstance(stored, Mapping) else {}
    if owner_keys is None:
        if not entering and stored.get("owner_keys") and _text(stored.get("pick")) == pick:
            owner_keys = stored["owner_keys"]          # same song as last run: no lookup
        else:
            owner_keys = _current_owner_keys(ss)
    current = _current_record(
        ss, owner_keys=_owner_keys(owner_keys), song_title=song_title, current_key=current_key,
        key_fields=_resolve_key_fields(key_fields, stored, pick=pick, current_key=current_key),
        pick=pick)
    if not current["owner_keys"] or not current["key"]:
        # Cannot tell which song or key is open: change nothing, and decide on a later run.
        return {"action": "keep", "reason": "unknown_current"}

    if _pop(ss, ACCEPT_NEXT_KEY):
        _accept(ss, current)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "accept", "reason": "project_loaded"}

    if not entering and stored and _same_owner(stored.get("owner_keys"), current["owner_keys"]):
        # Still on Multitrack, same song. A Practice Key moved on this page is the key card's
        # business (it offers to go back to the recording's key). The context follows it only when
        # nothing is recorded in another key: otherwise the next entry must still see the change
        # (browser run 12-13: a key changed on this page was silently accepted, so returning in the
        # new key with an unsaved recording in the old one never asked).
        if not _own_context(ss).get("keys") or _matches_own(ss, current):
            _accept(ss, current)
        return {"action": "keep", "reason": "on_page"}

    previous = stored or workspace_context(ss)
    if not previous:
        _accept(ss, current)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "accept", "reason": "no_context"}
    if _matches(previous, current) or _matches_own(ss, current):
        _accept(ss, current)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "keep", "reason": "same_context"}

    try:
        from multitrack_work_state import WORK_LOADED_CHANGED, WORK_UNSAVED_TAKE, classify_work

        state = classify_work(ss)
        at_risk = state in (WORK_UNSAVED_TAKE, WORK_LOADED_CHANGED)
    except Exception:
        state, at_risk = "", True        # cannot tell: ask rather than clear

    if at_risk:
        own = _own_context(ss)
        own_key = own["key"] or _text(previous.get("key"))
        record = {
            "token": uuid.uuid4().hex,
            "state": state,
            "previous": {
                "song": own["song"] or _text(previous.get("song")),
                "key": own_key,
                "key_words": (" and ".join(_key_words(k) for k in own["keys"])
                              if len(own["keys"]) > 1 else _key_words(own_key)),
                "project_name": _project_name_if_open(ss),
                "owner_keys": own["owner_keys"] or _owner_keys(previous.get("owner_keys")),
                "draft_identity": _old_draft_identity(ss, previous),
                "key_fields": workspace_save_key_fields(ss, previous) or {},
            },
            "target": current,
            "error": "",
        }
        _set(ss, PENDING_KEY, record)
        _set(ss, ON_PAGE_KEY, True)
        return {"action": "ask", "pending": record}

    reset_to_clean_workspace(ss, song_title=current["song"], st=st)
    _accept(ss, current)
    _set(ss, ON_PAGE_KEY, True)
    return {"action": "reset", "state": state}


# --------------------------------------------------------------------------------- the reset

def _discard_drafts_of(identity: Mapping[str, str] | None, *, st: Any = None) -> int:
    if not isinstance(identity, Mapping) or not identity:
        return 0
    try:
        from multitrack_draft_store import discard_drafts_for_identity
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        return 0
    # An unsaved project's drafts are all unsaved work. Under a saved project, a draft marked saved
    # may be that project's own copy of a layer: it stays.
    unsaved_only = not str(identity.get("project") or "").startswith("new")
    try:
        return int(discard_drafts_for_identity(identity, MULTITRACK_SLOTS,
                                               unsaved_only=unsaved_only, st=st))
    except Exception:
        return 0


#: Working-session keys a fresh workspace must not inherit that neither New Project nor Clear All
#: drops: per-layer instrument/chord views, restored-draft flags, the key note of the previous
#: project, its unanswered key question, the library-open request, the transport choices and
#: the typed name of an unsaved project.
_EXTRA_PREFIXES = ("mt_layer_instrument_", "mt_layer_chords_on_", "mt_draft_restored_")
_EXTRA_KEYS = ("_mt_key_note", "_mt_key_note_meta", "_mt_open_library", "_mt_transport_choices",
               "_mt_project_text_choices", "_mt_project_key_confirm",
               "_mt_loaded_project_original_key", "mt_backing_storage_ref", "mt_backing_duration",
               "_mt_free_layering_prev", "_mt_save_status_for", "_mt_project_save_status")


def reset_to_clean_workspace(
    ss: Any,
    *,
    song_title: str = "",
    discard_drafts_of: Mapping[str, str] | None = None,
    st: Any = None,
) -> None:
    """One clean Multitrack workspace with the normal defaults, for the song now open.

    New Project's reset plus Clear All's (layers, mix, backing audio, mixer, section and
    transport settings, project link, project-audio cache, backing versions, take timing) plus
    the leftovers neither drops. Saved projects and their stored audio are never touched. The
    unsaved take files of ``discard_drafts_of`` (the previous workspace's draft identity, taken
    before its link and token were cleared) are deleted and tombstoned when given.
    """
    _discard_drafts_of(discard_drafts_of, st=st)
    try:
        from multitrack_slots import MULTITRACK_SLOTS
    except ImportError:
        MULTITRACK_SLOTS = ()  # type: ignore[assignment]
    try:
        from multitrack_session_persistence import (
            clear_multitrack_persisted_state,
            start_new_multitrack_project,
        )
    except ImportError:
        clear_multitrack_persisted_state = start_new_multitrack_project = None  # type: ignore
    if clear_multitrack_persisted_state is not None:
        # Drafts are handled above, for the identity they were filed under; Clear All's own
        # discard would look under the song open NOW.
        clear_multitrack_persisted_state(ss, discard_drafts=False)
    # Each recorder gets a fresh widget, so the previous take cannot play back or land again.
    try:
        from multitrack_takes import discard_take

        for slot in MULTITRACK_SLOTS:
            discard_take(ss, slot)
    except ImportError:
        pass
    # Before New Project's own snapshot save below: a page snapshot carries forward any of its
    # keys missing from the session, so a key dropped after it would come back from there.
    for key in list(ss.keys()):
        if str(key).startswith(_EXTRA_PREFIXES):
            _pop(ss, key)
    for key in _EXTRA_KEYS:
        _pop(ss, key)
    if start_new_multitrack_project is not None:
        start_new_multitrack_project(ss, song_title=song_title)
    try:
        from multitrack_mixer_state import reset_reverb

        reset_reverb(ss)
    except ImportError:
        pass
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(ss)            # nothing is at risk in an empty workspace
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(ss, "multitrack")
    except Exception:
        pass


# ------------------------------------------------------------------------------- the answers
def _format_error(err: Any) -> str:
    code = _text(err)
    try:
        from studio_history_ui import _format_save_error

        text = _format_save_error(code)
    except Exception:
        text = code
    if code == "catalog_save_failed" or not text:
        text = "Your saved projects could not be updated just now."
    return text


def _save_previous(ss: Any, record: Mapping[str, Any], *, st: Any = None) -> tuple[bool, str]:
    """Save the previous workspace under ITS song and recorded key, through the Library's save."""
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    try:
        from media_multitrack_catalog import save_multitrack_session_with_notes
    except ImportError:
        return False, "Saving is not available here."
    try:
        from multitrack_mixer_state import commit_all_multitrack_mixer_widgets
        from multitrack_session_persistence import flush_multitrack_workspace_snapshot

        commit_all_multitrack_mixer_widgets(ss)
        flush_multitrack_workspace_snapshot(ss, st=st)
    except Exception:
        pass
    song = _text(previous.get("song"))
    name = _text(_get(ss, "mt_history_save_name"))
    if not name:
        try:
            from multitrack_history import default_project_name

            name = default_project_name(ss, song_title=song)
        except Exception:
            name = song or "My project"
    mode = "update" if _text(record.get("state")) == "loaded_with_changes" else "new"
    extra: dict[str, Any] = {}
    if previous.get("key_fields"):
        extra["key_fields"] = dict(previous["key_fields"])
    if previous.get("draft_identity"):
        extra["drafts_filed_under"] = dict(previous["draft_identity"])
    try:
        ok, item_key, err = save_multitrack_session_with_notes(
            ss,
            project_name=name,
            notes=_text(_get(ss, "mt_history_save_notes")),
            song_title=song,
            st=st,
            save_mode=mode,
            **extra,
        )
    except Exception as exc:
        return False, str(exc) or exc.__class__.__name__
    if not ok:
        return False, _format_error(err)
    for key in ("mt_hist_active_item", "multitrack_catalog_active_id", "_last_catalog_multitrack_id"):
        _set(ss, key, item_key)
    _set(ss, "_mt_save_status_for", item_key)
    _pop(ss, "_mt_editing_new_project")
    try:
        from multitrack_work_state import mark_project_saved

        mark_project_saved(ss)
    except ImportError:
        pass
    return True, name


def _flash(ss: Any, text: str, level: str = "success") -> None:
    try:
        from multitrack_history import FLASH_KEY
    except ImportError:
        FLASH_KEY = "mt_hist_flash"
    _set(ss, FLASH_KEY, text)
    _set(ss, "_mt_flash_level", level)


def _target_words(target: Mapping[str, Any]) -> str:
    song = _text(target.get("song")) or "this song"
    words = _key_words(target.get("key"))
    return f"{song} in {words}" if words else song


def _navigate_back(ss: Any) -> str:
    """Leave Multitrack for the page the musician came from (Home when there is none)."""
    target = "home"
    try:
        from studio_nav_history import NAV_BACK_STACK, STUDIO_PAGE_IDS, _normalize_stack_entry

        for entry in reversed(list(_get(ss, NAV_BACK_STACK) or [])):
            page = _text(_normalize_stack_entry(entry).get("page"))
            if page and page != "multitrack" and page in STUDIO_PAGE_IDS:
                target = page
                break
    except Exception:
        pass
    try:
        try:
            from app_ui import navigate_studio_page
        except Exception:
            from studio_nav_history import navigate_studio_page
        navigate_studio_page(ss, target)
    except Exception:
        _set(ss, "studio_page", target)
    return target


def resolve_entry_choice(
    ss: Any,
    choice: str,
    *,
    token: str = "",
    st: Any = None,
    save: Callable[[Any, Mapping[str, Any]], tuple[bool, str]] | None = None,
    navigate: Callable[[Any], Any] | None = None,
) -> dict[str, Any]:
    """Carry out one answer to the open question. Used as the buttons' click callback.

    ``status``: ``stale`` (nothing open, or an older question), ``started`` (a clean workspace
    for the new song and key), ``failed`` (the save did not work: nothing changed, still
    asked), ``cancelled`` (the previous workspace is kept untouched).
    """
    record = pending_entry_switch(ss)
    if not record or (token and _text(record.get("token")) != _text(token)):
        return {"status": "stale"}
    target = record.get("target") if isinstance(record.get("target"), Mapping) else {}
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    answer = _text(choice)

    if answer == CHOICE_CANCEL:
        _pop(ss, PENDING_KEY)
        song = _text(previous.get("song")) or "previous"
        key_words = _text(previous.get("key_words"))
        kept = f"your {song} recording in {key_words}" if key_words else f"your {song} recording"
        _set(ss, NOTICE_KEY, f"Switch cancelled — {kept} is kept. Multitrack will ask again "
                             "when you open it with a different song or key.")
        _pop(ss, ON_PAGE_KEY)
        try:
            (navigate or _navigate_back)(ss)
        except Exception:
            pass
        return {"status": "cancelled"}

    if answer == CHOICE_SAVE_AND_START_NEW:
        try:
            ok, detail = (save or (lambda s, r: _save_previous(s, r, st=st)))(ss, record)
        except Exception as exc:                      # a save that raises is a failed save
            ok, detail = False, str(exc) or exc.__class__.__name__
        if not ok:
            again = dict(record)
            again["error"] = (f"Saving did not work, so nothing was changed. {detail}".strip())
            _set(ss, PENDING_KEY, again)
            return {"status": "failed", "error": again["error"]}
        reset_to_clean_workspace(ss, song_title=_text(target.get("song")), st=st)
        _accept(ss, target)
        _pop(ss, PENDING_KEY)
        _flash(ss, f"Saved “{detail}”. New recording started for {_target_words(target)}.")
        return {"status": "started", "saved": True, "project_name": detail}

    if answer == CHOICE_START_NEW_WITHOUT_SAVING:
        reset_to_clean_workspace(ss, song_title=_text(target.get("song")),
                                 discard_drafts_of=previous.get("draft_identity") or None, st=st)
        _accept(ss, target)
        _pop(ss, PENDING_KEY)
        _flash(ss, f"New recording started for {_target_words(target)}. "
                   "Your saved projects are not changed.")
        return {"status": "started", "saved": False}

    return {"status": "stale"}


# -------------------------------------------------------------------------------- rendering
def describe_entry_prompt(ss: Any) -> dict[str, Any]:
    """The words of the open question, or ``{}``."""
    record = pending_entry_switch(ss)
    if not record:
        return {}
    previous = record.get("previous") if isinstance(record.get("previous"), Mapping) else {}
    target = record.get("target") if isinstance(record.get("target"), Mapping) else {}
    song = _text(previous.get("song"))
    words = _text(previous.get("key_words"))
    what = f"**{song}**" if song else "your previous song"
    in_key = f" in **{words}**" if words else ""
    project = _text(previous.get("project_name"))
    if _text(record.get("state")) == "loaded_with_changes" and project:
        about = (song or "your previous song") + (f" in {words}" if words else "")
        heading = f"Your project **{project}** ({about}) has changes that are not saved."
    elif _text(record.get("state")) == "loaded_with_changes":
        heading = f"Your recording of {what}{in_key} has changes that are not saved."
    else:
        heading = f"Your recording of {what}{in_key} is not saved."
    new_song = _text(target.get("song")) or "another song"
    new_words = _key_words(target.get("key"))
    now = f"**{new_song}**" + (f" in **{new_words}**" if new_words else "")
    message = (f"You are now on {now}, so Multitrack starts a new recording. "
               "What would you like to do?")
    return {
        "heading": heading,
        "message": message,
        "project_name": project,
        "error": _text(record.get("error")),
        "token": _text(record.get("token")),
        "choices": list(CHOICES),
        "help": {
            CHOICE_SAVE_AND_START_NEW: (
                "Saves the previous recording under its own song and key, then starts a new "
                "recording. If saving does not work, nothing is changed."),
            CHOICE_START_NEW_WITHOUT_SAVING: (
                "Starts a new recording without keeping the unsaved changes. "
                "Projects you already saved are not touched."),
            CHOICE_CANCEL: (
                "Keeps the previous recording exactly as it is and leaves Multitrack."),
        },
    }


def _button_label(choice: str) -> str:
    if choice == CHOICE_SAVE_AND_START_NEW:
        return "💾 Save and start new"
    return choice


def render_entry_prompt(st_obj: Any, ss: Any) -> bool:
    """Draw the open question with its three buttons. True when it was drawn.

    The buttons act in their click callbacks, which run before the next run draws anything, so
    the reset never touches a widget that already exists. Stacked full-width: the same on a
    phone and a desktop.
    """
    prompt = describe_entry_prompt(ss)
    if not prompt:
        return False
    token = prompt["token"]
    try:
        container = st_obj.container(border=True)
    except Exception:
        container = st_obj
    with container:
        st_obj.warning(prompt["heading"])
        st_obj.markdown(prompt["message"])
        if prompt["error"]:
            st_obj.error(prompt["error"])
        for choice in prompt["choices"]:
            st_obj.button(
                _button_label(choice),
                key=f"mt_sessctx_{choice.replace(' ', '_').lower()}_{token}",
                type="primary" if choice == CHOICE_SAVE_AND_START_NEW else "secondary",
                use_container_width=True,
                help=prompt["help"].get(choice, ""),
                on_click=resolve_entry_choice,
                args=(ss, choice),
                kwargs={"token": token, "st": st_obj},
            )
    return True


def render_switch_notice(st_obj: Any, ss: Any) -> bool:
    """The one line left by Cancel, on the page the musician went back to. Shown once."""
    text = _text(_pop(ss, NOTICE_KEY))
    if not text:
        return False
    try:
        st_obj.info(text)
    except Exception:
        return False
    return True
