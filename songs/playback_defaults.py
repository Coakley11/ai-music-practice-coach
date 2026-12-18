"""Sync backing-track BPM and groove with the active song (catalog or CPL)."""

from __future__ import annotations

from typing import Any, Callable

from .bpm_state import (
    BACKING_BPM_MAX,
    BACKING_BPM_MIN,
    BPM_WIDGET_KEY,
    LAST_BPM_SONG,
    PENDING_BACKING_TRACK_BPM,
    normalize_backing_bpm,
)

BACKING_GROOVE_KEY = "backing_groove_style"
LAST_PLAYBACK_GROOVE_SONG = "_last_playback_groove_song"
PENDING_BACKING_GROOVE = "_pending_backing_groove"
PRACTICE_GROOVE_KEY = "practice_groove_style"
LAST_BACKING_DEFAULTS_SONG_ID = "last_backing_defaults_song_id"
LAST_BPM_DEFAULTS_SONG_ID = LAST_BACKING_DEFAULTS_SONG_ID
ACTIVE_SONG_BPM_KEY = "active_song_bpm"
ACTIVE_PLAYBACK_SONG_ID_KEY = "active_playback_song_id"
_STUDIO_PAGE_SNAPSHOTS_KEY = "_studio_page_snapshots"

GROOVE_STYLE_CHOICES: tuple[str, ...] = (
    "Auto",
    "Pop groove",
    "Rock groove",
    "Jazz swing",
    "Bossa nova",
    "Funk groove",
    "Blues groove",
    "Ballad",
    "Jewish groove",
    "Jewish hora",
    "Klezmer groove",
    "Jewish ballad",
)
try:
    from backing_latin_grooves import LATIN_JAZZ as _LATIN_JAZZ, SAMBA as _SAMBA, enabled as _latin_on

    if _latin_on():
        # Backing Engine 2.0 slice 3 (MUSIC_LATIN_GROOVES): the two new grooves are Backing Feel choices too.
        GROOVE_STYLE_CHOICES = GROOVE_STYLE_CHOICES + (_SAMBA, _LATIN_JAZZ)
except ImportError:
    pass


def _session_key_names(session: Any) -> list[str]:
    """Key names without Streamlit rebuilding every value (see session_key_names.py)."""
    try:
        from session_key_names import session_key_names

        return session_key_names(session)
    except ImportError:
        return list(session.keys())


def _heuristic_bpm_for_song_data(song_data: dict[str, Any] | None) -> int:
    """Fallback BPM when card metadata is unavailable."""
    song_data = song_data or {}
    ext = song_data.get("extensions") or {}
    if ext.get("default_bpm"):
        try:
            return int(ext["default_bpm"])
        except (TypeError, ValueError):
            pass
    title = (song_data.get("title") or "").lower()
    genre = str(song_data.get("genre") or "").lower()
    if "blue bossa" in title:
        return 135
    if "bossa" in title or "samba" in title:
        return 120
    if "how deep" in title:
        return 105
    if "shape of you" in title:
        return 96
    if "perfect" in title and "sheeran" in (song_data.get("artist") or "").lower():
        return 95
    if genre == "jazz":
        return 110
    return 100


def canonical_active_song_bpm(song_data: dict[str, Any] | None) -> int:
    """BPM shown on Active Song cards — extensions + catalog metadata."""
    song_data = song_data or {}
    try:
        from practice_studio import active_song_card_details

        details = active_song_card_details(song_data)
        bpm = details.get("bpm")
        if bpm is not None:
            return int(bpm)
    except Exception:
        pass
    return _heuristic_bpm_for_song_data(song_data)


def default_bpm_for_song_data(song_data: dict[str, Any] | None) -> int:
    """BPM from song metadata — matches Active Song card."""
    return canonical_active_song_bpm(song_data)


def active_song_sync_id(
    *,
    pick_key: str = "",
    playback_song_id: str,
    is_custom: bool = False,
) -> str:
    """Stable id for BPM default tracking — prefer catalog pick_key when available."""
    if pick_key and not is_custom:
        return f"pk::{pick_key}"
    return str(playback_song_id or "").strip() or "unknown_playback"


def resolve_active_bpm_sync_id(
    session: dict[str, Any],
    *,
    song_title: str = "",
    song_artist: str = "",
    custom_name: str = "",
    custom_revision: str = "",
    is_custom: bool = False,
    pick_key: str = "",
) -> str:
    """Session-backed BPM sync id — safe when chart bundle globals are unavailable."""
    cached = str(session.get("_active_bpm_sync_id") or session.get("_backing_trace_sync_id") or "").strip()
    if cached:
        return cached
    pk = str(
        pick_key
        or session.get("active_catalog_pick_key")
        or (session.get("selected_song") or {}).get("pick_key")
        or ""
    ).strip()
    playback_id = playback_song_id(
        is_custom=is_custom,
        song_title=song_title,
        song_artist=song_artist,
        custom_name=custom_name,
        custom_revision=custom_revision,
    )
    sync_id = active_song_sync_id(pick_key=pk, playback_song_id=playback_id, is_custom=is_custom)
    session["_active_bpm_sync_id"] = sync_id
    session["_backing_trace_sync_id"] = sync_id
    return sync_id


def retarget_backing_tempo_ownership(session: dict[str, Any], sync_id: str) -> None:
    """Move Backing tempo ownership to the newly active song.

    ``resolve_active_bpm_sync_id`` caches its answer, and the cache doubles as
    the regular-song Backing source identity: it selects whose Quick BPM slider
    ``gather_backing_filters`` reads and which song a Backing play session
    belongs to. The Backing page also caches the song's default tempo
    (``_backing_catalog_default_bpm`` / ``_backing_source_default_bpm``), which
    play-session code treats as the source default. Left on the previous song,
    both make the next song inherit its tempo (Say 82 shown as All the Things
    You Are's Current BPM). The page-level values are dropped and re-derived on
    the next Backing render for the new song.
    """
    sid = str(sync_id or "").strip()
    if not sid:
        return
    session["_active_bpm_sync_id"] = sid
    session["_backing_trace_sync_id"] = sid
    for key in ("_backing_page_bpm_sync_id", "_backing_catalog_default_bpm", "_backing_source_default_bpm"):
        session.pop(key, None)
    # A song's leftover Quick BPM slider value must not come back as "Current" when the musician returns to it
    # later: a new visit starts at the song's default (user rule 2026-11-30). Generated jams keep theirs (their
    # tempo belongs to the jam, not to a song visit). Deleting -- never assigning -- a widget key is safe here.
    for key in [k for k in _session_key_names(session) if str(k).startswith("backing_track_bpm::")]:
        if "creative_" in str(key):
            continue
        session.pop(key, None)


def backing_bpm_slider_widget_key(sync_id: str, *, owner: str = "") -> str:
    """Per-owner, per-song slider key so Jam 110 cannot remount over Custom 104."""
    safe = str(sync_id).replace(":", "_").replace("/", "_").replace(" ", "_")
    kind = str(owner or "").strip()
    if kind:
        return f"backing_track_bpm::{kind}::{safe}"
    return f"backing_track_bpm::{safe}"


def resolve_backing_bpm_for_slider(
    st: Any,
    *,
    sync_id: str,
    default_bpm: int,
    song_just_reset: bool = False,
    owner: str = "",
) -> int:
    """BPM for the slider *before* it renders — never clobber a user edit on rerun."""
    slider_key = backing_bpm_slider_widget_key(sync_id, owner=owner)
    tracked_sync = str(
        st.session_state.get(LAST_BPM_SONG)
        or st.session_state.get(ACTIVE_PLAYBACK_SONG_ID_KEY)
        or ""
    ).strip()

    existing_slider = None
    if slider_key in st.session_state:
        existing_slider = normalize_backing_bpm(st.session_state[slider_key])

    from song_visit_bpm import song_visit_governs_backing

    from .practice_key_state import consume_force_bpm_sync

    if song_visit_governs_backing(st.session_state):
        # The active song's own Backing: the visit already says which tempo applies (the musician's choice, else the
        # song's default), so the control is put on it. A pending one-time reset has nothing left to decide.
        from backing_play_session import current_backing_play_bpm

        consume_force_bpm_sync(st.session_state, sync_id)
        val = int(normalize_backing_bpm(current_backing_play_bpm(st.session_state, default=int(default_bpm))))
        for key in (slider_key, backing_bpm_slider_widget_key(sync_id), BPM_WIDGET_KEY, "bpm", "backing_track_bpm"):
            st.session_state[key] = val
        return val

    if song_just_reset:
        # True new-source reset only. An existing play-session Current (e.g. 111)
        # must not be wiped by sync-id flicker / style-label churn reseeding 98.
        try:
            from backing_play_session import (
                backing_play_session_has_override,
                current_backing_play_bpm,
                play_session_blocks_canonical_seed,
            )

            play_current = int(
                current_backing_play_bpm(
                    st.session_state,
                    default=0,
                    sync_id=str(sync_id or ""),
                )
                or 0
            )
            keep_current = bool(
                play_current > 0
                and (
                    backing_play_session_has_override(st.session_state, "bpm")
                    or play_session_blocks_canonical_seed(st.session_state)
                )
            )
            if keep_current:
                st.session_state[slider_key] = int(play_current)
                st.session_state[BPM_WIDGET_KEY] = int(play_current)
                st.session_state["bpm"] = int(play_current)
                st.session_state["backing_track_bpm"] = int(play_current)
                return int(play_current)
        except Exception:
            pass
        canonical = normalize_backing_bpm(default_bpm)
        st.session_state[slider_key] = canonical
        st.session_state[BPM_WIDGET_KEY] = canonical
        st.session_state["bpm"] = canonical
        return canonical

    # A one-time reset outranks a leftover control, but not a tempo the play session holds as Current.
    if consume_force_bpm_sync(st.session_state, sync_id):
        from backing_play_session import backing_play_session_has_override

        if not backing_play_session_has_override(st.session_state, "bpm"):
            canonical = normalize_backing_bpm(default_bpm)
            for key in (slider_key, BPM_WIDGET_KEY, "bpm", "backing_track_bpm"):
                st.session_state[key] = canonical
            return canonical

    # Existing play-session Current seeds the slider before widget create —
    # unless Streamlit already wrote a non-default widget value for this run
    # (user just moved the slider). Clobbering that with a stale Current was
    # the first writer that replaced selected BPM (widget 140 → canon 113).
    try:
        from backing_play_session import current_backing_play_bpm

        play_current = int(
            current_backing_play_bpm(
                st.session_state,
                default=0,
                sync_id=str(sync_id or ""),
            )
            or 0
        )
    except Exception:
        play_current = 0
    if play_current > 0:
        source_defaults: set[int] = set()
        src_def = normalize_backing_bpm(default_bpm)
        if src_def:
            source_defaults.add(int(src_def))
        try:
            from backing_play_session import _stale_widget_default_bpms

            source_defaults |= set(_stale_widget_default_bpms(st.session_state) or ())
        except Exception:
            pass
        if (
            existing_slider
            and int(existing_slider) > 0
            and int(existing_slider) != int(play_current)
            and int(existing_slider) not in source_defaults
        ):
            val = int(existing_slider)
            st.session_state[slider_key] = val
            st.session_state[BPM_WIDGET_KEY] = val
            st.session_state["bpm"] = val
            st.session_state["backing_track_bpm"] = val
            # Keep unscoped twin in lockstep so gather cannot reseal Current.
            try:
                twin = backing_bpm_slider_widget_key(sync_id, owner="")
                if twin and twin != slider_key:
                    st.session_state[twin] = val
            except Exception:
                pass
            try:
                from backing_play_session import capture_backing_play_session_overrides

                capture_backing_play_session_overrides(st.session_state, bpm=val)
            except ImportError:
                pass
            return val
        st.session_state[slider_key] = int(play_current)
        st.session_state[BPM_WIDGET_KEY] = int(play_current)
        st.session_state["bpm"] = int(play_current)
        st.session_state["backing_track_bpm"] = int(play_current)
        return int(play_current)

    # Same-rerun: Streamlit already wrote the triggering widget value.
    # Keep Current when it matches a play-session override, or when this is an
    # untracked rerun (no leftover identity). A leftover slider vs a domain that
    # already matches source default must not win.
    if existing_slider and int(existing_slider) > 0:
        source_default = normalize_backing_bpm(default_bpm)
        if source_default and int(existing_slider) != int(source_default):
            keep_current = False
            try:
                from backing_play_session import backing_play_session_has_override

                if backing_play_session_has_override(st.session_state, "bpm"):
                    from backing_play_session import current_backing_play_bpm

                    ov = int(
                        current_backing_play_bpm(
                            st.session_state,
                            default=0,
                            sync_id=str(sync_id or ""),
                        )
                        or 0
                    )
                    keep_current = ov > 0 and int(existing_slider) == ov
            except Exception:
                keep_current = False
            if not keep_current and play_current > 0 and int(play_current) != int(existing_slider):
                # Do not keep a leftover non-default slider when Current differs.
                st.session_state[slider_key] = int(play_current)
                st.session_state[BPM_WIDGET_KEY] = int(play_current)
                st.session_state["bpm"] = int(play_current)
                st.session_state["backing_track_bpm"] = int(play_current)
                return int(play_current)
            if not keep_current and not tracked_sync:
                keep_current = True
            if keep_current:
                val = int(existing_slider)
                st.session_state[BPM_WIDGET_KEY] = val
                st.session_state["bpm"] = val
                st.session_state["backing_track_bpm"] = val
                try:
                    from backing_play_session import capture_backing_play_session_overrides

                    capture_backing_play_session_overrides(st.session_state)
                except ImportError:
                    pass
                return val

    try:
        from backing_play_session import backing_play_session_has_override, effective_backing_play_overrides

        if backing_play_session_has_override(st.session_state, "bpm"):
            resolved = effective_backing_play_overrides(st.session_state)
            override_bpm = normalize_backing_bpm(resolved.get("bpm"))
            if override_bpm:
                st.session_state[slider_key] = override_bpm
                st.session_state[BPM_WIDGET_KEY] = override_bpm
                st.session_state["bpm"] = override_bpm
                return override_bpm
    except ImportError:
        pass

    if play_current > 0:
        st.session_state[slider_key] = int(play_current)
        st.session_state[BPM_WIDGET_KEY] = int(play_current)
        st.session_state["bpm"] = int(play_current)
        st.session_state["backing_track_bpm"] = int(play_current)
        return int(play_current)
    if tracked_sync and tracked_sync != sync_id:
        try:
            from songs.practice_key_state import (
                pick_key_from_bpm_sync_id,
                resolve_practice_source_pick,
                resolve_source_bpm_for_pick,
            )

            pick = pick_key_from_bpm_sync_id(sync_id) or pick_key_from_bpm_sync_id(tracked_sync)
            if not pick:
                pick = resolve_practice_source_pick(st.session_state)
            canonical = normalize_backing_bpm(
                resolve_source_bpm_for_pick(st.session_state, pick, default_bpm=default_bpm)
            )
        except ImportError:
            canonical = normalize_backing_bpm(default_bpm)
        st.session_state[slider_key] = canonical
        st.session_state[BPM_WIDGET_KEY] = canonical
        st.session_state["bpm"] = canonical
        return canonical

    try:
        domain_bpm = normalize_backing_bpm(
            st.session_state.get("backing_track_bpm")
            or st.session_state.get(BPM_WIDGET_KEY)
            or st.session_state.get("bpm")
            or 0
        )
    except Exception:
        domain_bpm = None
    # Keep a live Current slider only when it matches the play-session override.
    # A leftover slider from another song (95 vs new source 98) must not win.
    if (
        existing_slider
        and int(existing_slider) > 0
        and domain_bpm
        and int(domain_bpm) == int(normalize_backing_bpm(default_bpm) or 0)
        and int(existing_slider) != int(domain_bpm)
    ):
        keep_current = False
        try:
            from backing_play_session import backing_play_session_has_override

            if backing_play_session_has_override(st.session_state, "bpm"):
                from backing_play_session import current_backing_play_bpm

                ov = int(current_backing_play_bpm(st.session_state, default=0) or 0)
                keep_current = ov > 0 and int(existing_slider) == ov
        except Exception:
            keep_current = False
        if keep_current:
            val = int(existing_slider)
            st.session_state[BPM_WIDGET_KEY] = val
            st.session_state["bpm"] = val
            st.session_state["backing_track_bpm"] = val
            return val
    if domain_bpm and int(domain_bpm) > 0:
        source_default = normalize_backing_bpm(default_bpm)
        if (
            source_default
            and int(domain_bpm) == int(source_default)
            and not (existing_slider and int(existing_slider) > 0 and int(existing_slider) != int(domain_bpm))
        ):
            if slider_key not in st.session_state:
                st.session_state[slider_key] = int(domain_bpm)
            st.session_state[BPM_WIDGET_KEY] = int(domain_bpm)
            st.session_state["bpm"] = int(domain_bpm)
            st.session_state["backing_track_bpm"] = int(domain_bpm)
            return int(domain_bpm)

    if slider_key in st.session_state:
        slider_val = normalize_backing_bpm(st.session_state[slider_key])
        # If domain Current BPM already differs from the leftover slider and
        # matches the new source default, trust domain (new session seed).
        if (
            domain_bpm
            and int(domain_bpm) > 0
            and int(slider_val or 0) != int(domain_bpm)
            and normalize_backing_bpm(default_bpm)
            and int(domain_bpm) == int(normalize_backing_bpm(default_bpm) or 0)
        ):
            st.session_state[slider_key] = int(domain_bpm)
            st.session_state[BPM_WIDGET_KEY] = int(domain_bpm)
            st.session_state["bpm"] = int(domain_bpm)
            return int(domain_bpm)
        st.session_state[BPM_WIDGET_KEY] = slider_val
        st.session_state["bpm"] = slider_val
        st.session_state["backing_track_bpm"] = slider_val
        return slider_val

    if not song_just_reset:
        try:
            from backing_track_state import canonical_backing_filters, is_backing_user_dirty

            if not is_backing_user_dirty(st.session_state):
                canonical = canonical_backing_filters(st.session_state) or {}
                canon_bpm = normalize_backing_bpm(canonical.get("backing_track_bpm"))
                if canon_bpm is not None:
                    st.session_state[slider_key] = canon_bpm
                    st.session_state[BPM_WIDGET_KEY] = canon_bpm
                    st.session_state["bpm"] = canon_bpm
                    return canon_bpm
        except ImportError:
            pass

    canonical = normalize_backing_bpm(st.session_state.get(BPM_WIDGET_KEY, default_bpm))
    st.session_state[slider_key] = canonical
    return canonical


def sync_backing_bpm_from_slider(st: Any, *, slider_bpm: int, user_edit: bool = True) -> int:
    """Copy slider value into Current Backing-session BPM domain state.

    Never write the Streamlit slider widget key here — that key is owned by the
    widget after instantiation and assigning it raises StreamlitAPIException.
    Reseed ``backing_bpm_slider_widget_key`` only in pre-widget helpers.

    ``user_edit=False`` is the post-widget projection path: catalog default must
    not be captured as a Current override on a later rerun.
    """
    bpm = int(slider_bpm)
    from song_visit_bpm import note_song_visit_bpm, song_visit_governs_backing

    if song_visit_governs_backing(st.session_state):
        from backing_play_session import capture_backing_play_session_overrides, current_backing_play_bpm

        if user_edit:
            note_song_visit_bpm(st.session_state, bpm)  # any tempo is a choice, the song's own included
        bpm = int(current_backing_play_bpm(st.session_state, default=bpm) or bpm)
        for key in (BPM_WIDGET_KEY, "bpm", "backing_track_bpm"):
            st.session_state[key] = bpm
        capture_backing_play_session_overrides(st.session_state)
        return bpm
    try:
        from backing_play_session import _known_source_default_bpms, current_backing_play_bpm

        source = _known_source_default_bpms(st.session_state)
        current = int(current_backing_play_bpm(st.session_state, default=0) or 0)
    except Exception:
        source = set()
        current = 0
    try:
        lock = int(st.session_state.get("_backing_current_bpm_lock") or 0)
    except (TypeError, ValueError):
        lock = 0
    if current <= 0:
        current = lock
    # Next-run widget resealed to catalog default: keep Current, do not write 96.
    if current > 0 and bpm in source and current != bpm:
        st.session_state[BPM_WIDGET_KEY] = current
        st.session_state["bpm"] = current
        st.session_state["backing_track_bpm"] = current
        return int(current)
    st.session_state[BPM_WIDGET_KEY] = bpm
    st.session_state["bpm"] = bpm
    st.session_state["backing_track_bpm"] = bpm
    try:
        from backing_play_session import capture_backing_play_session_overrides

        capture_kw: dict[str, Any] = {}
        if user_edit and not (lock > 0 and bpm in source and lock != bpm):
            capture_kw = {"bpm": bpm, "user_edit": True}
        capture_backing_play_session_overrides(st.session_state, **capture_kw)
    except ImportError:
        pass
    return bpm


def seed_backing_bpm_slider_before_widget(
    session: dict[str, Any],
    *,
    sync_id: str,
    bpm: int,
) -> int:
    """Pre-widget only: align slider key with Current BPM before ``st.slider`` exists."""
    val = int(normalize_backing_bpm(bpm) or bpm or 100)
    sid = str(sync_id or session.get("_active_bpm_sync_id") or "").strip()
    if sid:
        session[backing_bpm_slider_widget_key(sid)] = val
    session[BPM_WIDGET_KEY] = val
    session["bpm"] = val
    session["backing_track_bpm"] = val
    return val


def invalidate_backing_page_snapshots(session_or_st: Any) -> None:
    """Drop stored Backing Track page state so navigation cannot restore stale tempo."""
    session = _session_state(session_or_st)
    store = session.get(_STUDIO_PAGE_SNAPSHOTS_KEY)
    if isinstance(store, dict):
        store.pop("backing", None)


def _session_state(session_or_st: Any) -> Any:
    """Resolve a mapping-like session state from a dict or st-like object."""
    from .key_state import _session_from_st_like

    return _session_from_st_like(session_or_st)


_MID_SESSION_SONG_RESET_SENTINEL = "__mid_session_song_reset__"


def reset_playback_song_tracking(session_or_st: Any) -> None:
    """Force BPM/groove widgets to pick up the next active song's defaults."""
    from .meter_state import reset_backing_meter_tracking

    session = _session_state(session_or_st)
    session.pop(LAST_BPM_SONG, None)
    session.pop(LAST_PLAYBACK_GROOVE_SONG, None)
    # Not a bare pop: apply_backing_defaults_for_song() treats
    # LAST_BACKING_DEFAULTS_SONG_ID being exactly None as "cold start / hard
    # page refresh" and seeds groove from the (possibly stale, previous-song)
    # canonical backing blob instead of this song's own default. A genuine
    # mid-session song switch must still read as "song changed" (this
    # sentinel never equals a real sync_id) without being mistaken for that
    # cold-start case.
    session[LAST_BACKING_DEFAULTS_SONG_ID] = _MID_SESSION_SONG_RESET_SENTINEL
    session.pop("last_backing_bpm_song_id", None)
    session.pop(PENDING_BACKING_TRACK_BPM, None)
    session.pop(PENDING_BACKING_GROOVE, None)
    invalidate_backing_page_snapshots(session)
    reset_backing_meter_tracking(session_or_st)


def _set_bpm_tracking_ids(session_or_st: Any, sync_id: str, active_bpm: int) -> None:
    session = _session_state(session_or_st)
    session[LAST_BACKING_DEFAULTS_SONG_ID] = sync_id
    session["last_backing_bpm_song_id"] = sync_id
    session[LAST_BPM_SONG] = sync_id
    session[ACTIVE_PLAYBACK_SONG_ID_KEY] = sync_id
    session[ACTIVE_SONG_BPM_KEY] = int(active_bpm)
    session[BPM_WIDGET_KEY] = int(active_bpm)
    session["bpm"] = int(active_bpm)
    session[backing_bpm_slider_widget_key(sync_id)] = int(active_bpm)


def prime_active_song_bpm(
    st_like: Any,
    *,
    sync_id: str,
    active_song_bpm: int,
) -> None:
    """Apply song BPM immediately on selection (before any BPM widgets render)."""
    from .key_state import invalidate_backing_cache

    invalidate_backing_cache(st_like)
    invalidate_backing_page_snapshots(st_like)
    _set_bpm_tracking_ids(st_like, sync_id, active_song_bpm)


_CANONICAL_BACKING_ID_KEY = "_canonical_active_backing_song_id"


def _cloud_refresh_has_canonical_backing(st: Any) -> bool:
    """Hard refresh clears song trackers; canonical blob means same-song restore."""
    try:
        from backing_track_state import has_restored_backing_canonical

        return has_restored_backing_canonical(st.session_state)
    except ImportError:
        return False


def _seed_backing_from_canonical_on_cloud_refresh(
    st: Any,
    *,
    song_id: str,
    default_bpm: int,
    default_groove: str,
    song_data: dict[str, Any] | None = None,
    infer_fn: Callable[..., str] | None = None,
) -> tuple[int, str] | None:
    """Apply cloud-restored BPM/groove without treating missing tracker as song change."""
    try:
        from backing_track_state import backing_canonical_playback_seed
    except ImportError:
        return None
    canon_bpm, canon_groove = backing_canonical_playback_seed(st.session_state)
    if canon_bpm is None and not canon_groove:
        return None
    use_bpm = int(canon_bpm if canon_bpm is not None else default_bpm)
    use_groove = normalize_groove_label(
        canon_groove or default_groove,
        song_data=song_data,
        infer_fn=infer_fn,
    )
    _set_bpm_tracking_ids(st, song_id, use_bpm)
    st.session_state[LAST_PLAYBACK_GROOVE_SONG] = song_id
    st.session_state[BACKING_GROOVE_KEY] = use_groove
    st.session_state[_CANONICAL_BACKING_ID_KEY] = song_id
    return use_bpm, use_groove


def _play_session_belongs_to(session: Any, source_id: str) -> bool:
    """True when the live Backing play session was made on ``source_id`` (unknown identity counts as yes)."""
    try:
        from backing_play_session import get_backing_play_session

        bag = get_backing_play_session(session) or {}
    except ImportError:
        return True
    bag_id = str(bag.get("source_identity") or "").strip()
    sid = str(source_id or "").strip()
    if not bag_id or not sid:
        return True
    return bag_id == sid


def canonicalize_backing_defaults_for_song(
    st: Any,
    *,
    sync_id: str,
    active_song_bpm: int,
    active_song_groove: str,
    active_song_meter: str,
    force_reset: bool = False,
) -> dict[str, Any]:
    """Force-sync all backing widgets to the active song's defaults on song change.

    Runs **before** any backing widget renders. Single source of truth for the
    Backing Track page so the active-song-card BPM/style/meter always matches
    what the playback engine and chord-follow code consume.

    On song change (sync_id differs from the canonical tracker), this function:
      - Resets ``backing_track_bpm``, ``backing_groove_style``,
        ``backing_time_signature`` to song defaults.
      - Clears the meter override flag.
      - Resets the per-song BPM slider widget key.
      - Invalidates any cached backing audio + chord-follow timeline.
      - Drops page snapshots so back/forward navigation cannot restore stale values.

    Returns a dict with the canonical values and a ``did_reset`` flag.
    """
    from .key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache
    from .meter import normalize_time_signature
    from .meter_state import (
        BACKING_METER_KEY,
        BACKING_METER_OVERRIDE_KEY,
        LAST_BACKING_METER_SONG,
    )

    norm_bpm = int(active_song_bpm)
    norm_groove = normalize_groove_label(active_song_groove)
    norm_meter = normalize_time_signature(active_song_meter)

    try:
        from backing_context import active_creative_backing_context, backing_page_sync_id

        creative_ctx = active_creative_backing_context(st.session_state)
        if creative_ctx is not None:
            creative_sync_id = backing_page_sync_id(st.session_state, song_sync_id=sync_id)
            previous_id = st.session_state.get(_CANONICAL_BACKING_ID_KEY)
            did_reset = previous_id != creative_sync_id
            norm_bpm = int(creative_ctx.bpm or norm_bpm)
            norm_groove = normalize_groove_label(str(creative_ctx.style or creative_ctx.groove or norm_groove))
            if creative_ctx.meter:
                norm_meter = normalize_time_signature(str(creative_ctx.meter))
            if did_reset:
                keep_play_reset = False
                try:
                    from backing_play_session import (
                        backing_play_session_has_override,
                        effective_backing_play_overrides,
                        play_session_blocks_canonical_seed,
                    )
                    from backing_track_state import is_backing_user_dirty

                    keep_play_reset = bool(
                        play_session_blocks_canonical_seed(st.session_state)
                        or backing_play_session_has_override(st.session_state, "bpm")
                        or backing_play_session_has_override(st.session_state, "groove")
                        or backing_play_session_has_override(st.session_state, "meter")
                        or is_backing_user_dirty(st.session_state)
                    )
                    # Only knobs set on THIS source survive its arrival: a play session (or unsaved edit) left over
                    # from the previous song / jam carried its Feel and tempo onto the new one (user, 2026-11-30).
                    if keep_play_reset and not _play_session_belongs_to(st.session_state, creative_sync_id):
                        keep_play_reset = False
                except ImportError:
                    keep_play_reset = False
                invalidate_backing_cache(st)
                invalidate_backing_page_snapshots(st)
                if keep_play_reset:
                    # effective_* merges source defaults — only trust fields that
                    # are real play-session overrides; otherwise keep live widgets.
                    resolved = effective_backing_play_overrides(st.session_state)
                    if backing_play_session_has_override(st.session_state, "bpm"):
                        override_bpm = int(resolved.get("bpm") or 0)
                        if override_bpm > 0:
                            norm_bpm = override_bpm
                        else:
                            live_bpm = int(st.session_state.get(BPM_WIDGET_KEY) or 0)
                            if live_bpm > 0:
                                norm_bpm = live_bpm
                    else:
                        live_bpm = int(st.session_state.get(BPM_WIDGET_KEY) or 0)
                        if live_bpm > 0:
                            norm_bpm = live_bpm
                    if backing_play_session_has_override(st.session_state, "groove"):
                        live_groove = str(resolved.get("groove") or "").strip()
                    else:
                        live_groove = str(
                            st.session_state.get(BACKING_GROOVE_KEY)
                            or st.session_state.get("backing_groove_style")
                            or ""
                        ).strip()
                    if live_groove:
                        norm_groove = normalize_groove_label(live_groove)
                    if backing_play_session_has_override(st.session_state, "meter"):
                        live_meter = str(resolved.get("meter") or "").strip()
                    else:
                        live_meter = str(st.session_state.get(BACKING_METER_KEY) or "").strip()
                    if live_meter:
                        norm_meter = normalize_time_signature(live_meter)
                _set_bpm_tracking_ids(st, creative_sync_id, norm_bpm)
                st.session_state[LAST_PLAYBACK_GROOVE_SONG] = creative_sync_id
                st.session_state[BACKING_GROOVE_KEY] = norm_groove
                st.session_state[BACKING_METER_KEY] = norm_meter
                if not keep_play_reset:
                    st.session_state[BACKING_METER_OVERRIDE_KEY] = False
                else:
                    st.session_state[BACKING_METER_OVERRIDE_KEY] = bool(
                        resolved.get("meter_override") or live_meter
                    )
                st.session_state[LAST_BACKING_METER_SONG] = creative_sync_id
                st.session_state.pop(PENDING_BACKING_TRACK_BPM, None)
                st.session_state.pop(PENDING_BACKING_GROOVE, None)
                st.session_state[BACKING_NEEDS_REGEN] = False
                st.session_state[_CANONICAL_BACKING_ID_KEY] = creative_sync_id
                try:
                    from backing_track_state import BACKING_WIDGETS_SEEDED_KEY

                    if not keep_play_reset:
                        st.session_state.pop(BACKING_WIDGETS_SEEDED_KEY, None)
                except ImportError:
                    pass
                try:
                    from backing_track_state import reset_backing_playback_scope_to_full_song

                    if not keep_play_reset:
                        reset_backing_playback_scope_to_full_song(
                            st.session_state,
                            source="creative_backing_sync_id_change",
                        )
                except ImportError:
                    pass
            else:
                try:
                    from backing_play_session import (
                        backing_play_session_has_override,
                        effective_backing_play_overrides,
                        play_session_blocks_canonical_seed,
                    )
                    from backing_track_state import is_backing_user_dirty

                    keep_play = bool(
                        play_session_blocks_canonical_seed(st.session_state)
                        or backing_play_session_has_override(st.session_state, "bpm")
                        or backing_play_session_has_override(st.session_state, "groove")
                        or backing_play_session_has_override(st.session_state, "meter")
                        or is_backing_user_dirty(st.session_state)
                    )
                    if keep_play:
                        # Do not use effective_* defaults as "override" — that
                        # clobbers a live slider (e.g. 75) with source BPM (60).
                        resolved = effective_backing_play_overrides(st.session_state)
                        if backing_play_session_has_override(st.session_state, "bpm"):
                            override_bpm = int(resolved.get("bpm") or 0)
                            if override_bpm > 0:
                                norm_bpm = override_bpm
                            else:
                                norm_bpm = int(st.session_state.get(BPM_WIDGET_KEY, norm_bpm))
                        else:
                            live_bpm = int(st.session_state.get(BPM_WIDGET_KEY) or 0)
                            if live_bpm > 0:
                                norm_bpm = live_bpm
                        if backing_play_session_has_override(st.session_state, "groove"):
                            live_groove = str(resolved.get("groove") or "").strip()
                        else:
                            live_groove = str(
                                st.session_state.get(BACKING_GROOVE_KEY)
                                or st.session_state.get("backing_groove_style")
                                or ""
                            ).strip()
                        if live_groove:
                            norm_groove = normalize_groove_label(live_groove)
                        if backing_play_session_has_override(st.session_state, "meter"):
                            live_meter = str(resolved.get("meter") or "").strip()
                        else:
                            live_meter = str(st.session_state.get(BACKING_METER_KEY) or "").strip()
                        if live_meter:
                            norm_meter = normalize_time_signature(live_meter)
                        # Domain only — never touch slider widget key after it may exist.
                    # Same sync_id + no user dirty: do NOT reseal Current knobs from
                    # source every rerun — that locks catalog/style/meter/BPM edits.
                except ImportError:
                    norm_bpm = int(st.session_state.get(BPM_WIDGET_KEY, norm_bpm))
            # Only reseal Current BPM/feel on a true new source (did_reset).
            # Same-sync / same play-session reruns must leave live Current knobs alone —
            # writing source defaults every creative rerun locked Mission/SBI/Jam BPM.
            if did_reset:
                st.session_state[BPM_WIDGET_KEY] = norm_bpm
                st.session_state["backing_track_bpm"] = norm_bpm
                st.session_state["bpm"] = norm_bpm
                try:
                    st.session_state[backing_bpm_slider_widget_key(creative_sync_id)] = int(norm_bpm)
                except Exception:
                    pass
                keep_user_feel = False
                try:
                    from backing_play_session import play_session_blocks_canonical_seed
                    from backing_track_state import is_backing_user_dirty

                    keep_user_feel = bool(
                        is_backing_user_dirty(st.session_state)
                        or play_session_blocks_canonical_seed(st.session_state)
                    )
                except ImportError:
                    keep_user_feel = False
                if keep_user_feel:
                    live_groove = str(
                        st.session_state.get(BACKING_GROOVE_KEY)
                        or st.session_state.get("backing_groove_style")
                        or norm_groove
                    ).strip()
                    if live_groove:
                        norm_groove = normalize_groove_label(live_groove)
                        st.session_state[BACKING_GROOVE_KEY] = norm_groove
                        st.session_state["backing_groove_style"] = norm_groove
                    live_meter = str(st.session_state.get(BACKING_METER_KEY) or "").strip()
                    if live_meter:
                        norm_meter = normalize_time_signature(live_meter)
                        st.session_state[BACKING_METER_KEY] = norm_meter
                else:
                    st.session_state[BACKING_GROOVE_KEY] = norm_groove
                    st.session_state["backing_groove_style"] = norm_groove
                    st.session_state[BACKING_METER_KEY] = norm_meter
            else:
                # Same play session: Current domain wins for applied_* reporting.
                live_bpm = int(st.session_state.get(BPM_WIDGET_KEY) or st.session_state.get("backing_track_bpm") or 0)
                if live_bpm > 0:
                    norm_bpm = live_bpm
                live_groove = str(
                    st.session_state.get(BACKING_GROOVE_KEY)
                    or st.session_state.get("backing_groove_style")
                    or ""
                ).strip()
                if live_groove:
                    norm_groove = normalize_groove_label(live_groove)
                live_meter = str(st.session_state.get(BACKING_METER_KEY) or "").strip()
                if live_meter:
                    norm_meter = normalize_time_signature(live_meter)
            return {
                "sync_id": creative_sync_id,
                "active_song_bpm": int(active_song_bpm),
                "active_song_groove": normalize_groove_label(active_song_groove),
                "active_song_meter": norm_meter,
                "applied_bpm": norm_bpm,
                "applied_groove": str(
                    st.session_state.get(BACKING_GROOVE_KEY)
                    or st.session_state.get("backing_groove_style")
                    or norm_groove
                ),
                "applied_meter": str(st.session_state.get(BACKING_METER_KEY, norm_meter)),
                "did_reset": did_reset,
                "skipped_for_creative_context": True,
            }
    except ImportError:
        pass

    previous_id = st.session_state.get(_CANONICAL_BACKING_ID_KEY)
    did_reset = force_reset or previous_id != sync_id
    # A genuine saved meter override belongs to its song: remember it before the
    # reset below wipes it. First Backing render after a cold start / Load Last
    # Song has previous_id None and would otherwise erase a persisted override.
    _saved_meter_override = None
    _song_default_meter = norm_meter
    if did_reset:
        from .meter_state import capture_saved_meter_override

        _saved_meter_override = capture_saved_meter_override(st.session_state)
    if did_reset and previous_id is None and _cloud_refresh_has_canonical_backing(st):
        did_reset = False
        st.session_state[_CANONICAL_BACKING_ID_KEY] = sync_id
        try:
            from backing_track_state import prepare_backing_page

            prepare_backing_page(st.session_state)
        except ImportError:
            pass

    if did_reset:
        keep_play = False
        try:
            from backing_play_session import (
                backing_play_session_has_override,
                effective_backing_play_overrides,
                play_session_blocks_canonical_seed,
            )
            from backing_track_state import is_backing_user_dirty

            keep_play = bool(
                play_session_blocks_canonical_seed(st.session_state)
                or backing_play_session_has_override(st.session_state, "bpm")
                or backing_play_session_has_override(st.session_state, "groove")
                or backing_play_session_has_override(st.session_state, "meter")
                or backing_play_session_has_override(st.session_state, "scope")
                or backing_play_session_has_override(st.session_state, "multi_sections")
                or is_backing_user_dirty(st.session_state)
            )
        except ImportError:
            keep_play = False
        invalidate_backing_cache(st)
        invalidate_backing_page_snapshots(st)
        if keep_play:
            resolved = effective_backing_play_overrides(st.session_state)
            if backing_play_session_has_override(st.session_state, "bpm"):
                override_bpm = int(resolved.get("bpm") or 0)
                if override_bpm > 0:
                    norm_bpm = override_bpm
            if backing_play_session_has_override(st.session_state, "groove"):
                live_groove = str(resolved.get("groove") or "").strip()
                if live_groove:
                    norm_groove = normalize_groove_label(live_groove)
            if backing_play_session_has_override(st.session_state, "meter"):
                live_meter = str(resolved.get("meter") or "").strip()
                if live_meter:
                    norm_meter = normalize_time_signature(live_meter)
        _set_bpm_tracking_ids(st, sync_id, norm_bpm)
        st.session_state[LAST_PLAYBACK_GROOVE_SONG] = sync_id
        st.session_state[BACKING_GROOVE_KEY] = norm_groove
        st.session_state[BACKING_METER_KEY] = norm_meter
        if not keep_play:
            st.session_state[BACKING_METER_OVERRIDE_KEY] = False
        st.session_state[LAST_BACKING_METER_SONG] = sync_id
        # Wipe any pending tweaks left over from the previous song so they
        # cannot re-apply on the next rerun.
        st.session_state.pop(PENDING_BACKING_TRACK_BPM, None)
        st.session_state.pop(PENDING_BACKING_GROOVE, None)
        st.session_state[BACKING_NEEDS_REGEN] = False
        st.session_state[_CANONICAL_BACKING_ID_KEY] = sync_id
        try:
            from backing_track_state import BACKING_WIDGETS_SEEDED_KEY

            if not keep_play:
                st.session_state.pop(BACKING_WIDGETS_SEEDED_KEY, None)
        except ImportError:
            pass
        try:
            from backing_track_state import reset_backing_playback_scope_to_full_song

            try:
                from backing_source_navigation import practice_loop_scope_handoff_pending

                _loop_handoff = practice_loop_scope_handoff_pending(st.session_state)
            except ImportError:
                _loop_handoff = False
            # A Practice loop handoff queued this song's sections on the click itself (after its own song-change
            # start): Full song here would wipe them before the scope controls are built (user, 2026-11-27).
            if not keep_play and not _loop_handoff:
                reset_backing_playback_scope_to_full_song(
                    st.session_state,
                    source="catalog_song_change",
                    song_defaults={
                        "backing_track_bpm": norm_bpm,
                        "backing_groove_style": norm_groove,
                        "backing_time_signature": norm_meter,
                        "backing_time_signature_override": False,
                    },
                )
        except ImportError:
            pass
        st.session_state[BPM_WIDGET_KEY] = norm_bpm
        st.session_state["backing_track_bpm"] = norm_bpm
        st.session_state["bpm"] = norm_bpm
        try:
            st.session_state[backing_bpm_slider_widget_key(sync_id)] = int(norm_bpm)
        except Exception:
            pass
    else:
        live_bpm = int(st.session_state.get(BPM_WIDGET_KEY) or st.session_state.get("backing_track_bpm") or 0)
        try:
            from backing_play_session import current_backing_play_bpm

            slider_bpm = int(current_backing_play_bpm(st.session_state, default=0, sync_id=sync_id) or 0)
            source_default = int(normalize_backing_bpm(active_song_bpm) or 0)
            if slider_bpm > 0 and source_default and int(slider_bpm) != source_default:
                live_bpm = slider_bpm
                st.session_state[BPM_WIDGET_KEY] = slider_bpm
                st.session_state["backing_track_bpm"] = slider_bpm
                st.session_state["bpm"] = slider_bpm
            elif live_bpm > 0:
                pass
            elif slider_bpm > 0:
                live_bpm = slider_bpm
        except ImportError:
            pass
        if live_bpm > 0:
            norm_bpm = live_bpm

    if did_reset and _saved_meter_override:
        from .meter_state import restore_saved_meter_override

        # Only this song's own (tagged) override comes back; another song never
        # inherits it, and an untagged legacy flag cannot be told from an old-bug
        # leftover on a cold start, so it stays cleared here (first-load logic in
        # prepare_backing_meter_for_widget still honours it when it differs).
        if restore_saved_meter_override(
            st.session_state,
            _saved_meter_override,
            sync_id=sync_id,
            song_default_meter=_song_default_meter,
            untagged_ok=previous_id == sync_id,
        ):
            norm_meter = normalize_time_signature(st.session_state.get(BACKING_METER_KEY) or norm_meter)

    return {
        "sync_id": sync_id,
        "active_song_bpm": int(active_song_bpm),
        "active_song_groove": normalize_groove_label(active_song_groove),
        "active_song_meter": normalize_time_signature(active_song_meter),
        "applied_bpm": int(st.session_state.get(BPM_WIDGET_KEY, norm_bpm)),
        "applied_groove": str(st.session_state.get(BACKING_GROOVE_KEY, norm_groove)),
        "applied_meter": str(st.session_state.get(BACKING_METER_KEY, norm_meter)),
        "did_reset": did_reset,
    }


def default_groove_for_song(
    song_data: dict[str, Any] | None,
    *,
    infer_fn: Callable[..., str],
) -> str:
    """Resolve groove label from song metadata (extensions + genre)."""
    song_data = song_data or {}
    ext = song_data.get("extensions") or {}
    if ext.get("default_groove"):
        return normalize_groove_label(str(ext["default_groove"]), song_data=song_data, infer_fn=infer_fn)
    inferred = normalize_groove_label(infer_fn(song_data, "Auto"), song_data=song_data, infer_fn=infer_fn)
    # Song-specific evidence (composer / artist / title: Jobim, bossa, samba,
    # blues, ballad) outranks the genre map: genre Jazz used to make every
    # Jobim bossa a Jazz swing.
    if inferred in ("Bossa nova", "Blues groove", "Ballad"):
        return inferred
    genre = str(song_data.get("genre") or "")
    if genre == "Pop":
        return "Pop groove"
    if genre == "Rock":
        return "Rock groove"
    if genre == "Jazz":
        return "Jazz swing"
    if genre in ("Funk", "Soul"):
        return "Funk groove"
    return inferred


def normalize_groove_label(
    groove: str,
    *,
    song_data: dict[str, Any] | None = None,
    infer_fn: Callable[..., str] | None = None,
) -> str:
    """Map metadata / inferred labels to ``GROOVE_STYLE_CHOICES`` values.

    One mapping for every source (``groove_ids``): an exact groove id or engine label, then a named
    phrase decided as a whole ("Jazz Funk" is Funk, "Smooth Jazz" is not Jazz swing), then single
    style words. Unknown names fall back to Pop groove.
    """
    raw = str(groove or "").strip()
    if raw in GROOVE_STYLE_CHOICES:
        return raw
    if raw.lower() == "auto":
        if infer_fn and song_data is not None:
            return normalize_groove_label(infer_fn(song_data, "Auto"), song_data=song_data, infer_fn=infer_fn)
        return "Auto"
    from groove_ids import label_for_id, resolve_groove_id

    groove_id = resolve_groove_id(raw)
    if groove_id is None:
        return "Pop groove"
    return label_for_id(groove_id)  # Samba / Latin jazz follow MUSIC_LATIN_GROOVES (Bossa nova while off)


def apply_backing_defaults_for_song(
    st: Any,
    *,
    song_id: str,
    default_bpm: int,
    default_groove: str,
    song_data: dict[str, Any] | None = None,
    infer_fn: Callable[..., str] | None = None,
) -> tuple[int, str]:
    """
    When the active song changes, force backing BPM + groove to song defaults.
    Preserves manual tweaks when the song id is unchanged.
    """
    active_bpm = int(default_bpm)
    norm_groove = normalize_groove_label(
        default_groove,
        song_data=song_data,
        infer_fn=infer_fn,
    )
    pending_bpm = st.session_state.pop(PENDING_BACKING_TRACK_BPM, None)
    pending_groove = st.session_state.pop(PENDING_BACKING_GROOVE, None)
    song_changed = st.session_state.get(LAST_BACKING_DEFAULTS_SONG_ID) != song_id

    if song_changed and st.session_state.get(LAST_BACKING_DEFAULTS_SONG_ID) is None:
        seeded = _seed_backing_from_canonical_on_cloud_refresh(
            st,
            song_id=song_id,
            default_bpm=active_bpm,
            default_groove=norm_groove,
            song_data=song_data,
            infer_fn=infer_fn,
        )
        if seeded is not None:
            try:
                from backing_track_state import prepare_backing_page

                prepare_backing_page(st.session_state)
            except ImportError:
                pass
            return seeded

    if song_changed:
        from .key_state import invalidate_backing_cache

        keep_play = False
        try:
            from backing_play_session import (
                backing_play_session_has_override,
                effective_backing_play_overrides,
                play_session_blocks_canonical_seed,
            )
            from backing_track_state import is_backing_user_dirty

            keep_play = bool(
                play_session_blocks_canonical_seed(st.session_state)
                or backing_play_session_has_override(st.session_state, "bpm")
                or backing_play_session_has_override(st.session_state, "groove")
                or is_backing_user_dirty(st.session_state)
            )
        except ImportError:
            keep_play = False
        if keep_play:
            try:
                resolved = effective_backing_play_overrides(st.session_state)
                if backing_play_session_has_override(st.session_state, "bpm"):
                    ov = int(resolved.get("bpm") or 0)
                    if ov > 0:
                        active_bpm = ov
                live_groove = ""
                if backing_play_session_has_override(st.session_state, "groove"):
                    live_groove = str(resolved.get("groove") or "").strip()
                else:
                    live_groove = str(
                        st.session_state.get(BACKING_GROOVE_KEY)
                        or st.session_state.get("backing_groove_style")
                        or ""
                    ).strip()
                if live_groove:
                    norm_groove = normalize_groove_label(live_groove)
            except Exception:
                pass
            # Do not invalidate / reseal over dirty Current play-session knobs.
            st.session_state[BPM_WIDGET_KEY] = int(active_bpm)
            st.session_state["bpm"] = int(active_bpm)
            st.session_state["backing_track_bpm"] = int(active_bpm)
            st.session_state[BACKING_GROOVE_KEY] = norm_groove
            st.session_state["backing_groove_style"] = norm_groove
            st.session_state[LAST_BACKING_DEFAULTS_SONG_ID] = song_id
        else:
            invalidate_backing_cache(st)
            invalidate_backing_page_snapshots(st)
            try:
                from songs.practice_key_state import resolve_practice_source_pick, resolve_source_bpm_for_pick

                pick = resolve_practice_source_pick(st.session_state)
                if pick:
                    active_bpm = resolve_source_bpm_for_pick(
                        st.session_state,
                        pick,
                        default_bpm=active_bpm,
                    )
            except ImportError:
                pass
            _set_bpm_tracking_ids(st, song_id, active_bpm)
            st.session_state[LAST_PLAYBACK_GROOVE_SONG] = song_id
            st.session_state[BACKING_GROOVE_KEY] = norm_groove
    elif pending_bpm is not None:
        st.session_state[BPM_WIDGET_KEY] = int(pending_bpm)
        st.session_state[backing_bpm_slider_widget_key(song_id)] = int(pending_bpm)
    elif BPM_WIDGET_KEY not in st.session_state:
        _set_bpm_tracking_ids(st, song_id, active_bpm)

    if not song_changed:
        if pending_groove is not None:
            st.session_state[BACKING_GROOVE_KEY] = normalize_groove_label(
                str(pending_groove),
                song_data=song_data,
                infer_fn=infer_fn,
            )
        elif BACKING_GROOVE_KEY not in st.session_state:
            st.session_state[BACKING_GROOVE_KEY] = norm_groove
        elif (
            str(st.session_state.get(BACKING_GROOVE_KEY, "")) == "Auto"
            and norm_groove != "Auto"
        ):
            st.session_state[BACKING_GROOVE_KEY] = norm_groove

    bpm = int(st.session_state.get(BPM_WIDGET_KEY, active_bpm))
    groove = str(st.session_state.get(BACKING_GROOVE_KEY, norm_groove))
    if groove == "Auto" and norm_groove != "Auto":
        st.session_state[BACKING_GROOVE_KEY] = norm_groove
        groove = norm_groove
    return bpm, groove


def sync_backing_groove_before_widget(
    st: Any,
    song_id: str,
    default_groove: str,
) -> str:
    """Apply pending groove or song-change defaults before the groove widget exists."""
    pending = st.session_state.pop(PENDING_BACKING_GROOVE, None)
    song_changed = st.session_state.get(LAST_PLAYBACK_GROOVE_SONG) != song_id

    if song_changed:
        st.session_state[LAST_PLAYBACK_GROOVE_SONG] = song_id
        st.session_state[BACKING_GROOVE_KEY] = str(default_groove)
    elif pending is not None:
        st.session_state[BACKING_GROOVE_KEY] = pending
    elif BACKING_GROOVE_KEY not in st.session_state:
        st.session_state[BACKING_GROOVE_KEY] = default_groove

    return str(st.session_state[BACKING_GROOVE_KEY])


def request_backing_groove(st: Any, groove: str) -> None:
    st.session_state[PENDING_BACKING_GROOVE] = str(groove)


def playback_song_id(
    *,
    is_custom: bool,
    song_title: str,
    song_artist: str,
    custom_name: str = "",
    custom_revision: str = "",
) -> str:
    if is_custom:
        rev = custom_revision or custom_name or "custom"
        return f"cpl::{rev}"
    return f"cat::{song_title}::{song_artist}"


def sync_playback_defaults_for_active_song(
    st: Any,
    *,
    song_id: str,
    default_bpm: int,
    default_groove: str,
    song_data: dict[str, Any] | None = None,
    infer_fn: Callable[..., str] | None = None,
    pick_key: str = "",
    is_custom: bool = False,
) -> tuple[int, str]:
    """Sync BPM + groove when the active song changes; preserve manual tweaks otherwise."""
    try:
        from backing_musical_state import should_skip_regular_song_defaults

        # During a Karaoke set the transport belongs to Now Singing, whose
        # defaults the Backing page applies. This sync keys the shared
        # last-defaults id to Now Editing, so every run read as a song change
        # and invalidate_backing_cache deleted the entry's installed take.
        _karaoke_transport = False
        try:
            from backing_source_navigation import karaoke_owns_backing_transport

            _karaoke_transport = karaoke_owns_backing_transport(st.session_state)
        except ImportError:
            pass
        if not _karaoke_transport and str(st.session_state.get("studio_page") or "").strip().lower() not in {
            "backing",
            "creative",
        }:
            # Off Backing / Creative (where the jam itself is shown) the active song is the context. While a jam / SBI / Mission still holds Backing's shared
            # transport keys they are THAT session's tempo and feel: reading them here gave Practice the Generator
            # jam's 112 BPM over Blue Bossa (browser QA 2026-11-30). Answer from the song only and leave the shared
            # keys alone, so the jam finds its own tempo again when Backing returns to it.
            try:
                from song_visit_bpm import active_song_own_bpm, backing_tempo_is_a_workflows

                if backing_tempo_is_a_workflows(st.session_state):
                    own_default = canonical_active_song_bpm(song_data) if song_data else int(default_bpm)
                    bpm = int(active_song_own_bpm(st.session_state, own_default) or own_default or default_bpm)
                    groove = normalize_groove_label(default_groove, song_data=song_data, infer_fn=infer_fn)
                    if PRACTICE_GROOVE_KEY not in st.session_state:
                        st.session_state[PRACTICE_GROOVE_KEY] = groove
                    return bpm, groove
            except ImportError:
                pass
        if _karaoke_transport or should_skip_regular_song_defaults(st.session_state):
            bpm = int(st.session_state.get("backing_track_bpm") or default_bpm)
            groove = str(
                st.session_state.get("backing_groove_style")
                or st.session_state.get("practice_groove_style")
                or default_groove
            )
            return bpm, groove
    except ImportError:
        pass
    active_bpm = canonical_active_song_bpm(song_data) if song_data else int(default_bpm)
    sync_id = active_song_sync_id(
        pick_key=pick_key,
        playback_song_id=song_id,
        is_custom=is_custom,
    )
    bpm, groove = apply_backing_defaults_for_song(
        st,
        song_id=sync_id,
        default_bpm=active_bpm,
        default_groove=default_groove,
        song_data=song_data,
        infer_fn=infer_fn,
    )
    if st.session_state.get(LAST_BACKING_DEFAULTS_SONG_ID) == sync_id:
        if PRACTICE_GROOVE_KEY not in st.session_state:
            seeded = False
            try:
                from practice_state import canonical_practice_filters, normalize_practice_groove

                canonical = canonical_practice_filters(st.session_state) or {}
                canon_groove = normalize_practice_groove(canonical.get("practice_groove_style"))
                if canon_groove:
                    st.session_state[PRACTICE_GROOVE_KEY] = canon_groove
                    seeded = True
            except ImportError:
                pass
            if not seeded:
                st.session_state[PRACTICE_GROOVE_KEY] = groove
        if BACKING_GROOVE_KEY not in st.session_state:
            seeded = False
            try:
                from backing_track_state import canonical_backing_filters, normalize_backing_groove

                canonical = canonical_backing_filters(st.session_state) or {}
                canon_groove = normalize_backing_groove(canonical.get("backing_groove_style"))
                if canon_groove:
                    st.session_state[BACKING_GROOVE_KEY] = canon_groove
                    seeded = True
            except ImportError:
                pass
            if not seeded:
                st.session_state[BACKING_GROOVE_KEY] = groove
    return bpm, groove


# Backward-compatible aliases (older import names / docs).
apply_backing_bpm_defaults = apply_backing_defaults_for_song
apply_song_bpm_defaults = sync_playback_defaults_for_active_song
sync_backing_bpm_from_song = sync_playback_defaults_for_active_song
get_song_default_bpm = canonical_active_song_bpm
get_song_default_groove = default_groove_for_song
normalize_groove_style = normalize_groove_label


def get_song_default_meter(
    song_data: dict[str, Any] | None,
    sections: dict[str, list[str]] | None = None,
) -> str:
    """Active-song default meter — matches ``songs.meter.default_time_signature_for_record``."""
    from .meter import default_time_signature_for_record

    return default_time_signature_for_record(song_data or {}, sections or {})


def sync_backing_defaults_from_song(
    st: Any,
    *,
    sync_id: str,
    active_song_bpm: int,
    active_song_groove: str,
    active_song_meter: str,
) -> dict[str, Any]:
    """Force-sync BPM, groove, and meter to song defaults on song change.

    Thin alias for :func:`canonicalize_backing_defaults_for_song` so consumers
    that imported the older docs/scaffold name keep working.
    """
    return canonicalize_backing_defaults_for_song(
        st,
        sync_id=sync_id,
        active_song_bpm=active_song_bpm,
        active_song_groove=active_song_groove,
        active_song_meter=active_song_meter,
    )


def apply_backing_song_defaults_if_needed(
    st: Any,
    *,
    sync_id: str,
    active_song_bpm: int,
    active_song_groove: str,
    active_song_meter: str,
) -> dict[str, Any]:
    """Alias for :func:`canonicalize_backing_defaults_for_song` (idempotent)."""
    return canonicalize_backing_defaults_for_song(
        st,
        sync_id=sync_id,
        active_song_bpm=active_song_bpm,
        active_song_groove=active_song_groove,
        active_song_meter=active_song_meter,
    )


def invalidate_backing_audio_if_defaults_change(
    st: Any,
    *,
    sync_id: str,
    active_song_bpm: int,
    active_song_groove: str,
    active_song_meter: str,
) -> bool:
    """Drop cached backing audio when the active song's defaults shifted.

    Returns ``True`` if a reset actually fired (i.e. the active song changed).
    Implemented on top of :func:`canonicalize_backing_defaults_for_song`, which
    already invalidates audio + page snapshots whenever ``sync_id`` differs
    from the canonical tracker.
    """
    result = canonicalize_backing_defaults_for_song(
        st,
        sync_id=sync_id,
        active_song_bpm=active_song_bpm,
        active_song_groove=active_song_groove,
        active_song_meter=active_song_meter,
    )
    return bool(result.get("did_reset"))


__all__ = [
    "ACTIVE_PLAYBACK_SONG_ID_KEY",
    "ACTIVE_SONG_BPM_KEY",
    "BACKING_GROOVE_KEY",
    "BPM_WIDGET_KEY",
    "GROOVE_STYLE_CHOICES",
    "LAST_BACKING_DEFAULTS_SONG_ID",
    "LAST_BPM_DEFAULTS_SONG_ID",
    "LAST_BPM_SONG",
    "LAST_PLAYBACK_GROOVE_SONG",
    "PENDING_BACKING_GROOVE",
    "PENDING_BACKING_TRACK_BPM",
    "PRACTICE_GROOVE_KEY",
    "BACKING_BPM_MAX",
    "BACKING_BPM_MIN",
    "active_song_sync_id",
    "resolve_active_bpm_sync_id",
    "apply_backing_bpm_defaults",
    "apply_backing_defaults_for_song",
    "apply_backing_song_defaults_if_needed",
    "apply_song_bpm_defaults",
    "backing_bpm_slider_widget_key",
    "resolve_backing_bpm_for_slider",
    "seed_backing_bpm_slider_before_widget",
    "sync_backing_bpm_from_slider",
    "canonical_active_song_bpm",
    "canonicalize_backing_defaults_for_song",
    "default_bpm_for_song_data",
    "default_groove_for_song",
    "get_song_default_bpm",
    "get_song_default_groove",
    "get_song_default_meter",
    "invalidate_backing_audio_if_defaults_change",
    "invalidate_backing_page_snapshots",
    "normalize_backing_bpm",
    "normalize_groove_label",
    "normalize_groove_style",
    "playback_song_id",
    "prime_active_song_bpm",
    "request_backing_groove",
    "reset_playback_song_tracking",
    "sync_backing_bpm_from_song",
    "sync_backing_defaults_from_song",
    "sync_backing_groove_before_widget",
    "sync_playback_defaults_for_active_song",
]
