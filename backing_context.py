"""Canonical backing context — metadata + handoff driver for Backing Track.

Does not replace ``backing_track_state`` (canonical backing blob). Phase 1: build,
validate, invalidate, and signature helpers only — no page wiring yet.
"""

from __future__ import annotations

from active_custom_slot import on_active_custom_song

import copy
import hashlib
import json
import uuid
from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

BACKING_CONTEXT_KEY = "backing_context"
NESTED_CUSTOM_SBI_BACKING_KEY = "_nested_custom_sbi_backing"
BACKING_SESSION_LAUNCH_ID_BLOB_KEY = "backing_session_launch_id"
PENDING_BACKING_CONTEXT_APPLY = "_pending_backing_context_apply"
BACKING_CTX_TRANSPORT_APPLIED_SIG = "_backing_ctx_transport_applied_sig"
_CREATIVE_RETURN_ROUTE_ARG_UNSET: Any = object()

BackingSource = Literal[
    "regular_song",
    "entry_jam",
    "mission",
    "custom_progression",
    "composition_song",
    "song_improv",
]

_SOURCE_LABELS: dict[BackingSource, str] = {
    "regular_song": "Catalog song",
    "entry_jam": "Entry & Jam",
    "mission": "Mission",
    "custom_progression": "Custom progression",
    "composition_song": "Composition song",
    "song_improv": "Song-Based Improvisation",
}


def _catalog_groove_label_leak(label: str, style: str) -> bool:
    g = str(label or "").strip().lower()
    st = str(style or "").strip().lower()
    if not g:
        return False
    if "jewish" in g and "jewish" not in st:
        return True
    return g in {"jewish ballad", "jewish hora", "jewish groove"} and g not in st


def _entry_jam_rhythm_groove_label(style: str, snap_groove: str = "") -> str:
    """Rhythm feel for UI — not catalog default_groove or play-intensity labels."""
    groove = str(snap_groove or "").strip()
    if groove and _catalog_groove_label_leak(groove, style):
        groove = ""
    try:
        from backing_musical_profile import normalize_backing_play_intensity

        if groove and normalize_backing_play_intensity(groove).lower() == groove.lower():
            if groove.lower() in {"light", "medium", "heavy"}:
                groove = ""
    except ImportError:
        pass
    if not groove:
        try:
            from backing_style_recipes import resolve_feel_for_style

            groove = str(resolve_feel_for_style(style, "") or "").strip()
        except ImportError:
            groove = ""
    if groove and _catalog_groove_label_leak(groove, style):
        return ""
    return groove

# Source identity only — never include editable play-session knobs (BPM, style,
# meter, sections) or player-facing Practice/Shape projection fields. Changing an
# override must not look like a new Backing source.
_SIGNATURE_FIELDS = (
    "source",
    "bound_pick_key",
    "active_song_id",
    "mission_id",
    "jam_id",
    # A generated jam's instance identity. When present it replaces jam_id, which is re-minted whenever the context
    # is rebuilt (a Feel change did that) and so made one jam look like a new one (Backing state v2, 2026-12-04).
    "generation_id",
    "entry_mode",
    "custom_revision_id",
    # Generated recipe identity when jam_id is empty (Style Jam / Jam Generator).
    "mood",
    "difficulty",
)


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


@dataclass
class BackingContext:
    source: BackingSource
    source_label: str
    active_song_id: str
    song_title: str
    key: str
    display_key: str
    concert_key: str
    bpm: int
    style: str
    groove: str
    section: str | None = None
    sections: list[str] = field(default_factory=list)
    scope: str = "Full song"
    loops: int = 2
    progression: list[str] = field(default_factory=list)
    progression_label: str = ""
    duration_bars: int | None = None
    loop: bool = True
    mission_id: str | None = None
    jam_id: str | None = None
    entry_mode: str | None = None
    custom_revision_id: str | None = None
    mode_label: str = ""
    mood: str = ""
    groove_intensity: str = ""
    difficulty: str = ""
    meter: str = "4/4"
    chart_display_key: str = ""
    section_labels: list[str] = field(default_factory=list)
    created_at: str = ""
    updated_at: str = ""
    source_signature: str = ""
    bound_pick_key: str = ""
    sbi_source_owner: str = ""
    sbi_material_kind: str = ""
    # Generated jams only: Jam Session Generator's band ("" = Style Jam's default band).
    ensemble: str = ""
    # Generated jams only: the sealed jam this context was built from (GeneratedWorkflowArtifactSnapshot dict:
    # session identity, full section map, settings). The Backing context is persisted on every save; the
    # jam's own workflow record and sealed snapshot are not always, so a reload restores them from here.
    sealed_jam_snapshot: dict[str, Any] = field(default_factory=dict)
    # Generated jams only: the jam instance's immutable identity (one per Generate press; Backing state v2,
    # user 2026-12-04). Feel / BPM / meter edits never change it; "" for a legacy jam saved before it existed.
    generation_id: str = ""

    def __post_init__(self) -> None:
        if not self.source_label:
            self.source_label = _SOURCE_LABELS.get(self.source, self.source.replace("_", " ").title())
        if not self.created_at:
            self.created_at = utc_now_iso()
        if not self.updated_at:
            self.updated_at = self.created_at
        if not self.source_signature:
            self.source_signature = compute_source_signature(self)

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        if not d.get("sealed_jam_snapshot"):
            d.pop("sealed_jam_snapshot", None)  # every other source keeps its persisted shape
        return d

    @classmethod
    def from_dict(cls, raw: Any) -> BackingContext | None:
        if not isinstance(raw, dict):
            return None
        source = str(raw.get("source") or "regular_song").strip()
        if source not in _SOURCE_LABELS:
            return None
        return cls(
            source=source,  # type: ignore[arg-type]
            source_label=str(raw.get("source_label") or ""),
            active_song_id=str(raw.get("active_song_id") or ""),
            song_title=str(raw.get("song_title") or ""),
            key=str(raw.get("key") or ""),
            display_key=str(raw.get("display_key") or ""),
            concert_key=str(raw.get("concert_key") or ""),
            bpm=int(raw.get("bpm") or 100),
            style=str(raw.get("style") or ""),
            groove=str(raw.get("groove") or ""),
            section=str(raw.get("section") or "").strip() or None,
            sections=[str(s) for s in (raw.get("sections") or []) if str(s).strip()],
            scope=str(raw.get("scope") or "Full song"),
            loops=int(raw.get("loops") or 2),
            progression=[str(c) for c in (raw.get("progression") or []) if str(c).strip()],
            progression_label=str(raw.get("progression_label") or ""),
            duration_bars=int(raw["duration_bars"]) if raw.get("duration_bars") not in (None, "") else None,
            loop=bool(raw.get("loop", True)),
            mission_id=str(raw.get("mission_id") or "").strip() or None,
            jam_id=str(raw.get("jam_id") or "").strip() or None,
            entry_mode=str(raw.get("entry_mode") or "").strip() or None,
            custom_revision_id=str(raw.get("custom_revision_id") or "").strip() or None,
            mode_label=str(raw.get("mode_label") or ""),
            mood=str(raw.get("mood") or ""),
            groove_intensity=str(raw.get("groove_intensity") or ""),
            difficulty=str(raw.get("difficulty") or ""),
            meter=str(raw.get("meter") or "4/4"),
            chart_display_key=str(raw.get("chart_display_key") or ""),
            section_labels=[str(s) for s in (raw.get("section_labels") or []) if str(s).strip()],
            created_at=str(raw.get("created_at") or ""),
            updated_at=str(raw.get("updated_at") or ""),
            source_signature=str(raw.get("source_signature") or ""),
            bound_pick_key=str(raw.get("bound_pick_key") or ""),
            sbi_source_owner=str(raw.get("sbi_source_owner") or ""),
            generation_id=str(raw.get("generation_id") or ""),
            sbi_material_kind=str(raw.get("sbi_material_kind") or "").strip().lower(),
            ensemble=str(raw.get("ensemble") or ""),
            sealed_jam_snapshot=dict(raw.get("sealed_jam_snapshot") or {})
            if source == "entry_jam" and isinstance(raw.get("sealed_jam_snapshot"), dict)
            else {},
        )


def compute_source_signature(ctx: BackingContext | dict[str, Any]) -> str:
    """Deterministic hash of fields that affect backing generation."""
    if isinstance(ctx, BackingContext):
        data = ctx.to_dict()
    else:
        data = dict(ctx)
    payload = {key: data.get(key) for key in _SIGNATURE_FIELDS}
    if payload.get("generation_id"):
        payload["jam_id"] = None
    else:
        payload.pop("generation_id", None)  # contexts without one keep their previous signature
    progression = payload.get("progression")
    if isinstance(progression, list):
        payload["progression"] = "|".join(str(c) for c in progression)
    blob = json.dumps(payload, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]


def signature_field_values(ctx: BackingContext | dict[str, Any]) -> dict[str, Any]:
    """Values participating in ``source_signature`` (for diagnostics)."""
    if isinstance(ctx, BackingContext):
        data = ctx.to_dict()
    else:
        data = dict(ctx)
    out: dict[str, Any] = {}
    for key in _SIGNATURE_FIELDS:
        val = data.get(key)
        if key == "progression" and isinstance(val, list):
            val = "|".join(str(c) for c in val)
        out[key] = val
    return out


def diff_source_signature_fields(
    prev_blob: dict[str, Any],
    ctx: BackingContext,
) -> list[str]:
    """Field names whose signature inputs differ between stored blob and new ctx."""
    old = signature_field_values(prev_blob)
    new = signature_field_values(ctx)
    changed: list[str] = []
    for key in _SIGNATURE_FIELDS:
        if old.get(key) != new.get(key):
            changed.append(str(key))
    return changed


def _infer_set_backing_context_caller() -> str:
    import inspect

    for frame_info in inspect.stack()[2:10]:
        mod = str(frame_info.frame.f_globals.get("__name__") or "")
        func = str(frame_info.function or "")
        if mod == __name__ and func == "set_backing_context":
            continue
        if func in {"set_backing_context", "_infer_set_backing_context_caller"}:
            continue
        mod_short = mod.rsplit(".", 1)[-1] if mod else "unknown"
        return f"{mod_short}:{func}"
    return "set_backing_context"


def refresh_backing_context_timestamps(ctx: BackingContext) -> BackingContext:
    now = utc_now_iso()
    if not ctx.created_at:
        ctx.created_at = now
    ctx.updated_at = now
    ctx.source_signature = compute_source_signature(ctx)
    return ctx


def get_backing_context(session: dict[str, Any]) -> BackingContext | None:
    return BackingContext.from_dict(session.get(BACKING_CONTEXT_KEY))


def set_backing_context(
    session: dict[str, Any],
    ctx: BackingContext,
    *,
    creative_return_route: dict[str, Any] | Any = _CREATIVE_RETURN_ROUTE_ARG_UNSET,
    trace_caller: str = "",
) -> None:
    prev_blob = session.get(BACKING_CONTEXT_KEY)
    prev_route = prev_blob.get("creative_return_route") if isinstance(prev_blob, dict) else None
    prev_mission_dest = (
        prev_blob.get("mission_return_destination") if isinstance(prev_blob, dict) else None
    )
    prev_launch_id = (
        str(prev_blob.get(BACKING_SESSION_LAUNCH_ID_BLOB_KEY) or "").strip()
        if isinstance(prev_blob, dict)
        else ""
    )
    try:
        prev_src = str(prev_blob.get("source") or "").strip() if isinstance(prev_blob, dict) else ""
        new_src = str(getattr(ctx, "source", "") or "").strip()
        if prev_src == "mission" and new_src and new_src != "mission":
            from mission_pk_reclaim_trace import note_mission_pk_reclaim

            note_mission_pk_reclaim(
                session,
                writer="set_backing_context:mission→other",
                extra={
                    "new_source": new_src,
                    "trace_caller": str(trace_caller or ""),
                },
            )
    except Exception:
        pass
    try:
        from h3_live_key_trace import dump_backing_owner_write

        dump_backing_owner_write(
            session,
            old_source=str(prev_blob.get("source") or "") if isinstance(prev_blob, dict) else "",
            new_source=str(getattr(ctx, "source", "") or ""),
            caller=str(trace_caller or "set_backing_context"),
        )
    except Exception:
        pass
    explicit_route_arg_present = creative_return_route is not _CREATIVE_RETURN_ROUTE_ARG_UNSET
    payload = refresh_backing_context_timestamps(ctx).to_dict()
    preservation_reason = "no_previous_route"
    signature_fields_changed: list[str] = []
    if isinstance(prev_blob, dict):
        signature_fields_changed = diff_source_signature_fields(prev_blob, ctx)
    prev_sig = str(prev_blob.get("source_signature") or "").strip() if isinstance(prev_blob, dict) else ""
    new_sig = str(payload.get("source_signature") or "").strip()

    if explicit_route_arg_present and isinstance(creative_return_route, dict):
        payload["creative_return_route"] = dict(creative_return_route)
        # Same source identity + existing play session: keep launch_id so ephemeral
        # Current BPM/style/meter overrides survive Mission/Jam re-open / refresh.
        same_identity = bool(
            prev_sig
            and new_sig
            and prev_sig == new_sig
            and str(prev_blob.get("source") or "") == str(payload.get("source") or "")
            and prev_launch_id
        ) if isinstance(prev_blob, dict) else False
        if same_identity:
            payload[BACKING_SESSION_LAUNCH_ID_BLOB_KEY] = prev_launch_id
            preservation_reason = "explicit_route_same_signature"
        else:
            payload[BACKING_SESSION_LAUNCH_ID_BLOB_KEY] = uuid.uuid4().hex
            preservation_reason = "explicit_new_route"
    elif isinstance(prev_blob, dict):
        # New source identity (signature/source change) always starts a new
        # Backing play session — never reuse prior launch_id / ephemeral knobs.
        signature_changed = bool(prev_sig and new_sig and prev_sig != new_sig)
        source_changed = str(prev_blob.get("source") or "") != str(payload.get("source") or "")
        if signature_changed or source_changed:
            payload[BACKING_SESSION_LAUNCH_ID_BLOB_KEY] = uuid.uuid4().hex
            preservation_reason = "new_launch_on_signature_change"
        elif prev_launch_id:
            payload[BACKING_SESSION_LAUNCH_ID_BLOB_KEY] = prev_launch_id
        if (
            not signature_changed
            and not source_changed
            and isinstance(prev_route, dict)
            and prev_launch_id
        ):
            payload["creative_return_route"] = dict(prev_route)
            preservation_reason = "preserved_same_launch_id"
        elif isinstance(prev_route, dict) and not signature_changed and not source_changed:
            if not prev_sig:
                preservation_reason = "previous_signature_missing"
            elif not new_sig:
                preservation_reason = "new_signature_missing"
            else:
                payload["creative_return_route"] = dict(prev_route)
                preservation_reason = "preserved_same_signature"
        if (
            isinstance(prev_mission_dest, dict)
            and str(prev_mission_dest.get("mission_id") or "").strip()
        ):
            payload["mission_return_destination"] = copy.deepcopy(prev_mission_dest)
    session[BACKING_CONTEXT_KEY] = payload
    try:
        from h3_live_key_trace import dump_blocker_snapshot

        dump_blocker_snapshot(
            session,
            phase="set_backing_context_after",
            writer=str(trace_caller or "set_backing_context"),
            extra={"preservation_reason": str(preservation_reason or "")},
        )
    except Exception:
        pass
    if (
        str(getattr(ctx, "source", "") or "") == "song_improv"
        and (
            str(getattr(ctx, "sbi_source_owner", "") or "") == "Custom progression"
            or str(getattr(ctx, "sbi_material_kind", "") or "").lower() == "custom"
            or str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "")
            .lower()
            .startswith("custom")
            or bool(getattr(ctx, "custom_revision_id", None))
        )
    ):
        session[NESTED_CUSTOM_SBI_BACKING_KEY] = True
    else:
        session.pop(NESTED_CUSTOM_SBI_BACKING_KEY, None)
    try:
        src = str(getattr(ctx, "source", "") or payload.get("source") or "").strip()
        if src:
            session["_last_valid_backing_source"] = src
    except Exception:
        pass
    new_route = payload.get("creative_return_route")
    caller = str(trace_caller or "").strip() or _infer_set_backing_context_caller()
    try:
        from creative_return_trace import trace_set_backing_context

        trace_set_backing_context(
            session,
            caller=caller,
            prev_route=prev_route,
            new_route=new_route,
            ctx_source=str(ctx.source or ""),
            ctx_signature=str(ctx.source_signature or ""),
            prev_blob=prev_blob,
            new_blob=payload,
            preservation_reason=preservation_reason,
            explicit_route_arg_present=explicit_route_arg_present,
            extra={
                "prev_source_signature": prev_sig,
                "new_source_signature": new_sig,
                "backing_session_launch_id": str(payload.get(BACKING_SESSION_LAUNCH_ID_BLOB_KEY) or ""),
                "prev_backing_session_launch_id": prev_launch_id,
                "signature_fields_changed": signature_fields_changed,
            },
        )
    except ImportError:
        pass


def clear_backing_context(session: dict[str, Any]) -> None:
    prev_blob = session.get(BACKING_CONTEXT_KEY)
    try:
        from creative_return_trace import trace_direct_backing_context_write

        trace_direct_backing_context_write(
            session,
            source="clear_backing_context",
            prev_blob=prev_blob,
            new_blob=None,
        )
    except ImportError:
        pass
    session.pop(BACKING_CONTEXT_KEY, None)
    session.pop(BACKING_CTX_TRANSPORT_APPLIED_SIG, None)


def _current_pick_key(session: dict[str, Any]) -> str:
    """Live catalog pick — prefer session pick over stale canonical ACTIVE_SONG_STATE.

    E4 split-brain: canonical meta / identity lagged on Love Story while
    ``active_catalog_pick_key`` already moved to Country Roads.

    Custom Global Active: return custom:: even when a leftover catalog pick
    (Say/Perfect) still sits in ``active_catalog_pick_key``.
    """
    try:
        from songs.music_source import custom_progression_is_active
        from songs.practice_key_state import resolve_practice_source_pick

        if custom_progression_is_active(session):
            custom_pick = str(resolve_practice_source_pick(session) or "").strip()
            if custom_pick.startswith("custom::"):
                return custom_pick
    except ImportError:
        pass
    live = str(session.get("active_catalog_pick_key") or "").strip()
    if not live:
        sel = session.get("selected_song")
        if not isinstance(sel, dict):
            try:
                from songs.state import SELECTED_SONG_STATE_KEY

                sel = session.get(SELECTED_SONG_STATE_KEY)
            except ImportError:
                sel = None
        if isinstance(sel, dict):
            live = str(sel.get("pick_key") or "").strip()
    if live:
        return live
    try:
        from active_song_state import canonical_active_song_context

        ctx = canonical_active_song_context(session)
        if isinstance(ctx, dict):
            pick = str(ctx.get("pick_key") or "").strip()
            if pick:
                return pick
    except ImportError:
        pass
    return str(session.get("pick_key") or "").strip()


def _song_title_from_session(session: dict[str, Any]) -> str:
    # Custom Global Active: CPL name outranks leftover selected_song (Say/Perfect).
    try:
        from songs.music_source import custom_progression_is_active
        from custom_progression_lab import CPL_ACTIVE_KEY

        if custom_progression_is_active(session):
            active = session.get(CPL_ACTIVE_KEY)
            if isinstance(active, dict):
                title = str(active.get("name") or active.get("title") or "").strip()
                if title:
                    return title
    except ImportError:
        pass
    pick = _current_pick_key(session)
    sel = session.get("selected_song")
    if not isinstance(sel, dict):
        try:
            from songs.state import SELECTED_SONG_STATE_KEY

            sel = session.get(SELECTED_SONG_STATE_KEY)
        except ImportError:
            sel = None
    if isinstance(sel, dict) and pick:
        try:
            from songs.music_source import _pick_keys_match

            if _pick_keys_match(str(sel.get("pick_key") or "").strip(), pick, session_state=session):
                title = str(sel.get("title") or sel.get("name") or "").strip()
                if title:
                    return title
        except ImportError:
            spk = str(sel.get("pick_key") or "").strip()
            if spk == pick:
                title = str(sel.get("title") or sel.get("name") or "").strip()
                if title:
                    return title
    title = str(session.get("song") or session.get("active_song_title") or "").strip()
    if title:
        return title
    if isinstance(sel, dict):
        return str(sel.get("title") or sel.get("name") or "").strip()
    return ""


def _display_keys_from_session(session: dict[str, Any]) -> tuple[str, str, str]:
    display = str(session.get("display_key") or "").strip()
    concert = str(session.get("concert_key") or session.get("original_key") or display).strip()
    key = concert or display or "C"
    return key, display or key, concert or key


def _fixed_practice_key_for_context(
    session: dict[str, Any],
    ctx: BackingContext,
    fallback: str = "",
) -> str:
    try:
        from workflow_key_identity import (
            fixed_practice_key_projection_blocked,
            resolve_practice_key_identity_for_ui,
        )

        if fixed_practice_key_projection_blocked(session):
            ident = resolve_practice_key_identity_for_ui(session)
            if ident is not None:
                return ident.practice_key_token
            fb = str(fallback or ctx.concert_key or ctx.display_key or "").strip()
            if fb:
                return fb
    except ImportError:
        pass
    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(session):
            original = str(ctx.key or fallback or ctx.concert_key or ctx.display_key or "C").strip() or "C"
            return resolve_practice_concert_key_for_song(session, original, fallback=fallback or original)
    except ImportError:
        pass
    return str(fallback or ctx.concert_key or ctx.display_key or ctx.key or "C").strip() or "C"


def _live_backing_concert_keys(session: dict[str, Any]) -> tuple[str, str, str]:
    """Practice concert key from live sidebar/session — not stale widget/improv snapshots."""
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
        if ctx is not None and ctx.source == "custom_progression":
            sticky = ""
            try:
                from source_session_state import (
                    resolve_sbi_custom_practice_key,
                    sbi_active_should_follow_global_custom,
                )

                if sbi_active_should_follow_global_custom(session):
                    sticky = str(resolve_sbi_custom_practice_key(session) or "").strip()
            except ImportError:
                sticky = ""
            if not sticky:
                try:
                    from songs.practice_key_state import get_practice_concert_key

                    pick = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
                    if pick.startswith("custom::"):
                        sticky = str(get_practice_concert_key(session, pick, default="") or "").strip()
                except ImportError:
                    sticky = ""
            live = str(session.get("display_key") or "").strip()
            concert = str(
                session.get("concert_key") or live or ctx.concert_key or ctx.key or ""
            ).strip()
            practice = (
                sticky
                or live
                or concert
                or str(ctx.concert_key or ctx.key or "C").strip()
                or "C"
            )
            practice = _fixed_practice_key_for_context(session, ctx, practice)
            return practice, practice, practice
    except ImportError:
        pass
    try:
        from songs.key_state import (
            canonical_token_for_owner_transition,
            owner_transition_record,
            resolve_display_key_widget_owner_id,
        )

        rec = owner_transition_record(session)
        canonical = canonical_token_for_owner_transition(session)
        if rec and canonical:
            to_id = str(rec.get("to") or "").strip()
            live_src = ""
            try:
                from creative_key_sync import live_backing_source

                live_src = str(live_backing_source(session) or "").strip()
            except ImportError:
                live_src = ""
            page = str(session.get("studio_page") or "").strip().lower()
            entry_now = str(session.get("improv_entry_mode") or "").strip()
            ctx_now = get_backing_context(session)
            if ctx_now is not None:
                entry_now = str(getattr(ctx_now, "entry_mode", "") or entry_now).strip()
            # Style Jam Backing refresh must not take leftover catalog Shape Cm
            # from a Songs seed transition record. Jam Generator still uses the
            # catalog-leave path.
            style_jam_backing = (
                page == "backing"
                and live_src == "entry_jam"
                and "Style Jam" in entry_now
            )
            if style_jam_backing:
                pass
            elif to_id.startswith("catalog"):
                return canonical, canonical, canonical
            current = resolve_display_key_widget_owner_id(session)
            if to_id and current == to_id and not style_jam_backing:
                return canonical, canonical, canonical
    except ImportError:
        pass
    try:
        from creative_key_sync import CREATIVE_CONCERT_KEY_SOURCE, creative_entry_concert_key
        from songs.key_state import PENDING_DISPLAY_KEY

        pending = str(
            session.get(PENDING_DISPLAY_KEY)
            or session.get("_pending_display_key")
            or ""
        ).strip()
        jam_owns = False
        try:
            from workflow_key_identity import generated_workflow_owns_practice_key

            jam_owns = bool(generated_workflow_owns_practice_key(session))
        except ImportError:
            jam_owns = False
        if pending and not jam_owns:
            return pending, pending, pending

        live = str(session.get("display_key") or "").strip()
        concert = str(session.get("concert_key") or "").strip()
        creative_sel = str(creative_entry_concert_key(session) or "").strip()
        key_source = str(session.get(CREATIVE_CONCERT_KEY_SOURCE) or "").strip()
        try:
            from backing_context import active_creative_backing_context

            creative_ctx = active_creative_backing_context(session)
        except ImportError:
            creative_ctx = None
        if creative_ctx is not None:
            ctx_concert = str(getattr(creative_ctx, "concert_key", "") or "").strip()
            if key_source == "backing_sidebar" and live:
                if not creative_sel or live == creative_sel or live == ctx_concert:
                    practice = live
                else:
                    practice = creative_sel
            elif creative_sel:
                practice = creative_sel
            elif live:
                practice = live
            else:
                practice = ctx_concert or concert or "C"
        else:
            practice = live or concert or "C"
        practice = practice or "C"
        try:
            from backing_context import get_backing_context

            _ctx_fix = creative_ctx or get_backing_context(session)
            if _ctx_fix is not None:
                practice = _fixed_practice_key_for_context(session, _ctx_fix, practice)
        except ImportError:
            pass
        return practice, practice, practice
    except ImportError:
        pass
    display = str(session.get("display_key") or "").strip()
    concert = display or str(session.get("concert_key") or "").strip()
    if concert:
        practice = concert
        try:
            from backing_context import get_backing_context

            _ctx_fix = get_backing_context(session)
            if _ctx_fix is not None:
                practice = _fixed_practice_key_for_context(session, _ctx_fix, practice)
        except ImportError:
            pass
        return practice, display or practice, practice
    creative_keys = _creative_concert_keys(session)
    if creative_keys:
        return creative_keys
    return _display_keys_from_session(session)


def sync_improv_widgets_from_live_concert_key(session: dict[str, Any]) -> None:
    """Keep generated-jam widgets aligned with the generated session — never song display_key."""
    try:
        from generated_workflow_projection import project_generated_owner_from_active_blob

        if project_generated_owner_from_active_blob(session, writer="sync_improv_widgets"):
            return
    except ImportError:
        pass
    try:
        from workflow_key_identity import generated_workflow_owns_practice_key, resolve_active_workflow_key_identity

        if generated_workflow_owns_practice_key(session):
            ident = resolve_active_workflow_key_identity(session)
            if ident is not None:
                live = ident.practice_key_token
                entry = str(session.get("improv_entry_mode") or "").strip()
                meta = dict(session.get("improv_style_meta") or {})
                if entry == "Style Jam Mode":
                    session["improv_style_key"] = live
                    meta["key"] = live
                elif entry == "Jam Session Generator":
                    session["improv_jam_key"] = live
                    meta["key"] = live
                if meta:
                    session["improv_style_meta"] = meta
                return
    except ImportError:
        pass


def _creative_concert_keys(session: dict[str, Any]) -> tuple[str, str, str] | None:
    try:
        from creative_key_sync import creative_entry_concert_key

        creative = creative_entry_concert_key(session)
    except ImportError:
        creative = ""
    if not creative:
        return None
    return creative, creative, creative


def _resolve_chart_display_key(session: dict[str, Any], concert_key: str) -> str:
    """Chart/shape/written display key for ``concert_key`` (not global sidebar drift)."""
    concert = str(concert_key or session.get("concert_key") or session.get("display_key") or "C").strip() or "C"
    try:
        from instrument_transposition import (
            chart_in_instrument_key,
            effective_chart_key,
            is_transposing_instrument,
        )

        inst = str(session.get("instrument") or "Piano").strip() or "Piano"
        if is_transposing_instrument(inst) and chart_in_instrument_key(session):
            chart, _mode = effective_chart_key(concert, inst, session)
            return str(chart or concert).strip() or concert
        try:
            from guitar_capo import CAPO_ENABLED_KEY, CAPO_SHAPE_KEY

            if inst == "Guitar" and session.get(CAPO_ENABLED_KEY):
                shape = str(session.get(CAPO_SHAPE_KEY) or "").strip()
                if shape:
                    try:
                        from guitar_capo import shape_chart_key_for_concert

                        return shape_chart_key_for_concert(concert, shape)
                    except ImportError:
                        return shape
        except ImportError:
            pass
    except ImportError:
        pass
    return concert


def _entry_jam_sections_dict(session: dict[str, Any], entry_mode: str) -> dict[str, list[str]]:
    mode = str(entry_mode or "").strip()
    if mode == "Jam Session Generator":
        try:
            from generated_workflow_artifact import live_jam_canonical_snapshot_for_render

            snap = live_jam_canonical_snapshot_for_render(session)
            if snap is not None and snap.section_map:
                return copy.deepcopy(snap.section_map)
        except ImportError:
            pass
        jam = session.get("improv_jam_session")
        if isinstance(jam, dict):
            raw = jam.get("sections")
            if isinstance(raw, dict) and raw:
                return {
                    str(name): [str(c) for c in chords if str(c).strip()]
                    for name, chords in raw.items()
                    if isinstance(chords, list)
                }
        return {}
    if mode == "Style Jam Mode":
        gen = session.get("improv_generated_sections")
        if isinstance(gen, dict) and gen:
            return {
                str(name): [str(c) for c in chords if str(c).strip()]
                for name, chords in gen.items()
                if isinstance(chords, list)
            }
        try:
            from creative_session_state import get_creative_session

            sess = get_creative_session(session)
            if sess is not None and sess.tool_type == "entry_style_jam" and sess.sections:
                return {
                    str(name): [str(c) for c in chords if str(c).strip()]
                    for name, chords in sess.sections.items()
                    if isinstance(chords, list)
                }
        except ImportError:
            pass
        return {}
    return {}


def _filter_sections_dict(
    sections: dict[str, list[str]],
    *,
    section: str | None,
    selected: list[str],
) -> dict[str, list[str]]:
    if not sections:
        return sections
    names = [str(s).strip() for s in selected if str(s).strip()]
    if names:
        return {k: v for k, v in sections.items() if k in names}
    if section and section in sections:
        return {section: sections[section]}
    return sections


def _default_bpm(session: dict[str, Any]) -> int:
    for key in ("backing_track_bpm", "active_song_bpm", "bpm"):
        try:
            val = int(session.get(key) or 0)
        except (TypeError, ValueError):
            continue
        if val > 0:
            return val
    return 100


# A NEW source's own defaults come from the source's own data, never from the live Backing widgets: those still hold
# the previous song's Feel and tempo (user, 2026-11-30: a Custom "Blues in F minor" opened after Blue Bossa played as
# Bossa nova; another source's take came out as Ballad at 100 BPM).
_NEUTRAL_SOURCE_BPM = 100


def source_owned_default_groove(*, groove: Any = "", style: Any = "", title: Any = "", fallback: str = "") -> str:
    """The groove a source names for itself: its stored groove, else one implied by its style or title ("Blues in F
    minor" -> Blues groove), else ``fallback`` / Pop groove. "Auto" and "Custom" name nothing."""
    from songs.playback_defaults import normalize_groove_label

    nothing = {"auto", "custom", "light", "medium", "heavy"}  # a jam's groove field can hold its INTENSITY
    g = str(groove or "").strip()
    if g and g.lower() not in nothing:
        return normalize_groove_label(g)
    for hint in (style, title):
        h = str(hint or "").strip()
        if not h or h.lower() in nothing:
            continue
        label = normalize_groove_label(h)
        if label != "Pop groove" or "pop" in h.lower():
            return label
    return str(fallback or "").strip() or "Pop groove"


def source_owned_default_bpm(*values: Any) -> int:
    """The first positive tempo the source itself names, else a neutral default (never the live widget)."""
    for v in values:
        try:
            n = int(v or 0)
        except (TypeError, ValueError):
            continue
        if n > 0:
            return n
    return _NEUTRAL_SOURCE_BPM


def _canonical_active_song_bpm(session: dict[str, Any]) -> int:
    """Song-default BPM from catalog/custom metadata — not stale backing transport."""
    sel = session.get("selected_song")
    if isinstance(sel, dict) and sel:
        try:
            bpm = int(sel.get("bpm") or 0)
            if bpm > 0:
                return bpm
        except (TypeError, ValueError):
            pass
        try:
            from songs.playback_defaults import canonical_active_song_bpm

            bpm = int(canonical_active_song_bpm(sel) or 0)
            if bpm > 0:
                return bpm
        except (ImportError, TypeError, ValueError):
            pass
    try:
        from songs.music_source import active_custom_progression

        active = active_custom_progression(session)
    except ImportError:
        active = session.get("cpl_active_progression")
    if isinstance(active, dict):
        try:
            bpm = int(active.get("bpm") or 0)
            if bpm > 0:
                return bpm
        except (TypeError, ValueError):
            pass
    try:
        from songs.music_source import catalog_transport_bpm_for_pick

        pick = str(session.get("active_catalog_pick_key") or "").strip()
        if not pick:
            sel = session.get("selected_song")
            if isinstance(sel, dict):
                pick = str(sel.get("pick_key") or "").strip()
        if pick and not pick.startswith("custom::"):
            row_bpm = catalog_transport_bpm_for_pick(session, pick)
            if row_bpm > 0:
                return row_bpm
    except ImportError:
        pass
    return 100


def catalog_default_groove_for_pick(pick: str) -> str:
    """One Catalog song's own default groove from its catalog record ("" if none)."""
    pick = str(pick or "").strip()
    if not pick or pick.startswith(("custom::", "composition::")):
        return ""
    try:
        from backing_audio import infer_groove_style
        from song_catalog.catalog import load_song_catalog, record_for_pick_key
        from songs.playback_defaults import default_groove_for_song

        record = record_for_pick_key(load_song_catalog()[3], pick)
        if isinstance(record, dict) and record:
            return str(default_groove_for_song(record, infer_fn=infer_groove_style) or "").strip()
    except Exception:
        pass
    return ""


def _canonical_active_song_groove(session: dict[str, Any]) -> str:
    """The active Catalog song's own default groove: its catalog record first.

    The groove used to be "<genre> groove" whenever the selection named a
    genre, ignoring the song's own default: Shallow (genre Pop, a Ballad)
    played as Pop groove, sharing Shape of You's rhythm.
    """
    sel = session.get("selected_song")
    pick = str(_current_pick_key(session) or (sel or {}).get("pick_key") or "").strip()
    groove = catalog_default_groove_for_pick(pick)
    if groove:
        return groove
    if isinstance(sel, dict) and sel:
        genre = str(sel.get("genre") or "").strip()
        if genre:
            try:
                from songs.playback_defaults import normalize_groove_label

                label = genre if genre.lower().endswith("groove") else f"{genre} groove"
                return normalize_groove_label(label)
            except ImportError:
                pass
        try:
            from songs.playback_defaults import default_groove_for_song, normalize_groove_label

            groove = str(
                default_groove_for_song(sel, infer_fn=lambda _rec, _fb: "Auto")
            ).strip()
            if groove and groove != "Auto":
                return normalize_groove_label(groove)
        except ImportError:
            pass
    try:
        from songs.playback_defaults import normalize_groove_label

        return normalize_groove_label("Pop groove")
    except ImportError:
        return "Pop groove"


def _default_groove(session: dict[str, Any]) -> str:
    return str(session.get("backing_groove_style") or session.get("backing_groove") or "Pop groove").strip()


def _composition_style_groove_for_pick(session: dict[str, Any], pick: str) -> tuple[str, str]:
    """Saved (style, groove) of a Composition pick, or ("", "") for other sources."""
    if not str(pick or "").startswith("composition::"):
        return "", ""
    try:
        from composition_document import playback_globals
        from composition_songs_bridge import find_composition_document

        doc = find_composition_document(session, pick)
        if not isinstance(doc, dict):
            return "", ""
        pg = playback_globals(doc)
        return str(pg.get("style") or "").strip(), str(pg.get("groove") or "").strip()
    except Exception:
        return "", ""


def _composition_bpm_for_pick(session: dict[str, Any], pick: str) -> int:
    """Saved tempo of a Composition pick, or 0 for other sources."""
    if not str(pick or "").startswith("composition::"):
        return 0
    try:
        from composition_document import playback_globals
        from composition_songs_bridge import find_composition_document

        doc = find_composition_document(session, pick)
        if not isinstance(doc, dict):
            return 0
        return int(playback_globals(doc).get("bpm") or 0)
    except Exception:
        return 0


def backing_page_transport_defaults(session: dict[str, Any]) -> tuple[int, str, str]:
    """BPM/groove/meter for Backing page widgets from backing_context when present.

    Returned BPM is the *current* session tempo (slider / play-session).
    Immutable catalog default must be read via ``catalog_transport_bpm_for_pick``.
    A Karaoke transition is the exception: the destination entry's BPM wins
    over the outgoing slider, play session, and global source.
    """
    try:
        import karaoke_mode as _km_bpm

        if (
            _km_bpm.is_karaoke_session_active(session)
            and _km_bpm.is_voice_mode(session)
            and session.get(_km_bpm.KARAOKE_TEMPO_RESET_PENDING_KEY)
        ):
            entry_bpm = int(_km_bpm.resolve_karaoke_entry_bpm(session) or 0)
            if entry_bpm > 0:
                # The entry's own Feel and meter, like its BPM: the context and
                # the Feel widget still describe Now Editing / the last entry.
                ctx_now = get_backing_context(session)
                groove = str(_km_bpm.resolve_karaoke_entry_groove(session) or "").strip() or (
                    _backing_groove_style_from_ctx(ctx_now)
                    if ctx_now is not None
                    else _default_groove(session)
                )
                meter = str(_km_bpm.resolve_karaoke_entry_meter(session) or "").strip() or str(
                    getattr(ctx_now, "meter", "") or "4/4"
                )
                return entry_bpm, groove, meter
    except Exception:
        pass
    canonical_bpm = _canonical_active_song_bpm(session)
    ctx = get_backing_context(session)
    ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    # Catalog pick BPM is a separate owner — never authoritative for generated/
    # Mission/SBI source defaults merely because an active song also exists.
    if ctx_source not in {"entry_jam", "mission", "song_improv"}:
        try:
            from songs.music_source import catalog_transport_bpm_for_pick

            pick = _current_pick_key(session)
            cat = catalog_transport_bpm_for_pick(session, pick) if pick else 0
            if cat > 0:
                canonical_bpm = cat
        except ImportError:
            pass
    if ctx is None:
        return canonical_bpm, _canonical_active_song_groove(session) or _default_groove(session), "4/4"
    try:
        from backing_play_session import effective_backing_play_overrides, play_session_blocks_canonical_seed

        if play_session_blocks_canonical_seed(session):
            ov = effective_backing_play_overrides(session)
            bpm = int(ov.get("bpm") or session.get("backing_track_bpm") or ctx.bpm or canonical_bpm)
            groove = str(ov.get("groove") or _backing_groove_style_from_ctx(ctx))
            meter = str(ov.get("meter") or ctx.meter or "4/4")
            return bpm, groove, meter
    except ImportError:
        pass
    if ctx_source in {"entry_jam", "song_improv", "mission"}:
        live_bpm = int(session.get("backing_track_bpm") or session.get("bpm") or 0)
        source_bpm = int(ctx.bpm or 0)
        if ctx_source == "entry_jam" and source_bpm <= 0:
            try:
                from backing_play_session import _generated_source_bpm

                source_bpm = int(_generated_source_bpm(session, ctx) or 0)
            except ImportError:
                pass
        if live_bpm > 0 and source_bpm > 0 and live_bpm != source_bpm:
            # Leftover catalog domain (Say 82 / Shape 96) must not outrank sealed generated source.
            try:
                from songs.music_source import catalog_transport_bpm_for_pick

                pick = _current_pick_key(session)
                cat = catalog_transport_bpm_for_pick(session, pick) if pick else 0
            except Exception:
                cat = 0
            leftover_widgets: set[int] = set()
            try:
                from backing_play_session import _foreign_catalog_leftover_bpms

                leftover_widgets = _foreign_catalog_leftover_bpms(session)
            except Exception:
                leftover_widgets = set()
            has_override = False
            try:
                from backing_play_session import backing_play_session_has_override

                has_override = bool(backing_play_session_has_override(session, "bpm"))
            except Exception:
                has_override = False
            if cat > 0 and int(live_bpm) == int(cat) and ctx_source == "entry_jam":
                live_bpm = 0
            elif int(live_bpm) in leftover_widgets:
                live_bpm = 0
            elif ctx_source == "entry_jam" and not has_override:
                live_bpm = 0
        if live_bpm > 0:
            return (
                live_bpm,
                _backing_groove_style_from_ctx(ctx),
                str(ctx.meter or "4/4"),
            )
        return (
            int(source_bpm or canonical_bpm),
            _backing_groove_style_from_ctx(ctx),
            str(ctx.meter or "4/4"),
        )
    live_bpm = int(session.get("backing_track_bpm") or session.get("bpm") or 0)
    ctx_bpm = int(ctx.bpm or 0)
    # Leftover play-session BPM that only echoes a stale ctx (song change /
    # prior source) must not outrank the live catalog original.
    if (
        canonical_bpm > 0
        and live_bpm > 0
        and live_bpm != canonical_bpm
        and (ctx_bpm <= 0 or live_bpm == ctx_bpm)
    ):
        live_bpm = 0
    if live_bpm > 0:
        use_bpm = live_bpm
    elif canonical_bpm > 0:
        use_bpm = canonical_bpm
    elif ctx_bpm > 0:
        use_bpm = ctx_bpm
    else:
        use_bpm = canonical_bpm
    return (
        use_bpm,
        _backing_groove_style_from_ctx(ctx),
        str(ctx.meter or "4/4"),
    )


def backing_source_default_meter(*, creative_ctx: Any, transport_meter: Any, song_meter: Any) -> str:
    """Source-default meter for the Backing page.

    ``backing_page_transport_defaults`` returns "4/4" whenever there is no Creative
    context (every plain Catalog / Custom song), which made a 3/4 or 6/8 song
    render, follow and click at 4/4. Only a Creative (Jam / Mission / SBI) context
    owns its own meter; otherwise the active song's own time signature wins.
    """
    if creative_ctx is not None:
        return str(transport_meter or song_meter or "4/4")
    return str(song_meter or transport_meter or "4/4")


def _backing_groove_style_from_ctx(ctx: BackingContext) -> str:
    """Map Creative style name to Backing Studio groove/style control value."""
    from songs.playback_defaults import normalize_groove_label

    style = str(ctx.style or "").strip()
    if style:
        return normalize_groove_label(style)
    groove = str(ctx.groove or "").strip()
    if groove and groove not in {"Light", "Medium", "Heavy"}:
        return normalize_groove_label(groove)
    return normalize_groove_label("Pop groove")


def flush_pending_backing_handoff_keys(
    session: dict[str, Any],
    *,
    sync_id: str = "",
) -> None:
    """Apply queued BPM/groove/meter handoff before backing widgets render."""
    from songs.bpm_state import BPM_WIDGET_KEY, PENDING_BACKING_TRACK_BPM
    from songs.playback_defaults import backing_bpm_slider_widget_key
    from songs.playback_defaults import (
        BACKING_GROOVE_KEY,
        PENDING_BACKING_GROOVE,
        _set_bpm_tracking_ids,
        normalize_groove_label,
    )

    skip_bpm = skip_groove = skip_meter = False
    try:
        from backing_play_session import backing_play_session_has_override, play_session_blocks_canonical_seed

        if play_session_blocks_canonical_seed(session):
            skip_bpm = backing_play_session_has_override(session, "bpm")
            skip_groove = backing_play_session_has_override(session, "groove")
            skip_meter = backing_play_session_has_override(session, "meter")
    except ImportError:
        pass

    pending_bpm = session.pop(PENDING_BACKING_TRACK_BPM, None)
    pending_groove = session.pop(PENDING_BACKING_GROOVE, None)
    pending_meter = session.pop("_pending_backing_meter", None)
    if skip_bpm:
        pending_bpm = None
    if skip_groove:
        pending_groove = None
    if skip_meter:
        pending_meter = None

    if pending_bpm is not None:
        bpm = int(pending_bpm)
        session[BPM_WIDGET_KEY] = bpm
        session["backing_track_bpm"] = bpm
        session["bpm"] = bpm
        sid = str(sync_id or session.get("_backing_trace_sync_id") or "").strip()
        if sid:
            from types import SimpleNamespace

            from songs.playback_defaults import _set_bpm_tracking_ids

            session[backing_bpm_slider_widget_key(sid)] = bpm
            _set_bpm_tracking_ids(SimpleNamespace(session_state=session), sid, bpm)

    if pending_groove is not None:
        groove = normalize_groove_label(str(pending_groove))
        session[BACKING_GROOVE_KEY] = groove
        session["backing_groove_style"] = groove

    if pending_meter is not None:
        meter = str(pending_meter).strip()
        try:
            from songs.meter_state import BACKING_METER_KEY

            session[BACKING_METER_KEY] = meter
        except ImportError:
            pass
        session["backing_time_signature"] = meter


def _default_scope(session: dict[str, Any]) -> tuple[str, str | None, list[str]]:
    scope = str(session.get("backing_track_scope") or "Full song").strip()
    section = str(session.get("backing_track_single_section") or "").strip() or None
    multi = session.get("backing_track_multi_sections")
    sections = [str(s) for s in multi if str(s).strip()] if isinstance(multi, list) else []
    return scope, section, sections


def build_regular_song_context(
    session: dict[str, Any],
    *,
    pick_key: str = "",
) -> BackingContext:
    live_pick = str(pick_key or "").strip() or _current_pick_key(session)
    try:
        from songs.music_source import _pick_key_is_catalog

        if live_pick and not _pick_key_is_catalog(live_pick):
            # Catalog leave with a stale composition::/custom:: live pick — prefer
            # canonical catalog identity so bound ids cannot stay on Composition.
            canon = ""
            try:
                from active_song_state import canonical_active_song_context

                ctx_meta = canonical_active_song_context(session)
                if isinstance(ctx_meta, dict):
                    canon = str(ctx_meta.get("pick_key") or "").strip()
            except ImportError:
                pass
            if canon and _pick_key_is_catalog(canon):
                live_pick = canon
    except ImportError:
        pass
    pick_key = live_pick
    original_key = _original_key_for_active_song(session)
    pref = get_backing_source_preference(session)
    _, display_key, concert_key = _live_backing_concert_keys(session)
    if not concert_key:
        concert_key = display_key = original_key
    catalog_practice = False
    try:
        from music_source_ownership import intended_practice_owner

        catalog_practice = intended_practice_owner(session) == "catalog"
    except ImportError:
        pass
    if catalog_practice or pref == BACKING_PREF_CATALOG:
        # Immutable catalog/source default — never overwrite with session slider.
        catalog_bpm = _canonical_active_song_bpm(session)
        try:
            from songs.music_source import catalog_transport_bpm_for_pick

            pick = _current_pick_key(session)
            cat = catalog_transport_bpm_for_pick(session, pick) if pick else 0
            if cat > 0:
                catalog_bpm = cat
        except ImportError:
            pass
        groove = _canonical_active_song_groove(session)
        # Source/default BPM only — Current play-session BPM lives in play session / widgets.
        bpm = int(catalog_bpm or 100)
    else:
        # The active song's own record, never the Backing widgets (they may still hold another song's values).
        bpm = source_owned_default_bpm(_canonical_active_song_bpm(session))
        groove = _canonical_active_song_groove(session) or source_owned_default_groove()
    scope, section, sections = _default_scope(session)
    return BackingContext(
        source="regular_song",
        source_label=_SOURCE_LABELS["regular_song"],
        active_song_id=pick_key,
        song_title=_song_title_from_session(session),
        key=original_key,
        display_key=display_key,
        concert_key=concert_key,
        bpm=bpm,
        style="",
        groove=groove,
        section=section,
        sections=sections,
        scope=scope,
        loops=int(session.get("backing_track_loops") or 2),
        progression=[],
        progression_label="",
        loop=True,
        bound_pick_key=pick_key,
    )


def _song_improv_sections_dict(session: dict[str, Any]) -> dict[str, list[str]]:
    """Full catalog/custom song sections — never Entry Jam generated maps or one-chord mission slices."""
    try:
        from workflow_musical_authority import (
            custom_owns_active_song_material,
            resolve_custom_concert_sections_at_practice_key,
        )

        if custom_owns_active_song_material(session):
            custom_secs = resolve_custom_concert_sections_at_practice_key(session)
            if custom_secs:
                return custom_secs
    except ImportError:
        pass
    try:
        from workflow_musical_authority import sync_song_improv_sections_to_practice_key

        synced = sync_song_improv_sections_to_practice_key(session)
        if isinstance(synced, dict) and synced:
            cleaned = {
                str(name): [str(c) for c in chords if str(c).strip()]
                for name, chords in synced.items()
                if isinstance(chords, list)
            }
            if sum(len(v) for v in cleaned.values()) > 0:
                return cleaned
    except ImportError:
        pass
    stored = session.get("improv_song_concert_sections")
    if isinstance(stored, dict) and stored:
        flat_count = sum(len(v) for v in stored.values() if isinstance(v, list))
        if flat_count > 1:
            cleaned = {
                str(name): [str(c) for c in chords if str(c).strip()]
                for name, chords in stored.items()
                if isinstance(chords, list)
            }
            orig = ""
            sel = session.get("selected_song")
            if isinstance(sel, dict):
                orig = str(sel.get("key") or "").strip()
            dest = ""
            try:
                from music_workflow_pending_song_practice_key_edit import overlay_destination_practice_key

                dest = overlay_destination_practice_key(session)
            except ImportError:
                dest = str(session.get("display_key") or "")
            first = ""
            for chs in cleaned.values():
                if chs:
                    first = str(chs[0] or "").strip()
                    if first:
                        break
            keep = True
            if first and (dest or orig):
                try:
                    from music_theory import normalize_root, split_chord

                    first_root = normalize_root(split_chord(first)[0])
                    orig_root = normalize_root(split_chord(orig)[0]) if orig else ""
                    dest_root = normalize_root(split_chord(dest or orig)[0]) if (dest or orig) else ""
                    # Concert-pitch cache is only valid at the *practice* destination.
                    # Keeping catalog-original pitch (first == orig, dest != orig) while
                    # Practice Key has moved causes Guitar Shape projection to apply the
                    # shape interval to the wrong pitch class (e.g. Bm + Dm→Em → C#m).
                    if dest_root and first_root:
                        keep = first_root == dest_root
                    elif orig_root and first_root and first_root != orig_root:
                        keep = False
                except ImportError:
                    keep = True
            if keep:
                return cleaned
    home = session.get("home_sections")
    if isinstance(home, dict) and home:
        return {
            str(name): [str(c) for c in chords if str(c).strip()]
            for name, chords in home.items()
            if isinstance(chords, list)
        }
    try:
        from songs.music_source import resolve_catalog_song_for_pick

        pick_key = _current_pick_key(session)
        selected, _ok = resolve_catalog_song_for_pick(session, pick_key)
        if isinstance(selected, dict):
            sec = selected.get("sections")
            if isinstance(sec, dict) and sec:
                return {
                    str(name): [str(c) for c in chords if str(c).strip()]
                    for name, chords in sec.items()
                    if isinstance(chords, list)
                }
    except ImportError:
        pass
    return {}


def build_song_improv_context(session: dict[str, Any]) -> BackingContext:
    """Backing context for Song-Based Improvisation (catalog song or custom progression)."""
    try:
        from studio_page_state import resolve_improv_song_source
    except ImportError:
        resolve_improv_song_source = lambda s: str(s.get("improv_song_source") or "Active song")  # type: ignore

    song_source = str(resolve_improv_song_source(session) or "Active song").strip()
    try:
        from source_session_state import get_sbi_preview_source

        preview = str(get_sbi_preview_source(session) or "").strip()
        if preview in {"Custom progression", "Composition", "Active song"}:
            song_source = preview
    except ImportError:
        pass
    try:
        from source_session_state import resolve_sbi_material_kind

        sbi_kind = resolve_sbi_material_kind(session, owner=song_source)
    except ImportError:
        if song_source == "Composition":
            sbi_kind = "composition"
        elif song_source == "Custom progression":
            sbi_kind = "custom"
        else:
            sbi_kind = (
                "custom"
                if str(session.get("active_catalog_pick_key") or "").startswith("custom::")
                else "catalog"
            )
    if song_source == "Composition":
        try:
            from source_session_state import (
                COMPOSITION_SBI_UNAVAILABLE_TITLE,
                composition_sbi_source_available,
            )

            available = composition_sbi_source_available(session)
        except ImportError:
            available = False
            COMPOSITION_SBI_UNAVAILABLE_TITLE = "No composition source yet"  # type: ignore[misc]
        title = "Composition" if available else COMPOSITION_SBI_UNAVAILABLE_TITLE
        # The Composition lane's own material and key (its preview key in this
        # Creative session, else its own saved key, else Original) -- never the
        # global song's key. This used to be an empty stub, so explicit
        # Composition Backing had no key and the sidebar fell back to Perfect's.
        comp_original = comp_practice = comp_pick = ""
        comp_sections: dict[str, list[str]] = {}
        if available:
            try:
                from sbi_lane_practice_key import composition_lane_preview

                lane = composition_lane_preview(session)
                title = str(lane.get("title") or title)
                comp_original = str(lane.get("original_key") or "")
                comp_practice = str(lane.get("display_key") or comp_original)
                comp_pick = str(lane.get("pick_key") or "")
                comp_sections = {
                    str(k): list(v) for k, v in (lane.get("sections") or {}).items() if isinstance(v, list)
                }
            except Exception:
                pass
        comp_flat = [c for chords in comp_sections.values() for c in chords]
        comp_style, comp_groove = _composition_style_groove_for_pick(session, comp_pick)
        return BackingContext(
            source="song_improv",
            source_label=_SOURCE_LABELS["song_improv"],
            active_song_id=comp_pick,
            song_title=title,
            key=comp_original,
            display_key=comp_practice,
            concert_key=comp_practice,
            bpm=source_owned_default_bpm(_composition_bpm_for_pick(session, comp_pick)),
            style=comp_style,
            groove=source_owned_default_groove(groove=comp_groove, style=comp_style, title=title),
            section=None,
            sections=list(comp_sections.keys()),
            scope="Full song",
            loops=int(session.get("backing_track_loops") or 2),
            progression=comp_flat,
            progression_label=title,
            section_labels=list(comp_sections.keys()),
            loop=True,
            entry_mode="Song-Based Improvisation",
            mode_label="Song-Based Improvisation",
            bound_pick_key=comp_pick,
            sbi_source_owner="Composition",
            sbi_material_kind="composition",
        )
    if song_source == "Custom progression":
        try:
            from songs.music_source import ensure_custom_progression_for_backing

            ensure_custom_progression_for_backing(session, promote_to_global_active=False)
            from custom_progression_lab import (
                CPL_ACTIVE_KEY,
                all_chords_from_lab_sections,
                ensure_original_structure,
                written_home_key,
            )

            active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or {})
            name = str(active.get("name") or "My Progression").strip()
            try:
                from creative_source_ownership_contract import (
                    GENERIC_CUSTOM_TITLES,
                    resolve_custom_song_display_title,
                )

                if name in GENERIC_CUSTOM_TITLES:
                    name = str(resolve_custom_song_display_title(session, fallback=name) or name).strip()
            except ImportError:
                pass
            revision = str(active.get("id") or active.get("revision") or "").strip()
            try:
                from songs.music_source import custom_pick_key_for

                pick_key = custom_pick_key_for(active)
            except ImportError:
                pick_key = revision or f"custom::{name.lower().replace(' ', '-')}"
            try:
                from creative_source_ownership_contract import resolve_custom_saved_original_key

                home_key = str(
                    resolve_custom_saved_original_key(session, active)
                    or active.get("original_key_center")
                    or "C"
                ).strip() or "C"
            except ImportError:
                home_key = str(
                    written_home_key(active) or active.get("original_key_center") or "C"
                ).strip() or "C"
            # Custom SBI Backing must use Custom sticky PK — never Catalog display_key.
            display_key = home_key
            concert_key = home_key
            try:
                from source_session_state import resolve_sbi_custom_practice_key

                sticky = str(resolve_sbi_custom_practice_key(session) or "").strip()
                if sticky:
                    display_key = concert_key = sticky
            except Exception:
                try:
                    from songs.practice_key_state import get_practice_concert_key

                    sticky = str(
                        get_practice_concert_key(session, pick_key, default=home_key) or ""
                    ).strip()
                    if sticky:
                        display_key = concert_key = sticky
                except Exception:
                    pass
            if not concert_key:
                concert_key = display_key = home_key
            sections_raw = active.get("original_sections") if isinstance(active.get("original_sections"), dict) else {}
            sections_dict = {
                str(sec): [str(c) for c in chords if str(c).strip()]
                for sec, chords in sections_raw.items()
                if isinstance(chords, list)
            }
            try:
                from workflow_musical_authority import resolve_custom_concert_sections_at_practice_key

                concert_secs = resolve_custom_concert_sections_at_practice_key(session)
                if concert_secs:
                    sections_dict = concert_secs
            except ImportError:
                pass
            progression = all_chords_from_lab_sections(sections_raw) if sections_raw else []
            if sections_dict:
                progression = [c for chs in sections_dict.values() for c in chs if str(c).strip()]
            progression_label = name
            if progression:
                progression_label = f"{name} · {'–'.join(progression[:4])}"
            scope, section, selected_sections = _default_scope(session)
            return BackingContext(
                source="song_improv",
                source_label=_SOURCE_LABELS["song_improv"],
                active_song_id=pick_key,
                song_title=name,
                key=home_key,
                display_key=display_key,
                concert_key=concert_key,
                chart_display_key=_resolve_chart_display_key(session, concert_key),
                bpm=source_owned_default_bpm(active.get("bpm")),
                style=str(active.get("progression_style") or "").strip(),
                groove=source_owned_default_groove(
                    groove=active.get("groove_style"), style=active.get("progression_style"), title=name
                ),
                section=section,
                sections=selected_sections or list(sections_dict.keys()),
                scope=scope,
                loops=int(active.get("loops") or session.get("backing_track_loops") or 2),
                progression=progression,
                progression_label=progression_label,
                section_labels=list(sections_dict.keys()),
                loop=True,
                entry_mode="Song-Based Improvisation",
                mode_label="Song-Based Improvisation",
                bound_pick_key=pick_key,
                custom_revision_id=revision or None,
                sbi_source_owner="Custom progression",
                sbi_material_kind="custom",
            )
        except ImportError:
            pass

    pick_key = _current_pick_key(session)
    try:
        from workflow_musical_authority import sync_song_improv_sections_to_practice_key

        sync_song_improv_sections_to_practice_key(session)
    except ImportError:
        pass
    key, display_key, concert_key = _live_backing_concert_keys(session)
    chart_display_key = _resolve_chart_display_key(session, concert_key)
    scope, section, selected_sections = _default_scope(session)
    sections_dict = _song_improv_sections_dict(session)
    progression: list[str] = []
    section_labels = list(sections_dict.keys())
    if sections_dict:
        try:
            from improvisation_intelligence import flatten_sections

            progression = flatten_sections(sections_dict)
        except ImportError:
            progression = [c for chs in sections_dict.values() for c in chs if str(c).strip()]
    song_title = _song_title_from_session(session) or "Active song"
    progression_label = song_title
    if progression:
        progression_label = f"{song_title} · {'–'.join(progression[:4])}"
    comp_style, comp_groove = _composition_style_groove_for_pick(session, pick_key)
    return BackingContext(
        source="song_improv",
        source_label=_SOURCE_LABELS["song_improv"],
        active_song_id=pick_key,
        song_title=song_title,
        key=key,
        display_key=display_key,
        concert_key=concert_key,
        chart_display_key=chart_display_key,
        # SBI over the active song: that song's own tempo and Feel (Catalog record / Composition document).
        bpm=source_owned_default_bpm(_composition_bpm_for_pick(session, pick_key), _canonical_active_song_bpm(session)),
        style=comp_style,
        groove=source_owned_default_groove(
            groove=comp_groove, style=comp_style, fallback=_canonical_active_song_groove(session)
        ),
        section=section,
        sections=selected_sections or section_labels,
        scope=scope,
        loops=int(session.get("backing_track_loops") or 2),
        progression=progression,
        progression_label=progression_label,
        section_labels=section_labels,
        loop=True,
        entry_mode="Song-Based Improvisation",
        mode_label="Song-Based Improvisation",
        bound_pick_key=pick_key,
        sbi_source_owner=song_source or "Active song",
        sbi_material_kind=sbi_kind,
    )


def jam_generation_id_for(session: dict[str, Any], workflow_owner: str = "", workflow_session_id: str = "") -> str:
    """The generation id recorded in a generated jam's workflow record ("" for a legacy jam)."""
    try:
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob

        blob = None
        if workflow_owner and workflow_session_id:
            blob = get_workflow_blob(session, workflow_owner, workflow_session_id)
        if blob is None:
            ptr = get_active_workflow_pointer(session)
            owner = str(getattr(ptr, "workflow_owner", "") or "") if ptr else ""
            if owner in {"style_jam", "jam_session_generator"} and (not workflow_owner or owner == workflow_owner):
                blob = get_workflow_blob(session, owner, str(getattr(ptr, "workflow_session_id", "") or ""))
        return str(getattr(blob, "generation_id", "") or "").strip()
    except Exception:  # noqa: BLE001
        return ""


def _entry_jam_context_from_owner_snapshot(
    session: dict[str, Any],
    snap: Any,
    *,
    skip_coherence: bool = False,
) -> BackingContext:
    from generated_workflow_artifact import GeneratedWorkflowArtifactSnapshot, concert_key_from_snapshot

    if not isinstance(snap, GeneratedWorkflowArtifactSnapshot):
        snap = GeneratedWorkflowArtifactSnapshot.from_dict(snap)
    if snap is None:
        return build_entry_jam_context(session)
    entry_mode = str(snap.entry_mode or "").strip() or "Style Jam Mode"
    concert_key = concert_key_from_snapshot(snap)
    if not skip_coherence:
        try:
            from musical_context_coherence import (
                GENERATED_OWNERS,
                CreativeBackingHandoffBlocked,
                raise_coherence_handoff_blocked,
                resolve_coherent_musical_context,
                validate_coherent_musical_context,
                validate_generated_snapshot_coherence,
            )

            owner = str(snap.workflow_owner or "")
            coherent = resolve_coherent_musical_context(
                session, prefer_owners=(owner,) if owner in GENERATED_OWNERS else None
            )
            if coherent is not None:
                snap_v = validate_coherent_musical_context(coherent)
            else:
                prog = list(snap.progression or [])
                if not prog and snap.section_map:
                    try:
                        from improvisation_intelligence import flatten_sections

                        prog = flatten_sections(snap.section_map)
                    except ImportError:
                        prog = [c for chs in snap.section_map.values() for c in chs if str(c).strip()]
                snap_v = validate_generated_snapshot_coherence(
                    practice_tonic=str(snap.practice_tonic or "C"),
                    practice_mode=str(snap.practice_mode or "major"),
                    progression=prog,
                    style_id=str(snap.style or ""),
                    mood=str(snap.mood or "Mellow"),
                    owner=owner or "jam_session_generator",
                )
            if snap_v:
                raise_coherence_handoff_blocked(session, snap_v)
        except CreativeBackingHandoffBlocked:
            raise
        except ImportError:
            pass
    key = display_key = concert_key
    chart_display_key = _resolve_chart_display_key(session, concert_key)
    style = str(snap.style or "").strip() or "Jazz Swing"
    difficulty = str(snap.level or "Intermediate").strip()
    from backing_musical_profile import normalize_backing_play_intensity
    from songs.playback_defaults import normalize_groove_label

    rhythm_groove = _entry_jam_rhythm_groove_label(style, str(snap.groove or ""))
    backing_style = normalize_groove_label(style or "Pop groove")
    # The musician's Groove intensity, independent of Difficulty (Medium if absent).
    groove_intensity = normalize_backing_play_intensity(str(snap.intensity or ""))
    bpm = int(snap.bpm or 110)
    mood = str(snap.mood or "Mellow").strip()
    meter = str(snap.meter or "4/4").strip()
    import hashlib

    jam_id = hashlib.sha256(
        f"{snap.workflow_owner}|{snap.artifact_id}|{snap.artifact_revision}|{snap.control_fingerprint}".encode()
    ).hexdigest()[:12]
    mode_label = entry_mode.replace(" Mode", "").replace(" Generator", "")
    sections_dict = copy.deepcopy(snap.section_map)
    progression = list(snap.progression or [])
    if not progression and sections_dict:
        try:
            from improvisation_intelligence import flatten_sections

            progression = flatten_sections(sections_dict)
        except ImportError:
            progression = [c for chs in sections_dict.values() for c in chs]
    section_labels = list(sections_dict.keys())
    progression_label = section_labels[0] if section_labels else style
    scope = str(snap.selected_scope or "Full song")
    section = None
    selected_sections = list(snap.selected_section_ids or section_labels)
    jam_title = (
        "Jam Session Generator"
        if entry_mode == "Jam Session Generator"
        else "Entry Style Jam"
    )
    gen_song_id = f"generated::{entry_mode}::{snap.artifact_id or jam_id}"
    _entry_jam_generation_id = jam_generation_id_for(
        session, str(getattr(snap, "workflow_owner", "") or ""), str(getattr(snap, "workflow_session_id", "") or "")
    )
    if "Style Jam" in entry_mode:
        try:
            from backing_practice_key_control import (
                STYLE_JAM_REMOUNT_DEFAULTS,
                style_jam_authoritative_concert_key,
            )
            from music_theory import semitone_distance, transpose_chord, transpose_sections_dict

            want = str(style_jam_authoritative_concert_key(session) or "").strip()
            snap_key = str(concert_key or "").strip()
            if want and snap_key and want != snap_key:
                if sections_dict:
                    sections_dict = transpose_sections_dict(sections_dict, snap_key, want)
                    section_labels = list(sections_dict.keys())
                if progression:
                    steps = semitone_distance(snap_key, want)
                    progression = [
                        transpose_chord(str(c), steps, reference_key=want)
                        for c in progression
                    ]
                key = display_key = concert_key = want
                chart_display_key = _resolve_chart_display_key(session, concert_key)
                live_style = str(session.get("improv_style_key") or "").strip()
                if not live_style or live_style in STYLE_JAM_REMOUNT_DEFAULTS:
                    session["improv_style_key"] = want
        except Exception:
            pass
    return BackingContext(
        source="entry_jam",
        source_label=_SOURCE_LABELS["entry_jam"],
        generation_id=_entry_jam_generation_id,
        active_song_id=gen_song_id,
        song_title=jam_title,
        key=key,
        display_key=display_key,
        concert_key=concert_key,
        chart_display_key=chart_display_key,
        bpm=bpm,
        style=style,
        groove=rhythm_groove or backing_style,
        mood=mood,
        groove_intensity=groove_intensity,
        difficulty=difficulty,
        meter=meter,
        mode_label=mode_label,
        section=section,
        sections=selected_sections or section_labels,
        scope=scope,
        loops=int(session.get("backing_track_loops") or 2),
        progression=progression,
        progression_label=progression_label or " · ".join(progression[:4]),
        section_labels=section_labels,
        loop=True,
        jam_id=jam_id,
        entry_mode=entry_mode,
        bound_pick_key="",
        ensemble=str(getattr(snap, "ensemble", "") or ""),
        sealed_jam_snapshot=snap.to_dict(),
    )


def build_entry_jam_context(session: dict[str, Any]) -> BackingContext:
    stored = get_backing_context(session)
    stored_entry = str(getattr(stored, "entry_mode", "") or "") if stored is not None else ""
    stored_src = str(getattr(stored, "source", "") or "") if stored is not None else ""
    jam_uuid = str(session.get("_jam_session_generator_session_id") or "").strip()
    # The entry mode the musician launched from decides which jam this is. The
    # stored context is the *previous* Backing session: after Generator Backing
    # it said "Jam Session Generator", and a Style Jam launch reopened the
    # Generator's jam in its key. It is only a fallback when no launch is known.
    try:
        from backing_source_navigation import resolve_entry_jam_entry_mode as _launch_entry_fn

        launch_entry = str(_launch_entry_fn(session) or "").strip()
    except ImportError:
        launch_entry = ""
    if launch_entry in ("Style Jam Mode", "Jam Session Generator"):
        stored_entry = launch_entry
        stored_src = "entry_jam"
    try:
        from generated_workflow_artifact import live_jam_canonical_snapshot_for_render

        style_jam = "Style Jam" in stored_entry
        if (not style_jam) and (
            stored_src == "entry_jam"
            or stored_entry == "Jam Session Generator"
            or (jam_uuid and stored_src in {"", "entry_jam"})
        ):
            live_jam = live_jam_canonical_snapshot_for_render(session)
            if live_jam is not None:
                return _entry_jam_context_from_owner_snapshot(
                    session, live_jam, skip_coherence=True
                )
    except Exception:
        pass
    try:
        from generated_workflow_artifact import (
            BACKING_OWNER_ARTIFACT_SNAPSHOT_KEY,
            WorkflowOwnerIntegrityError,
            WORKFLOW_OWNER_INTEGRITY_FAILURE,
            WORKFLOW_OWNER_INTEGRITY_USER_MESSAGE_KEY,
            detect_cross_owner_handoff_fields,
            live_jam_canonical_snapshot_for_render,
            peek_backing_owner_artifact_snapshot,
            validate_owner_artifact_snapshot,
        )

        entry_guess = ""
        stored_entry = ""
        try:
            from backing_source_navigation import resolve_entry_jam_entry_mode

            entry_guess = str(resolve_entry_jam_entry_mode(session) or "").strip()
        except ImportError:
            entry_guess = str(session.get("improv_entry_mode") or "").strip()
        stored = get_backing_context(session)
        if stored is not None:
            stored_entry = str(getattr(stored, "entry_mode", "") or "").strip()
        if entry_guess == "Jam Session Generator" or (
            entry_guess not in ("Style Jam Mode", "Jam Session Generator")
            and stored_entry == "Jam Session Generator"
        ):
            live_jam = live_jam_canonical_snapshot_for_render(session)
            if live_jam is not None:
                return _entry_jam_context_from_owner_snapshot(session, live_jam)

        snap = peek_backing_owner_artifact_snapshot(session)
        if snap is not None:
            violations = validate_owner_artifact_snapshot(snap)
            violations.extend(detect_cross_owner_handoff_fields(session, snap))
            if not violations:
                return _entry_jam_context_from_owner_snapshot(session, snap)
            session[WORKFLOW_OWNER_INTEGRITY_USER_MESSAGE_KEY] = "\n".join(violations)
            raise WorkflowOwnerIntegrityError(violations[0] if violations else WORKFLOW_OWNER_INTEGRITY_FAILURE)
    except ImportError:
        pass
    except WorkflowOwnerIntegrityError:
        raise
    try:
        from studio_page_state import resolve_improv_song_source
    except ImportError:
        resolve_improv_song_source = lambda s: str(s.get("improv_song_source") or "Active song")  # type: ignore

    pick_key = _current_pick_key(session)
    try:
        from backing_source_navigation import resolve_entry_jam_entry_mode

        entry_mode = resolve_entry_jam_entry_mode(session)
    except ImportError:
        entry_mode = str(session.get("improv_entry_mode") or "Style Jam Mode").strip()
        if entry_mode == "Song-Based Improvisation":
            entry_mode = "Style Jam Mode"

    key, display_key, concert_key = _live_backing_concert_keys(session)
    sections_dict: dict[str, list[str]] = {}
    used_coherent_generated = False
    if entry_mode in {"Style Jam Mode", "Jam Session Generator"}:
        try:
            from musical_context_coherence import (
                CreativeBackingHandoffBlocked,
                raise_coherence_handoff_blocked,
                resolve_coherent_musical_context,
                validate_coherent_musical_context,
            )

            prefer = (
                ("style_jam",)
                if "Style Jam" in entry_mode
                else ("jam_session_generator",)
            )
            if stored is not None and str(getattr(stored, "source", "") or "") == "entry_jam":
                sealed = str(getattr(stored, "concert_key", "") or getattr(stored, "key", "") or "").strip()
                # Restore a remounted Style default (G) from the sealed visit.
                # Never clobber a live cycle (F→E) with a stale sealed snapshot.
                if sealed and "Style Jam" in entry_mode:
                    live_style = str(session.get("improv_style_key") or "").strip()
                    remount = live_style in {"", "G", "Eb", "G major", "Eb major"}
                    if not live_style or (live_style != sealed and remount):
                        session["improv_style_key"] = sealed
                elif sealed and entry_mode == "Jam Session Generator":
                    live_jam = str(session.get("improv_jam_key") or "").strip()
                    remount = live_jam in {"", "Eb", "Eb major"}
                    if not live_jam or (live_jam != sealed and remount):
                        session["improv_jam_key"] = sealed
            coherent = resolve_coherent_musical_context(session, prefer_owners=prefer)
            if coherent is not None:
                coherence_v = validate_coherent_musical_context(coherent)
                if coherence_v:
                    raise_coherence_handoff_blocked(session, coherence_v)
                key = display_key = concert_key = coherent.key_token
                sections_dict = copy.deepcopy(coherent.section_map)
                used_coherent_generated = True
        except CreativeBackingHandoffBlocked:
            raise
        except ImportError:
            pass

    if not used_coherent_generated:
        try:
            from creative_key_sync import creative_entry_concert_key

            creative_sel = str(creative_entry_concert_key(session) or "").strip()
            if entry_mode in {"Style Jam Mode", "Jam Session Generator"}:
                jam_key = ""
                if entry_mode == "Style Jam Mode":
                    jam_key = str(session.get("improv_style_key") or creative_sel or "").strip()
                else:
                    jam_key = str(creative_sel or session.get("improv_jam_key") or "").strip()
                if jam_key:
                    key = display_key = concert_key = jam_key
        except ImportError:
            pass
    if used_coherent_generated and entry_mode == "Jam Session Generator":
        try:
            from creative_key_sync import creative_entry_concert_key
            from music_theory import transpose_sections_dict

            widget = str(creative_entry_concert_key(session) or session.get("improv_jam_key") or "").strip()
            if widget and widget != key:
                if sections_dict:
                    sections_dict = transpose_sections_dict(sections_dict, key, widget)
                key = display_key = concert_key = widget
        except Exception:
            pass
    if used_coherent_generated and "Style Jam" in entry_mode:
        # Coherent snapshot may still be a leftover Jam Generator key (Eb)
        # after the user set Entry Style Practice Key to F.
        try:
            from creative_key_sync import creative_entry_concert_key
            from music_theory import transpose_sections_dict

            widget = str(creative_entry_concert_key(session) or "").strip()
            if widget and widget != key:
                if sections_dict:
                    sections_dict = transpose_sections_dict(sections_dict, key, widget)
                key = display_key = concert_key = widget
        except Exception:
            pass
    chart_display_key = _resolve_chart_display_key(session, concert_key)
    style_meta = session.get("improv_style_meta") if isinstance(session.get("improv_style_meta"), dict) else {}
    if entry_mode == "Jam Session Generator":
        style = str(session.get("improv_jam_style") or style_meta.get("style") or "Jazz Swing").strip() or "Jazz Swing"
        groove = str(session.get("improv_groove") or style_meta.get("groove") or style).strip()
        bpm = int(session.get("improv_jam_bpm") or style_meta.get("bpm") or 110)
        mood = str(session.get("improv_jam_mood") or style_meta.get("mood") or "Mellow").strip()
    else:
        style = str(session.get("improv_style") or style_meta.get("style") or "").strip() or "Jazz Swing"
        groove = str(session.get("improv_groove") or style_meta.get("groove") or style).strip()
        bpm = int(session.get("improv_style_bpm") or style_meta.get("bpm") or 110)
        mood = str(session.get("improv_mood") or style_meta.get("mood") or "Mellow").strip()
    _jam_blob_applied = False
    try:
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob

        ptr = get_active_workflow_pointer(session)
        owner = str(ptr.workflow_owner or "") if ptr else ""
        if owner in {"style_jam", "jam_session_generator"}:
            blob = get_workflow_blob(session, owner, str(ptr.workflow_session_id or ""))
            if blob is not None and int(getattr(blob, "tempo_bpm", 0) or 0) > 0:
                bpm = int(blob.tempo_bpm)
            if blob is not None:
                _jam_blob_applied = True
                if str(blob.style or "").strip():
                    style = str(blob.style).strip()
                if str(blob.mood or "").strip():
                    mood = str(blob.mood).strip()
                if str(blob.groove or "").strip():
                    groove = str(blob.groove).strip()
    except ImportError:
        pass
    if not _jam_blob_applied and entry_mode == "Jam Session Generator":
        # No workflow pointer (e.g. after a reload onto Backing): while Creative is not live, the jam on screen
        # (the persisted Backing context) outranks the Generator widgets' transient defaults.
        try:
            from generated_workflow_artifact import creative_jam_controls_live, stored_entry_jam_context

            _stored = (
                None if creative_jam_controls_live(session, "jam_session_generator")
                else stored_entry_jam_context(session, "jam_session_generator")
            )
            if _stored is not None:
                style = str(_stored.style or style)
                mood = str(_stored.mood or mood)
                bpm = int(_stored.bpm or bpm)
        except ImportError:
            pass

    from backing_musical_profile import normalize_backing_play_intensity
    from generated_workflow_artifact import owner_jam_performance_settings
    from songs.playback_defaults import normalize_groove_label

    # Each jam's own Groove intensity / Difficulty / Ensemble: the Generator no
    # longer reads Style Jam's widgets, and Difficulty never replaces Intensity.
    _jam_owner = "jam_session_generator" if entry_mode == "Jam Session Generator" else "style_jam"
    _jam_perf = owner_jam_performance_settings(
        session,
        _jam_owner,
        fallback_intensity=str(style_meta.get("groove_intensity") or style_meta.get("groove") or "")
        if _jam_owner == "style_jam"
        else "",
        fallback_level=str(style_meta.get("difficulty") or "") if _jam_owner == "style_jam" else "",
    )
    difficulty = _jam_perf["level"]
    groove_intensity = _jam_perf["intensity"]
    if _catalog_groove_label_leak(groove_intensity, style):
        groove_intensity = normalize_backing_play_intensity("")
    rhythm_groove = _entry_jam_rhythm_groove_label(
        style,
        str(session.get("improv_groove") or groove if entry_mode == "Jam Session Generator" else session.get("improv_groove") or ""),
    )
    backing_style = normalize_groove_label(style or "Pop groove")
    meter = str(
        session.get("improv_style_meter") or session.get("backing_time_signature") or "4/4"
    ).strip()
    import hashlib

    jam_id = hashlib.sha256(f"{entry_mode}|{style}|{concert_key}".encode()).hexdigest()[:12]
    mode_label = entry_mode.replace(" Mode", "").replace(" Generator", "")

    if not used_coherent_generated:
        sections_dict = _entry_jam_sections_dict(session, entry_mode)

    progression: list[str] = []
    progression_label = ""
    section_labels = list(sections_dict.keys())
    if sections_dict:
        try:
            from improvisation_intelligence import flatten_sections

            progression = flatten_sections(sections_dict)
            first_sec = next(iter(sections_dict.keys()), "")
            progression_label = first_sec if first_sec else (style or mode_label)
        except ImportError:
            for chords in sections_dict.values():
                if isinstance(chords, list):
                    progression.extend(str(c) for c in chords if str(c).strip())

    scope, section, selected_sections = _default_scope(session)
    try:
        import hashlib

        from backing_workflow_context import backing_scope_for_workflow

        wf: str = (
            "jam_session_generator"
            if entry_mode == "Jam Session Generator"
            else ("style_jam" if entry_mode == "Style Jam Mode" else "entry_jam")
        )
        fp_src = f"{wf}|{style}|{entry_mode}|{'/'.join(sorted(sections_dict.keys()))}"
        fp = hashlib.sha256(fp_src.encode()).hexdigest()[:16]
        scope, section, selected_sections = backing_scope_for_workflow(
            session,
            workflow_type=wf,  # type: ignore[arg-type]
            context_fingerprint=fp,
        )
    except ImportError:
        pass
    if not section and scope not in {"Full song", "Mission chord"}:
        section = str(session.get("improv_selected_section") or session.get("II_SELECTED_SECTION") or "").strip() or None
    if selected_sections:
        sections_dict = _filter_sections_dict(sections_dict, section=section, selected=selected_sections)
        section_labels = list(sections_dict.keys())
        if sections_dict:
            try:
                from improvisation_intelligence import flatten_sections

                progression = flatten_sections(sections_dict)
            except ImportError:
                progression = [c for chs in sections_dict.values() for c in chs]

    jam_title = (
        "Jam Session Generator"
        if entry_mode == "Jam Session Generator"
        else "Entry Style Jam"
    )
    gen_song_id = f"generated::{entry_mode}::{jam_id}"
    _entry_jam_generation_id = jam_generation_id_for(
        session, "jam_session_generator" if "Generator" in str(entry_mode or "") else "style_jam"
    )
    if (
        entry_mode in {"Style Jam Mode", "Jam Session Generator"}
        and progression
        and not used_coherent_generated
    ):
        try:
            from musical_context_coherence import (
                CreativeBackingHandoffBlocked,
                infer_major_tonic_from_progression,
                raise_coherence_handoff_blocked,
                validate_hybrid_generated_session_split,
            )

            hybrid_v = validate_hybrid_generated_session_split(
                session,
                declared_key=concert_key,
                progression=progression,
                style_id=style,
            )
            if hybrid_v:
                try:
                    from creative_key_sync import retranspose_generated_sections
                    from music_theory import normalize_root, semitone_distance, split_chord

                    from music_workflow_generated_session import declared_major_frame

                    inferred = infer_major_tonic_from_progression(progression)
                    # A MAJOR tonic is inferred: compare it with the declared key's major frame (a minor key's
                    # relative major), or a G minor jam is moved to E minor (see declared_major_frame).
                    dest_major = declared_major_frame(str(concert_key or ""))
                    if inferred and dest_major:
                        inf_root = normalize_root(split_chord(inferred)[0])
                        dest_root = normalize_root(split_chord(dest_major)[0])
                        if inf_root and dest_root and semitone_distance(inf_root, dest_root) != 0:
                            sections_dict = retranspose_generated_sections(
                                sections_dict,
                                from_key=inferred,
                                to_key=dest_major,
                            )
                            try:
                                from improvisation_intelligence import flatten_sections

                                progression = flatten_sections(sections_dict)
                            except ImportError:
                                progression = [
                                    str(c)
                                    for chs in sections_dict.values()
                                    if isinstance(chs, list)
                                    for c in chs
                                    if str(c).strip()
                                ]
                            hybrid_v = validate_hybrid_generated_session_split(
                                session,
                                declared_key=concert_key,
                                progression=progression,
                                style_id=style,
                            )
                except ImportError:
                    pass
            if hybrid_v:
                raise_coherence_handoff_blocked(session, hybrid_v)
        except CreativeBackingHandoffBlocked:
            raise
        except ImportError:
            pass
    return BackingContext(
        source="entry_jam",
        source_label=_SOURCE_LABELS["entry_jam"],
        generation_id=_entry_jam_generation_id,
        active_song_id=gen_song_id,
        song_title=jam_title,
        key=key,
        display_key=display_key,
        concert_key=concert_key,
        chart_display_key=chart_display_key,
        bpm=bpm,
        style=style,
        groove=rhythm_groove or backing_style,
        mood=mood,
        groove_intensity=groove_intensity,
        difficulty=difficulty,
        meter=meter,
        mode_label=mode_label,
        section=section,
        sections=selected_sections or section_labels,
        scope=scope,
        loops=int(session.get("backing_track_loops") or 2),
        progression=progression,
        progression_label=progression_label or " · ".join(progression[:4]),
        section_labels=section_labels,
        loop=True,
        jam_id=jam_id,
        entry_mode=entry_mode,
        bound_pick_key="" if entry_mode in {"Style Jam Mode", "Jam Session Generator"} else pick_key,
        ensemble=_jam_perf["ensemble"],
    )


def build_mission_context(session: dict[str, Any]) -> BackingContext:
    """Derive Mission BackingContext from sealed/canonical Mission state.

    Read/sync/release safe: does **not** assign the global ``display_key`` or
    ``concert_key`` session widgets. Those commits belong on intentional Mission
    ownership transitions (``stamp_mission_backing_handoff``,
    ``open_backing_from_creative`` Mission seal via ``safe_assign_display_key``,
    ``commit_mission_sidebar_practice_key``).

    Calling this while hydrating Catalog / releasing Creative (e.g.
    ``_mission_sections_from_session`` → ``sync_creative_session_from_session``)
    must not rewrite the active Catalog Practice Key or throw Streamlit's
    post-widget ``display_key`` assignment error.
    """
    try:
        from mission_song_backing_style import sync_mission_style_from_song

        sync_mission_style_from_song(session)
    except ImportError:
        pass
    pick_key = _current_pick_key(session)
    key, display_key, concert_key = _display_keys_from_session(session)
    chart_display_key = _resolve_chart_display_key(session, concert_key)
    # Mission owner contract outranks leftover catalog pick / blob Practice Key
    # for the *returned context* only — never mutate global PK widgets here.
    try:
        from mission_owner_contract import (
            HANDOFF_PRACTICE_KEY,
            HANDOFF_WRITTEN_KEY,
            resolve_mission_owner_context,
        )

        # Prefer sealed handoff Practice (F) over Original-echo / written display (G).
        sealed_practice = str(session.get(HANDOFF_PRACTICE_KEY) or "").strip()
        sealed_written = str(session.get(HANDOFF_WRITTEN_KEY) or "").strip()
        owner = resolve_mission_owner_context(session)
        practice = sealed_practice or str(owner.practice_key or "").strip()
        if practice:
            concert_key = practice
            display_key = practice
            key = practice
            # Mission-scoped mirror only (not the sidebar Practice Key widget).
            session["improv_mission_concert_key"] = practice
        written = sealed_written or str(owner.written_key or "").strip()
        if written:
            chart_display_key = written
        else:
            chart_display_key = _resolve_chart_display_key(session, concert_key)
        if str(owner.underlying_pick or "").strip():
            pick_key = str(owner.underlying_pick).strip()
        try:
            from mission_owner_contract import _mission_handoff_diag

            _mission_handoff_diag(
                "build_mission_context_keys",
                {
                    "practice": practice,
                    "written": chart_display_key,
                    "sealed_practice": sealed_practice,
                    "owner_practice": str(owner.practice_key or ""),
                    "display_key_session": str(session.get("display_key") or ""),
                    "original": str(session.get("original_key") or ""),
                    "pk_commit": str(session.get("_pk_user_commit_token") or ""),
                },
            )
        except Exception:
            pass
    except ImportError:
        try:
            from creative_key_sync import canonical_mission_practice_key

            mission_pk = str(canonical_mission_practice_key(session) or "").strip()
            if mission_pk:
                concert_key = mission_pk
                display_key = mission_pk
                key = mission_pk
                chart_display_key = _resolve_chart_display_key(session, concert_key)
                session["improv_mission_concert_key"] = mission_pk
        except ImportError:
            pass
    mission_id = str(session.get("improv_active_mission") or session.get("improv_mission_pick") or "").strip()
    try:
        from mission_song_backing_style import mission_style_meta

        style_meta = mission_style_meta(session)
    except ImportError:
        style_meta = session.get("improv_style_meta") if isinstance(session.get("improv_style_meta"), dict) else {}

    chords_flat = session.get("improv_mission_chord_options")
    idx = int(session.get("ii_selected_chord_index") or session.get("II_SELECTED_CHORD_INDEX") or 0)
    target_chord = ""
    canonical_target = ""
    try:
        from creative_chord_selection_authority import (
            ensure_mission_chord_snapshot,
            read_authoritative_mission_chord_selection,
            read_mission_chord_snapshot,
            seal_mission_chord_snapshot,
        )

        example = session.get("improv_mission_example")
        motif = example.motif if example is not None and isinstance(getattr(example, "motif", None), dict) else {}
        example_concert = ""
        if isinstance(motif, dict):
            example_concert = str(motif.get("_concert_chord") or "").strip()
        if example_concert and not read_mission_chord_snapshot(session):
            seal_mission_chord_snapshot(
                session,
                concert_chord=example_concert,
                section=str(session.get("ii_selected_section") or "").strip(),
                chord_index=int(session.get("ii_selected_chord_index") or 0),
            )
        ensure_mission_chord_snapshot(session)
        auth_ch, _auth_sec, _auth_idx = read_authoritative_mission_chord_selection(session)
        if auth_ch:
            canonical_target = str(auth_ch).strip()
    except ImportError:
        pass
    if not canonical_target:
        canonical_target = str(
            session.get("ii_selected_chord") or session.get("II_SELECTED_CHORD") or ""
        ).strip()
    if not canonical_target and isinstance(chords_flat, list) and chords_flat:
        idx = max(0, min(idx, len(chords_flat) - 1))
        canonical_target = str(chords_flat[idx] or "").strip()
    target_chord = canonical_target

    # Keep canonical concert identity for theory; player-facing progression for
    # Mission Backing display must follow the preserved Instrument/Shape context.
    try:
        from effective_practice_context import musician_facing_chart_key, musician_facing_chord

        concert = str(
            session.get("improv_mission_concert_key")
            or session.get("concert_key")
            or concert_key
            or ""
        ).strip()
        # Never treat written display_key as concert Practice.
        if not concert:
            concert = str(session.get("display_key") or "").strip()
        chart = chart_display_key or (musician_facing_chart_key(session, concert) if concert else "")
        src = canonical_target or target_chord
        if concert and chart and src:
            target_chord = musician_facing_chord(src, concert_key=concert, chart_key=chart)
    except ImportError:
        pass
    if canonical_target:
        session["_mission_backing_canonical_chord"] = canonical_target

    section = str(
        session.get("ii_selected_section")
        or session.get("II_SELECTED_SECTION")
        or session.get("improv_selected_section")
        or ""
    ).strip() or None

    progression: list[str] = []
    if target_chord:
        # The audio reads ``progression`` as CONCERT chords, so it must carry the concert chord. The player-facing
        # (written / Shape) chord is only the label (``target_chord`` below): projecting it into the progression made
        # a written-key Mission sound the written chord (concert B7 played as G#7 for an alto chart).
        progression = [canonical_target or target_chord]
        session["improv_mission_progression"] = progression
    else:
        stored = session.get("improv_mission_progression")
        if isinstance(stored, list):
            progression = [str(c) for c in stored if str(c).strip()]
        else:
            home = session.get("home_sections") if isinstance(session.get("home_sections"), dict) else {}
            if home:
                try:
                    from improvisation_intelligence import flatten_sections

                    progression = flatten_sections(home, section_names=[section] if section else None)
                except ImportError:
                    pass

    bpm = source_owned_default_bpm(
        style_meta.get("bpm"), session.get("improv_style_bpm"), _canonical_active_song_bpm(session)
    )
    groove = source_owned_default_groove(
        groove=style_meta.get("groove") or session.get("improv_groove"),
        style=style_meta.get("style") or session.get("improv_style"),
        fallback=_canonical_active_song_groove(session),
    )
    style = str(style_meta.get("style") or session.get("improv_style") or "").strip()
    meter = str(
        style_meta.get("meter") or session.get("improv_style_meter") or session.get("backing_time_signature") or "4/4"
    ).strip()
    scope = "Mission chord"
    section_label = section or (f"Chord · {target_chord}" if target_chord else "Mission")
    loops = int(session.get("backing_track_loops") or session.get("improv_mission_loops") or 4)
    song_title = _song_title_from_session(session)
    if target_chord and section:
        progression_label = f"{section} · {target_chord}"
    elif target_chord:
        progression_label = target_chord
    else:
        progression_label = mission_id or "Mission"

    if not str(session.get("_mission_backing_opened_pk") or "").strip():
        session["_mission_backing_opened_pk"] = str(concert_key or display_key or key or "").strip()

    # Keep returned Mission Practice Key from the Mission owner contract — do not
    # let leftover catalog blob authority (Say G) overwrite Trial F on the
    # BackingContext. Still do not write global display_key / concert_key here.
    try:
        from creative_key_sync import canonical_mission_practice_key

        practice_token = str(canonical_mission_practice_key(session) or "").strip()
        if practice_token:
            key = practice_token
            display_key = practice_token
            concert_key = practice_token
            chart_display_key = _resolve_chart_display_key(session, concert_key)
            session["improv_mission_concert_key"] = practice_token
    except ImportError:
        try:
            from musical_context_authority import resolve_authoritative_practice_key

            pk = resolve_authoritative_practice_key(session)
            practice_token = pk.practice_key_token
            if practice_token:
                key = practice_token
                display_key = practice_token
                concert_key = practice_token
                chart_display_key = _resolve_chart_display_key(session, concert_key)
        except ImportError:
            pass

    # MC3.1: a 2 / 3-chord Mission loops its span (same Mission owner, same Practice Key
    # authority as above — only the looped chords change).
    try:
        from mission_span_backing import active_span_backing, span_backing_label, span_backing_progression

        span_payload = active_span_backing(session)
        if span_payload:
            span_concert = str(concert_key or key or "").strip()
            span_prog = span_backing_progression(session, span_payload, span_concert)
            if span_prog:
                progression = span_prog
                scope = "Mission span"
                span_sec = str(span_payload.get("section_label") or "").strip()
                section_label = span_sec or "Mission span"
                chords_label = span_backing_label(session, span_payload, span_concert)
                progression_label = f"{span_sec} · {chords_label}" if span_sec else chords_label
    except ImportError:
        pass

    return BackingContext(
        source="mission",
        source_label="Mission Backing Jam",
        active_song_id=pick_key,
        song_title=song_title,
        key=key,
        display_key=display_key,
        concert_key=concert_key,
        chart_display_key=chart_display_key,
        bpm=bpm,
        style=style,
        groove=groove,
        meter=meter,
        section=section_label,
        scope=scope,
        loops=loops,
        progression=progression,
        progression_label=progression_label,
        loop=True,
        mission_id=mission_id or None,
        bound_pick_key=pick_key,
    )


@on_active_custom_song()
def _custom_progression_sections_at_concert_key(
    session: dict[str, Any],
    *,
    concert_key: str = "",
    active: dict[str, Any] | None = None,
) -> tuple[dict[str, list[str]], list[str]]:
    """CPL section dict and flat progression in the current practice concert key."""
    try:
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            all_chords_from_lab_sections,
            display_sections_for_key,
            ensure_original_structure,
            sections_to_chord_lists,
            written_home_key,
        )
    except ImportError:
        return {}, []

    active = ensure_original_structure(active or session.get(CPL_ACTIVE_KEY) or {})
    practice = str(
        concert_key or session.get("display_key") or session.get("concert_key") or ""
    ).strip()
    if not practice:
        try:
            from creative_source_ownership_contract import resolve_custom_saved_original_key

            practice = str(
                resolve_custom_saved_original_key(session, active)
                or active.get("original_key_center")
                or "C"
            ).strip() or "C"
        except ImportError:
            practice = str(active.get("original_key_center") or written_home_key(active) or "C").strip() or "C"
    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(session):
            try:
                from creative_source_ownership_contract import resolve_custom_saved_original_key

                original = str(
                    resolve_custom_saved_original_key(session, active)
                    or active.get("original_key_center")
                    or "C"
                ).strip() or "C"
            except ImportError:
                original = str(active.get("original_key_center") or written_home_key(active) or "C").strip() or "C"
            practice = resolve_practice_concert_key_for_song(session, original, fallback=practice)
    except ImportError:
        pass
    try:
        from custom_progression_lab import cpl_draft_written_key, transpose_lab_sections

        home = str(cpl_draft_written_key(active) or active.get("original_key_center") or "C").strip() or "C"
        try:
            from creative_source_ownership_contract import resolve_custom_saved_original_key

            home = str(resolve_custom_saved_original_key(session, active) or home).strip() or home
        except ImportError:
            pass
        original_sections = active.get("original_sections") or {}
        transposed = transpose_lab_sections(original_sections, home, practice)
    except Exception:
        transposed = display_sections_for_key(active, practice)
    sections = sections_to_chord_lists(transposed)
    progression = all_chords_from_lab_sections(transposed)
    return sections, progression


@on_active_custom_song()
def build_custom_progression_context(session: dict[str, Any]) -> BackingContext:
    try:
        from custom_progression_lab import (
            CPL_ACTIVE_KEY,
            ensure_original_structure,
            written_home_key,
        )
        from songs.music_source import custom_pick_key_for
    except ImportError:
        return build_regular_song_context(session)

    active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or {})
    name = str(active.get("name") or "Custom progression").strip()
    revision = str(active.get("id") or active.get("revision") or "").strip()
    pick_key = custom_pick_key_for(active)
    try:
        from creative_source_ownership_contract import resolve_custom_saved_original_key

        home_key = str(
            resolve_custom_saved_original_key(session, active)
            or active.get("original_key_center")
            or "C"
        ).strip()
    except ImportError:
        home_key = str(written_home_key(active) or active.get("original_key_center") or "C").strip()
    # Custom sticky wins. Otherwise prefer live PK only when it is not leftover
    # Catalog bleed (Perfect G while Trial Original is D). Intentional Custom PK
    # edits (live E with home D) must still transpose.
    display_key = home_key
    concert_key = home_key
    sticky = ""
    try:
        from songs.practice_key_state import get_practice_concert_key

        sticky = str(get_practice_concert_key(session, pick_key, default="") or "").strip()
    except ImportError:
        sticky = ""
    if sticky:
        concert_key = display_key = sticky
    else:
        _, live_display, live_concert = _live_backing_concert_keys(session)
        live = str(live_concert or live_display or "").strip()
        catalog_bleed = False
        if live and live != home_key:
            try:
                from songs.practice_key_state import get_practice_concert_key as _get_pk

                cat_pick = str(session.get("active_catalog_pick_key") or "").strip()
                if cat_pick and not cat_pick.startswith("custom::"):
                    cat_sticky = str(_get_pk(session, cat_pick, default="") or "").strip()
                    if cat_sticky and live == cat_sticky:
                        catalog_bleed = True
            except Exception:
                catalog_bleed = False
        if live and not catalog_bleed:
            concert_key = display_key = live
    try:
        from practice_key_mode import is_fixed_practice_key_mode, resolve_practice_concert_key_for_song

        if is_fixed_practice_key_mode(session):
            concert_key = display_key = resolve_practice_concert_key_for_song(
                session,
                home_key,
                pick_key=pick_key,
                fallback=concert_key or display_key or home_key,
            )
    except ImportError:
        pass
    sections, progression = _custom_progression_sections_at_concert_key(
        session,
        concert_key=concert_key,
        active=active,
    )

    label = name
    if progression:
        label = f"{name} · {'–'.join(progression[:4])}"

    default_bpm = source_owned_default_bpm(active.get("bpm"))
    try:
        from songs.practice_key_state import resolve_source_bpm_for_pick

        bpm = resolve_source_bpm_for_pick(session, pick_key, default_bpm=default_bpm)
    except ImportError:
        bpm = default_bpm
    try:
        from backing_play_session import current_backing_play_bpm

        live = int(current_backing_play_bpm(session, default=0) or 0)
        if live > 0:
            bpm = live
    except Exception:
        pass

    return BackingContext(
        source="custom_progression",
        source_label=_SOURCE_LABELS["custom_progression"],
        active_song_id=pick_key,
        song_title=name,
        key=home_key,
        display_key=display_key,
        concert_key=concert_key,
        bpm=bpm,
        style=str(active.get("progression_style") or "").strip(),
        groove=source_owned_default_groove(
            groove=active.get("groove_style"), style=active.get("progression_style"), title=name
        ),
        scope=str(session.get("backing_track_scope") or "Full song"),
        loops=int(active.get("loops") or session.get("backing_track_loops") or 2),
        meter=str(active.get("time_signature") or "4/4").strip() or "4/4",
        progression=progression,
        progression_label=label,
        loop=True,
        custom_revision_id=revision or None,
        bound_pick_key=pick_key,
    )


def build_composition_song_context(
    session: dict[str, Any],
    *,
    doc: dict[str, Any] | None = None,
    write_global_keys: bool = True,
) -> BackingContext:
    """Backing context for an active Composition document (Songs / Karaoke).

    ``write_global_keys=False`` builds a playback snapshot only. Karaoke Now
    Singing must not project the entry key into the sidebar Practice Key.
    """
    try:
        from composition_songs_bridge import (
            composition_as_chart_active,
            composition_home_key,
            composition_pick_key_for,
            composition_title,
            find_composition_document,
        )
        from composition_session_state import get_active_document
        from custom_progression_lab import (
            all_chords_from_lab_sections,
            sections_to_chord_lists,
        )
    except ImportError:
        return build_regular_song_context(session)

    active_doc = doc if isinstance(doc, dict) else get_active_document(session)
    if not isinstance(active_doc, dict):
        pick = _current_pick_key(session)
        active_doc = find_composition_document(session, pick) if pick else None
    if not isinstance(active_doc, dict):
        try:
            from composition_songs_bridge import ensure_generic_composition_document

            active_doc = ensure_generic_composition_document(session)
        except Exception:
            active_doc = None
    if not isinstance(active_doc, dict):
        # Still Composition-owned: never silently rewrite to Catalog/Custom.
        return BackingContext(
            source="composition_song",
            source_label="Composition song",
            active_song_id="",
            song_title="My Composition",
            key="C",
            display_key="C",
            concert_key="C",
            bpm=source_owned_default_bpm(),
            style="",
            groove=source_owned_default_groove(),
            scope=str(session.get("backing_track_scope") or "Full song"),
            loops=int(session.get("backing_track_loops") or 2),
            progression=["C", "Am", "F", "G"],
            progression_label="My Composition",
            loop=True,
            custom_revision_id=None,
            bound_pick_key="",
        )

    projected = composition_as_chart_active(active_doc)
    name = composition_title(active_doc)
    pick_key = composition_pick_key_for(active_doc)
    revision = str(active_doc.get("id") or "").strip()
    home_key = composition_home_key(active_doc)
    # Composition Practice Key is the per-identity canonical record, not the
    # leftover live Original G or a Custom/Catalog display_key.
    try:
        from composition_songs_bridge import resolve_composition_canonical_keys

        _home, practice = resolve_composition_canonical_keys(session, active_doc)
        concert_key = display_key = str(practice or _home or home_key).strip() or home_key
        home_key = str(_home or home_key).strip() or home_key
    except ImportError:
        try:
            from practice_key_mode import resolve_practice_concert_key_for_song

            concert_key = display_key = resolve_practice_concert_key_for_song(
                session,
                home_key,
                pick_key=pick_key,
                fallback=home_key,
            )
        except ImportError:
            concert_key = display_key = home_key
    # Keep global live keys aligned with this Composition authority so sidebar,
    # card badge, and playback cannot diverge after a Custom→Composition switch.
    # Never assign display_key directly after sidebar widgets exist.
    # Karaoke playback passes write_global_keys=False: the entry key stays on
    # the context and must not become Now Editing's sidebar key.
    if write_global_keys:
        try:
            from backing_source_navigation import karaoke_blocks_composition_reclaim

            if karaoke_blocks_composition_reclaim(session):
                write_global_keys = False
        except ImportError:
            pass
    if write_global_keys:
        try:
            from session_widget_safe import reconcile_practice_key_fields

            reconcile_practice_key_fields(session, authoritative=display_key)
        except ImportError:
            session["concert_key"] = concert_key
            if not session.get("_streamlit_widgets_locked_this_run"):
                session["display_key"] = display_key
                session.pop("_pending_display_key", None)
            else:
                session["_pending_display_key"] = display_key

    # The same ordered form the chart bundle and player use. The CPL helpers
    # (ensure_original_structure) dropped repeated sections such as "Verse 2".
    try:
        from composition_songs_bridge import composition_playback_sections

        sections = composition_playback_sections(active_doc, concert_key)
        progression = [chord for row in sections.values() for chord in row]
    except Exception:
        sections = sections_to_chord_lists(projected.get("original_sections") or {})
        progression = all_chords_from_lab_sections(projected.get("original_sections") or {})

    label = name
    if progression:
        label = f"{name} · {'–'.join(progression[:4])}"

    default_bpm = source_owned_default_bpm(projected.get("bpm"))
    try:
        from songs.practice_key_state import resolve_source_bpm_for_pick

        bpm = resolve_source_bpm_for_pick(session, pick_key, default_bpm=default_bpm)
    except ImportError:
        bpm = default_bpm

    # The composition's own saved style is the song style (projected from the
    # document, never from Custom/session leftovers). "Auto" is only an
    # arrangement groove mode and must never replace a configured style.
    style = str(projected.get("progression_style") or "").strip() or "Pop"
    # Groove (the arrangement feel) keeps its own rules: a generic "My Composition" with an
    # authored Auto feel stays Auto. That is a playback mode, not the song's style above.
    groove = str(projected.get("groove_style") or "Auto").strip() or "Auto"
    if groove.lower() in {"", "none", "null"} or name.strip() == "My Composition":
        authored = ""
        try:
            g = active_doc.get("global") if isinstance(active_doc.get("global"), dict) else {}
            authored = str((g or {}).get("groove_style") or "").strip()
        except Exception:
            authored = ""
        if name.strip() == "My Composition" and authored.lower() in {"", "auto", "none", "null"}:
            groove = "Auto"

    return BackingContext(
        source="composition_song",
        source_label="Composition song",
        active_song_id=pick_key,
        song_title=name,
        key=home_key,
        display_key=display_key,
        concert_key=concert_key,
        bpm=bpm,
        style=style,
        groove=groove,
        scope=str(session.get("backing_track_scope") or "Full song"),
        loops=int(projected.get("loops") or session.get("backing_track_loops") or 2),
        meter=str(projected.get("time_signature") or "4/4"),
        progression=progression,
        progression_label=label,
        loop=True,
        custom_revision_id=revision or None,
        bound_pick_key=pick_key,
    )


@on_active_custom_song()
def is_backing_context_valid(session: dict[str, Any], ctx: BackingContext | None = None) -> bool:
    ctx = ctx or get_backing_context(session)
    if ctx is None:
        return False
    if ctx.source == "regular_song":
        # Song-change must invalidate stale catalog Backing (E2/E4).
        # A Karaoke Catalog entry bound to Now Singing is valid even when
        # Now Editing is Composition — comparing it to the global pick made
        # every run look stale and kept the card on Starting….
        try:
            from backing_source_navigation import _karaoke_voice_singing_pick

            singing = _karaoke_voice_singing_pick(session)
            bound_singing = str(ctx.bound_pick_key or ctx.active_song_id or "").strip()
            if singing and bound_singing == singing and not singing.startswith(
                ("composition::", "custom::")
            ):
                return True
        except ImportError:
            pass
        current_pick = _current_pick_key(session)
        bound = str(ctx.bound_pick_key or ctx.active_song_id or "").strip()
        if bound and current_pick:
            try:
                from songs.music_source import _pick_keys_match

                if not _pick_keys_match(bound, current_pick, session_state=session):
                    return False
            except ImportError:
                if bound != current_pick:
                    return False
        return True
    if ctx.source == "custom_progression":
        if ctx.custom_revision_id:
            try:
                from custom_progression_lab import CPL_ACTIVE_KEY, ensure_original_structure

                active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or {})
                revision = str(active.get("id") or active.get("revision") or "").strip()
                if revision and revision != ctx.custom_revision_id:
                    return False
            except ImportError:
                pass
        return True
    if ctx.source == "composition_song":
        try:
            from backing_source_navigation import karaoke_singing_composition_pick

            singing_comp = karaoke_singing_composition_pick(session)
            if singing_comp and str(ctx.bound_pick_key or "") == singing_comp:
                return True
        except ImportError:
            pass
        if ctx.custom_revision_id:
            try:
                from composition_session_state import get_active_document

                active = get_active_document(session) or {}
                revision = str(active.get("id") or "").strip()
                if revision and revision != ctx.custom_revision_id:
                    return False
            except ImportError:
                pass
        current_pick = _current_pick_key(session)
        if ctx.bound_pick_key and current_pick and ctx.bound_pick_key != current_pick:
            return False
        return True
    if ctx.source in {"entry_jam", "mission", "song_improv"}:
        if ctx.source == "mission":
            current_mission = str(session.get("improv_active_mission") or "").strip()
            if ctx.mission_id and current_mission and ctx.mission_id != current_mission:
                return False
        bound = str(ctx.bound_pick_key or "").strip()
        composition_overlay = str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() == "composition" or str(
            getattr(ctx, "sbi_source_owner", "") or ""
        ).strip() == "Composition"
        if composition_overlay:
            return True
        # Custom SBI (and custom-bound specialized overlays) may temporarily bind to
        # custom:: while Global Active Catalog remains a different song. That is not
        # invalid — validate against CPL revision, not catalog pick identity.
        custom_overlay = bool(ctx.custom_revision_id) or bound.lower().startswith("custom")
        if custom_overlay:
            if ctx.custom_revision_id:
                try:
                    from custom_progression_lab import CPL_ACTIVE_KEY, ensure_original_structure
                    from songs.music_source import LAST_CUSTOM_STATE_KEY, cpl_active_is_substantive

                    active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or {})
                    if not cpl_active_is_substantive(active):
                        snap = session.get(LAST_CUSTOM_STATE_KEY)
                        if isinstance(snap, dict) and isinstance(snap.get("active"), dict):
                            active = ensure_original_structure(snap["active"])
                    revision = str(active.get("id") or active.get("revision") or "").strip()
                    if (
                        revision
                        and revision != ctx.custom_revision_id
                        and cpl_active_is_substantive(active)
                    ):
                        return False
                except ImportError:
                    try:
                        from custom_progression_lab import CPL_ACTIVE_KEY, ensure_original_structure

                        active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or {})
                        revision = str(active.get("id") or active.get("revision") or "").strip()
                        if revision and revision != ctx.custom_revision_id:
                            return False
                    except ImportError:
                        pass
            return True
        current_pick = _current_pick_key(session)
        if bound and current_pick:
            try:
                from songs.music_source import _pick_keys_match

                if not _pick_keys_match(bound, current_pick, session_state=session):
                    return False
            except ImportError:
                if bound != current_pick:
                    return False
        return True
    return False


def invalidate_if_song_changed(session: dict[str, Any], new_pick_key: str | None = None) -> bool:
    """Clear stale Creative backing when active song changes. Returns True if reset."""
    ctx = get_backing_context(session)
    if ctx is None or ctx.source == "regular_song":
        return False
    if str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() == "composition":
        return False
    current = str(new_pick_key or _current_pick_key(session)).strip()
    if not current or not ctx.bound_pick_key:
        return False
    if ctx.bound_pick_key == current:
        return False
    reset_backing_on_active_song_change(session, new_pick_key=current)
    return True


def reset_backing_on_active_song_change(
    session: dict[str, Any],
    *,
    new_pick_key: str = "",
    practice_concert_key: str = "",
) -> BackingContext:
    """Active song changed: catalog/custom regular backing owns studio; preserve creative_session."""
    # Explicit Mission/SBI/Jam Backing visit must survive sticky/identity restore and
    # Practice Key mutation. Workspace restore under Custom GA must not reclaim.
    # Do not require studio_page==backing — post-nav restore often runs before page
    # widgets hydrate, and that is exactly when Custom reclaim was winning.
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if handoff in {"mission", "song_improv", "entry_jam"} and not session.get(
        "_backing_released_specialized_context"
    ):
        existing = get_backing_context(session)
        if existing is not None and str(getattr(existing, "source", "") or "") == handoff:
            try:
                from mission_pk_reclaim_trace import note_mission_pk_reclaim

                note_mission_pk_reclaim(
                    session,
                    writer="reset_backing_on_active_song_change:skipped_specialized",
                    extra={"handoff": handoff, "new_pick_key": str(new_pick_key or "")},
                )
            except ImportError:
                pass
            return existing
        # Ctx briefly cleared during restore — reopen specialized, never Custom.
        try:
            from mission_pk_reclaim_trace import note_mission_pk_reclaim

            note_mission_pk_reclaim(
                session,
                writer="reset_backing_on_active_song_change:reopen_specialized",
                extra={"handoff": handoff, "had_ctx": existing is not None},
            )
        except ImportError:
            pass
        try:
            from music_source_ownership import (
                activate_entry_jam_ownership,
                activate_mission_ownership,
                activate_sbi_ownership,
            )

            if handoff == "mission":
                reopened = activate_mission_ownership(session)
            elif handoff == "song_improv":
                reopened = activate_sbi_ownership(session)
            else:
                reopened = activate_entry_jam_ownership(session)
            if reopened is not None:
                return reopened
        except ImportError:
            pass
        if existing is not None:
            return existing
    _release_creative_backing_ownership(session)
    try:
        from songs.key_state import PENDING_DISPLAY_KEY
    except ImportError:
        PENDING_DISPLAY_KEY = "_pending_display_key"  # type: ignore[misc,assignment]

    pending = str(session.get(PENDING_DISPLAY_KEY) or "").strip()
    live_display = str(session.get("display_key") or session.get("concert_key") or "").strip()
    concert = str(practice_concert_key or pending or "").strip()
    if not concert:
        try:
            from songs.practice_key_state import (
                resolve_practice_concert_key_for_pick,
                resolve_practice_source_pick,
            )

            pick_for_key = str(new_pick_key or _current_pick_key(session) or resolve_practice_source_pick(session) or "").strip()
            if pick_for_key:
                concert = resolve_practice_concert_key_for_pick(
                    session,
                    pick_for_key,
                    original_key=str(_original_key_for_active_song(session) or live_display or ""),
                ).strip()
        except ImportError:
            pass
    if not concert:
        # Composition-owned sessions keep the live Practice Key across Backing
        # navigation/refresh; Catalog/Custom song *changes* still snap to original.
        try:
            from songs.music_source import composition_song_is_active, cpl_session_is_active, is_custom_progression

            if (
                composition_song_is_active(session)
                or cpl_session_is_active(session)
                or is_custom_progression(session)
            ) and live_display:
                concert = live_display
            else:
                concert = str(_original_key_for_active_song(session) or "").strip()
        except ImportError:
            concert = str(_original_key_for_active_song(session) or live_display or "").strip()
    if concert:
        _apply_original_song_display_key(session, concert)

    try:
        from songs.bpm_state import LAST_BPM_SONG

        session.pop(LAST_BPM_SONG, None)
    except ImportError:
        session.pop("_last_bpm_song", None)
    session.pop("last_backing_defaults_song_id", None)

    try:
        from songs.music_source import (
            USER_CATALOG_SOURCE_CHOICE_KEY,
            composition_song_is_active,
            cpl_session_is_active,
            is_custom_progression,
            set_catalog_source,
            set_custom_source,
        )

        pick = str(new_pick_key or _current_pick_key(session) or "").strip()
        composition_pick = pick.startswith("composition::") or composition_song_is_active(session)
        custom_pick = pick.startswith("custom::") or (
            cpl_session_is_active(session) or is_custom_progression(session)
        )
        catalog_pick = bool(
            pick
            and not pick.startswith("custom::")
            and not pick.startswith("composition::")
        )
        user_chose_catalog = bool(session.get(USER_CATALOG_SOURCE_CHOICE_KEY))
        if composition_pick and not user_chose_catalog:
            try:
                from composition_songs_bridge import set_composition_source

                set_composition_source(session)
            except ImportError:
                pass
            # Do not stamp BACKING_PREF_CUSTOM for Composition — that preference
            # later reactivates Custom ownership on Songs→Backing navigation.
            try:
                session.pop("backing_source_preference", None)
            except Exception:
                pass
            ctx = build_composition_song_context(session)
        elif custom_pick and not user_chose_catalog and not catalog_pick:
            set_custom_source(session)
            set_backing_source_preference(session, BACKING_PREF_CUSTOM)
            ctx = build_custom_progression_context(session)
        elif catalog_pick or user_chose_catalog or (
            not cpl_session_is_active(session)
            and not is_custom_progression(session)
            and not composition_song_is_active(session)
        ):
            set_catalog_source(session)
            set_backing_source_preference(session, BACKING_PREF_CATALOG)
            # Prefer the new catalog pick for bound ids even when ASS/live pick
            # still lags on composition:: for one frame.
            ctx = build_regular_song_context(
                session,
                pick_key=pick if catalog_pick else "",
            )
        else:
            set_custom_source(session)
            set_backing_source_preference(session, BACKING_PREF_CUSTOM)
            ctx = build_custom_progression_context(session)
    except ImportError:
        set_backing_source_preference(session, BACKING_PREF_CATALOG)
        ctx = build_regular_song_context(session)

    set_backing_context(session, ctx, trace_caller="backing_context:reset_backing_on_active_song_change")
    try:
        apply_backing_context_to_session(session, ctx, widget_safe=True)
    except Exception:
        pass
    _ = new_pick_key
    return ctx


def invalidate_if_mission_changed(session: dict[str, Any]) -> bool:
    ctx = get_backing_context(session)
    if ctx is None or ctx.source != "mission":
        return False
    current = str(session.get("improv_active_mission") or "").strip()
    if ctx.mission_id and current and ctx.mission_id != current:
        clear_backing_context(session)
        return True
    return False


def invalidate_if_progression_changed(session: dict[str, Any]) -> bool:
    ctx = get_backing_context(session)
    if ctx is None or ctx.source != "custom_progression":
        return False
    if not is_backing_context_valid(session, ctx):
        clear_backing_context(session)
        return True
    return False


def context_is_stale(session: dict[str, Any]) -> bool:
    ctx = get_backing_context(session)
    if ctx is None:
        return False
    return not is_backing_context_valid(session, ctx)


def format_backing_context_banner(
    ctx: BackingContext | None,
    *,
    practice_concert_key: str = "",
    applied_bpm: int | None = None,
    mission_chord: str = "",
    header_from_key: str = "",
) -> str:
    if ctx is None:
        return ""
    resolved_concert = str(practice_concert_key or "").strip()
    try:
        bpm_display = int(applied_bpm) if applied_bpm is not None else int(ctx.bpm or 0)
    except (TypeError, ValueError):
        bpm_display = int(ctx.bpm or 0)
    if ctx.source == "regular_song":
        parts = ["Backing source: Catalog song"]
        if ctx.song_title:
            parts.append(ctx.song_title)
        concert = resolved_concert or str(ctx.display_key or "").strip()
        if concert:
            parts.append(concert)
        if bpm_display:
            parts.append(f"{bpm_display} BPM")
        return " · ".join(parts)
    if ctx.source == "composition_song":
        parts = ["Backing source: Composition"]
        if ctx.song_title:
            parts.append(ctx.song_title)
        concert = resolved_concert or str(ctx.concert_key or ctx.display_key or "").strip()
        if concert:
            parts.append(concert)
        if ctx.bpm:
            parts.append(f"{ctx.bpm} BPM")
        return " · ".join(parts)
    if ctx.source == "entry_jam":
        parts = ["Backing source: Entry & Jam"]
        if ctx.mood and ctx.style:
            parts.append(f"{ctx.mood} {ctx.style}")
        elif ctx.style:
            parts.append(ctx.style)
        concert = resolved_concert or str(ctx.concert_key or ctx.key or ctx.display_key or "").strip()
        if concert:
            parts.append(f"Concert {concert}")
        if bpm_display:
            parts.append(f"{bpm_display} BPM")
        return " · ".join(parts)
    if ctx.source == "mission":
        parts = ["Creative Backing Jam · Mission"]
        if ctx.song_title:
            parts.append(ctx.song_title)
        if ctx.section:
            parts.append(ctx.section)
        frozen = str(ctx.progression[0] if ctx.progression else ctx.progression_label or "").strip()
        live_key = str(resolved_concert or "").strip()
        from_key = str(header_from_key or ctx.key or ctx.concert_key or "").strip()
        chord = str(mission_chord or "").strip()
        if not chord:
            chord = frozen
            if frozen and from_key and live_key and from_key != live_key:
                try:
                    from music_theory import semitone_distance, transpose_chord

                    steps = semitone_distance(from_key, live_key)
                    if steps:
                        chord = transpose_chord(frozen, steps, reference_key=live_key)
                except Exception:
                    pass
        if chord:
            parts.append(chord)
        concert = resolved_concert or str(ctx.concert_key or ctx.display_key or "").strip()
        if concert:
            parts.append(f"Concert {concert}")
        if bpm_display:
            parts.append(f"{bpm_display} BPM")
        return " · ".join(parts)
    if ctx.source == "custom_progression":
        title = str(ctx.song_title or "").strip()
        if title:
            return f"Backing source: Custom progression · {title}"
        if ctx.progression:
            prog = "–".join(ctx.progression[:4])
            return f"Backing source: Custom progression · {prog}"
        return "Backing source: Custom progression · Custom"
    if ctx.source == "song_improv":
        try:
            from source_session_state import format_sbi_backing_blue_card_subtitle

            type_line = format_sbi_backing_blue_card_subtitle(None, ctx=ctx)
            parts = [f"Backing source: {type_line}"]
            if ctx.song_title:
                parts.insert(1, ctx.song_title)
            concert = resolved_concert or str(ctx.concert_key or ctx.display_key or "").strip()
            if concert:
                parts.append(f"Concert {concert}")
            if bpm_display:
                parts.append(f"{bpm_display} BPM")
            return " · ".join(parts)
        except ImportError:
            pass
    return f"Backing source: {ctx.source_label}"


def _karaoke_entry_loops(session: dict[str, Any], song_loops: int) -> int | None:
    """The Repeat a context hands Backing: the song's own outside a Karaoke Set; inside one, every entry's 1.

    User rule 2026-11-21: every Karaoke entry starts at Repeat 1, whatever the song itself saves. Measured on
    f7419c6f (390 px, Karaoke Set): Next to Trial Song (a Custom song saved with loops 2) gave Repeat 2 - its
    context queued the song's own 2 after the entry activation had queued 1. A Repeat the singer chose for the
    performance in progress (the play session's loops override) is left alone: None = no write.
    """
    try:
        import karaoke_mode as _km

        if not (_km.is_voice_mode(session) and _km.is_karaoke_session_active(session)):
            return int(song_loops)
        from backing_play_session import backing_play_session_has_override

        if backing_play_session_has_override(session, "loops"):
            return None
        return int(_km.karaoke_set_loops(session) or _km.KARAOKE_SET_LOOPS_DEFAULT)
    except Exception:
        return int(song_loops)


# Settings-owner family (backing_play_session._backing_owner_family) per Backing source kind.
_OWNER_FAMILY_BY_SOURCE = {
    "entry_jam": "entry_jam",
    "custom_progression": "custom",
    "regular_song": "catalog",
    "mission": "mission",
}


def _activation_keeps_live_tempo(session: dict[str, Any], ctx: "BackingContext") -> bool:
    """Backing state v2: may an activation keep the live tempo instead of the source's own?

    For a generated jam with a launch id: only when the live play session or the saved settings belong to THIS jam
    (re-opening it keeps the musician's tempo). For any other source: never a play session that belongs to a
    different KIND of source (a jam's sealed tempo kept by a Custom song after "Return to Custom Song", 12-05)."""
    source = str(getattr(ctx, "source", "") or "")
    if source != "entry_jam":
        try:
            from backing_play_session import PLAY_SESSION_OWNER_FIELD, get_backing_play_session

            ps_owner = str((get_backing_play_session(session) or {}).get(PLAY_SESSION_OWNER_FIELD) or "").strip()
        except Exception:  # noqa: BLE001
            ps_owner = ""
        want = _OWNER_FAMILY_BY_SOURCE.get(source)
        if ps_owner and want:
            try:
                from backing_play_session import _backing_owner_family

                have = _backing_owner_family({}, ps_owner)  # classify the owner string alone, not the live context
            except Exception:  # noqa: BLE001
                have = ""
            have = {"cpl": "custom"}.get(have, have)
            if have and have != want:
                return False
        return True
    gid = str(getattr(ctx, "generation_id", "") or "").strip()
    if not gid:
        return True
    owner = f"entry_jam:{gid}"
    try:
        from backing_play_session import PLAY_SESSION_OWNER_FIELD, get_backing_play_session

        ps = get_backing_play_session(session) or {}
        if str(ps.get(PLAY_SESSION_OWNER_FIELD) or "").strip() == owner:
            return True
    except Exception:  # noqa: BLE001
        pass
    try:
        from backing_track_state import BACKING_STATE_KEY, BACKING_STATE_OWNER_FIELD

        rec = session.get(BACKING_STATE_KEY)
        if isinstance(rec, dict) and str(rec.get(BACKING_STATE_OWNER_FIELD) or "").strip() == owner:
            return True
    except Exception:  # noqa: BLE001
        pass
    return False


def apply_backing_context_to_session(
    session: dict[str, Any],
    ctx: BackingContext,
    *,
    st_like: Any | None = None,
    widget_safe: bool = True,
    apply_transport_bpm: bool | None = None,
) -> None:
    """Mirror BackingContext into backing session keys.

    When ``widget_safe`` is True (default), queue pending handoff keys instead of
    writing widget-owned session keys after widgets may already exist.
    """
    from types import SimpleNamespace

    from backing_track_state import write_canonical_backing_state
    from custom_progression_lab import (
        BACKING_AUTOPLAY,
        PENDING_BACKING_LOOPS,
        PENDING_BACKING_SCOPE,
        PENDING_BACKING_SINGLE_SECTION,
    )
    from songs.bpm_state import request_backing_bpm
    from songs.key_state import BACKING_NEEDS_REGEN, request_display_key
    from songs.playback_defaults import (
        apply_backing_defaults_for_song,
        playback_song_id,
        prime_active_song_bpm,
        request_backing_groove,
    )

    st_like = st_like or SimpleNamespace(session_state=session)
    backing_style = _backing_groove_style_from_ctx(ctx)
    sync_id = backing_page_sync_id(session, song_sync_id=str(ctx.active_song_id or ""))

    sig = str(ctx.source_signature or "").strip()
    transport_already = str(session.get(BACKING_CTX_TRANSPORT_APPLIED_SIG) or "").strip() == sig
    if apply_transport_bpm is None:
        apply_transport_bpm = not transport_already
    if apply_transport_bpm and ctx.source in {"entry_jam", "mission", "song_improv"}:
        session[BACKING_CTX_TRANSPORT_APPLIED_SIG] = sig

    if ctx.source == "custom_progression":
        try:
            from songs.music_source import set_custom_source

            set_custom_source(session)
        except ImportError:
            pass
    # Creative specialized backing (entry_jam / mission / song_improv) must not flip
    # Global Catalog/Custom ownership. SBI Active/Custom are preview/handoff only (H5).

    if ctx.display_key or ctx.concert_key:
        concert = str(ctx.concert_key or ctx.display_key or "").strip()
        concert = _fixed_practice_key_for_context(session, ctx, concert)
        try:
            from workflow_key_identity import generated_workflow_owns_practice_key, resolve_practice_key_identity_for_ui

            if generated_workflow_owns_practice_key(session) or str(ctx.source or "") in {
                "entry_jam",
                "mission",
                "song_improv",
            }:
                ident = resolve_practice_key_identity_for_ui(session)
                if ident is not None:
                    if str(ctx.source or "") == "entry_jam":
                        # This jam's own key: Style Jam's for a Style context,
                        # the Generator's for a Generator context.
                        try:
                            from sbi_lane_practice_key import jam_working_key_for_entry

                            live_jam = jam_working_key_for_entry(
                                session,
                                str(ctx.entry_mode or session.get("improv_entry_mode") or ""),
                            )
                        except ImportError:
                            live_jam = ""
                        if live_jam:
                            concert = live_jam
                        else:
                            concert = ident.practice_key_token
                    else:
                        concert = ident.practice_key_token
        except ImportError:
            pass
        # Regular catalog Backing must never demote the active-source sticky Practice Key
        # back to a stale sealed ctx concert key (H2: Shape C#m must not fall to Bm).
        if str(ctx.source or "") == "regular_song":
            try:
                from songs.practice_key_state import get_practice_concert_key, resolve_practice_source_pick

                pick = str(
                    resolve_practice_source_pick(session)
                    or getattr(ctx, "bound_pick_key", "")
                    or session.get("active_catalog_pick_key")
                    or ""
                ).strip()
                sticky = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
                try:
                    from songs.key_state import (
                        canonical_token_for_owner_transition,
                        widget_value_is_stale_owner_transition,
                    )

                    rebound = canonical_token_for_owner_transition(session)
                    if rebound and (
                        not sticky or widget_value_is_stale_owner_transition(session, sticky)
                    ):
                        sticky = rebound
                except ImportError:
                    pass
                if sticky:
                    concert = sticky
            except ImportError:
                pass
        jam_ctx = str(ctx.source or "") == "entry_jam"
        # song_improv / mission backing seals must never overwrite the sidebar Practice Key.
        # Live identity (display_key / practice store) owns Practice Key; backing only consumes it.
        backing_must_not_own_practice_key = str(ctx.source or "") in {"song_improv", "mission"}
        if concert and not jam_ctx and not backing_must_not_own_practice_key:
            try:
                from session_widget_safe import safe_assign_display_key

                safe_assign_display_key(session, concert, widget_safe=widget_safe, st_like=st_like)
            except ImportError:
                session["concert_key"] = concert
                if widget_safe:
                    request_display_key(st_like, concert)
                else:
                    session["display_key"] = concert
            # Keep sealed regular_song ctx aligned with sticky Practice Key.
            if str(ctx.source or "") == "regular_song" and concert:
                try:
                    if str(ctx.concert_key or "") != concert or str(ctx.display_key or "") != concert:
                        ctx.concert_key = concert
                        ctx.display_key = concert
                        set_backing_context(session, ctx)
                except Exception:
                    pass
        elif concert and not jam_ctx and backing_must_not_own_practice_key:
            # Keep concert_key aligned for transport only when live practice already matches.
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            if live:
                session["concert_key"] = live
            elif concert:
                session["concert_key"] = concert
        elif concert and jam_ctx:
            try:
                from session_widget_safe import safe_session_assign

                entry = str(ctx.entry_mode or session.get("improv_entry_mode") or "").strip()
                if entry == "Jam Session Generator":
                    safe_session_assign(session, "improv_jam_key", concert, widget_safe=widget_safe)
                else:
                    safe_session_assign(session, "improv_style_key", concert, widget_safe=widget_safe)
                if str(ctx.concert_key or "") != concert or str(ctx.display_key or "") != concert:
                    ctx.concert_key = concert
                    ctx.display_key = concert
                    ctx.key = concert
                    set_backing_context(session, ctx, trace_caller="apply_backing_context:jam_live_key")
            except ImportError:
                entry = str(ctx.entry_mode or session.get("improv_entry_mode") or "").strip()
                if entry == "Jam Session Generator":
                    session["improv_jam_key"] = concert
                else:
                    session["improv_style_key"] = concert

    is_custom = ctx.source == "custom_progression"
    song_id = str(ctx.active_song_id or "").strip()
    if not song_id:
        song_id = playback_song_id(
            is_custom=is_custom,
            song_title=ctx.song_title,
            song_artist="",
            custom_name=ctx.song_title if is_custom else "",
            custom_revision=str(ctx.custom_revision_id or ""),
        )

    session.pop("last_backing_defaults_song_id", None)
    skip_transport = False
    try:
        from backing_play_session import play_session_blocks_canonical_seed

        skip_transport = bool(play_session_blocks_canonical_seed(session))
    except ImportError:
        skip_transport = False
    if skip_transport and not _activation_keeps_live_tempo(session, ctx):
        # Backing state v2 (user Cloud test 2026-12-05): another source's live play session never stands in for a
        # new jam's own start values (a jam generated at 125 opened at the previous session's 100).
        skip_transport = False

    if apply_transport_bpm and not skip_transport:
        if widget_safe:
            request_backing_bpm(st_like, int(ctx.bpm))
            request_backing_groove(st_like, backing_style)
        else:
            prime_active_song_bpm(st_like, sync_id=sync_id, active_song_bpm=int(ctx.bpm))
            request_backing_bpm(st_like, int(ctx.bpm))
            request_backing_groove(st_like, backing_style)
            apply_backing_defaults_for_song(
                st_like,
                song_id=sync_id,
                default_bpm=int(ctx.bpm),
                default_groove=backing_style,
                song_data={"name": ctx.song_title, "bpm": ctx.bpm} if is_custom else None,
            )
            session["backing_track_bpm"] = int(ctx.bpm)
            session["backing_groove_style"] = backing_style
            flush_pending_backing_handoff_keys(session, sync_id=sync_id)
    elif widget_safe and not skip_transport:
        request_backing_groove(st_like, backing_style)

    if skip_transport:
        pass
    elif ctx.section:
        session[PENDING_BACKING_SCOPE] = "Single section"
        session[PENDING_BACKING_SINGLE_SECTION] = ctx.section
        if not widget_safe:
            session["backing_track_scope"] = "Single section"
            session["backing_track_single_section"] = ctx.section
    else:
        preserve_scope = False
        scope_filters: dict[str, Any] = {}
        try:
            from backing_track_state import canonical_backing_filters, gather_backing_filters, is_backing_user_dirty

            if is_backing_user_dirty(session):
                preserve_scope = True
                scope_filters = gather_backing_filters(session) or canonical_backing_filters(session) or {}
        except ImportError:
            pass
        if preserve_scope and scope_filters.get("backing_track_scope"):
            session.pop("backing_track_single_section", None)
            session[PENDING_BACKING_SCOPE] = str(scope_filters.get("backing_track_scope") or "Full song")
            session.pop(PENDING_BACKING_SINGLE_SECTION, None)
            if not widget_safe:
                session["backing_track_scope"] = str(scope_filters.get("backing_track_scope") or "Full song")
                sec = str(scope_filters.get("backing_track_single_section") or "").strip()
                if sec:
                    session["backing_track_single_section"] = sec
                multi = scope_filters.get("backing_track_multi_sections")
                if isinstance(multi, list) and multi:
                    session["backing_track_multi_sections"] = list(multi)
        else:
            session.pop("backing_track_single_section", None)
            session[PENDING_BACKING_SCOPE] = str(ctx.scope or "Full song")
            session.pop(PENDING_BACKING_SINGLE_SECTION, None)
            if not widget_safe:
                session["backing_track_scope"] = str(ctx.scope or "Full song")

    if skip_transport:
        pass
    else:
        _ctx_loops = _karaoke_entry_loops(session, int(ctx.loops or 2))
        if _ctx_loops is None:
            pass
        elif widget_safe:
            session[PENDING_BACKING_LOOPS] = _ctx_loops
        else:
            session["backing_track_loops"] = _ctx_loops

    if not skip_transport:
        applied_bpm = int(ctx.bpm or 0)
        preserve_live_bpm = False
        try:
            from backing_play_session import (
                backing_play_session_has_override,
                current_backing_play_bpm,
                play_session_blocks_canonical_seed,
            )

            preserve_live_bpm = bool(
                play_session_blocks_canonical_seed(session)
                or backing_play_session_has_override(session, "bpm")
            )
            live_slider = int(current_backing_play_bpm(session, default=0, sync_id=str(sync_id or "")) or 0)
            if live_slider > 0 and applied_bpm > 0 and live_slider != applied_bpm:
                foreign = False
                try:
                    from backing_play_session import _foreign_catalog_leftover_bpms

                    foreign = int(live_slider) in _foreign_catalog_leftover_bpms(session)
                except Exception:
                    foreign = False
                same_owner_override = bool(
                    play_session_blocks_canonical_seed(session)
                    or backing_play_session_has_override(session, "bpm")
                )
                if not foreign or same_owner_override:
                    preserve_live_bpm = True
                # Catalog leftover (Say 82) after Style Jam owns Backing is not a
                # live Current — initialize from the Style Jam session tempo.
        except ImportError:
            preserve_live_bpm = False
        if preserve_live_bpm and not _activation_keeps_live_tempo(session, ctx):
            # Backing state v2 (user Cloud test 2026-12-05): a jam generated at 125 opened at 100 - the previous
            # source's play session (its sealed tempo) was taken for this jam's "live Current". A new jam starts
            # from its own generated tempo; only the SAME jam (its launch id) keeps a tempo chosen for it.
            preserve_live_bpm = False
        if apply_transport_bpm and applied_bpm > 0 and not preserve_live_bpm:
            session["backing_track_bpm"] = applied_bpm
            session["bpm"] = applied_bpm
            try:
                from songs.bpm_state import BPM_WIDGET_KEY

                session[BPM_WIDGET_KEY] = applied_bpm
            except ImportError:
                pass
            try:
                from songs.playback_defaults import seed_backing_bpm_slider_before_widget

                seed_backing_bpm_slider_before_widget(
                    session, sync_id=str(sync_id or ""), bpm=applied_bpm
                )
            except ImportError:
                pass
        canonical = {
            "backing_track_bpm": int(
                session.get("backing_track_bpm") or applied_bpm or ctx.bpm or 100
            ),
            "backing_groove_style": backing_style,
            "backing_time_signature": str(ctx.meter or "4/4"),
            "backing_track_scope": str(session.get("backing_track_scope") or ctx.scope or "Full song"),
            "backing_track_single_section": str(
                session.get("backing_track_single_section") or ctx.section or ""
            ),
            "backing_track_loops": int(ctx.loops or 2),
        }
        multi = session.get("backing_track_multi_sections")
        if isinstance(multi, list) and multi:
            canonical["backing_track_multi_sections"] = list(multi)
        if ctx.source in {"regular_song", "composition_song"}:
            # ``ctx.meter`` is the transport "4/4", not the song's meter, and this
            # rebuild (Load Last Song / song re-pick) must not erase the
            # musician's saved override for this very song.
            try:
                from backing_play_session import _catalog_song_meter_from_session
                from songs.meter_state import genuine_saved_meter_override

                _pick = str(
                    getattr(ctx, "bound_pick_key", "")
                    or getattr(ctx, "active_song_id", "")
                    or session.get("active_catalog_pick_key")
                    or ""
                ).strip()
                kept = genuine_saved_meter_override(
                    session,
                    # Same id the override is tagged with (active_song_sync_id for a catalog pick).
                    sync_id=f"pk::{_pick}" if _pick else "",
                    song_default_meter=(
                        str(ctx.meter or "4/4")
                        if ctx.source == "composition_song"
                        else _catalog_song_meter_from_session(session, fallback=str(ctx.meter or "4/4"))
                    ),
                    untagged_ok=False,
                )
            except Exception:
                kept = None
            if kept:
                canonical["backing_time_signature"] = kept["meter"]
                canonical["backing_time_signature_override"] = True
                canonical["backing_time_signature_override_song"] = kept["song"]
        write_canonical_backing_state(
            session,
            canonical,
            reason=f"backing_context_{ctx.source}",
        )
    session[BACKING_NEEDS_REGEN] = True
    session[BACKING_AUTOPLAY] = True
    if ctx.source in {"entry_jam", "mission"} and ctx.groove_intensity:
        try:
            from harmonic_rhythm_intelligence import BACKING_HUMANIZE_LEVEL_KEY

            session[BACKING_HUMANIZE_LEVEL_KEY] = humanize_level_for_groove_intensity(ctx.groove_intensity)
        except ImportError:
            session["backing_humanize_level"] = humanize_level_for_groove_intensity(ctx.groove_intensity)
    if ctx.meter and not skip_transport:
        if widget_safe:
            session["_pending_backing_meter"] = str(ctx.meter)
        else:
            try:
                from songs.meter_state import BACKING_METER_KEY

                session[BACKING_METER_KEY] = str(ctx.meter)
            except ImportError:
                session["backing_time_signature"] = str(ctx.meter)
    if widget_safe:
        session[PENDING_BACKING_CONTEXT_APPLY] = True


def sync_live_keys_from_backing_context(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    widget_safe: bool = True,
) -> str:
    """Align display_key, concert_key, and pending with active Creative/custom backing.

    Mission / SBI Backing are subordinate to the live Practice Key. Sealed context
    must never push an older Dm over a user Em (Pass 8 Mission B regression).
    """
    ctx = get_backing_context(session)
    if ctx is None:
        return ""
    if ctx.source not in {"entry_jam", "song_improv", "mission", "custom_progression"}:
        return ""
    concert = str(ctx.concert_key or ctx.display_key or ctx.key or "").strip()
    concert = _fixed_practice_key_for_context(session, ctx, concert)
    if not concert:
        return ""
    if ctx.source == "entry_jam":
        entry = str(ctx.entry_mode or session.get("improv_entry_mode") or "").strip()
        if "Style Jam" in entry:
            try:
                from backing_practice_key_control import (
                    STYLE_JAM_REMOUNT_DEFAULTS,
                    style_jam_authoritative_concert_key,
                )

                live_auth = str(style_jam_authoritative_concert_key(session) or "").strip()
                # Live F / sticky F must not be overwritten by a generate-default G snapshot.
                if live_auth and live_auth not in STYLE_JAM_REMOUNT_DEFAULTS:
                    concert = live_auth
            except ImportError:
                pass
        try:
            from session_widget_safe import safe_session_assign

            if "Style Jam" in entry:
                safe_session_assign(session, "improv_style_key", concert, widget_safe=widget_safe)
            elif entry == "Jam Session Generator":
                safe_session_assign(session, "improv_jam_key", concert, widget_safe=widget_safe)
        except ImportError:
            if "Style Jam" in entry:
                session["improv_style_key"] = concert
            elif entry == "Jam Session Generator":
                session["improv_jam_key"] = concert
        return concert
    # Mission / SBI: live Practice Key owns; sealed ctx only follows.
    if ctx.source in {"mission", "song_improv"}:
        live = str(session.get("display_key") or session.get("concert_key") or "").strip()
        pending = ""
        try:
            from music_workflow_pending_song_practice_key_edit import pending_selected_practice_key_token

            pending = str(pending_selected_practice_key_token(session) or "").strip()
        except ImportError:
            pending = str(session.get("_pending_display_key") or "").strip()
        protect = pending or live
        if protect:
            session["concert_key"] = protect
            try:
                from music_source_ownership import trace_practice_key_owner

                trace_practice_key_owner(
                    session,
                    phase="sync_live_keys_skip_sealed_mission_sbi",
                    extra={
                        "sealed": concert,
                        "protect": protect,
                        "source": ctx.source,
                        "reason": "live_practice_key_outranks_sealed_ctx",
                    },
                )
            except ImportError:
                pass
            return protect
    try:
        from session_widget_safe import (
            safe_assign_display_key,
            widgets_likely_instantiated,
        )

        locked = widget_safe and widgets_likely_instantiated(session)
        if not locked:
            from songs.key_state import PENDING_DISPLAY_KEY

            session.pop(PENDING_DISPLAY_KEY, None)
            session["display_key"] = concert
            session["concert_key"] = concert
        else:
            safe_assign_display_key(session, concert, widget_safe=True, st_like=st_like)
    except ImportError:
        from songs.key_state import PENDING_DISPLAY_KEY

        session["concert_key"] = concert
        session[PENDING_DISPLAY_KEY] = concert
        if not widget_safe:
            session["display_key"] = concert
    return concert


_CREATIVE_BACKING_SOURCES = frozenset({"entry_jam", "song_improv", "mission"})


def active_creative_backing_context(session: dict[str, Any]) -> BackingContext | None:
    """Return valid Creative (entry_jam/song_improv/mission) backing context, or None."""
    ctx = get_backing_context(session)
    if ctx is None or ctx.source not in _CREATIVE_BACKING_SOURCES:
        return None
    if not is_backing_context_valid(session, ctx):
        return None
    return ctx


def creative_backing_card_context(session: dict[str, Any]) -> BackingContext | None:
    """The context whose Creative (Mission / SBI) card the Backing page shows, or None.

    Kept as a public name (it is in ``__all__``): the page picks that card with
    ``active_creative_backing_context``, so this is the same answer.
    """
    return active_creative_backing_context(session)


@on_active_custom_song()
def owned_backing_chart_identity(
    session: dict[str, Any] | None,
    ctx: BackingContext | None = None,
) -> dict[str, Any] | None:
    """Chart/coaching identity for the current Backing owner — never Global Active Catalog.

    Catalog Shape of You may remain the Songs Global Active pick while SBI Custom
    or a Jam is only being previewed. Title, artist, original key, BPM, meter,
    style, and coaching copy must come from that owner.
    """
    # Streamlit's SessionStateProxy is a Mapping, not a dict. Discarding it here
    # made every Custom lookup below read an empty session, and the default
    # progression's "C" became the SBI Custom source's Original Key.
    session = session if isinstance(session, Mapping) else {}
    ctx = ctx or active_creative_backing_context(session) or get_backing_context(session)
    if ctx is None:
        return None
    source = str(getattr(ctx, "source", "") or "").strip()
    if source not in {"entry_jam", "song_improv", "mission", "custom_progression"}:
        return None

    artist = ""
    genre = str(getattr(ctx, "style", "") or getattr(ctx, "groove", "") or "").strip()
    # The key this owner's material *sounds* in. For every source handled here
    # that is the working (Practice) key -- a Mission sets key == concert_key ==
    # practice -- so it names the chart and the coaching sentence, and it is
    # emphatically **not** the song's Original Key. ``owner_original`` below
    # resolves that from the owner's own identity.
    working_key = str(getattr(ctx, "key", "") or getattr(ctx, "concert_key", "") or "C").strip() or "C"
    original_key = working_key
    #: An authoritative home key a branch below establishes from the live
    #: material itself (the Custom progression's saved original). Used only when
    #: the owner's pick identity cannot be resolved.
    branch_original = ""
    bpm = int(getattr(ctx, "bpm", 0) or 0) or 100
    meter = str(getattr(ctx, "meter", "") or "4/4").strip() or "4/4"
    coaching = ""

    if source == "entry_jam":
        entry = str(getattr(ctx, "entry_mode", "") or "").strip()
        song_name = (
            "Jam Session Generator"
            if entry == "Jam Session Generator"
            else "Entry Style Jam"
        )
        artist = str(getattr(ctx, "style", "") or "").strip() or "Jam"
        genre = str(getattr(ctx, "style", "") or getattr(ctx, "groove", "") or "Jam").strip()
        coaching = (
            f"Practice this {song_name} in {original_key} at {bpm} BPM"
            f" ({meter}). Stay with the generated form — not a catalog song."
        )
    elif source == "mission":
        song_name = str(getattr(ctx, "song_title", "") or "Mission").strip() or "Mission"
        artist = "Mission"
        genre = str(getattr(ctx, "style", "") or "Mission").strip()
        coaching = f"Mission backing in {original_key} — complete the selected mission over this form."
    else:
        kind = str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower()
        if source == "custom_progression":
            kind = "custom"
        else:
            try:
                from source_session_state import resolve_sbi_material_kind

                kind = str(resolve_sbi_material_kind(session, ctx=ctx) or kind).strip().lower()
            except ImportError:
                pass
        if kind == "custom":
            name = str(getattr(ctx, "song_title", "") or "").strip()
            try:
                from creative_source_ownership_contract import (
                    GENERIC_CUSTOM_TITLES,
                    resolve_custom_song_display_title,
                )

                owned = str(resolve_custom_song_display_title(session, fallback=name) or "").strip()
                if owned and (name in GENERIC_CUSTOM_TITLES or not name):
                    name = owned
            except ImportError:
                pass
            try:
                from custom_progression_lab import CPL_ACTIVE_KEY, ensure_original_structure

                raw_active = session.get(CPL_ACTIVE_KEY)
                if not (isinstance(raw_active, Mapping) and raw_active):
                    # No Custom progression to read: keep the context's own key
                    # rather than the default progression's generic C.
                    raise LookupError("no active custom progression")
                import copy

                # A copy: ensure_original_structure fills sections in place, and
                # this read-only identity must not rewrite the session's progression.
                active = ensure_original_structure(copy.deepcopy(dict(raw_active)))
                live_name = str(active.get("name") or name).strip() or name
                try:
                    from creative_source_ownership_contract import GENERIC_CUSTOM_TITLES as _GEN

                    if live_name and live_name not in _GEN:
                        name = live_name
                    elif name in _GEN or not name:
                        name = live_name if live_name not in _GEN else name
                except ImportError:
                    name = live_name
                try:
                    from creative_source_ownership_contract import resolve_custom_saved_original_key

                    saved_home = str(
                        resolve_custom_saved_original_key(session, active)
                        or active.get("original_key_center")
                        or ""
                    ).strip()
                except ImportError:
                    saved_home = str(active.get("original_key_center") or "").strip()
                # The live Custom progression's own saved home key. Kept apart
                # from the working-key fallback so it can stand in for the
                # owner's Original Key when the pick itself cannot be resolved.
                home = saved_home or original_key
                if saved_home:
                    branch_original = saved_home
                if home:
                    original_key = home
                bpm = int(active.get("bpm") or bpm or 100)
                meter = str(active.get("time_signature") or meter or "4/4")
                genre = str(
                    active.get("progression_style")
                    or active.get("groove_style")
                    or genre
                    or "Custom"
                ).strip()
            except Exception:
                pass
            song_name = name or "Custom"
            artist = "Custom"
            genre = genre or "Custom"
            coaching = (
                f"Practice {song_name} in {original_key} at {bpm} BPM. "
                "This is your Custom progression — not the Catalog song."
            )
        elif kind == "composition":
            title = str(getattr(ctx, "song_title", "") or "").strip()
            try:
                from composition_songs_bridge import read_active_composition_title

                title = str(read_active_composition_title(session) or title).strip() or title
            except Exception:
                title = title or str(session.get("composition_active_title") or "").strip()
            song_name = title or "Composition"
            artist = "Composition"
            genre = genre or "Composition"
            coaching = f"Practice {song_name} in {original_key} at {bpm} BPM from your Composition."
        else:
            song_name = str(getattr(ctx, "song_title", "") or "").strip() or "Active song"
            artist = str(getattr(ctx, "source_label", "") or "Song-Based Improvisation")
            coaching = f"Practice {song_name} in {original_key} at {bpm} BPM."

    show_orig_always = False
    try:
        show_orig_always = source == "custom_progression" or (
            source == "song_improv" and str(kind or "").strip().lower() == "custom"
        )
    except NameError:
        show_orig_always = source == "custom_progression"

    # The Original Key comes from the owner's own authoritative metadata -- the
    # Catalog row behind its pick, the saved Custom progression, the Composition
    # document -- never from the key the musician happens to be practising in.
    # An owner whose metadata cannot be established reports no Original Key at
    # all; the card then says so instead of naming the Practice Key.
    owner_original = ""
    owner_original_reason = "resolver_unavailable"
    try:
        from backing_owner_original_key import resolve_owner_original_key

        _resolved = resolve_owner_original_key(session, ctx)
        owner_original_reason = _resolved.reason
        if _resolved.resolved:
            owner_original = _resolved.key
    except Exception:
        owner_original = ""
    if not owner_original and branch_original:
        owner_original = branch_original
        owner_original_reason = f"{owner_original_reason}|branch_saved_home"
    if not owner_original and show_orig_always:
        # The musician's own Custom material. There is no external song whose
        # Original Key could differ, and a progression that is simply not in
        # session has no other key to offer: a saved Blues in F minor whose blob
        # could not be read must keep reading F minor, not go blank and not
        # become a generic C. Catalog and Composition owners -- songs with
        # authoritative metadata elsewhere -- stay strict: unknown is unknown.
        owner_original = working_key
        owner_original_reason = f"{owner_original_reason}|own_material_working_key"

    song_data = {
        "title": song_name,
        "artist": artist,
        "genre": genre,
        # ``key`` stays the key this material sounds in: the card's coaching and
        # chart text read it as the practice key when no explicit one is passed.
        "key": original_key,
        "original_key": owner_original,
        "bpm": bpm,
        "time_signature": meter,
        "id": str(getattr(ctx, "source_signature", "") or getattr(ctx, "active_song_id", "") or source),
        "extensions": {"arrangement_notes": coaching},
        "always_show_original_key": show_orig_always,
    }
    return {
        "song_name": song_name,
        "song_data": song_data,
        "original_key": owner_original,
        "original_key_resolved": bool(owner_original),
        "original_key_reason": owner_original_reason,
        "working_key": working_key,
        "bpm": bpm,
        "meter": meter,
        "coaching": coaching,
    }


def _retranspose_sections_to_practice_key(
    session: dict[str, Any],
    sections: dict[str, list[str]],
    *,
    practice_key: str,
    ctx: BackingContext,
) -> dict[str, list[str]]:
    """Retranspose generated jam sections when practice concert key diverges from tracker."""
    if not sections or not practice_key:
        return sections
    if ctx.source != "entry_jam":
        return sections
    entry_mode = str(ctx.entry_mode or session.get("improv_entry_mode") or "").strip()
    try:
        from creative_key_sync import IMPROV_JAM_KEY_TRACKER, IMPROV_STYLE_KEY_TRACKER, retranspose_generated_sections
    except ImportError:
        return sections
    if entry_mode == "Jam Session Generator":
        tracker = str(session.get(IMPROV_JAM_KEY_TRACKER) or session.get("improv_jam_key") or "").strip()
    else:
        tracker = str(session.get(IMPROV_STYLE_KEY_TRACKER) or session.get("improv_style_key") or "").strip()
    origin = str(tracker or ctx.concert_key or "").strip()
    if origin and origin != practice_key:
        return retranspose_generated_sections(sections, from_key=origin, to_key=practice_key)
    return sections


def sections_dict_from_backing_context(
    session: dict[str, Any],
    ctx: BackingContext | None = None,
) -> dict[str, list[str]]:
    """Chord sections in concert key for backing generation when Creative context is active."""
    ctx = ctx or active_creative_backing_context(session)
    if ctx is None:
        return {}
    practice_key = str(ctx.concert_key or session.get("display_key") or "C").strip() or "C"
    if ctx.source == "entry_jam":
        try:
            from workflow_key_identity import resolve_active_workflow_key_identity

            ident = resolve_active_workflow_key_identity(session)
            if ident is not None:
                practice_key = ident.practice_key_token
        except ImportError:
            practice_key = str(
                session.get("improv_style_key")
                or session.get("improv_jam_key")
                or ctx.concert_key
                or "C"
            ).strip() or "C"
    practice_key = _fixed_practice_key_for_context(session, ctx, practice_key)
    if ctx.source == "song_improv":
        try:
            from source_session_state import sbi_composition_source_selected

            if sbi_composition_source_selected(session, ctx=ctx):
                return _filter_sections_dict({}, section=ctx.section, selected=list(ctx.sections or []))
        except ImportError:
            if str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower() == "composition":
                return _filter_sections_dict({}, section=ctx.section, selected=list(ctx.sections or []))
        # Custom SBI must use CPL / LAST_CUSTOM sections — never catalog Shape charts
        # via sync_song_improv_sections_to_practice_key (screenshot My Progression / Shape bleed).
        use_custom_sbi = False
        try:
            from songs.practice_key_state import sbi_uses_custom_progression_preview

            use_custom_sbi = bool(
                sbi_uses_custom_progression_preview(session)
                or str(getattr(ctx, "active_song_id", "") or "").startswith("custom::")
                or getattr(ctx, "custom_revision_id", None)
            )
        except ImportError:
            use_custom_sbi = bool(
                str(getattr(ctx, "active_song_id", "") or "").startswith("custom::")
                or getattr(ctx, "custom_revision_id", None)
            )
        if use_custom_sbi:
            sections, _ = _custom_progression_sections_at_concert_key(
                session, concert_key=practice_key
            )
            if not sections and ctx.progression:
                label = str(ctx.song_title or ctx.progression_label or "Custom").strip() or "Custom"
                sections = {label: list(ctx.progression)}
        else:
            # sync_song_improv_sections_to_practice_key already returns Practice-Key pitch.
            # Never retranspose again using sealed ctx.key (catalog original) — that yields
            # Dm→Fm when Practice is Dm and original was Bm.
            try:
                from workflow_musical_authority import sync_song_improv_sections_to_practice_key

                sections = sync_song_improv_sections_to_practice_key(session) or _song_improv_sections_dict(
                    session
                )
            except ImportError:
                sections = _song_improv_sections_dict(session)
            if not sections and ctx.progression:
                label = str(ctx.song_title or ctx.progression_label or "Song").strip() or "Song"
                sections = {label: list(ctx.progression)}
    elif ctx.source == "custom_progression":
        sections, _ = _custom_progression_sections_at_concert_key(session, concert_key=practice_key)
        if not sections and ctx.progression:
            label = str(ctx.song_title or ctx.progression_label or "Custom").strip() or "Custom"
            sections = {label: list(ctx.progression)}
    elif ctx.source == "composition_song":
        # The bound document's ordered form, exactly as the chart and player
        # read it (same section labels, order and chords); flattening it into
        # one section made generation's events disagree with the chart cells.
        form_sections: dict[str, list[str]] = {}
        try:
            from composition_songs_bridge import (
                composition_playback_sections,
                find_composition_document,
            )

            bound_pick = str(ctx.bound_pick_key or ctx.active_song_id or "").strip()
            doc = find_composition_document(session, bound_pick) if bound_pick else None
            if isinstance(doc, dict):
                form_sections = composition_playback_sections(doc, practice_key)
        except Exception:
            form_sections = {}
        if form_sections:
            sections = form_sections
        elif ctx.progression:
            label = str(ctx.song_title or ctx.progression_label or "Composition").strip() or "Composition"
            sections = {label: list(ctx.progression)}
        elif str(ctx.bound_pick_key or "").strip():
            # Bound to one song (a Karaoke entry): a song without chords has nothing to play. Rebuilding from the
            # globally active Composition charted ANOTHER song for it - "My Composition" C Am F G (QA 2026-11-26).
            sections = {}
        else:
            try:
                rebuilt = build_composition_song_context(session)
                if rebuilt.progression:
                    label = str(rebuilt.song_title or "Composition").strip() or "Composition"
                    sections = {label: list(rebuilt.progression)}
                else:
                    sections = {}
            except Exception:
                sections = {}
        if not sections:
            sections = {}
        filtered = _filter_sections_dict(
            sections, section=ctx.section, selected=list(ctx.sections or [])
        )
        if not filtered and sections:
            return sections
        return filtered or sections
    elif ctx.source == "mission":
        label = str(ctx.section or ctx.progression_label or "Mission").strip() or "Mission"
        sections: dict[str, list[str]] = {}
        chords = list(ctx.progression or [])
        if chords:
            sections = {label: chords}
        elif ctx.progression:
            sections = {label: list(ctx.progression)}
    else:
        entry_mode = str(ctx.entry_mode or session.get("improv_entry_mode") or "").strip()
        sections = _entry_jam_sections_dict(session, entry_mode)
        if not sections and ctx.progression:
            label = str(ctx.progression_label or "Creative").strip() or "Creative"
            sections = {label: list(ctx.progression)}
        sections = _retranspose_sections_to_practice_key(
            session,
            sections,
            practice_key=practice_key,
            ctx=ctx,
        )
    section = ctx.section
    selected = list(ctx.sections or [])
    return _filter_sections_dict(sections, section=section, selected=selected)


def sync_regular_song_backing_context_keys(session: dict[str, Any]) -> None:
    """Keep catalog backing_context concert keys aligned with live practice state."""
    ctx = get_backing_context(session)
    if ctx is None or ctx.source != "regular_song":
        return
    practice = ""
    try:
        from backing_musical_state import resolve_current_backing_musical_state

        practice = str(resolve_current_backing_musical_state(session).practice_concert_key or "").strip()
    except ImportError:
        pass
    if not practice:
        _, _, practice = _live_backing_concert_keys(session)
    practice = str(practice or "").strip()
    if not practice:
        return
    if str(ctx.display_key or "").strip() == practice and str(ctx.concert_key or "").strip() == practice:
        return
    ctx.display_key = practice
    ctx.concert_key = practice
    set_backing_context(session, ctx, trace_caller="backing_context:sync_regular_song_backing_context_keys")


def refresh_backing_context_from_session(session: dict[str, Any]) -> BackingContext | None:
    """Rebuild backing context snapshot from live session state.

    Source rebuilds (CPL / catalog / generator) refresh progression identity, but
    CURRENT Backing play-session transport (BPM / style / meter / loop / scope)
    must survive refresh and reboot. Only an expired play session yields to
    source defaults (true leave → later return).
    """
    ctx = get_backing_context(session)
    if ctx is None or ctx.source == "regular_song":
        return None
    if ctx.source == "entry_jam":
        new_ctx = build_entry_jam_context(session)
    elif ctx.source == "song_improv":
        new_ctx = build_song_improv_context(session)
    elif ctx.source == "mission":
        new_ctx = build_mission_context(session)
    elif ctx.source == "custom_progression":
        new_ctx = build_custom_progression_context(session)
    elif ctx.source == "composition_song":
        new_ctx = build_composition_song_context(session)
    else:
        return ctx
    new_ctx.created_at = ctx.created_at
    try:
        from backing_play_session import (
            apply_current_play_session_to_backing_context,
            recover_play_session_overrides_from_backing_context,
        )

        # Ensure empty reminted bags recover visit transport from sealed ctx first.
        recover_play_session_overrides_from_backing_context(session)
        new_ctx = apply_current_play_session_to_backing_context(
            session, new_ctx, previous=ctx
        )
    except ImportError:
        pass
    return new_ctx


def sections_dict_for_chart_display(
    session: dict[str, Any],
    sections_concert: dict[str, list[str]],
    *,
    concert_key: str = "",
    ctx: BackingContext | None = None,
) -> dict[str, list[str]]:
    """Transpose Creative sections to chart/shape/written display key when needed."""
    if not sections_concert:
        return sections_concert
    _ = ctx  # ctx retained for callers; chart key always comes from live session state.
    concert = str(
        concert_key
        or session.get("concert_key")
        or session.get("display_key")
        or "C"
    ).strip()
    chart = _resolve_chart_display_key(session, concert)
    if not chart or chart == concert:
        return sections_concert
    try:
        from creative_key_sync import retranspose_generated_sections

        return retranspose_generated_sections(sections_concert, from_key=concert, to_key=chart)
    except ImportError:
        return sections_concert


def humanize_level_for_groove_intensity(intensity: str) -> str:
    mapping = {"Light": "Light", "Medium": "Moderate", "Heavy": "Strong"}
    return mapping.get(str(intensity or "").strip(), "Moderate")


def flush_pending_backing_context_handoff(session: dict[str, Any]) -> bool:
    """Return True when a Creative/custom backing handoff is queued (does not consume)."""
    return bool(session.get(PENDING_BACKING_CONTEXT_APPLY))


def backing_page_sync_id(session: dict[str, Any], *, song_sync_id: str = "") -> str:
    """Stable BPM/widget sync id for one backing source identity.

    Must not include live BPM (or the full source signature, which hashes BPM).
    A BPM-in-id slider remounts on every tempo edit and snaps back to source BPM.
    """
    ctx = get_backing_context(session)
    if ctx is not None and ctx.source == "custom_progression":
        # Prefer stable Custom pick identity. Revision-id churn remounts the
        # Tempo slider and snaps every BPM edit back to the source default.
        sig = str(ctx.bound_pick_key or ctx.active_song_id or ctx.custom_revision_id or "").strip()
        if sig:
            return f"custom:{sig}"
        return "custom:progression"
    ctx = active_creative_backing_context(session)
    if ctx is None:
        return str(song_sync_id or "").strip()
    source = str(ctx.source or "").strip() or "creative"
    identity = ""
    if source == "entry_jam":
        # Never use catalog bound_pick_key — that remounted the Jam slider onto
        # Shape-of-You 96. Prefer launch_id (stable for one Backing play session)
        # over jam_id — style-label churn reminted jam_id and snapped TEMPO to 98
        # while Current stayed 111 after refresh.
        launch = ""
        try:
            from backing_play_session import BACKING_PLAY_SESSION_KEY

            bag = session.get(BACKING_PLAY_SESSION_KEY)
            if isinstance(bag, dict):
                launch = str(bag.get("launch_id") or "").strip()
        except Exception:
            launch = ""
        if not launch:
            try:
                raw = session.get(BACKING_CONTEXT_KEY)
                if isinstance(raw, dict):
                    launch = str(raw.get(BACKING_SESSION_LAUNCH_ID_BLOB_KEY) or "").strip()
            except Exception:
                launch = ""
        identity = str(
            launch
            or getattr(ctx, "jam_id", None)
            or getattr(ctx, "active_song_id", None)
            or getattr(ctx, "entry_mode", None)
            or source
        ).strip()
    else:
        identity = str(
            ctx.bound_pick_key
            or ctx.mission_id
            or ctx.active_song_id
            or ctx.entry_mode
            or source
        ).strip()
    return f"creative:{source}:{identity}"


def sync_creative_handoff_keys(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    """Read Creative widget values into canonical keys before building backing context."""
    try:
        from creative_key_sync import (
            apply_creative_concert_key,
            creative_entry_concert_key,
            sync_creative_style_jam_meta,
        )
    except ImportError:
        return
    sync_creative_style_jam_meta(session)
    key = creative_entry_concert_key(session)
    if key:
        apply_creative_concert_key(session, key, st_like=st_like)


def creative_specialized_backing_handoff_ready(
    session: dict[str, Any],
    *,
    creative_source: str,
) -> tuple[bool, str]:
    """True when open_backing_from_creative sealed a valid specialized BackingContext."""
    try:
        from musical_context_coherence import (
            MUSICAL_CONTEXT_COHERENCE_BLOCK_KEY,
            clear_coherence_handoff_block,
            resolve_coherent_musical_context,
            validate_coherent_musical_context,
        )

        block = session.get(MUSICAL_CONTEXT_COHERENCE_BLOCK_KEY)
        ctx = get_backing_context(session)
        if ctx is not None and creative_source == "entry_jam":
            prog = list(getattr(ctx, "progression", None) or [])
            coherent = resolve_coherent_musical_context(session)
            coherence_v: list[str] = []
            if coherent is not None:
                coherence_v = validate_coherent_musical_context(coherent)
            if prog and not coherence_v:
                clear_coherence_handoff_block(session)
                block = None
        if isinstance(block, dict) and block.get("blocked"):
            return False, "coherence_blocked"
    except ImportError:
        pass
    ctx = get_backing_context(session)
    if ctx is None:
        return False, "missing_backing_context"
    src = str(getattr(ctx, "source", "") or "").strip()
    if creative_source == "entry_jam":
        if src != "entry_jam":
            return False, f"unexpected_source:{src or 'empty'}"
        prog = list(getattr(ctx, "progression", None) or [])
        if not prog:
            return False, "empty_progression"
    elif creative_source == "mission" and src != "mission":
        return False, f"unexpected_source:{src or 'empty'}"
    elif creative_source == "song_improv" and src != "song_improv":
        return False, f"unexpected_source:{src or 'empty'}"
    elif creative_source == "custom_progression" and src != "custom_progression":
        return False, f"unexpected_source:{src or 'empty'}"
    return True, "ok"


def open_backing_from_creative(
    session: dict[str, Any],
    *,
    source: BackingSource,
    st_like: Any | None = None,
    skip_workflow_activation: bool = False,
) -> BackingContext:
    """Build, store, and apply Creative backing context."""
    from backing_musical_state import clear_stale_chart_session_keys
    from songs.playback_defaults import _CANONICAL_BACKING_ID_KEY

    try:
        from backing_source_navigation import (
            BACKING_PROVENANCE_CREATIVE,
            set_backing_open_provenance,
        )

        set_backing_open_provenance(session, BACKING_PROVENANCE_CREATIVE)
    except ImportError:
        pass
    try:
        from creative_source_ownership_contract import stamp_explicit_backing_handoff

        stamp_explicit_backing_handoff(session, str(source))
    except ImportError:
        session["_backing_explicit_handoff_source"] = str(source)
        session["_backing_explicit_handoff_epoch"] = int(session.get("_backing_explicit_handoff_epoch") or 0) + 1

    # Instrument is user-owned — capture before any hydrate and restore after.
    _preserved_instrument = str(session.get("instrument") or "").strip()
    _preserved_level = str(session.get("level") or "").strip()
    _preserved_focus = str(session.get("focus") or "").strip()
    try:
        from backing_source_navigation import snapshot_practice_source_display_key

        snapshot_practice_source_display_key(session)
    except ImportError:
        pass
    try:
        from songs.music_source import snapshot_catalog_before_creative

        snapshot_catalog_before_creative(session, refresh_if_pick_changed=True)
    except ImportError:
        pass
    try:
        from backing_creative_return_route import read_live_creative_surface_at_backing_launch

        _launch_tab, _launch_entry = read_live_creative_surface_at_backing_launch(session)
        if _launch_entry in ("Style Jam Mode", "Jam Session Generator"):
            session["_backing_handoff_entry_mode"] = _launch_entry
    except ImportError:
        _launch_tab, _launch_entry = "", ""
    try:
        from creative_key_sync import CREATIVE_CONCERT_KEY_SOURCE

        session.pop(CREATIVE_CONCERT_KEY_SOURCE, None)
    except ImportError:
        pass
    _skip_sbi_composition_key_sync = False
    try:
        from source_session_state import sbi_composition_source_selected

        _skip_sbi_composition_key_sync = bool(
            str(source) == "song_improv" and sbi_composition_source_selected(session)
        )
    except ImportError:
        _skip_sbi_composition_key_sync = False
    if not _skip_sbi_composition_key_sync and str(source) != "mission":
        # Mission Practice Key comes from mission_owner_contract — do not let
        # creative_entry_concert_key (often Original) overwrite sticky Practice.
        sync_creative_handoff_keys(session, st_like=st_like)
    if str(source) == "entry_jam":
        try:
            from improv_jam_session_projection import sync_improv_jam_session_from_active_blob

            sync_improv_jam_session_from_active_blob(
                session, writer="open_backing_from_creative", phase="pre_build"
            )
        except ImportError:
            pass
    try:
        from creative_session_state import sync_creative_session_from_session

        sync_creative_session_from_session(session)
    except ImportError:
        pass
    if not _launch_tab or not _launch_entry:
        try:
            from backing_creative_return_route import read_live_creative_surface_at_backing_launch

            late_tab, late_entry = read_live_creative_surface_at_backing_launch(session)
            _launch_tab = _launch_tab or late_tab
            _launch_entry = _launch_entry or late_entry
        except ImportError:
            pass
    try:
        from backing_session_route import on_creative_backing_handoff

        on_creative_backing_handoff(session, source=str(source))
    except ImportError:
        pass
    if source == "song_improv":
        try:
            from mission_workflow_context import _deactivate_entry_jam_transient_for_missions

            _deactivate_entry_jam_transient_for_missions(session)
        except ImportError:
            pass
    if source == "mission":
        ctx = build_mission_context(session)
    elif source == "song_improv":
        ctx = build_song_improv_context(session)
    elif source == "custom_progression":
        ctx = build_custom_progression_context(session)
    else:
        if str(source) == "entry_jam":
            try:
                from generated_workflow_artifact import seal_backing_handoff_snapshot_for_creative_open
                from generated_workflow_artifact import WORKFLOW_OWNER_INTEGRITY_USER_MESSAGE_KEY
                from musical_context_coherence import CreativeBackingHandoffBlocked

                sealed = seal_backing_handoff_snapshot_for_creative_open(session)
                if not sealed:
                    msg = str(session.get(WORKFLOW_OWNER_INTEGRITY_USER_MESSAGE_KEY) or "").strip()
                    if not msg:
                        msg = "Specialized backing handoff could not seal the generated artifact snapshot."
                    raise CreativeBackingHandoffBlocked(msg)
            except ImportError:
                pass
        try:
            from musical_context_coherence import CreativeBackingHandoffBlocked

            ctx = build_entry_jam_context(session)
        except CreativeBackingHandoffBlocked:
            raise
    try:
        from workflow_musical_authority import validate_workflow_consistency, workflow_type_from_backing_source
        from music_workflow_activation import activate_workflow_simple
        from music_workflow_state_store import get_active_workflow_pointer, get_workflow_blob

        entry_for_wf = str(getattr(ctx, "entry_mode", "") or session.get("improv_entry_mode") or "")
        launch_wf = workflow_type_from_backing_source(
            str(ctx.source or source),
            entry_mode=entry_for_wf,
        )
        ptr = get_active_workflow_pointer(session)
        if (
            ptr
            and ptr.workflow_owner in {"jam_session_generator", "style_jam"}
            and str(source) in {"entry_jam", ""}
            and str(getattr(ctx, "source", "") or "") == "entry_jam"
            and (
                not launch_wf
                or str(ptr.workflow_owner) == str(launch_wf)
            )
        ):
            launch_wf = str(ptr.workflow_owner)
        session["_backing_launch_workflow"] = launch_wf
        owner = str(launch_wf)
        if source == "mission":
            owner = "mission_jam"
        elif source == "song_improv":
            owner = "song_based_improvisation"
        elif source == "custom_progression":
            owner = "regular_custom_backing"
        elif str(ctx.source or "") == "entry_jam":
            owner = launch_wf if launch_wf in {"style_jam", "jam_session_generator"} else "entry_jam"
        else:
            owner = "regular_catalog_backing"
        if not skip_workflow_activation and ptr and owner in {"jam_session_generator", "style_jam"}:
            if (
                str(ptr.workflow_owner or "") == owner
                and get_workflow_blob(session, str(ptr.workflow_owner), str(ptr.workflow_session_id or "")) is not None
            ):
                skip_workflow_activation = True
        if not skip_workflow_activation:
            activate_workflow_simple(
                session,
                owner,
                activation_source="open_backing_from_creative",
                page_route="backing",
                return_route="creative",
                navigation_intent="backing_open",
                persist_policy="durable_handoff",
            )
        validate_workflow_consistency(session, ctx)
    except ImportError:
        try:
            from workflow_musical_authority import validate_workflow_consistency, workflow_type_from_backing_source

            launch_wf = workflow_type_from_backing_source(
                str(ctx.source or source),
                entry_mode=str(getattr(ctx, "entry_mode", "") or session.get("improv_entry_mode") or ""),
            )
            session["_backing_launch_workflow"] = launch_wf
            validate_workflow_consistency(session, ctx)
        except ImportError:
            pass
    try:
        from generated_jam_key_context import activate_generated_jam_key_ownership

        if source in {"entry_jam"} or str(ctx.source or "") == "entry_jam":
            activate_generated_jam_key_ownership(session, entry_mode=str(ctx.entry_mode or ""))
    except ImportError:
        pass
    existing = get_backing_context(session)
    if not existing or existing.source_signature != ctx.source_signature or existing.source != ctx.source:
        session.pop(_CANONICAL_BACKING_ID_KEY, None)
        session.pop(BACKING_CTX_TRANSPORT_APPLIED_SIG, None)
    if existing and existing.source_signature == ctx.source_signature and existing.source == ctx.source:
        ctx.created_at = existing.created_at
    clear_stale_chart_session_keys(session)
    launch_wf = str(session.get("_backing_launch_workflow") or "").strip()
    owner = launch_wf or "style_jam"
    if source == "mission":
        owner = "mission_jam"
    elif source == "song_improv":
        owner = "song_based_improvisation"
    elif source == "custom_progression":
        owner = "regular_custom_backing"
    elif str(ctx.source or "") == "entry_jam":
        owner = launch_wf if launch_wf in {"style_jam", "jam_session_generator"} else "style_jam"
    creative_return_route = None
    try:
        from backing_creative_return_route import capture_creative_return_route_at_backing_launch

        creative_return_route = capture_creative_return_route_at_backing_launch(
            session,
            backing_source=str(ctx.source or source),
            workflow_owner=owner,
            launch_tab=_launch_tab,
            launch_entry=_launch_entry,
            ctx=ctx,
        )
    except ImportError:
        pass
    set_backing_context(
        session,
        ctx,
        creative_return_route=creative_return_route,
        trace_caller="open_backing_from_creative",
    )
    if source == "mission":
        # Seal Mission Practice Key after ctx store — Backing page widgets must
        # not fall through to Original when sticky temporarily misses.
        try:
            from creative_key_sync import (
                canonical_mission_practice_key,
                seed_mission_backing_practice_key_widget,
            )
            from mission_owner_contract import HANDOFF_PRACTICE_KEY, HANDOFF_WRITTEN_KEY, _mission_handoff_diag
            from session_widget_safe import reconcile_practice_key_fields, safe_assign_display_key

            sealed = str(
                session.get(HANDOFF_PRACTICE_KEY)
                or canonical_mission_practice_key(session)
                or getattr(ctx, "concert_key", "")
                or ""
            ).strip()
            written = str(session.get(HANDOFF_WRITTEN_KEY) or "").strip()
            _mission_handoff_diag(
                "open_backing_mission_pk_seal",
                {
                    "sealed": sealed,
                    "written": written,
                    "ctx_concert_before": getattr(ctx, "concert_key", ""),
                    "pk_commit": str(session.get("_pk_user_commit_token") or ""),
                    "display_key": str(session.get("display_key") or ""),
                },
            )
            if sealed:
                # Concert Practice only — never assign written chart into Practice fields.
                safe_assign_display_key(session, sealed, widget_safe=True, st_like=st_like)
                reconcile_practice_key_fields(session, authoritative=sealed)
                session["improv_mission_concert_key"] = sealed
                session["concert_key"] = sealed
                seed_mission_backing_practice_key_widget(session)
                ctx.concert_key = sealed
                ctx.display_key = sealed
                ctx.key = sealed
                ctx.chart_display_key = written or _resolve_chart_display_key(session, sealed)
                set_backing_context(
                    session,
                    ctx,
                    creative_return_route=creative_return_route,
                    trace_caller="open_backing_from_creative_mission_pk_seal",
                )
        except ImportError:
            pass
    # Slice 4 — seal explicit Backing owner envelope at Creative launch.
    # PK / shape / instrument mutations later must not re-guess ownership.
    try:
        from backing_owner_envelope import (
            OWNER_MISSION,
            RETURN_BY_OWNER,
            normalize_backing_owner,
            stamp_envelope_from_backing_context,
            update_envelope_musical_state,
        )

        owner = normalize_backing_owner(str(source or getattr(ctx, "source", "") or ""), session=session)
        ret = RETURN_BY_OWNER.get(owner, "")
        if owner == OWNER_MISSION:
            ret = "mission"
        written = ""
        if owner == OWNER_MISSION:
            written = str(session.get("_mission_backing_handoff_written_key") or "").strip()
        stamp_envelope_from_backing_context(
            session,
            ctx,
            source_override=owner or str(source or ""),
            return_destination=ret,
            written_key=written,
        )
        # Mission launch: disk envelope must match sealed handoff (F/G), never a
        # lagging Original-echo D/E that autosave can persist while UI already shows F.
        if owner == OWNER_MISSION:
            try:
                from mission_owner_contract import (
                    HANDOFF_PRACTICE_KEY,
                    HANDOFF_SOUNDING_KEY,
                    HANDOFF_WRITTEN_KEY,
                )

                sealed = str(session.get(HANDOFF_PRACTICE_KEY) or "").strip()
                if sealed:
                    update_envelope_musical_state(
                        session,
                        practice_key=sealed,
                        sounding_key=str(session.get(HANDOFF_SOUNDING_KEY) or sealed).strip()
                        or sealed,
                        written_key=str(
                            session.get(HANDOFF_WRITTEN_KEY) or written or ""
                        ).strip(),
                    )
            except ImportError:
                pass
    except ImportError:
        pass
    try:
        jam_sid = str(backing_page_sync_id(session, song_sync_id=str(ctx.active_song_id or "")) or "").strip()
        if jam_sid:
            session["_backing_page_bpm_sync_id"] = jam_sid
            session["_backing_trace_sync_id"] = jam_sid
            session["_active_bpm_sync_id"] = jam_sid
    except Exception:
        pass
    try:
        from backing_source_navigation import (
            mark_specialized_backing_handoff_entry,
            stamp_backing_restore_anchor,
        )

        # Anchor restore eligibility to the active catalog/custom source epoch.
        stamp_backing_restore_anchor(session)
        mark_specialized_backing_handoff_entry(session)
    except ImportError:
        pass
    # New Creative → Backing play session: Current BPM must initialize from the
    # generated/source BPM (e.g. Style Jam 130 / Jam 98), not a stale prior
    # play-session override or catalog slider (95).
    try:
        from backing_play_session import expire_backing_play_session
        from songs.playback_defaults import seed_backing_bpm_slider_before_widget

        same_sig = bool(
            existing
            and existing.source_signature == ctx.source_signature
            and existing.source == ctx.source
        )
        prev_prog = list(getattr(existing, "progression", None) or []) if existing else []
        new_prog = list(getattr(ctx, "progression", None) or [])
        new_bpm = int(getattr(ctx, "bpm", 0) or 0)
        # Note: Style/Jam may mint a new jam_id on rebuild — do not treat jam_id
        # alone as a new play source (that wiped Current BPM on same-jam reopen).
        identity_shift = bool(
            not existing
            or str(existing.source or "") != str(ctx.source or "")
            or str(getattr(existing, "mission_id", "") or "") != str(getattr(ctx, "mission_id", "") or "")
            or str(getattr(existing, "entry_mode", "") or "") != str(getattr(ctx, "entry_mode", "") or "")
            or prev_prog != new_prog
            # Backing state v2 (user, 2026-12-04): every Generate is its own jam (its immutable launch id), even when
            # it produced the same progression - a second Bossa Nova jam kept the first one's Jazz swing.
            or str(getattr(existing, "generation_id", "") or "") != str(getattr(ctx, "generation_id", "") or "")
        )
        # New generated jam with a different SOURCE default BPM must seed Current
        # even when source_signature no longer hashes BPM.
        source_default_bpm_changed = False
        try:
            from backing_play_session import get_backing_play_session

            ps = get_backing_play_session(session)
            prev_default = int(((ps or {}).get("defaults") or {}).get("bpm") or 0)
            has_live_override = False
            try:
                has_live_override = int(((ps or {}).get("overrides") or {}).get("bpm") or 0) > 0
            except (TypeError, ValueError):
                has_live_override = False
            if (
                new_bpm > 0
                and prev_default > 0
                and int(new_bpm) != int(prev_default)
                and not has_live_override
            ):
                source_default_bpm_changed = True
            elif new_bpm > 0 and existing is not None and not has_live_override:
                prev_ctx_bpm = int(getattr(existing, "bpm", 0) or 0)
                if prev_ctx_bpm > 0 and int(new_bpm) != int(prev_ctx_bpm):
                    source_default_bpm_changed = True
        except ImportError:
            source_default_bpm_changed = False
        try:
            from backing_play_session import (
                apply_backing_play_session_to_widgets,
                backing_play_session_has_override,
            )

            has_bpm_override = backing_play_session_has_override(session, "bpm")
        except ImportError:
            apply_backing_play_session_to_widgets = None  # type: ignore[assignment]
            has_bpm_override = False

        if (
            source_default_bpm_changed
            or (not same_sig and identity_shift)
            or (not same_sig and not has_bpm_override)
        ):
            # New generated/source identity (or first open): initialize from source BPM.
            expire_backing_play_session(session)
            source_bpm = new_bpm
            if source_bpm > 0:
                sync_id = ""
                try:
                    sync_id = str(backing_page_sync_id(session, song_sync_id=str(ctx.active_song_id or "")) or "")
                except Exception:
                    sync_id = ""
                if not sync_id:
                    sync_id = str(
                        session.get("_active_bpm_sync_id")
                        or session.get("_backing_trace_sync_id")
                        or getattr(ctx, "source_signature", "")
                        or ""
                    ).strip()
                seed_backing_bpm_slider_before_widget(session, sync_id=sync_id, bpm=source_bpm)
        elif has_bpm_override and apply_backing_play_session_to_widgets is not None:
            # Same play identity (or signature churn): keep Current override BPM.
            apply_backing_play_session_to_widgets(session)
        # Same play-session / active override: never reseed Current BPM from source.
    except ImportError:
        pass
    try:
        from musical_context_coherence import clear_coherence_handoff_block

        clear_coherence_handoff_block(session)
    except ImportError:
        session.pop("_musical_context_coherence_handoff_block", None)
    try:
        from creative_return_trace import trace_backing_launch

        trace_backing_launch(
            session,
            launch_tab=_launch_tab,
            launch_entry=_launch_entry,
            sealed_route=creative_return_route,
            backing_source=str(ctx.source or source),
        )
    except ImportError:
        pass
    if source == "mission":
        try:
            from mission_practice_context import (
                MISSION_BACKING_SOUNDING_CHORD_KEY,
                MISSION_EXACT_BACKING_ARMED_KEY,
                ensure_mission_practice_context,
                seal_recording_context,
            )

            if ctx.progression:
                session[MISSION_BACKING_SOUNDING_CHORD_KEY] = str(ctx.progression[0] or "").strip()
            session[MISSION_EXACT_BACKING_ARMED_KEY] = True
            ensure_mission_practice_context(session, force=True)
            seal_recording_context(session, association="mission_backing_jam")
        except ImportError:
            pass
    if existing and existing.source_signature == ctx.source_signature and existing.source == ctx.source:
        apply_backing_context_to_session(
            session,
            ctx,
            st_like=st_like,
            apply_transport_bpm=False,
        )
    else:
        # Signature churn with an active play-session BPM override must not
        # reseal Current BPM from source (Style/Jam refresh / same jam reopen).
        skip_transport = False
        try:
            from backing_play_session import backing_play_session_has_override

            skip_transport = bool(
                backing_play_session_has_override(session, "bpm")
                and not (
                    not existing
                    or str(existing.source or "") != str(ctx.source or "")
                    or str(getattr(existing, "mission_id", "") or "") != str(getattr(ctx, "mission_id", "") or "")
                    or str(getattr(existing, "entry_mode", "") or "") != str(getattr(ctx, "entry_mode", "") or "")
                    or (
                        int(getattr(existing, "bpm", 0) or 0) > 0
                        and int(getattr(ctx, "bpm", 0) or 0) > 0
                        and int(existing.bpm) != int(ctx.bpm)
                    )
                    or list(getattr(existing, "progression", None) or []) != list(getattr(ctx, "progression", None) or [])
                    # Backing state v2: a new Generate is a new jam even with the same progression and tempo.
                    or str(getattr(existing, "generation_id", "") or "") != str(getattr(ctx, "generation_id", "") or "")
                )
            )
        except ImportError:
            skip_transport = False
        apply_backing_context_to_session(
            session,
            ctx,
            st_like=st_like,
            apply_transport_bpm=not skip_transport,
        )
        if skip_transport:
            try:
                from backing_play_session import apply_backing_play_session_to_widgets

                apply_backing_play_session_to_widgets(session)
            except ImportError:
                pass
    set_backing_source_preference(session, BACKING_PREF_CREATIVE)
    sync_live_keys_from_backing_context(session, st_like=st_like)
    try:
        from backing_workflow_context import sync_backing_workflow_envelope

        sync_backing_workflow_envelope(session, ctx)
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session, "backing")
        save_page_snapshot(session, "creative")
    except ImportError:
        pass
    # Restore user-owned instrument/level/focus if any hydrate path overwrote them.
    if _preserved_instrument:
        live = str(session.get("instrument") or "").strip()
        if live != _preserved_instrument:
            try:
                from practice_setup_globals import set_active_instrument

                set_active_instrument(
                    session,
                    _preserved_instrument,
                    source="open_backing_preserve_instrument",
                )
            except ImportError:
                session["instrument"] = _preserved_instrument
    if _preserved_level and not str(session.get("level") or "").strip():
        session["level"] = _preserved_level
    if _preserved_focus and not str(session.get("focus") or "").strip():
        session["focus"] = _preserved_focus
    return ctx


BACKING_SOURCE_PREFERENCE_KEY = "_backing_source_preference"
BACKING_PREF_CATALOG = "catalog"
BACKING_PREF_CUSTOM = "custom"
BACKING_PREF_CREATIVE = "creative"


def set_backing_source_preference(session: dict[str, Any], preference: str) -> None:
    session[BACKING_SOURCE_PREFERENCE_KEY] = str(preference or "").strip()


def get_backing_source_preference(session: dict[str, Any]) -> str:
    return str(session.get(BACKING_SOURCE_PREFERENCE_KEY) or "").strip()


def clear_backing_source_preference(session: dict[str, Any]) -> None:
    session.pop(BACKING_SOURCE_PREFERENCE_KEY, None)


def creative_nested_backing_should_override_catalog(
    session: dict[str, Any],
) -> bool:
    """True when reboot/hydrate must rebuild Creative SBI/Mission/Jam over a stale catalog ctx.

    Contract: refresh/reboot keeps the same nested Backing visit. A persisted
    ``regular_song`` blob must not win when Creative still owns nested Custom
    SBI. After an explicit Return to Catalog, leftover Jam/Mission tab or a
    saved Jam UUID must not reclaim Backing — Catalog is the current owner.
    """
    nested_custom_sbi = bool(session.get(NESTED_CUSTOM_SBI_BACKING_KEY)) or bool(
        session.get("_sbi_custom_sidebar_overlay")
    )
    if session.get("_backing_released_specialized_context") and not nested_custom_sbi:
        return False
    if int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0:
        return False
    page = str(session.get("studio_page") or "").strip()
    if page != "backing":
        return False
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if handoff in {"song_improv", "mission", "entry_jam"}:
        return True
    try:
        from creative_workspace_state_persistence import CREATIVE_WORKSPACE_STATE_KEY

        cw = session.get(CREATIVE_WORKSPACE_STATE_KEY)
        cw = cw if isinstance(cw, dict) else {}
    except ImportError:
        cw = {}
    entry = str(
        session.get("improv_entry_mode") or cw.get("improv_entry_mode") or ""
    ).strip()
    tab = str(
        session.get("improv_intelligence_tab")
        or cw.get("improv_intelligence_tab")
        or ""
    ).strip()
    preview = str(
        session.get("sbi_preview_source")
        or session.get("improv_song_source")
        or cw.get("sbi_preview_source")
        or cw.get("improv_song_source")
        or ""
    ).strip()
    nested_custom_sbi = nested_custom_sbi or (
        "Song-Based" in entry and preview == "Custom progression"
    )
    ctx = get_backing_context(session)
    ctx_src = str(getattr(ctx, "source", "") or "") if ctx is not None else ""
    pref = get_backing_source_preference(session)
    # H4: explicit Return leaves current owner as Catalog. A saved Jam UUID,
    # leftover Entry & Jam tab, or leftover Creative tool must not reclaim
    # Backing. H2 stale-catalog + nested Custom SBI still overrides below.
    if pref == BACKING_PREF_CATALOG and not nested_custom_sbi:
        return False
    if ctx_src == "regular_song":
        if nested_custom_sbi:
            return True
        return False
    if "Song-Based" in entry or tab in {"Entry & Jam", "Entry and Jam"}:
        return True
    if tab == "Missions" or "mission" in entry.lower():
        return True
    if tab in {"Entry & Jam", "Entry and Jam"} and (
        "Jam" in entry or "Style" in entry
    ):
        return True
    try:
        from creative_session_state import get_creative_session

        # Do not call creative_session_is_active here — it asks
        # catalog_or_custom_backing_is_authoritative, which calls this function.
        sess = get_creative_session(session)
        if sess is not None:
            tool = str(getattr(sess, "tool_type", "") or "")
            if tool in {
                "song_based_improvisation",
                "mission",
                "entry_jam",
                "jam_generator",
                "style_jam",
                "entry_style_jam",
                "jam_session_generator",
            }:
                return True
    except ImportError:
        pass
    return False


def catalog_or_custom_backing_is_authoritative(session: dict[str, Any]) -> bool:
    """True when catalog or custom practice owns key/progression (Creative must not reclaim)."""
    if creative_nested_backing_should_override_catalog(session):
        return False
    try:
        from music_source_ownership import intended_practice_owner

        practice = intended_practice_owner(session)
        if practice in {"catalog", "custom"}:
            return True
    except ImportError:
        pass
    pref = get_backing_source_preference(session)
    if pref in {BACKING_PREF_CATALOG, BACKING_PREF_CUSTOM}:
        return True
    ctx = get_backing_context(session)
    return ctx is not None and ctx.source in {"regular_song", "custom_progression"}


def ctx_is_stale_creative_for_practice(session: dict[str, Any], ctx: BackingContext | None) -> bool:
    """True when live catalog/custom/composition practice should replace a Creative backing_context."""
    ctx_source = str(getattr(ctx, "source", "") or "").strip() if ctx is not None else ""
    src = ctx_source
    specialized = {"mission", "song_improv", "entry_jam"}
    # Composition must win before catalog/custom fallbacks.
    try:
        from songs.music_source import (
            SOURCE_COMPOSITION,
            composition_song_is_active,
            explicit_music_source_choice,
            picker_composition_mode,
        )

        explicit = explicit_music_source_choice(session)
        if composition_song_is_active(session) or picker_composition_mode(session) or explicit == SOURCE_COMPOSITION:
            return ctx_source != "composition_song"
    except ImportError:
        pass
    if ctx is not None and ctx_source == "composition_song":
        try:
            from backing_source_navigation import _backing_owner_stale_for_active_source

            return _backing_owner_stale_for_active_source(session)
        except ImportError:
            return False
    if ctx is not None and ctx.source in {"regular_song", "custom_progression"}:
        return False
    # Explicit Creative → Backing handoff outranks Global Active source type.
    # Custom GA must not reclaim Mission/SBI/Jam that was just opened from Creative.
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if (
        handoff in specialized
        and src == handoff
        and not session.get("_backing_released_specialized_context")
    ):
        return False
    # Use raw practice owner — intentional Creative/Mission must not hide an
    # explicit Songs Catalog/Custom switch (H9: Custom Active + sealed Mission).
    try:
        from music_source_ownership import _raw_practice_owner

        raw = _raw_practice_owner(session)
        if raw == "custom":
            # Custom SBI uses CPL under song_improv — not a stale Mission overlay.
            if (
                src == "song_improv"
                and not session.get("_backing_released_specialized_context")
                and (
                    bool(getattr(ctx, "custom_revision_id", None))
                    or str(getattr(ctx, "bound_pick_key", "") or "").lower().startswith("custom")
                )
            ):
                return False
            # Explicit Mission/Jam under Custom GA already returned False above.
            # Leftover sealed Mission without handoff remains stale (H9).
            return ctx is None or src != "custom_progression"
        if raw == "catalog":
            # Catalog Global Active still allows intentional Mission/SBI/Jam overlay
            # unless specialized ownership was explicitly released.
            if session.get("_backing_released_specialized_context"):
                return ctx is None or src != "regular_song"
            if src in specialized:
                return False
            # No specialized overlay — catalog practice should own Backing.
            return ctx is None
        # raw is None / unknown — do not call intended_practice_owner here.
        # That helper calls intentional_creative_backing_active → this function (re-entry).
    except ImportError:
        pass
    try:
        from songs.music_source import (
            cpl_session_is_active,
            custom_progression_is_active,
            is_custom_progression,
        )

        # CPL active during Custom SBI is expected — do not treat as stale reclaim.
        if src == "song_improv" and (
            bool(getattr(ctx, "custom_revision_id", None))
            or str(getattr(ctx, "bound_pick_key", "") or "").lower().startswith("custom")
        ):
            return False
        if (
            cpl_session_is_active(session)
            or is_custom_progression(session)
            or custom_progression_is_active(session)
        ):
            return True
    except ImportError:
        pass
    if get_backing_source_preference(session) in {BACKING_PREF_CATALOG, BACKING_PREF_CUSTOM}:
        if src in specialized and not session.get("_backing_released_specialized_context"):
            return False
        return True
    return False


def open_live_practice_backing(session: dict[str, Any], *, st_like: Any | None = None) -> BackingContext | None:
    """Rebuild backing_context from the live catalog/custom practice source."""
    try:
        from mission_pk_reclaim_trace import note_mission_pk_reclaim

        note_mission_pk_reclaim(session, writer="open_live_practice_backing")
    except ImportError:
        pass
    try:
        from backing_source_navigation import open_backing_for_practice_source

        return open_backing_for_practice_source(session, st_like=st_like)
    except ImportError:
        return None


def _release_creative_backing_ownership(session: dict[str, Any]) -> None:
    """Suspend live Creative backing widgets; preserve creative_session blob for later return."""
    try:
        from creative_session_state import sync_creative_session_from_session

        sync_creative_session_from_session(session)
    except ImportError:
        pass
    _detach_creative_backing_from_session(session)
    for key in (
        "improv_entry_mode",
        "improv_generated_sections",
        "improv_jam_session",
        "improv_style_meta",
        "improv_style",
        "improv_jam_style",
        "improv_mood",
        "improv_difficulty",
        "improv_groove",
        "improv_jam_mood",
        "improv_style_bpm",
        "improv_jam_bpm",
        "improv_style_key",
        "improv_jam_key",
        "improv_style_meter",
    ):
        session.pop(key, None)
    try:
        from studio_page_state import CREATIVE_BACKING_SONG_SOURCE_KEY, PENDING_IMPROV_SONG_SOURCE

        session.pop(CREATIVE_BACKING_SONG_SOURCE_KEY, None)
        session.pop(PENDING_IMPROV_SONG_SOURCE, None)
    except ImportError:
        pass


def _detach_creative_backing_from_session(session: dict[str, Any]) -> None:
    """Stop live Creative widgets from polluting catalog/custom backing (preserve creative_session)."""
    session.pop("_backing_creative_chart_sections", None)
    session.pop(PENDING_BACKING_CONTEXT_APPLY, None)
    try:
        from creative_key_sync import (
            IMPROV_JAM_KEY_TRACKER,
            IMPROV_STYLE_KEY_TRACKER,
            PENDING_IMPROV_JAM_KEY,
            PENDING_IMPROV_STYLE_KEY,
        )
    except ImportError:
        IMPROV_STYLE_KEY_TRACKER = "_improv_style_key_tracker"  # type: ignore[misc,assignment]
        IMPROV_JAM_KEY_TRACKER = "_improv_jam_key_tracker"  # type: ignore[misc,assignment]
        PENDING_IMPROV_STYLE_KEY = "_pending_improv_style_key"  # type: ignore[misc,assignment]
        PENDING_IMPROV_JAM_KEY = "_pending_improv_jam_key"  # type: ignore[misc,assignment]
    for key in (
        IMPROV_STYLE_KEY_TRACKER,
        IMPROV_JAM_KEY_TRACKER,
        PENDING_IMPROV_STYLE_KEY,
        PENDING_IMPROV_JAM_KEY,
        "_creative_chart_display_key",
    ):
        session.pop(key, None)
    try:
        from studio_cache import invalidate_session_cache

        invalidate_session_cache(session, "chart_bundle")
    except Exception:
        pass


def _original_key_for_active_song(session: dict[str, Any]) -> str:
    """Catalog/custom/composition original key for the active practice song."""
    try:
        from songs.music_source import composition_song_is_active

        if composition_song_is_active(session) or str(
            session.get("active_catalog_pick_key") or ""
        ).startswith("composition::"):
            from composition_songs_bridge import (
                composition_home_key,
                find_composition_document,
            )

            doc = find_composition_document(
                session, str(session.get("active_catalog_pick_key") or "")
            )
            if isinstance(doc, dict):
                home = str(composition_home_key(doc) or "").strip()
                if home:
                    return home
    except Exception:
        pass
    sel = session.get("selected_song")
    if isinstance(sel, dict):
        key = str(sel.get("key") or "").strip()
        if key:
            return key
    try:
        from active_song_state import canonical_active_song_context

        ctx = canonical_active_song_context(session)
        if isinstance(ctx, dict):
            key = str(ctx.get("original_key") or ctx.get("key") or "").strip()
            if key:
                return key
    except ImportError:
        pass
    return str(session.get("original_key") or "C").strip() or "C"


def _apply_practice_display_key(
    session: dict[str, Any],
    practice_key: str,
    *,
    st_like: Any | None = None,
) -> None:
    """Apply saved practice concert key without resetting to catalog/custom original."""
    key = str(practice_key or "C").strip() or "C"
    try:
        from session_widget_safe import safe_assign_display_key

        safe_assign_display_key(session, key, widget_safe=True, st_like=st_like)
    except ImportError:
        session["concert_key"] = key
        session["display_key"] = key
        session["_pending_display_key"] = key
    try:
        from backing_source_navigation import PRACTICE_SOURCE_DISPLAY_KEY, PRACTICE_SOURCE_PICK_KEY

        session[PRACTICE_SOURCE_DISPLAY_KEY] = key
        session[PRACTICE_SOURCE_PICK_KEY] = str(session.get("active_catalog_pick_key") or "").strip()
    except ImportError:
        pass


def _apply_original_song_display_key(
    session: dict[str, Any],
    original_key: str,
    *,
    st_like: Any | None = None,
) -> None:
    key = str(original_key or "C").strip() or "C"
    try:
        from session_widget_safe import safe_assign_display_key

        safe_assign_display_key(session, key, widget_safe=True, st_like=st_like)
    except ImportError:
        session["concert_key"] = key
        session["display_key"] = key
        session["_pending_display_key"] = key
    try:
        from backing_source_navigation import PRACTICE_SOURCE_DISPLAY_KEY, PRACTICE_SOURCE_PICK_KEY

        session[PRACTICE_SOURCE_DISPLAY_KEY] = key
        session[PRACTICE_SOURCE_PICK_KEY] = str(session.get("active_catalog_pick_key") or "").strip()
    except ImportError:
        pass


# The Now Singing pick the Karaoke Catalog Backing was last restored for.
KARAOKE_BACKING_SINGING_PICK_KEY = "_karaoke_backing_singing_pick"


def restore_regular_song_backing(session: dict[str, Any], *, st_like: Any | None = None) -> BackingContext:
    """Clear Creative/custom override and restore active catalog song backing.

    Ordinary Backing reruns that are already on this catalog pick must NOT expire
    the play session — that reminted Current BPM from source default (110→96).
    """
    from types import SimpleNamespace

    from songs.key_state import invalidate_backing_cache
    from songs.music_source import activate_catalog_song_for_backing, resolve_catalog_pick_for_backing_restore

    existing_ctx = get_backing_context(session)
    raw_blob = session.get(BACKING_CONTEXT_KEY)
    raw_src = str(raw_blob.get("source") or "").strip() if isinstance(raw_blob, dict) else ""
    leaving_source = str(getattr(existing_ctx, "source", "") or "").strip() if existing_ctx is not None else ""
    if not leaving_source:
        leaving_source = raw_src
    handoff_src = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if not leaving_source:
        leaving_source = handoff_src
    specialized_leave = leaving_source in {"entry_jam", "mission", "song_improv"} or handoff_src in {
        "entry_jam",
        "mission",
        "song_improv",
    }
    try:
        from h3_live_key_trace import dump_blocker_snapshot

        dump_blocker_snapshot(
            session,
            phase="restore_regular_song_backing",
            writer="restore_regular_song_backing",
            extra={"leaving_source": leaving_source, "handoff_src": handoff_src},
        )
    except Exception:
        pass
    specialized_practice_token = ""
    if specialized_leave:
        blob_key = ""
        if isinstance(raw_blob, dict):
            blob_key = str(
                raw_blob.get("concert_key") or raw_blob.get("display_key") or raw_blob.get("key") or ""
            ).strip()
        specialized_practice_token = str(
            session.get("display_key")
            or session.get("concert_key")
            or (getattr(existing_ctx, "concert_key", "") if existing_ctx is not None else "")
            or (getattr(existing_ctx, "display_key", "") if existing_ctx is not None else "")
            or (getattr(existing_ctx, "key", "") if existing_ctx is not None else "")
            or blob_key
            or session.get("improv_jam_key")
            or ""
        ).strip()
        if specialized_practice_token:
            session["_specialized_practice_token_leaving"] = specialized_practice_token
    try:
        import json
        import os
        import time

        _dump = os.path.join(str(os.environ.get("MUSIC_APP_DATA_DIR") or "").strip(), "_h4_return.jsonl")
        if _dump.strip("\\/"):
            with open(_dump, "a", encoding="utf-8") as _fh:
                _fh.write(
                    json.dumps(
                        {
                            "ts": time.time(),
                            "phase": "restore_regular_enter",
                            "specialized_leave": specialized_leave,
                            "leaving_source": leaving_source,
                            "handoff_src": handoff_src,
                            "token": specialized_practice_token,
                            "display_key": session.get("display_key"),
                            "pick": session.get("active_catalog_pick_key"),
                            "pk_map": dict(session.get("practice_key_by_source") or {}),
                        },
                        default=str,
                    )
                    + "\n"
                )
    except Exception:
        pass
    pick = str(session.get("active_catalog_pick_key") or "").strip()
    # During a Karaoke set the Catalog Backing being restored is the Now Singing
    # entry, not the global Now Editing song -- the same substitution
    # open_backing_for_practice_source makes. Comparing against the global pick
    # treated Start / Next onto a different song as "same song" and re-projected
    # the outgoing song's play-session tempo (Shape of You 96 on Perfect 95).
    karaoke_pick = ""
    try:
        import karaoke_mode as _km

        if _km.is_karaoke_session_active(session) and _km.is_voice_mode(session):
            karaoke_pick = str(_km.current_session_pick_key(session) or "").strip()
    except ImportError:
        karaoke_pick = ""
    if karaoke_pick:
        pick = karaoke_pick
    ctx_pick = ""
    if existing_ctx is not None:
        ctx_pick = str(
            getattr(existing_ctx, "bound_pick_key", "")
            or getattr(existing_ctx, "active_song_id", "")
            or ""
        ).strip()
    picks_match = bool(pick) and bool(ctx_pick) and pick == ctx_pick
    if pick and ctx_pick and not picks_match:
        try:
            from songs.music_source import _pick_keys_match

            picks_match = _pick_keys_match(pick, ctx_pick, session_state=session)
        except ImportError:
            picks_match = False
    # The Catalog rebuild below binds the context to the global (Now Editing)
    # song -- it must not re-couple global state to the singing entry -- so
    # during a Karaoke set the bound pick never equals the singing pick. Read as
    # "different song", every run rebuilt the context and invalidated the WAV
    # the Karaoke auto-generate had just made: Play and Next stayed silent. The
    # singing entry changing is what counts as a song change here.
    karaoke_switch = False
    if karaoke_pick:
        karaoke_switch = str(session.get(KARAOKE_BACKING_SINGING_PICK_KEY) or "") != karaoke_pick
        session[KARAOKE_BACKING_SINGING_PICK_KEY] = karaoke_pick
    else:
        session.pop(KARAOKE_BACKING_SINGING_PICK_KEY, None)
    already_same_catalog = (
        existing_ctx is not None
        and str(getattr(existing_ctx, "source", "") or "") == "regular_song"
        and (picks_match if not karaoke_pick else not karaoke_switch)
    )
    keep_play_session = False
    if already_same_catalog:
        try:
            from backing_play_session import (
                BACKING_PLAY_SESSION_EXPIRED_KEY,
                get_backing_play_session,
            )

            ps = get_backing_play_session(session)
            expired = bool(session.get(BACKING_PLAY_SESSION_EXPIRED_KEY)) or bool((ps or {}).get("expired"))
            keep_play_session = bool(ps) and not expired
        except ImportError:
            keep_play_session = False

    if not keep_play_session:
        try:
            from backing_play_session import expire_backing_play_session

            # Leaving a jam / Mission / SBI session changes the playback source,
            # and so does a Karaoke switch onto a different song. Expire as a
            # source change so neither the jam bag's tempo and groove (Bossa 70)
            # nor the outgoing song's play session is re-projected onto the
            # Catalog song's own Backing.
            expire_backing_play_session(
                session,
                song_changed=specialized_leave or karaoke_switch,
            )
        except ImportError:
            pass

    if already_same_catalog:
        # Ordinary Backing hydrate already owns this catalog pick. Re-entering
        # activate_catalog_song_for_backing with reason="creative_to_catalog"
        # force-resets identity, clears _last_backing_wav, and sets
        # BACKING_NEEDS_REGEN — so Play never mounts a player after generate.
        try:
            import json
            import os
            import time
            from pathlib import Path as _Path

            _data = _Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
            _data.mkdir(parents=True, exist_ok=True)
            with (_data / "_play_trace.jsonl").open("a", encoding="utf-8") as _fh:
                _fh.write(
                    json.dumps(
                        {
                            "t": time.time(),
                            "event": "same_catalog_early_return",
                            "pick": pick,
                            "ctx_pick": ctx_pick,
                            "has_wav": bool(
                                session.get("_last_backing_wav")
                                or session.get("_last_backing_wav_path")
                                or session.get("_last_backing_wav_b64")
                            ),
                            "needs_regen": bool(session.get("_backing_needs_regen")),
                            "wav_bytes": len(session.get("_last_backing_wav") or b""),
                            "wav_path": bool(session.get("_last_backing_wav_path")),
                        },
                        default=str,
                    )
                    + "\n"
                )
        except Exception:
            pass
        return existing_ctx

    preserved_jam_blob = None
    try:
        from generated_jam_key_change import copy_canonical_jam_uuid_blob
        from generated_workflow_artifact import invalidate_jam_backing_render_snapshot

        preserved_jam_blob = copy_canonical_jam_uuid_blob(session)
        invalidate_jam_backing_render_snapshot(session)
    except ImportError:
        session.pop("_backing_owner_artifact_snapshot", None)
        session.pop("_backing_handoff_entry_mode", None)
        session.pop("_backing_creative_chart_sections", None)
    try:
        set_backing_source_preference(session, BACKING_PREF_CATALOG)
    except Exception:
        pass

    reason = "creative_to_catalog"
    try:
        from backing_source_navigation import BACKING_INTENT_SWITCH_CATALOG, peek_key_transition_intent

        intent = peek_key_transition_intent(session)
        if intent == BACKING_INTENT_SWITCH_CATALOG:
            reason = "switch_to_catalog_backing"
    except ImportError:
        pass
    try:
        from songs.music_source import cpl_session_is_active, is_custom_progression

        if is_custom_progression(session) or cpl_session_is_active(session):
            reason = "switch_to_catalog_backing"
    except ImportError:
        pass
    try:
        from backing_source_navigation import BACKING_INTENT_CREATIVE_TO_CATALOG, set_key_transition_intent

        if reason == "switch_to_catalog_backing":
            set_key_transition_intent(session, BACKING_INTENT_SWITCH_CATALOG)
        else:
            set_key_transition_intent(session, BACKING_INTENT_CREATIVE_TO_CATALOG)
    except ImportError:
        pass
    clear_backing_context(session)
    try:
        from generated_jam_key_context import deactivate_generated_jam_key_ownership

        deactivate_generated_jam_key_ownership(session, pre_widget=True)
    except ImportError:
        pass
    try:
        from music_workflow_song_practice import (
            reconcile_practice_key_after_active_source_change,
            resolve_song_practice_key_token,
        )
        from songs.practice_key_state import get_practice_concert_key

        pick = str(session.get("active_catalog_pick_key") or "").strip()
        # When the active pick points at a composition/custom source, resolve
        # back to the last real catalog pick — otherwise get_practice_concert_key
        # would return the composition/custom song's key, not the catalog song's.
        _need_catalog_resolve = False
        if pick:
            try:
                from songs.music_source import _pick_key_is_catalog as _chk_cat
                if not _chk_cat(pick):
                    _need_catalog_resolve = True
            except ImportError:
                if any(pick.startswith(pfx) for pfx in ("composition::", "custom::", "creative::", "generated::")):
                    _need_catalog_resolve = True
        if _need_catalog_resolve:
            try:
                resolved = resolve_catalog_pick_for_backing_restore(session, reason=reason)
                if resolved:
                    pick = resolved
            except Exception:
                pass
        if specialized_leave:
            try:
                resolved = resolve_catalog_pick_for_backing_restore(session, reason=reason)
                if resolved:
                    pick = resolved
            except Exception:
                pass
            try:
                from songs.music_source import _pick_key_is_catalog as _is_cat

                if pick.startswith("creative::") or pick.startswith("generated::") or (
                    pick and not _is_cat(pick)
                ):
                    sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                    sel_pick = str((sel or {}).get("pick_key") or "").strip()
                    if sel_pick:
                        pick = sel_pick
            except Exception:
                if pick.startswith("creative::") or pick.startswith("generated::"):
                    sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                    pick = str((sel or {}).get("pick_key") or "").strip()
        saved = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
        live_dk = str(session.get("display_key") or session.get("concert_key") or "").strip()
        if specialized_leave:
            # Jam/Mission/SBI Practice Key must not become Catalog sticky PK.
            if not saved:
                sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                saved = str((sel or {}).get("key") or (sel or {}).get("original_key") or "").strip()
            if not saved or saved == specialized_practice_token:
                try:
                    from songs.music_source import resolve_catalog_song_for_pick

                    _sel, orig = resolve_catalog_song_for_pick(
                        session, pick, authoritative_transport=True
                    )
                    orig = str(orig or "").strip()
                    if orig and orig != specialized_practice_token:
                        saved = orig
                except Exception:
                    pass
            if saved and saved != specialized_practice_token:
                try:
                    from songs.key_state import begin_display_key_owner_transition

                    begin_display_key_owner_transition(
                        session,
                        new_owner_id=f"catalog::{pick}" if pick else "catalog",
                        canonical=saved,
                        stale=live_dk or specialized_practice_token,
                        st_like=st_like,
                    )
                except Exception:
                    pass
            if saved and pick and not pick.startswith("creative::") and not pick.startswith("generated::"):
                try:
                    from songs.practice_key_state import set_practice_concert_key

                    set_practice_concert_key(
                        session, saved, pick_key=pick, allow_restore_original=True
                    )
                except Exception:
                    pass
            if saved and saved != specialized_practice_token:
                session["_specialized_leave_catalog_pk"] = saved
                session["_specialized_leave_catalog_pick"] = pick
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, saved, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["_pending_display_key"] = saved
                    session["concert_key"] = saved
            try:
                import json
                import os
                import time

                _dump = os.path.join(str(os.environ.get("MUSIC_APP_DATA_DIR") or "").strip(), "_h4_return.jsonl")
                if _dump.strip("\\/"):
                    with open(_dump, "a", encoding="utf-8") as _fh:
                        _fh.write(
                            json.dumps(
                                {
                                    "ts": time.time(),
                                    "phase": "restore_regular_after_pk",
                                    "specialized_leave": specialized_leave,
                                    "token": specialized_practice_token,
                                    "pick": pick,
                                    "saved": saved,
                                    "sealed": session.get("_specialized_leave_catalog_pk"),
                                    "display_key": session.get("display_key"),
                                    "pk_map": dict(session.get("practice_key_by_source") or {}),
                                },
                                default=str,
                            )
                            + "\n"
                        )
            except Exception:
                pass
        elif not saved and live_dk:
            try:
                from songs.practice_key_state import set_practice_concert_key

                set_practice_concert_key(session, live_dk, pick_key=pick)
                saved = live_dk
            except Exception:
                saved = live_dk
        if specialized_leave:
            song_tok = saved
            if song_tok:
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, song_tok, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["_pending_display_key"] = song_tok
                    session["concert_key"] = song_tok
        elif reason == "switch_to_catalog_backing" and pick:
            # Same Global Active catalog pick with sticky PK: keep it.
            # Only force Original Key when this pick has no sticky override yet.
            if saved:
                song_tok = saved
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, song_tok, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["_pending_display_key"] = song_tok
                    session["concert_key"] = song_tok
            else:
                sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                prev_pick = ""
                try:
                    from songs.music_source import _LAST_ACTIVE_PICK_KEY

                    prev_pick = str(session.get(_LAST_ACTIVE_PICK_KEY) or "").strip()
                except ImportError:
                    prev_pick = ""
                song_tok = reconcile_practice_key_after_active_source_change(
                    session,
                    pick_key=pick,
                    original_key=str((sel or {}).get("key") or ""),
                    previous_pick_key=prev_pick,
                    source="restore_regular_song_backing",
                )
        else:
            song_tok = saved or live_dk or str(resolve_song_practice_key_token(session) or "").strip()
            try:
                from guitar_capo import CAPO_ENABLED_KEY, CAPO_SHAPE_KEY, shape_chart_key_for_concert, shape_tonic_only

                if session.get(CAPO_ENABLED_KEY):
                    shape = shape_tonic_only(str(session.get(CAPO_SHAPE_KEY) or ""))
                    # Capo Shape must never become Practice Key.
                    if saved and shape:
                        chart = shape_chart_key_for_concert(saved, shape)
                        if song_tok == chart and song_tok != saved:
                            song_tok = saved
                    # Capo is player context: keep the live song Practice Key when it
                    # still matches the active catalog song original. Stale sealed
                    # Roads PK (A) must not win while Love Story (C) is active.
                    sel = session.get("selected_song") if isinstance(session.get("selected_song"), dict) else {}
                    sel_key = str((sel or {}).get("key") or "").strip()
                    if live_dk and sel_key:
                        try:
                            from music_theory import split_key_center

                            live_t, _ = split_key_center(live_dk)
                            sel_t, _ = split_key_center(sel_key)
                            if live_t and sel_t and live_t == sel_t:
                                song_tok = live_dk
                        except ImportError:
                            if live_dk == sel_key:
                                song_tok = live_dk
            except ImportError:
                pass
            if song_tok:
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, song_tok, widget_safe=True, st_like=st_like)
                except ImportError:
                    session["_pending_display_key"] = song_tok
                    session["concert_key"] = song_tok
                try:
                    from music_workflow_song_practice import ensure_song_practice_blob_for_active_song

                    orig = ""
                    selected = session.get("selected_song")
                    if isinstance(selected, dict):
                        orig = str(selected.get("key") or "")
                    ensure_song_practice_blob_for_active_song(
                        session, practice_key=song_tok, original_key=orig
                    )
                except ImportError:
                    pass
    except Exception:
        try:
            import json
            import os
            import time
            import traceback

            _dump = os.path.join(str(os.environ.get("MUSIC_APP_DATA_DIR") or "").strip(), "_h4_return.jsonl")
            if _dump.strip("\\/"):
                with open(_dump, "a", encoding="utf-8") as _fh:
                    _fh.write(
                        json.dumps(
                            {
                                "ts": time.time(),
                                "phase": "restore_regular_pk_exc",
                                "error": traceback.format_exc()[-2000:],
                                "display_key": session.get("display_key"),
                                "pick": session.get("active_catalog_pick_key"),
                            },
                            default=str,
                        )
                        + "\n"
                    )
        except Exception:
            pass
    try:
        from music_workflow_activation import activate_workflow_simple

        activate_workflow_simple(
            session,
            "song_based_improvisation",
            activation_source="restore_regular_song_backing",
            return_route="backing",
        )
    except ImportError:
        pass
    try:
        from music_source_ownership import _release_creative_transport_authority

        _release_creative_transport_authority(session)
    except ImportError:
        _release_creative_backing_ownership(session)
        try:
            from creative_key_sync import CREATIVE_CONCERT_KEY_SOURCE

            session.pop(CREATIVE_CONCERT_KEY_SOURCE, None)
        except ImportError:
            session.pop("_creative_concert_key_source", None)
    st = st_like or SimpleNamespace(session_state=session)
    pick_key = resolve_catalog_pick_for_backing_restore(session, reason=reason)
    ctx = activate_catalog_song_for_backing(
        st,
        pick_key,
        reason=reason,
        invalidate_backing=invalidate_backing_cache,
    )
    if ctx is not None:
        try:
            from songs.key_state import BACKING_NEEDS_REGEN

            session[BACKING_NEEDS_REGEN] = True
        except ImportError:
            pass
        try:
            from studio_page_persistence import save_page_snapshot

            save_page_snapshot(session, "backing")
        except ImportError:
            pass
        try:
            from generated_jam_key_change import restore_canonical_jam_uuid_blob_if_mutated

            restore_canonical_jam_uuid_blob_if_mutated(session, preserved_jam_blob)
        except ImportError:
            pass
        if specialized_leave:
            session.pop("_backing_explicit_handoff_source", None)
            try:
                from generated_workflow_artifact import invalidate_jam_backing_render_snapshot

                invalidate_jam_backing_render_snapshot(session)
            except ImportError:
                session.pop("_backing_owner_artifact_snapshot", None)
        return ctx
    set_backing_source_preference(session, BACKING_PREF_CATALOG)
    ctx = build_regular_song_context(session)
    set_backing_context(session, ctx, trace_caller="backing_context:restore_regular_song_backing")
    apply_backing_context_to_session(session, ctx, st_like=st, widget_safe=True)
    try:
        from backing_owner_envelope import OWNER_CATALOG, stamp_envelope_from_backing_context

        stamp_envelope_from_backing_context(
            session,
            ctx,
            source_override=OWNER_CATALOG,
            return_destination=OWNER_CATALOG,
        )
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session, "backing")
    except ImportError:
        pass
    try:
        from generated_jam_key_change import restore_canonical_jam_uuid_blob_if_mutated

        restore_canonical_jam_uuid_blob_if_mutated(session, preserved_jam_blob)
    except ImportError:
        pass
    if specialized_leave:
        session.pop("_backing_explicit_handoff_source", None)
        try:
            from generated_workflow_artifact import invalidate_jam_backing_render_snapshot

            invalidate_jam_backing_render_snapshot(session)
        except ImportError:
            session.pop("_backing_owner_artifact_snapshot", None)
    return ctx


def restore_custom_song_backing(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    preserve_practice_key: bool = False,
) -> BackingContext:
    """Clear Creative/catalog override and restore active custom progression backing (the ACTIVE song, not the editor's)."""
    from songs.music_source import active_song_in_editor_slot

    with active_song_in_editor_slot(session):
        return _restore_custom_song_backing(session, st_like=st_like, preserve_practice_key=preserve_practice_key)


def _restore_custom_song_backing(
    session: dict[str, Any],
    *,
    st_like: Any | None = None,
    preserve_practice_key: bool = False,
) -> BackingContext:
    """Clear Creative/catalog override and restore active custom progression backing."""
    try:
        from mission_pk_reclaim_trace import note_mission_pk_reclaim

        note_mission_pk_reclaim(session, writer="restore_custom_song_backing")
    except ImportError:
        pass
    resolved_key = ""
    if preserve_practice_key:
        resolved_key = str(session.get("display_key") or session.get("concert_key") or "").strip()
        try:
            from songs.practice_key_state import resolve_practice_concert_key_for_pick, resolve_practice_source_pick

            pick = resolve_practice_source_pick(session)
            resolved_key = resolve_practice_concert_key_for_pick(
                session,
                pick,
                original_key=resolved_key,
            ).strip() or resolved_key
        except ImportError:
            pass
    clear_backing_context(session)
    if not preserve_practice_key:
        _release_creative_backing_ownership(session)
        try:
            from creative_key_sync import CREATIVE_CONCERT_KEY_SOURCE

            session.pop(CREATIVE_CONCERT_KEY_SOURCE, None)
        except ImportError:
            session.pop("_creative_concert_key_source", None)
    try:
        from songs.music_source import ensure_custom_progression_for_backing

        original = ensure_custom_progression_for_backing(session)
    except ImportError:
        original = ""
        try:
            from songs.music_source import cpl_session_is_active, set_custom_source

            if cpl_session_is_active(session):
                set_custom_source(session)
        except ImportError:
            pass
    if not preserve_practice_key and st_like is not None:
        try:
            from custom_progression_lab import cpl_active_from_session
            from songs.music_source import commit_custom_active_song

            active_for_commit = cpl_active_from_session(session)
            # A deliberate, already-stamped user Practice Key for this exact
            # custom pick (e.g. just set in the builder before Open in Backing
            # Studio) must survive this restore. Forcing reset_practice_to_original
            # here would skip commit_custom_active_song's own explicit-override
            # guard entirely and reseal the song's Original Key over it.
            reset_to_original = True
            try:
                from songs.music_source import custom_pick_key_for
                from songs.practice_key_state import catalog_pick_has_user_practice_key_override

                pick_for_commit = custom_pick_key_for(active_for_commit)
                if pick_for_commit.startswith("custom::") and catalog_pick_has_user_practice_key_override(
                    session, pick_for_commit
                ):
                    reset_to_original = False
            except ImportError:
                pass
            commit_custom_active_song(
                st_like,
                active_for_commit,
                invalidate_backing=lambda *_a, **_k: None,
                reset_practice_to_original=reset_to_original,
            )
        except Exception:
            pass
    ctx = build_custom_progression_context(session)
    try:
        from songs.practice_key_state import resolve_practice_concert_key_for_pick, resolve_practice_source_pick

        pick = resolve_practice_source_pick(session)
        concert = resolve_practice_concert_key_for_pick(
            session,
            pick,
            original_key=str(original or ctx.concert_key or ctx.key or ""),
        )
    except ImportError:
        concert = str(original or ctx.concert_key or ctx.display_key or ctx.key or resolved_key or "").strip()
    if not concert and resolved_key:
        concert = resolved_key
    if concert:
        _apply_practice_display_key(session, concert, st_like=st_like)
    set_backing_source_preference(session, BACKING_PREF_CUSTOM)
    set_backing_context(session, ctx, trace_caller="backing_context:restore_custom_song_backing")
    apply_backing_context_to_session(session, ctx, st_like=st_like, widget_safe=True)
    try:
        from backing_owner_envelope import OWNER_SBI_CUSTOM, RETURN_CUSTOM_PAGE, stamp_envelope_from_backing_context

        stamp_envelope_from_backing_context(
            session,
            ctx,
            source_override=OWNER_SBI_CUSTOM,
            return_destination=RETURN_CUSTOM_PAGE,
        )
    except ImportError:
        pass
    try:
        from music_source_ownership import _activate_songs_hub_backing_workflow

        _activate_songs_hub_backing_workflow(
            session,
            owner="regular_custom_backing",
            activation_source="restore_custom_song_backing",
        )
    except ImportError:
        pass
    try:
        from songs.key_state import BACKING_NEEDS_REGEN

        session[BACKING_NEEDS_REGEN] = True
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session, "backing")
    except ImportError:
        pass
    return ctx


def _sync_creative_backing_transport_handoff(
    session: dict[str, Any],
    ctx: BackingContext,
    *,
    st_like: Any | None = None,
) -> None:
    """Queue BPM/groove/meter from refreshed context without overwriting practice key."""
    from types import SimpleNamespace

    from songs.bpm_state import request_backing_bpm
    from songs.playback_defaults import request_backing_groove

    st_like = st_like or SimpleNamespace(session_state=session)
    backing_style = _backing_groove_style_from_ctx(ctx)
    sig = str(ctx.source_signature or "").strip()
    seeded = str(session.get(BACKING_CTX_TRANSPORT_APPLIED_SIG) or "").strip() == sig
    try:
        from backing_play_session import play_session_blocks_canonical_seed

        if play_session_blocks_canonical_seed(session):
            return
    except ImportError:
        pass
    if seeded:
        return
    request_backing_bpm(st_like, int(ctx.bpm))
    request_backing_groove(st_like, backing_style)
    if ctx.meter:
        session["_pending_backing_meter"] = str(ctx.meter)
    session[BACKING_CTX_TRANSPORT_APPLIED_SIG] = sig


def ensure_backing_context_from_creative_session(session: dict[str, Any]) -> BackingContext | None:
    """Create or refresh backing_context from the canonical Creative session when missing."""
    if catalog_or_custom_backing_is_authoritative(session):
        return get_backing_context(session)
    existing = get_backing_context(session)
    if existing is not None and existing.source in {"regular_song", "custom_progression"}:
        # Stale catalog/custom blob after reboot must yield to nested Creative SBI/Mission.
        if not creative_nested_backing_should_override_catalog(session):
            return existing
        clear_backing_context(session)
        existing = None
    if existing is not None and existing.source != "regular_song" and is_backing_context_valid(session, existing):
        # Last valid Mission/Jam session owns key/progression. Do not rebuild from
        # leftover live display_key (e.g. catalog C) on refresh or Upload return.
        return existing
    try:
        from creative_session_state import creative_session_is_active, get_creative_session

        handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
        persisted_src = str(getattr(existing, "source", "") or "").strip() if existing is not None else ""
        # Most recent explicit Backing owner outranks leftover Creative-session
        # tool_type / SBI radio residue (full-history Mission reboot).
        authority = handoff or persisted_src
        if authority == "mission":
            ctx = build_mission_context(session)
            set_backing_context(
                session,
                ctx,
                trace_caller="ensure_backing_context_from_creative_session:handoff_mission",
            )
            return ctx
        if authority == "song_improv":
            ctx = build_song_improv_context(session)
            set_backing_context(
                session,
                ctx,
                trace_caller="ensure_backing_context_from_creative_session:handoff_sbi",
            )
            return ctx
        if authority == "entry_jam":
            ctx = build_entry_jam_context(session)
            set_backing_context(
                session,
                ctx,
                trace_caller="ensure_backing_context_from_creative_session:handoff_jam",
            )
            return ctx
        if not creative_session_is_active(session):
            return existing
        sess = get_creative_session(session)
        if sess is None:
            return existing
        if sess.tool_type == "mission":
            ctx = build_mission_context(session)
        elif sess.tool_type == "song_based_improvisation":
            ctx = build_song_improv_context(session)
        elif sess.tool_type == "custom_progression":
            ctx = build_custom_progression_context(session)
        else:
            ctx = build_entry_jam_context(session)
        set_backing_context(session, ctx, trace_caller="ensure_backing_context_from_creative_session:build")
        return ctx
    except ImportError:
        return existing


def _ctx_blob_is_custom_sbi(raw: Any) -> bool:
    if isinstance(raw, BackingContext):
        src = str(raw.source or "")
        bound = str(raw.bound_pick_key or raw.active_song_id or "")
        owner = str(raw.sbi_source_owner or "")
        kind = str(raw.sbi_material_kind or "")
        rev = str(raw.custom_revision_id or "")
    elif isinstance(raw, dict):
        src = str(raw.get("source") or "")
        bound = str(raw.get("bound_pick_key") or raw.get("active_song_id") or "")
        owner = str(raw.get("sbi_source_owner") or "")
        kind = str(raw.get("sbi_material_kind") or "")
        rev = str(raw.get("custom_revision_id") or "")
    else:
        return False
    if src != "song_improv":
        return False
    return (
        owner == "Custom progression"
        or kind.lower() == "custom"
        or bool(rev.strip())
        or bound.lower().startswith("custom")
    )


def _restore_should_rebind_custom_sbi(session: dict[str, Any]) -> bool:
    """Custom SBI visit must restore even if follow-active rewrote the blob as Shape."""
    if session.get("_backing_released_specialized_context"):
        return False
    if session.get(NESTED_CUSTOM_SBI_BACKING_KEY):
        return True
    try:
        from creative_workspace_state_persistence import CREATIVE_WORKSPACE_STATE_KEY

        cw = session.get(CREATIVE_WORKSPACE_STATE_KEY)
        cw = cw if isinstance(cw, dict) else {}
    except ImportError:
        cw = {}
    preview = str(
        session.get("sbi_preview_source")
        or session.get("improv_song_source")
        or cw.get("sbi_preview_source")
        or cw.get("improv_song_source")
        or ""
    ).strip()
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    page = str(session.get("studio_page") or "").strip()
    if preview == "Custom progression" and (
        handoff == "song_improv" or page == "backing"
    ):
        return True
    return False


def _persisted_backing_is_custom_sbi(session: dict[str, Any]) -> bool:
    """True when the restored backing blob is nested SBI Custom (not Catalog Active)."""
    # Plain Backing navigation opens regular Backing for the global source; a
    # leftover Custom SBI preview is not an explicit handoff.
    try:
        from backing_source_navigation import plain_backing_navigation_in_flight

        if plain_backing_navigation_in_flight(session):
            return False
    except ImportError:
        pass
    handoff = str(session.get("_backing_explicit_handoff_source") or "").strip()
    raw = session.get(BACKING_CONTEXT_KEY) or session.get("backing_context")
    ctx_src = ""
    if isinstance(raw, BackingContext):
        ctx_src = str(raw.source or "")
    elif isinstance(raw, dict):
        ctx_src = str(raw.get("source") or "")
    # Current Mission/Jam owner is not a Custom SBI visit. Leftover nested-SBI
    # stamps from earlier history must not rebuild song_improv over them.
    if handoff in {"mission", "entry_jam"} or ctx_src in {"mission", "entry_jam"}:
        return False
    # Ordinary Custom page → Backing persisted explicitly; a leftover SBI
    # "Custom progression" preview must not reclassify it as SBI Custom.
    if ctx_src == "custom_progression":
        return False
    if _ctx_blob_is_custom_sbi(raw):
        return True
    return _restore_should_rebind_custom_sbi(session)


def _rebind_sbi_preview_to_custom_for_restore(session: dict[str, Any]) -> None:
    try:
        from source_session_state import (
            clear_sbi_follow_active_after_explicit_catalog,
            set_sbi_preview_source,
        )

        clear_sbi_follow_active_after_explicit_catalog(session)
        set_sbi_preview_source(session, "Custom progression")
    except ImportError:
        session.pop("_sbi_follow_active_after_explicit_catalog", None)
        session["sbi_preview_source"] = "Custom progression"
    session["improv_song_source"] = "Custom progression"


def _stamp_style_jam_live_concert_key(
    session: dict[str, Any],
    *,
    preserved: str = "",
) -> None:
    """After restore, live Style Jam F wins over leftover Generator Eb / catalog Cm."""
    ctx = get_backing_context(session)
    entry = str(session.get("improv_entry_mode") or "").strip()
    if ctx is not None:
        src = str(getattr(ctx, "source", "") or "").strip()
        entry = str(getattr(ctx, "entry_mode", "") or entry).strip()
        if src and src != "entry_jam":
            return
    if entry and "Style Jam" not in entry:
        # The Jam Session Generator owns its own key. Stamping the Style Jam's
        # here put the Style Jam's E over a Generator Cm on Backing and refresh.
        return
    page = str(session.get("studio_page") or "").strip().lower()
    if "Style Jam" not in entry and page == "backing":
        if ctx is None or str(getattr(ctx, "source", "") or "") != "entry_jam":
            return
    try:
        from backing_practice_key_control import (
            STYLE_JAM_REMOUNT_DEFAULTS,
            style_jam_authoritative_concert_key,
        )
        from songs.key_state import PENDING_DISPLAY_KEY

        want = str(preserved or "").strip()
        if not want or want in STYLE_JAM_REMOUNT_DEFAULTS:
            want = str(style_jam_authoritative_concert_key(session) or "").strip()
        if not want:
            return
        session["improv_style_key"] = want
        session["concert_key"] = want
        session["display_key"] = want
        try:
            from backing_practice_key_control import WIDGET_JAM_GENERATOR, WIDGET_STYLE_JAM

            session.pop(WIDGET_JAM_GENERATOR, None)
            session.pop(WIDGET_STYLE_JAM, None)
            session[WIDGET_STYLE_JAM] = want
        except ImportError:
            pass
        # Queue F onto the sidebar selectbox. Clearing pending left Streamlit
        # displaying leftover Generator Eb while session_state already said F.
        session[PENDING_DISPLAY_KEY] = want
        session["_pending_display_key"] = want
        if ctx is not None and str(getattr(ctx, "source", "") or "") == "entry_jam":
            ctx_tok = str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
            if ctx_tok != want:
                rebuilt = build_entry_jam_context(session)
                set_backing_context(
                    session,
                    rebuilt,
                    trace_caller="hydrate_backing_context_after_restore:style_jam_live_key",
                )
    except Exception:
        pass


def hydrate_backing_context_after_restore(session: dict[str, Any]) -> None:
    """Re-apply persisted Creative/custom/composition backing_context after cloud or disk restore."""
    preserved_style_jam_key = ""
    try:
        from backing_practice_key_control import style_jam_authoritative_concert_key

        ctx0 = get_backing_context(session)
        entry0 = str(
            getattr(ctx0, "entry_mode", "") if ctx0 is not None else session.get("improv_entry_mode") or ""
        ).strip()
        src0 = str(getattr(ctx0, "source", "") or "") if ctx0 is not None else ""
        if src0 == "entry_jam" and "Style Jam" in entry0:
            preserved_style_jam_key = str(style_jam_authoritative_concert_key(session) or "").strip()
    except Exception:
        preserved_style_jam_key = str(session.get("improv_style_key") or "").strip()
    if _persisted_backing_is_custom_sbi(session):
        # Follow-Active leftover from the catalog pick must not rebuild this
        # visit as Shape/Catalog before LAST_CUSTOM / sealed ctx can restore.
        _rebind_sbi_preview_to_custom_for_restore(session)
        session[NESTED_CUSTOM_SBI_BACKING_KEY] = True
        existing = get_backing_context(session)
        if existing is None or not _ctx_blob_is_custom_sbi(existing):
            if existing is not None:
                clear_backing_context(session)
            rebuilt = build_song_improv_context(session)
            set_backing_context(
                session,
                rebuilt,
                trace_caller="hydrate_backing_context_after_restore:rebuild_custom_sbi",
            )
    try:
        from creative_session_state import hydrate_creative_session_after_restore

        hydrate_creative_session_after_restore(session)
    except ImportError:
        pass
    try:
        from backing_source_navigation import restore_practice_backing_if_stale

        if restore_practice_backing_if_stale(session):
            session[PENDING_BACKING_CONTEXT_APPLY] = True
            return
    except ImportError:
        pass
    if _persisted_backing_is_custom_sbi(session):
        _rebind_sbi_preview_to_custom_for_restore(session)
        session[NESTED_CUSTOM_SBI_BACKING_KEY] = True
    ensure_backing_context_from_creative_session(session)
    ctx = get_backing_context(session)
    if ctx is not None and str(getattr(ctx, "source", "") or "") == "song_improv":
        owner = str(getattr(ctx, "sbi_source_owner", "") or "").strip()
        if owner == "Custom progression":
            try:
                from source_session_state import (
                    clear_sbi_follow_active_after_explicit_catalog,
                    set_sbi_preview_source,
                )

                clear_sbi_follow_active_after_explicit_catalog(session)
                set_sbi_preview_source(session, owner)
                session["improv_song_source"] = owner
            except ImportError:
                session["sbi_preview_source"] = owner
                session["improv_song_source"] = owner
            if not str(ctx.song_title or "").strip():
                try:
                    from songs.music_source import LAST_CUSTOM_STATE_KEY, ensure_custom_progression_for_backing

                    ensure_custom_progression_for_backing(
                        session, promote_to_global_active=False
                    )
                    snap = session.get(LAST_CUSTOM_STATE_KEY)
                    active = snap.get("active") if isinstance(snap, dict) else None
                    if not isinstance(active, dict):
                        active = session.get("cpl_active_progression")
                    name = str((active or {}).get("name") or "").strip()
                    if name:
                        ctx.song_title = name
                        if not str(ctx.progression_label or "").strip():
                            ctx.progression_label = name
                        set_backing_context(
                            session,
                            ctx,
                            trace_caller="hydrate_backing_context_after_restore:heal_custom_sbi_title",
                        )
                except Exception:
                    pass
    if ctx is not None and ctx.source == "regular_song":
        if creative_nested_backing_should_override_catalog(session):
            clear_backing_context(session)
            ensure_backing_context_from_creative_session(session)
            ctx = get_backing_context(session)
        else:
            try:
                from backing_source_navigation import _backing_owner_stale_for_active_source

                if _backing_owner_stale_for_active_source(session):
                    from backing_source_navigation import restore_practice_backing_if_stale

                    restore_practice_backing_if_stale(session)
                    session[PENDING_BACKING_CONTEXT_APPLY] = True
            except ImportError:
                pass
            return
    if ctx is None:
        _stamp_style_jam_live_concert_key(session, preserved=preserved_style_jam_key)
        return
    if not is_backing_context_valid(session, ctx):
        # Do not leave nested Creative Backing empty after a false-invalid clear —
        # rebuild specialized ownership when Creative still owns the visit.
        if creative_nested_backing_should_override_catalog(session):
            clear_backing_context(session)
            ensure_backing_context_from_creative_session(session)
            ctx = get_backing_context(session)
            if ctx is None or not is_backing_context_valid(session, ctx):
                _stamp_style_jam_live_concert_key(session, preserved=preserved_style_jam_key)
                return
        else:
            clear_backing_context(session)
            _stamp_style_jam_live_concert_key(session, preserved=preserved_style_jam_key)
            return
    if ctx.source == "entry_jam":
        try:
            # The jam on Backing gets back its own record, pointer and sealed snapshot (full sections,
            # identity, settings) before anything else restores Creative from older copies.
            from generated_workflow_artifact import restore_generated_jam_from_backing_context

            restore_generated_jam_from_backing_context(session)
        except ImportError:
            pass
    try:
        from backing_source_navigation import restore_session_widgets_from_backing_context

        restore_session_widgets_from_backing_context(session, ctx)
    except ImportError:
        pass
    concert = str(
        ctx.concert_key or ctx.display_key or ctx.key or session.get("display_key") or ""
    ).strip()
    if concert and ctx.source != "entry_jam":
        # Mission / SBI sealed keys must not overwrite a live Practice Key after restore.
        if ctx.source in {"mission", "song_improv"}:
            live = str(session.get("display_key") or session.get("concert_key") or "").strip()
            if live:
                session["concert_key"] = live
            else:
                session["concert_key"] = concert
                try:
                    from session_widget_safe import safe_assign_display_key

                    safe_assign_display_key(session, concert, widget_safe=False)
                except ImportError:
                    session["display_key"] = concert
                    session["_pending_display_key"] = concert
        else:
            session["concert_key"] = concert
            try:
                from session_widget_safe import safe_assign_display_key

                safe_assign_display_key(session, concert, widget_safe=False)
            except ImportError:
                session["display_key"] = concert
                session["_pending_display_key"] = concert
    sync_improv_widgets_from_live_concert_key(session)
    _stamp_style_jam_live_concert_key(session, preserved=preserved_style_jam_key)
    session[PENDING_BACKING_CONTEXT_APPLY] = True
    if ctx.source == "mission":
        try:
            from mission_return_destination import (
                rehydrate_mission_return_destination_from_backing_context,
            )

            rehydrate_mission_return_destination_from_backing_context(session)
        except ImportError:
            pass
    try:
        from h3_live_key_trace import dump_blocker_snapshot

        dump_blocker_snapshot(
            session,
            phase="hydrate_backing_context_after_restore",
            writer="hydrate_backing_context_after_restore",
        )
    except Exception:
        pass


def reconcile_backing_context_on_backing_page(session: dict[str, Any], *, st_like: Any | None = None) -> None:
    """Re-sync valid Creative/custom context after backing page song-default logic."""
    # A Karaoke set owns Backing for its Catalog entry while Custom/Composition is
    # Now Editing. Reconciling against the global source here rebuilt the Custom
    # context, and the Catalog heal projected the entry's key into the sidebar.
    try:
        from backing_source_navigation import bind_karaoke_performance_backing

        if bind_karaoke_performance_backing(session) is not None:
            return
    except ImportError:
        pass
    # After explicit Use catalog, do not let ownership reconcile reclaim Custom.
    if int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0:
        try:
            from songs.music_source import USER_CATALOG_SOURCE_CHOICE_KEY

            session[USER_CATALOG_SOURCE_CHOICE_KEY] = True
        except ImportError:
            pass
        try:
            set_backing_source_preference(session, BACKING_PREF_CATALOG)
            restore_regular_song_backing(session, st_like=st_like)
        except Exception:
            pass
        return
    try:
        from creative_return_trace import emit_creative_return_trace

        emit_creative_return_trace(session, "RECONCILE_BACKING_PAGE_START")
    except ImportError:
        pass
    try:
        # A generated jam on Backing whose record / pointer / sealed snapshot did not survive a reload gets
        # them back from its persisted context (fills only what is missing; idempotent).
        from generated_workflow_artifact import restore_generated_jam_from_backing_context

        restore_generated_jam_from_backing_context(session)
    except ImportError:
        pass
    try:
        from backing_source_navigation import restore_practice_backing_if_stale

        restore_practice_backing_if_stale(session, st_like=st_like)
    except ImportError:
        pass
    try:
        from music_source_ownership import intentional_creative_backing_active, reconcile_source_ownership

        if not intentional_creative_backing_active(session):
            try:
                from mission_pk_reclaim_trace import note_mission_pk_reclaim

                note_mission_pk_reclaim(
                    session,
                    writer="reconcile_backing_page:not_intentional",
                )
            except ImportError:
                pass
            reconcile_source_ownership(session, st_like=st_like)
    except ImportError:
        pass
    ctx = get_backing_context(session)
    pref = get_backing_source_preference(session)

    def _sync_sidebar_to_ctx(context: BackingContext | None) -> None:
        if context is None:
            return
        concert = str(
            context.concert_key or context.display_key or context.key or ""
        ).strip()
        if not concert:
            return
        try:
            from session_widget_safe import safe_assign_display_key

            safe_assign_display_key(session, concert, widget_safe=True, st_like=st_like)
        except ImportError:
            session["concert_key"] = concert
            session["_pending_display_key"] = concert

    try:
        from backing_context import ctx_is_stale_creative_for_practice, open_live_practice_backing

        if ctx_is_stale_creative_for_practice(session, ctx):
            try:
                from mission_pk_reclaim_trace import note_mission_pk_reclaim

                note_mission_pk_reclaim(
                    session,
                    writer="reconcile_backing_page:stale_creative",
                    extra={"stale_src": str(getattr(ctx, "source", "") or "")},
                )
            except ImportError:
                pass
            open_live_practice_backing(session, st_like=st_like)
            ctx = get_backing_context(session)
            pref = get_backing_source_preference(session)
    except ImportError:
        pass

    if ctx is not None and ctx.source == "regular_song":
        try:
            from backing_source_navigation import restore_practice_backing_if_stale

            if restore_practice_backing_if_stale(session, st_like=st_like):
                ctx = get_backing_context(session)
        except ImportError:
            pass
        try:
            from music_source_ownership import catalog_identity_aligns, rebuild_catalog_backing_from_canonical_pick
            from songs.practice_key_state import get_practice_concert_key

            pick = str(session.get("active_catalog_pick_key") or "").strip()
            sticky = str(get_practice_concert_key(session, pick) or "").strip() if pick else ""
            live_dk = str(session.get("display_key") or session.get("concert_key") or "").strip()
            want = sticky or live_dk
            ctx_key = str(getattr(ctx, "concert_key", "") or getattr(ctx, "display_key", "") or "").strip()
            need_pk_heal = bool(want and ctx_key and want != ctx_key)
            if (not catalog_identity_aligns(session)) or need_pk_heal:
                # Identity / sticky-PK heal — never reset BPM mid-session
                # (BPM/style/meter are temporary play overrides; PK is song-owned sticky).
                rebuild_catalog_backing_from_canonical_pick(
                    session,
                    st_like=st_like,
                    reset_to_original=False,
                    force_bpm_reset=False,
                )
                ctx = get_backing_context(session)
        except ImportError:
            pass
        _sync_sidebar_to_ctx(ctx)
        flush_pending_backing_handoff_keys(
            session,
            sync_id=str(session.get("_backing_trace_sync_id") or ""),
        )
        return
    if ctx is not None and ctx.source == "custom_progression":
        set_backing_source_preference(session, BACKING_PREF_CUSTOM)
        refreshed = refresh_backing_context_from_session(session)
        if refreshed is not None:
            set_backing_context(session, refreshed, trace_caller="reconcile_backing_page:custom_progression_refresh")
            ctx = refreshed
        try:
            from backing_owner_envelope import (
                OWNER_SBI_CUSTOM,
                RETURN_CUSTOM_PAGE,
                ensure_envelope_matches_backing_context,
                get_backing_owner_envelope,
                live_backing_owner,
                update_envelope_musical_state,
            )

            ensure_envelope_matches_backing_context(
                session,
                ctx,
                source_override=OWNER_SBI_CUSTOM,
                return_destination=RETURN_CUSTOM_PAGE,
            )
            # Journey B — keep envelope practice aligned with visit/sticky after
            # Custom ctx refresh (display_key may be absent from disk hydrations).
            if live_backing_owner(session) == OWNER_SBI_CUSTOM:
                env = get_backing_owner_envelope(session)
                visit = str(
                    session.get("_sbi_custom_visit_pk")
                    or session.get("_sbi_custom_last_visit_pk")
                    or ""
                ).strip()
                live = str(session.get("display_key") or session.get("concert_key") or "").strip()
                commit = str(session.get("_pk_user_commit_token") or "").strip()
                sticky = ""
                if env is not None and env.identity:
                    try:
                        from songs.practice_key_state import get_practice_concert_key

                        sticky = str(get_practice_concert_key(session, env.identity) or "").strip()
                    except ImportError:
                        sticky = ""
                # Same priority as stamp_envelope_from_backing_context same-owner:
                # committed visit/sticky outrank lagging live display after ctx rebuild.
                want = commit or visit or sticky or live
                if want and env is not None and str(env.practice_key or "").strip() != want:
                    update_envelope_musical_state(
                        session,
                        practice_key=want,
                        sounding_key=want,
                    )
        except ImportError:
            pass
        _sync_sidebar_to_ctx(get_backing_context(session))
        flush_pending_backing_handoff_keys(
            session,
            sync_id=str(session.get("_backing_trace_sync_id") or ""),
        )
        return
    if ctx is not None and ctx.source == "composition_song":
        # R1 D: after explicit Use Catalog, do not refresh/seal Composition ctx
        # merely because a prior composition_song ctx is still sitting in session.
        _catalog_leave = False
        try:
            from songs.music_source import USER_CATALOG_SOURCE_CHOICE_KEY

            _pick = str(session.get("active_catalog_pick_key") or "").strip()
            _force = int(session.get("_force_catalog_backing_after_use_catalog") or 0) > 0
            _catalog_leave = bool(
                _force
                or (
                    session.get(USER_CATALOG_SOURCE_CHOICE_KEY)
                    and _pick
                    and not _pick.startswith(("composition::", "custom::"))
                )
            )
        except ImportError:
            _catalog_leave = False
        if _catalog_leave:
            try:
                set_backing_source_preference(session, BACKING_PREF_CATALOG)
                restore_regular_song_backing(session, st_like=st_like)
            except Exception:
                pass
            _sync_sidebar_to_ctx(get_backing_context(session))
            flush_pending_backing_handoff_keys(
                session,
                sync_id=str(session.get("_backing_trace_sync_id") or ""),
            )
            return
        refreshed = refresh_backing_context_from_session(session)
        if refreshed is not None:
            set_backing_context(session, refreshed, trace_caller="reconcile_backing_page:composition_song_refresh")
            ctx = refreshed
        try:
            from backing_owner_envelope import (
                OWNER_COMPOSITION,
                ensure_envelope_matches_backing_context,
            )

            ensure_envelope_matches_backing_context(
                session,
                ctx,
                source_override=OWNER_COMPOSITION,
                return_destination=OWNER_COMPOSITION,
            )
        except ImportError:
            pass
        _sync_sidebar_to_ctx(get_backing_context(session))
        flush_pending_backing_handoff_keys(
            session,
            sync_id=str(session.get("_backing_trace_sync_id") or ""),
        )
        return
    if pref in {BACKING_PREF_CATALOG, BACKING_PREF_CUSTOM}:
        if ctx is not None and ctx.source == "regular_song":
            _sync_sidebar_to_ctx(ctx)
        flush_pending_backing_handoff_keys(
            session,
            sync_id=str(session.get("_backing_trace_sync_id") or ""),
        )
        return
    if ctx is None:
        ctx = ensure_backing_context_from_creative_session(session)
    if ctx is not None and ctx.source != "regular_song" and is_backing_context_valid(session, ctx):
        sync_improv_widgets_from_live_concert_key(session)
        pending_apply = bool(session.get(PENDING_BACKING_CONTEXT_APPLY))
        refreshed = refresh_backing_context_from_session(session)
        if refreshed is not None:
            set_backing_context(session, refreshed, trace_caller="reconcile_backing_page:creative_refresh")
            ctx = refreshed
            # Mission: same-owner envelope must track user PK (E) after ctx rebuild,
            # not lag on Original-echo D from a stale rebuild candidate.
            if str(getattr(ctx, "source", "") or "") == "mission":
                try:
                    from backing_owner_envelope import (
                        OWNER_MISSION,
                        ensure_envelope_matches_backing_context,
                    )
                    from mission_owner_contract import (
                        HANDOFF_PRACTICE_KEY,
                        HANDOFF_SOUNDING_KEY,
                        HANDOFF_WRITTEN_KEY,
                    )
                    from creative_key_sync import sync_backing_envelope_practice_key

                    ensure_envelope_matches_backing_context(
                        session,
                        ctx,
                        source_override=OWNER_MISSION,
                        return_destination=OWNER_MISSION,
                    )
                    sealed = str(session.get(HANDOFF_PRACTICE_KEY) or "").strip()
                    commit = str(session.get("_pk_user_commit_token") or "").strip()
                    want = commit or sealed or str(getattr(ctx, "concert_key", "") or "").strip()
                    if want:
                        sync_backing_envelope_practice_key(session, want)
                        if sealed and sealed != want:
                            session[HANDOFF_PRACTICE_KEY] = want
                            session[HANDOFF_SOUNDING_KEY] = want
                            try:
                                from mission_owner_contract import resolve_mission_written_key

                                session[HANDOFF_WRITTEN_KEY] = (
                                    resolve_mission_written_key(session, want) or want
                                )
                            except ImportError:
                                session[HANDOFF_WRITTEN_KEY] = want
                except ImportError:
                    pass
        if pending_apply:
            seeded = (
                str(session.get(BACKING_CTX_TRANSPORT_APPLIED_SIG) or "").strip()
                == str(ctx.source_signature or "").strip()
            )
            apply_backing_context_to_session(
                session,
                ctx,
                st_like=st_like,
                widget_safe=True,
                apply_transport_bpm=not seeded,
            )
            session.pop(PENDING_BACKING_CONTEXT_APPLY, None)
        else:
            _sync_creative_backing_transport_handoff(session, ctx, st_like=st_like)
        flush_pending_backing_handoff_keys(
            session,
            sync_id=backing_page_sync_id(session, song_sync_id=str(ctx.active_song_id or "")),
        )
        return
    flush_pending_backing_handoff_keys(
        session,
        sync_id=str(session.get("_backing_trace_sync_id") or ""),
    )


__all__ = [
    "BACKING_CONTEXT_KEY",
    "BackingContext",
    "BackingSource",
    "build_custom_progression_context",
    "build_composition_song_context",
    "build_entry_jam_context",
    "build_mission_context",
    "build_song_improv_context",
    "build_regular_song_context",
    "clear_backing_context",
    "compute_source_signature",
    "context_is_stale",
    "get_backing_context",
    "invalidate_if_mission_changed",
    "invalidate_if_progression_changed",
    "invalidate_if_song_changed",
    "reset_backing_on_active_song_change",
    "is_backing_context_valid",
    "refresh_backing_context_timestamps",
    "apply_backing_context_to_session",
    "active_creative_backing_context",
    "owned_backing_chart_identity",
    "creative_backing_card_context",
    "sections_dict_from_backing_context",
    "sections_dict_for_chart_display",
    "humanize_level_for_groove_intensity",
    "flush_pending_backing_context_handoff",
    "flush_pending_backing_handoff_keys",
    "_backing_groove_style_from_ctx",
    "format_backing_context_banner",
    "backing_page_sync_id",
    "backing_page_transport_defaults",
    "backing_source_default_meter",
    "sync_creative_handoff_keys",
    "sync_live_keys_from_backing_context",
    "creative_specialized_backing_handoff_ready",
    "open_backing_from_creative",
    "ensure_backing_context_from_creative_session",
    "PENDING_BACKING_CONTEXT_APPLY",
    "refresh_backing_context_from_session",
    "reconcile_backing_context_on_backing_page",
    "hydrate_backing_context_after_restore",
    "restore_regular_song_backing",
    "BACKING_PREF_CATALOG",
    "BACKING_PREF_CREATIVE",
    "BACKING_PREF_CUSTOM",
    "BACKING_SOURCE_PREFERENCE_KEY",
    "clear_backing_source_preference",
    "catalog_or_custom_backing_is_authoritative",
    "ctx_is_stale_creative_for_practice",
    "open_live_practice_backing",
    "get_backing_source_preference",
    "set_backing_source_preference",
    "restore_custom_song_backing",
    "sync_improv_widgets_from_live_concert_key",
    "_live_backing_concert_keys",
]
