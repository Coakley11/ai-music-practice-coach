"""Per-source practice settings — concert key and BPM survive refresh per pick_key."""

from __future__ import annotations

from typing import Any

PRACTICE_KEY_BY_SOURCE_KEY = "practice_key_by_source"
PRACTICE_KEY_USER_OVERRIDE_PICKS_KEY = "practice_key_user_override_picks"
# pick -> the Practice Key the musician chose while that Composition owned the
# sidebar. A source switch keeps a Composition's saved key only when it is this
# choice; anything else under its pick (a Custom workspace leftover) is residue.
COMPOSITION_PRACTICE_KEY_CHOICE_KEY = "composition_practice_key_choice"
BPM_BY_SOURCE_KEY = "bpm_by_source"
FORCE_BPM_SYNC_ONCE_KEY = "_force_bpm_sync_once"
CREATIVE_STYLE_JAM_PICK = "creative::entry_style_jam"
CREATIVE_JAM_SESSION_PICK = "creative::jam_session_generator"
CREATIVE_SBI_PICK = "creative::song_improv"


def _practice_key_store(session: dict[str, Any]) -> dict[str, str]:
    raw = session.get(PRACTICE_KEY_BY_SOURCE_KEY)
    if not isinstance(raw, dict):
        return {}
    return {str(k): str(v) for k, v in raw.items() if str(k).strip() and str(v).strip()}


def fixed_key_holds_song_keys(session: dict[str, Any]) -> bool:
    """Fixed Key is on and governs song sources (Catalog, Custom, Composition).

    It is a temporary override: while it holds, every read of a song's Practice Key
    sees the fixed pair's major/minor member, and nothing may write over the song's
    own saved key, so turning Fixed Key off returns each song to it. Generated Jam /
    Mission keys keep their own exception (``fixed_practice_key_projection_blocked``).
    """
    try:
        from practice_key_mode import is_fixed_practice_key_mode
    except ImportError:
        return False
    if not is_fixed_practice_key_mode(session):
        return False
    try:
        from workflow_key_identity import fixed_practice_key_projection_blocked

        return not fixed_practice_key_projection_blocked(session)
    except ImportError:
        return True


def _karaoke_performance_locks_song_key(session: dict[str, Any], pick_key: str) -> bool:
    """A karaoke performance is singing this song in tonight's key, so its saved key is frozen.

    The same shape as Fixed Key above, and for the same reason: a temporary override plays the
    song in another key without replacing the key the musician saved for it. One sidebar gesture
    during a performance runs both halves - the karaoke retune and the ordinary durable commit -
    and without this the durable half wrote tonight's key into the song's own Practice Key, so
    transposing Say for one evening left Say transposed for good.

    Narrow on purpose: it is the song being sung and nothing else. Another song's key, or this
    song's key with no set running, persists exactly as it always did.

    It asks ``performance_locks_song_key``, which does NOT ask whether the song has already been
    re-keyed this set. It used to ask ``performance_owns_song_key``, which does, and that made
    the freeze depend on the order two calls happen to run in: on the Backing page one sidebar
    gesture committed the durable store 43 lines before the retune registered the performance,
    so the FIRST retune of a set wrote tonight's key over the musician's saved one and End Set
    did not bring it back. Measured: Say saved D, queued Bb, sung in Ab, saved Ab for good.
    """
    pick = str(pick_key or "").strip()
    if not pick:
        return False
    try:
        from karaoke_mode import performance_locks_song_key
    except ImportError:
        return False
    try:
        return bool(performance_locks_song_key(session, pick))
    except Exception:
        return False


def _LIVE_KEY_PROBE_KEYS(session: dict[str, Any]) -> list[str]:
    """Everywhere a leftover performance key can still be sitting.

    The two scalars are not enough: the Backing Practice Key control commits "the current
    owner's canonical concert key and its widget together", and the widget is the one that wins
    the next rerun. Every ``display_key*`` key is swept rather than naming one owner's widget,
    so a different owner's control cannot quietly keep a leftover alive.
    """
    names = ["display_key", "concert_key", "_pending_display_key", "_pk_user_commit_token"]
    try:
        for key in list(session.keys()):
            text = str(key)
            if text.startswith("display_key") and text not in names:
                names.append(text)
    except Exception:
        pass
    return names


def _karaoke_released_key_pick(session: dict[str, Any]) -> str:
    """The song a finished set handed a key back for, "" when there is none."""
    try:
        from karaoke_mode import released_performance_key_pick
    except ImportError:
        return ""
    try:
        return str(released_performance_key_pick(session) or "").strip()
    except Exception:
        return ""


def _karaoke_released_key_blocks(session: dict[str, Any], pick_key: str, value: str) -> bool:
    """Is this the key a finished set just handed back for this song?

    The live Practice Key control is a Streamlit widget, and once it has been instantiated in a
    run its session value cannot be rewritten - End Set is handled inline, after the sidebar has
    rendered - so tonight's key survives there, wins the next rerun, and a reconciler saves it.
    Chasing it through the session does not work; refusing the write does.
    """
    pick = str(pick_key or "").strip()
    if not pick or not str(value or "").strip():
        return False
    try:
        from karaoke_mode import released_performance_key_blocks
    except ImportError:
        return False
    try:
        return bool(released_performance_key_blocks(session, pick, value))
    except Exception:
        return False


def karaoke_performance_locks_song_key(session: dict[str, Any], pick_key: str) -> bool:
    """Public form of the guard: is this song's saved Practice Key frozen by a performance?"""
    return _karaoke_performance_locks_song_key(session, pick_key)


def _karaoke_performance_key(session: dict[str, Any], pick_key: str = "") -> str:
    """Tonight's key for the song being sung, for readers of "the key this song plays in".

    The read counterpart of the freeze above. Without it, refusing to write Ab over the
    musician's saved D left every reader - the sidebar control included - resolving D while
    the performance sounded in Ab.
    """
    try:
        from karaoke_mode import performance_key_for_pick
    except ImportError:
        return ""
    pick = str(pick_key or "").strip()
    try:
        if not pick:
            # A bare read asks about the active song, which is what the sidebar control does.
            pick = str(resolve_practice_source_pick(session) or "").strip()
        if not pick:
            return ""
        return str(performance_key_for_pick(session, pick) or "").strip()
    except Exception:
        return ""


def karaoke_performance_key(session: dict[str, Any], pick_key: str = "") -> str:
    """Public form: the temporary key this song is being performed in, or ""."""
    return _karaoke_performance_key(session, pick_key)


_LOCK_CHECK_DEPTH = [0]


def _song_key_locked(session: dict[str, Any], pick_key: str) -> bool:
    # The Jam / Mission exception reads Backing context, which may read a saved key.
    if _LOCK_CHECK_DEPTH[0] or not is_song_source_pick(pick_key):
        return False
    _LOCK_CHECK_DEPTH[0] += 1
    try:
        return fixed_key_holds_song_keys(session)
    finally:
        _LOCK_CHECK_DEPTH[0] -= 1


def _user_override_picks(session: dict[str, Any]) -> set[str]:
    raw = session.get(PRACTICE_KEY_USER_OVERRIDE_PICKS_KEY)
    if isinstance(raw, (list, tuple, set)):
        return {str(k).strip() for k in raw if str(k).strip()}
    return set()


def mark_practice_key_user_override(session: dict[str, Any], pick_key: str) -> None:
    """Durable: this pick's saved Practice Key is a genuine user edit, not residue."""
    pick = str(pick_key or "").strip()
    if not pick or _song_key_locked(session, pick):
        return
    # Tonight's karaoke key is not a user edit of this song's saved key.
    if _karaoke_performance_locks_song_key(session, pick):
        return
    picks = _user_override_picks(session)
    picks.add(pick)
    session[PRACTICE_KEY_USER_OVERRIDE_PICKS_KEY] = sorted(picks)


def clear_practice_key_user_override(session: dict[str, Any], pick_key: str) -> None:
    """Drop a leftover override stamp so a fresh source activation can init from Original."""
    pick = str(pick_key or "").strip()
    if not pick or _song_key_locked(session, pick):
        return
    picks = _user_override_picks(session)
    picks.discard(pick)
    session[PRACTICE_KEY_USER_OVERRIDE_PICKS_KEY] = sorted(picks)


def catalog_pick_has_user_practice_key_override(session: dict[str, Any], pick_key: str) -> bool:
    pick = str(pick_key or "").strip()
    if not pick:
        return False
    return pick in _user_override_picks(session)


def record_composition_practice_key_choice(session: dict[str, Any], pick_key: str, key: str) -> None:
    """Remember the Practice Key the musician chose for this Composition (durable)."""
    pick, token = str(pick_key or "").strip(), str(key or "").strip()
    if not pick or not token or _song_key_locked(session, pick):
        return
    raw = session.get(COMPOSITION_PRACTICE_KEY_CHOICE_KEY)
    choices = dict(raw) if isinstance(raw, dict) else {}
    choices[pick] = token
    session[COMPOSITION_PRACTICE_KEY_CHOICE_KEY] = choices
    mark_practice_key_user_override(session, pick)


def composition_practice_key_choice(session: dict[str, Any], pick_key: str) -> str:
    raw = session.get(COMPOSITION_PRACTICE_KEY_CHOICE_KEY)
    if not isinstance(raw, dict):
        return ""
    return str(raw.get(str(pick_key or "").strip()) or "").strip()


def _store_audit_enabled() -> bool:
    import os

    return str(os.environ.get("PRACTICE_KEY_STORE_AUDIT") or "").strip() in {
        "1",
        "true",
        "True",
    }


def _pick_kind(pick: str) -> str:
    text = str(pick or "")
    if text.startswith(("custom::", "custom\x1f")):
        return "custom"
    if text.startswith(("composition::", "composition\x1f")):
        return "composition"
    if text.startswith("creative::"):
        return "creative"
    return "catalog"


def _audit_practice_key_clear(
    session: dict[str, Any], outcome: str, pick: str, value: str
) -> None:
    """Dev-only: record every clear attempt and whether it was allowed.

    ``outcome`` is one of ``blocked`` (protected override kept), ``cleared``
    (ordinary clear) or ``forced`` (caller explicitly discarded the choice).
    """
    if not _store_audit_enabled():
        return
    try:
        import json
        import os
        import time
        import traceback
        from pathlib import Path

        stack = traceback.extract_stack()[:-1]
        caller = None
        for frame in reversed(stack):
            if "practice_key_state.py" not in str(frame.filename):
                caller = frame
                break
        payload = {
            "t": time.time(),
            "kind": "clear_attempt",
            "outcome": outcome,
            "pick": pick,
            "pick_kind": _pick_kind(pick),
            "value": value,
            "had_user_override": pick in _user_override_picks(session),
            "caller_file": os.path.basename(str(caller.filename)) if caller else "",
            "caller_function": caller.name if caller else "",
            "caller_line": caller.lineno if caller else 0,
            "stack": [
                f"{os.path.basename(str(f.filename))}:{f.lineno}:{f.name}"
                for f in stack[-14:]
            ],
        }
        data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_practice_key_audit")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "_practice_key_clear_audit.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, default=str) + "\n")
    except Exception:
        pass


def _audit_practice_key_store_write(
    session: dict[str, Any],
    before: dict[str, str],
    after: dict[str, str],
    where: str,
    **extra: Any,
) -> None:
    """Dev-only: record any loss of a non-custom pick's saved Practice Key.

    Leaving a source may drop transient state, but it must not delete that
    source's explicitly saved per-pick Practice Key override. This records the
    caller whenever that happens so the responsible path can be identified.
    """
    if not _store_audit_enabled():
        return
    try:
        lost: dict[str, str] = {}
        for key, val in before.items():
            if key not in after:
                lost[key] = val
            elif not str(after.get(key) or "").strip():
                lost[key] = val
        lost = {k: v for k, v in lost.items() if _pick_kind(k) != "custom"}
        if not lost:
            return

        import json
        import os
        import time
        import traceback
        from pathlib import Path

        stack = traceback.extract_stack()[:-1]
        caller = None
        for frame in reversed(stack):
            if "practice_key_state.py" not in str(frame.filename):
                caller = frame
                break
        identity: dict[str, Any] = {}
        try:
            from backing_owner_identity_trace import collect_backing_identity

            full = collect_backing_identity(session)
            identity = {
                k: full.get(k)
                for k in (
                    "src_kind_live",
                    "src_kind_ctx",
                    "src_id_active_pick",
                    "src_title_ctx",
                    "src_title_active",
                    "pk_control_owner",
                    "pk_canonical",
                    "studio_page",
                    "active_music_source",
                )
            }
        except Exception:
            identity = {}

        payload = {
            "t": time.time(),
            "where": where,
            "lost": lost,
            "lost_kinds": {k: _pick_kind(k) for k in lost},
            "lost_had_user_override": {
                k: (k in _user_override_picks(session)) for k in lost
            },
            "store_before": dict(before),
            "store_after": dict(after),
            "caller_file": os.path.basename(str(caller.filename)) if caller else "",
            "caller_function": caller.name if caller else "",
            "caller_line": caller.lineno if caller else 0,
            "stack": [
                f"{os.path.basename(str(f.filename))}:{f.lineno}:{f.name}" for f in stack[-18:]
            ],
            "identity": identity,
        }
        payload.update(extra)
        data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_practice_key_audit")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "_practice_key_store_audit.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, default=str) + "\n")
    except Exception:
        pass


def _bpm_store(session: dict[str, Any]) -> dict[str, int]:
    raw = session.get(BPM_BY_SOURCE_KEY)
    if not isinstance(raw, dict):
        return {}
    out: dict[str, int] = {}
    for k, v in raw.items():
        pk = str(k).strip()
        if not pk:
            continue
        try:
            bpm = int(v)
        except (TypeError, ValueError):
            continue
        if bpm > 0:
            out[pk] = bpm
    return out


def pick_key_from_bpm_sync_id(sync_id: str) -> str:
    """Extract catalog/custom pick_key from a playback sync id."""
    sid = str(sync_id or "").strip()
    if sid.startswith("pk::"):
        return sid[4:].strip()
    if sid.startswith("custom::"):
        return sid
    return ""


def is_song_source_pick(pick_key: str) -> bool:
    """True for catalog/custom picks — not creative-only namespace keys."""
    pk = str(pick_key or "").strip()
    if not pk:
        return False
    return not pk.startswith("creative::")


def resolve_creative_settings_pick(session: dict[str, Any]) -> str:
    """Stable pick_key for Style Jam / Jam Session / SBI creative settings."""
    entry = str(session.get("improv_entry_mode") or "").strip()
    if entry == "Style Jam Mode":
        return CREATIVE_STYLE_JAM_PICK
    if entry == "Jam Session Generator":
        return CREATIVE_JAM_SESSION_PICK
    if entry == "Song-Based Improvisation":
        return CREATIVE_SBI_PICK
    try:
        from creative_session_state import get_creative_session

        sess = get_creative_session(session)
        if sess is not None:
            if sess.tool_type == "entry_style_jam":
                return CREATIVE_STYLE_JAM_PICK
            if sess.tool_type == "jam_session_generator":
                return CREATIVE_JAM_SESSION_PICK
            if sess.tool_type == "song_based_improvisation":
                return CREATIVE_SBI_PICK
    except ImportError:
        pass
    return ""


def creative_jam_owns_practice_settings(session: dict[str, Any]) -> bool:
    """Style Jam / Jam Session must not write catalog/custom per-source maps."""
    try:
        from sbi_active_catalog_practice_key import sbi_active_catalog_owns_practice_key

        if sbi_active_catalog_owns_practice_key(session):
            return False
    except ImportError:
        pass
    tab = str(
        session.get("improv_intelligence_tab")
        or session.get("creative_improv_intelligence_tab")
        or ""
    ).strip()
    entry = str(session.get("improv_entry_mode") or "").strip()
    # Require the Entry & Jam tool surface — leftover entry_mode alone is ineligible.
    jam_tool_current = tab == "Entry & Jam" and entry in {
        "Style Jam Mode",
        "Jam Session Generator",
    }
    try:
        from creative_key_sync import is_creative_major_jam_active

        if is_creative_major_jam_active(session) and jam_tool_current:
            return True
    except ImportError:
        pass
    page = str(session.get("studio_page") or "").strip().lower()
    if page and page not in {"creative", "backing"}:
        # A jam is a temporary session inside Creative / Backing, never the Active Song (user design 2026-11-30).
        # On Practice, Multitrack, Songs ... the Practice Key is the Active Song's: a live jam Creative session
        # here routed Blue Bossa's sidebar key into the Style Jam's slot and let the Multitrack guard skip Blue
        # Bossa's unsaved take as "another owner".
        return False
    if page == "creative" and jam_tool_current:
        return True
    if page == "backing":
        try:
            from backing_context import (
                BACKING_PREF_CATALOG,
                get_backing_context,
                get_backing_source_preference,
            )

            ctx = get_backing_context(session)
            src = str(getattr(ctx, "source", "") or "") if ctx is not None else ""
            if src == "regular_song" or get_backing_source_preference(session) == BACKING_PREF_CATALOG:
                return False
            if src in {"entry_jam", "mission"}:
                return True
        except ImportError:
            pass
    try:
        from creative_session_state import creative_session_is_active, get_creative_session

        if creative_session_is_active(session):
            sess = get_creative_session(session)
            if sess is not None and sess.tool_type in {"entry_style_jam", "jam_session_generator"}:
                page = str(session.get("studio_page") or "").strip().lower()
                if page == "backing":
                    try:
                        from backing_context import (
                            BACKING_PREF_CATALOG,
                            get_backing_context,
                            get_backing_source_preference,
                        )

                        ctx = get_backing_context(session)
                        src = str(getattr(ctx, "source", "") or "") if ctx is not None else ""
                        if src == "regular_song" or get_backing_source_preference(session) == BACKING_PREF_CATALOG:
                            return False
                    except ImportError:
                        pass
                # Creative session jam tool must still match current Entry & Jam UI
                # (or explicit Jam Backing) — stale blobs do not own SBI Active.
                if page == "creative" and not jam_tool_current:
                    return False
                return True
    except ImportError:
        pass
    return False


def should_write_song_source_settings(session: dict[str, Any], pick_key: str = "") -> bool:
    """True when practice_key_by_source / bpm_by_source may receive this pick_key."""
    pk = str(pick_key or resolve_practice_source_pick(session) or "").strip()
    if not pk:
        return False
    if pk.startswith("custom::"):
        return True
    if not is_song_source_pick(pk):
        return True
    return not creative_jam_owns_practice_settings(session)


def resolve_settings_pick_for_write(
    session: dict[str, Any],
    pick_key: str = "",
) -> str:
    """Target pick_key for set_practice_concert_key / set_source_bpm."""
    explicit = str(pick_key or "").strip()
    if explicit.startswith("custom::"):
        return explicit

    # SBI Custom preview/backing: sticky Practice Key belongs to LAST_CUSTOM / CPL,
    # never Global Active catalog (P5 / Global Active vs LAST_CUSTOM separation).
    # Only auto-redirect when the caller did not name a destination — sealing the
    # catalog sticky under a Custom overlay must still write the explicit catalog pick.
    custom_sbi_pick = _custom_sbi_settings_pick(session)
    if custom_sbi_pick and not explicit:
        return custom_sbi_pick

    if session.get("_specialized_practice_token_leaving"):
        if explicit and is_song_source_pick(explicit) and not explicit.startswith("creative::"):
            return explicit
        if explicit.startswith("creative::"):
            # The leave flag can linger after returning to Creative. An edit made
            # inside the jam workflow (Generator Cm -> F#) must still reach the
            # jam's own sticky, or the stale key re-seeds the Concert Key control.
            if creative_jam_owns_practice_settings(session):
                return explicit
            return ""
    if creative_jam_owns_practice_settings(session):
        if explicit.startswith("creative::"):
            return explicit
        if explicit and is_song_source_pick(explicit):
            cp = resolve_creative_settings_pick(session)
            return cp or ""
        cp = resolve_creative_settings_pick(session)
        if cp:
            return cp
        return ""
    if explicit:
        return explicit
    return resolve_practice_source_pick(session)


def heal_write_lands_in_creative_jam_store(session: dict[str, Any], pick_key: str) -> bool:
    """True when healing a song pick from the shared live key would hit a jam's store.

    Style Jam and the Jam Session Generator each own their key, written only by
    their own key controls and generate seals. The shared ``display_key`` can
    still hold the other workflow's key, so a song-pick heal redirected here by
    ``resolve_settings_pick_for_write`` gave the Generator the Style Jam's E.
    """
    return str(resolve_settings_pick_for_write(session, pick_key) or "").startswith("creative::")


def _custom_sbi_settings_pick(session: dict[str, Any]) -> str:
    """When SBI is on Custom progression, return the custom pick_key for PK writes."""
    page = str(session.get("studio_page") or "").strip().lower()
    entry = str(session.get("improv_entry_mode") or "").strip()
    ctx_src = ""
    bound = ""
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
        if ctx is not None:
            ctx_src = str(getattr(ctx, "source", "") or "").strip()
            bound = str(
                getattr(ctx, "bound_pick_key", "")
                or getattr(ctx, "active_song_id", "")
                or ""
            ).strip()
    except ImportError:
        pass
    custom_preview = sbi_uses_custom_progression_preview(session)
    # Custom SBI Backing may keep source=song_improv with custom:: bound pick.
    if (
        not custom_preview
        and ctx_src != "custom_progression"
        and not (ctx_src == "song_improv" and bound.startswith("custom::"))
    ):
        return ""
    # Songs / Practice / picker must write the Global Active catalog pick — leftover
    # SBI Custom entry/source flags must not redirect catalog Practice Key writes.
    sbi_surface = page in {"creative", "backing"} or (
        page == ""
        and (
            entry == "Song-Based Improvisation"
            or ctx_src in {"song_improv", "custom_progression"}
        )
    )
    picker_custom = False
    if page in {"picker", "creative", "practice", "songs", ""}:
        try:
            from workflow_musical_authority import custom_owns_active_song_material

            picker_custom = custom_owns_active_song_material(session)
        except ImportError:
            picker_custom = False
    if not sbi_surface and not picker_custom:
        return ""
    if bound.startswith("custom::"):
        return bound

    try:
        from songs.music_source import LAST_CUSTOM_STATE_KEY, custom_pick_key_for

        snap = session.get(LAST_CUSTOM_STATE_KEY)
        if isinstance(snap, dict):
            active = snap.get("active")
            if isinstance(active, dict):
                pk = str(custom_pick_key_for(active) or "").strip()
                if pk.startswith("custom::"):
                    return pk
    except ImportError:
        pass
    try:
        from custom_progression_lab import CPL_ACTIVE_KEY
        from songs.music_source import custom_pick_key_for

        active = _active_custom(session, CPL_ACTIVE_KEY)
        if isinstance(active, dict):
            pk = str(custom_pick_key_for(active) or "").strip()
            if pk.startswith("custom::"):
                return pk
    except ImportError:
        pass
    return ""


def _active_custom(session, key):
    """The ACTIVE Custom song (not the editor draft that may hold another song)."""
    from songs.music_source import active_custom_progression

    return active_custom_progression(session, key)


def resolve_practice_source_pick(session: dict[str, Any]) -> str:
    """Stable pick_key for catalog or custom progression practice-key storage."""
    try:
        from songs.state import ACTIVE_CATALOG_PICK_KEY, SELECTED_SONG_STATE_KEY
    except ImportError:
        ACTIVE_CATALOG_PICK_KEY = "active_catalog_pick_key"  # type: ignore[misc,assignment]
        SELECTED_SONG_STATE_KEY = "selected_song"  # type: ignore[misc,assignment]

    pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
    try:
        from songs.music_source import composition_song_is_active

        if composition_song_is_active(session):
            from composition_session_state import get_active_document
            from composition_songs_bridge import composition_pick_key_for

            doc = get_active_document(session)
            comp_pick = composition_pick_key_for(doc) if isinstance(doc, dict) else ""
            if comp_pick:
                return comp_pick
            if pick.startswith("composition::"):
                return pick
    except ImportError:
        pass
    # Custom Global Active outranks a leftover parked catalog pick (Say/Perfect).
    # Missions / Practice Key hydrate must bind custom:: sticky, not catalog G.
    try:
        from songs.music_source import custom_progression_is_active

        if custom_progression_is_active(session):
            custom_pick = ""
            try:
                from custom_progression_lab import CPL_ACTIVE_KEY
                from songs.music_source import custom_pick_key_for, ensure_custom_active_song_identity

                ensure_custom_active_song_identity(session, cpl_active_key=CPL_ACTIVE_KEY)
                active = _active_custom(session, CPL_ACTIVE_KEY)
                if isinstance(active, dict):
                    custom_pick = str(custom_pick_key_for(active) or "").strip()
            except ImportError:
                custom_pick = ""
            if not custom_pick.startswith("custom::"):
                try:
                    from songs.music_source import LAST_CUSTOM_STATE_KEY, custom_pick_key_for

                    snap = session.get(LAST_CUSTOM_STATE_KEY)
                    if isinstance(snap, dict):
                        custom_pick = str(snap.get("pick_key") or "").strip()
                        if not custom_pick.startswith("custom::"):
                            active = snap.get("active")
                            if isinstance(active, dict):
                                custom_pick = str(custom_pick_key_for(active) or "").strip()
                except ImportError:
                    pass
            if custom_pick.startswith("custom::"):
                # Heal leftover catalog pick so CPL identity / Missions agree.
                try:
                    from custom_progression_lab import CPL_ACTIVE_KEY
                    from songs.music_source import ensure_custom_active_song_identity
                    from songs.state import ACTIVE_CATALOG_PICK_KEY

                    prior_pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or pick or "").strip()
                    prior_sticky = ""
                    if prior_pick.startswith("custom::") and prior_pick != custom_pick:
                        prior_sticky = str(get_practice_concert_key(session, prior_pick) or "").strip()
                    if not prior_sticky:
                        # Concert Practice only — never written display/chart key (Bb G).
                        prior_sticky = str(
                            session.get("concert_key")
                            or session.get("practice_concert_key")
                            or ""
                        ).strip()
                        try:
                            from instrument_transposition import chart_in_instrument_key

                            charts = bool(chart_in_instrument_key(session))
                        except ImportError:
                            charts = bool(session.get("show_chart_in_instrument_key"))
                        if not prior_sticky and not charts:
                            prior_sticky = str(session.get("display_key") or "").strip()
                    session[ACTIVE_CATALOG_PICK_KEY] = custom_pick
                    ensure_custom_active_song_identity(session, cpl_active_key=CPL_ACTIVE_KEY)
                    if prior_sticky and not str(get_practice_concert_key(session, custom_pick) or "").strip():
                        set_practice_concert_key(
                            session,
                            prior_sticky,
                            pick_key=custom_pick,
                            allow_restore_original=True,
                        )
                        # Navigation heal is not a user Practice Key commit.
                except Exception:
                    session["active_catalog_pick_key"] = custom_pick
                return custom_pick
            if pick.startswith("custom::"):
                return pick
    except ImportError:
        pass
    if pick.startswith("custom::"):
        try:
            from custom_progression_lab import CPL_ACTIVE_KEY
            from songs.music_source import custom_pick_key_for, ensure_custom_active_song_identity

            ensure_custom_active_song_identity(session, cpl_active_key=CPL_ACTIVE_KEY)
            active = _active_custom(session, CPL_ACTIVE_KEY)
            if isinstance(active, dict):
                canonical = str(custom_pick_key_for(active) or "").strip()
                if canonical:
                    return canonical
        except ImportError:
            pass
    if pick:
        return pick
    sel = session.get(SELECTED_SONG_STATE_KEY)
    if isinstance(sel, dict):
        pick = str(sel.get("pick_key") or "").strip()
        if pick:
            return pick
    try:
        from custom_progression_lab import CPL_ACTIVE_KEY
        from songs.music_source import custom_pick_key_for, ensure_custom_active_song_identity

        ensure_custom_active_song_identity(session, cpl_active_key=CPL_ACTIVE_KEY)
        pick = str(session.get(ACTIVE_CATALOG_PICK_KEY) or "").strip()
        if pick:
            return pick
        active = _active_custom(session, CPL_ACTIVE_KEY)
        if isinstance(active, dict):
            return custom_pick_key_for(active)
    except ImportError:
        pass
    return ""


def _practice_pick_aliases(pick_key: str) -> list[str]:
    """Legacy ``Genre::Label`` and canonical ``Genre\\x1fLabel`` forms for one pick.

    ``composition::uuid`` / ``custom::…`` / ``creative::…`` are identity picks —
    never expand them as Genre::Label catalog forms.
    """
    pk = str(pick_key or "").strip()
    if not pk:
        return []
    out: list[str] = []
    seen: set[str] = set()

    def _add(value: str) -> None:
        v = str(value or "").strip()
        if not v or v in seen:
            return
        seen.add(v)
        out.append(v)

    def _expand_label_forms(genre: str, label: str) -> None:
        g = str(genre or "").strip()
        lab = str(label or "").strip()
        if not g or not lab:
            return
        _add(f"{g}\x1f{lab}")
        _add(f"{g}::{lab}")
        # Title-only vs "Title — Artist" both appear in the wild.
        for sep in (" — ", " - ", " – "):
            if sep in lab:
                short = lab.split(sep, 1)[0].strip()
                if short and short != lab:
                    _add(f"{g}\x1f{short}")
                    _add(f"{g}::{short}")
                break

    _add(pk)
    # Composition identity: keep :: canonical and migrate legacy \x1f writes.
    if pk.startswith("composition::"):
        cid = pk.removeprefix("composition::").strip()
        if cid:
            _add(f"composition::{cid}")
            _add(f"composition\x1f{cid}")
        return out
    if pk.startswith("composition\x1f"):
        cid = pk.split("\x1f", 1)[-1].strip()
        if cid:
            _add(f"composition::{cid}")
            _add(f"composition\x1f{cid}")
        return out
    if pk.startswith(("custom::", "creative::")):
        return out
    if "\x1f" in pk:
        genre, _, label = pk.partition("\x1f")
        _expand_label_forms(genre, label)
    elif "::" in pk:
        genre, _, label = pk.partition("::")
        _expand_label_forms(genre, label)
    try:
        from songs.music_source import normalize_catalog_pick_key

        norm = str(normalize_catalog_pick_key(pk) or "").strip()
        _add(norm)
        if norm and "\x1f" in norm:
            genre, _, label = norm.partition("\x1f")
            _expand_label_forms(genre, label)
    except ImportError:
        pass
    return out


def get_practice_concert_key(
    session: dict[str, Any],
    pick_key: str = "",
    *,
    default: str = "",
) -> str:
    """The Practice Key a song plays in: its saved key, or the Fixed Key pair's member.

    While Fixed Key holds, the saved key stays untouched underneath; the fixed pair's
    major or minor side (from the song's mode) is what every reader sees.
    """
    key = saved_practice_concert_key(session, pick_key, default=default)
    # Read-time guard (never a write): a stored key of the other tonal family than the live Custom song's Original Key
    # (stale Fm on a D-major song) is ignored, so the song reads at its Original Key like every other surface.
    _guard_pick = str(pick_key or "").strip() or str(resolve_practice_source_pick(session) or "").strip()
    if key and _guard_pick.startswith("custom::"):
        try:
            from source_session_state import practice_key_fits_custom_song

            if not practice_key_fits_custom_song(session, _guard_pick, key):
                # Fall back to the song's OWN Original Key (never to a caller default that may be a generic "C").
                from source_session_state import _live_custom_home_key

                key = _live_custom_home_key(session, _guard_pick) or str(default or "").strip()
        except ImportError:
            pass
    # A karaoke performance in tonight's key: the song plays in it while its own saved key
    # stays underneath, exactly as Fixed Key does below. Checked first because it is cheap
    # when no set is running, and Fixed Key - a deliberate global mode - still outranks it.
    perf = _karaoke_performance_key(session, pick_key)
    if perf and not fixed_key_holds_song_keys(session):
        return perf
    if str(session.get("practice_key_mode") or "").strip() != "fixed":
        return key
    active = str(resolve_practice_source_pick(session) or "").strip()
    pk = str(pick_key or "").strip() or active
    if not _song_key_locked(session, pk):
        return key
    try:
        from music_theory import key_mode
        from practice_key_mode import resolve_family_option_id, resolve_session_key_from_family

        mode_from = str(default or "").strip() or key
        if not mode_from and pk == active and not _LOCK_CHECK_DEPTH[0]:
            # Never given a key: the active song's own mode picks the pair's side.
            from session_key_context import resolve_active_object_home_key

            _LOCK_CHECK_DEPTH[0] += 1
            try:
                mode_from = str(resolve_active_object_home_key(session, original_key="") or "").strip()
            finally:
                _LOCK_CHECK_DEPTH[0] -= 1
        if not mode_from:
            return key
        return resolve_session_key_from_family(resolve_family_option_id(session), key_mode(mode_from))
    except ImportError:
        return key


def saved_practice_concert_key(
    session: dict[str, Any],
    pick_key: str = "",
    *,
    default: str = "",
) -> str:
    """The song's own saved Practice Key, as the musician left it (Fixed Key ignored)."""
    explicit = str(pick_key or "").strip()
    # SBI Custom visit: bare reads must use Custom UUID / visit PK — never Global
    # Active catalog sticky (Perfect C while focus/Original are Trial D/F).
    if not explicit:
        try:
            from source_session_state import (
                custom_sbi_owns_sidebar_practice_key,
                resolve_sbi_custom_practice_key,
            )

            if custom_sbi_owns_sidebar_practice_key(session):
                owned = str(resolve_sbi_custom_practice_key(session) or "").strip()
                if owned:
                    return owned
                return str(default or "").strip()
        except ImportError:
            pass
    pk = str(explicit or resolve_practice_source_pick(session) or "").strip()
    if not pk:
        return str(default or "").strip()
    store = _practice_key_store(session)
    for alias in _practice_pick_aliases(pk):
        saved = store.get(alias, "").strip()
        if saved:
            return saved
    # Last resort: any store key that shares an alias with this pick.
    aliases = set(_practice_pick_aliases(pk))
    for stored_pk, saved in store.items():
        if not saved:
            continue
        if aliases.intersection(_practice_pick_aliases(stored_pk)):
            return str(saved).strip()
    return str(default or "").strip()


# Rule A (user, 2026-11-29): picking a song in a song-selection screen (the Songs browser's dropdown / search, the
# quick song selector, the Custom library's Activate / New, a Composition library click) starts its concert Practice
# Key at the song's Original Key -- also when the same song is picked again. Resuming, a handoff, a page change or a
# restore is not a selection and keeps the song's last key (rule B). The selection screens write this one-shot intent
# just before activating the song; reset_practice_key_to_original_on_source_switch consumes it. Never persisted.
SONG_SELECTION_INTENT_KEY = "_song_selection_intent"


def set_song_selection_intent(session: dict[str, Any], pick_key: str, kind: str = "catalog") -> None:
    pick = str(pick_key or "").strip()
    if pick:
        session[SONG_SELECTION_INTENT_KEY] = {"pick": pick, "kind": str(kind or "catalog")}


def song_selection_intent_for(session: dict[str, Any], pick_key: str) -> bool:
    """The musician just picked ``pick_key`` in a song-selection screen (not consumed)."""
    intent = session.get(SONG_SELECTION_INTENT_KEY)
    return isinstance(intent, dict) and same_practice_pick(str(intent.get("pick") or ""), pick_key)


def consume_song_selection_intent(session: dict[str, Any], pick_key: str) -> bool:
    if song_selection_intent_for(session, pick_key):
        session.pop(SONG_SELECTION_INTENT_KEY, None)
        return True
    return False


def clear_song_selection_intent(session: dict[str, Any]) -> None:
    """Safety net: an intent never outlives the run that set it."""
    session.pop(SONG_SELECTION_INTENT_KEY, None)


# Which song the live Practice Key (display_key / concert_key) belongs to, when a deliberate action set it:
# {"pick": <pick>, "key": <key>}. Only valid while the live key still has that value.
LIVE_KEY_OWNER_KEY = "_live_key_owner"
_IDENTITY_PICK_PREFIXES = ("custom::", "custom\x1f", "composition::", "composition\x1f", "creative::")


def stamp_live_key_owner(session: dict[str, Any], pick_key: str, key: str) -> None:
    """Record that the live Practice Key ``key`` is ``pick_key``'s own (a deliberate selection or commit)."""
    pick, tok = str(pick_key or "").strip(), str(key or "").strip()
    if pick and tok:
        session[LIVE_KEY_OWNER_KEY] = {"pick": pick, "key": tok}


def same_practice_pick(a: str, b: str) -> bool:
    """The same song under any of its pick spellings."""
    a, b = str(a or "").strip(), str(b or "").strip()
    if not a or not b:
        return False
    return a == b or bool(set(_practice_pick_aliases(a)) & set(_practice_pick_aliases(b)))


def _pick_marked_as_users_choice(session: dict[str, Any], pick_key: str) -> bool:
    """The "musician chose this song's saved key" mark, under any spelling of the pick."""
    marked = _user_override_picks(session)
    return any(alias in marked for alias in _practice_pick_aliases(pick_key) + [str(pick_key or "").strip()])


def live_key_owned_by(session: dict[str, Any], pick_key: str, key: str) -> bool:
    """Evidence that the live Practice Key ``key`` belongs to ``pick_key`` rather than to another song.

    A deliberate act names its song: the live-key owner tag, the musician's commit token for this pick, or the
    one-shot explicit "back to the Original" commit. Without such evidence the live key is the previous song's
    as often as this one's (user, 2026-11-29: Just the Two of Us opened in Perfect's A flat).
    """
    tok = str(key or "").strip()
    if not tok:
        return False
    tag = session.get(LIVE_KEY_OWNER_KEY)
    if isinstance(tag, dict) and str(tag.get("key") or "").strip() == tok and same_practice_pick(
        str(tag.get("pick") or ""), pick_key
    ):
        return True
    commit = str(session.get("_pk_user_commit_token") or "").strip()
    commit_pick = str(session.get("_pk_user_commit_pick") or "").strip()
    if commit and commit == tok and commit_pick and same_practice_pick(commit_pick, pick_key):
        return True
    return bool(session.get("_pk_explicit_restore_original"))


def _live_practice_keys(session: dict[str, Any]) -> set[str]:
    return {
        str(session.get(k) or "").strip() for k in ("display_key", "concert_key", "_pending_display_key")
    } - {""}


# The live Practice Key at the moment the active song changed: {"from": <previous pick>, "to": <new pick>, "key": k}.
# Until something sets the live key for the new song, that value is the PREVIOUS song's, not the new one's.
PREVIOUS_SONG_LIVE_KEY = "_previous_song_live_key"


def note_song_change_live_key(session: dict[str, Any], previous_pick: str, new_pick: str) -> None:
    """Record the live key the previous song leaves behind as the active song changes (call before it is reassigned)."""
    prev, new = str(previous_pick or "").strip(), str(new_pick or "").strip()
    if not prev or not new or same_practice_pick(prev, new):
        return
    live = str(session.get("display_key") or session.get("concert_key") or session.get("_pending_display_key") or "")
    if live.strip():
        session[PREVIOUS_SONG_LIVE_KEY] = {"from": prev, "to": new, "key": live.strip()}


def live_key_is_previous_songs(session: dict[str, Any], pick_key: str, key: str) -> bool:
    """``key`` is the live key the previous song left behind when ``pick_key`` became active (and nothing deliberate
    has claimed it for ``pick_key`` since)."""
    rec = session.get(PREVIOUS_SONG_LIVE_KEY)
    tok = str(key or "").strip()
    if not isinstance(rec, dict) or not tok or str(rec.get("key") or "").strip() != tok:
        return False
    if not same_practice_pick(str(rec.get("to") or ""), pick_key) or same_practice_pick(str(rec.get("from") or ""), pick_key):
        return False
    return not live_key_owned_by(session, pick_key, tok)


def automatic_write_copies_foreign_live_key(session: dict[str, Any], pick_key: str, key: str) -> bool:
    """True when an automatic write would store the previous song's left-over live key into this Catalog song.

    Many render-time readers "heal" the store from the live key. The live key is global, so right after a song change
    it can still hold the previous song's key: those heals wrote Perfect's A flat into Just the Two of Us, and over a
    key the musician had just chosen. Only that left-over value is refused (``live_key_is_previous_songs``); the
    musician's own edits of the live key for the active song keep saving as before. Writes that change nothing, or
    that store the song's own Original Key into an empty slot, pass.
    """
    pk, tok = str(pick_key or "").strip(), str(key or "").strip()
    if not pk or not tok or pk.startswith(_IDENTITY_PICK_PREFIXES) or tok not in _live_practice_keys(session):
        return False
    if not live_key_is_previous_songs(session, pk, tok):
        return False
    saved = str(saved_practice_concert_key(session, pk) or "").strip()
    if saved == tok:
        return False
    if not saved:
        try:
            from songs.music_source import _catalog_original_key_for_session

            probe = dict(session)
            probe["active_catalog_pick_key"] = pk
            if str(_catalog_original_key_for_session(probe) or "").strip() == tok:
                return False
        except Exception:
            pass
    return True


def set_practice_concert_key(
    session: dict[str, Any],
    concert_key: str,
    *,
    pick_key: str = "",
    allow_catalog_during_sbi_custom: bool = False,
    allow_restore_original: bool = False,
    commit_catalog_practice_key: bool = False,
    destination_pick: bool = False,
) -> None:
    explicit_pick = str(pick_key or "").strip()
    # destination_pick: the caller names the song this key BELONGS to (a source switch reconciling the song it is
    # switching to). Without it, a song pick is redirected to a jam's own slot while the jam still owns the practice
    # settings -- and a Catalog song's key was saved as the Jam Session Generator's (user, 2026-11-30: Recorda Me's Am
    # in creative::jam_session_generator after a G minor jam). Unlike commit_catalog_practice_key it marks nothing as
    # the musician's choice.
    if (commit_catalog_practice_key or destination_pick) and explicit_pick and is_song_source_pick(explicit_pick):
        pk = explicit_pick
    else:
        pk = resolve_settings_pick_for_write(session, pick_key)
    key = str(concert_key or "").strip()
    if not pk or not key:
        return
    # Fixed Key overrides the song's key without replacing it.
    if _song_key_locked(session, pk):
        return
    # So does a karaoke performance key, for the song being sung.
    if _karaoke_performance_locks_song_key(session, pk):
        return
    # And a performance that has just ENDED still owns the key it handed back, whoever is
    # asking. An earlier version of this exempted "explicit" commits, on the grounds that a
    # reconciler passes no flags while the musician's own control does - and the write that
    # actually destroyed the saved key came through
    #
    #     persist_sbi_active_sidebar_commit_before_render -> note_sbi_active_user_practice_key_edit
    #
    # which re-persists the LEFTOVER sidebar widget value as the musician's own edit, flags and
    # all. The widget cannot be put back: it is a Streamlit widget, End Set is handled inline
    # after the sidebar has rendered, and its value cannot be rewritten in that run. So no flag
    # exempts the one key this performance handed back for this one song.
    #
    # The cost, stated plainly: for as long as this marker stands, re-choosing that same key for
    # that song will not save. Choosing any other key saves and clears the marker, and so does
    # starting another set. Erring this way keeps a key the musician saved; erring the other way
    # is what lost it.
    if _karaoke_released_key_blocks(session, pk, key):
        return
    # A Catalog song's saved key is never filled or replaced from a live key that belongs to another song (user,
    # 2026-11-29). Only an automatic write is judged; a deliberate commit passes commit_catalog_practice_key.
    if not commit_catalog_practice_key and automatic_write_copies_foreign_live_key(session, pk, key):
        return
    # The read guard (see source_session_state.practice_key_fits_custom_song) makes a stored key of the wrong tonal family read as
    # the song's Original Key. Render-time sync routines then try to "store what they read": that would turn a READ-time
    # fallback into a database write. Skip exactly that write - the fallback (the song's own Original Key) over a stored
    # wrong-family key, with no deliberate commit behind it. A deliberate choice (commit token == key) or any other key writes.
    if str(pk).startswith("custom::"):
        try:
            from source_session_state import _live_custom_home_key, practice_key_fits_custom_song

            raw = ""
            _store = _practice_key_store(session)
            for _alias in _practice_pick_aliases(pk):
                raw = str(_store.get(_alias, "") or "").strip()
                if raw:
                    break
            if raw and not practice_key_fits_custom_song(session, pk, raw):
                home = _live_custom_home_key(session, pk)
                commit = str(session.get("_pk_user_commit_token") or "").strip()
                if home and key == home and commit != key:
                    return
        except ImportError:
            pass
    # Gate 12 leave: leftover Mission tokens must not stamp a different catalog
    # sticky. A genuine sidebar Practice Key edit on Missions / Mission Backing
    # *is* this catalog song's pick-scoped Practice Key and must persist.
    if is_song_source_pick(pk) and not str(pk).startswith("custom::"):
        user_commit = str(session.get("_pk_user_commit_token") or "").strip()
        user_pick = str(session.get("_pk_user_commit_pick") or "").strip()
        explicit_user = bool(
            commit_catalog_practice_key
            or (
                allow_restore_original
                and user_commit
                and user_commit == key
                and (not user_pick or user_pick == pk)
            )
        )
        if not explicit_user:
            try:
                from creative_key_sync import mission_owns_left_panel_key

                if mission_owns_left_panel_key(session):
                    return
            except ImportError:
                try:
                    from creative_key_sync import mission_backing_owns_left_panel_key

                    if mission_backing_owns_left_panel_key(session):
                        return
                except ImportError:
                    pass
    # Protect a recent explicit user Practice Key commit from stale remount /
    # pending / identity writes that land 1–2s later (Bm → Dm rollback).
    try:
        import time as _time

        commit = str(session.get("_pk_user_commit_token") or "").strip()
        committed_at = float(session.get("_pk_user_commit_at") or 0.0)
        if (
            commit
            and committed_at
            and (_time.time() - committed_at) < 5.0
            and key != commit
            and not allow_restore_original
        ):
            return
    except Exception:
        pass
    # Stale SBI/mission identity prime must not write blob Dm over a live Bm
    # (or any live Practice Key that already differs).
    try:
        from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

        src = str(session.get(DISPLAY_KEY_CHANGE_SOURCE_KEY) or "").strip()
        live = str(session.get("display_key") or session.get("concert_key") or "").strip()
        if (
            src.startswith("sidebar_key_identity:")
            and "catalog_sticky" not in src
            and live
            and live != key
            and not session.get("_specialized_practice_token_leaving")
            and not allow_restore_original
        ):
            return
        # During an explicit sidebar commit, never write a different token than the
        # live widget value unless this call is the allow_restore_original commit.
        # Custom pick stickies may still be written while Catalog owns live display_key
        # (Trial Song D while Perfect G is still Global Active).
        if (
            src in {"sidebar_on_change", "sidebar", "display_key_widget", "display_key_change"}
            and live
            and live != key
            and not allow_restore_original
            and not str(pk).startswith("custom::")
        ):
            return
        # Stale pending remount (Dm) must not overwrite a live Bm commit.
        # Key cycle is an explicit user action (allow_restore_original).
        if src == "pending_display_key" and live and live != key and not allow_restore_original:
            return
    except ImportError:
        pass
    # Hard isolation: while Creative/Backing SBI is on Custom progression, never
    # write the Global Active catalog sticky (Shape Dm must not become Eb/D#m).
    # Exception: explicit seal of catalog sticky when entering the Custom overlay.
    # ``commit_catalog_practice_key`` is the musician deliberately setting this
    # catalog song's own Practice Key. The isolation below exists to stop a
    # Custom *preview's* live key from leaking into the catalog sticky, which is
    # an implicit write -- it must not also swallow the explicit commit, or
    # setting Perfect to Eb while a temporary Custom SBI preview was open was
    # dropped entirely and Perfect kept its old key until something else
    # rewrote it.
    if (
        not allow_catalog_during_sbi_custom
        and not commit_catalog_practice_key
        and is_song_source_pick(pk)
        and not str(pk).startswith("custom::")
    ):
        try:
            page = str(session.get("studio_page") or "").strip().lower()
            # Any active Custom overlay means catalog sticky is sealed — do not
            # overwrite Shape with Custom live (E / Eb / C#).
            if page in {"creative", "backing", "custom"} and (
                session.get("_sbi_custom_sidebar_overlay")
                or session.get("_custom_page_sidebar_overlay")
            ):
                if not str(pk).startswith("composition::"):
                    return
            if page in {"creative", "backing"} and sbi_uses_custom_progression_preview(session):
                if not str(pk).startswith("composition::"):
                    return
            from backing_context import get_backing_context

            ctx = get_backing_context(session)
            bound = str(
                getattr(ctx, "bound_pick_key", "")
                or getattr(ctx, "active_song_id", "")
                or ""
            ).strip() if ctx is not None else ""
            src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
            if page in {"creative", "backing"} and (
                src == "custom_progression"
                or (src == "song_improv" and bound.startswith("custom::"))
            ):
                return
            # After leaving Custom SBI, refuse remount writes of the Custom sticky
            # token onto the sealed catalog pick (Shape Dm must not become E).
            sealed = str(session.get("_sbi_custom_sealed_catalog_pk") or "").strip()
            sealed_pick = str(session.get("_sbi_custom_sealed_catalog_pick") or "").strip()
            if sealed and sealed_pick and key != sealed:
                same_pick = str(pk) == sealed_pick
                if not same_pick:
                    try:
                        from songs.music_source import normalize_catalog_pick_key

                        same_pick = str(
                            normalize_catalog_pick_key(pk, session_state=session) or ""
                        ).strip() == str(
                            normalize_catalog_pick_key(sealed_pick, session_state=session)
                            or ""
                        ).strip()
                    except Exception:
                        same_pick = False
                if same_pick:
                    custom_tok = ""
                    try:
                        custom_write = str(_custom_sbi_settings_pick(session) or "").strip()
                        if not custom_write.startswith("custom::"):
                            from songs.music_source import LAST_CUSTOM_STATE_KEY, custom_pick_key_for

                            snap = session.get(LAST_CUSTOM_STATE_KEY)
                            if isinstance(snap, dict):
                                active = snap.get("active")
                                if isinstance(active, dict):
                                    custom_write = str(
                                        custom_pick_key_for(active) or snap.get("pick_key") or ""
                                    ).strip()
                        if custom_write.startswith("custom::"):
                            custom_tok = str(
                                get_practice_concert_key(session, custom_write) or ""
                            ).strip()
                    except Exception:
                        custom_tok = ""
                    if custom_tok and key == custom_tok:
                        return
        except Exception:
            pass
    # Custom sticky: non-explicit Catalog residue remounts must not replace a
    # distinct Custom Practice Key. Ordinary Custom/SBI edits still write.
    if str(pk).startswith("custom::"):
        existing_custom = str(get_practice_concert_key(session, pk) or "").strip()
        if existing_custom and existing_custom != key and not allow_restore_original:
            catalog_residue: set[str] = set()
            cat = session.get("catalog_session")
            if isinstance(cat, dict):
                catalog_residue.add(str(cat.get("display_key") or "").strip())
                sel_cat = cat.get("selected_song") if isinstance(cat.get("selected_song"), dict) else {}
                catalog_residue.add(str((sel_cat or {}).get("key") or "").strip())
            sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
            catalog_residue.add(str((sel or {}).get("key") or "").strip())
            catalog_residue.add(str(session.get("_creative_visit_practice_key") or "").strip())
            store = _practice_key_store(session)
            for store_pick, store_tok in store.items():
                if str(store_pick).startswith("custom::"):
                    continue
                catalog_residue.add(str(store_tok or "").strip())
            catalog_residue.discard("")
            if key in catalog_residue:
                explicit_custom = bool(session.pop("_pk_explicit_restore_original", None))
                if allow_restore_original:
                    explicit_custom = True
                try:
                    from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

                    src = str(
                        session.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
                        or session.get("display_key_change_source")
                        or ""
                    ).strip()
                except ImportError:
                    src = str(session.get("display_key_change_source") or "").strip()
                if src in {
                    "sidebar_on_change",
                    "sidebar",
                    "display_key_widget",
                    "display_key_change",
                }:
                    explicit_custom = True
                user_commit = str(session.get("_pk_user_commit_token") or "").strip()
                user_pick = str(session.get("_pk_user_commit_pick") or "").strip()
                if user_commit and user_commit == key and (
                    not user_pick or user_pick == pk or str(user_pick).startswith("custom::")
                ):
                    explicit_custom = True
                if not explicit_custom:
                    return
    # Generated Jam / Style Jam keys must never land in a catalog song slot.
    if is_song_source_pick(pk) and not str(pk).startswith("custom::"):
        leaving_tok = str(session.get("_specialized_practice_token_leaving") or "").strip()
        if leaving_tok and key == leaving_tok:
            return
        if not allow_restore_original:
            try:
                from songs.key_state import widget_value_is_stale_owner_transition

                if widget_value_is_stale_owner_transition(session, key):
                    return
            except ImportError:
                pass
            try:
                from generated_jam_key_context import generated_jam_practice_key_tokens

                if key in generated_jam_practice_key_tokens(session):
                    return
            except ImportError:
                pass
        jam_widget = str(session.get("improv_jam_key") or session.get("improv_style_key") or "").strip()
        if jam_widget and key == jam_widget and creative_jam_owns_practice_settings(session):
            return
        existing = str(get_practice_concert_key(session, pk) or "").strip()
        orig = ""
        try:
            from songs.music_source import _catalog_original_key_for_session

            probe = dict(session)
            probe["active_catalog_pick_key"] = pk
            orig = str(_catalog_original_key_for_session(probe) or "").strip()
        except Exception:
            orig = ""
        if existing and existing != key and orig:
            try:
                from music_theory import practice_key_inherits_source_mode

                # Streamlit remount of leftover Custom-major options (C) onto a
                # minor catalog sticky (Shape Dm / Original Bm) is not a user edit.
                if practice_key_inherits_source_mode(existing, orig) and not practice_key_inherits_source_mode(
                    key, orig
                ):
                    return
            except ImportError:
                pass
        # Streamlit remount / hydrate must never replace a sticky Practice Key.
        # Only an explicit sidebar user commit (oneshot) or Jump Home may change it.
        # This blocks Composition A→G (home) and A→C (generic default) corruption.
        existing = str(get_practice_concert_key(session, pk) or "").strip()
        if existing and existing != key:
            orig = ""
            if str(pk).startswith(("composition::", "composition\x1f")):
                try:
                    from composition_songs_bridge import (
                        composition_home_key,
                        find_composition_document,
                    )

                    doc = find_composition_document(session, pk)
                    if isinstance(doc, dict):
                        orig = str(composition_home_key(doc) or "").strip()
                except Exception:
                    orig = ""
            else:
                try:
                    from songs.music_source import _catalog_original_key_for_session

                    probe = dict(session)
                    probe["active_catalog_pick_key"] = pk
                    orig = str(_catalog_original_key_for_session(probe) or "").strip()
                except Exception:
                    orig = ""
            explicit_write = bool(session.pop("_pk_explicit_restore_original", None))
            # allow_restore_original=True is the same class of commit (sidebar /
            # Jump Home) — treat it as explicit even if the oneshot flag was
            # already consumed earlier in the same call chain.
            if allow_restore_original:
                explicit_write = True
            # The musician's deliberate commit (Songs card, sidebar, Backing control, Karaoke, Missions) is explicit by
            # definition. It used to pass here only through the "leaving the Original" exemption below, which a marked
            # Original no longer gets (2026-11-29).
            if commit_catalog_practice_key:
                explicit_write = True
            try:
                from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY

                src = str(
                    session.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
                    or session.get("display_key_change_source")
                    or ""
                ).strip()
            except ImportError:
                src = str(session.get("display_key_change_source") or "").strip()
            if src in {"sidebar_on_change", "sidebar", "display_key_widget", "display_key_change"}:
                explicit_write = True
            # Home/original may be replaced by a new sticky without oneshot (first
            # Practice Key choice). A deliberate sticky (A) must not become C/G
            # from remount/hydrate unless the user explicitly commits.
            # A saved key equal to the Original that the musician CHOSE is a deliberate choice too (user, 2026-11-29:
            # D flat chosen for Just the Two of Us was replaced by an automatic A flat): only an unmarked one may move.
            leaving_home = bool(
                orig and existing == orig and key != orig and not _pick_marked_as_users_choice(session, pk)
            )
            if not explicit_write and not leaving_home:
                try:
                    from pathlib import Path
                    import json
                    import time

                    _dbg = (
                        Path(__file__).resolve().parents[1]
                        / "scripts"
                        / "evidence-creative-backing"
                        / "pk-restore-refuse.jsonl"
                    )
                    _dbg.parent.mkdir(parents=True, exist_ok=True)
                    with _dbg.open("a", encoding="utf-8") as fh:
                        fh.write(
                            json.dumps(
                                {
                                    "t": time.time(),
                                    "pk": pk,
                                    "key": key,
                                    "existing": existing,
                                    "orig": orig,
                                    "allow_restore_original": allow_restore_original,
                                    "change_source": str(
                                        session.get("display_key_change_source") or ""
                                    ),
                                    "studio_page": str(session.get("studio_page") or ""),
                                    "refused": "sticky_overwrite_without_explicit",
                                }
                            )
                            + "\n"
                        )
                except Exception:
                    pass
                return
    store = _practice_key_store(session)
    # Prefer canonical catalog form; drop legacy aliases for the same pick.
    # Composition / Custom / Creative identities stay on their :: form — never
    # rewrite through normalize_catalog_pick_key (that used to store
    # composition\x1fuuid while Backing resolved composition::uuid).
    write_pk = pk
    if not str(pk).startswith(("composition::", "composition\x1f", "custom::", "creative::")):
        try:
            from songs.music_source import normalize_catalog_pick_key

            norm = str(normalize_catalog_pick_key(pk, session_state=session) or "").strip()
            if norm:
                write_pk = norm
        except ImportError:
            pass
    elif str(pk).startswith("composition\x1f"):
        # Migrate legacy writes onto canonical composition::uuid.
        cid = str(pk).split("\x1f", 1)[-1].strip()
        if cid:
            write_pk = f"composition::{cid}"
    _audit_before = dict(store)
    for alias in _practice_pick_aliases(pk) + _practice_pick_aliases(write_pk):
        if alias != write_pk:
            store.pop(alias, None)
    store[write_pk] = key
    session[PRACTICE_KEY_BY_SOURCE_KEY] = store
    # The marker retires only when the LEFTOVER is really gone - and the leftover lives in the
    # sidebar WIDGET, not in the live scalar. Measured at the start of the run after End Set:
    #
    #     marker={'pick': 'Pop␟Say - John Mayer', 'key': 'Ab'}  ksa=False  dk=D  widget=Ab
    #
    # The release had put display_key back to D exactly as intended, so a rule that retired the
    # marker "once the live key has moved off the released key" retired it on the first ordinary
    # write of that run - and the widget's Ab then won the rest of the run and was persisted.
    # The rule cleared the protection at the one moment it was still needed.
    try:
        from karaoke_mode import clear_released_performance_key, released_performance_key_blocks

        if _karaoke_released_key_pick(session) == str(write_pk or "").strip():
            stale = False
            for probe in _LIVE_KEY_PROBE_KEYS(session):
                try:
                    value = str(session.get(probe) or "").strip()
                except Exception:
                    continue
                if value and released_performance_key_blocks(session, write_pk, value):
                    stale = True
                    break
            if not stale:
                clear_released_performance_key(session)
    except ImportError:
        pass
    except Exception:
        pass
    _audit_practice_key_store_write(
        session,
        _audit_before,
        store,
        "set_practice_concert_key",
        requested_pick=str(pk),
        requested_pick_kind=_pick_kind(str(pk)),
        write_pick=str(write_pk),
        written_key=str(key),
        aliases=list(_practice_pick_aliases(pk) + _practice_pick_aliases(write_pk)),
    )
    try:
        if key in {"Bm", "Dm", "Cm"} or str(key).endswith("m"):
            from pathlib import Path
            import json
            import time

            _dbg = (
                Path(__file__).resolve().parents[1]
                / "scripts"
                / "evidence-creative-backing"
                / "pk-write.jsonl"
            )
            _dbg.parent.mkdir(parents=True, exist_ok=True)
            with _dbg.open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "t": time.time(),
                            "write_pk": write_pk,
                            "key": key,
                            "allow_restore_original": allow_restore_original,
                            "change_source": str(session.get("display_key_change_source") or ""),
                            "display_key": str(session.get("display_key") or ""),
                            "studio_page": str(session.get("studio_page") or ""),
                        }
                    )
                    + "\n"
                )
    except Exception:
        pass
    # Intentional catalog write refreshes isolation seal (Shape Dm → user F, etc.).
    sealed_pick = str(session.get("_sbi_custom_sealed_catalog_pick") or "").strip()
    if sealed_pick and not str(write_pk).startswith("custom::"):
        sealed_aliases = set(_practice_pick_aliases(sealed_pick) + [sealed_pick])
        if write_pk in sealed_aliases or pk in sealed_aliases:
            session["_sbi_custom_sealed_catalog_pk"] = key


def clear_practice_concert_key(
    session: dict[str, Any], pick_key: str, *, force: bool = False
) -> bool:
    """Drop a pick's saved Practice Key. Returns True when it was cleared.

    An explicitly overridden Catalog or Custom pick is durable user state. Five
    independent callers -- visit cleanup, song activation, the snapshot restore,
    the shared source-switch reset and active-source reconciliation -- each
    destroyed it while doing ordinary cleanup, so the invariant lives here at
    the primitive that performs the deletion rather than in a guard per caller.

    Ordinary cleanup and reconciliation must leave such a pick alone. A caller
    whose product semantics genuinely mean "discard the user's saved choice"
    passes ``force=True``. Composition uses its recorded source-owned choice.
    """
    pk = str(pick_key or "").strip()
    if not pk:
        return False
    if not force and _song_key_locked(session, pk):
        return False
    # A karaoke retune to the original key must not delete the saved key underneath it.
    if not force and _karaoke_performance_locks_song_key(session, pk):
        return False
    if (
        not force
        and _pick_kind(pk) in {"catalog", "custom"}
        and catalog_pick_has_user_practice_key_override(session, pk)
    ):
        _audit_practice_key_clear(
            session, "blocked", pk, str(_practice_key_store(session).get(pk) or "")
        )
        return False
    # A Composition's recorded Practice Key choice is durable the same way; keep
    # (or restore) exactly that choice under its pick.
    choice = composition_practice_key_choice(session, pk) if _pick_kind(pk) == "composition" else ""
    if not force and choice:
        store = _practice_key_store(session)
        store[pk] = choice
        session[PRACTICE_KEY_BY_SOURCE_KEY] = store
        _audit_practice_key_clear(session, "blocked", pk, choice)
        return False
    store = _practice_key_store(session)
    _audit_before = dict(store)
    removed = False
    for alias in _practice_pick_aliases(pk):
        if alias in store:
            store.pop(alias, None)
            removed = True
    if not removed and pk in store:
        store.pop(pk, None)
    session[PRACTICE_KEY_BY_SOURCE_KEY] = store
    _audit_practice_key_store_write(
        session,
        _audit_before,
        store,
        "clear_practice_concert_key",
        requested_pick=pk,
        requested_pick_kind=_pick_kind(pk),
        aliases=list(_practice_pick_aliases(pk)),
        forced=bool(force),
    )
    _audit_practice_key_clear(
        session,
        "forced" if force else "cleared",
        pk,
        str(_audit_before.get(pk) or ""),
    )
    return True


def reset_practice_key_to_original_on_source_switch(
    session: dict[str, Any],
    *,
    pick_key: str,
    original_key: str,
) -> str:
    """Explicit Catalog/Custom/Composition (or song) switch → governing Practice Key.

    Standard mode restores an explicitly saved per-source choice, otherwise
    starts at Original/Home and clears automatic visit residue.

    Fixed-family mode: Practice = the active family's major/minor member for this
    song's mode — never raw Original, never a parked per-song sticky, never a
    leftover from the prior source. The song's own saved key is left as it is
    (``get_practice_concert_key`` reads the family member over it); capo sounding
    follows the family member.

    Same-source refresh/navigation must NOT call this.
    """
    pk = str(pick_key or "").strip()
    original = str(original_key or "C").strip() or "C"
    target = original
    try:
        from practice_key_mode import (
            is_fixed_practice_key_mode,
            resolve_fixed_practice_concert_key_for_session,
        )

        if is_fixed_practice_key_mode(session):
            target = resolve_fixed_practice_concert_key_for_session(session, original)
            try:
                from session_widget_safe import reconcile_practice_key_fields

                reconcile_practice_key_fields(session, authoritative=target)
            except ImportError:
                session["concert_key"] = target
                if not session.get("_streamlit_widgets_locked_this_run"):
                    session["display_key"] = target
                    session.pop("_pending_display_key", None)
                else:
                    session["_pending_display_key"] = target
            try:
                from guitar_capo import sync_capo_from_practice_display_key

                sync_capo_from_practice_display_key(session, target)
            except ImportError:
                pass
            return target
    except ImportError:
        pass
    if pk and consume_song_selection_intent(session, pk):
        # Rule A: picked in a song-selection screen -> the song's Original Key, even over a key saved earlier for it.
        # The earlier choice is forgotten (its mark, a Composition's recorded choice and the saved key) rather than
        # the Original being marked as a new choice: a marked Original would refuse the musician's next key change on
        # paths that save it without the commit flag. Their next deliberate change marks it as before.
        for alias in {pk, *_practice_pick_aliases(pk)}:
            clear_practice_key_user_override(session, alias)
        raw_choices = session.get(COMPOSITION_PRACTICE_KEY_CHOICE_KEY)
        if isinstance(raw_choices, dict) and pk in raw_choices:
            choices = dict(raw_choices)
            choices.pop(pk, None)
            session[COMPOSITION_PRACTICE_KEY_CHOICE_KEY] = choices
        clear_practice_concert_key(session, pk, force=True)
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=original)
        except ImportError:
            session["concert_key"] = original
            if not session.get("_streamlit_widgets_locked_this_run"):
                session["display_key"] = original
                session.pop("_pending_display_key", None)
            else:
                session["_pending_display_key"] = original
        stamp_live_key_owner(session, pk, original)
        return original
    if pk:
        # A Practice Key the user explicitly chose for a catalog song or a
        # Composition is durable state, not a leftover to reset. Four separate
        # callers of this helper were each destroying it on a source switch, so
        # the invariant lives here, at the primitive that does the clearing,
        # rather than in a guard per caller. (Blues Test: Practice G chosen,
        # Catalog song, back to Blues Test -> its saved G was cleared to F.)
        # Fixed-family mode above overrides it without clearing it; Custom
        # choices use the same per-source override marker.
        kind = _pick_kind(pk)
        saved = ""
        if kind in {"catalog", "custom"} and catalog_pick_has_user_practice_key_override(session, pk):
            saved = str(get_practice_concert_key(session, pk, default="") or "").strip()
        elif kind == "composition":
            # Only the key the musician chose while this Composition owned the
            # sidebar: other sources write their live key under its pick on the
            # way out (Say's G landed on Blues Test), and a legacy override stamp
            # cannot tell that residue from a choice.
            saved = composition_practice_key_choice(session, pk)
        if saved:
            try:
                from session_widget_safe import reconcile_practice_key_fields

                reconcile_practice_key_fields(session, authoritative=saved)
            except ImportError:
                session["concert_key"] = saved
                if not session.get("_streamlit_widgets_locked_this_run"):
                    session["display_key"] = saved
                    session.pop("_pending_display_key", None)
                else:
                    session["_pending_display_key"] = saved
            return saved
        clear_practice_concert_key(session, pk)
    try:
        from session_widget_safe import reconcile_practice_key_fields

        reconcile_practice_key_fields(session, authoritative=original)
    except ImportError:
        session["concert_key"] = original
        if not session.get("_streamlit_widgets_locked_this_run"):
            session["display_key"] = original
            session.pop("_pending_display_key", None)
        else:
            session["_pending_display_key"] = original
    return original


def mark_force_bpm_sync(session: dict[str, Any], sync_id: str) -> None:
    sid = str(sync_id or "").strip()
    if sid:
        session[FORCE_BPM_SYNC_ONCE_KEY] = sid


def consume_force_bpm_sync(session: dict[str, Any], sync_id: str) -> bool:
    forced = str(session.get(FORCE_BPM_SYNC_ONCE_KEY) or "").strip()
    if forced and forced == str(sync_id or "").strip():
        session.pop(FORCE_BPM_SYNC_ONCE_KEY, None)
        return True
    return False


def sbi_uses_custom_progression_preview(session: dict[str, Any]) -> bool:
    """True when Song-Based Improvisation is previewing custom without global custom ownership."""
    try:
        from source_session_state import get_sbi_preview_source

        return get_sbi_preview_source(session) == "Custom progression"
    except ImportError:
        try:
            from studio_page_state import resolve_improv_song_source

            return str(resolve_improv_song_source(session) or "").strip() == "Custom progression"
        except ImportError:
            return False


def resolve_practice_concert_key_for_pick(
    session: dict[str, Any],
    pick_key: str,
    *,
    original_key: str = "",
) -> str:
    """Saved practice key for one source, else catalog/custom original."""
    original = str(original_key or "").strip() or "C"
    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(session):
            return resolve_practice_concert_key_for_song(
                session,
                original,
                pick_key=pick_key,
            )
    except ImportError:
        pass
    saved = get_practice_concert_key(session, pick_key)
    if saved:
        return saved
    return original


def get_source_bpm(
    session: dict[str, Any],
    pick_key: str = "",
    *,
    default: int = 0,
) -> int:
    pk = str(pick_key or resolve_practice_source_pick(session) or "").strip()
    if not pk:
        return int(default or 0)
    saved = _bpm_store(session).get(pk)
    if saved and saved > 0:
        return int(saved)
    return int(default or 0)


def set_source_bpm(
    session: dict[str, Any],
    bpm: int,
    *,
    pick_key: str = "",
) -> None:
    pk = resolve_settings_pick_for_write(session, pick_key)
    try:
        val = int(bpm)
    except (TypeError, ValueError):
        return
    if not pk or val <= 0:
        return
    store = _bpm_store(session)
    store[pk] = val
    session[BPM_BY_SOURCE_KEY] = store


def clear_source_bpm(session: dict[str, Any], pick_key: str) -> None:
    pk = str(pick_key or "").strip()
    if not pk:
        return
    store = _bpm_store(session)
    if pk not in store:
        return
    store.pop(pk, None)
    session[BPM_BY_SOURCE_KEY] = store


def resolve_source_bpm_for_pick(
    session: dict[str, Any],
    pick_key: str,
    *,
    default_bpm: int,
) -> int:
    """Saved BPM for one source, else song default."""
    saved = get_source_bpm(session, pick_key, default=0)
    if saved > 0:
        return saved
    return int(default_bpm or 100)


__all__ = [
    "BPM_BY_SOURCE_KEY",
    "CREATIVE_JAM_SESSION_PICK",
    "CREATIVE_SBI_PICK",
    "CREATIVE_STYLE_JAM_PICK",
    "FORCE_BPM_SYNC_ONCE_KEY",
    "PRACTICE_KEY_BY_SOURCE_KEY",
    "PRACTICE_KEY_USER_OVERRIDE_PICKS_KEY",
    "COMPOSITION_PRACTICE_KEY_CHOICE_KEY",
    "catalog_pick_has_user_practice_key_override",
    "composition_practice_key_choice",
    "record_composition_practice_key_choice",
    "clear_practice_concert_key",
    "clear_practice_key_user_override",
    "clear_source_bpm",
    "consume_force_bpm_sync",
    "creative_jam_owns_practice_settings",
    "get_practice_concert_key",
    "get_source_bpm",
    "heal_write_lands_in_creative_jam_store",
    "is_song_source_pick",
    "mark_force_bpm_sync",
    "karaoke_performance_key",
    "karaoke_performance_locks_song_key",
    "mark_practice_key_user_override",
    "pick_key_from_bpm_sync_id",
    "resolve_creative_settings_pick",
    "resolve_practice_concert_key_for_pick",
    "resolve_practice_source_pick",
    "resolve_settings_pick_for_write",
    "resolve_source_bpm_for_pick",
    "should_write_song_source_settings",
    "sbi_uses_custom_progression_preview",
    "set_practice_concert_key",
    "set_source_bpm",
]


# --- Diagnostic (D-major report 2026-11-20): who writes a song's saved Practice Key -------------
# Observation only (active_song_change_ledger): the call, its behaviour and result are unchanged.
def _ledger_observed_pk_writer(fn: Any) -> Any:
    import functools

    @functools.wraps(fn)
    def _observed(session: Any, concert_key: str, *args: Any, **kwargs: Any) -> Any:
        result = fn(session, concert_key, *args, **kwargs)
        try:
            from active_song_change_ledger import _caller, _pick_label, note_active_song

            note_active_song(
                session if isinstance(session, dict) or hasattr(session, "get") else {},
                "set_practice_concert_key",
                key=str(concert_key or "")[:4],
                pick=_pick_label(str(kwargs.get("pick_key") or "")),
                caller=_caller(2),
            )
        except Exception:
            pass
        return result

    _observed.__wrapped_for_ledger__ = True  # type: ignore[attr-defined]
    return _observed


if not getattr(set_practice_concert_key, "__wrapped_for_ledger__", False):
    set_practice_concert_key = _ledger_observed_pk_writer(set_practice_concert_key)  # type: ignore[assignment]
