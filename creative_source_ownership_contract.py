"""Creative / Backing source ownership contract (Pass 8+ human acceptance).

Separate owners — never mix title / chords / Practice Key across these:

1. GLOBAL_ACTIVE_SOURCE — catalog or custom after explicit activate
2. LAST_CUSTOM_SOURCE — last custom progression worked with (Custom page / SBI Custom)
3. SBI_SELECTED_SOURCE_TYPE — Active Source vs Custom Progression tab (survives refresh)
4. GENERATED_JAM_STATE / ENTRY_STYLE_JAM_STATE — independent Creative workspaces
5. CURRENT_BACKING_HANDOFF + temporary Backing play overrides

A refresh is not a source activation. Creative navigation is not activation.
Only explicit Set-as-Active / catalog pick commit activates Global Active Source.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from typing import Any


def _session_map(session: Any) -> Any:
    """Accept Streamlit SessionState as well as plain dicts."""
    if session is None:
        return {}
    if isinstance(session, Mapping):
        return session
    if hasattr(session, "get") and hasattr(session, "__getitem__"):
        return session
    return {}

# Session keys (contract names)
GLOBAL_ACTIVE_SOURCE_KIND_KEY = "active_music_source"
LAST_CUSTOM_STATE_KEY = "_last_custom_song_state"
SBI_SELECTED_SOURCE_TYPE_KEY = "sbi_preview_source"
BACKING_HANDOFF_SOURCE_KEY = "_backing_explicit_handoff_source"


@dataclass(frozen=True)
class CreativeSourceSnapshot:
    """One coherent Creative source — title, key, chords must agree."""

    source_kind: str  # catalog | custom | mission | song_improv | entry_jam
    source_id: str
    title: str
    practice_key: str
    original_key: str = ""
    sections: dict[str, list[str]] = field(default_factory=dict)
    chords: tuple[str, ...] = ()
    owner: str = ""  # which contract bucket produced this


def resolve_global_active_snapshot(session: dict[str, Any]) -> CreativeSourceSnapshot | None:
    """Global Active Source — Songs / Practice / Missions / Motif / SBI Active."""
    try:
        from songs.music_source import (
            SOURCE_CUSTOM,
            custom_progression_is_active,
            is_custom_progression,
        )
    except ImportError:
        return None

    if custom_progression_is_active(session) or is_custom_progression(session):
        return _snapshot_from_custom(session, owner="global_active_custom")
    return _snapshot_from_catalog(session, owner="global_active_catalog")


def resolve_last_custom_snapshot(session: dict[str, Any]) -> CreativeSourceSnapshot | None:
    """Last Custom Source — Custom page and SBI → Custom Progression.

    LAST_CUSTOM identity memory outranks a blank/default live CPL ("My Progression").
    Live CPL wins only when it is a genuinely named Custom with material.
    """
    raw = session.get(LAST_CUSTOM_STATE_KEY)
    remembered = _snapshot_from_last_custom_raw(raw, owner="last_custom_snapshot")
    live = _snapshot_from_custom(session, owner="last_custom_live")
    live_generic = bool(
        live is not None
        and str(live.title or "").strip() in GENERIC_CUSTOM_TITLES
    )
    remembered_named = bool(
        remembered is not None
        and str(remembered.title or "").strip() not in GENERIC_CUSTOM_TITLES
    )
    # LAST_CUSTOM Trial Song outranks a chord-bearing My Progression shell.
    if live_generic and remembered_named:
        return remembered
    if live is not None and _custom_snapshot_is_substantive(live):
        if remembered is None or live.source_id == remembered.source_id or live.title == remembered.title:
            return live
        if live.chords and not live_generic:
            return live
    if remembered is not None:
        return remembered
    if live is not None and live.source_id:
        return live
    return None


GENERIC_CUSTOM_TITLES = frozenset(
    {"", "My Progression", "My progression", "Custom", "Custom Progression"}
)


def resolve_custom_saved_original_key(
    session: dict[str, Any] | None,
    active: dict[str, Any] | None = None,
) -> str:
    """Saved Custom Original Key — never concert PK, Perfect, or a generic C shell.

    FIRST incorrect field when Trial Song shows ``orig. C``: this helper must
    return the remembered Custom song's ``original_key_center`` (D), not
    ``written_home_key``, catalog Perfect/Shape, or a blank My Progression shell.

    When live CPL / snap were remount-clobbered to C but ``selected_song.key`` or
    ``custom_home_key`` still hold D, prefer that non-C Custom evidence.
    """
    ss = _session_map(session)
    try:
        from songs.music_source import heal_last_custom_from_library

        heal_last_custom_from_library(ss)
    except Exception:
        pass
    live = active if isinstance(active, dict) else None
    if live is None:
        try:
            from custom_progression_lab import CPL_ACTIVE_KEY, ensure_original_structure

            live = ensure_original_structure(_acs(ss, CPL_ACTIVE_KEY) or {})
        except Exception:
            live = {}
    live_title = str((live or {}).get("name") or "").strip()
    live_orig = ""
    try:
        from songs.music_source import custom_original_key

        live_orig = str(custom_original_key(live) or (live or {}).get("original_key_center") or "").strip()
    except Exception:
        live_orig = str((live or {}).get("original_key_center") or "").strip()
    widget_orig = str(ss.get("cpl_original_key") or "").strip()
    # Only evidence about THIS song may repair its key: the editor, the last Custom song and the Backing context can all
    # hold another one, whose key would be applied to this song's chords (a song in C then played a step away). An untitled
    # shell is nobody's song: it still takes the remembered song's key below.
    live_id = "" if live_title in GENERIC_CUSTOM_TITLES else str((live or {}).get("id") or "").strip()

    def _other_song(pick: Any) -> bool:
        token = str(pick or "").strip()
        return bool(live_id) and token.startswith("custom::") and token != f"custom::{live_id}"

    if live_id and str(ss.get("_cpl_widget_owner_id") or live_id).strip() != live_id:
        widget_orig = ""
    if live_id and live_orig in {"C", "C major"} and widget_orig in {"", "C", "C major"}:
        # The saved song itself says C: a real C, not the default of an empty control.
        for blob in (ss.get("cpl_saved_progressions") or {}).values():
            if isinstance(blob, dict) and str(blob.get("id") or "").strip() == live_id:
                if str(blob.get("original_key_center") or "").strip() in {"C", "C major"}:
                    return live_orig
    remembered = resolve_last_custom_snapshot(ss)
    if remembered is not None and _other_song(getattr(remembered, "source_id", "")):
        remembered = None
    snap_orig = str(getattr(remembered, "original_key", "") or "").strip() if remembered else ""
    snap_title = str(getattr(remembered, "title", "") or "").strip() if remembered else ""
    generic = live_title in GENERIC_CUSTOM_TITLES or not live_title
    remount = {"", "C", "C major"}

    def _non_remount(token: str) -> str:
        t = str(token or "").strip()
        return t if t and t not in remount else ""

    if widget_orig and widget_orig not in remount and live_orig in remount:
        live_orig = widget_orig

    sel_orig = ""
    raw_home = ""
    home_meta = ""
    try:
        from songs.state import SELECTED_SONG_STATE_KEY

        sel = ss.get(SELECTED_SONG_STATE_KEY)
        if isinstance(sel, dict):
            pick = str(
                sel.get("pick_key") or ss.get("active_catalog_pick_key") or ""
            ).strip()
            if not _other_song(pick) and (pick.startswith("custom::") or str(sel.get("source") or "").lower() == "custom"):
                sel_orig = _non_remount(str(sel.get("key") or ""))
    except Exception:
        sel_orig = ""
    try:
        raw = ss.get(LAST_CUSTOM_STATE_KEY)
        if isinstance(raw, dict) and not _other_song(raw.get("pick_key")):
            raw_home = _non_remount(str(raw.get("custom_home_key") or ""))
    except Exception:
        raw_home = ""
    try:
        from active_song_state import ACTIVE_SONG_STATE_KEY

        meta = ss.get(ACTIVE_SONG_STATE_KEY)
        if isinstance(meta, dict) and not _other_song(meta.get("pick_key")):
            home_meta = _non_remount(str(meta.get("custom_home_key") or ""))
    except Exception:
        home_meta = ""

    healed = _non_remount(snap_orig) or raw_home or home_meta or sel_orig

    # Nested SBI Custom / Custom Backing may already seal Trial Song D on the
    # backing context while live CPL + LAST_CUSTOM were remount-clobbered to C.
    ctx_orig = ""
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(ss)
        src = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
        bound = (
            str(
                getattr(ctx, "bound_pick_key", "")
                or getattr(ctx, "active_song_id", "")
                or ""
            ).strip()
            if ctx is not None
            else ""
        )
        kind = str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() if ctx else ""
        custom_bound = (
            src == "custom_progression"
            or (src == "song_improv" and (kind == "custom" or bound.startswith("custom::")))
        )
        if custom_bound and not _other_song(bound):
            # Original Key only — never concert/Practice Key (PK D must not
            # masquerade as saved orig D when the blob is still C).
            ctx_orig = _non_remount(str(getattr(ctx, "original_key", "") or getattr(ctx, "key", "") or ""))
    except Exception:
        ctx_orig = ""
    if not healed and ctx_orig:
        healed = ctx_orig

    # Named live Original Key beats a matching-title snapshot whose home was
    # inferred (written_home_key C) or copied from a generic shell — except a
    # remounted C widget / clobber must not beat saved Trial Song D.
    if live_title and live_title not in GENERIC_CUSTOM_TITLES and live_orig:
        if live_orig in remount and healed:
            if not snap_title or snap_title == live_title or sel_orig or raw_home or home_meta or ctx_orig:
                return healed
        return live_orig
    if generic and healed:
        return healed
    if snap_title and live_title and snap_title == live_title and _non_remount(snap_orig):
        return snap_orig
    if healed:
        return healed
    lib_orig = ""
    saved = ss.get("cpl_saved_progressions")
    if isinstance(saved, dict):
        for name, blob in saved.items():
            if not isinstance(blob, dict):
                continue
            title = str(blob.get("name") or name or "").strip()
            if not title or title in GENERIC_CUSTOM_TITLES:
                continue
            cand = _non_remount(str(blob.get("original_key_center") or ""))
            if cand:
                lib_orig = cand
                break
    return live_orig or ctx_orig or lib_orig or "C"


def resolve_custom_song_display_title(
    session: dict[str, Any] | None,
    *,
    fallback: str = "My Progression",
) -> str:
    """Saved Custom song title. 'My Progression' only when there is no real name."""
    ss = _session_map(session)
    try:
        from songs.music_source import heal_last_custom_from_library

        heal_last_custom_from_library(ss)
    except Exception:
        pass
    live = _snapshot_from_custom(ss, owner="custom_display_live")
    live_title = str(getattr(live, "title", "") or "").strip()
    if live_title and live_title not in GENERIC_CUSTOM_TITLES:
        return live_title
    remembered = resolve_last_custom_snapshot(ss)
    remembered_title = str(getattr(remembered, "title", "") or "").strip()
    if remembered_title and remembered_title not in GENERIC_CUSTOM_TITLES:
        return remembered_title
    saved = ss.get("cpl_saved_progressions")
    if isinstance(saved, dict):
        for name, blob in saved.items():
            title = str((blob or {}).get("name") if isinstance(blob, dict) else name or "").strip() or str(name).strip()
            if title and title not in GENERIC_CUSTOM_TITLES:
                return title
    return live_title or str(fallback or "My Progression").strip() or "My Progression"


def _custom_snapshot_is_substantive(snap: CreativeSourceSnapshot) -> bool:
    title = str(snap.title or "").strip()
    if not title or title in {"My Progression", "My progression"}:
        return bool(snap.chords)
    return True


def _snapshot_from_last_custom_raw(
    raw: Any, *, owner: str
) -> CreativeSourceSnapshot | None:
    if not isinstance(raw, dict):
        return None
    active = raw.get("active") if isinstance(raw.get("active"), dict) else None
    if active is not None:
        try:
            from songs.music_source import custom_pick_key_for
        except ImportError:
            custom_pick_key_for = None  # type: ignore[assignment]
        try:
            pick = custom_pick_key_for(active) if custom_pick_key_for else ""
        except Exception:
            pick = str(raw.get("pick_key") or "").strip()
        pick = str(pick or "").strip() or "custom::unknown"
        try:
            # Saved Original Key is authoritative. Do not use written_home_key
            # inference (that can report C for a Trial Song whose original is D).
            from songs.music_source import custom_original_key as _custom_orig

            home = str(
                _custom_orig(active)
                or active.get("original_key_center")
                or raw.get("custom_home_key")
                or "C"
            ).strip() or "C"
        except Exception:
            home = str(active.get("original_key_center") or raw.get("custom_home_key") or "C").strip() or "C"
        title = str(active.get("name") or raw.get("name") or "My Progression").strip() or "My Progression"
        sections: dict[str, list[str]] = {}
        raw_secs = active.get("original_sections") or active.get("sections")
        if isinstance(raw_secs, dict):
            for name, chs in raw_secs.items():
                if not isinstance(chs, list):
                    continue
                cleaned: list[str] = []
                for c in chs:
                    if isinstance(c, dict):
                        sym = str(c.get("chord") or c.get("symbol") or "").strip()
                    else:
                        sym = str(c or "").strip()
                    if sym:
                        cleaned.append(sym)
                if cleaned:
                    sections[str(name)] = cleaned
        practice = str(raw.get("display_key") or home).strip() or home
        return CreativeSourceSnapshot(
            source_kind="custom",
            source_id=pick,
            title=title,
            practice_key=practice,
            original_key=home,
            sections=sections,
            chords=_flatten_chords(sections),
            owner=owner,
        )
    pick = str(raw.get("pick_key") or "").strip()
    title = str(
        (raw.get("selected_song") or {}).get("title")
        or raw.get("custom_progression_name")
        or raw.get("name")
        or ""
    ).strip()
    key = str(raw.get("display_key") or raw.get("custom_home_key") or "C").strip() or "C"
    if not pick and not title:
        return None
    return CreativeSourceSnapshot(
        source_kind="custom",
        source_id=pick or "custom::unknown",
        title=title or "My Progression",
        practice_key=key,
        original_key=str(raw.get("custom_home_key") or key).strip() or key,
        owner=owner,
    )



def resolve_sbi_snapshot(session: dict[str, Any]) -> CreativeSourceSnapshot | None:
    """SBI view: Active Source mirrors Global; Custom mirrors Last Custom."""
    try:
        from source_session_state import get_sbi_preview_source

        preview = get_sbi_preview_source(session)
    except ImportError:
        preview = str(session.get(SBI_SELECTED_SOURCE_TYPE_KEY) or "Active song").strip()
    if preview == "Custom progression":
        return resolve_last_custom_snapshot(session)
    return resolve_global_active_snapshot(session)


def resolve_creative_tool_snapshot(session: dict[str, Any]) -> CreativeSourceSnapshot | None:
    """Missions / Motif / Harmony — always Global Active Source."""
    return resolve_global_active_snapshot(session)


def snapshots_coherent(a: CreativeSourceSnapshot | None, b: CreativeSourceSnapshot | None) -> bool:
    if a is None or b is None:
        return a is b
    return (
        a.source_kind == b.source_kind
        and a.source_id == b.source_id
        and a.title == b.title
        and a.practice_key == b.practice_key
    )


def assert_creative_surfaces_coherent(session: dict[str, Any]) -> dict[str, Any]:
    """Diagnostics for harness: title / key / source must not diverge."""
    global_snap = resolve_global_active_snapshot(session)
    sbi = resolve_sbi_snapshot(session)
    return {
        "global": global_snap,
        "sbi": sbi,
        "coherent_with_sbi_active": (
            True
            if str(session.get(SBI_SELECTED_SOURCE_TYPE_KEY) or "") == "Custom progression"
            else snapshots_coherent(global_snap, sbi)
        ),
    }


def stamp_explicit_backing_handoff(session: dict[str, Any], source: str) -> None:
    """Explicit Creative → Backing handoff must outrank ordinary restore."""
    session[BACKING_HANDOFF_SOURCE_KEY] = str(source or "").strip()
    session["_backing_explicit_handoff_epoch"] = int(session.get("_backing_explicit_handoff_epoch") or 0) + 1


def consume_explicit_backing_handoff(session: dict[str, Any]) -> str:
    return str(session.get(BACKING_HANDOFF_SOURCE_KEY) or "").strip()


def clear_explicit_backing_handoff(session: dict[str, Any]) -> None:
    session.pop(BACKING_HANDOFF_SOURCE_KEY, None)


def _snapshot_from_catalog(session: dict[str, Any], *, owner: str) -> CreativeSourceSnapshot | None:
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
    if not pick and sel:
        pick = str(sel.get("pick_key") or "").strip()
    if not pick or pick.startswith("custom::"):
        return None
    title = str(sel.get("title") or session.get("song") or session.get("active_song_title") or "").strip()
    original = str(sel.get("key") or "").strip() or "C"
    practice = original
    try:
        from songs.practice_key_state import get_practice_concert_key

        practice = str(get_practice_concert_key(session, pick) or session.get("display_key") or original).strip() or original
    except ImportError:
        practice = str(session.get("display_key") or original).strip() or original
    sections = _sections_from_session(session)
    chords = _flatten_chords(sections)
    return CreativeSourceSnapshot(
        source_kind="catalog",
        source_id=pick,
        title=title or "Catalog song",
        practice_key=practice,
        original_key=original,
        sections=sections,
        chords=chords,
        owner=owner,
    )


def _snapshot_from_custom(session: dict[str, Any], *, owner: str) -> CreativeSourceSnapshot | None:
    try:
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            default_active_progression,
            ensure_original_structure,
        )
        from songs.music_source import custom_original_key, custom_pick_key_for
    except ImportError:
        return None
    active = ensure_original_structure(_acs(session, CPL_ACTIVE_KEY) or default_active_progression())
    pick = custom_pick_key_for(active)
    home = str(
        custom_original_key(active) or active.get("original_key_center") or "C"
    ).strip() or "C"
    practice = home
    try:
        from songs.practice_key_state import get_practice_concert_key

        practice = str(get_practice_concert_key(session, pick, default=home) or home).strip() or home
    except ImportError:
        practice = str(session.get("display_key") or home).strip() or home
    title = str(active.get("name") or "My Progression").strip() or "My Progression"
    sections: dict[str, list[str]] = {}
    raw_secs = active.get("sections")
    if isinstance(raw_secs, dict):
        for name, chs in raw_secs.items():
            if isinstance(chs, list):
                sections[str(name)] = [str(c) for c in chs if str(c).strip()]
    return CreativeSourceSnapshot(
        source_kind="custom",
        source_id=pick,
        title=title,
        practice_key=practice,
        original_key=home,
        sections=sections,
        chords=_flatten_chords(sections),
        owner=owner,
    )


def _sections_from_session(session: dict[str, Any]) -> dict[str, list[str]]:
    for key in ("improv_song_concert_sections", "home_sections"):
        raw = session.get(key)
        if isinstance(raw, dict) and raw:
            return {
                str(n): [str(c) for c in chs if str(c).strip()]
                for n, chs in raw.items()
                if isinstance(chs, list)
            }
    return {}


def _flatten_chords(sections: dict[str, list[str]]) -> tuple[str, ...]:
    out: list[str] = []
    for chs in sections.values():
        out.extend(chs)
    return tuple(out)


def _acs(session, key="cpl_active_progression"):
    """The ACTIVE Custom song (not the one only loaded in the Custom editor)."""
    try:
        from songs.music_source import active_custom_progression

        return active_custom_progression(session, key)
    except Exception:
        return session.get(key)
