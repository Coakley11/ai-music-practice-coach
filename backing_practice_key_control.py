"""Backing Practice Key control — one widget identity per Backing owner.

The Streamlit selectbox key is the view of that owner's canonical concert
Practice Key. A leftover global ``display_key`` value from another owner must
not remount over the current owner.
"""

from __future__ import annotations

from typing import Any

# Stable Streamlit keys — never a per-rerun nonce.
WIDGET_CATALOG = "display_key_catalog_backing"
WIDGET_CUSTOM = "display_key_custom_backing"
WIDGET_SBI_ACTIVE = "display_key_sbi_active_backing"
WIDGET_SBI_CUSTOM = "display_key_sbi_custom"
WIDGET_STYLE_JAM = "display_key_style_jam_backing"
WIDGET_JAM_GENERATOR = "display_key_jam_generator_backing"
WIDGET_MISSION = "display_key_mission_backing"
WIDGET_COMPOSITION = "display_key_composition_backing"

OWNER_CATALOG = "catalog"
OWNER_CUSTOM = "custom"
OWNER_SBI_ACTIVE = "sbi_active"
OWNER_SBI_CUSTOM = "sbi_custom"
OWNER_STYLE_JAM = "style_jam"
OWNER_JAM_GENERATOR = "jam_generator"
OWNER_MISSION = "mission"
OWNER_COMPOSITION = "composition"

BACKING_PK_CONTROL_OWNER_KEY = "_backing_pk_control_owner"
STYLE_JAM_STICKY_SOURCE = "creative::entry_style_jam"
# Style Jam widgets remount to these Streamlit defaults. They are not user intent
# when a live F / sticky F / creative-session F is already sealed for this visit.
STYLE_JAM_REMOUNT_DEFAULTS = frozenset({"", "G", "Eb", "G major", "Eb major"})
# Jam Session Generator selectboxes remount to C. That is not user intent when
# pending/commit/sticky already sealed Db (or any non-C jam key) for this visit.
JAM_GENERATOR_REMOUNT_DEFAULTS = frozenset({"", "C", "C major"})


def _ctx_concert_if_owner(session: dict[str, Any], owner: str) -> str:
    try:
        from backing_context import get_backing_context

        ctx = get_backing_context(session)
    except Exception:
        return ""
    if ctx is None:
        return ""
    src = str(getattr(ctx, "source", "") or "").strip()
    entry = str(getattr(ctx, "entry_mode", "") or session.get("improv_entry_mode") or "").strip()
    if owner == OWNER_CATALOG and src == "regular_song":
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    if owner == OWNER_CUSTOM and src == "custom_progression":
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    if owner == OWNER_MISSION and src == "mission":
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    if owner == OWNER_COMPOSITION and src == "composition_song":
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "display_key", "") or "").strip()
    if owner == OWNER_STYLE_JAM and src == "entry_jam" and "Style Jam" in entry:
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    if owner == OWNER_JAM_GENERATOR and src == "entry_jam" and "Style Jam" not in entry:
        return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    if owner in {OWNER_SBI_ACTIVE, OWNER_SBI_CUSTOM} and src == "song_improv":
        try:
            from source_session_state import get_sbi_preview_source

            preview = get_sbi_preview_source(session)
        except ImportError:
            preview = str(session.get("sbi_preview_source") or "").strip()
        if owner == OWNER_SBI_CUSTOM and preview == "Custom progression":
            return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
        if owner == OWNER_SBI_ACTIVE and preview != "Custom progression":
            return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()
    return ""

WIDGET_BY_OWNER: dict[str, str] = {
    OWNER_CATALOG: WIDGET_CATALOG,
    OWNER_CUSTOM: WIDGET_CUSTOM,
    OWNER_SBI_ACTIVE: WIDGET_SBI_ACTIVE,
    OWNER_SBI_CUSTOM: WIDGET_SBI_CUSTOM,
    OWNER_STYLE_JAM: WIDGET_STYLE_JAM,
    OWNER_JAM_GENERATOR: WIDGET_JAM_GENERATOR,
    OWNER_MISSION: WIDGET_MISSION,
    OWNER_COMPOSITION: WIDGET_COMPOSITION,
}

PERSISTED_WIDGET_KEYS: tuple[str, ...] = tuple(WIDGET_BY_OWNER.values())


def resolve_backing_pk_control_owner(session: dict[str, Any]) -> str:
    """Current Backing Practice Key owner (widget identity)."""
    # A Karaoke performance binds Backing to Now Singing, but this control is
    # the sidebar Practice Key, which belongs to Now Editing. Resolving it from
    # the entry's context wrote River Comp's D over Shallow's G.
    try:
        from backing_source_navigation import karaoke_performance_owns_backing

        if karaoke_performance_owns_backing(session):
            from music_source_ownership import _raw_practice_owner
            from songs.music_source import composition_song_is_active

            if _raw_practice_owner(session) == "custom":
                return OWNER_CUSTOM
            if composition_song_is_active(session):
                return OWNER_COMPOSITION
            return OWNER_CATALOG
    except ImportError:
        pass
    # Slice 4 — sealed envelope outranks every post-launch guess.
    try:
        from backing_owner_envelope import (
            OWNER_CATALOG as ENV_CATALOG,
            OWNER_COMPOSITION as ENV_COMPOSITION,
            OWNER_ENTRY_JAM as ENV_ENTRY_JAM,
            OWNER_MISSION as ENV_MISSION,
            OWNER_SBI_CUSTOM as ENV_SBI_CUSTOM,
            get_backing_owner_envelope,
            live_backing_owner,
        )

        env_owner = live_backing_owner(session)
        if env_owner == ENV_MISSION:
            return OWNER_MISSION
        if env_owner == ENV_COMPOSITION:
            return OWNER_COMPOSITION
        if env_owner == ENV_SBI_CUSTOM:
            return OWNER_SBI_CUSTOM
        if env_owner == ENV_CATALOG:
            return OWNER_CATALOG
        if env_owner == ENV_ENTRY_JAM:
            env = get_backing_owner_envelope(session)
            entry = str(getattr(env, "entry_mode", "") or session.get("improv_entry_mode") or "").strip()
            if "Style Jam" in entry:
                return OWNER_STYLE_JAM
            return OWNER_JAM_GENERATOR
    except ImportError:
        pass
    page = str(session.get("studio_page") or "").strip().lower()
    src = ""
    try:
        from creative_key_sync import live_backing_source

        src = str(live_backing_source(session) or "").strip()
    except ImportError:
        src = ""
    if page == "backing":
        if src == "mission":
            return OWNER_MISSION
        if src == "custom_progression":
            return OWNER_CUSTOM
        if src == "entry_jam":
            entry = str(session.get("improv_entry_mode") or "").strip()
            try:
                from backing_context import get_backing_context

                ctx = get_backing_context(session)
                if ctx is not None:
                    entry = str(getattr(ctx, "entry_mode", "") or entry).strip()
            except Exception:
                pass
            if "Style Jam" in entry:
                return OWNER_STYLE_JAM
            return OWNER_JAM_GENERATOR
        if src == "song_improv":
            try:
                from source_session_state import get_sbi_preview_source

                if get_sbi_preview_source(session) == "Custom progression":
                    return OWNER_SBI_CUSTOM
            except ImportError:
                pass
            return OWNER_SBI_ACTIVE
        if src == "composition_song":
            return OWNER_COMPOSITION
        try:
            from songs.music_source import composition_song_is_active

            if composition_song_is_active(session):
                return OWNER_COMPOSITION
        except ImportError:
            pass
        if src in {"", "regular_song"} and (
            session.get("_nested_custom_sbi_backing")
            or session.get("_sbi_custom_sidebar_overlay")
        ):
            return OWNER_SBI_CUSTOM
        return OWNER_CATALOG
    if page == "custom":
        return OWNER_CUSTOM
    return OWNER_CATALOG


def backing_practice_key_widget_id(session: dict[str, Any]) -> str:
    return WIDGET_BY_OWNER[resolve_backing_pk_control_owner(session)]


def _token_is_style_jam_remount(token: str) -> bool:
    return str(token or "").strip() in STYLE_JAM_REMOUNT_DEFAULTS


def _catalog_concert_key_token(session: dict[str, Any]) -> str:
    """Catalog song Practice Key — not a Style Jam authority."""
    try:
        from songs.practice_key_state import get_practice_concert_key, resolve_practice_source_pick

        pick = str(resolve_practice_source_pick(session) or "").strip()
        if pick and not pick.startswith("creative::") and not pick.startswith("custom::"):
            tok = str(get_practice_concert_key(session, pick) or "").strip()
            if tok:
                return tok
    except ImportError:
        pass
    cs = session.get("catalog_session")
    if isinstance(cs, dict):
        tok = str(cs.get("display_key") or "").strip()
        if tok:
            return tok
    return ""


def style_jam_authoritative_concert_key(session: dict[str, Any]) -> str:
    """Live Style Jam concert key. Leftover Generator Eb / generate-default G lose.

    Live walker split: banner/card F, ``improv_style_key`` F, sticky F, while
    ``backing_context`` / artifact snapshot stay G and ``improv_jam_key`` is Eb.
    Do not heal later from G — this token is the first authority.
    """
    live = str(session.get("improv_style_key") or "").strip()
    widget = str(session.get(WIDGET_STYLE_JAM) or "").strip()
    sticky = ""
    pks = session.get("practice_key_by_source")
    if isinstance(pks, dict):
        sticky = str(pks.get(STYLE_JAM_STICKY_SOURCE) or "").strip()
    creative = ""
    cs = session.get("creative_session")
    if isinstance(cs, dict):
        creative = str(cs.get("concert_key") or cs.get("display_key") or "").strip()
    ctx_tok = _ctx_concert_if_owner(session, OWNER_STYLE_JAM)
    pending = str(session.get("_pending_display_key") or "").strip()
    catalog = _catalog_concert_key_token(session)

    def _usable(tok: str) -> bool:
        if not tok:
            return False
        # The Style Jam's own saved key is its intent even when it matches a
        # remount default (G / Eb) or the catalog song's key, as the Generator
        # already treats its sealed keys: otherwise a chosen Style Jam G (with a
        # catalog song in G) lost to a leftover E.
        sealed = bool(sticky) and tok == sticky
        if _token_is_style_jam_remount(tok) and not sealed:
            return False
        # Songs seed Cm must not steal Style Jam F through the jam sticky map.
        if catalog and tok == catalog and not sealed:
            others = {live, widget, sticky, creative, pending, ctx_tok}
            if any(
                other and other != catalog and not _token_is_style_jam_remount(other)
                for other in others
            ):
                return False
        return True

    for tok in (live, pending, widget, sticky, creative, ctx_tok):
        if _usable(tok):
            return tok
    return live or pending or widget or sticky or creative or ctx_tok


def jam_owner_record_key(session: dict[str, Any], owner: str) -> str:
    """The key a jam's own workflow record holds ('' when it has no record or no key)."""
    try:
        from jam_control_ownership import owner_record
        from music_theory import key_center_token

        rec = owner_record(session, owner)
        keys = getattr(rec, "keys", None) if rec is not None else None
        tonic = str(getattr(keys, "practice_tonic", "") or "").strip() if keys is not None else ""
        if tonic:
            return key_center_token(tonic, str(getattr(keys, "practice_mode", "") or "major"))
    except Exception:
        pass
    return ""


def jam_generator_authoritative_concert_key(session: dict[str, Any]) -> str:
    """Live Jam Generator concert key. Mounted C / sealed ctx / Perfect G lose.

    FIRST incorrect field after a C→Db sidebar edit: ``improv_jam_key`` stays C
    while ``display_key`` / pending are Db. Guitar, card, and playback must
    follow this token — never leftover Catalog G or a remounted C widget.
    After refresh, prefer jam sticky / creative_session over Perfect catalog G.
    """
    pending = str(session.get("_pending_improv_jam_key") or "").strip()
    commit = str(session.get("_pk_user_commit_token") or "").strip()
    live = str(session.get("improv_jam_key") or "").strip()
    widget = str(session.get(WIDGET_JAM_GENERATOR) or "").strip()
    display = str(
        session.get("_pending_display_key") or session.get("display_key") or ""
    ).strip()
    ctx_tok = _ctx_concert_if_owner(session, OWNER_JAM_GENERATOR)
    catalog = _catalog_concert_key_token(session)
    generated = ""
    generated_owner = ""
    try:
        from generated_jam_key_context import GENERATED_JAM_KEY_CONTEXT_KEY

        raw = session.get(GENERATED_JAM_KEY_CONTEXT_KEY)
        if isinstance(raw, dict):
            generated = str(raw.get("practice_key_token") or "").strip()
            generated_owner = str(raw.get("key_owner") or "").strip()
        else:
            generated_owner = ""
    except Exception:
        generated = ""
        generated_owner = ""
    if generated_owner == "style_jam":
        generated = ""
    sticky = ""
    creative = ""
    try:
        from songs.practice_key_state import CREATIVE_JAM_SESSION_PICK, get_practice_concert_key

        sticky = str(get_practice_concert_key(session, CREATIVE_JAM_SESSION_PICK) or "").strip()
    except Exception:
        sticky = ""
    try:
        from creative_session_state import get_creative_session

        sess = get_creative_session(session)
        if sess is not None and sess.tool_type == "jam_session_generator":
            creative = str(sess.concert_key or sess.display_key or "").strip()
    except Exception:
        creative = ""
    jam_blob = session.get("improv_jam_session")
    jam_key = ""
    if isinstance(jam_blob, dict):
        jam_key = str(jam_blob.get("key") or "").strip()

    remount = set(JAM_GENERATOR_REMOUNT_DEFAULTS)
    style_leftover = set(STYLE_JAM_REMOUNT_DEFAULTS) - remount
    owner_sealed = {tok for tok in (pending, commit, sticky, creative) if tok}

    def _is_style_leftover(tok: str) -> bool:
        """Style Jam remount Eb/G is not Jam Generator canonical.

        Sticky/creative/pending/commit may seal the same pitch later as a real edit.
        """
        if tok not in style_leftover:
            return False
        return tok not in owner_sealed

    def _usable(tok: str) -> bool:
        if not tok:
            return False
        if _is_style_leftover(tok):
            return False
        if catalog and tok == catalog:
            jam_explicit = {t for t in (pending, commit, sticky, creative, jam_key) if t}
            if tok not in jam_explicit:
                return False
        return True

    # The Generator's own record holds its key (the musician's choice, or the song's key it started in).
    # Only an unapplied edit of its own control is newer. Guessing from the live widget and leftover
    # tokens instead let the control, the sidebar and Backing each show a different key.
    record = jam_owner_record_key(session, "jam_session_generator")
    if record and not pending:
        return record

    # Owner-sealed Jam Generator state first. Do not let leftover Style Jam
    # generated/blob Eb sort ahead of sticky/creative Db.
    jam_owned = (pending, sticky, creative, jam_key, generated)
    live_owned = (live, widget)

    for tok in jam_owned:
        if _usable(tok) and tok not in remount:
            return tok
    for tok in jam_owned:
        if tok in {"C", "C major"} and _usable(tok):
            return tok
    for tok in live_owned:
        if _usable(tok) and tok not in remount:
            others = {t for t in jam_owned if t}
            if others and tok not in others:
                continue
            return tok
    for tok in live_owned:
        if tok in {"C", "C major"} and _usable(tok):
            return tok
    jam_owns = False
    try:
        from creative_key_sync import jam_owns_left_panel_key

        jam_owns = bool(jam_owns_left_panel_key(session))
    except Exception:
        jam_owns = False
    if jam_owns:
        return "C"
    if _usable(commit) and commit not in remount:
        jam_evidence = {t for t in jam_owned + live_owned if t}
        if commit in jam_evidence:
            return commit
    for tok in (display, ctx_tok, commit):
        if _usable(tok) and tok not in remount:
            return tok
    for tok in jam_owned + live_owned + (ctx_tok, display, pending, commit, generated):
        if tok and _usable(tok):
            return tok
    return ""


def canonical_concert_key_for_owner(session: dict[str, Any], owner: str = "") -> str:
    """Authoritative concert Practice Key for one Backing owner."""
    kind = str(owner or resolve_backing_pk_control_owner(session) or "").strip()
    if kind == OWNER_MISSION:
        tok = str(session.get("improv_mission_concert_key") or "").strip()
        if tok:
            return tok
    if kind == OWNER_STYLE_JAM:
        tok = style_jam_authoritative_concert_key(session)
        if tok:
            return tok
    if kind == OWNER_JAM_GENERATOR:
        tok = jam_generator_authoritative_concert_key(session)
        if tok:
            return tok
    if kind == OWNER_CUSTOM:
        try:
            from source_session_state import resolve_sbi_custom_practice_key

            tok = str(resolve_sbi_custom_practice_key(session) or "").strip()
            if tok:
                return tok
        except ImportError:
            pass
        ctx_tok = _ctx_concert_if_owner(session, kind)
        if ctx_tok:
            return ctx_tok
        return str(session.get("display_key") or session.get("concert_key") or "").strip()
    if kind == OWNER_SBI_CUSTOM:
        try:
            from source_session_state import resolve_sbi_custom_practice_key

            tok = str(resolve_sbi_custom_practice_key(session) or "").strip()
            if tok:
                return tok
        except ImportError:
            pass
        tok = str(session.get("_sbi_custom_visit_pk") or "").strip()
        if tok:
            return tok
        ctx_tok = _ctx_concert_if_owner(session, kind)
        if ctx_tok:
            return ctx_tok
    if kind == OWNER_COMPOSITION:
        try:
            from composition_songs_bridge import resolve_composition_canonical_keys

            _orig, practice = resolve_composition_canonical_keys(session)
            tok = str(practice or "").strip()
            if tok:
                return tok
        except ImportError:
            pass
        ctx_tok = _ctx_concert_if_owner(session, kind)
        if ctx_tok:
            return ctx_tok
        return str(session.get("display_key") or session.get("concert_key") or "").strip()
    if kind in {OWNER_CATALOG, OWNER_SBI_ACTIVE}:
        try:
            from songs.practice_key_state import get_practice_concert_key, resolve_practice_source_pick

            pick = str(resolve_practice_source_pick(session) or "").strip()
            if pick and not str(pick).startswith("custom::"):
                tok = str(get_practice_concert_key(session, pick) or "").strip()
                if tok:
                    return tok
        except ImportError:
            pick = ""
        widget = WIDGET_BY_OWNER.get(kind, "")
        # The shared Catalog widget may hold the previous song's key; only fall
        # back to it when it was written for this song.
        widget_is_foreign = bool(
            kind == OWNER_CATALOG
            and pick
            and str(session.get(CATALOG_BACKING_PK_WIDGET_PICK_KEY) or "").strip() != pick
        )
        if widget and not widget_is_foreign:
            tok = str(session.get(widget) or "").strip()
            if tok:
                return tok
        ctx_tok = _ctx_concert_if_owner(session, kind)
        if ctx_tok:
            return ctx_tok
        live = str(session.get("display_key") or session.get("concert_key") or "").strip()
        if kind == OWNER_CATALOG and pick and live:
            # Nothing saved for this song, and the live key is the one the previous song left behind (user,
            # 2026-11-29): this song starts at its own Original Key instead.
            try:
                from songs.music_source import _catalog_original_key_for_session
                from songs.practice_key_state import live_key_is_previous_songs

                original = str(_catalog_original_key_for_session(session) or "").strip()
                if original and live != original and live_key_is_previous_songs(session, pick, live):
                    return original
            except Exception:
                pass
        return live
    widget = WIDGET_BY_OWNER.get(kind, "")
    if widget:
        tok = str(session.get(widget) or "").strip()
        if tok:
            return tok
    ctx_tok = _ctx_concert_if_owner(session, kind)
    if ctx_tok:
        return ctx_tok
    return str(session.get("display_key") or session.get("concert_key") or "").strip()


# Catalog song whose Practice Key the shared Catalog Backing widget currently holds.
CATALOG_BACKING_PK_WIDGET_PICK_KEY = "_catalog_backing_pk_widget_pick"
# Custom song whose Practice Key the shared Custom Backing widget currently holds. Every Custom song shares ONE
# widget (display_key_custom_backing): a value left there by the previous song (Trial's D) is foreign to the next
# song (Blues' Fm) and used to win over it, transposing the chords and writing D into Blues' own sticky key.
CUSTOM_BACKING_PK_WIDGET_PICK_KEY = "_custom_backing_pk_widget_pick"


def _current_custom_pick(session: dict[str, Any]) -> str:
    try:
        from custom_progression_lab import CPL_ACTIVE_KEY
        from songs.music_source import custom_pick_key_for

        active = session.get(CPL_ACTIVE_KEY)
        if isinstance(active, dict):
            return str(custom_pick_key_for(active) or "").strip()
    except Exception:
        pass
    return ""


def _catalog_song_has_saved_key(session: dict[str, Any], key: str) -> bool:
    """The current Catalog song's own saved Practice Key is ``key`` (not a widget or live-key fallback)."""
    try:
        from songs.practice_key_state import resolve_practice_source_pick, saved_practice_concert_key

        pick = str(resolve_practice_source_pick(session) or _current_catalog_pick(session) or "").strip()
        return bool(pick) and str(saved_practice_concert_key(session, pick) or "").strip() == str(key or "").strip()
    except Exception:
        return False


def _current_catalog_pick(session: dict[str, Any]) -> str:
    try:
        from songs.practice_key_state import resolve_practice_source_pick

        return str(resolve_practice_source_pick(session) or "").strip()
    except ImportError:
        return ""


def seed_backing_practice_key_widget(
    session: dict[str, Any],
    *,
    options: list[str] | None = None,
) -> str:
    """Initialize the current owner's widget from canonical. Never copy a foreign widget."""
    owner = resolve_backing_pk_control_owner(session)
    widget = WIDGET_BY_OWNER[owner]
    custom_pick_switched = False
    if owner in (OWNER_CUSTOM, OWNER_SBI_CUSTOM):
        # (Backing launched from a Custom song seals the sbi_custom owner; the Creative SBI preview uses it too.)
        # One widget for every Custom song: a leftover value belongs to the PREVIOUS song. Drop it before the
        # canonical key is resolved (the resolver also falls back to this widget) so the selected song's own
        # Practice Key (its sticky, else its Original Key) wins. Same song again: the user's value is kept.
        _cpick = _current_custom_pick(session)
        _wpick = str(session.get(CUSTOM_BACKING_PK_WIDGET_PICK_KEY) or "").strip()
        if _cpick and _wpick != _cpick:
            custom_pick_switched = True
            # Every holder of a Custom song's Practice Key that is not tied to a song: the Backing widget, the
            # Creative/SBI widget and the SBI visit key. A saved page snapshot or the Creative workspace mirror can bring
            # back the PREVIOUS song's value (Trial's D) into a new session, and the canonical resolver reads them all.
            for _stale in (widget, WIDGET_SBI_CUSTOM, "_sbi_custom_visit_pk"):
                session.pop(_stale, None)
        if _cpick:
            session[CUSTOM_BACKING_PK_WIDGET_PICK_KEY] = _cpick
    canonical = canonical_concert_key_for_owner(session, owner)
    prev = str(session.get(BACKING_PK_CONTROL_OWNER_KEY) or "").strip()
    switched = bool(prev and prev != owner) or custom_pick_switched
    if owner == OWNER_CATALOG:
        # Every Catalog song shares one Backing widget. A value left there by a
        # previous song (Love Story's D) is foreign to the current song (Shallow G):
        # treat it like an owner switch so this song's own Practice Key wins.
        pick = _current_catalog_pick(session)
        widget_pick = str(session.get(CATALOG_BACKING_PK_WIDGET_PICK_KEY) or "").strip()
        if pick and widget_pick != pick:
            switched = True
        if pick:
            session[CATALOG_BACKING_PK_WIDGET_PICK_KEY] = pick
    session[BACKING_PK_CONTROL_OWNER_KEY] = owner
    live_widget = str(session.get(widget) or "").strip()
    if options is not None:
        if canonical and canonical not in options:
            options.insert(0, canonical)
        if live_widget and live_widget not in options:
            live_widget = ""
    want = canonical
    remount_defaults = set(STYLE_JAM_REMOUNT_DEFAULTS)
    if owner == OWNER_JAM_GENERATOR:
        remount_defaults = set(JAM_GENERATOR_REMOUNT_DEFAULTS)
    if owner in {OWNER_STYLE_JAM, OWNER_JAM_GENERATOR}:
        if canonical and (not live_widget or live_widget in remount_defaults) and live_widget != canonical:
            want = canonical
            live_widget = canonical
            # Streamlit ignores later assignment once this widget has remounted
            # to Eb/G/C. Drop the remounted value before the selectbox instantiates.
            session.pop(widget, None)
        if owner == OWNER_STYLE_JAM:
            session.pop(WIDGET_JAM_GENERATOR, None)
            leftover_jam = str(session.get("improv_jam_key") or "").strip()
            if (
                leftover_jam in STYLE_JAM_REMOUNT_DEFAULTS
                and canonical
                and leftover_jam != canonical
            ):
                # Streamlit keeps displaying leftover Generator Eb even after
                # session_state already says F. Pop so the selectbox remounts.
                session.pop(widget, None)
                live_widget = canonical
                want = canonical
        if owner == OWNER_JAM_GENERATOR:
            leftover_jam = str(session.get("improv_jam_key") or "").strip()
            if (
                leftover_jam in JAM_GENERATOR_REMOUNT_DEFAULTS
                and canonical
                and leftover_jam != canonical
            ):
                session.pop(widget, None)
                session.pop("improv_jam_key", None)
                live_widget = canonical
                want = canonical
    if owner == OWNER_COMPOSITION and canonical:
        # Leftover Original G on the composition Backing widget must not outrank
        # the saved Composition Practice Key (canonical_display_key Db).
        want = canonical
        if live_widget and live_widget != canonical:
            session.pop(widget, None)
            live_widget = canonical
    elif owner in {OWNER_STYLE_JAM, OWNER_JAM_GENERATOR} and canonical:
        # One widget serves every jam of its kind and is saved with the page, so a value it still holds can
        # belong to an EARLIER jam: a new Generator jam in concert E drew that jam's F#, which then became
        # the concert key everywhere (sidebar Concert F# / Written G#). A jam's key is its own record's; the
        # musician's edit reaches the record in the widget's callback, before this runs.
        want = canonical
        if live_widget and live_widget != canonical:
            session.pop(widget, None)
            live_widget = canonical
    elif owner == OWNER_CATALOG and canonical and _catalog_song_has_saved_key(session, canonical):
        # The song's saved Practice Key wins over what the shared widget still holds from an earlier visit (user,
        # 2026-11-29: D flat chosen on Songs, Backing kept the A flat its widget held). The musician's edit of this
        # widget reaches the saved key in its own callback before this runs, so nothing they chose is undone.
        want = canonical
        if live_widget and live_widget != canonical:
            session.pop(widget, None)
            live_widget = canonical
    elif switched or not live_widget:
        want = canonical or live_widget
    elif live_widget and canonical and live_widget != canonical:
        # Widget is this owner's stored value; canonical wins after cycle/commit.
        commit = str(session.get("_pk_user_commit_token") or "").strip()
        if commit == canonical:
            want = canonical
        else:
            want = live_widget
    if want and options is not None and want not in options:
        options.insert(0, want)
    if want:
        session[widget] = want
        session["concert_key"] = want
        if owner == OWNER_COMPOSITION:
            session["_pending_display_key"] = want
            try:
                from composition_songs_bridge import hydrate_composition_practice_key

                hydrate_composition_practice_key(session, want)
            except ImportError:
                if not session.get("_streamlit_widgets_locked_this_run"):
                    session["display_key"] = want
        else:
            session["display_key"] = want
        if owner == OWNER_STYLE_JAM:
            session["_pending_display_key"] = want
        # Do not overwrite a cycle/commit pending token. The selectbox applies it next.
    return want


def commit_backing_practice_key(session: dict[str, Any], token: str) -> str:
    """Write the current owner's canonical concert key and its widget together."""
    new = str(token or "").strip()
    try:
        from backing_owner_identity_trace import snapshot_backing_identity

        snapshot_backing_identity(session, "pk_commit_enter", commit_token=new)
    except Exception:
        pass
    if not new:
        return ""
    owner = resolve_backing_pk_control_owner(session)
    widget = WIDGET_BY_OWNER[owner]
    session[widget] = new
    session[BACKING_PK_CONTROL_OWNER_KEY] = owner
    if owner == OWNER_CATALOG:
        pick = _current_catalog_pick(session)
        if pick:
            session[CATALOG_BACKING_PK_WIDGET_PICK_KEY] = pick
    session["display_key"] = new
    session["concert_key"] = new
    session["_pending_display_key"] = new
    session["_pk_user_commit_token"] = new
    session["display_key_change_source"] = "backing_pk_control"
    try:
        import time as _time

        session["_pk_user_commit_at"] = _time.time()
    except Exception:
        pass
    result = new
    if owner == OWNER_MISSION:
        try:
            from creative_key_sync import apply_specialized_mission_practice_key

            apply_specialized_mission_practice_key(session, new)
        except ImportError:
            session["improv_mission_concert_key"] = new
        session[WIDGET_MISSION] = new
        # Durable Trial sticky + pick so restamps prefer E over Original D.
        try:
            from songs.practice_key_state import (
                mark_practice_key_user_override,
                resolve_practice_source_pick,
                set_practice_concert_key,
            )

            pick = str(resolve_practice_source_pick(session) or "").strip()
            if pick:
                session["_pk_user_commit_pick"] = pick
                mark_practice_key_user_override(session, pick)
                set_practice_concert_key(
                    session,
                    new,
                    pick_key=pick,
                    allow_restore_original=True,
                    commit_catalog_practice_key=True,
                )
        except ImportError:
            pass
        try:
            from creative_key_sync import sync_backing_envelope_practice_key

            sync_backing_envelope_practice_key(session, new)
        except ImportError:
            pass
        try:
            from mission_return_destination import sync_mission_return_destination_after_practice_key_change

            sync_mission_return_destination_after_practice_key_change(
                session, new_key=new, from_key="",
            )
        except ImportError:
            pass
        result = new
    elif owner in {OWNER_STYLE_JAM, OWNER_JAM_GENERATOR}:
        if owner == OWNER_STYLE_JAM:
            if not session.get("_improv_style_key_mounted_this_run"):
                session["improv_style_key"] = new
        elif not session.get("_improv_jam_key_mounted_this_run"):
            session["improv_jam_key"] = new
        try:
            from creative_key_sync import apply_specialized_jam_practice_key

            applied = str(apply_specialized_jam_practice_key(session, new) or "").strip()
            if applied:
                session[widget] = applied
                result = applied
            else:
                result = new
        except ImportError:
            result = new
    elif owner in {OWNER_CUSTOM, OWNER_SBI_CUSTOM}:
        if owner == OWNER_SBI_CUSTOM:
            session["_sbi_custom_visit_pk"] = new
            session["_sbi_custom_last_visit_pk"] = new
        try:
            from custom_progression_lab import cpl_active_from_session, sync_custom_workspace_practice_key

            sync_custom_workspace_practice_key(
                session,
                practice_key=new,
                active=cpl_active_from_session(session),
                source="backing_pk_control",
            )
        except ImportError:
            pass
        # Slice 4 Journey B — envelope must track F→F# with the visit token.
        try:
            from creative_key_sync import sync_backing_envelope_practice_key

            sync_backing_envelope_practice_key(session, new)
        except ImportError:
            pass
        result = new
    elif owner == OWNER_COMPOSITION:
        try:
            from composition_songs_bridge import commit_composition_owned_practice_key

            committed = str(commit_composition_owned_practice_key(session, new, user_choice=True) or "").strip()
            if committed:
                session[widget] = committed
                session["display_key"] = committed
                session["concert_key"] = committed
                session["_pending_display_key"] = committed
                # Rebuild Composition BackingContext so progression follows PK.
                try:
                    from backing_context import (
                        apply_backing_context_to_session,
                        build_composition_song_context,
                        set_backing_context,
                    )

                    rebuilt = build_composition_song_context(session)
                    set_backing_context(session, rebuilt)
                    apply_backing_context_to_session(session, rebuilt, st_like=None)
                except Exception:
                    pass
                # Slice 4 Journey E — envelope must track C#→E with same UUID.
                try:
                    from creative_key_sync import sync_backing_envelope_practice_key

                    sync_backing_envelope_practice_key(session, committed)
                except ImportError:
                    pass
                result = committed
            else:
                result = new
        except ImportError:
            result = new
    else:
        try:
            from songs.practice_key_state import resolve_practice_source_pick, set_practice_concert_key

            pick = str(resolve_practice_source_pick(session) or "").strip()
            if pick and not str(pick).startswith("creative::"):
                set_practice_concert_key(session, new, pick_key=pick, allow_restore_original=True)
                # Seal live Practice onto BackingContext immediately so the blue card
                # cannot keep showing Original (Bm) after sidebar commits C#m.
                try:
                    from backing_context import get_backing_context, set_backing_context

                    ctx = get_backing_context(session)
                    if ctx is not None and str(getattr(ctx, "source", "") or "") == "regular_song":
                        bound = str(
                            getattr(ctx, "bound_pick_key", "")
                            or getattr(ctx, "active_song_id", "")
                            or ""
                        ).strip()
                        if not bound or bound == pick:
                            ctx.concert_key = new
                            ctx.display_key = new
                            set_backing_context(session, ctx)
                except Exception:
                    pass
        except ImportError:
            pass
        result = new
    # While Key cycling is On, rebuild the cycle from this user-selected Practice Key.
    # Automatic cycle advances never call this path — they must not mutate Practice Key.
    try:
        from backing_key_cycle import is_cycle_active, sync_key_cycle_after_practice_key_commit

        if is_cycle_active(session):
            sync_key_cycle_after_practice_key_commit(session, new_key=str(result or new))
    except ImportError:
        pass
    return result


def owner_widget_value(session: dict[str, Any], owner: str) -> str:
    widget = WIDGET_BY_OWNER.get(owner, "")
    if not widget:
        return ""
    return str(session.get(widget) or "").strip()


def backing_bpm_control_owner(session: dict[str, Any]) -> str:
    """BPM slider identity follows the same Backing owner as Practice Key."""
    return resolve_backing_pk_control_owner(session)
