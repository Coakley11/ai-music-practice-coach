"""A loaded Multitrack project's tempo comes from the project, never from today's song (2026-11-30).

A saved project's layers are audio recorded at one tempo. Older rows were saved before the session
tempo was stored, and loading one used to leave the Multitrack tempo control to fall back to the
*current* song's tempo - so its backing would be regenerated at an unrelated tempo underneath the
old recorded layers, and the next save would write that tempo into the project as if it were true.

The rule here, in order, using only the project's own data:

1. the project's stored session tempo (``session_bpm`` / the catalog row's ``bpm``);
2. any other tempo the project itself stored (legacy aliases on the row, the recording identity's
   frozen ``bpm``);
3. nothing stored: the tempo is *unknown*. The control is set to the project's own song's catalog
   tempo when the project names its song unambiguously, else to a neutral fixed default, the page
   says so in one line, and no save writes that stand-in tempo into the project until the musician
   sets the tempo explicitly.

Recorded layers are never re-timed or resampled by any of this: only the tempo control moves.

Pure Python: no Streamlit import.
"""

from __future__ import annotations

from typing import Any, Mapping

#: Session flag: the loaded project stored no tempo, and the control shows a stand-in.
MT_PROJECT_TEMPO_UNKNOWN_KEY = "mt_project_tempo_unknown"
#: The stand-in tempo the control was set to when the project loaded.
MT_PROJECT_TEMPO_FALLBACK_KEY = "mt_project_tempo_fallback_bpm"
#: Where the loaded project's tempo came from (diagnostic; see ``resolve_project_tempo``).
MT_PROJECT_TEMPO_SOURCE_KEY = "mt_project_tempo_source"

PROJECT_TEMPO_SESSION_KEYS = (
    MT_PROJECT_TEMPO_UNKNOWN_KEY,
    MT_PROJECT_TEMPO_FALLBACK_KEY,
    MT_PROJECT_TEMPO_SOURCE_KEY,
)

#: Used only when a project stored no tempo and its song cannot be identified.
NEUTRAL_PROJECT_BPM = 100

SOURCE_SESSION_BPM = "session_bpm"
SOURCE_STORED_FIELD = "stored_field"
SOURCE_SONG_DEFAULT = "project_song_default"
SOURCE_NEUTRAL_DEFAULT = "neutral_default"

# Row-level fields an older project may have stored its tempo under.
_ROW_TEMPO_ALIASES = ("tempo", "backing_bpm", "recording_bpm", "project_bpm")
# Same range the Multitrack tempo slider offers (songs.bpm_state.BACKING_BPM_MIN/MAX).
_BPM_MIN = 20
_BPM_MAX = 180
_PICKER_CATALOG_KEYS = ("_reconcile_song_picker_catalog", "_catalog_backup_picker", "song_picker_catalog")


def _text(value: Any) -> str:
    return str(value or "").strip()


def _bpm(value: Any) -> int:
    """A usable stored tempo, or 0. Booleans and non-positive values are not tempos."""
    if isinstance(value, bool):
        return 0
    try:
        bpm = int(round(float(value)))
    except (TypeError, ValueError):
        return 0
    return bpm if bpm > 0 else 0


def _clamp(bpm: int) -> int:
    return max(_BPM_MIN, min(_BPM_MAX, int(bpm)))


def _mappings(*sources: Any) -> list[Mapping[str, Any]]:
    out: list[Mapping[str, Any]] = []
    for src in sources:
        if isinstance(src, Mapping):
            out.append(src)
            payload = src.get("payload")
            if isinstance(payload, Mapping):
                out.append(payload)
    return out


def _identity(rows: list[Mapping[str, Any]]) -> Mapping[str, Any]:
    for row in rows:
        ident = row.get("recording_identity")
        if isinstance(ident, Mapping) and ident:
            return ident
    return {}


def stored_project_tempo(*sources: Any) -> tuple[int, str]:
    """``(bpm, source)`` from the project's own stored data, or ``(0, "")`` when it stored none."""
    rows = _mappings(*sources)
    for row in rows:
        for field in ("session_bpm", "bpm"):
            bpm = _bpm(row.get(field))
            if bpm:
                return bpm, SOURCE_SESSION_BPM
    for row in rows:
        for field in _ROW_TEMPO_ALIASES:
            bpm = _bpm(row.get(field))
            if bpm:
                return bpm, SOURCE_STORED_FIELD
        settings = row.get("backing_settings")
        if isinstance(settings, Mapping):
            bpm = _bpm(settings.get("bpm"))
            if bpm:
                return bpm, SOURCE_STORED_FIELD
    bpm = _bpm(_identity(rows).get("bpm"))
    if bpm:
        return bpm, SOURCE_STORED_FIELD
    return 0, ""


def project_song_reference(*sources: Any) -> dict[str, str]:
    """The project's own song as its row names it: ``title`` and a Catalog ``pick_key`` if any."""
    rows = _mappings(*sources)
    ident = _identity(rows)
    title = _text(ident.get("song_source_name"))
    for row in rows:
        title = title or _text(row.get("song")) or _text(row.get("song_title"))
    pick = ""
    candidates = [ident.get("song_source_id")]
    for row in rows:
        ctx = row.get("activity_source_context")
        if isinstance(ctx, Mapping):
            candidates.append(ctx.get("source_id"))
            title = title or _text(ctx.get("song"))
    for cand in candidates:
        cand = _text(cand)
        if "\x1f" in cand and not cand.startswith(("custom", "composition", "creative")):
            pick = cand
            break
    return {"title": title, "pick_key": pick}


def _row_bpm(row: Mapping[str, Any]) -> int:
    ext = row.get("extensions") if isinstance(row.get("extensions"), Mapping) else {}
    return _bpm(row.get("bpm")) or _bpm(ext.get("default_bpm"))


def _norm_title(value: Any) -> str:
    return " ".join(_text(value).lower().split())


def catalog_song_bpm(session_state: Mapping[str, Any] | None, *, title: str = "", pick_key: str = "") -> int:
    """The Catalog record tempo of exactly the song named, or 0.

    Never the active song, never a "first song" fallback: an exact pick key (whose title, when
    the project names one, must agree), else a title that names one record only.
    """
    ss = session_state or {}
    catalog: Any = None
    for key in _PICKER_CATALOG_KEYS:
        try:
            raw = ss.get(key)
        except Exception:
            raw = None
        if isinstance(raw, Mapping) and raw:
            catalog = raw
            break
    if not isinstance(catalog, Mapping):
        return 0
    want = _norm_title(title)
    pick = _text(pick_key)
    if pick and "\x1f" in pick:
        genre, _, label = pick.partition("\x1f")
        labels = catalog.get(genre)
        row = labels.get(label) if isinstance(labels, Mapping) else None
        if isinstance(row, Mapping):
            row_title = _norm_title(row.get("title")) or _norm_title(label.split(" — ")[0])
            if not want or not row_title or row_title == want:
                return _row_bpm(row)
            return 0
    if not want:
        return 0
    found: set[int] = set()
    matches = 0
    for labels in catalog.values():
        if not isinstance(labels, Mapping):
            continue
        for label, row in labels.items():
            if not isinstance(row, Mapping):
                continue
            row_title = _norm_title(row.get("title")) or _norm_title(str(label).split(" — ")[0])
            if row_title == want:
                matches += 1
                found.add(_row_bpm(row))
    if matches and len(found) == 1:
        return next(iter(found))
    return 0


def resolve_project_tempo(
    session_state: Mapping[str, Any] | None,
    *sources: Any,
) -> dict[str, Any]:
    """``{"bpm", "source", "unknown"}`` for a project being loaded, from its own data only."""
    bpm, source = stored_project_tempo(*sources)
    if bpm:
        return {"bpm": _clamp(bpm), "source": source, "unknown": False}
    ref = project_song_reference(*sources)
    song_bpm = catalog_song_bpm(session_state, title=ref["title"], pick_key=ref["pick_key"])
    if song_bpm:
        return {"bpm": _clamp(song_bpm), "source": SOURCE_SONG_DEFAULT, "unknown": True}
    return {"bpm": NEUTRAL_PROJECT_BPM, "source": SOURCE_NEUTRAL_DEFAULT, "unknown": True}


def apply_loaded_project_tempo(session_state: Any, *sources: Any) -> dict[str, Any]:
    """Set the Multitrack tempo control for a project being loaded. Recorded layers are untouched."""
    resolved = resolve_project_tempo(session_state, *sources)
    clear_project_tempo_state(session_state)
    session_state["multitrack_bpm"] = int(resolved["bpm"])
    session_state[MT_PROJECT_TEMPO_SOURCE_KEY] = resolved["source"]
    if resolved["unknown"]:
        session_state[MT_PROJECT_TEMPO_UNKNOWN_KEY] = True
        session_state[MT_PROJECT_TEMPO_FALLBACK_KEY] = int(resolved["bpm"])
    return resolved


def clear_project_tempo_state(session_state: Any) -> None:
    """Forget the loaded project's tempo provenance (a fresh working session has none)."""
    for key in PROJECT_TEMPO_SESSION_KEYS:
        try:
            session_state.pop(key, None)
        except Exception:
            pass


def project_tempo_unknown(session_state: Mapping[str, Any] | None) -> bool:
    """True while the control still shows the stand-in tempo of a project that stored none.

    Moving the control to any other tempo is the musician setting it explicitly, which ends the
    unknown state for good (the flag is dropped by ``reconcile_project_tempo``).
    """
    ss = session_state or {}
    try:
        if not ss.get(MT_PROJECT_TEMPO_UNKNOWN_KEY):
            return False
        fallback = _bpm(ss.get(MT_PROJECT_TEMPO_FALLBACK_KEY))
        current = _bpm(ss.get("multitrack_bpm"))
    except Exception:
        return False
    return not current or not fallback or current == fallback


def reconcile_project_tempo(session_state: Any) -> bool:
    """Drop the unknown flag once the musician has set a tempo. Returns whether it is still unknown."""
    try:
        flagged = bool(session_state.get(MT_PROJECT_TEMPO_UNKNOWN_KEY))
    except Exception:
        return False
    if not flagged:
        return False
    if project_tempo_unknown(session_state):
        return True
    for key in (MT_PROJECT_TEMPO_UNKNOWN_KEY, MT_PROJECT_TEMPO_FALLBACK_KEY):
        try:
            session_state.pop(key, None)
        except Exception:
            pass
    try:
        session_state[MT_PROJECT_TEMPO_SOURCE_KEY] = "musician"
    except Exception:
        pass
    return False


def project_tempo_notice(session_state: Any) -> str:
    """The one-line Multitrack notice for a project whose tempo was never saved, or ``""``."""
    if not reconcile_project_tempo(session_state):
        return ""
    bpm = _bpm(session_state.get(MT_PROJECT_TEMPO_FALLBACK_KEY)) or _bpm(session_state.get("multitrack_bpm"))
    return (
        f"This older project has no saved tempo; using {bpm} BPM. Set the tempo to match your "
        "recording before re-recording or exporting."
    )


def project_tempo_for_save(session_state: Mapping[str, Any] | None) -> int | None:
    """The tempo a save may record for the working project, or ``None`` while it is unknown."""
    ss = session_state or {}
    if project_tempo_unknown(ss):
        return None
    return ss.get("multitrack_bpm") or ss.get("backing_track_bpm")


__all__ = [
    "MT_PROJECT_TEMPO_FALLBACK_KEY",
    "MT_PROJECT_TEMPO_SOURCE_KEY",
    "MT_PROJECT_TEMPO_UNKNOWN_KEY",
    "NEUTRAL_PROJECT_BPM",
    "PROJECT_TEMPO_SESSION_KEYS",
    "apply_loaded_project_tempo",
    "catalog_song_bpm",
    "clear_project_tempo_state",
    "project_song_reference",
    "project_tempo_for_save",
    "project_tempo_notice",
    "project_tempo_unknown",
    "reconcile_project_tempo",
    "resolve_project_tempo",
    "stored_project_tempo",
]
