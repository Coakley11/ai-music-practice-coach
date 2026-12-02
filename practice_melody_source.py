"""Whose Practice Melody Backing composes: the jam on screen, or the active song.

Dev review 2026-11-25: a Style Jam in concert C was titled "Entry Style Jam" over a melody in E minor. Only the
TITLE followed the jam; the chords, the key and the identity were still the globally active song's. A jam is its
own source: its own sections, concert key, style, level and identity, and nothing when it has none -- never
another song's data.

2026-11-30: the same holds for every Creative Backing source (:func:`creative_melody_source`). Song-Based
Improvisation over a Custom song deliberately leaves the previously active Catalog song as the global song, so the
Backing page composed the Catalog song's chords under the Catalog song's identity (its library melody and its
Practice -> Backing handoff appeared over the Custom progression), and the melody's section names never matched the
backing timeline, so nothing was highlighted. SBI (Catalog / Custom / Composition) and song-backed Missions are now
sources of their own: the very section dict Backing builds its chord events from (so the melody's measures join the
follow timeline bar for bar), the Practice concert key, the chart's display key, and an identity namespaced per
source.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from typing import Any, Mapping

STYLE_JAM_OWNER = "style_jam"
GENERATOR_OWNER = "jam_session_generator"
SBI_OWNER = "song_improv"
MISSION_OWNER = "mission"

# What the Backing page calls each kind of source in the Practice Melody caption.
KIND_LABELS = {"jam": "Jam", "sbi": "Song-Based Improvisation", "mission": "Mission"}


@dataclass(frozen=True)
class MelodySource:
    """One Creative Backing source (a jam, Song-Based Improvisation, a Mission) as a Practice Melody's source.

    ``sections`` are in ``concert_key`` (concert pitch); ``display_key`` is the chart's key (written / Shape) the
    melody is shown in. An empty ``level`` means the page's level. ``note`` explains a constraint of the source."""

    owner: str
    identity: str
    title: str
    sections: dict[str, list[str]] = field(default_factory=dict)
    concert_key: str = ""
    display_key: str = ""
    style: str = ""
    level: str = ""
    kind: str = "jam"
    section_order: tuple[str, ...] = ()
    note: str = ""


def _clean(sections: Any) -> dict[str, list[str]]:
    if not isinstance(sections, Mapping):
        return {}
    out: dict[str, list[str]] = {}
    for name, chords in sections.items():
        if isinstance(chords, str):
            continue
        chs = [str(c).strip() for c in (chords or []) if str(c or "").strip()]
        if chs:
            out[str(name)] = chs
    return out


def _snapshot_sections(ctx: Any, concert_key: str) -> dict[str, list[str]]:
    """The whole generated form (never only the sections selected for playback), in ``concert_key``."""
    snap = getattr(ctx, "sealed_jam_snapshot", None)
    if not isinstance(snap, Mapping):
        return {}
    sections = _clean(snap.get("section_map"))
    tonic = str(snap.get("practice_tonic") or "").strip()
    if not sections or not tonic:
        return {}
    from music_theory import key_center_token, transpose_sections_dict

    made_in = key_center_token(tonic, str(snap.get("practice_mode") or "major"))
    if made_in != concert_key:
        sections = {k: list(v) for k, v in transpose_sections_dict(sections, made_in, concert_key).items()}
    return sections


def _relative(chord: str, tonic: str) -> str:
    """A chord token relative to the tonic, so a transposed jam keeps its identity."""
    from music_theory import semitone_distance, split_chord

    out = []
    for part in str(chord).replace("|", " ").split():
        body, _, bass = part.partition("/")
        root, quality = split_chord(body)
        token = f"{semitone_distance(tonic, root) % 12}{quality}"
        if bass[:1] in tuple("ABCDEFG"):
            token += f"/{semitone_distance(tonic, split_chord(bass)[0]) % 12}"
        elif bass:
            token += f"/{bass}"
        out.append(token)
    return ".".join(out)


def _identity(owner: str, sections: Mapping[str, list[str]], tonic: str, style: str, ensemble: str) -> str:
    """Stable over reload, Practice Key changes and Key Cycling; new when the form, harmony or band is new."""
    form = "|".join(f"{name}:{','.join(_relative(c, tonic) for c in chords)}" for name, chords in sections.items())
    return f"jam::{owner}::" + hashlib.sha256(f"{owner}|{style}|{ensemble}|{form}".encode()).hexdigest()[:16]


def jam_melody_source(ctx: Any, musical: Any = None) -> MelodySource | None:
    """The jam Backing plays as a melody source, or None when Backing is not playing a jam.

    ``sections`` is empty when the jam has no progression: the caller then composes nothing."""
    if ctx is None or str(getattr(ctx, "source", "") or "") != "entry_jam":
        return None
    entry = str(getattr(ctx, "entry_mode", "") or "")
    owner = GENERATOR_OWNER if entry == "Jam Session Generator" else STYLE_JAM_OWNER
    concert = str(
        getattr(musical, "practice_concert_key", "") or getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or ""
    ).strip()
    style = str(getattr(ctx, "style", "") or "").strip()
    sections: dict[str, list[str]] = {}
    if concert:
        sections = _snapshot_sections(ctx, concert) or _clean(getattr(musical, "concert_sections", None))
        if not sections:
            chords = [str(c).strip() for c in (getattr(ctx, "progression", None) or []) if str(c or "").strip()]
            sections = {style or "Jam": chords} if chords else {}
    difficulty = str(getattr(ctx, "difficulty", "") or "")
    return MelodySource(
        owner=owner,
        identity=(
            _identity(owner, sections, concert, style, str(getattr(ctx, "ensemble", "") or ""))
            if sections
            else f"jam::{owner}::none"
        ),
        title="Jam Session Generator" if owner == GENERATOR_OWNER else "Entry Style Jam",
        sections=sections,
        concert_key=concert,
        display_key=str(getattr(musical, "chart_display_key", "") or concert).strip(),
        style=style,
        level=next((lv for lv in ("Beginner", "Intermediate", "Advanced") if lv in difficulty), ""),
    )


# ---- Song-Based Improvisation and Missions (2026-11-30) ------------------------------------------------------------


def _transposed(sections: Mapping[str, list[str]], from_key: str, to_key: str) -> dict[str, list[str]]:
    """``sections`` moved from ``from_key`` to ``to_key``: the same names and bars; only the chords move."""
    sections = {str(k): list(v) for k, v in sections.items()}
    if not sections or not from_key or not to_key or from_key == to_key:
        return sections
    try:
        from creative_key_sync import retranspose_generated_sections

        moved = retranspose_generated_sections(sections, from_key=from_key, to_key=to_key)
    except Exception:
        from music_theory import transpose_sections_dict

        moved = transpose_sections_dict(sections, from_key, to_key)
    return {str(k): list(v) for k, v in moved.items()}


def _form_hash(sections: Mapping[str, list[str]], tonic: str) -> str:
    try:
        form = "|".join(f"{name}:{','.join(_relative(c, tonic) for c in chords)}" for name, chords in sections.items())
    except Exception:  # a token the chord parser does not read: the literal chords still identify the form
        form = "|".join(f"{name}:{','.join(chords)}" for name, chords in sections.items())
    return hashlib.sha256(form.encode()).hexdigest()[:16]


def _ordered(sections: Mapping[str, list[str]], section_names: Any) -> tuple[str, ...]:
    """The order Backing plays them in (as ``songs.form.section_order``: the named order first, then the rest)."""
    out: list[str] = []
    for name in [str(n) for n in (section_names or [])] + list(sections):
        if name in sections and name not in out:
            out.append(name)
    return tuple(out)


def _sbi_kind(ctx: Any) -> str:
    kind = str(getattr(ctx, "sbi_material_kind", "") or "").strip().lower()
    if kind in {"catalog", "custom", "composition"}:
        return kind
    if getattr(ctx, "custom_revision_id", None) or str(getattr(ctx, "active_song_id", "") or "").startswith("custom::"):
        return "custom"
    return "catalog"


def _sbi_identity(ctx: Any, sections: Mapping[str, list[str]], concert: str) -> str:
    """``sbi::<kind>::<the bound song>``: a Custom song by its revision, a Catalog / Composition song by its pick.

    Never the globally active song's identity, so neither that song's library melody nor a Practice -> Backing
    handoff made for it can appear here."""
    kind = _sbi_kind(ctx)
    pick = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip()
    ref = str(getattr(ctx, "custom_revision_id", "") or "").strip() if kind == "custom" else ""
    ref = ref or pick
    if ref:
        return f"sbi::{kind}::{ref}"
    return f"sbi::{kind}::" + (_form_hash(sections, concert) if sections else "none")


def _mission_identity(ctx: Any, sections: Mapping[str, list[str]], concert: str) -> str:
    """``mission::<mission>::<song>::<its chord loop relative to the key>``: another chord or span is another melody;
    the same loop in another Practice Key is the same melody, projected."""
    mission = str(getattr(ctx, "mission_id", "") or "").strip() or "mission"
    pick = str(getattr(ctx, "bound_pick_key", "") or getattr(ctx, "active_song_id", "") or "").strip() or "song"
    return f"mission::{mission}::{pick}::" + (_form_hash(sections, concert) if sections else "none")


def _level_of(ctx: Any) -> str:
    difficulty = str(getattr(ctx, "difficulty", "") or "")
    return next((lv for lv in ("Beginner", "Intermediate", "Advanced") if lv in difficulty), "")


def creative_melody_source(
    ctx: Any,
    musical: Any = None,
    *,
    session: Any = None,
    backing_sections: Mapping[str, list[str]] | None = None,
    backing_sections_key: str = "",
    section_names: Any = None,
) -> MelodySource | None:
    """The Creative source Backing plays, as a melody source; None when Backing plays a song's own backing.

    * ``entry_jam`` -- exactly :func:`jam_melody_source`.
    * ``song_improv`` (Catalog / Custom / Composition SBI) and ``mission``: the chords are, in this order,
      ``backing_sections`` (the dict the page built Backing's chord events from, in ``backing_sections_key`` -- the
      Key Cycling sounding key while cycling), the musical state's card / live concert sections, the context's own
      sections (``backing_context.sections_dict_from_backing_context``), then its progression. They are returned in
      the Practice concert key with the same section names and bars, so the melody's measures join the follow
      timeline bar for bar. Never the globally active song's chart.

    ``sections`` is empty when the source has no chords: the caller then composes nothing."""
    if ctx is None:
        return None
    src = str(getattr(ctx, "source", "") or "")
    if src == "entry_jam":
        return jam_melody_source(ctx, musical)
    if src not in {SBI_OWNER, MISSION_OWNER}:
        return None
    concert = str(
        getattr(musical, "practice_concert_key", "") or getattr(ctx, "concert_key", "") or getattr(ctx, "key", "") or ""
    ).strip()
    display = str(getattr(musical, "chart_display_key", "") or getattr(ctx, "chart_display_key", "") or concert).strip()
    sections: dict[str, list[str]] = {}
    if concert:
        played = _clean(backing_sections)
        if played:
            sections = _transposed(played, str(backing_sections_key or concert).strip(), concert)
        if not sections:
            sections = _clean(getattr(musical, "card_concert_sections", None))
        if not sections:
            live = _clean(getattr(musical, "concert_sections", None))
            if live:
                sections = _transposed(live, str(getattr(musical, "progression_key_audio", "") or concert), concert)
        if not sections and session is not None:
            try:
                from backing_context import sections_dict_from_backing_context

                sections = _clean(sections_dict_from_backing_context(session, ctx))
            except Exception:
                sections = {}
        if not sections:
            chords = [str(c).strip() for c in (getattr(ctx, "progression", None) or []) if str(c or "").strip()]
            if chords:
                label = str(getattr(ctx, "section", "") or getattr(ctx, "progression_label", "") or "").strip()
                sections = {label or ("Mission" if src == MISSION_OWNER else "Progression"): chords}
    style = str(getattr(ctx, "style", "") or "").strip()
    title = str(getattr(ctx, "song_title", "") or "").strip()
    order = _ordered(sections, section_names)
    if src == MISSION_OWNER:
        loop = " – ".join(c for chords in sections.values() for c in chords)
        return MelodySource(
            owner=MISSION_OWNER,
            identity=_mission_identity(ctx, sections, concert),
            title=title or "Mission",
            sections=sections,
            concert_key=concert,
            display_key=display,
            style=style,
            level=_level_of(ctx),
            kind="mission",
            section_order=order,
            note=(
                f"Mission Backing loops only this Mission's chords ({loop}), so the melody is written over that loop "
                "-- not the whole song -- and repeats with it."
                if sections
                else ""
            ),
        )
    return MelodySource(
        owner=SBI_OWNER,
        identity=_sbi_identity(ctx, sections, concert),
        title=title or "Song-Based Improvisation",
        sections=sections,
        concert_key=concert,
        display_key=display,
        style=style,
        level=_level_of(ctx),
        kind="sbi",
        section_order=order,
    )


__all__ = (
    "GENERATOR_OWNER",
    "KIND_LABELS",
    "MISSION_OWNER",
    "MelodySource",
    "SBI_OWNER",
    "STYLE_JAM_OWNER",
    "creative_melody_source",
    "jam_melody_source",
)
