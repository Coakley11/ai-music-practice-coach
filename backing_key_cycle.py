"""Backing Key Cycle Practice — temporary playback session (not Practice Key).

Authoritative design: ``cursor-prompts/plans/2026-09-02-key-cycle-practice.md``
plus the temporary-cycle-session correction:

- Saved Practice Key never changes.
- Temporary sounding / chart key advances after each completed scope+loop pass.
- Per-owner isolated cycle sessions; no shared ``display_key`` cycling.
"""

from __future__ import annotations

import re
import time
from copy import deepcopy
from typing import Any

from music_theory import (
    NOTE_TO_MIDI,
    key_center_token,
    normalize_root,
    split_key_center,
)

# --- Session / widget keys (stable, never a nonce) ---

BACKING_KEY_CYCLE_SESSIONS_KEY = "_backing_key_cycle_sessions"
# Key Cycling bar Pause / Resume icons (Material, like the Backing card's buttons).
KC_PAUSE_ICON = ":material/pause:"
KC_RESUME_ICON = ":material/play_arrow:"
BACKING_KEY_CYCLE_STEP_KEY = "backing_key_cycle_step"
BACKING_KEY_CYCLE_DIRECTION_KEY = "backing_key_cycle_direction"
BACKING_KEY_SPELLING_PREFS_KEY = "backing_key_spelling_prefs"
BACKING_KEY_CYCLE_START_KEY = "backing_key_cycle_start_key"
BACKING_KEY_CYCLE_UI_OWNER_KEY = "_backing_key_cycle_ui_owner"
# One-shot: after a completed pass, regenerate + autoplay the next sounding key.
BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY = "_backing_key_cycle_continue_play"
# Arrangement / PK / cycle-settings changed — next Play applies; do not autoplay.
BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY = "_backing_key_cycle_settings_pending_play"
# Bounded prepared-audio bag: {sounding_key: {path, signature, bytes_hint}}
BACKING_KEY_CYCLE_PREPARED_KEY = "_backing_key_cycle_prepared"
BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY = "_backing_key_cycle_prefetch_target"
BACKING_KEY_CYCLE_PASS_GAP_KEY = "_backing_key_cycle_pass_gap"
# Path of the take last installed from the prepared bag (see promote_prepared_cycle_audio).
KC_PROMOTED_WAV_PATH_KEY = "_kc_promoted_wav_path"
# Hidden Streamlit bridge (karaoke-style parent button click from the audio iframe).
BACKING_KEY_CYCLE_PASS_FINISHED_LABEL = "Key cycle pass finished"
BACKING_KEY_CYCLE_PASS_FINISHED_KEY = "backing_key_cycle_pass_finished_bridge"

# Canonical cycle mutations must not write Streamlit widget-owned keys. A
# reset can be discovered after Interval / Direction have already rendered in
# the current run; writing their keys then raises StreamlitAPIException. Queue
# the next widget seed under non-widget keys and consume it before the radios
# are instantiated on the next (or current pre-widget) render.
_BACKING_KEY_CYCLE_STEP_UI_SEED_KEY = "_backing_key_cycle_step_ui_seed"
_BACKING_KEY_CYCLE_DIRECTION_UI_SEED_KEY = "_backing_key_cycle_direction_ui_seed"


# The Key Cycling dual-buffer holder lives on <body> (Streamlit reruns cannot drop it) and is never shown: off-screen,
# 1 px, clipped and transparent. Audio plays the same; nothing of it can be seen or tapped.
KC_HOLDER_HIDDEN_CSS = (
    "position:fixed;left:0;top:0;width:1px;height:1px;margin:0;padding:0;border:0;overflow:hidden;"
    "clip-path:inset(50%);opacity:0;pointer-events:none;z-index:-1;"
)


# Interval choices. The step name is what the Interval control and the saved
# preference hold; the integer is the semitone size of one cycle move (the
# cycle session's "interval"). Circle of Fourths moves 5 semitones per step:
# up = C F Bb Eb ... (+5), down = C G D A ... (-5, i.e. ascending fifths).
CYCLE_STEP_SEMITONE = "semitone"
CYCLE_STEP_WHOLE = "whole"
CYCLE_STEP_FOURTH = "fourth"
CYCLE_INTERVAL_BY_STEP: dict[str, int] = {
    CYCLE_STEP_SEMITONE: 1,
    CYCLE_STEP_WHOLE: 2,
    CYCLE_STEP_FOURTH: 5,
}
CYCLE_STEP_LABELS: dict[str, str] = {
    CYCLE_STEP_SEMITONE: "Semitones",
    CYCLE_STEP_WHOLE: "Whole tones",
    CYCLE_STEP_FOURTH: "Circle of Fourths",
}
_CYCLE_STEP_ALIASES: dict[str, str] = {
    "semitone": CYCLE_STEP_SEMITONE,
    "semitones": CYCLE_STEP_SEMITONE,
    "half": CYCLE_STEP_SEMITONE,
    "whole": CYCLE_STEP_WHOLE,
    "wholetone": CYCLE_STEP_WHOLE,
    "whole_tone": CYCLE_STEP_WHOLE,
    "whole tone": CYCLE_STEP_WHOLE,
    "whole tones": CYCLE_STEP_WHOLE,
    "fourth": CYCLE_STEP_FOURTH,
    "fourths": CYCLE_STEP_FOURTH,
    "circle_of_fourths": CYCLE_STEP_FOURTH,
    "circle of fourths": CYCLE_STEP_FOURTH,
}


def normalize_cycle_interval(value: Any) -> int:
    """One cycle move in semitones: 1, 2 or 5. Anything else is a semitone."""
    try:
        mag = abs(int(value or 1))
    except (TypeError, ValueError):
        return 1
    return mag if mag in CYCLE_INTERVAL_BY_STEP.values() else 1


def normalize_cycle_step_name(value: Any) -> str:
    """Interval control value (semitone | whole | fourth); '' when unrecognised."""
    return _CYCLE_STEP_ALIASES.get(str(value or "").strip().lower(), "")


def cycle_step_name_for_interval(interval: Any) -> str:
    mag = normalize_cycle_interval(interval)
    for name, size in CYCLE_INTERVAL_BY_STEP.items():
        if size == mag:
            return name
    return CYCLE_STEP_SEMITONE


def cycle_interval_for_step_name(step: Any) -> int:
    return CYCLE_INTERVAL_BY_STEP.get(normalize_cycle_step_name(step) or CYCLE_STEP_SEMITONE, 1)


def _queue_key_cycle_widget_seed(
    session: dict[str, Any], *, interval: int, direction: str
) -> None:
    session[_BACKING_KEY_CYCLE_STEP_UI_SEED_KEY] = cycle_step_name_for_interval(interval)
    session[_BACKING_KEY_CYCLE_DIRECTION_UI_SEED_KEY] = (
        "down" if str(direction).lower() == "down" else "up"
    )


def _apply_queued_key_cycle_widget_seed(session: dict[str, Any]) -> None:
    """Apply queued radio values before either widget owns its key."""
    step = session.pop(_BACKING_KEY_CYCLE_STEP_UI_SEED_KEY, None)
    direction = session.pop(_BACKING_KEY_CYCLE_DIRECTION_UI_SEED_KEY, None)
    if step is not None:
        session["backing_key_cycle_step_ui"] = str(step)
    if direction is not None:
        session["backing_key_cycle_direction_ui"] = str(direction)

KEY_CYCLE_TOOLTIP = (
    "Automatically repeat the backing track in a new key after each play-through. "
    "Choose semitones, whole tones or the Circle of Fourths, ascending or descending. "
    "Your selected Practice Key stays the same."
)

# Keys persisted across browser refresh (not CONTINUE_PLAY / prepared WAV blobs).
KEY_CYCLE_PERSIST_KEYS: tuple[str, ...] = (
    BACKING_KEY_CYCLE_SESSIONS_KEY,
    "_kc_settings_activation_epoch",
    "_kc_pre_karaoke_set",
    "backing_key_cycle_enabled",
    BACKING_KEY_CYCLE_STEP_KEY,
    BACKING_KEY_CYCLE_DIRECTION_KEY,
    BACKING_KEY_SPELLING_PREFS_KEY,
    "backing_key_cycle_enabled_ui",
    "backing_key_cycle_step_ui",
    "backing_key_cycle_direction_ui",
    BACKING_KEY_CYCLE_UI_OWNER_KEY,
)

# Status values
STATUS_OFF = "off"
STATUS_RUNNING = "running"
STATUS_HELD = "held"
STATUS_STOPPED = "stopped"

# Saved in the cycle session: no playback session exists (Stop ended it, or
# cycling was turned On while stopped). A refreshed page then restores the cycle
# stopped, not as a paused session. Play, Resume, Next / Previous and a jump
# clear it.
CYCLE_SESSION_OVER = "transport_session_over"

# Position rule (user 2026-11-19): a cycle keeps its position only after the musician's own Pause.
# ``user_paused`` is set by an explicit Pause (card / console) and cleared by Resume and by every new
# cycle; a refresh or reopen without it starts at the first key. ``song_id`` binds a cycle to the song
# it was started for: another song never inherits its position, even in the same key.
CYCLE_USER_PAUSED = "user_paused"
CYCLE_SONG_ID = "song_id"

# Owner ids — isolated cycle bags
OWNER_CATALOG = "catalog"
OWNER_CUSTOM = "custom"
OWNER_COMPOSITION = "composition"
OWNER_SBI_ACTIVE = "sbi_active"
OWNER_SBI_CUSTOM = "sbi_custom"
OWNER_SBI_COMPOSITION = "sbi_composition"
OWNER_STYLE_JAM = "style_jam"
OWNER_JAM_GENERATOR = "jam_generator"
OWNER_MISSION = "mission"

CYCLE_OWNERS: tuple[str, ...] = (
    OWNER_CATALOG,
    OWNER_CUSTOM,
    OWNER_COMPOSITION,
    OWNER_SBI_ACTIVE,
    OWNER_SBI_CUSTOM,
    OWNER_SBI_COMPOSITION,
    OWNER_STYLE_JAM,
    OWNER_JAM_GENERATOR,
    OWNER_MISSION,
)

# Pitch-class → default spelling (musician-friendly; matches major-default prefs).
_DEFAULT_BLACK_SPELLING: dict[int, str] = {
    1: "Db",
    3: "Eb",
    6: "F#",
    8: "Ab",
    10: "Bb",
}

_NATURAL_SPELLING: dict[int, str] = {
    0: "C",
    2: "D",
    4: "E",
    5: "F",
    7: "G",
    9: "A",
    11: "B",
}

ENHARMONIC_SPELLING_PAIRS: tuple[tuple[str, str], ...] = (
    ("C#", "Db"),
    ("D#", "Eb"),
    ("F#", "Gb"),
    ("G#", "Ab"),
    ("A#", "Bb"),
)


def _pc_of_tonic(tonic: str) -> int:
    root = normalize_root(str(tonic or "C").strip() or "C")
    return int(NOTE_TO_MIDI.get(root, 60)) % 12


def default_spelling_prefs() -> dict[str, str]:
    return {
        "C#/Db": "Db",
        "D#/Eb": "Eb",
        "F#/Gb": "F#",
        "G#/Ab": "Ab",
        "A#/Bb": "Bb",
    }


def spelling_prefs_from_session(session: dict[str, Any]) -> dict[str, str]:
    raw = session.get(BACKING_KEY_SPELLING_PREFS_KEY)
    prefs = default_spelling_prefs()
    if isinstance(raw, dict):
        for pair, _default in list(prefs.items()):
            chosen = str(raw.get(pair) or "").strip()
            options = pair.split("/")
            if chosen in options:
                prefs[pair] = chosen
    return prefs


def _spelling_for_pc(pc: int, prefs: dict[str, str]) -> str:
    pc = int(pc) % 12
    if pc in _NATURAL_SPELLING:
        return _NATURAL_SPELLING[pc]
    pair_map = {
        1: "C#/Db",
        3: "D#/Eb",
        6: "F#/Gb",
        8: "G#/Ab",
        10: "A#/Bb",
    }
    pair = pair_map.get(pc, "")
    chosen = str(prefs.get(pair) or "").strip()
    if chosen:
        return chosen
    return _DEFAULT_BLACK_SPELLING.get(pc, _NATURAL_SPELLING.get(pc, "C"))


# Minor keys whose flat name is a theoretical key (Dbm 8 flats, Gbm 9, Abm 7):
# always the sharp name. D#m/Ebm and A#m/Bbm keep the musician's preference.
_MINOR_FIXED_TONIC = {1: "C#", 6: "F#", 8: "G#"}


def spell_key_tonic(pc: int, mode: str, prefs: dict[str, str] | None = None) -> str:
    """Name a key's tonic: the spelling prefs, except minors with a single real name.

    Per-pitch prefs alone named C# minor "Dbm" (8 flats) by default -- the wrong
    key name the musician saw on the cycle strip and the cycle Lead Sheet.
    """
    use = prefs if isinstance(prefs, dict) else default_spelling_prefs()
    pc = int(pc) % 12
    if str(mode or "").lower().startswith("min") and pc in _MINOR_FIXED_TONIC:
        return _MINOR_FIXED_TONIC[pc]
    return _spelling_for_pc(pc, use)


def apply_spelling_prefs_to_key(
    key: str,
    prefs: dict[str, str] | None = None,
) -> str:
    """Respell a key name (cycle strip, reading key) per the spelling prefs and its mode."""
    raw = str(key or "").strip()
    if not raw:
        return ""
    try:
        tonic, mode = split_key_center(raw)
    except Exception:
        return raw
    if not tonic or normalize_root(tonic) not in NOTE_TO_MIDI:
        return raw
    return key_center_token(spell_key_tonic(_pc_of_tonic(tonic), mode or "major", prefs), mode or "major")


def apply_spelling_prefs_to_chord(
    chord: str,
    prefs: dict[str, str] | None = None,
) -> str:
    """Respell chord root (and slash bass) per cycle chart spelling prefs.

    Preserves quality suffix. Pitch-class only, so it is not used on chords:
    a chord keeps its authoritative spelling, or the reading key's family when
    it is transposed (it turned C#m into Dbm and E/G# into E/Ab).
    """
    raw = str(chord or "").strip()
    if not raw:
        return ""
    use = prefs if isinstance(prefs, dict) else default_spelling_prefs()
    slash = raw.find("/")
    main = raw[:slash] if slash >= 0 else raw
    bass = raw[slash + 1 :] if slash >= 0 else ""
    import re

    m = re.match(r"^([A-Ga-g](?:#|b|♯|♭)?)(.*)$", main)
    if not m:
        return raw
    root = m.group(1).replace("♯", "#").replace("♭", "b")
    root = root[0].upper() + root[1:]
    suffix = m.group(2) or ""
    pc = _pc_of_tonic(root)
    spelled = _spelling_for_pc(pc, use)
    out = spelled + suffix
    if bass:
        bm = re.match(r"^([A-Ga-g](?:#|b|♯|♭)?)(.*)$", bass.strip())
        if bm:
            broot = bm.group(1).replace("♯", "#").replace("♭", "b")
            broot = broot[0].upper() + broot[1:]
            bpc = _pc_of_tonic(broot)
            out += "/" + _spelling_for_pc(bpc, use) + (bm.group(2) or "")
        else:
            out += "/" + bass
    return out


def cycle_concert_practice_key(
    token: str,
    *,
    semitones: int,
    spelling_prefs: dict[str, str] | None = None,
) -> str:
    """Move a key token by ``semitones``; preserve major/minor mode (pitch math only)."""
    tonic, mode = split_key_center(str(token or "C").strip() or "C")
    prefs = spelling_prefs or default_spelling_prefs()
    pc = (_pc_of_tonic(tonic) + int(semitones)) % 12
    new_tonic = spell_key_tonic(pc, mode or "major", prefs)
    return key_center_token(new_tonic, mode or "major")


def cycle_sequence_length(*, interval: int) -> int:
    """Distinct keys in one full repeating cycle: 12 semitone, 6 whole-tone, 12 fourths."""
    import math

    return 12 // math.gcd(normalize_cycle_interval(interval), 12)


def cycle_key_sequence(session: dict[str, Any], owner: str = "") -> list[str]:
    """One complete repeating cycle in playback order, starting at cycle start key."""
    data = get_owner_cycle_session(session, owner) or {}
    start = str(
        data.get("start_cycle_key")
        or data.get("base_practice_key")
        or current_backing_owner_practice_key(session)
        or "C"
    ).strip() or "C"
    interval = normalize_cycle_interval(data.get("interval"))
    direction = str(data.get("direction") or "up")
    delta = -interval if direction == "down" else interval
    prefs = (
        data.get("spelling_prefs")
        if isinstance(data.get("spelling_prefs"), dict)
        else spelling_prefs_from_session(session)
    )
    n = cycle_sequence_length(interval=interval)
    return [
        cycle_concert_practice_key(start, semitones=i * delta, spelling_prefs=prefs)
        for i in range(n)
    ]


def cycle_chart_mode(session: dict[str, Any]) -> str:
    """Active reading mode for cycle strip / charts: concert | written | shape."""
    instrument = str(session.get("instrument") or "Piano").strip() or "Piano"
    try:
        from instrument_transposition import chart_in_instrument_key, is_transposing_instrument

        if is_transposing_instrument(instrument) and chart_in_instrument_key(session):
            return "written"
    except ImportError:
        pass
    try:
        from guitar_capo import CAPO_ENABLED_KEY

        if instrument == "Guitar" and session.get(CAPO_ENABLED_KEY):
            return "shape"
    except ImportError:
        pass
    return "concert"


def project_cycle_display_key(
    session: dict[str, Any],
    concert_key: str,
    *,
    owner: str = "",
) -> str:
    """Musician-facing cycle label for one concert token (strip + chart).

    Concert audio identity is unchanged. Written mode uses the existing
    instrument transposition helpers. Shape mode keeps the explicitly selected
    guitar shape fixed; the derived capo fret, not the fingering family, moves
    as the concert key cycles.
    """
    concert = str(concert_key or "").strip() or "C"
    mode = cycle_chart_mode(session)
    if mode == "concert":
        # The cycle keeps its own concert tokens (audio identity, prepared takes);
        # the musician reads them with the live Key Spelling preference, so a
        # spelling change relabels without moving the cycle.
        return apply_spelling_prefs_to_key(concert, spelling_prefs_from_session(session)) or concert
    if mode == "written":
        try:
            from instrument_transposition import written_key_for_instrument

            instrument = str(session.get("instrument") or "Piano").strip() or "Piano"
            written = str(
                written_key_for_instrument(concert, instrument, session) or ""
            ).strip()
            return apply_spelling_prefs_to_key(
                written or concert, spelling_prefs_from_session(session)
            ) or concert
        except ImportError:
            return concert
    # shape
    try:
        from guitar_capo import CAPO_SHAPE_KEY, shape_chart_key_for_concert, shape_tonic_only

        shape = shape_tonic_only(str(session.get(CAPO_SHAPE_KEY) or "").strip())
        if not shape:
            return concert
        return shape_chart_key_for_concert(concert, shape)
    except ImportError:
        return concert


def cycle_shape_projection(
    session: dict[str, Any],
    sounding_key: str,
) -> dict[str, Any] | None:
    """Guitar capo projection of one cycling sounding key, or None outside Shape mode.

    The one place the cycle derives the shape chart key and capo fret: the
    playbar capo line, the cycle Lead Sheet and the in-app sheet all read it, so
    a key advance moves the capo fret everywhere at once. The sheet's cells are
    the fixed shapes, the same layout as the non-cycling capo sheet.
    """
    if cycle_chart_mode(session) != "shape":
        return None
    sounding = str(sounding_key or "").strip()
    if not sounding:
        return None
    try:
        from guitar_capo import CAPO_SHAPE_KEY, capo_fret_for_shape, shape_tonic_only

        shape = shape_tonic_only(str(session.get(CAPO_SHAPE_KEY) or "").strip())
        if not shape:
            return None
        return {
            "sounding": sounding,
            "shape_tonic": shape,
            "shape_key": project_cycle_display_key(session, sounding),
            "capo_fret": int(capo_fret_for_shape(sounding, shape)),
        }
    except (ImportError, TypeError, ValueError):
        return None


def project_cycle_display_chord(
    session: dict[str, Any],
    concert_chord: str,
    *,
    sounding_key: str = "",
    owner: str = "",
) -> str:
    """Project one concert chord symbol into the active cycle display key.

    Used by Current/Next Chord / highlight labels so they match strip + sheet
    under Written or Shape mode. Concert audio / timeline event times unchanged.
    """
    src = str(concert_chord or "").strip()
    if not src:
        return ""
    sounding = str(sounding_key or "").strip() or str(
        temporary_playback_key(session) or ""
    ).strip()
    if not sounding:
        return src
    reading = project_cycle_display_key(session, sounding, owner=owner)
    if not reading or reading == sounding:
        return src
    try:
        from effective_practice_context import musician_facing_chord

        projected = musician_facing_chord(src, concert_key=sounding, chart_key=reading)
    except ImportError:
        projected = src
    return projected


def project_cycle_sequence_labels(
    session: dict[str, Any],
    *,
    owner: str = "",
    sequence: list[str] | None = None,
) -> list[str]:
    """Display labels aligned 1:1 with the concert ``cycle_key_sequence``."""
    seq = list(sequence) if sequence is not None else cycle_key_sequence(session, owner)
    return [project_cycle_display_key(session, k, owner=owner) for k in seq]


# Explicit coordinate space for follow-timeline chord labels. Never infer space
# from whether a token happens to appear in displaySequence / readingKey.
FOLLOW_TIMELINE_SPACE_CONCERT = "concert"
FOLLOW_TIMELINE_SPACE_DISPLAY = "display"


def tag_follow_timeline_space(
    timeline: list | None, space: str
) -> list[dict[str, Any]]:
    """Copy timeline events and stamp ``chordSpace`` (concert|display)."""
    want = str(space or "").strip().lower()
    if want not in {FOLLOW_TIMELINE_SPACE_CONCERT, FOLLOW_TIMELINE_SPACE_DISPLAY}:
        want = FOLLOW_TIMELINE_SPACE_CONCERT
    out: list[dict[str, Any]] = []
    if not isinstance(timeline, list):
        return out
    for ev in timeline:
        if not isinstance(ev, dict):
            continue
        tagged = dict(ev)
        tagged["chordSpace"] = want
        out.append(tagged)
    return out


def _project_chord_between_keys(
    chord: str, *, from_key: str, to_key: str
) -> str:
    src = str(chord or "").strip()
    if not src:
        return ""
    a = str(from_key or "").strip()
    b = str(to_key or "").strip()
    if not a or not b or a == b:
        return src
    try:
        from effective_practice_context import musician_facing_chord

        return musician_facing_chord(src, concert_key=a, chart_key=b)
    except ImportError:
        return src


def project_follow_timeline_for_display(
    session: dict[str, Any],
    timeline: list | None,
    *,
    sounding_key: str = "",
    owner: str = "",
) -> list[dict[str, Any]]:
    """Derive a display-space timeline once from a concert-space timeline.

    Event times are unchanged; only ``chord`` (and optional bass spelling) move
    into the active Written/Shape reading key. Result is tagged
    ``chordSpace=display``.
    """
    sounding = str(sounding_key or "").strip() or str(
        temporary_playback_key(session) or ""
    ).strip()
    reading = project_cycle_display_key(session, sounding, owner=owner) if sounding else ""
    concert_tl = tag_follow_timeline_space(timeline, FOLLOW_TIMELINE_SPACE_CONCERT)
    if not concert_tl:
        return []
    if not sounding or not reading or reading == sounding:
        # Same key: the chords keep their own spelling.
        return tag_follow_timeline_space(concert_tl, FOLLOW_TIMELINE_SPACE_DISPLAY)
    out: list[dict[str, Any]] = []
    for ev in concert_tl:
        e = dict(ev)
        e["chord"] = _project_chord_between_keys(
            str(e.get("chord") or ""), from_key=sounding, to_key=reading
        )
        e["chordSpace"] = FOLLOW_TIMELINE_SPACE_DISPLAY
        out.append(e)
    return out


def normalize_follow_timeline_to_concert(
    session: dict[str, Any],
    timeline: list | None,
    *,
    sounding_key: str = "",
    owner: str = "",
) -> list[dict[str, Any]]:
    """Return a concert-space timeline using explicit ``chordSpace`` stamps only.

    - ``chordSpace=concert`` or missing → treat as concert (canonical generate path).
    - ``chordSpace=display`` → inverse-project reading→sounding once.
    Never guesses space from chord text vs displaySequence.
    """
    if not isinstance(timeline, list) or not timeline:
        return []
    sounding = str(sounding_key or "").strip() or str(
        temporary_playback_key(session) or ""
    ).strip()
    reading = project_cycle_display_key(session, sounding, owner=owner) if sounding else ""
    spaces = {
        str(ev.get("chordSpace") or "").strip().lower()
        for ev in timeline
        if isinstance(ev, dict)
    }
    spaces.discard("")
    if spaces == {FOLLOW_TIMELINE_SPACE_DISPLAY}:
        if not sounding or not reading or reading == sounding:
            return tag_follow_timeline_space(timeline, FOLLOW_TIMELINE_SPACE_CONCERT)
        out: list[dict[str, Any]] = []
        for ev in timeline:
            if not isinstance(ev, dict):
                continue
            e = dict(ev)
            e["chord"] = _project_chord_between_keys(
                str(e.get("chord") or ""), from_key=reading, to_key=sounding
            )
            e["chordSpace"] = FOLLOW_TIMELINE_SPACE_CONCERT
            out.append(e)
        return out
    return tag_follow_timeline_space(timeline, FOLLOW_TIMELINE_SPACE_CONCERT)


def display_projection_id(
    session: dict[str, Any],
    *,
    sounding_key: str = "",
    owner: str = "",
) -> str:
    """Stable id for the active sounding→reading projection (not chord text)."""
    sounding = str(sounding_key or "").strip() or str(
        temporary_playback_key(session) or ""
    ).strip()
    reading = project_cycle_display_key(session, sounding, owner=owner) if sounding else ""
    mode = cycle_chart_mode(session)
    semis = 0
    try:
        if sounding and reading and sounding != reading:
            from music_theory import semitone_distance

            semis = int(semitone_distance(sounding, reading))
    except Exception:
        semis = 0
    return f"{sounding}->{reading}|{mode}|{semis}"


def display_projection_bundle(
    session: dict[str, Any],
    *,
    sounding_key: str = "",
    follow_timeline: list | None = None,
    owner: str = "",
    include_timelines: bool = True,
) -> dict[str, Any]:
    """Explicit display-projection fields for one concert sounding key.

    Used for the audible key and for the armed next key so seamless handoff can
    adopt readingKey / displaySemitones without waiting for a later Python
    remount — and without inferring space from chord text.

    When ``include_timelines`` is False, only identity fields are returned
    (cheaper cmd publish path; timelines already ship separately).
    """
    sounding = str(sounding_key or "").strip()
    reading = (
        project_cycle_display_key(session, sounding, owner=owner) if sounding else ""
    )
    mode = cycle_chart_mode(session)
    # Current/Next read what the sheet's cells show: the written key, or the fixed guitar shapes.
    label_reading = reading
    semis = 0
    try:
        if sounding and label_reading and sounding != label_reading:
            from music_theory import semitone_distance

            semis = int(semitone_distance(sounding, label_reading))
    except Exception:
        semis = 0
    try:
        seq = list(cycle_key_sequence(session, owner) or [])
        display_seq = project_cycle_sequence_labels(session, sequence=seq, owner=owner)
    except Exception:
        seq = []
        display_seq = []
    out: dict[str, Any] = {
        "sounding": sounding,
        "readingKey": reading,
        "displaySemitones": semis,
        "displaySequence": list(display_seq),
        "sequence": list(seq),
        "displayProjectionId": display_projection_id(
            session, sounding_key=sounding, owner=owner
        ),
        "followTimelineSpace": FOLLOW_TIMELINE_SPACE_CONCERT,
        "chartMode": mode,
        "spellingPrefs": spelling_prefs_from_session(session),
    }
    if not include_timelines:
        return out
    concert_tl = (
        list(follow_timeline)
        if isinstance(follow_timeline, list)
        else prepared_cycle_follow_timeline(session, sounding)
        if sounding
        else []
    )
    concert_tl = normalize_follow_timeline_to_concert(
        session, concert_tl, sounding_key=sounding, owner=owner
    )
    display_tl = project_follow_timeline_for_display(
        session, concert_tl, sounding_key=sounding, owner=owner
    )
    out["followTimeline"] = list(concert_tl)
    out["displayFollowTimeline"] = list(display_tl)
    return out


# A stray Off arrives with the remount right after the guard is armed (turning On,
# a browser restore, a display reproject). Past this window an Off on the radio is
# the musician's: without an expiry the guard -- disarmed only by a play-started
# ack -- kept reseeding On, and after a refresh Off could not be turned off at all.
SPURIOUS_OFF_WINDOW_SEC = 10.0


def _arm_spurious_off_window(session: dict[str, Any]) -> None:
    import time as _time

    session["_kc_suppress_armed_at"] = _time.time()


def spurious_off_window_expired(session: dict[str, Any]) -> bool:
    """True once the stray-Off guard has outlived its window (unknown arm time: not expired)."""
    import time as _time

    try:
        armed_at = float(session.get("_kc_suppress_armed_at") or 0.0)
    except (TypeError, ValueError):
        return False
    return armed_at > 0 and (_time.time() - armed_at) > SPURIOUS_OFF_WINDOW_SEC


def disarm_spurious_off_on_user_stop(session: dict[str, Any]) -> bool:
    """An explicit Stop ends the start-up phase the stray-Off guard protects; disarm it.

    The guard swallows Off snaps from remount churn while Key Cycling arms and its first take starts,
    and the player's ``play_started`` proof clears it. A user who presses Stop before that proof (a slow
    first render: 16 s with the recorded kit in the real-app trace, longer than the guard's window) left it
    armed, and their next genuine Off was turned back On. After an explicit Stop nothing is starting, and
    the real-app trace shows no remount Off snaps after Stop, so the next Off is the user's.

    Only an explicit user Stop calls this. Key Cycling's own stop, a Pause, settings edits and display
    reprojects keep the guard (the remount storms they cause are the reason it exists).
    """
    armed = bool(session.get("_kc_suppress_spurious_cycle_off")) or int(
        session.get("_kc_suppress_spurious_cycle_off_runs") or 0
    ) > 0
    session.pop("_kc_suppress_spurious_cycle_off", None)
    session.pop("_kc_suppress_spurious_cycle_off_runs", None)
    session.pop("_kc_suppress_armed_at", None)
    if armed:
        _kc_enable_trace(session, "suppress_disarmed_user_stop")
    return armed


def should_honor_cycle_off_request(
    *,
    user_toggled: bool,
    force_off: bool,
    suppress_spurious: bool,
) -> bool:
    """Whether Off/On → Off should stop a live cycle.

    Sidebar Instrument / Written / Shape remounts can recreate the radio at Off
    and Streamlit may mark that as ``user_toggled``. Those runs set
    ``_kc_suppress_spurious_cycle_off`` so display-mode edits keep audio alive.
    Explicit force-off always wins.
    """
    if force_off:
        return True
    if user_toggled and not suppress_spurious:
        return True
    return False


def disarm_spurious_off_on_play_started(
    session: dict[str, Any],
    ack: dict[str, Any] | None,
) -> tuple[bool, str]:
    """Clear the spurious-Off guard once the *current* player proves it is playing.

    The guard swallows Off+user_toggled snaps caused by remount churn right after
    Key Cycling is armed. A genuine Off click looks identical, and no rerun happens
    while audio simply plays, so only a browser-side proof can end the churn phase.
    The ``play_started`` ack must carry the CURRENT cycle id (a new cycle id is minted
    on every start, so a late ack from an earlier session never matches) and an epoch
    not older than the epoch at arming.
    """
    if not isinstance(ack, dict) or str(ack.get("kind") or "") != "play_started":
        return False, "not_play_started"
    if not is_cycle_active(session):
        return False, "cycle_inactive"
    ack_cycle = str(ack.get("cycleId") or "").strip()
    cur_cycle = str(session.get("_kc_cycle_id") or "").strip()
    if not ack_cycle or ack_cycle != cur_cycle:
        return False, "stale_cycle"
    try:
        arm_epoch = int(session.get("_kc_suppress_arm_epoch") or 0)
        if ack.get("epoch") is None or int(ack.get("epoch")) < arm_epoch:
            return False, "stale_epoch"
    except Exception:
        return False, "bad_epoch"
    armed = bool(session.get("_kc_suppress_spurious_cycle_off")) or int(
        session.get("_kc_suppress_spurious_cycle_off_runs") or 0
    ) > 0
    session.pop("_kc_suppress_spurious_cycle_off", None)
    session.pop("_kc_suppress_spurious_cycle_off_runs", None)
    _kc_enable_trace(
        session,
        "suppress_disarmed_play_started",
        was_armed=armed,
        ack_epoch=ack.get("epoch"),
        arm_epoch=arm_epoch,
    )
    return True, "disarmed" if armed else "already_disarmed"


def reproject_key_cycle_display(
    session: dict[str, Any],
    *,
    force: bool = False,
) -> bool:
    """Rebuild strip/chart projection after instrument / Written / Shape change.

    Keeps cycle position, concert audio URLs, and saved Practice Key. Only
    refreshes prepared ``chart_html`` and a display signature for the playbar.

    ``force=True`` (widget on_change paths) always remounts the cmd bridge so a
    mid-cycle Written/Shape edit cannot be dropped when the display signature
    happens to look unchanged. The player cmd builder keeps ``force=False`` so
    routine publishes do not epoch-thrash.
    """
    if not is_cycle_active(session):
        return False
    mode = cycle_chart_mode(session)
    seq = cycle_key_sequence(session)
    labels = project_cycle_sequence_labels(session, sequence=seq)
    instrument = str(session.get("instrument") or "Piano").strip() or "Piano"
    written_bit = "0"
    ttype = ""
    try:
        from instrument_transposition import (
            chart_in_instrument_key,
            selected_transposing_type,
        )

        written_bit = "1" if chart_in_instrument_key(session) else "0"
        ttype = str(selected_transposing_type(session, instrument) or "").strip()
    except ImportError:
        pass
    shape = str(session.get("guitar_capo_shape_key") or "").strip()
    sig = f"{mode}|{','.join(labels)}|{instrument}|{ttype}|{written_bit}|{shape}"
    prev = str(session.get("_kc_display_proj_sig") or "")
    session["_kc_display_proj_sig"] = sig
    current = str(temporary_playback_key(session) or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if isinstance(bag, dict):
        for key, entry in list(bag.items()):
            if not isinstance(entry, dict):
                continue
            # Invalidate cached chart HTML for every prepared key so the next
            # ensure/store path rebuilds under the new reading mode.
            entry["chart_html"] = ""
            entry["display_proj_sig"] = sig
        # Rebuild only the audible key now. Neighbor keys rebuild lazily —
        # blocking the Streamlit run on the whole bag left the cmd bridge
        # empty long enough for mid-cycle Written/Shape clicks to look like
        # product misses.
        if current:
            entry = bag.get(current)
            if isinstance(entry, dict):
                try:
                    store_prepared_cycle_audio(
                        session,
                        sounding_key=current,
                        signature=entry.get("signature"),
                        wav_path=str(entry.get("path") or ""),
                        static_url=str(entry.get("static_url") or ""),
                    )
                except Exception:
                    bag[current] = entry
    # Soft bump so the bridge remounts chips/charts without treating this as
    # a new arrangement Play.
    session["_kc_display_cmd_nonce"] = int(session.get("_kc_display_cmd_nonce") or 0) + 1
    changed = bool(force) or sig != prev
    if changed:
        # Instrument → Sax type → Written can remount Advanced several times. A
        # one-shot suppress flag is consumed on the first Off snap and the next
        # remount then stop_key_cycle → empty cmd / sounding reset to Practice Key.
        session["_kc_suppress_spurious_cycle_off"] = True
        session["_kc_suppress_spurious_cycle_off_runs"] = max(
            int(session.get("_kc_suppress_spurious_cycle_off_runs") or 0),
            4,
        )
        _arm_spurious_off_window(session)
        session["_kc_display_reproject"] = True
        # Remount the cmd bridge so JS receives fresh chart HTML without a
        # new arrangement replace. Player treats displayReproject as skip_remount.
        session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    return changed


def cycle_sequence_index(session: dict[str, Any], owner: str = "") -> int:
    """Index of current sounding key within ``cycle_key_sequence`` (wrap-safe)."""
    seq = cycle_key_sequence(session, owner)
    if not seq:
        return 0
    data = get_owner_cycle_session(session, owner) or {}
    cur = str(
        data.get("current_playback_key")
        or temporary_playback_key(session)
        or ""
    ).strip()
    for i, key_tok in enumerate(seq):
        if _keys_equivalent(key_tok, cur):
            return i
    # Fall back: map offset onto sequence order (direction-aware).
    interval = normalize_cycle_interval(data.get("interval"))
    n = len(seq)
    direction = str(data.get("direction") or "up")
    raw = int(data.get("offset_semitones") or 0) // interval
    if direction == "down":
        return int((-raw) % n)
    return int(raw % n)


def peek_cycle_key_at_delta(session: dict[str, Any], *, steps: int = 1) -> str:
    """Sounding key ``steps`` along the configured sequence without mutating."""
    data = get_owner_cycle_session(session) or {}
    if not data:
        return current_backing_owner_practice_key(session)
    seq = cycle_key_sequence(session)
    if not seq:
        return current_backing_owner_practice_key(session)
    cur = str(data.get("current_playback_key") or temporary_playback_key(session) or "").strip()
    idx = 0
    for i, key_tok in enumerate(seq):
        if _keys_equivalent(key_tok, cur):
            idx = i
            break
    else:
        idx = cycle_sequence_index(session)
    return seq[(idx + int(steps)) % len(seq)]


def next_cycle_playback_key(session: dict[str, Any]) -> str:
    return peek_cycle_key_at_delta(session, steps=1)


def previous_cycle_playback_key(session: dict[str, Any]) -> str:
    return peek_cycle_key_at_delta(session, steps=-1)


def cycle_prefetch_neighbor_keys(session: dict[str, Any]) -> list[str]:
    """Keys to prepare ahead of the sounding pass.

    Include +1 (idle now), +2 (idle after next seamless handoff), and +3
    (following refill after that handoff's Python ack) so component→Python
    latency cannot starve consecutive short passes.
    """
    cur = str(temporary_playback_key(session) or "").strip()
    keys: list[str] = []
    # Adjacent keys first (+1 and -1) so Next and Previous can hit cache.
    for steps in (1, -1, 2, 3):
        k = str(peek_cycle_key_at_delta(session, steps=steps) or "").strip()
        if k and k != cur and k not in keys:
            keys.append(k)
    return keys


def clear_key_cycle_prepared_audio(
    session: dict[str, Any],
    *,
    stop_player: bool = False,
    clear_current_url: bool = True,
) -> None:
    session.pop(BACKING_KEY_CYCLE_PREPARED_KEY, None)
    session.pop(BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, None)
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session.pop("_kc_seamless_handoff", None)
    session.pop("_kc_skip_audio_remount", None)
    if clear_current_url:
        session.pop("_kc_current_static_url", None)
    session.pop("_kc_arrangement_url", None)
    session.pop("_kc_arrangement_reload", None)
    session.pop("_kc_force_arrangement_replace", None)
    session.pop("_kc_force_play_published_url", None)
    # Bump cancel generation so in-flight prefetch / player cmds abandon work.
    session["_kc_prefetch_gen"] = int(session.get("_kc_prefetch_gen") or 0) + 1
    session["_kc_prefetch_cancel"] = True
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    # Only stop the parent dual-buffer on true Off / leave — never on start/On.
    if stop_player:
        session["_kc_force_player_off"] = True
        session["_kc_player_needs_teardown"] = True
        try:
            from backing_key_cycle_handoff import ACKED_IDS_KEY, LAST_PASS_ID_KEY

            session.pop(ACKED_IDS_KEY, None)
            session.pop(LAST_PASS_ID_KEY, None)
        except Exception:
            pass


_BAND_TAG_RE = re.compile(r"\+band\d+-[0-9a-f]{8}$")
# Raised each time the band changes while the cycle plays (discard_prepared_neighbors); sent to the player as "bandGen".
KC_BAND_GEN_KEY = "_kc_band_gen"


def prepared_band_is_current(session: dict[str, Any], signature: Any) -> bool:
    """Whether a take's signature was rendered for the musician's current Backing instruments. The arrangement tag
    (the signature's last part) ends with backing_instruments.tag: "" for the default band, else "+band<v>-<crc>".
    An unknown signature shape is left to the other checks."""
    if not isinstance(signature, tuple) or not signature:
        return True
    try:
        import backing_instruments as _bi

        want = _bi.tag(_bi.spec(session))
    except Exception:
        return True
    m = _BAND_TAG_RE.search(str(signature[-1] or ""))
    return (m.group(0) if m else "") == want


def prepared_cycle_signature(session: dict[str, Any], sounding_key: str) -> Any:
    """The signature the prepared take for ``sounding_key`` was published for (None when none is prepared)."""
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    entry = bag.get(str(sounding_key or "").strip()) if isinstance(bag, dict) else None
    return entry.get("signature") if isinstance(entry, dict) else None


def discard_prepared_neighbors(session: dict[str, Any]) -> int:
    """The band changed while the cycle plays (Backing instruments, owner 2026-12-13): the take sounding now finishes
    as it is, and every other prepared key -- arranged for the old band -- is dropped so the prefetch prepares it
    again. A prepared take's request identity names the key and the cycle, not the band, so it would otherwise still
    count as current and the next handoff would play the old arrangement. The band generation sent to the player
    (KC_BAND_GEN_KEY, cmd "bandGen") goes up, and the page forgets the neighbours it holds when it sees a higher one
    (noteCmdNeighbors). Returns how many were dropped."""
    session[KC_BAND_GEN_KEY] = int(session.get(KC_BAND_GEN_KEY) or 0) + 1
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not isinstance(bag, dict) or not bag:
        return 0
    # Kept: the take(s) named sounding. Right after a step onto an unprepared key _kc_current_static_url can still
    # name the PREVIOUS key's take (a Key Cycling server lag, owned by Key Cycling), so that old-band entry may survive
    # one change; harmless for playback, since the page keeps only the take actually sounding (forgetOldBandNeighbors).
    sounding = {
        str(session.get(k) or "").strip()
        for k in ("_kc_current_static_url", "_kc_playing_static_url")
    } - {""}
    keep = {
        k: e for k, e in bag.items()
        if isinstance(e, dict) and str(e.get("static_url") or "").strip() in sounding
    }
    dropped = len(bag) - len(keep)
    if dropped:
        session[BACKING_KEY_CYCLE_PREPARED_KEY] = keep
        session.pop(BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY, None)
    return dropped


def _bump_cycle_identity(session: dict[str, Any], data: dict[str, Any]) -> dict[str, Any]:
    """New cycle_id / pass_id so late handoffs and stale gens cannot restore old state."""
    data = dict(data)
    try:
        from backing_key_cycle_handoff import new_cycle_id

        data["cycle_id"] = new_cycle_id()
    except Exception:
        import time as _time

        data["cycle_id"] = str(int(_time.time() * 1000))[-12:]
    data["pass_id"] = 0
    data["pending_pass_advance"] = False
    data["last_pass_signature"] = ""
    data["passes_completed"] = 0
    session["_kc_cycle_id"] = data["cycle_id"]
    try:
        from backing_key_cycle_handoff import ACKED_IDS_KEY, LAST_PASS_ID_KEY

        session.pop(ACKED_IDS_KEY, None)
        session[LAST_PASS_ID_KEY] = 0
    except Exception:
        pass
    session.pop("_kc_handoff_pending_acks", None)
    # Invalidate in-flight player cmds / prefetch so the next bridge push
    # carries the new cycleId + sequence (avoids stale playbar fragments).
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    session["_kc_prefetch_gen"] = int(session.get("_kc_prefetch_gen") or 0) + 1
    session["_kc_prefetch_cancel"] = True
    return data


def _mark_settings_pending_no_autoplay(session: dict[str, Any]) -> None:
    session[BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY] = True
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session.pop("_kc_seamless_handoff", None)
    session.pop("_kc_skip_audio_remount", None)
    # Sticky dual-buffer URL can keep playing the prior arrangement after BPM /
    # feel / scope edits. Stash that arrangement's follow timeline + chart so
    # highlighting does not jump to the pending widget BPM before Play.
    try:
        _stash_audible_follow_timeline(session)
        _sig = session.get("_last_backing_signature")
        if _sig is None:
            _sig = session.get("_kc_audible_signature")
        if _sig is not None:
            session["_kc_audible_signature"] = _sig
        _chart = (
            session.get("_kc_last_open_chart_html")
            or session.get("_kc_audible_chart_html")
        )
        if _chart:
            session["_kc_audible_chart_html"] = str(_chart)
        _secs = session.get("_kc_chart_selected_sections")
        if not isinstance(_secs, list):
            _secs = session.get("_kc_audible_section_names")
        if isinstance(_secs, list):
            session["_kc_audible_section_names"] = list(_secs)
        # Capture audible BPM from the arrangement signature (not the widget).
        try:
            _asig = session.get("_kc_audible_signature") or session.get(
                "_last_backing_signature"
            )
            if isinstance(_asig, tuple) and len(_asig) > 4:
                session["_kc_audible_bpm"] = int(_asig[4])
        except (TypeError, ValueError):
            pass
    except Exception:
        pass
    try:
        from songs.key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache

        invalidate_backing_cache(session)
        session[BACKING_NEEDS_REGEN] = True
    except Exception:
        session.pop("_last_backing_wav", None)
        session.pop("_last_backing_signature", None)
        session.pop("_last_backing_wav_path", None)
        session["backing_needs_regen"] = True


def _stash_audible_follow_timeline(session: dict[str, Any]) -> None:
    """Keep the audible arrangement's follow timeline, with its own signature."""
    tl = session.get("_last_backing_timeline")
    if isinstance(tl, list) and tl:
        session["_kc_audible_follow_timeline"] = list(tl)
        session["_kc_audible_follow_timeline_signature"] = session.get(
            "_last_backing_timeline_signature"
        )


def stash_audible_arrangement_after_generate(
    session: dict[str, Any],
    *,
    timeline: list | None,
    signature: Any,
    chart_html: str = "",
    section_names: list | None = None,
    bpm: int | None = None,
    groove: str = "",
) -> None:
    """Record the arrangement that was just installed into the audible buffer."""
    if isinstance(timeline, list) and timeline:
        concert_tl = tag_follow_timeline_space(timeline, FOLLOW_TIMELINE_SPACE_CONCERT)
        session["_kc_audible_follow_timeline"] = list(concert_tl)
        session["_last_backing_timeline"] = list(concert_tl)
        # Each timeline carries the signature (and so the key) it was rendered in.
        session["_kc_audible_follow_timeline_signature"] = signature
        session["_last_backing_timeline_signature"] = signature
        session["_kc_audible_follow_timeline_space"] = FOLLOW_TIMELINE_SPACE_CONCERT
    if signature is not None:
        session["_kc_audible_signature"] = signature
    if chart_html:
        session["_kc_audible_chart_html"] = str(chart_html)
        session["_kc_last_open_chart_html"] = str(chart_html)
    if section_names is not None:
        session["_kc_audible_section_names"] = [str(s) for s in section_names]
    if bpm is not None:
        try:
            session["_kc_audible_bpm"] = int(bpm)
        except (TypeError, ValueError):
            pass
    if groove:
        session["_kc_audible_groove"] = str(groove)
    meter = str(session.get("backing_time_signature") or session.get("time_signature") or "").strip()
    if meter:
        session["_kc_audible_meter"] = meter
    # Arrangement replace finished for this generate — release key lock.
    session.pop("_kc_arr_key_lock", None)


def audible_follow_timeline(session: dict[str, Any]) -> list | None:
    """Timeline matching the sticky/playing arrangement (not pending widget BPM)."""
    tl = session.get("_kc_audible_follow_timeline")
    if isinstance(tl, list) and tl:
        return list(tl)
    tl2 = session.get("_last_backing_timeline")
    if isinstance(tl2, list) and tl2:
        return list(tl2)
    return None


def _note_cycle_session_over_if_stopped(session: dict[str, Any], data: dict[str, Any]) -> None:
    """A cycle record built while nothing plays starts with no playback session."""
    try:
        from backing_transport_intent import transport_session_active

        if not transport_session_active(session):
            data[CYCLE_SESSION_OVER] = True
    except Exception:
        pass


_SONG_CYCLE_OWNERS: frozenset[str] = frozenset({OWNER_CATALOG, OWNER_CUSTOM, OWNER_COMPOSITION})


def _active_song_cycle_identity(session: dict[str, Any]) -> str:
    """The song a song-owned cycle belongs to (the app's one active-song identity), or ''."""
    try:
        from songs.music_source import resolve_active_song_identity

        return str(resolve_active_song_identity(session) or "").strip()
    except Exception:
        return ""


KC_SETTINGS_ACTIVATION_EPOCH_KEY = "_kc_settings_activation_epoch"


def _reset_key_cycle_settings_to_defaults(session: dict[str, Any]) -> None:
    """Interval Semitone, Direction Ascending, the app's default Key Spelling (a new song activation)."""
    session[BACKING_KEY_CYCLE_STEP_KEY] = CYCLE_STEP_SEMITONE
    session[BACKING_KEY_CYCLE_DIRECTION_KEY] = "up"
    session[BACKING_KEY_SPELLING_PREFS_KEY] = default_spelling_prefs()
    _queue_key_cycle_widget_seed(session, interval=1, direction="up")
    # Spelling radios remount from the defaults.
    for sharp, flat in ENHARMONIC_SPELLING_PAIRS:
        session.pop(f"backing_key_spell__{sharp}/{flat}", None)


def ensure_key_cycle_follows_active_song(session: dict[str, Any]) -> bool:
    """Key Cycling belongs to one activation of the active song (user rules 2026-11-19).

    * Same song (page visits, reruns, Pause / Resume / Next / Previous): settings and position kept.
    * Another song became active (active_song_transition's activation epoch moved -- also an earlier
      song chosen again, and two songs in the same key): Interval Semitone, Direction Ascending, the
      default Key Spelling; a running cycle starts again from the new song's first key; nothing
      autoplays.
    * A cycle never carries a position to another song: it records the song it was started for, and a
      different active song restarts it the same way even if no epoch change was seen.
    Returns True when it reset. The saved Practice Key and the song's data are never written.
    """
    try:
        try:
            from active_song_transition import active_song_activation_epoch

            epoch = active_song_activation_epoch(session)
        except ImportError:
            epoch = 0
        seen = session.get(KC_SETTINGS_ACTIVATION_EPOCH_KEY)
        new_activation = seen is not None and int(seen) != int(epoch)
        session[KC_SETTINGS_ACTIVATION_EPOCH_KEY] = int(epoch)
        if key_cycle_in_karaoke_set(session):
            # Karaoke Set exception (user rule 2026-11-19): a song change inside a running set keeps
            # the set's Key Cycling (On/Off, Interval, Direction, Key Spelling); each entry restarts
            # its own cycle (restart_key_cycle_for_entry). The activation is adopted silently above.
            return False

        owner = resolve_cycle_owner(session)
        data = get_owner_cycle_session(session, owner) if owner in _SONG_CYCLE_OWNERS else None
        live = bool(data and data.get("enabled"))
        now = _active_song_cycle_identity(session) if live else ""
        was = str((data or {}).get(CYCLE_SONG_ID) or "").strip()
        other_song = bool(live and now and was and was != now)
        # A cycle saved without its song (written before cycles recorded one) belongs to an unknown
        # song. It was adopted here with its old key, so one stale cycle in D put D on every song
        # active after a refresh -- Let It Be (C), Shallow (G), a Karaoke Blackbird (E) (user report
        # 2026-11-20). It is never adopted: it starts again at the active song's own first key,
        # stopped, keeping the musician's Interval / Direction / Key Spelling.
        orphan = bool(live and now and not was)
        if orphan and not (new_activation or other_song):
            fresh = start_key_cycle(
                session,
                interval=int(data.get("interval") or 1),
                direction="down" if str(data.get("direction") or "up").lower() == "down" else "up",
                spelling_prefs=dict(data.get("spelling_prefs") or {}) or spelling_prefs_from_session(session),
            )
            if fresh:
                _log_cycle_key_write(
                    session,
                    trigger="orphan_cycle_restarted_for_song",
                    old_key=str(data.get("current_playback_key") or ""),
                    new_key=str(fresh.get("current_playback_key") or ""),
                    cycle_id=str(fresh.get("cycle_id") or ""),
                    pass_id=0,
                    extra={"new_song": now[:80], "epoch": int(epoch)},
                )
            try:
                persist_key_cycle_position(session)
            except Exception:
                pass
            return True
        if not (new_activation or other_song):
            return False
        _reset_key_cycle_settings_to_defaults(session)
        if live:
            fresh = start_key_cycle(session, interval=1, direction="up", spelling_prefs=default_spelling_prefs())
            if fresh:
                _log_cycle_key_write(
                    session,
                    trigger="song_changed_new_cycle",
                    old_key=str(data.get("current_playback_key") or ""),
                    new_key=str(fresh.get("current_playback_key") or ""),
                    cycle_id=str(fresh.get("cycle_id") or ""),
                    pass_id=0,
                    extra={"old_song": was[:80], "new_song": now[:80], "epoch": int(epoch)},
                )
        try:
            persist_key_cycle_position(session)
        except Exception:
            pass
        return True
    except Exception:
        return False


def normalize_key_cycle_after_browser_restore(session: dict[str, Any]) -> bool:
    """On a fresh Streamlit process/session with a restored cycle: hold at pass start.

    Preserves current key, offset, interval, direction, and On. Does not autoplay.
    Next Resume seeks to the beginning of that key's pass. Saved Practice Key
    is untouched.
    """
    if session.get("_kc_session_live"):
        return False
    session["_kc_session_live"] = True
    if not is_cycle_active(session):
        return False
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return False
    data = dict(data)
    data["status"] = STATUS_HELD
    session_over = bool(data.get(CYCLE_SESSION_OVER))
    _put_owner_cycle_session(session, owner, data)
    if not data.get(CYCLE_USER_PAUSED):
        # Position rule: only the musician's own Pause is resumed after a refresh / reopen.
        # Anything else (playing, stopped, a finished final key) starts again at the first key
        # and the card offers Play -- the established first-key rule.
        rewind_key_cycle_to_first_key(session)
        session_over = True
    session["_backing_autoplay"] = False
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session.pop("_kc_seamless_handoff", None)
    session.pop("_kc_skip_audio_remount", None)
    session["_backing_transport_user_stopped"] = True
    session["_kc_hard_stop"] = True
    session["_kc_pause_audio"] = True
    session.pop("_kc_resume_play", None)
    session.pop("_kc_restart_play", None)
    if session_over:
        # The last session was stopped: the card offers Play, not a paused
        # session nothing can be heard from.
        session.pop("_kc_refresh_resume_from_start", None)
    else:
        # Resume after refresh starts this key's pass from the first chord.
        session["_kc_refresh_resume_from_start"] = True
        from backing_transport_intent import restore_paused_session

        restore_paused_session(session, reason="key_cycle_browser_restore")
    try:
        session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    except Exception:
        pass
    # Restore does not rehydrate ephemeral suppress flags. Without them, the first
    # Advanced/Lead-Sheet remount that snaps Off/On to Off with on_change would
    # stop_key_cycle immediately after refresh.
    session["_kc_suppress_spurious_cycle_off"] = True
    session["_kc_suppress_spurious_cycle_off_runs"] = max(
        int(session.get("_kc_suppress_spurious_cycle_off_runs") or 0),
        12,
    )
    _arm_spurious_off_window(session)
    session["_kc_suppress_arm_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0)
    session["_kc_reseed_cycle_ui_on"] = True
    session["backing_key_cycle_enabled_ui"] = "On"
    session["backing_key_cycle_enabled"] = True
    return True


def reanchor_key_cycle_from_practice_key(
    session: dict[str, Any],
    *,
    new_key: str = "",
) -> dict[str, Any] | None:
    """Rebuild the cycle from the saved Practice Key while keeping On + settings.

    Always: re-anchor the cycle (index 0 = the new Practice Key), keep On + settings.

    * Actively playing (status running, not paused/stopped): the backing for the new
      anchor is regenerated right away (same auto-apply path as Feel/BPM/Scope) and
      playback continues once it is ready. ``_kc_pk_regen_pending`` suppresses every
      player command until the new WAV is installed, so the new key is never
      published under the previous key's WAV.
    * Paused / stopped / not started: only the anchor and displayed state change; the
      settings stay pending and nothing autoplays - Play or Resume starts the new key.

    Automatic cycling never writes Practice Key; only this user PK change reanchors.
    """
    if not is_cycle_active(session):
        return None
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return None
    base = str(new_key or current_backing_owner_practice_key(session) or "").strip()
    if not base:
        return None
    old = dict(data)
    _was_playing = (
        str(old.get("status") or "") == STATUS_RUNNING
        and not bool(session.get("_backing_transport_user_stopped"))
        and not bool(session.get("_kc_pause_audio"))
        and not bool(session.get("_kc_hard_stop"))
    )
    old_base = str(old.get("base_practice_key") or "").strip()
    old_start = str(old.get("start_cycle_key") or "").strip()
    old_cur = str(old.get("current_playback_key") or "").strip()
    # Only a CHANGE of the Practice Key restarts the sequence. The same key committed again (a remounted control,
    # an instrument or spelling change, a restore) used to send a running cycle back to its first key.
    if _keys_equivalent(old_base, base) and (not old_start or _keys_equivalent(old_start, base)):
        return old

    mag = normalize_cycle_interval(old.get("interval"))
    direc = "down" if str(old.get("direction") or "up").lower() == "down" else "up"
    prefs = (
        dict(old["spelling_prefs"])
        if isinstance(old.get("spelling_prefs"), dict)
        else spelling_prefs_from_session(session)
    )
    _bt, base_mode = split_key_center(base)
    st_tonic, st_mode = split_key_center(base)
    start = base
    if not st_mode and base_mode:
        start = key_center_token(st_tonic, base_mode)

    data = _empty_session(
        owner=owner,
        base_key=base,
        start_key=start,
        interval=mag,
        direction=direc,
        spelling_prefs=prefs,
    )
    data["status"] = STATUS_RUNNING
    data["enabled"] = True
    data["current_playback_key"] = start
    data["offset_semitones"] = 0
    _note_cycle_session_over_if_stopped(session, data)
    data = _bump_cycle_identity(session, data)
    _put_owner_cycle_session(session, owner, data)
    session["backing_key_cycle_enabled"] = True
    # Keep the live static URL so the bridge can push the new cycleId/sequence
    # while settings are pending Play (avoids orphaned playbar chips).
    clear_key_cycle_prepared_audio(session, clear_current_url=False)
    _mark_settings_pending_no_autoplay(session)
    # Keep the last confirmed AUDIBLE key: until the new anchor's WAV is installed the
    # playbar must keep showing what is actually sounding (new anchor = pending).
    session["_kc_cycle_settings_applied"] = (
        int(data.get("interval") or 1),
        str(data.get("direction") or "up"),
        str(data.get("cycle_id") or ""),
    )
    _queue_key_cycle_widget_seed(
        session,
        interval=int(data.get("interval") or 1),
        direction=str(data.get("direction") or "up"),
    )
    try:
        import json
        import os
        import time
        from pathlib import Path

        data_dir = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        data_dir.mkdir(parents=True, exist_ok=True)
        with (data_dir / "_kc_reanchor.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "t": time.time(),
                        "old": old_cur,
                        "new": start,
                        "base": base,
                        "cycle_id": data.get("cycle_id"),
                        "seq0": (cycle_key_sequence(session) or [""])[0],
                    }
                )
                + "\n"
            )
    except Exception:
        pass
    _log_cycle_key_write(
        session,
        trigger="reanchor_practice_key",
        old_key=old_cur,
        new_key=start,
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=0,
        extra={"old_base": old_base, "new_base": base},
    )
    if _was_playing:
        # Practice Key change while playing: the cycle restarts at the new anchor and its
        # backing is regenerated for that key right away (same path as Feel/BPM/Scope),
        # instead of leaving the old key's audio running under the new key's label.
        # Until the new WAV is installed nothing may be published for the new key.
        import time as _t_pk

        session["_kc_pk_regen_pending"] = _t_pk.time()
        session["_kc_user_arrangement_edit"] = True
        try:
            note_key_cycle_arrangement_settings_changed(session)
        except Exception:
            session.pop("_kc_pk_regen_pending", None)
    return data


def _reconcile_keeps_live_cycle(
    session: dict[str, Any],
    data: dict[str, Any] | None,
    *,
    reason: str,
    applied: Any,
    ui_interval: int,
    ui_direction: str,
) -> bool:
    """A live playback session keeps its cycle when the settings check disagrees on its own.

    The Interval / Direction re-check after the radios render is a safety net for a change the
    musician made: their click resets the cycle in its own callback, before this check runs.
    Acceptance run 2026-11-21 on 0cc15d8c (Karaoke Set, 390 px): about 2 s after Resume -- a rerun
    cut off at once by the next -- this check reset a cycle playing D minor to its first key under
    a new cycle id (interval and direction unchanged, Fourths / Ascending); the console read
    "1 / 12 A minor" while D minor sounded. While the transport is playing or paused it now keeps
    the cycle, puts the radios back to the cycle's own settings and records what disagreed.
    Returns True when it kept the cycle (the caller must not reset).
    """
    try:
        from backing_transport_intent import STOPPED, transport_intent

        if transport_intent(session) == STOPPED or not data or not data.get("enabled"):
            return False
    except Exception:
        return False
    d_int = int(data.get("interval") or 1)
    d_dir = "down" if str(data.get("direction") or "up").lower() == "down" else "up"
    _queue_key_cycle_widget_seed(session, interval=d_int, direction=d_dir)
    session["_kc_cycle_settings_applied"] = (d_int, d_dir, str(data.get("cycle_id") or ""))
    cur = str(data.get("current_playback_key") or "")
    _log_cycle_key_write(
        session,
        trigger="settings_check_kept_live_cycle",
        old_key=cur,
        new_key=cur,
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=data.get("pass_id"),
        extra={
            "reason": reason,
            "applied": repr(applied)[:80],
            "ui": [int(ui_interval), str(ui_direction)],
            "data": [d_int, d_dir],
        },
    )
    return True


def reset_key_cycle_position_for_settings(
    session: dict[str, Any],
    *,
    interval: int | None = None,
    direction: str | None = None,
    spelling_prefs: dict[str, str] | None = None,
) -> dict[str, Any] | None:
    """Interval / direction / spelling changed: reset to first key = saved Practice Key.

    Keeps cycling enabled. Does not autoplay.
    """
    if not is_cycle_active(session):
        return None
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return None
    data = dict(data)
    base = str(
        current_backing_owner_practice_key(session)
        or data.get("base_practice_key")
        or "C"
    ).strip() or "C"
    old_cur = str(data.get("current_playback_key") or "").strip()
    if interval is not None:
        data["interval"] = normalize_cycle_interval(interval)
    if direction is not None:
        data["direction"] = "down" if str(direction).lower() == "down" else "up"
    if spelling_prefs is not None:
        data["spelling_prefs"] = dict(spelling_prefs)
    else:
        # The sequence is rebuilt anyway: name it with the live Key Spelling.
        data["spelling_prefs"] = spelling_prefs_from_session(session)
    data["base_practice_key"] = base
    data["start_cycle_key"] = base
    data["current_playback_key"] = base
    data["offset_semitones"] = 0
    data["status"] = STATUS_RUNNING
    data["enabled"] = True
    data = _bump_cycle_identity(session, data)
    _put_owner_cycle_session(session, owner, data)
    clear_key_cycle_prepared_audio(session, clear_current_url=False)
    _mark_settings_pending_no_autoplay(session)
    session.pop("_kc_last_playing_confirm", None)
    session["_kc_cycle_settings_applied"] = (
        int(data.get("interval") or 1),
        str(data.get("direction") or "up"),
        str(data.get("cycle_id") or ""),
    )
    _queue_key_cycle_widget_seed(
        session,
        interval=int(data.get("interval") or 1),
        direction=str(data.get("direction") or "up"),
    )
    _log_cycle_key_write(
        session,
        trigger="reset_for_cycle_settings",
        old_key=old_cur,
        new_key=base,
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=0,
        extra={
            "interval": data.get("interval"),
            "direction": data.get("direction"),
        },
    )
    return data


def authoritative_cycle_current_url(session: dict[str, Any], current_url: str) -> str:
    """The WAV URL that corresponds to the authoritative current cycling key.

    ``currentUrl`` in a player command means *the WAV for ``cmd.sounding``*; the browser
    treats a mismatch for the key it is already playing as "a new arrangement file for
    this key" and reloads it. After any accepted key change the Play-time URL kept in
    ``_kc_current_static_url`` belongs to a DIFFERENT key, so it must never be published.

    Returns the prepared URL of the current key when it is known for the current
    arrangement, ``""`` when ``current_url`` provably belongs to another key (publishing
    is skipped until the right file exists), and ``current_url`` otherwise (explicit
    Play replace pending, nothing prepared, or no evidence it is stale).
    """
    cur = str(current_url or "").strip()
    if (
        session.get("_kc_force_arrangement_replace")
        or session.get("_kc_arrangement_reload")
        or session.get("_kc_arrangement_url")
    ):
        return cur  # an explicit Play (Feel/BPM/Scope) owns the current URL
    data = get_owner_cycle_session(session) or {}
    key = str(data.get("current_playback_key") or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return cur
    live_fp = arrangement_fingerprint_from_signature(session.get("_last_backing_signature"))

    def _same_arrangement(entry: Any) -> bool:
        if not isinstance(entry, dict):
            return False
        fp = arrangement_fingerprint_from_signature(entry.get("signature"))
        return bool(fp) and (not live_fp or fp == live_fp)

    entry = next((e for k, e in bag.items() if _keys_equivalent(k, key)), None)
    own = ""
    if _same_arrangement(entry):
        own = prepared_cycle_static_url(session, next(k for k in bag if _keys_equivalent(k, key)))
    if own:
        return own
    for k, other in bag.items():
        if _keys_equivalent(k, key) or not isinstance(other, dict):
            continue
        if cur and cur == str(other.get("static_url") or "").strip() and _same_arrangement(other):
            return ""  # current_url is another key's WAV: do not publish it under this key
    return cur


def play_wav_adoption_needed(
    session: dict[str, Any],
    fresh_url: str,
    current_url: str,
    *,
    display_guard: bool = False,
) -> bool:
    """True when ``fresh_url`` is a NEW Play-generated WAV that must be adopted.

    Tracks the last Play WAV seen (``_kc_adopted_play_url``). Comparing the Play WAV
    with the *current key's* URL is wrong: after any Next/Previous/handoff the current
    key's URL differs from the Play-time WAV forever, which re-adopted the old WAV as
    an arrangement replace and froze every later key acknowledgement.
    """
    fresh = str(fresh_url or "").strip()
    if not fresh:
        return False
    # The live take was promoted from the prepared bag (natural handoff, Next,
    # Previous): it is the current key's prepared audio, never a new Play. Seen
    # as one (its URL differs from the Play-time WAV), it was adopted as an
    # arrangement replace whose sticky markers (cleared only by a forcePlay
    # publish) made the pass bridge drop every later natural handoff as
    # "explicit_play_owns": the browser advanced, Python stayed, and the next
    # republish snapped the audio back -- the advance-then-revert stutter.
    _promoted = str(session.get(KC_PROMOTED_WAV_PATH_KEY) or "").strip()
    if _promoted and _promoted == str(session.get("_last_backing_wav_path") or "").strip():
        return False
    # A WAV that is the prepared audio of a DIFFERENT cycle key is never a new Play.
    try:
        _p = str(session.get("_last_backing_wav_path") or "").strip()
        _bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
        _cur_key = str((get_owner_cycle_session(session) or {}).get("current_playback_key") or "").strip()
        if _p and _cur_key and isinstance(_bag, dict):
            for _k, _e in _bag.items():
                if (
                    isinstance(_e, dict)
                    and str(_e.get("path") or "").strip() == _p
                    and not _keys_equivalent(_k, _cur_key)
                ):
                    return False
    except Exception:
        pass
    adopted = str(session.get("_kc_adopted_play_url") or "").strip()
    if not adopted:
        # First sighting: adopt only when it differs from what is mounted, then
        # remember it either way.
        need = bool((fresh != str(current_url or "").strip() or not current_url) and not display_guard)
        session["_kc_adopted_play_url"] = fresh
        return need
    if fresh != adopted and not display_guard:
        session["_kc_adopted_play_url"] = fresh
        return True
    return False


def adopt_explicit_arrangement_url(session: dict[str, Any], url: str) -> str:
    """Install a Play-generated static URL and require the sounding buffer to load it.

    Generate writes ``_kc_current_static_url`` before the playbar compares URLs.
    That comparison then sees no change, ``arrangementReload`` stays false, and
    the handoff guard rejects the new file. A sticky arrangement URL keeps the
    replacement distinct from an automatic key handoff until the buffer matches.
    """
    url = str(url or "").strip()
    if not url:
        return ""
    session.pop("_kc_pk_regen_pending", None)
    session.pop("_kc_last_playing_confirm", None)  # the new arrangement is now what sounds
    try:
        import json as _tj, os as _to, time as _tt

        _dd = _to.environ.get("MUSIC_APP_DATA_DIR")
        if _dd:
            with open(_to.path.join(_dd, "_kc_regen_timing.jsonl"), "a", encoding="utf-8") as _f:
                _f.write(_tj.dumps({"t": _tt.time(), "event": "wav_installed", "sig": url[-14:]}) + chr(10))
    except Exception:
        pass
    session["_kc_current_static_url"] = url
    session["_kc_arrangement_url"] = url
    session["_kc_arrangement_reload"] = True
    # Durable until forcePlay publishes — survives an early oneshot pop.
    session["_kc_force_arrangement_replace"] = True
    session.pop("_kc_skip_audio_remount", None)
    # Always bump epoch on explicit Play adopt — even when the static URL hash
    # matches a prior visit. Same-URL + same epoch left the bridge iframe
    # un-remounted and __kcCmdPollSeen skipped the duplicate payload while the
    # active buffer still held the previous BPM/feel WAV.
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    return url


def arrangement_fingerprint_from_signature(sig: Any) -> tuple:
    """Stable arrangement identity for cycle settings (not sounding-key advances).

    Excludes:
    - index 1 sounding key (cycle advances must not look like settings changes)
    - musical-profile mood/intensity tuple (can flip Medium↔Ballad across reruns
      without a user Tempo/Feel/scope edit — that was perpetually invalidating
      WAV and hanging Play waits)
    - trailing event/chord counts and short-pass markers
    """
    if not isinstance(sig, tuple) or len(sig) < 3:
        return ()
    parts: list[Any] = [sig[0]]
    for i in (2, 3, 4, 5, 6, 7, 8, 9):
        if len(sig) > i:
            parts.append(sig[i])
    return tuple(parts)


def arrangement_timing_fingerprint(signature: Any) -> tuple[Any, ...]:
    """Key-independent arrange clock for timeline transpose reuse.

    Alias of ``arrangement_fingerprint_from_signature`` — same SSOT (excludes
    sounding key; includes song/level/feel/bpm/meter/loops/scope).
    """
    if isinstance(signature, list):
        signature = tuple(signature)
    return arrangement_fingerprint_from_signature(signature)


def arrangement_timing_fingerprints_match(a: Any, b: Any) -> bool:
    """True when both fingerprints are non-empty and equal."""
    fa = tuple(a) if isinstance(a, (tuple, list)) else ()
    fb = tuple(b) if isinstance(b, (tuple, list)) else ()
    return bool(fa) and bool(fb) and fa == fb


def sync_key_cycle_after_practice_key_commit(
    session: dict[str, Any],
    *,
    new_key: str = "",
) -> dict[str, Any] | None:
    """Hook for Practice Key widget commits while cycling is On."""
    return reanchor_key_cycle_from_practice_key(session, new_key=new_key)


def consume_key_cycle_settings_pending(session: dict[str, Any]) -> bool:
    """Clear the pending-settings flag (caller must prove arrangement is applied)."""
    if session.pop(BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY, None):
        return True
    return False


def key_cycle_settings_pending(session: dict[str, Any]) -> bool:
    return bool(session.get(BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY))


def _normalize_feel_for_pending(feel: str) -> str:
    raw = str(feel or "").strip()
    if not raw:
        return ""
    try:
        from songs.playback_defaults import normalize_groove_label

        return str(normalize_groove_label(raw) or raw).strip().lower()
    except Exception:
        return raw.lower()


def applied_arrangement_ready(session: dict[str, Any]) -> bool:
    """True when an arrangement is actually installed (disk/URL/WAV), not just clicked."""
    if str(session.get("_kc_current_static_url") or "").strip():
        return True
    path = str(session.get("_last_backing_wav_path") or "").strip()
    if path:
        try:
            from pathlib import Path

            if Path(path).is_file() and Path(path).stat().st_size > 64:
                return True
        except Exception:
            pass
    wav = session.get("_last_backing_wav")
    if isinstance(wav, (bytes, bytearray)) and len(wav) > 64:
        return True
    return False


def _selected_arrangement_triplet(
    session: dict[str, Any],
    *,
    bpm: int | None = None,
    groove: str = "",
    meter: str = "",
) -> tuple[int, str, str]:
    """Committed arrangement selection for Pending match.

    Prefer canonical Tempo/Feel over the live selectbox. After a Feel commit the
    widget often remounts on the prior groove while canonical already holds the
    new one; treating the lagging widget as "selection" cleared Pending and made
    Play regenerate the old Feel (Pop→Blues audible stuck on Blues).
    """
    canon: dict[str, Any] = {}
    normalize_backing_bpm = None
    normalize_backing_groove = None
    try:
        from backing_track_state import (
            canonical_backing_filters,
            normalize_backing_bpm as _nbpm,
            normalize_backing_groove as _ngroove,
        )

        normalize_backing_bpm = _nbpm
        normalize_backing_groove = _ngroove
        raw = canonical_backing_filters(session)
        if isinstance(raw, dict):
            canon = raw
    except Exception:
        canon = {}
    try:
        selected_bpm = int(bpm if bpm is not None else 0)
    except (TypeError, ValueError):
        selected_bpm = 0
    if selected_bpm <= 0 and canon:
        try:
            if normalize_backing_bpm is not None:
                selected_bpm = int(
                    normalize_backing_bpm(canon.get("backing_track_bpm")) or 0
                )
            else:
                selected_bpm = int(canon.get("backing_track_bpm") or 0)
        except (TypeError, ValueError):
            selected_bpm = 0
    if selected_bpm <= 0:
        try:
            selected_bpm = int(session.get("backing_track_bpm") or session.get("bpm") or 0)
        except (TypeError, ValueError):
            selected_bpm = 0
    selected_groove = str(groove or "").strip()
    canon_groove = ""
    if canon:
        try:
            if normalize_backing_groove is not None:
                canon_groove = str(
                    normalize_backing_groove(canon.get("backing_groove_style")) or ""
                ).strip()
            else:
                canon_groove = str(canon.get("backing_groove_style") or "").strip()
        except Exception:
            canon_groove = str(canon.get("backing_groove_style") or "").strip()
    if not selected_groove:
        selected_groove = canon_groove or str(
            session.get("backing_groove_style") or ""
        ).strip()
    elif canon_groove and _normalize_feel_for_pending(
        selected_groove
    ) != _normalize_feel_for_pending(canon_groove):
        # Explicit/widget Feel disagrees with committed canonical — trust canon.
        selected_groove = canon_groove
    selected_meter = str(
        meter
        or (
            canon.get("backing_time_signature")
            if canon and canon.get("backing_time_signature_override")
            else ""
        )
        or session.get("backing_time_signature")
        or session.get("time_signature")
        or ""
    ).strip()
    return selected_bpm, selected_groove, selected_meter


def _applied_arrangement_triplet(session: dict[str, Any]) -> tuple[int, str, str]:
    try:
        applied_bpm = int(session.get("_kc_audible_bpm") or 0)
    except (TypeError, ValueError):
        applied_bpm = 0
    applied_groove = str(session.get("_kc_audible_groove") or "").strip()
    applied_meter = str(session.get("_kc_audible_meter") or "").strip()
    sig = session.get("_kc_audible_signature") or session.get("_last_backing_signature")
    if isinstance(sig, (tuple, list)) and len(sig) > 4:
        if applied_bpm <= 0:
            try:
                applied_bpm = int(sig[4] or 0)
            except (TypeError, ValueError):
                applied_bpm = 0
        if not applied_groove:
            applied_groove = str(sig[3] or "").strip()
        if not applied_meter and len(sig) > 5:
            applied_meter = str(sig[5] or "").strip()
    return applied_bpm, applied_groove, applied_meter


def _selected_arrangement_scope(session: dict[str, Any]) -> tuple[int, tuple[str, ...]]:
    """Committed loops + selected section names for arrangement match."""
    loops = 0
    sections: tuple[str, ...] = ()
    try:
        from backing_track_state import (
            canonical_backing_filters,
            normalize_backing_loops,
            normalize_backing_scope,
        )

        canon = canonical_backing_filters(session) or {}
        if isinstance(canon, dict):
            try:
                loops = int(normalize_backing_loops(canon.get("backing_track_loops")) or 0)
            except (TypeError, ValueError):
                loops = 0
            scope = normalize_backing_scope(canon.get("backing_track_scope"))
            if scope == "Selected sections":
                multi = canon.get("backing_track_multi_sections") or []
                if isinstance(multi, (list, tuple)):
                    sections = tuple(str(x).strip() for x in multi if str(x).strip())
                single = str(canon.get("backing_track_single_section") or "").strip()
                if not sections and single:
                    sections = (single,)
    except Exception:
        pass
    if loops <= 0:
        try:
            loops = int(session.get("backing_track_loops") or 0)
        except (TypeError, ValueError):
            loops = 0
    if not sections:
        multi = session.get("backing_track_multi_sections") or []
        if isinstance(multi, (list, tuple)):
            sections = tuple(str(x).strip() for x in multi if str(x).strip())
    return loops, sections


def _applied_arrangement_scope(session: dict[str, Any]) -> tuple[int, tuple[str, ...]]:
    """Loops + sections from the audible / last-applied backing signature."""
    loops = 0
    sections: tuple[str, ...] = ()
    sig = session.get("_kc_audible_signature") or session.get("_last_backing_signature")
    if isinstance(sig, (tuple, list)):
        if len(sig) > 6:
            try:
                loops = int(sig[6] or 0)
            except (TypeError, ValueError):
                loops = 0
        if len(sig) > 7:
            raw = sig[7]
            if isinstance(raw, (list, tuple)):
                sections = tuple(str(x).strip() for x in raw if str(x).strip())
            elif str(raw or "").strip():
                sections = (str(raw).strip(),)
    return loops, sections


def arrangement_content_matches_selection(
    session: dict[str, Any],
    *,
    bpm: int | None = None,
    groove: str = "",
    meter: str = "",
) -> bool:
    """True when audible Tempo/Feel/meter/loops/scope match the selection.

    Ignores URL readiness. Scope (sections) and loops are included so a
    Verse→Verse+Chorus (or loops) edit is not mistaken for remount noise.
    """
    selected_bpm, selected_groove, selected_meter = _selected_arrangement_triplet(
        session, bpm=bpm, groove=groove, meter=meter
    )
    applied_bpm, applied_groove, applied_meter = _applied_arrangement_triplet(session)
    if selected_bpm <= 0 or applied_bpm <= 0 or int(selected_bpm) != int(applied_bpm):
        return False
    if selected_groove and applied_groove:
        if _normalize_feel_for_pending(selected_groove) != _normalize_feel_for_pending(
            applied_groove
        ):
            return False
    if selected_meter and applied_meter and selected_meter != applied_meter:
        return False
    selected_loops, selected_sections = _selected_arrangement_scope(session)
    applied_loops, applied_sections = _applied_arrangement_scope(session)
    _ = selected_loops, applied_loops  # loops compared via fingerprint / user_edit path
    # Scope: only enforce when the selection side has an explicit section list
    # (Full-song / empty fixtures must not block Pending-clear). Real scope edits
    # set `_kc_user_arrangement_edit` and bypass remount early-returns.
    if selected_sections and selected_sections != applied_sections:
        return False
    # Require audible meta (or last signature) so a bare Play click cannot "match".
    if not (
        session.get("_kc_audible_bpm")
        or session.get("_kc_audible_signature")
        or session.get("_last_backing_signature")
    ):
        return False
    return True


def applied_arrangement_matches_selection(
    session: dict[str, Any],
    *,
    bpm: int | None = None,
    groove: str = "",
    meter: str = "",
) -> bool:
    """True when the audible/last-applied arrangement matches selected widgets."""
    if not arrangement_content_matches_selection(
        session, bpm=bpm, groove=groove, meter=meter
    ):
        return False
    # Prefer disk/URL readiness. If content matches after a just-completed
    # generate, audible meta alone is enough — static URL can lag one remount
    # behind spill, and that lag was re-forcing Pending on the caption.
    if applied_arrangement_ready(session):
        return True
    return bool(
        session.get("_kc_audible_bpm") and session.get("_kc_audible_signature")
    )


def clear_settings_pending_if_arrangement_applied(
    session: dict[str, Any],
    *,
    bpm: int | None = None,
    groove: str = "",
    meter: str = "",
    signature: Any = None,
) -> bool:
    """Clear Pending only when the installed arrangement matches the selection.

    A bare Play click, a failed load, or a newer Tempo/Feel/scope edit must keep
    Pending. When cleared, also seal ``_kc_applied_arrangement_fp`` so remount
    flushes cannot re-arm Pending for the same arrangement.
    """
    if not key_cycle_settings_pending(session):
        # Still seal applied fp when caller proves a match after generate.
        if signature is not None and applied_arrangement_matches_selection(
            session, bpm=bpm, groove=groove, meter=meter
        ):
            session["_kc_applied_arrangement_fp"] = arrangement_fingerprint_from_signature(
                signature
            )
        return False
    if not applied_arrangement_matches_selection(
        session, bpm=bpm, groove=groove, meter=meter
    ):
        return False
    consume_key_cycle_settings_pending(session)
    if signature is not None:
        session["_kc_applied_arrangement_fp"] = arrangement_fingerprint_from_signature(
            signature
        )
    else:
        sig = session.get("_kc_audible_signature") or session.get("_last_backing_signature")
        if sig is not None:
            session["_kc_applied_arrangement_fp"] = arrangement_fingerprint_from_signature(
                sig
            )
    session["_kc_settings_applied_this_play"] = True
    session["_kc_settings_applied_at"] = time.time()
    return True


# How long after a take was installed its redrawn controls may still report their start-up value.
_REMOUNT_NOISE_SECONDS = 8.0


def _song_own_default_groove(session: dict[str, Any]) -> str:
    """The active song's OWN default groove, independent of anything the musician chose ("" when unknown).

    A Catalog song's comes from its catalog record. Otherwise the play session's defaults, recorded when Backing's
    temporary settings started. Never the Feel control, a play-session override or the Backing context's style:
    capturing the musician's choice writes all three, so a "default" read from them was the musician's own
    groove (Fly Me to the Moon, user, 2026-11-28: Pop chosen, then judged against Pop).
    """
    try:
        from backing_track_state import normalize_backing_groove

        ctx = session.get("backing_context") or {}
        if not isinstance(ctx, dict):
            ctx = {}
        pick = str(ctx.get("bound_pick_key") or session.get("active_catalog_pick_key") or "").strip()
        if pick:
            from backing_context import catalog_default_groove_for_pick

            own = normalize_backing_groove(catalog_default_groove_for_pick(pick))
            if own:
                return own
        from backing_play_session import get_backing_play_session

        ps = get_backing_play_session(session) or {}
        return normalize_backing_groove(((ps.get("defaults") or {}).get("groove")) or "")
    except Exception:
        return ""


def settings_change_is_remount_noise(session: dict[str, Any]) -> bool:
    """True when a Feel control's change is the redrawn control, not the musician.

    Right after Play installs a changed arrangement, a redrawn Feel control can report the song's default
    (Pop) over the chosen one (Blues). Only exactly that counts: the song's OWN default groove
    (:func:`_song_own_default_groove`), over a different chosen groove, within moments of the install. Any other
    groove is the musician's and is kept; the caller asks only for the Feel control's own change.
    """
    if not session.get("_kc_settings_applied_this_play"):
        return False
    try:
        if time.time() - float(session.get("_kc_settings_applied_at") or 0) > _REMOUNT_NOISE_SECONDS:
            return False
        from backing_track_state import canonical_backing_filters, normalize_backing_groove

        shown = normalize_backing_groove(session.get("backing_groove_style"))
        chosen = normalize_backing_groove((canonical_backing_filters(session) or {}).get("backing_groove_style"))
        default = _song_own_default_groove(session)
    except Exception:
        return False
    return bool(shown and chosen and default and shown != chosen and shown == default)


def note_key_cycle_arrangement_settings_changed(session: dict[str, Any]) -> None:
    """BPM / loops / feel / scope changed: apply to the CURRENT cycle key.

    Preserves cycle key and sequence position. Rebuilds the arrangement for the
    current key (restart pass from first chord). Continues automatically when
    playback was running; stays stopped until Resume when it was paused.
    Rapid edits bump a generation token so older generates cannot overwrite.
    """
    # Post-Play remount: arrangement fingerprint / widget flush can re-enter here
    # for the arrangement that was just generated. Do not re-arm Pending or wipe
    # the prepared Blues+140 chart on that same apply.
    # Explicit filter on_change (BPM/Feel/scope/loops) and a Practice Key re-anchor are
    # user edits: never treat them as remount noise (a leftover applied-this-play marker
    # used to swallow the FIRST real change after a Play, so nothing regenerated).
    # Scope-only edits used to early-return when Tempo/Feel still matched.
    user_edit = bool(session.pop("_kc_user_arrangement_edit", False))
    if user_edit:
        # The rebuilt take is an arrangement replace, not a prepared handoff.
        session.pop(KC_PROMOTED_WAV_PATH_KEY, None)
    if session.pop("_kc_settings_applied_this_play", None) and not user_edit:
        return
    if not user_edit:
        # Widgets still match the sealed applied arrangement — ignore remount noise.
        try:
            sealed = session.get("_kc_applied_arrangement_fp")
            if sealed and arrangement_content_matches_selection(session):
                return
        except Exception:
            pass
        # Sealed arrangement still matches the last installed signature.
        try:
            sealed = session.get("_kc_applied_arrangement_fp")
            last = session.get("_last_backing_signature") or session.get(
                "_kc_audible_signature"
            )
            if (
                sealed is not None
                and last is not None
                and arrangement_fingerprint_from_signature(last) == sealed
            ):
                return
        except Exception:
            pass

    # Already preparing the newest generation — further same-run flushes must not
    # thrash invalidate.
    try:
        from songs.key_state import BACKING_NEEDS_REGEN

        pending_gen = int(session.get("_kc_arr_apply_gen") or 0)
        if (
            pending_gen
            and bool(session.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY))
            and bool(session.get(BACKING_NEEDS_REGEN))
        ):
            # Still bump gen so a slower prior generate is discarded on finish.
            session["_kc_arr_apply_gen"] = pending_gen + 1
            return
    except Exception:
        pass
    sticky = bool(str(session.get("_kc_current_static_url") or "").strip())
    if is_cycle_active(session) or sticky:
        # Keep prior audible caption/timeline until the new arrangement lands
        # (preparing state). Match the pending-path stash so BPM/Feel/scope
        # widgets do not jump the status panel before audio replaces.
        try:
            _stash_audible_follow_timeline(session)
            _sig = session.get("_last_backing_signature")
            if _sig is None:
                _sig = session.get("_kc_audible_signature")
            if _sig is not None:
                session["_kc_audible_signature"] = _sig
            try:
                _asig = session.get("_kc_audible_signature")
                if isinstance(_asig, tuple) and len(_asig) > 4:
                    session["_kc_audible_bpm"] = int(_asig[4])
                if isinstance(_asig, tuple) and len(_asig) > 3:
                    g = str(_asig[3] or "").strip()
                    if g:
                        session["_kc_audible_groove"] = g
            except (TypeError, ValueError):
                pass
        except Exception:
            pass
        clear_key_cycle_prepared_audio(session, clear_current_url=False)
        # Auto-apply: do not wait for Play. A Practice Key change while playing also
        # lands here (reanchor_key_cycle_from_practice_key); while paused/stopped it and
        # direction/interval changes keep using settings_pending
        # (reset_key_cycle_position_for_settings).
        session.pop(BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY, None)
        try:
            from songs.key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache

            invalidate_backing_cache(session)
            session[BACKING_NEEDS_REGEN] = True
        except Exception:
            session.pop("_last_backing_wav", None)
            session.pop("_last_backing_signature", None)
            session.pop("_last_backing_wav_path", None)
            session["backing_needs_regen"] = True
        session.pop("_kc_applied_arrangement_fp", None)
        gen = int(session.get("_kc_arr_apply_gen") or 0) + 1
        session["_kc_arr_apply_gen"] = gen
        data = get_owner_cycle_session(session) or {}
        # Only the musician's transport intent says whether audio is wanted. The
        # old status / stop-flag mix was rewritten by this very branch (stopped
        # cycles were set RUNNING "temporarily"), so the post-install hold read
        # them as resumed and a BPM or scope edit started a stopped cycle.
        from backing_transport_intent import (
            PLAYING as _TRANSPORT_PLAYING,
            note_playback_settings_changed,
            transport_intent,
        )

        was_playing = transport_intent(session) == _TRANSPORT_PLAYING
        session["_kc_arr_was_playing"] = was_playing
        session.pop("_kc_arr_hold_after", None)
        if was_playing:
            # Lock the current cycle key until the new arrangement is installed so a
            # natural pass-end during prepare cannot walk Bm→Am mid-replace.
            session["_kc_arr_key_lock"] = str(data.get("current_playback_key") or "")
            # Rebuild current key from first chord; keep lead sheet open.
            session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
            session["_kc_restart_play"] = True
            data2 = dict(data) if data else {}
            if data2.get("enabled"):
                data2["status"] = STATUS_RUNNING
                _put_owner_cycle_session(session, resolve_cycle_owner(session), data2)
            session.pop("_backing_transport_user_stopped", None)
            session["_backing_autoplay"] = True
            session["_kc_resume_play"] = True
            session.pop("_kc_pause_audio", None)
            session.pop("_kc_hard_stop", None)
        else:
            # Stopped or paused: nothing is rebuilt or started now. Play rebuilds
            # from the first cycle key; Resume rebuilds this key from its first
            # chord (resume_key_cycle routes pending settings back here).
            note_playback_settings_changed(session, reason="key_cycle_arrangement")
            session.pop("_kc_arr_key_lock", None)
            session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            session.pop("_kc_restart_play", None)
            session.pop("_kc_resume_play", None)
            session["_backing_autoplay"] = False
            session[BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY] = True
        session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
        try:
            session["_backing_play_feedback"] = (
                "Preparing arrangement…"
                if was_playing
                else "Settings updated — they apply when you press Play or Resume."
            )
        except Exception:
            pass
        try:
            _log_cycle_key_write(
                session,
                trigger="arrangement_settings_auto_apply",
                old_key=str(data.get("current_playback_key") or ""),
                new_key=str(data.get("current_playback_key") or ""),
                cycle_id=str(data.get("cycle_id") or ""),
                pass_id=data.get("pass_id"),
                extra={
                    "preserved_offset": data.get("offset_semitones"),
                    "was_playing": was_playing,
                    "gen": gen,
                },
            )
        except Exception:
            pass
        return
    # Cycling Off: invalidate so Play regenerates; no dual-buffer sticky hold.
    try:
        from songs.key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache

        invalidate_backing_cache(session)
        session[BACKING_NEEDS_REGEN] = True
    except Exception:
        session.pop("_last_backing_wav", None)
        session.pop("_last_backing_signature", None)
        session["backing_needs_regen"] = True
    session.pop("_kc_applied_arrangement_fp", None)


def key_cycle_prefetch_generation(session: dict[str, Any]) -> int:
    return int(session.get("_kc_prefetch_gen") or 0)


def arm_key_cycle_prefetch(session: dict[str, Any]) -> int:
    """Clear cancel flag and return the generation token for a new prefetch job."""
    session["_kc_prefetch_cancel"] = False
    gen = int(session.get("_kc_prefetch_gen") or 0)
    session["_kc_prefetch_gen"] = gen
    return gen


def key_cycle_prefetch_still_valid(session: dict[str, Any], gen: int) -> bool:
    if bool(session.get("_kc_prefetch_cancel")):
        return False
    if not is_cycle_active(session):
        return False
    return int(session.get("_kc_prefetch_gen") or 0) == int(gen)


# Page-relative, so the browser resolves it under the app's base path. A root
# path "/app/static/kc/…" escapes it: Streamlit Community Cloud serves the app
# under /~/+/ and the root route answers with a 303 to the login page, so every
# key-cycle buffer got HTML (MEDIA_ERR 4) and cycling played nothing. Same rule
# as Streamlit's own "./static/js/…" bundle; works at the root locally too.
KC_STATIC_URL_PREFIX = "app/static/kc/"


# File lifetime. static/kc is shared by every session of the server (desktop
# and phone on one account are two sessions), so each session publishes into
# its own folder, static/kc/<session id>/, and only ever cleans that folder.
# Cleaning the shared folder against one session's keep set deleted every
# other session's current, prepared and Lead Sheet takes (404 mid-playback).
# Another session's folder is collected only once Streamlit no longer has that
# session active AND the folder has been idle past a grace period: a phone keeps
# playing with its connection dropped. Streamlit disables static serving at
# startup when static/ exceeds 1 GB, so the folder is also kept under a budget
# (inactive folders go first, after a shorter grace).
KC_STATIC_OWN_MAX_FILES = 12
KC_STATIC_INACTIVE_GRACE_SEC = 2 * 60 * 60
KC_STATIC_PRESSURE_GRACE_SEC = 10 * 60
KC_STATIC_BUDGET_BYTES = 640 * 1024 * 1024
KC_STATIC_COLLECT_INTERVAL_SEC = 60.0
_kc_static_last_collect = 0.0


def _kc_static_root() -> Any:
    from pathlib import Path

    path = Path(__file__).resolve().parent / "static" / "kc"
    path.mkdir(parents=True, exist_ok=True)
    return path


def _kc_static_owner() -> str:
    """This Streamlit session's folder name ("local" outside a script run)."""
    try:
        from streamlit.runtime.scriptrunner import get_script_run_ctx

        ctx = get_script_run_ctx(suppress_warning=True)
        sid = str(getattr(ctx, "session_id", "") or "")
    except Exception:
        sid = ""
    sid = "".join(ch for ch in sid if ch.isalnum() or ch == "-")[:64]
    return sid or "local"


def _kc_session_active(owner: str) -> bool:
    """True while Streamlit still has ``owner`` connected (unknown counts as live)."""
    try:
        from streamlit.runtime import Runtime

        if not Runtime.exists():
            return True
        return bool(Runtime.instance().is_active_session(owner))
    except Exception:
        return True


def _kc_static_dir() -> Any:
    """This session's own folder; touching it renews the folder's idle clock."""
    import os

    path = _kc_static_root() / _kc_static_owner()
    path.mkdir(parents=True, exist_ok=True)
    try:
        os.utime(path, None)
    except OSError:
        pass
    return path


def _kc_static_path(url: str) -> Any:
    """Disk path for a published ``app/static/kc/[<owner>/]<name>.wav`` URL, else None."""
    u = str(url or "").strip()
    if not u.startswith(KC_STATIC_URL_PREFIX):
        return None
    parts = u[len(KC_STATIC_URL_PREFIX):].split("/")
    if len(parts) > 2 or not parts[-1].endswith(".wav"):
        return None
    if any(p in ("", ".", "..") for p in parts):
        return None
    return _kc_static_root().joinpath(*parts)


def _kc_static_url_on_disk(url: str) -> bool:
    path = _kc_static_path(url)
    return bool(path is not None and path.is_file())


def _bound_own_static_dir(folder: Any, keep_name: str) -> None:
    """Cap this session's own folder; the newest takes (and ``keep_name``) stay."""
    try:
        files = sorted(folder.glob("*.wav"), key=lambda p: p.stat().st_mtime, reverse=True)
    except OSError:
        return
    for stale in files[KC_STATIC_OWN_MAX_FILES:]:
        if stale.name == keep_name:
            continue
        try:
            stale.unlink()
        except OSError:
            pass


def _collect_inactive_static_dirs(*, force: bool = False) -> None:
    """Remove other sessions' folders that Streamlit no longer has active and that
    have sat idle past the grace period (a shorter grace while over budget).
    An active session's folder is never touched."""
    import shutil
    import time

    global _kc_static_last_collect
    now = time.time()
    if not force and now - _kc_static_last_collect < KC_STATIC_COLLECT_INTERVAL_SEC:
        return
    _kc_static_last_collect = now
    root = _kc_static_root()
    own = _kc_static_owner()
    entries = []
    total = 0
    try:
        children = list(root.iterdir())
    except OSError:
        return
    for child in children:
        try:
            if child.is_dir():
                size = sum(f.stat().st_size for f in child.glob("*.wav"))
            elif child.suffix == ".wav":  # pre-folder layout
                size = child.stat().st_size
            else:
                continue
            total += size
            entries.append((child.stat().st_mtime, child, size))
        except OSError:
            continue
    for mtime, child, size in sorted(entries, key=lambda e: e[0]):
        if child.name == own or (child.is_dir() and _kc_session_active(child.name)):
            continue
        idle = now - mtime
        over_budget = total > KC_STATIC_BUDGET_BYTES
        if idle < (KC_STATIC_PRESSURE_GRACE_SEC if over_budget else KC_STATIC_INACTIVE_GRACE_SEC):
            continue
        try:
            if child.is_dir():
                shutil.rmtree(child, ignore_errors=True)
            else:
                child.unlink()
            total -= size
        except OSError:
            pass


def publish_cycle_wav_static_url(wav_path: str, *, signature: Any = None) -> str:
    """Copy a spilled WAV into this session's ``static/kc/<owner>`` folder and
    return its ``app/static/kc/<owner>/…`` URL."""
    import hashlib
    import os
    import shutil
    from pathlib import Path

    src = Path(str(wav_path or "").strip())
    if not src.is_file():
        return ""
    digest = hashlib.sha1(
        repr(signature if signature is not None else src.name).encode("utf-8", errors="replace")
    ).hexdigest()[:20]
    folder = _kc_static_dir()
    dest = folder / f"{digest}.wav"
    try:
        # Same length is not same content: Pop↔Blues at one BPM often share
        # wav_bytes length, and skipping the copy left currentSrc on stale Pop.
        need_copy = True
        if dest.is_file() and dest.stat().st_size == src.stat().st_size:
            def _md5(path: Path) -> bytes:
                h = hashlib.md5()
                with path.open("rb") as fh:
                    for chunk in iter(lambda: fh.read(1 << 20), b""):
                        h.update(chunk)
                return h.digest()

            need_copy = _md5(dest) != _md5(src)
        if need_copy:
            shutil.copy2(src, dest)
        # copy2 keeps the spill's old mtime; the own-folder cap orders by use.
        os.utime(dest, None)
    except OSError:
        return ""
    _bound_own_static_dir(folder, dest.name)
    _collect_inactive_static_dirs()
    return f"{KC_STATIC_URL_PREFIX}{folder.name}/{digest}.wav"


def ensure_cycle_current_static_url(session: dict[str, Any]) -> str:
    """Return a dual-buffer URL for the current arrangement, publishing if needed.

    Restored sessions often keep WAV bytes / b64 / a path while ``static/kc`` was
    cleaned. Cycle Play then armed Running without a publishable URL. Spill and
    publish before enabling the player.
    """
    cur = str(session.get("_kc_current_static_url") or "").strip()
    if cur and _kc_static_url_on_disk(cur):
        return cur
    if cur:
        session.pop("_kc_current_static_url", None)
        cur = ""
    path = str(session.get("_last_backing_wav_path") or "").strip()
    if path:
        cur = publish_cycle_wav_static_url(
            path, signature=session.get("_last_backing_signature")
        )
        if cur:
            session["_kc_current_static_url"] = cur
            return cur
    try:
        from songs.key_state import load_backing_wav_bytes, spill_backing_wav_to_disk

        blob = load_backing_wav_bytes(session)
        if blob:
            path = spill_backing_wav_to_disk(
                session, blob, session.get("_last_backing_signature") or "kc"
            )
            cur = publish_cycle_wav_static_url(
                path, signature=session.get("_last_backing_signature")
            )
            if cur:
                session["_kc_current_static_url"] = cur
                return cur
    except Exception:
        pass
    return ""


def cycle_audio_publishable(session: dict[str, Any]) -> bool:
    """True when dual-buffer can mount a real static URL for the current pass."""
    return bool(ensure_cycle_current_static_url(session))


def _prepared_chart_bpm_groove(
    session: dict[str, Any],
    *,
    signature: Any = None,
    bpm: int | None = None,
    groove_style: str = "",
) -> tuple[int, str]:
    """Resolve Tempo/Feel for prepared lead sheets.

    Explicit args win, then the arrangement signature, then session chart /
    audible / live widgets. Never treat the old ``bpm=100`` /
    ``groove_style="Pop groove"`` call defaults as intentional — those values
    blocked session fallbacks and resealed Live Follow-Along captions to
    100/Pop after Play while audio was Blues+140.
    """
    resolved_bpm = 0
    try:
        if bpm is not None and int(bpm) > 0:
            resolved_bpm = int(bpm)
    except (TypeError, ValueError):
        resolved_bpm = 0
    if resolved_bpm <= 0 and isinstance(signature, (tuple, list)) and len(signature) > 4:
        try:
            resolved_bpm = int(signature[4] or 0)
        except (TypeError, ValueError):
            resolved_bpm = 0
    if resolved_bpm <= 0:
        for key in (
            "_kc_chart_bpm",
            "_kc_audible_bpm",
            "backing_track_bpm",
            "bpm",
        ):
            try:
                cand = int(session.get(key) or 0)
            except (TypeError, ValueError):
                cand = 0
            if cand > 0:
                resolved_bpm = cand
                break
    if resolved_bpm <= 0:
        resolved_bpm = 100

    resolved_groove = str(groove_style or "").strip()
    if not resolved_groove and isinstance(signature, (tuple, list)) and len(signature) > 3:
        resolved_groove = str(signature[3] or "").strip()
    if not resolved_groove:
        for key in (
            "_kc_chart_groove",
            "_kc_audible_groove",
            "backing_groove_style",
        ):
            cand = str(session.get(key) or "").strip()
            if cand and cand.lower() not in {"auto", "none"}:
                resolved_groove = cand
                break
    if not resolved_groove:
        resolved_groove = "Pop groove"
    return resolved_bpm, resolved_groove


def store_prepared_cycle_audio(
    session: dict[str, Any],
    *,
    sounding_key: str,
    signature: Any,
    wav_path: str = "",
    static_url: str = "",
    chart_html: str = "",
    chords: list[str] | tuple[str, ...] | None = None,
    sections: dict[str, list[str]] | None = None,
    song_name: str = "",
    song_data: dict[str, Any] | None = None,
    selected_section_names: list[str] | tuple[str, ...] | None = None,
    level: str = "Intermediate",
    groove_style: str = "",
    bpm: int | None = None,
    time_signature: str = "4/4",
    timeline: list | None = None,
    take_request: Any = None,
) -> None:
    """Remember prepared neighbor keys only for the request that prepared them."""
    if take_request is not None:
        from backing_take_identity import take_install_allowed

        if not take_install_allowed(session, take_request):
            return
    if not prepared_band_is_current(session, signature):
        # A take rendered for the band before an instrument change (it was in flight when the musician changed it)
        # never re-enters the prepared keys (owner 2026-12-13).
        session["_kc_stale_band_refused"] = int(session.get("_kc_stale_band_refused") or 0) + 1
        return
    key = str(sounding_key or "").strip()
    if not key:
        return
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not isinstance(bag, dict):
        bag = {}
    path = str(wav_path or "").strip()
    url = str(static_url or "").strip()
    if path and not url:
        url = publish_cycle_wav_static_url(path, signature=signature)
    chart_bpm, chart_groove = _prepared_chart_bpm_groove(
        session,
        signature=signature,
        bpm=bpm,
        groove_style=groove_style,
    )
    # Keep session chart meta aligned so later ensure/rebuild paths stay coherent.
    session["_kc_chart_bpm"] = int(chart_bpm)
    session["_kc_chart_groove"] = str(chart_groove)
    html = str(chart_html or "").strip()
    if not html:
        try:
            from backing_key_cycle_handoff import build_cycle_lead_sheet_html

            html = build_cycle_lead_sheet_html(
                sounding_key=key,
                chords=list(chords or ()),
                sections=sections if isinstance(sections, dict) else None,
                song_name=song_name or str(session.get("_kc_chart_song_name") or ""),
                song_data=song_data
                if isinstance(song_data, dict)
                else session.get("_kc_chart_song_data"),
                selected_section_names=selected_section_names
                or session.get("_kc_chart_selected_sections"),
                level=level or str(session.get("_kc_chart_level") or "Intermediate"),
                groove_style=chart_groove,
                bpm=int(chart_bpm),
                time_signature=time_signature
                or str(session.get("_kc_chart_meter") or "4/4"),
                session=session,
                chart_display_key=project_cycle_display_key(session, key),
            )
        except Exception:
            html = ""
    if not html:
        prev = bag.get(key) if isinstance(bag, dict) else None
        if isinstance(prev, dict):
            html = str(prev.get("chart_html") or "").strip()
    # Persist arrangement identity so loops/bpm changes cannot keep a stale URL.
    loops_in_sig = None
    try:
        if isinstance(signature, tuple) and len(signature) >= 7:
            loops_in_sig = int(signature[6])
    except Exception:
        loops_in_sig = None
    # Timeline must match THIS sounding key and stay in concert chord space.
    # Never copy the audible key's `_last_backing_timeline` onto a neighbor —
    # that left Bm chords under Am. Chart HTML may be Written/Shape; timeline
    # chords must not follow the chart into reading space.
    follow_tl: list = []
    if isinstance(timeline, list) and timeline:
        follow_tl = tag_follow_timeline_space(timeline, FOLLOW_TIMELINE_SPACE_CONCERT)
    else:
        # The timeline's own signature: _last_backing_signature moves on its own
        # (a promoted neighbor take), which filed one key's chords under another.
        last_sig = session.get("_last_backing_timeline_signature")
        last_key = ""
        try:
            if isinstance(last_sig, (tuple, list)) and len(last_sig) > 1:
                last_key = str(last_sig[1] or "").strip()
        except Exception:
            last_key = ""
        if last_key and _keys_equivalent(last_key, key):
            raw = session.get("_last_backing_timeline")
            if isinstance(raw, list) and raw:
                follow_tl = normalize_follow_timeline_to_concert(
                    session, raw, sounding_key=key
                )
        if not follow_tl:
            prev_e = bag.get(key) if isinstance(bag, dict) else None
            if isinstance(prev_e, dict):
                prev_tl = prev_e.get("timeline")
                if isinstance(prev_tl, list) and prev_tl:
                    follow_tl = normalize_follow_timeline_to_concert(
                        session, prev_tl, sounding_key=key
                    )
    from backing_take_identity import capture_take_request

    bag[key] = {
        # Cache by sounding key, but never reuse that key across source/session epochs.
        "take_request": capture_take_request(session, prefetch=True),
        "signature": signature,
        "path": path,
        "static_url": url,
        "chart_html": html,
        # How the sheet is read (concert / written key / guitar shapes): a sheet prepared before Shape Mode or
        # written charts were switched is rebuilt, never shown in the old reading (browser 2026-11-25).
        "display": cycle_display_signature(session),
        "loops": loops_in_sig,
        # Concert-space follow timeline for this sounding key — required so
        # Current/Next Chord update on seamless handoff (not the prior key).
        # Events are stamped chordSpace=concert (projection contract).
        "timeline": follow_tl,
        "timelineSpace": FOLLOW_TIMELINE_SPACE_CONCERT,
        # Key-independent arrange clock — JS may transpose chords across keys
        # only when this matches the audible arrangement (BPM/feel/scope/…).
        "arrange_fp": arrangement_timing_fingerprint(signature),
    }
    # Bound memory: keep sounding + ahead/behind neighbors used by dual-buffer.
    keep = {
        temporary_playback_key(session),
        key,
        *cycle_prefetch_neighbor_keys(session),
    }
    keep = {str(k or "").strip() for k in keep if str(k or "").strip()}
    for stale in list(bag.keys()):
        if stale not in keep:
            bag.pop(stale, None)
    session[BACKING_KEY_CYCLE_PREPARED_KEY] = bag
    _prune_cycle_static_files(session)


# A take that drops out of the live set stays on disk this long before the
# cleanup deletes it: the next player command (sent on the next rerun) tells the
# browser to retire its parked/prepared element first, so nothing re-fetches it.
KC_STATIC_RETIRE_GRACE_SEC = 30.0


def _kc_live_static_urls(session: dict[str, Any]) -> list[str]:
    """Every take this session still references: the prepared set, the current,
    playing, arrangement and adopted takes and the open Lead Sheet's take.
    The browser may keep exactly these loaded; cleanup keeps exactly these."""
    raw: list[Any] = []
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if isinstance(bag, dict):
        raw.extend(e.get("static_url") for e in bag.values() if isinstance(e, dict))
    _sheet = session.get("_backing_sheet_static_url")
    raw.extend(
        (
            session.get("_kc_current_static_url"),
            session.get("_kc_playing_static_url"),
            session.get("_kc_arrangement_url"),
            session.get("_kc_adopted_play_url"),
            # The open Lead Sheet's take is published under its own digest.
            _sheet.get("url") if isinstance(_sheet, dict) else "",
        )
    )
    out: list[str] = []
    for u in raw:
        u = str(u or "").strip()
        if u and u not in out:
            out.append(u)
    return out


def _prune_cycle_static_files(session: dict[str, Any]) -> None:
    """Drop this session's published WAVs that are no longer referenced.

    The in-memory bag is already bounded. Leftover ``static/kc`` files are not,
    and once that folder exceeds Streamlit's static cap every neighbor fetch
    stalls in HAVE_NOTHING. Only this session's own folder is cleaned: a file
    missing from this keep set may belong to another session. A file leaves
    only after it has been out of the live set for KC_STATIC_RETIRE_GRACE_SEC,
    by which time the browser has retired the element that held it.
    """
    import os
    import time

    keep: set[str] = set()
    for url in _kc_live_static_urls(session):
        name = url.rsplit("/", 1)[-1]
        if name.endswith(".wav"):
            keep.add(name)
    try:
        import hashlib

        sig = session.get("_last_backing_signature")
        if sig is not None:
            digest = hashlib.sha1(
                repr(sig).encode("utf-8", errors="replace")
            ).hexdigest()[:20]
            keep.add(f"{digest}.wav")
    except Exception:
        pass
    if not keep:
        return
    try:
        folder = _kc_static_dir()
    except Exception:
        return
    now = time.time()
    retiring = dict(session.get("_kc_static_retiring") or {})
    still: dict[str, float] = {}
    for path in folder.glob("*.wav"):
        if path.name in keep:
            try:
                os.utime(path, None)  # in use: the own-folder cap drops older takes first
            except OSError:
                pass
            continue
        since = float(retiring.get(path.name) or now)
        if now - since < KC_STATIC_RETIRE_GRACE_SEC:
            still[path.name] = since
            continue
        try:
            path.unlink()
        except OSError:
            pass
    session["_kc_static_retiring"] = still


def _prepared_entry_current(session: dict[str, Any], entry: dict[str, Any]) -> bool:
    from backing_take_identity import take_install_allowed

    # Older in-memory entries have no request stamp. They cannot establish an
    # owner after an app upgrade; only a new preparation may publish them again.
    request = entry.get("take_request")
    return take_install_allowed(session, request)


def cycle_display_signature(session: dict[str, Any]) -> list[str]:
    """How cycle sheets are read now: the reading mode and what it depends on."""
    mode = cycle_chart_mode(session)
    detail = ""
    try:
        if mode == "shape":
            from guitar_capo import CAPO_SHAPE_KEY, shape_tonic_only

            detail = shape_tonic_only(str(session.get(CAPO_SHAPE_KEY) or ""))
        elif mode == "written":
            from instrument_transposition import selected_transposing_type

            detail = str(selected_transposing_type(dict(session), str(session.get("instrument") or "")) or "")
    except Exception:
        detail = ""
    return [mode, detail]


def _sections_from_timeline(timeline: Any) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    seen: set[tuple[str, int]] = set()
    for ev in timeline or []:
        if not isinstance(ev, dict):
            continue
        name = str(ev.get("section") or "").strip()
        bar = int(ev.get("bar_in_section") or 0)
        if not name or not bar or (name, bar) in seen:
            continue
        seen.add((name, bar))
        out.setdefault(name, []).append(str(ev.get("chord") or ""))
    return out


def _restate_prepared_chart(session: dict[str, Any], key: str, entry: dict[str, Any]) -> str:
    """The prepared key's sheet in the current reading (its concert chords are in its timeline)."""
    sections = _sections_from_timeline(entry.get("timeline"))
    if not sections:
        return ""
    try:
        from backing_key_cycle_handoff import build_cycle_lead_sheet_html

        html = str(build_cycle_lead_sheet_html(
            sounding_key=key,
            sections=sections,
            song_name=str(session.get("_kc_chart_song_name") or ""),
            song_data=session.get("_kc_chart_song_data"),
            selected_section_names=session.get("_kc_chart_selected_sections"),
            level=str(session.get("_kc_chart_level") or "Intermediate"),
            groove_style=str(session.get("_kc_chart_groove") or "Pop groove"),
            bpm=int(session.get("_kc_chart_bpm") or 100),
            time_signature=str(session.get("_kc_chart_meter") or "4/4"),
            session=session,
            chart_display_key=project_cycle_display_key(session, key),
        ) or "").strip()
    except Exception:
        return ""
    if html:
        entry["chart_html"] = html
        entry["display"] = cycle_display_signature(session)
    return html


def prepared_cycle_chart_html(session: dict[str, Any], sounding_key: str) -> str:
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return ""
    entry = bag.get(key)
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return ""
    html = str(entry.get("chart_html") or "").strip()
    if entry.get("display") is not None and list(entry.get("display") or []) != cycle_display_signature(session):
        # Prepared in another reading (Shape Mode / written charts switched since): rebuilt, or not used.
        html = _restate_prepared_chart(session, key, entry)
        if not html:
            return ""
    if "chord-tone-hints" not in html:
        return html
    # A sheet prepared before a Level change still carries that level's hint lines.
    from chord_tone_hints import hints_level, sheet_with_chord_tone_hints

    return sheet_with_chord_tone_hints(html, level=hints_level(session))


def _cycle_step_charts(
    session: dict[str, Any], sequence: list, sounding: str
) -> dict[str, str]:
    """Prepared charts for the keys one Previous / Next press reaches.

    Next from the last key wraps to the first, which is never a prefetch
    neighbour (the pass must not run on by itself), so its chart was missing
    when the musician stepped there.
    """
    seq = [str(k or "").strip() for k in (sequence or []) if str(k or "").strip()]
    cur = str(sounding or "").strip()
    if not seq or cur not in seq:
        return {}
    i = seq.index(cur)
    out: dict[str, str] = {}
    for k in (seq[(i - 1) % len(seq)], seq[(i + 1) % len(seq)]):
        if k and k != cur and k not in out:
            html = prepared_cycle_chart_html(session, k)
            if html:
                out[k] = html
    return out


def prepared_cycle_follow_timeline(
    session: dict[str, Any], sounding_key: str
) -> list:
    """Return the concert follow timeline stored with prepared audio for a key."""
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return []
    entry = bag.get(key)
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return []
    tl = entry.get("timeline")
    if not isinstance(tl, list) or not tl:
        return []
    return normalize_follow_timeline_to_concert(session, tl, sounding_key=key)


def follow_timeline_for_sounding(session: dict[str, Any], sounding_key: str) -> list:
    """Concert follow timeline for the take that is sounding in ``sounding_key``.

    The prepared entry for that key is authoritative. Without one (a cold Next
    key before the neighbor was prepared, a refresh mid-cycle), the last
    rendered / audible timeline is used only after its chords are moved into the
    sounding key -- event times are key-independent. Handed over as-is, it put
    the saved Practice Key's chords (or the previous cycle key's) under the
    audible take on the Lead Sheet's Current / Next Chord.
    """
    key = str(sounding_key or "").strip()
    if not key:
        return []
    prepared = prepared_cycle_follow_timeline(session, key)
    if prepared:
        return prepared
    for raw, sig in (
        (session.get("_last_backing_timeline"), session.get("_last_backing_timeline_signature")),
        (
            session.get("_kc_audible_follow_timeline"),
            session.get("_kc_audible_follow_timeline_signature"),
        ),
    ):
        if not isinstance(raw, list) or not raw:
            continue
        sig_t = tuple(sig) if isinstance(sig, list) else sig
        src_key = str(sig_t[1] if isinstance(sig_t, tuple) and len(sig_t) > 1 else "").strip()
        if not src_key:
            continue
        concert = normalize_follow_timeline_to_concert(session, raw, sounding_key=src_key)
        if _keys_equivalent(src_key, key):
            return concert
        out: list[dict[str, Any]] = []
        for ev in concert:
            e = dict(ev)
            e["chord"] = _project_chord_between_keys(
                str(e.get("chord") or ""), from_key=src_key, to_key=key
            )
            out.append(e)
        return out
    return []


def prepared_cycle_arrange_fingerprint(
    session: dict[str, Any], sounding_key: str = ""
) -> tuple[Any, ...]:
    """Arrangement timing fingerprint for a prepared key (or audible signature)."""
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if key and isinstance(bag, dict):
        entry = bag.get(key)
        if isinstance(entry, dict):
            fp = entry.get("arrange_fp")
            if isinstance(fp, (tuple, list)) and fp:
                return tuple(fp)
            fp2 = arrangement_timing_fingerprint(entry.get("signature"))
            if fp2:
                return fp2
    for sig_key in ("_kc_audible_signature", "_last_backing_signature"):
        fp = arrangement_timing_fingerprint(session.get(sig_key))
        if fp:
            return fp
    return ()


def ensure_prepared_cycle_chart(session: dict[str, Any], sounding_key: str) -> str:
    """Build the neighbor lead sheet if audio was stored without one.

    Publication of a WAV is not enough: the chart has to be ready before the
    audible handoff, or the open sheet lags the buffer.
    """
    key = str(sounding_key or "").strip()
    html = prepared_cycle_chart_html(session, key)
    if html or not key:
        return html
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    entry = bag.get(key) if isinstance(bag, dict) else None
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return ""
    store_prepared_cycle_audio(
        session,
        sounding_key=key,
        signature=entry.get("signature"),
        wav_path=str(entry.get("path") or ""),
        static_url=str(entry.get("static_url") or ""),
    )
    return prepared_cycle_chart_html(session, key)


def prepared_cycle_audio_matches_loops(
    session: dict[str, Any], sounding_key: str, loops: int
) -> bool:
    """True when the prepared bag entry for ``sounding_key`` matches ``loops``."""
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return False
    entry = bag.get(key)
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return False
    want = int(loops or 0)
    try:
        have = entry.get("loops")
        if have is not None and int(have) == want:
            return True
    except Exception:
        pass
    sig = entry.get("signature")
    try:
        if isinstance(sig, tuple) and len(sig) >= 7 and int(sig[6]) == want:
            return True
    except Exception:
        pass
    return False


def prepared_cycle_static_url(
    session: dict[str, Any],
    sounding_key: str,
    *,
    require_loops: int | None = None,
) -> str:
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return ""
    entry = bag.get(key)
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return ""
    if require_loops is not None and not prepared_cycle_audio_matches_loops(
        session, key, int(require_loops)
    ):
        return ""
    url = str(entry.get("static_url") or "").strip()
    if url and _kc_static_url_on_disk(url):
        return url
    path = str(entry.get("path") or "").strip()
    if path:
        url = publish_cycle_wav_static_url(path, signature=entry.get("signature"))
        if url:
            entry = dict(entry)
            entry["static_url"] = url
            bag[key] = entry
            session[BACKING_KEY_CYCLE_PREPARED_KEY] = bag
        return url
    return ""


def promote_prepared_cycle_audio(session: dict[str, Any], sounding_key: str) -> bool:
    """If prepared audio exists for ``sounding_key``, install it as the live WAV."""
    key = str(sounding_key or "").strip()
    bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
    if not key or not isinstance(bag, dict):
        return False
    entry = bag.get(key)
    if not isinstance(entry, dict) or not _prepared_entry_current(session, entry):
        return False
    path = str(entry.get("path") or "").strip()
    sig = entry.get("signature")
    if not path or sig is None:
        return False
    try:
        from pathlib import Path

        if not Path(path).is_file():
            return False
    except Exception:
        return False
    session["_last_backing_wav_path"] = path
    session["_last_backing_signature"] = sig
    # This take came from the prepared bag (a key handoff / Next / Previous),
    # not from a Play-time generate: play_wav_adoption_needed must never adopt
    # it as an explicit arrangement Play.
    session[KC_PROMOTED_WAV_PATH_KEY] = path
    session.pop("_last_backing_wav", None)
    session.pop("_last_backing_wav_b64", None)
    url = str(entry.get("static_url") or "").strip()
    if not url:
        url = publish_cycle_wav_static_url(path, signature=sig)
    if url:
        arranged = str(session.get("_kc_arrangement_url") or "").strip()
        force_arr = bool(session.get("_kc_force_arrangement_replace"))
        # Explicit Play (BPM/feel/scope) owns currentUrl until forcePlay publishes.
        # Neighbor promote must not steal current or drop the replace markers —
        # that left generate_saved at the new BPM while the buffer kept the old
        # WAV (or cleared src) because needsReplace never saw forceArr+cur.
        if force_arr and arranged and url != arranged:
            return True
        session["_kc_current_static_url"] = url
        # Key handoff is not another explicit Play. Drop the arrangement marker
        # and bump epoch so a late command cannot reload the previous file.
        if arranged and arranged != url and not force_arr:
            session.pop("_kc_arrangement_url", None)
            session.pop("_kc_arrangement_reload", None)
            session.pop("_kc_force_arrangement_replace", None)
            session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    return True


def mark_cycle_pass_ended_clock(session: dict[str, Any]) -> None:
    import time

    session[BACKING_KEY_CYCLE_PASS_GAP_KEY] = {"ended_at": time.time()}


def mark_cycle_next_pass_ready_clock(session: dict[str, Any]) -> float | None:
    """Return gap seconds from prior pass end → next audio ready, if measurable."""
    import time

    raw = session.get(BACKING_KEY_CYCLE_PASS_GAP_KEY)
    if not isinstance(raw, dict):
        return None
    ended = raw.get("ended_at")
    if not ended:
        return None
    gap = max(0.0, float(time.time()) - float(ended))
    session[BACKING_KEY_CYCLE_PASS_GAP_KEY] = {
        "ended_at": ended,
        "ready_at": time.time(),
        "gap_s": gap,
    }
    try:
        import json
        import os
        from pathlib import Path

        data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "_key_cycle_pass_gaps.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "t": time.time(),
                        "gap_s": gap,
                        "kind": "ready",
                        "sounding": temporary_playback_key(session),
                    }
                )
                + "\n"
            )
    except Exception:
        pass
    return gap


def mark_cycle_next_pass_playing_clock(
    session: dict[str, Any],
    *,
    gap_ms: float | None = None,
) -> float | None:
    """Record end→playing gap (browser-measured preferred)."""
    import time

    raw = session.get(BACKING_KEY_CYCLE_PASS_GAP_KEY)
    if not isinstance(raw, dict):
        raw = {}
    if gap_ms is not None:
        gap = max(0.0, float(gap_ms) / 1000.0)
        ended = raw.get("ended_at") or (time.time() - gap)
    else:
        ended = raw.get("ended_at")
        if not ended:
            return None
        gap = max(0.0, float(time.time()) - float(ended))
    session[BACKING_KEY_CYCLE_PASS_GAP_KEY] = {
        "ended_at": ended,
        "playing_at": time.time(),
        "gap_playing_s": gap,
        "gap_s": gap,
    }
    try:
        import json
        import os
        from pathlib import Path

        data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "_key_cycle_pass_gaps.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(
                json.dumps(
                    {
                        "t": time.time(),
                        "gap_s": gap,
                        "kind": "playing",
                        "sounding": temporary_playback_key(session),
                    }
                )
                + "\n"
            )
    except Exception:
        pass
    return gap


def remembered_key_cycle_settings(session: dict[str, Any], data: dict[str, Any] | None = None) -> tuple[str, str]:
    """Interval / Direction to show: the saved choice, else the live cycle session, else Semitone / Up."""
    step = normalize_cycle_step_name(session.get(BACKING_KEY_CYCLE_STEP_KEY))
    direc = str(session.get(BACKING_KEY_CYCLE_DIRECTION_KEY) or "").strip().lower()
    enabled = bool(data and data.get("enabled"))
    if not step:
        step = cycle_step_name_for_interval(data.get("interval")) if enabled else CYCLE_STEP_SEMITONE
    if direc not in {"up", "down"}:
        direc = ("down" if str(data.get("direction") or "up").lower() == "down" else "up") if enabled else "up"
    return step, direc


def cycle_step_semitones(session: dict[str, Any]) -> int:
    magnitude = cycle_interval_for_step_name(session.get(BACKING_KEY_CYCLE_STEP_KEY))
    direction = str(session.get(BACKING_KEY_CYCLE_DIRECTION_KEY) or "up").strip().lower()
    return magnitude if direction != "down" else -magnitude


# The owner a Key Cycling prefetch tick serves (see pinned_cycle_owner). A context variable, not
# session state: it is set and reset around one fragment tick in the script thread, and a session
# write in that ``finally`` could itself be cut off by a rerun and leave a pin behind.
from contextvars import ContextVar as _ContextVar
from contextlib import contextmanager as _contextmanager

_CYCLE_OWNER_PIN: "_ContextVar[str]" = _ContextVar("kc_cycle_owner_pin", default="")


@_contextmanager
def pinned_cycle_owner(owner: str):
    """Resolve the cycle owner as ``owner`` inside this block (Backing page only).

    The prefetch fragment's ticks re-resolved the owner from the Songs source state, which a
    fragment run can read differently from the full run that armed it: a Catalog cycle's ticks
    resolved "composition", found no running cycle, dropped their snapshot and stopped. The next
    key's take then reached the player only through the page's need_next at the end of each pass,
    ~5 s of silence per key (browser run 2026-11-20). The tick serves the owner its full run armed.
    """
    token = _CYCLE_OWNER_PIN.set(str(owner or "").strip())
    try:
        yield
    finally:
        _CYCLE_OWNER_PIN.reset(token)


def _karaoke_now_singing_entry(session: dict[str, Any]) -> dict[str, Any] | None:
    """The Now Singing entry while a Karaoke Set runs (Voice + active set), else None.

    Read from the stored queue without reconciling it (``karaoke_mode._performance_entry``):
    reconciliation can end the set, and this is asked from inside Key Cycling's own resolvers.
    """
    if not key_cycle_in_karaoke_set(session):
        return None
    try:
        import karaoke_mode as km

        entry = km._performance_entry(session)
    except Exception:
        return None
    if not isinstance(entry, dict) or not str(entry.get("pick_key") or "").strip():
        return None
    return entry


def karaoke_now_singing_cycle_key(session: dict[str, Any]) -> str:
    """The key a running Karaoke Set's Now Singing entry is performed in, or "".

    User rule 2026-11-21: during a set Now Singing is the performing song, and Key Cycling starts
    from its saved performance key (or tonight's retune of it), with that key's own mode. Now
    Editing -- the global song, e.g. a Composition in C -- is a separate identity and must not
    supply the cycle's base key: it did, and a set singing Blue Bossa in Am cycled C / F / Bb
    major over Blue Bossa's minor chart (browser run 2026-11-20 on 13de912d).
    """
    entry = _karaoke_now_singing_entry(session)
    if entry is None:
        return ""
    try:
        import karaoke_mode as km

        return str(km.effective_entry_practice_key(session, entry) or "").strip()
    except Exception:
        return ""


def _karaoke_now_singing_cycle_owner(session: dict[str, Any]) -> str:
    """The cycle owner of the Now Singing entry's own source, or "" outside a set."""
    entry = _karaoke_now_singing_entry(session)
    if entry is None:
        return ""
    pick = str(entry.get("pick_key") or "").strip()
    if pick.startswith("composition::"):
        return OWNER_COMPOSITION
    if pick.startswith("custom::"):
        return OWNER_CUSTOM
    return OWNER_CATALOG


def resolve_cycle_owner(session: dict[str, Any]) -> str:
    """Backing owner bag for the current page (isolated cycle sessions)."""
    page = str(session.get("studio_page") or "").strip().lower()
    _pin = _CYCLE_OWNER_PIN.get()
    if _pin and page == "backing":
        return _pin
    if page == "backing":
        # A running Karaoke Set: Backing performs the Now Singing entry, so its cycle belongs to
        # that entry's source -- never to the Now Editing song (a Composition being edited made a
        # Catalog entry's cycle the Composition's, and an editing change would move it).
        _sung_owner = _karaoke_now_singing_cycle_owner(session)
        if _sung_owner:
            return _sung_owner
    src = ""
    try:
        from creative_key_sync import live_backing_source

        src = str(live_backing_source(session) or "").strip()
    except ImportError:
        src = str(session.get("_backing_explicit_handoff_source") or "").strip()
    if page != "backing":
        # Off Backing: keep last UI owner sticky for inspect only; default catalog.
        return str(session.get(BACKING_KEY_CYCLE_UI_OWNER_KEY) or OWNER_CATALOG).strip() or OWNER_CATALOG

    if src == "mission":
        return OWNER_MISSION
    if src == "custom_progression":
        return OWNER_CUSTOM
    if src in {"composition_song", "composition"}:
        return OWNER_COMPOSITION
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
        preview = ""
        try:
            from source_session_state import get_sbi_preview_source

            preview = str(get_sbi_preview_source(session) or "").strip()
        except ImportError:
            preview = str(session.get("sbi_preview_source") or "").strip()
        if preview == "Custom progression":
            return OWNER_SBI_CUSTOM
        if preview == "Composition":
            return OWNER_SBI_COMPOSITION
        return OWNER_SBI_ACTIVE
    # Catalog / regular_song — refuse Shape leak into other owners via pick checks elsewhere.
    try:
        from songs.music_source import composition_song_is_active, picker_composition_mode

        if composition_song_is_active(session) or picker_composition_mode(session):
            return OWNER_COMPOSITION
    except ImportError:
        pass
    return OWNER_CATALOG


def _empty_session(
    *,
    owner: str,
    base_key: str,
    start_key: str,
    interval: int,
    direction: str,
    spelling_prefs: dict[str, str],
) -> dict[str, Any]:
    base = str(base_key or "C").strip() or "C"
    start = str(start_key or base).strip() or base
    return {
        "owner": owner,
        "status": STATUS_OFF,
        "enabled": False,
        "base_practice_key": base,
        "start_cycle_key": start,
        "current_playback_key": start,
        "offset_semitones": 0,
        "interval": normalize_cycle_interval(interval),
        "direction": "down" if str(direction).lower() == "down" else "up",
        "spelling_prefs": dict(spelling_prefs or default_spelling_prefs()),
        "pass_index": 0,
        "passes_completed": 0,
        "pending_pass_advance": False,
        "last_pass_signature": "",
        "cycle_id": "",
        "pass_id": 0,
    }


def _sessions_bag(session: dict[str, Any]) -> dict[str, Any]:
    bag = session.get(BACKING_KEY_CYCLE_SESSIONS_KEY)
    if not isinstance(bag, dict):
        bag = {}
        session[BACKING_KEY_CYCLE_SESSIONS_KEY] = bag
    return bag


def get_owner_cycle_session(session: dict[str, Any], owner: str = "") -> dict[str, Any] | None:
    owner = str(owner or resolve_cycle_owner(session) or "").strip()
    if not owner:
        return None
    bag = _sessions_bag(session)
    raw = bag.get(owner)
    return dict(raw) if isinstance(raw, dict) else None


def _put_owner_cycle_session(session: dict[str, Any], owner: str, data: dict[str, Any]) -> None:
    bag = _sessions_bag(session)
    prev = bag.get(owner) if isinstance(bag.get(owner), dict) else {}
    data = dict(data)
    # A cycle belongs to the song it was started for (see ensure_key_cycle_follows_active_song).
    if owner in _SONG_CYCLE_OWNERS and not str(data.get(CYCLE_SONG_ID) or "").strip():
        _sid = _active_song_cycle_identity(session)
        if _sid:
            data[CYCLE_SONG_ID] = _sid
    # Every position change gets the next sequence number, so the disk merge can
    # tell an intentional move (Previous, Stop's rewind) from a stale behind-write.
    # Ending or starting a playback session counts too: a stale write must not
    # bring back a session Stop ended. So does the musician's own Pause (the only
    # hold a refresh resumes).
    try:
        _seq = int((prev or {}).get("position_seq") or 0)
    except (TypeError, ValueError):
        _seq = 0
    _session_over_changed = bool((prev or {}).get(CYCLE_SESSION_OVER)) != bool(
        data.get(CYCLE_SESSION_OVER)
    ) or bool((prev or {}).get(CYCLE_USER_PAUSED)) != bool(data.get(CYCLE_USER_PAUSED))
    if (
        str((prev or {}).get("current_playback_key") or "")
        != str(data.get("current_playback_key") or "")
        or (prev or {}).get("offset_semitones") != data.get("offset_semitones")
        or _session_over_changed
    ):
        _seq += 1
    data["position_seq"] = max(_seq, int(data.get("position_seq") or 0))
    bag[owner] = dict(data)
    session[BACKING_KEY_CYCLE_SESSIONS_KEY] = bag
    session[BACKING_KEY_CYCLE_UI_OWNER_KEY] = owner
    # Durable position so a normal browser refresh (new Streamlit session) restores
    # the confirmed sounding key/offset — not only an in-memory session.
    try:
        _prev_key = str((prev or {}).get("current_playback_key") or "")
        _new_key = str(data.get("current_playback_key") or "")
        _prev_off = int((prev or {}).get("offset_semitones") or 0)
        _new_off = int(data.get("offset_semitones") or 0)
        _prev_en = bool((prev or {}).get("enabled"))
        _new_en = bool(data.get("enabled"))
        if (
            _prev_key != _new_key
            or _prev_off != _new_off
            or _prev_en != _new_en
            or str((prev or {}).get("status") or "") != str(data.get("status") or "")
            or _session_over_changed
        ):
            persist_key_cycle_position(session)
    except Exception:
        pass


_CYCLE_DISK_SESSION_KEYS: tuple[str, ...] = (
    BACKING_KEY_CYCLE_SESSIONS_KEY,
    # The song activation these settings belong to, written with them (a refresh is not a change).
    "_kc_settings_activation_epoch",
    "_kc_pre_karaoke_set",
    "_active_song_activation_identity",
    "_active_song_activation_epoch",
    "backing_key_cycle_enabled",
    BACKING_KEY_CYCLE_STEP_KEY,
    BACKING_KEY_CYCLE_DIRECTION_KEY,
    BACKING_KEY_SPELLING_PREFS_KEY,
    "backing_key_cycle_enabled_ui",
    "backing_key_cycle_step_ui",
    "backing_key_cycle_direction_ui",
    BACKING_KEY_CYCLE_UI_OWNER_KEY,
)


def persist_key_cycle_position(session: dict[str, Any]) -> bool:
    """Merge cycle On/position/settings into local workspace JSON (Practice Key untouched).

    Used so a hard browser refresh / new Streamlit session restores the confirmed
    temporary sounding key and offset. Does not rewrite practice_key_by_source.
    """
    try:
        import copy
        import json
        import time
        from pathlib import Path

        # Resolve path dynamically so MUSIC_APP_DATA_DIR set at process start wins
        # even if suite_workspace.DATA_DIR was imported early in tests.
        try:
            from suite_workspace import _resolve_data_dir, resolve_workspace_id
            from suite_workspace_access import authorize_workspace_id

            path = (
                _resolve_data_dir()
                / "workspaces"
                / authorize_workspace_id(resolve_workspace_id())
                / "music_user_state.json"
            )
        except PermissionError:
            return False
        except Exception:
            from suite_user_persistence import state_file_path

            path = state_file_path("music")
    except Exception:
        return False
    try:
        raw: dict[str, Any] = {}
        if path.is_file():
            try:
                loaded = json.loads(path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict):
                    raw = loaded
            except (OSError, json.JSONDecodeError):
                raw = {}
        state = raw.get("state") if isinstance(raw.get("state"), dict) else raw
        if not isinstance(state, dict):
            state = {}
        sess = state.get("session") if isinstance(state.get("session"), dict) else {}
        if not isinstance(sess, dict):
            sess = {}
        for key in _CYCLE_DISK_SESSION_KEYS:
            if key in session:
                if key == BACKING_KEY_CYCLE_SESSIONS_KEY:
                    # Reject stale behind-writes for the same cycle_id (e.g. a
                    # deferred full save that still holds the pre-handoff key).
                    incoming = session[key]
                    disk_bag = sess.get(key) if isinstance(sess.get(key), dict) else {}
                    merged_bag = copy.deepcopy(disk_bag) if isinstance(disk_bag, dict) else {}
                    if isinstance(incoming, dict):
                        for owner, neu in incoming.items():
                            if not isinstance(neu, dict):
                                continue
                            old = merged_bag.get(owner) if isinstance(merged_bag.get(owner), dict) else {}
                            if (
                                old
                                and str(old.get("cycle_id") or "")
                                and str(old.get("cycle_id") or "") == str(neu.get("cycle_id") or "")
                                and bool(old.get("enabled"))
                                and bool(neu.get("enabled"))
                            ):
                                try:
                                    old_pass = int(old.get("pass_id") or 0)
                                    new_pass = int(neu.get("pass_id") or 0)
                                    old_off = abs(int(old.get("offset_semitones") or 0))
                                    new_off = abs(int(neu.get("offset_semitones") or 0))
                                    old_seq = int(old.get("position_seq") or 0)
                                    new_seq = int(neu.get("position_seq") or 0)
                                except (TypeError, ValueError):
                                    old_pass = new_pass = old_off = new_off = 0
                                    old_seq = new_seq = 0
                                if old_seq and new_seq and old_seq != new_seq:
                                    # Both carry a position sequence: the later
                                    # move wins, including Previous and Stop.
                                    if old_seq > new_seq:
                                        continue
                                elif old_pass > new_pass or (
                                    old_pass == new_pass and old_off > new_off
                                ):
                                    # Keep the more advanced disk position.
                                    continue
                            merged_bag[owner] = copy.deepcopy(neu)
                    sess[key] = merged_bag
                else:
                    sess[key] = copy.deepcopy(session[key])
        # Never stamp Practice Key from the temporary cycle key.
        state["session"] = sess
        # Preserve non-session envelope fields (active_song_state, etc.).
        if isinstance(raw.get("state"), dict):
            for k, v in raw["state"].items():
                if k == "session":
                    continue
                if k not in state:
                    state[k] = v
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "version": int(raw.get("version") or 1),
            "app": str(raw.get("app") or "music"),
            "saved_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "state": state,
        }
        path.write_text(json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        session["_kc_position_persisted_at"] = time.time()
        session["_kc_position_persisted_key"] = str(
            (get_owner_cycle_session(session) or {}).get("current_playback_key") or ""
        )
        return True
    except Exception:
        return False


def current_backing_owner_practice_key(session: dict[str, Any]) -> str:
    """Canonical saved Practice Key for the current Backing owner (never the cycle key).

    During a running Karaoke Set it is the Now Singing entry's performance key (see
    ``karaoke_now_singing_cycle_key``): Key Cycling's base, start and drift check follow the song
    being performed, not the Now Editing song. Nothing is written.
    """
    sung = karaoke_now_singing_cycle_key(session)
    if sung:
        return sung
    try:
        from backing_practice_key_control import canonical_concert_key_for_owner

        owned = str(canonical_concert_key_for_owner(session) or "").strip()
        if owned:
            return owned
    except ImportError:
        pass
    owner = resolve_cycle_owner(session)
    try:
        from creative_key_sync import live_backing_source

        src = live_backing_source(session)
    except ImportError:
        src = ""
    page = str(session.get("studio_page") or "").strip().lower()
    if owner == OWNER_STYLE_JAM or (page == "backing" and src == "entry_jam" and "Style Jam" in str(session.get("improv_entry_mode") or "")):
        tok = str(session.get("improv_style_key") or "").strip()
        if tok:
            return tok
    if owner == OWNER_JAM_GENERATOR:
        try:
            from generated_jam_key_context import GENERATED_JAM_KEY_CONTEXT_KEY

            raw = session.get(GENERATED_JAM_KEY_CONTEXT_KEY)
            if isinstance(raw, dict):
                tok = str(raw.get("practice_key_token") or "").strip()
                if tok:
                    return tok
        except ImportError:
            pass
        return str(session.get("improv_jam_key") or session.get("display_key") or "C").strip() or "C"
    if owner == OWNER_MISSION:
        try:
            from creative_key_sync import canonical_mission_practice_key

            tok = str(canonical_mission_practice_key(session) or "").strip()
            if tok:
                return tok
        except ImportError:
            pass
    if owner in {OWNER_CUSTOM, OWNER_SBI_CUSTOM}:
        try:
            from source_session_state import resolve_sbi_custom_practice_key

            tok = str(resolve_sbi_custom_practice_key(session) or "").strip()
            if tok:
                return tok
        except ImportError:
            pass
        return str(session.get("display_key") or "C").strip() or "C"
    if owner in {OWNER_COMPOSITION, OWNER_SBI_COMPOSITION}:
        try:
            from composition_session_state import get_active_document
            from composition_songs_bridge import composition_home_key

            doc = get_active_document(session)
            if isinstance(doc, dict):
                tok = str(composition_home_key(doc) or "").strip()
                if tok:
                    return tok
        except ImportError:
            pass
    try:
        from songs.practice_key_state import get_practice_concert_key, resolve_practice_source_pick

        pick = str(resolve_practice_source_pick(session) or "").strip()
        if pick and not pick.startswith("creative::"):
            saved = str(get_practice_concert_key(session, pick) or "").strip()
            if saved:
                return saved
    except ImportError:
        pass
    return str(session.get("display_key") or session.get("concert_key") or "C").strip() or "C"


def is_cycle_active(session: dict[str, Any], owner: str = "") -> bool:
    data = get_owner_cycle_session(session, owner)
    if not data:
        return False
    return bool(data.get("enabled")) and str(data.get("status") or "") in {
        STATUS_RUNNING,
        STATUS_HELD,
    }


def temporary_playback_key(session: dict[str, Any], owner: str = "") -> str:
    """Current temporary sounding key, or empty when cycle is off."""
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return ""
    if str(data.get("status") or "") not in {STATUS_RUNNING, STATUS_HELD}:
        return ""
    return str(data.get("current_playback_key") or "").strip()


def key_cycle_live_sidebar(session: dict[str, Any]) -> dict[str, Any] | None:
    """The key Key Cycling is playing now, for the sidebar's CURRENT readouts (user rule 2026-11-19).

    While a cycle is On on Backing, the sidebar's Sounding Key and Capo Fret describe the live cycle
    key (the console's labels), not the saved song: one current key everywhere. None otherwise -- the
    sidebar then shows the saved-song context. Display only: the saved Practice Key and the fixed
    guitar Shape Key are never written here. The page script keeps the marked readouts in step on
    a key change made in the browser (see the console update).
    """
    try:
        if str(session.get("studio_page") or "").strip().lower() != "backing":
            return None
        if not is_cycle_active(session):
            return None
        key = temporary_playback_key(session)
        if not key:
            return None
        from key_cycle_console import _concert_display, _pretty, key_label

        return {"key": key, "label": _pretty(key_label(_concert_display(session, key)))}
    except Exception:
        return None


def effective_backing_playback_key(session: dict[str, Any], base_key: str = "") -> str:
    """Key used for Backing audio + temporary charts. Never writes Practice Key."""
    base = str(base_key or current_backing_owner_practice_key(session) or "C").strip() or "C"
    temp = temporary_playback_key(session)
    return temp or base


def start_key_cycle(
    session: dict[str, Any],
    *,
    start_key: str = "",
    interval: int | None = None,
    direction: str = "",
    spelling_prefs: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Begin a temporary cycle for the current Backing owner."""
    from monetization_entitlements import Feature, can_use

    if not can_use(Feature.KEY_CYCLING, session_state=session):
        return {}

    owner = resolve_cycle_owner(session)
    base = current_backing_owner_practice_key(session)
    prefs = spelling_prefs or spelling_prefs_from_session(session)
    step = cycle_step_semitones(session) if interval is None else (
        normalize_cycle_interval(interval) * (-1 if str(direction).lower() == "down" else 1)
    )
    mag = abs(int(step)) or 1
    direc = "down" if int(step) < 0 else "up"
    if direction:
        direc = "down" if str(direction).lower() == "down" else "up"
    if interval is not None:
        mag = normalize_cycle_interval(interval)
    # New cycles always begin at Saved Practice Key unless a caller passes start_key
    # (tests). There is no musician-facing start-key control.
    start = str(start_key or base).strip() or base
    # Preserve mode from base when start is tonic-only.
    _bt, base_mode = split_key_center(base)
    st_tonic, st_mode = split_key_center(start)
    if not st_mode and base_mode:
        start = key_center_token(st_tonic, base_mode)
    data = _empty_session(
        owner=owner,
        base_key=base,
        start_key=start,
        interval=mag,
        direction=direc,
        spelling_prefs=prefs,
    )
    data["status"] = STATUS_RUNNING
    data["enabled"] = True
    data["current_playback_key"] = start
    data["offset_semitones"] = 0
    _note_cycle_session_over_if_stopped(session, data)
    try:
        from backing_key_cycle_handoff import new_cycle_id

        data["cycle_id"] = new_cycle_id()
    except Exception:
        import time as _time

        data["cycle_id"] = str(int(_time.time()))[-12:]
    data["pass_id"] = 0
    session["_kc_cycle_id"] = data["cycle_id"]
    try:
        from backing_key_cycle_handoff import ACKED_IDS_KEY, LAST_PASS_ID_KEY

        session.pop(ACKED_IDS_KEY, None)
        session[LAST_PASS_ID_KEY] = 0
    except Exception:
        pass
    # Drop queued handoff acks from a prior cycle (soft Off → On).
    session.pop("_kc_handoff_pending_acks", None)
    _put_owner_cycle_session(session, owner, data)
    session["backing_key_cycle_enabled"] = True
    # Turning On mounts Interval/Direction/Key Spelling (+ playbar). That layout
    # change often remounts the Off/On radio at Off with on_change marked as a
    # user toggle. Without suppress, the next run would stop_key_cycle and the
    # control would snap back Off. Same sticky used by display reproject.
    session.pop("_key_cycle_force_ui_off", None)
    session["_kc_suppress_spurious_cycle_off"] = True
    session["_kc_suppress_spurious_cycle_off_runs"] = max(
        int(session.get("_kc_suppress_spurious_cycle_off_runs") or 0),
        12,
    )
    _arm_spurious_off_window(session)
    session.pop("_kc_adopted_play_url", None)
    # Epoch when the guard was armed: only a "play_started" ack from the CURRENT cycle
    # and not older than this epoch may disarm it.
    session["_kc_suppress_arm_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0)
    session["_kc_reseed_cycle_ui_on"] = True
    clear_key_cycle_prepared_audio(session)
    # Invalidate backing so next generate uses temporary key.
    session.pop("_last_backing_wav", None)
    session.pop("_last_backing_signature", None)
    return data


def pause_key_cycle(session: dict[str, Any], *, user: bool = False) -> dict[str, Any] | None:
    """Hold the cycle. ``user``: the musician's own Pause -- the only hold a refresh resumes."""
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return data
    data = dict(data)
    data["status"] = STATUS_HELD
    if user:
        data[CYCLE_USER_PAUSED] = True
    _put_owner_cycle_session(session, owner, data)
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    try:
        from backing_key_cycle_handoff import note_transport_only_epoch

        note_transport_only_epoch(session)
    except Exception:
        pass
    session.pop("_kc_resume_play", None)
    session.pop("_kc_restart_play", None)
    # A queued "prepare and play the next take" (Next / Previous to a cold key)
    # must not start it behind the Pause. Resume re-queues it when no take is
    # mounted (resume_key_cycle), so the position is kept and nothing is lost.
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session["_kc_pause_audio"] = True
    # Pause must not leave BACKING_AUTOPLAY armed — remounts would forcePlay.
    session["_backing_autoplay"] = False
    session["_backing_transport_user_stopped"] = True
    # Drop explicit-Play sticky so a later natural handoff is not deferred.
    session.pop("_kc_arrangement_url", None)
    session.pop("_kc_arrangement_reload", None)
    session.pop("_kc_force_arrangement_replace", None)
    session.pop("_kc_force_play_published_url", None)
    return data


def resume_key_cycle(session: dict[str, Any]) -> dict[str, Any] | None:
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return data
    # Resume is a transport command (every caller is one: the cycle bar, the
    # card, Play's restart). Recorded first: pending settings rebuild through
    # note_key_cycle_arrangement_settings_changed, which reads it.
    from backing_transport_intent import continue_playback

    continue_playback(session, reason="key_cycle_resume")
    data = dict(data)
    data["status"] = STATUS_RUNNING
    data.pop(CYCLE_SESSION_OVER, None)
    data.pop(CYCLE_USER_PAUSED, None)
    _put_owner_cycle_session(session, owner, data)
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    try:
        from backing_key_cycle_handoff import note_transport_only_epoch

        note_transport_only_epoch(session)
    except Exception:
        pass
    session.pop("_backing_transport_user_stopped", None)
    session.pop("_kc_hard_stop", None)
    session.pop("_kc_pause_audio", None)
    session["_kc_resume_play"] = True
    # Keep remounts arming autoplay until the next Pause — a oneshot resume
    # flag was often consumed before the bridge applied it after refresh.
    session["_backing_autoplay"] = True
    # After browser refresh we intentionally restart the current key's pass.
    refresh_start = bool(session.pop("_kc_refresh_resume_from_start", False))
    if refresh_start:
        session["_kc_restart_play"] = True
    cur = str(data.get("current_playback_key") or "").strip()
    if key_cycle_settings_pending(session):
        # Practice Key / interval / direction changed while paused or stopped: the
        # audible WAV still belongs to the OLD cycle position. Resume must start the
        # new anchor (regenerate + play), never un-pause the old audio under the new key.
        import time as _t_res

        session["_kc_pk_regen_pending"] = _t_res.time()
        session["_kc_user_arrangement_edit"] = True
        try:
            note_key_cycle_arrangement_settings_changed(session)
        except Exception:
            session.pop("_kc_pk_regen_pending", None)
        return data
    if cur:
        try:
            promote_prepared_cycle_audio(session, cur)
        except Exception:
            pass
    has_audio = bool(
        str(session.get("_kc_current_static_url") or "").strip()
        or str(session.get("_last_backing_wav_path") or "").strip()
    )
    if not has_audio:
        # Fresh Streamlit session: prepared bag + sticky URLs are gone. Reuse the
        # continue-play pipeline (module WAV cache hit or regenerate) so Resume
        # mounts an audible buffer for the restored cycle key — not label-only.
        session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
    return data


def arm_key_cycle_for_explicit_play(
    session: dict[str, Any], *, keep_position: bool = False
) -> dict[str, Any] | None:
    """Play Backing Track with cycling On: fresh cycle at the FIRST key.

    ``keep_position``: a take that was being built for the key now sounding is ready. The
    running cycle goes on at that key; nothing is rewound.

    Always restarts from the first chord of the first sequence key using all
    current settings (including pending PK / direction / interval / spelling).
    Distinct from Resume (continue mid-pass at the retained key/position).
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if data and data.get("enabled"):
        data = dict(data)
        start = str(
            data.get("start_cycle_key")
            or data.get("base_practice_key")
            or current_backing_owner_practice_key(session)
            or ""
        ).strip()
        seq = cycle_key_sequence(session, owner)
        if seq:
            start = str(seq[0] or start).strip() or start
        stays = bool(
            keep_position
            and str(data.get("status") or "") == STATUS_RUNNING
            and str(data.get("current_playback_key") or "").strip()
        )
        if start:
            if not stays:
                data["current_playback_key"] = start
                data["offset_semitones"] = 0
            if not str(data.get("start_cycle_key") or "").strip():
                data["start_cycle_key"] = start
        data["status"] = STATUS_RUNNING
        data["pass_id"] = int(data.get("pass_id") or 0) + 1
        data.pop(CYCLE_SESSION_OVER, None)
        data.pop(CYCLE_USER_PAUSED, None)
        _put_owner_cycle_session(session, owner, data)
        try:
            promote_prepared_cycle_audio(
                session, str(data.get("current_playback_key") or "")
            )
        except Exception:
            pass
        session.pop("_kc_at_final_key", None)
        session.pop("_kc_cycle_finished_final", None)
    else:
        data = None
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    # Explicit Play owns the next take (even the first key's prepared one).
    session.pop(KC_PROMOTED_WAV_PATH_KEY, None)
    session.pop("_backing_transport_user_stopped", None)
    session.pop("_kc_hard_stop", None)
    session.pop("_kc_pause_audio", None)
    session.pop("_kc_resume_play", None)
    session.pop("_kc_refresh_resume_from_start", None)
    session["_kc_restart_play"] = True
    session["_backing_autoplay"] = True
    # Explicit Play must not flip to Running/Pause with an empty dual-buffer.
    # Restored Held cycles often lack static/kc after a clean; force CONTINUE so
    # Play regenerates (or spills+publishes) before the bridge enables.
    # Only an active cycle has a dual-buffer to fill. With cycling Off this ran
    # anyway on every Play: it left Key Cycling replace markers behind and set
    # "needs regenerate" after the page had cleared it for the take it was
    # generating, so "Playback settings changed" showed over a fresh take.
    if data is not None and not ensure_cycle_current_static_url(session):
        session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
        try:
            from songs.key_state import BACKING_NEEDS_REGEN

            session[BACKING_NEEDS_REGEN] = True
        except Exception:
            session["backing_needs_regen"] = True
        session.pop("_kc_current_static_url", None)
        session.pop("_kc_arrangement_url", None)
        session["_kc_arrangement_reload"] = True
        session["_kc_force_arrangement_replace"] = True
    return get_owner_cycle_session(session, owner) if data is not None else data


def hard_stop_key_cycle_audio(session: dict[str, Any]) -> dict[str, Any] | None:
    """Silence dual-buffer + cancel handoffs; keep position and sounding key.

    Stopped playback shows Resume and continues from the same place — it does
    not seek to t=0. Turn off cycling remains the separate disable action.
    """
    data = pause_key_cycle(session)
    # A Stop is not transport-only: acks built before it stay stale.
    try:
        from backing_key_cycle_handoff import forget_transport_only_epoch

        forget_transport_only_epoch(session)
    except Exception:
        pass
    session["_kc_hard_stop"] = True
    session["_kc_pause_audio"] = True
    session.pop("_kc_resume_play", None)
    session.pop("_kc_restart_play", None)
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session.pop("_kc_seamless_handoff", None)
    session.pop("_kc_skip_audio_remount", None)
    return data


def restart_key_cycle_audio(session: dict[str, Any]) -> dict[str, Any] | None:
    """Resume after Stop/Pause from the preserved position (same sounding key)."""
    data = resume_key_cycle(session)
    # Do not seek to t=0 — Stop preserves position; Resume continues there.
    session.pop("_kc_restart_play", None)
    session.pop("_kc_hard_stop", None)
    session.pop("_kc_pause_audio", None)
    return data


def rewind_key_cycle_to_first_key(session: dict[str, Any]) -> dict[str, Any] | None:
    """Stop Backing Track: the cycle session is over; hold at the first key.

    The chips, chart and the next Play all agree on the first cycle key. Cycling
    stays On; nothing is armed, so only Play starts a new cycle.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return data
    seq = cycle_key_sequence(session, owner)
    data = dict(data)
    before = str(data.get("current_playback_key") or "").strip()
    first = str((seq[0] if seq else "") or data.get("start_cycle_key") or "").strip()
    if first:
        data["current_playback_key"] = first
        data["offset_semitones"] = 0
    data["status"] = STATUS_HELD
    data["pending_pass_advance"] = False
    data[CYCLE_SESSION_OVER] = True
    data.pop(CYCLE_USER_PAUSED, None)
    _put_owner_cycle_session(session, owner, data)
    if first and not _keys_equivalent(before, first) and not promote_prepared_cycle_audio(session, first):
        # The stopped key's take must not stand in for the first key: Play saw
        # "audio ready", the single-owner rule refused to publish that take
        # under the first key, and Play stayed silent. Play renders it instead.
        session.pop("_kc_current_static_url", None)
        session.pop("_kc_arrangement_url", None)
        try:
            from songs.key_state import invalidate_backing_cache

            invalidate_backing_cache(session)
        except Exception:
            session.pop("_last_backing_wav", None)
            session.pop("_last_backing_signature", None)
            session.pop("_last_backing_wav_path", None)
    session.pop("_kc_last_playing_confirm", None)
    session.pop("_kc_at_final_key", None)
    session.pop("_kc_cycle_finished_final", None)
    for key in (
        BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY,
        "_kc_resume_play",
        "_kc_restart_play",
        "_kc_arr_hold_after",
        "_kc_arr_was_playing",
        "_kc_arr_key_lock",
        "_kc_force_play_published_url",
        "_kc_seamless_handoff",
    ):
        session.pop(key, None)
    # Rebuilds queued for the stopped session are discarded when they finish.
    session["_kc_arr_apply_gen"] = int(session.get("_kc_arr_apply_gen") or 0) + 1
    session["_kc_player_cmd_epoch"] = int(session.get("_kc_player_cmd_epoch") or 0) + 1
    return data


def advance_key_cycle_now(session: dict[str, Any]) -> dict[str, Any] | None:
    """Manual Next key — move forward one interval (does not mutate Practice Key)."""
    return _step_owner_cycle(session, steps=1, force=True)


def previous_key_cycle_now(session: dict[str, Any]) -> dict[str, Any] | None:
    """Manual Previous key — move backward one interval (wraps via offset math)."""
    return _step_owner_cycle(session, steps=-1, force=True)


def jump_key_cycle_to_key(
    session: dict[str, Any],
    key: str,
    *,
    audible: bool = True,
    playing_url: str = "",
) -> tuple[bool, dict[str, Any] | None]:
    """Manual Previous / Next landed on ``key``: it is the cycle position now.

    The browser coalesces quick presses and reports only where the musician
    ended up -- one or several steps away, wrapping at either end -- so this
    adopts that key outright. The old ±1 acceptance rejected a coalesced jump
    (and a Next wrapping off the final key hit the natural final-key stop),
    leaving Python on the old key while the browser played the new one.

    ``audible``: the browser already plays the key's prepared take
    (``playing_url``). Otherwise (cold) this run prepares it and the player
    starts it from the first chord. Returns ``(moved, data)``.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return False, data
    seq = cycle_key_sequence(session, owner)
    idx = next((i for i, k in enumerate(seq) if _keys_equivalent(k, key)), -1)
    before = str(data.get("current_playback_key") or "").strip()
    if idx < 0:
        _log_cycle_key_write(
            session,
            trigger="manual_jump_reject_not_in_sequence",
            old_key=before,
            new_key=str(key or ""),
            cycle_id=str(data.get("cycle_id") or ""),
            pass_id=data.get("pass_id"),
            extra={"sequence": list(seq)},
        )
        return False, data
    mag = normalize_cycle_interval(data.get("interval"))
    unit = -mag if str(data.get("direction") or "up") == "down" else mag
    target = seq[idx]
    data = dict(data)
    data["current_playback_key"] = target
    data["offset_semitones"] = int(idx) * int(unit)
    data["status"] = STATUS_RUNNING
    data["pending_pass_advance"] = False
    data["pass_id"] = int(data.get("pass_id") or 0) + 1
    data.pop(CYCLE_SESSION_OVER, None)
    data.pop(CYCLE_USER_PAUSED, None)
    _put_owner_cycle_session(session, owner, data)
    for flag in (
        "_kc_at_final_key",
        "_kc_cycle_finished_final",
        "_kc_arr_key_lock",
        "_kc_hard_stop",
        "_kc_pause_audio",
        "_backing_transport_user_stopped",
    ):
        session.pop(flag, None)
    session["_backing_autoplay"] = True
    # Navigation is not an arrangement Play: a sticky explicit-Play marker made
    # promote keep the previous key's URL as current and the bridge drop acks.
    for flag in (
        "_kc_arrangement_url",
        "_kc_arrangement_reload",
        "_kc_force_arrangement_replace",
        "_kc_force_play_published_url",
    ):
        session.pop(flag, None)
    moved = not _keys_equivalent(before, target)
    if key_cycle_settings_pending(session):
        # Settings changed while paused, then Previous / Next: the target plays
        # with the new settings, from its first chord.
        session["_kc_user_arrangement_edit"] = True
        note_key_cycle_arrangement_settings_changed(session)
    else:
        hit = promote_prepared_cycle_audio(session, target)
        url = str(playing_url or "").strip()
        # The browser reports its element's real source (absolute, maybe under a
        # base path): keep the published app/static/kc/... part.
        cut = url.find(KC_STATIC_URL_PREFIX)
        url = url[cut:] if cut >= 0 else url
        bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
        if url and isinstance(bag, dict) and any(
            isinstance(e, dict)
            and str(e.get("static_url") or "").strip() == url
            and not _keys_equivalent(k, target)
            for k, e in bag.items()
        ):
            # That take is another key's: adopting it under this key made the
            # one-owner rule refuse every later command (none for minutes).
            url = ""
        if audible and not hit:
            if url and _kc_static_url_on_disk(url):
                # The bag already pruned this key; the browser's take is still live.
                session["_kc_current_static_url"] = url
            else:
                # Python knows no take for this key on disk, so the browser
                # cannot be playing one: prepare and start it (cold).
                audible = False
        if audible:
            # The browser already switched buffers; republishing must not
            # remount or restart what is sounding.
            session["_kc_seamless_handoff"] = True
            session["_kc_skip_audio_remount"] = True
            session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            session.pop("_kc_restart_play", None)
            session["_kc_last_playing_confirm"] = {
                "key": target,
                "passId": data.get("pass_id"),
                "cycleId": str(data.get("cycle_id") or session.get("_kc_cycle_id") or ""),
                "t": __import__("time").time(),
            }
        else:
            session["_kc_restart_play"] = True
            session.pop("_kc_restart_play_pubs", None)
            if hit:
                session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            else:
                # The previous key's take must never be published under the new
                # key while the new one renders: nothing is sent until it exists.
                session.pop("_kc_current_static_url", None)
                try:
                    from songs.key_state import invalidate_backing_cache

                    invalidate_backing_cache(session)
                except Exception:
                    session.pop("_last_backing_wav", None)
                    session.pop("_last_backing_signature", None)
                    session.pop("_last_backing_wav_path", None)
                session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
    _pf_neighbors = cycle_prefetch_neighbor_keys(session)
    session[BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY] = (
        peek_cycle_key_at_delta(session, steps=1) or (_pf_neighbors[0] if _pf_neighbors else "")
    )
    session["_kc_prefetch_neighbors"] = list(_pf_neighbors)
    session["_kc_prefetch_armed"] = False
    _log_cycle_key_write(
        session,
        trigger="manual_jump",
        old_key=before,
        new_key=target,
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=data.get("pass_id"),
        extra={
            "index": idx,
            "audible": bool(audible),
            "playing_url": str(playing_url or "")[-24:],
            "current_url": str(session.get("_kc_current_static_url") or "")[-24:],
        },
    )
    return moved, data


def stop_key_cycle(session: dict[str, Any], *, preserve_pause: bool = False) -> dict[str, Any] | None:
    """End cycling; restore saved key, retaining a paused transport for a radio edit."""
    from backing_transport_intent import PAUSED, transport_intent

    keep_paused = preserve_pause and transport_intent(session) == PAUSED
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    base = current_backing_owner_practice_key(session)
    sounding_before = ""
    if data:
        sounding_before = str(
            data.get("current_playback_key")
            or temporary_playback_key(session)
            or ""
        ).strip()
    if not data:
        data = _empty_session(
            owner=owner,
            base_key=base,
            start_key=base,
            interval=1,
            direction="up",
            spelling_prefs=spelling_prefs_from_session(session),
        )
    else:
        data = dict(data)
        data["base_practice_key"] = str(data.get("base_practice_key") or base).strip() or base
    data["status"] = STATUS_STOPPED
    data["enabled"] = False
    data["current_playback_key"] = data["base_practice_key"]
    data["offset_semitones"] = 0
    data["pending_pass_advance"] = False
    _put_owner_cycle_session(session, owner, data)
    clear_key_cycle_prepared_audio(session, stop_player=True)
    session["backing_key_cycle_enabled"] = False
    # Defer Off sync until before the Off/On radio remounts (widget-safe).
    session["_key_cycle_force_ui_off"] = True
    # Kill the cycle players and pending play request. A radio edit must retain
    # an existing Pause; explicit cycle Stop still ends the transport session.
    from backing_transport_intent import stop_playback

    if keep_paused:
        from backing_transport_intent import note_playback_settings_changed

        note_playback_settings_changed(session, reason="key_cycle_off")
    else:
        stop_playback(session, reason="key_cycle_off")
    session["_backing_autoplay"] = False
    session.pop("_backing_play_request", None)
    session["_backing_transport_user_stopped"] = not keep_paused
    session.pop("_kc_prefetch_neighbors", None)
    session.pop("_kc_prefetch_push_sig", None)
    session.pop("_kc_prefetch_armed", None)
    session["_kc_hard_stop"] = True
    session["_kc_pause_audio"] = True
    # Only drop the WAV when the audible key actually differed from saved PK.
    # Spurious Off (radio remount after Play) while still on the first cycle key
    # must not wipe a just-generated arrangement — that hung proofs in
    # has_wav=false limbo while waiting for audio.
    try:
        base_key = str(data.get("base_practice_key") or base or "").strip()
        if sounding_before and base_key and not _keys_equivalent(
            sounding_before, base_key
        ):
            from songs.key_state import BACKING_NEEDS_REGEN, invalidate_backing_cache

            invalidate_backing_cache(session)
            session[BACKING_NEEDS_REGEN] = True
    except Exception:
        pass
    return data


def end_key_cycle_on_page_leave(session: dict[str, Any]) -> None:
    """True leave from Backing: stop the cycle and turn Key cycling Off (not refresh).

    Interval, Direction and Key Spelling are kept: turning cycling On again, here or after coming back, reuses them.
    Semitone / Up and the default spellings apply only when nothing was ever chosen.

    During a Karaoke Set (user rule 2026-11-19) a page leave only stops the audio, as the transport
    Stop does: Key Cycling stays On (or Off) with its Interval / Direction / Key Spelling, and the
    cycle holds at its first key. Leaving the page never silently changes the set's Key Cycling.
    """
    if key_cycle_in_karaoke_set(session):
        try:
            if is_cycle_active(session):
                hard_stop_key_cycle_audio(session)
                rewind_key_cycle_to_first_key(session)
        except Exception:
            pass
        clear_key_cycle_prepared_audio(session, stop_player=True)
        return
    try:
        if is_cycle_active(session):
            stop_key_cycle(session)
    except Exception:
        pass
    clear_key_cycle_prepared_audio(session, stop_player=True)
    session[BACKING_KEY_CYCLE_SESSIONS_KEY] = {}
    session["backing_key_cycle_enabled"] = False
    _step, _direc = remembered_key_cycle_settings(session)
    session[BACKING_KEY_CYCLE_STEP_KEY] = _step
    session[BACKING_KEY_CYCLE_DIRECTION_KEY] = _direc
    session[BACKING_KEY_SPELLING_PREFS_KEY] = spelling_prefs_from_session(session)
    session["backing_key_cycle_enabled_ui"] = "Off"
    _queue_key_cycle_widget_seed(session, interval=cycle_interval_for_step_name(_step), direction=_direc)
    session["_key_cycle_force_ui_off"] = True
    # Drop spelling widget keys so they remount from the kept preferences.
    for sharp, flat in ENHARMONIC_SPELLING_PAIRS:
        session.pop(f"backing_key_spell__{sharp}/{flat}", None)


def _seal_cycle_at_final_key(
    session: dict[str, Any], data: dict[str, Any], *, old_key: str, extra: dict[str, Any] | None = None
) -> None:
    """The cycle has played its final key: hold it there, the session is over (one owner of this state).

    The next Play starts again from the first key. ``data`` is the owner's cycle session as read by the
    caller; its current key is left as it is.
    """
    session["_kc_at_final_key"] = True
    session["_kc_cycle_finished_final"] = True
    # Which cycle finished: the flags above are session-wide, and a song change in a Karaoke Set
    # starts a new cycle (restart_key_cycle_for_entry) that must not read as finished.
    session["_kc_finished_cycle_id"] = str(data.get("cycle_id") or "")
    pause_key_cycle(session)
    # The cycle has played every key: the session is over and the next
    # Play starts again from the first key.
    from backing_transport_intent import stop_playback

    stop_playback(session, reason="key_cycle_final_key")
    # Ensure the bridge publishes a hard stop — JS must not keep a
    # wrap-neighbor nextUrl armed after the final key ends.
    session["_kc_hard_stop"] = True
    session["_kc_pause_audio"] = True
    _log_cycle_key_write(
        session,
        trigger="final_key_stop",
        old_key=old_key,
        new_key=str(data.get("current_playback_key") or old_key),
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=data.get("pass_id"),
        extra=dict(extra or {}),
    )


def key_cycle_sequence_complete(session: dict[str, Any], cycle_id: str | None = None) -> bool:
    """The cycle played its whole sequence: the final key's take ended (``_seal_cycle_at_final_key``).

    True only while Key Cycling is still On and held at that end, for the cycle that finished (and,
    when given, only for ``cycle_id``). A Pause (held, not finished), a key still playing, or a Stop
    (Key Cycling Off) is never complete. Read-only; the Karaoke Set advance uses
    ``consume_key_cycle_completion`` so that it happens once.
    """
    data = get_owner_cycle_session(session)
    if not data or not data.get("enabled") or str(data.get("status") or "") != STATUS_HELD:
        return False
    if not session.get("_kc_cycle_finished_final"):
        return False
    cid = str(data.get("cycle_id") or "")
    if not cid or str(session.get("_kc_finished_cycle_id") or "") != cid:
        return False
    return cycle_id is None or str(cycle_id) == cid


def consume_key_cycle_completion(session: dict[str, Any]) -> bool:
    """True once per finished cycle: the Karaoke Set's cue to move to the next song.

    A delayed or repeated final-key confirmation, or a later run that still sees the finished
    cycle, returns False: the set advances at most once per cycle.
    """
    if not key_cycle_sequence_complete(session):
        return False
    cid = str((get_owner_cycle_session(session) or {}).get("cycle_id") or "")
    if str(session.get("_kc_completion_consumed") or "") == cid:
        return False
    session["_kc_completion_consumed"] = cid
    return True


def restart_key_cycle_for_entry(session: dict[str, Any], entry_key: str) -> dict[str, Any] | None:
    """A Karaoke Set moved to another song: cycle that song from its own key.

    Key Cycling stays On with its Interval, Direction and Key Spelling (taken from the cycle that
    was On, even when the new song belongs to another cycle owner). The position always starts
    again at the first key, ``entry_key``, under a new cycle identity -- also when the new song
    is in the same key as the last one, whose position must not carry over. The finished /
    consumed markers and prepared takes of the previous song are cleared. Does nothing when Key
    Cycling is Off (ordinary Karaoke is unchanged).
    """
    entry = str(entry_key or "").strip()
    if not entry:
        return None
    owner = resolve_cycle_owner(session)
    src = get_owner_cycle_session(session, owner)
    if not (src and src.get("enabled")):
        src = None
        for raw in _sessions_bag(session).values():
            if isinstance(raw, dict) and raw.get("enabled"):
                src = dict(raw)
                break
    if not src:
        return None
    old_cur = str(src.get("current_playback_key") or "").strip()
    prefs = (
        dict(src["spelling_prefs"])
        if isinstance(src.get("spelling_prefs"), dict)
        else spelling_prefs_from_session(session)
    )
    _bt, base_mode = split_key_center(entry)
    st_tonic, st_mode = split_key_center(entry)
    start = entry
    if not st_mode and base_mode:
        start = key_center_token(st_tonic, base_mode)
    data = _empty_session(
        owner=owner,
        base_key=entry,
        start_key=start,
        interval=normalize_cycle_interval(src.get("interval")),
        direction="down" if str(src.get("direction") or "up").lower() == "down" else "up",
        spelling_prefs=prefs,
    )
    data["status"] = STATUS_RUNNING
    data["enabled"] = True
    data["current_playback_key"] = start
    data["offset_semitones"] = 0
    _note_cycle_session_over_if_stopped(session, data)
    data = _bump_cycle_identity(session, data)
    _put_owner_cycle_session(session, owner, data)
    session["backing_key_cycle_enabled"] = True
    for k in ("_kc_at_final_key", "_kc_cycle_finished_final", "_kc_finished_cycle_id",
              "_kc_completion_consumed", "_kc_last_playing_confirm"):
        session.pop(k, None)
    clear_key_cycle_prepared_audio(session, clear_current_url=True)
    session["_kc_cycle_settings_applied"] = (
        int(data.get("interval") or 1),
        str(data.get("direction") or "up"),
        str(data.get("cycle_id") or ""),
    )
    _queue_key_cycle_widget_seed(
        session,
        interval=int(data.get("interval") or 1),
        direction=str(data.get("direction") or "up"),
    )
    _log_cycle_key_write(
        session,
        trigger="karaoke_entry_restart",
        old_key=old_cur,
        new_key=start,
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=0,
        extra={"entry_key": entry},
    )
    return data


KC_PRE_KARAOKE_SET_KEY = "_kc_pre_karaoke_set"


def key_cycle_in_karaoke_set(session: dict[str, Any]) -> bool:
    """A Karaoke Set is running (Voice + an active set): its Key Cycling outlives song changes."""
    try:
        import karaoke_mode as km

        return bool(km.is_voice_mode(session) and km.is_karaoke_session_active(session))
    except Exception:
        return False


def _key_cycle_settings_snapshot(session: dict[str, Any]) -> dict[str, Any]:
    return {
        "enabled": bool(is_cycle_active(session)),
        "step": normalize_cycle_step_name(session.get(BACKING_KEY_CYCLE_STEP_KEY)) or CYCLE_STEP_SEMITONE,
        "direction": "down" if str(session.get(BACKING_KEY_CYCLE_DIRECTION_KEY) or "up").lower() == "down" else "up",
        "spelling": dict(spelling_prefs_from_session(session)),
    }


def _adopt_current_song_activation(session: dict[str, Any]) -> None:
    """The settings now belong to the activation that is current: no reset on the next Backing run."""
    try:
        from active_song_transition import active_song_activation_epoch

        session[KC_SETTINGS_ACTIVATION_EPOCH_KEY] = int(active_song_activation_epoch(session))
    except Exception:
        pass


def key_cycle_karaoke_set_started(session: dict[str, Any]) -> bool:
    """A Karaoke Set begins: remember the Key Cycling state from before it, then Key Cycling Off.

    User rule 2026-11-19: a fresh set starts with Key Cycling Off; turned On during the set it stays
    On (Interval / Direction / Key Spelling) for every later song until it is turned Off.
    The snapshot is taken once per set: a second call while a set is already remembered keeps the
    first (pre-set) state. Widget-safe: the Off/On control follows on its next render. Returns True
    when a snapshot was taken.
    """
    if isinstance(session.get(KC_PRE_KARAOKE_SET_KEY), dict):
        return False
    session[KC_PRE_KARAOKE_SET_KEY] = _key_cycle_settings_snapshot(session)
    try:
        if is_cycle_active(session):
            stop_key_cycle(session)
        else:
            session["backing_key_cycle_enabled"] = False
            session["_key_cycle_force_ui_off"] = True
    except Exception:
        session["backing_key_cycle_enabled"] = False
        session["_key_cycle_force_ui_off"] = True
    try:
        persist_key_cycle_position(session)
    except Exception:
        pass
    return True


def key_cycle_karaoke_set_ended(session: dict[str, Any]) -> bool:
    """End Set: the set's Key Cycling ends with it; the song left in Now Editing is ordinary again.

    User rule 2026-11-20 ("Defaults, Off"): Key Cycling goes back to its ordinary defaults --
    Off, Interval Semitone, Ascending, the default Key Spelling. Neither the set's settings nor the
    pre-set state come back (a cycle that was On before the set stays Off). The start-time snapshot
    is only the once-per-set guard of ``key_cycle_karaoke_set_started``; it is cleared here, never
    restored. The current song activation is adopted so the next Backing run does not treat the
    End Set as a song change. Returns True when a set was ended (its snapshot was present).
    """
    snap = session.pop(KC_PRE_KARAOKE_SET_KEY, None)
    try:
        if is_cycle_active(session):
            stop_key_cycle(session)
    except Exception:
        pass
    session["backing_key_cycle_enabled"] = False
    for k in ("_kc_at_final_key", "_kc_cycle_finished_final", "_kc_finished_cycle_id",
              "_kc_completion_consumed", "_kc_last_playing_confirm"):
        session.pop(k, None)
    _adopt_current_song_activation(session)
    session[BACKING_KEY_CYCLE_STEP_KEY] = CYCLE_STEP_SEMITONE
    session[BACKING_KEY_CYCLE_DIRECTION_KEY] = "up"
    session[BACKING_KEY_SPELLING_PREFS_KEY] = dict(default_spelling_prefs())
    _queue_key_cycle_widget_seed(session, interval=cycle_interval_for_step_name(CYCLE_STEP_SEMITONE), direction="up")
    session["_key_cycle_force_ui_off"] = True
    try:
        persist_key_cycle_position(session)
    except Exception:
        pass
    return isinstance(snap, dict)


def seal_final_key_from_ack(session: dict[str, Any], ack: dict[str, Any]) -> bool:
    """The page finished the final key's take (its ``final_key_stop`` ack): record that the cycle ended.

    Browser trace 2026-11-16 (Shape of You, Guitar Shape, 12 keys): the page completed F#m, the
    last key, and ended the cycle, but this ack never reached here (the handoff receiver passed on
    only playing acks), so the server stayed F#m / Running and a later Resume replayed F#m.

    Accepted only for this cycle and only when the ack names the sequence's last key, with the
    server on that key or one behind it (a natural ack it missed, KC-F1); then the server adopts the
    last key. Running or Held (a Pause pressed while this confirmation was pending) are both sealed.
    Returns True when the cycle was sealed by this ack.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    try:
        from backing_key_cycle_handoff import mark_ack_consumed

        mark_ack_consumed(session, str(ack.get("ackId") or ""))
    except Exception:
        pass
    if not data or not data.get("enabled"):
        return False
    if str(data.get("status") or "") not in {STATUS_RUNNING, STATUS_HELD}:
        return False
    if session.get("_kc_cycle_finished_final"):
        return False  # already sealed (a re-sent ack)
    cur = str(data.get("current_playback_key") or "").strip()
    seq = list(cycle_key_sequence(session, owner) or [])
    final = str(seq[-1]).strip() if seq else ""
    playing = str(ack.get("playingKey") or "").strip()
    cid = str(ack.get("cycleId") or "").strip()
    reason = ""
    if not final:
        reason = "no_sequence"
    elif cid and cid != str(data.get("cycle_id") or "").strip():
        reason = "stale_cycle"
    elif not _keys_equivalent(playing, final):
        reason = "not_final_key"
    elif not (_keys_equivalent(cur, final) or (len(seq) > 1 and _keys_equivalent(cur, str(seq[-2])))):
        reason = "server_not_at_final"
    if reason:
        _log_cycle_key_write(
            session,
            trigger="final_key_stop_reject",
            old_key=cur,
            new_key=cur,
            cycle_id=str(data.get("cycle_id") or ""),
            pass_id=data.get("pass_id"),
            extra={"reason": reason, "playing": playing, "ack": str(ack.get("ackId") or "")},
        )
        return False
    data = dict(data)
    if not _keys_equivalent(cur, final):
        # One behind: the server never saw the page's switch to the last key. Adopt it.
        n = len(seq)
        mag = normalize_cycle_interval(data.get("interval"))
        unit = -mag if str(data.get("direction") or "up") == "down" else mag
        data["current_playback_key"] = final
        data["offset_semitones"] = int(n - 1) * int(unit)
        data["pending_pass_advance"] = False
        _put_owner_cycle_session(session, owner, data)
    _seal_cycle_at_final_key(session, data, old_key=cur, extra={"via": "final_key_stop_ack",
                                                                 "ack": str(ack.get("ackId") or "")})
    return True


def _step_owner_cycle(
    session: dict[str, Any],
    *,
    steps: int = 1,
    force: bool = False,
    queue_continue: bool = True,
    allow_wrap: bool | None = None,
) -> dict[str, Any] | None:
    """Move temporary sounding key by ``steps`` along the configured sequence.

    ``steps=+1`` is Next (forward in displayed order); ``steps=-1`` is Previous.
    Direction (up/down) is already baked into ``cycle_key_sequence`` — do not
    treat Next as "raise pitch".

    Natural pass completion uses ``allow_wrap=False`` so the final key stops
    and waits. Manual Next/Previous wraps (``force=True`` ⇒ wrap by default).
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return data
    status = str(data.get("status") or "")
    if status == STATUS_HELD and not force:
        return data
    if status not in {STATUS_RUNNING, STATUS_HELD}:
        return data
    data = dict(data)
    mag = normalize_cycle_interval(data.get("interval"))
    unit = -mag if str(data.get("direction") or "up") == "down" else mag
    prefs = data.get("spelling_prefs") if isinstance(data.get("spelling_prefs"), dict) else spelling_prefs_from_session(session)
    start = str(data.get("start_cycle_key") or data.get("base_practice_key") or "C").strip() or "C"
    seq = cycle_key_sequence(session, owner)
    n = len(seq) or cycle_sequence_length(interval=mag)
    cur = str(data.get("current_playback_key") or "").strip()
    idx = 0
    for i, key_tok in enumerate(seq):
        if _keys_equivalent(key_tok, cur):
            idx = i
            break
    else:
        raw = int(data.get("offset_semitones") or 0) // mag
        idx = int((-raw) % n) if str(data.get("direction") or "up") == "down" else int(raw % n)
    wrap = bool(force) if allow_wrap is None else bool(allow_wrap)
    # Natural advance during arrangement replace must not leave the locked key.
    if not force:
        lock = str(session.get("_kc_arr_key_lock") or "").strip()
        if lock:
            _log_cycle_key_write(
                session,
                trigger="step_reject_arrangement_key_lock",
                old_key=str(data.get("current_playback_key") or ""),
                new_key=lock,
                cycle_id=str(data.get("cycle_id") or ""),
                pass_id=data.get("pass_id"),
                extra={"steps": steps},
            )
            return get_owner_cycle_session(session, owner)
    raw_next = idx + int(steps)
    if not wrap:
        if raw_next >= n:
            _seal_cycle_at_final_key(session, data, old_key=cur, extra={"idx": idx, "n": n})
            return get_owner_cycle_session(session, owner)
        if raw_next < 0:
            return data
        new_idx = raw_next
    else:
        new_idx = raw_next % n
        session.pop("_kc_at_final_key", None)
        session.pop("_kc_cycle_finished_final", None)
    new_key = seq[new_idx] if seq else cycle_concert_practice_key(
        start, semitones=new_idx * unit, spelling_prefs=prefs
    )
    new_offset = int(new_idx) * int(unit)
    data["offset_semitones"] = new_offset
    data["current_playback_key"] = new_key
    data["pass_index"] = int(data.get("pass_index") or 0) + (1 if steps > 0 else 0)
    if steps > 0:
        data["passes_completed"] = int(data.get("passes_completed") or 0) + 1
        data["pass_id"] = int(data.get("pass_id") or 0) + 1
    data["pending_pass_advance"] = False
    if status == STATUS_HELD and force:
        data["status"] = STATUS_RUNNING
        data.pop(CYCLE_USER_PAUSED, None)
    if force:
        data.pop(CYCLE_SESSION_OVER, None)
    _put_owner_cycle_session(session, owner, data)
    try:
        import inspect

        _caller = [f.function for f in inspect.stack(context=0)[1:4]]
    except Exception:
        _caller = []
    _log_cycle_key_write(
        session,
        trigger="step",
        old_key=cur,
        new_key=str(new_key),
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=data.get("pass_id"),
        extra={"steps": int(steps), "force": bool(force), "caller": _caller},
    )

    # Reuse prepared audio when present — do not wipe the live WAV first
    # (that forced a full regenerate even on a cache hit).
    hit = promote_prepared_cycle_audio(session, new_key)
    session["_kc_switch_cache_hit"] = bool(hit)
    if hit:
        session["_kc_skip_audio_remount"] = True
        # Audio for this key is already prepared. Show it as sounding now so
        # the playbar does not keep the previous key highlighted during prep.
        session["_kc_last_playing_confirm"] = {
            "key": str(new_key),
            "passId": data.get("pass_id"),
            "cycleId": str(data.get("cycle_id") or session.get("_kc_cycle_id") or ""),
            "t": __import__("time").time(),
        }
    else:
        try:
            from songs.key_state import invalidate_backing_cache

            invalidate_backing_cache(session)
        except Exception:
            session.pop("_last_backing_wav", None)
            session.pop("_last_backing_signature", None)
            session.pop("_last_backing_wav_path", None)
    # Manual Next/Previous must always restart at the first chord of the new key.
    if force:
        session["_kc_restart_play"] = True
        session.pop("_kc_restart_play_pubs", None)
        session.pop("_kc_hard_stop", None)
        session.pop("_kc_pause_audio", None)
        session.pop("_backing_transport_user_stopped", None)
        session.pop("_kc_at_final_key", None)
        session.pop("_kc_cycle_finished_final", None)
        session["_backing_autoplay"] = True
    if queue_continue:
        session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
    else:
        session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    # Ask the app to prefetch neighbors after this step settles (+1 and +2).
    _pf_neighbors = cycle_prefetch_neighbor_keys(session)
    session[BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY] = (
        peek_cycle_key_at_delta(session, steps=1 if steps >= 0 else -1)
        or (_pf_neighbors[0] if _pf_neighbors else "")
    )
    session["_kc_prefetch_neighbors"] = list(_pf_neighbors)
    session["_kc_prefetch_armed"] = False
    return data


def _advance_owner_cycle(
    session: dict[str, Any],
    *,
    force: bool = False,
    queue_continue: bool = True,
    allow_wrap: bool | None = None,
) -> dict[str, Any] | None:
    return _step_owner_cycle(
        session,
        steps=1,
        force=force,
        queue_continue=queue_continue,
        allow_wrap=allow_wrap,
    )


def _keys_equivalent(a: str, b: str) -> bool:
    """True when two key tokens name the same pitch-class + mode."""
    left = str(a or "").strip()
    right = str(b or "").strip()
    if not left or not right:
        return False
    if left == right:
        return True
    try:
        lt, lm = split_key_center(left)
        rt, rm = split_key_center(right)
        if (lm or "major") != (rm or "major"):
            return False
        return _pc_of_tonic(lt) == _pc_of_tonic(rt)
    except Exception:
        return False


def _log_cycle_key_write(
    session: dict[str, Any],
    *,
    trigger: str,
    old_key: str,
    new_key: str,
    cycle_id: str = "",
    pass_id: Any = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Append one Python-side sounding/cycle-position write for forensics."""
    try:
        import json
        import os
        import time
        from pathlib import Path

        data_dir = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        data_dir.mkdir(parents=True, exist_ok=True)
        row = {
            "t": time.time(),
            "realm": "python",
            "trigger": str(trigger or ""),
            "old": str(old_key or ""),
            "new": str(new_key or ""),
            "cycleId": str(cycle_id or session.get("_kc_cycle_id") or ""),
            "passId": pass_id,
            "owner": resolve_cycle_owner(session),
        }
        row["cur_url"] = str(session.get("_kc_current_static_url") or "")[-22:]
        try:
            _bag = session.get(BACKING_KEY_CYCLE_PREPARED_KEY)
            _want = str(new_key or "").strip()
            _ent = next((e for k, e in (_bag or {}).items() if _keys_equivalent(k, _want)), None) if isinstance(_bag, dict) else None
            row["prepared_url_for_new"] = str((_ent or {}).get("static_url") or "")[-22:]
        except Exception:
            pass
        if isinstance(extra, dict):
            row.update(extra)
        with (data_dir / "_kc_key_writes.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row, default=str) + "\n")
    except Exception:
        pass


def _confirm_owner_cycle_to_playing_key(
    session: dict[str, Any],
    playing: str,
    *,
    from_key: str = "",
    pass_id: Any = None,
    manual: bool = False,
    resumed: bool = False,
) -> tuple[bool, dict[str, Any] | None]:
    """Align temporary key to the browser's confirmed playing key.

    Playing acks must not blindly ``+1`` again: the browser already flipped.
    Returns ``(changed, data)``.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return False, data
    if manual and resumed and not key_cycle_settings_pending(session) and (
        str(data.get("status") or "") == STATUS_HELD
        or bool(session.get("_backing_transport_user_stopped"))
    ):
        # Next/Previous while paused/stopped: the browser starts playing that key, so
        # the transport is running again. Ignoring the ack left Python on the old key,
        # HELD, with the button reading "Resume" over audible playback.
        data = dict(data)
        data["status"] = STATUS_RUNNING
        _put_owner_cycle_session(session, owner, data)
        session.pop("_backing_transport_user_stopped", None)
        session.pop("_kc_pause_audio", None)
        session.pop("_kc_hard_stop", None)
        session["_backing_autoplay"] = True
    if str(data.get("status") or "") != STATUS_RUNNING:
        return False, data
    # Practice Key / cycle-settings / arrangement changes own the next Play.
    # Late browser playing acks from the prior pass must not walk the new cycle.
    if key_cycle_settings_pending(session):
        _log_cycle_key_write(
            session,
            trigger="playing_ack_reject_settings_pending",
            old_key=str(data.get("current_playback_key") or ""),
            new_key=str(playing or ""),
            cycle_id=str(data.get("cycle_id") or session.get("_kc_cycle_id") or ""),
            pass_id=pass_id,
            extra={"fromKey": from_key},
        )
        return False, data
    lock = str(session.get("_kc_arr_key_lock") or "").strip()
    if lock:
        _log_cycle_key_write(
            session,
            trigger="playing_ack_reject_arrangement_key_lock",
            old_key=str(data.get("current_playback_key") or ""),
            new_key=str(playing or ""),
            cycle_id=str(data.get("cycle_id") or session.get("_kc_cycle_id") or ""),
            pass_id=pass_id,
            extra={"fromKey": from_key, "lock": lock},
        )
        return False, data
    want = str(playing or "").strip()
    if not want:
        return False, data
    before = str(data.get("current_playback_key") or "").strip()
    cycle_id = str(data.get("cycle_id") or session.get("_kc_cycle_id") or "")
    # Ack identity must match the live cycle after reanchor / settings reset.
    ack_cycle = ""
    try:
        # Optional: callers may stash the ack cycle on session for this apply.
        ack_cycle = str(session.get("_kc_applying_ack_cycle") or "").strip()
    except Exception:
        ack_cycle = ""
    if ack_cycle and cycle_id and ack_cycle != cycle_id:
        _log_cycle_key_write(
            session,
            trigger="playing_ack_reject_cycle_mismatch",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"fromKey": from_key, "ackCycle": ack_cycle},
        )
        return False, data
    if _keys_equivalent(before, want):
        promote_prepared_cycle_audio(session, want)
        session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
        session["_kc_seamless_handoff"] = True
        session["_kc_skip_audio_remount"] = True
        _pf = cycle_prefetch_neighbor_keys(session)
        session[BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY] = (
            peek_cycle_key_at_delta(session, steps=1) or (_pf[0] if _pf else "")
        )
        session["_kc_prefetch_neighbors"] = list(_pf)
        session["_kc_prefetch_armed"] = False
        session["_kc_last_playing_confirm"] = {
            "key": want,
            "passId": pass_id,
            "cycleId": cycle_id,
            "t": __import__("time").time(),
        }
        _log_cycle_key_write(
            session,
            trigger="playing_ack_confirm_noop",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"fromKey": from_key},
        )
        return False, data

    expected = str(next_cycle_playback_key(session) or "").strip()
    # Only step when the browser confirms the *expected* next key.
    # Do not advance merely because from_key matches before — that lets late
    # acks from a prior cycle walk a freshly reanchored session.
    if _keys_equivalent(expected, want):
        after = _advance_owner_cycle(
            session, force=False, queue_continue=False, allow_wrap=False
        )
        after_key = str((after or {}).get("current_playback_key") or "")
        changed = bool(after_key and not _keys_equivalent(after_key, before))
        _log_cycle_key_write(
            session,
            trigger="playing_ack_advance_to_expected",
            old_key=before,
            new_key=after_key or want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"fromKey": from_key, "expected": expected},
        )
        if changed:
            session["_kc_last_playing_confirm"] = {
                "key": after_key or want,
                "passId": pass_id,
                "cycleId": cycle_id,
                "t": __import__("time").time(),
            }
        return changed, after

    # KC-F1: the confirmation for ``expected`` never landed (browser trace 2026-11-14: the
    # first natural ack after a Pause/Resume was rejected as stale_epoch), so the page's next
    # one is two steps ahead and the skip guard below refused it -- the server stayed a key
    # behind and its commands pulled the page back. A natural ack proves the step in between
    # only when it comes FROM the expected key and plays the key after it, in this cycle:
    # then the server follows exactly those two steps. Any other jump is still refused.
    if not manual and from_key and _keys_equivalent(from_key, expected):
        after_expected = str(peek_cycle_key_at_delta(session, steps=2) or "").strip()
        if after_expected and _keys_equivalent(after_expected, want):
            after = _step_owner_cycle(
                session, steps=2, force=False, queue_continue=False, allow_wrap=False
            )
            after_key = str((after or {}).get("current_playback_key") or "")
            changed = bool(after_key and not _keys_equivalent(after_key, before))
            _log_cycle_key_write(
                session,
                trigger="playing_ack_advance_chained",
                old_key=before,
                new_key=after_key or want,
                cycle_id=cycle_id,
                pass_id=pass_id,
                extra={"fromKey": from_key, "expected": expected},
            )
            if changed:
                session["_kc_last_playing_confirm"] = {
                    "key": after_key or want,
                    "passId": pass_id,
                    "cycleId": cycle_id,
                    "t": __import__("time").time(),
                }
            return changed, after

    # Manual Previous: the browser already switched audio one step BACK. Python must
    # follow it, or the next republish snaps the highlight/sheet back to the old key.
    if manual:
        prev_key = str(peek_cycle_key_at_delta(session, steps=-1) or "").strip()
        if _keys_equivalent(prev_key, want):
            after = _step_owner_cycle(
                session, steps=-1, force=False, queue_continue=False, allow_wrap=True
            )
            after_key = str((after or {}).get("current_playback_key") or "")
            changed = bool(after_key and not _keys_equivalent(after_key, before))
            session["_kc_seamless_handoff"] = True
            session["_kc_skip_audio_remount"] = True
            session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            _log_cycle_key_write(
                session,
                trigger="playing_ack_manual_previous",
                old_key=before,
                new_key=after_key or want,
                cycle_id=cycle_id,
                pass_id=pass_id,
                extra={"fromKey": from_key, "prev": prev_key},
            )
            if changed:
                session["_kc_last_playing_confirm"] = {
                    "key": after_key or want,
                    "passId": pass_id,
                    "cycleId": cycle_id,
                    "t": __import__("time").time(),
                }
            return changed, after

    # Absolute align must not skip sequence entries (Fm ack saying Am).
    # Only confirm-noop when already on ``want``; otherwise refuse.
    if not _keys_equivalent(before, want):
        _log_cycle_key_write(
            session,
            trigger="playing_ack_align_reject_skip",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"fromKey": from_key, "expected": expected},
        )
        return False, data

    # Absolute align (spelling) — already on want; stamp confirm only.
    prefs = (
        data.get("spelling_prefs")
        if isinstance(data.get("spelling_prefs"), dict)
        else spelling_prefs_from_session(session)
    )
    start = str(data.get("start_cycle_key") or data.get("base_practice_key") or "C").strip() or "C"
    interval = normalize_cycle_interval(data.get("interval"))
    direction = str(data.get("direction") or "up")
    unit = -interval if direction == "down" else interval
    new_offset = None
    for i in range(0, cycle_sequence_length(interval=interval) + 1):
        off = i * unit
        cand = cycle_concert_practice_key(start, semitones=off, spelling_prefs=prefs)
        if _keys_equivalent(cand, want):
            new_offset = off
            break
    if new_offset is None:
        _log_cycle_key_write(
            session,
            trigger="playing_ack_align_reject_unknown",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"fromKey": from_key},
        )
        return False, data
    cur_off = int(data.get("offset_semitones") or 0)
    # Reject stale confirms that would move backward while running forward.
    if unit > 0 and new_offset < cur_off:
        _log_cycle_key_write(
            session,
            trigger="playing_ack_align_reject_stale_behind",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"cur_off": cur_off, "new_offset": new_offset},
        )
        return False, data
    if unit < 0 and new_offset > cur_off:
        _log_cycle_key_write(
            session,
            trigger="playing_ack_align_reject_stale_behind",
            old_key=before,
            new_key=want,
            cycle_id=cycle_id,
            pass_id=pass_id,
            extra={"cur_off": cur_off, "new_offset": new_offset},
        )
        return False, data
    data = dict(data)
    stepped = new_offset != cur_off
    data["offset_semitones"] = int(new_offset)
    data["current_playback_key"] = cycle_concert_practice_key(
        start, semitones=int(new_offset), spelling_prefs=prefs
    )
    if stepped:
        data["pass_index"] = int(data.get("pass_index") or 0) + 1
        data["passes_completed"] = int(data.get("passes_completed") or 0) + 1
        data["pass_id"] = int(data.get("pass_id") or 0) + 1
    data["pending_pass_advance"] = False
    _put_owner_cycle_session(session, owner, data)
    try:
        from songs.key_state import invalidate_backing_cache

        invalidate_backing_cache(session)
    except Exception:
        session.pop("_last_backing_wav", None)
        session.pop("_last_backing_signature", None)
        session.pop("_last_backing_wav_path", None)
    promote_prepared_cycle_audio(session, str(data["current_playback_key"]))
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session["_kc_seamless_handoff"] = True
    session["_kc_skip_audio_remount"] = True
    _pf = cycle_prefetch_neighbor_keys(session)
    session[BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY] = (
        peek_cycle_key_at_delta(session, steps=1) or (_pf[0] if _pf else "")
    )
    session["_kc_prefetch_neighbors"] = list(_pf)
    session["_kc_prefetch_armed"] = False
    after_key = str(data.get("current_playback_key") or "")
    _log_cycle_key_write(
        session,
        trigger="playing_ack_align_absolute",
        old_key=before,
        new_key=after_key,
        cycle_id=cycle_id,
        pass_id=pass_id,
        extra={"fromKey": from_key, "cur_off": cur_off, "new_offset": new_offset},
    )
    if stepped:
        session["_kc_last_playing_confirm"] = {
            "key": after_key,
            "passId": pass_id,
            "cycleId": cycle_id,
            "t": __import__("time").time(),
        }
    return stepped, data


def _adopt_handoff_made_before_pause(
    session: dict[str, Any],
    owner: str,
    data: dict[str, Any],
    ack: dict[str, Any],
) -> bool:
    """Pause pressed just after the browser's natural handoff to the next key.

    Paused audio cannot hand off, so a natural playing ack that reaches Python
    while the cycle is held describes the key that was sounding when Pause was
    pressed. Refusing it (the old "not running" early return) left Python one
    key behind the paused buffer: the console snapped back to the previous key
    and Resume had no take for the key it showed. Adopt it and stay paused.
    """
    from backing_key_cycle_handoff import mark_ack_consumed, mark_pass_id_seen, validate_playing_ack

    ok, reason = validate_playing_ack(session, ack, expect_cycle_id=str(data.get("cycle_id") or ""))
    if not ok:
        if reason in {"stale_cycle", "settings_pending", "stale_pass_id"}:
            mark_ack_consumed(session, str(ack.get("ackId") or ""))
        return False
    before = str(data.get("current_playback_key") or "").strip()
    want = str(ack.get("playingKey") or "").strip()
    expected = str(next_cycle_playback_key(session) or "").strip()
    mark_ack_consumed(session, str(ack.get("ackId") or ""))
    if not want or not _keys_equivalent(want, expected) or session.get("_kc_arr_key_lock"):
        _log_cycle_key_write(
            session,
            trigger="paused_ack_reject_not_next",
            old_key=before,
            new_key=want,
            cycle_id=str(data.get("cycle_id") or ""),
            pass_id=ack.get("passId"),
            extra={"expected": expected},
        )
        return False
    return _hold_cycle_at_next_key(
        session, owner, data, want, trigger="paused_ack_adopt_handoff_before_pause", pass_id=ack.get("passId")
    )


def _hold_cycle_at_next_key(
    session: dict[str, Any],
    owner: str,
    data: dict[str, Any],
    key: str,
    *,
    trigger: str,
    pass_id: Any = None,
) -> bool:
    """Move the paused cycle onto ``key`` (its next key) and keep it paused.

    The browser holds that key's take paused: nothing is remounted, restarted
    or regenerated; Resume continues it.
    """
    seq = cycle_key_sequence(session, owner)
    idx = next((i for i, k in enumerate(seq) if _keys_equivalent(k, key)), -1)
    if idx < 0:
        return False
    before = str(data.get("current_playback_key") or "").strip()
    mag = normalize_cycle_interval(data.get("interval"))
    unit = -mag if str(data.get("direction") or "up") == "down" else mag
    data = dict(data)
    data["current_playback_key"] = seq[idx]
    data["offset_semitones"] = int(idx) * int(unit)
    data["pass_index"] = int(data.get("pass_index") or 0) + 1
    data["passes_completed"] = int(data.get("passes_completed") or 0) + 1
    data["pass_id"] = int(data.get("pass_id") or 0) + 1
    data["pending_pass_advance"] = False
    data["status"] = STATUS_HELD
    _put_owner_cycle_session(session, owner, data)
    if pass_id is not None:
        try:
            from backing_key_cycle_handoff import mark_pass_id_seen

            mark_pass_id_seen(session, int(pass_id or 0))
        except Exception:
            pass
    promote_prepared_cycle_audio(session, seq[idx])
    session["_kc_skip_audio_remount"] = True
    session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    session["_kc_last_playing_confirm"] = {
        "key": seq[idx],
        "passId": pass_id,
        "cycleId": str(data.get("cycle_id") or ""),
        "t": __import__("time").time(),
    }
    _log_cycle_key_write(
        session,
        trigger=trigger,
        old_key=before,
        new_key=seq[idx],
        cycle_id=str(data.get("cycle_id") or ""),
        pass_id=pass_id,
    )
    return True


def adopt_sounding_key_at_pause(
    session: dict[str, Any], sounding: str, *, cycle_id: str = "", from_key: str = ""
) -> bool:
    """Pause froze the key that was SOUNDING (the card's Pause report carries it).

    A Pause within ~0.5 s of an automatic key change interrupts that handoff
    before the page reports it: the browser holds the new key, the server
    still the previous one. The report names the key heard at the press; it is
    adopted only when it is the cycle's next key (the interrupted automatic
    change), for the same cycle, and the cycle is paused. Anything else --
    the current key, another key, a stale cycle -- changes nothing, so a retry
    of the same command, or a late handoff ack for the same move, cannot step
    twice. Returns True when the paused position moved.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    want = str(sounding or "").strip()
    if not data or not data.get("enabled") or not want:
        return False
    if str(data.get("status") or "") != STATUS_HELD:
        return False
    cid = str(data.get("cycle_id") or "").strip()
    if cycle_id and cid and str(cycle_id).strip() != cid:
        return False
    before = str(data.get("current_playback_key") or "").strip()
    if _keys_equivalent(before, want):
        return False
    expected = str(next_cycle_playback_key(session) or "").strip()
    # Paused at the end of a take: the paused position is the start of the key after it.
    # When the server is also a confirmation behind (KC-F1), that is two steps ahead -- proven
    # only when the report names the finished take as the expected key and the paused key as
    # the one after it, in this cycle.
    fk = str(from_key or "").strip()
    if (fk and _keys_equivalent(fk, expected) and not session.get("_kc_arr_key_lock")
            and _keys_equivalent(want, str(peek_cycle_key_at_delta(session, steps=2) or "").strip())):
        _hold_cycle_at_next_key(session, owner, data, expected, trigger="pause_report_adopt_finished_take")
        data2 = get_owner_cycle_session(session, owner) or data
        return _hold_cycle_at_next_key(session, owner, data2, want, trigger="pause_report_adopt_sounding_key")
    if not _keys_equivalent(want, expected) or session.get("_kc_arr_key_lock"):
        _log_cycle_key_write(
            session,
            trigger="pause_report_reject_not_next",
            old_key=before,
            new_key=want,
            cycle_id=cid,
            extra={"expected": expected},
        )
        return False
    return _hold_cycle_at_next_key(session, owner, data, want, trigger="pause_report_adopt_sounding_key")


def note_backing_pass_finished(
    session: dict[str, Any],
    *,
    pass_signature: str = "",
    seamless: bool = False,
    gap_ms: float | None = None,
    handoff_ack: dict[str, Any] | None = None,
) -> bool:
    """Advance after a real scope+loop completion. Reruns must not call this casually.

    Returns True when the temporary key advanced.
    When ``seamless`` is True, the browser already started the next pass — do not
    queue CONTINUE_PLAY remount/autoplay.

    Prefer an explicit ``handoff_ack`` with ``kind=playing`` (cycleId / passId /
    playingKey / ackId). A playing ack *confirms* the browser key — it must not
    step again past that key. Prepared audio alone must not advance or autoplay.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return False

    # Teacher & Student Center: a completed pass is the one automatic completion signal the
    # application genuinely emits, so an assigned Key Cycling or Backing Track step banks it here.
    # Three properties this relies on and must not weaken:
    #   - it runs only when an assignment context is active, so independent practice is untouched;
    #   - `pass_signature` is the deduplication key, so a rerun or a replayed callback banks once;
    #   - it is wrapped, because nothing about education may ever interrupt real-time playback.
    try:
        from edu_tracking import record_pass_if_assigned

        record_pass_if_assigned(
            session,
            str(session.get("_edu_auth_user_id") or ""),
            pass_signature=str(pass_signature or ""),
            bars=int(data.get("bars_per_pass") or 0),
            beats_per_bar=int(data.get("beats_per_bar") or 4),
            tempo_bpm=int(data.get("bpm") or 0),
            metrics={"seamless": bool(seamless), "gap_ms": gap_ms},
        )
    except Exception:
        pass

    _resuming_manual_ack = bool(
        isinstance(handoff_ack, dict)
        and handoff_ack.get("manualSwitch")
        and handoff_ack.get("resumedFromPause")
    )
    if (
        str(data.get("status") or "") == STATUS_HELD
        and isinstance(handoff_ack, dict)
        and not handoff_ack.get("manualSwitch")
        and str(handoff_ack.get("kind") or "") == "playing"
    ):
        return _adopt_handoff_made_before_pause(session, owner, data, handoff_ack)
    if str(data.get("status") or "") != STATUS_RUNNING and not _resuming_manual_ack:
        return False
    # Arrangement auto-apply rebuilds the CURRENT key — ignore pass-end /
    # playing-ack advances until the new WAV is stashed (clears the lock).
    lock = str(session.get("_kc_arr_key_lock") or "").strip()
    if lock:
        _log_cycle_key_write(
            session,
            trigger="pass_finished_reject_arrangement_key_lock",
            old_key=str(data.get("current_playback_key") or ""),
            new_key=lock,
            cycle_id=str(data.get("cycle_id") or ""),
            pass_id=data.get("pass_id"),
            extra={"sig": pass_signature, "seamless": seamless},
        )
        return False

    ack = handoff_ack if isinstance(handoff_ack, dict) else None
    if ack is not None:
        try:
            from backing_key_cycle_handoff import (
                log_handoff_event,
                mark_ack_consumed,
                validate_playing_ack,
            )

            ok, reason = validate_playing_ack(
                session, ack, expect_cycle_id=str(data.get("cycle_id") or "")
            )
            log_handoff_event(
                session,
                {
                    "event": "validate",
                    "ok": ok,
                    "reason": reason,
                    "ack": {
                        k: ack.get(k)
                        for k in (
                            "kind",
                            "ackId",
                            "cycleId",
                            "passId",
                            "playingKey",
                            "fromKey",
                            "gapMs",
                            "chartMs",
                            "epoch",
                            "natural",
                        )
                    },
                },
            )
            if not ok:
                # Stale-cycle leftovers from a prior Off→On must not block forever —
                # consume so the component can deliver a fresh ack.
                # settings_pending: also consume — otherwise pass-bridge kept
                # re-delivering the same natural ack and st.rerun()-starved Play.
                if reason in {"stale_cycle", "settings_pending"}:
                    try:
                        mark_ack_consumed(session, str(ack.get("ackId") or ""))
                    except Exception:
                        pass
                return False
            mark_ack_consumed(session, str(ack.get("ackId") or ""))
            try:
                from backing_key_cycle_handoff import mark_pass_id_seen

                mark_pass_id_seen(session, int(ack.get("passId") or 0))
            except Exception:
                pass
            seamless = True
            # Late ack must never force a regenerate/remount — browser is already playing.
            session["_kc_skip_audio_remount"] = True
            session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            if gap_ms is None and ack.get("gapMs") is not None:
                try:
                    gap_ms = float(ack.get("gapMs"))
                except Exception:
                    gap_ms = None
            playing = str(ack.get("playingKey") or "").strip()
            pass_id = ack.get("passId")
            from_key = str(ack.get("fromKey") or "").strip()
            if playing:
                pass_signature = (
                    f"playing::{data.get('cycle_id') or ''}::{pass_id}::{playing}"
                )
            try:
                from backing_key_cycle_handoff import log_timing_event

                log_timing_event(
                    {
                        "event": "ack_received_python",
                        "ackId": ack.get("ackId"),
                        "cycleId": ack.get("cycleId"),
                        "passId": ack.get("passId"),
                        "playingKey": playing,
                        "timing": ack.get("timing") or {},
                        "gapMs": gap_ms,
                        "chartMs": ack.get("chartMs"),
                    }
                )
            except Exception:
                pass
            # One completed browser pass → one confirm (no blind +1 past playingKey).
            sig = str(pass_signature or "").strip()
            if sig and sig == str(data.get("last_pass_signature") or ""):
                return False
            data = dict(data)
            if sig:
                data["last_pass_signature"] = sig
            _put_owner_cycle_session(session, owner, data)
            before = str(data.get("current_playback_key") or "")
            changed, after_data = _confirm_owner_cycle_to_playing_key(
                session,
                playing,
                from_key=from_key,
                pass_id=pass_id,
                manual=bool(ack.get("manualSwitch")),
                resumed=bool(ack.get("resumedFromPause")),
            )
            after = str((after_data or {}).get("current_playback_key") or before)
            if gap_ms is not None:
                mark_cycle_pass_ended_clock(session)
                mark_cycle_next_pass_playing_clock(session, gap_ms=gap_ms)
            elif changed:
                mark_cycle_pass_ended_clock(session)
                mark_cycle_next_pass_playing_clock(session, gap_ms=80)
            session["_kc_seamless_handoff"] = True
            session["_kc_skip_audio_remount"] = True
            session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
            data2 = get_owner_cycle_session(session, owner) or {}
            data2 = dict(data2)
            data2["advanced_for_wav_sig"] = str(
                session.get("_last_backing_signature") or after or playing
            )
            _put_owner_cycle_session(session, owner, data2)
            # Durably stamp the confirmed playing key immediately — do not wait
            # for a later full-session save that may still hold the prior key.
            if changed or (playing and not _keys_equivalent(before, playing)):
                try:
                    persist_key_cycle_position(session)
                except Exception:
                    pass
            final = str(
                (get_owner_cycle_session(session, owner) or {}).get("current_playback_key")
                or after
                or before
            )
            # Only force a Streamlit rerun when the temporary key actually moved.
            # Confirm-noop (already aligned) must not burn the next pass waiting on rerun.
            return bool(changed and _keys_equivalent(final, playing))
        except Exception:
            return False
    elif seamless:
        # Legacy seamless token path — still require prepared next, but do not
        # treat "prepared only" as playing without an ack.
        pass
    else:
        # Reject legacy ended/bridge clicks once this cycle has a playing-ack
        # confirm. Identity is cycleId (+ confirmed passId), not a wall-clock
        # timeout — short passes must still advance, delayed duplicates must not.
        # Exception: explicit late_prep_recover when the dual-buffer never armed
        # next (loops=2 nextReady=0) — must not stall indefinitely.
        _late_prep = str(pass_signature or "").startswith("late_prep_recover::")
        try:
            last_c = session.get("_kc_last_playing_confirm")
            if (not _late_prep) and isinstance(last_c, dict):
                conf_cycle = str(last_c.get("cycleId") or "").strip()
                cur_cycle = str(
                    data.get("cycle_id") or session.get("_kc_cycle_id") or ""
                ).strip()
                if conf_cycle and cur_cycle and conf_cycle == cur_cycle:
                    try:
                        from backing_key_cycle_handoff import LAST_PASS_ID_KEY

                        confirmed_pass = int(
                            session.get(LAST_PASS_ID_KEY)
                            or last_c.get("passId")
                            or 0
                        )
                    except Exception:
                        confirmed_pass = int(last_c.get("passId") or 0)
                    if confirmed_pass > 0:
                        _log_cycle_key_write(
                            session,
                            trigger="legacy_advance_reject_playing_ack_owns_cycle",
                            old_key=str(data.get("current_playback_key") or ""),
                            new_key="",
                            cycle_id=cur_cycle,
                            pass_id=confirmed_pass,
                            extra={
                                "confirmed_key": last_c.get("key"),
                                "sig": pass_signature,
                                "transition": (
                                    f"{conf_cycle}::{confirmed_pass}::"
                                    f"{last_c.get('key') or ''}"
                                ),
                            },
                        )
                        return False
        except Exception:
            pass

    sig = str(pass_signature or "").strip()
    # Duplicate ended/bridge clicks while next-pass regen is queued. Distinct
    # non-audio pass signatures (unit / manual sequencing) may clear the flag.
    if session.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY) and not seamless:
        last = str(data.get("last_pass_signature") or "")
        if not sig or sig == last:
            return False
        if sig.startswith("audio_ended::") and last.startswith("audio_ended::"):
            return False
        session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
    if sig and sig == str(data.get("last_pass_signature") or ""):
        return False
    # One advance per generated backing signature (duplicate audio ended → no-op).
    wav_sig = str(session.get("_last_backing_signature") or "").strip()
    if (
        wav_sig
        and wav_sig == str(data.get("advanced_for_wav_sig") or "")
        and not seamless
    ):
        return False
    data = dict(data)
    if sig:
        data["last_pass_signature"] = sig
    if wav_sig and not seamless:
        data["advanced_for_wav_sig"] = wav_sig
    _put_owner_cycle_session(session, owner, data)
    before = str(data.get("current_playback_key") or "")
    after_data = _advance_owner_cycle(
        session, force=False, queue_continue=not seamless, allow_wrap=False
    )
    after = str((after_data or {}).get("current_playback_key") or "")
    advanced = bool(after and after != before)
    if advanced:
        _log_cycle_key_write(
            session,
            trigger="legacy_pass_advance",
            old_key=before,
            new_key=after,
            cycle_id=str(data.get("cycle_id") or ""),
            pass_id=(after_data or {}).get("pass_id"),
            extra={"sig": sig, "seamless": seamless},
        )
        mark_cycle_pass_ended_clock(session)
        if gap_ms is not None:
            mark_cycle_next_pass_playing_clock(session, gap_ms=gap_ms)
        if seamless:
            # Prefer browser dual-buffer handoff (no CONTINUE_PLAY remount).
            promoted = bool(str(session.get("_last_backing_wav_path") or "").strip())
            if promoted:
                session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, None)
                session["_kc_seamless_handoff"] = True
                session["_kc_skip_audio_remount"] = True
                if gap_ms is None:
                    mark_cycle_next_pass_playing_clock(session, gap_ms=80)
            else:
                session[BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY] = True
                session.pop("_kc_seamless_handoff", None)
                session.pop("_kc_skip_audio_remount", None)
            data2 = get_owner_cycle_session(session, owner) or {}
            data2 = dict(data2)
            data2["advanced_for_wav_sig"] = str(
                session.get("_last_backing_signature") or wav_sig or after
            )
            _put_owner_cycle_session(session, owner, data2)
    return advanced


BACKING_KEY_CYCLE_PASS_QUERY = "backing_key_cycle_pass"


def maybe_consume_cycle_pass_from_query(st: Any, session: dict[str, Any]) -> bool:
    """Legacy URL-token path (kept as fallback). Prefer the parent-button bridge."""
    if not is_cycle_active(session):
        return False
    try:
        raw = st.query_params.get(BACKING_KEY_CYCLE_PASS_QUERY)
    except Exception:
        raw = None
    if raw is None:
        return False
    token = raw[0] if isinstance(raw, (list, tuple)) else raw
    token = str(token or "").strip()
    try:
        if BACKING_KEY_CYCLE_PASS_QUERY in st.query_params:
            del st.query_params[BACKING_KEY_CYCLE_PASS_QUERY]
    except Exception:
        pass
    if not token:
        return False
    return note_backing_pass_finished(session, pass_signature=f"audio_ended::{token}")


def consume_cycle_continue_play(session: dict[str, Any]) -> bool:
    """Consume one-shot autoplay-after-advance flag. False when cycle is not running."""
    if not bool(session.pop(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY, False)):
        return False
    if not is_cycle_active(session):
        return False
    data = get_owner_cycle_session(session)
    if not data or str(data.get("status") or "") != STATUS_RUNNING:
        return False
    return True


def cycle_pass_ended_js_snippet(*, pass_token: str = "") -> str:
    """Inject into the live audio ``ended`` handler to signal Python once per play.

    Uses the same parent-document button-click bridge as karaoke auto-advance
    (reliable inside ``components.html`` iframes). ``pass_token`` dedupes duplicate
    ``ended`` events in the iframe before the click.
    """
    token = str(pass_token or "").strip() or "pass"
    safe = token.replace("\\", "\\\\").replace("'", "\\'")
    label = BACKING_KEY_CYCLE_PASS_FINISHED_LABEL.replace("\\", "\\\\").replace("'", "\\'")
    return (
        "try {"
        f"  const token = '{safe}';"
        "  if (window.__backingKeyCyclePassConsumed === token) { return; }"
        "  window.__backingKeyCyclePassConsumed = token;"
        "  try { window.parent.__backingKeyCyclePassConsumed = token; } catch (e) {}"
        "  if (typeof detailEl !== 'undefined' && detailEl) {"
        "    detailEl.textContent = 'Pass complete — advancing Key Cycle…';"
        "  }"
        "  window.setTimeout(() => {"
        "    try {"
        "      const parentDoc = window.parent.document;"
        "      const buttons = parentDoc.querySelectorAll('button');"
        f"      const want = '{label}';"
        "      for (const b of buttons) {"
        "        if ((b.textContent || '').trim() === want) { b.click(); break; }"
        "      }"
        "    } catch (err) { console.warn('key-cycle pass bridge failed', err); }"
        "  }, 40);"
        "} catch (e) {}"
    )


def cycle_st_audio_ended_bridge_html(*, pass_token: str = "") -> str:
    """Tiny components.html doc: attach ``ended`` on parent ``st.audio`` → bridge click.

    Compact Backing (lead sheet closed) mounts Streamlit ``st.audio`` with no
    ``ended`` handler. The live-follow iframe bridge never runs on that path.
    This helper watches parent-document audio elements and clicks the same
    hidden ``Key cycle pass finished`` button used by the follow-along player.
    """
    token = str(pass_token or "").strip() or "pass"
    safe = token.replace("\\", "\\\\").replace("'", "\\'")
    label = BACKING_KEY_CYCLE_PASS_FINISHED_LABEL.replace("\\", "\\\\").replace("'", "\\'")
    return f"""<!DOCTYPE html><html><body><script>
(function () {{
  const token = '{safe}';
  const want = '{label}';
  function alreadyConsumed() {{
    try {{
      if (window.__backingKeyCyclePassConsumed === token) return true;
      if (window.parent && window.parent.__backingKeyCyclePassConsumed === token) return true;
    }} catch (e) {{}}
    return false;
  }}
  function markConsumed() {{
    window.__backingKeyCyclePassConsumed = token;
    try {{ window.parent.__backingKeyCyclePassConsumed = token; }} catch (e) {{}}
  }}
  function clickBridge() {{
    if (alreadyConsumed()) return;
    markConsumed();
    window.setTimeout(() => {{
      try {{
        const parentDoc = window.parent.document;
        const buttons = parentDoc.querySelectorAll('button');
        for (const b of buttons) {{
          if ((b.textContent || '').trim() === want) {{ b.click(); break; }}
        }}
      }} catch (err) {{
        console.warn('key-cycle st.audio bridge failed', err);
      }}
    }}, 40);
  }}
  function attach(audio) {{
    if (!audio || audio.__kcEndedHooked === token) return;
    audio.__kcEndedHooked = token;
    audio.addEventListener('ended', clickBridge);
    try {{
      if (audio.ended && Number(audio.duration) > 0.2) clickBridge();
    }} catch (e) {{}}
  }}
  function scan() {{
    try {{
      const parentDoc = window.parent.document;
      const seen = new Set();
      function walk(node) {{
        if (!node || seen.has(node)) return;
        seen.add(node);
        if (node.querySelectorAll) {{
          node.querySelectorAll('audio').forEach(attach);
        }}
        const children = node.children || [];
        for (const child of children) {{
          if (child.shadowRoot) walk(child.shadowRoot);
          walk(child);
        }}
      }}
      walk(parentDoc);
      parentDoc.querySelectorAll('iframe').forEach((frame) => {{
        try {{
          const doc = frame.contentDocument;
          if (doc) {{
            doc.querySelectorAll('audio').forEach(attach);
            if (doc.body) walk(doc.body);
          }}
        }} catch (e) {{}}
      }});
    }} catch (e) {{}}
  }}
  scan();
  window.setInterval(scan, 400);
}})();
</script></body></html>"""


def cycle_persistent_player_bridge_html(*, cmd_json: str) -> str:
    """Height-1 iframe: install parent dual-buffer player + push the latest command.

    The audible ``<audio>`` elements live on ``window.parent`` so Streamlit
    script reruns do not remount/stop them. On natural ``ended``, if the next
    buffer is ready, JS swaps chart+audio immediately, waits for ``play()`` to
    resolve, then writes a ``kc_handoff`` cookie (cycleId/passId/playingKey) and
    clicks the Python bridge. Prepared audio alone never advances Python.
    """
    import base64

    # Base64 avoids quote/script escaping issues inside components.html.
    b64 = base64.b64encode(str(cmd_json or "{}").encode("utf-8")).decode("ascii")
    label = BACKING_KEY_CYCLE_PASS_FINISHED_LABEL.replace("\\", "\\\\").replace("'", "\\'")
    return f"""<!DOCTYPE html><html><body><script>
(function () {{
  const CMD = JSON.parse(atob('{b64}'));
  const WANT = '{label}';
  const parentWin = window.parent;
  const parentDoc = parentWin.document;
  // The Key Cycling Pause button's action, independent of how it is decorated: its innerText also holds
  // the Material icon's ligature text ("pause" / "play_arrow"), so never compare that text exactly.
  // Key Cycling's own step controls: its Previous Key / Next Key buttons (and anything else it renders) sit in
  // its keyed transport row or carry a backing_key_cycle_* key. A label fallback below only ever takes a button
  // inside them, never any page button that happens to read "Previous" / "Next" (a PDF page turn, a melody).
  function kcOwnsStepButton(b) {{
    try {{
      return !!(b && b.closest && b.closest('[class*="st-key-kc_transport_row"],[class*="st-key-backing_key_cycle_"]'));
    }} catch (eOwn) {{ return false; }}
  }}
  function kcPauseBtnLabel(b) {{
    if (!b) return '';
    let el = b.querySelector('[data-testid="stMarkdownContainer"] p') || b.querySelector('p');
    let t = '';
    if (el) t = String(el.textContent || '');
    else {{
      t = String(b.textContent || '');
      b.querySelectorAll('[data-testid="stIconMaterial"]').forEach((ic) => {{
        t = t.replace(String(ic.textContent || ''), ' ');
      }});
    }}
    return t.replace(/\\s+/g, ' ').trim();
  }}
  function kcPauseBtnMode(b) {{
    const t = kcPauseBtnLabel(b).toLowerCase();
    if (/\\bresume\\b/.test(t)) return 'resume';
    if (/\\bpause\\b/.test(t)) return 'pause';
    return '';
  }}
  const KC_HOLDER_HIDDEN_CSS = '{KC_HOLDER_HIDDEN_CSS}';

  function ensurePlayer() {{
    let root = parentDoc.getElementById('kc-persistent-root');
    // The dual-buffer is never shown: the playbar and the card carry the key and the controls. It used to sit in
    // the page flow under the app, so a phone showed its status line ("Key cycling off") below the toolbar.
    const hideHolder = (el) => {{
      if (el) el.style.cssText = KC_HOLDER_HIDDEN_CSS;
    }};
    const rebuildBuffers = (host) => {{
      if (!host) return;
      if (!parentDoc.getElementById('kc-buf-0') || !parentDoc.getElementById('kc-buf-1')) {{
        host.innerHTML = `
        <div id="kc-persistent-meta" style="font:12px/1.35 system-ui,sans-serif;opacity:.85;margin:0 0 .25rem"></div>
        <audio id="kc-buf-0" controls preload="auto" style="width:100%;display:block"></audio>
        <audio id="kc-buf-1" preload="auto" style="display:none"></audio>
        <div id="kc-persistent-detail" style="font:11px/1.3 system-ui,sans-serif;opacity:.65;margin-top:2px"></div>`;
      }}
    }};
    if (!root) {{
      root = parentDoc.createElement('div');
      root.id = 'kc-persistent-root';
      root.setAttribute('data-testid', 'kc-persistent-root');
      hideHolder(root);
      rebuildBuffers(root);
      // Attach to body so Streamlit widget rerenders cannot drop the dual-buffer.
      try {{
        parentDoc.body.appendChild(root);
      }} catch (e) {{
        const btnAnchor = parentDoc.querySelector('[class*="st-key-backing_key_cycle_stop_btn"]')
          || parentDoc.querySelector('[class*="st-key-backing_key_cycle_advance_btn"]');
        const btnRow = btnAnchor && (
          btnAnchor.closest('[data-testid="stHorizontalBlock"]')
          || btnAnchor.parentElement
        );
        if (btnRow && btnRow.parentElement) {{
          btnRow.parentElement.insertBefore(root, btnRow.nextSibling);
        }} else {{
          parentDoc.body.appendChild(root);
        }}
      }}
    }} else {{
      hideHolder(root);
      rebuildBuffers(root);
      try {{
        if (root.parentElement !== parentDoc.body) {{
          parentDoc.body.appendChild(root);
        }}
      }} catch (e) {{}}
    }}
    // Remove legacy substitute chord-grid host if a prior build left it in the DOM.
    try {{
      const junkLive = parentDoc.getElementById('kc-chart-live');
      if (junkLive) junkLive.remove();
      const junkHost = parentDoc.getElementById('kc-full-chart-host');
      if (junkHost) junkHost.remove();
    }} catch (eJunk) {{}}
    // Do not reparent under Streamlit widget rows — those nodes are destroyed on
    // script rerun after handoff ack and would wipe the dual-buffer mid-pass.
    if (!parentWin.__kcDual) {{
      parentWin.__kcDual = {{
        active: 0,
        playingUrl: '',
        nextUrl: '',
        nextSounding: '',
        followingUrl: '',
        followingSounding: '',
        aheadUrl: '',
        aheadSounding: '',
        currentChartHtml: '',
        nextChartHtml: '',
        followingChartHtml: '',
        aheadChartHtml: '',
        nextBufferReadyAt: null,
        nextBufferReadyState: 0,
        nextBufferReadyUrl: '',
        passToken: '',
        cycleId: '',
        passId: 0,
        epoch: -1,
        playGen: 0,
        endedAt: 0,
        chartMs: null,
        swapping: false,
        ending: false,
        enabled: false,
        userPaused: false,
      }};
    }}
    const state = parentWin.__kcDual;
    if (state.userPaused == null) {{
      try {{
        state.userPaused = parentWin.sessionStorage.getItem('kc_user_paused') === '1';
      }} catch (eUP) {{ state.userPaused = false; }}
    }}
    if (state.followingUrl == null) state.followingUrl = '';
    if (state.followingSounding == null) state.followingSounding = '';
    if (state.followingChartHtml == null) state.followingChartHtml = '';
    if (state.aheadUrl == null) state.aheadUrl = '';
    if (state.aheadSounding == null) state.aheadSounding = '';
    if (state.aheadChartHtml == null) state.aheadChartHtml = '';
    if (state.nextBufferReadyAt == null) state.nextBufferReadyAt = null;
    if (state.nextBufferReadyState == null) state.nextBufferReadyState = 0;
    if (state.nextBufferReadyUrl == null) state.nextBufferReadyUrl = '';

    function activeAudio() {{
      const doc = parentWin.document;
      return doc.getElementById(state.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
    }}
    function idleAudio() {{
      const doc = parentWin.document;
      return doc.getElementById(state.active === 0 ? 'kc-buf-1' : 'kc-buf-0');
    }}
    function urlsMatch(el, want) {{
      if (!el || !want) return false;
      const attr = el.getAttribute('data-kc-url') || '';
      if (attr === want) return true;
      // Chromium keeps the old URL in currentSrc after removeAttribute('src') + load(),
      // so a source-less (torn-down) buffer must never count as holding the WAV.
      if (!el.getAttribute('src')) return false;
      const src = el.currentSrc || el.src || '';
      if (!src) return false;
      try {{
        const abs = new URL(want, parentWin.document.baseURI).href;
        return src === abs || src.indexOf(want) !== -1;
      }} catch (e) {{
        return src.indexOf(want) !== -1;
      }}
    }}
    // The key a take was rendered for, from Python's URL -> key map ('' when the
    // map does not know the source). data-kc-sounding is only a label: stamped
    // on a buffer that still held another key's take, it switched Next to that
    // take (Bb audio under a B label, its Lead Sheet and Python refusing it).
    function kcUrlOwner(el) {{
      try {{
        if (!el) return '';
        const map = parentWin.__kcUrlToKey || {{}};
        const src = el.getAttribute('src') ? String(el.currentSrc || el.src || el.getAttribute('src') || '') : '';
        const u = src || String(el.getAttribute('data-kc-url') || '');
        if (!u) return '';
        for (const [k, v] of Object.entries(map)) {{
          if (k && v && (u === k || u.indexOf(k) !== -1)) return String(v).trim();
        }}
      }} catch (eOw) {{}}
      return '';
    }}
    function kcUrlKeyOf(u) {{
      try {{
        const url = String(u || '');
        if (!url) return '';
        const map = parentWin.__kcUrlToKey || {{}};
        for (const [k, v] of Object.entries(map)) {{
          if (k && v && (url === k || url.indexOf(k) !== -1 || k.indexOf(url) !== -1)) return String(v).trim();
        }}
      }} catch (eOk) {{}}
      return '';
    }}
    function kcTakeIsKey(el, key) {{
      const owner = kcUrlOwner(el);
      return !owner || owner === String(key || '').trim();
    }}
    function cancelPendingPlays() {{
      state.playGen = Number(state.playGen || 0) + 1;
    }}
    // The other Key Cycling buffer stays silent while ``act`` resumes: muted. It is not paused: a muted warm-up of the
    // next take (how it is decoded ahead) may run on, and the one-audible-take sweep handles anything else.
    function kcKeepOthersMuted(act) {{
      try {{
        ['kc-buf-0', 'kc-buf-1'].forEach((id) => {{
          const el = parentDoc.getElementById(id);
          if (!el || el === act) return;
          try {{ el.muted = true; }} catch (eM) {{}}
        }});
      }} catch (eAll) {{}}
    }}
    // The take the musician is waiting for, which the active element does not hold yet: the key a
    // Previous / Next moved to while the server prepares it ("cold"), or a new take whose start was
    // held by a later Pause. Browser traces 2026-11-17 (390 px, seq390_3 / seq390_11): the silence
    // of that wait was taken for a Pause, so the musician's own Pause resumed the old key; and
    // Resume un-paused the take that was left. While one is pending its silence is not a Pause,
    // and Resume plays it, never the old take. ``url`` is empty until the server has named it.
    function kcPendingTake() {{
      try {{
        const p = parentWin.__kcPendingTake;
        if (!p || !p.key) return null;
        if (p.cycleId && state.cycleId && String(p.cycleId) !== String(state.cycleId)) return null;
        // A newer Previous / Next replaced it.
        if (p.navSeq && parentWin.__kcNav && Number(parentWin.__kcNav.seq || 0) !== Number(p.navSeq)) return null;
        return p;
      }} catch (ePt) {{ return null; }}
    }}
    function kcSetPendingTake(key, url, navSeq, why) {{
      try {{
        parentWin.__kcPendingTake = {{
          key: String(key || '').trim(), url: String(url || '').trim(), navSeq: Number(navSeq || 0),
          cycleId: String(state.cycleId || ''), at: Date.now(), why: String(why || ''),
        }};
      }} catch (eSpt) {{}}
    }}
    // While a Next / Previous waits for its take, the console says so, and keeps naming the key that sounds
    // (user, 2026-12-11: "show the requested key as Preparing, but continue displaying the actual sounding key").
    // Painted from the player's own tick, so a rerun that re-renders the console cannot lose it.
    function kcPaintPreparing() {{
      try {{
        const bar = parentDoc.querySelector('.ui-key-cycle-playbar.kc-console');
        if (!bar) return;
        const pt = kcPendingTake();
        const act = activeAudio();
        const cur = act ? String(act.getAttribute('data-kc-sounding') || '').trim() : '';
        const want = (pt && pt.why === 'cold_nav' && pt.key && pt.key !== cur) ? pt.key : '';
        let note = bar.querySelector('.kc-preparing-note');
        if (!want) {{ if (note) note.remove(); return; }}
        const seq = String(bar.getAttribute('data-seq') || '').split(',').map((k) => k.trim());
        let labs = [];
        try {{ labs = JSON.parse(bar.getAttribute('data-kc-labels') || '[]'); }} catch (eJ) {{ labs = []; }}
        const label = (k) => {{ const i = seq.indexOf(k); return (i >= 0 && labs[i]) ? String(labs[i]) : k; }};
        const playing = !!(act && !act.paused && !act.ended);
        const text = 'Preparing ' + label(want) + '…' + (playing && cur ? ' ' + label(cur) + ' plays until it is ready.' : '');
        if (!note) {{
          note = parentDoc.createElement('div');
          note.className = 'kc-console-note kc-preparing-note';
          note.setAttribute('role', 'status');
          note.setAttribute('aria-live', 'polite');
          note.setAttribute('data-kc-preparing', want);
          bar.appendChild(note);
        }}
        if (note.getAttribute('data-kc-preparing') !== want) note.setAttribute('data-kc-preparing', want);
        if (note.textContent !== text) note.textContent = text;
      }} catch (ePp) {{}}
    }}
    function kcClearPendingTake() {{
      try {{ if (parentWin.__kcPendingTake) parentWin.__kcPendingTake = null; }} catch (eCpt) {{}}
    }}
    parentWin.__kcPendingTakeNow = kcPendingTake;
    // Prefer parent-realm scheduler (installed by boot script). Iframe timers die
    // when Streamlit destroys the components.html frame.
    function kcSched(fn, ms) {{
      try {{
        if (typeof parentWin.__kcSched === 'function') return parentWin.__kcSched(fn, ms);
      }} catch (e) {{}}
      try {{ return parentWin.setTimeout(fn, ms); }} catch (e2) {{ return -1; }}
    }}
    // Parent-realm clock only — iframe performance.now() resets on Streamlit
    // remounts and must never mix into end→playing gaps.
    function kcNow() {{
      try {{ return parentWin.performance.now(); }} catch (e) {{ return performance.now(); }}
    }}
    function markBufferReady(el, role) {{
      if (!el) return;
      const url = el.getAttribute('data-kc-url') || '';
      const apply = () => {{
        const readyAt = kcNow();
        const rs = Number(el.readyState || 0);
        if (role === 'next') {{
          state.nextBufferReadyAt = readyAt;
          state.nextBufferReadyState = rs;
          state.nextBufferReadyUrl = url;
        }}
        try {{
          parentWin.__kcBufferReadyLog = parentWin.__kcBufferReadyLog || [];
          parentWin.__kcBufferReadyLog.push({{
            t: readyAt,
            role: role,
            url: String(url).slice(-48),
            readyState: rs,
            sounding: el.getAttribute('data-kc-sounding') || '',
          }});
        }} catch (e) {{}}
      }};
      if (Number(el.readyState || 0) >= 3) {{
        apply();
        return;
      }}
      const onThru = () => {{ apply(); }};
      try {{
        el.addEventListener('canplaythrough', onThru, {{ once: true }});
        el.addEventListener('canplay', () => {{
          if (Number(el.readyState || 0) >= 3) apply();
        }}, {{ once: true }});
      }} catch (e) {{}}
    }}
    // Silence a Key Cycling element that is not the take the musician hears: no autoplay, paused, muted. Never the
    // active buffer, and never the element a Next / Previous still in flight is starting (it unmutes it itself).
    function kcQuietPrepared(el, why) {{
      try {{
        if (!el || el === activeAudio()) return false;
        try {{
          if (el === parentWin.__kcNavOwnerEl && typeof parentWin.__kcNavPending === 'function'
              && parentWin.__kcNavPending()) return false;
        }} catch (eOw) {{}}
        const wasAudible = !el.paused && !el.ended && !el.muted && Number(el.volume || 0) > 0.01;
        el.autoplay = false;
        if (el.hasAttribute('autoplay')) el.removeAttribute('autoplay');
        if (!el.paused) {{ try {{ el.pause(); }} catch (eP) {{}} }}
        el.muted = true;
        if (wasAudible) {{
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'stray_take_silenced', why: String(why || ''), id: el.id,
              key: String(el.getAttribute('data-kc-sounding') || ''), at: Number(el.currentTime || 0) }});
          }} catch (eD) {{}}
        }}
        return wasAudible;
      }} catch (e) {{ return false; }}
    }}
    function armIdleFromUrl(el, url, sounding, role) {{
      if (!el || !url) return;
      // A take another key owns is never labelled as this key (Ab's take once
      // played under B after a rapid Next x3).
      if (sounding && kcUrlKeyOf(url) && kcUrlKeyOf(url) !== String(sounding).trim()) return;
      el.setAttribute('data-kc-url', url);
      if (sounding) el.setAttribute('data-kc-sounding', sounding);
      el.preload = 'auto';
      // load()/src change on a previously-ended buffer can re-fire `ended`.
      // Preload must never count as a pass completion.
      try {{ el.__kcIgnoreEndedUntil = kcNow() + 4000; }} catch (e0) {{}}
      // A take that is being prepared never sounds. An element that once played keeps the autoplay and unmute it
      // was given then (play retry, kick, handoff); after the id swap it lives on as kc-prep-* / kc-park-*, and the
      // load() below made the browser start it by itself: the next key from 0:00 at full volume over the sounding
      // one, 9-15 s after a press, no play() call (cloud traces 2026-12-10, both trees, 19 of 19 overlaps).
      kcQuietPrepared(el, 'arm');
      if (el.getAttribute('src') !== url && el.src !== url) {{
        el.src = url;
        try {{ el.load(); }} catch (e) {{}}
      }}
      markBufferReady(el, role || 'next');
      // Preload never changes the current sounding key / highlight.
    }}
    function prepAudio(role) {{
      const id = 'kc-prep-' + role;
      let el = parentDoc.getElementById(id);
      if (el) return el;
      el = parentDoc.createElement('audio');
      el.id = id;
      el.preload = 'auto';
      el.setAttribute('data-kc-prep', role);
      el.style.cssText = 'display:none';
      const root = parentDoc.getElementById('kc-persistent-root') || parentDoc.body;
      try {{ root.appendChild(el); }} catch (eA) {{
        try {{ parentDoc.body.appendChild(el); }} catch (eB) {{}}
      }}
      return el;
    }}
    function ensureDecoded(url, sounding, role) {{
      url = String(url || '');
      sounding = String(sounding || '');
      if (!url || !sounding || !kcUrlIsLive(url)) return;
      const ids = ['kc-buf-0', 'kc-buf-1', 'kc-prep-next', 'kc-prep-prev', 'kc-prep-follow'];
      for (let i = 0; i < ids.length; i++) {{
        const a = parentDoc.getElementById(ids[i]);
        if (a && urlsMatch(a, url)) {{
          if (!a.getAttribute('data-kc-sounding')) a.setAttribute('data-kc-sounding', sounding);
          const rs = Number(a.readyState || 0);
          const ns = Number(a.networkState || 0);
          // A matching element that never fetched (or failed) must be retried.
          // Leaving it at HAVE_NOTHING made the +3 key look like a cold miss.
          if (rs < 2 && (a.error || ns === 0 || ns === 3)) {{
            try {{ a.load(); }} catch (eL) {{}}
          }}
          return;
        }}
      }}
      const slot = prepAudio(role);
      const live = activeAudio();
      if (!slot || (live && slot === live)) return;
      armIdleFromUrl(slot, url, sounding, role);
    }}
    function parkAudio(sounding) {{
      const safe = String(sounding || '').replace(/[^A-Za-z0-9]/g, '') || 'x';
      const id = 'kc-park-' + safe;
      let el = parentDoc.getElementById(id);
      if (el) return el;
      el = parentDoc.createElement('audio');
      el.id = id;
      el.preload = 'auto';
      el.setAttribute('data-kc-park', sounding);
      el.style.cssText = 'display:none';
      const root = parentDoc.getElementById('kc-persistent-root') || parentDoc.body;
      try {{ root.appendChild(el); }} catch (eA) {{
        try {{ parentDoc.body.appendChild(el); }} catch (eB) {{}}
      }}
      return el;
    }}
    function parkKey(url, sounding) {{
      url = String(url || '');
      sounding = String(sounding || '');
      if (!url || !sounding || !kcUrlIsLive(url)) return;
      const live = activeAudio();
      const all = [...parentDoc.querySelectorAll('audio')];
      for (let i = 0; i < all.length; i++) {{
        const a = all[i];
        if (!a || a === live) continue;
        if (!urlsMatch(a, url)) continue;
        if (Number(a.currentTime || 0) < 1.25) return;
      }}
      const slot = parkAudio(sounding);
      if (!slot || slot === live) return;
      if (!urlsMatch(slot, url)) armIdleFromUrl(slot, url, sounding, 'park');
    }}
    function ensureNeighborDecode() {{
      try {{
        if (state._kcReArmIdle && state.nextUrl) {{
          // After a band change: point the idle buffer at the new next take now, so the handoff stays warm.
          const idleR = idleAudio();
          if (idleR && idleR !== activeAudio() && idleR.paused) {{
            armIdleFromUrl(idleR, state.nextUrl, state.nextSounding, 'next');
            state._kcReArmIdle = false;
          }}
        }}
        ensureDecoded(state.nextUrl, state.nextSounding, 'next');
        ensureDecoded(state.prevUrl, state.prevSounding, 'prev');
        ensureDecoded(state.followingUrl, state.followingSounding, 'follow');
        ensureDecoded(state.aheadUrl, state.aheadSounding, 'ahead');
        parkKey(state.nextUrl, state.nextSounding);
        parkKey(state.prevUrl, state.prevSounding);
        parkKey(state.followingUrl, state.followingSounding);
        parkKey(state.aheadUrl, state.aheadSounding);
        parkKey(state.playingUrl, parentWin.__kcLastSounding);
      }} catch (eN) {{}}
    }}
    // Backing instruments changed while cycling (owner 2026-12-13): the server drops every take prepared for the old
    // band (discard_prepared_neighbors) and raises bandGen. The page forgets its own old-band takes too, so the end of
    // this pass waits for the new take (late-take wait) instead of playing the old arrangement, and Previous / Next
    // cannot pick an old-band take by its key or address. Only a new bandGen drops anything: a command that simply has
    // no next yet (sent before the next key is ready) says nothing about the band. Counted per cycle, so a new cycle
    // (or a restarted server) starts afresh. Checked for EVERY command (applyCmd), not only those whose neighbours
    // are read (browser run kcfix5: Next played an old-band take the neighbour path had not yet dropped).
    function noteBandGen(cmd) {{
      if (!cmd || cmd.bandGen === undefined || cmd.bandGen === null) return true;
      const bandCycle = String(cmd.cycleId || '');
      const bandGen = Number(cmd.bandGen || 0);
      const seen = parentWin.__kcBandSeenByCycle = parentWin.__kcBandSeenByCycle || {{}};
      const known = Object.prototype.hasOwnProperty.call(seen, bandCycle);
      if (known && bandGen < seen[bandCycle]) return false;  // sent before the band changed: its takes are old-band
      if (known && bandGen > seen[bandCycle]) forgetOldBandNeighbors(bandGen);
      seen[bandCycle] = known ? Math.max(bandGen, seen[bandCycle]) : bandGen;
      return true;
    }}
    function forgetOldBandNeighbors(gen) {{
      try {{
        parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
        parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'band_changed_neighbors_dropped', gen: gen,
          next: String(state.nextSounding || ''), following: String(state.followingSounding || ''),
          ahead: String(state.aheadSounding || ''), prev: String(state.prevSounding || '') }});
      }} catch (eDg) {{}}
      [['nextUrl', 'nextSounding'], ['followingUrl', 'followingSounding'], ['aheadUrl', 'aheadSounding'],
       ['prevUrl', 'prevSounding']].forEach((p) => {{ state[p[0]] = ''; state[p[1]] = ''; }});
      try {{
        const act = activeAudio();
        const actUrl = act ? String(act.getAttribute('data-kc-url') || act.getAttribute('src') || '') : '';
        // The address -> key map named old-band takes too (Previous / Next fall back to it): keep only the take
        // sounding now; the commands that follow map the new ones.
        const map = parentWin.__kcUrlToKey || {{}};
        const kept = {{}};
        Object.keys(map).forEach((u) => {{ if (actUrl && (u === actUrl || actUrl.indexOf(u) !== -1 || u.indexOf(actUrl) !== -1)) kept[u] = map[u]; }});
        parentWin.__kcUrlToKey = kept;
        // A Previous / Next still waiting (cold_nav) may already hold a take adopted before the change; Resume
        // would play that old-band take. Only its address goes: key, navSeq and why stay, so the keep-old-key wait
        // goes on and Resume waits for the new take (KC review 12-13).
        const pendB = kcPendingTake();
        if (pendB && pendB.url && !(actUrl && (pendB.url === actUrl || actUrl.indexOf(pendB.url) !== -1
            || pendB.url.indexOf(actUrl) !== -1))) {{
          pendB.url = '';
        }}
        parentDoc.querySelectorAll('audio[id^="kc-park-"], audio[id^="kc-prep-"]').forEach((el) => {{
          if (!el || el === act) return;
          if (!el.paused && !el.muted) return;  // audible: not a waiting take
          retireKcElement(el, true);
        }});
        // The idle playback buffer is never reloaded here: load() on a finished buffer can fire 'ended', which the
        // page reads as the end of the pass (kcfix5: F# jumped to G mid-take, the server stayed on F#). Its labels
        // go, so nothing picks it by key or address, and it is armed again with the new next take (ensureNeighborDecode).
        parentDoc.querySelectorAll('audio[id^="kc-buf-"]').forEach((el) => {{
          if (!el || el === act || !el.paused) return;  // the sounding take, or a warm start already under way
          el.removeAttribute('data-kc-url');
          el.removeAttribute('data-kc-sounding');
          state._kcWarmStarted = false;
          state._kcReArmIdle = true;
        }});
      }} catch (eRt) {{}}
    }}
    function noteCmdNeighbors(cmd) {{
      try {{
        if (!cmd) return;
        if (!noteBandGen(cmd)) return;
        parentWin.__kcUrlToKey = parentWin.__kcUrlToKey || {{}};
        parentWin.__kcChartByKey = parentWin.__kcChartByKey || {{}};
        // The current key's own take too (its chart is not mapped: the sheet
        // shows Python's own render of it; see __kcNavOrigin).
        if (cmd.sounding && cmd.currentUrl) {{
          parentWin.__kcUrlToKey[String(cmd.currentUrl)] = String(cmd.sounding);
        }}
        // Charts name their key, so every one Python sends can be kept: the
        // current key's, and Previous / Next targets (Next from the last key
        // wraps to the first, which is not a prefetch neighbour).
        const keepChart = (k, html) => {{
          const kk = String(k || '').trim();
          if (!kk || !html) return;
          const owner = chartKeyOfHtml(html);
          if (owner && owner !== kk) return;
          parentWin.__kcChartByKey[kk] = String(html);
        }};
        keepChart(cmd.sounding, cmd.currentChartHtml);
        if (cmd.stepCharts && typeof cmd.stepCharts === 'object') {{
          Object.keys(cmd.stepCharts).forEach((k) => keepChart(k, cmd.stepCharts[k]));
        }}
        // A server one confirmation behind (KC-F1) names the key the page is already
        // playing as "next". Arming that made the end-of-take check refuse the real next
        // key (browser trace 2026-11-14: playing Dm, expected Gm, armed Dm) and the cycle
        // replayed or stepped back. Then the server's "following" key is the page's next.
        let pageCurN = '';
        let pageCurEnded = false;
        try {{
          const actN = activeAudio();
          if (actN && String(actN.currentSrc || actN.src || '').trim()) pageCurN = String(actN.getAttribute('data-kc-sounding') || '');
          const durN = actN ? Number(actN.duration || 0) : 0;
          pageCurEnded = !!(actN && (actN.ended || (durN > 0 && Number(actN.currentTime || 0) >= durN)));
        }} catch (eCurN) {{ pageCurN = ''; }}
        // The mirror case: a server one key AHEAD. A take that ended inside a Pause holds the
        // server at the start of the next key (the boundary rule) while the page's active take is
        // still the finished one. The server's current take is then the page's next, and its
        // "next" the one after. Arming the server's "next" made the end-of-take check refuse it
        // and drop it, so nothing was prepared after the Resume; the late Resume answer then
        // loaded it cold (browser trace 2026-11-15: Gm ended in the Pause, Cm resumed, Fm silent).
        // Only when the page stays where it is (no restart / forced play moving it to that take).
        const expectN = pageCurN ? expectedNextInSequence(pageCurN) : '';
        if (pageCurN && pageCurEnded && expectN && cmd.currentUrl && String(cmd.sounding || '') === expectN
            && !cmd.restart && !cmd.forcePlay
            && (!cmd.cycleId || !state.cycleId || String(cmd.cycleId) === String(state.cycleId))) {{
          parentWin.__kcUrlToKey[String(cmd.currentUrl)] = expectN;
          state.nextUrl = String(cmd.currentUrl);
          state.nextSounding = expectN;
          if (cmd.currentChartHtml) parentWin.__kcChartByKey[expectN] = String(cmd.currentChartHtml);
          const fKey = String(cmd.nextSounding || '');
          if (cmd.nextUrl && fKey && fKey !== expectN && fKey !== pageCurN) {{
            parentWin.__kcUrlToKey[String(cmd.nextUrl)] = fKey;
            state.followingUrl = String(cmd.nextUrl);
            state.followingSounding = fKey;
            state.followingChartHtml = String(cmd.nextChartHtml || '');
            const aKey = String(cmd.followingSounding || '');
            if (cmd.followingUrl && aKey && aKey !== fKey && aKey !== expectN) {{
              parentWin.__kcUrlToKey[String(cmd.followingUrl)] = aKey;
              state.aheadUrl = String(cmd.followingUrl);
              state.aheadSounding = aKey;
              state.aheadChartHtml = String(cmd.followingChartHtml || '');
            }}
          }}
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'neighbors_server_one_ahead', page: pageCurN,
              next: expectN, following: String(state.followingSounding || ''), ahead: String(state.aheadSounding || '') }});
          }} catch (eD1) {{}}
          if (cmd.prevUrl && cmd.prevSounding) {{
            parentWin.__kcUrlToKey[String(cmd.prevUrl)] = String(cmd.prevSounding);
          }}
          if (Array.isArray(cmd.liveUrls)) {{
            parentWin.__kcLiveUrls = cmd.liveUrls.map((u) => String(u || '')).filter(Boolean);
            retireUnlistedParked();
          }}
          ensureNeighborDecode();
          return;
        }}
        if (pageCurN && cmd.nextSounding && String(cmd.nextSounding) === pageCurN
            && String(cmd.sounding || '') !== pageCurN) {{
          if (cmd.followingUrl && cmd.followingSounding && String(cmd.followingSounding) !== pageCurN) {{
            parentWin.__kcUrlToKey[String(cmd.followingUrl)] = String(cmd.followingSounding);
            state.nextUrl = String(cmd.followingUrl);
            state.nextSounding = String(cmd.followingSounding);
          }}
        }} else if (cmd.nextUrl && cmd.nextSounding && String(cmd.nextSounding) !== String(cmd.sounding || '')) {{
          parentWin.__kcUrlToKey[String(cmd.nextUrl)] = String(cmd.nextSounding);
          state.nextUrl = String(cmd.nextUrl);
          state.nextSounding = String(cmd.nextSounding);
          if (cmd.nextChartHtml) {{
            parentWin.__kcChartByKey[String(cmd.nextSounding)] = String(cmd.nextChartHtml);
          }}
        }}
        if (cmd.prevUrl && cmd.prevSounding) {{
          parentWin.__kcUrlToKey[String(cmd.prevUrl)] = String(cmd.prevSounding);
          state.prevUrl = String(cmd.prevUrl);
          state.prevSounding = String(cmd.prevSounding);
          if (cmd.prevChartHtml) {{
            parentWin.__kcChartByKey[String(cmd.prevSounding)] = String(cmd.prevChartHtml);
          }}
        }}
        if (cmd.followingUrl && cmd.followingSounding
            && String(cmd.followingSounding) === String(state.nextSounding || '')
            && String(cmd.nextSounding || '') === pageCurN) {{
          // Shifted one step above (server one behind): the take after next is "ahead".
          if (cmd.aheadUrl && cmd.aheadSounding) {{
            state.followingUrl = String(cmd.aheadUrl);
            state.followingSounding = String(cmd.aheadSounding);
          }}
        }} else if (cmd.followingUrl && cmd.followingSounding) {{
          parentWin.__kcUrlToKey[String(cmd.followingUrl)] = String(cmd.followingSounding);
          state.followingUrl = String(cmd.followingUrl);
          state.followingSounding = String(cmd.followingSounding);
          if (cmd.followingChartHtml) {{
            parentWin.__kcChartByKey[String(cmd.followingSounding)] = String(cmd.followingChartHtml);
          }}
        }}
        if (cmd.aheadUrl && cmd.aheadSounding) {{
          parentWin.__kcUrlToKey[String(cmd.aheadUrl)] = String(cmd.aheadSounding);
          state.aheadUrl = String(cmd.aheadUrl);
          state.aheadSounding = String(cmd.aheadSounding);
          if (cmd.aheadChartHtml) {{
            parentWin.__kcChartByKey[String(cmd.aheadSounding)] = String(cmd.aheadChartHtml);
          }}
        }}
        if (Array.isArray(cmd.liveUrls)) {{
          parentWin.__kcLiveUrls = cmd.liveUrls.map((u) => String(u || '')).filter(Boolean);
          retireUnlistedParked();
        }}
        ensureNeighborDecode();
      }} catch (eNote) {{}}
    }}
    function retireKcElement(el, remove) {{
      if (!el) return;
      try {{ el.pause(); }} catch (eP) {{}}
      try {{
        el.removeAttribute('src');
        el.removeAttribute('data-kc-url');
        el.removeAttribute('data-kc-sounding');
        el.load();
      }} catch (eS) {{}}
      if (remove) {{ try {{ el.remove(); }} catch (eR) {{}} }}
    }}
    function retireAllKcElements() {{
      try {{
        parentWin.document.querySelectorAll('audio[id^="kc-"], audio[data-kc-park], audio[data-kc-prep]')
          .forEach((el) => {{
            const keep = el.id === 'kc-buf-0' || el.id === 'kc-buf-1';
            retireKcElement(el, !keep);
          }});
      }} catch (eAll) {{}}
      try {{ parentWin.__kcUrlToKey = {{}}; }} catch (eMap) {{}}
      try {{ parentWin.__kcLiveUrls = null; }} catch (eLive) {{}}
      // The cycle's chord timelines retire with it. The lead sheet still
      // followed __kcFollowTimeline whenever __kcLastSounding was set, so after
      // Off it kept labelling the saved-key audio with the last cycle key.
      try {{ parentWin.__kcLastSounding = ''; }} catch (eLs) {{}}
      try {{ parentWin.__kcFollowTimeline = []; }} catch (eFt) {{}}
      try {{ parentWin.__kcTimelineByKey = {{}}; }} catch (eTk) {{}}
      try {{ parentWin.__kcFollowAwaitingKey = ''; }} catch (eAw) {{}}
      try {{ parentWin.__kcFollowForceTime = null; }} catch (eFf) {{}}
    }}
    // The server lists every take it still keeps on disk (liveUrls). A parked
    // or prepared element holding anything else is retired: the server deletes
    // unlisted takes after a short grace, so a later play would 404.
    function kcUrlIsLive(url) {{
      const live = parentWin.__kcLiveUrls;
      if (!Array.isArray(live)) return true;
      url = String(url || '');
      return !!url && live.some((u) => u === url || url.indexOf(u) !== -1 || u.indexOf(url) !== -1);
    }}
    function retireUnlistedParked() {{
      const live = parentWin.__kcLiveUrls;
      if (!Array.isArray(live) || !live.length) return;
      const act = activeAudio();
      parentDoc.querySelectorAll('audio[id^="kc-park-"], audio[id^="kc-prep-"]').forEach((el) => {{
        if (!el || el === act || !el.paused) return;
        if (live.some((u) => urlsMatch(el, u))) return;
        if (!el.getAttribute('src') && !el.getAttribute('data-kc-url')) return;
        retireKcElement(el, true);
      }});
    }}
    function teardownKeyCycleWatchers() {{
      try {{
        if (typeof parentWin.__kcTeardownKeyCycleWatchers === 'function') {{
          parentWin.__kcTeardownKeyCycleWatchers();
          return;
        }}
      }} catch (e) {{}}
      try {{
        if (parentWin.__kcEndedWatch) {{
          parentWin.clearInterval(parentWin.__kcEndedWatch);
          parentWin.__kcEndedWatch = null;
        }}
        parentWin.__kcEndedWatchInstalled = false;
        parentWin.__kcOnEnded = null;
        ['kc-buf-0', 'kc-buf-1'].forEach((id) => {{
          const a = parentWin.document.getElementById(id);
          if (!a) return;
          if (a.__kcEndedHandler) {{
            try {{ a.removeEventListener('ended', a.__kcEndedHandler); }} catch (e2) {{}}
            a.__kcEndedHandler = null;
          }}
          a.__kcEndedListener = false;
          a.__kcEndedHook = false;
        }});
      }} catch (e) {{}}
    }}
    function ensureKeyCycleWatchers() {{
      // Durable parent-realm interval + scheduler. Survives bridge iframe death.
      // Always (re)attach buffer ended listeners — buffers may not exist on first boot.
      try {{
        if (typeof parentWin.__kcAttachEndedListeners === 'function') {{
          parentWin.__kcAttachEndedListeners();
        }}
      }} catch (e) {{}}
      // If an old watcher lacks parent finish / swap-play, tear it down and reinstall.
      try {{
        const needReinstall = (
          parentWin.__kcEndedWatch
          && (
            typeof parentWin.__kcFinishPendingHandoff !== 'function'
            || parentWin.__kcWatchVersion !== 33
          )
        );
        if (needReinstall) {{
          if (typeof parentWin.__kcTeardownKeyCycleWatchers === 'function') {{
            parentWin.__kcTeardownKeyCycleWatchers();
          }} else if (parentWin.__kcEndedWatch) {{
            parentWin.clearInterval(parentWin.__kcEndedWatch);
            parentWin.__kcEndedWatch = null;
            parentWin.__kcEndedWatchInstalled = false;
          }}
        }}
      }} catch (e) {{}}
      if (parentWin.__kcEndedWatchInstalled && parentWin.__kcEndedWatch
          && typeof parentWin.__kcFinishPendingHandoff === 'function'
          && parentWin.__kcWatchVersion === 33) return;
      try {{
        const boot = parentDoc.createElement('script');
        boot.textContent = `
(function(){{
  if (!window.__kcSched) {{
    window.__kcSched = function(fn, ms) {{ return window.setTimeout(fn, ms); }};
  }}
  // Ensure kc-buf play() rejects are retried from the parent realm.
  try {{
    var proto = window.HTMLMediaElement && window.HTMLMediaElement.prototype;
    if (proto && !proto.__kcPlayRetryPatched) {{
      var rawPlay = proto.play;
      proto.play = function() {{
        var el = this;
        var p = rawPlay.apply(el, arguments);
        if (p && p.then && el && String(el.id || '').indexOf('kc-buf') === 0) {{
          p.catch(function(err) {{
            try {{
              window.__kcPlayDiag = window.__kcPlayDiag || [];
              window.__kcPlayDiag.push({{
                t: performance.now(),
                ev: 'play_reject',
                id: el.id,
                name: err && err.name,
                message: err && err.message,
              }});
            }} catch (e) {{}}
            // An AbortError is a deliberate interrupt -- pause() or a new load
            // from Stop, Pause, a superseded Previous / Next or the one-owner
            // check. Retrying it restarted exactly the takes those had stopped
            // (a stray neighbour key sounding for minutes). Only a refused
            // start is retried, and only while the transport is playing and no
            // navigation owns another element.
            if (err && err.name === 'AbortError') return;
            window.__kcSched(function() {{
              try {{
                var ts = window.__backingTransportState;
                if (ts && ts.transport && ts.transport !== 'playing') return;
                // The musician's hold (Pause / Stop) is the page's own and immediate;
                // the server's transport state above confirms it seconds later.
                var dual = window.__kcDual;
                if (dual && dual.userPaused) return;
                try {{ if (window.sessionStorage.getItem('kc_user_paused') === '1') return; }} catch (eUp) {{}}
                var owner = window.__kcNavOwnerEl;
                if (typeof window.__kcNavPending === 'function' && window.__kcNavPending() && owner && owner !== el) return;
                el.muted = false;
                el.autoplay = true;
                var p2 = rawPlay.apply(el, []);
                if (p2 && p2.catch) p2.catch(function(){{}});
              }} catch (e2) {{}}
            }}, 120);
          }});
        }}
        return p;
      }};
      proto.__kcPlayRetryPatched = true;
    }}
  }} catch (e) {{}}
  window.__kcAttachEndedListeners = function() {{
    ['kc-buf-0','kc-buf-1'].forEach(function(id) {{
      var a = window.document.getElementById(id);
      if (!a || a.__kcParentEndedListener) return;
      a.__kcEndedHandler = function(ev) {{
        try {{
          var st = window.__kcDual;
          if (!st || !st.enabled) return;
          // Ignore ended on the idle/previous buffer after a flip.
          var activeId = st.active === 1 ? 'kc-buf-1' : 'kc-buf-0';
          var target = (ev && ev.target) || a;
          if (target && target.id && target.id !== activeId) return;
          if (target && Number(target.__kcIgnoreEndedUntil || 0) > performance.now()) return;
          if (typeof window.__kcOnEnded === 'function') window.__kcOnEnded();
        }} catch (e) {{}}
      }};
      a.addEventListener('ended', a.__kcEndedHandler);
      a.__kcParentEndedListener = true;
      a.__kcEndedListener = true;
      a.__kcEndedHook = true;
    }});
  }};
  window.__kcTeardownKeyCycleWatchers = function() {{
    try {{
      if (window.__kcEndedWatch) {{
        window.clearInterval(window.__kcEndedWatch);
        window.__kcEndedWatch = null;
      }}
      window.__kcEndedWatchInstalled = false;
      window.__kcOnEnded = null;
      window.__kcFinishPendingHandoff = null;
      if (window.__kcDual) {{
        window.__kcDual.pendingHandoff = null;
        window.__kcDual.swapping = false;
        window.__kcDual.ending = false;
      }}
      ['kc-buf-0','kc-buf-1'].forEach(function(id) {{
        var a = window.document.getElementById(id);
        if (!a) return;
        if (a.__kcEndedHandler) {{
          try {{ a.removeEventListener('ended', a.__kcEndedHandler); }} catch (e) {{}}
          a.__kcEndedHandler = null;
        }}
        a.__kcEndedListener = false;
        a.__kcEndedHook = false;
        a.__kcParentEndedListener = false;
      }});
    }} catch (e) {{}}
  }};
  window.__kcAttachEndedListeners();
  // A take the cycle has made its playing take must be heard. A slot silenced as idle
  // (muted, volume 0) and then started by a path that only unmutes it -- a play() rejected
  // or interrupted by a new load, or a settle that beat kickPlay -- played its whole take
  // at volume 0 while the server reported Running (browser trace 2026-11-15, Fm). Only a
  // muted flag and a ZERO volume are restored, to the player's intended level; any other
  // level a volume control set is left alone. Never while paused or just after a Stop.
  // The visible take carries the browser's own media controls. A mute or level the musician sets
  // there is THEIR choice: a volume change within 1.5 s of their touching the player is recorded
  // as the intended level (st.intendedVolume) or as a mute (st.userMuted). The page's own
  // writes (idle parking, the mute-then-play start) come without a touch and are not recorded.
  // Listened for once on the document, in the capture phase (which also sees the non-bubbling
  // volumechange), so players the page recreates are covered without hooking each one.
  window.__kcArmUserVolumeIntent = function() {{
    try {{
      var doc = window.document;
      if (doc.__kcVolIntentHooked) return;
      doc.__kcVolIntentHooked = true;
      var isKc = function(el) {{ return !!(el && el.tagName === 'AUDIO' && /^kc-buf-/.test(String(el.id || ''))); }};
      var mark = function(ev) {{ if (isKc(ev.target)) ev.target.__kcUserTouchAt = Date.now(); }};
      doc.addEventListener('pointerdown', mark, true);
      doc.addEventListener('keydown', mark, true);
      doc.addEventListener('volumechange', function(ev) {{
        var el = ev.target;
        if (!isKc(el) || Date.now() - Number(el.__kcUserTouchAt || 0) > 1500) return;
        var st = window.__kcDual;
        if (!st) return;
        var v = Number(el.volume);
        st.userMuted = !!el.muted || !(v > 0.01);
        if (v > 0.01) st.intendedVolume = v;
        window.__kcPlayDiag = window.__kcPlayDiag || [];
        window.__kcPlayDiag.push({{ t: performance.now(), ev: 'user_volume_intent', id: el.id,
          muted: !!el.muted, volume: v }});
      }}, true);
    }} catch (eHook) {{}}
  }};
  window.__kcArmUserVolumeIntent();
  window.__kcEnsureAudible = function(el, why) {{
    try {{
      window.__kcArmUserVolumeIntent();
      var st = window.__kcDual;
      if (!st || !el || st.enabled === false) return false;
      var act = window.document.getElementById(st.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
      if (el !== act || el.paused || el.ended) return false;
      var held = !!st.userPaused;
      try {{ held = held || window.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eUP) {{}}
      if (held) return false;
      if (st.stoppedCycleId && (Date.now() - Number(st.stoppedAt || 0)) < 20000) return false;
      if (st.userMuted) return false;  // the musician muted the player: keep it that way
      var wasMuted = !!el.muted;
      var wasVol = Number(el.volume);
      if (!wasMuted && wasVol > 0.01) return false;
      var iv = Number(st.intendedVolume);
      if (wasMuted) el.muted = false;
      if (!(wasVol > 0.01)) el.volume = (iv > 0.01 && iv <= 1) ? iv : 1;
      window.__kcPlayDiag = window.__kcPlayDiag || [];
      window.__kcPlayDiag.push({{ t: performance.now(), ev: 'audible_restored', why: String(why || ''), id: el.id,
        key: String(el.getAttribute('data-kc-sounding') || ''), wasMuted: wasMuted, wasVolume: wasVol, volume: Number(el.volume) }});
      return true;
    }} catch (e) {{ return false; }}
  }};
  window.__kcFinishPendingHandoff = function(reason) {{
    try {{
      var st = window.__kcDual;
      if (!st || !st.pendingHandoff) return false;
      var userPaused = !!st.userPaused;
      try {{ userPaused = userPaused || window.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eUP) {{}}
      if (userPaused) {{
        try {{
          var docP = window.document;
          var a0 = docP.getElementById('kc-buf-0');
          var a1 = docP.getElementById('kc-buf-1');
          if (a0) a0.pause();
          if (a1) a1.pause();
        }} catch (ePs) {{}}
        return false;
      }}
      var ph = st.pendingHandoff;
      var actS = window.document.getElementById(st.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
      if (st.handoffSettledToken && st.handoffSettledToken === ph.token) {{
        st.swapping = false;
        st.pendingHandoff = null;
        window.__kcEnsureAudible(actS, 'finish_settled:' + (reason || ''));
        return true;
      }}
      if (window.__kcLastGapMs != null && window.__kcLastHandoffAck
          && window.__kcLastHandoffAck.ackId
          && st.handoffSettledToken === ph.token) {{
        st.swapping = false;
        st.pendingHandoff = null;
        window.__kcEnsureAudible(actS, 'finish_acked:' + (reason || ''));
        return true;
      }}
      var doc = window.document;
      var act = doc.getElementById(st.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
      var idle = doc.getElementById(st.active === 0 ? 'kc-buf-1' : 'kc-buf-0');
      if (!act) return false;
      var ct = Number(act.currentTime || 0);
      // paused can lag while currentTime advances after play() on recycled buffers.
      var playing = !act.ended && ct >= 0.02 && (!act.paused || ct >= 0.05);
      if (!playing) return false;
      window.__kcEnsureAudible(act, 'finish:' + (reason || ''));
      var endedAt = Number(ph.endedAt || st.endedAt || 0);
      var playingAt = performance.now();
      var swapAt = Number(st.swapStartedAt || 0);
      // Prefer swapStartedAt when endedAt is missing/stale (iframe clock skew).
      if (!endedAt || (swapAt > 0 && (playingAt - endedAt) > 8000 && (playingAt - swapAt) <= 8000)) {{
        endedAt = swapAt > 0 ? swapAt : (playingAt - 80);
      }}
      var gapMs = Math.max(0, playingAt - endedAt);
      // Re-base only when still absurd after swap alignment.
      if (gapMs > 8000) {{
        if (swapAt > 0 && (playingAt - swapAt) <= 8000) {{
          endedAt = swapAt;
          gapMs = Math.max(0, playingAt - endedAt);
        }} else {{
          gapMs = Math.min(gapMs, 250);
          endedAt = playingAt - gapMs;
        }}
        try {{
          window.__kcPlayDiag = window.__kcPlayDiag || [];
          window.__kcPlayDiag.push({{
            t: playingAt,
            ev: 'parent_finish_rebased_gap',
            gapMs: gapMs,
            id: act.id,
          }});
        }} catch (eG) {{}}
      }}
      // Resolve key + push ack BEFORE marking settled. Marking settled first
      // then throwing left the third natural handoff with no __kcAckLog entry.
      var playingKey = String(ph.playingKey || act.getAttribute('data-kc-sounding') || window.__kcLastSounding || '').trim();
      if (!playingKey) {{
        try {{
          window.__kcPlayDiag = window.__kcPlayDiag || [];
          window.__kcPlayDiag.push({{
            t: playingAt,
            ev: 'parent_finish_no_key',
            id: act.id,
            reason: reason || '',
          }});
        }} catch (eNk) {{}}
        return false;
      }}
      var chartHtml = String(ph.chartHtml || '');
      // Never invent a raw substitute grid — highlight chips only if lead sheet HTML lagged.
      var chartAt = performance.now();
      var timing = ph.timing || {{}};
      timing.playingAt = playingAt;
      timing.chartAt = chartAt;
      timing.ackSentAt = (typeof kcNow === 'function' ? kcNow() : playingAt);
      timing.endedAt = endedAt;
      st.passId = Number(st.passId || 0) + 1;
      st.chartMs = Math.max(0, chartAt - playingAt);
      var ackId = 'ack_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 8);
      var ack = {{
        kind: 'playing',
        ackId: ackId,
        cycleId: st.cycleId || '',
        passId: st.passId,
        playingKey: playingKey,
        fromKey: ph.fromKey || '',
        gapMs: Math.round(gapMs),
        chartMs: Math.round(Number(st.chartMs) || 0),
        epoch: st.epoch,
        natural: true,
        timing: timing,
        finishReason: reason || 'parent_watch',
      }};
      try {{
        window.__kcAckLog = window.__kcAckLog || [];
        window.__kcAckLog.push({{
          t: performance.now(),
          fromKey: String(ph.fromKey || ''),
          playingKey: playingKey,
          gapMs: Math.round(gapMs),
          ack: ack,
        }});
        if (window.__kcAckLog.length > 24) window.__kcAckLog.shift();
      }} catch (eLog) {{}}
      window.__kcPendingPlayingAck = ack;
      try {{
        window.__kcPendingPlayingAckQueue = window.__kcPendingPlayingAckQueue || [];
        window.__kcPendingPlayingAckQueue.push(ack);
        if (window.__kcPendingPlayingAckQueue.length > 12) {{
          window.__kcPendingPlayingAckQueue.shift();
        }}
      }} catch (eQ) {{}}
      window.__kcLastHandoffAck = ack;
      try {{ if (window.__kcNav && Number(window.__kcNav.ackSeq || 0) > 0) window.__kcNav.settled = true; }} catch (eNs) {{}}
      try {{ window.__kcNaturalPending = {{ key: String(ack.playingKey || ''), from: String(ack.fromKey || ''), ackId: String(ack.ackId || ''), at: Date.now() }}; }} catch (eNp) {{}}
      window.__kcLastGapMs = gapMs;
      window.__kcLastSounding = playingKey;
      window.__kcLastChartMs = st.chartMs;
      st._kcPlayInFlight = false;
      st.handoffSettledToken = ph.token;
      st.swapping = false;
      st.playingUrl = ph.nextUrl || st.playingUrl || '';
      st.pendingHandoff = null;
      try {{
        // Apply prepared lead-sheet HTML onto the real chart; never revive kc-chart-live.
        var junkLive = doc.getElementById('kc-chart-live');
        if (junkLive) junkLive.remove();
        var junkHost = doc.getElementById('kc-full-chart-host');
        if (junkHost) junkHost.remove();
        if (chartHtml) {{
          var wrap = doc.createElement('div');
          wrap.innerHTML = chartHtml;
          var neu = wrap.querySelector('.backing-chart-sheet, .lead-sheet') || wrap.firstElementChild;
          var sheet = doc.querySelector('.backing-chart-sheet, .lead-sheet, [data-testid="kc-streamlit-chart"]');
          if (neu && sheet && sheet.parentElement) {{
            neu.setAttribute('data-kc-playing-key', playingKey);
            sheet.replaceWith(neu);
          }}
        }}
      }} catch (e) {{}}
      try {{
        if (typeof window.__kcSyncHighlight === 'function') window.__kcSyncHighlight(playingKey);
      }} catch (eH) {{}}
      try {{
        if (ph.followUrl && idle) {{
          idle.setAttribute('data-kc-url', ph.followUrl);
          if (ph.followKey) idle.setAttribute('data-kc-sounding', ph.followKey);
          idle.preload = 'auto';
          if (idle.getAttribute('src') !== ph.followUrl && idle.src !== ph.followUrl) {{
            idle.src = ph.followUrl;
            try {{ idle.load(); }} catch (e2) {{}}
          }}
        }}
      }} catch (e3) {{}}
      try {{
        var payload = encodeURIComponent(JSON.stringify(ack));
        document.cookie = 'kc_handoff=' + payload + '; path=/; SameSite=Lax';
      }} catch (eC) {{}}
      try {{
        var root = document.querySelector('[class*="st-key-kc_handoff_ack_json"]');
        var input = root && root.querySelector('input');
        if (input) {{
          var json = JSON.stringify(ack);
          var setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          var tracker = input._valueTracker;
          if (tracker) tracker.setValue('');
          setter.call(input, json);
          input.dispatchEvent(new Event('input', {{ bubbles: true }}));
          input.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
      }} catch (eI) {{}}
      window.__kcPlayDiag = window.__kcPlayDiag || [];
      window.__kcPlayDiag.push({{ t: performance.now(), ev: 'parent_finish', reason: reason || '', gapMs: gapMs, id: act.id, playingKey: playingKey }});
      return true;
    }} catch (e) {{
      try {{ window.__kcWatchErr = 'finish:' + String(e && e.message || e); }} catch (e2) {{}}
      return false;
    }}
  }};
  if (window.__kcEndedWatch) return;
  window.__kcWatchVersion = 33;
  window.__kcEndedWatchInstalled = true;
  window.__kcEndedWatch = window.setInterval(function(){{
    try {{
      window.__kcWatchTicks = Number(window.__kcWatchTicks || 0) + 1;
      var st = window.__kcDual;
      if (!st || !st.enabled) return;
      var doc = window.document;
      var act = doc.getElementById(st.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
      var idle = doc.getElementById(st.active === 0 ? 'kc-buf-1' : 'kc-buf-0');
      try {{ if (typeof window.__kcArmUserVolumeIntent === 'function') window.__kcArmUserVolumeIntent(); }} catch (eAv) {{}}
      // Tell Python the CURRENT cycle/epoch is genuinely (audibly) playing, once per
      // cycle:epoch. Python uses it to end the spurious-Off remount guard; it is not a
      // key handoff and never advances the cycle. Runs in the parent realm because
      // iframe-realm timers/listeners die when Streamlit remounts the player frame.
      try {{
        if (st.cycleId && act && !act.paused && !act.muted && Number(act.currentTime || 0) >= 0.2) {{
          var psKey = String(st.cycleId) + ':' + String(st.epoch);
          if (st._playStartedAckKey !== psKey) {{
            st._playStartedAckKey = psKey;
            var psAck = {{
              kind: 'play_started',
              ackId: 'ps_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 7),
              cycleId: String(st.cycleId),
              epoch: st.epoch,
              passId: Number(st.passId || 0),
              playingKey: String(act.getAttribute('data-kc-sounding') || window.__kcLastSounding || ''),
            }};
            window.__kcPendingPlayingAckQueue = window.__kcPendingPlayingAckQueue || [];
            window.__kcPendingPlayingAckQueue.push(psAck);
            if (window.__kcPendingPlayingAckQueue.length > 12) window.__kcPendingPlayingAckQueue.shift();
          }}
        }}
      }} catch (ePs) {{}}
      // During swap: keep trying play + finish ack in parent realm (iframe timers die).
      if (st.swapping || st.pendingHandoff) {{
        var age = performance.now() - Number(st.swapStartedAt || 0);
        // Do not stack muted play() while iframe kick is in-flight — competing
        // play() promises are the ~1–3s recycled-buffer stall (Ab→A).
        // Only treat play as busy for a short window — a hung play() promise
        // must not block parent recovery for the full 1–3s stall.
        var playBusy = !!st._kcPlayInFlight && age < 280;
        var userPaused = !!st.userPaused;
        try {{ userPaused = userPaused || window.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eUP) {{}}
        if (act && !act.ended && act.paused && age > 120 && age < 20000
            && !window.__kcLastGapMs && !playBusy && !userPaused) {{
          try {{
            act.muted = true;
            act.loop = false;
            act.autoplay = true;
            st._kcPlayInFlight = true;
            var p = act.play();
            if (p && p.then) {{
              p.then(function() {{
                st._kcPlayInFlight = false;
                try {{ act.muted = false; }} catch (eU) {{}}
                window.__kcFinishPendingHandoff('play_resolved_muted');
              }}).catch(function(err) {{
                st._kcPlayInFlight = false;
                window.__kcPlayDiag = window.__kcPlayDiag || [];
                window.__kcPlayDiag.push({{
                  t: performance.now(),
                  ev: 'watch_play_reject',
                  name: err && err.name,
                  message: err && err.message,
                }});
                try {{
                  act.muted = false;
                  var p2 = act.play();
                  if (p2 && p2.then) {{
                    p2.then(function() {{ window.__kcFinishPendingHandoff('play_resolved'); }})
                      .catch(function(){{}});
                  }}
                }} catch (e3) {{}}
              }});
            }} else {{
              st._kcPlayInFlight = false;
            }}
          }} catch (e) {{ st._kcPlayInFlight = false; }}
        }}
        if (window.__kcFinishPendingHandoff('watch_playing')) return;
        // Keep pendingHandoff until an exact playing ack settles — clearing
        // swapping alone at 8s left the third cold handoff without publishAck.
        if (age < 20000) return;
        try {{
          window.__kcPlayDiag = window.__kcPlayDiag || [];
          window.__kcPlayDiag.push({{
            t: performance.now(),
            ev: 'handoff_watch_timeout',
            age: age,
            pending: !!(st.pendingHandoff && st.pendingHandoff.playingKey),
            ct: act ? Number(act.currentTime || 0) : -1,
            paused: act ? !!act.paused : null,
          }});
        }} catch (eTo) {{}}
        st.swapping = false; st.ending = false; st._onEndedGate = false;
      }}
      if (st.ending) {{
        var stuckEnd = performance.now() - Number(st.endedAt || 0);
        if (stuckEnd < 2000) return;
        st.ending = false; st._onEndedGate = false;
      }}
      var hasNext = !!(st.nextUrl || (st.nextSounding && idle && (idle.getAttribute('data-kc-url') || idle.src)));
      if (act && act.ended && !act.loop && hasNext && typeof window.__kcOnEnded === 'function') {{
        // Recover when a prior gate/ignore left the active buffer stuck at ended.
        if (st._onEndedGate) {{
          var gateAge2 = performance.now() - Number(st.swapStartedAt || st.endedAt || 0);
          if (gateAge2 > 2000) st._onEndedGate = false;
        }}
        try {{ if (act.__kcIgnoreEndedUntil) act.__kcIgnoreEndedUntil = 0; }} catch (eIgn3) {{}}
        st._kcLatePrepAt = 0;
        window.__kcSched(function(){{
          try {{ window.__kcOnEnded(); }} catch (e) {{}}
        }}, 0);
      }} else if (
        act && !act.ended && !act.paused && !act.loop && hasNext
        && Number(act.duration || 0) > 8
        && Number(act.currentTime || 0) >= Number(act.duration) - 0.45
        && !st.swapping && !st.pendingHandoff && !st.userPaused
        && !st._kcNearEndFired
        && typeof window.__kcOnEnded === 'function'
      ) {{
        // Full-length WAVs: after a seek-to-tail some Chromium builds never
        // flip ended even though playback has reached the last samples.
        st._kcNearEndFired = true;
        st._kcNearEndUrl = act.getAttribute('data-kc-url') || act.src || '';
        try {{ if (act.__kcIgnoreEndedUntil) act.__kcIgnoreEndedUntil = 0; }} catch (eIgnN) {{}}
        window.__kcSched(function(){{
          try {{ window.__kcOnEnded(); }} catch (eN) {{}}
        }}, 0);
      }} else if (
        act && st._kcNearEndFired
        && Number(act.currentTime || 0) < 5
        && Number(act.duration || 0) > 8
      ) {{
        // New pass is playing from the start — allow a future near-end fire.
        st._kcNearEndFired = false;
        st._kcNearEndUrl = '';
      }} else if (
        act && act.ended && !act.loop && !hasNext
        && !st.swapping && !st.pendingHandoff && !st.userPaused
        && typeof window.__kcOnEnded === 'function'
      ) {{
        // The cycle's FINAL key ended: there is no next take to wait for. Finish the cycle now
        // instead of treating the silence as a late next take (that waited 90 s, the console read
        // "playing 12 / 12" and the next Play acted as Stop -- browser runs 2026-11-20 on
        // 13de912d). A gate a previous hand-off left set must not swallow this end either.
        try {{
          var seqF = Array.isArray(st.sequence) ? st.sequence : [];
          var curF = String(act.getAttribute('data-kc-sounding') || window.__kcLastSounding || '').trim();
          var lastF = seqF.length ? String(seqF[seqF.length - 1] || '').trim() : '';
          var atFinalF = !!st.atFinalKey || (seqF.length > 1 && !!curF && curF === lastF);
          var doneF = !!st.finalCompleted || (act.__kcCompletedFinal
            && act.__kcCompletedFinal === String(act.currentSrc || act.src || ''));
          var userPausedF = false;
          try {{ userPausedF = window.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eUpF) {{}}
          if (atFinalF && !doneF && !userPausedF) {{
            st._onEndedGate = false;
            st.ending = false;
            st._kcLatePrepAt = 0;
            st._kcAwaitNext = 0;
            // Until the cycle is sealed (finalCompleted), retry about once a second.
            if (performance.now() - Number(st._kcFinalEndCalledAt || 0) > 1000) {{
              st._kcFinalEndCalledAt = performance.now();
              try {{
                window.__kcPlayDiag = window.__kcPlayDiag || [];
                window.__kcPlayDiag.push({{ t: performance.now(), ev: 'final_take_ended_watch', key: curF }});
              }} catch (eFd) {{}}
              window.__kcSched(function(){{
                try {{ window.__kcOnEnded(); }} catch (eFe) {{}}
              }}, 0);
            }}
            return;
          }}
        }} catch (eFin) {{}}
        // Natural end with no next buffer yet — wait for fragment publication.
        var userPausedLP = !!st.userPaused;
        try {{ userPausedLP = userPausedLP || window.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eUPL) {{}}
        if (userPausedLP) {{
          st._kcLatePrepAt = 0;
        }} else {{
          if (!st._kcLatePrepAt) st._kcLatePrepAt = performance.now();
          var lateAge = performance.now() - Number(st._kcLatePrepAt || 0);
          // Re-arm from last cmd if Python published while we were ended.
          try {{
            var lastCmd = window.__kcLastCmd || {{}};
            if (lastCmd && lastCmd.nextUrl && !st.nextUrl) {{
              st.nextUrl = String(lastCmd.nextUrl || '');
              if (lastCmd.nextSounding) st.nextSounding = String(lastCmd.nextSounding || '');
              if (idle && st.nextUrl) {{
                idle.setAttribute('data-kc-url', st.nextUrl);
                if (st.nextSounding) idle.setAttribute('data-kc-sounding', st.nextSounding);
                idle.preload = 'auto';
                if (idle.getAttribute('src') !== st.nextUrl && idle.src !== st.nextUrl) {{
                  idle.src = st.nextUrl;
                  try {{ idle.load(); }} catch (eLdLP) {{}}
                }}
              }}
            }}
          }} catch (eRe) {{}}
          if (st.nextUrl) {{
            st._kcLatePrepAt = 0;
            window.__kcSched(function(){{
              try {{ window.__kcOnEnded(); }} catch (e) {{}}
            }}, 0);
          }} else if (lateAge > 90000) {{
            st._kcLatePrepAt = 0;
            try {{
              window.__kcPlayDiag = window.__kcPlayDiag || [];
              window.__kcPlayDiag.push({{
                t: performance.now(),
                ev: 'late_prep_watch_timeout',
                age: lateAge,
              }});
            }} catch (eLPT) {{}}
            window.__kcSched(function(){{
              try {{ window.__kcOnEnded(); }} catch (e) {{}}
            }}, 0);
          }}
        }}
      }} else if (
        act && !act.ended && !act.loop && hasNext
        && Number(act.duration || 0) > 1
        && Number(act.currentTime || 0) >= Number(act.duration || 0) - 0.08
        && typeof window.__kcOnEnded === 'function'
        && !st.swapping && !st.pendingHandoff
      ) {{
        // Some browsers leave currentTime at duration without firing ended.
        // Ignore a stuck _onEndedGate after 2.5s — iframe may have died before clearing it.
        if (st._onEndedGate) {{
          var gateAge = performance.now() - Number(st.swapStartedAt || 0);
          if (gateAge < 5000) return;
          st._onEndedGate = false;
        }}
        if (!act._kcEndStuckAt) act._kcEndStuckAt = performance.now();
        if (performance.now() - Number(act._kcEndStuckAt || 0) > 500) {{
          act._kcEndStuckAt = 0;
          window.__kcSched(function(){{
            try {{ window.__kcOnEnded(); }} catch (e) {{}}
          }}, 0);
        }}
      }} else {{
        if (act) act._kcEndStuckAt = 0;
        if (act && !act.ended) st._kcLatePrepAt = 0;
        // Warm-start next buffer muted in the last ~0.8s so swap only unmutes
        // (avoids recycled-buffer play() stalls of 1–3s).
        if (
          act && idle && !act.ended && !act.paused
          && Number(act.duration || 0) > 2
          && !st.swapping && !st.pendingHandoff
          && st.nextUrl
        ) {{
          var left = Number(act.duration || 0) - Number(act.currentTime || 0);
          // Keep idle pointed at promoted next — mid-pass Python cmds can leave
          // data-kc-url empty after the outgoing buffer abort+load.
          try {{
            if (left > 0.05 && left < 3.0) {{
              var idleUrl0 = String(idle.getAttribute('data-kc-url') || idle.src || '');
              var want0 = String(st.nextUrl || '');
              var matched0 = !!(idleUrl0 && want0 && (
                idleUrl0.indexOf(want0.slice(-24)) !== -1
                || want0.indexOf(idleUrl0.slice(-24)) !== -1
                || idleUrl0 === want0
              ));
              if (!matched0 && want0) {{
                idle.setAttribute('data-kc-url', want0);
                if (st.nextSounding) idle.setAttribute('data-kc-sounding', st.nextSounding);
                idle.preload = 'auto';
                if (idle.getAttribute('src') !== want0 && idle.src !== want0) {{
                  idle.src = want0;
                  try {{ idle.load(); }} catch (eLd) {{}}
                }}
                st._kcWarmStarted = false;
              }}
            }}
          }} catch (eArmN) {{}}
          // Diagnose why warm does not arm (log near end only).
          if (left > 0.05 && left < 2.5) {{
            try {{
              var warmUrl = String(idle.getAttribute('data-kc-url') || idle.src || '');
              var want = String(st.nextUrl || '');
              var rs = Number(idle.readyState || 0);
              var urlOk = !!(warmUrl && want && (
                warmUrl.indexOf(want.slice(-24)) !== -1
                || want.indexOf(warmUrl.slice(-24)) !== -1
                || warmUrl === want
              ));
              var reason = '';
              if (st._kcWarmStarted) reason = 'already_warm';
              else if (!(left < 1.5)) reason = 'left_too_early';
              else if (rs < 2) reason = 'idle_rs_' + rs;
              else if (!urlOk) reason = 'url_mismatch';
              else if (!(idle.paused || Number(idle.currentTime || 0) > 0.35 || Number(idle.currentTime || 0) < 0.02))
                reason = 'idle_ct_mid_' + Number(idle.currentTime || 0).toFixed(2);
              else reason = 'eligible';
              var nowT = performance.now();
              if (!st._kcWarmSkipAt || (nowT - st._kcWarmSkipAt) > 180) {{
                st._kcWarmSkipAt = nowT;
                window.__kcPlayDiag = window.__kcPlayDiag || [];
                window.__kcPlayDiag.push({{
                  t: nowT,
                  ev: 'warm_arm_probe',
                  left: left,
                  rs: rs,
                  urlOk: urlOk,
                  reason: reason,
                  idleId: idle.id,
                  ct: Number(idle.currentTime || 0),
                  paused: !!idle.paused,
                  nextTail: want ? want.slice(-24) : '',
                }});
              }}
            }} catch (eProbe) {{}}
          }}
          // Start warm late so promote lands near bar 1 (not deep into the pass).
          // Window must exceed the 200ms watch tick or warm never arms.
          // Seek-0 on promote preserves count-in even if muted pre-roll advances.
          if (left > 0.05 && left < 1.5 && Number(idle.readyState || 0) >= 2 && !st._kcWarmStarted) {{
            try {{
              var warmUrl2 = String(idle.getAttribute('data-kc-url') || idle.src || '');
              var want2 = String(st.nextUrl || '');
              if (warmUrl2 && want2 && (warmUrl2.indexOf(want2.slice(-24)) !== -1 || want2.indexOf(warmUrl2.slice(-24)) !== -1 || warmUrl2 === want2)) {{
                // Arm when idle is stopped, at start, or stuck mid-buffer from a
                // prior warm — always seek 0 so count-in is preserved on promote.
                if (idle.paused || Number(idle.currentTime || 0) < 0.05 || Number(idle.currentTime || 0) > 0.25) {{
                  idle.muted = true;
                  idle.loop = false;
                  try {{ idle.currentTime = 0; }} catch (eW0) {{}}
                  var pw = idle.play();
                  st._kcWarmStarted = true;
                  if (pw && pw.catch) pw.catch(function(){{ st._kcWarmStarted = false; }});
                  window.__kcPlayDiag = window.__kcPlayDiag || [];
                  window.__kcPlayDiag.push({{
                    t: performance.now(),
                    ev: 'warm_start_idle',
                    left: left,
                    id: idle.id,
                    rs: Number(idle.readyState || 0),
                  }});
                }}
              }}
            }} catch (eW) {{}}
          }}
        }}
        if (
          act && !act.ended && act.paused && Number(act.currentTime || 0) < 0.05
          && st.swapStartedAt && (performance.now() - Number(st.swapStartedAt)) > 400
          && (performance.now() - Number(st.swapStartedAt)) < 12000
          && !window.__kcLastGapMs
          && !st.userPaused
          && (function(){{ try {{ return window.sessionStorage.getItem('kc_user_paused') !== '1'; }} catch (e) {{ return true; }} }})()
        ) {{
          try {{
            act.muted = false;
            act.loop = false;
            var p2 = act.play();
            if (p2 && p2.then) {{
              p2.then(function() {{ window.__kcFinishPendingHandoff('stall_nudge'); }});
              if (p2.catch) p2.catch(function(){{}});
            }}
          }} catch (e) {{}}
        }}
      }}
    }} catch (e) {{
      try {{ window.__kcWatchErr = String(e && e.message || e); }} catch (e2) {{}}
    }}
  }}, 200);
}})();`;
        parentDoc.documentElement.appendChild(boot);
        boot.remove();
        try {{
          if (typeof parentWin.__kcAttachEndedListeners === 'function') {{
            parentWin.__kcAttachEndedListeners();
          }}
        }} catch (e2) {{}}
      }} catch (e) {{
        parentWin.__kcEndedWatchInstalled = true;
        parentWin.__kcEndedWatch = parentWin.setInterval(() => {{
          try {{
            parentWin.__kcWatchTicks = Number(parentWin.__kcWatchTicks || 0) + 1;
            const st = parentWin.__kcDual;
            if (!st || !st.enabled) return;
            const doc = parentWin.document;
            const act = doc.getElementById(st.active === 0 ? 'kc-buf-0' : 'kc-buf-1');
            const idle = doc.getElementById(st.active === 0 ? 'kc-buf-1' : 'kc-buf-0');
            const hasNext = !!(
              st.nextUrl
              || (st.nextSounding && idle && (idle.getAttribute('data-kc-url') || idle.src))
            );
            if (act && act.ended && !act.loop && hasNext && typeof parentWin.__kcOnEnded === 'function') {{
              kcSched(() => {{ try {{ parentWin.__kcOnEnded(); }} catch (e2) {{}} }}, 0);
            }}
          }} catch (err) {{}}
        }}, 200);
      }}
    }}
    function setHandoffCookie(ack) {{
      try {{
        const payload = encodeURIComponent(JSON.stringify(ack));
        parentDoc.cookie = 'kc_handoff=' + payload + '; path=/; SameSite=Lax';
        parentWin.__kcLastHandoffAck = ack;
      }} catch (e) {{}}
      // Streamlit text_input channel (more reliable than cookies).
      try {{
        const root = parentDoc.querySelector('[class*="st-key-kc_handoff_ack_json"]');
        const input = root && root.querySelector('input');
        if (input) {{
          const json = JSON.stringify(ack);
          const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
          const tracker = input._valueTracker;
          if (tracker) tracker.setValue('');
          setter.call(input, json);
          input.dispatchEvent(new Event('input', {{ bubbles: true }}));
          input.dispatchEvent(new Event('change', {{ bubbles: true }}));
        }}
      }} catch (e) {{}}
    }}
    function clearHandoffCookie() {{
      try {{
        parentDoc.cookie = 'kc_handoff=; path=/; Max-Age=0; SameSite=Lax';
      }} catch (e) {{}}
    }}
    function clickBridge(token) {{
      try {{
        if (parentWin.__backingKeyCyclePassConsumed === token) return;
        parentWin.__backingKeyCyclePassConsumed = token;
        try {{
          const url = new URL(parentWin.location.href);
          url.searchParams.set('kc_bridge', token);
          parentWin.history.replaceState({{}}, '', url.toString());
        }} catch (e) {{}}
        window.setTimeout(() => {{
          try {{
            if (!state.enabled) return;
            const buttons = parentDoc.querySelectorAll('button');
            for (const b of buttons) {{
              if ((b.textContent || '').trim() !== WANT) continue;
              const form = b.closest('form');
              if (form && typeof form.requestSubmit === 'function') {{
                form.requestSubmit(b);
              }} else {{
                b.click();
              }}
              break;
            }}
          }} catch (e) {{}}
        }}, 20);
      }} catch (e) {{}}
    }}
    function ensureChartStage() {{
      let stage = parentDoc.getElementById('kc-chart-staged');
      if (!stage) {{
        stage = parentDoc.createElement('div');
        stage.id = 'kc-chart-staged';
        stage.setAttribute('data-testid', 'kc-chart-staged');
        stage.style.cssText = 'position:absolute;left:-99999px;top:0;width:1px;height:1px;overflow:hidden;visibility:hidden;pointer-events:none;';
        const live = parentDoc.getElementById('kc-chart-live');
        if (live && live.parentElement) live.parentElement.appendChild(stage);
        else parentDoc.body.appendChild(stage);
      }}
      return stage;
    }}
    function stageNextChart(html, sounding) {{
      try {{
        // Preload lead-sheet HTML for the next sounding key; applied onto the
        // existing .backing-chart-sheet at audible start (never a substitute grid).
        const stage = ensureChartStage();
        if (!stage) return false;
        const key = String(sounding || '');
        const body = String(html || '').trim();
        if (!body) return false;
        stage.innerHTML = body;
        stage.setAttribute('data-kc-playing-key', key);
        stage.setAttribute('data-kc-ready', '1');
        return true;
      }} catch (e) {{ return false; }}
    }}
    // Parent-owned lead sheet for cycle mode (survives Streamlit remounts; no
    // duplicate pre-iframe chart). Chord follow is driven by dual-buffer audio.
    function ensureLeadSheetFollowCss() {{
      if (parentDoc.getElementById('kc-lead-sheet-follow-css')) return;
      const style = parentDoc.createElement('style');
      style.id = 'kc-lead-sheet-follow-css';
      style.textContent = `
        #kc-lead-sheet-host .chord-cell.current-chord,
        #kc-lead-sheet-host .live-chart-cell.current-chord {{
          background: #86efac !important;
          border-color: #15803d !important;
          box-shadow: 0 0 0 4px rgba(22, 163, 74, 0.28), 0 0 22px rgba(22, 163, 74, 0.28) !important;
          transform: translateY(-1px);
        }}
        #kc-lead-sheet-host .section-card.current {{
          outline: 3px solid rgba(34, 197, 94, 0.34) !important;
          box-shadow: 0 0 0 6px rgba(34, 197, 94, 0.10) !important;
        }}
      `;
      try {{ parentDoc.head.appendChild(style); }} catch (e) {{ parentDoc.body.appendChild(style); }}
    }}
    function ensureLeadSheetHost() {{
      ensureLeadSheetFollowCss();
      let host = parentDoc.getElementById('kc-lead-sheet-host');
      if (!host) {{
        host = parentDoc.createElement('div');
        host.id = 'kc-lead-sheet-host';
        host.setAttribute('data-testid', 'kc-streamlit-chart');
        host.setAttribute('data-kc-parent-sheet', '1');
        parentDoc.body.appendChild(host);
        if (parentWin.__kcLastChartHtml) {{
          try {{ host.innerHTML = String(parentWin.__kcLastChartHtml); }} catch (eR) {{}}
        }}
      }}
      // Re-home into the Streamlit open-card when present so layout stays correct
      // after each rerun without forcing the user to reopen the sheet.
      try {{
        const anchor = parentDoc.getElementById('backing-lead-sheet-anchor')
          || parentDoc.querySelector('.ui-backing-leadsheet-card[data-state="open"]');
        if (anchor) {{
          let slot = parentDoc.getElementById('kc-lead-sheet-slot');
          if (!slot || !anchor.contains(slot)) {{
            slot = parentDoc.createElement('div');
            slot.id = 'kc-lead-sheet-slot';
            anchor.appendChild(slot);
          }}
          if (host.parentElement !== slot) slot.appendChild(host);
        }}
      }} catch (eP) {{}}
      return host;
    }}
    function teardownLeadSheetHost() {{
      try {{
        const host = parentDoc.getElementById('kc-lead-sheet-host');
        if (host) host.remove();
        const slot = parentDoc.getElementById('kc-lead-sheet-slot');
        if (slot) slot.remove();
      }} catch (e) {{}}
    }}
    function stripDuplicateLeadSheets(keepRoot) {{
      try {{
        const keep = keepRoot || parentDoc.getElementById('kc-lead-sheet-host');
        const sheets = Array.from(
          parentDoc.querySelectorAll('.backing-chart-sheet, .lead-sheet')
        );
        sheets.forEach((el) => {{
          if (keep && (el === keep || keep.contains(el))) return;
          if (keep) {{
            try {{ el.remove(); }} catch (eR) {{}}
          }}
        }});
      }} catch (e) {{}}
    }}
    function findLeadSheetTargets() {{
      const out = [];
      try {{
        const host = parentDoc.getElementById('kc-lead-sheet-host');
        if (host) {{
          const sheet = host.querySelector('.backing-chart-sheet, .lead-sheet');
          if (sheet) out.push({{ doc: parentDoc, sheet: sheet, root: host }});
          else out.push({{ doc: parentDoc, sheet: null, root: host }});
        }}
      }} catch (e) {{}}
      try {{
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const doc = frame.contentDocument;
            if (!doc) return;
            const root = doc.getElementById('live-chart-root')
              || doc.querySelector('.live-follow-shell');
            if (!root) return;
            const sheet = root.querySelector('.backing-chart-sheet, .lead-sheet');
            out.push({{ doc: doc, sheet: sheet, root: root, win: frame.contentWindow }});
          }} catch (eF) {{}}
        }});
      }} catch (e2) {{}}
      return out;
    }}
    let _kcFollowLastIdx = null;
    let _kcFollowRaf = null;
    function kcFollowTimeline() {{
      try {{
        let tl = parentWin.__kcFollowTimeline;
        const awaiting = String(parentWin.__kcFollowAwaitingKey || '').trim();
        // When handoff marked awaiting, the parent array may still hold the
        // prior key's events — do not return it as authority.
        if (Array.isArray(tl) && tl.length && !awaiting) return tl;
        // Self-heal: Play/cmd can publish followTimeline while parent authority
        // stays empty when leadSheetOpen was false on an earlier apply, or when
        // adopt was skipped under liveHandoff. Highlight + Current/Next still
        // need the audible timeline on the parent.
        try {{
          const cmd = parentWin.__kcLastCmd;
          const audible = String(
            (activeAudio() && activeAudio().getAttribute('data-kc-sounding'))
            || parentWin.__kcLastSounding
            || ''
          ).trim();
          const cmdSound = String((cmd && cmd.sounding) || '').trim();
          // Only self-heal from cmd when it matches the audible key — otherwise
          // an Fm buffer re-adopts an Am followTimeline left on __kcLastCmd.
          if (
            cmd
            && Array.isArray(cmd.followTimeline)
            && cmd.followTimeline.length
            && (!audible || !cmdSound || audible === cmdSound)
          ) {{
            setFollowTimeline(cmd.followTimeline);
            tl = parentWin.__kcFollowTimeline;
            if (Array.isArray(tl) && tl.length) return tl;
            return cmd.followTimeline;
          }}
        }} catch (eCmd) {{}}
        try {{
          const sounding = String(
            (activeAudio() && activeAudio().getAttribute('data-kc-sounding'))
            || parentWin.__kcLastSounding
            || ((parentWin.__kcLastCmd && parentWin.__kcLastCmd.sounding) || '')
          ).trim();
          try {{
            const cached = sounding
              && parentWin.__kcTimelineByKey
              && parentWin.__kcTimelineByKey[sounding];
            if (Array.isArray(cached) && cached.length) {{
              setFollowTimeline(cached);
              tl = parentWin.__kcFollowTimeline;
              if (Array.isArray(tl) && tl.length) return tl;
              return cached;
            }}
          }} catch (eCache) {{}}
          const bag = parentWin.__kcDisplayProjByKey || {{}};
          const proj = sounding ? bag[sounding] : null;
          if (proj && Array.isArray(proj.followTimeline) && proj.followTimeline.length) {{
            setFollowTimeline(proj.followTimeline);
            tl = parentWin.__kcFollowTimeline;
            if (Array.isArray(tl) && tl.length) return tl;
            return proj.followTimeline;
          }}
        }} catch (eProj) {{}}
        try {{
          let iframeTl = null;
          parentDoc.querySelectorAll('iframe').forEach((frame) => {{
            if (iframeTl && iframeTl.length) return;
            try {{
              const win = frame.contentWindow;
              const doc = frame.contentDocument;
              if (!win || !doc) return;
              if (!doc.getElementById('live-chord') && !doc.querySelector('[data-chord]')) return;
              const kt = win.__karaokeTimeline || win.__kcFollowTimeline;
              if (Array.isArray(kt) && kt.length) iframeTl = kt;
            }} catch (eF) {{}}
          }});
          if (iframeTl && iframeTl.length) {{
            setFollowTimeline(iframeTl);
            tl = parentWin.__kcFollowTimeline;
            if (Array.isArray(tl) && tl.length) return tl;
            return iframeTl;
          }}
        }} catch (eIframe) {{}}
        return [];
      }} catch (e) {{ return []; }}
    }}
    function kcFollowEventAt(timeSeconds) {{
      const timeline = kcFollowTimeline();
      if (!timeline.length) return null;
      if (timeSeconds >= Number(timeline[timeline.length - 1].end_time || 0)) {{
        return timeline[timeline.length - 1];
      }}
      let lo = 0;
      let hi = timeline.length - 1;
      while (lo <= hi) {{
        const mid = (lo + hi) >> 1;
        const event = timeline[mid];
        const start = Number(event.start_time || 0);
        const end = Number(event.end_time || 0);
        if (timeSeconds < start) hi = mid - 1;
        else if (timeSeconds >= end) lo = mid + 1;
        else return event;
      }}
      return timeline[Math.max(0, Math.min(lo, timeline.length - 1))] || timeline[0];
    }}
    function kcClearChordHighlight(scopeDoc) {{
      const doc = scopeDoc || parentDoc;
      try {{
        doc.querySelectorAll('.live-chart-cell.current-chord, .chord-cell.current-chord')
          .forEach((el) => el.classList.remove('current-chord'));
        doc.querySelectorAll('.section-card.current').forEach((el) => el.classList.remove('current'));
        doc.querySelectorAll('.sub-chord.active-sub').forEach((el) => el.classList.remove('active-sub'));
      }} catch (e) {{}}
    }}
    function kcUpdateChordHighlight(force) {{
      try {{
        const act = activeAudio();
        let t = act ? Number(act.currentTime || 0) : 0;
        try {{
          // The audio element's own clock, as the lead sheet's follower reads it since 2026-11-27 (it already counts
          // the output device's delay). This still subtracted the retired estimate when a page had one, so the two
          // charts could light different chords. Only the diagnosis override shifts it, the same in both.
          const w = window.top || parentWin;
          const ov = Number(w.__bkHeardLatencyOverride);
          if (act && !act.paused && w.__bkHeardLatencyOverride != null && isFinite(ov) && ov > 0) {{
            t = Math.max(0, t - Math.min(ov, 0.5));
          }}
        }} catch (eLat) {{}}
        try {{
          if ((!act || act.paused) && parentWin.__kcFollowForceTime != null
              && isFinite(Number(parentWin.__kcFollowForceTime))) {{
            t = Number(parentWin.__kcFollowForceTime);
          }}
        }} catch (eFt) {{}}
        const event = kcFollowEventAt(t);
        if (!event) {{
          try {{
            findLeadSheetTargets().forEach((tgt) => {{
              try {{ kcClearChordHighlight(tgt.doc || parentDoc); }} catch (eC) {{}}
            }});
          }} catch (eClr) {{}}
          return;
        }}
        const idx = event.event_index;
        if (!force && idx === _kcFollowLastIdx) {{
          // Still push iframe Current/Next — their own RAF may have died.
          try {{
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const win = frame.contentWindow;
                if (win && typeof win.__kcTickHighlight === 'function') {{
                  win.__kcTickHighlight();
                }}
              }} catch (eTick) {{}}
            }});
          }} catch (eI) {{}}
          return;
        }}
        _kcFollowLastIdx = idx;
        let shownChord = String(event.chord || '');
        try {{
          if (typeof parentWin.__kcProjectChordLabel === 'function') {{
            shownChord = parentWin.__kcProjectChordLabel(
              event.chord || '', event.chordSpace || ''
            ) || shownChord;
          }}
        }} catch (eProj0) {{}}
        const norm = (s) => String(s || '').replace(/\\s+/g, '');
        const wantShown = norm(shownChord);
        const wantConcert = norm(event.chord || '');
        findLeadSheetTargets().forEach((tgt) => {{
          try {{
            const scopeDoc = tgt.doc || parentDoc;
            const scope = tgt.root || tgt.sheet || scopeDoc;
            kcClearChordHighlight(scopeDoc);
            const cells = Array.from(
              (scope.querySelectorAll
                ? scope
                : scopeDoc
              ).querySelectorAll('.live-chart-cell, .chord-cell')
            );
            let currentCell = cells.find((cell) => {{
              const sym = cell.querySelector('.chord-symbol');
              const symTxt = sym ? norm(sym.textContent) : '';
              const dataCh = norm(cell.dataset.chord);
              return String(cell.dataset.section || '') === String(event.section || '')
                && Number(cell.dataset.bar) === Number(event.bar_in_section)
                && (
                  dataCh === wantShown
                  || dataCh === wantConcert
                  || symTxt === wantShown
                  || symTxt === wantConcert
                );
            }});
            if (!currentCell) {{
              currentCell = cells.find((cell) =>
                String(cell.dataset.section || '') === String(event.section || '')
                && Number(cell.dataset.bar) === Number(event.bar_in_section)
              );
            }}
            if (currentCell) {{
              currentCell.classList.add('current-chord');
              if (typeof event.subdivision_index === 'number') {{
                const subEl = currentCell.querySelector(
                  '.sub-chord[data-sub="' + event.subdivision_index + '"]'
                );
                if (subEl) subEl.classList.add('active-sub');
              }}
              const card = currentCell.closest('.section-card');
              if (card) card.classList.add('current');
              const banner = scope.querySelector
                ? scope.querySelector('.now-playing')
                : scopeDoc.querySelector('.now-playing');
              if (banner) {{
                const label = (typeof event.subdivision_index === 'number')
                  ? (shownChord + '  (' + (event.subdivision_index + 1)
                    + '/' + event.subdivision_count + ')')
                  : (shownChord || '-');
                banner.textContent = 'Now Playing: ' + (event.section || 'Section')
                  + ' | Bar ' + event.bar_in_section + ' | ' + label;
              }}
              try {{
                if (force || (act && !act.paused)) {{
                  kcScrollChartCell(currentCell, scope);
                }}
              }} catch (eS) {{}}
            }}
            // Drive the live-follow iframe highlighter (real visible sheet).
            try {{
              if (tgt.win && typeof tgt.win.__kcTickHighlight === 'function') {{
                tgt.win.__kcTickHighlight(true);
              }} else if (tgt.win && typeof tgt.win.__kcSyncHighlightAt === 'function') {{
                tgt.win.__kcSyncHighlightAt(t);
              }}
            }} catch (eWin) {{}}
          }} catch (eTgt) {{}}
        }});
      }} catch (e) {{}}
    }}
    function kcScrollChartCell(cell, scope) {{
      try {{
        if (!cell) return;
        // The musician's hand wins inside the chart too (user, 2026-12-10): the same hold as the page, from the one
        // controller. This box was scrolled at every chord, whatever the musician was doing.
        try {{
          const ctl = (window.top || parentWin).__lsFollow;
          if (ctl && ctl.suspended && ctl.suspended()) return;
        }} catch (eHold) {{}}
        const doc = (cell.ownerDocument || parentDoc);
        const win = doc.defaultView || parentWin;
        const chartRoot = cell.closest('#kc-lead-sheet-host')
          || cell.closest('#kc-lead-sheet-slot')
          || cell.closest('.live-follow-shell')
          || cell.closest('#live-chart-root')
          || cell.closest('.backing-chart-sheet')
          || ((scope && scope.nodeType === 1
            && (scope.id === 'kc-lead-sheet-host' || scope.id === 'kc-lead-sheet-slot'
              || (scope.classList && scope.classList.contains('live-follow-shell'))))
              ? scope : null);
        // No chart root → do not scroll (parent scrollIntoView buried Pause).
        if (!chartRoot) return;
        let target = null;
        let p = cell.parentElement;
        while (p && p !== doc.body && p !== doc.documentElement) {{
          if (!chartRoot.contains(p) && p !== chartRoot) break;
          let oy = '';
          try {{ oy = String((win.getComputedStyle(p).overflowY || '')).toLowerCase(); }} catch (eOy) {{}}
          if ((oy === 'auto' || oy === 'scroll' || oy === 'overlay')
              && p.scrollHeight > p.clientHeight + 8) {{
            target = p;
            break;
          }}
          if (p === chartRoot) break;
          p = p.parentElement;
        }}
        if (!target) return;
        // Refuse Streamlit page scrollers — those hide the Pause row.
        try {{
          const tid = String(target.getAttribute && target.getAttribute('data-testid') || '');
          const cls = String(target.className || '');
          if (tid === 'stMain' || tid === 'stAppViewContainer'
              || /\\bstMain\\b|\\bmain\\b|appview-container/i.test(cls)
              || target === parentDoc.body
              || target === parentDoc.documentElement) {{
            return;
          }}
        }} catch (eRej) {{ return; }}
        const cRect = cell.getBoundingClientRect();
        const tRect = target.getBoundingClientRect();
        if (!tRect.height) return;
        const midDelta = (cRect.top + cRect.height / 2) - (tRect.top + tRect.height / 2);
        if (Math.abs(midDelta) > 12) {{
          target.scrollTop = Number(target.scrollTop || 0) + midDelta;
        }}
      }} catch (eScr) {{}}
    }}
    function kcPinTransportRow() {{
      try {{
        const pauseRoot = parentDoc.querySelector(
          '[class*="st-key-backing_key_cycle_pause_btn"]'
        );
        if (!pauseRoot) return;
        let row = pauseRoot.parentElement;
        for (let i = 0; i < 8 && row; i++) {{
          const kids = row.children ? row.children.length : 0;
          // Streamlit horizontal columns wrapper typically has 4 children.
          if (kids >= 4 && kids <= 6) break;
          row = row.parentElement;
        }}
        if (!row) row = pauseRoot;
        if (row.getAttribute('data-kc-transport-pin') === '1') return;
        row.setAttribute('data-kc-transport-pin', '1');
        row.style.position = 'sticky';
        row.style.top = '3.25rem';
        row.style.zIndex = '10050';
        try {{
          const bg = parentWin.getComputedStyle(parentDoc.body).backgroundColor;
          if (bg) row.style.background = bg;
        }} catch (eBg) {{}}
      }} catch (ePin) {{}}
    }}
    try {{ parentWin.__kcPinTransportRow = kcPinTransportRow; }} catch (ePinW) {{}}
    function kcFollowLoop() {{
      kcUpdateChordHighlight(false);
      const act = activeAudio();
      if (act && !act.paused && !act.ended) {{
        _kcFollowRaf = parentWin.requestAnimationFrame(kcFollowLoop);
      }} else {{
        _kcFollowRaf = null;
      }}
    }}
    function restartChordFollow(optTime) {{
      try {{
        if (_kcFollowRaf) {{
          try {{ parentWin.cancelAnimationFrame(_kcFollowRaf); }} catch (eC) {{}}
          _kcFollowRaf = null;
        }}
        _kcFollowLastIdx = null;
        if (optTime != null && isFinite(Number(optTime))) {{
          parentWin.__kcFollowForceTime = Number(optTime);
        }} else {{
          try {{ delete parentWin.__kcFollowForceTime; }} catch (eD) {{ parentWin.__kcFollowForceTime = 0; }}
        }}
        kcUpdateChordHighlight(true);
        const act = activeAudio();
        if (act && !act.paused && !act.ended) {{
          _kcFollowRaf = parentWin.requestAnimationFrame(kcFollowLoop);
        }}
      }} catch (e) {{}}
    }}
    function setFollowTimeline(timeline) {{
      try {{
        const tl = Array.isArray(timeline) ? timeline : [];
        // Refuse empty arrays — they wipe a good audible timeline and leave
        // Current/Next Chord on the iframe's embedded prior-key const.
        if (!tl.length) return;
        parentWin.__kcFollowTimeline = tl;
        // Keep every live-follow iframe's karaoke timeline in lockstep with the
        // audible buffer. A Streamlit remount otherwise keeps the prior key's
        // embedded const timeline in live-chord / live-next.
        try {{
          parentDoc.querySelectorAll('iframe').forEach((frame) => {{
            try {{
              const win = frame.contentWindow;
              const doc = frame.contentDocument;
              if (!win || !doc || !doc.getElementById('live-chord')) return;
              win.__karaokeTimeline = tl;
              win.__kcFollowTimeline = tl;
              if (typeof win.__kcSyncHighlightAt === 'function') {{
                try {{
                  const act = activeAudio();
                  const t = act ? Number(act.currentTime || 0) : 0;
                  win.__kcSyncHighlightAt(t);
                }} catch (eH) {{}}
              }}
            }} catch (eF) {{}}
          }});
        }} catch (eI) {{}}
      }} catch (e) {{}}
    }}
    function followTimelineForAudible(cmd, audibleKey) {{
      // Resolve the transposed event timeline that belongs to the audible key.
      // Never return a Python followTimeline stamped for a different sounding.
      const want = String(audibleKey || '').trim();
      const cmdKey = String((cmd && cmd.sounding) || '').trim();
      if (want && cmdKey && want !== cmdKey) {{
        try {{
          const cached = parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[want];
          if (Array.isArray(cached) && cached.length) return cached;
        }} catch (eC) {{}}
        return null;
      }}
      if (cmd && Array.isArray(cmd.followTimeline) && cmd.followTimeline.length) {{
        return cmd.followTimeline;
      }}
      const key = want || cmdKey;
      if (key) {{
        try {{
          const cached = parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[key];
          if (Array.isArray(cached) && cached.length) return cached;
        }} catch (eC2) {{}}
      }}
      return null;
    }}
    function adoptCmdFollowTimeline(cmd, audibleKey) {{
      const tl = followTimelineForAudible(cmd, audibleKey);
      if (!tl) return false;
      setFollowTimeline(tl);
      try {{
        parentWin.__kcTimelineByKey = parentWin.__kcTimelineByKey || {{}};
        const k = String(audibleKey || (cmd && cmd.sounding) || '').trim();
        if (k) parentWin.__kcTimelineByKey[k] = tl;
      }} catch (eK) {{}}
      return true;
    }}
    // A cycle chart names its own key (data-kc-chart-key). It is shown only
    // under that key: a fallback once put C's grid on screen labelled G, and
    // the sync below then trusted the label and never repaired it.
    function chartKeyOfHtml(html) {{
      const m = String(html || '').match(/data-kc-chart-key="([^"]*)"/);
      return m ? m[1] : '';
    }}
    function shownChartKey() {{
      let k = '';
      parentDoc.querySelectorAll('iframe').forEach((frame) => {{
        try {{
          const root = frame.contentDocument && frame.contentDocument.getElementById('live-chart-root');
          const sh = root && root.querySelector('.backing-chart-sheet, .lead-sheet');
          if (sh && !k) k = String(sh.getAttribute('data-kc-chart-key') || '');
        }} catch (eF) {{}}
      }});
      return k;
    }}
    parentWin.__kcShownChartKey = shownChartKey;
    function applyLeadSheetHtml(html, sounding) {{
      try {{
        const key = String(sounding || '');
        const body = String(html || '').trim();
        const owner = chartKeyOfHtml(body);
        if (owner && key && owner !== key) {{
          parentWin.__kcChartRejects = Number(parentWin.__kcChartRejects || 0) + 1;
          return;
        }}
        // Tear down the mistaken a58b53c parent host — it showed only the raw
        // Backing-chart dump and hid the real live-follow lead sheet.
        try {{ teardownLeadSheetHost(); }} catch (eTD) {{}}
        try {{
          const junk = parentDoc.getElementById('kc-full-chart-host');
          if (junk) junk.remove();
          const live = parentDoc.getElementById('kc-chart-live');
          if (live) live.remove();
        }} catch (eJ) {{}}
        if (!body) {{
          syncHighlight(key);
          try {{ restartChordFollow(0); }} catch (eR0) {{}}
          return;
        }}
        let applied = false;
        // Prefer the live-follow iframe (#live-chart-root) — same renderer as Off.
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const win = frame.contentWindow;
            const doc = frame.contentDocument;
            if (!doc) return;
            if (win && typeof win.__kcApplyLeadSheetHtml === 'function') {{
              if (win.__kcApplyLeadSheetHtml(body, key)) {{
                applied = true;
                try {{ win.__kcRestartChordFollow(0); }} catch (eRS) {{}}
                return;
              }}
            }}
            const root = doc.getElementById('live-chart-root');
            if (!root) return;
            const wrap = doc.createElement('div');
            wrap.innerHTML = body;
            const neu = wrap.querySelector('.backing-chart-sheet, .lead-sheet') || wrap.firstElementChild;
            if (!neu) return;
            neu.setAttribute('data-kc-playing-key', key);
            const old = root.querySelector('.backing-chart-sheet, .lead-sheet');
            if (old) old.replaceWith(neu);
            else {{ root.innerHTML = ''; root.appendChild(neu); }}
            applied = true;
            try {{
              if (win && typeof win.__kcRestartChordFollow === 'function') win.__kcRestartChordFollow(0);
            }} catch (eRS2) {{}}
          }} catch (eF) {{}}
        }});
        // Never append a second chart into #backing-lead-sheet-anchor.
        if (!applied) {{
          parentWin.__kcPendingLeadSheetHtml = body;
          parentWin.__kcPendingLeadSheetKey = key;
        }} else {{
          try {{
            delete parentWin.__kcPendingLeadSheetHtml;
            delete parentWin.__kcPendingLeadSheetKey;
          }} catch (eP) {{}}
        }}
        syncHighlight(key);
        parentWin.__kcSheetKey = key;
        parentWin.__kcAudibleHold = key;
        if (parentWin.__kcClickT0) {{
          parentWin.__kcChartMs = kcNow() - Number(parentWin.__kcClickT0);
        }}
        try {{
          const act = activeAudio();
          restartChordFollow(act ? Number(act.currentTime || 0) : 0);
        }} catch (eRF) {{}}
      }} catch (e) {{
        try {{ syncHighlight(sounding); }} catch (e2) {{}}
      }}
    }}
    function applyChartHtml(html, sounding) {{
      // Prefer staged lead-sheet HTML, then fall back to the provided body.
      try {{
        const stage = parentDoc.getElementById('kc-chart-staged');
        const key = String(sounding || '');
        if (stage && stage.getAttribute('data-kc-ready') === '1'
            && (!key || stage.getAttribute('data-kc-playing-key') === key
                || !stage.getAttribute('data-kc-playing-key'))) {{
          const staged = stage.innerHTML;
          stage.removeAttribute('data-kc-ready');
          stage.innerHTML = '';
          applyLeadSheetHtml(staged || html, key);
          return;
        }}
        applyLeadSheetHtml(html, key);
      }} catch (e) {{
        try {{ syncHighlight(sounding); }} catch (e2) {{}}
      }}
    }}
    function activePlaybar() {{
      const bars = [...parentDoc.querySelectorAll('.ui-key-cycle-playbar')];
      if (!bars.length) return null;
      const cid = String(state.cycleId || '');
      if (cid) {{
        const match = bars.filter((b) => String(b.getAttribute('data-cycle-id') || '') === cid);
        if (match.length) return match[match.length - 1];
      }}
      // Prefer a bar that is not marked stale.
      const live = bars.filter((b) => b.getAttribute('data-kc-stale') !== '1');
      if (live.length) return live[live.length - 1];
      return bars[bars.length - 1];
    }}
    function pruneStalePlaybars() {{
      try {{
        const bars = [...parentDoc.querySelectorAll('.ui-key-cycle-playbar')];
        if (!bars.length) return null;
        const keep = activePlaybar() || bars[bars.length - 1];
        // Hide — do not remove — Streamlit-owned nodes (removal can break widgets).
        bars.forEach((b) => {{
          if (b !== keep) {{
            b.style.display = 'none';
            b.setAttribute('data-kc-stale', '1');
          }} else {{
            b.style.display = '';
            b.removeAttribute('data-kc-stale');
          }}
        }});
        return keep;
      }} catch (e) {{
        return activePlaybar();
      }}
    }}
    function syncPlaybarSequence(keys, sounding, displayKeys) {{
      try {{
        const seq = (Array.isArray(keys) ? keys : []).map((k) => String(k || '').trim()).filter(Boolean);
        const labels = (Array.isArray(displayKeys) ? displayKeys : [])
          .map((k) => String(k || '').trim());
        try {{
          state.sequence = seq;
          state.displaySequence = (labels.length === seq.length) ? labels : seq;
          // Track final-key so onEnded cannot wrap to the first neighbor.
          // From the page's OWN active take, as the applyCmd latch does: the server's key is the
          // key selected, not the take playing. A second-last take that ended inside a Pause holds
          // the server at the start of the final key; latching "final" from that ended the cycle
          // at Resume and the final key was never heard (test 2026-11-15, Gm -> Cm). The final key
          // ends the sequence only when ITS take completes (onEnded on the final key's take).
          // The server's key is used only while no take is loaded.
          try {{
            let pageKey = '';
            try {{
              const actF = activeAudio();
              if (actF && String(actF.getAttribute('src') || '').trim()) {{
                pageKey = String(actF.getAttribute('data-kc-sounding') || '').trim();
              }}
            }} catch (eActF) {{ pageKey = ''; }}
            const cur = pageKey || String(sounding || state.sounding || parentWin.__kcLastSounding || '').trim();
            if (seq.length && cur && cur === String(seq[seq.length - 1] || '').trim()) {{
              state.atFinalKey = true;
            }} else if (seq.length && cur && cur !== String(seq[seq.length - 1] || '').trim()) {{
              state.atFinalKey = false;
            }}
          }} catch (eFin) {{}}
        }} catch (eSt) {{}}
        const bar = pruneStalePlaybars();
        if (!bar) return;
        if (state.cycleId) bar.setAttribute('data-cycle-id', String(state.cycleId));
        if (seq.length) {{
          const joined = seq.join(',');
          const displayJoined = (labels.length === seq.length ? labels : seq).join(',');
          const priorDisplay = String(bar.getAttribute('data-display-seq') || '');
          // Only rewrite chips when Python has not already rendered this sequence.
          // Mutating Streamlit HTML is a last resort for orphaned prior fragments.
          if (
            String(bar.getAttribute('data-seq') || '') !== joined
            || priorDisplay !== displayJoined
          ) {{
            bar.setAttribute('data-seq', joined);
            bar.setAttribute('data-display-seq', displayJoined);
            let host = bar.querySelector('.ui-key-cycle-seq');
            if (!host) {{
              host = parentDoc.createElement('div');
              host.className = 'ui-key-cycle-seq';
              host.style.cssText = 'display:flex;flex-wrap:wrap;align-items:center;gap:.05rem;line-height:1.6';
              bar.appendChild(host);
            }}
            const s = String(sounding || state.sounding || '').trim();
            const shown = (labels.length === seq.length) ? labels : seq;
            host.innerHTML = seq.map((key, i) => {{
              const label = shown[i] || key;
              const on = s && key === s;
              const cls = on ? 'ui-key-cycle-chip ui-key-cycle-chip-on' : 'ui-key-cycle-chip';
              const cur = on ? ' data-current=\"1\"' : '';
              return '<span class=\"' + cls + '\" data-key=\"' + key
                + '\" data-display=\"' + label + '\"' + cur + '>' + label + '</span>';
            }}).join('');
          }}
        }}
        syncHighlight(sounding || state.sounding || '');
      }} catch (eSeq) {{}}
    }}
    function syncHighlight(sounding) {{
      try {{
        const s = String(sounding || '').trim();
        if (!s) return;
        const old = String(parentWin.__kcLastSounding || '');
        if (old !== s) {{
          try {{
            parentWin.__kcWriteTrace = parentWin.__kcWriteTrace || [];
            const act = activeAudio();
            parentWin.__kcWriteTrace.push({{
              t: performance.now(),
              trigger: 'syncHighlight',
              old: old,
              new: s,
              cycleId: String(state.cycleId || ''),
              passId: Number(state.passId || 0),
              audioId: act ? act.id : '',
              active: state.active,
              stack: (new Error()).stack.split('\\n').slice(0, 4).join(' | '),
            }});
            if (parentWin.__kcWriteTrace.length > 80) parentWin.__kcWriteTrace =
              parentWin.__kcWriteTrace.slice(-80);
          }} catch (eT) {{}}
        }}
        parentWin.__kcLastSounding = s;
        const bar = pruneStalePlaybars();
        const chips = bar
          ? bar.querySelectorAll('.ui-key-cycle-chip, span[data-key]')
          : [];
        chips.forEach((el) => {{
          const key = (el.getAttribute('data-key') || el.textContent || '').trim();
          const on = key === s;
          el.classList.toggle('ui-key-cycle-chip-on', on);
          el.classList.remove('ui-key-cycle-chip-pending', 'ui-key-cycle-chip-audible');
          if (on) el.setAttribute('data-current', '1');
          else el.removeAttribute('data-current');
        }});
        const meta = parentDoc.getElementById('kc-persistent-meta');
        if (meta) meta.innerHTML = 'Sounding <strong>' + s + '</strong>';
        if (bar) {{
          const soundingEl = bar.querySelector('.ui-key-cycle-sounding')
            || bar.querySelector('strong');
          if (soundingEl) soundingEl.textContent = s;
          // Key Cycling console: Current / Next / Sounding / capo follow the
          // sounding key on a seamless handoff, before Python re-renders.
          try {{
            const seqC = String(bar.getAttribute('data-seq') || '').split(',').map((k) => k.trim()).filter(Boolean);
            const parse = (name) => {{
              try {{ return JSON.parse(bar.getAttribute(name) || '[]'); }} catch (eJ) {{ return []; }}
            }};
            const labs = parse('data-kc-labels');
            const sounds = parse('data-kc-sounding-labels');
            const capos = parse('data-kc-capos');
            const pcOf = (tok) => {{
              const m = String(tok || '').trim().match(/^([A-G])([#b♯♭]?)(m?)/);
              if (!m) return '';
              const base = {{C:0,D:2,E:4,F:5,G:7,A:9,B:11}}[m[1]];
              const acc = (m[2] || '').replace('♯', '#').replace('♭', 'b');
              return String((base + (acc === '#' ? 1 : acc === 'b' ? 11 : 0)) % 12) + (m[3] || '');
            }};
            let ix = seqC.indexOf(s);
            if (ix < 0) ix = seqC.map(pcOf).indexOf(pcOf(s));
            const nC = seqC.length;
            if (ix >= 0 && nC) {{
              const nx = (ix + 1) % nC;
              const put = (cls, val) => {{
                const el = bar.querySelector(cls);
                if (el && val != null && String(val) !== '') el.textContent = String(val);
              }};
              put('.kc-console-current', labs[ix]);
              put('.kc-console-next', labs[nx]);
              put('.kc-console-sounding', sounds[ix]);
              put('.kc-console-next-sounding', sounds[nx]);
              if (capos.length === nC) {{
                put('.kc-console-capo', 'Fret ' + capos[ix]);
                put('.kc-console-next-capo', 'Fret ' + capos[nx]);
              }}
              put('.kc-console-position', String(ix + 1) + ' / ' + String(nC));
              // The sidebar's CURRENT readouts (Sounding Key, Capo Fret) move with the console.
              try {{
                parentDoc.querySelectorAll('[data-kc-live="sounding"]').forEach((el) => {{
                  if (sounds[ix]) el.textContent = String(sounds[ix]);
                }});
                if (capos.length === nC && capos[ix] !== '') {{
                  parentDoc.querySelectorAll('[data-kc-live="capo"]').forEach((el) => {{
                    el.textContent = String(capos[ix]);
                  }});
                }}
              }} catch (eSide) {{}}
              try {{
                const ring = bar.querySelector('.kc-ring');
                if (ring) ring.style.setProperty('--kc-p', String((100 * (ix + 1)) / nC) + '%');
                bar.querySelectorAll('.kc-dot').forEach((d) => {{
                  const i = Number(d.getAttribute('data-i'));
                  d.classList.toggle('is-now', i === ix);
                  d.classList.toggle('is-next', i === nx);
                }});
              }} catch (eRing) {{}}
            }}
          }} catch (eCon) {{}}
          // Shape mode: derived capo fret must track sounding on seamless
          // advances (Streamlit may not remount the playbar HTML).
          try {{
            const mode = String(bar.getAttribute('data-chart-mode') || '').trim();
            const shape = String(
              bar.getAttribute('data-shape-tonic')
              || (bar.querySelector('.ui-key-cycle-shape-tonic') || {{}}).textContent
              || ''
            ).trim();
            const fretEl = bar.querySelector('.ui-key-cycle-capo-fret');
            if (mode === 'shape' && shape && fretEl) {{
              const pc = (tok) => {{
                const m = String(tok || '').trim().match(/^([A-G])([#b♯♭]?)/i);
                if (!m) return -1;
                const letter = m[1].toUpperCase();
                const acc = (m[2] || '').replace('♯', '#').replace('♭', 'b');
                const base = {{C:0,D:2,E:4,F:5,G:7,A:9,B:11}}[letter];
                if (base == null) return -1;
                if (acc === '#') return (base + 1) % 12;
                if (acc === 'b') return (base + 11) % 12;
                return base;
              }};
              const a = pc(shape);
              const b = pc(s);
              if (a >= 0 && b >= 0) {{
                fretEl.textContent = String((b - a + 12) % 12);
              }}
            }}
          }} catch (eCapo) {{}}
        }}
      }} catch (e) {{}}
    }}
    parentWin.__kcSyncHighlight = syncHighlight;
    parentWin.__kcSyncPlaybarSequence = syncPlaybarSequence;
    parentWin.__kcPruneStalePlaybars = pruneStalePlaybars;
    parentWin.__kcRestartChordFollow = restartChordFollow;
    parentWin.__kcSetFollowTimeline = setFollowTimeline;
    parentWin.__kcEnsureLeadSheetHost = ensureLeadSheetHost;
    parentWin.__kcTeardownLeadSheetHost = teardownLeadSheetHost;
    parentWin.__kcActiveAudio = activeAudio;
    function abortTransportPlayback(opts) {{
      opts = opts || {{}};
      cancelPendingPlays();
      state.userPaused = true;
      try {{ parentWin.sessionStorage.setItem('kc_user_paused', '1'); }} catch (eSS) {{}}
      // Pause must cancel an in-flight playKick grace — otherwise
      // syncVisibleTransport treats playKick as "playing" and clears the hold
      // (audio stays paused, labels stay Pause, userPaused=false).
      try {{ state.playKickUntil = 0; }} catch (eKick) {{}}
      try {{ parentWin.__kcTransportPaused = true; }} catch (eTP) {{}}
      // Cancel a handoff already in flight: its callbacks (beginPlay / kickPlay,
      // the seek fallback, the re-kick) each check only that the token is still
      // theirs. Browser trace 2026-11-14: a Pause ~1 s before an automatic
      // change let that handoff start the next take behind the Pause (heard Dm,
      // Gm sounding 1 s later, server frozen on Gm) in 3 of 6 Lead Sheet rounds.
      state.handoffToken = null;
      state.pendingHandoff = null;
      state.swapping = false;
      state.ending = false;
      state._onEndedGate = false;
      state.swapStartedAt = 0;
      state._kcLatePrepAt = 0;
      // A wait for a late next take (onEnded's trySwap) belongs to the playing it was started in:
      // Stop / Pause end it, so a take that arrives afterwards never starts behind them.
      state._kcEndWait = Number(state._kcEndWait || 0) + 1;
      try {{
        // In-flight acks of automatic handoffs die with the Pause. A Previous / Next is the
        // musician's move and must still reach Python, also one pressed just before the Pause
        // (a cold Next the server has not taken yet: dropping it left the server on the old key,
        // trace seq390_3): this hold enforcement runs every tick while paused and used to erase it.
        // Python keeps the transport as the musician left it (see _apply_manual_nav_ack).
        const keepNav = (parentWin.__kcPendingPlayingAckQueue || []).filter((a) => a && a.manualSwitch);
        parentWin.__kcPendingPlayingAckQueue = keepNav;
        parentWin.__kcPendingPlayingAck = keepNav.length ? keepNav[keepNav.length - 1] : null;
        parentWin.__backingKeyCyclePassConsumed = null;
      }} catch (eAck) {{}}
      try {{ clearHandoffCookie(); }} catch (eC) {{}}
      try {{
        const a0 = parentDoc.getElementById('kc-buf-0');
        const a1 = parentDoc.getElementById('kc-buf-1');
        if (a0) {{
          a0.pause();
          if (opts.seekZero) {{ try {{ a0.currentTime = 0; }} catch (eZ0) {{}} }}
        }}
        if (a1) {{
          a1.pause();
          if (opts.seekZero) {{ try {{ a1.currentTime = 0; }} catch (eZ1) {{}} }}
        }}
      }} catch (eP) {{}}
    }}
    parentWin.__kcHardStop = function () {{
      const t0 = Number(parentWin.__kcClickT0 || kcNow());
      kcClearPendingTake();  // Stop ends the wait too: nothing is played when it arrives
      abortTransportPlayback({{ seekZero: false }});
      // Commands up to this epoch were built before the Stop (see applyCmd), and
      // so is every running command of this same cycle until the server's own off.
      state.stoppedEpoch = Number(state.epoch);
      try {{
        state.stoppedCycleId = String(state.cycleId || (parentWin.__kcLastCmd || {{}}).cycleId || '');
      }} catch (eSc) {{ state.stoppedCycleId = ''; }}
      state.stoppedAt = Date.now();
      parentWin.__kcLastStopMs = kcNow() - t0;
      try {{
        const act = activeAudio();
        parentWin.__kcLastStopT = act ? Number(act.currentTime || 0) : null;
      }} catch (eT) {{ parentWin.__kcLastStopT = null; }}
      try {{
        if (typeof parentWin.__kcSyncVisibleTransport === 'function') parentWin.__kcSyncVisibleTransport();
      }} catch (eV) {{}}
    }};
    // Seek dual-buffer clock while staying stopped — used when an explicit
    // hold is required. "Back to loop start" prefers __kcSeekAndPlay below.
    parentWin.__kcSeekKeepPaused = function (seconds) {{
      const t = Math.max(0, Number(seconds || 0));
      abortTransportPlayback({{ seekZero: false }});
      // Keep muted while stopped so a remount cannot briefly sound.
      try {{
        const a0 = parentDoc.getElementById('kc-buf-0');
        const a1 = parentDoc.getElementById('kc-buf-1');
        [a0, a1].forEach((el) => {{
          if (!el) return;
          try {{ el.pause(); }} catch (eP) {{}}
          try {{ el.muted = true; }} catch (eM) {{}}
          try {{ el.currentTime = t; }} catch (eT) {{}}
        }});
      }} catch (eBuf) {{}}
      try {{ parentWin.__kcFollowForceTime = t; }} catch (eF) {{}}
      try {{ parentWin.__kcLastSeekT = t; }} catch (eLS) {{}}
      // Do not force Resume to t=0 after an explicit loop-start seek.
      try {{ parentWin.__kcForceResumeFromStart = false; }} catch (eFr) {{}}
      try {{ restartChordFollow(t); }} catch (eR) {{}}
      try {{
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const doc = frame.contentDocument;
            if (!doc || !doc.querySelector('.live-follow-shell')) return;
            const live = doc.getElementById('live-audio');
            if (live) {{
              try {{ live.pause(); }} catch (eL) {{}}
            }}
            const win = frame.contentWindow;
            if (win && typeof win.__kcSyncHighlightAt === 'function') {{
              win.__kcSyncHighlightAt(t);
            }}
          }} catch (eI) {{}}
        }});
      }} catch (eIF) {{}}
      try {{
        if (typeof parentWin.__kcSyncVisibleTransport === 'function') parentWin.__kcSyncVisibleTransport();
      }} catch (eV) {{}}
      try {{
        const act = activeAudio();
        parentWin.__kcLastSeekT = act ? Number(act.currentTime || 0) : t;
      }} catch (eT2) {{ parentWin.__kcLastSeekT = t; }}
      return parentWin.__kcLastSeekT;
    }};
    parentWin.__kcAlignStreamlitResume = function () {{
      // Only for SeekAndPlay from Held: Streamlit must leave Held once audio is
      // already audible. Never use this during Live Resume (that path clicks
      // Streamlit once up front). Require Resume label + audible + quiet click.
      try {{
        if (parentWin.__kcResumeAlignArmed !== true) return;
        parentWin.__kcResumeAlignArmed = false;
        let audible = false;
        try {{
          audible = (typeof anyAudibleBuffer === 'function' && anyAudibleBuffer())
            || (typeof anyBufferRunning === 'function' && anyBufferRunning());
        }} catch (eA) {{ audible = false; }}
        if (!audible) return;
        const b = parentDoc.querySelector(
          '[class*="st-key-backing_key_cycle_pause_btn"] button'
        );
        if (!b) return;
        if (kcPauseBtnMode(b) !== 'resume') return;
        parentWin.__kcSkipPauseHandler = true;
        try {{ b.click(); }} catch (eClk) {{}}
        window.setTimeout(() => {{
          try {{ parentWin.__kcSkipPauseHandler = false; }} catch (eS) {{}}
          try {{ syncVisibleTransport(); }} catch (eV) {{}}
        }}, 600);
      }} catch (eAl) {{}}
    }};
    // Seek to t within the CURRENT key's current arrangement, then play.
    // Used by Live Follow "Back to loop start" — never advances the cycle key.
    parentWin.__kcSeekAndPlay = function (seconds) {{
      const t = Math.max(0, Number(seconds || 0));
      // Capture Held before kicks/sync rewrite the cycle label to Pause.
      let needStreamlitResume = false;
      try {{
        const b0 = parentDoc.querySelector(
          '[class*="st-key-backing_key_cycle_pause_btn"] button'
        );
        if (b0) {{
          if (kcPauseBtnMode(b0) === 'resume') needStreamlitResume = true;
        }}
      }} catch (eLab0) {{}}
      try {{
        if (state.userPaused
            || parentWin.sessionStorage.getItem('kc_user_paused') === '1') {{
          needStreamlitResume = true;
        }}
      }} catch (eHold0) {{}}
      try {{
        state.userPaused = false;
        parentWin.sessionStorage.setItem('kc_user_paused', '0');
      }} catch (eClr) {{}}
      // Grace window so syncVisibleTransport does not invent a hold while the
      // buffer is paused between seek and the play() kick (esp. at t≈0).
      try {{ state.playKickUntil = Date.now() + 4500; }} catch (eKick) {{}}
      try {{ parentWin.__kcForceResumeFromStart = false; }} catch (eFr) {{}}
      try {{ parentWin.__kcFollowForceTime = t; }} catch (eF) {{}}
      try {{ parentWin.__kcLastSeekT = t; }} catch (eLS) {{}}
      // Invalidate the Pause hold stamp — a Streamlit Held→Running remount
      // otherwise calls ResumeAudio which prefers __kcLastPauseT and undoes
      // Back-to-loop-start (seek 0 then jump back to ~27s).
      try {{ parentWin.__kcLastPauseT = t; }} catch (eLP) {{}}
      try {{ parentWin.__kcTransportPaused = false; }} catch (eTP) {{}}
      try {{ parentWin.__kcHadAudible = true; }} catch (eHad) {{}}
      try {{ state._silentSince = 0; }} catch (eSil) {{}}
      let act = activeAudio();
      if (!act) {{
        try {{
          act = parentDoc.getElementById('kc-buf-0')
            || parentDoc.getElementById('kc-buf-1');
        }} catch (eA) {{ act = null; }}
      }}
      // Only the take that plays is unmuted (as the console Resume does).
      if (act) kcKeepOthersMuted(act);
      if (act) {{
        try {{ act.pause(); }} catch (eP) {{}}
        try {{ act.muted = false; act.volume = 1; }} catch (eUm) {{}}
        try {{ restartChordFollow(t); }} catch (eR) {{}}
        const myGen = state.playGen;
        // Once the take plays from t it is left alone: the follow-up kicks (0.25 / 0.6 / 1.2 / 2 s) re-seeked it to
        // t whenever it had moved 0.35 s on -- the first half second played three times (page test 2026-12-11).
        let startedAtT = false;
        try {{ act.addEventListener('playing', () => {{ startedAtT = true; }}, {{ once: true }}); }} catch (eSt) {{}}
        const kick = () => {{
          if (!state.enabled || myGen !== state.playGen) return;
          if (startedAtT && !act.paused) return;
          try {{
            state.userPaused = false;
            parentWin.sessionStorage.setItem('kc_user_paused', '0');
            state.playKickUntil = Date.now() + 1500;
          }} catch (eClr2) {{}}
          try {{ act.muted = false; act.volume = 1; }} catch (eU2) {{}}
          try {{
            if (!startedAtT && Math.abs(Number(act.currentTime || 0) - t) > 0.35) {{
              act.currentTime = t;
            }}
          }} catch (eSeek) {{}}
          const p = act.play();
          if (p && p.then) p.catch(() => {{}});
          try {{ syncVisibleTransport(); }} catch (eVKick) {{}}
          try {{
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const win = frame.contentWindow;
                if (win && typeof win.__kcRestartChordFollow === 'function') {{
                  win.__kcRestartChordFollow(t);
                }}
                if (win && typeof win.__kcSyncLeadSheetTransport === 'function') {{
                  win.__kcSyncLeadSheetTransport();
                }}
              }} catch (eIR) {{}}
            }});
          }} catch (eIF) {{}}
        }};
        const afterSeek = () => {{
          if (act.readyState >= 2) kick();
          else {{
            act.addEventListener('canplay', kick, {{ once: true }});
            window.setTimeout(kick, 120);
          }}
        }};
        let seekArmed = false;
        try {{
          const onSeeked = () => {{
            if (seekArmed) return;
            seekArmed = true;
            afterSeek();
          }};
          act.addEventListener('seeked', onSeeked, {{ once: true }});
          act.currentTime = t;
          window.setTimeout(() => {{
            if (!seekArmed) {{
              seekArmed = true;
              afterSeek();
            }}
          }}, 180);
        }} catch (eT) {{
          afterSeek();
        }}
        // Immediate + follow-up kicks — do not wait on a single seeked event.
        window.setTimeout(kick, 0);
        window.setTimeout(kick, 250);
        window.setTimeout(kick, 600);
        window.setTimeout(kick, 1200);
        window.setTimeout(kick, 2000);
        window.setTimeout(() => {{
          if (!state.enabled || myGen !== state.playGen) return;   // a Pause / Stop since: it stays
          try {{
            act.muted = false; act.volume = 1;
            if (act.paused) {{
              const p2 = act.play();
              if (p2 && p2.catch) p2.catch(() => {{}});
            }}
            syncVisibleTransport();
          }} catch (eLate) {{}}
        }}, 400);
        window.setTimeout(() => {{
          if (!state.enabled || myGen !== state.playGen) return;   // a Pause / Stop since: it stays
          try {{
            act.muted = false; act.volume = 1;
            if (act.paused) {{
              const p3 = act.play();
              if (p3 && p3.catch) p3.catch(() => {{}});
            }}
            syncVisibleTransport();
          }} catch (eLate2) {{}}
        }}, 1600);
        // Align only when still Resume after seek kicks (SeekAndPlay Held path).
        try {{ parentWin.__kcResumeAlignArmed = !!needStreamlitResume; }} catch (eArm) {{}}
        window.setTimeout(() => {{
          try {{
            if (typeof parentWin.__kcAlignStreamlitResume === 'function') {{
              parentWin.__kcAlignStreamlitResume();
            }}
          }} catch (eAlS) {{}}
        }}, 1000);
      }}
      try {{
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const win = frame.contentWindow;
            if (win && typeof win.__kcSyncHighlightAt === 'function') {{
              win.__kcSyncHighlightAt(t);
            }}
          }} catch (eI) {{}}
        }});
      }} catch (eIF0) {{}}
      // Leave Held once — delay past Pause remount (same race as Live Resume).
      if (needStreamlitResume) {{
        window.setTimeout(() => {{
          try {{
            const b = parentDoc.querySelector(
              '[class*="st-key-backing_key_cycle_pause_btn"] button'
            );
            if (!b) return;
            parentWin.__kcSkipPauseHandler = true;
            try {{ b.click(); }} catch (eClk) {{}}
            window.setTimeout(() => {{
              try {{ parentWin.__kcSkipPauseHandler = false; }} catch (eC) {{}}
              try {{ syncVisibleTransport(); }} catch (eV) {{}}
            }}, 800);
          }} catch (eB) {{}}
        }}, 350);
      }}
      [100, 300, 600, 1200].forEach((ms) => {{
        window.setTimeout(() => {{
          try {{ syncVisibleTransport(); }} catch (eV) {{}}
        }}, ms);
      }});
      try {{ syncVisibleTransport(); }} catch (eV0) {{}}
      return t;
    }};
    // The live player (the Lead Sheet's Pause / Resume button) presses the Key Cycling
    // Pause button itself: the same gesture, handler, card command and server toggle as
    // a click on the console, so the sounding key, the stale-command guard and a press
    // in a silent handoff gap are handled once, for both controls. Synchronous: the
    // live player's own delayed click was scheduled on this bridge frame, which a
    // Streamlit rerun replaces -- the timer died with it, the server stayed Held and the
    // resumed audio was silenced again 1-3 s later.
    parentWin.__kcPressCycleTransport = function () {{
      try {{
        const all = [...parentDoc.querySelectorAll('[class*="st-key-backing_key_cycle_pause_btn"] button')];
        const b = all.find((x) => x.offsetParent !== null) || all[0];
        if (!b || b.disabled) return false;
        // A press of its own, even while a touch press on the button is still open (kcGesturePress).
        parentWin.__kcCodePress = true;
        try {{ b.click(); }} finally {{ parentWin.__kcCodePress = false; }}
        return true;
      }} catch (ePress) {{ return false; }}
    }};
    // Would a press of the Key Cycling Pause button Pause now (the console's own decision)?
    function kcLivePressPauses() {{
      try {{
        if (typeof parentWin.__kcCyclePressPauses === 'function') return !!parentWin.__kcCyclePressPauses();
      }} catch (eDec) {{}}
      try {{
        return kcPauseBtnMode(parentDoc.querySelector('[class*="st-key-backing_key_cycle_pause_btn"] button')) === 'pause';
      }} catch (eMode) {{ return false; }}
    }}
    parentWin.__kcRequestCycleResume = function () {{
      // Live Resume: one press of the console's button, only when that press resumes.
      if (kcLivePressPauses()) return;  // already playing
      if (!parentWin.__kcPressCycleTransport()) {{
        try {{ if (typeof parentWin.__kcResumeAudio === 'function') parentWin.__kcResumeAudio(); }} catch (eR) {{}}
      }}
    }};
    parentWin.__kcPauseAudio = function () {{
      // Capture hold position BEFORE silencing — Resume must continue here,
      // never jump to a stale __kcLastSeekT (loop-start left that at 0).
      let holdT = null;
      try {{
        const act0 = activeAudio();
        if (act0) holdT = Number(act0.currentTime || 0);
      }} catch (eH0) {{ holdT = null; }}
      abortTransportPlayback({{ seekZero: false }});
      try {{
        const a0 = parentDoc.getElementById('kc-buf-0');
        const a1 = parentDoc.getElementById('kc-buf-1');
        [a0, a1].forEach((el) => {{
          if (!el) return;
          try {{ el.pause(); }} catch (eP) {{}}
          // Keep muted so a remount cannot briefly double-hear before hold applies.
          try {{ el.muted = true; }} catch (eM) {{}}
          if (holdT != null && isFinite(holdT)) {{
            try {{ el.currentTime = holdT; }} catch (eT) {{}}
          }}
        }});
      }} catch (eAll) {{}}
      try {{
        if (holdT != null && isFinite(holdT)) {{
          parentWin.__kcLastPauseT = holdT;
          parentWin.__kcLastSeekT = holdT;
          parentWin.__kcFollowForceTime = holdT;
          parentWin.__kcForceResumeFromStart = false;
        }}
      }} catch (eHold) {{}}
      try {{ silenceLeadSheetIframes(false); }} catch (eLS) {{}}
      try {{ syncVisibleTransport(); }} catch (eV) {{}}
    }};
    parentWin.__kcRequestCyclePause = function () {{
      // Live Pause: one press of the console's button, only when that press pauses
      // (a held player is left alone -- the server toggles on that click). It used to
      // pause the audio itself and send its own click, skipping the card's sounding
      // key and stale-command guard: a take starting in a handoff gap leaked through
      // and the paused key could freeze one behind.
      if (!kcLivePressPauses()) return;  // already paused
      if (!parentWin.__kcPressCycleTransport()) {{
        try {{ parentWin.__kcPauseAudio(); }} catch (eP) {{}}
      }}
    }};
    parentWin.__kcResumeAudio = function (opts) {{
      // Pending Practice Key / arrangement regeneration: the buffer in hand belongs to
      // the OLD position. A user Resume must not un-pause it (the old key would sound
      // while Python already accepted the new one); Streamlit still gets the click and
      // the new WAV starts playing once it is installed. Back to loop start passes force.
      try {{
        const forced = !!(opts && opts.force);
        if (!forced && parentDoc.querySelector('.ui-key-cycle-playbar[data-hold-stale="1"]')) {{
          parentWin.__kcStaleResumeBlocked = Number(parentWin.__kcStaleResumeBlocked || 0) + 1;
          try {{ syncVisibleTransport(); }} catch (eBl) {{}}
          return;
        }}
      }} catch (eStaleHold) {{}}
      // The final key's take completed: the cycle has ended, and nothing here replays that take
      // (the card's Play starts a new cycle). Its element may have been reloaded to 0 since.
      if (finalTakeCompleted()) {{
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'resume_refused_final_completed',
            key: String((state.finalCompleted || {{}}).key || '') }});
        }} catch (eRd) {{}}
        try {{ syncVisibleTransport(); }} catch (eRv) {{}}
        return;
      }}
      const t0 = parentWin.__kcClickT0 || kcNow();
      cancelPendingPlays();
      state.userPaused = false;
      try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS) {{}}
      // Long enough that Streamlit Held→Running remount cannot silent-latch
      // Pause again before play() is audible (Resume was no-oping after Pause).
      try {{ state.playKickUntil = Date.now() + 4500; }} catch (eKick) {{}}
      try {{ parentWin.__kcTransportPaused = false; }} catch (eTP) {{}}
      try {{ parentWin.__kcHadAudible = true; }} catch (eHad) {{}}
      try {{ state._silentSince = 0; }} catch (eSil) {{}}
      // Only the take that resumes is unmuted (below, once chosen). Unmuting both buffers made the idle one -- the
      // next key, which Pause also moved to the held time -- audible whenever its muted warm-up was running: both
      // keys at once at the held place, and the page could then take the next key for the one heard (Resume
      // "continued in the next key", cloud 2026-12-10; page test 2026-12-11: Gm+Cm at 3.4 s on Dev).
      let act = activeAudio();
      if (!act) {{
        try {{
          const fallback = parentDoc.getElementById('kc-buf-0')
            || parentDoc.getElementById('kc-buf-1');
          if (fallback) {{
            state.active = fallback.id === 'kc-buf-1' ? 1 : 0;
            act = fallback;
          }}
        }} catch (eFb) {{ act = null; }}
      }}
      if (!act) return;
      kcKeepOthersMuted(act);
      // A take the musician is waiting for (a cold Previous / Next, or a start a Pause held):
      // Resume plays that key from its start. The active element still holds the key that was
      // left, and un-pausing it played that key (trace seq390_11). Not named by the server yet:
      // nothing plays now; its start, when it comes, plays (the hold is cleared above).
      const pendR = kcPendingTake();
      if (pendR) {{
        if (!pendR.url) {{
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'resume_waits_for_pending_take', key: pendR.key }});
          }} catch (eRw) {{}}
          try {{ syncVisibleTransport(); }} catch (eRwv) {{}}
          return;
        }}
        try {{
          act.pause();
          act.setAttribute('data-kc-url', pendR.url);
          act.setAttribute('data-kc-sounding', pendR.key);
          act.preload = 'auto';
          act.src = pendR.url;
          state.playingUrl = pendR.url;
          act.load();
          parentWin.__kcForceResumeFromStart = true;
          parentWin.__kcLastSounding = pendR.key;
          try {{ syncHighlight(pendR.key); }} catch (eRhl) {{}}
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'resume_plays_pending_take', key: pendR.key }});
        }} catch (eRp) {{}}
        kcClearPendingTake();
      }}
      // Fresh-session Resume often has empty buffers; load last known URL.
      try {{
        const want = String(
          state.playingUrl
          || (parentWin.__kcLastCmd && parentWin.__kcLastCmd.currentUrl)
          || act.getAttribute('data-kc-url')
          || ''
        ).trim();
        const have = String(act.currentSrc || act.src || '').trim();
        if (want && (!have || (want && have && want !== have && !have.endsWith(want) && !want.endsWith(have)))) {{
          act.setAttribute('data-kc-url', want);
          act.preload = 'auto';
          act.src = want;
          state.playingUrl = want;
          act.load();
        }}
      }} catch (eSrc) {{}}
      // Resume from the held place. Prefer last Pause / buffer currentTime.
      // Never blindly re-apply a stale loop-start __kcLastSeekT (that made
      // Pause look like "Back to loop start").
      try {{
        if (parentWin.__kcForceResumeFromStart) {{
          act.currentTime = 0;
          parentWin.__kcForceResumeFromStart = false;
          parentWin.__kcFollowForceTime = 0;
          parentWin.__kcLastSeekT = 0;
        }} else {{
          const pauseT = Number(parentWin.__kcLastPauseT);
          const forceT = Number(parentWin.__kcFollowForceTime);
          const seekT = Number(parentWin.__kcLastSeekT);
          const curT = Number(act.currentTime || 0);
          let resumeT = curT;
          if (isFinite(pauseT) && pauseT >= 0) resumeT = pauseT;
          else if (isFinite(forceT) && forceT >= 0) resumeT = forceT;
          else if (isFinite(seekT) && seekT >= 0 && Math.abs(seekT - curT) < 2.5) {{
            resumeT = seekT;
          }}
          if (isFinite(resumeT) && resumeT >= 0
              && Math.abs(curT - resumeT) > 0.35) {{
            act.currentTime = resumeT;
          }}
          parentWin.__kcFollowForceTime = isFinite(resumeT) ? resumeT : curT;
          parentWin.__kcLastSeekT = parentWin.__kcFollowForceTime;
        }}
      }} catch (eSeek) {{}}
      // A take that has finished is never played again: play() on an ended element
      // restarts it from 0. Finished (ended, not "nearly ended" -- no time margin), the
      // cycle moves on to the next key through the usual end-of-take path instead (browser
      // trace 2026-11-14: Resume with 0.4 s left -> the 500 / 1500 ms kicks replayed
      // the same key from the start).
      const finished = (el) => {{
        try {{
          return !!el && (el.ended || (Number(el.duration || 0) > 0
            && Number(el.currentTime || 0) >= Number(el.duration)));
        }} catch (eF) {{ return false; }}
      }};
      if (finished(act)) {{
        try {{ act.muted = false; act.volume = 1; }} catch (eUf) {{}}
        try {{
          if (typeof parentWin.__kcOnEnded === 'function') {{
            window.setTimeout(() => {{ try {{ parentWin.__kcOnEnded(); }} catch (eOe) {{}} }}, 0);
          }}
        }} catch (eOn) {{}}
        try {{ syncVisibleTransport(); }} catch (eVf) {{}}
        return;
      }}
      try {{ act.muted = false; act.volume = 1; }} catch (eU) {{}}
      const myGen = state.playGen;
      const kick = () => {{
        if (myGen !== state.playGen) return;
        // The take finished (or the cycle moved to another take) since Resume: leave it.
        if (finished(act) || act !== activeAudio()) return;
        try {{
          state.userPaused = false;
          parentWin.sessionStorage.setItem('kc_user_paused', '0');
          state.playKickUntil = Date.now() + 2500;
        }} catch (eClr) {{}}
        try {{ act.muted = false; act.volume = 1; }} catch (eU2) {{}}
        const p = act.play();
        if (!act.paused) {{
          parentWin.__kcLastResumeMs = kcNow() - t0;
          parentWin.__kcLastResumeT = Number(act.currentTime || 0);
          try {{ delete parentWin.__kcFollowForceTime; }} catch (eD) {{ parentWin.__kcFollowForceTime = null; }}
        }}
        const note = () => {{
          if (parentWin.__kcLastResumeMs == null) {{
            parentWin.__kcLastResumeMs = kcNow() - t0;
            parentWin.__kcLastResumeT = Number(act.currentTime || 0);
          }}
          try {{
            restartChordFollow(Number(act.currentTime || 0));
          }} catch (eRF2) {{}}
          try {{ syncVisibleTransport(); }} catch (eVk) {{}}
        }};
        if (p && p.then) {{
          p.then(() => {{
            try {{ act.muted = false; act.volume = 1; }} catch (eU3) {{}}
            note();
          }}).catch(() => {{
            // Do not re-mute on rejection — muted play() was hiding Resume.
            const pm = act.play();
            if (pm && pm.then) {{
              pm.then(() => {{
                try {{ act.muted = false; act.volume = 1; }} catch (eU4) {{}}
                note();
              }}).catch(note);
            }} else note();
          }});
        }} else note();
      }};
      if (act.readyState >= 2) kick();
      else {{
        act.addEventListener('canplay', kick, {{ once: true }});
        window.setTimeout(kick, 300);
        window.setTimeout(kick, 1200);
      }}
      window.setTimeout(kick, 0);
      window.setTimeout(kick, 500);
      window.setTimeout(kick, 1500);
      try {{
        restartChordFollow(Number(act.currentTime || 0));
      }} catch (eRF) {{}}
      try {{ syncVisibleTransport(); }} catch (eV) {{}}
      window.setTimeout(() => {{
        try {{ syncVisibleTransport(); }} catch (eV2) {{}}
      }}, 400);
      // Do not Align/click Streamlit from ResumeAudio — a late Resume click
      // after the user/Live path already left Held toggles Running→Pause.
    }};
    function noteAudioResp(kind, extra) {{
      const t0 = Number(parentWin.__kcClickT0 || kcNow());
      const row = Object.assign({{
        kind: kind,
        audioMs: kcNow() - t0,
        t: kcNow(),
      }}, extra || {{}});
      parentWin.__kcRespLog = parentWin.__kcRespLog || [];
      parentWin.__kcRespLog.push(row);
      if (parentWin.__kcRespLog.length > 30) {{
        parentWin.__kcRespLog = parentWin.__kcRespLog.slice(-30);
      }}
      return row;
    }}
    // Previous / Next: one logical cycle position per press, counted from the
    // newest REQUESTED key, never from the audible one (which lags while a switch
    // loads: three quick Previous presses from key 4 landed on 3, or started 3,
    // 2 and 1 as competing takes). Presses only move the target; the switch runs
    // once they pause, for the newest target. A superseded switch never becomes
    // audible (navSeq), and Python adopts the key it is told -- any distance,
    // either wrap.
    function kcNavAck(target, fromKey, navSeq, cold, stayPaused) {{
      // Tell Python where navigation landed: the key now sounding, or (cold) the
      // key it must prepare and start.
      try {{
        parentWin.__kcSwitchSeq = Math.max(Number(parentWin.__kcSwitchSeq || 0) + 1, Date.now());
        parentWin.__kcSwitchSeqAt = Date.now();
        const ack = {{
          switchSeq: parentWin.__kcSwitchSeq,
          kind: 'playing',
          ackId: 'nav_' + Date.now().toString(36) + '_' + String(navSeq || 0),
          cycleId: String(state.cycleId || ''),
          passId: Number(state.passId || 0),
          playingKey: String(target || ''),
          fromKey: String(fromKey || ''),
          gapMs: 0,
          natural: false,
          manualSwitch: true,
          navSeq: Number(navSeq || 0),
          cold: !!cold,
          resumedFromPause: false,
          stayPaused: !!stayPaused,
          passToken: state.passToken || '',
        }};
        parentWin.__kcPendingPlayingAck = ack;
        parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
        parentWin.__kcPendingPlayingAckQueue.push(ack);
        if (parentWin.__kcNav && Number(parentWin.__kcNav.seq) === Number(navSeq)) parentWin.__kcNav.ackSeq = ack.switchSeq;
      }} catch (eNa) {{}}
    }}
    // The navigator lives in the PARENT realm, installed once below. Bridge
    // iframes come and go with every Streamlit command; a navigator defined in
    // one kept counting presses after its frame was replaced, but the timer it
    // scheduled for the switch never fired, so later presses changed nothing.
    // The parent-realm timer calls the live frame's __kcSwitchPrepared.
    if (parentWin.__kcNavVersion !== 14) {{
      try {{
        const navBoot = parentDoc.createElement('script');
        navBoot.textContent = `
(function () {{
  var W = window, D = document;
  W.__kcNav = W.__kcNav || {{ target: '', seq: 0, at: 0, settled: true, ackSeq: 0 }};
  W.__kcNavLog = W.__kcNavLog || [];
  var COALESCE_MS = 180;
  // Safety net only; convergence is decided by Python's ackedSwitchSeq.
  var HOLD_MS = 120000;
  function now() {{ return W.performance.now(); }}
  function log(row) {{ try {{ W.__kcNavLog.push(row); if (W.__kcNavLog.length > 60) W.__kcNavLog = W.__kcNavLog.slice(-60); }} catch (e) {{}} }}
  function keys() {{
    var out = [];
    try {{
      var seq = (W.__kcLastCmd && W.__kcLastCmd.sequence) || [];
      for (var i = 0; i < seq.length; i++) {{ var k = String(seq[i] || '').trim(); if (k && out.indexOf(k) < 0) out.push(k); }}
    }} catch (e) {{}}
    if (!out.length) {{
      D.querySelectorAll('.ui-key-cycle-chip[data-key]').forEach(function (el) {{
        var k = String(el.getAttribute('data-key') || '').trim(); if (k && out.indexOf(k) < 0) out.push(k);
      }});
    }}
    return out;
  }}
  function liveKey() {{
    // The key of a take that is actually sounding (unmuted, advancing), or ''.
    // The audible take nearest its start: at a handoff the outgoing take is
    // still ending (and incoming takes were warmed up muted, so their start
    // stamps are older than the outgoing take's).
    // No minimum currentTime: the swap silences the outgoing take and unmutes +
    // plays the incoming one in the same task, so in the first ~50 ms of a
    // handoff the incoming take (currentTime ~0) IS the take Resume continues.
    // A minimum made a Pause at that instant report the outgoing key.
    var live = null;
    Array.prototype.slice.call(D.querySelectorAll('audio[id^="kc-"]')).forEach(function (a) {{
      if (!a.paused && !a.ended && !a.muted && Number(a.volume) > 0.01
          && (!live || Number(a.currentTime) < Number(live.currentTime))) live = a;
    }});
    return String((live && live.getAttribute('data-kc-sounding')) || '').trim();
  }}
  function audibleKey() {{
    var bufs = [D.getElementById('kc-buf-0'), D.getElementById('kc-buf-1')].filter(Boolean);
    var act = bufs.filter(function (a) {{ return !a.paused && Number(a.currentTime || 0) > 0.05; }})[0]
      || bufs.filter(function (a) {{ return a.style.display !== 'none'; }})[0] || bufs[0];
    return String((act && act.getAttribute('data-kc-sounding')) || W.__kcAudibleHold || W.__kcLastSounding
      || (W.__kcLastCmd && W.__kcLastCmd.sounding) || '').trim();
  }}
  W.__kcNavPending = function () {{
    var n = W.__kcNav || {{}};
    return !!(n.target && !n.settled && (now() - Number(n.at || 0)) < HOLD_MS);
  }};
  W.__kcNavSettleLater = function (seq, ms) {{
    W.setTimeout(function () {{
      var nav = W.__kcNav;
      if (nav && Number(nav.seq) === Number(seq) && !nav.settled) {{
        nav.settled = true;
        log({{ t: Date.now(), settledBy: 'timer', seq: Number(seq) }});
      }}
    }}, ms);
  }};
  W.__kcNavFire = function (seq, target, dlt) {{
    var nav = W.__kcNav;
    if (!nav || Number(nav.seq) !== Number(seq)) return;
    log({{ t: Date.now(), fire: Number(seq), target: target }});
    if (typeof W.__kcSwitchPrepared !== 'function') return;
    try {{
      var r = W.__kcSwitchPrepared(dlt, {{ target: target, navSeq: Number(seq) }});
      log({{ t: Date.now(), switched: Number(seq), result: r, last: W.__kcLastSwitch || null }});
    }} catch (e) {{ log({{ t: Date.now(), switchError: String((e && e.message) || e) }}); }}
    W.setTimeout(W.__kcNavWatchdog, ACK_WATCHDOG_MS, Number(seq), target);
  }};
  // The switch runs in a bridge frame that Streamlit replaces on every rerun;
  // its ack is posted from a playback callback. A frame replaced in between
  // never posted it: the musician heard the new key, Python never heard of the
  // press and later republished the old key (a lost Previous / Next, then a
  // revert). The navigator lives in the page, so it posts the press itself
  // when no ack for it was recorded. Python adopts a key idempotently, so a
  // late real ack after this one changes nothing.
  var ACK_WATCHDOG_MS = 2500;
  W.__kcNavWatchdog = function (seq, target) {{
    var nav = W.__kcNav;
    if (!nav || Number(nav.seq) !== Number(seq)) return;
    if (Number(nav.ackSeq || 0) > 0) return;
    try {{
      var cmd = W.__kcLastCmd || {{}};
      var playingEl = null;
      D.querySelectorAll('audio[id^="kc-"]').forEach(function (a) {{
        if (!playingEl && !a.paused && !a.ended && String(a.getAttribute('data-kc-sounding') || '') === String(target)) playingEl = a;
      }});
      W.__kcSwitchSeq = Math.max(Number(W.__kcSwitchSeq || 0) + 1, Date.now());
      var ack = {{
        switchSeq: W.__kcSwitchSeq,
        kind: 'playing',
        ackId: 'navwd_' + Date.now().toString(36) + '_' + String(seq),
        cycleId: String(cmd.cycleId || ''),
        passId: Number(cmd.passId || 0),
        playingKey: String(target || ''),
        fromKey: String(W.__kcLastSounding || ''),
        gapMs: 0,
        natural: false,
        manualSwitch: true,
        navSeq: Number(seq),
        cold: !playingEl,
        // The source the element was GIVEN: currentSrc keeps the previous take's URL until the new
        // one loads, and that URL (another key's) made Python treat the switch as not audible and
        // schedule a restart that repainted the card and the Lead Sheet a key behind.
        playingUrl: playingEl ? String(playingEl.getAttribute('src') || playingEl.getAttribute('data-kc-url') || playingEl.currentSrc || '') : '',
        resumedFromPause: false,
      }};
      W.__kcPendingPlayingAck = ack;
      W.__kcPendingPlayingAckQueue = W.__kcPendingPlayingAckQueue || [];
      W.__kcPendingPlayingAckQueue.push(ack);
      nav.ackSeq = ack.switchSeq;
      log({{ t: Date.now(), watchdogAck: Number(seq), target: String(target), cold: !playingEl }});
    }} catch (eWd) {{ log({{ t: Date.now(), watchdogError: String((eWd && eWd.message) || eWd) }}); }}
  }};
  // One logical cycle position per press, from the newest REQUESTED key --
  // never from the audible one, which lags while a switch loads.
  W.__kcNavStep = function (delta) {{
    var ks = keys();
    var dlt = Number(delta || 0) < 0 ? -1 : 1;
    if (!ks.length) return false;
    // A manual Previous / Next is a deliberate move on from a completed final key.
    try {{
      if (typeof W.__kcClearFinalCompleted === 'function') W.__kcClearFinalCompleted();
      else if (W.__kcDual) W.__kcDual.finalCompleted = null;
    }} catch (eFc) {{}}
    var nav = W.__kcNav;
    var base = W.__kcNavPending() ? String(nav.target || '') : '';
    // A press whose switch already landed (acknowledged) is not "in flight":
    // if the music moved on since (a natural handoff), count from the key that
    // is really playing. Only a press still coalescing counts from its target.
    if (base && Number(nav.ackSeq || 0) > 0) {{
      var live = liveKey();
      if (live && live !== base && ks.indexOf(live) >= 0) base = live;
    }}
    if (!base || ks.indexOf(base) < 0) base = audibleKey();
    var idx = ks.indexOf(base);
    if (idx < 0) {{
      var on = D.querySelector('.ui-key-cycle-chip.ui-key-cycle-chip-on[data-key]');
      idx = on ? ks.indexOf(String(on.getAttribute('data-key') || '').trim()) : -1;
    }}
    if (idx < 0) idx = 0;
    var n = ks.length;
    var target = ks[((idx + dlt) % n + n) % n];
    nav.seq = Number(nav.seq || 0) + 1;
    nav.target = target;
    nav.at = now();
    nav.settled = false;
    nav.ackSeq = 0;
    var mySeq = nav.seq;
    log({{ t: Date.now(), delta: dlt, from: base, target: target, seq: mySeq }});
    try {{ var bar = D.querySelector('.ui-key-cycle-playbar'); if (bar) bar.setAttribute('data-nav-target', target); }} catch (e) {{}}
    W.setTimeout(W.__kcNavFire, COALESCE_MS, mySeq, target, dlt);
    return true;
  }};
  // One audible Key Cycling player, always. Several paths start kc-* elements
  // (switches, neighbour prep / park elements, delayed play kicks); during a
  // burst of Previous / Next a superseded one could keep sounding next to the
  // target. Keep the newest-started player of the navigation target (or the
  // newest-started at all) and pause every other one.
  D.addEventListener('play', function (ev) {{
    var a = ev && ev.target;
    if (!(a && a.id && String(a.id).indexOf('kc-') === 0)) return;
    a.__kcPlayAt = now();
    // While navigation is pending only its target may start: a superseded
    // switch whose element begins playing late is stopped before it sounds.
    var nav = W.__kcNav || {{}};
    var k = String(a.getAttribute('data-kc-sounding') || '');
    var owner = W.__kcNavOwnerEl;
    var ownerLive = !!(owner && owner !== a && Number(owner.__kcNavSeq || 0) === Number(nav.seq || 0));
    if (W.__kcNavPending() && ((k && k !== String(nav.target || '')) || ownerLive)) {{
      try {{ a.pause(); }} catch (e) {{}}
      log({{ t: Date.now(), refusedPlay: a.id, kcs: k, target: nav.target }});
    }}
  }}, true);
  function enforceSingleOwner() {{
    var els = Array.prototype.slice.call(D.querySelectorAll('audio[id^="kc-"]')).filter(function (a) {{
      return !a.paused && !a.ended && !a.muted && Number(a.volume) > 0;
    }});
    if (els.length <= 1) return;
    var nav = W.__kcNav || {{}};
    // While navigation is pending its target owns the audio. Otherwise the
    // newest-started player wins, so a natural pass change (the next key
    // starting as the previous one finishes) is never undone.
    var want = (nav.target && W.__kcNavPending()) ? String(nav.target) : '';
    var keep = null;
    var owner = W.__kcNavOwnerEl;
    if (want && owner && els.indexOf(owner) >= 0) keep = owner;
    els.forEach(function (a) {{
      if (keep === owner && owner) return;
      if (want && String(a.getAttribute('data-kc-sounding') || '') !== want) return;
      if (!keep || Number(a.__kcPlayAt || 0) > Number(keep.__kcPlayAt || 0)) keep = a;
    }});
    if (!keep) {{
      els.forEach(function (a) {{ if (!keep || Number(a.__kcPlayAt || 0) > Number(keep.__kcPlayAt || 0)) keep = a; }});
    }}
    els.forEach(function (a) {{
      if (a === keep) return;
      try {{ a.pause(); }} catch (e) {{}}
      log({{ t: Date.now(), enforced: a.id, kcs: a.getAttribute('data-kc-sounding'), kept: keep.id, keptKcs: keep.getAttribute('data-kc-sounding') }});
    }});
  }}
  W.setInterval(enforceSingleOwner, 250);
  // The sounding key for the transport (Pause reports it; see the card's
  // cycleSoundingAtPause), refreshed while something is audible.
  W.__kcLiveKey = liveKey;
  W.setInterval(function () {{
    try {{ var lk = liveKey(); if (lk) W.__kcLastLive = {{ key: lk, at: Date.now() }}; }} catch (e) {{}}
  }}, 150);
  W.__kcNavVersion = 14;
}})();`;
        parentDoc.documentElement.appendChild(navBoot);
        navBoot.remove();
      }} catch (eNavBoot) {{}}
    }}
    parentWin.__kcSwitchPrepared = function (delta, navOpts) {{
      const now = kcNow();
      // A manual Previous / Next is a deliberate move on from the end state.
      clearFinalCompleted();
      const navSeq = navOpts && navOpts.navSeq ? Number(navOpts.navSeq) : 0;
      const navTarget = navOpts && navOpts.target ? String(navOpts.target).trim() : '';
      // A newer press superseded this switch while it was loading.
      const navStale = () => !!(navSeq && parentWin.__kcNav && Number(parentWin.__kcNav.seq) !== navSeq);
      // Stacked bridge listeners must not turn one Next into several steps
      // (a navigator switch is already one per settled target).
      if (!navSeq && now - Number(parentWin.__kcSwitchAt || 0) < 350) return false;
      parentWin.__kcSwitchAt = now;
      // This move replaces any key still awaited from an earlier one (a cold target sets it below).
      kcClearPendingTake();
      const t0 = parentWin.__kcClickT0 || now;
      // Next / Previous while paused stays paused (user decision 2026-11-17): the new key is shown
      // everywhere and waits at its start; Resume plays it. The hold flag alone is not enough (it
      // can be stale while a take plays), so nothing may be sounding either.
      let stayPaused = false;
      try {{
        let held = !!state.userPaused;
        try {{ held = held || parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eSp) {{}}
        stayPaused = held && !anyAudibleBuffer();
      }} catch (eStay) {{ stayPaused = false; }}
      const chips = [...parentDoc.querySelectorAll('.ui-key-cycle-chip[data-key]')];
      const keys = [];
      chips.forEach((el) => {{
        const k = (el.getAttribute('data-key') || '').trim();
        if (k && keys.indexOf(k) < 0) keys.push(k);
      }});
      // Prefer authoritative cmd.sequence when chips lag after a remount.
      try {{
        const seq = (parentWin.__kcLastCmd && parentWin.__kcLastCmd.sequence) || [];
        if (Array.isArray(seq) && seq.length) {{
          seq.forEach((k) => {{
            const tok = String(k || '').trim();
            if (tok && keys.indexOf(tok) < 0) keys.push(tok);
          }});
          // Rebuild in sequence order when chips were incomplete/wrong.
          if (seq.length >= keys.length) {{
            keys.length = 0;
            seq.forEach((k) => {{
              const tok = String(k || '').trim();
              if (tok && keys.indexOf(tok) < 0) keys.push(tok);
            }});
          }}
        }}
      }} catch (eSeq) {{}}
      if (!keys.length) {{
        parentWin.__kcLastSwitch = {{ ok: false, reason: 'no_chips', audioMs: null, hitKind: 'cold', target: '' }};
        return false;
      }}
      const bufs = ['kc-buf-0', 'kc-buf-1']
        .map((id) => parentDoc.getElementById(id))
        .filter(Boolean);
      const playing = bufs.find((a) => a && !a.paused && Number(a.currentTime || 0) > 0.05);
      const act0 = playing || activeAudio();
      const audible = String(
        (act0 && act0.getAttribute('data-kc-sounding'))
        || parentWin.__kcAudibleHold
        || parentWin.__kcLastSounding
        || (parentWin.__kcLastCmd && parentWin.__kcLastCmd.sounding)
        || ''
      ).trim();
      // Prefer armed neighbor URLs for Next/Previous — chip-index wrap from a
      // stale audible (still Bm after Next→Am) turned Previous into Gm.
      let target = navTarget;
      const dlt = Number(delta || 0);
      try {{
        if (target) {{
          // The navigator already resolved the logical target.
        }} else if (dlt < 0 && state.prevSounding && (state.prevUrl || parentWin.__kcUrlToKey)) {{
          target = String(state.prevSounding || '').trim();
        }} else if (dlt > 0 && state.nextSounding && (state.nextUrl || parentWin.__kcUrlToKey)) {{
          target = String(state.nextSounding || '').trim();
        }}
      }} catch (eN) {{ target = ''; }}
      // After natural handoff, Python/cmd can still arm nextSounding === audible
      // (already-promoted key). Preferring that makes Next a same-buffer no-op.
      if (target && audible && target === audible && !navTarget) {{
        target = '';
      }}
      if (navTarget && audible && navTarget === audible) {{
        // The presses came back to the key already sounding (Next then
        // Previous): nothing to switch; tell Python where the musician is.
        // An earlier step of the same burst may have shown another key's
        // chart: put this key's back.
        try {{
          const origin = parentWin.__kcNavOrigin;
          if (origin && origin.key === navTarget && origin.html) applyLeadSheetHtml(origin.html, navTarget);
          syncHighlight(navTarget);
        }} catch (eBack) {{}}
        kcNavAck(navTarget, audible, navSeq, false, stayPaused);
        return true;
      }}
      if (!target) {{
        let idx = audible ? keys.indexOf(audible) : -1;
        if (idx < 0) {{
          const on = chips.find((el) => el.classList.contains('ui-key-cycle-chip-on') || el.getAttribute('data-current') === '1');
          const onKey = on ? String(on.getAttribute('data-key') || '').trim() : '';
          idx = onKey ? keys.indexOf(onKey) : -1;
        }}
        if (idx < 0 && parentWin.__kcLastCmd) {{
          const cmdSound = String(parentWin.__kcLastCmd.sounding || '').trim();
          idx = cmdSound ? keys.indexOf(cmdSound) : -1;
        }}
        if (idx < 0) idx = 0;
        target = keys[(idx + dlt + keys.length) % keys.length];
      }}
      parentWin.__kcLastSwitch = {{
        ok: false, target: target, hitKind: 'pending', audioMs: null, paused: true,
        from: audible, delta: dlt, seqIdx: keys.indexOf(audible),
      }};
      const matchSounding = (el) => el && String(el.getAttribute('data-kc-sounding') || '').trim() === target
        && (el.getAttribute('src') || el.currentSrc || el.src || el.getAttribute('data-kc-url'))
        && kcTakeIsKey(el, target);
      const pool = ['kc-buf-0', 'kc-buf-1', 'kc-prep-next', 'kc-prep-prev', 'kc-prep-follow', 'kc-prep-ahead']
        .map((id) => parentDoc.getElementById(id))
        .concat([...parentDoc.querySelectorAll('audio[id^="kc-park-"]')])
        .filter(Boolean);
      let el = null;
      let hitKind = 'cold';
      const soundingOf = (a) => matchSounding(a);
      pool.forEach((a) => {{
        if (!el && soundingOf(a) && Number(a.readyState || 0) >= 2 && Number(a.currentTime || 0) < 1.25) {{
          el = a;
          hitKind = 'buffer';
        }}
      }});
      if (!el) {{
        pool.forEach((a) => {{
          if (!el && soundingOf(a) && Number(a.readyState || 0) >= 2) {{
            el = a;
            hitKind = 'buffer';
          }}
        }});
      }}
      if (!el) {{
        // Sounding attr may have been cleared by a remount; match by URL map.
        const map = parentWin.__kcUrlToKey || {{}};
        let wantUrl = '';
        Object.keys(map).forEach((u) => {{
          if (!wantUrl && String(map[u] || '').trim() === target) wantUrl = u;
        }});
        if (!wantUrl && String(state.nextSounding || '') === target) wantUrl = String(state.nextUrl || '');
        if (!wantUrl && String(state.followingSounding || '') === target) wantUrl = String(state.followingUrl || '');
        if (!wantUrl && String(state.prevSounding || '') === target) wantUrl = String(state.prevUrl || '');
        if (!wantUrl && String(state.aheadSounding || '') === target) wantUrl = String(state.aheadUrl || '');
        if (wantUrl && kcUrlKeyOf(wantUrl) && kcUrlKeyOf(wantUrl) !== target) wantUrl = '';
        if (wantUrl) {{
          pool.forEach((a) => {{
            if (!el && urlsMatch(a, wantUrl) && Number(a.readyState || 0) >= 2) {{
              el = a;
              hitKind = 'buffer';
              try {{ a.setAttribute('data-kc-sounding', target); }} catch (eM) {{}}
            }}
          }});
        }}
      }}
      if (!el) {{
        pool.forEach((a) => {{
          if (!el && matchSounding(a)) {{
            el = a;
            hitKind = 'url';
          }}
        }});
      }}
      let url = '';
      if (!el) {{
        const map = parentWin.__kcUrlToKey || {{}};
        Object.keys(map).forEach((u) => {{
          if (!url && String(map[u] || '').trim() === target) url = u;
        }});
        if (!url && String(state.nextSounding || '') === target) url = String(state.nextUrl || '');
        if (!url && String(state.followingSounding || '') === target) url = String(state.followingUrl || '');
        if (!url && String(state.prevSounding || '') === target) url = String(state.prevUrl || '');
        if (!url && String(state.aheadSounding || '') === target) url = String(state.aheadUrl || '');
        if (url && kcUrlKeyOf(url) && kcUrlKeyOf(url) !== target) url = '';
        // A take the server no longer keeps would 404 and never play: that
        // target is cold (Python prepares it), not "switched".
        if (url && !kcUrlIsLive(url)) url = '';
        if (url) {{
          hitKind = 'url';
          const idle = idleAudio();
          if (idle) {{
            armIdleFromUrl(idle, url, target, 'switch');
            el = idle;
          }}
        }}
      }}
      if (!el) {{
        parentWin.__kcLastSwitch = {{
          ok: false, reason: 'cold', target: target,
          audioMs: kcNow() - t0, hitKind: 'cold',
        }};
        noteAudioResp('key', parentWin.__kcLastSwitch);
        if (navSeq) {{
          // No prepared take for the target. Python prepares it and starts it from the first chord. Until then
          // the key that sounds keeps sounding (user, 2026-12-11: "KEEP THE OLD KEY PLAYING until the new key is
          // ready ... do not abruptly silence the music just because preparation is incomplete"); the page keeps
          // showing that key and marks the requested one as preparing (kcPaintPreparing). It used to silence
          // everything here: 10-17 s of silence after a press on a cold key (cloud and laptop runs 2026-12-10/11).
          if (navStale()) return false;
          // Retries and kicks queued for any take die here (one restarted a silenced take 0.8 s later in runs
          // seqfix_3 / seqfix_6); the take that sounds needs none.
          cancelPendingPlays();
          const keep = (() => {{
            const a = activeAudio();
            return (a && !a.paused && !a.ended && !stayPaused) ? a : null;
          }})();
          try {{
            parentDoc.querySelectorAll('audio[id^="kc-"]').forEach((a) => {{
              if (a === keep) return;
              try {{ a.pause(); }} catch (eP0) {{}}
            }});
          }} catch (eSil0) {{}}
          // The musician now waits for this key: a Resume plays this key (see kcPendingTake), and the old take's
          // natural end does not move the cycle on (onEnded).
          kcSetPendingTake(target, '', navSeq, 'cold_nav');
          kcPaintPreparing();
          kcNavAck(target, audible, navSeq, true, stayPaused);
          return true;
        }}
        return false;
      }}
      if (el.id && (el.id.indexOf('kc-prep-') === 0 || el.id.indexOf('kc-park-') === 0)) {{
        const idle = idleAudio();
        if (idle && idle !== el) {{
          const idleId = idle.id;
          const prepId = el.id;
          idle.removeAttribute('id');
          el.id = idleId;
          idle.id = prepId;
          // The old idle buffer becomes a preparation slot: it keeps no autoplay / unmute from its buffer days.
          kcQuietPrepared(idle, 'swap');
        }}
      }}
      // Do NOT pause the audible buffer until the target is actually playing —
      // a failed Previous play() previously silenced Am and let natural advance
      // win (Am→Gm) while lastSwitch stayed pending.
      const priorAct = (typeof activeAudio === 'function') ? activeAudio() : null;
      if (el.id === 'kc-buf-0' || el.id === 'kc-buf-1') {{
        el.style.display = 'block';
        el.controls = true;
        state.active = el.id === 'kc-buf-1' ? 1 : 0;
      }}
      state.playingUrl = el.getAttribute('data-kc-url') || el.src || '';
      let wasPausedAtSwitch = !!state.userPaused;
      try {{ if (parentWin.sessionStorage.getItem('kc_user_paused') === '1') wasPausedAtSwitch = true; }} catch (eWP) {{}}
      if (!stayPaused) {{
        state.userPaused = false;
        try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS) {{}}
      }}
      el.muted = false;
      try {{ el.volume = 1; }} catch (eV) {{}}
      // Next/Previous always start the new key at the first chord of the
      // selected loop/section — never inherit a mid-pass or warm-buffer time.
      try {{ el.currentTime = 0; }} catch (eZ) {{}}
      try {{ parentWin.__kcFollowForceTime = 0; }} catch (eF0) {{}}
      const silenceOthers = () => {{
        parentDoc.querySelectorAll('audio[id^="kc-"]').forEach((other) => {{
          if (other && other !== el) {{
            try {{ other.pause(); }} catch (eO) {{}}
            // Muted at switch start (see below); paused now, so audible again later.
            if (other.__kcMutedForSwitch) {{ other.muted = false; other.__kcMutedForSwitch = false; }}
            if (other.id === 'kc-buf-0' || other.id === 'kc-buf-1') other.style.display = 'none';
          }}
        }});
      }};
      const finish = () => {{
        if (navStale()) {{
          // Superseded while loading: never an audible owner. Leave the element
          // alone if the newer switch re-armed it for its own target.
          try {{
            if (el !== parentWin.__kcNavOwnerEl) el.pause();
          }} catch (eStale) {{}}
          return;
        }}
        // Navigation stays pending until Python confirms the target (see the
        // command guard): until then a re-applied older restart -- the Play
        // command the slot repeats for 90 s -- must not snap back to its key.
        // A server that publishes nothing for a while must not keep it pending
        // either: once the target has sounded for a few seconds it is settled.
        try {{
          if (navSeq && typeof parentWin.__kcNavSettleLater === 'function') parentWin.__kcNavSettleLater(navSeq, 4000);
        }} catch (eSl) {{}}
        try {{ silenceOthers(); }} catch (eSil) {{}}
        const audioMs = kcNow() - t0;
        parentWin.__kcLastSwitch = {{
          ok: !el.paused,
          target: target,
          hitKind: hitKind,
          audioMs: audioMs,
          paused: !!el.paused,
          t: Number(el.currentTime || 0),
          src: String(el.getAttribute('data-kc-url') || el.src || '').slice(-48),
          readyState: Number(el.readyState || 0),
        }};
        noteAudioResp('key', parentWin.__kcLastSwitch);
        try {{
          parentWin.__kcAudibleHold = target;
          parentWin.__kcLastSounding = target;
          syncHighlight(target);
          const charts = parentWin.__kcChartByKey || {{}};
          let chart = charts[target] || '';
          // Back to the key the burst started from: the sheet read then is
          // Python's own render of it (a neighbour chart may be missing).
          try {{
            const origin = parentWin.__kcNavOrigin;
            if (navTarget && origin && origin.key === target && origin.html) chart = origin.html;
          }} catch (eOr) {{}}
          if (!chart && String(state.nextSounding || '') === target) chart = state.nextChartHtml || '';
          if (!chart && String(state.prevSounding || '') === target) chart = state.prevChartHtml || '';
          if (!chart && String(state.followingSounding || '') === target) chart = state.followingChartHtml || '';
          if (!chart && String(state.aheadSounding || '') === target) chart = state.aheadChartHtml || '';
          if (chart) applyLeadSheetHtml(chart, target);
          // Current / Next follow the target's own timeline, as on a natural
          // swap; without one the sheet waits instead of reading the old key.
          try {{
            const tlT = parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[target];
            if (Array.isArray(tlT) && tlT.length) {{
              parentWin.__kcFollowAwaitingKey = '';
              setFollowTimeline(tlT);
              state.currentFollowTimeline = tlT;
            }} else {{
              parentWin.__kcFollowAwaitingKey = target;
            }}
          }} catch (eTlT) {{}}
          try {{ restartChordFollow(0); }} catch (eRF0) {{}}
          try {{
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const win = frame.contentWindow;
                if (win && typeof win.__kcRestartChordFollow === 'function') {{
                  win.__kcRestartChordFollow(0);
                }}
              }} catch (eI) {{}}
            }});
          }} catch (eIF) {{}}
          // Retarget neighbors from the key we just made audible so natural
          // handoff does not keep the previous next (often the same key).
          const ti = keys.indexOf(target);
          if (ti >= 0) {{
            const urlFor = (k) => {{
              const map = parentWin.__kcUrlToKey || {{}};
              let found = '';
              Object.keys(map).forEach((u) => {{
                if (!found && String(map[u] || '').trim() === k) found = u;
              }});
              return found;
            }};
            const nKey = keys[(ti + 1) % keys.length];
            const pKey = keys[(ti - 1 + keys.length) % keys.length];
            const fKey = keys[(ti + 2) % keys.length];
            const aKey = keys[(ti + 3) % keys.length];
            state.nextSounding = nKey;
            state.nextUrl = urlFor(nKey) || state.nextUrl;
            state.prevSounding = pKey;
            state.prevUrl = urlFor(pKey) || state.prevUrl;
            state.followingSounding = fKey;
            state.followingUrl = urlFor(fKey) || state.followingUrl;
            state.aheadSounding = aKey;
            state.aheadUrl = urlFor(aKey) || state.aheadUrl;
            if (charts[nKey]) state.nextChartHtml = charts[nKey];
            if (charts[fKey]) state.followingChartHtml = charts[fKey];
            if (charts[aKey]) state.aheadChartHtml = charts[aKey];
            try {{ ensureNeighborDecode(); }} catch (eDec) {{}}
          }}
        }} catch (eH) {{
          try {{ syncHighlight(target); }} catch (eH2) {{}}
        }}
        // The buffer is audible now: Pause/Resume and Live Stop/Resume labels must follow
        // the real playback state at once (a Next while paused starts playing).
        try {{
          if (typeof parentWin.__kcSyncVisibleTransport === 'function') parentWin.__kcSyncVisibleTransport();
        }} catch (eSV) {{}}
        // Sync Python cycle index to the key we just made audible. Without this,
        // a JS-only Next/Prev left session at Practice Key and the next Written /
        // Instrument remount republished that key (Am → Bm) as a false restart.
        try {{
          const fromKey = String(audible || parentWin.__kcLastSounding || '');
          // Wall-clock based so the sequence stays monotonic across a page reload
          // (Python keeps the highest value it has acknowledged).
          parentWin.__kcSwitchSeq = Math.max(Number(parentWin.__kcSwitchSeq || 0) + 1, Date.now());
          parentWin.__kcSwitchSeqAt = Date.now();
          const ack = {{
            switchSeq: parentWin.__kcSwitchSeq,
            kind: 'playing',
            ackId: 'sw_' + Date.now().toString(36),
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            playingKey: String(target || ''),
            fromKey: fromKey,
            gapMs: Number(audioMs || 0),
            natural: false,
            manualSwitch: true,
            navSeq: navSeq,
            cold: false,
            // The source this switch gave the element, not currentSrc: Chromium keeps the previous
            // take's URL in currentSrc until the new one loads (browser runs 2026-11-20: Next2 to
            // Gm acked the Am take's URL; Python called the switch not audible, queued a Gm
            // restart, and the card / Lead Sheet then showed Gm while Dm played after Previous).
            playingUrl: String(el.getAttribute('src') || el.getAttribute('data-kc-url') || el.currentSrc || ''),
            resumedFromPause: !!wasPausedAtSwitch && !stayPaused,
            stayPaused: !!stayPaused,
            passToken: state.passToken || '',
          }};
          parentWin.__kcPendingPlayingAck = ack;
          parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
          parentWin.__kcPendingPlayingAckQueue.push(ack);
          if (navSeq && parentWin.__kcNav && Number(parentWin.__kcNav.seq) === navSeq) parentWin.__kcNav.ackSeq = ack.switchSeq;
          if (typeof setHandoffCookie === 'function') setHandoffCookie(ack);
        }} catch (eAckSw) {{}}
      }};
      const failKeepPrior = (reason) => {{
        // A superseded switch must not restart the key it was leaving.
        if (navStale()) return;
        parentWin.__kcLastSwitch = {{
          ok: false, reason: reason || 'play_fail', target: target,
          audioMs: kcNow() - t0, hitKind: hitKind || 'fail',
        }};
        noteAudioResp('key', parentWin.__kcLastSwitch);
        // Restore prior audible if we never took over.
        try {{
          parentDoc.querySelectorAll('audio[id^="kc-"]').forEach((other) => {{
            if (other.__kcMutedForSwitch) {{ other.muted = false; other.__kcMutedForSwitch = false; }}
          }});
          if (priorAct && priorAct !== el && priorAct.paused) {{
            priorAct.muted = false;
            priorAct.volume = 1;
            const pr = priorAct.play();
            if (pr && pr.catch) pr.catch(() => {{}});
          }}
        }} catch (eKeep) {{}}
      }};
      if (navSeq) {{
        // This element is the navigation's audible owner; anything else that
        // starts while it is pending (a superseded switch, a duplicate of the
        // same take) is stopped by the parent-realm guards.
        try {{ el.__kcNavSeq = navSeq; parentWin.__kcNavOwnerEl = el; }} catch (eOw) {{}}
      }}
      if (stayPaused) {{
        try {{ el.pause(); }} catch (eSpP) {{}}
        // Resume plays the new key from its first chord, not from where the old take paused.
        try {{ parentWin.__kcForceResumeFromStart = true; }} catch (eSpR) {{}}
        try {{ parentWin.__kcLastPauseT = 0; parentWin.__kcLastSeekT = 0; }} catch (eSpT) {{}}
        finish();
        return true;
      }}
      // The outgoing take goes silent the instant the target starts (muted, not
      // paused: a failed start unmutes it again); finish() then pauses it. Two
      // keys were audible together for the moment between play() and finish().
      parentDoc.querySelectorAll('audio[id^="kc-"]').forEach((other) => {{
        if (other !== el && !other.paused && !other.muted) {{
          try {{ other.muted = true; other.__kcMutedForSwitch = true; }} catch (eMu) {{}}
        }}
      }});
      const p = el.play();
      if (!el.paused && Number(el.readyState || 0) >= 2) {{
        finish();
      }} else if (Number(el.readyState || 0) >= 2) {{
        if (p && p.then) {{
          p.then(finish).catch(() => {{ failKeepPrior('play_reject'); }});
        }} else if (!el.paused) {{
          finish();
        }} else {{
          failKeepPrior('play_sync_fail');
        }}
      }} else {{
        // Do NOT rely on an element 'playing' listener or window.setTimeout here:
        // both live in THIS iframe's realm, and Streamlit remounts the player frame
        // on every command, after which the browser never invokes them. That left
        // finish() unrun: the old key kept playing under the new one, the highlight
        // and Lead Sheet never followed, and Python never received the key ack.
        // Poll from the parent-realm scheduler instead.
        // play() already flipped paused=false: the buffer is committed to start, so
        // complete the ownership transition NOW instead of waiting for a callback
        // that a frame remount may silently drop.
        if (!el.paused) {{
          finish();
          return true;
        }}
        let swDone = false;
        const swTry = () => {{
          if (swDone) return true;
          if (!el.paused && Number(el.readyState || 0) >= 2) {{
            swDone = true;
            finish();
            return true;
          }}
          return false;
        }};
        if (p && p.catch) p.catch(() => {{ if (!swDone) {{ swDone = true; failKeepPrior('play_reject'); }} }});
        let swWaited = 0;
        const swPoll = () => {{
          if (navStale()) {{ swDone = true; finish(); return; }}
          if (swDone || swTry()) return;
          swWaited += 40;
          if (swWaited >= 1500) {{
            swDone = true;
            if (!el.paused) finish();
            else failKeepPrior('play_timeout');
            return;
          }}
          kcSched(swPoll, 40);
        }};
        kcSched(swPoll, 40);
      }}
      return true;
    }};
    function silenceLeadSheetIframes(seekZero) {{
      try {{
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const doc = frame.contentDocument;
            if (!doc) return;
            const live = doc.getElementById('live-audio');
            if (live) {{
              live.pause();
              if (seekZero) {{ try {{ live.currentTime = 0; }} catch (eZ) {{}} }}
            }}
            doc.querySelectorAll('audio').forEach((a) => {{
              try {{
                a.pause();
                if (seekZero) {{ try {{ a.currentTime = 0; }} catch (eZ2) {{}} }}
              }} catch (eA) {{}}
            }});
          }} catch (eF) {{}}
        }});
      }} catch (eAll) {{}}
    }}
    const _abortTransportPlaybackInner = abortTransportPlayback;
    abortTransportPlayback = function (opts) {{
      _abortTransportPlaybackInner(opts);
      silenceLeadSheetIframes(!!(opts && opts.seekZero));
    }};
    // Capture-phase: Pause / Resume / Stop silence dual-buffer immediately.
    function bufferIsAudible(a) {{
      try {{
        // Audible = actually producing sound. Do not treat muted warm-preloads
        // as playing (that desynced Pause vs Resume across surfaces).
        return !!(a && !a.paused && !a.ended && !a.muted
          && Number(a.volume || 0) > 0.01);
      }} catch (e) {{ return false; }}
    }}
    function anyAudibleBuffer() {{
      try {{
        const a0 = parentDoc.getElementById('kc-buf-0');
        const a1 = parentDoc.getElementById('kc-buf-1');
        return [a0, a1].some(bufferIsAudible);
      }} catch (eA) {{ return false; }}
    }}
    function anyBufferRunning() {{
      // Broader than audible volume check — covers brief volume flickers — but
      // still ignores muted warm-preloads (those must stay muted=true).
      try {{
        const a0 = parentDoc.getElementById('kc-buf-0');
        const a1 = parentDoc.getElementById('kc-buf-1');
        return [a0, a1].some((a) => a && !a.paused && !a.ended && !a.muted);
      }} catch (eR) {{ return false; }}
    }}
    parentWin.__kcAnyAudibleBuffer = anyAudibleBuffer;
    parentWin.__kcAnyBufferRunning = anyBufferRunning;
    function syncVisibleTransport() {{
      let userHold = false;
      try {{ userHold = !!(parentWin.__kcDual && parentWin.__kcDual.userPaused); }} catch (eU) {{}}
      try {{ userHold = userHold || parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eS) {{}}
      // Labels follow actual dual-buffer playback. Cycle Pause/Resume and Live
      // Stop/Resume must share this probe — never Streamlit Held alone.
      let anyPlaying = anyAudibleBuffer() || anyBufferRunning();
      let playKick = false;
      try {{ playKick = Number(state.playKickUntil || 0) > Date.now(); }} catch (eK) {{}}
      let handoffInFlight = false;
      try {{
        // A pass that ended before its next take arrived waits for it (onEnded's trySwap): the
        // cycle is still playing, between two keys -- not a Pause. Read as silence it latched a
        // pause nobody pressed, which ended that wait (the late take then never started).
        const awaitingNext = !!(state._kcAwaitNext && state._kcAwaitNext === state._kcEndWait
          && state.enabled);
        handoffInFlight = !!(state.swapping || state.pendingHandoff || state.ending
          || state._kcPlayInFlight || awaitingNext);
      }} catch (eH) {{ handoffInFlight = false; }}
      let bufferingOrStarting = false;
      try {{
        const actB = activeAudio();
        if (actB && !actB.ended) {{
          const hasSrc = !!(
            String(actB.currentSrc || actB.src || '').trim()
            || actB.getAttribute('data-kc-url')
          );
          if (hasSrc) {{
            if (actB.seeking) bufferingOrStarting = true;
            else if (Number(actB.readyState || 0) < 3 && actB.paused === false)
              bufferingOrStarting = true;
            else if (Number(actB.readyState || 0) < 2 && !actB.paused)
              bufferingOrStarting = true;
            else if (Number(actB.networkState || 0) === 2 && !anyPlaying)
              bufferingOrStarting = true;
          }}
        }}
      }} catch (eBuf) {{ bufferingOrStarting = false; }}
      let paused = false;
      // Explicit user hold wins over playKick / buffering grace. Clearing the
      // hold while buffers are silent left Pause labels + no userPaused after
      // an ordinary Pause click (Resume then could not continue from place).
      if (userHold && !anyPlaying) {{
        state._silentSince = 0;
        paused = true;
        try {{ parentWin.__kcTransportPaused = true; }} catch (eTPh) {{}}
      }} else if (anyPlaying || playKick || bufferingOrStarting || handoffInFlight) {{
        // The wait is over when the awaited key is heard -- not when the take that was left starts
        // again for a moment (a stray retry, silenced at once by the one-audible rule).
        if (anyPlaying) {{
          const pA = kcPendingTake();
          let heardAwaited = !pA;
          if (pA) {{
            try {{
              ['kc-buf-0', 'kc-buf-1'].forEach((id) => {{
                const b = parentDoc.getElementById(id);
                if (b && bufferIsAudible(b) && (String(b.getAttribute('data-kc-sounding') || '').trim() === pA.key
                    || (pA.url && urlsMatch(b, pA.url)))) heardAwaited = true;
              }});
            }} catch (eHa) {{}}
          }}
          if (heardAwaited) kcClearPendingTake();
        }}
        try {{
          state.userPaused = false;
          parentWin.sessionStorage.setItem('kc_user_paused', '0');
          if (anyPlaying || playKick) parentWin.__kcHadAudible = true;
          state._silentSince = 0;
        }} catch (eClr) {{}}
        paused = false;
      }} else if (userHold) {{
        state._silentSince = 0;
        paused = true;
      }} else if (kcPendingTake()) {{
        // Waiting for a key the musician moved to (its take is being prepared): not a Pause,
        // however long it takes. Only the musician's Pause, a Stop or the server holds it.
        state._silentSince = 0;
        paused = false;
      }} else if (parentWin.__kcHadAudible) {{
        const nowMs = Date.now();
        if (!state._silentSince) state._silentSince = nowMs;
        if ((nowMs - Number(state._silentSince || 0)) < 500) {{
          paused = false;
        }} else if (state.enabled) {{
          try {{
            state.userPaused = true;
            parentWin.sessionStorage.setItem('kc_user_paused', '1');
          }} catch (eLatch) {{}}
          paused = true;
        }} else {{
          paused = true;
        }}
      }} else {{
        state._silentSince = 0;
        try {{
          const act = activeAudio();
          paused = !!(act && act.paused);
        }} catch (eAct) {{
          paused = true;
        }}
      }}
      try {{ parentWin.__kcTransportPaused = !!paused; }} catch (eTP) {{}}
      // The cycle ended on its completed final key: show the end state the server shows once it has
      // recorded it (Pause, not pressable), never an actionable Resume -- also while that is pending.
      const ended = finalTakeCompleted();
      const want = (paused && !ended) ? 'Resume' : 'Pause';
      const btn = parentDoc.querySelector('[class*="st-key-backing_key_cycle_pause_btn"] button');
      if (btn) {{
        try {{
          if (ended) {{
            if (!btn.disabled) {{ btn.disabled = true; btn.setAttribute('data-kc-final-end', '1'); }}
          }} else if (btn.getAttribute('data-kc-final-end') === '1') {{
            btn.removeAttribute('data-kc-final-end');
            btn.disabled = false;  // only a disable this page made; a new start re-renders it
          }}
        }} catch (eFd) {{}}
        const labelEl = btn.querySelector('p') || btn;
        const cur = String(labelEl.textContent || '').replace(/\\s+/g, ' ').trim();
        if (cur !== want) labelEl.textContent = want;
        // The icon follows the real playback state too (Key Cycling console).
        try {{
          const ico = btn.querySelector('[data-testid="stIconMaterial"]');
          const glyph = (paused && !ended) ? 'play_arrow' : 'pause';
          if (ico && String(ico.textContent || '').trim() !== glyph) ico.textContent = glyph;
        }} catch (eIco) {{}}
      }}
      // Live Follow-Along: Stop while playing, Resume when held (not Pause).
      try {{
        parentDoc.querySelectorAll('button').forEach((b) => {{
          const t = String(b.innerText || b.textContent || '').replace(/\\s+/g, ' ').trim();
          if (
            /^(⏸\\s*)?Pause playback$/i.test(t)
            || /^(▶\\s*)?Resume playback$/i.test(t)
            || /^■\\s*Stop playback$/i.test(t)
          ) {{
            const next = paused ? '▶ Resume playback' : '■ Stop playback';
            if (t !== next) {{
              const labelEl = b.querySelector('p') || b;
              labelEl.textContent = next;
            }}
          }}
        }});
      }} catch (eLive) {{}}
      try {{
        if (typeof parentWin.__kcSyncLeadSheetTransport === 'function') {{
          parentWin.__kcSyncLeadSheetTransport();
        }}
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const w = frame.contentWindow;
            if (w && typeof w.__kcSyncLeadSheetTransport === 'function') w.__kcSyncLeadSheetTransport();
            if (w && typeof w.parent !== 'undefined') {{
              try {{
                if (typeof w.__kcLeadSheetSyncTransport === 'function') w.__kcLeadSheetSyncTransport();
              }} catch (e2) {{}}
            }}
          }} catch (eI) {{}}
        }});
      }} catch (eLS) {{}}
    }}
    function enforceAudibleSurfaces() {{
      if (parentWin.__kcSyncing) return;
      parentWin.__kcSyncing = true;
      try {{
        syncVisibleTransport();
        // Only one dual-buffer element may be audible. Overlap after natural
        // handoff makes the next key sound faster/louder.
        try {{
          const a0 = parentDoc.getElementById('kc-buf-0');
          const a1 = parentDoc.getElementById('kc-buf-1');
          let kickLive = false;
          try {{ kickLive = Number(state.playKickUntil || 0) > Date.now(); }} catch (eK2) {{}}
          if (state.userPaused && !kickLive) {{
            // Pause coordination: keep every surface silent while held.
            // Skip while Resume playKick is live — abort was re-silencing Resume.
            try {{ abortTransportPlayback({{ seekZero: false }}); }} catch (eAP) {{}}
          }} else if (!state.userPaused || kickLive) {{
            const act = activeAudio();
            [a0, a1].forEach((el) => {{
              if (!el || el === act) {{
                if (el && el === act) {{
                  try {{ el.muted = false; if (Number(el.volume || 0) < 0.05) el.volume = 1; }} catch (eU) {{}}
                }}
                return;
              }}
              // Idle may be muted warm-preload (ok) or accidentally unmuted.
              if (!el.paused && Number(el.currentTime || 0) > 0.02) {{
                try {{ el.pause(); }} catch (eP) {{}}
              }}
              if (!el.muted || Number(el.volume || 0) > 0.01) {{
                try {{ el.muted = true; el.volume = 0; }} catch (eM) {{}}
              }}
            }});
            // The same for preparation / parked takes: one of them sounding while the active take sounds is two
            // backing takes at once (the stray next key, cloud 2026-12-10). The active take is the one heard; a
            // Next / Previous still starting its own element is left to finish (kcQuietPrepared skips it).
            try {{
              const actAudible = !!(act && !act.paused && !act.ended && !act.muted && Number(act.volume || 0) > 0.01);
              if (actAudible) {{
                parentDoc.querySelectorAll('audio[id^="kc-prep-"], audio[id^="kc-park-"]').forEach((p) => {{
                  if (p && !p.paused && !p.muted && Number(p.volume || 0) > 0.01) kcQuietPrepared(p, 'tick');
                }});
              }}
            }} catch (ePrep) {{}}
          }}
          // Lead-sheet iframe must not double the audible mix while cycling owns audio.
          // Muted preload elements are left alone; only unmuted playing audio is stopped.
          // Only while cycling REALLY owns audio (2026-12-02, Karaoke report): this tick is
          // installed once per tab by any bridge render -- also the Off / teardown disable
          // command -- and never cleared, so it kept pausing every other iframe player (the
          // Karaoke countdown's #live-audio after 0.23 s) with Key Cycling Off. Now it needs
          // Key Cycling enabled AND one of its own kc-* elements sounding (or a Key Cycling
          // Pause being held: "keep every surface silent while held", above).
          let kcOwnsAudio = false;
          try {{
            if (state.enabled) {{
              kcOwnsAudio = !!state.userPaused
                || [...parentDoc.querySelectorAll('audio[id^="kc-"]')].some((k) => k
                  && !k.paused && !k.ended && !k.muted && Number(k.volume || 0) > 0.01);
            }}
          }} catch (eOwn) {{ kcOwnsAudio = false; }}
          if (kcOwnsAudio) try {{
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const doc = frame.contentDocument;
                if (!doc) return;
                doc.querySelectorAll('audio').forEach((a) => {{
                  try {{
                    if (!a.paused && !a.muted && Number(a.volume || 0) > 0.01
                        && Number(a.currentTime || 0) > 0.02) {{
                      a.pause();
                    }}
                  }} catch (eA) {{}}
                }});
              }} catch (eF) {{}}
            }});
          }} catch (eLS) {{}}
        }} catch (eOne) {{}}
        let hold = String(parentWin.__kcAudibleHold || '').trim();
        try {{
          const bufs = ['kc-buf-0', 'kc-buf-1']
            .map((id) => parentDoc.getElementById(id))
            .filter(Boolean);
          // A handoff can play from a kc-prep-* / kc-park-* element: when no
          // dual buffer is playing, read the audible Key Cycling player nearest
          // its start (reading the paused buffer kept its old key and the
          // console trailed the music until Python re-rendered it). Nearest its
          // start, not page order or start time: at a handoff the outgoing take
          // is still ending, and incoming takes were warmed up muted earlier.
          let playing = bufs.find((a) => a && !a.paused && Number(a.currentTime || 0) > 0.05);
          if (!playing) {{
            [...parentDoc.querySelectorAll('audio[id^="kc-"]')].forEach((a) => {{
              if (a && !a.paused && !a.ended && !a.muted && Number(a.volume) > 0.01 && Number(a.currentTime || 0) > 0.05
                  && (!playing || Number(a.currentTime) < Number(playing.currentTime))) playing = a;
            }});
          }}
          const act = playing || activeAudio();
          const live = act
            ? String(act.getAttribute('data-kc-sounding') || '').trim()
            : '';
          if (live) {{
            hold = live;
            parentWin.__kcAudibleHold = live;
            if (String(parentWin.__kcLastSounding || '') !== live) {{
              parentWin.__kcLastSounding = live;
            }}
          }}
        }} catch (eLive) {{}}
        if (!hold) return;
        const chip = parentDoc.querySelector('.ui-key-cycle-chip-on');
        const chipKey = chip ? String(chip.getAttribute('data-key') || '').trim() : '';
        const strong = parentDoc.querySelector('.ui-key-cycle-playbar strong');
        const strongKey = strong ? String(strong.textContent || '').trim() : '';
        if (chipKey !== hold || strongKey !== hold) {{
          try {{ syncHighlight(hold); }} catch (eH) {{}}
        }}
        // The chart on screen names its key; a rerun that re-rendered the
        // sheet, or a chart applied under the wrong label, is caught here.
        const shown = shownChartKey();
        if (shown ? shown === hold : String(parentWin.__kcSheetKey || '') === hold) return;
        const chart = (parentWin.__kcChartByKey || {{}})[hold];
        if (chart) {{
          try {{ applyLeadSheetHtml(chart, hold); }} catch (eC) {{}}
        }}
      }} catch (eE) {{}}
      finally {{ parentWin.__kcSyncing = false; }}
    }}
    parentWin.__kcSyncVisibleTransport = syncVisibleTransport;
    // A page render the server built before it learned of the newest Previous / Next (its ack takes
    // ~2 s, the run ~2 s more) re-renders the Key Cycling console and reloads the singing panel with
    // the older key's chart, after the page had already switched them with the audio. Browser runs
    // 2026-11-21 on 51e6aaaa: Next2 -> G minor sounded while the console went back to "2 / 12 D
    // minor" for ~4 s; Previous -> D minor sounded under G minor's Lead Sheet cells for ~5 s. Stale
    // player commands are already dropped (ackedSwitchSeq); the console and chart are repaired here
    // from the take that is actually sounding: exactly one unmuted Key Cycling take, past its start,
    // no handoff in flight. Its key comes from the take's own file (never a label).
    function kcRepairStaleDisplay() {{
      try {{
        if (!state || !state.enabled) return;
        if (state.swapping || state.pendingHandoff || state.ending) return;
        const sounding = ['kc-buf-0', 'kc-buf-1']
          .map((id) => parentDoc.getElementById(id))
          .filter((a) => a && !a.paused && !a.ended && !a.muted && Number(a.volume || 0) > 0.01
            && Number(a.currentTime || 0) > 0.3);
        if (sounding.length !== 1) return;
        const el = sounding[0];
        const live = String(kcUrlOwner(el) || '').trim();
        if (!live) return;
        const bar = parentDoc.querySelector('.ui-key-cycle-playbar.kc-console');
        let stale = false;
        if (bar) {{
          const seqC = String(bar.getAttribute('data-seq') || '').split(',').map((k) => k.trim()).filter(Boolean);
          let labs = [];
          try {{ labs = JSON.parse(bar.getAttribute('data-kc-labels') || '[]'); }} catch (eJ) {{ labs = []; }}
          const ix = seqC.indexOf(live);
          if (ix >= 0) {{
            const cur = bar.querySelector('.kc-console-current');
            const pos = bar.querySelector('.kc-console-position');
            if (cur && labs[ix] && String(cur.textContent || '').trim() !== String(labs[ix]).trim()) stale = true;
            if (pos && String(pos.textContent || '').trim() !== String(ix + 1) + ' / ' + String(seqC.length)) stale = true;
          }}
        }}
        const chip = parentDoc.querySelector('.ui-key-cycle-chip-on');
        if (chip && String(chip.getAttribute('data-key') || '').trim() !== live) stale = true;
        if (stale) {{
          try {{ syncHighlight(live); }} catch (eH) {{}}
          try {{
            const bagR = parentWin.__kcDisplayRepairs || (parentWin.__kcDisplayRepairs = []);
            bagR.push({{ t: Date.now(), what: 'console', key: live }});
            if (bagR.length > 40) bagR.shift();
          }} catch (eB) {{}}
        }}
        // Which key the sheet on screen is for: the page marks every chart it places
        // (data-kc-playing-key); the server's own render carries no mark (and its cycle charts
        // name data-kc-chart-key), so an unmarked sheet is one the page did not place for this take.
        let placedFor = '';
        let haveSheet = false;
        parentDoc.querySelectorAll('iframe').forEach((frame) => {{
          try {{
            const root = frame.contentDocument && frame.contentDocument.getElementById('live-chart-root');
            const sh = root && root.querySelector('.backing-chart-sheet, .lead-sheet');
            if (sh && !haveSheet) {{
              haveSheet = true;
              placedFor = String(sh.getAttribute('data-kc-playing-key') || sh.getAttribute('data-kc-chart-key') || '').trim();
            }}
          }} catch (eF) {{}}
        }});
        const shown = placedFor;
        if (haveSheet && shown !== live) {{
          const chart = (parentWin.__kcChartByKey || {{}})[live];
          if (chart) {{
            applyLeadSheetHtml(chart, live);
            const tNow = Number(el.currentTime || 0);
            try {{ restartChordFollow(tNow); }} catch (eR) {{}}
            try {{
              parentDoc.querySelectorAll('iframe').forEach((frame) => {{
                try {{
                  const w = frame.contentWindow;
                  if (w && typeof w.__kcRestartChordFollow === 'function') w.__kcRestartChordFollow(tNow);
                }} catch (eW) {{}}
              }});
            }} catch (eIf) {{}}
            try {{
              const bagR = parentWin.__kcDisplayRepairs || (parentWin.__kcDisplayRepairs = []);
              bagR.push({{ t: Date.now(), what: 'chart', key: live, was: shown }});
              if (bagR.length > 40) bagR.shift();
            }} catch (eB2) {{}}
          }}
        }}
      }} catch (eRep) {{}}
    }}
    parentWin.__kcRepairStaleDisplay = kcRepairStaleDisplay;
    try {{ window.setInterval(kcRepairStaleDisplay, 400); }} catch (eIv) {{}}
    try {{
      parentWin.__kcOnTransportClick = function (ev) {{
        const path = (typeof ev.composedPath === 'function') ? ev.composedPath() : [];
        const raw = ev && ev.target;
        let t = raw && raw.nodeType === 1 ? raw : (raw && raw.parentElement);
        // Prefer composedPath so clicks inside Streamlit button chrome still match.
        for (let i = 0; i < path.length; i++) {{
          const el = path[i];
          if (el && el.nodeType === 1 && el.classList && (
            [...el.classList].some((c) => c.indexOf('st-key-backing_key_cycle_pause_btn') >= 0)
            || [...el.classList].some((c) => c.indexOf('st-key-backing_key_cycle_prev_btn') >= 0)
            || [...el.classList].some((c) => c.indexOf('st-key-backing_key_cycle_advance_btn') >= 0)
            || [...el.classList].some((c) => c.indexOf('st-key-stop_backing_btn') >= 0)
          )) {{
            t = el;
            break;
          }}
        }}
        if (!t || !t.closest) {{
          // Fallback: label match when Streamlit strips/relocates key classes.
          const btnHit = (path || []).find((el) => el && el.tagName === 'BUTTON')
            || (raw && raw.closest && raw.closest('button'));
          if (btnHit) {{
            const lab = kcPauseBtnLabel(btnHit);
            if (/^(⏸\\s*)?Pause$|^(▶\\s*)?Resume$/i.test(lab)
              || /Pause playback|Resume playback/i.test(lab)) {{
              // Streamlit's button only toggles when the card channel was not
              // available (the command already reached Python through it).
              if (typeof parentWin.__kcPauseBtnHandler === 'function') {{
                parentWin.__kcPauseBtnHandler(ev);
              }}
              if (typeof parentWin.__kcPauseRouted === 'function') parentWin.__kcPauseRouted(ev);
            }} else if (kcOwnsStepButton(btnHit) && (/^([◀⏮]\\s*)?Previous( key)?$/i.test(lab)
                || /^([▶⏭]\\s*)?Next( key)?(\\s*[▶⏭])?$/i.test(lab))) {{
              if (typeof parentWin.__kcStepBtnHandler === 'function') {{
                parentWin.__kcStepBtnHandler({{
                  currentTarget: btnHit, target: btnHit, type: (ev && ev.type) || 'click', orig: ev,
                }});
              }}
              try {{ ev.preventDefault(); }} catch (ePf) {{}}
              try {{ ev.stopPropagation(); }} catch (eSf) {{}}
              try {{ if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }} catch (eIf) {{}}
            }}
          }}
          return;
        }}
        const pauseRoot = t.closest('[class*="st-key-backing_key_cycle_pause_btn"]')
          || (t.classList && [...t.classList].some((c) => c.indexOf('st-key-backing_key_cycle_pause_btn') >= 0) ? t : null);
        if (pauseRoot) {{
          // pointerdown/mousedown/click all route here; __kcPauseBtnHandler
          // debounce collapses one gesture to a single Pause/Resume.
          // Python must leave Held / Running (or the next remount re-publishes
          // paused): through the card channel, else the Streamlit button.
          if (typeof parentWin.__kcPauseBtnHandler === 'function') {{
            parentWin.__kcPauseBtnHandler(ev);
          }}
          if (typeof parentWin.__kcPauseRouted === 'function') parentWin.__kcPauseRouted(ev);
          return;
        }}
        const stepRoot = t.closest('[class*="st-key-backing_key_cycle_prev_btn"]')
          || t.closest('[class*="st-key-backing_key_cycle_advance_btn"]')
          || (t.classList && (
            [...t.classList].some((c) => c.indexOf('st-key-backing_key_cycle_prev_btn') >= 0)
            || [...t.classList].some((c) => c.indexOf('st-key-backing_key_cycle_advance_btn') >= 0)
          ) ? t : null);
        if (stepRoot) {{
          // Capture-phase step so Previous/Next swap audio even when the
          // per-button click hook was dropped by a remount. SwitchPrepared
          // posts a playing ack for Python — do not also let Streamlit Next
          // advance or the session can step twice (Am then Gm).
          if (typeof parentWin.__kcStepBtnHandler === 'function') {{
            parentWin.__kcStepBtnHandler({{
              currentTarget: stepRoot, target: stepRoot, type: (ev && ev.type) || 'click', orig: ev,
            }});
          }}
          try {{ ev.preventDefault(); }} catch (eP) {{}}
          try {{ ev.stopPropagation(); }} catch (eS) {{}}
          try {{ if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }} catch (eI) {{}}
          return;
        }}
        const btn = t.closest('button') || (t.tagName === 'BUTTON' ? t : null);
        if (!btn) return;
        const label = kcPauseBtnLabel(btn);
        // Cycle Pause/Resume may render without a stable key class after remount.
        if (/^(⏸\\s*)?Pause$|^(▶\\s*)?Resume$/i.test(label)) {{
          if (typeof parentWin.__kcPauseBtnHandler === 'function') {{
            parentWin.__kcPauseBtnHandler(ev);
          }}
          if (typeof parentWin.__kcPauseRouted === 'function') parentWin.__kcPauseRouted(ev);
          return;
        }}
        if (kcOwnsStepButton(btn) && (/^([◀⏮]\\s*)?Previous( key)?$/i.test(label)
            || /^([▶⏭]\\s*)?Next( key)?(\\s*[▶⏭])?$/i.test(label))) {{
          if (typeof parentWin.__kcStepBtnHandler === 'function') {{
            parentWin.__kcStepBtnHandler({{
              currentTarget: btn, target: btn, type: (ev && ev.type) || 'click', orig: ev,
            }});
          }}
          try {{ ev.preventDefault(); }} catch (eP2) {{}}
          try {{ ev.stopPropagation(); }} catch (eS2) {{}}
          try {{ if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }} catch (eI2) {{}}
          return;
        }}
        const kcStopRoot = t.closest('[class*="st-key-backing_key_cycle_stop_btn"]');
        if (kcStopRoot) {{
          // Key Cycling Stop: silence now; the page re-presses it until Python
          // has turned cycling off (a Streamlit button press can be lost while
          // handoff acks rerun the page). Stop is idempotent.
          if (!parentWin.__kcStopWanted) parentWin.__kcStopTries = 0;
          parentWin.__kcStopWanted = Date.now();
          try {{ if (typeof parentWin.__kcHardStop === 'function') parentWin.__kcHardStop(); }} catch (eKs) {{}}
          return;
        }}
        const stopRoot = t.closest('[class*="st-key-stop_backing_btn"]');
        if (stopRoot || label === '■ Stop' || label.indexOf('■ Stop') === 0) {{
          parentWin.__kcClickT0 = kcNow();
          if (typeof parentWin.__kcHardStop === 'function') parentWin.__kcHardStop();
          return;
        }}
      }};
      // The one decision for every Key Cycling Pause/Resume control -- the console's
      // button and the Lead Sheet's live player: would a press made now Pause (true)
      // or Resume (false)? If a buffer is running → Pause (hold place). Otherwise →
      // Resume. Explicit user hold + silent buffers → Resume (not a no-op).
      function kcCyclePressPauses(label) {{
        const prog = !!parentWin.__kcProgrammaticResumeClick;
        let running = false;
        try {{
          running = (typeof anyAudibleBuffer === 'function' && anyAudibleBuffer())
            || (typeof anyBufferRunning === 'function' && anyBufferRunning());
        }} catch (eRun) {{ running = false; }}
        // Do NOT treat playKick alone as running while deciding Pause —
        // that blocked Pause during the post-Play grace window.
        let held = false;
        try {{
          held = !!(state.userPaused)
            || parentWin.sessionStorage.getItem('kc_user_paused') === '1';
        }} catch (eH) {{ held = !!state.userPaused; }}
        // "Starting…": a Previous / Next (or Play) take is still loading, so
        // nothing is audible yet, but the transport is running: that press is
        // a Pause, not a Resume (it used to start the take behind the Pause).
        const starting = !prog && !running && !held && /^Starting/i.test(String(label || ''));
        if (starting) running = true;
        // The transport is playing and the musician is not holding: this press
        // is a Pause even when nothing is audible at this instant -- the few
        // milliseconds between one take ending and the next starting at an
        // automatic key change, or a take still loading. Judged by sound
        // alone, that press became a Resume no-op and cycling carried on.
        let tpIntent = '';
        try {{ tpIntent = String(((parentWin.__backingTransportState || {{}}).transport) || ''); }} catch (eTp) {{ tpIntent = ''; }}
        if (!prog && !running && !held && tpIntent === 'playing') running = true;
        // Waiting for the key a Previous / Next moved to: the musician has not paused, so this
        // press is a Pause (trace seq390_11: it resumed the key that was left).
        if (!prog && !running && !held && kcPendingTake()) running = true;
        return !prog && running;
      }}
      parentWin.__kcCyclePressPauses = function () {{
        let label = '';
        try {{
          label = kcPauseBtnLabel(parentDoc.querySelector('[class*="st-key-backing_key_cycle_pause_btn"] button'));
        }} catch (eL) {{}}
        return kcCyclePressPauses(label);
      }};
      // One press, one action (browser diagnosis 2026-11-18, dev and the KC candidate alike). A press
      // reaches the console's handlers as pointerdown, mousedown and click, through both the document
      // and the button hooks. On a busy phone its click can be handled seconds after its pointerdown --
      // or the press is simply held -- and the old time windows (Next / Previous 1200 ms, Pause 500 ms)
      // then counted that click as a second press: one Next moved two keys, one Pause paused and
      // resumed. A press is known by identity instead: its pointerdown (or keydown) opens it and acts;
      // its mousedown and click belong to it however late they come; it ends at its click, at a
      // release off the button, at pointercancel, or when the next press opens. A click with no open
      // press (keyboard, assistive technology, a script) is a press of its own.
      try {{
        if (!parentWin.__kcGestureEndBound) {{
          // Page main world, like the transport capture: these listeners outlive this bridge frame.
          parentWin.eval(`(function () {{
            if (window.__kcGestureEndBound) return;
            window.__kcGestureEndBound = true;
            var end = function (ev) {{
              try {{
                var G = window.__kcGest || {{}};
                Object.keys(G).forEach(function (root) {{
                  var g = G[root];
                  if (!g || !g.open) return;
                  if (ev.type === 'keydown' || ev.type === 'contextmenu') {{
                    // A key press, or a long press that opened a menu instead of clicking, is not
                    // part of an open pointer press: that press will not click any more.
                    if (!g.kbd && (ev.type === 'contextmenu' || ev.key === 'Enter' || ev.key === ' ')) g.open = false;
                    return;
                  }}
                  if (ev.type === 'keyup') {{
                    // A key press's click (if the browser makes one) comes before its keyup ends.
                    if (g.kbd) setTimeout(function () {{ if (G[root] === g) g.open = false; }}, 0);
                    return;
                  }}
                  if (g.kbd) return;
                  if (g.pid != null && ev.pointerId != null && ev.pointerId !== g.pid) return;
                  var t = ev.target;
                  var on = !!(t && ((g.el && g.el.contains && g.el.contains(t))
                    || (t.closest && t.closest('[class*="' + root + '"]'))));
                  if (ev.type === 'pointercancel' || !on) g.open = false;  // no click will follow
                }});
              }} catch (e) {{}}
            }};
            document.addEventListener('pointerup', end, true);
            document.addEventListener('pointercancel', end, true);
            document.addEventListener('keyup', end, true);
            document.addEventListener('keydown', end, true);
            document.addEventListener('contextmenu', end, true);
          }})();`);
        }}
      }} catch (eGe) {{}}
      // True when ``ev`` starts a new press of the control ``root`` (act on it); false when it is a
      // later event of a press already acted on. Calls from code (no event) always act.
      function kcGesturePress(root, ev) {{
        const real = (ev && ev.orig) || ev;
        const ty = String((real && real.type) || (ev && ev.type) || '');
        if (!ty) return true;
        const G = parentWin.__kcGest || (parentWin.__kcGest = {{}});
        const g = G[root];
        const open = () => {{
          let el = null;
          try {{ el = real && real.target && real.target.closest ? real.target.closest('button') : null; }} catch (eEl) {{}}
          const ng = {{ open: true, kbd: ty === 'keydown', el: el,
                       pid: (ty === 'pointerdown' && real.pointerId != null) ? real.pointerId : null, at: Date.now() }};
          G[root] = ng;
          try {{ real.__kcGestureOf = ng; }} catch (eM) {{}}
          return true;
        }};
        if (ty === 'pointerdown' || ty === 'keydown') return open();
        if (ty === 'mousedown') {{
          if (g && g.open && !g.kbd) {{ try {{ real.__kcGestureOf = g; }} catch (eM2) {{}} return false; }}
          return open();  // a mouse without pointer events
        }}
        if (ty === 'click') {{
          // The Lead Sheet's Pause / Resume presses the console's button from code: always a press.
          if (parentWin.__kcCodePress) {{ if (g) g.open = false; return true; }}
          if (g && g.open) {{
            g.open = false;  // the open press's own click, however late it is handled
            try {{ real.__kcGestureOf = g; }} catch (eM3) {{}}
            return false;
          }}
          return true;
        }}
        return true;
      }}
      parentWin.__kcGesturePress = kcGesturePress;
      parentWin.__kcPauseBtnHandler = function (ev) {{
        const now = kcNow();
        // Live Stop already paused buffers and is clicking Streamlit only to
        // enter Held — do not toggle audio again (that immediately Resumed).
        if (parentWin.__kcProgrammaticPauseClick) return;
        // Streamlit-only Resume click after client already started audio.
        if (parentWin.__kcSkipPauseHandler) return;
        // Document capture and the button capture both see one gesture: one press, one toggle
        // (kcGesturePress). A call from code, with no event, keeps the 500 ms guard.
        const realP = (ev && ev.orig) || ev;
        if (realP && realP.type) {{
          try {{
            if (realP.__kcPauseSeen) return;
            realP.__kcPauseSeen = true;
          }} catch (eSeenP) {{}}
          if (!kcGesturePress('backing_key_cycle_pause_btn', ev)) return;
        }} else if (now - Number(parentWin.__kcPauseToggleAt || 0) < 500) return;
        parentWin.__kcPauseToggleAt = now;
        parentWin.__kcClickT0 = now;
        // The cycle ended on its completed final key: there is nothing to pause or resume, and a
        // Resume here replayed that take (browser trace 2026-11-16). Not reported to the server either.
        if (finalTakeCompleted()) {{
          try {{ syncVisibleTransport(); }} catch (eFv) {{}}
          return;
        }}
        // Commands built BEFORE Python processes this click still carry the old paused
        // state and the epoch that was current at click time; applying one would undo
        // the user's Pause/Resume for seconds. Python bumps the epoch when it handles the
        // toggle, so only commands with a NEWER epoch may change transport state.
        try {{
          parentWin.__kcPauseGuard = {{
            epoch: Number((parentWin.__kcLastCmd && parentWin.__kcLastCmd.epoch) || 0),
            until: Date.now() + 20000,
          }};
        }} catch (ePG) {{}}
        // Count before pause/resume so a throw cannot hide that the binding fired.
        parentWin.__kcPauseApplies = Number(parentWin.__kcPauseApplies || 0) + 1;
        try {{
          // Prefer the visible control label only for diagnostics; actual audio
          // decides Pause vs Resume (stale Pause + stopped banner blocked Resume).
          let label = '';
          try {{
            const b = parentDoc.querySelector(
              '[class*="st-key-backing_key_cycle_pause_btn"] button'
            );
            label = kcPauseBtnLabel(b);
          }} catch (eL) {{}}
          try {{ parentWin.__kcLastPauseLabel = label; }} catch (eLb) {{}}
          // Programmatic live-Resume must never flip to Pause mid-gesture.
          const prog = !!parentWin.__kcProgrammaticResumeClick;
          const running = kcCyclePressPauses(label);
          // Whether this press paused: a start command built before a Pause is held (applyCmd).
          try {{
            parentWin.__kcPauseGuard.pause = !(prog || !running);
            parentWin.__kcPauseGuard.cycle = String(state.cycleId || '');
          }} catch (ePgM) {{}}
          // Simplify: running (audible) → Pause; otherwise → Resume.
          if (prog || !running) {{
            // A setting changed while paused: the paused take is obsolete and
            // Python starts the rebuilt one from its first chord -- un-pausing
            // the old take here played it for seconds first.
            const restartPending = !!((parentWin.__backingTransportState || {{}}).restart_on_resume);
            if (!restartPending && typeof parentWin.__kcResumeAudio === 'function') parentWin.__kcResumeAudio();
          }} else {{
            // The key sounding at the press, captured before the audio stops
            // (the card's Pause report carries it to the server).
            try {{
              // Nothing audible (the silent gap between two takes): the key Resume will
              // play. The handoff may already have made the incoming take the active one
              // -- reporting the last audible key then froze the console on Gm while
              // Resume played Cm (browser trace 2026-11-14). A finished active take
              // continues to the next key (see __kcResumeAudio).
              // One authoritative paused position, decided when Pause takes effect:
              // - the active take has not ended: its key (and position) stays;
              // - it has ended: the start of the next key -- unless it was the
              //   final key, which keeps its completed end state (no wrap);
              // - the incoming take already became active in a handoff: that key.
              // Resume plays exactly this (see __kcResumeAudio); the report carries
              // the finished take as ``from`` so the server can verify the step.
              let pauseKey = '';
              let pauseFrom = '';
              try {{
                const actP = (typeof activeAudio === 'function') ? activeAudio() : null;
                const srcP = actP ? String(actP.currentSrc || actP.src || '').trim() : '';
                if (actP && srcP) {{
                  const curP = String(actP.getAttribute('data-kc-sounding') || '');
                  const doneP = actP.ended || (Number(actP.duration || 0) > 0
                    && Number(actP.currentTime || 0) >= Number(actP.duration));
                  if (!doneP) {{
                    pauseKey = curP;
                  }} else {{
                    const seqKnown = Array.isArray(state.sequence) && state.sequence.length > 0;
                    const nextP = seqKnown
                      ? (typeof expectedNextInSequence === 'function' ? expectedNextInSequence(curP) : '')
                      : (state.nextSounding && state.nextSounding !== curP ? String(state.nextSounding) : '');
                    if (nextP) {{
                      pauseKey = nextP;
                      pauseFrom = curP;
                    }} else {{
                      pauseKey = curP;  // the final key, completed
                    }}
                  }}
                }}
              }} catch (eGap) {{ pauseKey = ''; pauseFrom = ''; }}
              // Paused while waiting for the key a Previous / Next moved to: that is the paused
              // position, not the take that was left (still the active element).
              const pendP = kcPendingTake();
              if (pendP) {{ pauseKey = pendP.key; pauseFrom = ''; }}
              parentWin.__kcPauseSounding = {{
                key: pauseKey
                  || (typeof parentWin.__kcLiveKey === 'function' ? String(parentWin.__kcLiveKey() || '') : '')
                  || String((parentWin.__kcLastLive || {{}}).key || ''),
                from: pauseFrom,
                at: Date.now(),
              }};
            }} catch (ePs) {{}}
            if (typeof parentWin.__kcPauseAudio === 'function') parentWin.__kcPauseAudio();
            else if (typeof abortTransportPlayback === 'function') abortTransportPlayback({{ seekZero: false }});
            parentWin.__kcLastPauseMs = kcNow() - parentWin.__kcClickT0;
            const act = (typeof activeAudio === 'function') ? activeAudio() : null;
            parentWin.__kcLastPauseT = act ? Number(act.currentTime || 0) : null;
          }}
          try {{ syncVisibleTransport(); }} catch (eV) {{}}
          // Python learns of it through the card's command channel: a command
          // stays pending until applied, so a run cut off part-way handles it
          // again. The button's own callback could be cut off half-applied
          // (intent written, cycle not resumed) and was never retried.
          parentWin.__kcPauseRoutedAt = 0;
          try {{
            const cw = parentWin.__backingTransportReportWin;
            const live = !!(cw && cw.document && cw.document.defaultView);
            if (live && typeof parentWin.__backingTransportReport === 'function') {{
              parentWin.__backingTransportReport((prog || !running) ? 'resume' : 'pause', {{ handled: true }});
              parentWin.__kcPauseRoutedAt = kcNow();
              // The press itself, so its own late click is kept from the Streamlit button too.
              try {{ parentWin.__kcPauseRoutedGesture = (realP && realP.__kcGestureOf) || null; }} catch (eRg) {{}}
            }}
          }} catch (eRoute) {{ parentWin.__kcPauseRoutedAt = 0; }}
        }} catch (eP) {{
          try {{ parentWin.__kcPauseErr = String((eP && eP.message) || eP); }} catch (eE) {{}}
        }}
      }};
      // The gesture went to the card channel: the Streamlit button must not
      // toggle the cycle a second time.
      parentWin.__kcPauseRouted = function (ev) {{
        // Any event of the routed press (its click may be handled seconds later), else the old window.
        let ofRouted = false;
        try {{
          const realR = (ev && ev.orig) || ev;
          ofRouted = !!(realR && realR.__kcGestureOf && realR.__kcGestureOf === parentWin.__kcPauseRoutedGesture);
        }} catch (eOr) {{}}
        if (!ofRouted && kcNow() - Number(parentWin.__kcPauseRoutedAt || 0) > 1500) return false;
        try {{ ev.preventDefault(); }} catch (eRp) {{}}
        try {{ ev.stopPropagation(); }} catch (eRs) {{}}
        try {{ if (ev.stopImmediatePropagation) ev.stopImmediatePropagation(); }} catch (eRi) {{}}
        return true;
      }};
      parentWin.__kcStopBtnHandler = function () {{
        parentWin.__kcClickT0 = kcNow();
        try {{
          if (typeof parentWin.__kcHardStop === 'function') parentWin.__kcHardStop();
          parentWin.__kcLastStopMs = kcNow() - parentWin.__kcClickT0;
        }} catch (eS) {{}}
      }};
      parentWin.__kcStepBtnHandler = function (ev) {{
        const now = kcNow();
        // One press is one step. A press reaches here as pointerdown, mousedown
        // and click (and through both the button and document hooks); the old
        // 400 ms debounce collapsed those -- and also every distinct press made
        // within 400 ms, so three quick Previous presses moved one key.
        const real = (ev && ev.orig) || ev;
        try {{
          if (real && real.__kcStepSeen) return;
          if (real) real.__kcStepSeen = true;
        }} catch (eSeen) {{}}
        let btn = ev && (ev.currentTarget || ev.target);
        try {{
          if (btn && btn.closest) {{
            btn = btn.closest(
              '[class*="st-key-backing_key_cycle_prev_btn"],'
              + '[class*="st-key-backing_key_cycle_advance_btn"]'
            ) || btn;
            if (btn && btn.tagName !== 'BUTTON') {{
              btn = btn.querySelector('button') || btn;
            }}
          }}
        }} catch (eB) {{}}
        let delta = btn && btn.__kcStepDelta ? Number(btn.__kcStepDelta) : 0;
        // Remount can drop the expando before arm runs — derive from key class.
        if (!delta) {{
          try {{
            const root = (btn && btn.closest)
              ? (btn.closest('[class*="st-key-backing_key_cycle_prev_btn"]')
                || btn.closest('[class*="st-key-backing_key_cycle_advance_btn"]'))
              : null;
            const cls = root ? String(root.className || '') : String((btn && btn.className) || '');
            if (cls.indexOf('backing_key_cycle_prev_btn') >= 0) delta = -1;
            else if (cls.indexOf('backing_key_cycle_advance_btn') >= 0) delta = 1;
          }} catch (eD) {{}}
        }}
        // Label fallback when Streamlit relocates key classes after remount.
        if (!delta && btn && kcOwnsStepButton(btn)) {{
          try {{
            const lab = String((btn.innerText || btn.textContent || ''))
              .replace(/\\s+/g, ' ').trim();
            if (/^([◀⏮]\\s*)?Previous( key)?$/i.test(lab)) delta = -1;
            else if (/^([▶⏭]\\s*)?Next( key)?(\\s*[▶⏭])?$/i.test(lab)) delta = 1;
          }} catch (eLab) {{}}
        }}
        if (!delta) return;
        // One press, one step (kcGesturePress): the mousedown and click of a press its pointerdown
        // already stepped never step again, however late they are handled or however long it is held.
        if (!kcGesturePress(delta > 0 ? 'backing_key_cycle_advance_btn' : 'backing_key_cycle_prev_btn', ev)) return;
        parentWin.__kcStepAt = now;
        parentWin.__kcClickT0 = now;
        try {{ btn.__kcStepDelta = delta; }} catch (eSet) {{}}
        try {{
          if (typeof parentWin.__kcNavStep === 'function') {{
            // First press of a burst: remember the sheet being read, so a
            // burst that ends on the same key (Next, Previous) can put it back.
            try {{
              const pend = typeof parentWin.__kcNavPending === 'function' && parentWin.__kcNavPending();
              if (!pend) {{
                let html = '';
                parentDoc.querySelectorAll('iframe').forEach((frame) => {{
                  try {{
                    const root = frame.contentDocument && frame.contentDocument.getElementById('live-chart-root');
                    const sheet = root && root.querySelector('.backing-chart-sheet, .lead-sheet');
                    if (sheet && !html) html = sheet.outerHTML;
                  }} catch (eF) {{}}
                }});
                const a = (typeof activeAudio === 'function') ? activeAudio() : null;
                const k = String((a && a.getAttribute('data-kc-sounding')) || parentWin.__kcLastSounding || '');
                parentWin.__kcNavOrigin = {{ key: k, html: html }};
              }}
            }} catch (eOrigin) {{}}
            parentWin.__kcNavStep(delta);
          }} else if (typeof parentWin.__kcSwitchPrepared === 'function') {{
            parentWin.__kcSwitchPrepared(delta);
          }}
        }} catch (eStep) {{}}
      }};
      if (!parentWin.__kcStepBtnHandlerStable) {{
        parentWin.__kcStepBtnHandlerStable = function (ev) {{
          try {{
            if (typeof parentWin.__kcStepBtnHandler === 'function') {{
              parentWin.__kcStepBtnHandler(ev);
            }}
          }} catch (eH) {{}}
        }};
      }}
      if (!parentWin.__kcPauseBtnHandlerStable) {{
        parentWin.__kcPauseBtnHandlerStable = function (ev) {{
          try {{
            if (typeof parentWin.__kcPauseBtnHandler === 'function') {{
              parentWin.__kcPauseBtnHandler(ev);
            }}
          }} catch (eH) {{}}
        }};
      }}
      parentWin.__kcArmTransportHooks = function () {{
        try {{
          parentWin.__kcHookTick = Number(parentWin.__kcHookTick || 0) + 1;
          // Install capture in the parent main world. Cross-realm Function
          // listeners saw dispatchEvent but missed trusted Playwright/user mouse
          // clicks; page-main-world listeners see both.
          try {{
            if (!parentWin.__kcCaptureBound) {{
              parentWin.eval(
                'if(!window.__kcCaptureBound){{'
                + 'window.__kcTransportCaptureFn=function(ev){{'
                + 'try{{window.__kcTransportHeard=Number(window.__kcTransportHeard||0)+1;}}catch(eH){{}}'
                + 'try{{if(typeof window.__kcOnTransportClick==="function")'
                + 'window.__kcOnTransportClick(ev);}}catch(eC){{}}'
                + '}};'
                + 'var fn=window.__kcTransportCaptureFn;'
                + 'document.addEventListener("pointerdown",fn,true);'
                + 'document.addEventListener("mousedown",fn,true);'
                + 'document.addEventListener("click",fn,true);'
                + 'window.__kcCaptureBound=true;'
                + 'window.__kcOnTransportPointer=fn;'
                + '}}'
              );
            }}
            parentWin.__kcTransportBindInstalled = true;
            parentWin.__kcTransportBindVer = 11;
            parentWin.__kcTransportRebindTick = Number(parentWin.__kcTransportRebindTick || 0) + 1;
          }} catch (eRebind) {{
            try {{
              // Last resort: parent Function realm (synthetic-only in some Chromium builds).
              const doc = parentWin.document;
              if (!parentWin.__kcTransportCaptureFn) {{
                parentWin.__kcTransportCaptureFn = parentWin.Function(
                  'return function(ev){{'
                  + 'try{{window.__kcTransportHeard=Number(window.__kcTransportHeard||0)+1;}}catch(eH){{}}'
                  + 'try{{if(typeof window.__kcOnTransportClick==="function")'
                  + 'window.__kcOnTransportClick(ev);}}catch(eC){{}}'
                  + '}};'
                )();
              }}
              if (!parentWin.__kcCaptureBound) {{
                const fn = parentWin.__kcTransportCaptureFn;
                doc.addEventListener('pointerdown', fn, true);
                doc.addEventListener('mousedown', fn, true);
                doc.addEventListener('click', fn, true);
                parentWin.__kcCaptureBound = true;
                parentWin.__kcOnTransportPointer = fn;
              }}
            }} catch (eFb) {{}}
          }}
          const pauseBtn = parentDoc.querySelector(
            '[class*="st-key-backing_key_cycle_pause_btn"] button'
          );
          if (pauseBtn) {{
            try {{
              pauseBtn.removeEventListener('click', parentWin.__kcPauseBtnHandlerStable, true);
              pauseBtn.removeEventListener('click', parentWin.__kcPauseBtnHandler, true);
              pauseBtn.removeEventListener('pointerdown', parentWin.__kcPauseBtnHandlerStable, true);
              pauseBtn.removeEventListener('mousedown', parentWin.__kcPauseBtnHandlerStable, true);
              pauseBtn.removeEventListener('keydown', parentWin.__kcPauseKeyHandlerStable, true);
            }} catch (eR) {{}}
            // pointerdown + mousedown + keydown — click alone was ignored while
            // pointerdown was missing under Playwright mouse sequences.
            pauseBtn.addEventListener('pointerdown', parentWin.__kcPauseBtnHandlerStable, true);
            pauseBtn.addEventListener('mousedown', parentWin.__kcPauseBtnHandlerStable, true);
            if (!parentWin.__kcPauseKeyHandlerStable) {{
              parentWin.__kcPauseKeyHandlerStable = function (ev) {{
                const key = String((ev && ev.key) || '');
                if (key !== 'Enter' && key !== ' ') return;
                try {{ ev.preventDefault(); }} catch (eP) {{}}
                try {{
                  if (typeof parentWin.__kcPauseBtnHandler === 'function') {{
                    parentWin.__kcPauseBtnHandler(ev);
                  }}
                }} catch (eH) {{}}
              }};
            }}
            pauseBtn.addEventListener('keydown', parentWin.__kcPauseKeyHandlerStable, true);
            pauseBtn.__kcTransportHooked = true;
          }}
          parentDoc.querySelectorAll('button').forEach(function (btn) {{
            const label = (btn.innerText || btn.textContent || '').replace(/\\s+/g, ' ').trim();
            if (!(label === '■ Stop' || label.indexOf('■ Stop') === 0) && !(btn.closest && btn.closest('[class*="st-key-stop_backing_btn"]'))) return;
            try {{
              btn.removeEventListener('click', parentWin.__kcStopBtnHandler, true);
            }} catch (eR2) {{}}
            btn.addEventListener('click', parentWin.__kcStopBtnHandler, true);
            btn.__kcStopHooked = true;
          }});
          [['backing_key_cycle_advance_btn', 1], ['backing_key_cycle_prev_btn', -1]].forEach(function (pair) {{
            const btn = parentDoc.querySelector('[class*="st-key-' + pair[0] + '"] button');
            if (!btn) return;
            btn.__kcStepDelta = pair[1];
            try {{
              btn.removeEventListener('click', parentWin.__kcStepBtnHandlerStable, true);
              btn.removeEventListener('click', parentWin.__kcStepBtnHandler, true);
              btn.removeEventListener('pointerdown', parentWin.__kcStepBtnHandlerStable, true);
              btn.removeEventListener('mousedown', parentWin.__kcStepBtnHandlerStable, true);
            }} catch (eR3) {{}}
            // pointerdown + mousedown — click alone was missed under remount /
            // Playwright mouse sequences (Next worked via evaluate click; Previous
            // mouse path never armed SwitchPrepared).
            btn.addEventListener('pointerdown', parentWin.__kcStepBtnHandlerStable, true);
            btn.addEventListener('mousedown', parentWin.__kcStepBtnHandlerStable, true);
            btn.addEventListener('click', parentWin.__kcStepBtnHandlerStable, true);
          }});
        }} catch (eHook) {{}}
      }};
      try {{ parentWin.__kcArmTransportHooks(); }} catch (eArm0) {{}}
      // Parent-realm capture is owned by __kcArmTransportHooks / __kcCaptureBound.
      // Do not install a second iframe-realm document listener here — that path
      // missed ordinary Pause clicks even when events reached the document.
      const KC_TRANSPORT_BIND_VER = 11;
      if (Number(parentWin.__kcTransportBindVer || 0) !== KC_TRANSPORT_BIND_VER
          || !parentWin.__kcCaptureBound) {{
        try {{
          const prev = parentWin.__kcOnTransportPointer;
          if (typeof prev === 'function' && prev !== parentWin.__kcTransportCaptureFn) {{
            parentDoc.removeEventListener('pointerdown', prev, true);
            parentDoc.removeEventListener('mousedown', prev, true);
            parentDoc.removeEventListener('click', prev, true);
          }}
        }} catch (eRm) {{}}
        parentWin.__kcTransportBindVer = KC_TRANSPORT_BIND_VER;
        try {{ parentWin.__kcArmTransportHooks(); }} catch (eArm1) {{}}
        try {{
          const oldZ = parentDoc.getElementById('kc-transport-zfix');
          if (oldZ) oldZ.remove();
        }} catch (eZ0) {{}}
      }}
      if (!parentWin.__kcTransportUiBoot) {{
        parentWin.__kcTransportUiBoot = true;
        // Sticky + high z-index keeps Pause hittable while the chart follows.
        try {{
          if (!parentDoc.getElementById('kc-transport-zfix')) {{
            const style = parentDoc.createElement('style');
            style.id = 'kc-transport-zfix';
            style.textContent = [
              '[class*="st-key-backing_key_cycle_pause_btn"],',
              '[class*="st-key-backing_key_cycle_prev_btn"],',
              '[class*="st-key-backing_key_cycle_advance_btn"],',
              '[class*="st-key-backing_key_cycle_stop_btn"]{{',
              'position:sticky!important;top:3.25rem!important;',
              'z-index:1002!important;background:var(--background-color,#0e1117);}}',
              '[class*="st-key-backing_key_cycle_pause_btn"] button,',
              '[class*="st-key-backing_key_cycle_prev_btn"] button,',
              '[class*="st-key-backing_key_cycle_advance_btn"] button,',
              '[class*="st-key-backing_key_cycle_stop_btn"] button{{',
              'position:relative!important;z-index:1003!important;}}',
            ].join('');
            (parentDoc.head || parentDoc.documentElement).appendChild(style);
          }}
        }} catch (eZ) {{}}
        parentWin.setInterval(function () {{
          try {{
            if (typeof parentWin.__kcArmTransportHooks === 'function') {{
              parentWin.__kcArmTransportHooks();
            }}
            if (typeof parentWin.__kcPinTransportRow === 'function') {{
              parentWin.__kcPinTransportRow();
            }}
            enforceAudibleSurfaces();
            kcPaintPreparing();
            // Key Cycling Stop retry (see __kcOnTransportClick).
            if (parentWin.__kcStopWanted) {{
              const consoleUp = !!parentDoc.querySelector('.ui-key-cycle-playbar.kc-console');
              // Re-press only a press the server never received: while a script run is in
              // progress (or one is requested), the Stop is being handled -- a run takes
              // 2-5 s on a busy page, and re-pressing then queued 1-2 more full Stop runs
              // (~4 MB each) behind it. The page must also have been idle for 1 s, so the
              // finished run's console removal had time to render.
              let runBusy = false;
              try {{
                const appEl = parentDoc.querySelector('[data-testid="stApp"]');
                const rs = String((appEl && appEl.getAttribute('data-test-script-state')) || '');
                runBusy = rs === 'running' || rs === 'rerunRequested';
              }} catch (eRs) {{ runBusy = false; }}
              if (runBusy) parentWin.__kcStopIdleSince = 0;
              else if (!parentWin.__kcStopIdleSince) parentWin.__kcStopIdleSince = Date.now();
              const idleMs = parentWin.__kcStopIdleSince ? Date.now() - Number(parentWin.__kcStopIdleSince) : 0;
              if (!consoleUp) {{
                parentWin.__kcStopWanted = 0;
                parentWin.__kcStopTries = 0;
                parentWin.__kcStopIdleSince = 0;
              }} else if (Date.now() - Number(parentWin.__kcStopWanted) > 2500 && idleMs >= 1000) {{
                parentWin.__kcStopIdleSince = 0;
                const tries = Number(parentWin.__kcStopTries || 0);
                if (tries >= 5) {{
                  parentWin.__kcStopWanted = 0;
                }} else {{
                  parentWin.__kcStopTries = tries + 1;
                  parentWin.__kcStopWanted = Date.now();
                  const sb = parentDoc.querySelector('[class*="st-key-backing_key_cycle_stop_btn"] button');
                  if (sb && !sb.disabled) {{
                    try {{ (parentWin.__kcStopRetryLog = parentWin.__kcStopRetryLog || []).push(Date.now()); }} catch (eRl) {{}}
                    sb.click();
                  }}
                }}
              }}
            }}
          }} catch (eArm) {{}}
        }}, 200);
      }}
    }} catch (eBind) {{}}

    // Keep chord follow ticking from the dual-buffer clock. The visible sheet
    // lives in the live-follow iframe (parent host is torn down) — always
    // drive iframe highlight, not only when #kc-lead-sheet-host exists.
    try {{
      // Version bump so a prior bridge install cannot leave a dead watch that
      // returned early when the parent host was torn down.
      if (parentWin.__kcFollowWatchInstalled !== 3) {{
        parentWin.__kcFollowWatchInstalled = 3;
        if (parentWin.__kcFollowWatchTimer) {{
          try {{ parentWin.clearInterval(parentWin.__kcFollowWatchTimer); }} catch (eClr) {{}}
        }}
        parentWin.__kcFollowWatchTimer = parentWin.setInterval(() => {{
          try {{
            if (!state.enabled) return;
            const act = activeAudio();
            let audible = false;
            try {{ audible = anyAudibleBuffer() || anyBufferRunning(); }} catch (eA) {{
              audible = !!(act && !act.paused && !act.ended && !act.muted);
            }}
            if (!audible && !(act && !act.paused && !act.ended)) {{
              // Still refresh once while held so Pause leaves a visible cell.
              if (act && Number(act.currentTime || 0) > 0) {{
                kcUpdateChordHighlight(false);
              }}
              return;
            }}
            kcUpdateChordHighlight(false);
            try {{
              parentDoc.querySelectorAll('iframe').forEach((frame) => {{
                try {{
                  const win = frame.contentWindow;
                  if (!win || !win.document || !win.document.getElementById('live-chord'))
                    return;
                  if (typeof win.__kcTickHighlight === 'function') win.__kcTickHighlight();
                  else if (typeof win.__kcSyncLeadSheetTransport === 'function') {{
                    win.__kcSyncLeadSheetTransport();
                  }}
                }} catch (eI) {{}}
              }});
            }} catch (eAll) {{}}
          }} catch (eW) {{}}
        }}, 100);
      }}
    }} catch (eInst) {{}}
    // Dual-buffer play/seek must restart follow — iframe <audio> events never fire.
    try {{
      if (parentWin.__kcBufFollowHooks !== 2) {{
        parentWin.__kcBufFollowHooks = 2;
        const hookBuf = (a) => {{
          if (!a || a.__kcFollowHooked === 2) return;
          a.__kcFollowHooked = 2;
          const kick = (forceT) => {{
            try {{
              if (!state.enabled) return;
              const t = (forceT != null && isFinite(Number(forceT)))
                ? Number(forceT)
                : Number(a.currentTime || 0);
              restartChordFollow(t);
              parentDoc.querySelectorAll('iframe').forEach((frame) => {{
                try {{
                  const win = frame.contentWindow;
                  if (win && typeof win.__kcRestartChordFollow === 'function') {{
                    win.__kcRestartChordFollow(t);
                  }}
                }} catch (eI) {{}}
              }});
            }} catch (eK) {{}}
          }};
          a.addEventListener('play', () => kick(Number(a.currentTime || 0)));
          a.addEventListener('playing', () => kick(Number(a.currentTime || 0)));
          a.addEventListener('seeked', () => kick(Number(a.currentTime || 0)));
        }};
        hookBuf(parentDoc.getElementById('kc-buf-0'));
        hookBuf(parentDoc.getElementById('kc-buf-1'));
        parentWin.setInterval(() => {{
          try {{
            hookBuf(parentDoc.getElementById('kc-buf-0'));
            hookBuf(parentDoc.getElementById('kc-buf-1'));
          }} catch (eH) {{}}
        }}, 1000);
      }}
    }} catch (eHook) {{}}
    function doSeamlessSwap(idle, nextUrl) {{
      // Arrangement Play replace owns the active buffer until a real pass ends.
      try {{
        const guardUntil = Number(state.arrangementGuardUntil || 0);
        if (guardUntil > kcNow()) {{
          const actG = activeAudio();
          const playedG = actG ? Number(actG.currentTime || 0) : 0;
          const durG = actG ? Number(actG.duration || 0) : 0;
          const realPass = durG > 2 && playedG > 5 && playedG >= durG - 0.15;
          if (!realPass) {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{
                t: kcNow(),
                ev: 'swap_blocked_arrangement_guard',
                until: guardUntil,
                played: playedG,
              }});
            }} catch (eSGB) {{}}
            return;
          }}
          state.arrangementGuardUntil = 0;
        }}
      }} catch (eSG) {{}}
      state.swapping = true;
      state.swapStartedAt = kcNow();
      // Keep _kcNearEndFired set until the new buffer is clearly past the
      // tail region — otherwise the watch re-fires and skips keys.
      // Do not pause the ended buffer — pause() can disrupt subsequent autoplay.
      const fromKey = String(parentWin.__kcLastSounding || '');
      let sounding = String(state.nextSounding || '');
      let chartHtml = String(state.nextChartHtml || '');
      // The prepared chord timeline is used only for the key it was made for (checked below, once the incoming
      // key is known). The next key is re-pointed in many places and its timeline in a few: after a Pause /
      // Resume or rapid presses the two parted, and the swap stored one key's chords under another (cloud
      // 2026-12-10: F#m chords on the Lead Sheet while Fm played; Bbm / C#m chords under Ebm, a whole pass).
      let nextTl = [];
      try {{
        const idleEl = idle || idleAudio();
        if (!sounding && idleEl) {{
          sounding = String(idleEl.getAttribute('data-kc-sounding') || '').trim();
        }}
        if (!sounding && nextUrl && parentWin.__kcUrlToKey) {{
          sounding = String(parentWin.__kcUrlToKey[nextUrl] || '').trim();
        }}
        if (!sounding && nextUrl && parentWin.__kcUrlToKey) {{
          // Absolute vs path mismatch
          for (const [u, k] of Object.entries(parentWin.__kcUrlToKey)) {{
            if (nextUrl.indexOf(u) !== -1 || String(u).indexOf(nextUrl) !== -1) {{
              sounding = String(k || '').trim();
              if (sounding) break;
            }}
          }}
        }}
        if (!chartHtml && sounding) {{
          // Only the chart prepared for THIS sounding key — never the prior
          // key's currentChartHtml (that left Em-written C#m under Gm→Em).
          try {{
            const mapped = parentWin.__kcChartByKey
              && parentWin.__kcChartByKey[String(sounding)];
            if (mapped && String(mapped).trim()) chartHtml = String(mapped).trim();
          }} catch (eCh) {{ chartHtml = ''; }}
        }}
        const tlKey = String(state.nextFollowTimelineKey || '').trim();
        if (sounding && Array.isArray(state.nextFollowTimeline) && state.nextFollowTimeline.length) {{
          if (tlKey === String(sounding).trim()) nextTl = state.nextFollowTimeline;
          else {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'next_timeline_refused', sounding: String(sounding), timelineKey: tlKey }});
            }} catch (eTd) {{}}
          }}
        }}
        if ((!nextTl || !nextTl.length) && sounding && parentWin.__kcTimelineByKey) {{
          const cached = parentWin.__kcTimelineByKey[String(sounding)];
          if (Array.isArray(cached) && cached.length) nextTl = cached;
        }}
      }} catch (e) {{}}
      if (!sounding && chartHtml) {{
        try {{
          const m = chartHtml.match(/data-kc-playing-key=\"([^\"]+)\"/);
          if (m) sounding = m[1];
        }} catch (e) {{}}
      }}
      if (!sounding) {{
        // Audio can still start; resolve key from URL map shortly if Python is late.
        try {{
          parentWin.__kcHandoffErrors = parentWin.__kcHandoffErrors || [];
          parentWin.__kcHandoffErrors.push({{ t: kcNow(), err: 'missing_next_sounding_at_swap', nextUrl: nextUrl }});
        }} catch (e) {{}}
      }}
      const timing = {{
        endedAt: (state.endedAt != null ? state.endedAt : kcNow()),
        nextReadyAt: null,
        bufferReadyAt: null,
        bufferReadyStateAtEnded: null,
        nextWasReadyBeforeEnd: false,
        playRequestedAt: null,
        playingAt: null,
        chartAt: null,
        ackSentAt: null,
      }};
      try {{
        const idleEl = idle || idleAudio();
        const rs = idleEl ? Number(idleEl.readyState || 0) : -1;
        timing.bufferReadyStateAtEnded = rs;
        timing.bufferReadyAt = state.nextBufferReadyAt || null;
        // readyState >= 3 (HAVE_FUTURE_DATA) means decode/readiness is genuine.
        timing.nextWasReadyBeforeEnd = rs >= 3;
        if (rs >= 2 || rs >= 1) {{
          timing.nextReadyAt = state.nextBufferReadyAt || kcNow();
        }}
      }} catch (e) {{}}
      // Capture the key we are swapping TO before any promote mutates nextSounding.
      const playingKeyAtFlip = sounding
        || String(state.nextSounding || '')
        || (idle ? String(idle.getAttribute('data-kc-sounding') || '') : '')
        || '';
      // Build the full next chart off-screen BEFORE buffer flip / play so the
      // audible-start commit is a promote, not a cold innerHTML parse.
      try {{
        stageNextChart(chartHtml, playingKeyAtFlip || sounding || '');
      }} catch (eSt) {{}}
      state.active = state.active === 0 ? 1 : 0;
      const now = activeAudio();
      const other = idleAudio();
      now.style.display = 'block';
      if (other) other.style.display = 'none';
      // Silence the outgoing buffer BEFORE unmuting the incoming one — otherwise
      // both kc-buf elements are unmuted+playing for a detectable window.
      try {{
        if (other) {{
          try {{ other.pause(); }} catch (eOP) {{}}
          other.muted = true;
          try {{ other.volume = 0; }} catch (eOV) {{}}
        }}
      }} catch (eSil) {{}}
      // If parent warm-started this buffer muted, reset to 0 then unmute so
      // opening notes / count-in are never skipped by muted pre-roll.
      let warmLive = false;
      try {{
        // A warm start is promoted only when the slot holds the take being switched to. Warm
        // with another take (a key the cycle refused), promoting it played that take, and the
        // load of the verified take below then interrupted its play() for good -- nothing
        // sounded (2026-11-15: idle slot warm with the finished Gm, the switch to Cm stalled).
        if (now && state._kcWarmStarted && nextUrl && !urlsMatch(now, nextUrl)) {{
          try {{ now.pause(); }} catch (eWx) {{}}
          state._kcWarmStarted = false;
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'warm_promote_other_take_refused', id: now.id,
              held: String(now.getAttribute('data-kc-url') || '').slice(-40), want: String(nextUrl).slice(-40) }});
          }} catch (eWd) {{}}
        }}
        if (now && state._kcWarmStarted) {{
          const ctBefore = Number(now.currentTime || 0);
          try {{ now.pause(); }} catch (ePs) {{}}
          try {{ now.currentTime = 0; }} catch (eZ) {{}}
          now.muted = false;
          now.volume = 1;
          now.loop = false;
          try {{ now.play(); }} catch (eWp) {{}}
          warmLive = true;
          state._kcWarmStarted = false;
          const unmuteAt = kcNow();
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{
              t: unmuteAt,
              ev: 'warm_promote_unmute',
              id: now.id,
              ctBefore: ctBefore,
              ct: Number(now.currentTime || 0),
              paused: !!now.paused,
              muted: !!now.muted,
            }});
            parentWin.__kcLastWarmUnmute = {{
              t: unmuteAt,
              ct: Number(now.currentTime || 0),
              ctBefore: ctBefore,
              id: now.id,
            }};
          }} catch (eWm) {{}}
        }} else {{
          state._kcWarmStarted = false;
        }}
      }} catch (eW2) {{ warmLive = false; state._kcWarmStarted = false; }}
      // Seek-to-zero BEFORE play, and wait for seeked — playing while a seek is
      // outstanding is the main cause of ~1.5–3s play() stalls on recycled buffers.
      let seekPending = false;
      try {{
        if (!warmLive && now && Number(now.currentTime || 0) > 0.05) {{
          seekPending = true;
          now.currentTime = 0;
        }}
      }} catch (e) {{ seekPending = false; }}
      // Promote +2/+3 identity immediately at flip so a late/aborted ack cannot
      // leave nextUrl stuck on the key we just started playing. Defer idle.load()
      // until after play succeeds — competing decode stalls the handoff (~3s+).
      const followUrl = String(state.followingUrl || '');
      const followKey = String(state.followingSounding || '');
      const followChart = String(state.followingChartHtml || '');
      const aheadUrl = String(state.aheadUrl || '');
      const aheadKey = String(state.aheadSounding || '');
      const aheadChart = String(state.aheadChartHtml || '');
      try {{
        state.nextUrl = followUrl;
        state.nextSounding = followKey;
        state.nextChartHtml = followChart;
        state.followingUrl = aheadUrl;
        state.followingSounding = aheadKey;
        state.followingChartHtml = aheadChart;
        state.aheadUrl = '';
        state.aheadSounding = '';
        state.aheadChartHtml = '';
        // Clear readiness until deferred arm completes (do not load yet).
        state.nextBufferReadyAt = null;
        state.nextBufferReadyState = 0;
        state.nextBufferReadyUrl = '';
        try {{
          parentWin.__kcUrlToKey = parentWin.__kcUrlToKey || {{}};
          if (followUrl && followKey) parentWin.__kcUrlToKey[followUrl] = followKey;
          if (aheadUrl && aheadKey) parentWin.__kcUrlToKey[aheadUrl] = aheadKey;
        }} catch (e2) {{}}
      }} catch (e) {{}}
      const armFollowingAfterPlay = () => {{
        try {{
          if (followUrl && other) {{
            armIdleFromUrl(other, followUrl, followKey, 'next');
          }} else if (other) {{
            // Keep the idle element intact when +2 is not ready yet — late prep
            // / fragment push will arm it. Clearing src here left nextReady=0
            // and blocked the next natural advance after loops>1 passes.
            try {{
              other.pause();
              other.removeAttribute('data-kc-sounding');
            }} catch (e2) {{}}
            state.nextBufferReadyAt = null;
            state.nextBufferReadyState = 0;
            state.nextBufferReadyUrl = '';
          }}
        }} catch (e) {{}}
      }};
      // Own the live URL immediately so stale Python cmds cannot clobber sounding.
      if (nextUrl) state.playingUrl = nextUrl;
      try {{
        if (now && nextUrl) {{
          // Ask BEFORE stamping the URL: urlsMatch trusts data-kc-url, so asked afterwards it
          // was always true and this load never ran. A switch into an emptied slot then
          // started nothing, and into a stale one played that take under the new key's label
          // (browser trace 2026-11-15: Fm only loaded when a remounted bridge reloaded it,
          // interrupting its muted start -- the silent-Fm chain).
          const holdsNext = urlsMatch(now, nextUrl);
          now.setAttribute('data-kc-url', nextUrl);
          if (playingKeyAtFlip) now.setAttribute('data-kc-sounding', playingKeyAtFlip);
          // Cold swap: idle may never have been armed (nextReady stayed 0). Load now.
          if (!holdsNext) {{
            now.preload = 'auto';
            now.src = nextUrl;
            try {{ now.load(); }} catch (eLdN) {{}}
          }}
        }}
      }} catch (e) {{}}
      // Publish flip identity only — chart+highlight commit with audible start
      // (commitVisualSync) so a late play() cannot leave ~800ms of new audio
      // under the previous key's chart.
      if (playingKeyAtFlip) {{
        try {{
          parentWin.__kcWriteTrace = parentWin.__kcWriteTrace || [];
          parentWin.__kcWriteTrace.push({{
            t: kcNow(),
            trigger: 'doSeamlessSwap_flip',
            old: fromKey,
            new: playingKeyAtFlip,
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            audioId: now ? now.id : '',
            nextUrl: String(nextUrl || '').slice(-40),
          }});
        }} catch (e) {{}}
      }}
      // Suppress stale ended echoes on the buffer we just left (not the new active).
      // Also abort the outgoing buffer's decoder — Chromium stalls the new play()
      // for ~1.5–3s when the just-ended element still holds a decoded WAV.
      // Never strip src from a buffer that still holds the live playingUrl
      // (arrangement replace can leave the new WAV on the outgoing slot if
      // active/idle flipped under a stale handoff).
      try {{
        if (other) {{
          other.__kcIgnoreEndedUntil = kcNow() + 4000;
          try {{ other.pause(); }} catch (eP) {{}}
          const otherUrl = String(other.getAttribute('data-kc-url') || other.src || '');
          const protectPlaying = !!(
            state.playingUrl
            && otherUrl
            && (otherUrl === state.playingUrl || urlsMatch(other, state.playingUrl))
          );
          if (!protectPlaying) {{
            try {{
              other.removeAttribute('src');
              other.removeAttribute('data-kc-url');
              other.load();
            }} catch (eL) {{}}
          }}
        }}
      }} catch (eIgn2) {{}}
      // Keep previous chart/highlight until audio is actually playing.
      // Do NOT bump playGen here — a concurrent applyCmd cancel would drop the ack.
      const handoffToken = String(Date.now()) + '_' + Math.random().toString(36).slice(2, 7);
      state.handoffToken = handoffToken;
      // Register pending handoff ASAP so parent watch can finish if iframe dies.
      state.pendingHandoff = {{
        token: handoffToken,
        fromKey: fromKey,
        playingKey: playingKeyAtFlip || sounding,
        chartHtml: chartHtml,
        nextUrl: nextUrl,
        endedAt: timing.endedAt,
        timing: timing,
        followUrl: followUrl,
        followKey: followKey,
        followChart: followChart,
      }};
      let settled = false;
      let soundingWait = 0;
      let visualsCommitted = false;
      const resolveSounding = () => {{
        let s = playingKeyAtFlip || sounding;
        if (s) return s;
        try {{
          if (now) s = String(now.getAttribute('data-kc-sounding') || '').trim();
          if (!s && nextUrl && parentWin.__kcUrlToKey) {{
            s = String(parentWin.__kcUrlToKey[nextUrl] || '').trim();
            if (!s) {{
              for (const [u, k] of Object.entries(parentWin.__kcUrlToKey)) {{
                if (nextUrl.indexOf(u) !== -1 || String(u).indexOf(nextUrl) !== -1) {{
                  s = String(k || '').trim();
                  if (s) break;
                }}
              }}
            }}
          }}
        }} catch (e) {{}}
        return s;
      }};
      // Apply prepared next chart + highlight at the same clock tick as audible
      // start — never leave new audio under the previous key's chart.
      const commitVisualSync = (playingKey) => {{
        if (visualsCommitted) return;
        const key = String(playingKey || resolveSounding() || '');
        if (!key) return;
        let html = String(chartHtml || '').trim();
        try {{
          const mapped = parentWin.__kcChartByKey && parentWin.__kcChartByKey[key];
          if (mapped && String(mapped).trim()) html = String(mapped).trim();
        }} catch (eMap2) {{}}
        // Swap Current/Next Chord to the new key's transposed timeline now —
        // not on a later Python remount (that left Bm chords under Cm audio).
        try {{
          const prevSounding = String(
            parentWin.__kcLastSounding
            || (parentWin.__kcLastCmd && parentWin.__kcLastCmd.sounding)
            || ''
          ).trim();
          let tl = nextTl;
          if ((!tl || !tl.length) && parentWin.__kcTimelineByKey) {{
            const cached = parentWin.__kcTimelineByKey[key];
            if (Array.isArray(cached) && cached.length) tl = cached;
          }}
          // Cache miss for the new sounding: derive from the prior audible
          // timeline by tonic distance ONLY when BPM/feel/meter/scope/loops
          // match (same arrange fingerprint). Never place a stale arrangement
          // clock under a new chart after settings Play.
          if ((!tl || !tl.length) && prevSounding && prevSounding !== key) {{
            try {{
              // Only the timeline stored under the previous key itself. The page's current follow timeline is not
              // known to be that key's: after a Next whose key had no timeline yet it still held the key before,
              // and transposing it by the previous key's distance stored Dm's chords as Gm's (page test, 2026-12-11).
              // With nothing for the previous key the new key waits for its own timeline (no chords, never wrong ones).
              const prevTl = (parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[prevSounding]) || [];
              const fpMap = parentWin.__kcArrangeFpByKey || {{}};
              const prevCmd = parentWin.__kcLastCmd || {{}};
              const prevFp = fpMap[prevSounding]
                || (Array.isArray(prevCmd.arrangeFingerprint) ? prevCmd.arrangeFingerprint : null);
              const nextFp = fpMap[key]
                || (Array.isArray(prevCmd.nextArrangeFingerprint)
                  && String(prevCmd.nextSounding || '') === key
                  ? prevCmd.nextArrangeFingerprint
                  : null);
              const fpOk = !!(
                Array.isArray(prevFp) && prevFp.length
                && Array.isArray(nextFp) && nextFp.length
                && prevFp.length === nextFp.length
                && prevFp.every((v, i) => String(v) === String(nextFp[i]))
              );
              // Natural handoff within the same cycle sequence shares arrangement
              // timing even when nextFp was not pre-cached (Fm under Gm clock).
              let sameCycle = false;
              try {{
                const seq = Array.isArray(prevCmd.sequence) ? prevCmd.sequence : [];
                sameCycle = !!(
                  seq.length
                  && seq.some((k) => String(k) === prevSounding)
                  && seq.some((k) => String(k) === key)
                );
              }} catch (eSc) {{ sameCycle = false; }}
              const semis = (typeof parentWin.__kcSemisBetweenKeys === 'function')
                ? parentWin.__kcSemisBetweenKeys(prevSounding, key)
                : null;
              if (
                (fpOk || sameCycle)
                && Array.isArray(prevTl) && prevTl.length
                && semis != null && semis !== 0
                && typeof parentWin.__kcTransposeTimeline === 'function'
              ) {{
                tl = parentWin.__kcTransposeTimeline(prevTl, semis, key);
                try {{
                  parentWin.__kcArrangeFpByKey = parentWin.__kcArrangeFpByKey || {{}};
                  const fpKeep = (nextFp && nextFp.length)
                    ? nextFp
                    : (prevFp && prevFp.length ? prevFp : null);
                  if (fpKeep) parentWin.__kcArrangeFpByKey[key] = fpKeep.slice();
                }} catch (eFp) {{}}
              }} else if (!fpOk && !sameCycle && Array.isArray(prevTl) && prevTl.length) {{
                // Refuse stale timing — mark awaiting so activeTimeline does not
                // fall back to the prior key's followTimeline under the new chart.
                try {{ parentWin.__kcFollowAwaitingKey = key; }} catch (eAwait) {{}}
              }}
            }} catch (eTx) {{}}
          }}
          if (Array.isArray(tl) && tl.length) {{
            try {{ parentWin.__kcFollowAwaitingKey = ''; }} catch (eClrA) {{}}
            setFollowTimeline(tl);
            state.currentFollowTimeline = tl;
            try {{
              parentWin.__kcTimelineByKey = parentWin.__kcTimelineByKey || {{}};
              parentWin.__kcTimelineByKey[key] = tl;
            }} catch (eTk) {{}}
          }} else {{
            // Prefer any cached timeline for this key; never leave a prior key's
            // Current/Next running under the new chart when we cannot derive one.
            try {{
              const cached = parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[key];
              if (Array.isArray(cached) && cached.length) {{
                try {{ parentWin.__kcFollowAwaitingKey = ''; }} catch (eClrB) {{}}
                tl = cached;
                setFollowTimeline(tl);
                state.currentFollowTimeline = tl;
              }} else {{
                try {{ parentWin.__kcFollowAwaitingKey = key; }} catch (eAwait2) {{}}
              }}
            }} catch (eKeep) {{}}
          }}
          // Adopt the armed next-key display projection at the same tick as
          // the audible swap so Current/Next/chart do not keep the prior
          // sounding→reading identity until Python remounts.
          try {{
            const prevCmd = parentWin.__kcLastCmd || {{}};
            let proj = null;
            if (
              prevCmd.nextDisplayProjection
              && typeof prevCmd.nextDisplayProjection === 'object'
              && String(prevCmd.nextDisplayProjection.sounding || '') === key
            ) {{
              proj = prevCmd.nextDisplayProjection;
            }} else if (
              parentWin.__kcDisplayProjByKey
              && parentWin.__kcDisplayProjByKey[key]
            ) {{
              proj = parentWin.__kcDisplayProjByKey[key];
            }}
            if (proj && typeof proj === 'object') {{
              // Never fall back to the prior sounding's followTimeline under the
              // new key (Fm audio + Am concert events / readingKey Gm).
              const adoptedTl = (Array.isArray(tl) && tl.length) ? tl : [];
              const prevSoundingCmd = String(prevCmd.sounding || '').trim();
              const merged = Object.assign({{}}, prevCmd, {{
                sounding: key,
                readingKey: proj.readingKey || key,
                displaySemitones: Number(proj.displaySemitones || 0),
                displaySequence: Array.isArray(proj.displaySequence)
                  ? proj.displaySequence
                  : (prevSoundingCmd === key ? (prevCmd.displaySequence || []) : []),
                displayProjectionId: proj.displayProjectionId
                  || prevCmd.displayProjectionId
                  || '',
                followTimelineSpace: proj.followTimelineSpace || 'concert',
                followTimeline: adoptedTl,
                // Identity-only nextDisplayProjection has no display timeline —
                // clear stale prior-key displayFollowTimeline so surfaces
                // project from concert + new semis.
                displayFollowTimeline: [],
                // Never keep the prior sounding's chart HTML under the new key.
                currentChartHtml: chartHtml || '',
              }});
              parentWin.__kcLastCmd = merged;
              parentWin.__kcLastCmdCommitted = merged;
              try {{
                parentWin.__kcDisplayProjByKey = parentWin.__kcDisplayProjByKey || {{}};
                parentWin.__kcDisplayProjByKey[key] = proj;
              }} catch (ePk) {{}}
              if (!adoptedTl.length) {{
                try {{ parentWin.__kcFollowAwaitingKey = key; }} catch (eAwait3) {{}}
              }}
              try {{
                syncPlaybarSequence(
                  Array.isArray(merged.sequence) ? merged.sequence : (state.sequence || []),
                  key,
                  Array.isArray(merged.displaySequence) ? merged.displaySequence : null
                );
              }} catch (eSeq) {{}}
            }} else {{
              // At minimum advance sounding so projectChordLabel cannot keep
              // spelling the prior key while the timeline already flipped.
              // Never keep the prior followTimeline when the sounding changed.
              const keepTl = (Array.isArray(tl) && tl.length) ? tl : [];
              parentWin.__kcLastCmd = Object.assign({{}}, prevCmd, {{
                sounding: key,
                readingKey: key,
                followTimeline: keepTl,
                displayFollowTimeline: [],
                currentChartHtml: chartHtml || '',
              }});
              if (!keepTl.length) {{
                try {{ parentWin.__kcFollowAwaitingKey = key; }} catch (eAwait4) {{}}
              }}
            }}
          }} catch (eProjAdopt) {{}}
          // +1 buffer's timeline must track the following key, not the one we
          // just adopted (reusing nextTl left Am labels under the Gm pass).
          try {{
            state.nextFollowTimeline = [];
            state.nextFollowTimelineKey = '';
            const fk = String(followKey || state.nextSounding || '').trim();
            if (fk && parentWin.__kcTimelineByKey) {{
              const ftl = parentWin.__kcTimelineByKey[fk];
              if (Array.isArray(ftl) && ftl.length) {{ state.nextFollowTimeline = ftl; state.nextFollowTimelineKey = fk; }}
            }}
          }} catch (eNxt) {{}}
        }} catch (eTl) {{}}
        applyChartHtml(html, key);
        // If we have no chart body for this sounding, refuse to leave the
        // prior key's sheet painted under the new audio (Written C#m under Gm).
        try {{
          if (!String(html || '').trim()) {{
            parentWin.__kcFollowAwaitingKey = key;
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const doc = frame.contentDocument;
                const root = doc && doc.getElementById('live-chart-root');
                if (!root) return;
                const sheet = root.querySelector('.backing-chart-sheet, .lead-sheet');
                if (!sheet) return;
                const stamped = String(sheet.getAttribute('data-kc-playing-key') || '').trim();
                if (stamped && stamped !== key) {{
                  sheet.setAttribute('data-kc-playing-key', key);
                  sheet.setAttribute('data-kc-chart-pending', '1');
                  const banner = sheet.querySelector('.now-playing');
                  if (banner) {{
                    banner.textContent = 'Preparing chart for ' + key + '…';
                  }}
                  // Hide prior-key chord text so Written C#m cannot linger under Gm.
                  try {{
                    sheet.querySelectorAll('.chord-symbol').forEach((el) => {{
                      el.textContent = '…';
                    }});
                    // Chord Tone Hints belong to the prior key too (space kept: no reflow).
                    sheet.querySelectorAll('.chord-tone-hints').forEach((el) => {{
                      el.style.visibility = 'hidden';
                    }});
                    sheet.querySelectorAll('.live-chart-cell, .chord-cell').forEach((el) => {{
                      el.classList.remove('current-chord');
                      try {{ el.setAttribute('data-chord', ''); }} catch (eD) {{}}
                    }});
                  }} catch (eHide) {{}}
                }}
              }} catch (ePend) {{}}
            }});
          }}
        }} catch (eNoHtml) {{}}
        syncHighlight(key);
        try {{
          // New key audible now: restart highlighter at audio head (count-in aware).
          const act = activeAudio();
          const t0 = act ? Number(act.currentTime || 0) : 0;
          restartChordFollow(t0);
          parentDoc.querySelectorAll('iframe').forEach((frame) => {{
            try {{
              const win = frame.contentWindow;
              if (win && typeof win.__kcRestartChordFollow === 'function') {{
                win.__kcRestartChordFollow(t0);
              }}
            }} catch (eIR) {{}}
          }});
        }} catch (eRF) {{}}
        timing.chartAt = kcNow();
        state.chartMs = Math.max(0, timing.chartAt - (timing.playingAt || timing.endedAt));
        parentWin.__kcLastChartMs = state.chartMs;
        if (html) {{
          chartHtml = html;
          state.currentChartHtml = html;
        }}
        visualsCommitted = true;
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{
            t: timing.chartAt,
            ev: 'visual_sync',
            key: key,
            playingAt: timing.playingAt,
            endedAt: timing.endedAt,
            leadSheet: !!parentDoc.querySelector('.backing-chart-sheet, .lead-sheet'),
            hasRawGrid: !!parentDoc.querySelector('.kc-chart-full, #kc-full-chart-host, #kc-chart-live'),
          }});
        }} catch (eV) {{}}
      }};
      const publishAck = (gapMs) => {{
        if (settled) return;
        if (!state.enabled) return;
        if (state.handoffToken !== handoffToken) return;
        if (state.handoffSettledToken === handoffToken) return;
        const playingKey = resolveSounding();
        if (!playingKey) {{
          soundingWait += 1;
          if (soundingWait < 60) {{
            kcSched(() => {{
              if (!settled && state.handoffToken === handoffToken) publishAck(gapMs);
            }}, 80);
            return;
          }}
          state.swapping = false;
          state.pendingHandoff = null;
          return;
        }}
        if (timing.playingAt == null) timing.playingAt = kcNow();
        commitVisualSync(playingKey);
        settled = true;
        state.handoffSettledToken = handoffToken;
        state.pendingHandoff = null;
        state._kcPlayInFlight = false;
        // Do NOT clear _onEndedGate here — a queued second ended callback would
        // immediately advance again. Gate is released on a timer after swap.
        sounding = playingKey;
        parentWin.__kcLastGapMs = gapMs;
        state.playingUrl = nextUrl;
        // next/following already promoted at buffer flip; arm idle decode now.
        armFollowingAfterPlay();
        state.swapping = false;
        state.passId = Number(state.passId || 0) + 1;
        if (timing.chartAt == null) timing.chartAt = kcNow();
        state.chartMs = Math.max(0, timing.chartAt - (timing.playingAt || timing.endedAt));
        parentWin.__kcLastChartMs = state.chartMs;
        const ackId = 'ack_' + Date.now().toString(36) + '_' + Math.random().toString(36).slice(2, 8);
        timing.ackSentAt = kcNow();
        const ack = {{
          kind: 'playing',
          ackId: ackId,
          cycleId: String(state.cycleId || ''),
          passId: Number(state.passId || 0),
          playingKey: playingKey,
          fromKey: fromKey,
          gapMs: Math.round(gapMs),
          chartMs: Math.round(Number(state.chartMs) || 0),
          epoch: Number(state.epoch || 0),
          natural: true,
          timing: {{
            endedToReadyMs: timing.nextReadyAt != null ? Math.round(timing.nextReadyAt - timing.endedAt) : null,
            endedToPlayRequestMs: timing.playRequestedAt != null ? Math.round(timing.playRequestedAt - timing.endedAt) : null,
            endedToPlayingMs: timing.playingAt != null ? Math.round(timing.playingAt - timing.endedAt) : Math.round(gapMs),
            playingToChartMs: timing.chartAt != null && timing.playingAt != null ? Math.round(timing.chartAt - timing.playingAt) : null,
            endedToAckMs: Math.round(timing.ackSentAt - timing.endedAt),
            bufferReadyAt: timing.bufferReadyAt,
            bufferReadyStateAtEnded: timing.bufferReadyStateAtEnded,
            nextWasReadyBeforeEnd: !!timing.nextWasReadyBeforeEnd,
            readyToEndedMs: timing.bufferReadyAt != null ? Math.round(timing.endedAt - timing.bufferReadyAt) : null,
            nextReadyAt: timing.nextReadyAt,
            playRequestedAt: timing.playRequestedAt,
            playingAt: timing.playingAt,
            chartAt: timing.chartAt,
            ackSentAt: timing.ackSentAt,
            endedAt: timing.endedAt,
            warmUnmute: parentWin.__kcLastWarmUnmute || null,
          }},
        }};
        try {{
          parentWin.__kcPendingPlayingAck = ack;
          parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
          parentWin.__kcPendingPlayingAckQueue.push(ack);
          if (parentWin.__kcPendingPlayingAckQueue.length > 12) {{
            parentWin.__kcPendingPlayingAckQueue.shift();
          }}
          parentWin.__kcLastHandoffAck = ack;
          // A natural handoff moved the music on: the next Previous / Next counts
          // from what is sounding, not from an older, already-applied press target.
          try {{ if (parentWin.__kcNav && Number(parentWin.__kcNav.ackSeq || 0) > 0) parentWin.__kcNav.settled = true; }} catch (eNs) {{}}
          try {{ parentWin.__kcNaturalPending = {{ key: String(ack.playingKey || ''), from: String(ack.fromKey || ''), ackId: String(ack.ackId || ''), at: Date.now() }}; }} catch (eNp) {{}}
          parentWin.__kcTimingLast = timing;
          parentWin.__kcAckLog = parentWin.__kcAckLog || [];
          parentWin.__kcAckLog.push({{
            t: kcNow(),
            fromKey: fromKey,
            playingKey: playingKey,
            gapMs: Math.round(gapMs),
            ack: ack,
          }});
          if (parentWin.__kcAckLog.length > 24) parentWin.__kcAckLog.shift();
        }} catch (e) {{}}
        try {{
          parentWin.sessionStorage.setItem('kc_last_gap_ms', String(Math.round(gapMs)));
          parentWin.sessionStorage.setItem('kc_last_chart_ms', String(Math.round(Number(state.chartMs) || 0)));
          parentWin.sessionStorage.setItem('kc_last_bridge', 'playing::' + ackId);
        }} catch (e) {{}}
        // Component polls __kcPendingPlayingAck — no form/button race.
      }};
      const afterPlayFail = () => {{
        if (state.handoffToken !== handoffToken) return;
        // Retry play — seek-to-zero / autoplay can fail several times.
        if (!state._handoffRetries) state._handoffRetries = 0;
        if (state._handoffRetries < 20) {{
          state._handoffRetries += 1;
          kcSched(() => {{
            if (state.handoffToken !== handoffToken || settled) return;
            try {{
              if (now && Number(now.readyState || 0) < 2) {{
                try {{ now.load(); }} catch (e3) {{}}
                now.addEventListener('canplay', () => {{
                  try {{
                    const p2 = now.play();
                    if (p2 && p2.then) {{
                      p2.then(() => {{
                        if (timing.playingAt == null) timing.playingAt = kcNow();
                        publishAck(Math.max(0, timing.playingAt - timing.endedAt));
                      }}).catch(() => afterPlayFail());
                    }} else {{
                      afterPlayFail();
                    }}
                  }} catch (e4) {{ afterPlayFail(); }}
                }}, {{ once: true }});
                return;
              }}
              now.muted = false;
              now.loop = false;
              const p = now.play();
              if (p && p.then) {{
                p.then(() => {{
                  if (timing.playingAt == null) timing.playingAt = kcNow();
                  publishAck(Math.max(0, timing.playingAt - timing.endedAt));
                }}).catch(() => afterPlayFail());
              }} else if (now && !now.paused) {{
                onPlaying();
              }} else {{
                afterPlayFail();
              }}
            }} catch (e) {{ afterPlayFail(); }}
          }}, 100);
          return;
        }}
        // Last resort: if audio is already moving, still publish the playing ack.
        try {{
          if (now && (!now.paused || Number(now.currentTime) > 0.05) && !now.ended) {{
            if (timing.playingAt == null) timing.playingAt = kcNow();
            publishAck(Math.max(0, timing.playingAt - timing.endedAt));
            return;
          }}
        }} catch (e) {{}}
        // Keep swapping true briefly so liveHandoff still blocks remounts; schedule
        // one final parent-realm play attempt before releasing.
        kcSched(() => {{
          if (settled || state.handoffToken !== handoffToken) return;
          try {{
            if (now) {{
              now.muted = false;
              const p = now.play();
              if (p && p.then) {{
                p.then(() => {{
                  if (timing.playingAt == null) timing.playingAt = kcNow();
                  publishAck(Math.max(0, timing.playingAt - timing.endedAt));
                }}).catch(() => {{
                  try {{ armFollowingAfterPlay(); }} catch (e3) {{}}
                  state.swapping = false;
                }});
                return;
              }}
            }}
          }} catch (e) {{}}
          try {{ armFollowingAfterPlay(); }} catch (e3) {{}}
          state.swapping = false;
          state._handoffRetries = 0;
        }}, 250);
      }};
      state._handoffRetries = 0;
      timing.playRequestedAt = kcNow();
      try {{
        parentWin.__kcLastHandoffAck = null;
        parentWin.__kcLastGapMs = null;
        parentWin.__kcLastChartMs = null;
      }} catch (e) {{}}
      // Refresh pending timing/playRequestedAt (token already registered at flip).
      try {{
        if (state.pendingHandoff && state.pendingHandoff.token === handoffToken) {{
          state.pendingHandoff.timing = timing;
          state.pendingHandoff.chartHtml = chartHtml;
          state.pendingHandoff.playingKey = playingKeyAtFlip || sounding;
        }}
      }} catch (e) {{}}
      const kickPlay = () => {{
        if (state.handoffToken !== handoffToken || settled) return;
        // Avoid stacked play() on recycled buffers — a second call while the
        // first promise is pending stalls resolve by 1–3s even though audio moves.
        if (state._kcPlayInFlight) {{
          try {{
            if (now && !now.paused && Number(now.currentTime || 0) >= 0.02) {{
              onPlaying();
            }}
          }} catch (eBusy) {{}}
          return;
        }}
        let playP = null;
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{
            t: kcNow(),
            ev: 'kick_play',
            id: now && now.id,
            rs: now ? Number(now.readyState || 0) : -1,
            ct: now ? Number(now.currentTime || 0) : -1,
            paused: now ? !!now.paused : null,
          }});
        }} catch (e0) {{}}
        try {{
          now.muted = false;
          now.volume = 1;
          now.loop = false;
          now.autoplay = true;
          state._kcPlayInFlight = true;
          playP = now.play();
        }} catch (e) {{ playP = null; state._kcPlayInFlight = false; }}
        if (playP && playP.then) {{
          playP.then(() => {{
            state._kcPlayInFlight = false;
            const resolvedAt = kcNow();
            const ctNow = now ? Number(now.currentTime || 0) : 0;
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{
                t: resolvedAt,
                ev: 'play_ok',
                id: now && now.id,
                paused: now ? !!now.paused : null,
                ct: ctNow,
                rs: now ? Number(now.readyState || 0) : -1,
                alreadySettled: !!settled,
                playingAtWas: timing.playingAt,
              }});
            }} catch (e1) {{}}
            // Measured evidence only — no currentTime backdate as the gap clock.
            // If play() stalled and Chromium jumped well past the opening, rewind
            // so count-in / bar-1 are not skipped. Settle the playing ack FIRST
            // with the known flip key — waiting on a second play() after pause
            // was dropping the third natural ack when the bridge iframe died.
            if (ctNow > 1.0 && !settled && timing.playingAt == null) {{
              try {{
                parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
                parentWin.__kcPlayDiag.push({{
                  t: resolvedAt,
                  ev: 'play_ok_rewind_open',
                  id: now && now.id,
                  ctBefore: ctNow,
                }});
              }} catch (eRw) {{}}
              timing.playingAt = resolvedAt;
              const keyNow = resolveSounding() || playingKeyAtFlip || sounding;
              if (keyNow && !settled) {{
                commitVisualSync(keyNow);
                publishAck(Math.max(0, timing.playingAt - timing.endedAt));
              }}
              const afterRewind = () => {{
                if (state.handoffToken !== handoffToken) return;
                try {{
                  now.muted = false;
                  const p3 = now.play();
                  if (p3 && p3.catch) p3.catch(() => {{}});
                }} catch (eP3) {{}}
              }};
              try {{ now.pause(); }} catch (ePs) {{}}
              try {{ now.currentTime = 0; }} catch (eZ) {{}}
              try {{
                now.addEventListener('seeked', afterRewind, {{ once: true }});
              }} catch (eSk) {{}}
              kcSched(afterRewind, 60);
              return;
            }}
            if (timing.playingAt == null) {{
              timing.playingAt = resolvedAt;
            }}
            if (!settled) {{
              const keyNow = resolveSounding();
              if (keyNow) {{
                commitVisualSync(keyNow);
                publishAck(Math.max(0, timing.playingAt - timing.endedAt));
              }} else {{
                onPlaying();
              }}
            }}
            try {{
              if (now.paused) {{
                const p2 = now.play();
                if (p2 && p2.catch) p2.catch(() => {{}});
              }}
            }} catch (e2) {{}}
          }}).catch(() => {{
            state._kcPlayInFlight = false;
            // Unmuted rejected — retry muted then unmute (autoplay policy).
            try {{
              now.muted = true;
              state._kcPlayInFlight = true;
              const pm = now.play();
              if (pm && pm.then) {{
                pm.then(() => {{
                  state._kcPlayInFlight = false;
                  try {{ now.muted = false; }} catch (e3) {{}}
                  if (timing.playingAt == null) timing.playingAt = kcNow();
                  if (!settled) {{
                    publishAck(Math.max(0, timing.playingAt - timing.endedAt));
                  }}
                }}).catch(() => {{
                  state._kcPlayInFlight = false;
                  afterPlayFail();
                }});
              }} else {{
                state._kcPlayInFlight = false;
                afterPlayFail();
              }}
            }} catch (e4) {{ state._kcPlayInFlight = false; afterPlayFail(); }}
          }});
        }} else if (now && !now.paused) {{
          state._kcPlayInFlight = false;
          onPlaying();
        }} else {{
          state._kcPlayInFlight = false;
          afterPlayFail();
        }}
      }};
      const onPlaying = () => {{
        if (settled || state.handoffToken !== handoffToken) return;
        const key = resolveSounding();
        if (!key) {{
          // Never stamp playingAt / chart clocks without a key — that created
          // ~1.4s fake playingToChartMs when the key arrived later.
          soundingWait += 1;
          if (soundingWait < 60) {{
            kcSched(() => {{
              if (!settled && state.handoffToken === handoffToken) onPlaying();
            }}, 16);
          }}
          return;
        }}
        if (timing.playingAt == null) timing.playingAt = kcNow();
        // This handoff now counts as playing: make sure it is heard (see __kcEnsureAudible).
        try {{
          if (typeof parentWin.__kcEnsureAudible === 'function') parentWin.__kcEnsureAudible(now, 'handoff_playing');
        }} catch (eEa) {{}}
        commitVisualSync(key);
        const gapMs = Math.max(0, timing.playingAt - timing.endedAt);
        publishAck(gapMs);
      }};
      try {{
        now.addEventListener('playing', onPlaying, {{ once: true }});
      }} catch (e) {{}}
      if (warmLive) {{
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{
            t: kcNow(),
            ev: 'warm_live_ack',
            id: now && now.id,
            ct: now ? Number(now.currentTime || 0) : -1,
            muted: now ? !!now.muted : null,
          }});
        }} catch (eWL) {{}}
        onPlaying();
        kcSched(() => {{
          if (state.handoffToken !== handoffToken) return;
          if (settled) return;
          try {{ armFollowingAfterPlay(); }} catch (eArm) {{}}
        }}, 50);
        return;
      }}
      // If play() resolves late, a timeupdate still proves audible start.
      try {{
        const onTime = () => {{
          if (settled || state.handoffToken !== handoffToken) return;
          // Do not require !paused — Chromium can advance currentTime while the
          // play() promise (and paused flag) lag for 1–3s on recycled buffers.
          if (!now || Number(now.currentTime) < 0.02) return;
          try {{ now.removeEventListener('timeupdate', onTime); }} catch (e2) {{}}
          onPlaying();
        }};
        now.addEventListener('timeupdate', onTime);
        kcSched(() => {{
          try {{ now.removeEventListener('timeupdate', onTime); }} catch (e2) {{}}
        }}, 15000);
      }} catch (e) {{}}
      // High-frequency audible poll — primary gap clock. play() promise is not
      // trustworthy for recycled-buffer handoffs (measured ~1.4–2.6s late).
      try {{
        let pollN = 0;
        const audiblePoll = () => {{
          if (settled || state.handoffToken !== handoffToken) return;
          pollN += 1;
          try {{
            const ct = now ? Number(now.currentTime || 0) : 0;
            const moving = !!(now && ct >= 0.02 && (!now.paused || ct >= 0.05));
            if (moving) {{
              try {{
                parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
                parentWin.__kcPlayDiag.push({{
                  t: kcNow(),
                  ev: 'audible_poll_hit',
                  ct: ct,
                  paused: now ? !!now.paused : null,
                  pollN: pollN,
                  id: now && now.id,
                }});
              }} catch (eD) {{}}
              onPlaying();
              return;
            }}
          }} catch (eP) {{}}
          if (pollN < 200) kcSched(audiblePoll, 25);
        }};
        kcSched(audiblePoll, 0);
      }} catch (eAP) {{}}
      // After seek-to-zero, wait for seeked (or canplay) before kickPlay.
      // CRITICAL: call play() on the ended-event stack when no seek is needed
      // so Chromium keeps the user-gesture / media-engagement allowance.
      try {{
        const onReady = () => {{
          if (timing.nextReadyAt == null) timing.nextReadyAt = kcNow();
          kickPlay();
        }};
        const beginPlay = () => {{
          if (settled || state.handoffToken !== handoffToken) return;
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{
              t: kcNow(),
              ev: 'begin_play_after_seek',
              seekPending: !!seekPending,
              ct: now ? Number(now.currentTime || 0) : -1,
              rs: now ? Number(now.readyState || 0) : -1,
            }});
          }} catch (eB) {{}}
          if (now && Number(now.readyState || 0) >= 2) {{
            kickPlay();
          }} else if (now) {{
            now.addEventListener('canplay', onReady, {{ once: true }});
            try {{
              now.muted = true;
              const pm = now.play();
              if (pm && pm.then) {{
                pm.then(() => {{
                  try {{ now.muted = false; }} catch (eM) {{}}
                  // kickPlay returns early once the handoff has settled, and it is the only
                  // place this path set the volume back.
                  try {{
                    if (state.handoffToken === handoffToken && typeof parentWin.__kcEnsureAudible === 'function') {{
                      parentWin.__kcEnsureAudible(now, 'begin_play_resolved');
                    }}
                  }} catch (eEa1) {{}}
                  kickPlay();
                }}).catch(() => {{
                  try {{ now.muted = false; }} catch (eM2) {{}}
                  // Rejected (e.g. interrupted by a new load): whatever plays it later settles
                  // through onPlaying / the parent's finish, which restore the volume too.
                  try {{
                    if (state.handoffToken === handoffToken && typeof parentWin.__kcEnsureAudible === 'function') {{
                      parentWin.__kcEnsureAudible(now, 'begin_play_rejected');
                    }}
                  }} catch (eEa2) {{}}
                }});
              }}
            }} catch (eM0) {{}}
          }}
        }};
        if (seekPending && now) {{
          let seekDone = false;
          const onSeeked = () => {{
            if (seekDone) return;
            seekDone = true;
            beginPlay();
          }};
          now.addEventListener('seeked', onSeeked, {{ once: true }});
          // If already at 0 after sync seek, or seeked never fires.
          kcSched(() => {{
            if (!seekDone) {{
              seekDone = true;
              beginPlay();
            }}
          }}, 80);
          try {{
            if (Number(now.currentTime || 0) <= 0.05 && Number(now.readyState || 0) >= 2) {{
              seekDone = true;
              try {{ now.removeEventListener('seeked', onSeeked); }} catch (eR) {{}}
              beginPlay();
            }}
          }} catch (eS) {{}}
        }} else {{
          beginPlay();
        }}
        // Never arm idle decode while play() is still pending — competing load()
        // on the other buffer stalls the handoff (~3s+). Only arm after settle;
        // publishAck already calls armFollowingAfterPlay.
        kcSched(() => {{
          // Single re-kick only if still paused at ~0 (first kick lost).
          if (settled || state.handoffToken !== handoffToken) return;
          if (state._kcPlayInFlight) return;
          try {{
            if (now && now.paused && Number(now.currentTime || 0) < 0.02) {{
              kickPlay();
            }} else if (now && Number(now.currentTime || 0) >= 0.02) {{
              onPlaying();
            }}
          }} catch (eRk) {{}}
        }}, 500);
        return;
      }} catch (e) {{}}
      kickPlay();
    }}
    function isAtFinalCycleKey() {{
      try {{
        if (state.atFinalKey) return true;
        const seq = Array.isArray(state.sequence) ? state.sequence : [];
        if (!seq.length) return false;
        let cur = '';
        try {{
          const act = activeAudio();
          cur = String((act && act.getAttribute('data-kc-sounding')) || '').trim();
        }} catch (eA) {{}}
        if (!cur) cur = String(parentWin.__kcLastSounding || '').trim();
        if (!cur) return false;
        return cur === String(seq[seq.length - 1] || '').trim();
      }} catch (eF) {{ return !!state.atFinalKey; }}
    }}
    function expectedNextInSequence(curKey) {{
      try {{
        const seq = Array.isArray(state.sequence) ? state.sequence : [];
        const cur = String(curKey || '').trim();
        if (!seq.length || !cur) return '';
        const i = seq.indexOf(cur);
        if (i < 0) return '';
        if (i >= seq.length - 1) return '';
        return String(seq[i + 1] || '').trim();
      }} catch (eN) {{ return ''; }}
    }}
    // The final key's take completed in this cycle (recorded by stopAtFinalKey, which only an
    // ended take reaches). Kept by identity on the shared state, never read back from the element:
    // a rerun can reload the take to 0 and clear its "ended" flag, and Resume then played the
    // completed final take again from the start (browser trace 2026-11-16, F#m of 12). Cleared by
    // a deliberate restart / Play, a new cycle, cycling off, or a manual Previous / Next -- the only
    // ways on from the end, so while it holds nothing else may start a take of this cycle.
    function finalTakeCompleted() {{
      try {{
        const f = state.finalCompleted;
        if (!f || !state.enabled) return false;
        return String(state.cycleId || '') === String(f.cycleId || '');
      }} catch (eFc) {{ return false; }}
    }}
    parentWin.__kcFinalTakeCompleted = finalTakeCompleted;
    // Listeners that must outlive this frame are registered BY the parent realm: Chromium skips a
    // listener whose registering context is gone, and this frame is replaced on every rerun (a
    // parent-realm function registered from here never ran after the next rerun).
    function listenFromParent(el, type, fn) {{
      try {{
        if (!parentWin.__kcListenFromParent) {{
          parentWin.__kcListenFromParent = parentWin.Function(
            'return function(el, type, fn){{ try {{ el.addEventListener(type, fn); }} catch (e) {{}} }};'
          )();
        }}
        parentWin.__kcListenFromParent(el, type, fn);
      }} catch (eLp) {{}}
    }}
    // Leaving the end state. The console's disable is undone here, not left to the next transport
    // sync: that sync runs on playback events only, and a new start after the end kept Pause
    // disabled for 11 s (browser trace 2026-11-16). Only a disable this page made is undone.
    function clearFinalCompleted() {{
      state.finalCompleted = null;
      try {{
        const b = parentDoc.querySelector('[class*="st-key-backing_key_cycle_pause_btn"] button');
        if (b && b.getAttribute('data-kc-final-end') === '1') {{
          b.removeAttribute('data-kc-final-end');
          b.disabled = false;
        }}
      }} catch (eCf) {{}}
    }}
    parentWin.__kcClearFinalCompleted = clearFinalCompleted;
    function stopAtFinalKey(reason) {{
      // Final key finished — stay stopped. Manual Next wraps to the first key.
      try {{
        try {{
          const actF = activeAudio();
          state.finalCompleted = {{
            cycleId: String(state.cycleId || ''),
            key: String((actF && actF.getAttribute('data-kc-sounding')) || parentWin.__kcLastSounding || '').trim(),
            url: String((actF && (actF.getAttribute('data-kc-url') || actF.getAttribute('src'))) || state.playingUrl || ''),
            at: Date.now(),
          }};
        }} catch (eFr) {{}}
        state.atFinalKey = true;
        state.ending = false;
        state.swapping = false;
        state.pendingHandoff = null;
        state.nextUrl = '';
        state.nextSounding = '';
        state.followingUrl = '';
        state.followingSounding = '';
        state.aheadUrl = '';
        state.aheadSounding = '';
        state.nextFollowTimeline = [];
        state.nextFollowTimelineKey = '';
        const idle = idleAudio();
        if (idle) {{
          try {{ idle.pause(); }} catch (eP) {{}}
          try {{
            idle.removeAttribute('src');
            idle.removeAttribute('data-kc-url');
            idle.removeAttribute('data-kc-sounding');
            idle.load();
          }} catch (eL) {{}}
        }}
        abortTransportPlayback({{ seekZero: false }});
        // This element now holds the completed final take. Every bridge rerun's "missed ended"
        // recovery, the ended watchdogs and the Resume path call onEnded for an ended active take;
        // for this one that re-ran the final-key stop, also on the cycle a new start had just begun
        // (browser trace 2026-11-16: a final_key_stop for Bm 6 s after the card Play). The tag names
        // the take's URL and goes when the element plays again or loads another source. Its handler
        // and its registration belong to the parent realm (listenFromParent): this frame is replaced
        // on every rerun, and a listener tied to it never runs (the tag then outlived the take).
        try {{
          const actT = activeAudio();
          if (actT) {{
            actT.__kcCompletedFinal = String(actT.currentSrc || actT.src || '');
            if (!parentWin.__kcUntagCompletedFinal) {{
              parentWin.__kcUntagCompletedFinal = parentWin.Function(
                'return function(){{ try {{ this.__kcCompletedFinal = ""; }} catch (e) {{}} }};'
              )();
            }}
            const untag = parentWin.__kcUntagCompletedFinal;
            listenFromParent(actT, 'play', untag);  // the same function: added once per element
            listenFromParent(actT, 'emptied', untag);
          }}
        }} catch (eTag) {{}}
        try {{
          if (typeof syncVisibleTransport === 'function') syncVisibleTransport();
        }} catch (eVis) {{}}
        parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
        parentWin.__kcPlayDiag.push({{
          t: kcNow(),
          ev: 'final_key_stop',
          reason: String(reason || ''),
          key: String(parentWin.__kcLastSounding || ''),
        }});
        // Tell Python the pass finished so pause_key_cycle / final flags stick.
        try {{
          const fromKey = String(parentWin.__kcLastSounding || '');
          const ack = {{
            kind: 'final_key_stop',
            ackId: 'fks_' + Date.now().toString(36),
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            playingKey: fromKey,
            fromKey: fromKey,
            gapMs: 0,
            natural: true,
            passToken: state.passToken || '',
          }};
          parentWin.__kcPendingPlayingAck = ack;
          parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
          parentWin.__kcPendingPlayingAckQueue.push(ack);
          try {{
            const payload = encodeURIComponent(JSON.stringify(ack));
            parentDoc.cookie = 'kc_handoff=' + payload + '; path=/; SameSite=Lax';
          }} catch (eC) {{}}
        }} catch (eAck) {{}}
      }} catch (eStop) {{}}
      state._onEndedGate = false;
    }}
    function onEnded() {{
      if (!state.enabled) return;
      if (state.userPaused) return;
      try {{
        if (parentWin.sessionStorage.getItem('kc_user_paused') === '1') return;
      }} catch (eUP) {{}}
      if (state._onEndedGate) return;
      // The completed final take, still ended in its slot: nothing to end or advance.
      try {{
        const actE = activeAudio();
        if (actE && actE.ended && actE.__kcCompletedFinal
            && actE.__kcCompletedFinal === String(actE.currentSrc || actE.src || '')) {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'onEnded_ignore_completed_final',
            key: String(actE.getAttribute('data-kc-sounding') || '') }});
          return;
        }}
      }} catch (eCfE) {{}}
      if (state.swapping || state.pendingHandoff) {{
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{
            t: performance.now(),
            ev: 'onEnded_ignore_handoff_in_flight',
            swapping: !!state.swapping,
            pending: !!state.pendingHandoff,
          }});
        }} catch (e) {{}}
        return;
      }}
      // A Next / Previous is waiting for its take while the old key played on: the old key's end moves nothing.
      // The musician asked for that key; the natural next key (or the end of the cycle) would undo the press.
      // Quiet until the server starts the requested take (no extra loop of the old key either).
      try {{
        const ptE = kcPendingTake();
        const actP = activeAudio();
        const curP = actP ? String(actP.getAttribute('data-kc-sounding') || '').trim() : '';
        if (ptE && ptE.why === 'cold_nav' && ptE.key && ptE.key !== curP) {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'onEnded_waits_for_requested_key', from: curP, want: ptE.key }});
          return;
        }}
      }} catch (ePt) {{}}
      // Final key: never seamless-swap to the wrap neighbor (first key).
      if (isAtFinalCycleKey()) {{
        state._onEndedGate = true;
        stopAtFinalKey('onEnded');
        return;
      }}
      // Natural advance must move exactly one sequence step. A stale nextUrl
      // (e.g. Am still armed while labels say Fm) caused Fm→Am skips.
      try {{
        const actCur = activeAudio();
        const curKey = String(
          (actCur && actCur.getAttribute('data-kc-sounding'))
          || parentWin.__kcLastSounding
          || ''
        ).trim();
        const expectNext = expectedNextInSequence(curKey);
        const armedNext = String(state.nextSounding || '').trim();
        if (curKey && !expectNext) {{
          state._onEndedGate = true;
          stopAtFinalKey('onEnded_no_expect_next');
          return;
        }}
        if (curKey && expectNext && armedNext && armedNext !== expectNext) {{
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{
              t: kcNow(),
              ev: 'onEnded_refuse_stale_next',
              curKey: curKey,
              expectNext: expectNext,
              armedNext: armedNext,
              nextUrl: String(state.nextUrl || '').slice(-40),
            }});
          }} catch (eStale) {{}}
          // The armed take one step too far (a server one key ahead) is still the take after
          // expectNext: keep it as "following" so it is prepared as soon as expectNext plays,
          // not left for the server's answer to the Resume, which can arrive after expectNext
          // has already ended (browser trace 2026-11-15: Fm then loaded cold and played silent).
          try {{
            if (state.nextUrl && expectedNextInSequence(expectNext) === armedNext && kcUrlIsLive(state.nextUrl)) {{
              const oldF = String(state.followingSounding || '');
              const oldFUrl = String(state.followingUrl || '');
              const oldFChart = String(state.followingChartHtml || '');
              state.followingUrl = String(state.nextUrl);
              state.followingSounding = armedNext;
              state.followingChartHtml = String(state.nextChartHtml || '');
              if (oldF && oldFUrl && oldF !== armedNext && oldF === expectedNextInSequence(armedNext)) {{
                state.aheadUrl = oldFUrl;
                state.aheadSounding = oldF;
                state.aheadChartHtml = oldFChart;
              }}
            }}
          }} catch (eKeepF) {{}}
          // Drop the wrong neighbor; wait for Python/prefetch to arm expectNext.
          state.nextUrl = '';
          state.nextSounding = '';
          // The idle slot must not hand the refused take in through trySwap's fallback (that
          // would skip expectNext): name expectNext's own take when the server has sent exactly one.
          try {{
            const idleS = idleAudio();
            const idleKey = idleS ? String(idleS.getAttribute('data-kc-sounding') || '') : '';
            if (idleKey && idleKey !== expectNext) {{
              const map = parentWin.__kcUrlToKey || {{}};
              const cands = Object.keys(map).filter((u) => map[u] === expectNext && kcUrlIsLive(u));
              if (cands.length === 1) {{
                state.nextUrl = cands[0];
                state.nextSounding = expectNext;
              }}
            }}
          }} catch (eIdleS) {{}}
          // Fall through to trySwap which will wait for late prep.
        }}
        // Empty / unloaded buffers must not count as a completed pass.
        if (actCur && !(Number(actCur.duration || 0) > 2) && !actCur.ended) {{
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{
              t: kcNow(),
              ev: 'onEnded_ignore_no_duration',
              dur: Number(actCur.duration || 0),
              key: curKey,
            }});
          }} catch (eDur) {{}}
          state._onEndedGate = false;
          return;
        }}
      }} catch (eExp) {{}}
      // Explicit arrangement replace: ignore stale ended/prefetch swaps until
      // the new WAV has actually played a real pass (or the guard expires).
      try {{
        const guardUntil = Number(state.arrangementGuardUntil || 0);
        if (guardUntil > kcNow()) {{
          const actG = activeAudio();
          const playedG = actG ? Number(actG.currentTime || 0) : 0;
          const durG = actG ? Number(actG.duration || 0) : 0;
          const realPass = durG > 2 && playedG > 5 && playedG >= durG - 0.15;
          if (!realPass) {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{
                t: kcNow(),
                ev: 'onEnded_ignore_arrangement_guard',
                until: guardUntil,
                played: playedG,
                dur: durG,
              }});
            }} catch (eAGD) {{}}
            return;
          }}
          state.arrangementGuardUntil = 0;
        }}
      }} catch (eAG) {{}}
      // Only advance when the ACTIVE buffer has actually ended (ignore idle/stale ended).
      try {{
        const act = activeAudio();
        if (act && Number(act.__kcIgnoreEndedUntil || 0) > kcNow()) {{
          try {{
            parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
            parentWin.__kcPlayDiag.push({{
              t: kcNow(),
              ev: 'onEnded_ignore_post_load',
              id: act.id,
              until: act.__kcIgnoreEndedUntil,
            }});
          }} catch (eIgn) {{}}
          return;
        }}
        if (act && !act.ended) {{
          const nearEnd = Number(act.duration || 0) > 1
            && Number(act.currentTime || 0) >= Number(act.duration || 0) - 0.08;
          if (!nearEnd) {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{
                t: performance.now(),
                ev: 'onEnded_ignore_active_not_ended',
                active: state.active,
                ct: Number(act.currentTime || 0),
                id: act.id,
              }});
            }} catch (e0) {{}}
            return;
          }}
        }}
        const sinceSwap = kcNow() - Number(state.swapStartedAt || 0);
        // One completed pass → one transition. Require a real mid-pass dwell
        // (or true near-end) before any new advance after a prior handoff.
        if (state.swapStartedAt && sinceSwap < 8000 && Number(state.passId || 0) > 0) {{
          const act2 = activeAudio();
          const played = act2 ? Number(act2.currentTime || 0) : 0;
          const dur = act2 ? Number(act2.duration || 0) : 0;
          const nearEnd2 = act2 && dur > 1 && played >= dur - 0.08;
          if (!nearEnd2 || played < 5) {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{
                t: performance.now(),
                ev: 'onEnded_ignore_too_soon',
                sinceSwap: sinceSwap,
                played: played,
                passId: state.passId,
              }});
            }} catch (e1) {{}}
            return;
          }}
        }}
      }} catch (e) {{}}
      state._onEndedGate = true;
      try {{
      if (state.swapping) {{
        const stuckFor = kcNow() - Number(state.swapStartedAt || 0);
        if (stuckFor < 4000) return;
        // Prior handoff never settled — force recover so the cycle can continue.
        try {{
          parentWin.__kcHandoffErrors = parentWin.__kcHandoffErrors || [];
          parentWin.__kcHandoffErrors.push({{
            t: performance.now(),
            err: 'force_clear_stuck_swapping',
            stuckFor: stuckFor,
          }});
        }} catch (e) {{}}
        state.swapping = false;
        state.ending = false;
      }}
      // Clear stuck ending from a prior failed attempt.
      state.ending = true;
      state.endedAt = kcNow();
      const idle = idleAudio();
      let nextUrl = String(state.nextUrl || '').trim();
      if (!nextUrl && idle && state.nextSounding) {{
        // Only fall back to idle URL when nextSounding is still armed.
        // The src attribute holds the page-relative URL as published.
        nextUrl = idle.getAttribute('data-kc-url') || idle.getAttribute('src') || idle.src || '';
      }}
      if (nextUrl) state.nextUrl = nextUrl;
      try {{
        parentWin.__kcOnEndedTrace = parentWin.__kcOnEndedTrace || [];
        parentWin.__kcOnEndedTrace.push({{
          t: state.endedAt,
          nextUrl: nextUrl,
          nextSounding: state.nextSounding || '',
          followingUrl: state.followingUrl || '',
          followingSounding: state.followingSounding || '',
          hasIdle: !!idle,
          idleReady: idle ? idle.readyState : -1,
          idleSrc: idle ? (idle.getAttribute('data-kc-url') || '').slice(-40) : '',
          idleSounding: idle ? (idle.getAttribute('data-kc-sounding') || '') : '',
        }});
      }} catch (e) {{}}
      if (idle && nextUrl) {{
        // Prefer seamless even if urlsMatch is strict — idle.src may be absolute.
        state.ending = false;
        doSeamlessSwap(idle, nextUrl);
        // Keep gate briefly; MUST clear via parent timer (iframe may die).
        try {{
          if (typeof parentWin.__kcSched === 'function') {{
            parentWin.__kcSched(() => {{ state._onEndedGate = false; }}, 5000);
          }} else {{
            parentWin.setTimeout(() => {{ state._onEndedGate = false; }}, 5000);
          }}
        }} catch (eGate) {{
          state._onEndedGate = false;
        }}
        return;
      }}
      // The take whose end this is: the wait below belongs to it alone.
      let waitFrom = null;
      const endWait = state._kcEndWait = Number(state._kcEndWait || 0) + 1;
      // Polls every 50 ms: ask at ~1 s, 5 s, 15 s, 30 s, then every minute; wait up to 10 min.
      const KC_NEED_NEXT_AT = [20, 100, 300, 600];
      const KC_LATE_TAKE_WAIT_ATTEMPTS = 12000;
      const requestNextTake = (attempt) => {{
        try {{
          const fromKey = String((waitFrom && waitFrom.key) || parentWin.__kcLastSounding || '').trim();
          const ack = {{
            kind: 'need_next',
            ackId: 'nn_' + Date.now().toString(36) + '_' + attempt,
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            playingKey: fromKey,
            fromKey: fromKey,
            expectKey: expectedNextInSequence(fromKey) || '',
            attempt: attempt,
          }};
          parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
          parentWin.__kcPendingPlayingAckQueue.push(ack);
          parentWin.__kcPendingPlayingAck = ack;
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'need_next_sent', attempt: attempt,
            from: fromKey, expect: ack.expectKey }});
        }} catch (eNn) {{}}
      }};
      const trySwap = (attempt) => {{
        if (state._kcEndWait !== endWait) return;  // Stop / Pause / a newer end took over
        if (!state.enabled) {{ state.ending = false; state._onEndedGate = false; return; }}
        if (state.swapping || state.pendingHandoff) {{ state.ending = false; return; }}
        if (attempt === 0) {{
          try {{
            const a0 = activeAudio();
            waitFrom = a0 ? {{ el: a0, url: String(a0.getAttribute('data-kc-url') || a0.getAttribute('src') || ''),
              key: String(a0.getAttribute('data-kc-sounding') || parentWin.__kcLastSounding || '').trim() }} : null;
          }} catch (eWf) {{ waitFrom = null; }}
        }}
        // Waiting for the next take: if a command meanwhile put another take in the active slot
        // (a new URL or key there, or it is playing again), this end-of-take is over and that
        // command owns what plays. Switching on would skip that take (Cm loaded by the server's
        // late command, then the wait "finished" it and moved to Fm).
        if (attempt > 0) {{
          try {{
            const actW = activeAudio();
            const durW = actW ? Number(actW.duration || 0) : 0;
            const finW = !!(actW && (actW.ended || (durW > 0 && Number(actW.currentTime || 0) >= durW - 0.05)));
            const urlW = actW ? String(actW.getAttribute('data-kc-url') || actW.getAttribute('src') || '') : '';
            const keyW = actW ? String(actW.getAttribute('data-kc-sounding') || '').trim() : '';
            const replaced = !!(waitFrom && (actW !== waitFrom.el || (waitFrom.url && urlW && urlW !== waitFrom.url)
              || (waitFrom.key && keyW && keyW !== waitFrom.key)));
            if (actW && (replaced || (!actW.paused && !finW))) {{
              state.ending = false;
              state._onEndedGate = false;
              if (state._kcAwaitNext === endWait) state._kcAwaitNext = 0;
              try {{
                parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
                parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'trySwap_active_taken_over', attempt: attempt,
                  key: keyW, replaced: replaced, from: waitFrom ? waitFrom.key : '' }});
              }} catch (eDw) {{}}
              return;
            }}
          }} catch (eW) {{}}
        }}
        const idle2 = idleAudio();
        // A take is promoted only when it is verified as the expected next key of this cycle.
        // The idle slot can still hold an old take -- the finished key's own, after a server one
        // behind had armed the page's own key as next (browser trace 2026-11-15: Gm ended inside
        // the Pause, Resume replayed Gm from 0 out of the idle slot). Identity is the server's own
        // URL -> key map and the cycle's live takes (both reset with the cycle), never the label.
        // Otherwise wait here for the legitimate take (late prep / the server's next command).
        let expectS = '';
        try {{
          const actS = activeAudio();
          // The key after the take that ENDED (recorded when this wait began), not a label written since.
          expectS = expectedNextInSequence((waitFrom && waitFrom.key) || String(
            (actS && actS.getAttribute('data-kc-sounding')) || parentWin.__kcLastSounding || '').trim());
        }} catch (eExS) {{ expectS = ''; }}
        let nxt = String(state.nextUrl || '');
        if (nxt && expectS) {{
          const ownerN = kcUrlKeyOf(nxt);
          if (ownerN && ownerN !== expectS) nxt = '';  // an armed take of another key: not this one
        }}
        if (!nxt && idle2) {{
          const idleUrl = String(idle2.getAttribute('data-kc-url') || '');
          if (idleUrl && (!expectS || (kcUrlKeyOf(idleUrl) === expectS && kcUrlIsLive(idleUrl)))) nxt = idleUrl;
          else if (idleUrl && attempt === 0) {{
            try {{
              parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
              parentWin.__kcPlayDiag.push({{ t: kcNow(), ev: 'trySwap_idle_take_refused', expect: expectS,
                idleKey: kcUrlKeyOf(idleUrl), idleUrl: idleUrl.slice(-40) }});
            }} catch (eDr) {{}}
          }}
        }}
        if (idle2 && nxt) {{
          state.ending = false;
          if (state._kcAwaitNext === endWait) state._kcAwaitNext = 0;
          doSeamlessSwap(idle2, nxt);
          try {{
            if (typeof parentWin.__kcSched === 'function') {{
              parentWin.__kcSched(() => {{ state._onEndedGate = false; }}, 5000);
            }} else {{
              parentWin.setTimeout(() => {{ state._onEndedGate = false; }}, 5000);
            }}
          }} catch (eGate) {{
            state._onEndedGate = false;
          }}
          return;
        }}
        if (attempt < KC_LATE_TAKE_WAIT_ATTEMPTS) {{
          // The pass ended before its next take reached the page. Ask Python for it now (a
          // need_next ack: a rerun that only republishes the prepared next take and restarts the
          // prefetch; it never moves the key) and keep waiting -- the take starts the moment it
          // arrives. Waiting ~90 s for Python to send it unasked left the cycle silent at 1 / 12
          // and then gave up (browser runs 2026-11-20: the take arrived at ~159 s).
          state._kcAwaitNext = endWait;  // ended by Stop / Pause / a newer end (each renews _kcEndWait)
          if (KC_NEED_NEXT_AT.indexOf(attempt) >= 0
              || (attempt > KC_NEED_NEXT_AT[KC_NEED_NEXT_AT.length - 1] && attempt % 1200 === 0)) {{
            requestNextTake(attempt);
          }}
          if (!state.enabled || state.userPaused) {{
            state.ending = false;
            state._onEndedGate = false;
            state._kcAwaitNext = 0;
            return;
          }}
          try {{
            if (parentWin.sessionStorage.getItem('kc_user_paused') === '1') {{
              state.ending = false;
              state._onEndedGate = false;
              state._kcAwaitNext = 0;
              return;
            }}
          }} catch (eUP2) {{}}
          kcSched(() => trySwap(attempt + 1), 50);
          return;
        }}
        state.ending = false;
        state._onEndedGate = false;
        parentWin.__kcLastGapMs = null;
        clearHandoffCookie();
        try {{
          parentWin.__kcPlayDiag = parentWin.__kcPlayDiag || [];
          parentWin.__kcPlayDiag.push({{
            t: performance.now(),
            ev: 'late_prep_timeout',
            passToken: state.passToken || '',
            nextUrl: state.nextUrl || '',
          }});
        }} catch (eTo) {{}}
        // Latch hold so Pause/Stop labels flip to Resume and match the silent
        // player (late neighbor prep must not leave "playing" chrome).
        try {{
          abortTransportPlayback({{ seekZero: false }});
          if (typeof syncVisibleTransport === 'function') syncVisibleTransport();
        }} catch (eLatchTo) {{}}
        // Explicit late-prep recovery via handoff channel (bridge button may be gone).
        try {{
          const fromKey = String(parentWin.__kcLastSounding || '');
          const ack = {{
            kind: 'late_prep_recover',
            ackId: 'lpr_' + Date.now().toString(36),
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            playingKey: fromKey,
            fromKey: fromKey,
            gapMs: 0,
            natural: true,
            passToken: state.passToken || '',
          }};
          parentWin.__kcPendingPlayingAck = ack;
          parentWin.__kcPendingPlayingAckQueue = parentWin.__kcPendingPlayingAckQueue || [];
          parentWin.__kcPendingPlayingAckQueue.push(ack);
          try {{
            const payload = encodeURIComponent(JSON.stringify(ack));
            parentDoc.cookie = 'kc_handoff=' + payload + '; path=/; SameSite=Lax';
          }} catch (eC) {{}}
          try {{
            const root = parentDoc.querySelector('[class*="st-key-kc_handoff_ack_json"]');
            const input = root && root.querySelector('input');
            if (input) {{
              const json = JSON.stringify(ack);
              const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, 'value').set;
              const tracker = input._valueTracker;
              if (tracker) tracker.setValue('');
              setter.call(input, json);
              input.dispatchEvent(new Event('input', {{ bubbles: true }}));
              input.dispatchEvent(new Event('change', {{ bubbles: true }}));
            }}
          }} catch (eI) {{}}
        }} catch (eAck) {{
          clickBridge('late_prep_recover::' + (state.passToken || 'pass'));
        }}
      }};
      trySwap(0);
      }} catch (eFinal) {{
        state._onEndedGate = false;
      }}
    }}
    parentWin.__kcOnEnded = onEnded;
    ensureKeyCycleWatchers();
    ['kc-buf-0', 'kc-buf-1'].forEach((id) => {{
      const a = parentWin.document.getElementById(id) || parentDoc.getElementById(id);
      if (!a) return;
      // One ended listener per buffer element; refresh only the shared handler ptr.
      if (!a.__kcEndedListener) {{
        a.__kcEndedHandler = (ev) => {{
          try {{
            const activeId = state.active === 1 ? 'kc-buf-1' : 'kc-buf-0';
            const target = (ev && ev.target) || a;
            if (target && target.id && target.id !== activeId) return;
            if (target && Number(target.__kcIgnoreEndedUntil || 0) > kcNow()) return;
            if (typeof parentWin.__kcOnEnded === 'function') parentWin.__kcOnEnded();
          }} catch (e) {{}}
        }};
        a.addEventListener('ended', a.__kcEndedHandler);
        a.__kcEndedListener = true;
      }}
      try {{ a.onended = null; }} catch (e) {{}}
      a.__kcEndedHook = true;
      // The console follows real playback: whenever a take actually starts playing, the one
      // transport sync re-reads the audio. Otherwise a label the page wrote while silent stays:
      // after Stop and a fresh Play the always-mounted console read "Resume" while the music
      // played (browser trace 2026-11-16; the server's label, "Pause", never changed, so
      // Streamlit left the page's text alone). A cold start begins muted and is unmuted when its
      // play() resolves, and the sync ignores muted buffers (warm preloads), so it re-reads the
      // audio again shortly after -- only while a take is really playing: in silence the sync's
      // latch reads a pause that nobody pressed (a deferred sync after a fast end stalled the cycle
      // in tests), so it is never called from here then. The handler, its timers and its
      // registration belong to the parent realm (listenFromParent): this frame is replaced on
      // every rerun.
      try {{
        if (!parentWin.__kcSyncOnPlaying) {{
          parentWin.__kcSyncOnPlaying = parentWin.Function(
            'return function(){{ var f = function(){{ try {{ var W = window;'
            + ' if (typeof W.__kcSyncVisibleTransport !== "function") return;'
            + ' var on = (typeof W.__kcAnyAudibleBuffer === "function" && W.__kcAnyAudibleBuffer())'
            + ' || (typeof W.__kcAnyBufferRunning === "function" && W.__kcAnyBufferRunning());'
            + ' if (on) W.__kcSyncVisibleTransport(); }} catch (e) {{}} }};'
            + ' f(); window.setTimeout(f, 300); window.setTimeout(f, 1200); }};'
          )();
        }}
        listenFromParent(a, 'playing', parentWin.__kcSyncOnPlaying);  // the same function: once per element
      }} catch (ePl) {{}}
      // Bridge rerun after a missed ended event — recover once if active is ended.
      try {{
        if (
          state.enabled
          && !state.swapping
          && !state.ending
          && a.ended
          && !a.loop
          && (state.active === 0 ? id === 'kc-buf-0' : id === 'kc-buf-1')
        ) {{
          kcSched(() => {{
            try {{ if (typeof parentWin.__kcOnEnded === 'function') parentWin.__kcOnEnded(); }} catch (e) {{}}
          }}, 0);
        }}
      }} catch (e) {{}}
    }});

    parentWin.__kcProjectChordLabel = function projectChordLabel(chord, eventSpace, projection) {{
      // Map concert timeline chord → Written/Shape reading for Current/Next.
      // Contract: followTimeline is concert-space (cmd.followTimelineSpace).
      // Display-space inputs (explicit event chordSpace / timeline space) are
      // returned as-is — never a second transpose, never a pitch-class respell
      // (a C#m chord must not read Dbm because the Db key name was preferred).
      // ``projection`` ({{readingKey, displaySemitones}}) labels a chord of
      // another sounding key — the upcoming key's first chord at a pass end.
      try {{
        const raw = String(chord || '').trim();
        if (!raw) return raw;
        const cmd = parentWin.__kcLastCmd || {{}};
        const proj = (projection && typeof projection === 'object') ? projection : cmd;
        const space = String(
          eventSpace || cmd.followTimelineSpace || 'concert'
        ).toLowerCase();
        let out = raw;
        if (space !== 'display') {{
          const steps = Number(proj.displaySemitones || 0);
          if (steps && parentWin.__kcTransposeChordToken) {{
            out = parentWin.__kcTransposeChordToken(
              raw, steps, String(proj.readingKey || '')
            );
          }}
        }}
        return out;
      }} catch (e) {{
        return String(chord || '');
      }}
    }};
    parentWin.__kcTransposeChordToken = function transposeChordToken(chord, steps, readingKey) {{
      try {{
        const raw = String(chord || '').trim();
        const n = Number(steps || 0);
        if (!raw || !n) return raw;
        const namesSharp = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'];
        const namesFlat = ['C','Db','D','Eb','E','F','Gb','G','Ab','A','Bb','B'];
        const pcOf = (tok) => {{
          const m = String(tok || '').trim().match(/^([A-G](?:#|b|♯|♭)?)/i);
          if (!m) return null;
          let nm = m[1].replace('♯','#').replace('♭','b');
          nm = nm.charAt(0).toUpperCase() + nm.slice(1);
          const idx = namesSharp.indexOf(nm);
          if (idx >= 0) return idx;
          const f = namesFlat.indexOf(nm);
          return f >= 0 ? f : null;
        }};
        // Spell in the reading key's family, as music_theory.reference_spelling_mode
        // does: an accidental in the key name decides, otherwise its side of the
        // circle of fifths; natural keys (C, Am) take flats for black keys.
        const rk = String(readingKey || '').trim().replace('♯', '#').replace('♭', 'b');
        const rm = rk.match(/^([A-G])([#b]?)(.*)$/);
        let family = 'flat';
        if (rm && rm[2] === '#') family = 'sharp';
        else if (rm && rm[2] === 'b') family = 'flat';
        else if (rm) {{
          const minor = /^m(?!aj)|minor/i.test(rm[3] || '');
          const sharpSide = minor ? ['A', 'E', 'B'] : ['G', 'D', 'A', 'E', 'B'];
          family = sharpSide.indexOf(rm[1]) >= 0 ? 'sharp' : 'flat';
        }}
        const spell = (pc) => (family === 'sharp' ? namesSharp : namesFlat)[((pc % 12) + 12) % 12];
        const slash = raw.indexOf('/');
        const main = slash >= 0 ? raw.slice(0, slash) : raw;
        const bass = slash >= 0 ? raw.slice(slash + 1) : '';
        const mm = main.match(/^([A-G](?:#|b|♯|♭)?)(.*)$/i);
        if (!mm) return raw;
        const rootPc = pcOf(mm[1]);
        if (rootPc == null) return raw;
        let out = spell(rootPc + n) + (mm[2] || '');
        if (bass) {{
          const bPc = pcOf(bass);
          out += '/' + (bPc == null ? bass : spell(bPc + n));
        }}
        return out;
      }} catch (e) {{
        return String(chord || '');
      }}
    }};
    parentWin.__kcTransposeTimeline = function transposeTimeline(tl, steps, readingKey) {{
      try {{
        const n = Number(steps || 0);
        if (!Array.isArray(tl) || !tl.length || !n) return Array.isArray(tl) ? tl.slice() : [];
        return tl.map((ev) => {{
          const row = Object.assign({{}}, ev || {{}});
          if (row.chord) {{
            row.chord = parentWin.__kcTransposeChordToken(
              String(row.chord), n, readingKey || ''
            );
          }}
          // Concert→concert transpose — keep projection contract stamp.
          row.chordSpace = 'concert';
          return row;
        }});
      }} catch (e) {{
        return Array.isArray(tl) ? tl.slice() : [];
      }}
    }};
    parentWin.__kcKeyTonicPc = function keyTonicPc(key) {{
      try {{
        const m = String(key || '').trim().match(/^([A-G](?:#|b|♯|♭)?)/i);
        if (!m) return null;
        let nm = m[1].replace('♯','#').replace('♭','b');
        nm = nm.charAt(0).toUpperCase() + nm.slice(1);
        const namesSharp = ['C','C#','D','D#','E','F','F#','G','G#','A','A#','B'];
        const namesFlat = ['C','Db','D','Eb','E','F','Gb','G','Ab','A','Bb','B'];
        const idx = namesSharp.indexOf(nm);
        if (idx >= 0) return idx;
        const f = namesFlat.indexOf(nm);
        return f >= 0 ? f : null;
      }} catch (e) {{ return null; }}
    }};
    parentWin.__kcSemisBetweenKeys = function semisBetweenKeys(fromKey, toKey) {{
      const a = parentWin.__kcKeyTonicPc(fromKey);
      const b = parentWin.__kcKeyTonicPc(toKey);
      if (a == null || b == null) return null;
      return ((b - a) % 12 + 12) % 12;
    }};

    parentWin.__kcApplyCmd = function applyCmd(cmd) {{
      if (!cmd) return;
      try {{ noteBandGen(cmd); }} catch (eBand) {{}}  // a band change forgets old-band takes before anything uses them
      // A command built before the musician's Stop is stale: it must not start the
      // take again or move the key highlight back. Stop publishes no new player
      // command, so a stale player frame that Streamlit re-creates during the Stop
      // run replays its Play (same epoch, so the stale check below lets it through).
      // Python bumps the epoch on Stop / Pause / Resume / Play, so every later
      // command is newer and applies normally.
      // A newer epoch alone is not "after the Stop": a Resume pressed a few seconds
      // before bumps the epoch, and the server can answer it after the page's Stop.
      // Browser trace 2026-11-14: Stop with the page at epoch 9; the server's Resume
      // command (epoch 10, still running) arrived 1.5 s later, cleared this guard and
      // played until the server's own Stop command (epoch 11, off) 5.5 s after the
      // click -- 3/4 on dev too. Until the server's off command (or a hard stop)
      // arrives, a running command of the SAME cycle is from before the Stop; a new
      // Start comes with a new cycle. Bounded like the other transport guards (20 s):
      // a Stop the server never received must not leave the page silent for good.
      if (cmd.epoch != null && state.stoppedEpoch != null) {{
        const stopCycle = (Date.now() - Number(state.stoppedAt || 0) < 20000) ? String(state.stoppedCycleId || '') : '';
        const cmdCycle = String(cmd.cycleId || '');
        // An explicit start that answers a Play pressed after the Stop is after it, whatever its
        // cycle: browser run 2026-11-21 (Karaoke Set, 390 px) -- Stop, then Play 9 s later; the
        // server's forcePlay of the same cycle was dropped here as "before the Stop", nothing
        // sounded and only a second Play 20 s later started the cycle.
        let playAfterStop = false;
        try {{
          const tlP = parentWin.__backingTransportLocal;
          playAfterStop = !!((cmd.forcePlay || cmd.restart) && tlP && tlP.token && tlP.intent === 'playing'
            && String(cmd.transportConsumed || '') === String(tlP.token)
            && (Number(tlP.until || 0) - 20000) >= Number(state.stoppedAt || 0));
        }} catch (ePas) {{ playAfterStop = false; }}
        const afterStop = !cmd.enabled || !!cmd.hardStop || playAfterStop || ((stopCycle && cmdCycle)
          ? cmdCycle !== stopCycle
          : Number(cmd.epoch) > Number(state.stoppedEpoch));
        if (afterStop) {{
          state.stoppedEpoch = null;
          state.stoppedCycleId = '';
        }} else if (cmd.enabled && !cmd.hardStop) {{
          try {{
            const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
            bag.push({{ t: Date.now(), reason: 'before_stop', epoch: cmd.epoch, stoppedEpoch: state.stoppedEpoch }});
            if (bag.length > 40) bag.shift();
          }} catch (eBs) {{}}
          cancelPendingPlays();
          return;
        }}
      }}
      // A command built before Python learned of the user's latest Next/Previous
      // describes a key the browser has already left. Applying it would pull the
      // player (and highlight) back to that older key. Explicit Play / stop / off
      // commands are not subject to this.
      try {{
        const mySeq = Number(parentWin.__kcSwitchSeq || 0);
        const age = Date.now() - Number(parentWin.__kcSwitchSeqAt || 0);
        if (
          cmd.enabled && mySeq > 0 && age < 25000
          && Number(cmd.ackedSwitchSeq || 0) < mySeq
          && !cmd.forcePlay && !cmd.restart && !cmd.arrangementReload
          && !cmd.forceArrangementReplace && !cmd.hardStop
        ) {{
          parentWin.__kcStaleCmdDrops = Number(parentWin.__kcStaleCmdDrops || 0) + 1;
          return;
        }}
      }} catch (eStale) {{}}
      // A start built before the musician's Pause -- the new key after a cold Previous / Next, a
      // restart, a rebuilt arrangement -- does not play after it (trace seq390_3: the server's
      // start of D-flat played 1.5 s after the Pause). The guards below let such starts through
      // whatever their age. Built before the Pause: older than the epoch applied at the press, or
      // not yet answering the card's Pause (``transportConsumed``); neither has a time limit, as
      // a key can take longer than 20 s to prepare. The command still applies, as a paused one;
      // its take, when new, is the one Resume plays (kcPendingTake). Stop is never held.
      try {{
        if (!cmd.enabled || cmd.hardStop) kcClearPendingTake();
        let heldNow = !!state.userPaused;
        try {{ heldNow = heldNow || parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eHn) {{}}
        // Only the kinds the guards below exempt; a plain resume / autoplay is already held there.
        const starts = !!(cmd.restart || cmd.forcePlay || cmd.arrangementReload || cmd.forceArrangementReplace);
        if (heldNow && starts && cmd.enabled && !cmd.hardStop) {{
          const pgS = parentWin.__kcPauseGuard;
          const tlS = parentWin.__backingTransportLocal;
          const beforePress = !!(pgS && pgS.pause && Number(cmd.epoch || 0) <= Number(pgS.epoch || 0)
            && (!pgS.cycle || !cmd.cycleId || String(cmd.cycleId) === String(pgS.cycle)));
          const beforeCardPause = !!(tlS && tlS.token && tlS.intent === 'paused'
            && String(cmd.transportConsumed || '') !== String(tlS.token));
          if (beforePress || beforeCardPause) {{
            const actS = activeAudio();
            const urlS = String(cmd.currentUrl || '').trim();
            const keyS = String(cmd.sounding || '').trim();
            if (urlS && keyS && !(actS && urlsMatch(actS, urlS))) {{
              const prevS = kcPendingTake();
              kcSetPendingTake(keyS, urlS, prevS && prevS.key === keyS ? prevS.navSeq : 0, 'start_before_pause');
            }}
            try {{
              const bagS = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
              bagS.push({{ t: Date.now(), reason: 'start_before_pause_held', epoch: cmd.epoch, sounding: keyS,
                restart: !!cmd.restart, force: !!cmd.forcePlay, reload: !!cmd.arrangementReload,
                byEpoch: beforePress, byEcho: beforeCardPause }});
              if (bagS.length > 40) bagS.shift();
            }} catch (eTrS) {{}}
            cmd = Object.assign({{}}, cmd, {{
              restart: false, forcePlay: false, autoplay: false, resume: false, paused: true,
            }});
          }}
        }}
        // The server saw the Previous / Next and kept another key (it refused the move): nothing
        // is awaited any more; its command plays that key again (see the navigation block below).
        const pendN = kcPendingTake();
        const navN = parentWin.__kcNav;
        if (pendN && pendN.navSeq && navN && Number(navN.seq) === pendN.navSeq && navN.ackSeq
            && Number(cmd.ackedSwitchSeq || 0) >= Number(navN.ackSeq)
            && String(cmd.sounding || '').trim() && String(cmd.sounding).trim() !== pendN.key) {{
          kcClearPendingTake();
        }}
        // The server names the awaited key's take (a held command after a paused Previous / Next):
        // Resume can play it at once.
        const pendS = kcPendingTake();
        if (pendS && !pendS.url && cmd.currentUrl && String(cmd.sounding || '').trim() === pendS.key) {{
          pendS.url = String(cmd.currentUrl).trim();
        }}
      }} catch (eStartHeld) {{}}
      try {{
        const pg = parentWin.__kcPauseGuard;
        if (
          pg && Date.now() < Number(pg.until || 0) && cmd.enabled
          && Number(cmd.epoch || 0) <= Number(pg.epoch || 0)
          && !cmd.forcePlay && !cmd.restart && !cmd.arrangementReload
          && !cmd.forceArrangementReplace && !cmd.hardStop
        ) {{
          parentWin.__kcStalePauseCmdDrops = Number(parentWin.__kcStalePauseCmdDrops || 0) + 1;
          return;
        }}
      }} catch (ePauseGuard) {{}}
      // The epoch guard above records the epoch APPLIED at the click. When the
      // user resumes before the Pause's own (newer-epoch) paused command has
      // arrived, that command looked newer and silenced the resumed take, and
      // its abort latched userPaused: every later press toggled the wrong way.
      // Same rule as the card's own label: the user's newest click stands
      // until Python's command echoes it (transportConsumed); after that,
      // Python's transport state is authoritative again. Only the transport
      // bit that click already decided is neutralised; the rest of the command
      // (epoch, next takes, charts, consumed acks) applies as before. Dropping
      // the whole command lost its epoch, so natural handoff acks were
      // rejected as stale_epoch and the page ran out of next takes.
      try {{
        const tl = parentWin.__backingTransportLocal;
        if (
          tl && tl.token && Date.now() < Number(tl.until || 0) && cmd.enabled
          && String(cmd.transportConsumed || '') !== String(tl.token)
          && !cmd.forcePlay && !cmd.restart && !cmd.arrangementReload
          && !cmd.forceArrangementReplace && !cmd.hardStop
        ) {{
          const wantsPause = !!cmd.paused && !cmd.resume;
          const wantsPlay = !cmd.paused && (!!cmd.resume || !!cmd.autoplay);
          if ((tl.intent === 'playing' && wantsPause) || (tl.intent === 'paused' && wantsPlay)) {{
            parentWin.__kcStaleTransportCmdDrops = Number(parentWin.__kcStaleTransportCmdDrops || 0) + 1;
            try {{
              const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
              bag.push({{ t: Date.now(), reason: 'stale_transport_cmd', epoch: cmd.epoch, intent: tl.intent,
                          paused: !!cmd.paused, echo: String(cmd.transportConsumed || '') }});
              if (bag.length > 40) bag.shift();
            }} catch (eTl) {{}}
            cmd = Object.assign({{}}, cmd, {{ paused: false, resume: false, autoplay: false }});
          }}
        }}
      }} catch (eTransportGuard) {{}}
      const detail = parentDoc.getElementById('kc-persistent-detail');
      // Cache projection bundles by sounding before any liveHandoff merge so
      // seamless swap can adopt nextDisplayProjection without chord-text heuristics.
      try {{
        parentWin.__kcDisplayProjByKey = parentWin.__kcDisplayProjByKey || {{}};
        parentWin.__kcArrangeFpByKey = parentWin.__kcArrangeFpByKey || {{}};
        const sk = String(cmd.sounding || '').trim();
        if (sk) {{
          parentWin.__kcDisplayProjByKey[sk] = {{
            sounding: sk,
            readingKey: cmd.readingKey || '',
            displaySemitones: Number(cmd.displaySemitones || 0),
            displaySequence: Array.isArray(cmd.displaySequence) ? cmd.displaySequence : [],
            displayProjectionId: cmd.displayProjectionId || '',
            followTimelineSpace: cmd.followTimelineSpace || 'concert',
            followTimeline: Array.isArray(cmd.followTimeline) ? cmd.followTimeline : [],
            displayFollowTimeline: Array.isArray(cmd.displayFollowTimeline)
              ? cmd.displayFollowTimeline : [],
            chartMode: cmd.chartMode || '',
            sequence: Array.isArray(cmd.sequence) ? cmd.sequence : [],
          }};
          if (Array.isArray(cmd.arrangeFingerprint) && cmd.arrangeFingerprint.length) {{
            parentWin.__kcArrangeFpByKey[sk] = cmd.arrangeFingerprint.slice();
          }}
        }}
        try {{
          const nbt = cmd.neighborTimelines;
          if (nbt && typeof nbt === 'object') {{
            parentWin.__kcTimelineByKey = parentWin.__kcTimelineByKey || {{}};
            Object.keys(nbt).forEach((nk) => {{
              if (Array.isArray(nbt[nk]) && nbt[nk].length) {{
                parentWin.__kcTimelineByKey[nk] = nbt[nk];
              }}
            }});
          }}
        }} catch (eNb) {{}}
        const nd = cmd.nextDisplayProjection;
        if (nd && typeof nd === 'object' && String(nd.sounding || '').trim()) {{
          parentWin.__kcDisplayProjByKey[String(nd.sounding)] = nd;
        }}
        const nsk = String(cmd.nextSounding || '').trim();
        if (
          nsk
          && Array.isArray(cmd.nextArrangeFingerprint)
          && cmd.nextArrangeFingerprint.length
        ) {{
          parentWin.__kcArrangeFpByKey[nsk] = cmd.nextArrangeFingerprint.slice();
        }}
      }} catch (eCache) {{}}
      parentWin.__kcLastCmd = cmd;
      // Never let an older display-projection identity regress Current/Next after
      // Written/Shape mode-off (strip can already show concert while a stale cmd
      // still carries the prior readingKey / displaySemitones).
      try {{
        const incomingNonce = Number(cmd.displayCmdNonce || 0);
        const heldNonce = Number(parentWin.__kcDisplayCmdNonce || 0);
        const prevCommit = parentWin.__kcLastCmdCommitted || null;
        if (
          prevCommit
          && heldNonce > 0
          && incomingNonce > 0
          && incomingNonce < heldNonce
          // Authoritative Written/Shape remounts must never be rejected as stale.
          && !cmd.displayReproject
          && String(prevCommit.sounding || '') === String(cmd.sounding || '')
        ) {{
          parentWin.__kcLastCmd = Object.assign({{}}, cmd, {{
            readingKey: prevCommit.readingKey || '',
            displaySemitones: Number(prevCommit.displaySemitones || 0),
            displaySequence: Array.isArray(prevCommit.displaySequence)
              ? prevCommit.displaySequence
              : (cmd.displaySequence || []),
            displayProjectionId: prevCommit.displayProjectionId || '',
            chartMode: prevCommit.chartMode || cmd.chartMode || '',
            displayFollowTimeline: Array.isArray(prevCommit.displayFollowTimeline)
              ? prevCommit.displayFollowTimeline
              : [],
            displayCmdNonce: heldNonce,
            displayReproject: !!cmd.displayReproject,
          }});
        }} else if (incomingNonce >= heldNonce || cmd.displayReproject) {{
          if (incomingNonce >= heldNonce) {{
            parentWin.__kcDisplayCmdNonce = incomingNonce;
          }}
          parentWin.__kcLastCmdCommitted = parentWin.__kcLastCmd;
        }}
      }} catch (eNonce) {{}}
      if (!cmd.enabled) {{
        state.enabled = false;
        clearFinalCompleted();
        cancelPendingPlays();
        clearHandoffCookie();
        try {{ parentWin.__kcPendingPlayingAck = null; }} catch (e) {{}}
        try {{ parentWin.__kcPendingPlayingAckQueue = []; }} catch (eQ) {{}}
        try {{ parentWin.__kcAckLog = []; }} catch (eA) {{}}
        // Retire every key-cycle element, not just the two named kc-buf-0/1:
        // key switches swap ids, so a take that was playing can now be a
        // kc-park-* / kc-prep-* element. Left loaded (src, readyState 4, the
        // song's duration) it was the only page audio the lead-sheet hand-off
        // could resume after Off, and it played instead of the sheet.
        retireAllKcElements();
        state.playingUrl = '';
        state.nextUrl = '';
        state.nextSounding = '';
        state.nextChartHtml = '';
        state.followingUrl = '';
        state.followingSounding = '';
        state.followingChartHtml = '';
        state.aheadUrl = '';
        state.aheadSounding = '';
        state.aheadChartHtml = '';
        state.nextBufferReadyAt = null;
        state.nextBufferReadyState = 0;
        state.nextBufferReadyUrl = '';
        state.swapping = false;
        state.ending = false;
        state.pendingHandoff = null;
        state._onEndedGate = false;
        state.swapStartedAt = 0;
        state._kcLatePrepAt = 0;
        state._kcWarmStarted = false;
        state.userPaused = false;
        state.cycleId = '';
        state.passId = 0;
        state.epoch = -1;
        state.stoppedEpoch = null;
        state.stoppedCycleId = '';
        state.handoffSettledToken = null;
        try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS0) {{}}
        teardownKeyCycleWatchers();
        if (detail) detail.textContent = 'Key cycling off';
        return;
      }}
      // Re-enable path: ensure durable watchers exist after an Off teardown.
      ensureKeyCycleWatchers();
      parentWin.__kcOnEnded = onEnded;
      // Accept any enable after Off (epoch was reset to -1). Reject only when
      // both sides are active and the command is strictly behind.
      if (
        cmd.epoch != null
        && Number(state.epoch) > -1
        && Number(cmd.epoch) < Number(state.epoch)
      ) {{
        try {{
          const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
          bag.push({{
            t: Date.now(), reason: 'epoch_reject',
            epoch: cmd.epoch, stateEpoch: state.epoch,
            reload: !!cmd.arrangementReload,
            cur: String(cmd.currentUrl || '').slice(-28),
            sound: String(cmd.sounding || ''),
          }});
          if (bag.length > 40) bag.shift();
        }} catch (eEp) {{}}
        return; // stale
      }}
      state.enabled = true;
      state.epoch = Number(cmd.epoch || 0);
      state.passToken = String(cmd.passToken || 'pass');
      if (cmd.cycleId) {{
        const neuCycle = String(cmd.cycleId);
        if (state.cycleId && state.cycleId !== neuCycle) {{
          clearFinalCompleted();  // a new cycle: the old one's end state is over
          // New Python cycle after Off/On — drop prior-cycle handoff identity so
          // acks are not rejected as stale_cycle while audio keeps advancing.
          state.passId = 0;
          state.pendingHandoff = null;
          state.swapping = false;
          state.ending = false;
          state._onEndedGate = false;
          state.handoffSettledToken = null;
          state._kcLatePrepAt = 0;
          try {{
            parentWin.__kcPendingPlayingAck = null;
            parentWin.__kcPendingPlayingAckQueue = [];
            parentWin.__kcAckLog = [];
            parentWin.__backingKeyCyclePassConsumed = null;
          }} catch (eNC) {{}}
          clearHandoffCookie();
        }}
        state.cycleId = neuCycle;
      }}
      // A natural handoff Python has not adopted yet: the page already plays the
      // next key, and a command Python built before it read that ack still names
      // the key the page left. Applied, it reloaded that take -- the music went
      // back a key for a second or two until the ack landed (and the console
      // with it). Hold such a command until Python lists the ack as consumed;
      // from then on its key is authoritative again (a refused handoff still
      // converges). Stop / Pause / an explicit Play are never held.
      try {{
        const nat = parentWin.__kcNaturalPending;
        if (nat && nat.key) {{
          const cmdS2 = String(cmd.sounding || '');
          const consumed = Array.isArray(cmd.consumedAckIds) ? cmd.consumedAckIds.map(String) : [];
          if (cmdS2 === nat.key || consumed.indexOf(String(nat.ackId)) >= 0 || (Date.now() - Number(nat.at || 0)) > 20000) {{
            parentWin.__kcNaturalPending = null;
          }} else if (cmdS2 && cmdS2 === nat.from && !cmd.hardStop && !cmd.paused && !cmd.forcePlay) {{
            try {{
              const bag = parentWin.__kcNavLog || (parentWin.__kcNavLog = []);
              bag.push({{ t: Date.now(), heldStaleCmd: cmdS2, playing: nat.key, ackId: nat.ackId, restart: !!cmd.restart }});
              if (bag.length > 60) parentWin.__kcNavLog = bag.slice(-60);
            }} catch (eHl) {{}}
            return;
          }}
        }}
      }} catch (eNat) {{}}
      if (cmd.passId != null && Number(cmd.passId) >= Number(state.passId || 0)) {{
        state.passId = Number(cmd.passId);
      }}
      // Keep a single authoritative playbar; Streamlit can leave prior HTML fragments.
      try {{
        if (Array.isArray(cmd.sequence) && cmd.sequence.length) {{
          syncPlaybarSequence(
            cmd.sequence,
            cmd.sounding || '',
            Array.isArray(cmd.displaySequence) ? cmd.displaySequence : null
          );
          try {{
            const bar = pruneStalePlaybars();
            if (bar && cmd.chartMode) bar.setAttribute('data-chart-mode', String(cmd.chartMode));
            if (bar && Array.isArray(cmd.displaySequence)) {{
              bar.setAttribute('data-display-seq', cmd.displaySequence.join(','));
            }}
          }} catch (eMode) {{}}
        }} else {{
          pruneStalePlaybars();
        }}
      }} catch (eBar) {{}}
      // Navigation in flight: a command Python built before it saw the newest
      // Previous / Next names an older key. It must not load, restart or
      // re-aim anything; Python republishes once it adopts the target.
      try {{
        const navG = parentWin.__kcNav;
        const navT = String((navG && navG.target) || '');
        const cmdS = String(cmd.sounding || '');
        // Converged once Python names the target, or has acknowledged the
        // navigation (ackedSwitchSeq) -- then its key is authoritative, even
        // one it refused. Until then an older key's command is stale.
        const pySawNav = !!(navG && navG.ackSeq && Number(cmd.ackedSwitchSeq || 0) >= Number(navG.ackSeq));
        if (navG && navT && !navG.settled && (cmdS === navT || pySawNav)) {{
          navG.settled = true;
          // Python saw the navigation and still names another key (it refused
          // or failed to adopt it). The switch silenced the old take for the
          // cold target, so a plain command left the session silent while the
          // transport played: play Python's key again instead.
          const tp = String((parentWin.__backingTransportState || {{}}).transport || 'playing');
          if (cmdS && cmdS !== navT && !cmd.hardStop && !cmd.paused && tp === 'playing') {{
            cmd = Object.assign({{}}, cmd, {{ resume: true }});
            try {{
              const bag = parentWin.__kcNavLog || (parentWin.__kcNavLog = []);
              bag.push({{ t: Date.now(), refusedTarget: navT, resumeKey: cmdS }});
            }} catch (eRl) {{}}
          }}
        }}
        if (!cmd.hardStop && typeof parentWin.__kcNavPending === 'function' && parentWin.__kcNavPending()) {{
          if (navT && cmdS && cmdS !== navT) {{
            try {{
              const bag = parentWin.__kcNavLog || (parentWin.__kcNavLog = []);
              bag.push({{ t: Date.now(), skippedCmd: cmdS, target: navT, restart: !!cmd.restart, acked: Number(cmd.ackedSwitchSeq || 0) }});
              if (bag.length > 60) parentWin.__kcNavLog = bag.slice(-60);
            }} catch (eNl) {{}}
            return;
          }}
        }}
      }} catch (eNavG) {{}}
      // A deliberate restart / Play starts the cycle again: the end state is over.
      if (cmd.restart || cmd.forcePlay) clearFinalCompleted();
      // Stop / Pause own the audible buffer. Explicit arrangement Play is
      // handled after needsReplace is known (below) so a sticky arrangement
      // URL cannot clear a later Stop. Resume/restart always win over paused.
      if ((cmd.hardStop || cmd.paused) && !cmd.resume && !cmd.restart && !cmd.forcePlay) {{
        try {{ noteCmdNeighbors(cmd); }} catch (eNote1) {{}}
        abortTransportPlayback({{ seekZero: false }});
        if (detail) detail.textContent = cmd.hardStop ? 'Stopped' : 'Paused';
        return;
      }}
      // The final key's take completed and the cycle ended on the page. A command of this cycle
      // that is not a deliberate restart -- the server still saying Running (its end confirmation
      // pending), a resume answer, a republish one key behind -- never starts a take again.
      if (finalTakeCompleted()) {{
        try {{
          const bagF = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
          bagF.push({{ t: Date.now(), reason: 'final_completed_kept', epoch: cmd.epoch,
            sounding: String(cmd.sounding || ''), resume: !!cmd.resume, autoplay: !!cmd.autoplay }});
          if (bagF.length > 40) bagF.shift();
        }} catch (eTrK) {{}}
        try {{
          ['kc-buf-0', 'kc-buf-1'].forEach((id) => {{
            const el = parentDoc.getElementById(id);
            if (el && !el.paused) el.pause();
          }});
        }} catch (eKp) {{}}
        try {{ syncVisibleTransport(); }} catch (eKv) {{}}
        return;
      }}
      // The server's answer to a Resume the page already made (the console's or the
      // Lead Sheet's press resumed the audio at once): it often arrives seconds later,
      // after the resumed take has finished and the cycle has moved on. Applying it then
      // reloaded the paused take -- the cycle stepped back (browser trace 2026-11-14:
      // Resume on Gm, the page went on to Cm, the answer 11 s later replayed Gm). While
      // the page is playing, has finished that take, is handing off, or holds another
      // take, the answer only refreshes the neighbours. A deliberate restart (Play,
      // Next / Previous) is not an answer and still applies.
      // Not when the page is waiting for exactly this key (Resume after a cold Previous / Next
      // left it to this answer, trace seqfix_5): the active element still holds the take that
      // was left, which read as "moved on" and kept the page silent while the server played.
      const awaitedE = kcPendingTake();
      const answersWait = !!(awaitedE && String(cmd.sounding || '').trim() === awaitedE.key);
      if (cmd.resume && !cmd.restart && !state.userPaused && !answersWait) {{
        const actE = activeAudio();
        const curE = String(cmd.currentUrl || '').trim();
        const srcE = actE ? String(actE.currentSrc || actE.src || '').trim() : '';
        const movedOn = !!(srcE && curE && !urlsMatch(actE, curE));
        if (actE && srcE && (!actE.paused || actE.ended || state.swapping || state.pendingHandoff || movedOn)) {{
          try {{ noteCmdNeighbors(cmd); }} catch (eNoteEcho) {{}}
          try {{
            const bagE = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
            bagE.push({{ t: Date.now(), reason: 'resume_answer_kept', epoch: cmd.epoch, sounding: String(cmd.sounding || ''),
              movedOn: movedOn, ended: !!actE.ended, playing: !actE.paused }});
            if (bagE.length > 40) bagE.shift();
          }} catch (eTrE) {{}}
          if (detail) detail.textContent = 'Resumed';
          return;
        }}
      }}
      if (cmd.restart || cmd.resume) {{
        cancelPendingPlays();
        state.userPaused = false;
        try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS) {{}}
        state.pendingHandoff = null;
        state.swapping = false;
        state.ending = false;
        state._onEndedGate = false;
        state.atFinalKey = false;
        const actR0 = activeAudio();
        const curR = String(cmd.currentUrl || '').trim();
        const sameUrl = !!(actR0 && curR && urlsMatch(actR0, curR));
        // Resume of the SAME pass: keep audible buffer if already playing that URL.
        // Restart (Manual Next / Play cycle restart) MUST load cmd.currentUrl at t=0
        // even when the prior key is still playing — otherwise labels say Fm while
        // Am audio keeps running (Fm→Am "skip" on the next natural end).
        if (cmd.resume && !cmd.restart && actR0 && !actR0.paused && sameUrl) {{
          try {{ actR0.muted = false; actR0.volume = 1; }} catch (eKeep) {{}}
          if (detail) detail.textContent = 'Resumed';
          try {{ noteCmdNeighbors(cmd); }} catch (eNoteKeep) {{}}
          return;
        }}
        const actR = actR0 || activeAudio();
        // A Resume never replays a take that has finished (play() on an ended element
        // restarts it from 0): the cycle goes on to the next key through the usual
        // end-of-take path. A deliberate restart still loads and plays from the start.
        try {{
          if (actR && cmd.resume && !cmd.restart && sameUrl && (actR.ended || (Number(actR.duration || 0) > 0
              && Number(actR.currentTime || 0) >= Number(actR.duration)))) {{
            if (typeof parentWin.__kcOnEnded === 'function') {{
              window.setTimeout(() => {{ try {{ parentWin.__kcOnEnded(); }} catch (eOe2) {{}} }}, 0);
            }}
            try {{
              const bagF = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
              bagF.push({{ t: Date.now(), reason: 'resume_finished_take_continues', epoch: cmd.epoch, sounding: String(cmd.sounding || '') }});
              if (bagF.length > 40) bagF.shift();
            }} catch (eTrF) {{}}
            if (detail) detail.textContent = 'Resumed';
            try {{ noteCmdNeighbors(cmd); }} catch (eNoteF) {{}}
            return;
          }}
        }} catch (eFin) {{}}
        if (actR) {{
          if (cmd.sounding) {{
            try {{ actR.setAttribute('data-kc-sounding', String(cmd.sounding)); }} catch (eSk) {{}}
            try {{ parentWin.__kcLastSounding = String(cmd.sounding); }} catch (eLs) {{}}
            try {{ syncHighlight(String(cmd.sounding)); }} catch (eSh) {{}}
          }}
          if (curR && (!String(actR.currentSrc || actR.src || '').trim() || !urlsMatch(actR, curR))) {{
            try {{
              actR.setAttribute('data-kc-url', curR);
              actR.preload = 'auto';
              actR.src = curR;
              state.playingUrl = curR;
              actR.load();
            }} catch (eSrcR) {{}}
          }} else if (curR) {{
            state.playingUrl = curR;
          }}
          if (cmd.restart || Number(actR.currentTime || 0) < 0.35 || !sameUrl) {{
            try {{ actR.currentTime = 0; }} catch (eSeek) {{}}
          }}
          const myGen = state.playGen;
          try {{ actR.muted = false; actR.volume = 1; }} catch (eUmR) {{}}
          const kick = () => {{
            if (!state.enabled || myGen !== state.playGen) return;
            try {{ actR.muted = false; actR.volume = 1; }} catch (eUm2) {{}}
            const p = actR.play();
            if (p && p.then) {{
              p.then(() => {{
                try {{ actR.muted = false; actR.volume = 1; }} catch (eU) {{}}
                try {{ parentWin.__kcLastResumeMs = Date.now(); }} catch (eMs) {{}}
              }}).catch(() => {{
                if (myGen !== state.playGen) return;
                try {{ actR.muted = true; }} catch (eM) {{}}
                const pm = actR.play();
                if (pm && pm.then) {{
                  pm.then(() => {{
                    try {{ actR.muted = false; actR.volume = 1; }} catch (eU2) {{}}
                    try {{ parentWin.__kcLastResumeMs = Date.now(); }} catch (eMs2) {{}}
                  }}).catch(() => {{}});
                }}
              }});
            }}
          }};
          if (actR.readyState >= 2) kick();
          else {{
            actR.addEventListener('canplay', kick, {{ once: true }});
            window.setTimeout(kick, 300);
            window.setTimeout(kick, 1200);
          }}
          try {{
            restartChordFollow(cmd.restart || !sameUrl ? 0 : Number(actR.currentTime || 0));
          }} catch (eRF) {{}}
          try {{
            const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
            bag.push({{
              t: Date.now(), reason: cmd.restart ? 'restart_load' : 'resume_kick',
              restart: !!cmd.restart, resume: !!cmd.resume,
              src: String(curR || '').slice(-28),
              sounding: String(cmd.sounding || ''),
              sameUrl: !!sameUrl,
              ready: Number(actR.readyState || 0),
              paused: !!actR.paused,
            }});
            if (bag.length > 40) bag.shift();
          }} catch (eTrR) {{}}
        }}
        if (detail) detail.textContent = cmd.restart ? 'Restarting…' : 'Resumed';
        try {{ noteCmdNeighbors(cmd); }} catch (eNoteR) {{}}
        return;
      }}
      // Mid-handoff: never remount/restart the active buffer — only refresh
      // prefetch fields and honor an explicit pause. Never regress the
      // already-promoted next/following/ahead queue (Python often still
      // carries the key we just flipped to as nextUrl, which was wiping Bb
      // and blocking warm-arm for the third natural transition).
      if ((state.swapping || state.pendingHandoff) && !cmd.paused && !cmd.hardStop && !cmd.restart) {{
        try {{
          const liveKey = String(
            parentWin.__kcLastSounding
            || (state.pendingHandoff && state.pendingHandoff.playingKey)
            || ''
          ).trim();
          const cmdNextKey = String(cmd.nextSounding || '').trim();
          const cmdFollowKey = String(cmd.followingSounding || '').trim();
          const cmdAheadKey = String(cmd.aheadSounding || '').trim();
          const curNextKey = String(state.nextSounding || '').trim();
          const curFollowKey = String(state.followingSounding || '').trim();
          // Accept next only when it advances past the live key and does not
          // clobber a newer browser-promoted next.
          if (cmd.nextUrl && cmdNextKey && cmdNextKey !== liveKey) {{
            if (!curNextKey || curNextKey === liveKey || curNextKey === cmdNextKey) {{
              state.nextUrl = String(cmd.nextUrl || '');
              state.nextSounding = cmdNextKey;
              if (cmd.nextChartHtml) state.nextChartHtml = String(cmd.nextChartHtml);
            }}
          }}
          if (cmd.followingUrl && cmdFollowKey
              && cmdFollowKey !== liveKey && cmdFollowKey !== cmdNextKey) {{
            if (!curFollowKey || curFollowKey === curNextKey || curFollowKey === cmdFollowKey) {{
              state.followingUrl = String(cmd.followingUrl || '');
              state.followingSounding = cmdFollowKey;
              if (cmd.followingChartHtml) state.followingChartHtml = String(cmd.followingChartHtml);
            }}
          }}
          if (cmd.aheadUrl && cmdAheadKey
              && cmdAheadKey !== liveKey
              && cmdAheadKey !== cmdNextKey
              && cmdAheadKey !== cmdFollowKey) {{
            state.aheadUrl = String(cmd.aheadUrl || '');
            state.aheadSounding = cmdAheadKey;
            if (cmd.aheadChartHtml) state.aheadChartHtml = String(cmd.aheadChartHtml);
          }}
          // Keep idle decode armed for the promoted next so warm can still fire.
          try {{
            const idleEl = idleAudio();
            if (idleEl && state.nextUrl
                && !urlsMatch(idleEl, state.nextUrl)
                && !(activeAudio() && urlsMatch(activeAudio(), state.nextUrl))) {{
              armIdleFromUrl(idleEl, state.nextUrl, state.nextSounding, 'next');
              state._kcWarmStarted = false;
            }}
          }} catch (eArmMid) {{}}
        }} catch (eH) {{}}
        return;
      }}
      const cur = String(cmd.currentUrl || '');
      const noteApply = (reason, extra) => {{
        try {{
          const row = {{
            t: Date.now(),
            reason: reason,
            epoch: cmd.epoch,
            reload: !!cmd.arrangementReload,
            cur: cur.slice(-28),
            actUrl: act ? String(act.getAttribute('data-kc-url') || '').slice(-28) : '',
            actSrc: act ? String(act.currentSrc || '').slice(-28) : '',
            dur: (act && isFinite(act.duration)) ? Math.round(act.duration * 10) / 10 : 0,
            sound: String(cmd.sounding || ''),
          }};
          if (extra) Object.assign(row, extra);
          const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
          bag.push(row);
          if (bag.length > 40) bag.shift();
        }} catch (eN) {{}}
      }};
      const nxt = String(cmd.nextUrl || '');
      const follow = String(cmd.followingUrl || '');
      const ahead = String(cmd.aheadUrl || '');
      const act = activeAudio();
      const idle = idleAudio();
      // Capture armed next BEFORE cmd overwrites it — Manual Next sets
      // sounding=priorArmedNext while nextSounding advances to +2.
      const priorArmedNext = String(state.nextSounding || '').trim();
      try {{
        parentWin.__kcUrlToKey = parentWin.__kcUrlToKey || {{}};
        if (cur && cmd.sounding) parentWin.__kcUrlToKey[cur] = String(cmd.sounding);
        if (nxt && cmd.nextSounding) parentWin.__kcUrlToKey[nxt] = String(cmd.nextSounding);
        if (follow && cmd.followingSounding) parentWin.__kcUrlToKey[follow] = String(cmd.followingSounding);
        if (ahead && cmd.aheadSounding) parentWin.__kcUrlToKey[ahead] = String(cmd.aheadSounding);
        const prev = String(cmd.prevUrl || '');
        if (prev && cmd.prevSounding) {{
          parentWin.__kcUrlToKey[prev] = String(cmd.prevSounding);
          state.prevUrl = prev;
          state.prevSounding = String(cmd.prevSounding || '');
          if (cmd.prevChartHtml) {{
            parentWin.__kcChartByKey = parentWin.__kcChartByKey || {{}};
            parentWin.__kcChartByKey[String(cmd.prevSounding)] = String(cmd.prevChartHtml);
          }}
        }}
      }} catch (e) {{}}
      if (nxt) {{
        // Never point next at the URL already sounding after a seamless flip.
        if (!(act && urlsMatch(act, nxt)) && state.playingUrl !== nxt) {{
          state.nextUrl = nxt;
          if (cmd.nextSounding) state.nextSounding = String(cmd.nextSounding || '');
          if (cmd.nextChartHtml) state.nextChartHtml = String(cmd.nextChartHtml);
          if (Array.isArray(cmd.nextFollowTimeline) && cmd.nextFollowTimeline.length) {{
            state.nextFollowTimeline = cmd.nextFollowTimeline;
            state.nextFollowTimelineKey = String(cmd.nextSounding || '').trim();
            try {{
              parentWin.__kcTimelineByKey = parentWin.__kcTimelineByKey || {{}};
              parentWin.__kcTimelineByKey[String(cmd.nextSounding || '')] = cmd.nextFollowTimeline;
            }} catch (eNT) {{}}
            try {{
              if (
                cmd.nextDisplayProjection
                && typeof cmd.nextDisplayProjection === 'object'
                && String(cmd.nextDisplayProjection.sounding || '') === String(cmd.nextSounding || '')
              ) {{
                parentWin.__kcDisplayProjByKey = parentWin.__kcDisplayProjByKey || {{}};
                parentWin.__kcDisplayProjByKey[String(cmd.nextSounding || '')] =
                  cmd.nextDisplayProjection;
              }}
            }} catch (eNP) {{}}
          }}
        }}
      }} else if (cmd.nextSounding) {{
        if (cmd.nextSounding !== String(parentWin.__kcLastSounding || '')) {{
          state.nextSounding = String(cmd.nextSounding || '');
          if (cmd.nextChartHtml) state.nextChartHtml = String(cmd.nextChartHtml);
        }}
      }}
      if (follow) {{
        if (follow !== state.nextUrl && !(act && urlsMatch(act, follow))) {{
          state.followingUrl = follow;
          if (cmd.followingSounding) state.followingSounding = String(cmd.followingSounding || '');
          if (cmd.followingChartHtml) state.followingChartHtml = String(cmd.followingChartHtml || '');
        }}
      }} else if (cmd.followingSounding) {{
        if (cmd.followingSounding !== state.nextSounding) {{
          state.followingSounding = String(cmd.followingSounding || '');
          if (cmd.followingChartHtml) state.followingChartHtml = String(cmd.followingChartHtml || '');
        }}
      }}
      if (ahead) {{
        if (
          ahead !== state.nextUrl
          && ahead !== state.followingUrl
          && !(act && urlsMatch(act, ahead))
        ) {{
          state.aheadUrl = ahead;
          if (cmd.aheadSounding) state.aheadSounding = String(cmd.aheadSounding || '');
          if (cmd.aheadChartHtml) state.aheadChartHtml = String(cmd.aheadChartHtml || '');
        }}
      }} else if (cmd.aheadSounding) {{
        if (
          cmd.aheadSounding !== state.nextSounding
          && cmd.aheadSounding !== state.followingSounding
        ) {{
          state.aheadSounding = String(cmd.aheadSounding || '');
          if (cmd.aheadChartHtml) state.aheadChartHtml = String(cmd.aheadChartHtml || '');
        }}
      }}
      try {{ ensureNeighborDecode(); }} catch (ePrep) {{}}
      // If Streamlit wiped and recreated empty <audio> nodes, restore from state.
      try {{
        if (state.enabled && act && state.playingUrl && !act.getAttribute('data-kc-url')) {{
          act.setAttribute('data-kc-url', state.playingUrl);
          act.preload = 'auto';
          act.src = state.playingUrl;
          try {{ act.load(); }} catch (e2) {{}}
          if (!cmd.paused) {{
            const p = act.play();
            if (p && p.catch) p.catch(() => {{}});
          }}
        }}
        if (state.enabled && idle && state.nextUrl && !idle.getAttribute('data-kc-url')) {{
          armIdleFromUrl(idle, state.nextUrl, state.nextSounding, 'next');
        }}
      }} catch (e) {{}}
      // alreadyPlaying requires the live element to hold cur — not merely
      // state.playingUrl (sticky arrangement could set playingUrl early while
      // act still has the prior BPM/feel WAV, which rejected set_src).
      let alreadyPlaying = !!(cur && act && urlsMatch(act, cur));
      // Prefer live element URL over stale playingUrl during an in-flight handoff.
      if (cur && act && urlsMatch(act, cur)) {{
        state.playingUrl = cur;
      }}
      // Live seamless handoff owns the active buffer until Python's currentUrl
      // catches up. Prefetch fragment cmds often still carry the previous key.
      // Manual Next/Prev intentionally moves Python ahead to nextSounding — allow that.
      // Same-key arrangement replace (new BPM/feel/scope file) is NOT a handoff.
      let liveHandoff = false;
      let browserSounding = '';
      // Declared outside the try below: it is read after it (needsReplace). As a const inside,
      // every command for another take than the page's (a server one confirmation behind) threw
      // a ReferenceError here and the rest of the command was never applied.
      let sameKeyNewFile = false;
      try {{
        const actUrl = act ? (act.getAttribute('data-kc-url') || '') : '';
        browserSounding = act
          ? String(act.getAttribute('data-kc-sounding') || parentWin.__kcLastSounding || '').trim()
          : String(parentWin.__kcLastSounding || '').trim();
        const cmdSounding = String(cmd.sounding || '').trim();
        const armedNext = String(state.nextSounding || '').trim();
        // Manual Next: cmd.sounding was the prior armed next (before this cmd
        // advanced nextSounding to +2). Also accept sequence-expected next.
        const expectFromBrowser = expectedNextInSequence(browserSounding);
        const intentionalAdvance = !!(
          cmd.restart
          || cmd.forcePlay
          || (cmdSounding && priorArmedNext && cmdSounding === priorArmedNext)
          || (cmdSounding && expectFromBrowser && cmdSounding === expectFromBrowser)
        );
        const pythonToArmedNext = !!(
          intentionalAdvance
          || (cmdSounding && armedNext && cmdSounding === armedNext)
        );
        const pythonMatchesBrowser = !!(
          cmdSounding && browserSounding && cmdSounding === browserSounding
        );
        sameKeyNewFile = !!(
          pythonMatchesBrowser
          && cur
          && act
          && !urlsMatch(act, cur)
        );
        // In-flight seamless swap must own the active buffer — a stale Python
        // currentUrl must not remount over the key we just flipped to.
        // Do NOT treat Manual Next (Python ahead by one) as stale.
        liveHandoff = !!(
          act
          && state.enabled
          && !pythonToArmedNext
          && !sameKeyNewFile
          && (
            state.swapping
            || state.pendingHandoff
            || state._onEndedGate
            || (
              state.swapStartedAt
              && (performance.now() - Number(state.swapStartedAt)) < 12000
              && Number(state.passId || 0) > 0
              && !pythonMatchesBrowser
            )
            || (
              browserSounding
              && cmdSounding
              && browserSounding !== cmdSounding
              && cmdSounding !== armedNext
              && cmdSounding !== priorArmedNext
              && cmdSounding !== String(state.followingSounding || '').trim()
              && (urlsMatch(act, state.playingUrl) || !!actUrl)
            )
            || (
              state.playingUrl
              && cur
              && state.playingUrl !== cur
              && !urlsMatch(act, cur)
              && (urlsMatch(act, state.playingUrl) || actUrl === state.playingUrl)
              && !pythonMatchesBrowser
            )
          )
        );
        if (intentionalAdvance) liveHandoff = false;
      }} catch (e) {{ liveHandoff = false; }}
      // Lagging Python cmds must not rewind display projection to the prior
      // sounding while the browser already owns the next audible key.
      try {{
        if (
          liveHandoff
          && browserSounding
          && cmd.sounding
          && browserSounding !== String(cmd.sounding || '').trim()
        ) {{
          const committed = parentWin.__kcLastCmdCommitted || null;
          const cached = parentWin.__kcDisplayProjByKey
            && parentWin.__kcDisplayProjByKey[browserSounding];
          const base = (committed && String(committed.sounding || '') === browserSounding)
            ? committed
            : cmd;
          if (cached && typeof cached === 'object') {{
            parentWin.__kcLastCmd = Object.assign({{}}, base, {{
              sounding: browserSounding,
              readingKey: cached.readingKey || '',
              displaySemitones: Number(cached.displaySemitones || 0),
              displaySequence: Array.isArray(cached.displaySequence)
                ? cached.displaySequence
                : (base.displaySequence || []),
              displayProjectionId: cached.displayProjectionId || '',
              followTimelineSpace: cached.followTimelineSpace || 'concert',
              followTimeline: Array.isArray(cached.followTimeline) && cached.followTimeline.length
                ? cached.followTimeline
                : (parentWin.__kcTimelineByKey && parentWin.__kcTimelineByKey[browserSounding])
                  || base.followTimeline
                  || [],
              displayFollowTimeline: Array.isArray(cached.displayFollowTimeline)
                ? cached.displayFollowTimeline
                : (base.displayFollowTimeline || []),
            }});
          }} else if (committed && String(committed.sounding || '') === browserSounding) {{
            parentWin.__kcLastCmd = committed;
          }}
        }} else if (cmd.sounding) {{
          parentWin.__kcLastCmdCommitted = cmd;
        }}
      }} catch (eLag) {{}}
      // Final-key latch: only when the audible buffer is the sequence last.
      // Lagging Python atFinalKey must not clear nextUrl under an earlier key.
      try {{
        const seq = Array.isArray(cmd.sequence) ? cmd.sequence : (state.sequence || []);
        const last = seq.length ? String(seq[seq.length - 1] || '').trim() : '';
        const cmdKey = String(cmd.sounding || '').trim();
        if (cmd.restart || cmd.forcePlay || (cmd.resume && !cmd.paused)) {{
          if (!(last && cmdKey && cmdKey === last)) state.atFinalKey = false;
        }}
        // A deliberate restart / forcePlay to another key replaces the take that is sounding, so
        // that take's key is not where the cycle is (it re-latched the final key after the end, and
        // the new start's first take then ended the cycle). Resume keeps the latch: there the
        // browser can be on the final key while the server is one behind.
        const replacingSounding = !!((cmd.restart || cmd.forcePlay) && cmdKey && last && cmdKey !== last);
        if (!replacingSounding && last && browserSounding && browserSounding === last) {{
          state.atFinalKey = true;
          const first = seq.length ? String(seq[0] || '').trim() : '';
          const ns = String(state.nextSounding || cmd.nextSounding || '').trim();
          if (!ns || (first && ns === first)) {{
            state.nextUrl = '';
            state.nextSounding = '';
            state.followingUrl = '';
            state.aheadUrl = '';
          }}
        }} else if (browserSounding && last && browserSounding !== last) {{
          state.atFinalKey = false;
        }} else if (cmd.atFinalKey && cmdKey && browserSounding && cmdKey === browserSounding) {{
          state.atFinalKey = true;
        }}
      }} catch (eFinCmd) {{}}
      noteApply('decide', {{
        live: !!liveHandoff,
        already: !!alreadyPlaying,
        browser: String(browserSounding || ''),
      }});
      // Explicit Play (BPM / feel / scope / loops) publishes a new file at the
      // current cycle key. That is not an automatic handoff, even when a later
      // command no longer carries the one-shot reload flag.
      const arrangeUrl = String(cmd.arrangementUrl || '');
      const forceArr = !!(cmd.forceArrangementReplace || cmd.arrangementReload);
      const elementMismatch = !!(act && cur && !urlsMatch(act, cur));
      const sameKey = !!(
        String(cmd.sounding || '').trim()
        && String(cmd.sounding || '').trim() === String(browserSounding || '').trim()
      );
      const needsReplace = !!(
        elementMismatch
        && (
          forceArr
          || sameKeyNewFile
          || cmd.restart
          || (arrangeUrl && (arrangeUrl === cur || !urlsMatch(act, arrangeUrl)))
          || (cmd.forcePlay && cmd.autoplay)
          || (cmd.autoplay && sameKey)
        )
      );
      if (needsReplace) {{
        noteApply('replace');
        liveHandoff = false;
        // Sticky arrangement may have set state.playingUrl to the new URL before
        // the active element has loaded it — do not treat that as alreadyPlaying
        // for chart/highlight (would skip applyLeadSheetHtml below).
        alreadyPlaying = !!(cur && act && urlsMatch(act, cur));
        state.swapping = false;
        state.pendingHandoff = null;
        state.ending = false;
        state._onEndedGate = false;
        state.forceFromStart = true;
        // Block stale onended/seamless swaps from clearing the buffer we are
        // about to load (BPM/feel/scope Play replace). Cleared after a real
        // mid-pass dwell or natural near-end of the new arrangement.
        try {{ state.arrangementGuardUntil = kcNow() + 28000; }} catch (eAG) {{
          state.arrangementGuardUntil = Date.now() + 28000;
        }}
        // New arrangement clears Stop hold so set_src can run — unless this
        // command is itself a Pause/Stop remount (cmd.paused). Clearing pause
        // here previously undid an in-flight Pause click.
        if (!(cmd.paused || cmd.hardStop)) {{
          state.userPaused = false;
          try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eAR) {{}}
        }}
        state.nextUrl = '';
        state.followingUrl = '';
        state.aheadUrl = '';
        state.prevUrl = '';
        try {{
          const idleR = idleAudio();
          if (idleR) {{
            idleR.pause();
            idleR.removeAttribute('src');
            idleR.removeAttribute('data-kc-url');
            idleR.load();
          }}
        }} catch (eIdle) {{}}
        // Preserve audible follow timeline on the parent (highlight authority).
        // Chart HTML still requires leadSheetOpen.
        try {{
          adoptCmdFollowTimeline(cmd, String(cmd.sounding || ''));
          if (cmd.leadSheetOpen) {{
            if (cmd.currentChartHtml) {{
              state.currentChartHtml = String(cmd.currentChartHtml);
              applyChartHtml(state.currentChartHtml, String(cmd.sounding || ''));
              applyLeadSheetHtml(String(cmd.currentChartHtml), String(cmd.sounding || ''));
            }}
            restartChordFollow(0);
          }} else {{
            restartChordFollow(0);
          }}
        }} catch (eRepLS) {{}}
        // User Pause/Stop while a replacement is pending: still install the new
        // arrangement (src + timeline) then hold paused at the start — do not
        // return before set_src (that left empty/stale buffers).
        if ((cmd.paused || cmd.hardStop) && !cmd.resume && !cmd.restart && !cmd.forcePlay) {{
          try {{ noteCmdNeighbors(cmd); }} catch (eNoteP) {{}}
          if (cur && act && !urlsMatch(act, cur)) {{
            noteApply('set_src_paused_replace');
            cancelPendingPlays();
            act.setAttribute('data-kc-url', cur);
            act.preload = 'auto';
            act.src = cur;
            state.playingUrl = cur;
            try {{ act.load(); }} catch (eLoadP) {{}}
            try {{ act.currentTime = 0; }} catch (eSeekP) {{}}
            state.forceFromStart = false;
          }}
          abortTransportPlayback({{ seekZero: false }});
          if (detail) detail.textContent = cmd.hardStop ? 'Stopped' : 'Paused';
          return;
        }}
      }} else {{
        // Stop hold: only after we know this is not a buffer replace.
        let storedHold = false;
        try {{ storedHold = parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eHold) {{}}
        if ((state.userPaused || storedHold || cmd.paused) && !cmd.resume && !cmd.restart && !cmd.forcePlay) {{
          try {{
            const bag = parentWin.__kcApplyTrace || (parentWin.__kcApplyTrace = []);
            bag.push({{
              t: Date.now(), reason: 'pause_hold',
              reload: !!cmd.arrangementReload, force: !!cmd.forcePlay,
              auto: !!cmd.autoplay, epoch: cmd.epoch,
              displayReproject: !!cmd.displayReproject,
            }});
            if (bag.length > 40) bag.shift();
          }} catch (eHoldTr) {{}}
          try {{ noteCmdNeighbors(cmd); }} catch (eNote2) {{}}
          // Held/Paused must still accept Written/Shape display remounts —
          // otherwise mid-cycle chart mode stays stuck on concert identity.
          if (cmd.displayReproject) {{
            try {{
              syncPlaybarSequence(
                Array.isArray(cmd.sequence) ? cmd.sequence : [],
                cmd.sounding || state.sounding || '',
                Array.isArray(cmd.displaySequence) ? cmd.displaySequence : null
              );
            }} catch (eDispSeqP) {{}}
            try {{
              const curP = parentWin.__kcLastCmd || cmd;
              parentWin.__kcLastCmd = Object.assign({{}}, curP, {{
                sounding: cmd.sounding || curP.sounding || '',
                readingKey: cmd.readingKey || '',
                displaySemitones: Number(cmd.displaySemitones || 0),
                displaySequence: Array.isArray(cmd.displaySequence)
                  ? cmd.displaySequence
                  : (curP.displaySequence || []),
                displayProjectionId: cmd.displayProjectionId || '',
                followTimelineSpace: cmd.followTimelineSpace || 'concert',
                followTimeline: Array.isArray(cmd.followTimeline) && cmd.followTimeline.length
                  ? cmd.followTimeline
                  : (curP.followTimeline || []),
                displayFollowTimeline: Array.isArray(cmd.displayFollowTimeline)
                  ? cmd.displayFollowTimeline
                  : [],
                chartMode: cmd.chartMode || curP.chartMode || '',
                displayReproject: true,
              }});
              parentWin.__kcLastCmdCommitted = parentWin.__kcLastCmd;
              const nP = Number(cmd.displayCmdNonce || 0);
              if (nP >= Number(parentWin.__kcDisplayCmdNonce || 0)) {{
                parentWin.__kcDisplayCmdNonce = nP;
              }}
              const skP = String(cmd.sounding || '').trim();
              if (skP) {{
                parentWin.__kcDisplayProjByKey = parentWin.__kcDisplayProjByKey || {{}};
                parentWin.__kcDisplayProjByKey[skP] = {{
                  sounding: skP,
                  readingKey: cmd.readingKey || '',
                  displaySemitones: Number(cmd.displaySemitones || 0),
                  displaySequence: Array.isArray(cmd.displaySequence) ? cmd.displaySequence : [],
                  displayProjectionId: cmd.displayProjectionId || '',
                  followTimelineSpace: cmd.followTimelineSpace || 'concert',
                  chartMode: cmd.chartMode || '',
                  sequence: Array.isArray(cmd.sequence) ? cmd.sequence : [],
                }};
              }}
            }} catch (eDispIdP) {{}}
            if (cmd.currentChartHtml) {{
              try {{
                state.currentChartHtml = String(cmd.currentChartHtml);
                applyChartHtml(state.currentChartHtml, String(cmd.sounding || ''));
                if (cmd.leadSheetOpen) {{
                  applyLeadSheetHtml(String(cmd.currentChartHtml), String(cmd.sounding || ''));
                }}
              }} catch (eDispChartP) {{}}
            }}
          }}
          abortTransportPlayback({{ seekZero: false }});
          if (detail) detail.textContent = 'Paused';
          return;
        }}
      }}
      if (
        cmd.forcePlay
        && cmd.autoplay
        && !cmd.paused
        && Number(cmd.epoch || 0) !== Number(state.honoredForceEpoch)
      ) {{
        state.honoredForceEpoch = Number(cmd.epoch || 0);
        state.userPaused = false;
        try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eFP) {{}}
      }}
      try {{
        parentWin.__kcChartByKey = parentWin.__kcChartByKey || {{}};
        try {{
          if (cmd.sounding && cmd.currentChartHtml)
            parentWin.__kcChartByKey[String(cmd.sounding)] = String(cmd.currentChartHtml);
          if (cmd.nextSounding && cmd.nextChartHtml)
            parentWin.__kcChartByKey[String(cmd.nextSounding)] = String(cmd.nextChartHtml);
          if (cmd.followingSounding && cmd.followingChartHtml)
            parentWin.__kcChartByKey[String(cmd.followingSounding)] = String(cmd.followingChartHtml);
          if (cmd.aheadSounding && cmd.aheadChartHtml)
            parentWin.__kcChartByKey[String(cmd.aheadSounding)] = String(cmd.aheadChartHtml);
          if (cmd.prevSounding && cmd.prevChartHtml)
            parentWin.__kcChartByKey[String(cmd.prevSounding)] = String(cmd.prevChartHtml);
        }} catch (eMap) {{}}
        // Always remove the wrong parent host; real sheet is live-follow iframe.
        teardownLeadSheetHost();
        // Adopt the audible follow timeline onto the parent even when
        // leadSheetOpen is false — parent __kcFollowTimeline is the highlight
        // authority (kcFollowTimeline / dual-buffer watch). Gating adopt on the
        // sheet flag left cmd.followTimeline populated while parent stayed [].
        if (!liveHandoff) {{
          try {{
            adoptCmdFollowTimeline(
              cmd,
              String(browserSounding || cmd.sounding || '')
            );
          }} catch (eAdopt) {{}}
        }}
        if (cmd.leadSheetOpen) {{
          // If a pending chart arrived before the iframe mounted, apply now.
          try {{
            const pending = parentWin.__kcPendingLeadSheetHtml;
            const pkey = parentWin.__kcPendingLeadSheetKey || cmd.sounding;
            if (pending) applyLeadSheetHtml(String(pending), String(pkey || ''));
          }} catch (ePend) {{}}
          try {{
            const act = activeAudio();
            restartChordFollow(act ? Number(act.currentTime || 0) : 0);
            parentDoc.querySelectorAll('iframe').forEach((frame) => {{
              try {{
                const win = frame.contentWindow;
                if (win && typeof win.__kcRestartChordFollow === 'function') {{
                  win.__kcRestartChordFollow(act ? Number(act.currentTime || 0) : 0);
                }}
              }} catch (eI) {{}}
            }});
          }} catch (eRF) {{}}
        }} else {{
          // Sheet flag may lag UI; still drive parent highlight from the
          // adopted timeline while audio is playing.
          try {{
            const act = activeAudio();
            if (act && !act.paused) restartChordFollow(Number(act.currentTime || 0));
          }} catch (eRF2) {{}}
        }}
      }} catch (eLS0) {{}}
      // Do not push chart/highlight from Python when audio is already on this URL
      // or when a seamless handoff owns the live buffer. Browser confirmed key wins.
      // Exception: display-mode reproject (written/shape) refreshes strip + sheet
      // in place without touching audio identity.
      if (cmd.displayReproject) {{
        try {{
          syncPlaybarSequence(
            Array.isArray(cmd.sequence) ? cmd.sequence : [],
            cmd.sounding || state.sounding || '',
            Array.isArray(cmd.displaySequence) ? cmd.displaySequence : null
          );
        }} catch (eDispSeq) {{}}
        // Force projection identity onto the live cmd — a lagging handoff
        // cache must not keep Written/Shape semis after mode-off.
        try {{
          const cur = parentWin.__kcLastCmd || cmd;
          parentWin.__kcLastCmd = Object.assign({{}}, cur, {{
            sounding: cmd.sounding || cur.sounding || '',
            readingKey: cmd.readingKey || '',
            displaySemitones: Number(cmd.displaySemitones || 0),
            displaySequence: Array.isArray(cmd.displaySequence)
              ? cmd.displaySequence
              : (cur.displaySequence || []),
            displayProjectionId: cmd.displayProjectionId || '',
            followTimelineSpace: cmd.followTimelineSpace || 'concert',
            followTimeline: Array.isArray(cmd.followTimeline) && cmd.followTimeline.length
              ? cmd.followTimeline
              : (cur.followTimeline || []),
            displayFollowTimeline: Array.isArray(cmd.displayFollowTimeline)
              ? cmd.displayFollowTimeline
              : [],
            chartMode: cmd.chartMode || cur.chartMode || '',
            displayReproject: true,
          }});
          parentWin.__kcLastCmdCommitted = parentWin.__kcLastCmd;
          try {{
            const n = Number(cmd.displayCmdNonce || 0);
            if (n >= Number(parentWin.__kcDisplayCmdNonce || 0)) {{
              parentWin.__kcDisplayCmdNonce = n;
            }}
          }} catch (eN) {{}}
          const sk = String(cmd.sounding || '').trim();
          if (sk) {{
            parentWin.__kcDisplayProjByKey = parentWin.__kcDisplayProjByKey || {{}};
            parentWin.__kcDisplayProjByKey[sk] = {{
              sounding: sk,
              readingKey: cmd.readingKey || '',
              displaySemitones: Number(cmd.displaySemitones || 0),
              displaySequence: Array.isArray(cmd.displaySequence) ? cmd.displaySequence : [],
              displayProjectionId: cmd.displayProjectionId || '',
              followTimelineSpace: cmd.followTimelineSpace || 'concert',
              chartMode: cmd.chartMode || '',
              sequence: Array.isArray(cmd.sequence) ? cmd.sequence : [],
            }};
          }}
        }} catch (eDispId) {{}}
        if (cmd.currentChartHtml) {{
          state.currentChartHtml = String(cmd.currentChartHtml);
          applyChartHtml(state.currentChartHtml, String(cmd.sounding || ''));
          try {{
            if (cmd.leadSheetOpen) {{
              applyLeadSheetHtml(String(cmd.currentChartHtml), String(cmd.sounding || ''));
            }}
          }} catch (eDispLS) {{}}
        }}
        try {{
          const actPos = activeAudio();
          if (cmd.leadSheetOpen && actPos) {{
            adoptCmdFollowTimeline(cmd, String(cmd.sounding || browserSounding || ''));
            restartChordFollow(Number(actPos.currentTime || 0));
          }}
        }} catch (eDispCF) {{}}
      }}
      if (!alreadyPlaying && !liveHandoff) {{
        if (cmd.currentChartHtml) {{
          state.currentChartHtml = String(cmd.currentChartHtml);
          applyChartHtml(state.currentChartHtml, String(cmd.sounding || ''));
        }}
        try {{
          teardownLeadSheetHost();
          if (cmd.leadSheetOpen) {{
            adoptCmdFollowTimeline(cmd, String(cmd.sounding || browserSounding || ''));
            if (cmd.currentChartHtml) {{
              applyLeadSheetHtml(String(cmd.currentChartHtml), String(cmd.sounding || ''));
            }}
            restartChordFollow(0);
          }}
        }} catch (eLS) {{}}
        try {{
          parentWin.__kcWriteTrace = parentWin.__kcWriteTrace || [];
          parentWin.__kcWriteTrace.push({{
            t: performance.now(),
            trigger: 'applyCmd_sounding',
            old: String(parentWin.__kcLastSounding || ''),
            new: String(cmd.sounding || ''),
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            audioId: act ? act.id : '',
            liveHandoff: false,
          }});
        }} catch (eW) {{}}
        parentWin.__kcLastSounding = String(cmd.sounding || '');
        syncHighlight(String(cmd.sounding || ''));
        if (act && cmd.sounding) act.setAttribute('data-kc-sounding', String(cmd.sounding));
      }} else if (cmd.nextChartHtml) {{
        state.nextChartHtml = String(cmd.nextChartHtml);
      }} else if (liveHandoff) {{
        try {{
          parentWin.__kcWriteTrace = parentWin.__kcWriteTrace || [];
          parentWin.__kcWriteTrace.push({{
            t: performance.now(),
            trigger: 'applyCmd_reject_stale_python',
            old: String(parentWin.__kcLastSounding || ''),
            new: String(cmd.sounding || ''),
            browser: browserSounding,
            cycleId: String(state.cycleId || ''),
            passId: Number(state.passId || 0),
            audioId: act ? act.id : '',
          }});
        }} catch (eR) {{}}
      }}
      // The audible element must carry the key that is actually playing.
      // Switch/proof logic reads data-kc-sounding; an empty attribute made
      // every Next look like a miss and retargeted prefetch before decode.
      if (act && !liveHandoff && cmd.sounding && (alreadyPlaying || urlsMatch(act, cur))) {{
        act.setAttribute('data-kc-sounding', String(cmd.sounding));
        if (!parentWin.__kcLastSounding) parentWin.__kcLastSounding = String(cmd.sounding);
      }} else if (act && !String(act.getAttribute('data-kc-sounding') || '').trim()) {{
        const stamped = String(parentWin.__kcLastSounding || '').trim();
        if (stamped) act.setAttribute('data-kc-sounding', stamped);
      }}
      if (detail) {{
        detail.textContent = !cur
          ? 'Waiting for audio…'
          : ((state.nextUrl || nxt) ? 'Next key preloaded' : 'Preparing next key…');
      }}
      const refreshIdleOnly = () => {{
        if (!nxt || !idle) {{
          // Without a next URL the idle buffer still holds an older take: label
          // it only when that take is the next key's.
          if (idle && state.nextSounding && kcTakeIsKey(idle, state.nextSounding)) {{
            idle.setAttribute('data-kc-sounding', state.nextSounding);
          }}
          return;
        }}
        // Never clobber idle with the URL already sounding on active.
        if (urlsMatch(act, nxt) || (state.playingUrl && state.playingUrl === nxt)) return;
        // After seamless promote, idle already holds +2; ignore stale Python +1.
        try {{
          const idleUrl = idle.getAttribute('data-kc-url') || '';
          if (
            state.nextUrl
            && idleUrl
            && idleUrl === state.nextUrl
            && nxt !== state.nextUrl
          ) {{
            return;
          }}
        }} catch (e) {{}}
        // Always (re)arm when URL differs OR idle has no src yet (nextReady=0).
        const idleSrc = idle.getAttribute('src') || idle.src || '';
        if (idle.getAttribute('data-kc-url') !== nxt || !idleSrc) {{
          armIdleFromUrl(idle, nxt, state.nextSounding, 'next');
        }} else if (state.nextSounding) {{
          idle.setAttribute('data-kc-sounding', state.nextSounding);
          markBufferReady(idle, 'next');
        }}
      }};
      // Already sounding this URL (seamless handoff) — only refresh next buffer / pause.
      if ((alreadyPlaying || liveHandoff) && !needsReplace) {{
        noteApply('reject_handoff', {{live: !!liveHandoff, already: !!alreadyPlaying}});
        if (alreadyPlaying) state.playingUrl = cur;
        refreshIdleOnly();
        if (cmd.paused) {{
          cancelPendingPlays();
          state.userPaused = true;
          try {{ parentWin.sessionStorage.setItem('kc_user_paused', '1'); }} catch (eSS) {{}}
          try {{ if (act) act.pause(); }} catch (e) {{}}
          try {{
            const a0 = parentDoc.getElementById('kc-buf-0');
            const a1 = parentDoc.getElementById('kc-buf-1');
            if (a0) a0.pause();
            if (a1) a1.pause();
          }} catch (eP) {{}}
        }} else if (cmd.resume || (!liveHandoff && cmd.autoplay && act && act.paused)) {{
          let storedPaused = false;
          try {{ storedPaused = parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eSP) {{}}
          if (!cmd.resume && (state.userPaused || storedPaused)) {{
            cancelPendingPlays();
            try {{ if (act) act.pause(); }} catch (eHP) {{}}
            return;
          }}
          cancelPendingPlays();
          state.userPaused = false;
          try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS2) {{}}
          const myGen = state.playGen;
          if (act) {{
            // Pause mutes buffers; Resume / forcePlay must unmute or WAV is silent.
            // After long generate, unmuted play may reject — mute→play→unmute.
            try {{ act.muted = false; act.volume = 1; }} catch (eUmRH) {{}}
            const p = act.play();
            if (p && p.then) {{
              p.then(() => {{
                try {{ act.muted = false; act.volume = 1; }} catch (eU) {{}}
              }}).catch(() => {{
                if (myGen !== state.playGen) return;
                try {{ act.muted = true; }} catch (eM) {{}}
                const pm = act.play();
                if (pm && pm.then) {{
                  pm.then(() => {{
                    try {{ act.muted = false; act.volume = 1; }} catch (eU2) {{}}
                  }}).catch(() => {{}});
                }}
              }});
            }}
          }}
        }}
        return;
      }}
      if (cur && act) {{
        const same = urlsMatch(act, cur) && state.playingUrl === cur;
        if (!same) {{
          noteApply('set_src');
          cancelPendingPlays();
          try {{
            parentWin.__kcRemountLog = parentWin.__kcRemountLog || [];
            parentWin.__kcRemountLog.push({{
              t: performance.now(),
              from: state.playingUrl || '',
              to: cur,
              reason: 'applyCmd_src',
            }});
          }} catch (e) {{}}
          act.setAttribute('data-kc-url', cur);
          act.preload = 'auto';
          act.src = cur;
          state.playingUrl = cur;
          try {{ act.load(); }} catch (e) {{}}
          if ((cmd.autoplay || cmd.forcePlay || forceArr || needsReplace) && !cmd.paused) {{
            const myGen = state.playGen;
            const tryPlay = () => {{
              if (!state.enabled || myGen !== state.playGen) return;
              if (state.forceFromStart) {{
                try {{ act.currentTime = 0; }} catch (e0) {{}}
                state.forceFromStart = false;
              }}
              // Play click's user-gesture is lost after a long generate. Unmuted
              // play() often rejects; mute→play→unmute matches handoff kick.
              const kickAudible = () => {{
                try {{ act.muted = false; act.volume = 1; }} catch (eUm) {{}}
                const p = act.play();
                if (p && p.then) {{
                  p.then(() => {{
                    try {{ act.muted = false; act.volume = 1; }} catch (eU2) {{}}
                  }}).catch(() => {{
                    try {{ act.muted = true; }} catch (eM) {{}}
                    const pm = act.play();
                    if (pm && pm.then) {{
                      pm.then(() => {{
                        try {{ act.muted = false; act.volume = 1; }} catch (eU3) {{}}
                      }}).catch(() => {{}});
                    }}
                  }});
                }}
              }};
              kickAudible();
            }};
            if (act.readyState >= 2) tryPlay();
            else {{
              act.addEventListener('canplay', tryPlay, {{ once: true }});
              window.setTimeout(tryPlay, 250);
            }}
          }} else if (state.forceFromStart) {{
            try {{ act.currentTime = 0; }} catch (e0b) {{}}
            state.forceFromStart = false;
          }}
        }} else if (cmd.paused) {{
          cancelPendingPlays();
          state.userPaused = true;
          try {{ parentWin.sessionStorage.setItem('kc_user_paused', '1'); }} catch (eSS3) {{}}
          try {{ act.pause(); }} catch (e) {{}}
          try {{
            const a0 = parentDoc.getElementById('kc-buf-0');
            const a1 = parentDoc.getElementById('kc-buf-1');
            if (a0) a0.pause();
            if (a1) a1.pause();
          }} catch (eP2) {{}}
        }} else if (cmd.autoplay || cmd.resume || forceArr) {{
          let storedPaused2 = false;
          try {{ storedPaused2 = parentWin.sessionStorage.getItem('kc_user_paused') === '1'; }} catch (eSP2) {{}}
          if (!cmd.resume && !forceArr && (state.userPaused || storedPaused2)) {{
            cancelPendingPlays();
            try {{ act.pause(); }} catch (eHP2) {{}}
          }} else {{
            cancelPendingPlays();
            state.userPaused = false;
            try {{ parentWin.sessionStorage.setItem('kc_user_paused', '0'); }} catch (eSS4) {{}}
            const myGen = state.playGen;
            try {{ act.muted = false; act.volume = 1; }} catch (eUm2) {{}}
            const p = act.play();
            if (p && p.then) {{
              p.then(() => {{
                try {{ act.muted = false; act.volume = 1; }} catch (eU4) {{}}
              }}).catch(() => {{
                try {{ act.muted = true; }} catch (eM2) {{}}
                const pm = act.play();
                if (pm && pm.then) {{
                  pm.then(() => {{
                    try {{ act.muted = false; act.volume = 1; }} catch (eU5) {{}}
                  }}).catch(() => {{ if (myGen === state.playGen) {{}} }});
                }}
              }});
            }}
          }}
        }}
      }}
      if (nxt && idle) {{
        refreshIdleOnly();
      }}
    }};
    return root;
  }}

  if (!parentWin.__kcCmdPoll) {{
    parentWin.__kcCmdPoll = parentWin.setInterval(() => {{
      try {{
        const byId = parentWin.document.getElementById('kc-cmd-slot');
        const slots = parentWin.document.querySelectorAll('[data-kc-cmd-slot]');
        const slot = byId || (slots.length ? slots[slots.length - 1] : null);
        const raw = slot ? String(slot.textContent || '').trim() : '';
        if (!raw) return;
        let forceRetry = false;
        try {{
          const peek = JSON.parse(parentWin.atob(raw));
          forceRetry = !!(
            peek
            && (
              peek.forcePlay
              || peek.forceArrangementReplace
              || peek.arrangementReload
              || peek.resume
              || peek.restart
            )
          );
        }} catch (ePeek) {{}}
        // Explicit arrangement Play must re-apply even when Streamlit rewrote an
        // identical slot payload (same URL hash) — poll-seen dedupe previously
        // skipped the only forcePlay cmd while the buffer kept the prior WAV.
        if (raw === parentWin.__kcCmdPollSeen && !forceRetry) return;
        if (forceRetry && raw === parentWin.__kcCmdPollSeen) {{
          // Built before the latest Previous / Next: re-applying its restart
          // would snap the audio back to the key the musician left.
          try {{
            const peek2 = JSON.parse(parentWin.atob(raw));
            if (Number(peek2.ackedSwitchSeq || 0) < Number(parentWin.__kcSwitchSeq || 0)) return;
          }} catch (eAck) {{}}
          const now = Date.now();
          if (!parentWin.__kcCmdForceArmedUntil) {{
            parentWin.__kcCmdForceArmedUntil = now + 90000;
          }}
          if (now > Number(parentWin.__kcCmdForceArmedUntil || 0)) return;
          if (now - Number(parentWin.__kcCmdForceRetryAt || 0) < 1200) return;
          parentWin.__kcCmdForceRetryAt = now;
        }} else if (forceRetry) {{
          parentWin.__kcCmdForceArmedUntil = Date.now() + 90000;
        }}
        parentWin.__kcCmdPollSeen = raw;
        const cmd = JSON.parse(parentWin.atob(raw));
        if (typeof parentWin.__kcApplyCmd === 'function') parentWin.__kcApplyCmd(cmd);
      }} catch (ePoll) {{}}
    }}, 300);
  }}

  try {{
    ensurePlayer();
    if (typeof parentWin.__kcApplyCmd === 'function') {{
      parentWin.__kcApplyCmd(CMD);
    }}
  }} catch (err) {{
    try {{ parentWin.__kcBridgeErr = String(err && (err.stack || err)); }} catch (eBr) {{}}
    console.warn('kc persistent player bridge failed', err);
  }}
}})();
</script></body></html>"""


def _card_transport_echo(session: Any) -> str:
    """The card's ``consumed`` echo: the newest transport click Python applied."""
    try:
        from backing_card_commands import card_echo_token

        return card_echo_token(session)
    except Exception:
        return ""


def render_backing_key_cycle_persistent_player(
    st: Any,
    session: dict[str, Any],
    *,
    current_url: str,
    next_url: str = "",
    autoplay: bool = True,
    force_disable: bool = False,
    mirror_to_dom: bool = True,
) -> bool:
    """Drive the parent dual-buffer player. Returns True when command was sent."""
    import json

    if force_disable or not is_cycle_active(session):
        # Push a disable command so leftover parent audio stops.
        # Still include displaySemitones so the JS projectChordLabel can
        # transpose Current/Next Chord for transposing instruments even
        # when Key Cycling itself is off.
        try:
            import streamlit.components.v1 as components

            disable_cmd: dict[str, Any] = {
                "enabled": False,
                "epoch": int(session.get("_kc_player_cmd_epoch") or 0),
            }
            _mode = cycle_chart_mode(session)
            if _mode in ("written", "shape"):
                _pk = str(session.get("practice_concert_key") or session.get("display_key") or "").strip()
                if _pk:
                    _proj = display_projection_bundle(session, sounding_key=_pk, include_timelines=False)
                    disable_cmd["displaySemitones"] = _proj.get("displaySemitones", 0)
                    disable_cmd["readingKey"] = _proj.get("readingKey", "")
            components.html(
                cycle_persistent_player_bridge_html(
                    cmd_json=json.dumps(disable_cmd)
                ),
                height=1,
                scrolling=False,
            )
        except Exception:
            pass
        return False
    if key_cycle_settings_pending(session) and not (
        session.get("_kc_restart_play")
        or session.get("_kc_force_arrangement_replace")
        or session.get("_kc_arrangement_reload")
    ):
        # Settings (Practice Key / interval / direction) are waiting for Play or Resume:
        # the audible WAV still belongs to the old position, so publish nothing for the
        # new key (the old file would sound under the new key's label).
        return False
    _pk_regen = session.get("_kc_pk_regen_pending")
    if _pk_regen:
        import time as _t_pub

        if _t_pub.time() - float(_pk_regen) < 120.0:
            return False  # the new anchor's WAV is still being generated
        session.pop("_kc_pk_regen_pending", None)
    data = get_owner_cycle_session(session) or {}
    # Explicit Play / arrangement replace must still publish even if a prior Off
    # or hard-stop left status=stopped while the owner cycle is enabled again.
    _force_play = bool(
        session.get("_kc_restart_play")
        or session.get("_kc_force_arrangement_replace")
        or session.get("_kc_arrangement_reload")
    )
    if str(data.get("status") or "") == STATUS_STOPPED and not _force_play:
        return False
    cur = str(current_url or session.get("_kc_current_static_url") or "").strip()
    if cur and not _kc_static_url_on_disk(cur):
        cur = ""
        session.pop("_kc_current_static_url", None)
    if not cur:
        cur = ensure_cycle_current_static_url(session)
    # Single ownership rule: the published currentUrl is the WAV of the current key.
    _auth = authoritative_cycle_current_url(session, cur)
    if _auth != cur:
        cur = _auth
        if cur:
            session["_kc_current_static_url"] = cur
    # Do not send an empty enable command — that blanks the parent player.
    if not cur:
        return False
    nxt = str(next_url or "").strip()
    if not nxt:
        try:
            _loops_req = None
            _sig = session.get("_last_backing_signature")
            if isinstance(_sig, tuple) and len(_sig) >= 7:
                _loops_req = int(_sig[6])
        except Exception:
            _loops_req = None
        nxt = prepared_cycle_static_url(
            session,
            next_cycle_playback_key(session),
            require_loops=_loops_req,
        )
    following_sounding = str(peek_cycle_key_at_delta(session, steps=2) or "").strip()
    following_url = ""
    try:
        _loops_req2 = None
        _sig2 = session.get("_last_backing_signature")
        if isinstance(_sig2, tuple) and len(_sig2) >= 7:
            _loops_req2 = int(_sig2[6])
    except Exception:
        _loops_req2 = None
    if following_sounding and following_sounding != str(
        next_cycle_playback_key(session) or ""
    ).strip():
        following_url = prepared_cycle_static_url(
            session, following_sounding, require_loops=_loops_req2
        )
    ahead_sounding = str(peek_cycle_key_at_delta(session, steps=3) or "").strip()
    ahead_url = ""
    if (
        ahead_sounding
        and ahead_sounding != following_sounding
        and ahead_sounding != str(next_cycle_playback_key(session) or "").strip()
    ):
        ahead_url = prepared_cycle_static_url(
            session, ahead_sounding, require_loops=_loops_req2
        )
    wav_sig = str(session.get("_last_backing_signature") or "").strip() or "pass"
    token = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in wav_sig)[:180]
    held = str(data.get("status") or "") == STATUS_HELD
    # Prefetch fragment pushes (mirror_to_dom=False) must not consume one-shot
    # transport flags — otherwise main mount after Next/Prev loses restart@0.
    if mirror_to_dom:
        skip_remount = bool(session.pop("_kc_skip_audio_remount", False))
        hard_stop = bool(session.pop("_kc_hard_stop", False))
        # Resume stays sticky until Pause (refresh Resume was often consumed
        # before the bridge applied). Restart is oneshot — intentional advance
        # (priorArmedNext / expected next) must not be rejected as liveHandoff.
        resume_play = bool(session.get("_kc_resume_play", False))
        restart_play = bool(session.pop("_kc_restart_play", False))
        session.pop("_kc_restart_play_pubs", None)
        pause_flag = bool(session.pop("_kc_pause_audio", False))
    else:
        skip_remount = bool(session.get("_kc_skip_audio_remount", False))
        hard_stop = bool(session.get("_kc_hard_stop", False))
        resume_play = False
        restart_play = False
        pause_flag = bool(session.get("_kc_pause_audio", False))
    user_stopped = bool(session.get("_backing_transport_user_stopped"))
    # The transport intent decides whether anything sounds. Resume / restart /
    # forcePlay flags left by a settings rebuild or a late render always beat
    # "paused" in the bridge, which is how a stopped or paused cycle started
    # playing after a BPM or scope change.
    from backing_transport_intent import playback_allowed

    transport_allows = playback_allowed(session)
    if not transport_allows:
        resume_play = False
        restart_play = False
    want_pause = (not transport_allows) or (
        (held or user_stopped or hard_stop or pause_flag)
        and not resume_play
        and not restart_play
    )
    if not want_pause:
        try:
            from music_activity import observe_backing_practice
            observe_backing_practice(st)
        except Exception:
            pass
    sounding = str(data.get("current_playback_key") or temporary_playback_key(session) or "")
    next_sounding = ""
    if nxt:
        next_sounding = str(next_cycle_playback_key(session) or "").strip()
    prev_sounding = str(previous_cycle_playback_key(session) or "").strip()
    prev_url = ""
    if prev_sounding and prev_sounding != sounding:
        prev_url = prepared_cycle_static_url(
            session, prev_sounding, require_loops=_loops_req2
        )
    prev_chart = prepared_cycle_chart_html(session, prev_sounding) if prev_url else ""
    current_chart = prepared_cycle_chart_html(session, sounding)
    next_chart = prepared_cycle_chart_html(session, next_sounding) if next_sounding else ""
    following_chart = (
        prepared_cycle_chart_html(session, following_sounding)
        if following_sounding and following_url
        else ""
    )
    ahead_chart = (
        prepared_cycle_chart_html(session, ahead_sounding)
        if ahead_sounding and ahead_url
        else ""
    )
    if not current_chart:
        current_chart = ""
    _oneshot_reload = bool(session.pop("_kc_arrangement_reload", False))
    _force_replace = bool(session.get("_kc_force_arrangement_replace"))
    _arrange_url = str(session.get("_kc_arrangement_url") or "").strip()
    _arrangement_reload = bool(
        _oneshot_reload
        or _force_replace
        or (_arrange_url and _arrange_url == str(cur or "").strip())
    )
    if _oneshot_reload or _force_replace:
        # Drop prefetched neighbors from the previous arrangement.
        nxt = ""
        following_url = ""
        ahead_url = ""
        prev_url = ""
    _display_reproject = bool(session.pop("_kc_display_reproject", False))
    try:
        _cmd_sequence = list(cycle_key_sequence(session) or [])
    except Exception:
        _cmd_sequence = []
    # Final key: once stopped (held / sealed), never publish a wrap-neighbor
    # nextUrl. While still RUNNING on the last key, keep prefetch empty too so
    # onEnded cannot seamless-swap to the first key — JS also gates on sequence.
    _at_final = bool(
        session.get("_kc_at_final_key") or session.get("_kc_cycle_finished_final")
    )
    try:
        if _cmd_sequence and sounding and str(sounding) == str(_cmd_sequence[-1]):
            _at_final = True
    except Exception:
        pass
    if _at_final:
        nxt = ""
        following_url = ""
        ahead_url = ""
        next_sounding = ""
        following_sounding = ""
        ahead_sounding = ""
        next_chart = ""
        following_chart = ""
        ahead_chart = ""
    try:
        # Avoid recursive epoch bumps: only rebuild charts when sig changed.
        if not _display_reproject:
            reproject_key_cycle_display(session)
            _display_reproject = bool(session.pop("_kc_display_reproject", False))
            if _display_reproject:
                skip_remount = True
                # Charts were rebuilt — refresh prepared HTML for this cmd.
                current_chart = prepared_cycle_chart_html(session, sounding)
                next_chart = (
                    prepared_cycle_chart_html(session, next_sounding)
                    if next_sounding
                    else ""
                )
                following_chart = (
                    prepared_cycle_chart_html(session, following_sounding)
                    if following_sounding and following_url
                    else ""
                )
                ahead_chart = (
                    prepared_cycle_chart_html(session, ahead_sounding)
                    if ahead_sounding and ahead_url
                    else ""
                )
                prev_chart = (
                    prepared_cycle_chart_html(session, prev_sounding) if prev_url else ""
                )
    except Exception:
        pass
    next_follow_tl = (
        prepared_cycle_follow_timeline(session, next_sounding) if next_sounding else []
    )
    # Every neighbor the browser may switch to (Next twice, Previous) needs its own
    # timeline in the browser cache: the Lead Sheet shows "Waiting for chord timeline"
    # (Current/Next "—") for any key it has no timeline for.
    _neighbor_timelines: dict[str, list] = {}
    for _nk in (following_sounding, ahead_sounding, prev_sounding):
        _nk = str(_nk or "").strip()
        if not _nk or _nk == str(sounding or "").strip() or _nk == str(next_sounding or "").strip():
            continue
        try:
            _ntl = normalize_follow_timeline_to_concert(
                session, prepared_cycle_follow_timeline(session, _nk), sounding_key=_nk
            )
        except Exception:
            _ntl = []
        if _ntl:
            _neighbor_timelines[_nk] = list(_ntl)
    # The sounding key's own timeline: never the last-rendered timeline of
    # another key (the saved Practice Key's, or the pre-refresh cycle key's).
    try:
        current_follow_tl = follow_timeline_for_sounding(session, sounding or "")
    except Exception:
        current_follow_tl = []
    current_follow_tl = normalize_follow_timeline_to_concert(
        session, current_follow_tl, sounding_key=sounding or ""
    )
    next_follow_tl = normalize_follow_timeline_to_concert(
        session, next_follow_tl, sounding_key=next_sounding or ""
    )
    _cur_proj = display_projection_bundle(
        session,
        sounding_key=sounding or "",
        follow_timeline=current_follow_tl,
        include_timelines=True,
    )
    _next_proj_cmd = (
        display_projection_bundle(
            session,
            sounding_key=next_sounding,
            include_timelines=False,
        )
        if next_sounding
        else {}
    )
    # nextDisplayProjection is identity-only (timelines already on nextFollowTimeline).
    _cmd_display_sequence = list(_cur_proj.get("displaySequence") or [])
    if not _cmd_display_sequence:
        try:
            _cmd_display_sequence = project_cycle_sequence_labels(
                session, sequence=_cmd_sequence
            )
        except Exception:
            _cmd_display_sequence = list(_cmd_sequence)
    _cmd_reading_key = str(_cur_proj.get("readingKey") or "")
    _cmd_display_semis = int(_cur_proj.get("displaySemitones") or 0)
    _cmd_display_follow_tl = list(_cur_proj.get("displayFollowTimeline") or [])
    if not _cmd_display_follow_tl:
        _cmd_display_follow_tl = project_follow_timeline_for_display(
            session, current_follow_tl, sounding_key=sounding or ""
        )
    _cmd_proj_id = str(
        _cur_proj.get("displayProjectionId")
        or display_projection_id(session, sounding_key=sounding or "")
    )
    # Bump display nonce whenever the sounding→reading identity changes so JS
    # can ignore stale Written/Shape cmds after mode-off.
    try:
        _prev_id = str(session.get("_kc_last_published_display_proj_id") or "")
        if _cmd_proj_id and _cmd_proj_id != _prev_id:
            session["_kc_display_cmd_nonce"] = (
                int(session.get("_kc_display_cmd_nonce") or 0) + 1
            )
            session["_kc_last_published_display_proj_id"] = _cmd_proj_id
    except Exception:
        pass
    import time as _kc_time

    cmd = {
        "enabled": True,
        "epoch": int(session.get("_kc_player_cmd_epoch") or 0),
        "cycleId": str(data.get("cycle_id") or session.get("_kc_cycle_id") or ""),
        "passId": int(data.get("pass_id") or 0),
        "sequence": _cmd_sequence,
        "displaySequence": _cmd_display_sequence,
        "chartMode": cycle_chart_mode(session),
        "readingKey": _cmd_reading_key,
        "displaySemitones": _cmd_display_semis,
        "spellingPrefs": dict(_cur_proj.get("spellingPrefs") or spelling_prefs_from_session(session)),
        "displayReproject": _display_reproject,
        "displayProjectionId": _cmd_proj_id,
        "displayCmdNonce": int(session.get("_kc_display_cmd_nonce") or 0),
        # Handoff acks Python has applied (newest first). The page holds back a
        # command naming the key it naturally left until its ack is listed here.
        "consumedAckIds": [
            str(x) for x in (session.get("_kc_handoff_acked_ids") or [])[:12] if str(x or "").strip()
        ],
        "followTimelineSpace": FOLLOW_TIMELINE_SPACE_CONCERT,
        # Everything cleanup keeps on disk; the browser retires parked/prepared
        # elements holding anything else.
        "liveUrls": list(
            dict.fromkeys(
                u
                for u in (*_kc_live_static_urls(session), cur, nxt, following_url, ahead_url, prev_url)
                if u
            )
        ),
        # Raised when the band changes while cycling: the page then forgets its old-band takes (noteCmdNeighbors).
        "bandGen": int(session.get(KC_BAND_GEN_KEY) or 0),
        "currentUrl": cur,
        "nextUrl": nxt,
        "followingUrl": following_url,
        "aheadUrl": ahead_url,
        "prevUrl": prev_url,
        "sounding": sounding,
        "nextSounding": next_sounding,
        "prevSounding": prev_sounding if prev_url else "",
        "prevChartHtml": prev_chart,
        "followingSounding": following_sounding if following_url else "",
        "aheadSounding": ahead_sounding if ahead_url else "",
        "currentChartHtml": current_chart,
        "stepCharts": _cycle_step_charts(session, _cmd_sequence, sounding),
        "nextChartHtml": next_chart,
        "followingChartHtml": following_chart,
        "aheadChartHtml": ahead_chart,
        "followTimeline": list(current_follow_tl),
        "displayFollowTimeline": list(_cmd_display_follow_tl),
        "nextFollowTimeline": list(next_follow_tl) if next_follow_tl else [],
        "neighborTimelines": _neighbor_timelines,
        # Key-independent arrange clock (song/level/feel/bpm/meter/loops/scope).
        # Browser may transpose a prior-key timeline onto the next sounding only
        # when this matches — never after BPM/feel/scope/loops changed.
        "arrangeFingerprint": list(
            prepared_cycle_arrange_fingerprint(session, sounding)
            or arrangement_timing_fingerprint(
                session.get("_kc_audible_signature")
                or session.get("_last_backing_signature")
            )
        ),
        "nextArrangeFingerprint": list(
            prepared_cycle_arrange_fingerprint(session, next_sounding)
        )
        if next_sounding
        else [],
        # Armed next-key display projection — applied in commitVisualSync so
        # Current/Next/chart share one projection at the audible handoff tick.
        "nextDisplayProjection": dict(_next_proj_cmd) if _next_proj_cmd else {},
        "atFinalKey": bool(_at_final),
        "passToken": token,
        # skip_remount ("audio for this key was already prepared, don't remount
        # the component") is meant to suppress a *redundant* autoplay kick on
        # routine prefetch-driven remounts. A forced Manual Next/Previous
        # (restart_play) explicitly wants a fresh play-from-start regardless —
        # when the new key happens to be a prefetch cache hit, skip_remount was
        # unconditionally vetoing autoplay here, leaving the new buffer loaded
        # but silent (observed: Pause/Resume label stuck on "Pause" while the
        # audio element sat paused+muted). restart_play must override the veto.
        "autoplay": (
            (bool(autoplay) or bool(session.get("_backing_autoplay")))
            and not want_pause
            and (not skip_remount or restart_play)
            and bool(cur)
            and not hard_stop
        ),
        "paused": want_pause,
        "resume": transport_allows and (
            bool(resume_play) or ((not held) and skip_remount and not user_stopped)
        ),
        "hardStop": bool(hard_stop),
        "restart": bool(restart_play),
        "ackedSwitchSeq": int(session.get("_kc_acked_switch_seq") or 0),
        # The newest card transport click this run had applied (the card's own
        # ``consumed`` echo). The page ignores the pause/play bit of a command
        # built before the user's newest Pause/Resume click instead of undoing it.
        "transportConsumed": _card_transport_echo(session),
        "arrangementReload": _arrangement_reload,
        "arrangementUrl": _arrange_url,
        "forceArrangementReplace": bool(_force_replace or _oneshot_reload),
        "forcePlay": bool(
            _arrange_url
            and _arrange_url == str(cur or "").strip()
            and (bool(autoplay) or bool(session.get("_backing_autoplay")))
            and not want_pause
            and not hard_stop
        ),
        # Unique per publish so Streamlit remounts the bridge iframe and the
        # DOM slot poll cannot treat a same-URL forcePlay as already-seen.
        # Resume/restart stay sticky in the slot (forceRetry) — do not mint a
        # new nonce every remount or the bridge thrash resets buffers.
        "publishNonce": (
            f"{int(session.get('_kc_player_cmd_epoch') or 0)}:"
            f"{int(_kc_time.time() * 1000) % 100000000}"
            if (_force_replace or _oneshot_reload or _arrange_url)
            else ""
        ),
        "leadSheetOpen": bool(session.get("backing_lead_sheet_open")),
    }
    try:
        import os
        import time
        from pathlib import Path

        _data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        _data.mkdir(parents=True, exist_ok=True)
        with (_data / "_kc_player_cmds.jsonl").open("a", encoding="utf-8") as _fh:
            _fh.write(
                json.dumps(
                    {
                        "t": time.time(),
                        "event": "cmd",
                        "tl": len(cmd.get("followTimeline") or []),
                        "nextTl": len(cmd.get("nextFollowTimeline") or []),
                        "nextS": cmd.get("nextSounding"),
                        "bagTl": {
                            str(k): len((v or {}).get("timeline") or [])
                            for k, v in (session.get(BACKING_KEY_CYCLE_PREPARED_KEY) or {}).items()
                        },
                        "bagInfo": {
                            str(k): [(v or {}).get("loops"), str((v or {}).get("static_url") or "")[-12:]]
                            for k, v in (session.get(BACKING_KEY_CYCLE_PREPARED_KEY) or {}).items()
                        },
                        "nextArg": str(next_url or "")[-14:],
                        "inCur": str(current_url or "")[-14:],
                        "sigLoops": (
                            session.get("_last_backing_signature")[6]
                            if isinstance(session.get("_last_backing_signature"), tuple)
                            and len(session.get("_last_backing_signature")) >= 7
                            else None
                        ),
                        "reload": bool(_arrangement_reload),
                        "forcePlay": bool(cmd.get("forcePlay")),
                        "arrange": str(_arrange_url or "")[-32:],
                        "epoch": cmd.get("epoch"),
                        "sound": cmd.get("sounding"),
                        "reading": cmd.get("readingKey"),
                        "chartMode": cmd.get("chartMode"),
                        "displayReproject": bool(cmd.get("displayReproject")),
                        "autoplay": cmd.get("autoplay"),
                        "paused": cmd.get("paused"),
                        "resume": cmd.get("resume"),
                        "restart": cmd.get("restart"),
                        "currentUrl": str(cur or "")[-48:],
                        "nextUrl": str(cmd.get("nextUrl") or "")[-48:],
                    }
                )
                + "\n"
            )
    except Exception:
        pass
    try:
        import streamlit.components.v1 as components

        _cmd_h = 1 + (int(session.get("_kc_player_cmd_epoch") or 0) % 4)
        # Include nonce so same-epoch forcePlay republishes still remount.
        try:
            _nonce = str(cmd.get("publishNonce") or "")
            if _nonce:
                _tail = _nonce.split(":")[-1]
                _cmd_h = 1 + (int(_tail or "0") % 7)
        except Exception:
            pass
        components.html(
            cycle_persistent_player_bridge_html(cmd_json=json.dumps(cmd)),
            height=_cmd_h,
            scrolling=False,
        )
        if mirror_to_dom:
            import base64

            _slot = {
                k: v
                for k, v in cmd.items()
                if k
                not in {
                    "currentChartHtml",
                    "nextChartHtml",
                    "followingChartHtml",
                    "aheadChartHtml",
                    "prevChartHtml",
                    "followTimeline",
                    "displayFollowTimeline",
                    "nextFollowTimeline",
                }
            }
            _chart = str(cmd.get("currentChartHtml") or "")
            if _chart and len(_chart) <= 80000:
                _slot["currentChartHtml"] = _chart
            _b64 = base64.b64encode(
                json.dumps(_slot).encode("utf-8")
            ).decode("ascii")
            st.markdown(
                f'<div id="kc-cmd-slot" data-kc-cmd-slot="1" style="display:none">{_b64}</div>',
                unsafe_allow_html=True,
            )
        # After an explicit Play command with a real URL is published, drop the
        # sticky marker so later Stop / prefetch / natural handoffs are not
        # treated as another Play. Delivery retries use publishNonce + epoch
        # remount + cmd-slot forceRetry (not an eternal sticky that deferred
        # pass-bridge acks and blocked key advances).
        if bool(cmd.get("forcePlay")) and str(cmd.get("currentUrl") or "").strip():
            session.pop("_kc_arrangement_url", None)
            session.pop("_kc_arrangement_reload", None)
            session.pop("_kc_force_arrangement_replace", None)
            session.pop("_kc_force_play_published_url", None)
        return True
    except Exception:
        return False


def cycle_compact_audio_player_html(
    *,
    audio_b64: str,
    pass_token: str = "",
    autoplay: bool = True,
) -> str:
    """Legacy compact b64 player (kept for small-WAV fallback)."""
    token = str(pass_token or "").strip() or "pass"
    safe = token.replace("\\", "\\\\").replace("'", "\\'")
    label = BACKING_KEY_CYCLE_PASS_FINISHED_LABEL.replace("\\", "\\\\").replace("'", "\\'")
    autoplay_attr = "autoplay" if autoplay else ""
    b64 = str(audio_b64 or "").strip()
    return f"""<!DOCTYPE html>
<html><head><meta charset="utf-8" />
<style>
  html, body {{ margin: 0; padding: 0; background: transparent; }}
  audio {{ width: 100%; display: block; }}
  #kc-detail {{ font: 12px/1.35 system-ui, sans-serif; opacity: 0.75; margin-top: 4px; }}
</style></head>
<body>
  <audio id="kc-cycle-audio" controls preload="auto" {autoplay_attr}
    src="data:audio/wav;base64,{b64}"></audio>
  <div id="kc-detail"></div>
  <script>
  (function () {{
    const token = '{safe}';
    const want = '{label}';
    const audio = document.getElementById('kc-cycle-audio');
    const detailEl = document.getElementById('kc-detail');
    function clickBridge() {{
      try {{
        if (window.__backingKeyCyclePassConsumed === token) return;
        window.__backingKeyCyclePassConsumed = token;
        try {{ window.parent.__backingKeyCyclePassConsumed = token; }} catch (e) {{}}
        if (detailEl) detailEl.textContent = 'Pass complete — advancing Key Cycle…';
        window.setTimeout(() => {{
          try {{
            const parentDoc = window.parent.document;
            const buttons = parentDoc.querySelectorAll('button');
            for (const b of buttons) {{
              if ((b.textContent || '').trim() === want) {{ b.click(); break; }}
            }}
          }} catch (err) {{
            console.warn('key-cycle compact audio bridge failed', err);
          }}
        }}, 40);
      }} catch (e) {{}}
    }}
    if (audio) {{
      audio.addEventListener('ended', clickBridge);
    }}
  }})();
  </script>
</body></html>"""


def render_backing_key_cycle_st_audio_bridge(st: Any, session: dict[str, Any]) -> None:
    """Mount the compact-path audio-ended → Python bridge while cycling is RUNNING."""
    if not is_cycle_active(session):
        return
    data = get_owner_cycle_session(session)
    if not data or str(data.get("status") or "") != STATUS_RUNNING:
        return
    wav_sig = str(session.get("_last_backing_signature") or "").strip() or "pass"
    token = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in wav_sig)[:180]
    try:
        import streamlit.components.v1 as components

        components.html(
            cycle_st_audio_ended_bridge_html(pass_token=token),
            height=1,
            scrolling=False,
        )
    except Exception:
        pass


def render_backing_key_cycle_compact_audio(
    st: Any,
    session: dict[str, Any],
    *,
    audio_b64: str,
    autoplay: bool = True,
) -> bool:
    """Mount compact cycle audio player. Returns True when mounted."""
    if not is_cycle_active(session):
        return False
    data = get_owner_cycle_session(session)
    if not data or str(data.get("status") or "") != STATUS_RUNNING:
        return False
    b64 = str(audio_b64 or "").strip()
    if not b64:
        return False
    wav_sig = str(session.get("_last_backing_signature") or "").strip() or "pass"
    token = "".join(ch if ch.isalnum() or ch in "-_." else "_" for ch in wav_sig)[:180]
    try:
        import streamlit.components.v1 as components

        components.html(
            cycle_compact_audio_player_html(
                audio_b64=b64,
                pass_token=token,
                autoplay=bool(autoplay),
            ),
            height=88,
            scrolling=False,
        )
        return True
    except Exception:
        return False


# Acks the pass bridge consumes without moving the key (see render_backing_key_cycle_pass_bridge).
_KC_NO_ADVANCE_ACK_KINDS = ("play_started", "need_next")


def _note_need_next_ack(session: dict[str, Any], ack: dict[str, Any]) -> None:
    """A pass ended before its next take arrived and the page asked for it.

    The rerun carrying this ack is the answer: the Backing page republishes the prepared next take
    to the player and re-registers the prefetch fragment, aimed at the key the page waits for.
    Nothing here moves the key.
    """
    if not isinstance(ack, dict) or str(ack.get("kind") or "") != "need_next":
        return
    expect = str(ack.get("expectKey") or "").strip()
    if expect:
        session[BACKING_KEY_CYCLE_PREFETCH_TARGET_KEY] = expect
    try:
        import json
        import os
        import time
        from pathlib import Path as _Path

        if os.environ.get("MUSIC_APP_DATA_DIR"):
            data_dir = _Path(os.environ["MUSIC_APP_DATA_DIR"])
            data_dir.mkdir(parents=True, exist_ok=True)
            with (data_dir / "_key_cycle_bridge_clicks.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({
                    "t": time.time(), "advanced": False, "ack_kind": "need_next",
                    "from": str(ack.get("fromKey") or ""), "expect": expect,
                    "attempt": ack.get("attempt"), "channel": "declare_component",
                }) + "\n")
    except Exception:
        pass


def render_backing_key_cycle_pass_bridge(st: Any, session: dict[str, Any]) -> None:
    """Receive playing handoffs via declare_component (no hidden form race)."""
    # The receiver iframe exists only while a cycle is active. It used to be
    # mounted (disarmed) on every Backing visit and unmounted / re-created as the
    # cycle moved between states; every mount is a fresh component load, and on
    # Streamlit Cloud a load that cannot report ready within 60 s (background
    # tab, busy page) surfaced "having trouble loading ...kc_handoff". Off now
    # mounts nothing (acks from an earlier cycle are filtered by cycle id on
    # both sides) and an active cycle keeps one instance, armed only while it
    # is running / held.
    if not is_cycle_active(session):
        return
    # Explicit Feel/BPM/scope Play owns this visit. Pass-bridge runs *before* the
    # Play button in the same script; st.rerun() on a stale natural/playing ack
    # aborted the run so Blues commit never reached generate_saved.
    _explicit_play_owns = bool(
        key_cycle_settings_pending(session)
        or session.get("_kc_force_arrangement_replace")
        or session.get("_kc_arrangement_reload")
        or session.get("_kc_arrangement_url")
    )
    data = get_owner_cycle_session(session)
    # HELD (paused) must keep the receiver armed: Next/Previous pressed while paused
    # start playback in the browser, and only its acknowledgement can tell Python.
    receiving = bool(data) and str(data.get("status") or "") in {STATUS_RUNNING, STATUS_HELD}
    try:
        from backing_key_cycle_handoff import (
            drain_pending_handoff_ack,
            mark_ack_consumed,
            render_handoff_component,
        )
    except Exception:
        return

    handoff_ack = render_handoff_component(
        st,
        session,
        expect_cycle_id=str((data or {}).get("cycle_id") or session.get("_kc_cycle_id") or ""),
        armed=receiving,
    )
    if not receiving:
        return
    # Prefer draining a queued batch ack when the component returns nothing new.
    if not isinstance(handoff_ack, dict):
        handoff_ack = drain_pending_handoff_ack(session)
    if not isinstance(handoff_ack, dict):
        return

    while isinstance(handoff_ack, dict) and str(handoff_ack.get("kind") or "") in _KC_NO_ADVANCE_ACK_KINDS:
        # play_started: the current player proved it is playing, so remount churn is over.
        # need_next: a pass ended before its next take arrived; this rerun republishes it.
        # Neither is a key handoff: they never advance the cycle or consume an explicit Play.
        try:
            mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
        except Exception:
            pass
        _note_need_next_ack(session, handoff_ack)
        disarm_spurious_off_on_play_started(session, handoff_ack)
        # A manual Next/Previous ack may be queued behind it. Handle it in THIS run;
        # waiting for another rerun let Python republish the old key over the switch.
        handoff_ack = drain_pending_handoff_ack(session)
    if not isinstance(handoff_ack, dict):
        return

    # The acknowledged sequence (_kc_acked_switch_seq) is recorded by
    # _apply_manual_nav_ack once the switch is applied, not before: a run cut
    # off in between published "Python saw it" for a switch it never adopted.

    # Previous / Next acks are the musician's navigation: applied before (and
    # regardless of) the explicit-Play guard below, which used to drop them
    # whenever a Play's arrangement markers were still set.
    _nav_applied = False
    while isinstance(handoff_ack, dict) and handoff_ack.get("manualSwitch"):
        _nav_applied = _apply_manual_nav_ack(session, handoff_ack, data) or _nav_applied
        handoff_ack = drain_pending_handoff_ack(session)
        while isinstance(handoff_ack, dict) and str(handoff_ack.get("kind") or "") in _KC_NO_ADVANCE_ACK_KINDS:
            try:
                mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
            except Exception:
                pass
            _note_need_next_ack(session, handoff_ack)
            disarm_spurious_off_on_play_started(session, handoff_ack)
            handoff_ack = drain_pending_handoff_ack(session)
    if not isinstance(handoff_ack, dict):
        if _nav_applied:
            st.rerun()
        return

    if _explicit_play_owns:
        # Drop the ack without advancing or rerunning — natural handoff must not
        # overwrite / consume the pending explicit arrangement Play.
        try:
            mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
        except Exception:
            pass
        try:
            import json
            import os
            import time
            from pathlib import Path as _Path

            data_dir = _Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
            data_dir.mkdir(parents=True, exist_ok=True)
            with (data_dir / "_key_cycle_bridge_clicks.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "t": time.time(),
                            "advanced": False,
                            "deferred": True,
                            "reason": "explicit_play_owns",
                            "ack_kind": str(handoff_ack.get("kind") or ""),
                            "playing_key": str(handoff_ack.get("playingKey") or ""),
                            "pending": bool(key_cycle_settings_pending(session)),
                            "channel": "declare_component",
                        }
                    )
                    + "\n"
                )
        except Exception:
            pass
        return

    _advanced_any = False
    for _ack_guard in range(12):
        gap_ms = None
        chart_ms = None
        if handoff_ack.get("gapMs") is not None:
            try:
                gap_ms = float(handoff_ack.get("gapMs"))
            except Exception:
                gap_ms = None
        if handoff_ack.get("chartMs") is not None:
            try:
                chart_ms = float(handoff_ack.get("chartMs"))
            except Exception:
                chart_ms = None
        playing_key = str(handoff_ack.get("playingKey") or "").strip()
        ack_kind = str(handoff_ack.get("kind") or "").strip()
        if handoff_ack.get("manualSwitch"):
            advanced = _apply_manual_nav_ack(session, handoff_ack, data)
            pass_sig = f"manual_nav::{handoff_ack.get('ackId') or 'ack'}::{playing_key or 'key'}"
        elif ack_kind == "final_key_stop":
            # Browser finished the final key's take and ended the cycle: seal it here too.
            # Not "one more pass": a server one key behind stepped onto the last key and
            # stayed Running, and a Held cycle was not sealed at all.
            pass_sig = (
                f"final_key_stop::{handoff_ack.get('ackId') or 'ack'}"
                f"::{playing_key or 'key'}"
            )
            advanced = seal_final_key_from_ack(session, handoff_ack)
        elif ack_kind == "late_prep_recover":
            # Dual-buffer never armed next in time — force one advance + CONTINUE_PLAY.
            # Do not use the playing-ack confirm path (that would no-op on the same key).
            try:
                from backing_key_cycle_handoff import mark_ack_consumed

                mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
            except Exception:
                pass
            pass_sig = (
                f"late_prep_recover::{handoff_ack.get('ackId') or 'ack'}"
                f"::{handoff_ack.get('passToken') or playing_key or 'key'}"
            )
            advanced = note_backing_pass_finished(
                session,
                pass_signature=pass_sig,
                seamless=False,
                gap_ms=gap_ms,
                handoff_ack=None,
            )
        else:
            pass_sig = (
                f"playing::{handoff_ack.get('ackId') or 'ack'}"
                f"::{playing_key or 'key'}"
            )
            advanced = note_backing_pass_finished(
                session,
                pass_signature=pass_sig,
                seamless=True,
                gap_ms=gap_ms,
                handoff_ack=handoff_ack,
            )
        seamless = bool(session.get("_kc_seamless_handoff"))
        try:
            import json
            import os
            import time
            from pathlib import Path as _Path

            data_dir = _Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
            data_dir.mkdir(parents=True, exist_ok=True)
            with (data_dir / "_key_cycle_bridge_clicks.jsonl").open("a", encoding="utf-8") as fh:
                fh.write(
                    json.dumps(
                        {
                            "t": time.time(),
                            "advanced": bool(advanced),
                            "token": pass_sig,
                            "seamless": seamless,
                            "gap_ms": gap_ms,
                            "chart_ms": chart_ms,
                            "ack_kind": str(handoff_ack.get("kind") or ""),
                            "playing_key": playing_key,
                            "natural": bool(handoff_ack.get("natural")),
                            "channel": "declare_component",
                            "timing": handoff_ack.get("timing") or {},
                            "sounding": temporary_playback_key(session),
                        }
                    )
                    + "\n"
                )
            if chart_ms is not None:
                with (data_dir / "_key_cycle_pass_gaps.jsonl").open("a", encoding="utf-8") as fh:
                    fh.write(
                        json.dumps(
                            {
                                "t": time.time(),
                                "gap_s": float(chart_ms) / 1000.0,
                                "kind": "chart",
                                "sounding": temporary_playback_key(session),
                            }
                        )
                        + "\n"
                    )
        except Exception:
            pass
        if advanced:
            _advanced_any = True
        else:
            # Duplicate / stale / no-op ack: consume it, never rerun for it. The browser
            # re-sends an unconsumed ack on every run, so rerunning made a loop that
            # starved the rest of the script (the player command was never republished).
            try:
                mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
            except Exception:
                pass
        # Process EVERY pending ack in this run. One ack per run made a second manual
        # Next wait a full script run (tens of seconds under load) behind the first,
        # long enough for a Feel/BPM auto-apply to key-lock it out.
        handoff_ack = drain_pending_handoff_ack(session)
        while isinstance(handoff_ack, dict) and str(handoff_ack.get("kind") or "") in _KC_NO_ADVANCE_ACK_KINDS:
            try:
                mark_ack_consumed(session, str(handoff_ack.get("ackId") or ""))
            except Exception:
                pass
            _note_need_next_ack(session, handoff_ack)
            disarm_spurious_off_on_play_started(session, handoff_ack)
            handoff_ack = drain_pending_handoff_ack(session)
        if not isinstance(handoff_ack, dict):
            break
    if not (_advanced_any or _nav_applied):
        return
    # An accepted ack changed Python state: rerun so the whole page (and the player
    # command) is built from it.
    st.rerun()


def _apply_manual_nav_ack(
    session: dict[str, Any],
    ack: dict[str, Any],
    data: dict[str, Any] | None,
) -> bool:
    """Adopt where Previous / Next landed. True when this run must rerun.

    The ack is finished (consumed, its sequence acknowledged, dequeued) only
    after it was fully applied. Every st.session_state access can end the run
    (fastReruns stops it at the next one when the musician clicks again); an
    ack consumed first and then cut off mid-adoption was never retried, which
    left Python on the target without preparing it and the player silent.
    Applied again, the adoption is the same (it is idempotent per key).
    """
    from backing_key_cycle_handoff import validate_playing_ack
    from backing_transport_intent import continue_playback

    ok, reason = validate_playing_ack(
        session,
        ack,
        expect_cycle_id=str((data or {}).get("cycle_id") or session.get("_kc_cycle_id") or ""),
    )
    if ok:
        from backing_transport_intent import STOPPED as _T_STOPPED, transport_intent as _t_intent

        if _t_intent(session) == _T_STOPPED:
            # Pressed before a Stop that this run already handled: the session
            # is over, so the navigation must not revive it (Previous / Next
            # are disabled while stopped).
            ok, reason = False, "transport_stopped"
    if not ok:
        _log_cycle_key_write(
            session,
            trigger=f"manual_nav_reject_{reason}",
            old_key=str((data or {}).get("current_playback_key") or ""),
            new_key=str(ack.get("playingKey") or ""),
            cycle_id=str((data or {}).get("cycle_id") or ""),
            pass_id=ack.get("passId"),
            extra={"navSeq": ack.get("navSeq"), "cold": bool(ack.get("cold"))},
        )
        _finish_manual_nav_ack(session, ack)
        # A refused navigation still reruns once, so the player gets a command
        # that acknowledges it and plays Python's key again (it silenced that
        # key for a cold target). A duplicate was handled; Stop owns a stop.
        return reason not in ("duplicate_ack", "transport_stopped")
    # Pressing Previous / Next plays the target -- unless the musician was paused: then the cycle
    # moves to the target and stays paused at its start until Resume (user decision 2026-11-17).
    # Paused or not is the transport's state as this run finds it, not the page's flag at the
    # press: the card's Pause / Resume is applied earlier in the same run, so a Pause pressed just
    # after a Next is already in it when that Next arrives and must not be undone by the Next
    # (browser trace 2026-11-17, seq390), and a Resume pressed just after a paused Next must not be
    # undone by the hold. The page's ``stayPaused`` only records what it saw at the press.
    from backing_transport_intent import PAUSED as _T_PAUSED, transport_intent as _t_now

    stay_paused = _t_now(session) == _T_PAUSED
    if not stay_paused:
        continue_playback(session, reason="key_cycle_nav")
    try:
        jump_key_cycle_to_key(
            session,
            str(ack.get("playingKey") or ""),
            audible=not bool(ack.get("cold")),
            playing_url=str(ack.get("playingUrl") or ""),
        )
    except Exception as exc:
        # Finished anyway: the player stops waiting and plays the key Python
        # still names (the pass bridge swallowed this error, which left a cold
        # target silent for minutes).
        import traceback

        _log_cycle_key_write(
            session,
            trigger="manual_nav_error",
            old_key=str((data or {}).get("current_playback_key") or ""),
            new_key=str(ack.get("playingKey") or ""),
            cycle_id=str((data or {}).get("cycle_id") or ""),
            pass_id=ack.get("passId"),
            extra={"error": f"{type(exc).__name__}: {exc}", "trace": traceback.format_exc()[-1500:]},
        )
    if stay_paused:
        _hold_after_paused_navigation(session)
    _finish_manual_nav_ack(session, ack)
    return True


def _hold_after_paused_navigation(session: dict[str, Any]) -> None:
    """Previous / Next pressed while paused: the cycle is on the new key and stays paused.

    The jump marks the cycle Running and arms a start of the target; Pause's own hold undoes
    exactly that (Held, no restart / resume / continue-play, the take silenced, Resume label) and
    a Resume then plays the new key (re-queued if its take is not ready yet).
    """
    from backing_transport_intent import pause_playback

    pause_key_cycle(session, user=True)
    pause_playback(session, reason="key_cycle_nav_paused")


def _finish_manual_nav_ack(session: dict[str, Any], ack: dict[str, Any]) -> None:
    """Last step of handling a Previous / Next ack (see _apply_manual_nav_ack)."""
    from backing_key_cycle_handoff import finish_pending_ack, mark_ack_consumed

    ack_id = str(ack.get("ackId") or "")
    try:
        session["_kc_acked_switch_seq"] = max(
            int(session.get("_kc_acked_switch_seq") or 0),
            int(ack.get("switchSeq") or 0),
        )
    except Exception:
        pass
    mark_ack_consumed(session, ack_id)
    finish_pending_ack(session, ack_id)



def cycle_status_lines(session: dict[str, Any]) -> list[str]:
    """Human-readable status for Advanced Settings."""
    owner = resolve_cycle_owner(session)
    base = current_backing_owner_practice_key(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        return [
            "Key Cycle Practice: OFF",
            f"Saved Practice Key: {base}",
        ]
    status = str(data.get("status") or STATUS_OFF).upper()
    temp = str(data.get("current_playback_key") or base)
    saved = str(data.get("base_practice_key") or base)
    passes = int(data.get("passes_completed") or 0)
    interval = CYCLE_STEP_LABELS[cycle_step_name_for_interval(data.get("interval"))]
    direction = str(data.get("direction") or "up").title()
    return [
        f"Key Cycle Practice: {status}",
        f"Owner: {owner}",
        f"Saved Practice Key: {saved}",
        f"Current Playback Key: {temp}",
        f"Interval: {interval} · Direction: {direction}",
        f"Passes completed: {passes}",
    ]


def assert_practice_key_unchanged(session: dict[str, Any], expected: str) -> bool:
    """Test helper: saved Practice Key still equals ``expected``."""
    return current_backing_owner_practice_key(session) == str(expected or "").strip()


# --- Legacy names kept for imports; no longer mutate Practice Key ---


def apply_backing_key_cycle(session: dict[str, Any], *, semitones: int | None = None) -> str:
    """Advance temporary cycle key only (compat wrapper).

    Historically this wrote Practice Key — that behavior is removed. Prefer
    ``start_key_cycle`` / ``advance_key_cycle_now`` / ``note_backing_pass_finished``.
    """
    owner = resolve_cycle_owner(session)
    data = get_owner_cycle_session(session, owner)
    if not data or not data.get("enabled"):
        # Start a one-shot running session from current base if tests call apply directly.
        if semitones is not None:
            session[BACKING_KEY_CYCLE_STEP_KEY] = cycle_step_name_for_interval(
                5 if abs(int(semitones)) >= 5 else (2 if abs(int(semitones)) >= 2 else 1)
            )
            session[BACKING_KEY_CYCLE_DIRECTION_KEY] = "down" if int(semitones) < 0 else "up"
        start_key_cycle(session)
        if semitones is not None and int(semitones) != 0:
            # First apply historically moved immediately; keep that for unit math tests.
            _advance_owner_cycle(session, force=True)
        return temporary_playback_key(session) or current_backing_owner_practice_key(session)
    _advance_owner_cycle(session, force=True)
    return temporary_playback_key(session) or current_backing_owner_practice_key(session)


def render_backing_key_cycle_status_banner(st: Any, session: dict[str, Any]) -> None:
    """No-op: cycling status lives in Advanced / the compact playback bar only."""
    return None


def _kc_enable_trace(session: dict[str, Any], event: str, **extra: Any) -> None:
    """Append one JSONL enable-path event when KC_ENABLE_TRACE=1."""
    import os

    if str(os.environ.get("KC_ENABLE_TRACE") or "").strip() not in {"1", "true", "True"}:
        return
    try:
        import json
        import time
        from pathlib import Path

        owner = ""
        try:
            owner = resolve_cycle_owner(session)
        except Exception:
            pass
        bag = get_owner_cycle_session(session, owner) if owner else None
        payload = {
            "t": time.time(),
            "event": event,
            "owner": owner,
            "ui": session.get("backing_key_cycle_enabled_ui"),
            "enabled_flag": session.get("backing_key_cycle_enabled"),
            "active": bool(bag and bag.get("enabled") and str(bag.get("status") or "") in {
                STATUS_RUNNING,
                STATUS_HELD,
            }),
            "bag_enabled": None if not isinstance(bag, dict) else bag.get("enabled"),
            "bag_status": None if not isinstance(bag, dict) else bag.get("status"),
            "bag_current": None if not isinstance(bag, dict) else bag.get("current_playback_key"),
            "bag_base": None if not isinstance(bag, dict) else bag.get("base_practice_key"),
            "force_off": session.get("_key_cycle_force_ui_off"),
            "suppress": session.get("_kc_suppress_spurious_cycle_off"),
            "suppress_runs": session.get("_kc_suppress_spurious_cycle_off_runs"),
            "reseed": session.get("_kc_reseed_cycle_ui_on"),
            "user_toggled": session.get("_kc_cycle_user_toggled"),
            "studio_page": session.get("studio_page"),
            "pk": current_backing_owner_practice_key(session),
            **extra,
        }
        data = Path(os.environ.get("MUSIC_APP_DATA_DIR") or "_runtime_key_cycle_8510")
        data.mkdir(parents=True, exist_ok=True)
        with (data / "_kc_enable_trace.jsonl").open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(payload, default=str) + "\n")
    except Exception:
        pass


def render_backing_key_cycle_controls(st: Any, session: dict[str, Any]) -> None:
    """Compact Key cycling config — must be called *inside* Advanced expander."""
    from monetization_entitlements import Feature, access_decision

    _kc_access = access_decision(Feature.KEY_CYCLING, session_state=session)
    if not _kc_access.allowed:
        from monetization_ui import render_locked_feature
        from music_feature_icons import feature_label as _fl

        st.markdown(f"**{_fl('key_cycle', 'Key Cycling')}**")
        render_locked_feature(st, Feature.KEY_CYCLING, decision=_kc_access)
        return

    owner = resolve_cycle_owner(session)
    session[BACKING_KEY_CYCLE_UI_OWNER_KEY] = owner
    base = current_backing_owner_practice_key(session)
    active = is_cycle_active(session)

    # Segmented Off/On (stable key). Default OFF. Closing Advanced must not clear this.
    mode_key = "backing_key_cycle_enabled_ui"
    enable_flag = "backing_key_cycle_enabled"
    force_off = bool(session.pop("_key_cycle_force_ui_off", False))
    reseed_on = bool(session.pop("_kc_reseed_cycle_ui_on", False))
    user_toggled = bool(session.pop("_kc_cycle_user_toggled", False))
    suppress_runs = int(session.get("_kc_suppress_spurious_cycle_off_runs") or 0)
    suppress_pending = bool(session.get("_kc_suppress_spurious_cycle_off")) or suppress_runs > 0
    if suppress_pending and spurious_off_window_expired(session):
        session.pop("_kc_suppress_spurious_cycle_off", None)
        session.pop("_kc_suppress_spurious_cycle_off_runs", None)
        session.pop("_kc_suppress_armed_at", None)
        suppress_runs = 0
        suppress_pending = False
    _kc_enable_trace(
        session,
        "controls_enter",
        force_off_popped=force_off,
        reseed_popped=reseed_on,
        user_toggled_popped=user_toggled,
        suppress_runs_enter=suppress_runs,
        suppress_pending=suppress_pending,
        mode_before_seed=session.get(mode_key),
        active_enter=active,
        base=base,
    )
    explicit_stop = bool(session.pop("_kc_explicit_stop_force_off", False))
    # Stale force-off from a prior stop must not clobber a same-session user On --
    # but the console's Stop is never stale here: a toggle recorded with it is the
    # same click's widget echo; a real On after it arrives in a later run.
    if force_off and user_toggled and not explicit_stop and str(session.get(mode_key) or "") == "On":
        force_off = False
    if force_off:
        session[mode_key] = "Off"
    elif reseed_on and active:
        # Play/generate remount can snap a destroyed Off/On radio back to Off
        # while the owner cycle session is still enabled. Reseed once.
        session[mode_key] = "On"
    elif active and str(session.get(mode_key) or "") != "On" and (
        not user_toggled or suppress_pending
    ):
        # Advanced/Play remounts often recreate the radio at option 0 (Off) without
        # an on_change. That used to call stop_key_cycle, drop the dual-buffer, and
        # leave generate_saved Blues/BPM WAVs with an unchanged audible currentSrc.
        # Display-mode remounts (Written/Instrument) may also fire a spurious
        # on_change Off — reseed On while suppress is sticky.
        session[mode_key] = "On"
    elif mode_key not in session:
        session[mode_key] = "On" if active else "Off"

    def _mark_cycle_user_toggle() -> None:
        session["_kc_cycle_user_toggled"] = True

    from music_feature_icons import feature_label as _feature_label

    choice = st.radio(
        _feature_label("key_cycle", "Key cycling"),
        options=["Off", "On"],
        horizontal=True,
        key=mode_key,
        help=KEY_CYCLE_TOOLTIP,
        on_change=_mark_cycle_user_toggle,
    )
    on = str(choice or "Off") == "On"
    session[enable_flag] = on
    _kc_enable_trace(
        session,
        "controls_after_radio",
        choice=choice,
        on=on,
        active_before_start=active,
        force_off=force_off,
        user_toggled=user_toggled,
        suppress_pending=suppress_pending,
        suppress_runs=suppress_runs,
    )

    if on and not active:
        # Always begin at current Practice Key (no start-key picker).
        # Do not st.rerun() here — a mid-expander rerun resets Off/On to Off.
        start_key_cycle(
            session,
            start_key=base,
            spelling_prefs=spelling_prefs_from_session(session),
        )
        active = True
        _kc_enable_trace(session, "start_key_cycle_called", base=base)
    if (not on) and active:
        # Only honor Off when the user clicked the radio (or an explicit force-off).
        # Spurious remount Off must not tear down a live cycle / dual-buffer.
        suppress_off = bool(session.pop("_kc_suppress_spurious_cycle_off", False))
        if suppress_runs > 0:
            suppress_off = True
            # Decrement only while ignoring — budget must outlast Lead Sheet /
            # playbar remount storms, but still allow a later intentional Off.
            session["_kc_suppress_spurious_cycle_off_runs"] = suppress_runs - 1
        honor = should_honor_cycle_off_request(
            user_toggled=user_toggled,
            force_off=force_off,
            suppress_spurious=suppress_off,
        )
        _kc_enable_trace(
            session,
            "off_while_active",
            honor=honor,
            user_toggled=user_toggled,
            force_off=force_off,
            suppress_off=suppress_off,
            suppress_runs_after=session.get("_kc_suppress_spurious_cycle_off_runs"),
        )
        if honor:
            stop_key_cycle(session, preserve_pause=True)
            active = False
            session.pop("_kc_suppress_spurious_cycle_off_runs", None)
            _kc_enable_trace(session, "stop_key_cycle_from_radio_off")
            # Push disable in this same run (rerun is not used here).
            try:
                render_backing_key_cycle_persistent_player(
                    st,
                    session,
                    current_url="",
                    next_url="",
                    autoplay=False,
                    force_disable=True,
                )
                session["_kc_persistent_player_mounted"] = False
                session.pop("_kc_player_needs_teardown", None)
                session.pop("_kc_force_player_off", None)
            except Exception:
                pass
        else:
            # Instrument / Written / Shape remounts often recreate Off/On at Off
            # and Streamlit may mark that as a user toggle — keep the live cycle.
            session[mode_key] = "On"
            session[enable_flag] = True
            on = True
            if user_toggled:
                session.pop("_kc_cycle_user_toggled", None)
        # No rerun — hide config below in this same run; playbar mounts later.
    # If a live cycle is still active after an ignored spurious Off, keep showing
    # the sub-controls (Interval / Direction / Key Spelling) with the cycle.
    if not on and is_cycle_active(session):
        on = True
        session[mode_key] = "On"
        session[enable_flag] = True

    # Persist last Interval / Direction / Spelling prefs even while Off so turning
    # On again reuses them. Widgets themselves only mount while On.
    step_key = "backing_key_cycle_step_ui"
    dir_key = "backing_key_cycle_direction_ui"
    _step_seeded = _BACKING_KEY_CYCLE_STEP_UI_SEED_KEY in session
    _dir_seeded = _BACKING_KEY_CYCLE_DIRECTION_UI_SEED_KEY in session
    _apply_queued_key_cycle_widget_seed(session)
    data = get_owner_cycle_session(session, owner)
    # The radios show the remembered choice on every run. They unmount while Off, and on the run that turns cycling
    # On again Streamlit still holds a stale entry under their keys: a setdefault left it alone, the remounted radios
    # came back as Semitone / Up and overwrote the saved Whole tone / Down. The saved choice wins, then the live cycle
    # session, then the defaults (only when nothing was ever chosen). A queued seed (settings reset, reanchor) has
    # already set this run's value. A user's own click updates the saved choice in its callback first.
    _want_step, _want_dir = remembered_key_cycle_settings(session, data)
    if not _step_seeded:
        session[step_key] = _want_step
    if not _dir_seeded:
        session[dir_key] = _want_dir

    # Practice Key drift while On → rebuild sequence from the new saved key.
    live_pk = str(current_backing_owner_practice_key(session) or "").strip()
    data = get_owner_cycle_session(session, owner)
    if (
        active
        and data
        and data.get("enabled")
        and live_pk
        and not _keys_equivalent(str(data.get("base_practice_key") or ""), live_pk)
    ):
        reanchor_key_cycle_from_practice_key(session, new_key=live_pk)
        data = get_owner_cycle_session(session, owner)
        active = is_cycle_active(session)
        # Keep radios aligned with the reanchored session (no spurious reset).
        if data:
            _apply_queued_key_cycle_widget_seed(session)
            session["_kc_cycle_settings_applied"] = (
                int(data.get("interval") or 1),
                str(data.get("direction") or "up"),
                str(data.get("cycle_id") or ""),
            )

    # Sub-controls only while Key cycling is On (Off/On radio stays above).
    if not on:
        return

    # Interval on its own row (three choices), Direction below it.
    c1 = c2 = None

    def _on_cycle_interval_or_direction_change() -> None:
        """User flipped Interval/Direction → rebuild sequence from saved Practice Key."""
        mag = cycle_interval_for_step_name(session.get(step_key))
        direc = str(session.get(dir_key) or "up")
        session[BACKING_KEY_CYCLE_STEP_KEY] = cycle_step_name_for_interval(mag)
        session[BACKING_KEY_CYCLE_DIRECTION_KEY] = (
            "down" if str(direc).lower() == "down" else "up"
        )
        if not is_cycle_active(session):
            return
        # A "change" to the cycle's own settings is not a change. A click elsewhere (the card's
        # Resume) posts every widget's value, and a radio the server had set itself can then report
        # one: acceptance run 2026-11-21 on 07fcbf5e (Karaoke Set, 390 px) -- about 2 s after Resume
        # this callback reset the cycle playing D minor to its first key under a new cycle id, with
        # the same Fourths / Ascending it already had.
        live = get_owner_cycle_session(session, resolve_cycle_owner(session)) or {}
        if (
            live.get("enabled")
            and int(live.get("interval") or 0) == int(mag)
            and str(live.get("direction") or "up") == str(session[BACKING_KEY_CYCLE_DIRECTION_KEY])
        ):
            _log_cycle_key_write(
                session,
                trigger="settings_change_same_as_cycle_ignored",
                old_key=str(live.get("current_playback_key") or ""),
                new_key=str(live.get("current_playback_key") or ""),
                cycle_id=str(live.get("cycle_id") or ""),
                pass_id=live.get("pass_id"),
                extra={"interval": int(mag), "direction": str(session[BACKING_KEY_CYCLE_DIRECTION_KEY])},
            )
            return
        reset_key_cycle_position_for_settings(
            session,
            interval=mag,
            direction=session[BACKING_KEY_CYCLE_DIRECTION_KEY],
        )

    class _Row:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    with (c1 or _Row()):
        st.radio(
            "Interval",
            options=list(CYCLE_INTERVAL_BY_STEP),
            format_func=lambda v: CYCLE_STEP_LABELS.get(str(v), str(v)),
            key=step_key,
            horizontal=True,
            on_change=_on_cycle_interval_or_direction_change,
        )
        session[BACKING_KEY_CYCLE_STEP_KEY] = (
            normalize_cycle_step_name(session.get(step_key)) or CYCLE_STEP_SEMITONE
        )
    with (c2 or _Row()):
        st.radio(
            "Direction",
            options=["up", "down"],
            format_func=lambda v: "Ascending" if str(v) == "up" else "Descending",
            key=dir_key,
            horizontal=True,
            on_change=_on_cycle_interval_or_direction_change,
        )
        session[BACKING_KEY_CYCLE_DIRECTION_KEY] = str(session.get(dir_key) or "up")

    # Interval / direction change → keep On, reset position to saved Practice Key.
    # Skip when cycle_id just bumped (PK reanchor / settings apply) so widget
    # remount defaults cannot wipe the new sequence.
    data = get_owner_cycle_session(session, owner)
    if data and data.get("enabled"):
        mag = cycle_interval_for_step_name(session.get(BACKING_KEY_CYCLE_STEP_KEY))
        direc = str(session.get(BACKING_KEY_CYCLE_DIRECTION_KEY) or "up")
        applied = session.get("_kc_cycle_settings_applied")
        cur_id = str(data.get("cycle_id") or "")
        if (
            isinstance(applied, tuple)
            and len(applied) >= 3
            and str(applied[2] or "")
            and str(applied[2]) != cur_id
        ):
            # Identity bump already carried a new cycle — adopt id, but if the
            # Interval/Direction radios disagree with session data, honor UI.
            data_mag = int(data.get("interval") or mag)
            data_dir = str(data.get("direction") or direc)
            if (data_mag != mag or data_dir != direc) and _reconcile_keeps_live_cycle(
                session, data, reason="identity_bump_ui_differs", applied=applied,
                ui_interval=mag, ui_direction=direc,
            ):
                pass
            elif data_mag != mag or data_dir != direc:
                reset_key_cycle_position_for_settings(
                    session,
                    interval=mag,
                    direction=direc,
                )
                data = get_owner_cycle_session(session, owner)
                session["_kc_cycle_settings_applied"] = (
                    int((data or {}).get("interval") or mag),
                    str((data or {}).get("direction") or direc),
                    str((data or {}).get("cycle_id") or ""),
                )
            else:
                session["_kc_cycle_settings_applied"] = (
                    data_mag,
                    data_dir,
                    cur_id,
                )
        elif (
            isinstance(applied, tuple)
            and len(applied) >= 2
            and (int(applied[0]) != mag or str(applied[1]) != direc)
            and _reconcile_keeps_live_cycle(
                session, data, reason="applied_differs_from_ui", applied=applied,
                ui_interval=mag, ui_direction=direc,
            )
        ):
            pass
        elif (
            isinstance(applied, tuple)
            and len(applied) >= 2
            and (int(applied[0]) != mag or str(applied[1]) != direc)
        ):
            reset_key_cycle_position_for_settings(
                session,
                interval=mag,
                direction=direc,
            )
            data = get_owner_cycle_session(session, owner)
            session["_kc_cycle_settings_applied"] = (
                int((data or {}).get("interval") or mag),
                str((data or {}).get("direction") or direc),
                str((data or {}).get("cycle_id") or ""),
            )
        elif not isinstance(applied, tuple):
            # First paint while On: record without resetting.
            session["_kc_cycle_settings_applied"] = (
                int(data.get("interval") or mag),
                str(data.get("direction") or direc),
                cur_id,
            )
            # If radios disagree with session on first paint after a cold start,
            # prefer session (already seeded above).
        elif (int(data.get("interval") or 1) != mag or str(data.get("direction") or "") != direc) and (
            _reconcile_keeps_live_cycle(
                session, data, reason="cycle_differs_from_ui", applied=applied,
                ui_interval=mag, ui_direction=direc,
            )
        ):
            pass
        elif int(data.get("interval") or 1) != mag or str(data.get("direction") or "") != direc:
            # Applied matches UI but session drifted (should be rare).
            reset_key_cycle_position_for_settings(
                session,
                interval=mag,
                direction=direc,
            )
            data = get_owner_cycle_session(session, owner)
            session["_kc_cycle_settings_applied"] = (
                int((data or {}).get("interval") or mag),
                str((data or {}).get("direction") or direc),
                str((data or {}).get("cycle_id") or ""),
            )

    prefs = spelling_prefs_from_session(session)
    with st.expander("Key Spelling", expanded=True):
        pref_cols = st.columns(5)
        for i, (sharp, flat) in enumerate(ENHARMONIC_SPELLING_PAIRS):
            pair = f"{sharp}/{flat}"
            with pref_cols[i % 5]:
                choice_spell = st.radio(
                    pair,
                    options=[sharp, flat],
                    index=0 if prefs.get(pair, flat) == sharp else 1,
                    key=f"backing_key_spell__{pair}",
                    horizontal=True,
                    label_visibility="visible",
                )
                prefs[pair] = str(choice_spell)
        _prior_prefs = spelling_prefs_from_session(session)
        session[BACKING_KEY_SPELLING_PREFS_KEY] = prefs
        if data and data.get("enabled") and _prior_prefs != prefs:
            # Spelling is notation only: same position, same sounding pitch, same
            # audio and timing. Every label, chart and the Live Mission Example
            # are re-read with the new spelling (the cycle's own concert tokens,
            # which identify the prepared takes, are left alone).
            reproject_key_cycle_display(session, force=True)


def _toggle_key_cycle_pause_resume(session: dict[str, Any]) -> None:
    """Toggle transport from callback-time state before the next render."""
    from backing_transport_intent import continue_playback, pause_playback

    data = get_owner_cycle_session(session) or {}
    if session.get("_kc_cycle_finished_final"):
        # The final key's take completed and the cycle ended: nothing to pause or resume (the
        # button is disabled; a press that raced the re-render lands here). Resuming would
        # replay the completed final take. The card's Play starts a new cycle from the first key.
        return
    held = str(data.get("status") or "") == STATUS_HELD
    user_stopped = bool(session.get("_backing_transport_user_stopped"))
    if held or user_stopped:
        # Intent first: Resume with pending settings rebuilds through
        # note_key_cycle_arrangement_settings_changed, which reads it.
        continue_playback(session, reason="key_cycle_resume")
        resume_key_cycle(session)
    else:
        pause_playback(session, reason="key_cycle_pause")
        pause_key_cycle(session, user=True)


def _stop_key_cycle_from_button(session: dict[str, Any]) -> None:
    """Stop: Key Cycling off, pending advances cancelled, Practice Key context back.

    Runs before the script (a callback), so it cannot be lost to a rerun. The
    page's teardown mounts the disabled player in this same run (the flags
    below), which cancels the dual-buffer and any prepared handoff.
    """
    # Widget callbacks run before the page applies the card's command, so a card
    # Pause / Resume pressed just before this Stop is still pending here. Applied
    # after the Stop, that Resume started playback again (browser trace
    # 2026-11-14: Stop at +1.4 s, the earlier Resume applied at +3.2 s). Stop
    # supersedes it: commit it unapplied (its echo also clears the card's own
    # pending intent). A Play is not touched.
    try:
        from backing_card_commands import commit_card_command, drop_carried_card_play, pending_card_command

        _card_action, _card_token = pending_card_command(session)
        if _card_action in ("pause", "resume") and _card_token:
            commit_card_command(session, _card_token)
        drop_carried_card_play(session)  # Stop outranks a Play carried over a rerun
    except Exception:
        pass
    stop_key_cycle(session)
    session["_kc_force_player_off"] = True
    session["_kc_player_needs_teardown"] = True
    # The Stop's force-off must win on the next controls render. The click that
    # stops also posts every widget's value; a radio the server had no value for
    # then "changes" to On in this same callback batch and marks a user toggle,
    # which let the force-off be cancelled and started a new cycle 2 s after
    # Stop (browser trace 2026-11-14, 4/4 with a Resume still pending).
    session["_kc_explicit_stop_force_off"] = True


def _step_key_cycle_from_button(session: dict[str, Any], steps: int) -> None:
    """Server-side Previous / Next (the bridge takes the clicks once it is installed).

    While paused the cycle moves and stays paused (see _hold_after_paused_navigation).
    """
    from backing_transport_intent import PAUSED, continue_playback, transport_intent

    data = get_owner_cycle_session(session)
    paused = transport_intent(session) == PAUSED or str((data or {}).get("status") or "") == STATUS_HELD
    if not paused:
        continue_playback(session, reason="key_cycle_next" if steps > 0 else "key_cycle_previous")
    if steps > 0:
        advance_key_cycle_now(session)
    else:
        previous_key_cycle_now(session)
    if paused:
        _hold_after_paused_navigation(session)


def render_backing_key_cycle_playback_bar(st: Any, session: dict[str, Any]) -> None:
    """Compact Pause / Previous / Next / Turn off + key sequence near the player."""
    if not is_cycle_active(session):
        return
    session["backing_key_cycle_enabled"] = True
    data = get_owner_cycle_session(session) or {}
    pending_sounding = str(
        data.get("current_playback_key") or temporary_playback_key(session) or ""
    ).strip()
    # While next audio prepares, keep showing the last confirmed audible key.
    audible = ""
    try:
        conf = session.get("_kc_last_playing_confirm")
        if isinstance(conf, dict):
            audible = str(conf.get("key") or "").strip()
    except Exception:
        audible = ""
    settings_pending = key_cycle_settings_pending(session)
    preparing_key = bool(session.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY)) and bool(
        audible
    ) and not _keys_equivalent(audible, pending_sounding)
    # Arrangement auto-apply (BPM/Feel/scope): same key, still regenerating.
    preparing_arr = False
    try:
        from songs.key_state import BACKING_NEEDS_REGEN

        preparing_arr = bool(session.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY)) and bool(
            session.get(BACKING_NEEDS_REGEN)
        )
    except Exception:
        preparing_arr = bool(session.get(BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY)) and bool(
            session.get("backing_needs_regen")
        )
    preparing = preparing_key or preparing_arr
    # Settings / PK change pending Play: distinguish still-playing audio from selection.
    pending_vs_audible = bool(
        settings_pending
        and audible
        and pending_sounding
        and not _keys_equivalent(audible, pending_sounding)
    )
    sounding = audible if (preparing_key or pending_vs_audible) else pending_sounding
    saved = str(data.get("base_practice_key") or current_backing_owner_practice_key(session)).strip()
    held = str(data.get("status") or "") == STATUS_HELD
    user_stopped = bool(session.get("_backing_transport_user_stopped"))
    # Stopped and paused both offer Resume; button must match held audio state.
    # The label must also not claim a live, pausable session before any audio
    # has ever been mounted: right after Play / turning cycling on, the first
    # take can still be synthesizing in the background for many seconds with
    # nothing loaded into the live buffer yet (ground-truth timeline: kc-buf-0
    # stayed src-less while this label already read "Pause"). Only
    # _kc_current_static_url is authoritative here — it is the exact value fed
    # into the dual-buffer's current_url. _last_backing_wav_path is a leftover
    # filesystem path from a prior (possibly non-cycling) take that survives
    # start_key_cycle()'s 12-run URL-adoption suppression window, so it is not
    # a reliable signal that anything has actually been loaded.
    has_mounted_audio = bool(str(session.get("_kc_current_static_url") or "").strip())
    from backing_transport_intent import STOPPED as _TRANSPORT_STOPPED, transport_intent

    # After Stop there is no session to pause, resume or step: the card's Play
    # starts a new one from the first cycle key.
    transport_stopped = transport_intent(session) == _TRANSPORT_STOPPED
    if transport_stopped:
        pause_label = "Pause"
    elif held or user_stopped:
        pause_label = "Resume"
    elif not has_mounted_audio:
        pause_label = "Starting…"
    else:
        pause_label = "Pause"
    sequence = cycle_key_sequence(session)
    display_labels = project_cycle_sequence_labels(session, sequence=sequence)
    chart_mode = cycle_chart_mode(session)
    reading_now = project_cycle_display_key(
        session, sounding or pending_sounding or saved or "C"
    )
    # Highlight the selected/pending key for next Play; mark audible separately when it differs.
    idx = 0
    for i, key_tok in enumerate(sequence):
        if _keys_equivalent(key_tok, pending_sounding if (preparing_key or pending_vs_audible) else sounding):
            idx = i
            break
    else:
        idx = cycle_sequence_index(session)

    chips = []
    for i, key_tok in enumerate(sequence):
        concert_attr = html_escape(key_tok)
        display_label = (
            display_labels[i] if i < len(display_labels) else key_tok
        )
        visible = html_escape(display_label)
        is_pending = _keys_equivalent(key_tok, pending_sounding)
        is_audible = bool(audible) and _keys_equivalent(key_tok, audible)
        # data-key stays concert so JS handoff highlight matches audio identity.
        # The chips are no longer shown (the console shows Current / Next); the
        # page script still reads them as the sequence and the highlighted key.
        if is_pending and (preparing_key or pending_vs_audible) and not is_audible:
            chips.append(
                f'<span class="ui-key-cycle-chip ui-key-cycle-chip-pending" data-pending="1"'
                f' data-key="{concert_attr}" data-display="{visible}">{visible}</span>'
            )
        elif i == idx or (is_pending and not pending_vs_audible and not preparing_key):
            chips.append(
                f'<span class="ui-key-cycle-chip ui-key-cycle-chip-on" data-current="1"'
                f' data-key="{concert_attr}" data-display="{visible}">{visible}</span>'
            )
        elif is_audible and pending_vs_audible:
            chips.append(
                f'<span class="ui-key-cycle-chip ui-key-cycle-chip-audible" data-audible="1"'
                f' data-key="{concert_attr}" data-display="{visible}">{visible}</span>'
            )
        else:
            chips.append(
                f'<span class="ui-key-cycle-chip" data-key="{concert_attr}"'
                f' data-display="{visible}">{visible}</span>'
            )

    cycle_id = str(data.get("cycle_id") or session.get("_kc_cycle_id") or "").strip()
    seq_joined = ",".join(sequence)
    display_joined = ",".join(display_labels)
    capo_line = ""
    shape_tonic_attr = ""
    if chart_mode == "shape":
        # The one capo source (shared with the cycle Lead Sheet and the in-app sheet).
        capo_proj = cycle_shape_projection(
            session, sounding or pending_sounding or saved or "C"
        )
        if capo_proj:
            selected_shape = str(capo_proj["shape_tonic"])
            if selected_shape:
                shape_tonic_attr = f' data-shape-tonic="{html_escape(selected_shape)}"'
            # Hidden hooks: the page script refreshes the fret on a seamless
            # handoff; the console shows the musician-facing readout.
            capo_line = (
                f'<span class="kc-sr">Guitar shape '
                f'<strong class="ui-key-cycle-shape-tonic">{html_escape(selected_shape)}</strong>'
                f'<span> · current capo fret </span>'
                f'<strong class="ui-key-cycle-capo-fret" data-kc-capo-fret="1">'
                f'{int(capo_proj["capo_fret"])}</strong></span>'
            )
    # The audible buffer is stale while settings wait for Play/Resume or the new
    # anchor's / arrangement's WAV is still being generated: the page script must not
    # un-pause it on Resume.
    _pk_regen_at = session.get("_kc_pk_regen_pending")
    _pk_regen_live = False
    try:
        import time as _t_hold

        _pk_regen_live = bool(_pk_regen_at) and (_t_hold.time() - float(_pk_regen_at) < 120.0)
    except Exception:
        _pk_regen_live = False
    hold_stale_attr = (
        ' data-hold-stale="1"' if (settings_pending or _pk_regen_live or preparing_arr) else ""
    )

    # ---- Console: Current / Next / Sounding (+ capo) and the transport. ----
    import json as _json

    from key_cycle_console import (
        CONSOLE_CSS,
        CONSOLE_PAUSED,
        CONSOLE_PLAYING,
        CONSOLE_STARTING,
        CONSOLE_STOPPED,
        _pretty,
        console_model,
        console_readout_html,
        live_mission_model,
        render_live_mission_panel,
    )

    if transport_stopped:
        console_status = CONSOLE_STOPPED
    elif held or user_stopped:
        console_status = CONSOLE_PAUSED
    elif not has_mounted_audio:
        console_status = CONSOLE_STARTING
    else:
        console_status = CONSOLE_PLAYING
    current_concert = sounding or pending_sounding or saved or "C"
    model = console_model(session, current_concert=current_concert, status=console_status)
    notes: list[str] = []
    if preparing_arr and not preparing_key:
        notes.append("preparing arrangement…")
    if preparing_key:
        notes.append("preparing next…")
    if pending_vs_audible:
        notes.append("next Play: " + _pretty(pending_sounding))
    if settings_pending and not pending_vs_audible:
        notes.append("cycle settings pending Play")
    notes_html = (
        f'<div class="kc-console-note">{html_escape(" · ".join(notes))}</div>' if notes else ""
    )
    pretty_labels = [_pretty(x) for x in model.get("labels") or []]
    pretty_sounding = [_pretty(x) for x in model.get("sounding_labels") or []]
    bar_html = (
        CONSOLE_CSS
        + f'<div class="ui-key-cycle-playbar kc-console" data-cycle-id="{html_escape(cycle_id)}" '
        f'data-status="{html_escape(console_status)}" '
        f'data-seq="{html_escape(seq_joined)}" '
        f'data-display-seq="{html_escape(display_joined)}" '
        f'data-kc-labels="{html_escape(_json.dumps(pretty_labels))}" '
        f'data-kc-sounding-labels="{html_escape(_json.dumps(pretty_sounding))}" '
        f'data-kc-capos="{html_escape(_json.dumps(model.get("capo_labels") or []))}" '
        f'data-chart-mode="{html_escape(chart_mode)}"{shape_tonic_attr}{hold_stale_attr} '
        f'role="group" aria-label="Key Cycling">'
        f'<span class="kc-sr">Sounding <strong class="ui-key-cycle-sounding">{html_escape(sounding) or "—"}</strong></span>'
        f"{capo_line}"
        f"{console_readout_html(model)}"
        f"{notes_html}"
        f'<div class="ui-key-cycle-seq" aria-hidden="true">{"".join(chips)}</div></div>'
    )

    live = None
    try:
        live = live_mission_model(session, current_concert=model.get("current_concert") or current_concert)
    except Exception:
        live = None

    def _columns(spec: list[int]) -> list[Any]:
        try:
            return list(st.columns(spec, gap="medium"))
        except TypeError:
            return list(st.columns(len(spec)))

    class _Here:
        def __enter__(self):
            return self

        def __exit__(self, *_a):
            return False

    left: Any = None
    right: Any = None
    if live is not None:
        left, right = _columns([5, 6])[:2]

    stop_clicked = False
    with (left if left is not None else _Here()):
        try:
            st.html(bar_html)
        except Exception:
            st.markdown(bar_html, unsafe_allow_html=True)
        st.markdown(KC_TRANSPORT_CSS, unsafe_allow_html=True)
        try:
            row = st.container(horizontal=True, key="kc_transport_row", gap="small")
        except (AttributeError, TypeError):
            row = _Here()
        with row:
            # The bridge normally takes Previous / Next / Pause in the browser
            # (see __kcStepBtnHandler / __kcPauseBtnHandler, matched by these
            # keys); these server paths only run before it is installed.
            # Callbacks, not `if st.button: ...; st.rerun()`: a press made while
            # that rerun was running was dropped.
            # No ``help=`` tooltips here: Streamlit renders a button with a
            # tooltip twice (a visible one in the tooltip wrapper and a hidden
            # copy without handlers), and page scripts that look a transport
            # button up by its key could take the dead copy. The labels say it.
            def _btn(label: str, key: str, **kw: Any) -> bool:
                try:
                    return bool(st.button(label, key=key, width="stretch", **kw))
                except TypeError:
                    return bool(st.button(label, key=key, use_container_width=True, **kw))

            _btn(
                "Previous Key",
                "backing_key_cycle_prev_btn",
                icon=":material/skip_previous:",
                disabled=transport_stopped,
                on_click=_step_key_cycle_from_button,
                args=(session, -1),
            )
            _btn(
                pause_label,
                "backing_key_cycle_pause_btn",
                # The page script swaps this icon with the label as playback changes.
                icon=KC_PAUSE_ICON if pause_label != "Resume" else KC_RESUME_ICON,
                type="primary",
                on_click=_toggle_key_cycle_pause_resume,
                args=(session,),
                disabled=transport_stopped,
            )
            _btn(
                "Next Key",
                "backing_key_cycle_advance_btn",
                icon=":material/skip_next:",
                disabled=transport_stopped,
                on_click=_step_key_cycle_from_button,
                args=(session, 1),
            )
            # A callback, like Previous / Next / Pause: a button's True value
            # lives for one run only, and an earlier st.rerun() in that run (the
            # pass bridge after an ack) used to swallow the Stop press.
            # Not "Stop": this one ends Key Cycling (cycling off, the Practice Key context back),
            # unlike the card's "Stop Backing Track", which stops the audio and keeps cycling on.
            _btn(
                "Stop Key Cycling",
                "backing_key_cycle_stop_btn",
                icon=":material/stop:",
                on_click=_stop_key_cycle_from_button,
                args=(session,),
            )
    if not is_cycle_active(session):
        return
    if live is not None and right is not None:
        with right:
            render_live_mission_panel(st, session, live)


KC_TRANSPORT_CSS = """
<style>
/* Player-style transport in the app palette: a dark navy pill, gold centre
   control (the app's gold primary), purple-edged step buttons. */
[class*="st-key-kc_transport_row"]{gap:.45rem!important;flex-wrap:nowrap!important;align-items:center!important;
  background:linear-gradient(160deg,#0f172a 0%,#211e54 100%);border:1px solid rgba(250,204,21,.28);
  border-radius:999px;padding:.4rem .55rem!important;margin-top:.45rem;box-shadow:0 8px 22px rgba(30,27,75,.3)}
[class*="st-key-kc_transport_row"] > div{flex:1 1 0!important;min-width:0!important}
[class*="st-key-kc_transport_row"] button{min-height:2.7rem;border-radius:999px!important;white-space:nowrap;
  padding-left:.35rem!important;padding-right:.35rem!important;font-weight:800!important;
  background:rgba(255,255,255,.06)!important;border:1px solid rgba(139,92,246,.55)!important;color:#eef2ff!important}
[class*="st-key-kc_transport_row"] button *{color:inherit!important}
[class*="st-key-kc_transport_row"] button:hover:not(:disabled){border-color:#facc15!important;color:#ffffff!important}
[class*="st-key-kc_transport_row"] button:focus-visible{outline:2px solid #facc15!important;outline-offset:2px}
[class*="st-key-kc_transport_row"] button:disabled{opacity:.45!important}
[class*="st-key-backing_key_cycle_pause_btn"] button{background:linear-gradient(180deg,#fbbf24 0%,#f59e0b 100%)!important;
  border:2px solid #facc15!important;color:#3b2300!important;box-shadow:0 0 0 3px rgba(250,204,21,.18)}
[class*="st-key-backing_key_cycle_stop_btn"] button{border-color:rgba(248,113,113,.65)!important;color:#fecaca!important}
@media (max-width:480px){
  /* Icon-only on a phone; the label stays as the accessible name. */
  [class*="st-key-backing_key_cycle_prev_btn"] button p,
  [class*="st-key-backing_key_cycle_advance_btn"] button p,
  [class*="st-key-backing_key_cycle_stop_btn"] button p{position:absolute!important;width:1px!important;height:1px!important;
    overflow:hidden!important;clip:rect(0 0 0 0)!important;white-space:nowrap!important}
  [class*="st-key-kc_transport_row"] button{font-size:.86rem!important}
}
</style>
"""


def html_escape(text: str) -> str:
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
        .replace('"', "&quot;")
    )


__all__ = [
    "KC_PRE_KARAOKE_SET_KEY",
    "key_cycle_in_karaoke_set",
    "karaoke_now_singing_cycle_key",
    "key_cycle_karaoke_set_started",
    "key_cycle_karaoke_set_ended",
    "BACKING_KEY_CYCLE_CONTINUE_PLAY_KEY",
    "BACKING_KEY_CYCLE_DIRECTION_KEY",
    "BACKING_KEY_CYCLE_PASS_FINISHED_KEY",
    "BACKING_KEY_CYCLE_PASS_FINISHED_LABEL",
    "BACKING_KEY_CYCLE_PREPARED_KEY",
    "BACKING_KEY_CYCLE_SESSIONS_KEY",
    "BACKING_KEY_CYCLE_SETTINGS_PENDING_KEY",
    "BACKING_KEY_CYCLE_START_KEY",
    "BACKING_KEY_CYCLE_STEP_KEY",
    "BACKING_KEY_SPELLING_PREFS_KEY",
    "CYCLE_OWNERS",
    "ENHARMONIC_SPELLING_PAIRS",
    "KEY_CYCLE_PERSIST_KEYS",
    "KEY_CYCLE_TOOLTIP",
    "OWNER_CATALOG",
    "OWNER_COMPOSITION",
    "OWNER_CUSTOM",
    "OWNER_JAM_GENERATOR",
    "OWNER_MISSION",
    "OWNER_SBI_ACTIVE",
    "OWNER_SBI_COMPOSITION",
    "OWNER_SBI_CUSTOM",
    "OWNER_STYLE_JAM",
    "STATUS_HELD",
    "STATUS_OFF",
    "STATUS_RUNNING",
    "STATUS_STOPPED",
    "adopt_sounding_key_at_pause",
    "advance_key_cycle_now",
    "apply_backing_key_cycle",
    "arm_key_cycle_prefetch",
    "arrangement_fingerprint_from_signature",
    "arrangement_timing_fingerprint",
    "arrangement_timing_fingerprints_match",
    "prepared_cycle_arrange_fingerprint",
    "assert_practice_key_unchanged",
    "clear_key_cycle_prepared_audio",
    "consume_cycle_continue_play",
    "consume_key_cycle_settings_pending",
    "clear_settings_pending_if_arrangement_applied",
    "applied_arrangement_matches_selection",
    "arrangement_content_matches_selection",
    "applied_arrangement_ready",
    "audible_follow_timeline",
    "normalize_follow_timeline_to_concert",
    "project_follow_timeline_for_display",
    "tag_follow_timeline_space",
    "display_projection_id",
    "display_projection_bundle",
    "FOLLOW_TIMELINE_SPACE_CONCERT",
    "FOLLOW_TIMELINE_SPACE_DISPLAY",
    "normalize_key_cycle_after_browser_restore",
    "ensure_key_cycle_follows_active_song",
    "key_cycle_live_sidebar",
    "CYCLE_USER_PAUSED",
    "CYCLE_SONG_ID",
    "KC_SETTINGS_ACTIVATION_EPOCH_KEY",
    "stash_audible_arrangement_after_generate",
    "current_backing_owner_practice_key",
    "cycle_chart_mode",
    "cycle_compact_audio_player_html",
    "cycle_concert_practice_key",
    "cycle_key_sequence",
    "cycle_pass_ended_js_snippet",
    "cycle_sequence_index",
    "cycle_sequence_length",
    "cycle_st_audio_ended_bridge_html",
    "cycle_status_lines",
    "cycle_step_semitones",
    "default_spelling_prefs",
    "effective_backing_playback_key",
    "end_key_cycle_on_page_leave",
    "get_owner_cycle_session",
    "is_cycle_active",
    "key_cycle_prefetch_generation",
    "key_cycle_prefetch_still_valid",
    "key_cycle_settings_pending",
    "mark_cycle_next_pass_playing_clock",
    "mark_cycle_next_pass_ready_clock",
    "mark_cycle_pass_ended_clock",
    "maybe_consume_cycle_pass_from_query",
    "next_cycle_playback_key",
    "note_backing_pass_finished",
    "note_key_cycle_arrangement_settings_changed",
    "hard_stop_key_cycle_audio",
    "pause_key_cycle",
    "peek_cycle_key_at_delta",
    "persist_key_cycle_position",
    "prepared_cycle_audio_matches_loops",
    "prepared_cycle_static_url",
    "previous_cycle_playback_key",
    "previous_key_cycle_now",
    "project_cycle_display_chord",
    "project_cycle_display_key",
    "project_cycle_sequence_labels",
    "promote_prepared_cycle_audio",
    "publish_cycle_wav_static_url",
    "ensure_cycle_current_static_url",
    "cycle_audio_publishable",
    "reanchor_key_cycle_from_practice_key",
    "render_backing_key_cycle_compact_audio",
    "render_backing_key_cycle_controls",
    "render_backing_key_cycle_pass_bridge",
    "render_backing_key_cycle_persistent_player",
    "render_backing_key_cycle_playback_bar",
    "render_backing_key_cycle_st_audio_bridge",
    "render_backing_key_cycle_status_banner",
    "reproject_key_cycle_display",
    "should_honor_cycle_off_request",
    "reset_key_cycle_position_for_settings",
    "resolve_cycle_owner",
    "restart_key_cycle_audio",
    "resume_key_cycle",
    "arm_key_cycle_for_explicit_play",
    "spelling_prefs_from_session",
    "start_key_cycle",
    "stop_key_cycle",
    "store_prepared_cycle_audio",
    "sync_key_cycle_after_practice_key_commit",
    "temporary_playback_key",
    "cycle_prefetch_neighbor_keys",
]
