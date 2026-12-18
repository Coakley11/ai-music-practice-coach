"""Global display-key session state (sidebar transpose for the active song)."""

from __future__ import annotations

import os
import re
import threading
import time
from dataclasses import dataclass
from typing import Any

from music_theory import coerce_key_to_mode, display_key_options, key_mode

IDENTITY_KEY = "_display_key_song_identity"
LAST_DISPLAY_KEY = "_last_app_display_key"
PENDING_DISPLAY_KEY = "_pending_display_key"
PENDING_DISPLAY_KEY_PICK = "_pending_display_key_pick"
PENDING_DISPLAY_KEY_SOURCE = "_pending_display_key_source"
DISPLAY_KEY_OWNER_IDENTITY_KEY = "_display_key_owner_identity"
DISPLAY_KEY_WIDGET_OWNER_ID_KEY = "_display_key_widget_owner_id"
DISPLAY_KEY_OWNER_TRANSITION_KEY = "_display_key_owner_transition"
LAST_DISPLAY_KEY_SAVE_OK_KEY = "_last_display_key_save_ok"
CPL_JUMP_HOME_TARGET = "_cpl_jump_home_target"
BACKING_NEEDS_REGEN = "_backing_needs_regen"


def _jam_session_id_for_widget_owner(session: dict[str, Any]) -> str:
    jam = session.get("improv_jam_session")
    if isinstance(jam, dict):
        jam_id = str(jam.get("id") or "").strip()
        if jam_id:
            return jam_id
    return str(session.get("_jam_session_generator_session_id") or "").strip()


def resolve_display_key_widget_owner_id(session: dict[str, Any]) -> str:
    """Backing-owner identity for the live `display_key` widget.

    Song identity is not enough: Global Active can stay Say while Backing owner
    switches entry_jam → regular_song. A leftover Jam Eb must not look like a
    Catalog user edit.
    """
    ctx = None
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
    except Exception:
        ctx = None
    # A Karaoke performance binds Backing to Now Singing; the sidebar widget
    # still belongs to Now Editing (the global source resolved below). Reading
    # the entry's context as the owner re-seeded Shallow G to River Comp's D.
    try:
        from backing_source_navigation import karaoke_performance_owns_backing

        if ctx is not None and karaoke_performance_owns_backing(session, ctx):
            ctx = None
    except ImportError:
        pass
    src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    page = str(session.get("studio_page") or "").strip().lower()

    # Like Mission below: a jam's Backing context does not own the sidebar on
    # Songs / Practice, where the global song does (the Style Jam's F# was being
    # re-seeded there as an owner transition).
    if src == "entry_jam" and page not in {"picker", "practice", "songs"}:
        entry = str(session.get("improv_entry_mode") or "").strip()
        ctx_entry = str(getattr(ctx, "entry_mode", "") or "").strip() if ctx is not None else ""
        # On Creative the workflow on screen owns the key; the Backing context is
        # only the last *launched* jam. Letting it win made the Generator, opened
        # after a Style Jam, resolve as the Style Jam owner and inherit its key.
        live_jam = page == "creative" and entry in {"Style Jam Mode", "Jam Session Generator"}
        if not live_jam:
            entry = ctx_entry or entry
        jam_id = ""
        if ctx is not None and (not live_jam or ("Style Jam" in ctx_entry) == ("Style Jam" in entry)):
            jam_id = str(getattr(ctx, "jam_id", "") or "").strip()
        if "Style Jam" not in entry:
            jam_id = jam_id or _jam_session_id_for_widget_owner(session)
        if "Style Jam" in entry:
            return f"style_jam::{jam_id or 'jam'}"
        return f"entry_jam::{jam_id or 'jam'}"
    if src == "mission" and page not in {"picker", "practice", "songs"}:
        mid = ""
        if ctx is not None:
            mid = str(
                getattr(ctx, "mission_id", "") or getattr(ctx, "active_song_id", "") or ""
            ).strip()
        if not mid:
            mid = str(
                session.get("improv_active_mission") or session.get("improv_mission_pick") or ""
            ).strip()
        return f"mission::{mid or 'mission'}"
    if src == "song_improv":
        pick = ""
        if ctx is not None:
            pick = str(
                getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or ""
            ).strip()
        if not pick:
            pick = str(session.get("active_catalog_pick_key") or "").strip()
        return f"song_improv::{pick or 'sbi'}"
    if src == "custom_progression":
        pick = ""
        if ctx is not None:
            pick = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
        if not pick:
            pick = str(session.get("active_catalog_pick_key") or "").strip()
        return f"custom::{pick or 'custom'}"
    if src == "composition_song":
        pick = ""
        if ctx is not None:
            pick = str(
                getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or ""
            ).strip()
        if not pick:
            pick = str(session.get("active_catalog_pick_key") or "").strip()
        return f"composition::{pick}" if pick else "composition"
    if src == "regular_song":
        pick = ""
        if ctx is not None:
            pick = str(
                getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or ""
            ).strip()
        if not pick:
            pick = str(session.get("active_catalog_pick_key") or "").strip()
        return f"catalog::{pick}" if pick else "catalog"

    if page == "creative":
        entry = str(session.get("improv_entry_mode") or "").strip()
        if "Style Jam" in entry:
            jam_id = _jam_session_id_for_widget_owner(session)
            return f"style_jam::{jam_id or 'jam'}"
        if "Jam Session" in entry:
            jam_id = _jam_session_id_for_widget_owner(session)
            return f"entry_jam::{jam_id or 'jam'}"
        if "Mission" in entry:
            mid = str(
                session.get("improv_active_mission") or session.get("improv_mission_pick") or ""
            ).strip()
            return f"mission::{mid or 'mission'}"

    pick = str(session.get("active_catalog_pick_key") or "").strip()
    if pick.startswith("composition::"):
        return f"composition::{pick}"
    if pick.startswith("custom::"):
        return f"custom::{pick}"
    if pick:
        return f"catalog::{pick}"
    return f"page::{page or 'unknown'}"


def owner_transition_record(session: dict[str, Any]) -> dict[str, Any] | None:
    raw = session.get(DISPLAY_KEY_OWNER_TRANSITION_KEY)
    return raw if isinstance(raw, dict) else None


def canonical_token_for_owner_transition(session: dict[str, Any]) -> str:
    rec = owner_transition_record(session)
    if not rec:
        return ""
    return str(rec.get("canonical") or "").strip()


def stale_widget_token_for_owner_transition(session: dict[str, Any]) -> str:
    rec = owner_transition_record(session)
    if not rec:
        return str(session.get("_specialized_practice_token_leaving") or "").strip()
    return str(rec.get("stale") or session.get("_specialized_practice_token_leaving") or "").strip()


def widget_value_is_stale_owner_transition(session: dict[str, Any], token: str) -> bool:
    tok = str(token or "").strip()
    if not tok:
        return False
    rec = owner_transition_record(session)
    leaving = str(session.get("_specialized_practice_token_leaving") or "").strip()
    if rec:
        stale = str(rec.get("stale") or "").strip()
        canonical = str(rec.get("canonical") or "").strip()
        if stale and tok == stale:
            return True
        if canonical and tok != canonical and leaving and tok == leaving:
            return True
        return False
    return bool(leaving and tok == leaving)


def canonical_display_key_for_current_owner(session: dict[str, Any]) -> str:
    """New owner's canonical Practice Key — never the leftover live widget."""
    owner_id = resolve_display_key_widget_owner_id(session)
    rec = owner_transition_record(session)
    if rec and str(rec.get("to") or "").strip() == owner_id:
        stored = str(rec.get("canonical") or "").strip()
        if stored:
            return stored
    if owner_id.startswith("catalog::"):
        pick = owner_id.split("::", 1)[1].strip()
        leaving = str(session.get("_specialized_practice_token_leaving") or "").strip()
        saved = ""
        if pick:
            try:
                from songs.practice_key_state import get_practice_concert_key

                saved = str(get_practice_concert_key(session, pick) or "").strip()
            except ImportError:
                saved = ""
        if saved and leaving and saved == leaving:
            saved = ""
        if saved:
            return saved
        sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
        orig = str((sel or {}).get("key") or (sel or {}).get("original_key") or "").strip()
        if orig and not (leaving and orig == leaving):
            return orig
        return ""
    if owner_id.startswith("composition::"):
        pick = owner_id.split("::", 1)[1].strip() if "::" in owner_id[14:] or owner_id.count("::") >= 2 else owner_id
        # owner_id is composition::{pick} where pick may itself be composition::uuid
        if owner_id.startswith("composition::composition::"):
            pick = owner_id[len("composition::") :]
        elif owner_id == "composition":
            pick = str(session.get("active_catalog_pick_key") or "").strip()
        else:
            pick = owner_id[len("composition::") :]
        try:
            from songs.practice_key_state import get_practice_concert_key

            saved = str(get_practice_concert_key(session, pick) or "").strip()
            if saved:
                return saved
        except ImportError:
            pass
        try:
            from composition_songs_bridge import composition_home_key, find_composition_document

            doc = find_composition_document(session, pick)
            if isinstance(doc, dict):
                return str(composition_home_key(doc) or "").strip()
        except ImportError:
            pass
        return ""
    if owner_id.startswith("entry_jam::") or owner_id.startswith("style_jam::"):
        entry = str(session.get("improv_entry_mode") or "").strip()
        # On Creative the live entry mode is the jam on screen. The Backing
        # context is the *last* Backing session (e.g. the Generator's) and only
        # speaks for Backing; letting it win here gave Style Jam the Generator's
        # key.
        on_creative = str(session.get("studio_page") or "").strip().lower() == "creative"
        if not (on_creative and entry in ("Style Jam Mode", "Jam Session Generator")):
            try:
                from backing_context import get_backing_context

                ctx = get_backing_context(session)
                if ctx is not None:
                    entry = str(getattr(ctx, "entry_mode", "") or entry).strip()
            except Exception:
                pass
        if "Style Jam" in entry or owner_id.startswith("style_jam::"):
            try:
                from backing_practice_key_control import style_jam_authoritative_concert_key

                tok = str(style_jam_authoritative_concert_key(session) or "").strip()
                if tok:
                    return tok
            except ImportError:
                tok = str(session.get("improv_style_key") or "").strip()
                if tok:
                    return tok
            return str(session.get("improv_style_key") or "").strip()
        try:
            from music_workflow_state_store import get_workflow_blob

            jam_id = _jam_session_id_for_widget_owner(session)
            blob = get_workflow_blob(session, "jam_session_generator", jam_id) if jam_id else None
            if blob is not None:
                keys = getattr(blob, "keys", None)
                tonic = str(getattr(keys, "practice_tonic", "") or "").strip()
                if tonic:
                    # Full key identity: a C-minor jam is "Cm", never bare "C".
                    mode = str(getattr(keys, "practice_mode", "") or "").strip()
                    try:
                        from music_theory import key_center_token

                        return str(key_center_token(tonic, mode or "major") or tonic)
                    except Exception:
                        return tonic
        except Exception:
            pass
        jam = session.get("improv_jam_session")
        if isinstance(jam, dict):
            jammed = str(jam.get("key") or "").strip()
            if jammed:
                return jammed
        # Generator owner: the Generator's own key only, never Style Jam's.
        return str(session.get("improv_jam_key") or "").strip()
    if owner_id.startswith("mission::"):
        return str(session.get("improv_mission_concert_key") or "").strip()
    if owner_id.startswith("song_improv::") or owner_id.startswith("custom::"):
        pick = owner_id.split("::", 1)[1].strip() if "::" in owner_id else ""
        if pick:
            try:
                from songs.practice_key_state import get_practice_concert_key

                saved = str(get_practice_concert_key(session, pick) or "").strip()
                if saved:
                    return saved
            except ImportError:
                pass
        return str(session.get("display_key") or session.get("concert_key") or "").strip()
    return str(session.get("display_key") or session.get("concert_key") or "").strip()


def seed_display_key_for_owner_transition(
    session: dict[str, Any],
    token: str,
    *,
    st_like: Any | None = None,
) -> None:
    concert = str(token or "").strip()
    if not concert:
        return
    target = session
    if st_like is not None:
        ss = getattr(st_like, "session_state", None)
        if ss is not None:
            target = ss
    target["concert_key"] = concert
    target[LAST_DISPLAY_KEY] = concert
    if target is not session:
        session["concert_key"] = concert
        session[LAST_DISPLAY_KEY] = concert
    live = str(target.get("display_key") or "").strip()
    # Streamlit rejects even a same-value write after the sidebar widget exists.
    if live == concert:
        return
    try:
        from session_widget_safe import safe_assign_display_key

        safe_assign_display_key(target, concert, widget_safe=True, st_like=st_like)
    except ImportError:
        target["display_key"] = concert


def begin_display_key_owner_transition(
    session: dict[str, Any],
    *,
    new_owner_id: str,
    canonical: str,
    stale: str = "",
    st_like: Any | None = None,
) -> None:
    """Stamp an owner-switch boundary. Keep it until the widget actually shows canonical."""
    prev = str(session.get(DISPLAY_KEY_WIDGET_OWNER_ID_KEY) or "").strip()
    stale_tok = str(
        stale or session.get("display_key") or session.get("concert_key") or ""
    ).strip()
    canonical_tok = str(canonical or "").strip()
    new_id = str(new_owner_id or "").strip()
    if not new_id or not canonical_tok:
        return
    session[DISPLAY_KEY_OWNER_TRANSITION_KEY] = {
        "from": prev,
        "to": new_id,
        "canonical": canonical_tok,
        "stale": stale_tok,
    }
    session[DISPLAY_KEY_WIDGET_OWNER_ID_KEY] = new_id
    if canonical_tok != stale_tok:
        session["_specialized_practice_token_leaving"] = stale_tok or session.get(
            "_specialized_practice_token_leaving"
        )
        session["_specialized_leave_catalog_pk"] = canonical_tok
        if new_id.startswith("catalog::"):
            session["_specialized_leave_catalog_pick"] = new_id.split("::", 1)[1]
    seed_display_key_for_owner_transition(session, canonical_tok, st_like=st_like)
    try:
        from h3_live_key_trace import emit

        emit(
            session,
            "owner_transition_begin",
            widget_value=canonical_tok,
            from_owner=prev,
            to_owner=new_id,
            stale=stale_tok,
            canonical=canonical_tok,
        )
    except Exception:
        pass


def note_display_key_widget_owner(session: dict[str, Any]) -> str:
    """Bind widget-owner id to the current owner without treating it as a transition."""
    current = resolve_display_key_widget_owner_id(session)
    if current:
        session[DISPLAY_KEY_WIDGET_OWNER_ID_KEY] = current
    return current


def clear_display_key_owner_transition(session: dict[str, Any]) -> None:
    session.pop(DISPLAY_KEY_OWNER_TRANSITION_KEY, None)
    session.pop("_specialized_practice_token_leaving", None)
    session.pop("_specialized_leave_catalog_pk", None)
    session.pop("_specialized_leave_catalog_pick", None)


def _sticky_token_for_widget_owner(session: dict[str, Any], owner_id: str) -> str:
    """Current owner's persisted Practice Key — never the leftover landing rec."""
    oid = str(owner_id or "").strip()
    if oid.startswith("mission::"):
        return str(session.get("improv_mission_concert_key") or "").strip()
    pick = ""
    if "::" in oid:
        pick = oid.split("::", 1)[1].strip()
    if oid.startswith(("catalog::", "song_improv::", "custom::")) and pick:
        try:
            from songs.practice_key_state import get_practice_concert_key

            return str(get_practice_concert_key(session, pick) or "").strip()
        except ImportError:
            return ""
    return ""


def apply_display_key_owner_transition_if_needed(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
) -> str:
    """If the widget belongs to a different owner, seed the NEW owner's canonical key.

    Returns the canonical token when a transition is open/applied, else "".
    """
    current = resolve_display_key_widget_owner_id(session)
    prev = str(session.get(DISPLAY_KEY_WIDGET_OWNER_ID_KEY) or "").strip()
    live = str(session.get("display_key") or session.get("concert_key") or "").strip()
    rec = owner_transition_record(session)

    if rec:
        canonical = str(rec.get("canonical") or "").strip()
        to_id = str(rec.get("to") or "").strip()
        same_owner = bool(current and ((to_id and current == to_id) or prev == current))
        # Mission same-owner user edit: landing rec (Bm) must not keep reseeding
        # after improv_mission_concert_key already moved (Cm). Live Mission
        # concert wins; leftover rec is not a new owner transition.
        if (
            str(current or "").startswith("mission::")
            and prev == current
        ):
            mission_live = str(session.get("improv_mission_concert_key") or "").strip()
            if mission_live and canonical and mission_live != canonical:
                clear_display_key_owner_transition(session)
                return ""
        # Leftover landing rec must not reseed Original over a later same-owner
        # user Practice Key (Shape sticky Dm vs rec canonical Bm).
        if same_owner and canonical:
            owner_sticky = _sticky_token_for_widget_owner(session, current)
            if owner_sticky and owner_sticky != canonical:
                clear_display_key_owner_transition(session)
                if live != owner_sticky:
                    seed_display_key_for_owner_transition(
                        session, owner_sticky, st_like=st_like
                    )
                return owner_sticky
            if (
                live
                and live != canonical
                and not widget_value_is_stale_owner_transition(session, live)
            ):
                clear_display_key_owner_transition(session)
                return ""
        if current and to_id and current != to_id:
            canonical = canonical_display_key_for_current_owner(session) or canonical
            if canonical:
                begin_display_key_owner_transition(
                    session,
                    new_owner_id=current,
                    canonical=canonical,
                    stale=live,
                    st_like=st_like,
                )
            return canonical
        if canonical:
            seed_display_key_for_owner_transition(session, canonical, st_like=st_like)
            if current:
                session[DISPLAY_KEY_WIDGET_OWNER_ID_KEY] = current
            return canonical
        return ""

    if not current:
        return ""

    if prev == current:
        return ""

    if not prev:
        leaving = str(session.get("_specialized_practice_token_leaving") or "").strip()
        canonical = canonical_display_key_for_current_owner(session)
        specialized = current.startswith(
            ("entry_jam::", "style_jam::", "mission::", "song_improv::")
        )
        if canonical and live and live != canonical and (
            leaving or specialized
        ):
            begin_display_key_owner_transition(
                session,
                new_owner_id=current,
                canonical=canonical,
                stale=live,
                st_like=st_like,
            )
            return canonical
        session[DISPLAY_KEY_WIDGET_OWNER_ID_KEY] = current
        return ""

    canonical = canonical_display_key_for_current_owner(session)
    if not canonical:
        session[DISPLAY_KEY_WIDGET_OWNER_ID_KEY] = current
        return ""
    begin_display_key_owner_transition(
        session,
        new_owner_id=current,
        canonical=canonical,
        stale=live,
        st_like=st_like,
    )
    return canonical


def resolve_restore_display_key(
    session: dict[str, Any],
    *,
    override: str = "",
    core_display_key: str = "",
    workspace_payload: dict[str, Any] | None = None,
    pick_key: str = "",
) -> str:
    """Best saved practice/display key for catalog restore (not catalog original).

    ``pick_key``: the song being restored. Then only that song's own key is used -- its saved Practice Key, or the
    active-song record when it is that song's -- never the record or pending widget value of the song before it
    (user, 2026-11-29: a recovery to another song carried the previous song's key into it).
    """
    dk = str(override or "").strip()
    if dk:
        return dk
    dk = str(core_display_key or "").strip()
    if dk:
        return dk
    pick = str(pick_key or "").strip()
    if pick:
        return canonical_display_key_for_pick(session, pick)
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY

        meta = session.get(ACTIVE_SONG_STATE_KEY)
        if isinstance(meta, dict):
            dk = str(meta.get("display_key") or "").strip()
            if dk:
                return dk
    except ImportError:
        pass
    dk = str(session.get(PENDING_DISPLAY_KEY) or "").strip()
    if dk:
        return dk
    if isinstance(workspace_payload, dict) and workspace_payload:
        try:
            from active_song_state import _resolve_display_key_from_music_blob

            dk = _resolve_display_key_from_music_blob(workspace_payload, home_key="")
            if dk:
                return dk
        except ImportError:
            pass
    return ""


def canonical_display_key_for_pick(session: dict[str, Any], pick_key: str) -> str:
    """Saved practice display key for one pick_key only (ignores other songs' canonical)."""
    pk = str(pick_key or "").strip()
    if not pk:
        return ""
    try:
        from practice_key_mode import is_fixed_practice_key_mode

        if is_fixed_practice_key_mode(session):
            return ""
    except ImportError:
        pass
    try:
        from songs.practice_key_state import get_practice_concert_key

        saved = get_practice_concert_key(session, pk)
        if saved:
            try:
                from generated_jam_key_context import generated_jam_practice_key_tokens

                if str(saved).strip() in generated_jam_practice_key_tokens(session):
                    saved = ""
            except ImportError:
                pass
        if saved:
            return saved
    except ImportError:
        pass
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY

        meta = session.get(ACTIVE_SONG_STATE_KEY)
        if isinstance(meta, dict) and str(meta.get("pick_key") or "").strip() == pk:
            return str(meta.get("display_key") or "").strip()
    except ImportError:
        pass
    return ""


_BACKING_CACHE_KEYS = (
    "_last_backing_wav",
    "_last_backing_wav_b64",
    "_last_backing_wav_path",
    "_last_backing_signature",
    "_last_backing_timeline",
    "current_chord_timeline",
    "playback_start_time",
)
BACKING_PRESERVE_GENERATED_WAV = "_backing_preserve_generated_wav"


# A take installed for Play (fresh render or the WAV cache) waits for its player: the transport generation of that
# Play. Spent when a player mounts it; cleared by Stop and a source change. 2026-12-07 (browser, Return to Custom Song
# -> Play): a CACHED take was installed and the run reran; the mount run's "first run after the return" work dropped it
# (the old guard only knew in-memory bytes, and the take had been spilled to disk) and nothing ever made it again --
# the card said Stop and nothing sounded.
BACKING_TAKE_AWAITING_MOUNT = "_backing_take_awaiting_mount"
BACKING_TAKE_MOUNT_RETRIES = "_backing_take_mount_retries"


def _current_transport_generation(session: Any) -> int:
    try:
        from backing_transport_intent import transport_generation

        return int(transport_generation(session) or 0)
    except Exception:
        return 0


def arm_take_awaiting_mount(session: Any) -> None:
    """The take just installed belongs to the Play of this transport generation until a player mounts it."""
    try:
        session[BACKING_TAKE_AWAITING_MOUNT] = _current_transport_generation(session)
    except Exception:
        pass


def take_awaiting_mount(session: Any) -> bool:
    """A Play's take is installed (or must be) and no player has mounted it yet -- for THIS playback session only."""
    try:
        mark = session.get(BACKING_TAKE_AWAITING_MOUNT)
        return mark is not None and int(mark) == _current_transport_generation(session)
    except Exception:
        return False


def clear_take_awaiting_mount(session: Any) -> None:
    try:
        session.pop(BACKING_TAKE_AWAITING_MOUNT, None)
        session.pop(BACKING_TAKE_MOUNT_RETRIES, None)
    except Exception:
        pass


def _installed_backing_audio(session: Any) -> bool:
    """The installed take's audio exists: bytes in the session, or the file they were spilled to."""
    if session.get("_last_backing_wav"):
        return True
    path = str(session.get("_last_backing_wav_path") or "").strip()
    if not path:
        return False
    try:
        from pathlib import Path

        return Path(path).is_file()
    except Exception:
        return False


def generated_backing_audio_inflight(session: Any) -> bool:
    """True when Play just generated (or took from the cache) a WAV that the next rerun must keep.

    Phantom identity/sync-id resets and canonical widget reseeds must not drop
    that audio before the player mounts. A later user Stop or Practice Key
    edit clears the preserve flag and may invalidate normally. The audio counts whether it is held as bytes or was
    spilled to disk, and a Play waiting for its player (:func:`take_awaiting_mount`) counts as well as the one-shot
    request (prepare_backing_transport_for_session spends that before the mount).
    """
    if session is None:
        return False
    try:
        if not _installed_backing_audio(session):
            return False
        if session.get("_backing_transport_user_stopped"):
            return False
        return bool(
            session.get("_backing_play_request")
            or session.get(BACKING_PRESERVE_GENERATED_WAV)
            or take_awaiting_mount(session)
        )
    except Exception:
        return False


def _backing_wav_cache_dir() -> "Path":
    import os
    from pathlib import Path

    root = Path(os.environ.get("MUSIC_APP_DATA_DIR") or Path(__file__).resolve().parents[1])
    cache = root / "_backing_wav_cache"
    cache.mkdir(parents=True, exist_ok=True)
    return cache


def backing_wav_spill_path(signature: Any) -> "Path":
    """Disk spill file of the backing WAV rendered for ``signature`` (one per signature)."""
    import hashlib

    digest = hashlib.sha1(repr(signature).encode("utf-8", errors="replace")).hexdigest()[:20]
    return _backing_wav_cache_dir() / f"{digest}.wav"


# -- size limit of the spill folder (2026-12-17) -----------------------------------------------------------------
# Every rendered take leaves one file here and nothing removed them. Only rendered takes are ever removed: the folder
# and the exact file-name pattern are both checked, so recordings, songs, projects and saved state are out of reach.
BACKING_SPILL_MAX_MB = 1024
BACKING_SPILL_GRACE_SEC = 15 * 60
BACKING_SPILL_PER_SESSION = 6
BACKING_SPILL_CHECK_SEC = 20.0
_SPILL_NAME = re.compile(r"^[0-9a-f]{20}\.wav$")
_spill_lock = threading.RLock()
_spill_used: dict[str, float] = {}
_spill_owned: dict[str, list[str]] = {}
_spill_checked = [0.0]


def note_backing_spill_used(path: Any, owner: str = "") -> None:
    """A take's file was just written, read or handed to a player; ``owner`` is the session it belongs to."""
    name = os.path.basename(str(path or ""))
    if not _SPILL_NAME.match(name):
        return
    with _spill_lock:
        _spill_used[name] = time.time()
        if owner:
            mine = [n for n in _spill_owned.get(owner, []) if n != name]
            _spill_owned[owner] = (mine + [name])[-BACKING_SPILL_PER_SESSION:]


def _live_spill_names() -> set[str]:
    from backing_static_audio import _session_active

    for owner in [o for o in _spill_owned if not _session_active(o)]:
        _spill_owned.pop(owner, None)
    return {name for names in _spill_owned.values() for name in names}


def prune_backing_spills(*, force: bool = False, now: float | None = None) -> int:
    """Bring the folder under its limit, oldest takes first. Returns the bytes freed; never raises.

    Never removed: a take of a session that is still open, and any take written or read in the last 15 minutes (a
    render, a prefetch or a player may be about to use it). Those may keep the folder above the limit for a while.
    """
    stamp = time.time() if now is None else float(now)
    with _spill_lock:
        if not force and stamp - _spill_checked[0] < BACKING_SPILL_CHECK_SEC:
            return 0
        _spill_checked[0] = stamp
        freed = 0
        try:
            limit = int(float(os.environ.get("BACKING_WAV_SPILL_MAX_MB") or BACKING_SPILL_MAX_MB) * 1024 * 1024)
            files = []
            for entry in os.scandir(_backing_wav_cache_dir()):
                if _SPILL_NAME.match(entry.name) and entry.is_file(follow_symlinks=False):
                    st = entry.stat(follow_symlinks=False)
                    files.append((max(st.st_mtime, _spill_used.get(entry.name, 0.0)), entry.name, entry.path, st.st_size))
            total = sum(f[3] for f in files)
            if total <= limit:
                return 0
            live = _live_spill_names()
            for used, name, path, size in sorted(files):
                if total <= limit:
                    break
                if name in live or stamp - used < BACKING_SPILL_GRACE_SEC:
                    continue
                try:
                    os.unlink(path)
                except OSError:
                    continue
                _spill_used.pop(name, None)
                total -= size
                freed += size
        except Exception:
            pass
        return freed


def write_backing_wav_file(path: Any, payload: bytes) -> None:
    """Write ``payload`` to ``path`` through a temporary file and an atomic rename.

    A published page-player file can be a hard link of the spill (backing_static_audio): an
    in-place rewrite would change the bytes a browser is streaming. The rename gives the spill
    a new file and leaves a linked copy as it was. Falls back to a direct write when the rename
    is refused (Windows, destination open elsewhere).
    """
    import os
    import secrets
    from pathlib import Path

    path = Path(path)
    tmp = path.with_name(f".{path.name}.{secrets.token_hex(4)}.tmp")
    try:
        tmp.write_bytes(payload)
        os.replace(tmp, path)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass
        path.write_bytes(payload)
    note_backing_spill_used(path)
    prune_backing_spills()


def spill_backing_wav_to_disk(
    session: Any, wav: bytes, signature: Any, *, update_session: bool = True
) -> str:
    """Persist WAV on disk and drop raw bytes from session (large tracks stall reruns).

    ``update_session=False`` is for key-cycle PREFETCH of a neighbor key: it only writes
    the file. ``_last_backing_wav_path`` names the AUDIBLE/Play WAV, and the Backing
    page treats any change of it as a new explicit Play to adopt — a neighbor's path
    there replaced the sounding key's current WAV and swallowed the next handoff.

    An empty payload never overwrites a non-empty spill of the same signature (the WAV for a
    signature is always the same audio): a cache read that lost a race with an eviction used to
    hand ``b""`` here and truncate the take a player was streaming.
    """
    session = _session_from_st_like(session)
    path = backing_wav_spill_path(signature)
    note_backing_spill_used(path)  # before the checks below: a take about to be reused is never pruned
    payload = wav or b""
    if not payload and path.is_file() and path.stat().st_size > 0:
        if update_session:
            session["_last_backing_wav_path"] = str(path)
            session.pop("_last_backing_wav", None)
        return str(path)
    if path.is_file() and path.stat().st_size == len(payload):
        if update_session:
            session["_last_backing_wav_path"] = str(path)
            session.pop("_last_backing_wav", None)
        return str(path)
    write_backing_wav_file(path, payload)
    if update_session:
        session["_last_backing_wav_path"] = str(path)
        # Keep session lean: raw WAV can be 50–80MB and blocks the post-Play rerun
        # before st.audio can mount.
        session.pop("_last_backing_wav", None)
    return str(path)


def load_backing_wav_bytes(session: Any) -> bytes | None:
    """Load backing WAV from session bytes, disk spill, or base64."""
    import base64
    from pathlib import Path

    session = _session_from_st_like(session)
    raw = session.get("_last_backing_wav")
    if isinstance(raw, (bytes, bytearray)) and raw:
        return bytes(raw)
    path = str(session.get("_last_backing_wav_path") or "").strip()
    if path:
        try:
            p = Path(path)
            if p.is_file():
                return p.read_bytes()
        except OSError:
            pass
    b64 = session.get("_last_backing_wav_b64")
    if isinstance(b64, str) and b64:
        try:
            return base64.b64decode(b64)
        except Exception:
            return None
    return None


def backing_wav_is_present(session: Any) -> bool:
    """True when a playable backing WAV is available (memory, disk, or b64)."""
    from pathlib import Path

    session = _session_from_st_like(session)
    if session.get("_last_backing_wav"):
        return True
    path = str(session.get("_last_backing_wav_path") or "").strip()
    if path:
        try:
            if Path(path).is_file():
                return True
        except OSError:
            pass
    return bool(session.get("_last_backing_wav_b64"))


def _is_session_mapping(obj: Any) -> bool:
    return obj is not None and hasattr(obj, "__getitem__") and hasattr(obj, "__setitem__")


def _session_from_st_like(session_or_st: Any) -> Any:
    """Accept a session dict, mapping-like session_state, or Streamlit module/context."""
    if isinstance(session_or_st, dict):
        return session_or_st
    if _is_session_mapping(session_or_st) and not hasattr(session_or_st, "session_state"):
        return session_or_st
    ss = getattr(session_or_st, "session_state", None)
    if _is_session_mapping(ss):
        return ss
    raise TypeError(
        f"Expected session dict or st-like object, got {type(session_or_st)!r}"
    )


def invalidate_backing_cache(session_or_st: Any) -> None:
    session = _session_from_st_like(session_or_st)
    if generated_backing_audio_inflight(session):
        return
    for key in _BACKING_CACHE_KEYS:
        session.pop(key, None)
    try:
        from studio_cache import invalidate_session_cache

        invalidate_session_cache(session, "backing_wav_b64")
        invalidate_session_cache(session, "chart_bundle")
        invalidate_session_cache(session, "backing_chart_html")
    except Exception:
        pass



def _karaoke_spares_sung_take(session: Any) -> bool:
    """A Karaoke set's Backing take belongs to Now Singing: Now Editing key changes leave it alone."""
    try:
        import karaoke_mode as km

        return km.now_editing_change_spares_sung_take(session)
    except Exception:
        return False


def _request_normal_key_rebuild_if_playing(session: Any) -> None:
    """Continue an authorized normal Backing performance in its newly saved key."""
    from backing_transport_intent import playback_allowed
    import karaoke_mode as km

    if (str(session.get("studio_page") or "") == "backing"
            and playback_allowed(session) and not km.is_karaoke_session_active(session)):
        session["_backing_play_request"] = True
        session["_backing_autoplay"] = True

def clear_backing_needs_regen(session_or_st: Any) -> None:
    _session_from_st_like(session_or_st)[BACKING_NEEDS_REGEN] = False


def sync_display_key_owner_identity(session: dict[str, Any]) -> None:
    """Attach display-key override ownership to the current active song identity."""
    try:
        from songs.music_source import ACTIVE_SONG_IDENTITY_KEY, resolve_active_song_identity

        owner = resolve_active_song_identity(session)
        if owner:
            session[DISPLAY_KEY_OWNER_IDENTITY_KEY] = owner
            session[ACTIVE_SONG_IDENTITY_KEY] = owner
    except Exception:
        pass


def normalize_sidebar_display_key(session: dict[str, Any], raw: str) -> str:
    """Normalize widget spelling; preserve explicit mode on Mission/SBI Backing.

    Catalog/ordinary paths still coerce to the song's original mode (Cm → C when
    the song is major). Mission / Song-Based Backing offer both-mode Practice Key
    lists — coercing Cm back to C major would silently reject minor selections.
    """
    text = str(raw or "C").strip() or "C"
    try:
        from music_theory import ascii_accidental_spelling, key_center_token, split_key_center

        text = ascii_accidental_spelling(text).strip() or "C"
    except ImportError:
        text = (
            str(text)
            .replace("♭", "b")
            .replace("♯", "#")
            .replace("♮", "")
            .strip()
            or "C"
        )
    try:
        from songs.practice_key_state import creative_jam_owns_practice_settings

        if creative_jam_owns_practice_settings(session):
            try:
                from music_theory import key_center_token, split_key_center

                tonic, mode = split_key_center(text)
                if mode in {"major", "minor"}:
                    return key_center_token(tonic, mode)
            except ImportError:
                pass
            return text
    except ImportError:
        pass
    # Creative SBI Custom: coerce with LAST_CUSTOM/Custom home mode, never Shape.
    # Catalog selected_song (Shape Bm) would turn a major C click into Cm.
    try:
        from source_session_state import (
            coerce_token_to_custom_home_mode,
            custom_sbi_owns_sidebar_practice_key,
        )

        if custom_sbi_owns_sidebar_practice_key(session):
            return coerce_token_to_custom_home_mode(session, text)
    except ImportError:
        pass
    # Creative Missions: keep the mode the user picked (C#m, D#m, Em, E).
    try:
        page = str(session.get("studio_page") or "").strip().lower()
        tab = str(
            session.get("improv_intelligence_tab")
            or session.get("creative_improv_intelligence_tab")
            or ""
        ).strip()
        if page == "creative" and tab == "Missions":
            try:
                from music_theory import key_center_token, split_key_center

                tonic, mode = split_key_center(text)
                if mode in {"major", "minor"}:
                    return key_center_token(tonic, mode)
            except Exception:
                pass
            return text
    except Exception:
        pass
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
        src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
        if src in {"mission", "song_improv"}:
            try:
                from music_theory import key_center_token, split_key_center

                tonic, mode = split_key_center(text)
                if mode in {"major", "minor"}:
                    return key_center_token(tonic, mode)
            except Exception:
                pass
            return text
    except ImportError:
        pass
    selected = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
    original = str(selected.get("key") or session.get("original_key") or "C").strip() or "C"
    return coerce_key_to_mode(text, key_mode(original))


def commit_explicit_sidebar_display_key_transaction(
    st: Any,
    *,
    caller: str = "mark_display_key_changed",
    transaction_id: str = "",
) -> bool:
    """Canonical + cloud save for an explicit sidebar Display key selection."""
    session = st.session_state
    tx_id = str(transaction_id or "").strip()
    if not tx_id:
        try:
            from display_key_sidebar_persistence_trace import active_sidebar_display_key_transaction_id

            tx_id = active_sidebar_display_key_transaction_id(session)
        except ImportError:
            tx_id = ""
    try:
        from display_key_sidebar_persistence_trace import record_display_key_sidebar_stage

        record_display_key_sidebar_stage(
            session,
            "canonical_commit_start",
            caller=caller,
            transaction_id=tx_id or None,
            reason="display_key_change",
        )
    except ImportError:
        pass
    try:
        from active_song_state import flush_global_control_edits, mark_active_song_local_edit

        mark_active_song_local_edit(session)
        flush_global_control_edits(session, reason="display_key_change")
    except ImportError:
        pass
    try:
        from display_key_sidebar_persistence_trace import record_display_key_sidebar_stage

        record_display_key_sidebar_stage(
            session,
            "canonical_commit_end",
            caller=caller,
            transaction_id=tx_id or None,
            reason="display_key_change",
        )
    except ImportError:
        pass
    try:
        from display_key_sidebar_persistence_trace import (
            arm_explicit_sidebar_display_key_save,
            record_display_key_sidebar_stage,
        )

        arm_explicit_sidebar_display_key_save(
            session,
            transaction_id=tx_id,
            selected_display_key=str(session.get("display_key") or ""),
        )
        record_display_key_sidebar_stage(
            session,
            "cloud_save_start",
            caller=caller,
            transaction_id=tx_id or None,
            reason="display_key_change",
            cloud_save_requested=True,
        )
    except ImportError:
        pass
    ok = False
    save_error = ""
    try:
        from display_key_sidebar_save_pipeline import (
            record_display_key_save_pipeline_step,
            run_explicit_display_key_cloud_save,
        )

        record_display_key_save_pipeline_step(
            session,
            function="commit_explicit_sidebar_display_key_transaction",
            phase="enter",
            transaction_id=tx_id,
            save_reason="display_key_change",
            caller=caller,
            next_called="run_explicit_display_key_cloud_save",
        )
        ok = run_explicit_display_key_cloud_save(st, transaction_id=tx_id, caller=caller or "commit_explicit_sidebar")
        record_display_key_save_pipeline_step(
            session,
            function="commit_explicit_sidebar_display_key_transaction",
            phase="exit",
            transaction_id=tx_id,
            save_reason="display_key_change",
            return_value=ok,
            return_type=type(ok).__name__,
        )
    except ImportError:
        try:
            from music_persistent_state import force_save_music_state
            from display_key_sidebar_cloud_confirmation import finalize_display_key_sidebar_save_outcome

            raw = force_save_music_state(st, reason="display_key_change")
            ok = finalize_display_key_sidebar_save_outcome(
                st,
                transaction_id=tx_id,
                caller=caller,
                force_save_return=raw,
            )
        except Exception as exc:
            ok = False
            save_error = str(exc)
    except Exception as exc:
        ok = False
        save_error = str(exc)
    session[LAST_DISPLAY_KEY_SAVE_OK_KEY] = ok
    block_reason = ""
    try:
        from display_key_sidebar_persistence_trace import (
            record_display_key_sidebar_stage,
            sync_sidebar_trace_from_workspace_save,
        )

        sync_sidebar_trace_from_workspace_save(session)
        block_reason = str(
            session.get("_music_force_save_blocked_reason")
            or session.get("_music_last_cloud_write_error")
            or save_error
            or ""
        )
        record_display_key_sidebar_stage(
            session,
            "cloud_save_end",
            caller=caller,
            transaction_id=tx_id or None,
            reason="display_key_change",
            cloud_save_requested=True,
            cloud_save_ok=ok,
            block_reason=block_reason or None,
        )
    except ImportError:
        pass
    if ok:
        try:
            from active_song_state import clear_active_song_local_edit

            clear_active_song_local_edit(session)
        except ImportError:
            pass
    return ok


def mark_display_key_changed(st: Any) -> None:
    """Sidebar widget callback — invalidate derived audio/analysis."""
    caller = "mark_display_key_changed"
    try:
        from music_active_context import mark_intent as _ctx_intent

        _ctx_intent(st.session_state, "key")
    except Exception:
        pass
    tx_id = ""
    try:
        from display_key_sidebar_persistence_trace import (
            begin_display_key_sidebar_transaction,
            record_display_key_sidebar_stage,
        )

        tx_id = begin_display_key_sidebar_transaction(st.session_state, caller=caller)
        record_display_key_sidebar_stage(st.session_state, "callback_enter", caller=caller, transaction_id=tx_id or None)
    except ImportError:
        pass
    widget_before = str(st.session_state.get("display_key") or "").strip()
    raw_widget = widget_before
    mission_owns = False
    jam_owns = False
    try:
        from creative_key_sync import (
            MISSION_BACKING_PRACTICE_KEY_WIDGET,
            jam_owns_left_panel_key,
            mission_backing_owns_left_panel_key,
            mission_owns_left_panel_key,
        )

        mission_owns = bool(
            mission_backing_owns_left_panel_key(st.session_state)
            or mission_owns_left_panel_key(st.session_state)
        )
        jam_owns = bool(jam_owns_left_panel_key(st.session_state))
        if mission_owns:
            mission_tok = str(
                st.session_state.get(MISSION_BACKING_PRACTICE_KEY_WIDGET) or ""
            ).strip()
            if mission_tok:
                widget_before = mission_tok
                raw_widget = mission_tok
    except ImportError:
        mission_owns = False
        jam_owns = False
    try:
        st.session_state["_pk_trace_mark_ran"] = True
        from creative_key_sync import _emit_pk_commit_path_trace, _note_first_csharp_restore

        _emit_pk_commit_path_trace(
            st.session_state,
            "mark_display_key_changed_enter",
            callback_token=str(widget_before or ""),
            stale_display_key=str(st.session_state.get("display_key") or ""),
        )
        commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
        if commit in {"D#m", "Ebm", "Em"} and str(widget_before or "") in {"C#m", "C# minor"}:
            _note_first_csharp_restore(st.session_state, "mark_display_key_changed")
    except Exception:
        pass
    leftover_motif = False
    try:
        from practice_focus_creative import leftover_custom_must_not_own_creative

        leftover_motif = bool(leftover_custom_must_not_own_creative(st.session_state))
    except ImportError:
        leftover_motif = False
    try:
        if not mission_owns and not jam_owns and not leftover_motif:
            apply_display_key_owner_transition_if_needed(st.session_state, st_like=st)
            stale_widget = widget_value_is_stale_owner_transition(st.session_state, raw_widget)
            rebound = canonical_token_for_owner_transition(st.session_state)
            if stale_widget and rebound:
                seed_display_key_for_owner_transition(st.session_state, rebound, st_like=st)
                try:
                    from h3_live_key_trace import emit as _emit_h4

                    _emit_h4(
                        st.session_state,
                        "callback_reject_stale_owner_widget",
                        widget_value=raw_widget,
                        canonical=rebound,
                    )
                except Exception:
                    pass
                return
    except Exception:
        pass
    try:
        from h3_live_key_trace import emit

        emit(st.session_state, "callback_enter", widget_value=raw_widget)
    except Exception:
        pass
    try:
        from display_key_sidebar_persistence_trace import record_display_key_sidebar_stage

        record_display_key_sidebar_stage(
            st.session_state,
            "widget_value_read",
            caller=caller,
            transaction_id=tx_id or None,
            widget_value=raw_widget or None,
        )
    except ImportError:
        pass
    dk = normalize_sidebar_display_key(st.session_state, raw_widget)
    if dk:
        st.session_state["display_key"] = dk
    jam_owns_display = False
    try:
        from creative_key_sync import generated_backing_owns_left_panel_key
        from songs.practice_key_state import creative_jam_owns_practice_settings as _jam_pk

        jam_owns_display = bool(
            generated_backing_owns_left_panel_key(st.session_state)
            or jam_owns
            or _jam_pk(st.session_state)
        )
    except ImportError:
        try:
            from songs.practice_key_state import creative_jam_owns_practice_settings as _jam_pk

            jam_owns_display = bool(_jam_pk(st.session_state))
        except ImportError:
            jam_owns_display = False
    sealed_non_jam_backing = False
    try:
        page_now = str(st.session_state.get("studio_page") or "").strip().lower()
        if page_now == "backing":
            from backing_owner_envelope import OWNER_ENTRY_JAM, live_backing_owner

            env_owner = str(live_backing_owner(st.session_state) or "").strip()
            if env_owner and env_owner != OWNER_ENTRY_JAM:
                sealed_non_jam_backing = True
            else:
                try:
                    from creative_key_sync import live_backing_source

                    src_now = str(live_backing_source(st.session_state) or "").strip()
                except ImportError:
                    src_now = ""
                if src_now and src_now != "entry_jam":
                    sealed_non_jam_backing = True
    except ImportError:
        sealed_non_jam_backing = False
    if mission_owns or sealed_non_jam_backing:
        # In-place Backing PK mutation: leftover improv_entry_mode / jam blob
        # must not re-resolve owner. creative_jam_owns_practice_settings is
        # also True for Mission source (catalog-map isolation) and must not
        # be treated as Jam write ownership.
        jam_owns_display = False
        jam_owns = False
    try:
        from sbi_active_catalog_practice_key import sbi_active_catalog_owns_practice_key

        # SBI Active Catalog outranks a leftover Jam blob/flag on the same Creative
        # visit — otherwise Practice Key C seals into Jam and Focus flips to Ballad.
        if sbi_active_catalog_owns_practice_key(st.session_state):
            jam_owns_display = False
            jam_owns = False
    except ImportError:
        pass
    if not jam_owns_display:
        sync_display_key_owner_identity(st.session_state)
    try:
        from practice_setup_globals import record_global_control_change

        record_global_control_change(
            st.session_state,
            "display_key",
            "sidebar_on_change",
        )
    except Exception:
        pass
    if dk:
        try:
            from practice_key_mode import is_fixed_practice_key_mode
            from songs.practice_key_state import (
                creative_jam_owns_practice_settings,
                resolve_practice_source_pick,
                set_practice_concert_key,
                should_write_song_source_settings,
            )

            if not is_fixed_practice_key_mode(st.session_state):
                jam_owns = jam_owns_display
                if mission_owns or sealed_non_jam_backing:
                    jam_owns = False
                elif not jam_owns:
                    try:
                        from creative_key_sync import generated_backing_owns_left_panel_key

                        jam_owns = bool(
                            generated_backing_owns_left_panel_key(st.session_state)
                            or creative_jam_owns_practice_settings(st.session_state)
                        )
                    except ImportError:
                        jam_owns = bool(creative_jam_owns_practice_settings(st.session_state))
                if jam_owns:
                    try:
                        from songs.practice_key_state import (
                            CREATIVE_JAM_SESSION_PICK,
                            CREATIVE_STYLE_JAM_PICK,
                            resolve_settings_pick_for_write,
                        )

                        jam_pick = ""
                        try:
                            from creative_key_sync import generated_backing_owns_left_panel_key

                            if generated_backing_owns_left_panel_key(st.session_state):
                                from backing_context import get_backing_context

                                ctx_j = get_backing_context(st.session_state)
                                entry = str(
                                    getattr(ctx_j, "entry_mode", "")
                                    or st.session_state.get("improv_entry_mode")
                                    or ""
                                ).strip()
                                jam_pick = (
                                    CREATIVE_STYLE_JAM_PICK
                                    if "Style Jam" in entry
                                    else CREATIVE_JAM_SESSION_PICK
                                )
                        except Exception:
                            jam_pick = ""
                        if not jam_pick:
                            jam_pick = str(resolve_settings_pick_for_write(st.session_state) or "").strip()
                        if jam_pick.startswith("creative::"):
                            seal_dk = str(dk or "").strip()
                            try:
                                pending = str(
                                    st.session_state.get("_pending_improv_jam_key")
                                    or st.session_state.get("_pending_improv_style_key")
                                    or ""
                                ).strip()
                                commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
                                custom_tok = ""
                                try:
                                    from songs.practice_key_state import get_practice_concert_key

                                    for pk in list(
                                        (st.session_state.get("practice_key_by_source") or {}).keys()
                                    ):
                                        if str(pk).startswith("custom::"):
                                            custom_tok = str(
                                                get_practice_concert_key(st.session_state, str(pk)) or ""
                                            ).strip()
                                            if custom_tok:
                                                break
                                except Exception:
                                    custom_tok = ""
                                # Custom Trial D bleed into display_key must not seal over jam Db.
                                for prefer in (pending, commit):
                                    if (
                                        prefer
                                        and prefer != seal_dk
                                        and custom_tok
                                        and seal_dk == custom_tok
                                        and prefer not in {"", "C", "C major"}
                                    ):
                                        seal_dk = prefer
                                        break
                            except Exception:
                                seal_dk = str(dk or "").strip()
                            set_practice_concert_key(
                                st.session_state,
                                seal_dk,
                                pick_key=jam_pick,
                                allow_restore_original=True,
                            )
                    except ImportError:
                        pass
                    try:
                        from creative_key_sync import apply_specialized_jam_practice_key

                        seal_apply = str(dk or "").strip()
                        try:
                            pending = str(
                                st.session_state.get("_pending_improv_jam_key")
                                or st.session_state.get("_pending_improv_style_key")
                                or ""
                            ).strip()
                            commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
                            custom_tok = ""
                            try:
                                from songs.practice_key_state import get_practice_concert_key

                                for pk in list(
                                    (st.session_state.get("practice_key_by_source") or {}).keys()
                                ):
                                    if str(pk).startswith("custom::"):
                                        custom_tok = str(
                                            get_practice_concert_key(st.session_state, str(pk)) or ""
                                        ).strip()
                                        if custom_tok:
                                            break
                            except Exception:
                                custom_tok = ""
                            for prefer in (pending, commit):
                                if (
                                    prefer
                                    and prefer != seal_apply
                                    and custom_tok
                                    and seal_apply == custom_tok
                                    and prefer not in {"", "C", "C major"}
                                ):
                                    seal_apply = prefer
                                    break
                        except Exception:
                            pass
                        apply_specialized_jam_practice_key(st.session_state, seal_apply)
                        try:
                            from h3_live_key_trace import emit

                            emit(st.session_state, "callback_after_jam_mutation", widget_value=seal_apply)
                        except Exception:
                            pass
                    except ImportError:
                        pass
                elif mission_owns:
                    try:
                        from creative_key_sync import apply_specialized_mission_practice_key

                        apply_specialized_mission_practice_key(st.session_state, dk)
                    except ImportError:
                        pass
                    pick = resolve_practice_source_pick(st.session_state)
                    st.session_state["_pk_explicit_restore_original"] = True
                    try:
                        import time as _time

                        st.session_state["_pk_user_commit_token"] = dk
                        st.session_state["_pk_user_commit_pick"] = pick
                        st.session_state["_pk_user_commit_at"] = _time.time()
                    except Exception:
                        pass
                    set_practice_concert_key(
                        st.session_state,
                        dk,
                        pick_key=pick,
                        allow_restore_original=True,
                        commit_catalog_practice_key=True,
                    )
                else:
                    pick = resolve_practice_source_pick(st.session_state)
                    from songs.practice_key_state import mark_practice_key_user_override

                    # A real sidebar/card choice belongs to this source across visits.
                    mark_practice_key_user_override(st.session_state, pick)
                    # This callback only runs on genuine sidebar widget interaction.
                    # Arm home-restore oneshot so selecting Original can replace sticky;
                    # remount/hydrate paths never enter mark_display_key_changed.
                    st.session_state["_pk_explicit_restore_original"] = True
                    set_practice_concert_key(
                        st.session_state,
                        dk,
                        pick_key=pick,
                        allow_restore_original=True,
                        commit_catalog_practice_key=True,
                    )
                    try:
                        import time as _time

                        st.session_state["_pk_user_commit_token"] = dk
                        st.session_state["_pk_user_commit_pick"] = pick
                        st.session_state["_pk_user_commit_at"] = _time.time()
                    except Exception:
                        pass
                    try:
                        from sbi_active_catalog_practice_key import note_sbi_active_user_practice_key_edit

                        note_sbi_active_user_practice_key_edit(
                            st.session_state, dk, pick=str(pick or "")
                        )
                    except ImportError:
                        pass
                    # Keep sealed Catalog BackingContext Practice fields live with
                    # the sidebar commit (blue card must not stay on Original Bm).
                    try:
                        from backing_context import get_backing_context, set_backing_context

                        ctx = get_backing_context(st.session_state)
                        if (
                            ctx is not None
                            and str(getattr(ctx, "source", "") or "") == "regular_song"
                            and pick
                            and not str(pick).startswith(("custom::", "composition::", "creative::"))
                        ):
                            bound = str(
                                getattr(ctx, "bound_pick_key", "")
                                or getattr(ctx, "active_song_id", "")
                                or ""
                            ).strip()
                            if not bound or bound == pick:
                                ctx.concert_key = dk
                                ctx.display_key = dk
                                set_backing_context(st.session_state, ctx)
                    except Exception:
                        pass
                    if should_write_song_source_settings(st.session_state, pick):
                        try:
                            from source_session_state import sync_catalog_session

                            sync_catalog_session(st.session_state)
                        except ImportError:
                            pass
                    # Heal song-practice blob immediately so the next pre-widget hydrate
                    # cannot push a stale catalog original (Bm) over this live Dm.
                    try:
                        from music_workflow_song_practice import ensure_song_practice_blob_for_active_song

                        sel = st.session_state.get("selected_song")
                        orig = ""
                        if isinstance(sel, dict):
                            orig = str(sel.get("key") or "").strip()
                        ensure_song_practice_blob_for_active_song(
                            st.session_state,
                            practice_key=dk,
                            original_key=orig,
                        )
                    except ImportError:
                        pass
                try:
                    from sbi_active_catalog_practice_key import (
                        note_sbi_active_user_practice_key_edit,
                        sbi_active_catalog_owns_practice_key,
                    )

                    if sbi_active_catalog_owns_practice_key(st.session_state):
                        sbi_pick = str(resolve_practice_source_pick(st.session_state) or "").strip()
                        note_sbi_active_user_practice_key_edit(
                            st.session_state, dk, pick=sbi_pick
                        )
                except ImportError:
                    pass
            if creative_jam_owns_practice_settings(st.session_state):
                try:
                    from creative_session_state import sync_creative_session_from_session

                    sync_creative_session_from_session(st.session_state)
                except ImportError:
                    pass
        except ImportError:
            pass
    if dk:
        try:
            clear_display_key_owner_transition(st.session_state)
        except Exception:
            pass
        try:
            record_display_key_write(st.session_state, dk, source="sidebar_on_change")
            trace_display_key_surface(
                st.session_state,
                "sidebar",
                dk,
                source="sidebar_on_change",
            )
        except Exception:
            pass
    try:
        from instrument_transposition import preserve_written_key_on_display_key_change

        preserve_written_key_on_display_key_change(st.session_state)
    except Exception:
        pass
    invalidate_backing_cache(st)
    st.session_state[BACKING_NEEDS_REGEN] = True
    jam_owns_global = jam_owns_display
    if not jam_owns_global:
        try:
            from creative_key_sync import generated_backing_owns_left_panel_key
            from songs.practice_key_state import creative_jam_owns_practice_settings as _jam_owns_pk

            jam_owns_global = bool(
                generated_backing_owns_left_panel_key(st.session_state)
                or _jam_owns_pk(st.session_state)
            )
        except ImportError:
            jam_owns_global = False
    if not jam_owns_global and not mission_owns:
        try:
            from backing_context import sync_regular_song_backing_context_keys

            sync_regular_song_backing_context_keys(st.session_state)
        except ImportError:
            pass
        from custom_progression_lab import on_global_display_key_change

        dk = st.session_state.get("display_key")
        if dk:
            on_global_display_key_change(st.session_state, dk)
    try:
        from music_activity import log_display_key_changed

        log_display_key_changed(
            st,
            display_key=str(dk or ""),
            previous_key=str(st.session_state.get(LAST_DISPLAY_KEY) or ""),
        )
    except Exception:
        pass
    try:
        from songs.state import persist_music_local_state

        persist_music_local_state(st)
    except Exception:
        pass
    save_ok = False
    try:
        save_ok = commit_explicit_sidebar_display_key_transaction(st, caller=caller, transaction_id=tx_id)
    except Exception:
        st.session_state[LAST_DISPLAY_KEY_SAVE_OK_KEY] = False
        save_ok = False
    try:
        from display_key_sidebar_persistence_trace import (
            audit_display_key_user_change_committed,
            record_display_key_sidebar_event,
            sync_sidebar_trace_from_workspace_save,
        )

        sync_sidebar_trace_from_workspace_save(st.session_state)
        record_display_key_sidebar_event(
            st.session_state,
            "mark_display_key_changed",
            widget_before=widget_before,
            widget_after=str(st.session_state.get("display_key") or "").strip() or None,
            callback_invoked=True,
            save_reason="display_key_change",
            transaction_id=tx_id or None,
            cloud_save_requested=True,
            cloud_save_ok=save_ok,
        )
        audit_display_key_user_change_committed(
            st.session_state,
            callback_invoked=True,
            cloud_save_requested=True,
            cloud_save_ok=save_ok,
        )
    except ImportError:
        pass


def _apply_display_key_before_widget(st: Any, key: str, *, source: str = "sync_display_key") -> None:
    """Mutate display_key via widget-safe path when sidebar may already exist.

    Never invent a bare ``C`` from an empty target — that was the live A→C
    Composition Practice Key corruption (widget/display became C while sticky
    A was correctly refused on write). Prefer the current pick's sticky/home.
    """
    concert = str(key or "").strip()
    if not concert:
        try:
            from songs.practice_key_state import (
                get_practice_concert_key,
                resolve_practice_source_pick,
            )

            pk = str(resolve_practice_source_pick(st.session_state) or "").strip()
            sticky = str(get_practice_concert_key(st.session_state, pk) or "").strip() if pk else ""
            if sticky:
                concert = sticky
            elif pk.startswith(("composition::", "composition\x1f")):
                try:
                    from composition_songs_bridge import (
                        composition_home_key,
                        find_composition_document,
                    )

                    doc = find_composition_document(st.session_state, pk)
                    if isinstance(doc, dict):
                        concert = str(composition_home_key(doc) or "").strip()
                except Exception:
                    concert = ""
        except Exception:
            concert = ""
        if not concert:
            # Leave the live widget alone rather than projecting generic C.
            return
    try:
        from sbi_gc_lifecycle_trace import emit_sbi_gc

        emit_sbi_gc(
            getattr(st, "session_state", st),
            "_apply_display_key_before_widget",
            applied_dk=concert,
            apply_source=source,
        )
    except Exception:
        pass
    try:
        from h3_live_key_trace import emit_display_key_write

        emit_display_key_write(st.session_state, concert, source=source)
    except Exception:
        pass
    try:
        from practice_setup_globals import record_global_control_change

        record_global_control_change(st.session_state, "display_key", source)
    except Exception:
        pass
    try:
        from session_widget_safe import safe_assign_display_key

        safe_assign_display_key(st.session_state, concert, widget_safe=True, st_like=st)
    except ImportError:
        st.session_state["display_key"] = concert
        st.session_state[PENDING_DISPLAY_KEY] = concert
    record_display_key_write(st.session_state, concert, source=source)
    trace_display_key_surface(
        st.session_state,
        "sidebar",
        concert,
        source=source,
    )


def song_display_identity(
    title: str,
    artist: str,
    original_key: str,
    *,
    pick_key: str = "",
) -> tuple[str, str, str]:
    """Stable identity tuple for display-key reset when the active song changes."""
    pk = str(pick_key or "").strip()
    if pk:
        return (pk, str(artist or "").strip(), str(original_key or "").strip())
    return (str(title or "").strip(), str(artist or "").strip(), str(original_key or "").strip())


def _as_display_song_identity(value: Any) -> tuple[str, ...] | None:
    """Normalize identity for compare (JSON restore turns tuples into lists)."""
    if value is None:
        return None
    if isinstance(value, (tuple, list)):
        return tuple(str(x or "").strip() for x in value)
    return None


def _signature_tuple(value: Any) -> Any:
    if isinstance(value, (tuple, list)):
        return tuple(_signature_tuple(v) for v in value)
    return value


def backing_signatures_equal(left: Any, right: Any) -> bool:
    """True when backing signatures match (tuple/list JSON restore safe).

    JSON restore turns *every* tuple into a list, including nested ones (the
    selected-sections tuple), so the comparison normalizes recursively.
    """
    if left is None or right is None:
        return left is right
    if isinstance(left, (tuple, list)) and isinstance(right, (tuple, list)):
        return _signature_tuple(left) == _signature_tuple(right)
    return left == right


def apply_display_key_for_active_song(
    st: Any,
    original_key: str,
    song_identity: tuple,
    *,
    pending_key: str | None = None,
) -> list[str]:
    """Reset or sync practice display key before the display_key widget renders."""
    options = display_key_options(original_key)
    owner_transition_tok = ""
    try:
        apply_display_key_owner_transition_if_needed(st.session_state, st_like=st)
        owner_transition_tok = canonical_token_for_owner_transition(st.session_state)
    except Exception:
        owner_transition_tok = ""
    if owner_transition_tok:
        _apply_display_key_before_widget(st, owner_transition_tok, source="owner_transition")
        st.session_state[LAST_DISPLAY_KEY] = owner_transition_tok
    new_identity = _as_display_song_identity(song_identity)
    prev_identity = _as_display_song_identity(st.session_state.get(IDENTITY_KEY))
    # First stamp (prev None) is not a song change — do not wipe a just-generated WAV.
    # JSON/cloud restore may also rehydrate identity as a list; normalize before compare.
    if prev_identity is None and new_identity is not None:
        st.session_state[IDENTITY_KEY] = new_identity
        identity_changed = False
    else:
        identity_changed = bool(new_identity is not None and prev_identity != new_identity)

    if identity_changed:
        st.session_state[IDENTITY_KEY] = new_identity
        pending = st.session_state.pop(PENDING_DISPLAY_KEY, None)
        identity_pk = str(song_identity[0] or "").strip() if song_identity else ""
        if owner_transition_tok:
            target = owner_transition_tok
        elif pending_key is not None:
            target = pending_key
        else:
            canonical = canonical_display_key_for_pick(st.session_state, identity_pk)
            target = canonical or original_key
        # Composition sticky must win over a blank/generic remount target ONLY
        # for same-song remount (identity already this pick). Explicit song
        # switches clear sticky before this path; do not resurrect cleared keys.
        if identity_pk.startswith(("composition::", "composition\x1f")):
            try:
                from songs.practice_key_state import get_practice_concert_key

                sticky = str(get_practice_concert_key(st.session_state, identity_pk) or "").strip()
                if sticky:
                    target = sticky
                else:
                    target = str(original_key or target or "").strip()
            except ImportError:
                pass
        target = str(target or "").strip()
        if not target:
            try:
                from practice_key_mode import apply_fixed_mode_target

                target = apply_fixed_mode_target(st.session_state, original_key, original_key)
            except ImportError:
                target = str(original_key or "").strip()
        if not target:
            return options
        try:
            from practice_key_mode import apply_fixed_mode_target

            target = apply_fixed_mode_target(st.session_state, target, original_key)
        except ImportError:
            pass
        try:
            from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

            st.session_state.pop(DISPLAY_KEY_CHANGE_SOURCE_KEY, None)
            st.session_state.pop(DISPLAY_KEY_OWNER_IDENTITY_KEY, None)
        except ImportError:
            pass
        _apply_display_key_before_widget(st, target, source="active_song_change")
        st.session_state[LAST_DISPLAY_KEY] = target
        if not _karaoke_spares_sung_take(st.session_state):
            invalidate_backing_cache(st)
        st.session_state[BACKING_NEEDS_REGEN] = False
        try:
            from practice_key_mode import is_fixed_practice_key_mode

            if is_fixed_practice_key_mode(st.session_state):
                return [str(target)]
        except ImportError:
            pass
        if target not in options:
            options = [str(target)] + [opt for opt in options if opt != str(target)]
        return options

    identity_pk = str(song_identity[0] or "").strip() if song_identity else ""
    pending = st.session_state.pop(PENDING_DISPLAY_KEY, None)
    if pending is not None:
        saved = canonical_display_key_for_pick(st.session_state, identity_pk)
        pending_tok = str(pending or "").strip()
        # Stale remount pending (Dm) must not beat sticky SSOT (Bm) after a user commit.
        if owner_transition_tok:
            pending_tok = owner_transition_tok
        elif saved and pending_tok and saved != pending_tok:
            pending_tok = saved
        try:
            from generated_jam_key_context import (
                generated_jam_owns_practice_key,
                generated_jam_practice_key_tokens,
            )

            if (
                pending_tok in generated_jam_practice_key_tokens(st.session_state)
                and not generated_jam_owns_practice_key(st.session_state)
            ):
                pending_tok = saved or original_key
        except ImportError:
            pass
        try:
            from creative_key_sync import PENDING_IMPROV_JAM_KEY, jam_owns_left_panel_key

            jam_pending = str(st.session_state.get(PENDING_IMPROV_JAM_KEY) or "").strip()
            jam_commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
            jam_widget = str(st.session_state.get("improv_jam_key") or "").strip()
            protect = jam_pending or jam_commit or jam_widget
            page = str(st.session_state.get("studio_page") or "").strip().lower()
            entry = str(st.session_state.get("improv_entry_mode") or "").strip()
            jam_surface = page in {"creative", "backing"} and (
                jam_owns_left_panel_key(st.session_state)
                or entry == "Jam Session Generator"
                or bool(jam_pending)
            )
            if jam_surface and protect:
                pending_tok = protect
        except Exception:
            pass
        _apply_display_key_before_widget(st, pending_tok, source="pending_display_key")
    else:
        saved = canonical_display_key_for_pick(st.session_state, identity_pk)
        live_now = str(st.session_state.get("display_key") or "").strip()
        user_commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
        user_pick = str(st.session_state.get("_pk_user_commit_pick") or "").strip()
        if user_commit and (not user_pick or not identity_pk or user_pick == identity_pk):
            if user_commit != live_now:
                _apply_display_key_before_widget(
                    st, user_commit, source="pk_user_commit"
                )
                st.session_state[LAST_DISPLAY_KEY] = user_commit
                live_now = user_commit
            saved = user_commit
        specialized_backing = False
        try:
            from backing_context import get_backing_context
            from songs.practice_key_state import creative_jam_owns_practice_settings

            ctx = get_backing_context(st.session_state)
            src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
            page_now = str(st.session_state.get("studio_page") or "").strip().lower()
            leftover_mission_on_catalog = src == "mission" and page_now in {
                "picker",
                "practice",
                "songs",
            }
            specialized_backing = (
                src in {"entry_jam", "mission", "song_improv"}
                or bool(creative_jam_owns_practice_settings(st.session_state))
            ) and not leftover_mission_on_catalog
        except Exception:
            specialized_backing = False
        # Sticky SSOT: if practice_key_by_source and the widget disagree, heal the
        # widget to sticky (Bm restore must not leave a stale Dm live value).
        # Specialized Backing must not inherit Catalog sticky (CASE G: Say/G ↛ Jam/C).
        if owner_transition_tok:
            target_saved = owner_transition_tok
            _apply_display_key_before_widget(st, target_saved, source="owner_transition")
            st.session_state[LAST_DISPLAY_KEY] = target_saved
        elif specialized_backing:
            try:
                from creative_key_sync import PENDING_IMPROV_JAM_KEY

                jam_pending = str(
                    st.session_state.get(PENDING_IMPROV_JAM_KEY)
                    or st.session_state.get("_pk_user_commit_token")
                    or ""
                ).strip()
                if jam_pending and jam_pending != live_now:
                    _apply_display_key_before_widget(
                        st, jam_pending, source="jam_pending_display_key"
                    )
                    st.session_state[LAST_DISPLAY_KEY] = jam_pending
            except Exception:
                pass
        elif saved and saved != live_now:
            target_saved = saved
            try:
                from practice_key_mode import apply_fixed_mode_target

                target_saved = apply_fixed_mode_target(st.session_state, saved, original_key)
            except ImportError:
                pass
            try:
                from creative_key_sync import _note_first_csharp_restore

                user_tok = str(st.session_state.get("_pk_user_commit_token") or "").strip()
                if user_tok in {"D#m", "Ebm", "Em"} and str(target_saved or "") in {
                    "C#m",
                    "C# minor",
                }:
                    _note_first_csharp_restore(
                        st.session_state, "apply_display_key_for_active_song"
                    )
                    target_saved = user_tok
            except Exception:
                pass
            st.session_state["_last_display_key_apply_source"] = "practice_key_restore"
            _apply_display_key_before_widget(st, target_saved, source="practice_key_restore")
            st.session_state[LAST_DISPLAY_KEY] = target_saved
        elif live_now:
            try:
                from generated_jam_key_context import (
                    generated_jam_owns_practice_key,
                    generated_jam_practice_key_tokens,
                )

                # A token a jam has used is only residue when it is not this
                # song's own saved key: a jam started at Perfect's C# made C# a
                # "jam token", and Perfect's legitimate C# fell back to G.
                if (
                    live_now in generated_jam_practice_key_tokens(st.session_state)
                    and not generated_jam_owns_practice_key(st.session_state)
                    and live_now != saved
                ):
                    _apply_display_key_before_widget(
                        st,
                        saved or original_key,
                        source="reject_generated_jam_live",
                    )
                    st.session_state[LAST_DISPLAY_KEY] = saved or original_key
            except ImportError:
                pass
        elif "display_key" not in st.session_state:
            target_initial = original_key
            try:
                from practice_key_mode import apply_fixed_mode_target

                target_initial = apply_fixed_mode_target(
                    st.session_state,
                    original_key,
                    original_key,
                )
            except ImportError:
                pass
            _apply_display_key_before_widget(st, target_initial, source="initial_display_key")

    current = st.session_state.get("display_key", original_key)
    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(st.session_state):
            target = resolve_practice_concert_key_for_song(
                st.session_state,
                original_key or "C",
                fallback=original_key or "C",
            )
            if str(current or "").strip() != str(target).strip():
                _apply_display_key_before_widget(
                    st,
                    target,
                    source="fixed_key_family_sync",
                )
                st.session_state[LAST_DISPLAY_KEY] = target
                st.session_state["last_key_writer_function"] = "apply_display_key_for_active_song:fixed_key_family_sync"
            return [str(target)]
    except ImportError:
        pass
    if current not in options:
        mode = key_mode(original_key)
        fallback = (
            coerce_key_to_mode(original_key, mode)
            if coerce_key_to_mode(original_key, mode) in options
            else options[0]
        )
        _apply_display_key_before_widget(st, fallback)

    return options


def sync_display_key_before_widget(
    st: Any,
    original_key: str,
    song_identity: tuple,
) -> list[str]:
    """Apply pending key / song-change resets before the display_key widget is built."""
    return apply_display_key_for_active_song(st, original_key, song_identity)


def request_display_key(session_or_st: Any, key: str) -> None:
    """Set display key on the next run without touching the widget after creation."""
    _session_from_st_like(session_or_st)[PENDING_DISPLAY_KEY] = key


def prepare_cpl_jump_home(session_or_st: Any, home_key: str) -> None:
    """Store CPL home-key target for the sidebar jump button callback."""
    _session_from_st_like(session_or_st)[CPL_JUMP_HOME_TARGET] = home_key


def on_cpl_jump_home_key() -> None:
    """Button callback: queue display-key change before the widget is built on rerun."""
    import streamlit as st

    target = st.session_state.pop(CPL_JUMP_HOME_TARGET, None)
    if not target:
        return
    request_display_key(st, target)
    invalidate_backing_cache(st)
    st.session_state[BACKING_NEEDS_REGEN] = True


def display_key_belongs_to_a_jam(session: Any) -> bool:
    """True while the key on screen is a generated jam's (Style Jam / Jam Session Generator), not the song's.

    The active Composition must not take it as its own Practice Key: a Style Jam in C, then a visit to Practice,
    left "Jazz tune" (D) in C (Dev review 2026-11-25)."""
    try:
        from backing_context import get_backing_context
        from creative_key_sync import jam_owns_left_panel_key

        page = str(session.get("studio_page") or "").strip().lower()
        ctx = get_backing_context(session)
        if page == "backing" and ctx is not None and str(getattr(ctx, "source", "") or "") == "entry_jam":
            return True
        return page in {"creative", "backing"} and bool(jam_owns_left_panel_key(session))
    except Exception:
        return False


def jam_key_left_on_screen(session: Any, display_key: str) -> bool:
    """True when the key on screen is a jam's own key carried to a song page, not the song's.

    Arriving on Practice after a Style Jam in C, the shared key still said C and was saved twice as the active
    Composition's (restored later, but saved meanwhile). The musician's own change of the song's key is committed
    by the key control's callback, never here."""
    tok = str(display_key or "").strip()
    if not tok:
        return False
    try:
        from composition_songs_bridge import resolve_composition_canonical_keys
        from songs.practice_key_state import CREATIVE_JAM_SESSION_PICK, CREATIVE_STYLE_JAM_PICK, get_practice_concert_key

        jam_keys = {
            str(get_practice_concert_key(session, pick, default="") or "").strip()
            for pick in (CREATIVE_STYLE_JAM_PICK, CREATIVE_JAM_SESSION_PICK)
        }
        jam_keys.discard("")
        if tok not in jam_keys:
            return False
        _orig, own = resolve_composition_canonical_keys(session)
        return bool(str(own or "").strip()) and str(own).strip() != tok
    except Exception:
        return False


def note_display_key_change(st: Any, display_key: str) -> bool:
    """Detect programmatic or widget-driven display-key changes after the sidebar."""
    last = st.session_state.get(LAST_DISPLAY_KEY)
    if last is None:
        st.session_state[LAST_DISPLAY_KEY] = display_key
        return False
    if last == display_key:
        return False

    # Treat enharmonic / mode-spelling equivalents as unchanged (e.g. G vs G major).
    try:
        from music_theory import key_center_token, split_key_center

        def _norm(tok: str) -> str:
            tonic, mode = split_key_center(str(tok or "").strip())
            return key_center_token(tonic, mode) if tonic else str(tok or "").strip()

        if _norm(str(last)) == _norm(str(display_key)):
            st.session_state[LAST_DISPLAY_KEY] = display_key
            return False
    except Exception:
        pass

    # Temporary Key cycling owns sounding/charts; do not treat projection churn as a
    # Saved Practice Key change (that invalidate wiped WAV right after Play).
    try:
        from backing_key_cycle import is_cycle_active

        if is_cycle_active(st.session_state):
            st.session_state[LAST_DISPLAY_KEY] = display_key
            return False
    except Exception:
        pass

    previous = str(last or "")
    # A Composition remount can briefly project Streamlit's generic C after the
    # song's sticky Practice Key has already been restored.  That projection is
    # hydration, not a user edit.  Refuse it here, at the persistent-key writer,
    # while still allowing an explicit sidebar commit to C.
    try:
        from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY
        from songs.practice_key_state import (
            get_practice_concert_key,
            resolve_settings_pick_for_write,
        )

        write_pick = str(
            resolve_settings_pick_for_write(st.session_state) or ""
        ).strip()
        tok = str(display_key or "").strip()
        sticky = (
            str(get_practice_concert_key(st.session_state, write_pick) or "").strip()
            if write_pick.startswith("composition::")
            else ""
        )
        src = str(
            st.session_state.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
            or st.session_state.get("display_key_change_source")
            or ""
        ).strip()
        commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
        explicit = bool(
            commit == tok
            or src
            in {
                "sidebar_on_change",
                "sidebar",
                "display_key_widget",
                "display_key_change",
            }
        )
        if (
            sticky
            and sticky != tok
            and tok == "C"
            and str(last or "").strip() == sticky
            and not explicit
        ):
            st.session_state[LAST_DISPLAY_KEY] = sticky
            st.session_state["display_key"] = sticky
            st.session_state["concert_key"] = sticky
            st.session_state.pop(PENDING_DISPLAY_KEY, None)
            return False
    except Exception:
        pass
    # Creative remount of leftover Catalog Practice Key must not count as a Custom edit.
    try:
        from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY
        from songs.practice_key_state import (
            get_practice_concert_key,
            resolve_settings_pick_for_write,
        )

        write_pick = str(resolve_settings_pick_for_write(st.session_state) or "").strip()
        tok = str(display_key or "").strip()
        if write_pick.startswith("custom::") and tok:
            sticky = str(get_practice_concert_key(st.session_state, write_pick) or "").strip()
            residue: set[str] = set()
            cat = st.session_state.get("catalog_session")
            if isinstance(cat, dict):
                residue.add(str(cat.get("display_key") or "").strip())
                sel_cat = cat.get("selected_song") if isinstance(cat.get("selected_song"), dict) else {}
                residue.add(str((sel_cat or {}).get("key") or "").strip())
            sel = st.session_state.get("selected_song")
            if isinstance(sel, dict):
                residue.add(str(sel.get("key") or "").strip())
            residue.add(str(st.session_state.get("_creative_visit_practice_key") or "").strip())
            residue.discard("")
            src = str(
                st.session_state.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
                or st.session_state.get("display_key_change_source")
                or ""
            ).strip()
            commit = str(st.session_state.get("_pk_user_commit_token") or "").strip()
            explicit = bool(
                commit == tok
                or src
                in {
                    "sidebar_on_change",
                    "sidebar",
                    "display_key_widget",
                    "display_key_change",
                }
            )
            if sticky and sticky != tok and tok in residue and not explicit:
                # Keep LAST + live Practice Key on the Custom sticky so remount
                # Catalog residue does not cascade into Motif/Backing.
                st.session_state[LAST_DISPLAY_KEY] = sticky
                st.session_state["display_key"] = sticky
                st.session_state["concert_key"] = sticky
                st.session_state[PENDING_DISPLAY_KEY] = sticky
                return False
    except Exception:
        pass
    st.session_state[LAST_DISPLAY_KEY] = display_key
    st.session_state.pop(BACKING_PRESERVE_GENERATED_WAV, None)
    sync_display_key_owner_identity(st.session_state)
    try:
        from songs.music_source import composition_song_is_active
        from composition_songs_bridge import commit_composition_owned_practice_key

        _lane_preview = False
        try:
            from sbi_lane_practice_key import foreign_sbi_lane

            # A Custom SBI preview's key on screen is that lane's, not the
            # global Composition's (Custom D was being saved onto it).
            _lane_preview = bool(foreign_sbi_lane(st.session_state))
        except ImportError:
            _lane_preview = False
        if (
            composition_song_is_active(st.session_state)
            and str(display_key or "").strip()
            and not _lane_preview
            and not display_key_belongs_to_a_jam(st.session_state)
            and not jam_key_left_on_screen(st.session_state, str(display_key))
        ):
            commit_composition_owned_practice_key(st.session_state, str(display_key).strip())
    except ImportError:
        pass
    try:
        from instrument_transposition import preserve_written_key_on_display_key_change

        preserve_written_key_on_display_key_change(st.session_state)
    except Exception:
        pass
    # Mission Backing: transpose sealed example chords/notes with Practice Key.
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(st.session_state)
        if ctx is not None and str(getattr(ctx, "source", "") or "") == "mission":
            from improvisation_missions import transpose_stored_mission_example

            transpose_stored_mission_example(
                st.session_state, from_key=previous, to_key=str(display_key or "")
            )
            try:
                from backing_context import refresh_backing_context_from_session

                refresh_backing_context_from_session(st.session_state)
            except Exception:
                pass
    except Exception:
        pass
    if not _karaoke_spares_sung_take(st.session_state):
        invalidate_backing_cache(st)
        st.session_state[BACKING_NEEDS_REGEN] = True
    _request_normal_key_rebuild_if_playing(st.session_state)
    from custom_progression_lab import on_global_display_key_change

    on_global_display_key_change(st.session_state, display_key)
    try:
        from music_activity import log_display_key_changed

        log_display_key_changed(st, display_key=display_key, previous_key=previous)
    except Exception:
        pass
    return True


DISPLAY_KEY_TRACE_KEY = "_display_key_surface_trace"
DISPLAY_KEY_LAST_WRITE_KEY = "_display_key_last_write_source"
ACTIVE_SONG_PICK_TRACE_KEY = "_display_key_active_song_pick_key"


def _active_catalog_pick_key(session: dict[str, Any]) -> str:
    from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY

    return str(
        session.get(ACTIVE_CATALOG_PICK_KEY)
        or (session.get(SELECTED_SONG_STATE_KEY) or {}).get("pick_key")
        or ""
    ).strip()


def trace_display_key_surface(
    session: dict[str, Any],
    surface: str,
    value: str,
    *,
    pick_key: str = "",
    source: str = "",
) -> None:
    """Record which surface read/wrote a display key (dev trace + split detection)."""
    pk = str(pick_key or _active_catalog_pick_key(session) or "").strip()
    if pk:
        session[ACTIVE_SONG_PICK_TRACE_KEY] = pk
    trace = session.get(DISPLAY_KEY_TRACE_KEY)
    if not isinstance(trace, dict):
        trace = {}
    trace[str(surface or "unknown")] = {
        "value": str(value or "").strip(),
        "pick_key": pk,
        "source": str(source or "").strip(),
    }
    session[DISPLAY_KEY_TRACE_KEY] = trace
    if source:
        session[DISPLAY_KEY_LAST_WRITE_KEY] = str(source)


def _display_key_split_surfaces(trace: dict[str, Any]) -> str | None:
    """Return a short disagreement summary when surfaces diverge."""
    refs = (
        ("sidebar", trace.get("sidebar", {})),
        ("song_card", trace.get("song_card", {})),
        ("backing_card", trace.get("backing_card", {})),
        ("practice", trace.get("practice", {})),
    )
    values: dict[str, str] = {}
    for name, row in refs:
        if isinstance(row, dict):
            val = str(row.get("value") or "").strip()
            if val:
                values[name] = val
    if len(set(values.values())) <= 1:
        return None
    parts = [f"{name}={val}" for name, val in values.items()]
    return " | ".join(parts)


def record_display_key_write(session: dict[str, Any], value: str, *, source: str) -> None:
    trace_display_key_surface(session, "write", value, source=source)
    session[DISPLAY_KEY_LAST_WRITE_KEY] = str(source or "")


def get_authoritative_display_key(
    session: dict[str, Any],
    *,
    original_key: str = "",
    surface: str = "",
) -> str:
    """Single authoritative practice/display key for cards, charts, cloud, and restore."""
    try:
        from songs.music_source import (
            SOURCE_CUSTOM,
            composition_song_is_active,
            cpl_session_is_active,
            custom_progression_is_active,
        )
        from active_song_state import _resolve_custom_display_key_for_session
    except ImportError:
        from songs.music_source import SOURCE_CUSTOM, cpl_session_is_active, custom_progression_is_active
        from active_song_state import _resolve_custom_display_key_for_session

        def composition_song_is_active(_session: dict[str, Any]) -> bool:  # type: ignore[misc]
            return False

    pick_key = _active_catalog_pick_key(session)
    home = str(original_key or "").strip()
    home_known = bool(home)
    if not home:
        selected = session.get("selected_song") or {}
        if pick_key and str(selected.get("pick_key") or "").strip() == pick_key:
            home = str(selected.get("key") or "C").strip() or "C"
            home_known = bool(str(selected.get("key") or "").strip())
        else:
            home = "C"

    try:
        if composition_song_is_active(session) or str(pick_key or "").startswith("composition::"):
            resolved = ""
            try:
                from composition_songs_bridge import resolve_composition_canonical_keys

                _orig, resolved = resolve_composition_canonical_keys(session)
                if _orig:
                    home = _orig
            except Exception:
                resolved = ""
            if not resolved:
                try:
                    from songs.practice_key_state import get_practice_concert_key

                    resolved = str(get_practice_concert_key(session, pick_key) or "").strip() if pick_key else ""
                except ImportError:
                    resolved = ""
                resolved = resolved or home
            trace_display_key_surface(
                session,
                surface or "authoritative",
                resolved,
                pick_key=pick_key,
                source="authoritative_composition",
            )
            session["last_key_writer_function"] = "get_authoritative_display_key:composition"
            return resolved
    except Exception:
        pass

    try:
        from creative_key_sync import mission_backing_owns_left_panel_key

        if mission_backing_owns_left_panel_key(session):
            mission_pk = str(
                session.get("improv_mission_concert_key")
                or session.get("display_key")
                or session.get("concert_key")
                or ""
            ).strip()
            if mission_pk:
                trace_display_key_surface(
                    session,
                    surface or "authoritative",
                    mission_pk,
                    pick_key=pick_key,
                    source="authoritative_mission",
                )
                session["last_key_writer_function"] = "get_authoritative_display_key:mission"
                return mission_pk
    except ImportError:
        pass

    # Creative SBI Custom visit: card/chart Practice Key follows Custom UUID visit,
    # not Global Active catalog sticky (Perfect C while Trial owns Original/Focus).
    try:
        from source_session_state import (
            custom_sbi_owns_sidebar_practice_key,
            resolve_sbi_custom_practice_key,
        )

        if custom_sbi_owns_sidebar_practice_key(session):
            resolved = str(resolve_sbi_custom_practice_key(session) or "").strip()
            if resolved:
                trace_display_key_surface(
                    session,
                    surface or "authoritative",
                    resolved,
                    pick_key=pick_key,
                    source="authoritative_sbi_custom_visit",
                )
                session["last_key_writer_function"] = "get_authoritative_display_key:sbi_custom_visit"
                return resolved
    except ImportError:
        pass

    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(session):
            resolved = resolve_practice_concert_key_for_song(
                session,
                home,
                pick_key=pick_key,
                fallback=home,
            )
            trace_display_key_surface(
                session,
                surface or "authoritative",
                resolved,
                pick_key=pick_key,
                source="fixed_key_family",
            )
            session["last_key_writer_function"] = "get_authoritative_display_key:fixed_key_family"
            return resolved
    except ImportError:
        pass

    if custom_progression_is_active(session) or cpl_session_is_active(session):
        resolved = _resolve_custom_display_key_for_session(session, home)
        source = "authoritative_custom"
    else:
        live = str(session.get("display_key") or "").strip()
        sticky = ""
        if pick_key:
            try:
                from songs.practice_key_state import get_practice_concert_key

                sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
            except ImportError:
                sticky = ""
        meta = session.get("active_song_state")
        canonical = ""
        if isinstance(meta, dict):
            meta_pick = str(meta.get("pick_key") or "").strip()
            if not meta_pick or not pick_key or meta_pick == pick_key:
                canonical = str(meta.get("display_key") or "").strip()
        try:
            from active_song_state import _display_key_override_valid_for_identity

            if sticky:
                try:
                    from music_theory import practice_key_inherits_source_mode

                    if home and not practice_key_inherits_source_mode(sticky, home):
                        sticky = ""
                except ImportError:
                    pass
            if live and home:
                try:
                    from music_theory import practice_key_inherits_source_mode

                    if not practice_key_inherits_source_mode(live, home):
                        live = ""
                except ImportError:
                    pass
            try:
                from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

                change_src = str(session.get(DISPLAY_KEY_CHANGE_SOURCE_KEY) or "").strip()
            except ImportError:
                change_src = ""
            meta_pick_matches = isinstance(meta, dict) and str(meta.get("pick_key") or "").strip() == pick_key
            # Live key belongs to this song only with evidence: its own commit, its own
            # canonical record, or a sidebar edit made while it was the owner.
            live_is_own_commit = bool(
                pick_key
                and live
                and (
                    (
                        str(session.get("_pk_user_commit_pick") or "").strip() == pick_key
                        and str(session.get("_pk_user_commit_token") or "").strip() == live
                    )
                    or (meta_pick_matches and canonical == live)
                    or (
                        change_src in {"sidebar_on_change", "sidebar", "display_key_widget", "display_key_change", "user"}
                        and _display_key_override_valid_for_identity(session)
                    )
                )
            )
            # Per-source sticky is the catalog Practice Key SSOT. When sticky and
            # live disagree (e.g. Bm sticky after restore, stale live Dm), sticky
            # wins so the song card cannot show the wrong mode/key.
            if sticky:
                resolved = sticky
                source = "authoritative_sticky"
            elif home_known and pick_key and live and live != home and not live_is_own_commit:
                # No saved key for this song: a live key left by the previous
                # source (Composition F → Say) must not become this song's key.
                resolved = home
                source = "authoritative_home_no_sticky"
            elif _display_key_override_valid_for_identity(session) and live:
                resolved = live
                source = "authoritative_live_override"
            elif live:
                resolved = live
                source = "authoritative_live"
            elif canonical:
                resolved = canonical
                source = "authoritative_canonical"
            else:
                resolved = home or "C"
                source = "authoritative_home"
        except ImportError:
            resolved = sticky or live or canonical or home or "C"
            source = "authoritative_fallback"

    trace_display_key_surface(
        session,
        surface or "authoritative",
        resolved,
        pick_key=pick_key,
        source=source,
    )
    return resolved


def detect_display_key_split(session: dict[str, Any]) -> str | None:
    """Compare traced surface keys; return disagreement summary or None."""
    trace = session.get(DISPLAY_KEY_TRACE_KEY)
    if not isinstance(trace, dict):
        return None
    return _display_key_split_surfaces(trace)


@dataclass(frozen=True)
class ActiveMusicalKeyContext:
    """Resolved keys — practice/concert, written, shape, and chart are kept separate."""

    original_key: str
    practice_concert_key: str
    written_key: str
    shape_key: str
    chart_key: str
    chart_key_mode: str
    instrument: str
    transposing_type: str = ""

    @property
    def concert_key(self) -> str:
        """Alias for practice_concert_key (sounding / user-selected key)."""
        return self.practice_concert_key

    @property
    def musical_key(self) -> str:
        """Deprecated alias — use ``chart_key`` for charts, ``practice_concert_key`` for display."""
        return self.chart_key


def resolve_active_musical_key(
    session: dict[str, Any],
    *,
    rec: dict[str, Any] | None = None,
    instrument: str | None = None,
    surface: str = "",
) -> ActiveMusicalKeyContext:
    """Resolve all key roles without collapsing display and chart keys.

    - **practice_concert_key** — user Practice / Concert Key (always sounding pitch).
    - **written_key** — transposing-instrument written spelling (may differ from concert).
    - **shape_key** — guitar capo fingering key when capo shape mode is on.
    - **chart_key** — key charts/coaching/scales should use (concert, written, or shape).
    """
    from instrument_transposition import (
        chart_in_instrument_key,
        effective_chart_key,
        is_transposing_instrument,
        resolve_practice_keys,
        selected_transposing_type,
    )
    from songs.music_source import resolve_active_song_keys

    inst = str(instrument or session.get("instrument") or "Piano").strip() or "Piano"
    original, concert, _written_opt = resolve_active_song_keys(session, rec)
    key_ctx = resolve_practice_keys(session, concert, inst)
    practice_concert_key = str(key_ctx.get("concert_key") or concert or "C").strip() or "C"

    written_key = ""
    if is_transposing_instrument(inst):
        written_key = str(key_ctx.get("written_key") or "").strip()

    shape_key = ""
    try:
        from guitar_capo import CAPO_ENABLED_KEY, CAPO_SHAPE_KEY

        if inst == "Guitar" and session.get(CAPO_ENABLED_KEY):
            shape_key = str(session.get(CAPO_SHAPE_KEY) or "").strip()
    except ImportError:
        shape_key = ""

    if shape_key:
        try:
            from guitar_capo import shape_chart_key_for_concert, shape_tonic_only

            shape_key = shape_tonic_only(shape_key)
            chart_key = shape_chart_key_for_concert(practice_concert_key, shape_key)
        except ImportError:
            chart_key = shape_key
        mode = "shape"
    elif is_transposing_instrument(inst) and chart_in_instrument_key(session):
        chart_key, mode = effective_chart_key(practice_concert_key, inst, session)
    else:
        chart_key = practice_concert_key
        mode = "concert"

    trace_display_key_surface(
        session,
        surface or "practice_concert",
        practice_concert_key,
        source="resolve_active_musical_key",
    )
    trace_display_key_surface(
        session,
        "chart",
        chart_key,
        source="resolve_active_musical_key",
    )
    return ActiveMusicalKeyContext(
        original_key=str(original or "C").strip() or "C",
        practice_concert_key=practice_concert_key,
        written_key=written_key,
        shape_key=shape_key,
        chart_key=str(chart_key or practice_concert_key or "C").strip() or "C",
        chart_key_mode=mode,
        instrument=inst,
        transposing_type=(
            selected_transposing_type(session, inst)
            if is_transposing_instrument(inst)
            else ""
        ),
    )


# --- Diagnostic (D-major report 2026-11-20): who queues a display key ------------------------------
# Observation only (active_song_change_ledger): the call, its behaviour and result are unchanged.
def _ledger_observed_display_key(fn: Any) -> Any:
    import functools

    @functools.wraps(fn)
    def _observed(session_or_st: Any, key: str, *args: Any, **kwargs: Any) -> Any:
        result = fn(session_or_st, key, *args, **kwargs)
        try:
            from active_song_change_ledger import _caller, note_active_song

            ss = getattr(session_or_st, "session_state", session_or_st)
            note_active_song(ss, "request_display_key", key=str(key or "")[:4], caller=_caller(2))
        except Exception:
            pass
        return result

    _observed.__wrapped_for_ledger__ = True  # type: ignore[attr-defined]
    return _observed


if not getattr(request_display_key, "__wrapped_for_ledger__", False):
    request_display_key = _ledger_observed_display_key(request_display_key)  # type: ignore[assignment]
