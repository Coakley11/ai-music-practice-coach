"""Issue 64 slice 4: knowing what is at risk before anything replaces it.

Four different things get called "my recording", and only one of them is safe to throw
away without asking:

``WORK_NONE``              nothing recorded or prepared - switching costs nothing.
``WORK_UNSAVED_TAKE``      audio exists and has never been saved to any project.
``WORK_SAVED_PROJECT``     a saved project is open and matches what is on disk.
``WORK_LOADED_CHANGED``    a saved project is open and has been changed since.

The distinction matters because the app must not silently discard a take, and must not
carry it into an unrelated song either. A flute take recorded against *All the Things
You Are* is not part of *Eleanor Rigby* just because the musician navigated there.

**How "changed" is decided.** Not by instrumenting every widget - that would mean a new
flag beside every control and one missed call away from lying. Instead the saveable
content is fingerprinted, and anything differing from the stamp taken at the last save
or load is an unsaved change. A fingerprint cannot miss a change it was never told
about.

**What goes into it, and why not the whole WAV.** Hashing every byte of every layer on
every rerun would be the obvious answer and an expensive one. Length alone is the cheap
answer and a wrong one: two takes of the same length are indistinguishable, and a second
attempt at the same phrase is exactly that. So each slot contributes its length *and* a
hash of its first and last few kilobytes - constant work whatever the file size, and a
different performance differs in its samples well before the end. The take markers the
recorder already maintains (``take_nonce``, ``is_take_saved``) go in as well, so a
re-record that somehow produced byte-identical audio would still register.
"""

from __future__ import annotations

import hashlib
from typing import Any, Mapping

__all__ = [
    "RECORDING_CONTEXT_KEY",
    "RECORDING_IDENTITY_KEY",
    "WORK_LOADED_CHANGED",
    "WORK_NONE",
    "WORK_SAVED_PROJECT",
    "WORK_UNSAVED_TAKE",
    "WORK_STAMP_KEY",
    "classify_work",
    "describe_work",
    "keep_saved_after_restore",
    "mark_project_saved",
    "stamp_is_current",
    "owner_key",
    "practice_key_owner",
    "recording_owned_by",
    "recording_owner",
    "recording_project_label",
    "recording_song_title",
    "switch_guard",
    "work_fingerprint",
    "work_is_at_risk",
]

WORK_NONE = "none"
WORK_UNSAVED_TAKE = "unsaved_take"
WORK_SAVED_PROJECT = "saved_project"
WORK_LOADED_CHANGED = "loaded_with_changes"

#: Where the fingerprint of the last save or load is kept.
WORK_STAMP_KEY = "_mt_work_stamp"

#: The song that owns the working recording, bound when its first layer arrived
#: (``multitrack_activity.retain_project_source``) or restored with a loaded project.
RECORDING_CONTEXT_KEY = "mt_activity_source_context"
#: The recording-time identity frozen with the first layer
#: (``multitrack_recording_identity.freeze_recording_identity``).
RECORDING_IDENTITY_KEY = "mt_recording_identity"


def _text(value: Any) -> str:
    return str(value or "").strip()


def _active_project_id(session_state: Mapping[str, Any]) -> str:
    for key in ("multitrack_catalog_active_id", "mt_hist_active_item",
                "_last_catalog_multitrack_id"):
        value = _text(session_state.get(key))
        if value:
            return value
    return ""


def _slot_names() -> list[str]:
    try:
        from multitrack_slots import MULTITRACK_SLOTS

        return list(MULTITRACK_SLOTS)
    except Exception:
        return []


#: How much of each end of a layer is hashed. Enough to cover a WAV header and a real
#: stretch of samples; small enough that the cost does not grow with the recording.
_SAMPLE_BYTES = 8192


def _audio_identity(audio: Any) -> str:
    """A cheap, stable identity for one layer's audio.

    Length plus a digest of both ends. Constant work regardless of how long the
    recording is, and two different performances of the same length differ somewhere in
    the first or last few kilobytes in any realistic case - whereas comparing lengths
    alone treats them as the same take.
    """
    if not isinstance(audio, (bytes, bytearray)):
        return "0"
    raw = bytes(audio)
    digest = hashlib.sha256()
    digest.update(raw[:_SAMPLE_BYTES])
    if len(raw) > _SAMPLE_BYTES:
        digest.update(raw[-_SAMPLE_BYTES:])
    return f"{len(raw)}:{digest.hexdigest()[:16]}"


def _take_markers(session_state: Mapping[str, Any], slot: str) -> str:
    """The recorder's own revision markers for this slot, when they are available."""
    try:
        from multitrack_takes import is_take_saved, take_nonce

        # Both read through .get only, so the live proxy can go straight in - copying
        # the session per slot would be pure waste on a path that runs every rerun.
        nonce = take_nonce(session_state, slot)
        return f"{nonce}:{int(bool(is_take_saved(session_state, slot)))}"
    except Exception:
        return ""


def work_fingerprint(session_state: Mapping[str, Any]) -> str:
    """A digest of everything a save would capture."""
    parts: list[str] = [_active_project_id(session_state)]
    tracks = session_state.get("mt_tracks")
    tracks = tracks if isinstance(tracks, Mapping) else {}
    controls = session_state.get("mt_track_controls")
    controls = controls if isinstance(controls, Mapping) else {}
    for slot in _slot_names():
        parts.append(f"{slot}:{_audio_identity(tracks.get(slot))}")
        parts.append(f"{slot}:take:{_take_markers(session_state, slot)}")
        # 2026-12-03: each value as the project defines it - the live value, else the project's stored
        # control (a load fills the live keys only on the next run), else the default - normalised, so a
        # project just opened or saved reads "Saved" rather than a spurious "Unsaved changes".
        ctrl = controls.get(slot) if isinstance(controls.get(slot), Mapping) else {}
        for control, field, default in (("vol", "volume", 1.0), ("delay", "delay", 0.0)):
            raw = session_state.get(f"mt_{control}_{slot}")
            raw = ctrl.get(field, default) if raw is None else raw
            try:
                parts.append(f"{slot}:{control}:{float(raw):.3f}")
            except (TypeError, ValueError):
                parts.append(f"{slot}:{control}:{default:.3f}")
        for control in ("mute", "solo"):
            raw = session_state.get(f"mt_{control}_{slot}")
            parts.append(f"{slot}:{control}:{bool(ctrl.get(control, False) if raw is None else raw)}")
        parts.append(f"{slot}:name:{_text(session_state.get(f'mt_name_{slot}') or ctrl.get('layer_name'))}")
        parts.append(
            f"{slot}:inst:{_text(session_state.get(f'mt_layer_instrument_{slot}'))}")
    # The backing's level, Mute / Solo and the download's With / Without choice are saved with the project.
    try:
        parts.append(f"backing_vol:{float(session_state.get('mt_backing_volume', 0.75)):.3f}")
    except (TypeError, ValueError):
        parts.append("backing_vol:0.750")
    for key in ("mt_backing_mute", "mt_backing_solo", "include_backing_mix"):
        parts.append(f"{key}:{bool(session_state.get(key, False))}")
    parts.append(f"mix:{_audio_identity(session_state.get('mixed_track_wav'))}")
    parts.append(f"backing:{_text(session_state.get('mt_backing_prepared_at'))}")
    parts.append(f"backing_ref:{_text(session_state.get('mt_backing_storage_ref'))}")
    parts.append(f"backing_scope:{_text(session_state.get('mt_backing_scope'))}")
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:20]


def _has_content(session_state: Mapping[str, Any]) -> bool:
    try:
        from media_multitrack_catalog import session_has_saveable_multitrack_content

        return bool(session_has_saveable_multitrack_content(dict(session_state)))
    except Exception:
        tracks = session_state.get("mt_tracks")
        if isinstance(tracks, Mapping):
            return any(isinstance(v, (bytes, bytearray)) and v for v in tracks.values())
        return False


def mark_project_saved(session_state: Any) -> str:
    """Record that what is in the session is now what is on disk.

    Called after a save and after a load - the two moments the working state and the
    stored project agree.
    """
    stamp = work_fingerprint(session_state)
    try:
        session_state[WORK_STAMP_KEY] = stamp
    except Exception:
        pass
    return stamp


def stamp_is_current(session_state: Mapping[str, Any]) -> bool:
    """The session still matches the last save or load."""
    stamp = _text(session_state.get(WORK_STAMP_KEY))
    return bool(stamp) and stamp == work_fingerprint(session_state)


def keep_saved_after_restore(session_state: Any, was_current: bool, slots: Any) -> bool:
    """Bringing a saved project's own layers back is not a change to it.

    ``was_current``: ``stamp_is_current`` taken just BEFORE the page restored layers. If the session
    matched its stamp then, and every layer holding audio now is a saved one, take the stamp again -
    the only difference is the project's own saved audio and its saved marks coming back. A restored
    unsaved take (a draft never saved) keeps it "changed". True when the stamp was taken again.
    """
    if not was_current:
        return False
    try:
        from multitrack_takes import is_take_saved
    except ImportError:
        return False
    tracks = session_state.get("mt_tracks")
    tracks = tracks if isinstance(tracks, Mapping) else {}
    for slot in slots or ():
        if tracks.get(slot) and not is_take_saved(session_state, slot):
            return False
    mark_project_saved(session_state)
    return True


def _has_layer_audio(session_state: Mapping[str, Any]) -> bool:
    try:
        from multitrack_session_persistence import session_has_layer_audio

        return bool(session_has_layer_audio(session_state))
    except Exception:
        tracks = session_state.get("mt_tracks")
        if isinstance(tracks, Mapping):
            return any(isinstance(v, (bytes, bytearray)) and v for v in tracks.values())
        return False


def classify_work(session_state: Mapping[str, Any]) -> str:
    if not _has_content(session_state):
        return WORK_NONE
    if not _active_project_id(session_state):
        # 12-05 (user: protect recordings, do not interrupt practice): a backing track made
        # with no instrument recorded on it is not a recording - "Make backing track" makes it
        # again - so on its own it never asks.
        if not _has_layer_audio(session_state):
            return WORK_NONE
        return WORK_UNSAVED_TAKE
    stamp = _text(session_state.get(WORK_STAMP_KEY))
    if stamp and stamp == work_fingerprint(session_state):
        return WORK_SAVED_PROJECT
    # No stamp means this session never saw the save or load that produced the project,
    # so it cannot claim the content matches. Treat it as changed and ask.
    return WORK_LOADED_CHANGED


def work_is_at_risk(session_state: Mapping[str, Any]) -> bool:
    """True when replacing the working project would lose something not on disk."""
    return classify_work(session_state) in (WORK_UNSAVED_TAKE, WORK_LOADED_CHANGED)


def recording_song_title(session_state: Mapping[str, Any]) -> str:
    """The song the working recording was made for - never the song open now.

    Read from the owner bound at the first layer, then from the frozen recording
    identity. Empty when neither knows, in which case callers say "your recording"
    rather than borrow the current song's name.
    """
    return recording_owner(session_state)["title"]


def recording_project_label(session_state: Mapping[str, Any]) -> str:
    """How the at-risk work is named to the musician, in Markdown.

    An unsaved take is named by its own song ("your unsaved **Blue Bossa** recording");
    an open project with changes by its project name.
    """
    state = classify_work(session_state)
    title = recording_song_title(session_state)
    if state == WORK_LOADED_CHANGED:
        name = _text(session_state.get("mt_history_save_name")) or title
        if name:
            return f"the unsaved changes in **{name}**"
        return "the unsaved changes in your open Multitrack project"
    if title:
        return f"your unsaved **{title}** recording"
    return "your unsaved Multitrack recording"


def describe_work(session_state: Mapping[str, Any]) -> dict[str, Any]:
    """What is at risk, in words, with the choices that make sense for it.

    The work is named by its own song or project, never by whatever is open now: a
    Blue Bossa take is still a Blue Bossa take while the musician is in a Style Jam.
    """
    state = classify_work(session_state)
    project = _active_project_id(session_state)
    if state == WORK_NONE:
        return {"state": state, "at_risk": False, "message": "", "choices": [],
                "recording_title": ""}
    title = recording_song_title(session_state)
    if state == WORK_UNSAVED_TAKE:
        named = f"The **{title}** recording" if title else "This recording"
        return {
            "state": state,
            "at_risk": True,
            "message": (
                f"{named} in Multitrack has never been saved. Opening another project "
                "or song would discard it."
            ),
            "choices": ["Save as New Project", "Continue Editing", "Discard", "Cancel"],
            "project_id": "",
            "recording_title": title,
        }
    if state == WORK_LOADED_CHANGED:
        name = _text(session_state.get("mt_history_save_name")) or title
        named = f"The Multitrack project **{name}**" if name else "This project"
        return {
            "state": state,
            "at_risk": True,
            "message": (
                f"{named} has changes that are not saved yet. Opening another "
                "project or song would lose them."
            ),
            "choices": ["Save Changes", "Save as New Project", "Continue Editing",
                        "Discard", "Cancel"],
            "project_id": project,
            "recording_title": title,
        }
    return {
        "state": state,
        "at_risk": False,
        "message": "This project is saved.",
        "choices": [],
        "project_id": project,
        "recording_title": title,
    }


# ------------------------------------------------------------------ recording ownership
#
# A take belongs to the song it was recorded for. The Practice Key control in the sidebar
# belongs to whatever is open *now* - which may be a different Catalog song, a Custom SBI
# preview, a Style Jam or another generated session. Asking "would this key change affect
# your recording?" is only honest when the two are the same thing. Otherwise a key change
# in an unrelated Style Jam was announced as a change to a Blue Bossa take it could not
# touch: the take's layers keep the key they were played in (``mt_layer_recording_keys``)
# whatever the sidebar does later.
#
# Both sides are reduced to the same ``kind|id`` form. Unknown on either side means
# "cannot prove they differ", and the guard keeps asking - it fails closed.

_KIND_ALIASES = {
    "catalog": "catalog",
    "catalog song": "catalog",
    "catalog_song": "catalog",
    "regular_song": "catalog",
    "custom": "custom",
    "custom song": "custom",
    "custom_song": "custom",
    "custom_progression": "custom",
    "composition": "composition",
    "composed song": "composition",
    "composition_song": "composition",
    "composed": "composition",
}

_CUSTOM_PREFIXES = ("custom::", "custom\x1f")
_COMPOSITION_PREFIXES = ("composition::", "composition\x1f")


def owner_key(kind: Any, source_id: Any) -> str:
    """``kind|id`` for one owner, normalised so both sides compare the same way.

    Custom and Composition ids are stored with and without their ``custom::`` /
    ``composition::`` prefix depending on which helper produced them; the prefix is
    dropped. A Custom or Composition pick that arrives labelled "catalog" is classified
    by its prefix. Returns ``""`` when either part is missing.
    """
    kind_text = _text(kind).lower()
    kind_text = _KIND_ALIASES.get(kind_text, kind_text)
    sid = _text(source_id)
    if sid.startswith(_CUSTOM_PREFIXES) and kind_text in ("catalog", "custom"):
        kind_text = "custom"
    elif sid.startswith(_COMPOSITION_PREFIXES) and kind_text in ("catalog", "composition"):
        kind_text = "composition"
    prefixes: tuple[str, ...] = ()
    if kind_text == "custom":
        prefixes = _CUSTOM_PREFIXES
    elif kind_text == "composition":
        prefixes = _COMPOSITION_PREFIXES
    for prefix in prefixes:
        if sid.startswith(prefix):
            sid = sid[len(prefix):].strip()
            break
    if not kind_text or not sid:
        return ""
    return f"{kind_text}|{sid}"


def recording_owner(session_state: Mapping[str, Any]) -> dict[str, Any]:
    """Who the working recording belongs to: ``keys`` (normalised), ``title``, ``known``.

    Two records can name the owner, both written when the first layer arrived and never
    re-read from the live sidebar: the activity source context (also restored with a
    loaded project) and the frozen recording identity. Both are offered, so a match on
    either counts as the same owner - the direction that keeps asking.
    """
    keys: list[str] = []
    title = ""
    ctx = session_state.get(RECORDING_CONTEXT_KEY)
    if isinstance(ctx, Mapping):
        key = owner_key(ctx.get("source_type"), ctx.get("source_id"))
        if key:
            keys.append(key)
        title = _text(ctx.get("song"))
    identity = session_state.get(RECORDING_IDENTITY_KEY)
    if isinstance(identity, Mapping):
        key = owner_key(identity.get("song_source_type"), identity.get("song_source_id"))
        if key and key not in keys:
            keys.append(key)
        title = title or _text(identity.get("song_source_name"))
    if not title:
        title = _text(session_state.get("_mt_loaded_project_song"))
    return {"keys": tuple(keys), "title": title, "known": bool(keys)}


def _owner_keys(owner: Any) -> tuple[str, ...]:
    if owner is None:
        return ()
    if isinstance(owner, str):
        return (owner.strip(),) if owner.strip() else ()
    if isinstance(owner, Mapping):
        return _owner_keys(owner.get("keys"))
    try:
        return tuple(_text(k) for k in owner if _text(k))
    except TypeError:
        return ()


def recording_owned_by(session_state: Mapping[str, Any], owner: Any) -> bool:
    """True when the working recording belongs to ``owner`` - or when that cannot be told.

    ``owner`` is one normalised key, several equivalent keys, or a mapping with
    ``keys``. An unknown owner on either side answers True: the guard must keep
    protecting a take whose song it cannot name.
    """
    recorded = set(recording_owner(session_state)["keys"])
    current = set(_owner_keys(owner))
    if not recorded or not current:
        return True
    return bool(recorded & current)


#: Practice Key widgets whose key belongs to a generated or preview session, never to a
#: song a Multitrack take could have been recorded for.
_GENERATED_WIDGET_OWNERS = {
    "display_key_style_jam_backing": "creative|creative::entry_style_jam",
    "display_key_jam_generator_backing": "creative|creative::jam_session_generator",
    # The Composition SBI lane key is a preview key only: it is never written to the
    # Composition's own Practice Key (sbi_lane_practice_key).
    "display_key_sbi_composition": "preview|composition_lane",
}


def _song_owner_keys(session_state: Any) -> tuple[str, ...]:
    """The global active song, resolved the same two ways the recording's owner was."""
    keys: list[str] = []
    try:
        from song_coach_context import global_song_identity, source_owner

        identity = _text(global_song_identity(session_state, source_owner(session_state)))
        kind, sep, pick = identity.partition("|")
        if sep:
            key = owner_key(kind, pick)
            if key:
                keys.append(key)
    except Exception:
        pass
    try:
        from recording_analysis_context import resolve_active_song_source

        song = resolve_active_song_source(dict(session_state))
        if isinstance(song, Mapping):
            key = owner_key(song.get("song_source_type"), song.get("song_source_id"))
            if key and key not in keys:
                keys.append(key)
    except Exception:
        pass
    return tuple(keys)


def practice_key_owner(session_state: Any, widget_key: str = "") -> tuple[str, ...]:
    """Who the sidebar Practice Key control belongs to right now, as owner keys.

    * The Style Jam / Jam Session Generator Backing widgets, and the Composition SBI
      preview lane, belong to their generated or preview session.
    * A Custom SBI preview of a Custom that is not the Global Active song is a preview
      key; when it *is* the Global Active Custom, it is that song's key.
    * A Creative Style Jam / Jam Session that owns its practice settings belongs to that
      jam, whichever widget shows it.
    * Missions, Catalog, Custom and Composition keys write the underlying song's key, so
      they belong to the global active song.

    ``()`` means unknown, and the guard keeps asking.
    """
    widget = _text(widget_key)
    if widget in _GENERATED_WIDGET_OWNERS:
        return (_GENERATED_WIDGET_OWNERS[widget],)
    if widget == "display_key_sbi_custom":
        try:
            from source_session_state import (
                _resolve_sbi_custom_uuid_pick,
                sbi_custom_identity_is_global_active,
            )

            if not sbi_custom_identity_is_global_active(session_state):
                pick = _text(_resolve_sbi_custom_uuid_pick(session_state)) or "custom"
                return (f"preview|sbi_custom|{pick}",)
        except Exception:
            pass
    if widget != "display_key_mission_backing":
        # A Mission's key is written into its underlying song, so it is never a jam's.
        jam_pick = ""
        jam_owns = False
        try:
            from songs.practice_key_state import (
                creative_jam_owns_practice_settings,
                resolve_creative_settings_pick,
            )

            if creative_jam_owns_practice_settings(session_state):
                jam_owns = True
                jam_pick = _text(resolve_creative_settings_pick(session_state))
        except Exception:
            pass
        if not jam_owns:
            try:
                from generated_jam_key_context import generated_jam_owns_practice_key

                jam_owns = bool(generated_jam_owns_practice_key(session_state))
            except Exception:
                jam_owns = False
        if jam_owns:
            return (owner_key("creative", jam_pick or "generated_jam"),)
    return _song_owner_keys(session_state)


def switch_guard(
    session_state: Mapping[str, Any],
    *,
    reason: str = "",
    target: str = "",
    owner: Any = None,
) -> dict[str, Any]:
    """Whether an action that replaces the working project may proceed unasked.

    ``allowed`` is only ever true when nothing would be lost - or, when ``owner`` is
    given, when the action provably belongs to a different song or session than the
    recording (``other_owner``). The caller must not treat a guard it did not run as
    permission - a silent replace is the failure this exists to prevent.
    """
    described = describe_work(session_state)
    other_owner = bool(
        owner is not None
        and described["at_risk"]
        and not recording_owned_by(session_state, owner)
    )
    return {
        **described,
        "allowed": (not described["at_risk"]) or other_owner,
        "other_owner": other_owner,
        "reason": _text(reason),
        "target": _text(target),
    }
