"""Custom Progression Lab — builder, harmonic analysis, and practice exercises."""

from __future__ import annotations

import importlib.util
import copy
import re
import sys
from pathlib import Path
from typing import Any


def _load_music_theory():
    """Load music_theory (Streamlit Cloud may not have repo root on sys.path)."""
    try:
        from music_theory import semitone_distance as st_dist, transpose_chord as st_chord

        return st_dist, st_chord
    except ImportError:
        pass
    if "music_theory" in sys.modules:
        _mod = sys.modules["music_theory"]
        return _mod.semitone_distance, _mod.transpose_chord
    _path = Path(__file__).resolve().parent / "music_theory.py"
    if not _path.is_file():
        raise ImportError(f"music_theory.py not found next to {__file__}")
    _spec = importlib.util.spec_from_file_location("music_theory", str(_path))
    if _spec is None or _spec.loader is None:
        raise ImportError(f"Could not load music_theory from {_path}")
    _mod = importlib.util.module_from_spec(_spec)
    sys.modules["music_theory"] = _mod
    _spec.loader.exec_module(_mod)
    return _mod.semitone_distance, _mod.transpose_chord


semitone_distance, transpose_chord = _load_music_theory()

try:
    from music_theory import ENHARMONIC_MAJOR_KEYS, ENHARMONIC_MINOR_KEYS
except ImportError:
    ENHARMONIC_MAJOR_KEYS = [
        "C", "Db", "C#", "D", "Eb", "D#", "E", "F", "Gb", "F#", "G", "Ab", "G#", "A", "Bb", "A#", "B",
    ]
    ENHARMONIC_MINOR_KEYS = [
        "Cm", "Dbm", "C#m", "Dm", "D#m", "Ebm", "Em", "Fm", "Gbm", "F#m", "Gm", "G#m", "Abm", "Am", "A#m", "Bbm", "Bm",
    ]

from session_scoped import SessionDict
from creative_lab_text import (
    chord_quality,
    chord_root,
    first_matching_pattern,
    root_pc,
    roman_path,
    section_analysis_lines,
    NOTE_TO_PC,
)

try:
    from chord_subdivisions import (
        SUBDIVISION_SEPARATOR as _SUB_SEP,
        join_subdivisions as _join_subs,
        make_hit_token as _make_hit_token,
    )
except ImportError:  # streamlit cloud / partial path setups
    _SUB_SEP = "|"

    def _join_subs(parts):
        return _SUB_SEP.join(parts)

    def _make_hit_token(chord):
        return f"{chord}.hit"


try:
    from music_theory import is_no_chord_token as _is_no_chord_token
except ImportError:
    def _is_no_chord_token(chord):
        if chord is None:
            return False
        cleaned = str(chord).strip().replace(" ", "").upper()
        return cleaned in {"N.C.", "NC", "N.C", "N/C", "(N.C.)", "TACET", "—", "-"}

CPL_SAVED_KEY = "cpl_saved_progressions"
CPL_ACTIVE_KEY = "cpl_active_progression"
CPL_LAST_DISPLAY_KEY = "cpl_last_display_key"
PENDING_CPL_ORIGINAL_KEY = "_pending_cpl_original_key"
CPL_ORIGINAL_KEY_COMMIT = "_cpl_original_key_commit"
PENDING_CPL_TITLE = "_pending_cpl_title"
CPL_TITLE_COMMIT = "_cpl_title_commit"
# Which song the pending/commit title + Original Key tokens were written for. A token written for another
# song (the previous one) must never be applied to this draft.
CPL_COMMIT_OWNER_ID_KEY = "_cpl_commit_owner_id"
# Same literal as songs.music_source.EXPLICIT_CUSTOM_APPLIED_PICK_KEY: the Custom song the user explicitly installed (Load
# selected, demo charts, New song, a Songs row). A later RESTORE of a persisted pick for a different song must not undo it.
CPL_EXPLICIT_APPLIED_PICK_KEY = "_explicit_custom_applied_pick"
# The song id for which the USER deliberately changed the Original Key / the title in this edit.
CPL_EXPLICIT_KEY_EDIT_ID_KEY = "_cpl_explicit_key_edit_id"
CPL_EXPLICIT_RENAME_ID_KEY = "_cpl_explicit_rename_id"
CPL_TITLE_MOUNTED_KEY = "_cpl_title_mounted_this_run"
PENDING_CPL_OPEN_BACKING = "_pending_cpl_open_backing"
_GENERIC_CPL_TITLES = frozenset({"", "My Progression", "My progression"})
CPL_QUICK_ORIGINAL_MAJORS: tuple[str, ...] = ("C", "D", "Eb", "E", "F", "G", "A", "Bb")
_REMOUNT_ORIGINAL_KEYS = {"", "C", "C major"}

# What the Original Key selectbox was last given, and for which draft: {"id": …, "value": …}.
# Written only where this module deliberately seeds the widget or accepts a person's choice.
# A value sitting in ``cpl_original_key`` without a matching stamp is Streamlit republishing
# a widget that is still mounted from the PREVIOUS song. That is how the old song's Original
# Key used to land on a brand-new draft: ``apply_cpl_session_progression`` advances the owner
# id to the new draft first, so an id comparison alone called the stale value "ours".
CPL_ORIGINAL_KEY_WIDGET_STAMP = "_cpl_original_key_widget_stamp"

# The Original Key the box was showing for the song we just left: {"id": <the NEW
# draft>, "value": <that key>}. A still-mounted selectbox republishes its frontend value
# when the script re-runs, AFTER everything done before the widgets draw - measured: the
# New-song path already re-seeds cpl_original_key to C, and the browser still showed the
# previous song's key. Refusing a value takes BOTH this record and a stamp mismatch, so
# only that one value is ever rejected and the ordinary "copy the widgets into the draft"
# contract is left alone.
CPL_ORIGINAL_KEY_OUTGOING = "_cpl_original_key_outgoing"

# Was ``cpl_original_key`` already in session_state when this run reached the pre-mount hook
# (cpl_page_ui calls apply_pending_custom_original_key immediately before the selectbox)?
# If it was, the selectbox stayed mounted across the rerun and kept its value, so an
# ``on_change`` during this run is a person choosing something. If it was not, the widget is
# mounting fresh and Streamlit's own on_change to the default C is a mount artefact.
# This is what lets an explicit choice of C major be honoured while the genuine remount-to-C
# case stays protected. Previously the two were indistinguishable, so C was simply distrusted
# and the musician could not select C major from the selectbox at all.
CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE = "_cpl_original_key_widget_was_live"

# Commit sources that represent a deliberate human action on the Original Key.
CPL_EXPLICIT_KEY_SOURCES = frozenset({"chip", "user_widget"})

# The Original Key a person deliberately chose for a given draft: {'id': <draft>,
# 'value': <key>}. C major needs its own record because C is also the value a remounting
# selectbox publishes by itself, so 'the draft says C' cannot tell a deliberate C major
# apart from a draft whose key was never set. Measured (provenance trace, 2026-12-04):
# the app shell's 'heal remount-locked live CPL blob' step reads a C draft as unset and
# rewrites it from whatever the Original Key box currently shows - which, straight after
# New song, is still the previous song's key, and the rewrite transposes the chart. Every
# other key was immune because only C is considered healable, which is exactly why C was
# the one key a musician could not choose.
CPL_ORIGINAL_KEY_USER_CHOICE = '_cpl_original_key_user_choice'

# Dedicated Streamlit selectbox key for Custom-page Practice Key.
# Must NOT share ``display_key``: global hydrate/prime writers remount React Aria
# when they assign session_state["display_key"], swallowing Custom PK clicks.
CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET = "custom_workspace_practice_key"
PENDING_CUSTOM_WORKSPACE_PRACTICE_KEY = "_pending_custom_workspace_practice_key"
CPL_PRESETS_KEY_WIDGET = "cpl_presets_key"
CPL_PRESETS_SEEDED_FROM_KEY = "_cpl_presets_seeded_from"

CPL_SECTION_NAMES: list[str] = [
    "Intro",
    "Verse",
    "Pre-Chorus",
    "Chorus",
    "Bridge",
    "Solo",
    "Outro",
    "Full Song",
]

CPL_EDITABLE_SECTIONS: list[str] = [n for n in CPL_SECTION_NAMES if n != "Full Song"]

CPL_PRESET_NAMES: list[str] = [
    "ii–V–I",
    "I–V–vi–IV",
    "Bossa cadence",
    "Jazz turnaround",
    "Neo soul",
]


def empty_cpl_sections() -> dict[str, list]:
    """All form sections, each starting with no chords."""
    return {name: [] for name in CPL_EDITABLE_SECTIONS}


def ensure_all_cpl_sections(sections: dict | None) -> dict[str, list]:
    """Guarantee every form section exists (empty list if missing). Drop stray keys."""
    raw = sections or {}
    base: dict[str, list] = {}
    for name in CPL_EDITABLE_SECTIONS:
        base[name] = [dict(entry) for entry in (raw.get(name) or [])]
    return base


def section_is_empty(entries: list | None) -> bool:
    if not entries:
        return True
    for entry in entries:
        if normalize_chord_symbol(entry.get("chord", "")):
            return False
    return True


def progression_is_empty(sections: dict | None) -> bool:
    return all(section_is_empty((sections or {}).get(name)) for name in CPL_EDITABLE_SECTIONS)


def default_active_progression():
    return {
        "name": "My Progression",
        "original_key_center": "C",
        "original_sections": empty_cpl_sections(),
        "progression_style": "Pop",
        "user_locked_home_key": False,
        "time_signature": "4/4",
        "bpm": 100,
        "groove_style": "Auto",
        "loops": 2,
    }


def deep_copy_sections(sections):
    return {
        name: [dict(entry) for entry in entries]
        for name, entries in (sections or {}).items()
    }


def ensure_original_structure(active):
    """Migrate legacy active dicts to original_sections + original_key_center."""
    if not active:
        return default_active_progression()
    if not active.get("original_sections"):
        legacy = active.get("sections")
        active["original_sections"] = (
            ensure_all_cpl_sections(legacy) if legacy else empty_cpl_sections()
        )
    else:
        active["original_sections"] = ensure_all_cpl_sections(active["original_sections"])
    if not active.get("original_key_center"):
        active["original_key_center"] = active.get("key_center", "C")
    if "lyrics_by_section" not in active:
        active["lyrics_by_section"] = {}
    active.pop("sections", None)
    active.pop("key_center", None)
    return active


def transpose_section_entries(entries, from_key, to_key):
    steps = semitone_distance(from_key, to_key)
    if steps == 0:
        return [dict(entry) for entry in entries or []]
    out = []
    for entry in entries or []:
        if is_repeat_entry(entry):
            out.append(
                {
                    "repeat": True,
                    "bars": max(1, int(entry.get("bars", 1) or 1)),
                }
            )
            continue
        chord = normalize_chord_symbol(entry.get("chord", ""))
        if not chord or chord == "%":
            continue
        out.append(
            {
                "chord": transpose_chord(chord, steps, reference_key=to_key),
                "bars": max(1, int(entry.get("bars", 1) or 1)),
            }
        )
    return out


def transpose_lab_sections(sections, from_key, to_key):
    return {
        name: transpose_section_entries(entries, from_key, to_key)
        for name, entries in (sections or {}).items()
    }


def normalize_chord_symbol(text):
    raw = str(text or "").strip()
    if not raw:
        return ""
    if raw == "%":
        return "%"
    head = raw.split("/", 1)[0].strip()
    if len(head) < 1:
        return ""
    return raw


def is_repeat_entry(entry: dict | None) -> bool:
    if not entry:
        return False
    if entry.get("repeat"):
        return True
    return str(entry.get("chord", "")).strip() == "%"


def expand_entries_to_display_slots(entries: list[dict] | None) -> list[tuple[str, str]]:
    """Per bar: (display_symbol, sounding_chord). Display may be % for repeats."""
    slots: list[tuple[str, str]] = []
    last = ""
    for entry in entries or []:
        if is_repeat_entry(entry):
            display = "%"
            sound = last
        else:
            sound = normalize_chord_symbol(entry.get("chord", ""))
            if sound and sound != "%":
                last = sound
            display = sound
        if not sound:
            continue
        bars = max(1, int(entry.get("bars", 1) or 1))
        for _ in range(bars):
            slots.append((display, sound))
    return slots


def expand_entries_to_chords(entries: list[dict] | None) -> list[str]:
    """Resolved chords for backing track (repeat → previous chord)."""
    return [s for _d, s in expand_entries_to_display_slots(entries) if s]


def weighted_chords_from_sections(sections):
    """Expand section entries to (chord, bar_weight) pairs in form order."""
    weighted = []
    for _name, entries in (sections or {}).items():
        for chord in expand_entries_to_chords(entries):
            weighted.append((chord, 1))
    return weighted


def _spell_tonic_pc(pc: int, roots_seen: set[str]) -> str:
    """Pick a spelling seen in the chart when possible."""
    for name in sorted(roots_seen, key=len, reverse=True):
        if NOTE_TO_PC.get(chord_root(name)) == pc:
            return chord_root(name)
    defaults = {
        0: "C",
        1: "Db",
        2: "D",
        3: "Eb",
        4: "E",
        5: "F",
        6: "F#",
        7: "G",
        8: "Ab",
        9: "A",
        10: "Bb",
        11: "B",
    }
    return defaults.get(pc % 12, "C")


def _key_label(key_name: str, mode: str) -> str:
    if mode == "minor":
        base = chord_root(str(key_name).rstrip("m"))
        return f"{base} minor"
    return f"{chord_root(key_name)} major"


def _storage_key_name(key_name: str, mode: str) -> str:
    base = chord_root(str(key_name).rstrip("m"))
    return f"{base}m" if mode == "minor" else base


def _is_dominant(q: str) -> bool:
    return "dominant" in q


def _is_major_tonic(q: str) -> bool:
    return q in ("major", "major seventh")


def _is_minor_tonic(q: str) -> bool:
    return q in ("minor", "minor seventh")


def _score_key_candidate(tonic_pc: int, mode: str, weighted_chords: list[tuple[str, int]]) -> tuple[float, list[str]]:
    """Score how well chords fit a tonal center using function, cadence, and placement."""
    score = 0.0
    reasons: list[str] = []
    n = len(weighted_chords)
    if not n:
        return 0.0, reasons

    for idx, (ch, bars) in enumerate(weighted_chords):
        root = root_pc(ch)
        if root is None:
            continue
        rel = (root - tonic_pc) % 12
        q = chord_quality(ch)
        w = float(bars)
        if idx == n - 1:
            w *= 2.8
        elif idx == n - 2:
            w *= 1.35

        if mode == "major":
            role = {
                0: 3.8 if _is_major_tonic(q) else 2.6,
                2: 1.6,
                4: 1.0,
                5: 2.1,
                7: 3.2 if _is_dominant(q) else 2.1,
                9: 2.1,
                10: 1.2,
            }.get(rel, 0.25)
        else:
            role = {
                0: 3.8 if _is_minor_tonic(q) else 2.6,
                2: 0.7,
                3: 1.8 if _is_major_tonic(q) else 1.0,
                5: 2.1,
                7: 3.0 if _is_dominant(q) else 2.0,
                8: 1.0,
                10: 2.0,
            }.get(rel, 0.25)
        score += role * w

    for idx in range(n - 1):
        ch_a, w_a = weighted_chords[idx]
        ch_b, w_b = weighted_chords[idx + 1]
        ra, rb = root_pc(ch_a), root_pc(ch_b)
        if ra is None or rb is None:
            continue
        qa, qb = chord_quality(ch_a), chord_quality(ch_b)
        rel_a = (ra - tonic_pc) % 12
        rel_b = (rb - tonic_pc) % 12

        if rel_a == 7 and rel_b == 0:
            bonus = 5.5 * w_b
            if mode == "major" and (_is_major_tonic(qb) or _is_minor_tonic(qb)):
                score += bonus if _is_major_tonic(qb) else bonus * 0.92
                reasons.append(f"dominant-to-tonic: {ch_a} -> {ch_b}")
            elif mode == "minor" and _is_minor_tonic(qb):
                score += bonus * 0.85
                reasons.append(f"V-i cadence: {ch_a} -> {ch_b}")

        if idx + 2 < n:
            ch_c, w_c = weighted_chords[idx + 2]
            rc = root_pc(ch_c)
            if rc is None:
                continue
            rel_c = (rc - tonic_pc) % 12
            if mode == "major" and rel_a == 2 and rel_b == 7 and rel_c == 0:
                score += 6.0 * w_c
                reasons.append(f"ii-V-I: {ch_a} -> {ch_b} -> {ch_c}")

    fifth_moves = 0
    for idx in range(n - 1):
        r1 = root_pc(weighted_chords[idx][0])
        r2 = root_pc(weighted_chords[idx + 1][0])
        if r1 is not None and r2 is not None and (r1 - r2) % 12 == 7:
            fifth_moves += 1
    if fifth_moves >= 2:
        score += 1.8 * fifth_moves
        reasons.append("circle-of-fifths root motion")

    last_ch, last_w = weighted_chords[-1]
    lr = root_pc(last_ch)
    lq = chord_quality(last_ch)
    if lr is not None:
        rel_last = (lr - tonic_pc) % 12
        if mode == "major" and rel_last == 0 and _is_major_tonic(lq):
            score += 4.0 * last_w
            reasons.append(f"final tonic rest on {last_ch}")
        elif mode == "minor" and rel_last == 0 and _is_minor_tonic(lq):
            score += 4.0 * last_w
            reasons.append(f"final tonic rest on {last_ch}")

    return score, reasons


def analyze_tonal_center(sections, user_home_key: str | None = None) -> dict:
    """Harmonic-function key analysis with confidence and relative-key hints."""
    weighted = weighted_chords_from_sections(sections)
    chords = [ch for ch, _w in weighted]
    roots_seen = {chord_root(ch) for ch in chords if chord_root(ch)}

    empty = {
        "primary_key": user_home_key or "C",
        "primary_mode": "major",
        "primary_label": user_home_key or "C major",
        "storage_key": user_home_key or "C",
        "confidence_label": "low",
        "confidence_score": 0.0,
        "alternate_key": None,
        "alternate_mode": None,
        "alternate_label": None,
        "summary": "Add chords to analyze the tonal center.",
        "reasons": [],
        "roman": "",
    }
    if not weighted:
        return empty

    candidates: list[tuple[float, int, str, list[str]]] = []
    for tonic_pc in range(12):
        for mode in ("major", "minor"):
            s, reasons = _score_key_candidate(tonic_pc, mode, weighted)
            candidates.append((s, tonic_pc, mode, reasons))

    candidates.sort(key=lambda row: row[0], reverse=True)
    best_score, best_pc, best_mode, best_reasons = candidates[0]
    second_score = candidates[1][0] if len(candidates) > 1 else 0.0

    primary_name = _spell_tonic_pc(best_pc, roots_seen)
    storage_key = _storage_key_name(primary_name, best_mode)
    primary_label = _key_label(primary_name, best_mode)

    gap = best_score - second_score
    if best_score < 4.0:
        confidence_label = "low"
        confidence_score = min(0.35, best_score / 12.0)
    elif gap < 2.5:
        confidence_label = "medium"
        confidence_score = min(0.75, 0.45 + gap / 10.0)
    else:
        confidence_label = "high"
        confidence_score = min(0.98, 0.55 + gap / 12.0)

    alternate_key = None
    alternate_mode = None
    alternate_label = None
    if len(candidates) > 1 and second_score >= best_score * 0.72:
        _s2, pc2, mode2, _r2 = candidates[1]
        alt_name = _spell_tonic_pc(pc2, roots_seen)
        alternate_key = _storage_key_name(alt_name, mode2)
        alternate_mode = mode2
        alternate_label = _key_label(alt_name, mode2)

    if best_mode == "major":
        rel_pc = (best_pc + 9) % 12
        rel_name = _spell_tonic_pc(rel_pc, roots_seen)
        rel_label = _key_label(rel_name, "minor")
        if alternate_label is None or alternate_label != rel_label:
            alternate_key = alternate_key or _storage_key_name(rel_name, "minor")
            alternate_mode = alternate_mode or "minor"
            alternate_label = alternate_label or rel_label
    else:
        rel_pc = (best_pc + 3) % 12
        rel_name = _spell_tonic_pc(rel_pc, roots_seen)
        rel_label = _key_label(rel_name, "major")
        if alternate_label is None or alternate_label != rel_label:
            alternate_key = alternate_key or rel_name
            alternate_mode = alternate_mode or "major"
            alternate_label = alternate_label or rel_label

    roman = roman_path(chords, storage_key, limit=12)
    summary_parts = [f"Likely tonal center: **{primary_label}**"]
    if confidence_label != "high":
        summary_parts[0] = f"Likely tonal center ({confidence_label} confidence): **{primary_label}**"
    if alternate_label and alternate_label != primary_label:
        summary_parts.append(f"relative / alternate: **{alternate_label}**")

    return {
        "primary_key": primary_name,
        "primary_mode": best_mode,
        "primary_label": primary_label,
        "storage_key": storage_key,
        "confidence_label": confidence_label,
        "confidence_score": round(confidence_score, 3),
        "alternate_key": alternate_key,
        "alternate_mode": alternate_mode,
        "alternate_label": alternate_label,
        "summary": " · ".join(summary_parts),
        "reasons": list(dict.fromkeys(best_reasons))[:5],
        "roman": roman,
        "chords_count": len(chords),
    }


def written_home_key(active) -> str:
    """Written / home key = tonal center of the stored progression (unless manually locked)."""
    active = ensure_original_structure(active)
    if active.get("user_locked_home_key") and active.get("original_key_center"):
        return active.get("original_key_center", "C")
    sections = active.get("original_sections") or {}
    analysis = analyze_tonal_center(sections)
    if analysis.get("chords_count", 0) >= 2 and analysis.get("confidence_score", 0) >= 0.35:
        return analysis.get("storage_key", active.get("original_key_center", "C"))
    return active.get("original_key_center", "C")


def sync_written_home_key(active, *, min_confidence: float = 0.35) -> dict:
    """Record inferred tonal center. Never overwrite the user's Original Key."""
    active = ensure_original_structure(active)
    if active.get("user_locked_home_key") and active.get("original_key_center"):
        active.pop("home_key_uncertain", None)
        return active
    sections = active.get("original_sections") or {}
    analysis = analyze_tonal_center(sections)
    if analysis.get("chords_count", 0) < 2:
        return active
    if analysis.get("confidence_score", 0) < min_confidence:
        active["home_key_uncertain"] = True
        return active
    detected = analysis.get("storage_key")
    if detected:
        active["inferred_home_key"] = detected
        active["tonal_center_inferred"] = True
        # User Original Key stays authoritative. Analysis may suggest, not replace.
        if not active.get("original_key_center"):
            active["original_key_center"] = detected
    active.pop("home_key_uncertain", None)
    return active


def display_sections_for_key(active, display_key):
    active = ensure_original_structure(active)
    home = written_home_key(active)
    original = active.get("original_sections") or {}
    return transpose_lab_sections(original, home, display_key)


def cpl_workspace_practice_key(session_state: dict, active: dict | None = None) -> str:
    """Current Practice / Concert Key for Custom workspace projection + builder.

    Prefer the dedicated Custom Practice Key widget / sticky for this Custom identity.
    Never prefer a stale global ``display_key`` from a prior Custom/Catalog song — that
    is what produced C/G clicks storing Bb/F after a previous D→C offset.
    """
    active = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    home = cpl_draft_written_key(active) if isinstance(active, dict) else "C"
    # 0) Force-home after New song / identity install outranks a stale dedicated widget
    # from the previous Custom song (widgets may still be locked from the prior run).
    force_home = str(session_state.get("_cpl_force_pk_to_home") or "").strip()
    if force_home:
        return force_home
    # 1) Dedicated Custom-page Practice Key widget (authoritative while on Custom).
    dedicated = str(session_state.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET) or "").strip()
    page = str(session_state.get("studio_page") or "").strip().lower()
    sticky = ""
    try:
        from songs.music_source import custom_pick_key_for
        from songs.practice_key_state import get_practice_concert_key

        if isinstance(active, dict):
            pick = custom_pick_key_for(active)
            sticky = str(get_practice_concert_key(session_state, pick) or "").strip()
    except ImportError:
        sticky = ""
    if dedicated and page == "custom":
        _pick, catalog_token = _catalog_practice_key_token(session_state)
        if _token_is_catalog_bleed(
            dedicated,
            catalog_token=catalog_token,
            custom_home=home,
            custom_sticky=sticky,
        ):
            dedicated = ""
    if dedicated:
        return dedicated
    pending = str(session_state.get(PENDING_CUSTOM_WORKSPACE_PRACTICE_KEY) or "").strip()
    if pending:
        return pending
    # 2) Per-source sticky for this Custom pick.
    if sticky:
        return sticky
    # 3) Original Key of the current Custom song (identity = no transpose).
    # On the Custom page never fall through to Catalog Global Active display_key
    # (Shape B minor must not become Trial Song's Practice Key).
    page = str(session_state.get("studio_page") or "").strip().lower()
    if home and page == "custom":
        return home
    if home:
        return home
    # 4) Last resort: shared display_key (Catalog/Custom may share this off Custom page).
    try:
        from progression_helpers import session_display_key

        live = str(session_display_key(session_state) or "").strip()
    except ImportError:
        live = str(session_state.get("display_key") or session_state.get("concert_key") or "").strip()
    return live or "C"


def practice_chord_to_original_key(chord: str, practice_key: str, original_key: str) -> str:
    """Project a Practice-Key chord symbol back into Original-Key storage spelling."""
    symbol = normalize_chord_symbol(chord) or str(chord or "").strip()
    if not symbol:
        return ""
    pk = str(practice_key or "").strip() or "C"
    ok = str(original_key or "").strip() or "C"
    if pk == ok:
        return symbol
    entries = transpose_section_entries([{"chord": symbol, "bars": 1}], pk, ok)
    if not entries:
        return symbol
    return normalize_chord_symbol(entries[0].get("chord", "")) or symbol


def practice_entries_to_original_key(
    entries: list[dict],
    practice_key: str,
    original_key: str,
) -> list[dict]:
    """Store Practice-Key builder/preset entries as Original-Key canonical chords."""
    pk = str(practice_key or "").strip() or "C"
    ok = str(original_key or "").strip() or "C"
    if pk == ok:
        return deep_copy_sections({"_": list(entries or [])}).get("_") or list(entries or [])
    return transpose_section_entries(list(entries or []), pk, ok)


def custom_active_owns_sidebar_practice_key(session: dict) -> bool:
    """True when Custom Global Active owns the left-panel Practice Key widget.

    Custom page always uses the dedicated Custom widget. Songs / Practice /
    Creative must too while Custom is Global Active — sharing ``display_key``
    lets catalog hydrate swallow Custom PK clicks (Trial C reset to D).
    """
    page = str((session or {}).get("studio_page") or "").strip().lower()
    if page == "custom":
        return True
    if page not in {"creative", "picker", "songs", "practice"}:
        return False
    try:
        from songs.music_source import custom_progression_is_active, is_custom_progression

        return bool(custom_progression_is_active(session) or is_custom_progression(session))
    except ImportError:
        return False


def _catalog_practice_key_token(session: dict) -> tuple[str, str]:
    """Catalog Global Active pick + its Practice Key (empty when Custom owns GA).

    Do not treat live ``display_key`` as Catalog once the Custom page overlay is on —
    that live token is the Custom workspace PK (e.g. Trial E).
    """
    pick = ""
    token = ""
    try:
        from songs.practice_key_state import get_practice_concert_key, resolve_practice_source_pick

        pick = str(resolve_practice_source_pick(session) or "").strip()
        if pick.startswith("custom::"):
            return "", ""
        if pick:
            token = str(get_practice_concert_key(session, pick) or "").strip()
    except ImportError:
        pick = ""
        token = ""
    if pick.startswith("custom::"):
        return "", ""
    if not token and pick and not session.get("_custom_page_sidebar_overlay"):
        token = str(session.get("display_key") or session.get("concert_key") or "").strip()
    return pick, token


def _token_is_catalog_bleed(
    token: str,
    *,
    catalog_token: str,
    custom_home: str,
    custom_sticky: str,
) -> bool:
    """True when ``token`` is the Catalog PK and not this Custom song's home/sticky."""
    tok = str(token or "").strip()
    cat = str(catalog_token or "").strip()
    if not tok or not cat:
        return False
    if tok == str(custom_sticky or "").strip() or tok == str(custom_home or "").strip():
        return False
    return tok == cat


def seed_cpl_presets_key_widget(session_state: dict, practice_key: str, *, song_sig: str = "") -> str:
    """Seed the Presets construction key once per song. Never writes song Practice Key.

    Changing Presets key later must not follow (or overwrite) the song Practice Key.
    """
    pk = str(practice_key or "").strip() or "C"
    sig = str(song_sig or "").strip()
    last_sig = str(session_state.get("_cpl_presets_song_sig") or "").strip()
    if sig and last_sig != sig:
        session_state[CPL_PRESETS_KEY_WIDGET] = pk
        session_state[CPL_PRESETS_SEEDED_FROM_KEY] = pk
        session_state["_cpl_presets_song_sig"] = sig
    elif CPL_PRESETS_KEY_WIDGET not in session_state:
        session_state[CPL_PRESETS_KEY_WIDGET] = pk
        session_state[CPL_PRESETS_SEEDED_FROM_KEY] = pk
        if sig:
            session_state["_cpl_presets_song_sig"] = sig
    return str(session_state.get(CPL_PRESETS_KEY_WIDGET) or pk).strip() or pk


def _custom_workspace_may_project_global_key(session: dict) -> bool:
    """Only the active Custom song (or an unowned workspace) owns global keys."""
    from songs.music_source import (
        ACTIVE_CUSTOM_SNAPSHOT_KEY, custom_pick_key_for, custom_progression_is_active, is_custom_progression)

    # The editor may hold ANOTHER saved song than the active Custom one: that draft keeps to its own widget and never
    # moves the active song's Practice Key (owner 2026-12-17).
    _snap, _draft = session.get(ACTIVE_CUSTOM_SNAPSHOT_KEY), session.get(CPL_ACTIVE_KEY)
    if (isinstance(_snap, dict) and _snap and isinstance(_draft, dict) and _draft
            and custom_pick_key_for(_draft) != custom_pick_key_for(_snap)):
        return False
    if custom_progression_is_active(session) or is_custom_progression(session):
        return True
    # Standalone/new workspaces have no external song to preserve. A Custom
    # preview under Catalog or Composition must stay on its dedicated widget.
    return not any(session.get(k) for k in (
        "active_catalog_pick_key", "selected_song", "active_music_source", "active_song_state"
    ))


def sync_custom_workspace_practice_key(
    session_state: dict,
    *,
    practice_key: str,
    active: dict | None = None,
    source: str = "custom_workspace",
) -> str:
    """Set sidebar Practice Key for the current Custom identity (does not rewrite Original Key)."""
    token = str(practice_key or "").strip() or "C"
    project_global = _custom_workspace_may_project_global_key(session_state)
    active = ensure_original_structure(active or session_state.get(CPL_ACTIVE_KEY) or {})
    session_state[CPL_LAST_DISPLAY_KEY] = token
    session_state["_cpl_editing_display_key"] = token
    # Dedicated widget: assign only before sidebar selectbox; otherwise queue pending
    # for prepare_custom_workspace_sidebar_display_key on the next run.
    try:
        from session_widget_safe import (
            PENDING_CUSTOM_WORKSPACE_PRACTICE_KEY as _PENDING_CUSTOM_PK,
            safe_assign_display_key,
            safe_session_assign,
            widgets_likely_instantiated,
        )

        locked = widgets_likely_instantiated(session_state)
        if locked:
            # Only defer when the live selectbox value still differs. If prepare
            # already seeded the widget this run (Original Key change), do not
            # leave a stale pending that would wipe a later Practice Key click.
            current = str(
                session_state.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET) or ""
            ).strip()
            if current != token:
                session_state[_PENDING_CUSTOM_PK] = token
            else:
                session_state.pop(_PENDING_CUSTOM_PK, None)
        else:
            session_state.pop(_PENDING_CUSTOM_PK, None)
            safe_session_assign(
                session_state,
                CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET,
                token,
                widget_safe=True,
            )
        if project_global:
            safe_assign_display_key(session_state, token, widget_safe=True, st_like=None)
    except ImportError:
        session_state[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = token
        if project_global:
            session_state["display_key"] = token
            session_state["concert_key"] = token
            session_state["_pending_display_key"] = token
    try:
        from songs.music_source import custom_pick_key_for
        from songs.practice_key_state import mark_practice_key_user_override, set_practice_concert_key

        pick = custom_pick_key_for(active)
        set_practice_concert_key(session_state, token, pick_key=pick, allow_restore_original=True)
        home = str(
            (active or {}).get("original_key_center")
            or session_state.get("custom_home_key")
            or ""
        ).strip()
        if token and home and token != home:
            mark_practice_key_user_override(session_state, pick)
            try:
                from source_session_state import mirror_custom_practice_key_aliases

                mirror_custom_practice_key_aliases(
                    session_state, token, primary_pick=pick
                )
            except Exception:
                # Still mirror LAST_CUSTOM pick when the helper is unavailable.
                try:
                    from songs.music_source import LAST_CUSTOM_STATE_KEY

                    snap = session_state.get(LAST_CUSTOM_STATE_KEY)
                    lc = (
                        str((snap or {}).get("pick_key") or "").strip()
                        if isinstance(snap, dict)
                        else ""
                    )
                    if lc.startswith("custom::") and lc != pick:
                        mark_practice_key_user_override(session_state, lc)
                        set_practice_concert_key(
                            session_state,
                            token,
                            pick_key=lc,
                            allow_restore_original=True,
                        )
                except Exception:
                    pass
    except ImportError:
        pass
    try:
        session_state["display_key_change_source"] = source
    except Exception:
        pass
    return token


def _normalize_cpl_key_token(token: str) -> str:
    """Collapse 'D major' / 'F# minor' labels to raw CPL option tokens ('D', 'F#m')."""
    raw = str(token or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    if low.endswith(" major"):
        return raw[: -len(" major")].strip()
    if low.endswith(" minor"):
        root = raw[: -len(" minor")].strip()
        if root and not root.lower().endswith("m"):
            return f"{root}m"
        return root
    return raw


def _show_active_custom_practice_key(
    st: Any, session: dict[str, Any], active: dict, pick_key: str, *, original_key_recovered: bool = False
) -> list[str]:
    """The Practice Key control of the ACTIVE Custom song: shows its saved key (else its Original Key).

    Read-only. Every explicit change saves the song's key itself before this runs, so values left in this control,
    in the editor or by a Creative visit are never taken for the musician's choice.
    """
    from songs.key_state import PENDING_DISPLAY_KEY, _apply_display_key_before_widget, display_key_options
    from songs.practice_key_state import get_practice_concert_key

    home = _normalize_cpl_key_token(cpl_draft_written_key(active)) or "C"
    if original_key_recovered:
        # The musician's Original Key arrived with this run (it was not saved on the song yet): it starts at that key.
        sync_custom_workspace_practice_key(session, practice_key=home, active=active, source="cpl_original_key_choice")
    for key in (PENDING_CUSTOM_WORKSPACE_PRACTICE_KEY, "_cpl_force_pk_to_home"):
        session.pop(key, None)
    selected = str(get_practice_concert_key(session, pick_key, default="") or "").strip() or home
    options = list(display_key_options(home) or [home])
    if selected not in options:
        options = [selected] + options
    session[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = selected
    session[CPL_LAST_DISPLAY_KEY] = selected
    if _custom_workspace_may_project_global_key(session):
        session["display_key"] = selected
        session["concert_key"] = selected
        session[PENDING_DISPLAY_KEY] = selected
        try:
            _apply_display_key_before_widget(st, selected, source="custom_workspace_sidebar")
        except Exception:
            pass
    return options


def prepare_custom_workspace_sidebar_display_key(st: Any, session: dict[str, Any]) -> list[str]:
    """Sidebar Practice Key family + value while the Custom page owns the workspace.

    Uses the Custom song Original Key for option mode (major/minor family) so choosing
    Original Key = D is not coerced back to a catalog minor sticky (e.g. Bm).
    Does not rewrite ``original_key_center``.

    Custom page renders Practice Key on ``CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET``, not
    ``display_key``, so global hydrate/prime writers cannot remount the select.
    """
    from songs.key_state import (
        PENDING_DISPLAY_KEY,
        display_key_options,
    )

    # Custom page workspace owner is LAST/CURRENT Custom — hydrate before PK seed
    # so Shape Global Active cannot fill an empty My Progression shell.
    try:
        from songs.music_source import install_last_custom_into_live_cpl

        install_last_custom_into_live_cpl(
            session, reset_practice_key_to_original=False
        )
    except ImportError:
        pass

    active = ensure_original_structure(session.get(CPL_ACTIVE_KEY) or default_active_progression())
    stored_home = cpl_draft_written_key(active)
    widget_home_raw = str(session.get("cpl_original_key") or "").strip()
    widget_home = _normalize_cpl_key_token(widget_home_raw) or widget_home_raw
    stored_home_n = _normalize_cpl_key_token(stored_home) or stored_home
    remount_orig = {"", "C", "C major"}
    # A leftover "C" from the empty draft is not this song's Original Key unless the musician picked it.
    if widget_home in remount_orig and stored_home_n not in remount_orig and not session.get(CPL_ORIGINAL_KEY_USER_CHOICE):
        widget_home = widget_home_raw = ""
    committed_from_widget = False
    if widget_home and widget_home not in remount_orig and stored_home_n in remount_orig:
        active = commit_user_original_key(
            session,
            widget_home_raw or widget_home,
            active=active,
            source="pending",
            assign_widget=False,
        )
        stored_home = cpl_draft_written_key(active)
        stored_home_n = _normalize_cpl_key_token(stored_home) or stored_home
        committed_from_widget = True
    home = widget_home or stored_home_n
    pending_custom = session.pop(PENDING_CUSTOM_WORKSPACE_PRACTICE_KEY, None)
    pending_custom_s = (
        str(pending_custom or "").strip() if pending_custom is not None else ""
    )
    identity_changed = False
    sticky = ""
    pick_key = ""
    try:
        from songs.music_source import custom_pick_key_for
        from songs.practice_key_state import get_practice_concert_key

        pick_key = custom_pick_key_for(active)
        sticky = str(get_practice_concert_key(session, pick_key) or "").strip()
        owner_pick = str(session.get("_custom_pk_widget_owner_pick") or "").strip()
        identity_changed = owner_pick != pick_key
        if identity_changed:
            session["_custom_pk_widget_owner_pick"] = pick_key
    except ImportError:
        sticky = ""
        pick_key = ""
        identity_changed = False
    # Prefer dedicated Custom widget. Only fall back to global display_key when
    # Custom is Global Active — otherwise Shape/catalog live PK must not seed the
    # Custom workspace (reverse isolation: Shape F must not appear as Trial PK).
    custom_is_ga = False
    try:
        from songs.music_source import custom_progression_is_active, is_custom_progression

        custom_is_ga = bool(
            custom_progression_is_active(session) or is_custom_progression(session)
        )
    except ImportError:
        custom_is_ga = False
    if custom_is_ga:
        try:
            # The editor holds a different saved song than the active one: the live key is the active song's, not this song's.
            from songs.music_source import active_custom_progression, custom_pick_key_for as _pick_for

            _act = active_custom_progression(session)
            if isinstance(_act, dict) and _act and _pick_for(_act) != _pick_for(active):
                custom_is_ga = False
        except ImportError:
            pass
    if custom_is_ga and pick_key:
        return _show_active_custom_practice_key(st, session, active, pick_key, original_key_recovered=committed_from_widget)
    _catalog_pick, catalog_token = _catalog_practice_key_token(session)
    # Original Key widget must not inherit Catalog Shape (Bm) while LAST_CUSTOM is D.
    if not custom_is_ga and _token_is_catalog_bleed(
        widget_home,
        catalog_token=catalog_token,
        custom_home=stored_home_n,
        custom_sticky=sticky,
    ):
        widget_home = stored_home_n
        home = stored_home_n
    home = widget_home or stored_home_n or home
    options = list(display_key_options(home) or [home])
    live_widget = str(session.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET) or "").strip()
    live_global = str(
        session.get("display_key") or session.get("concert_key") or ""
    ).strip()
    # Reject catalog live bleed into the dedicated Custom widget when Custom is not GA.
    if not custom_is_ga and live_widget and _token_is_catalog_bleed(
        live_widget,
        catalog_token=catalog_token,
        custom_home=stored_home_n,
        custom_sticky=sticky,
    ):
        live_widget = ""
        session[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = ""
    if custom_is_ga:
        live = live_widget or live_global
    else:
        # Custom is not Global Active — live_global belongs to the Catalog song.
        # Never inherit it; prefer the Custom widget, sticky, or home key.
        live = live_widget if live_widget else (sticky or home)
    project_global = _custom_workspace_may_project_global_key(session)
    pending = session.pop(PENDING_DISPLAY_KEY, None) if project_global else None
    pending_s = str(pending or "").strip() if pending is not None else ""
    if not custom_is_ga:
        # Global PENDING_DISPLAY_KEY is Catalog overlay, not Custom workspace PK.
        if pending_s and pending_s not in {sticky, home, live_widget}:
            pending_s = ""
    # committed_from_widget: the remount-guard block above already resynced
    # stored_home_n to widget_home this same call, so the naive comparison
    # below would see them as already equal and miss the change entirely.
    original_just_changed = committed_from_widget or bool(
        widget_home and stored_home_n and widget_home != stored_home_n
    )
    if not custom_is_ga and _token_is_catalog_bleed(
        widget_home,
        catalog_token=catalog_token,
        custom_home=stored_home_n,
        custom_sticky=sticky,
    ):
        original_just_changed = False

    force_seed_widget = False
    force_home = str(session.get("_cpl_force_pk_to_home") or "").strip()
    visit_pk = str(
        session.get("_sbi_custom_visit_pk") or session.get("_sbi_custom_last_visit_pk") or ""
    ).strip()
    if pending_custom_s and visit_pk and pending_custom_s == visit_pk:
        pending_custom_s = ""
    if force_home:
        selected = force_home
        force_seed_widget = True
        session.pop("_cpl_force_pk_to_home", None)
    elif pending_custom_s:
        # Mid-run Original Key / New song deferred commit (widget was already live).
        # User Practice Key clicks clear this pending in on_change so they are not wiped.
        selected = pending_custom_s
        force_seed_widget = True
        session.pop("_cpl_force_pk_to_home", None)
    elif original_just_changed:
        selected = widget_home
        force_seed_widget = True
    elif identity_changed:
        # New Custom song/identity must not keep the prior song's live Practice Key
        # (pending can be lost across rerun; sticky/home are authoritative).
        selected = sticky or home
        force_seed_widget = True
    elif live and live in options:
        # Prefer Custom sticky when global/live still holds the sealed catalog PK
        # (Shape Bm / Dm / F). A Custom transpose (D→E) must not snap back to home.
        if visit_pk and live == visit_pk:
            selected = sticky or home
            force_seed_widget = True
        elif sticky and live != sticky and (
            (catalog_token and live == catalog_token)
            or _token_is_catalog_bleed(
                live,
                catalog_token=catalog_token,
                custom_home=stored_home_n,
                custom_sticky=sticky,
            )
        ):
            selected = sticky
            force_seed_widget = True
        else:
            selected = live
    elif pending_s and (
        custom_is_ga
        or pending_s in {sticky, home, live_widget}
    ):
        selected = pending_s or home
        force_seed_widget = True
    elif sticky and sticky in options:
        selected = sticky
        force_seed_widget = True
    else:
        selected = sticky or home or live
        force_seed_widget = True

    if not custom_is_ga and visit_pk and selected:
        try:
            from music_theory import split_key_center

            visit_tonic = str(split_key_center(visit_pk)[0] or "").strip().lower()
            sel_tonic = str(split_key_center(selected)[0] or "").strip().lower()
            if visit_tonic and sel_tonic == visit_tonic:
                selected = sticky if sticky and str(split_key_center(sticky)[0] or "").strip().lower() != visit_tonic else home
                force_seed_widget = True
        except Exception:
            if selected == visit_pk:
                selected = home
                force_seed_widget = True

    if not custom_is_ga and selected and selected not in {sticky, home, live_widget, pending_custom_s} and (
        bool(catalog_token)
        and (
            selected == catalog_token
            or _token_is_catalog_bleed(
                selected,
                catalog_token=catalog_token,
                custom_home=stored_home_n,
                custom_sticky=sticky,
            )
        )
    ):
        selected = sticky or home
        force_seed_widget = True

    if selected not in options:
        options = [selected] + [k for k in options if k != selected]

    # Never clobber a user Practice override (Trial F) with prepare remount home.
    try:
        from songs.practice_key_state import catalog_pick_has_user_practice_key_override

        if (
            pick_key
            and catalog_pick_has_user_practice_key_override(session, pick_key)
            and sticky
            and selected != sticky
            and selected == home
        ):
            selected = sticky
            force_seed_widget = True
    except ImportError:
        pass

    # Seed / realign dedicated widget only when needed (before selectbox renders).
    widget_now = str(session.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET) or "").strip()
    if force_seed_widget or not widget_now or widget_now not in options:
        session[CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET] = selected

    # The dedicated Custom widget owns this preview. Do not overwrite the active
    # Catalog/Composition key, or install a global pending key/overlay to undo later.
    if project_global:
        session["display_key"] = selected
        session["concert_key"] = selected
    session[CPL_LAST_DISPLAY_KEY] = selected
    # Drawing this control saves nothing: a key change, an Original Key change, Load and activation each save it.
    try:
        from songs.key_state import PENDING_DISPLAY_KEY, _apply_display_key_before_widget

        if project_global:
            session[PENDING_DISPLAY_KEY] = selected
        if custom_is_ga and project_global:  # an editor holding another saved song never moves the active song's key
            _apply_display_key_before_widget(st, selected, source="custom_workspace_sidebar")
    except Exception:
        pass
    return options


def commit_home_sections(active, home_sections):
    """Persist chords in written/home key (respect user-chosen original key)."""
    active = ensure_original_structure(active)
    active["original_sections"] = deep_copy_sections(home_sections)
    if active.get("user_locked_home_key"):
        return active
    return sync_written_home_key(active)


def set_original_key_center(active: dict, new_key: str) -> dict:
    """Set the progression's original key; transpose stored chords if key changes."""
    active = ensure_original_structure(active)
    raw = str(new_key or "C").strip() or "C"
    new_key = _normalize_cpl_key_token(raw) or raw
    old_raw = str(active.get("original_key_center") or "C").strip() or "C"
    old_key = _normalize_cpl_key_token(old_raw) or old_raw
    sections = ensure_all_cpl_sections(active.get("original_sections"))
    if old_key != new_key and not progression_is_empty(sections):
        active["original_sections"] = transpose_lab_sections(sections, old_key, new_key)
    active["original_key_center"] = new_key
    active["user_locked_home_key"] = True
    active.pop("tonal_center_inferred", None)
    return active


def _stamp_cpl_original_key_widget(
    session_state: dict, token: str, active: dict | None = None
) -> None:
    """Record that ``token`` is the Original Key widget value we put there, for this draft.

    Anything that later appears in ``cpl_original_key`` without matching this stamp came
    from Streamlit republishing a selectbox still mounted from another song, not from a
    choice made for the draft on screen.
    """
    live = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    draft_id = str((live or {}).get("id") or "").strip() if isinstance(live, dict) else ""
    session_state[CPL_ORIGINAL_KEY_WIDGET_STAMP] = {
        "id": draft_id,
        "value": str(token or "").strip(),
    }


def cpl_original_key_widget_is_ours(session_state: dict, active: dict | None = None) -> bool:
    """Is the current ``cpl_original_key`` value one we seeded / accepted for THIS draft?"""
    widget = str(session_state.get("cpl_original_key") or "").strip()
    if not widget:
        return False
    stamp = session_state.get(CPL_ORIGINAL_KEY_WIDGET_STAMP)
    if not isinstance(stamp, dict):
        return False
    live = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    draft_id = str((live or {}).get("id") or "").strip() if isinstance(live, dict) else ""
    if str(stamp.get("id") or "").strip() != draft_id:
        return False
    stamped = str(stamp.get("value") or "").strip()
    return bool(stamped) and (
        stamped == widget
        or (_normalize_cpl_key_token(stamped) or stamped)
        == (_normalize_cpl_key_token(widget) or widget)
    )


def cpl_original_key_widget_is_stale(
    session_state: dict, active: dict | None = None
) -> bool:
    """Is the box showing the key of the song we just left, with nothing here having put it there?

    Deliberately a conjunction. A missing stamp on its own is not evidence of staleness:
    plenty of legitimate code (and much of the test suite) sets a widget value and then asks
    the syncer to copy it into the draft, and that must keep working. Staleness means the
    value is BOTH unaccounted for AND exactly the key that was on screen for the previous
    song. A person choosing that same key is covered too, because ``on_change`` stamps it.
    """
    if cpl_original_key_widget_is_ours(session_state, active):
        return False
    widget = str(session_state.get("cpl_original_key") or "").strip()
    if not widget:
        return False
    rec = session_state.get(CPL_ORIGINAL_KEY_OUTGOING)
    if not isinstance(rec, dict):
        return False
    live = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    draft_id = str((live or {}).get("id") or "").strip() if isinstance(live, dict) else ""
    if not draft_id or str(rec.get("id") or "").strip() != draft_id:
        return False
    outgoing = str(rec.get("value") or "").strip()
    if not outgoing:
        return False
    return outgoing == widget or (
        _normalize_cpl_key_token(outgoing) or outgoing
    ) == (_normalize_cpl_key_token(widget) or widget)


def cpl_user_chose_original_key(
    session_state: dict, active: dict | None = None, value: str = ''
) -> bool:
    """Did a person deliberately choose this draft's Original Key?

    Needed because C major is also what a remounting selectbox publishes on its own, so the
    draft's own value cannot tell a chosen C apart from a key that was never set.
    """
    rec = session_state.get(CPL_ORIGINAL_KEY_USER_CHOICE)
    if not isinstance(rec, dict):
        return False
    live = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    draft_id = str((live or {}).get('id') or '').strip() if isinstance(live, dict) else ''
    if not draft_id or str(rec.get('id') or '').strip() != draft_id:
        return False
    chosen = str(rec.get('value') or '').strip()
    want = str(value or '').strip() or (
        str((live or {}).get('original_key_center') or '').strip()
        if isinstance(live, dict)
        else ''
    )
    if not chosen or not want:
        return False
    return (_normalize_cpl_key_token(chosen) or chosen) == (
        _normalize_cpl_key_token(want) or want
    )


def cpl_saved_library_original_key(
    session_state: dict, active: dict | None = None
) -> str:
    """The AUTHORITATIVE saved Original Key for the live draft, from the Custom library.

    The library record is the only durable record of the musician's authoring decision.
    Every other witness can be rewritten by an automatic repair:

    * ``_cpl_original_key_user_choice`` is session-only - it is never persisted, so a
      reload leaves a song that was deliberately saved in C with no proof of that choice;
    * ``user_locked_home_key`` is stamped by ``set_original_key_center`` itself, so a wrong
      repair marks its own output as "locked" and the flag cannot testify for the key.

    Matched on the stable song id first and only then on a non-generic title, so an
    incidental widget value or a renamed draft cannot select another song's record.
    Returns "" when this draft is not in the library (a genuine new draft), which leaves
    legitimate recovery of a missing key available to the caller.
    """
    if active is None:
        active = session_state.get(CPL_ACTIVE_KEY) or {}
    if not isinstance(active, dict):
        return ""
    saved = session_state.get(CPL_SAVED_KEY)
    if not isinstance(saved, dict) or not saved:
        return ""
    current = str(cpl_working_song_id(active) or "").strip()
    if current:
        for blob in saved.values():
            if isinstance(blob, dict) and str(blob.get("id") or "").strip() == current:
                return str(blob.get("original_key_center") or "").strip()
    name = str(active.get("name") or "").strip()
    if name and name not in _GENERIC_CPL_TITLES:
        blob = saved.get(name)
        if isinstance(blob, dict):
            # Only trust a title match when the record does not name a DIFFERENT song.
            blob_id = str(blob.get("id") or "").strip()
            if not blob_id or not current or blob_id == current:
                return str(blob.get("original_key_center") or "").strip()
    return ""


def cpl_original_key_heal_is_blocked(
    session_state: dict, active: dict | None = None, token: str = ''
) -> bool:
    """Must a caller leave this draft's Original Key as it stands?

    The app shell repairs a Custom draft whose Original Key reads as the remount default C
    by rewriting it from the saved/remembered Custom key. That repair is right for a song
    whose saved key really was clobbered, and wrong in two measured cases:

    * the musician chose this key for this draft - including C major, which the repair
      cannot otherwise distinguish from 'never set';
    * ``token`` is the key of the song we just left and still on screen in the selectbox.
      Repairing a brand-new draft to it transposes the new song into the previous song's
      key, which is the reported New-song bug.
    """
    if cpl_user_chose_original_key(session_state, active):
        return True
    want = str(token or '').strip()
    # A song already in the library has a durable authoring decision on record. A repair
    # may never move it to a different key: that is how a song saved in C major was
    # rewritten to D and its chords transposed with it (measured 2026-12-08). The repair
    # is still allowed to fill in a key the library itself does not have.
    saved_orig = cpl_saved_library_original_key(session_state, active)
    if saved_orig:
        if not want:
            return True
        if (_normalize_cpl_key_token(saved_orig) or saved_orig) != (
            _normalize_cpl_key_token(want) or want
        ):
            return True
    if not want:
        return False
    rec = session_state.get(CPL_ORIGINAL_KEY_OUTGOING)
    if not isinstance(rec, dict):
        return False
    live = active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
    draft_id = str((live or {}).get('id') or '').strip() if isinstance(live, dict) else ''
    if not draft_id or str(rec.get('id') or '').strip() != draft_id:
        return False
    outgoing = str(rec.get('value') or '').strip()
    if not outgoing:
        return False
    return (_normalize_cpl_key_token(outgoing) or outgoing) == (
        _normalize_cpl_key_token(want) or want
    )


def _assign_cpl_original_key_widget(session_state: dict, token: str) -> None:
    token = str(token or "").strip()
    if not token:
        return
    # Direct assign is valid until ``cpl_original_key`` is instantiated this run
    # (on_click and pre-selectbox). After the selectbox mounts, Streamlit raises
    # and can tear down the server — queue pending for the next pre-mount apply.
    if str(session_state.get("cpl_original_key") or "").strip() == token:
        _stamp_cpl_original_key_widget(session_state, token)
        return
    try:
        session_state["cpl_original_key"] = token
        _stamp_cpl_original_key_widget(session_state, token)
    except Exception:
        session_state[PENDING_CPL_ORIGINAL_KEY] = token


def commit_user_original_key(
    session_state: dict,
    picked: str,
    *,
    active: dict | None = None,
    source: str = "user",
    assign_widget: bool = True,
) -> dict:
    """Write the user Original Key into the live CPL blob, pending token, and widget.

    Remounted/default C cannot overwrite a saved or pending non-C Original Key.
    Harmonic analysis is not consulted here.
    """
    picked_raw = str(picked or "").strip()
    picked_n = _normalize_cpl_key_token(picked_raw) or picked_raw
    active = ensure_original_structure(
        active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
        or default_active_progression()
    )
    stored = str(cpl_draft_written_key(active) or "").strip()
    stored_n = _normalize_cpl_key_token(stored) or stored
    _own_commit = str(session_state.get(CPL_COMMIT_OWNER_ID_KEY) or "").strip()
    _same_song = _own_commit in ("", str(active.get("id") or "").strip())
    pending = str(
        ((session_state.get(PENDING_CPL_ORIGINAL_KEY) or session_state.get(CPL_ORIGINAL_KEY_COMMIT)) if _same_song else "")
        or ""
    ).strip()
    pending_n = _normalize_cpl_key_token(pending) or pending
    keep = ""
    if stored_n and stored_n not in _REMOUNT_ORIGINAL_KEYS:
        keep = stored_n
    elif pending_n and pending_n not in _REMOUNT_ORIGINAL_KEYS:
        keep = pending_n
    # Selectbox remount / default C. A deliberate human choice of C may still be made -
    # from a chip, and now from the selectbox too when the widget was already mounted, so
    # the on_change came from a person rather than from the widget publishing its default.
    # Without this, C was the one key a musician could never choose: every other key
    # committed normally and C alone was reinstated as the previous song's key.
    if picked_n in _REMOUNT_ORIGINAL_KEYS and keep and source not in CPL_EXPLICIT_KEY_SOURCES:
        if stored_n != keep:
            active = set_original_key_center(active, keep)
        session_state[CPL_ORIGINAL_KEY_COMMIT] = keep
        session_state[PENDING_CPL_ORIGINAL_KEY] = keep
        if assign_widget:
            _assign_cpl_original_key_widget(session_state, keep)
        session_state.pop("_cpl_original_key_user_edit", None)
        session_state[CPL_ACTIVE_KEY] = active
        return active
    token = picked_n or keep or "C"
    if not token:
        session_state[CPL_ACTIVE_KEY] = active
        return active
    changed = token != stored_n
    if changed or not active.get("user_locked_home_key"):
        active = set_original_key_center(active, token)
    session_state[CPL_ACTIVE_KEY] = active
    session_state[CPL_ORIGINAL_KEY_COMMIT] = token
    if source in CPL_EXPLICIT_KEY_SOURCES:
        # Name the chosen key for THIS draft so a later repair step cannot read a
        # deliberate C major as an unset key and rewrite it.
        session_state[CPL_ORIGINAL_KEY_USER_CHOICE] = {
            'id': str(active.get('id') or '').strip(),
            'value': token,
        }
    if token not in _REMOUNT_ORIGINAL_KEYS:
        session_state[PENDING_CPL_ORIGINAL_KEY] = token
    else:
        session_state.pop(PENDING_CPL_ORIGINAL_KEY, None)
    if assign_widget:
        _assign_cpl_original_key_widget(session_state, token)
    try:
        from songs.music_source import snapshot_last_custom_state

        snapshot_last_custom_state(session_state)
    except Exception:
        pass
    if changed and source in {"user", "widget", "user_widget", "chip"}:
        # Original Key change aligns Practice to the new home. Save must not —
        # re-committing D on Save would wipe a saved Practice F (Trial D/F).
        try:
            sync_custom_workspace_practice_key(
                session_state,
                practice_key=token,
                active=active,
                source="cpl_original_key_choice",
            )
        except Exception:
            pass
    return active


def apply_pending_custom_original_key(session_state: dict, active: dict | None = None) -> dict:
    """Mount saved/pending Original Key D before the remount-default C selectbox."""
    active = ensure_original_structure(
        active if isinstance(active, dict) else session_state.get(CPL_ACTIVE_KEY)
        or default_active_progression()
    )
    # Tokens and the key box are trusted only when they were written for THIS draft: after a song switch they still hold the
    # previous song's Original Key, and applying it here transposed the draft (Trial D-Bm-A-G became F-Dm-C-Bb under Fm).
    _id = str(active.get("id") or "").strip()
    _commit_ok = str(session_state.get(CPL_COMMIT_OWNER_ID_KEY) or "").strip() in ("", _id)
    # This runs immediately before the selectbox mounts, so the presence of a value here
    # means the widget stayed mounted across the rerun: an on_change later this run is a
    # person's choice, not a fresh mount publishing its default.
    session_state[CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE] = bool(
        str(session_state.get("cpl_original_key") or "").strip()
    )
    # An owner id that matches is not enough on its own: New song advances the owner id to
    # the new draft BEFORE Streamlit republishes the previous song's still-mounted
    # selectbox, so the stale value would pass an id check. Require that the value be one
    # we actually seeded or accepted for this draft.
    _widget_ok = str(
        session_state.get(CPL_WIDGET_OWNER_ID_KEY) or ""
    ).strip() in ("", _id) and not cpl_original_key_widget_is_stale(session_state, active)
    pending = str(
        (session_state.get(PENDING_CPL_ORIGINAL_KEY) if _commit_ok else "")
        or (session_state.get(CPL_ORIGINAL_KEY_COMMIT) if _commit_ok else "")
        or ""
    ).strip()
    pending_n = _normalize_cpl_key_token(pending) or pending
    stored = str(cpl_draft_written_key(active) or "").strip()
    stored_n = _normalize_cpl_key_token(stored) or stored
    widget = str((session_state.get("cpl_original_key") if _widget_ok else "") or "").strip()
    widget_n = _normalize_cpl_key_token(widget) or widget
    token = ""
    if widget_n and widget_n not in _REMOUNT_ORIGINAL_KEYS:
        token = widget_n
    elif pending_n and pending_n not in _REMOUNT_ORIGINAL_KEYS:
        token = pending_n
    elif stored_n and stored_n not in _REMOUNT_ORIGINAL_KEYS:
        token = stored_n
    if not token:
        if not _widget_ok and str(session_state.get("cpl_original_key") or "").strip():
            # The box still shows another song's key and this draft has no non-default key
            # to apply, so nothing above reseeded it. Seed it from the draft now, while a
            # direct assignment is still legal (pre-mount), rather than leaving the
            # previous key on screen until some later run consumes the reseed flag.
            _assign_cpl_original_key_widget(session_state, stored_n or "C")
        return active
    return commit_user_original_key(
        session_state,
        token,
        active=active,
        source="pending",
    )


def anchor_home_key_to_display(active, display_key):
    """Re-home the progression in the current sidebar display key."""
    active = ensure_original_structure(active)
    active["original_sections"] = display_sections_for_key(active, display_key)
    active["original_key_center"] = display_key
    active["user_locked_home_key"] = True
    active.pop("tonal_center_inferred", None)
    return active


def invalidate_cpl_derived_outputs(session_state):
    session_state.pop("cpl_backing_wav", None)
    session_state.pop("cpl_backing_signature", None)
    session_state.pop("cpl_analysis_md", None)
    session_state.pop("cpl_exercises_md", None)


def on_cpl_anchor_home_key() -> None:
    """Button callback: store transposed chart as the new written/home key."""
    import streamlit as st

    active = ensure_original_structure(st.session_state.get(CPL_ACTIVE_KEY) or {})
    practice_key = st.session_state.get("display_key", active.get("original_key_center", "C"))
    anchor_home_key_to_display(active, practice_key)
    st.session_state[CPL_ACTIVE_KEY] = active
    invalidate_cpl_derived_outputs(st.session_state)


def on_cpl_adopt_detected_home_key() -> None:
    """Button callback: lock written/home key to the detected tonal center."""
    import streamlit as st

    active = ensure_original_structure(st.session_state.get(CPL_ACTIVE_KEY) or {})
    analysis = analyze_tonal_center(active.get("original_sections") or {})
    active["original_key_center"] = analysis.get("storage_key", active.get("original_key_center", "C"))
    active["user_locked_home_key"] = True
    active.pop("tonal_center_inferred", None)
    active.pop("home_key_uncertain", None)
    st.session_state[CPL_ACTIVE_KEY] = active
    invalidate_cpl_derived_outputs(st.session_state)


def on_cpl_apply_manual_home_key() -> None:
    """Button callback: lock written/home key from the manual picker."""
    import streamlit as st

    active = ensure_original_structure(st.session_state.get(CPL_ACTIVE_KEY) or {})
    manual = st.session_state.get("cpl_manual_home_key_picker")
    if manual:
        active["original_key_center"] = manual
        active["user_locked_home_key"] = True
        active.pop("tonal_center_inferred", None)
        active.pop("home_key_uncertain", None)
        st.session_state[CPL_ACTIVE_KEY] = active
        invalidate_cpl_derived_outputs(st.session_state)


def _sbi_custom_visit_skips_last_custom_write(session_state) -> bool:
    """Creative CASE B visit PK must not become LAST_CUSTOM / cpl_last."""
    try:
        from source_session_state import sbi_custom_visit_is_local_only

        return bool(sbi_custom_visit_is_local_only(session_state))
    except ImportError:
        return False


def on_global_display_key_change(session_state, display_key):
    # While Style Jam / Jam Generator owns the left-panel key, display_key is the
    # Jam's temporary key; it must never be promoted into the Custom sticky.
    try:
        from creative_key_sync import jam_owns_left_panel_key

        if jam_owns_left_panel_key(session_state):
            return False
    except ImportError:
        pass
    last = session_state.get(CPL_LAST_DISPLAY_KEY)
    skip_last_custom = _sbi_custom_visit_skips_last_custom_write(session_state)
    if last is None:
        if not skip_last_custom:
            session_state[CPL_LAST_DISPLAY_KEY] = display_key
        try:
            from practice_key_mode import is_fixed_practice_key_mode
            from songs.practice_key_state import (
                resolve_settings_pick_for_write,
                set_practice_concert_key,
            )

            if not skip_last_custom and not is_fixed_practice_key_mode(session_state):
                # SBI Custom / Custom page must write LAST_CUSTOM sticky — never
                # Global Active catalog via resolve_practice_source_pick (Shape bleed).
                set_practice_concert_key(
                    session_state,
                    str(display_key or "").strip(),
                    pick_key=resolve_settings_pick_for_write(session_state),
                )
        except ImportError:
            pass
        try:
            from backing_context import get_backing_context, refresh_backing_context_from_session, set_backing_context
            from songs.key_state import BACKING_NEEDS_REGEN

            ctx = get_backing_context(session_state)
            if ctx is not None and ctx.source == "custom_progression":
                session_state["concert_key"] = str(display_key or "").strip() or display_key
                refreshed = refresh_backing_context_from_session(session_state)
                if refreshed is not None:
                    set_backing_context(session_state, refreshed)
                session_state[BACKING_NEEDS_REGEN] = True
        except ImportError:
            pass
        return False
    if last != display_key:
        if skip_last_custom:
            return False
        # Creative sidebar remount of Catalog residue must not stamp custom:: sticky.
        try:
            from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY
            from songs.practice_key_state import (
                get_practice_concert_key,
                resolve_settings_pick_for_write,
            )

            write_pick = str(resolve_settings_pick_for_write(session_state) or "").strip()
            tok = str(display_key or "").strip()
            if write_pick.startswith("custom::") and tok:
                sticky = str(get_practice_concert_key(session_state, write_pick) or "").strip()
                residue: set[str] = set()
                cat = session_state.get("catalog_session")
                if isinstance(cat, dict):
                    residue.add(str(cat.get("display_key") or "").strip())
                    sel_cat = (
                        cat.get("selected_song")
                        if isinstance(cat.get("selected_song"), dict)
                        else {}
                    )
                    residue.add(str((sel_cat or {}).get("key") or "").strip())
                sel = (
                    session_state.get("selected_song")
                    if isinstance(session_state.get("selected_song"), dict)
                    else {}
                )
                residue.add(str((sel or {}).get("key") or "").strip())
                residue.add(str(session_state.get("_creative_visit_practice_key") or "").strip())
                residue.discard("")
                src = str(
                    session_state.get(DISPLAY_KEY_CHANGE_SOURCE_KEY)
                    or session_state.get("display_key_change_source")
                    or ""
                ).strip()
                commit = str(session_state.get("_pk_user_commit_token") or "").strip()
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
                    return False
        except ImportError:
            pass
        session_state[CPL_LAST_DISPLAY_KEY] = display_key
        try:
            from practice_key_mode import is_fixed_practice_key_mode
            from songs.practice_key_state import (
                resolve_settings_pick_for_write,
                set_practice_concert_key,
            )

            if not is_fixed_practice_key_mode(session_state):
                set_practice_concert_key(
                    session_state,
                    str(display_key or "").strip(),
                    pick_key=resolve_settings_pick_for_write(session_state),
                )
        except ImportError:
            pass
        invalidate_cpl_derived_outputs(session_state)
        try:
            from backing_context import (
                get_backing_context,
                refresh_backing_context_from_session,
                set_backing_context,
            )
            from songs.key_state import BACKING_NEEDS_REGEN

            ctx = get_backing_context(session_state)
            if ctx is not None and ctx.source == "custom_progression":
                refreshed = refresh_backing_context_from_session(session_state)
                if refreshed is not None:
                    set_backing_context(session_state, refreshed)
            session_state[BACKING_NEEDS_REGEN] = True
        except ImportError:
            pass
        return True
    return False


def backing_signature(display_key, sections, bpm, loops, groove_style):
    flat = all_chords_from_lab_sections(sections)
    return (display_key, tuple(flat), int(bpm), int(loops), str(groove_style))


def format_chord_bar_line(sections, max_chords: int = 12) -> str:
    """Single-line bar chart preview, e.g. | G | Em | C | D |."""
    chords = all_chords_from_lab_sections(sections)[:max_chords]
    if not chords:
        return "(empty)"
    return "| " + " | ".join(chords) + " |"


def format_entries_friendly_line(entries: list[dict] | None) -> str:
    """Human-readable section line, e.g. G — 2 bars · C · Am."""
    if not entries:
        return ""
    parts: list[str] = []
    for entry in entries:
        ch = normalize_chord_symbol(entry.get("chord", ""))
        if not ch:
            continue
        bars = max(1, int(entry.get("bars", 1) or 1))
        if bars == 1:
            parts.append(ch)
        else:
            parts.append(f"{ch} — {bars} bars")
    return " · ".join(parts)


def clear_all_cpl_sections(home_sections: dict[str, list]) -> None:
    for name in CPL_EDITABLE_SECTIONS:
        home_sections[name] = []


def prepare_cpl_backing_handoff(
    session_state: dict,
    active: dict,
    *,
    section: str | None = None,
) -> None:
    """Sync CPL tempo/groove into Backing Track via canonical backing context."""
    from backing_context import (
        BACKING_PREF_CUSTOM,
        apply_backing_context_to_session,
        build_custom_progression_context,
        set_backing_context,
        set_backing_source_preference,
    )

    ctx = build_custom_progression_context(session_state)
    if section:
        ctx.section = section
        ctx.scope = "Single section"
    set_backing_source_preference(session_state, BACKING_PREF_CUSTOM)
    try:
        from backing_source_navigation import mark_specialized_backing_handoff_entry

        mark_specialized_backing_handoff_entry(session_state)
    except ImportError:
        pass
    session_state["_backing_explicit_handoff_source"] = "custom_progression"
    session_state.pop("_backing_released_specialized_context", None)
    set_backing_context(session_state, ctx, trace_caller="prepare_cpl_backing_handoff")
    apply_backing_context_to_session(session_state, ctx)
    set_backing_source_preference(session_state, BACKING_PREF_CUSTOM)
    # Slice 4 Case B — explicit Custom → Backing launch must seal a new
    # sbi_custom envelope epoch here (not wait for reconcile). Stale Mission/
    # Catalog envelopes must not survive this deliberate open boundary.
    try:
        from backing_owner_envelope import OWNER_SBI_CUSTOM, RETURN_CUSTOM_PAGE, stamp_envelope_from_backing_context

        stamp_envelope_from_backing_context(
            session_state,
            ctx,
            source_override=OWNER_SBI_CUSTOM,
            return_destination=RETURN_CUSTOM_PAGE,
        )
    except ImportError:
        pass
    try:
        from studio_page_persistence import save_page_snapshot

        save_page_snapshot(session_state, "backing")
    except ImportError:
        pass


def format_entries_bar_line(entries: list[dict] | None, *, max_chords: int = 24) -> str:
    """Bar line for one section's chord entries."""
    if not entries:
        return "(empty)"
    chords: list[str] = []
    for entry in entries[:max_chords]:
        ch = normalize_chord_symbol(entry.get("chord", ""))
        if not ch:
            continue
        bars = max(1, int(entry.get("bars", 1) or 1))
        chords.extend([ch] * bars)
    if not chords:
        return "(empty)"
    return "| " + " | ".join(chords) + " |"


DEFAULT_SONG_ARRANGEMENT: list[str] = [
    "Intro",
    "Verse",
    "Chorus",
    "Verse",
    "Chorus",
    "Bridge",
    "Chorus",
    "Outro",
]

CHORD_QUICK_EDIT_KEYS: list[str] = [
    "7", "maj7", "m7", "mMaj7", "m7b5", "dim", "dim7", "aug",
    "sus2", "sus4", "6", "m6", "6/9", "add9",
    "9", "m9", "maj9", "11", "m11", "13", "maj13", "m13",
    "7b9", "7#9", "7#11", "7b13",
]

CPL_BUILDER_VERSION = 5

CPL_TIME_SIGNATURES: list[str] = ["4/4", "3/4", "6/8", "2/4"]

# The styles a Custom song may be saved as. The first seven are the original names and are
# kept verbatim: existing saved charts store them, and dropping one would leave its song with
# a style the selectbox cannot show. Latin jazz and Samba are added because a musician must be
# able to identify a song as either one whether or not the experimental Latin audio is enabled.
#
# Other styles the app supports elsewhere (Ballad, the Jewish and Klezmer grooves) are NOT
# listed here: offering them on this page would be a separate feature, not this flag fix.
#
# These are SONG METADATA, not a promise of audio. What a style sounds like is resolved
# separately by songs.playback_defaults.normalize_groove_label, and two of these depend on a
# feature flag - see :func:`cpl_style_audio_support`.
CPL_LEGACY_PROGRESSION_STYLES: tuple[str, ...] = (
    "Pop",
    "Soul/R&B",
    "Jazz",
    "Bossa",
    "Blues",
    "Funk",
    "Rock",
)

CPL_ADDED_PROGRESSION_STYLES: tuple[str, ...] = (
    "Latin jazz",
    "Samba",
)

CPL_PROGRESSION_STYLES: list[str] = list(
    CPL_LEGACY_PROGRESSION_STYLES + CPL_ADDED_PROGRESSION_STYLES
)


def cpl_style_groove(style: str) -> str:
    """The groove this style resolves to for audio, as Backing would resolve it."""
    token = str(style or "").strip()
    if not token:
        return ""
    try:
        from songs.playback_defaults import normalize_groove_label

        return str(normalize_groove_label(token) or "").strip()
    except Exception:
        return ""


def cpl_style_audio_support(style: str) -> tuple[bool, str, str]:
    """Is this style's own groove actually playable? ``(own_audio, groove, note)``.

    Returns the groove Backing will really play and, when that is not the style's own
    groove, a plain sentence saying so. Latin jazz and Samba have implemented grooves that
    sit behind ``MUSIC_LATIN_GROOVES``; with that flag off they are played as Bossa nova.
    The chosen style is still stored and saved as the musician chose it - this reports the
    substitution rather than hiding it, and never turns the flag on.
    """
    token = str(style or "").strip()
    if not token:
        return True, "", ""
    groove = cpl_style_groove(token)
    if not groove:
        return True, "", ""
    if groove.lower() == token.lower():
        return True, groove, ""
    # A legacy alias naming the same groove is not a substitution ("Bossa" -> "Bossa nova",
    # "Jazz" -> "Jazz swing"): the musician's words and the groove agree.
    if token in CPL_LEGACY_PROGRESSION_STYLES:
        return True, groove, ""
    return (
        False,
        groove,
        f"{token} is saved with this song, but its own backing groove is not switched on "
        f"here, so playback uses {groove}.",
    )

CPL_UI_SECTION_ORDER: list[str] = [
    "Verse",
    "Chorus",
    "Bridge",
    "Intro",
    "Pre-Chorus",
    "Solo",
    "Outro",
]

PENDING_BACKING_SCOPE = "_pending_backing_scope"
PENDING_BACKING_SINGLE_SECTION = "_pending_backing_single_section"
PENDING_BACKING_MULTI_SECTIONS = "_pending_backing_multi_sections"
PENDING_BACKING_LOOPS = "_pending_backing_loops"
BACKING_AUTOPLAY = "_backing_autoplay"


def sections_with_chords(active: dict, display_key: str) -> list[str]:
    return [
        name
        for name in CPL_EDITABLE_SECTIONS
        if display_entries_for_section(active, display_key, name)
    ]


def filled_section_names(home_sections: dict | None) -> list[str]:
    """Sections that have at least one chord, in UI order."""
    sections = home_sections or {}
    return [
        name
        for name in CPL_UI_SECTION_ORDER
        if name in CPL_EDITABLE_SECTIONS and not section_is_empty(sections.get(name))
    ]


def song_arrangement_flow_text(active: dict, display_key: str) -> str:
    filled = set(sections_with_chords(active, display_key))
    if not filled:
        return (
            " → ".join(DEFAULT_SONG_ARRANGEMENT)
            + "  (sections with chords will show here)"
        )
    flow: list[str] = []
    for name in DEFAULT_SONG_ARRANGEMENT:
        if name in filled:
            flow.append(name)
    for name in CPL_EDITABLE_SECTIONS:
        if name in filled and name not in flow:
            flow.append(name)
    return " → ".join(flow)


def song_structure_overview_html(
    active: dict,
    display_key: str,
    *,
    highlight_section: str | None = None,
    only_filled: bool = True,
    show_roman: bool = True,
) -> str:
    """Song map with chord cells; jazz form labels (A/B) when present.

    ``show_roman=False`` is used for the finished-song chart, where the Roman
    numerals that help while building would only clutter the chart.
    """
    home_sections = active.get("original_sections") or {}
    names = filled_section_names(home_sections)
    if not names:
        return ""

    labels: dict[str, str] = dict(active.get("section_labels") or {})
    time_sig = str(active.get("time_signature") or "4/4")
    use_lead = bool(labels) or bool(active.get("demo_chart_id"))
    prog_name = str(active.get("name") or "").strip()
    wrap_cls = "cpl-song-map cpl-lead-sheet-form" if use_lead else "cpl-song-map"
    blocks = [f'<div class="{wrap_cls}">']
    if prog_name:
        blocks.append(f'<p class="cpl-song-title">{_html.escape(prog_name)}</p>')
    for name in names:
        entries = display_entries_for_section(active, display_key, name)
        chart = cpl_progression_bar_chart_html(
            entries,
            time_signature=time_sig,
            key_center=display_key if show_roman else "",
        )
        if not chart:
            continue
        active_cls = " cpl-section-active" if name == highlight_section else ""
        letter = labels.get(name, "")
        letter_html = (
            f'<span class="cpl-form-label">Section {_html.escape(letter)}</span>'
            if letter
            else ""
        )
        blocks.append(
            f'<div class="cpl-section-card cpl-lead-section{active_cls}">'
            f"{letter_html}"
            f'<div class="cpl-section-label">{_html.escape(name)}:</div>'
            f"{chart}"
            "</div>"
        )
    blocks.append("</div>")
    return "".join(blocks)


CPL_LIBRARY_SAVED_SONG_ID_KEY = "_cpl_library_saved_song_id"


def cpl_working_song_id(active: dict | None) -> str:
    """Stable identity for the current Custom working song."""
    return str((active or {}).get("id") or "").strip()


def mark_cpl_library_saved(session_state: dict, song_id: str) -> None:
    """Record that Save to Library succeeded for this working song only."""
    sid = str(song_id or "").strip()
    if sid:
        session_state[CPL_LIBRARY_SAVED_SONG_ID_KEY] = sid
    else:
        session_state.pop(CPL_LIBRARY_SAVED_SONG_ID_KEY, None)


def clear_cpl_library_saved_state(session_state: dict) -> None:
    """Drop saved-library reveal state (New Song / load / workspace reset)."""
    session_state.pop(CPL_LIBRARY_SAVED_SONG_ID_KEY, None)


def cpl_library_saved_for_current_song(session_state: dict, active: dict | None = None) -> bool:
    """True when the current working song is in the Custom library."""
    if active is None:
        active = session_state.get(CPL_ACTIVE_KEY) or {}
    current = cpl_working_song_id(active)
    flagged = str(session_state.get(CPL_LIBRARY_SAVED_SONG_ID_KEY) or "").strip()
    if current and flagged == current:
        return True
    saved = session_state.get(CPL_SAVED_KEY) or {}
    if not isinstance(saved, dict):
        saved = {}
    if current:
        for blob in saved.values():
            if isinstance(blob, dict) and str(blob.get("id") or "").strip() == current:
                mark_cpl_library_saved(session_state, current)
                return True
    name = str((active or {}).get("name") or "").strip()
    if name and name not in _GENERIC_CPL_TITLES:
        blob = saved.get(name)
        if isinstance(blob, dict):
            sid = str(blob.get("id") or current or "").strip()
            if sid:
                mark_cpl_library_saved(session_state, sid)
            return True
    return False


def cpl_steps_strip_html(
    *,
    style: bool,
    key_set: bool,
    has_section_chords: bool,
    finished: bool,
    saved: bool = False,
) -> str:
    """Visual 6-step guide for the Custom builder."""
    def _step(n: int, label: str, done: bool, active: bool) -> str:
        cls = "cpl-step-pill"
        if done:
            cls += " done"
        if active:
            cls += " active"
        return f'<span class="{cls}"><span class="cpl-step-n">{n}</span>{_html.escape(label)}</span>'

    return (
        '<div class="cpl-steps-strip">'
        + _step(1, "Style", style, not style)
        + _step(2, "Key", key_set, style and not key_set)
        + _step(3, "Chords", has_section_chords, key_set and not has_section_chords)
        + _step(4, "Finish", finished, has_section_chords and not finished)
        + _step(5, "Save to Library", saved, finished and not saved)
        + _step(6, "Backing Track", False, saved)
        + "</div>"
    )


def load_saved_progression(store: dict, name: str) -> dict:
    """Restore a named progression from the saved store (full deep copy)."""
    raw = store.get(name)
    if not raw:
        return default_active_progression()
    out = ensure_original_structure(copy.deepcopy(dict(raw)))
    out["name"] = str(raw.get("name") or name)
    out["user_locked_home_key"] = True
    out["original_key_center"] = str(raw.get("original_key_center") or out.get("original_key_center") or "C")
    out["progression_style"] = str(raw.get("progression_style") or out.get("progression_style") or "Pop")
    out["bpm"] = int(raw.get("bpm", out.get("bpm", 100)) or 100)
    out["loops"] = int(raw.get("loops", out.get("loops", 2)) or 2)
    out["groove_style"] = str(raw.get("groove_style") or out.get("groove_style") or "Auto")
    out["time_signature"] = str(raw.get("time_signature") or out.get("time_signature") or "4/4")
    out["original_sections"] = deep_copy_sections(
        ensure_all_cpl_sections(out.get("original_sections"))
    )
    out["section_labels"] = dict(raw.get("section_labels") or {})
    out["demo_chart_id"] = raw.get("demo_chart_id")
    out["id"] = str(raw.get("id") or out.get("id") or "").strip()
    out["artist"] = str(raw.get("artist") or out.get("artist") or "").strip()
    out["lyrics_by_section"] = dict(raw.get("lyrics_by_section") or out.get("lyrics_by_section") or {})
    out["base_updated_at"] = raw.get("updated_at")
    return out


def start_new_progression() -> dict:
    """Blank progression — no chords, default settings, unique identity."""
    import uuid

    out = default_active_progression()
    out["id"] = str(uuid.uuid4())
    out["user_locked_home_key"] = True
    return out


def clear_cpl_widget_state(session_state: dict) -> None:
    """Drop Streamlit widget keys so load/new picks up fresh progression data."""
    keep = {
        CPL_SAVED_KEY,
        CPL_ACTIVE_KEY,
        CPL_LAST_DISPLAY_KEY,
        "cpl_builder_version",
        "display_key",
        "concert_key",
        "_pending_display_key",
        "studio_page",
        "active_music_source",
        "practice_key_by_source",
    }
    for key in list(session_state.keys()):
        if key.startswith("cpl_") and key not in keep:
            session_state.pop(key, None)
        if key.startswith("_cpl_prev_bars_"):
            session_state.pop(key, None)
        if is_cpl_ephemeral_widget_key(key):
            session_state.pop(key, None)
    for key in ("_cpl_editing_display_key", "cpl_finished", "_cpl_last_bar_apply", "_cpl_widget_owner_id", "_cpl_user_emptied_song_id"):
        session_state.pop(key, None)
    cpl_clear_pending_chord(session_state)


CPL_WIDGET_PERSIST_PREFIXES = (
    "cpl_pending_chord_",
    "cpl_last_bars_",
    "_cpl_prev_bars_",
)

CPL_PENDING_CHORD_KEY = "cpl_pending_chord"
CPL_PENDING_SECTION_KEY = "cpl_pending_section"


def cpl_pending_chord_key(section: str) -> str:
    return f"cpl_pending_chord_{section}"


def cpl_set_pending_chord(session_state: dict, *, section: str, chord: str) -> None:
    """Store pending chord in canonical + section keys (survives cloud widget restore)."""
    import time

    section_name = str(section or "Verse").strip() or "Verse"
    symbol = normalize_chord_symbol(chord) or str(chord or "").strip()
    if not symbol:
        return
    pending_key = cpl_pending_chord_key(section_name)
    session_state[CPL_PENDING_CHORD_KEY] = symbol
    session_state[CPL_PENDING_SECTION_KEY] = section_name
    session_state[pending_key] = symbol
    session_state["_cpl_last_chord_click"] = {
        "section": section_name,
        "chord": symbol,
        "pending_key_written": pending_key,
        "timestamp": time.time(),
    }


def cpl_get_pending_chord(session_state: dict, section: str) -> str | None:
    """Read pending chord for the active section (canonical keys + section suffix)."""
    section_name = str(section or "Verse").strip() or "Verse"
    direct = session_state.get(cpl_pending_chord_key(section_name))
    if direct:
        return str(direct).strip() or None
    canonical_chord = str(session_state.get(CPL_PENDING_CHORD_KEY) or "").strip()
    canonical_section = str(session_state.get(CPL_PENDING_SECTION_KEY) or "").strip()
    if canonical_chord and canonical_section == section_name:
        session_state[cpl_pending_chord_key(section_name)] = canonical_chord
        return canonical_chord
    return None


def cpl_clear_pending_chord(session_state: dict, section: str | None = None) -> None:
    """Drop pending chord keys after commit or section reset."""
    section_name = str(section or session_state.get(CPL_PENDING_SECTION_KEY) or "").strip()
    session_state.pop(CPL_PENDING_CHORD_KEY, None)
    session_state.pop(CPL_PENDING_SECTION_KEY, None)
    if section_name:
        session_state.pop(cpl_pending_chord_key(section_name), None)
    for name in CPL_EDITABLE_SECTIONS:
        session_state.pop(cpl_pending_chord_key(name), None)

# Streamlit widget keys (buttons, etc.) — never persist or restore.
CPL_EPHEMERAL_WIDGET_PREFIXES = (
    "cpl_sub_",
    "cpl_pick_",
    "cpl_b1_",
    "cpl_b2_",
    "cpl_b4_",
    "cpl_bhalf_",
    "cpl_bquarter_",
    "cpl_use_slash_",
    "cpl_use_typed_",
    "cpl_demo_",
    "cpl_pre_",
    "cpl_ext_",
)

# Builder inputs that must survive reruns (not exported to cloud persistence).
CPL_BUILDER_INPUT_PREFIXES = (
    "cpl_slash_root_",
    "cpl_slash_bass_",
    "cpl_custom_qual_",
    "cpl_custom_text_",
)

# Builder action buttons — ephemeral for export, but must NOT be purged before render
# or Streamlit loses the click before `if st.button()` / callbacks run.
CPL_ACTION_BUTTON_PREFIXES = (
    "cpl_pick_",
    "cpl_b1_",
    "cpl_b2_",
    "cpl_b4_",
    "cpl_bhalf_",
    "cpl_bquarter_",
    "cpl_use_slash_",
    "cpl_use_typed_",
    "cpl_demo_",
    "cpl_pre_",
    "cpl_ext_",
    "cpl_orig_chip_",
)

CPL_TIMING_PANEL_FIX_ID = "cpl-timing-v2-no-sub-widget-restore"


def is_cpl_ephemeral_widget_key(key: str) -> bool:
    """True for Streamlit widget keys that must not be written via session_state."""
    sk = str(key or "")
    if sk in CPL_WIDGET_PERSIST_SCALAR_KEYS:
        return False
    if any(sk.startswith(prefix) for prefix in CPL_BUILDER_INPUT_PREFIXES):
        return False
    if sk.startswith("cpl_custom_") and sk not in CPL_WIDGET_PERSIST_SCALAR_KEYS:
        # e.g. cpl_custom_Verse text_input — widget-owned, not cpl_custom_text_* builder.
        parts = sk.split("_", 2)
        if len(parts) >= 3 and parts[0] == "cpl" and parts[1] == "custom":
            return True
    return any(sk.startswith(prefix) for prefix in CPL_EPHEMERAL_WIDGET_PREFIXES)

CPL_WIDGET_PERSIST_SCALAR_KEYS = (
    "cpl_finished",
    CPL_LIBRARY_SAVED_SONG_ID_KEY,
    "_cpl_editing_display_key",
    CPL_LAST_DISPLAY_KEY,
    "cpl_edit_section",
    "cpl_name",
    "cpl_title_input",
    "cpl_artist_input",
    "cpl_original_key",
    "cpl_time_signature",
    "cpl_style_early",
    "cpl_bpm_builder",
    "cpl_groove_style",
    CPL_PENDING_CHORD_KEY,
    CPL_PENDING_SECTION_KEY,
)


def should_purge_cpl_widget_key_on_page_start(key: str) -> bool:
    """True for widget keys safe to drop at CPL page start (timing/sub restore fixes)."""
    sk = str(key or "")
    if not is_cpl_ephemeral_widget_key(sk):
        return False
    if any(sk.startswith(prefix) for prefix in CPL_ACTION_BUTTON_PREFIXES):
        return False
    return True


def purge_cpl_ephemeral_widget_keys(session_state: dict) -> None:
    """Remove restored timing/sub widget keys that cause ValueAssignmentNotAllowedError."""
    for key in list(session_state.keys()):
        if should_purge_cpl_widget_key_on_page_start(key):
            session_state.pop(key, None)


def export_cpl_widget_state(session_state: dict) -> dict[str, Any]:
    """Persist CPL bar/subdivision widget keys for cross-refresh restore."""
    import copy

    out: dict[str, Any] = {}
    for key in CPL_WIDGET_PERSIST_SCALAR_KEYS:
        if key in session_state:
            out[key] = copy.deepcopy(session_state[key])
    # Canonical widget keys only — do not export legacy aliases (cpl_bpm, cpl_progression_style).
    # An unmounted widget falls back to the canonical draft: the aliases are seeded
    # once and go stale (Pop) after the user picks Bossa, and restore replays this
    # blob over the draft.
    active = session_state.get(CPL_ACTIVE_KEY)
    active = active if isinstance(active, dict) else {}
    if "cpl_bpm_builder" not in out:
        if active.get("bpm") is not None:
            out["cpl_bpm_builder"] = int(active.get("bpm") or 100)
        elif session_state.get("cpl_bpm") is not None:
            out["cpl_bpm_builder"] = copy.deepcopy(session_state["cpl_bpm"])
    if "cpl_style_early" not in out:
        if str(active.get("progression_style") or "").strip():
            out["cpl_style_early"] = str(active["progression_style"]).strip()
        elif session_state.get("cpl_progression_style"):
            out["cpl_style_early"] = copy.deepcopy(session_state["cpl_progression_style"])
    for key in list(session_state.keys()):
        sk = str(key)
        if any(sk.startswith(prefix) for prefix in CPL_WIDGET_PERSIST_PREFIXES):
            if is_cpl_ephemeral_widget_key(sk):
                continue
            out[sk] = copy.deepcopy(session_state[key])
    return out


def import_cpl_widget_state(session_state: dict, blob: dict[str, Any]) -> None:
    """Restore CPL widget keys before CPL widgets render."""
    import copy

    if not isinstance(blob, dict):
        return
    if session_state.get(CPL_WIDGETS_INITIALIZED_KEY):
        return
    for key, val in blob.items():
        sk = str(key)
        if is_cpl_ephemeral_widget_key(sk):
            continue
        session_state[sk] = copy.deepcopy(val)


def _own_saved_practice_key(session_state: dict, active: dict, home_key: str) -> str:
    """This song's own explicitly saved Practice Key, if it is valid for it; else ``""``.

    Keyed by the song's pick (``custom::<id>``), so one song's key can never be read for another.
    Valid means the same tonal family (major/minor) as the song's Original Key; a key of the other
    mode is ignored rather than converted, and the song opens at its Original Key.
    """
    try:
        from music_theory import key_is_minor
        from songs.music_source import custom_pick_key_for
        from songs.practice_key_state import catalog_pick_has_user_practice_key_override, get_practice_concert_key

        pick = str(custom_pick_key_for(active) or "").strip()
        if not pick.startswith("custom::") or not catalog_pick_has_user_practice_key_override(session_state, pick):
            return ""
        saved = str(get_practice_concert_key(session_state, pick) or "").strip()
        if not saved or not home_key:
            return ""
        if bool(key_is_minor(saved)) != bool(key_is_minor(home_key)):
            return ""
        return saved
    except Exception:
        return ""


def apply_cpl_session_progression(
    session_state: dict,
    active: dict,
    *,
    reset_display_key: bool = False,
) -> None:
    """Install progression as active and reset CPL UI widget cache."""
    incoming = ensure_original_structure(active)
    incoming_name = str(incoming.get("name") or "").strip()
    if incoming_name and incoming_name not in _GENERIC_CPL_TITLES:
        session_state[CPL_TITLE_COMMIT] = incoming_name
        session_state[PENDING_CPL_TITLE] = incoming_name
    else:
        # A blank/generic incoming draft is a NEW song. Leaving the previous song's title
        # tokens in place is what made the editor announce "Editing <the song I just left>"
        # over a fresh draft, and the stale title then travelled with it.
        session_state.pop(CPL_TITLE_COMMIT, None)
        session_state.pop(PENDING_CPL_TITLE, None)
    # The incoming draft has not seeded the Original Key selectbox yet, so nothing sitting
    # in it belongs to this draft. Dropping the stamp stops a still-mounted selectbox from
    # publishing the previous song's Original Key onto the new one.
    _leaving_key = str(session_state.get("cpl_original_key") or "").strip()
    _prev_draft = session_state.get(CPL_ACTIVE_KEY)
    _leaving_id = (
        str(_prev_draft.get("id") or "").strip() if isinstance(_prev_draft, dict) else ""
    )
    session_state.pop(CPL_ORIGINAL_KEY_WIDGET_STAMP, None)
    session_state.pop(CPL_ORIGINAL_KEY_USER_CHOICE, None)
    incoming_id = cpl_working_song_id(incoming)
    _incoming_draft_id = str(incoming.get("id") or "").strip()
    if _leaving_key and _incoming_draft_id and _leaving_id != _incoming_draft_id:
        # Name the one value the adopters must refuse for this draft.
        session_state[CPL_ORIGINAL_KEY_OUTGOING] = {
            "id": _incoming_draft_id,
            "value": _leaving_key,
        }
    else:
        session_state.pop(CPL_ORIGINAL_KEY_OUTGOING, None)
    previous_saved = str(session_state.get(CPL_LIBRARY_SAVED_SONG_ID_KEY) or "").strip()
    keep_library_saved = bool(incoming_id and incoming_id == previous_saved)
    session_state[CPL_ACTIVE_KEY] = incoming
    session_state[CPL_COMMIT_OWNER_ID_KEY] = incoming_id
    try:
        from songs.music_source import custom_pick_key_for as _pick_for

        _chosen = str(_pick_for(incoming) or "").strip()
    except Exception:
        _chosen = ""
    if _chosen.startswith("custom::"):
        session_state[CPL_EXPLICIT_APPLIED_PICK_KEY] = _chosen
    session_state.pop(CPL_EXPLICIT_KEY_EDIT_ID_KEY, None)
    session_state.pop(CPL_EXPLICIT_RENAME_ID_KEY, None)
    session_state.pop("cpl_finished", None)
    if keep_library_saved:
        mark_cpl_library_saved(session_state, incoming_id)
    else:
        clear_cpl_library_saved_state(session_state)
    from custom_progression_lab import cpl_draft_written_key

    home_key = cpl_draft_written_key(session_state[CPL_ACTIVE_KEY])
    home_n = _normalize_cpl_key_token(home_key) or str(home_key or "").strip()
    if home_n and home_n not in _REMOUNT_ORIGINAL_KEYS:
        session_state[PENDING_CPL_ORIGINAL_KEY] = home_n
        session_state[CPL_ORIGINAL_KEY_COMMIT] = home_n
    else:
        session_state.pop(PENDING_CPL_ORIGINAL_KEY, None)
        session_state.pop(CPL_ORIGINAL_KEY_COMMIT, None)
    # The Practice Key this song opens at: its OWN explicitly chosen key (same tonal family as its
    # Original Key), otherwise its Original Key. Never another song's key.
    practice_target = _own_saved_practice_key(session_state, session_state[CPL_ACTIVE_KEY], home_key) or home_key
    if reset_display_key:
        try:
            from practice_setup_globals import DISPLAY_KEY_CHANGE_SOURCE_KEY
            from songs.key_state import DISPLAY_KEY_OWNER_IDENTITY_KEY, PENDING_DISPLAY_KEY

            if _custom_workspace_may_project_global_key(session_state):
                session_state.pop(PENDING_DISPLAY_KEY, None)
                session_state.pop(DISPLAY_KEY_OWNER_IDENTITY_KEY, None)
                session_state.pop(DISPLAY_KEY_CHANGE_SOURCE_KEY, None)
        except ImportError:
            pass
        widgets_locked = False
        try:
            from session_widget_safe import widgets_likely_instantiated

            widgets_locked = widgets_likely_instantiated(session_state)
        except ImportError:
            widgets_locked = bool(
                session_state.get("_streamlit_widgets_locked_this_run")
            )
        # Never mutate/pop the dedicated selectbox key after sidebar instantiate.
        if not widgets_locked:
            session_state.pop(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET, None)
        session_state.pop("_custom_pk_widget_owner_pick", None)
        # When sidebar PK widget is already live, defer via pending + force-home so the
        # next prepare snaps to Original Key even if disk sticky is stale.
        if widgets_locked:
            session_state["_cpl_force_pk_to_home"] = practice_target
        else:
            session_state.pop("_cpl_force_pk_to_home", None)
        # Fresh Custom install starts at Original Key (not a prior song's sticky PK).
        try:
            from songs.music_source import custom_pick_key_for
            from songs.practice_key_state import clear_practice_concert_key, set_practice_concert_key

            pick_key = custom_pick_key_for(session_state[CPL_ACTIVE_KEY])
            try:
                clear_practice_concert_key(session_state, pick_key)
            except Exception:
                pass
            # Explicit selection initialises the song at its own key. A stored key of the WRONG tonal family (stale state from
            # another song) is not the musician's choice: replace it here, in the explicit action (render-time sync
            # routines never persist the read-guard fallback).
            try:
                from songs.practice_key_state import saved_practice_concert_key
                from source_session_state import practice_key_fits_custom_song

                _raw = str(saved_practice_concert_key(session_state, pick_key) or "").strip()
                if _raw and not practice_key_fits_custom_song(session_state, pick_key, _raw):
                    clear_practice_concert_key(session_state, pick_key, force=True)
            except Exception:
                pass
            set_practice_concert_key(session_state, practice_target, pick_key=pick_key)
            # The SBI Custom Practice Key cache belongs to the Custom it was set
            # for, but the save hook replays it onto whichever Custom the SBI
            # identity resolves to now: a different Custom inherited the previous
            # one's key as a user override (Swing in Bb saved and played in Fm).
            try:
                from source_session_state import SBI_CUSTOM_IDENTITY_PICK_KEY

                if str(session_state.get(SBI_CUSTOM_IDENTITY_PICK_KEY) or "").strip() != pick_key:
                    for stale in ("display_key_sbi_custom", "_sbi_custom_visit_pk", SBI_CUSTOM_IDENTITY_PICK_KEY):
                        session_state.pop(stale, None)
            except ImportError:
                pass
        except ImportError:
            pass
        sync_custom_workspace_practice_key(
            session_state,
            practice_key=practice_target,
            active=session_state[CPL_ACTIVE_KEY],
            source="cpl_install_original",
        )
    session_state["_cpl_editing_display_key"] = session_state.get("display_key", home_key)
    clear_cpl_widget_state(session_state)
    reset_cpl_widget_initialization(session_state)
    ensure_cpl_widget_keys_initialized(
        session_state,
        session_state[CPL_ACTIVE_KEY],
        force=True,
    )
    invalidate_cpl_derived_outputs(session_state)


def migrate_cpl_builder_version(session_state: dict) -> None:
    """Upgrade builder metadata without wiping an in-progress draft."""
    stored = session_state.get("cpl_builder_version")
    if stored == CPL_BUILDER_VERSION:
        return
    if CPL_ACTIVE_KEY not in session_state:
        session_state[CPL_ACTIVE_KEY] = default_active_progression()
    else:
        session_state[CPL_ACTIVE_KEY] = ensure_original_structure(session_state[CPL_ACTIVE_KEY])
    session_state["cpl_builder_version"] = CPL_BUILDER_VERSION
    ensure_cpl_widget_keys_initialized(session_state, session_state[CPL_ACTIVE_KEY])


CPL_WIDGETS_INITIALIZED_KEY = "_cpl_widgets_initialized"
CPL_DRAFT_DIRTY_KEY = "_cpl_draft_locally_dirty"


def mark_cpl_draft_locally_dirty(session_state: dict) -> None:
    session_state[CPL_DRAFT_DIRTY_KEY] = True


def clear_cpl_draft_local_dirty(session_state: dict) -> None:
    session_state.pop(CPL_DRAFT_DIRTY_KEY, None)


def reconcile_cpl_restored_session(session_state: dict) -> None:
    """After cloud restore, merge widget blob into canonical draft once."""
    if CPL_ACTIVE_KEY not in session_state:
        return
    session_state.pop(CPL_WIDGETS_INITIALIZED_KEY, None)
    ensure_cpl_widget_keys_initialized(
        session_state,
        session_state[CPL_ACTIVE_KEY],
        force=False,
    )


def reset_cpl_widget_initialization(session_state: dict) -> None:
    """Allow a one-time widget seed from canonical draft (load/new/cloud restore)."""
    session_state.pop(CPL_WIDGETS_INITIALIZED_KEY, None)


def ensure_cpl_widget_keys_initialized(
    session_state: dict,
    active: dict,
    *,
    force: bool = False,
) -> dict:
    """Seed CPL widget keys once per session; widgets stay source of truth until reset."""
    if session_state.get(CPL_WIDGETS_INITIALIZED_KEY):
        return ensure_original_structure(session_state.get(CPL_ACTIVE_KEY) or active)
    seed_cpl_draft_widgets_from_active(session_state, active, force=force)
    active = sync_cpl_draft_widgets_to_active(
        session_state,
        ensure_original_structure(session_state.get(CPL_ACTIVE_KEY) or active),
    )
    session_state[CPL_ACTIVE_KEY] = active
    session_state[CPL_WIDGETS_INITIALIZED_KEY] = True
    return active


def cpl_draft_chord_count(active: dict) -> int:
    """Count chord entries across all CPL sections."""
    home = ensure_all_cpl_sections((active or {}).get("original_sections"))
    return sum(len(home.get(name) or []) for name in CPL_EDITABLE_SECTIONS)


CPL_DRAFT_WIDGET_KEYS: tuple[str, ...] = (
    "cpl_title_input",
    "cpl_artist_input",
    "cpl_time_signature",
    "cpl_bpm_builder",
    "cpl_style_early",
    "cpl_original_key",
    "cpl_edit_section",
)


# The song id the live CPL widgets were last seeded for. Widgets belong to ONE song; copying them into a
# different song's draft stamped the previous song's title/artist/key/tempo/style onto it (and a changed
# Original Key then transposed its saved chords).
CPL_WIDGET_OWNER_ID_KEY = "_cpl_widget_owner_id"


def seed_cpl_draft_widgets_from_active(
    session_state: dict,
    active: dict,
    *,
    force: bool = False,
) -> None:
    """Seed Streamlit widget keys from canonical draft fields before widgets render."""
    active = ensure_original_structure(active)
    session_state[CPL_WIDGET_OWNER_ID_KEY] = str(active.get("id") or "").strip()
    values = {
        "cpl_title_input": str(active.get("name") or "My Progression"),
        "cpl_artist_input": str(active.get("artist") or ""),
        "cpl_name": str(active.get("name") or "My Progression"),
        "cpl_time_signature": str(active.get("time_signature") or "4/4"),
        "cpl_bpm_builder": int(active.get("bpm", 100) or 100),
        "cpl_bpm": int(active.get("bpm", 100) or 100),
        "cpl_style_early": str(active.get("progression_style") or "Pop"),
        "cpl_progression_style": str(active.get("progression_style") or "Pop"),
        "cpl_original_key": cpl_draft_written_key(active),
    }
    if force:
        # Streamlit keeps prior widget values unless keys are cleared before reseeding.
        for key in values:
            session_state.pop(key, None)
    wrote_key = False
    for key, val in values.items():
        if force or key not in session_state:
            session_state[key] = val
            if key == "cpl_original_key":
                wrote_key = True
    if wrote_key:
        # We put this value in the box for THIS draft, so record it as ours. Without the
        # stamp the ownership check in sync_cpl_draft_widgets_to_active rejects the value
        # it just asked to be seeded, and every run re-seeds every widget - resetting the
        # title box and the style selector under a musician still using them.
        _stamp_cpl_original_key_widget(
            session_state, str(values["cpl_original_key"] or ""), active
        )


def is_generic_cpl_title(title: object) -> bool:
    return str(title or "").strip() in _GENERIC_CPL_TITLES


def resolve_cpl_saved_title(session_state: dict, active: dict | None = None) -> str:
    """Named Trial Song outranks a remounted My Progression shell."""
    widget = str(
        session_state.get("cpl_title_input") or session_state.get("cpl_name") or ""
    ).strip()
    pending = str(
        session_state.get(PENDING_CPL_TITLE) or session_state.get(CPL_TITLE_COMMIT) or ""
    ).strip()
    stored = str((active or {}).get("name") or "").strip()
    for cand in (widget, pending, stored):
        if cand and not is_generic_cpl_title(cand):
            return cand
    return stored or widget or "My Progression"


def commit_user_title(
    session_state: dict,
    title: str,
    *,
    active: dict | None = None,
    assign_widget: bool = True,
) -> dict:
    """Seal a named Custom title so remounted My Progression cannot overwrite it."""
    active = ensure_original_structure(active or cpl_active_from_session(session_state))
    name = str(title or "").strip()
    if is_generic_cpl_title(name):
        return active
    session_state[CPL_TITLE_COMMIT] = name
    session_state[PENDING_CPL_TITLE] = name
    session_state[CPL_COMMIT_OWNER_ID_KEY] = str(active.get("id") or "").strip()
    active["name"] = name
    session_state[CPL_ACTIVE_KEY] = active
    if assign_widget and not session_state.get(CPL_TITLE_MOUNTED_KEY):
        session_state["cpl_title_input"] = name
        session_state["cpl_name"] = name
    return active


def apply_pending_custom_title(session_state: dict, active: dict) -> dict:
    """Re-seed the title widget from the committed name before it remounts generic."""
    active = ensure_original_structure(active)
    committed = str(
        session_state.get(PENDING_CPL_TITLE)
        or session_state.get(CPL_TITLE_COMMIT)
        or active.get("name")
        or ""
    ).strip()
    if is_generic_cpl_title(committed):
        return active
    widget = str(session_state.get("cpl_title_input") or "").strip()
    if not session_state.get(CPL_TITLE_MOUNTED_KEY) and is_generic_cpl_title(widget):
        session_state["cpl_title_input"] = committed
        session_state["cpl_name"] = committed
    if is_generic_cpl_title(str(active.get("name") or "")):
        active["name"] = committed
        session_state[CPL_ACTIVE_KEY] = active
    return active


def on_cpl_title_input_change() -> None:
    """Streamlit on_change — lock the typed title before the next remount."""
    import streamlit as st

    title = str(st.session_state.get("cpl_title_input") or "").strip()
    _draft = cpl_active_from_session(st.session_state)
    _own = str(st.session_state.get(CPL_WIDGET_OWNER_ID_KEY) or "").strip()
    if _own and _own != str(_draft.get("id") or "").strip():
        return  # the title box still shows another song
    _was = str(_draft.get("name") or "").strip()
    commit_user_title(st.session_state, title, assign_widget=False)
    if title and not is_generic_cpl_title(title) and title != _was:
        st.session_state[CPL_EXPLICIT_RENAME_ID_KEY] = str(_draft.get("id") or "").strip()


def sync_cpl_draft_widgets_to_active(session_state: dict, active: dict) -> dict:
    """Copy live CPL widget values into the canonical draft blob."""
    active = ensure_original_structure(_detached_draft(session_state, active))
    owner = str(session_state.get(CPL_WIDGET_OWNER_ID_KEY) or "").strip()
    draft_id = str(active.get("id") or "").strip()
    if owner and draft_id and owner != draft_id:
        # These widgets still show ANOTHER song. Never copy them into this draft; ask for a re-seed
        # from the draft (the page consumes this flag before its widgets render).
        session_state["_cpl_reseed_widgets_from_active"] = True
        return active
    if "cpl_title_input" in session_state or "cpl_name" in session_state:
        title = resolve_cpl_saved_title(session_state, active)
        active["name"] = title
        if not is_generic_cpl_title(title):
            session_state[CPL_TITLE_COMMIT] = title
            session_state[PENDING_CPL_TITLE] = title
    if "cpl_artist_input" in session_state:
        active["artist"] = str(session_state.get("cpl_artist_input") or "").strip()
    if "cpl_time_signature" in session_state:
        ts = str(session_state.get("cpl_time_signature") or "4/4").strip()
        if ts in CPL_TIME_SIGNATURES:
            active["time_signature"] = ts
    if "cpl_bpm_builder" in session_state:
        active["bpm"] = int(session_state.get("cpl_bpm_builder") or 100)
    elif "cpl_bpm" in session_state:
        active["bpm"] = int(session_state.get("cpl_bpm") or 100)
    if "cpl_style_early" in session_state:
        style = str(session_state.get("cpl_style_early") or "Pop").strip()
        if style in CPL_PROGRESSION_STYLES:
            active["progression_style"] = style
    elif "cpl_progression_style" in session_state:
        style = str(session_state.get("cpl_progression_style") or "Pop").strip()
        if style in CPL_PROGRESSION_STYLES:
            active["progression_style"] = style
    if "cpl_original_key" in session_state:
        picked = str(session_state.get("cpl_original_key") or "C").strip() or "C"
        if cpl_original_key_widget_is_stale(session_state, active):
            # SECOND adopter of this widget, and the one that actually leaked. The owner
            # check above cannot catch it: apply_cpl_session_progression advances the owner
            # id to the new draft, so after New song owner == draft_id and a selectbox
            # still mounted from the PREVIOUS song sails through. Refusing it at the
            # pre-mount hook was not enough, because this runs after the selectbox renders
            # and copies the value in again. Ask the page to re-seed from the draft
            # instead; it consumes this flag before its widgets render.
            session_state["_cpl_reseed_widgets_from_active"] = True
        else:
            session_state.pop("_cpl_original_key_user_edit", False)
            active = commit_user_original_key(
                session_state,
                picked,
                active=active,
                source="widget",
                assign_widget=False,
            )
    else:
        pending = str(session_state.get(PENDING_CPL_ORIGINAL_KEY) or "").strip()
        _own = str(session_state.get(CPL_COMMIT_OWNER_ID_KEY) or "").strip()
        if pending and _own and _own != str(active.get("id") or "").strip():
            pending = ""  # written for another song: never applied to this draft
        if pending:
            active = commit_user_original_key(
                session_state,
                pending,
                active=active,
                source="pending",
                assign_widget=False,
            )
    return active


def persist_cpl_draft_state(st) -> bool:
    """Flush CPL draft to local/cloud persistence."""
    import time

    ss = st.session_state
    ss["_cpl_last_persist_attempt_at"] = time.time()
    ok = False
    cloud_ok = False
    block_reason = str(ss.get("_suite_autosave_block_reason") or "").strip() or None
    try:
        from music_persistent_state import flush_active_song_edits_and_save

        ok = bool(flush_active_song_edits_and_save(st, reason="cpl_draft_edit"))
        cloud_ok = bool(ss.get("_suite_persist_last_save_cloud"))
        block_reason = str(
            ss.get("_suite_autosave_block_reason")
            or ss.get("_suite_autosave_blocked_after_restore")
            or block_reason
            or ""
        ).strip() or None
        ss["_cpl_last_persist_ok"] = ok
        ss["_cpl_last_cloud_save_ok"] = cloud_ok
        ss["_cpl_last_persist_error"] = None if ok else (
            block_reason or str(ss.get("_suite_autosave_cloud_blocked_reason") or "save_failed")
        )
        if ok:
            clear_cpl_draft_local_dirty(ss)
            ss.pop("_cpl_allow_section_shrink", None)
    except Exception as exc:
        ss["_cpl_last_persist_ok"] = False
        ss["_cpl_last_cloud_save_ok"] = False
        ss["_cpl_last_persist_error"] = str(exc)
    try:
        exported = export_cpl_widget_state(ss)
        ss["_cpl_last_exported_widget_state"] = copy.deepcopy(exported)
        ss["_cpl_last_exported_widget_keys"] = sorted(str(k) for k in exported.keys())
    except Exception:
        ss["_cpl_last_exported_widget_state"] = {}
        ss["_cpl_last_exported_widget_keys"] = []
    ss["_cpl_last_autosave_block_reason"] = block_reason
    return ok


def detach_active_from_library(session_state: dict) -> dict | None:
    """Make sure the working draft is NOT a stored library record.

    Some install paths (Songs-page restore, last-Custom restore) hand the library record itself to
    ``CPL_ACTIVE_KEY``. Every later edit of the draft (title, key, tempo, style, transposition) then
    rewrote the SAVED song in place - no save, no new timestamp. The draft is replaced by a deep copy so
    a saved song changes only through an intentional save that targets it.
    """
    active = session_state.get(CPL_ACTIVE_KEY)
    store = session_state.get(CPL_SAVED_KEY)
    if not isinstance(active, dict) or not isinstance(store, dict):
        return active if isinstance(active, dict) else None
    shared = active.get("original_sections")
    for rec in store.values():
        if not isinstance(rec, dict):
            continue
        if rec is active or (shared is not None and rec.get("original_sections") is shared):
            clone = copy.deepcopy(active)
            session_state[CPL_ACTIVE_KEY] = clone
            return clone
    return active


def _detached_draft(session_state: dict, active: dict) -> dict:
    """``active`` itself unless it is a stored library record, in which case a deep copy that replaces it as the draft."""
    store = session_state.get(CPL_SAVED_KEY)
    if isinstance(store, dict) and isinstance(active, dict):
        shared = active.get("original_sections")
        for rec in store.values():
            if isinstance(rec, dict) and (rec is active or (shared is not None and rec.get("original_sections") is shared)):
                clone = copy.deepcopy(active)
                if session_state.get(CPL_ACTIVE_KEY) is active:
                    session_state[CPL_ACTIVE_KEY] = clone
                return clone
    return active


def cpl_active_from_session(session_state: dict) -> dict:
    """Read the canonical CPL draft from session_state (never a stored library record)."""
    detach_active_from_library(session_state)
    return ensure_original_structure(session_state.get(CPL_ACTIVE_KEY) or default_active_progression())


def cpl_save_draft(
    session_state: dict,
    active: dict,
    sections: dict | None = None,
    *,
    persist: bool = True,
    st: Any | None = None,
) -> dict:
    """Single write path: widgets → draft blob → session → optional cloud persist."""
    detach_active_from_library(session_state)
    active = ensure_original_structure(session_state.get(CPL_ACTIVE_KEY) or active)
    chords_before = _record_chord_count(active)
    active = sync_cpl_draft_widgets_to_active(session_state, active)
    home = (
        ensure_all_cpl_sections(sections)
        if sections is not None
        else ensure_all_cpl_sections(active.get("original_sections"))
    )
    if chords_before > 0 and _record_chord_count({"original_sections": home}) == 0:
        # This draft HAD chords and the user's edit removed them: a deliberate emptying of THIS song.
        session_state[USER_EMPTIED_SONG_ID_KEY] = str(active.get("id") or "").strip()
    active["user_locked_home_key"] = True
    active = commit_home_sections(active, home)
    session_state[CPL_ACTIVE_KEY] = active
    mark_cpl_draft_locally_dirty(session_state)
    if persist and st is not None:
        persist_cpl_draft_state(st)
    return active


def list_saved_progression_names(store: dict) -> list[str]:
    return sorted(str(k) for k in (store or {}).keys())


def saved_progression_label(store: dict, key: str) -> str:
    """Picker label for a library key. Two songs must never look alike: when a record's title differs from its
    library key, or another song shows the same title, the label carries the stable id suffix."""
    store = store if isinstance(store, dict) else {}
    rec = store.get(key) if isinstance(store.get(key), dict) else {}
    title = str(rec.get("name") or key).strip() or str(key)
    sid = str(rec.get("id") or "").strip()
    titles = [
        str((r.get("name") if isinstance(r, dict) else "") or k).strip() for k, r in store.items()
    ]
    if titles.count(title) > 1 or title != str(key):
        return f"{key} → {title} · #{sid[:6]}" if title != str(key) and sid else (f"{title} · #{sid[:6]}" if sid else title)
    return title


_QUALITY_REPLACING_EDITS: frozenset[str] = frozenset([
    "dim", "dim7", "aug", "sus2", "sus4",
    "m7", "mMaj7", "m7b5", "m9", "m11", "m13", "m6",
])


def apply_quick_chord_edit(chord: str, edit_key: str) -> str:
    """Apply an extension/quality edit to a chord, preserving enharmonic spelling.

    For extensions like "7", "6", "9" etc., the existing quality is preserved:
    Fm + 6 = Fm6, Dm + 7 = Dm7.

    For quality-replacing edits like "dim", "aug", "sus2", "m7" etc., only
    the root note is kept: C + dim = Cdim, Fm + sus2 = Fsus2.
    """
    raw = normalize_chord_symbol(chord)
    if not raw:
        return ""
    slash_bass = ""
    head = raw
    if "/" in raw:
        head, bass = raw.split("/", 1)
        slash_bass = f"/{bass.strip()}"

    root, existing_suffix = extract_chord_root_and_suffix(head)
    if not root:
        root = head
        existing_suffix = ""

    if edit_key in _QUALITY_REPLACING_EDITS:
        return f"{root}{edit_key}{slash_bass}"
    else:
        base_quality = ""
        if existing_suffix.startswith("m") and not existing_suffix.startswith("maj"):
            base_quality = "m"
        return f"{root}{base_quality}{edit_key}{slash_bass}"


def chord_with_bass(chord: str, bass_note: str) -> str:
    raw = normalize_chord_symbol(chord)
    bass = str(bass_note or "").strip()
    if not raw or not bass:
        return raw
    head = raw.split("/", 1)[0]
    root = chord_root(head)
    suffix = head[len(root) :]
    bass_root = chord_root(bass.split("/", 1)[0])
    return f"{root}{suffix}/{bass_root}"


def display_entries_for_section(active: dict, display_key: str, section_name: str) -> list[dict]:
    """Chord entries for one section, transposed to the sidebar display key."""
    home = written_home_key(active)
    home_sections = active.get("original_sections") or {}
    if section_name == "Full Song":
        merged: list[dict] = []
        for name in CPL_EDITABLE_SECTIONS:
            merged.extend(home_sections.get(name) or [])
        home_entries = merged
    else:
        home_entries = list(home_sections.get(section_name) or [])
    if display_key == home:
        return [dict(e) for e in home_entries]
    steps = semitone_distance(home, display_key)
    out = []
    for entry in home_entries:
        if is_repeat_entry(entry):
            out.append(
                {
                    "repeat": True,
                    "bars": max(1, int(entry.get("bars", 1) or 1)),
                }
            )
            continue
        ch = normalize_chord_symbol(entry.get("chord", ""))
        if not ch or ch == "%":
            continue
        out.append({
            "chord": transpose_chord(ch, steps, reference_key=display_key),
            "bars": max(1, int(entry.get("bars", 1) or 1)),
        })
    return out


def cpl_transpose_explanation_markdown(
    home_key: str,
    practice_key: str,
    original_sections,
    display_sections,
) -> str:
    """Beginner-friendly explanation of written vs practice key for the CPL page."""
    home_key = str(home_key or "C")
    practice_key = str(practice_key or home_key)
    steps = semitone_distance(home_key, practice_key)
    orig_line = format_chord_bar_line(original_sections)
    trans_line = format_chord_bar_line(display_sections)

    if steps == 0:
        shift_note = (
            f"Right now both keys are **{home_key}**, so the chords you see are exactly "
            "what you typed in the written key."
        )
    else:
        shift_note = (
            f"The app moved every chord **{'+' if steps else ''}{steps} semitone(s)** "
            f"from **{home_key}** to **{practice_key}** for display, backing track, and exercises."
        )

    example_home = format_chord_bar_line(
        {
            "Example": [
                {"chord": "Am", "bars": 1},
                {"chord": "Dm", "bars": 1},
                {"chord": "G", "bars": 1},
            ]
        }
    )
    example_practice = format_chord_bar_line(
        {
            "Example": [
                {"chord": "Gm", "bars": 1},
                {"chord": "Cm", "bars": 1},
                {"chord": "F", "bars": 1},
            ]
        }
    )

    return f"""### How keys work in Custom Progression Lab

**Written / Home Key — {home_key}**  
The **tonal center** of your progression (where the harmony belongs). Chords below are stored in this key.

**Practice / Concert Key — {practice_key}**  
From the **sidebar** — the key you want to **practice and hear** right now. The app transposes from home → practice.

#### Example
| | |
|---|---|
| Home key **G** (tonal center) | {example_home} |
| Practice key **F** (sidebar) | {example_practice} |

#### Your progression right now
{shift_note}

**Original chords (home key {home_key}):**  
`{orig_line}`

**Practice chords (display key {practice_key}):**  
`{trans_line}`

*Edit chord boxes in the **home** key. Change the sidebar practice key to move everything up or down without retyping.*
"""


def transpose_debug_lines(active, display_key):
    """Human-readable transpose state for UI debugging."""
    active = ensure_original_structure(active)
    home = active.get("original_key_center", "C")
    steps = semitone_distance(home, display_key)
    original_flat = all_chords_from_lab_sections(active.get("original_sections") or {})
    display_flat = all_chords_from_lab_sections(display_sections_for_key(active, display_key))
    first_orig = original_flat[0] if original_flat else "(none)"
    first_disp = display_flat[0] if display_flat else "(none)"
    lines = [
        f"**Written / Home key:** {home}",
        f"**Practice / Display key:** {display_key}",
        f"**Transpose:** {'+' if steps else ''}{steps} semitone(s)",
        f"**First chord (written):** {first_orig}",
        f"**First chord (practice):** {first_disp}",
    ]
    if len(original_flat) >= 4:
        sample_orig = " | ".join(original_flat[:4])
        sample_disp = " | ".join(display_flat[:4])
        lines.append(f"**First four (written):** {sample_orig}")
        lines.append(f"**First four (practice):** {sample_disp}")
    return lines


_REPEAT_RE = re.compile(
    r"\s*[x×*]\s*(\d+)\s*$",
    re.IGNORECASE,
)
# Whitespace-around `/` means "two chords inside one bar". A bare `/`
# (e.g. ``D/F#``) stays a slash chord. The regex requires at least
# one whitespace character on either side of the slash.
_SPLIT_BAR_RE = re.compile(r"\s+/\s+")
# Chart-author shorthand for "rhythmic hit / stop-time" bars: any of
# ``Bm hit``, ``Bm hits``, ``Bm.hit``, ``Bm!`` followed by end of bar.
_HIT_TRAILER_RE = re.compile(
    r"\s*(?:!\.?|\.hit|\s+hit(?:s|stop)?|\s+stop[\- ]?time)\s*$",
    re.IGNORECASE,
)


def _is_rest_token(text: str) -> bool:
    """Plain rest markers (``rest``, ``-``, ``—``) parsed as N.C."""
    cleaned = str(text or "").strip().lower()
    return cleaned in {"rest", "tacet", "-", "—", "–"}


def _bar_to_entry(bar_text: str) -> dict | None:
    """Parse a single bar string into a CPL entry.

    Recognises:

    * ``"Bm"``                  -> normal bar
    * ``"Bm.hit"`` / ``"Bm hit"`` / ``"Bm!"`` -> stop-time hit bar
    * ``"Bm / Em"`` (with whitespace) -> half-bar split = ``"Bm|Em"``
    * ``"D/F#"`` (no whitespace) -> slash chord, untouched
    * ``"N.C."`` / ``"rest"`` / ``"-"`` -> tacet bar (``"N.C."``)
    """
    raw = str(bar_text or "").strip()
    if not raw:
        return None

    # Tacet / rest markers collapse to the canonical ``N.C.`` token.
    if _is_rest_token(raw) or _is_no_chord_token(raw):
        return {"chord": "N.C.", "bars": 1}

    # Half-bar split: ``"Bm / Em"`` -> ``"Bm|Em"`` (one bar, two
    # equal chords). The outer split is on whitespace-padded ``/`` so
    # bare slash chords like ``D/F#`` survive intact.
    if _SPLIT_BAR_RE.search(raw):
        sub_parts = [
            normalize_chord_symbol(p) for p in _SPLIT_BAR_RE.split(raw)
        ]
        sub_parts = [p for p in sub_parts if p]
        if len(sub_parts) >= 2:
            return {"chord": _join_subs(sub_parts), "bars": 1}

    # Hit / stop-time trailer: ``Bm hit``, ``Bm.hit``, ``Bm!``.
    hit_match = _HIT_TRAILER_RE.search(raw)
    if hit_match:
        chord_part = raw[: hit_match.start()].strip()
        chord_part = normalize_chord_symbol(chord_part)
        if chord_part:
            return {"chord": _make_hit_token(chord_part), "bars": 1}

    # Plain chord — possibly already a hit token (``"Bm.hit"``) which
    # ``normalize_chord_symbol`` will preserve as-is.
    chord = normalize_chord_symbol(raw)
    if not chord:
        return None
    return {"chord": chord, "bars": 1}


def parse_chord_line(line):
    """Parse a chart line into ``[{chord, bars, ...}, ...]`` entries.

    Supports the lead-sheet notations that real chord charts use:

    * Bar separators: ``|`` (preferred), ``,``, or whitespace.
    * Repeats: ``"Bm x2"`` / ``"Bm × 4"`` / ``"Bm * 3"`` -> the
      preceding chord expanded N times.
    * Half-bar splits: ``"Bm / Em"`` (whitespace around the slash) ->
      one bar with two equal sub-chords. Bare ``"D/F#"`` keeps its
      slash-bass meaning.
    * No-chord / tacet: ``"N.C."`` / ``"rest"`` / ``"-"`` /
      ``"(N.C.)"``.
    * Stop-time hits: ``"Bm hit"`` / ``"Bm.hit"`` / ``"Bm!"`` -> bar
      stings on beat 1, drums lay out for the rest of the bar.

    Examples::

        parse_chord_line("Bm | Em | G | A")
        parse_chord_line("Bm x2 | Em | G | A")
        parse_chord_line("Bm / Em | G / A")
        parse_chord_line("N.C. | N.C. | Bm | Em")
        parse_chord_line("Bm hit | rest | G | A")
    """
    if not line:
        return []

    # Normalize separators. ``|`` and ``,`` both split bars. We do not
    # collapse whitespace yet because ``Bm x2`` and ``Bm / Em`` need
    # their internal spaces preserved.
    raw = str(line).replace("|", ",")

    # Split on commas first; if the user wrote a single-comma-free
    # whitespace list (e.g. ``"Bm Em G A"``) fall back to whitespace
    # tokenisation for that part. We refuse the whitespace fallback
    # when the chunk already contains rich tokens (`x2`, `/`, `hit`,
    # `N.C.`, `(...)`) - those need explicit comma/bar separators
    # to disambiguate from bar-internal whitespace.
    chunks: list[str] = []
    for chunk in raw.split(","):
        chunk = chunk.strip()
        if not chunk:
            continue
        is_rich = bool(
            re.search(r"[x×*]\s*\d", chunk, re.IGNORECASE)
            or re.search(r"\s+/\s+", chunk)
            or re.search(r"hit|stop|rest|n\.?c\.?", chunk, re.IGNORECASE)
            or "/" in chunk and re.search(r"[A-Ga-g]", chunk.split("/")[1] or "")
            or re.search(r"\(.*\)", chunk)
        )
        if "," in chunk or is_rich:
            chunks.append(chunk)
            continue
        sub_words = chunk.split()
        # Only fall back to whitespace tokenisation when the chunk
        # looks like a list of plain chord tokens.
        if (
            len(sub_words) > 1
            and all(re.fullmatch(r"[A-Ga-g][^\s]*", w) for w in sub_words)
        ):
            chunks.extend(sub_words)
        else:
            chunks.append(chunk)

    out: list[dict] = []
    for chunk in chunks:
        # Repeat trailer ``" x2"`` / ``" ×3"`` applies to the bar
        # that immediately precedes it (i.e. the rest of this chunk).
        repeat_match = _REPEAT_RE.search(chunk)
        repeat_count = 1
        if repeat_match:
            try:
                repeat_count = max(1, min(64, int(repeat_match.group(1))))
            except (TypeError, ValueError):
                repeat_count = 1
            chunk = chunk[: repeat_match.start()].strip()

        entry = _bar_to_entry(chunk)
        if not entry:
            continue
        for _ in range(repeat_count):
            # ``copy()`` so the caller can mutate one without
            # spooking the others.
            out.append(dict(entry))
    return out


def flatten_sections_to_events(sections):
    events = []
    ordered_names = [n for n in CPL_EDITABLE_SECTIONS if (sections or {}).get(n)]
    for section_name in (sections or {}):
        if section_name not in ordered_names and section_name != "Full Song":
            ordered_names.append(section_name)
    for section_name in ordered_names:
        entries = (sections or {}).get(section_name) or []
        if not entries:
            continue
        section_bars = 0
        expanded = expand_entries_to_chords(entries)
        section_bars = len(expanded)
        for idx, chord in enumerate(expanded):
            events.append(
                {
                    "chord": chord,
                    "section": section_name,
                    "bar_in_section": idx,
                    "section_bars": max(1, section_bars),
                }
            )
    return events


def sections_to_chord_lists(sections):
    out = {}
    for name, entries in (sections or {}).items():
        chords = expand_entries_to_chords(entries)
        if chords:
            out[name] = chords
    return out


def all_chords_from_lab_sections(sections):
    chords = []
    for _name, chs in sections_to_chord_lists(sections).items():
        chords.extend(chs)
    return chords


def tonal_center_markdown(sections, stored_home_key: str | None = None) -> str:
    analysis = analyze_tonal_center(sections, user_home_key=stored_home_key)
    lines = [analysis["summary"]]
    if analysis.get("roman"):
        lines.append(f"Roman numerals (in {analysis['storage_key']}): {analysis['roman']}")
    if analysis.get("reasons"):
        lines.append("Why: " + "; ".join(analysis["reasons"]))
    stored = stored_home_key or "C"
    detected = analysis.get("storage_key", "C")
    if stored != detected and analysis.get("confidence_score", 0) >= 0.45:
        lines.append(
            f"Stored written/home key is **{stored}**, but the chord movement suggests **{analysis['primary_label']}**."
        )
    return "\n\n".join(lines)


def maybe_update_inferred_home_key(active: dict, *, min_confidence: float = 0.45) -> dict:
    """Backward-compatible alias for sync_written_home_key."""
    return sync_written_home_key(active, min_confidence=min_confidence)


def estimate_key_center(sections, fallback="C"):
    """Backward-compatible: return best tonal-center label (not a blind root count)."""
    analysis = analyze_tonal_center(sections)
    if analysis.get("chords_count", 0) < 1:
        return fallback
    return analysis.get("primary_label", fallback)


def commit_display_sections_to_original(active, display_sections, display_key):
    """Transpose practice-view chords back into written/home key storage."""
    active = ensure_original_structure(active)
    home = written_home_key(active)
    active["original_sections"] = transpose_lab_sections(
        display_sections,
        display_key,
        home,
    )
    return sync_written_home_key(active)


def detect_progression_patterns(chords, key_center):
    findings = []
    if not chords:
        return findings
    pattern = first_matching_pattern(chords, key_center)
    if pattern:
        findings.append(pattern)

    key_pc = NOTE_TO_PC.get(chord_root(key_center))
    if key_pc is None:
        return findings

    roots = [root_pc(ch) for ch in chords]
    rel = [None if pc is None else (pc - key_pc) % 12 for pc in roots]

    # ii-V-I (any start)
    for i in range(len(rel) - 2):
        if rel[i : i + 3] == [2, 7, 0]:
            findings.append("ii-V-I resolution (local)")
            break

    # circle of fifths descent
    if len(rel) >= 3:
        fifths = 0
        for i in range(len(rel) - 1):
            if rel[i] is not None and rel[i + 1] is not None and (rel[i] - rel[i + 1]) % 12 == 7:
                fifths += 1
        if fifths >= 2:
            findings.append("circle-of-fifths root motion")

    # blues fragment (I, IV, I, V or similar)
    if len(rel) >= 4 and rel[0] == 0 and 5 in rel[:4] and 7 in rel[:4]:
        findings.append("blues / dominant-cycle movement")

    # minor-key: i -> iv -> V
    if len(rel) >= 3 and rel[0] == 9 and rel[1] == 5 and rel[2] == 7:
        findings.append("minor-key motion (i-iv-V)")

    qualities = [chord_quality(ch) for ch in chords]
    if any("half-diminished" in q for q in qualities) and any("dominant" in q for q in qualities):
        if "minor ii-V tension" not in findings:
            findings.append("minor ii-V language")

    # modal mixture hint: bVI or bVII in major
    if key_pc is not None and any(r in (8, 10) for r in rel if r is not None):
        if 0 in rel or 9 in rel:
            findings.append("possible modal mixture (borrowed color)")

    # dominant resolution moments
    for i, ch in enumerate(chords):
        from music_theory import classify_chord_quality

        if classify_chord_quality(ch) == "dom" and i + 1 < len(chords):
            nxt = chords[i + 1]
            if chord_quality(nxt) in ("major", "major seventh", "minor"):
                findings.append(f"dominant resolution: {ch} -> {nxt}")
                break

    return list(dict.fromkeys(findings))


def tension_resolution_notes(chords, key_center):
    if len(chords) < 2:
        return ["Single-chord or static harmony — focus on groove and melodic rhythm."]
    lines = []
    for i, ch in enumerate(chords):
        q = chord_quality(ch)
        if "dominant" in q or "diminished" in q or "half-diminished" in q:
            target = chords[i + 1] if i + 1 < len(chords) else chords[0]
            lines.append(f"Tension at **{ch}** — aim for resolution into **{target}**.")
    if not lines:
        lines.append("Harmony is mostly stable — create interest with rhythm, register, and phrasing.")
    return lines[:4]


def suggested_scales_for_chord(ch, key_center):
    q = chord_quality(ch)
    root = chord_root(ch)
    if "dominant" in q:
        return [f"{root} mixolydian", f"{root} diminished whole-half (passing)", "altered dominant (advanced)"]
    if "minor seventh" in q or q == "minor":
        return [f"{root} dorian", f"{root} minor pentatonic", f"{root} melodic minor (jazz)"]
    if "major seventh" in q:
        return [f"{root} major scale", f"{root} lydian (for #11 color)"]
    if "half-diminished" in q:
        return [f"{root} locrian", f"{root} locrian #2", "super Locrian / altered (over V)"]
    if q == "augmented":
        return [f"{root} whole-tone fragments", f"{root} melodic minor (Lydian aug)"]
    if q == "suspended":
        return [f"{root} mixolydian", f"{root} major pentatonic", f"{root} dorian (sus color)"]
    return [f"{root} major scale", f"{root} major pentatonic"]


def harmonic_analysis_markdown(sections, key_center, time_signature="4/4"):
    chord_lists = sections_to_chord_lists(sections)
    all_chords = all_chords_from_lab_sections(sections)
    analysis = analyze_tonal_center(sections, user_home_key=key_center)
    est_key = analysis.get("primary_label", key_center)
    lines = [
        "# Harmonic Analysis",
        f"**Practice / display key:** {key_center} | **Harmonic analysis:** {analysis.get('summary', est_key)}",
        f"**Time signature:** {time_signature}",
        "",
        "## Progression patterns",
    ]
    analysis_key = analysis.get("storage_key", key_center)
    patterns = detect_progression_patterns(all_chords, analysis_key)
    if patterns:
        lines.extend(f"- {p}" for p in patterns)
    else:
        lines.append("- No standard pop/jazz cell detected yet — listen for bass direction and dominant arrivals.")

    lines.append("\n## Roman numeral sketch")
    roman = analysis.get("roman") or roman_path(all_chords, analysis_key, limit=12)
    lines.append(f"- {roman or 'Add more chords to see a Roman numeral path.'}")

    lines.append("\n## Tension and resolution")
    lines.extend(f"- {n}" for n in tension_resolution_notes(all_chords, analysis_key))

    if analysis.get("reasons"):
        lines.append("\n## Tonal center clues")
        lines.extend(f"- {r}" for r in analysis["reasons"])

    lines.append("\n## Section breakdown")
    for sec, chords in chord_lists.items():
        lines.extend(section_analysis_lines(sec, chords, analysis_key))

    lines.append("\n## Scales / modes (by chord)")
    seen = set()
    for ch in all_chords[:8]:
        if ch in seen:
            continue
        seen.add(ch)
        scales = suggested_scales_for_chord(ch, analysis_key)
        lines.append(f"- **{ch}:** {', '.join(scales[:2])}")

    return "\n".join(lines)


def _instrument_exercise_block(instrument, level, focus, chords, key_center, groove_style, patterns):
    blocks = []
    inst = instrument or "General"
    pat_text = ", ".join(patterns[:3]) if patterns else "your progression"

    if inst in ["Saxophone", "Flute", "Trumpet", "Clarinet"]:
        blocks.append("### Horn / wind practice")
        blocks.append("- Play chord tones through each change: root, 3rd, 5th, 7th (where present).")
        blocks.append("- Target **3rds and 7ths** on strong beats; use lighter articulation on stable chords.")
        blocks.append("- Write a **guide-tone line** (3rd to 3rd, 7th to 3rd) through two passes.")
        blocks.append("- Add **approach notes** (half-step above/below) into target tones on beats 1 and 3.")
        if "ii-V-I" in pat_text:
            blocks.append("- On ii-V-I: use dorian on ii, mixolydian/altered on V, resolve to chord tones on I.")
        if level == "Advanced":
            blocks.append("- Practice rhythmic displacement: start phrases on the & of 2 or beat 4.")

    elif inst == "Guitar":
        blocks.append("### Guitar practice")
        blocks.append("- **Comping:** practice Freddie Green-style quarter-note pulses, then add skips on the &s.")
        blocks.append("- Map **triad shapes** on the top three strings for each chord; move the nearest shape.")
        blocks.append("- **Voice-leading grips:** connect 3rds/7ths on the middle strings without jumping.")
        blocks.append("- Arpeggiate each chord: root–3rd–5th–7th, then 3rd–5th–7th–9th where available.")
        if focus == "Rhythm":
            blocks.append(f"- Match the **{groove_style}** feel before adding fills.")

    elif inst == "Piano":
        blocks.append("### Piano practice")
        blocks.append("- **Shell voicings:** root or 5th in left hand; 3rd and 7th in right hand.")
        blocks.append("- **Left-hand roots** on beat 1; add fifth or octave on beat 3.")
        blocks.append("- **Comping rhythm:** Charleston or off-beat hits depending on groove.")
        blocks.append("- Connect 3rds/7ths by half-step motion between chords.")

    elif inst == "Bass":
        blocks.append("### Bass practice")
        blocks.append("- Lock **root / fifth / octave** pattern per chord first.")
        blocks.append("- Write a **two-bar walking line** using chord tones and chromatic approaches.")
        blocks.append("- Approach the next root from above or below by half-step on beat 4.")
        if "blues" in pat_text.lower():
            blocks.append("- Blues: emphasize b7 on dominant chords; use shuffle feel.")

    elif inst == "Voice":
        blocks.append("### Voice practice")
        blocks.append("- **Sing roots** of each chord on beat 1 to internalize the form.")
        blocks.append("- **Sing 3rds** to hear major vs minor color changes.")
        blocks.append("- Improvise **short melodic phrases** (2 bars) that land on a chord tone.")
        blocks.append("- Mark breaths before long phrases; save strongest dynamic for dominant arrivals.")

    else:
        blocks.append("### General practice")
        blocks.append("- Play chord roots, then add 3rds and 5ths through the form.")
        blocks.append("- Use 2-bar phrases that land on a chord tone on beat 1.")

    return blocks


def generate_exercises_markdown(
    *,
    sections,
    instrument,
    level,
    focus,
    key_center,
    groove_style,
    time_signature,
    bpm,
):
    chord_lists = sections_to_chord_lists(sections)
    all_chords = all_chords_from_lab_sections(sections)
    patterns = detect_progression_patterns(all_chords, key_center)

    lines = [
        "# Practice & Improvisation Exercises",
        f"**Instrument:** {instrument} | **Level:** {level} | **Focus:** {focus}",
        f"**Key:** {key_center} | **Feel:** {groove_style} | **{time_signature} @ {bpm} BPM**",
        "",
        "## Detected harmonic ideas",
    ]
    if patterns:
        for p in patterns:
            lines.append(f"- {p}")
            if "ii-V-I" in p:
                lines.append("  - Identify the ii, V, and I chords in your chart.")
                lines.append("  - Practice scales: dorian (ii), mixolydian/altered (V), major (I).")
                lines.append("  - Target notes: 3rd of ii, 7th of V, 3rd/7th of I.")
    else:
        lines.append("- Work chord-by-chord: root, 3rd, 5th, 7th on each change.")

    lines.append("\n## Instrument drills")
    lines.extend(_instrument_exercise_block(instrument, level, focus, all_chords, key_center, groove_style, patterns))

    lines.append("\n## Section loops")
    for sec, chords in chord_lists.items():
        path = " | ".join(chords[:8])
        if len(chords) > 8:
            path += " | ..."
        lines.append(f"- **{sec}:** loop slowly — {path}")

    lines.append("\n## Level guidance")
    if level == "Beginner":
        lines.append("- One chord per bar; roots only, then roots + 3rds.")
        lines.append("- Record yourself and check that changes land on beat 1.")
    elif level == "Intermediate":
        lines.append("- Add guide-tone targeting and one repeating 2-bar motif.")
        lines.append("- Practice with the backing at 70–80% tempo first.")
    else:
        lines.append("- Use chromatic approaches, delayed resolutions, and motivic development.")
        lines.append("- Try playing only on offbeats for one chorus.")

    return "\n".join(lines)


def lab_context_for_coaching(sections, key_center, instrument, level, focus):
    chord_lists = sections_to_chord_lists(sections)
    flat = all_chords_from_lab_sections(sections)
    first_sec = next(iter(chord_lists), "Custom")
    first_chords = chord_lists.get(first_sec, flat[:4])
    return {
        "sections": chord_lists,
        "flat_chords": flat,
        "first_section": first_sec,
        "first_chords": first_chords,
        "key_center": key_center,
        "instrument": instrument,
        "level": level,
        "focus": focus,
    }


# ``state``: durable | failed | not_configured | identity_unavailable (None before any save).
LAST_CLOUD_SAVE_RESULT = SessionDict(
    "_cpl_last_cloud_save_result", {"configured": False, "ok": None, "error": "", "state": None}
)
LAST_CLOUD_DELETE_RESULT = SessionDict("_cpl_last_cloud_delete_result", {"ok": None, "error": ""})


def _unique_library_name(store, name, song_id):
    """First free ``Name`` / ``Name (2)`` ... slot not owned by a different song."""
    candidate, n = name, 2
    while True:
        held = store.get(candidate)
        held_id = str(held.get("id") or "").strip() if isinstance(held, dict) else ""
        if not held_id or held_id == song_id:
            return candidate
        candidate = f"{name} ({n})"
        n += 1


class SongSaveConflict(Exception):
    """A save was refused because it would change a saved song that the draft was not derived from."""


# Flash text for a refused save: shown as-is (no "error:" repr), starts with the same marker the page already treats as an error.
SAVE_REFUSED_FLASH_PREFIX = "error:\u26a0 Not saved. "


class InconsistentDraftRefused(SongSaveConflict):
    """The draft's key / name does not belong to the saved song it claims to be, and the user did not change it."""


def _key_token(rec) -> str:
    raw = str((rec or {}).get("original_key_center") or "").strip()
    return _normalize_cpl_key_token(raw) or raw


def _flat_chords(rec) -> list:
    secs = (rec or {}).get("original_sections") if isinstance(rec, dict) else None
    out = []
    for name in sorted(secs or {}):
        for e in secs[name] or []:
            if isinstance(e, dict):
                out.append((e.get("chord"), e.get("bars"), bool(e.get("repeat"))))
    return out


def _is_uniform_transposition(prior, draft) -> bool:
    """True when every chord of ``draft`` is the matching chord of ``prior`` moved by one non-zero interval."""
    a, b = _flat_chords(prior), _flat_chords(draft)
    if not a or len(a) != len(b) or a == b:
        return False
    try:
        steps = {semitone_distance(_key_token_of_chord(x[0]), _key_token_of_chord(y[0])) for x, y in zip(a, b) if x[0] and y[0]}
    except Exception:
        return False
    return len(steps) == 1 and 0 not in steps and all((x[1], x[2]) == (y[1], y[2]) for x, y in zip(a, b))


def _key_token_of_chord(chord) -> str:
    import re as _re

    m = _re.match(r"^([A-G][#b♯♭]?)", str(chord or "").strip())
    return m.group(1).replace("♯", "#").replace("♭", "b") if m else ""


class EmptyDraftOverwriteRefused(SongSaveConflict):
    """A chordless draft was about to replace a saved song that has chords."""


USER_EMPTIED_SONG_ID_KEY = "_cpl_user_emptied_song_id"


def _record_chord_count(rec) -> int:
    secs = (rec or {}).get("original_sections") if isinstance(rec, dict) else None
    if not isinstance(secs, dict):
        return 0
    return sum(
        1
        for entries in secs.values()
        for e in (entries or [])
        if isinstance(e, dict) and (e.get("repeat") or str(e.get("chord") or "").strip())
    )


def _refuse_if_cloud_moved(song_id, expected_updated_at) -> None:
    """A stale session must not overwrite (or bring back) a cloud row that changed or was deleted elsewhere.

    A song the cloud knows as DELETED is never re-validated by a save, with or without a version (a stale workspace
    can still carry a deleted song as the active draft). A newer cloud version refuses a draft opened before it."""
    try:
        from custom_song_library import cloud_song_state

        state = cloud_song_state(song_id)
    except Exception:
        return
    if not state:
        return
    if not state["valid"]:
        raise SongSaveConflict(
            "This song was deleted elsewhere, so this save was refused. Nothing was changed."
        )
    if expected_updated_at is None:
        return  # no version to compare (a new or legacy draft): only the deleted-elsewhere rule applies
    try:
        mine = float(expected_updated_at)
    except (TypeError, ValueError):
        return
    if state["version"] > mine + 1e-6:
        raise SongSaveConflict(
            "This song was changed in the cloud (another tab or device) after this tab last synced it, so this save "
            "was refused to protect the newer version. Nothing was sent to the cloud. Your version stays in this tab "
            "only: copy anything you need, then reload the page to get the cloud version."
        )


def _same_version(a, b) -> bool:
    try:
        return abs(float(a) - float(b)) < 1e-6
    except (TypeError, ValueError):
        return False


def save_progression(store, name, data, *, expected_updated_at=None, allow_empty=False, cloud_base_updated_at=None, explicit_edits=None):
    save_progression_named(
        store, name, data, expected_updated_at=expected_updated_at, allow_empty=allow_empty,
        cloud_base_updated_at=cloud_base_updated_at, explicit_edits=explicit_edits,
    )
    return store


def save_progression_named(store, name, data, *, expected_updated_at=None, allow_empty=False, cloud_base_updated_at=None, explicit_edits=None):
    """Save ``data`` into the library and return the library name it was stored under.

    ``expected_updated_at`` is the version of the saved song the draft was loaded from (the draft's
    ``base_updated_at``). When given, the save only goes ahead if the song with this id still has exactly
    that version, so a draft can never overwrite a record it was not derived from, and a stale copy that
    holds the same id under another title can only be re-identified by a draft proven to descend from it.

    ``cloud_base_updated_at`` is the cloud version this draft last agreed with (a song saved while the cloud was
    unreachable keeps its OLD base, so a later reconnect cannot overwrite a newer cloud copy it never saw).

    ``explicit_edits`` says what the USER deliberately changed for THIS song in this edit
    (``{"original_key": bool, "name": bool}``). A saved song's Original Key changes only when the user changed it, and
    (when the caller reports intent) its name only when the user renamed it; otherwise the draft carries another
    song's key or title and the save is refused (InconsistentDraftRefused) without touching anything.

    ``allow_empty`` is the deliberate "I emptied this song" signal. Without it a draft with NO chords is refused
    when it would replace a saved song that has chords (a blank default-shaped draft once emptied a saved song).

    Never overwrites a different song: a new song (different id) whose title matches
    an existing entry is stored as ``Title (2)``. If a rename leaves another entry
    holding the same id, that older entry keeps its content under a fresh id rather
    than being deleted, so the cloud copy (one row per id) cannot collide.
    """
    import time
    import uuid

    data = ensure_original_structure(dict(data))
    save_name = str(data.get("name") or name).strip() or name
    incoming_id = str(data.get("id") or "").strip()
    held = store.get(save_name) if isinstance(store.get(save_name), dict) else {}
    held_id = str(held.get("id") or "").strip()
    if incoming_id and held_id and incoming_id != held_id:
        save_name = _unique_library_name(store, save_name, incoming_id)
    existing = store.get(save_name) if isinstance(store.get(save_name), dict) else {}
    song_id = str(data.get("id") or existing.get("id") or "").strip() or str(uuid.uuid4())
    _cloud_base = cloud_base_updated_at
    if _cloud_base is None:
        _cloud_base = data.get("cloud_base_updated_at")
    if _cloud_base is None:
        _cloud_base = next((r.get("cloud_base_updated_at") for r in store.values()
                            if isinstance(r, dict) and str(r.get("id") or "").strip() == song_id), None)
    if _cloud_base is None:
        _cloud_base = expected_updated_at
    _refuse_if_cloud_moved(song_id, _cloud_base)
    _prior = next((r for r in store.values() if isinstance(r, dict) and str(r.get("id") or "").strip() == song_id), None) if song_id else None
    if _prior is not None and _prior.get("user_locked_home_key", True) and _record_chord_count(_prior) > 0:
        _explicit = explicit_edits or {}
        _key_changed = bool(_key_token(_prior) and _key_token(data) and _key_token(_prior) != _key_token(data))
        if not _explicit.get("original_key"):
            if _key_changed:
                raise InconsistentDraftRefused(
                    "This song's Original Key would change from %s to %s, but the Original Key was not changed for this "
                    "song. It looks like another song's key was carried over, so nothing was saved. Reload the song "
                    "from the library and try again." % (_key_token(_prior), _key_token(data))
                )
            if _is_uniform_transposition(_prior, data):
                raise InconsistentDraftRefused(
                    "Every chord of this song would move to a different key, but the Original Key was not changed for "
                    "this song. It looks like another song's Practice Key was applied, so nothing was saved."
                )
        if explicit_edits is not None and not _explicit.get("name"):
            _pn, _dn = str(_prior.get("name") or "").strip(), str(data.get("name") or "").strip()
            if _pn and _dn and _pn != _dn:
                raise InconsistentDraftRefused(
                    "This song is saved as '%s' but the draft is named '%s' and the title was not changed for this "
                    "song, so nothing was saved. Reload the song from the library and try again." % (_pn, _dn)
                )
    if not allow_empty and _record_chord_count(data) == 0:
        for _k, rec in store.items():
            if isinstance(rec, dict) and (
                str(rec.get("id") or "").strip() == song_id or (_k == save_name and not incoming_id)
            ) and _record_chord_count(rec) > 0:
                raise EmptyDraftOverwriteRefused(
                    "This draft has no chords but the saved song does, so the save was refused to protect "
                    "the saved chords. Clear the song on purpose first if you want it empty."
                )
    if expected_updated_at is not None:
        for _k, rec in store.items():
            if isinstance(rec, dict) and str(rec.get("id") or "").strip() == song_id:
                if not _same_version(rec.get("updated_at"), expected_updated_at):
                    raise SongSaveConflict(
                        "This song changed after it was opened here, so this save was refused to protect it. "
                        "Reload it from the library and try again."
                    )
    for other_name, other in list(store.items()):
        if other_name != save_name and isinstance(other, dict) and str(other.get("id") or "").strip() == song_id:
            if expected_updated_at is not None and not _same_version(other.get("updated_at"), expected_updated_at):
                raise SongSaveConflict("Another saved song already owns this song id; nothing was saved.")
            # Intentional rename of exactly that record: the stale copy keeps its content under a fresh id.
            other["id"] = str(uuid.uuid4())
    now = time.time()
    store[save_name] = {
        "id": song_id,
        "name": save_name,
        "artist": str(data.get("artist") or existing.get("artist") or "").strip(),
        "original_key_center": data.get("original_key_center", "C"),
        "original_sections": deep_copy_sections(
            ensure_all_cpl_sections(data.get("original_sections"))
        ),
        "time_signature": data.get("time_signature", "4/4"),
        "bpm": int(data.get("bpm", 100) or 100),
        "groove_style": str(data.get("groove_style", "Auto") or "Auto"),
        "loops": int(data.get("loops", 2) or 2),
        "progression_style": str(data.get("progression_style", "Pop") or "Pop"),
        "user_locked_home_key": bool(data.get("user_locked_home_key", True)),
        "section_labels": dict(data.get("section_labels") or {}),
        "demo_chart_id": data.get("demo_chart_id"),
        "lyrics_by_section": dict(data.get("lyrics_by_section") or existing.get("lyrics_by_section") or {}),
        "created_at": existing.get("created_at") or now,
        "updated_at": now,
    }
    if _cloud_base is not None:
        store[save_name]["cloud_base_updated_at"] = _cloud_base
    try:
        from custom_song_library import upsert_custom_song_to_cloud

        ok, _key, err = upsert_custom_song_to_cloud(save_name, store[save_name])
        if ok:
            store[save_name]["cloud_base_updated_at"] = store[save_name]["updated_at"]  # in sync again
        from custom_song_library import cloud_storage_status

        status = cloud_storage_status()
        if ok:
            state = "durable"
        elif status["state"] in {"not_configured", "identity_unavailable"}:
            state = status["state"]
        else:
            state = "failed"
        LAST_CLOUD_SAVE_RESULT.update(
            {
                "configured": state != "not_configured",
                "ok": bool(ok),
                "error": str(err or ""),
                "state": state,
            }
        )
    except Exception as exc:
        LAST_CLOUD_SAVE_RESULT.update(
            {"configured": True, "ok": False, "error": repr(exc)[:200], "state": "failed"}
        )
    return save_name


def delete_progression(store, name):
    existing = store.get(name) if isinstance(store.get(name), dict) else {}
    song_id = str(existing.get("id") or "").strip()
    store.pop(name, None)
    LAST_CLOUD_DELETE_RESULT.update({"ok": None, "error": ""})
    if song_id:
        try:
            from custom_song_library import delete_custom_song_from_cloud

            ok, err = delete_custom_song_from_cloud(song_id)
            LAST_CLOUD_DELETE_RESULT.update({"ok": bool(ok), "error": str(err or "")})
        except Exception as exc:
            LAST_CLOUD_DELETE_RESULT.update({"ok": False, "error": repr(exc)[:200]})
    return store


# --- UI presets & suggestions ---

import html as _html

CPL_STYLE_CHOICES = [
    "Jazz",
    "Pop",
    "Bossa Nova",
    "Blues",
    "Neo Soul",
    "Ballad",
    "Funk",
    "Rock",
    "Custom",
]

_STYLE_DEFAULTS: dict[str, dict] = {
    "Jazz": {
        "groove_style": "Jazz swing",
        "sections": {
            "Verse": [
                {"chord": "Dm7", "bars": 1},
                {"chord": "G7", "bars": 1},
                {"chord": "Cmaj7", "bars": 1},
                {"chord": "Am7", "bars": 1},
            ],
        },
    },
    "Pop": {
        "groove_style": "Pop groove",
        "sections": {
            "Verse": [
                {"chord": "C", "bars": 1},
                {"chord": "G", "bars": 1},
                {"chord": "Am", "bars": 1},
                {"chord": "F", "bars": 1},
            ],
        },
    },
    "Bossa Nova": {
        "groove_style": "Bossa nova",
        "sections": {
            "Verse": [
                {"chord": "Fmaj7", "bars": 1},
                {"chord": "G7", "bars": 1},
                {"chord": "Gm7", "bars": 1},
                {"chord": "C7", "bars": 1},
            ],
        },
    },
    "Blues": {
        "groove_style": "Blues groove",
        "sections": {
            "Verse": [
                {"chord": "C7", "bars": 1},
                {"chord": "C7", "bars": 1},
                {"chord": "C7", "bars": 1},
                {"chord": "C7", "bars": 1},
                {"chord": "F7", "bars": 1},
                {"chord": "C7", "bars": 1},
                {"chord": "C7", "bars": 1},
                {"chord": "G7", "bars": 1},
            ],
        },
    },
    "Neo Soul": {
        "groove_style": "Funk groove",
        "sections": {
            "Verse": [
                {"chord": "Dm9", "bars": 1},
                {"chord": "G7", "bars": 1},
                {"chord": "Cmaj7", "bars": 1},
                {"chord": "Am7", "bars": 1},
            ],
        },
    },
    "Ballad": {
        "groove_style": "Ballad",
        "sections": {
            "Verse": [
                {"chord": "Cmaj7", "bars": 1},
                {"chord": "Am7", "bars": 1},
                {"chord": "Dm7", "bars": 1},
                {"chord": "G7", "bars": 1},
            ],
        },
    },
    "Funk": {
        "groove_style": "Funk groove",
        "sections": {
            "Verse": [
                {"chord": "E9", "bars": 1},
                {"chord": "E9", "bars": 1},
                {"chord": "A9", "bars": 1},
                {"chord": "E9", "bars": 1},
            ],
        },
    },
    "Rock": {
        "groove_style": "Rock groove",
        "sections": {
            "Verse": [
                {"chord": "G", "bars": 1},
                {"chord": "D", "bars": 1},
                {"chord": "Em", "bars": 1},
                {"chord": "C", "bars": 1},
            ],
        },
    },
}

_CHORD_PRESETS: dict[str, list[tuple[int, str]]] = {
    "ii–V–I": [(2, "m7"), (7, "7"), (0, "maj7")],
    "I–V–vi–IV": [(0, "maj7"), (7, "7"), (9, "m7"), (5, "maj7")],
    "Jazz turnaround": [(0, "maj7"), (9, "7"), (2, "m7"), (7, "7")],
    "Bossa cadence": [(0, "maj7"), (7, "7"), (9, "m7"), (7, "7")],
    "Blues (8 bars)": [(0, "7"), (0, "7"), (0, "7"), (0, "7"), (5, "7"), (0, "7"), (0, "7"), (7, "7")],
    "Neo soul": [(2, "m9"), (7, "7"), (0, "maj7"), (9, "m7")],
}


def _chord_at_degree(home_key: str, degree: int, quality: str) -> str:
    key_pc = NOTE_TO_PC.get(chord_root(home_key))
    if key_pc is None:
        root = "C"
    else:
        root_pc = (key_pc + degree) % 12
        try:
            from music_theory import spell_note_in_key

            root = spell_note_in_key(root_pc, home_key)
        except ImportError:
            root = _spell_tonic_pc(root_pc, {chord_root(home_key)})
    q = quality or ""
    if not q:
        return root
    return f"{root}{q}"


def transpose_preset_entries(entries: list[dict], from_key: str, to_key: str) -> list[dict]:
    return transpose_section_entries(entries, from_key, to_key)


def apply_style_preset(style: str, home_key: str) -> dict | None:
    """Return {sections, groove_style} transposed to home_key, or None for Custom."""
    if style == "Custom" or style not in _STYLE_DEFAULTS:
        return None
    data = _STYLE_DEFAULTS[style]
    ref_key = "C"
    if style == "Bossa Nova":
        ref_key = "F"
    elif style == "Blues":
        ref_key = "C"
    sections = deep_copy_sections(data["sections"])
    for name, entries in sections.items():
        sections[name] = transpose_section_entries(entries, ref_key, home_key)
    return {"sections": sections, "groove_style": data["groove_style"]}


_CPL_STYLE_GROOVE_FALLBACK: dict[str, str] = {
    "Pop": "Pop groove",
    "Soul/R&B": "Funk groove",
    "Jazz": "Jazz swing",
    "Bossa": "Bossa nova",
    "Blues": "Blues groove",
    "Funk": "Funk groove",
    "Rock": "Rock groove",
}


def cpl_default_groove_for_active(active: dict) -> str:
    """Backing default groove from CPL style when groove_style is Auto."""
    groove = str(active.get("groove_style") or "Auto").strip() or "Auto"
    if groove and groove.lower() != "auto":
        return groove
    style = str(active.get("progression_style") or "").strip()
    if not style or style == "Custom":
        return "Auto"
    preset_style = "Bossa Nova" if style == "Bossa" else style
    preset = apply_style_preset(preset_style, cpl_draft_written_key(active))
    if preset:
        mapped = str(preset.get("groove_style") or "").strip()
        if mapped:
            return mapped
    if style in _CPL_STYLE_GROOVE_FALLBACK:
        return _CPL_STYLE_GROOVE_FALLBACK[style]
    # Styles without a preset (Latin jazz, Samba) resolve through the one groove mapping instead of
    # leaving the groove to a title / genre guess.
    try:
        from groove_ids import resolve_groove_id
        from songs.playback_defaults import normalize_groove_label

        if resolve_groove_id(style):
            return normalize_groove_label(style)
    except ImportError:
        pass
    return "Auto"


CPL_KEY_OPTIONS: list[str] = list(ENHARMONIC_MAJOR_KEYS) + list(ENHARMONIC_MINOR_KEYS)


def _is_minor_home_key(home_key: str) -> bool:
    try:
        from music_theory import key_is_minor

        return bool(key_is_minor(str(home_key or "").strip() or "C"))
    except ImportError:
        k = str(home_key or "").strip()
        if not k:
            return False
        root = chord_root(k)
        suffix = k[len(root) :].lower()
        return suffix.startswith("m") and "maj" not in suffix


def format_key_label(home_key: str) -> str:
    """Human label for sidebar/display key, e.g. 'Ab major' or 'F# minor'.

    Preserves authoritative enharmonic spelling. Must not route through
    ``chord_root_for_theory`` / ``normalize_root`` (Ab→G# pitch-class collapse).
    """
    try:
        from music_theory import display_key_label

        return display_key_label(home_key)
    except ImportError:
        k = str(home_key or "C").strip() or "C"
        root = chord_root(k)
        if _is_minor_home_key(k):
            return f"{root} minor"
        return f"{root} major"


def cpl_draft_written_key(active: dict) -> str:
    """Original key shown in CPL — always the user-chosen original_key_center (no inference)."""
    active = ensure_original_structure(active)
    return str(active.get("original_key_center") or "C").strip() or "C"


def cpl_draft_preview_key(active: dict) -> str:
    """Written/home key for in-page chord preview — does not touch global display_key."""
    return cpl_draft_written_key(active)


def ensure_cpl_draft_home_tracking(st, active: dict) -> dict:
    """Invalidate derived CPL outputs when the draft written key changes."""
    home = cpl_draft_written_key(active)
    prev = st.session_state.get("_cpl_editing_home_key")
    if prev != home:
        st.session_state["_cpl_editing_home_key"] = home
        invalidate_cpl_derived_outputs(st.session_state)
    return active


def ensure_cpl_editing_in_display_key(st, active: dict, display_key: str) -> dict:
    """Backward-compatible alias — draft home key only (not global practice display key)."""
    _ = display_key
    return ensure_cpl_draft_home_tracking(st, active)


def diatonic_roots_for_key(home_key: str) -> list[str]:
    """Root note names for the 7 diatonic scale degrees, correctly spelled."""
    k = str(home_key or "C").strip() or "C"
    if _is_minor_home_key(k):
        degrees = [0, 2, 3, 5, 7, 8, 10]
    else:
        degrees = [0, 2, 4, 5, 7, 9, 11]
    out: list[str] = []
    for deg in degrees:
        root = _chord_at_degree(k, deg, "")
        if root not in out:
            out.append(root)
    return out


def simple_chords_for_key(home_key: str) -> list[str]:
    """Beginner triads in the key — C, Dm, Em, F, G, Am (no jazz extensions)."""
    k = str(home_key or "C").strip() or "C"
    if _is_minor_home_key(k):
        specs = [(0, "m"), (2, "m"), (3, ""), (5, "m"), (7, "m"), (8, ""), (10, "")]
    else:
        specs = [(0, ""), (2, "m"), (4, "m"), (5, ""), (7, ""), (9, "m")]
    out: list[str] = []
    seen: set[str] = set()
    for deg, qual in specs:
        ch = _chord_at_degree(k, deg, qual)
        if ch not in seen:
            seen.add(ch)
            out.append(ch)
    return out


CHORD_EDIT_QUALITIES: list[str] = [
    "", "m", "7", "maj7", "m7", "mMaj7", "m7b5",
    "dim", "dim7", "aug", "sus2", "sus4",
    "6", "m6", "6/9", "add9",
    "9", "m9", "maj9", "11", "m11",
    "13", "maj13", "m13",
    "7b9", "7#9", "7#11", "7b13",
]


def extract_chord_root_and_suffix(symbol: str) -> tuple[str, str]:
    """Split a chord symbol into (root, suffix), preserving original enharmonic spelling."""
    import re
    s = str(symbol or "").strip()
    if not s:
        return ("", "")
    m = re.match(r"^([A-G][#b♯♭]?)", s)
    if not m:
        return ("", s)
    root = m.group(1)
    return (root, s[len(root):])


def chromatic_roots_for_key(home_key: str) -> list[str]:
    """All 12 chromatic pitch classes, enharmonically spelled for the key."""
    k = str(home_key or "C").strip() or "C"
    out: list[str] = []
    seen_pc: set[int] = set()
    for pc in range(12):
        if pc in seen_pc:
            continue
        seen_pc.add(pc)
        out.append(_chord_at_degree(k, pc, ""))
    return out


def editable_chord_options_for_key(home_key: str) -> list[str]:
    """Rich chord palette: diatonic + 7ths + secondary dominants + borrowed chords."""
    k = str(home_key or "C").strip() or "C"
    is_minor = _is_minor_home_key(k)
    if is_minor:
        diatonic = [
            (0, "m"), (2, "m"), (3, ""), (5, "m"), (7, "m"), (8, ""), (10, ""),
        ]
        extended = [
            (0, "m7"), (2, "m7b5"), (3, "maj7"), (5, "m7"), (7, "7"),
            (8, "maj7"), (10, "7"),
            (7, ""), (11, "7"),
            (10, ""), (7, "7b9"), (0, "mMaj7"),
            (5, ""), (5, "m7"), (8, "6"),
        ]
    else:
        diatonic = [
            (0, ""), (2, "m"), (4, "m"), (5, ""), (7, ""), (9, "m"),
        ]
        extended = [
            (0, "maj7"), (2, "m7"), (4, "m7"), (5, "maj7"), (7, "7"),
            (9, "m7"),
            (11, "m"), (2, "7"), (4, "7"), (7, "m"), (9, "7"),
            (0, "7"), (5, "m"),
            (10, ""), (3, ""), (8, ""),
            (7, "7b9"), (9, "dim7"),
        ]
    out: list[str] = []
    seen: set[str] = set()
    for deg, qual in diatonic + extended:
        ch = _chord_at_degree(k, deg, qual)
        if ch not in seen:
            seen.add(ch)
            out.append(ch)
    return out


def cpl_replace_chord_in_section(
    session_state: dict,
    *,
    section_name: str,
    index: int,
    new_chord: str,
    st_module: Any | None = None,
) -> bool:
    """Replace the chord symbol at *index* in a section, preserving bars and subdivisions."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if index < 0 or index >= len(entries):
        return False
    symbol = normalize_chord_symbol(new_chord) or str(new_chord or "").strip()
    if not symbol:
        return False
    old_chord = str(entries[index].get("chord") or "").strip()
    if "|" in old_chord:
        from chord_subdivisions import parse_subdivisions, join_weighted_subdivisions, Subdivision
        subs = parse_subdivisions(old_chord, beats_per_bar=4)
        if subs:
            subs[0] = Subdivision(symbol, subs[0].weight, subs[0].push)
            entries[index] = {
                "chord": join_weighted_subdivisions(subs),
                "bars": entries[index].get("bars", 1),
            }
        else:
            entries[index]["chord"] = symbol
    else:
        entries[index]["chord"] = symbol
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


CPL_CLIPBOARD_KEY = "_cpl_section_clipboard"


def cpl_copy_section(session_state: dict, *, section_name: str) -> bool:
    """Copy all chord entries of a section to the CPL clipboard."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if not entries:
        return False
    session_state[CPL_CLIPBOARD_KEY] = [dict(e) for e in entries]
    return True


def cpl_paste_section(
    session_state: dict,
    *,
    section_name: str,
    st_module: Any | None = None,
) -> bool:
    """Append clipboard contents to the end of a section."""
    clipboard = session_state.get(CPL_CLIPBOARD_KEY)
    if not clipboard:
        return False
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    entries.extend([dict(e) for e in clipboard])
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def cpl_duplicate_section(
    session_state: dict,
    *,
    from_section: str,
    to_section: str,
    st_module: Any | None = None,
) -> bool:
    """Copy all entries from one section to another (overwrites target)."""
    if from_section == to_section:
        return False
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    source = list(home.get(from_section) or [])
    if not source:
        return False
    home[to_section] = [dict(e) for e in source]
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def cpl_remove_chord_at_index(
    session_state: dict,
    *,
    section_name: str,
    index: int,
    st_module: Any | None = None,
) -> bool:
    """Remove a single chord entry at *index* from a section."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if index < 0 or index >= len(entries):
        return False
    entries.pop(index)
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def cpl_expand_chord_group(
    session_state: dict,
    *,
    section_name: str,
    index: int,
    st_module: Any | None = None,
) -> bool:
    """Expand a multi-bar chord entry into individual 1-bar entries."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if index < 0 or index >= len(entries):
        return False
    entry = entries[index]
    bars = int(entry.get("bars", 1) or 1)
    if bars <= 1:
        return False
    chord = str(entry.get("chord") or "").strip()
    expanded = [{"chord": chord, "bars": 1} for _ in range(bars)]
    entries[index:index + 1] = expanded
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def cpl_collapse_identical_adjacent(
    session_state: dict,
    *,
    section_name: str,
    st_module: Any | None = None,
) -> int:
    """Combine consecutive entries with identical chord symbols into one
    multi-bar entry.  Returns the number of entries removed."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if len(entries) < 2:
        return 0
    merged: list[dict] = [dict(entries[0])]
    for e in entries[1:]:
        prev = merged[-1]
        if str(e.get("chord", "")).strip() == str(prev.get("chord", "")).strip():
            prev["bars"] = int(prev.get("bars", 1) or 1) + int(e.get("bars", 1) or 1)
        else:
            merged.append(dict(e))
    removed = len(entries) - len(merged)
    if removed > 0:
        home[section_name] = merged
        cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return removed


CPL_RANGE_CLIPBOARD_KEY = "_cpl_range_clipboard"


def cpl_copy_chord_range(
    session_state: dict,
    *,
    section_name: str,
    start: int,
    end: int,
) -> bool:
    """Copy a consecutive range of chord entries [start, end] inclusive."""
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if start < 0 or end < start or end >= len(entries):
        return False
    session_state[CPL_RANGE_CLIPBOARD_KEY] = [dict(e) for e in entries[start:end + 1]]
    return True


def cpl_paste_at_position(
    session_state: dict,
    *,
    section_name: str,
    position: int,
    st_module: Any | None = None,
) -> bool:
    """Insert clipboard contents at *position* (0 = start, len = append)."""
    clipboard = session_state.get(CPL_RANGE_CLIPBOARD_KEY) or session_state.get(CPL_CLIPBOARD_KEY)
    if not clipboard:
        return False
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    pos = max(0, min(position, len(entries)))
    for i, e in enumerate(clipboard):
        entries.insert(pos + i, dict(e))
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def cpl_split_measure_at_index(
    session_state: dict,
    *,
    section_name: str,
    index: int,
    pattern: str,
    second_chord: str,
    first_chord: str = "",
    st_module: Any | None = None,
) -> bool:
    """Split an existing single-bar chord into a beat subdivision.

    *pattern* is one of "2+2", "3+1", "1+3", "push", "4x1".
    *first_chord* overrides the first part (defaults to existing chord).
    *second_chord* is the chord for the second part of the split.
    """
    from chord_subdivisions import split_measure_token

    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section_name) or [])
    if index < 0 or index >= len(entries):
        return False
    entry = entries[index]
    existing_chord = str(entry.get("chord") or "").strip()
    head = existing_chord.split("|", 1)[0].split(":", 1)[0] or "C"
    first = str(first_chord or "").strip() or head
    second = str(second_chord or head).strip() or head

    token = split_measure_token(pattern, first, second)
    if not token:
        return False

    entries[index] = {"chord": token, "bars": 1}
    home[section_name] = entries
    cpl_save_draft(session_state, active, home, persist=True, st=st_module)
    return True


def suggest_split_second_chords(
    *,
    current_chord: str,
    next_chord: str,
    prev_chord: str,
    home_key: str,
    style: str = "Pop",
) -> list[tuple[str, str]]:
    """Suggest 2-4 musically sensible second chords for a split measure.

    Returns [(chord, reason), ...] ranked best-first.  Uses deterministic
    harmonic rules -- no external API.  *current_chord*, *next_chord*, and
    *prev_chord* are in the same key convention (Original Key).
    """
    key_pc = NOTE_TO_PC.get(chord_root(home_key))
    if key_pc is None:
        key_pc = 0
    is_minor = _is_minor_home_key(home_key)
    style_lc = str(style or "").strip().lower()
    is_jazz = "jazz" in style_lc or "bossa" in style_lc
    is_blues = "blues" in style_lc

    cur_root = extract_chord_root_and_suffix(current_chord.split("/", 1)[0])
    cur_pc = NOTE_TO_PC.get(cur_root[0]) if cur_root[0] else None

    next_root = extract_chord_root_and_suffix(next_chord.split("/", 1)[0]) if next_chord else ("", "")
    next_pc = NOTE_TO_PC.get(next_root[0]) if next_root[0] else None

    candidates: list[tuple[str, str, int]] = []
    seen: set[str] = set()

    def _add(chord: str, reason: str, score: int) -> None:
        if chord and chord not in seen:
            seen.add(chord)
            candidates.append((chord, reason, score))

    def _dom7_of_target(target_pc: int) -> str:
        dom_pc = (target_pc + 7) % 12
        return _chord_at_degree(home_key, (dom_pc - key_pc) % 12, "7")

    def _dom7b9_of_target(target_pc: int) -> str:
        dom_pc = (target_pc + 7) % 12
        return _chord_at_degree(home_key, (dom_pc - key_pc) % 12, "7b9")

    def _minor7_of_target(target_pc: int) -> str:
        ii_pc = (target_pc + 5) % 12
        return _chord_at_degree(home_key, (ii_pc - key_pc) % 12, "m7")

    if next_pc is not None:
        v7 = _dom7_of_target(next_pc)
        next_display = next_chord.split("|", 1)[0].split(":", 1)[0]
        _add(v7, f"leads into {next_display}", 100)

        if is_jazz or is_minor:
            v7b9 = _dom7b9_of_target(next_pc)
            _add(v7b9, f"dominant approach to {next_display}", 90)

        if is_jazz:
            ii_m7 = _minor7_of_target(next_pc)
            if ii_m7 != current_chord.split("|", 1)[0].split(":", 1)[0]:
                _add(ii_m7, f"ii-V setup before {next_display}", 85)

        chromatic_above_pc = (next_pc + 1) % 12
        if chromatic_above_pc != cur_pc:
            ch_above = _chord_at_degree(home_key, (chromatic_above_pc - key_pc) % 12, "7")
            if is_jazz:
                _add(ch_above, f"chromatic approach to {next_display}", 70)

        dim_approach_pc = (next_pc - 1) % 12
        if dim_approach_pc != cur_pc:
            dim_ch = _chord_at_degree(home_key, (dim_approach_pc - key_pc) % 12, "dim7")
            if is_jazz:
                _add(dim_ch, f"diminished approach to {next_display}", 65)

    if is_blues and cur_pc is not None:
        iv_pc = (key_pc + 5) % 12
        if cur_pc == key_pc:
            iv7 = _chord_at_degree(home_key, 5, "7")
            _add(iv7, "IV7 blues color", 80)
        v_pc = (key_pc + 7) % 12
        if cur_pc == iv_pc:
            i7 = _chord_at_degree(home_key, 0, "7")
            _add(i7, "turnaround to I7", 80)
        if cur_pc == v_pc:
            iv7 = _chord_at_degree(home_key, 5, "7")
            _add(iv7, "V-IV turnaround", 75)

    if cur_pc is not None:
        cur_head = current_chord.split("|", 1)[0].split(":", 1)[0]
        _add(cur_head, "keep the harmony unchanged", 20)

    if is_minor:
        v7_tonic = _chord_at_degree(home_key, 7, "7")
        _add(v7_tonic, "dominant of the tonic", 50)
        v7b9_tonic = _chord_at_degree(home_key, 7, "7b9")
        if is_jazz:
            _add(v7b9_tonic, "V7b9 tension", 48)
    else:
        v7_tonic = _chord_at_degree(home_key, 7, "7")
        _add(v7_tonic, "dominant of the tonic", 50)

    if not is_jazz:
        iv_ch = _chord_at_degree(home_key, 5, "" if not is_minor else "m")
        _add(iv_ch, "IV chord — common passing harmony", 40)

    candidates.sort(key=lambda t: t[2], reverse=True)
    result = [(ch, reason) for ch, reason, _ in candidates]
    if not result:
        head = current_chord.split("|", 1)[0].split(":", 1)[0] or "C"
        result = [(head, "keep the harmony unchanged")]
    top = result[:3]
    unchanged = current_chord.split("|", 1)[0].split(":", 1)[0]
    if unchanged and not any(ch == unchanged for ch, _ in top):
        top.append((unchanged, "keep the harmony unchanged"))
    return top


STYLE_PRESET_SPECS: dict[str, dict[str, list[tuple[int, str]]]] = {
    "Pop": {
        "I–V–vi–IV": [(0, ""), (7, ""), (9, "m"), (5, "")],
        "vi–IV–I–V": [(9, "m"), (5, ""), (0, ""), (7, "")],
        "I–vi–IV–V": [(0, ""), (9, "m"), (5, ""), (7, "")],
    },
    "Soul/R&B": {
        "I–vi–IV–V": [(0, "maj7"), (9, "m7"), (5, "maj7"), (7, "7")],
        "vi–IV–I–V": [(9, "m7"), (5, "maj7"), (0, "maj7"), (7, "7")],
        "ii–V–I": [(2, "m7"), (7, "7"), (0, "maj7")],
        "I–IV–vi–V": [(0, "maj7"), (5, "maj7"), (9, "m7"), (7, "7")],
    },
    "Jazz": {
        "ii–V–I": [(2, "m7"), (7, "7"), (0, "maj7")],
        "I–vi–ii–V": [(0, "maj7"), (9, "m7"), (2, "m7"), (7, "7")],
        "Jazz turnaround": [(0, "maj7"), (9, "7"), (2, "m7"), (7, "7")],
        "Neo soul": [(2, "m9"), (7, "7"), (0, "maj7"), (9, "m7")],
    },
    "Bossa": {
        "Bossa ii–V": [(2, "m7"), (7, "7"), (0, "maj7")],
        "Minor bossa": [(9, "m7"), (7, "7"), (2, "m7"), (5, "7")],
        "Bossa cadence": [(0, "maj7"), (7, "7"), (9, "m7"), (7, "7")],
        "I–V–vi–IV": [(0, "maj7"), (7, "7"), (9, "m7"), (5, "maj7")],
    },
    "Blues": {
        "Blues (8 bars)": [
            (0, "7"),
            (0, "7"),
            (0, "7"),
            (0, "7"),
            (5, "7"),
            (0, "7"),
            (0, "7"),
            (7, "7"),
        ],
        "Quick change": [(0, "7"), (5, "7"), (0, "7"), (7, "7")],
        "ii–V–I": [(2, "m7"), (7, "7"), (0, "maj7")],
    },
    "Funk": {
        "I7 vamp": [(0, "7"), (0, "7"), (0, "7"), (0, "7")],
        "i7–IV7": [(0, "m7"), (5, "7"), (0, "m7"), (5, "7")],
        "I–IV–I": [(0, "7"), (5, "7"), (0, "7"), (7, "7")],
    },
    "Rock": {
        "I–V–vi–IV": [(0, ""), (7, ""), (9, "m"), (5, "")],
        "I–IV–V": [(0, ""), (5, ""), (7, "")],
        "vi–IV–I–V": [(9, "m"), (5, ""), (0, ""), (7, "")],
        "I–V–IV–V": [(0, ""), (7, ""), (5, ""), (7, "")],
    },
}

# Backward-compatible alias
SIMPLE_PRESET_SPECS = STYLE_PRESET_SPECS.get("Pop", {})


def preset_chords_for_key(spec: list[tuple[int, str]], home_key: str) -> list[str]:
    return [_chord_at_degree(home_key, deg, qual) for deg, qual in spec]


def preset_button_label(preset_id: str, home_key: str, spec: list[tuple[int, str]]) -> str:
    chords = preset_chords_for_key(spec, home_key)
    return f"{preset_id}: {' '.join(chords)}"


def preset_roman_labels(home_key: str, spec: list[tuple[int, str]]) -> list[str]:
    """Roman numeral for each preset chord, read in the preset's own key.

    Preset degrees are built from the preset key's tonic (see ``_chord_at_degree``), so the
    analysis key is that tonic as a major key. Computed per chord by the shared analyser, so
    dominant sevenths, minor sevenths and extensions are labelled by quality, not copied.
    """
    from roman_numeral_analysis import chord_to_roman

    tonic = chord_root(home_key) or "C"
    return [chord_to_roman(c, tonic) for c in preset_chords_for_key(spec, home_key)]


def preset_roman_text(home_key: str, spec: list[tuple[int, str]]) -> str:
    return " – ".join(r for r in preset_roman_labels(home_key, spec) if r)


def presets_for_style(style: str) -> dict[str, list[tuple[int, str]]]:
    return STYLE_PRESET_SPECS.get(style, STYLE_PRESET_SPECS["Pop"])


def build_style_preset_entries(style: str, preset_id: str, home_key: str) -> list[dict]:
    spec = presets_for_style(style).get(preset_id)
    if not spec:
        return []
    return [{"chord": _chord_at_degree(home_key, deg, qual), "bars": 1} for deg, qual in spec]


def build_simple_preset_entries(preset_name: str, home_key: str) -> list[dict]:
    for style, presets in STYLE_PRESET_SPECS.items():
        if preset_name in presets:
            return build_style_preset_entries(style, preset_name, home_key)
    return []


def diatonic_chords_for_key(home_key: str) -> list[str]:
    """Useful jazz/pop chords in the chosen key (click-to-add on CPL page)."""
    k = str(home_key or "C").strip() or "C"
    if _is_minor_home_key(k):
        specs = [
            (0, "m7"),
            (2, "m7b5"),
            (3, "maj7"),
            (5, "m7"),
            (7, "m7"),
            (8, "maj7"),
            (10, "7"),
            (7, "7"),
        ]
    else:
        specs = [
            (0, "maj7"),
            (2, "m7"),
            (4, "m7"),
            (5, "maj7"),
            (7, "7"),
            (9, "m7"),
            (11, "m7b5"),
        ]
    out: list[str] = []
    seen: set[str] = set()
    for deg, qual in specs:
        ch = _chord_at_degree(k, deg, qual)
        if ch not in seen:
            seen.add(ch)
            out.append(ch)
    return out


def build_preset_entries(preset_name: str, home_key: str) -> list[dict]:
    spec = _CHORD_PRESETS.get(preset_name)
    if not spec:
        return []
    return [
        {"chord": _chord_at_degree(home_key, deg, qual), "bars": 1}
        for deg, qual in spec
    ]


def suggest_next_chords(
    sections: dict,
    home_key: str,
    *,
    limit: int = 4,
) -> list[str]:
    """Harmony-aware next-chord ideas from the last chord in the progression."""
    weighted = weighted_chords_from_sections(sections)
    if not weighted:
        return [
            _chord_at_degree(home_key, 0, "maj7"),
            _chord_at_degree(home_key, 2, "m7"),
            _chord_at_degree(home_key, 5, "7"),
        ][:limit]

    last = weighted[-1][0]
    q = chord_quality(last)
    key_pc = NOTE_TO_PC.get(chord_root(home_key))
    last_pc = root_pc(last)
    out: list[str] = []

    if key_pc is not None and last_pc is not None:
        rel = (last_pc - key_pc) % 12
        if "dominant" in q:
            out.append(_chord_at_degree(home_key, 0, "maj7"))
            out.append(_chord_at_degree(home_key, 9, "m7"))
            out.append(_chord_at_degree(home_key, 2, "m7"))
        elif "minor" in q and "half" not in q:
            out.append(_chord_at_degree(home_key, 5, "7"))
            out.append(_chord_at_degree(home_key, 0, "maj7"))
            out.append(_chord_at_degree(home_key, 7, "7"))
        elif "major" in q:
            out.append(_chord_at_degree(home_key, 2, "m7"))
            out.append(_chord_at_degree(home_key, 5, "7"))
            out.append(_chord_at_degree(home_key, 9, "m7"))
        else:
            out.append(_chord_at_degree(home_key, 5, "7"))
            out.append(_chord_at_degree(home_key, 0, "maj7"))

    for deg, qual in [(2, "m7"), (7, "7"), (0, "maj7"), (9, "m7"), (5, "maj7"), (7, "7")]:
        cand = _chord_at_degree(home_key, deg, qual)
        if cand != last and cand not in out:
            out.append(cand)

    if "maj7" in last.lower() and _chord_at_degree(home_key, 5, "7") not in out:
        out.insert(0, _chord_at_degree(home_key, 5, "7"))

    return out[:limit]


def bars_per_phrase_group(time_signature: str) -> int:
    """Bars per visual phrase row on chord charts (follows song meter)."""
    ts = str(time_signature or "4/4").strip()
    if ts == "6/8":
        return 6
    if ts == "3/4":
        return 3
    if ts == "2/4":
        return 2
    return 4


def chords_per_measure(time_signature: str) -> int:
    """How many chord slots fit in one notated measure row."""
    ts = str(time_signature or "4/4").strip()
    return {"3/4": 3, "2/4": 2, "6/8": 3}.get(ts, 4)


def roman_for_display_symbol(display: str, key_center: str) -> str:
    """Roman numeral label for a display cell; split measures (``F7|B7`` or ``F7:2|B7:2``)
    get one numeral per chord, each analysed from its own symbol in the same key."""
    from roman_numeral_analysis import chord_to_roman as _c2r

    if not key_center or not display or display == "%":
        return ""
    parts = [p.strip() for p in str(display).split("|") if p.strip()]
    out: list[str] = []
    for part in parts:
        sym = part.split(":")[0].strip()
        out.append(_c2r(sym, key_center) if sym and sym != "%" else "")
    return " | ".join(out) if len(out) > 1 else (out[0] if out else "")


def cpl_progression_bar_chart_html(
    entries: list[dict] | None,
    *,
    time_signature: str = "4/4",
    max_bars: int = 64,
    key_center: str = "",
) -> str:
    """Meter-grouped bar chart: | Em | Em | Em | Em |  then next phrase row."""
    slots = expand_entries_to_display_slots(entries)[:max_bars]
    if not slots:
        return ""
    from roman_numeral_analysis import chord_to_roman as _c2r

    group_size = max(1, bars_per_phrase_group(time_signature))
    bits: list[str] = ['<div class="cpl-bar-chart-block">']
    for start in range(0, len(slots), group_size):
        chunk = slots[start : start + group_size]
        bits.append('<div class="cpl-bar-chart-line">')
        bits.append('<span class="cpl-measure-bar">|</span>')
        for display, _sound in chunk:
            cell_cls = "cpl-bar-chord-cell"
            if display == "%":
                cell_cls += " cpl-repeat-cell"
            roman = ""
            if key_center and display and display != "%":
                roman = roman_for_display_symbol(display, key_center)
            roman_html = (
                f'<span class="cpl-bar-roman">{_html.escape(roman)}</span>'
                if roman
                else ""
            )
            bits.append(
                f'<span class="{cell_cls}">'
                f'{_html.escape(display)}{roman_html}</span>'
            )
            bits.append('<span class="cpl-measure-bar">|</span>')
        bits.append("</div>")
    bits.append("</div>")
    return "".join(bits)


def entries_chord_tiles_html(
    entries: list[dict] | None,
    *,
    time_signature: str = "4/4",
    max_tiles: int = 48,
    lead_sheet: bool = False,
    key_center: str = "",
) -> str:
    """Chord cells grouped by time signature; % for repeat notation (lead-sheet style)."""
    slots = expand_entries_to_display_slots(entries)[:max_tiles]
    if not slots:
        return ""
    from roman_numeral_analysis import chord_to_roman as _c2r

    cells: list[str] = []
    for display, _sound in slots:
        cls = "chord-cell cpl-chord-cell"
        if display == "%":
            cls += " cpl-repeat-cell"
        roman = ""
        if key_center and display and display != "%":
            roman = roman_for_display_symbol(display, key_center)
        roman_html = (
            f'<div class="cpl-roman-label">{_html.escape(roman)}</div>'
            if roman
            else ""
        )
        cells.append(
            f'<div class="{cls}">'
            f'<div class="chord-symbol">{_html.escape(display)}</div>'
            f"{roman_html}"
            f"</div>"
        )
    per_measure = max(1, chords_per_measure(time_signature))
    row_cls = "cpl-measure-row cpl-lead-measure-row" if lead_sheet else "cpl-measure-row"
    wrap_cls = "cpl-measures cpl-lead-sheet" if lead_sheet else "cpl-measures"
    rows: list[str] = []
    for i in range(0, len(cells), per_measure):
        chunk = cells[i : i + per_measure]
        rows.append(
            f'<div class="{row_cls}">'
            '<span class="cpl-measure-bar">|</span>'
            + "".join(chunk)
            + '<span class="cpl-measure-bar">|</span>'
            "</div>"
        )
    return f'<div class="{wrap_cls}">{"".join(rows)}</div>'


def chord_tiles_html(
    chords: list[str], *, max_tiles: int = 16, key_center: str = "",
) -> str:
    if not chords:
        return ""
    entries = [{"chord": ch, "bars": 1} for ch in chords[:max_tiles]]
    return entries_chord_tiles_html(entries, max_tiles=max_tiles, key_center=key_center)


def cpl_section_progression_view(
    active: dict,
    *,
    section_name: str,
    preview_key: str,
    pending_chord: str | None = None,
    time_signature: str = "4/4",
    use_lead_sheet: bool = False,
) -> dict[str, Any]:
    """View model for the CPL builder progression panel (Streamlit page + tests)."""
    active = ensure_original_structure(active)
    home_sections = ensure_all_cpl_sections(active.get("original_sections"))
    home_entries = list(home_sections.get(section_name) or [])
    section_display = display_entries_for_section(active, preview_key, section_name)
    if not section_display and not section_is_empty(home_entries):
        section_display = [
            dict(entry)
            for entry in home_entries
            if normalize_chord_symbol(str(entry.get("chord", "")))
        ]
    chart_html = ""
    tiles_html = ""
    if section_display:
        chart_html = cpl_progression_bar_chart_html(
            section_display,
            time_signature=time_signature,
            key_center=preview_key,
        )
        tiles_html = entries_chord_tiles_html(
            section_display,
            time_signature=time_signature,
            lead_sheet=use_lead_sheet,
            key_center=preview_key,
        )
    has_chords = bool(section_display) or not section_is_empty(home_entries)
    pending = str(pending_chord or "").strip() or None
    show_panel = has_chords or bool(pending)
    panel_bits: list[str] = ['<div class="cpl-live-progression">']
    if chart_html:
        panel_bits.append(chart_html)
    elif tiles_html:
        panel_bits.append(tiles_html)
    if pending:
        from roman_numeral_analysis import chord_to_roman as _c2r

        pending_roman = _c2r(pending, preview_key) if preview_key else ""
        roman_bit = (
            f' <span class="cpl-roman-label">({_html.escape(pending_roman)})</span>'
            if pending_roman
            else ""
        )
        panel_bits.append(
            f'<p class="cpl-pending-hint">Selected: <strong>{_html.escape(pending)}</strong>'
            f"{roman_bit} "
            f"— choose <strong>1</strong>, <strong>2</strong>, or <strong>4</strong> bars below to add it</p>"
        )
    panel_bits.append("</div>")
    native_rows: list[tuple[str, int]] = []
    for entry in section_display:
        chord_label = str(entry.get("chord", "")).strip()
        if not chord_label or chord_label == "%":
            continue
        bar_count = max(1, int(entry.get("bars", 1) or 1))
        native_rows.append((chord_label, bar_count))
    native_lines = [
        f"{chord_label} — {bar_count} bar{'s' if bar_count != 1 else ''}"
        for chord_label, bar_count in native_rows
    ]
    return {
        "section_display": section_display,
        "home_entries": home_entries,
        "chart_html": chart_html,
        "tiles_html": tiles_html,
        "has_chords": has_chords,
        "show_panel": show_panel,
        "panel_html": "".join(panel_bits) if show_panel else "",
        "native_rows": native_rows,
        "native_lines": native_lines,
    }


def cpl_apply_pending_chord_to_section(
    active: dict,
    *,
    section_name: str,
    pending_chord: str,
    bars: int,
    practice_key: str | None = None,
) -> dict:
    """Mirror CPL page bar-button flow: append pending chord, then persist sections.

    ``pending_chord`` is interpreted in ``practice_key`` (sidebar Practice Key) and
    stored in the song's Original Key so sidebar changes project without drift.
    """
    active = ensure_original_structure(active)
    home_sections = ensure_all_cpl_sections(active.get("original_sections"))
    original_key = cpl_draft_written_key(active)
    pk = str(practice_key or original_key).strip() or original_key
    chord = practice_chord_to_original_key(pending_chord, pk, original_key)
    if not chord:
        return active
    home_sections[section_name].append({"chord": chord, "bars": max(1, int(bars or 1))})
    return commit_home_sections(active, home_sections)


def cpl_format_section_line(rows: list[tuple[str, int]]) -> str:
    parts: list[str] = []
    for chord, bar_count in rows:
        unit = "bar" if bar_count == 1 else "bars"
        parts.append(f"{chord} — {bar_count} {unit}")
    return " · ".join(parts)


def cpl_whole_song_progression_view(active: dict, preview_key: str) -> dict[str, Any]:
    """Whole-song display model for the CPL page (native + HTML fallbacks)."""
    active = ensure_original_structure(active)
    home_sections = ensure_all_cpl_sections(active.get("original_sections"))
    section_blocks: list[dict[str, Any]] = []
    for name in filled_section_names(home_sections):
        view = cpl_section_progression_view(
            active,
            section_name=name,
            preview_key=preview_key,
            time_signature=str(active.get("time_signature") or "4/4"),
        )
        if not view["native_rows"]:
            continue
        section_blocks.append(
            {
                "name": name,
                "rows": list(view["native_rows"]),
                "line": cpl_format_section_line(view["native_rows"]),
            }
        )
    return {
        "sections": section_blocks,
        "has_any": bool(section_blocks),
    }


def cpl_apply_chord_with_bars_to_session(
    session_state: dict,
    *,
    section_name: str,
    chord: str,
    bars: int | float,
    st: Any | None = None,
    persist: bool = False,
) -> dict:
    """Simulate CPL page flow: pick chord → choose bars → save draft.

    Chord symbols are Practice-Key facing; storage is always Original Key.
    """
    from chord_subdivisions import Subdivision, join_weighted_subdivisions

    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    original_key = cpl_draft_written_key(active)
    practice_key = cpl_workspace_practice_key(session_state, active)
    symbol = practice_chord_to_original_key(chord, practice_key, original_key)
    if not symbol:
        return active
    entries = list(home.get(section_name) or [])
    duration = float(bars or 1)

    if duration >= 1:
        entries.append({"chord": symbol, "bars": max(1, int(duration))})
    elif duration == 0.5:
        # Half-bar: if the previous entry is itself a lone half-bar chord
        # (written as "X:2" — one chord taking 2 beats), merge the two
        # halves into one subdivided bar. Otherwise append a new bar with
        # the chord occupying the first half (2 beats in 4/4).
        # This never silently shortens an existing full-bar chord.
        if entries:
            last = entries[-1]
            last_chord = str(last.get("chord") or "").strip()
            last_bars = int(last.get("bars", 1) or 1)
            # Merge only when the previous entry is already a half-bar stub
            if (
                last_bars == 1
                and last_chord
                and "|" not in last_chord
                and ":" in last_chord.split("/", 1)[0]
                and last_chord.split("/", 1)[0].split(":")[-1].strip() == "2"
            ):
                base = last_chord.split(":", 1)[0]
                token = join_weighted_subdivisions([
                    Subdivision(base, 2.0, False),
                    Subdivision(symbol, 2.0, False),
                ])
                entries[-1] = {"chord": token, "bars": 1}
            else:
                entries.append({"chord": f"{symbol}:2", "bars": 1})
        else:
            entries.append({"chord": f"{symbol}:2", "bars": 1})
    elif duration == 0.25:
        # Quarter-bar: merge into previous entry only when it is already a
        # partial bar (subdivided "|" or a lone half-bar stub like "X:2").
        # Never silently shorten a full-bar chord.
        if entries:
            last = entries[-1]
            last_chord = str(last.get("chord") or "").strip()
            last_bars = int(last.get("bars", 1) or 1)
            is_subdivided = last_bars == 1 and last_chord and "|" in last_chord
            # Lone half-bar stub: "Db7:2" (one chord occupying 2 beats)
            is_half_stub = (
                last_bars == 1
                and last_chord
                and "|" not in last_chord
                and ":" in last_chord.split("/", 1)[0]
                and last_chord.split("/", 1)[0].split(":")[-1].strip() == "2"
            )
            if is_subdivided:
                from chord_subdivisions import parse_subdivisions as _parse_subs
                subs = _parse_subs(last_chord)
                total_weight = sum(s.weight for s in subs)
                if total_weight + 1.0 <= 4.0:
                    subs_list = list(subs) + [Subdivision(symbol, 1.0, False)]
                    entries[-1] = {"chord": join_weighted_subdivisions(subs_list), "bars": 1}
                else:
                    entries.append({"chord": f"{symbol}:1", "bars": 1})
            elif is_half_stub:
                base = last_chord.split(":", 1)[0]
                token = join_weighted_subdivisions([
                    Subdivision(base, 2.0, False),
                    Subdivision(symbol, 1.0, False),
                ])
                entries[-1] = {"chord": token, "bars": 1}
            else:
                entries.append({"chord": f"{symbol}:1", "bars": 1})
        else:
            entries.append({"chord": f"{symbol}:1", "bars": 1})
    else:
        entries.append({"chord": symbol, "bars": max(1, int(duration))})

    home[section_name] = entries
    cpl_clear_pending_chord(session_state, section_name)
    return cpl_save_draft(session_state, active, home, persist=persist, st=st)


def cpl_on_new_song_callback() -> None:
    """Streamlit on_click — blank draft without LAST_CUSTOM clobber on next run."""
    import streamlit as st

    try:
        try:
            from songs.music_source import mark_cpl_intentional_new_song

            mark_cpl_intentional_new_song(st.session_state)
        except ImportError:
            st.session_state["_cpl_skip_last_custom_restore"] = True
        apply_cpl_session_progression(
            st.session_state,
            start_new_progression(),
            reset_display_key=True,
        )
        st.session_state["_cpl_new_song_flash"] = True
    except Exception as exc:
        st.session_state["_cpl_new_song_flash"] = f"error:{exc!r}"


def on_cpl_original_key_chip(token: str) -> None:
    """Explicit Original Key chip — Streamlit-reliable commit of D (not selectbox remount)."""
    import streamlit as st

    picked = str(token or "").strip()
    if not picked:
        return
    _draft = cpl_active_from_session(st.session_state)
    _before = _normalize_cpl_key_token(str(cpl_draft_written_key(_draft) or "")) or str(cpl_draft_written_key(_draft) or "")
    commit_user_original_key(
        st.session_state,
        picked,
        active=_draft,
        source="chip",
    )
    if (_normalize_cpl_key_token(picked) or picked) != _before:
        st.session_state[CPL_EXPLICIT_KEY_EDIT_ID_KEY] = str(_draft.get("id") or "").strip()
        st.session_state[CPL_COMMIT_OWNER_ID_KEY] = str(_draft.get("id") or "").strip()


def on_cpl_original_key_change() -> None:
    """Lock Original Key from the live widget before remount can restore C.

    Streamlit often fires ``on_change`` when ``cpl_original_key`` remounts to the
    default C. That must not overwrite a saved Trial Song Original Key (D).
    """
    import streamlit as st

    picked = str(st.session_state.get("cpl_original_key") or "").strip()
    if not picked:
        return
    _draft = cpl_active_from_session(st.session_state)
    _own = str(st.session_state.get(CPL_WIDGET_OWNER_ID_KEY) or "").strip()
    if _own and _own != str(_draft.get("id") or "").strip():
        return  # the widget still shows another song: its value is not a choice for this one
    _before = _normalize_cpl_key_token(str(cpl_draft_written_key(_draft) or "")) or str(cpl_draft_written_key(_draft) or "")
    # Was the selectbox already mounted when this run began? Then this on_change is the
    # musician's own selection and is authoritative, including a selection of C major.
    # A fresh mount's on_change is Streamlit publishing its default and stays distrusted.
    _was_live = bool(st.session_state.get(CPL_ORIGINAL_KEY_WIDGET_WAS_LIVE))
    _source = "user_widget" if _was_live else "widget"
    commit_user_original_key(
        st.session_state,
        picked,
        active=_draft,
        source=_source,
    )
    _after = _normalize_cpl_key_token(picked) or picked
    _is_choice = _after != _before and (
        _was_live or _after not in _REMOUNT_ORIGINAL_KEYS
    )
    if _is_choice:
        st.session_state[CPL_EXPLICIT_KEY_EDIT_ID_KEY] = str(_draft.get("id") or "").strip()
        st.session_state[CPL_COMMIT_OWNER_ID_KEY] = str(_draft.get("id") or "").strip()


def cpl_on_save_library_callback() -> None:
    """Streamlit on_click — persist live CPL draft to the custom library."""
    import streamlit as st

    try:
        try:
            from songs.music_source import clear_cpl_intentional_new_song

            clear_cpl_intentional_new_song(st.session_state)
        except ImportError:
            st.session_state.pop("_cpl_skip_last_custom_restore", None)
        active = sync_cpl_draft_widgets_to_active(
            st.session_state, cpl_active_from_session(st.session_state)
        )
        _draft_id = str(active.get("id") or "").strip()
        # Pending/commit tokens and the live widgets are only trusted when they were written for THIS draft.
        _commit_ok = str(st.session_state.get(CPL_COMMIT_OWNER_ID_KEY) or "").strip() in ("", _draft_id)
        _widget_ok = str(st.session_state.get(CPL_WIDGET_OWNER_ID_KEY) or "").strip() in ("", _draft_id)
        title = resolve_cpl_saved_title(st.session_state, active) if (_commit_ok and _widget_ok) else str(active.get("name") or "").strip()
        if not is_generic_cpl_title(title):
            active = commit_user_title(
                st.session_state, title, active=active, assign_widget=False
            )
        # Chip / pending / commit D outranks a remounted selectbox C at save time.
        chosen = str(
            (st.session_state.get(PENDING_CPL_ORIGINAL_KEY) if _commit_ok else "")
            or (st.session_state.get(CPL_ORIGINAL_KEY_COMMIT) if _commit_ok else "")
            or (st.session_state.get("cpl_original_key") if _widget_ok else "")
            or cpl_draft_written_key(active)
            or ""
        ).strip()
        if chosen:
            active = commit_user_original_key(
                st.session_state,
                chosen,
                active=active,
                source="save",
                assign_widget=False,
            )
        st.session_state[CPL_ACTIVE_KEY] = active
        # Capture Practice Key before Save may assign a new song id (pick alias change).
        saved_practice = ""
        try:
            from songs.music_source import custom_pick_key_for
            from songs.practice_key_state import get_practice_concert_key

            pre_pick = str(custom_pick_key_for(active) or "").strip()
            saved_practice = str(
                st.session_state.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET)
                or get_practice_concert_key(st.session_state, pre_pick, default="")
                or ""
            ).strip()
        except Exception:
            saved_practice = str(
                st.session_state.get(CUSTOM_WORKSPACE_PRACTICE_KEY_WIDGET) or ""
            ).strip()
        saved = st.session_state.setdefault(CPL_SAVED_KEY, {})
        name = str(active.get("name") or title or "My Progression").strip() or "My Progression"
        _emptied = str(st.session_state.get(USER_EMPTIED_SONG_ID_KEY) or "").strip()
        _sid = str(active.get("id") or "").strip()
        name = save_progression_named(
            saved,
            name,
            active,
            expected_updated_at=active.get("base_updated_at"),
            cloud_base_updated_at=active.get("cloud_base_updated_at"),
            allow_empty=bool(_emptied and _emptied == _sid),
            explicit_edits={
                "original_key": bool(_sid and str(st.session_state.get(CPL_EXPLICIT_KEY_EDIT_ID_KEY) or "").strip() == _sid),
                "name": bool(_sid and str(st.session_state.get(CPL_EXPLICIT_RENAME_ID_KEY) or "").strip() == _sid),
            },
        )
        st.session_state.pop(CPL_EXPLICIT_KEY_EDIT_ID_KEY, None)
        st.session_state.pop(CPL_EXPLICIT_RENAME_ID_KEY, None)
        st.session_state.pop(USER_EMPTIED_SONG_ID_KEY, None)
        stored = saved.get(name) if isinstance(saved.get(name), dict) else {}
        song_id = str((stored or {}).get("id") or "").strip()
        if not song_id:
            raise RuntimeError("Save to library did not produce a song id")
        live = cpl_active_from_session(st.session_state)
        live["id"] = song_id
        live["name"] = str(stored.get("name") or name)
        live["original_key_center"] = str(
            stored.get("original_key_center") or live.get("original_key_center") or "C"
        ).strip() or "C"
        live["user_locked_home_key"] = True
        live["base_updated_at"] = stored.get("updated_at")
        live["cloud_base_updated_at"] = stored.get("cloud_base_updated_at")
        if not is_generic_cpl_title(live["name"]):
            commit_user_title(
                st.session_state, live["name"], active=live, assign_widget=False
            )
        st.session_state[CPL_ACTIVE_KEY] = live
        mark_cpl_library_saved(st.session_state, song_id)
        # Re-apply Practice Key onto the post-Save pick alias (seed id → library UUID).
        if saved_practice:
            try:
                from songs.music_source import custom_pick_key_for
                from source_session_state import mirror_custom_practice_key_aliases

                new_pick = str(custom_pick_key_for(live) or "").strip()
                mirror_custom_practice_key_aliases(
                    st.session_state, saved_practice, primary_pick=new_pick
                )
                sync_custom_workspace_practice_key(
                    st.session_state,
                    practice_key=saved_practice,
                    active=live,
                    source="cpl_save_preserve_practice",
                )
            except Exception:
                try:
                    sync_custom_workspace_practice_key(
                        st.session_state,
                        practice_key=saved_practice,
                        active=live,
                        source="cpl_save_preserve_practice",
                    )
                except Exception:
                    pass
        try:
            from music_persistent_state import force_save_music_state
            import streamlit as st

            force_save_music_state(st, reason="cpl_save_preserve_practice")
        except Exception:
            pass
        try:
            from songs.music_source import snapshot_last_custom_state

            snapshot_last_custom_state(st.session_state)
        except Exception:
            pass
        st.session_state["_cpl_save_library_flash"] = True
        st.session_state["_cpl_cloud_save_status"] = {
            "state": str(LAST_CLOUD_SAVE_RESULT.get("state") or ""),
            "error": str(LAST_CLOUD_SAVE_RESULT.get("error") or ""),
        }
    except SongSaveConflict as exc:
        # A protective refusal, not a crash: say plainly that NOTHING was saved or changed.
        st.session_state["_cpl_save_library_flash"] = f"{SAVE_REFUSED_FLASH_PREFIX}{exc}"
    except Exception as exc:
        st.session_state["_cpl_save_library_flash"] = f"error:{exc!r}"


def cpl_on_open_backing_callback() -> None:
    """Streamlit on_click — queue Custom → Backing so the next run can navigate."""
    import streamlit as st

    st.session_state[PENDING_CPL_OPEN_BACKING] = True


def apply_pending_cpl_open_backing(session_state: dict, *, st: Any | None = None) -> bool:
    """Seal Trial Song identity and request Backing. True when a click was queued."""
    if not session_state.pop(PENDING_CPL_OPEN_BACKING, False):
        return False
    active = cpl_active_from_session(session_state)
    if st is not None:
        try:
            from music_persistent_state import clear_music_workspace_autosave_block

            clear_music_workspace_autosave_block(st)
        except Exception:
            pass
        active = cpl_save_draft(session_state, active, None, persist=True, st=st)
    else:
        active = cpl_save_draft(session_state, active, None, persist=False, st=None)
    from songs.music_source import set_custom_source, snapshot_last_custom_state

    set_custom_source(session_state)
    if st is not None:
        try:
            from progression_helpers import invalidate_backing_cache
            from songs.music_source import note_active_source_change

            note_active_source_change(st, invalidate_backing=invalidate_backing_cache)
        except Exception:
            pass
    try:
        snapshot_last_custom_state(session_state)
    except Exception:
        pass
    prepare_cpl_backing_handoff(session_state, active, section=None)
    from studio_nav_history import navigate_studio_page
    from studio_scroll_anchors import ANCHOR_BACKING_MAIN_CONTROLS, set_pending_anchor

    set_pending_anchor(session_state, ANCHOR_BACKING_MAIN_CONTROLS)
    navigate_studio_page(session_state, "backing")
    return True


def cpl_append_style_preset_to_section(
    session_state: dict,
    *,
    style: str,
    preset_id: str,
    section_name: str | None = None,
    persist: bool = False,
    st: Any | None = None,
) -> dict:
    """Append a style preset generated in Presets key; store via song Practice Key.

    Product rule: Presets key owns the harmonic sequence that is appended.
    Song Practice Key is only the transpose frame for Original-Key storage.
    Displayed preset chords must equal the chords that land in the section at
    the current song Practice Key.
    """
    section = str(section_name or session_state.get("cpl_edit_section") or "Verse").strip() or "Verse"
    active = cpl_active_from_session(session_state)
    original_key = cpl_draft_written_key(active)
    practice_key = cpl_workspace_practice_key(session_state, active)
    presets_key = (
        str(session_state.get(CPL_PRESETS_KEY_WIDGET) or practice_key).strip() or practice_key
    )
    display_entries = build_style_preset_entries(style, preset_id, presets_key)
    stored = practice_entries_to_original_key(display_entries, practice_key, original_key)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    home[section] = list(home.get(section) or []) + list(stored)
    cpl_clear_pending_chord(session_state, section)
    if stored:
        session_state[f"cpl_last_bars_{section}"] = int(stored[-1].get("bars", 1) or 1)
    return cpl_save_draft(session_state, active, home, persist=persist, st=st)


def cpl_on_append_preset_callback(style: str, preset_id: str) -> None:
    """Streamlit on_click — append the visible Presets-key sequence to the current section."""
    import streamlit as st

    cpl_append_style_preset_to_section(
        st.session_state,
        style=style,
        preset_id=preset_id,
        persist=True,
        st=st,
    )


def cpl_clear_current_section(
    session_state: dict,
    *,
    section_name: str | None = None,
    persist: bool = False,
    st: Any | None = None,
) -> dict:
    """Empty one canonical Custom section. Other sections stay intact."""
    section = str(section_name or session_state.get("cpl_edit_section") or "Verse").strip() or "Verse"
    active = cpl_active_from_session(session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    home[section] = []
    cpl_clear_pending_chord(session_state, section)
    session_state["_cpl_allow_section_shrink"] = True
    active = cpl_save_draft(session_state, active, home, persist=persist, st=st)
    try:
        from songs.music_source import snapshot_last_custom_state

        snapshot_last_custom_state(session_state, allow_empty_same_identity=True)
    except Exception:
        pass
    return active


def cpl_on_clear_section_callback() -> None:
    """Streamlit on_click — empty the active edit section."""
    import streamlit as st

    try:
        from music_persistent_state import clear_music_workspace_autosave_block

        clear_music_workspace_autosave_block(st)
    except Exception:
        pass
    # persist=False: keep the draft dirty so hydrate cannot resurrect a
    # disk blob that still has more chords than the just-cleared section.
    cpl_clear_current_section(st.session_state, persist=False, st=None)


def cpl_on_undo_last_chord_callback() -> None:
    """Streamlit on_click — pop the last chord in the active edit section."""
    import streamlit as st

    section = str(st.session_state.get("cpl_edit_section") or "Verse").strip() or "Verse"
    active = cpl_active_from_session(st.session_state)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    entries = list(home.get(section) or [])
    if not entries:
        return
    entries.pop()
    home[section] = entries
    cpl_clear_pending_chord(st.session_state, section)
    cpl_save_draft(st.session_state, active, home, persist=True, st=st)


def cpl_on_pick_chord_callback(chord: str) -> None:
    """Streamlit on_click — runs before page purge/render (fixes lost chord picks)."""
    import streamlit as st

    section = str(st.session_state.get("cpl_edit_section") or "Verse").strip() or "Verse"
    cpl_set_pending_chord(st.session_state, section=section, chord=chord)


def cpl_on_apply_bars_callback(bars: int | float) -> None:
    """Streamlit on_click — commit pending chord to the active section."""
    import streamlit as st

    section = str(st.session_state.get("cpl_edit_section") or "Verse").strip() or "Verse"
    duration = float(bars or 1)
    if duration >= 1:
        st.session_state[f"cpl_last_bars_{section}"] = int(duration)
    else:
        st.session_state[f"cpl_last_bars_{section}"] = duration
    pending = cpl_get_pending_chord(st.session_state, section)
    if not pending:
        active = cpl_active_from_session(st.session_state)
        home = ensure_all_cpl_sections(active.get("original_sections"))
        entries = list(home.get(section) or [])
        if entries and duration >= 1:
            entries[-1]["bars"] = max(1, int(duration))
            home[section] = entries
            cpl_save_draft(st.session_state, active, home, persist=True, st=st)
            st.session_state["_cpl_last_bar_apply"] = {
                "section": section,
                "bars": duration,
                "source": "resize_last_chord",
                "chord_count": cpl_draft_chord_count(
                    cpl_active_from_session(st.session_state)
                ),
            }
        else:
            st.session_state["_cpl_last_bar_apply"] = {
                "section": section,
                "bars": duration,
                "error": "no_pending_chord",
            }
        return
    active = cpl_apply_chord_with_bars_to_session(
        st.session_state,
        section_name=section,
        chord=str(pending),
        bars=duration,
        st=st,
        persist=True,
    )
    home = ensure_all_cpl_sections(cpl_active_from_session(st.session_state).get("original_sections"))
    st.session_state["_cpl_last_bar_apply"] = {
        "section": section,
        "chord": str(pending),
        "bars": bars,
        "pending_key": cpl_pending_chord_key(section),
        "verse_entries": copy.deepcopy(home.get("Verse") or []),
        "chord_count": cpl_draft_chord_count(active),
    }


def build_cpl_developer_diagnostics(
    session_state: dict,
    active: dict,
    *,
    edit_section: str,
) -> dict[str, Any]:
    """Live CPL state snapshot for developer-mode panel."""
    active = ensure_original_structure(active)
    home = ensure_all_cpl_sections(active.get("original_sections"))
    pending_key = cpl_pending_chord_key(edit_section)
    bars_key = f"cpl_last_bars_{edit_section}"
    preview_key = cpl_draft_preview_key(active)
    pending_chord = cpl_get_pending_chord(session_state, edit_section)
    section_view = cpl_section_progression_view(
        active,
        section_name=edit_section,
        preview_key=preview_key,
        pending_chord=pending_chord,
        time_signature=str(active.get("time_signature") or "4/4"),
    )
    whole_song_view = cpl_whole_song_progression_view(active, preview_key)
    chord_count = cpl_draft_chord_count(active)
    return {
        "widgets": {
            key: session_state.get(key)
            for key in CPL_DRAFT_WIDGET_KEYS
        },
        "widget_lifecycle": {
            "widgets_initialized": bool(session_state.get(CPL_WIDGETS_INITIALIZED_KEY)),
            "reseed_flag_pending": bool(session_state.get("_cpl_reseed_widgets_from_active")),
        },
        "draft": {
            "title": active.get("name"),
            "artist": active.get("artist"),
            "style": active.get("progression_style"),
            "bpm": active.get("bpm"),
            "meter": active.get("time_signature"),
            "original_key": cpl_draft_written_key(active),
            "original_key_center": active.get("original_key_center"),
            "user_locked_home_key": active.get("user_locked_home_key"),
            "section_count": len(filled_section_names(home)),
            "chord_count": chord_count,
            "original_sections": copy.deepcopy(home),
        },
        "session_home_sections": {
            edit_section: copy.deepcopy(home.get(edit_section) or []),
        },
        "display_path": {
            "preview_key": preview_key,
            "section_view": {
                "show_panel": section_view["show_panel"],
                "has_chords": section_view["has_chords"],
                "native_rows": section_view["native_rows"],
                "home_entry_count": len(section_view["home_entries"]),
            },
            "whole_song_view": {
                "has_any": whole_song_view["has_any"],
                "section_names": [block["name"] for block in whole_song_view["sections"]],
                "sections": whole_song_view["sections"],
            },
        },
        "pending": {
            "edit_section": edit_section,
            "pending_chord": pending_chord,
            "pending_section": session_state.get(CPL_PENDING_SECTION_KEY),
            "last_bars": session_state.get(bars_key),
            "pending_by_section": {
                name: cpl_get_pending_chord(session_state, name)
                for name in CPL_EDITABLE_SECTIONS
                if cpl_get_pending_chord(session_state, name)
            },
        },
        "chord_pipeline": {
            "last_chord_click": copy.deepcopy(session_state.get("_cpl_last_chord_click") or {}),
            "last_bar_apply": copy.deepcopy(session_state.get("_cpl_last_bar_apply") or {}),
            "session_verse_entries": copy.deepcopy(home.get("Verse") or []),
        },
        "persistence": {
            "draft_locally_dirty": bool(session_state.get(CPL_DRAFT_DIRTY_KEY)),
            "last_persist_attempt_at": session_state.get("_cpl_last_persist_attempt_at"),
            "last_persist_ok": session_state.get("_cpl_last_persist_ok"),
            "last_cloud_save_ok": session_state.get("_cpl_last_cloud_save_ok"),
            "last_persist_error": session_state.get("_cpl_last_persist_error"),
            "last_autosave_block_reason": session_state.get("_cpl_last_autosave_block_reason"),
            "suite_autosave_block_reason": session_state.get("_suite_autosave_block_reason"),
            "suite_autosave_blocked_after_restore": session_state.get(
                "_suite_autosave_blocked_after_restore"
            ),
            "suite_persist_last_save_cloud": session_state.get("_suite_persist_last_save_cloud"),
            "exported_widget_keys": session_state.get("_cpl_last_exported_widget_keys"),
            "exported_widget_state": copy.deepcopy(
                session_state.get("_cpl_last_exported_widget_state") or {}
            ),
            "builder_version": session_state.get("cpl_builder_version"),
        },
    }


def cpl_page_end_save_should_preserve_sections(
    session_state: dict,
    *,
    sections_snapshot: dict,
) -> bool:
    """True when end-of-page save would not drop newly-added chords."""
    active = cpl_active_from_session(session_state)
    current = ensure_all_cpl_sections(active.get("original_sections"))
    snap = ensure_all_cpl_sections(sections_snapshot)
    snap_count = sum(len(snap.get(name) or []) for name in CPL_EDITABLE_SECTIONS)
    cur_count = sum(len(current.get(name) or []) for name in CPL_EDITABLE_SECTIONS)
    return cur_count >= snap_count
