"""Practice page: whose Practice Melody it may show while a Creative source is the practice context.

2026-11-30: the Practice page's "Generated Practice Melody" panel always composed the global song's chart under the
global song's identity (``resolve_active_song_identity``) -- the previously active Catalog song -- even while a
generated jam (Style Jam / Jam Session Generator, Backing source ``entry_jam``), Song-Based Improvisation
(``song_improv``) or a Mission was the musician's practice context. It showed another song's melody.

Which context owns practice is decided exactly as the ownership layer decides it for Backing and the Practice Key:
a valid Creative Backing context (:func:`backing_context.active_creative_backing_context`) that the musician opened on
purpose and has not released (:func:`music_source_ownership.intentional_creative_backing_active` -- the answer
``intended_practice_owner`` uses to say that no Catalog / Custom song owns practice). When it holds, the Practice
page never resolves the global song's melody.

The Practice page cannot play that source's melody correctly: its chords, keys, tempo and groove are the ones the
Backing page builds for the jam (``practice_melody_source.creative_melody_source`` reads them from the Backing
page's own musical state and played sections), and its highlighting joins Backing's follow timeline. So Practice
explains where the melody lives and routes there: an explicit Creative -> Backing handoff for the same source (a
plain navigation from Practice opens regular Backing for the global song, see
``studio_nav_history.navigate_studio_page``) plus a one-shot request the Backing page consumes to open Practice
Melody for the identity it computes itself (``backing_melody_modes.consume_practice_melody_open_request``).
"""

from __future__ import annotations

from typing import Any

CREATIVE_SOURCES = frozenset({"entry_jam", "song_improv", "mission"})
ROUTE_BUTTON_KEY = "practice_melody_open_creative_on_backing"
ROUTE_BUTTON_LABEL = "Open Practice Melody on Backing"


def practice_page_creative_source(session: Any) -> Any:
    """The Creative Backing context (jam / SBI / Mission) that owns practice now, or None for an ordinary song.

    None also when the ownership layer cannot be read: the page then behaves as before."""
    try:
        from backing_context import active_creative_backing_context
        from music_source_ownership import intentional_creative_backing_active

        ctx = active_creative_backing_context(session)
        if ctx is None or str(getattr(ctx, "source", "") or "") not in CREATIVE_SOURCES:
            return None
        if not intentional_creative_backing_active(session):
            return None
        return ctx
    except Exception:
        return None


def _key_of(ctx: Any) -> str:
    return str(getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or "").strip()


def creative_source_label(ctx: Any) -> str:
    """e.g. ``Style Jam (Jazz Swing in C)``, ``Song-Based Improvisation on Autumn Leaves (in G)``, ``Mission (...)``."""
    src = str(getattr(ctx, "source", "") or "")
    key = _key_of(ctx)
    style = str(getattr(ctx, "style", "") or "").strip()
    title = str(getattr(ctx, "song_title", "") or "").strip()
    if src == "entry_jam":
        generator = str(getattr(ctx, "entry_mode", "") or "").strip() == "Jam Session Generator"
        name = "Jam Session Generator jam" if generator else "Style Jam"
        detail = " in ".join(p for p in (style, key) if p) if style else (f"in {key}" if key else "")
        return f"{name} ({detail})" if detail else name
    if src == "song_improv":
        name = "Song-Based Improvisation"
        on = f" on {title}" if title and title != name else ""
        return f"{name}{on} (in {key})" if key else f"{name}{on}"
    if src == "mission":
        detail = ", ".join(p for p in (title if title and title != "Mission" else "", f"in {key}" if key else "") if p)
        return f"Mission ({detail})" if detail else "Mission"
    return ""


def creative_melody_explanation(ctx: Any) -> str:
    """Shown on Practice in place of the global song's melody."""
    src = str(getattr(ctx, "source", "") or "")
    label = creative_source_label(ctx)
    if src == "entry_jam":
        where = "where it plays with the jam's band"
    elif src == "mission":
        where = "where it is written over the Mission's chord loop and plays with it"
    else:
        where = "where it follows the chords Backing plays"
    return f"Practice Melody for your {label} lives on Backing, {where}."


def practice_melody_available(session: Any, ctx: Any) -> tuple[bool, str]:
    """Whether Backing offers a Practice Melody for this source (a Mission without a chord loop does not), and why
    not -- the very rule the Backing page's own Practice Melody button follows."""
    try:
        from backing_melody_modes import ELIGIBILITY_NOTES, melody_controls_eligibility

        ok, _um_ok, reason = melody_controls_eligibility(session, ctx)
        return bool(ok), ("" if ok else str(ELIGIBILITY_NOTES.get(reason, "") or ""))
    except Exception:
        return True, ""


def route_to_backing_practice_melody(session: Any, ctx: Any) -> bool:
    """**Open Practice Melody on Backing**: reopen this same Creative source on Backing (an explicit handoff, as
    Creative's Open in Backing Studio makes) and ask Backing to open its Practice Melody once. The caller navigates.

    False (nothing written) for an ordinary song's context."""
    src = str(getattr(ctx, "source", "") or "")
    if src not in CREATIVE_SOURCES:
        return False
    try:
        from creative_source_ownership_contract import stamp_explicit_backing_handoff

        stamp_explicit_backing_handoff(session, src)
    except ImportError:
        session["_backing_explicit_handoff_source"] = src
    try:
        from backing_source_navigation import mark_specialized_backing_handoff_entry

        mark_specialized_backing_handoff_entry(session)
    except ImportError:
        pass
    from backing_melody_modes import request_practice_melody_open

    request_practice_melody_open(session, src)
    return True


def render_creative_practice_melody_notice(st: Any, session: Any, ctx: Any, *, page_song: str = "") -> bool:
    """The Practice page's Generated Practice Melody panel while a Creative source owns practice. Never resolves
    the global song's melody. True when the route button was pressed (the caller then navigates to Backing)."""
    st.info(creative_melody_explanation(ctx))
    if page_song:
        st.caption(
            f"The melody of **{page_song}** isn't shown here while this is your practice context, so the two "
            "can't be confused."
        )
    ok, why_not = practice_melody_available(session, ctx)
    if not ok:
        if why_not:
            st.caption(why_not)
        return False
    if st.button(ROUTE_BUTTON_LABEL, key=ROUTE_BUTTON_KEY, type="primary", use_container_width=True):
        return route_to_backing_practice_melody(session, ctx)
    return False


__all__ = (
    "CREATIVE_SOURCES",
    "ROUTE_BUTTON_KEY",
    "ROUTE_BUTTON_LABEL",
    "creative_melody_explanation",
    "creative_source_label",
    "practice_melody_available",
    "practice_page_creative_source",
    "render_creative_practice_melody_notice",
    "route_to_backing_practice_melody",
)
