"""The Jam Session Generator and Entry & Style Jam forms describe the NEXT jam; they never change the existing one.

User decision 2026-11-28 ("Freeze all"): the form controls define the next generated jam. Editing them must not
change an existing jam's original settings, chords, title or audio. Practising the existing jam happens on Backing:
Practice Key (transposes the current jam), BPM, groove, instrument, scope, repeats and Key Cycling.

So the form's controls have their own keys (the "draft"). The jam's own keys (``improv_jam_*`` / ``improv_style*``,
``jam_control_ownership.CONTROL_KEYS``) keep describing the existing jam -- they change only when Generate makes a
new jam (or a Backing Practice Key change transposes it) -- and every reader of them keeps meaning the jam.
"""

from __future__ import annotations

from typing import Any

GENERATOR = "jam_session_generator"
STYLE_JAM = "style_jam"

# setting -> the form control's own key (what the next Generate uses)
FORM_KEYS: dict[str, dict[str, str]] = {
    GENERATOR: {
        "style": "improv_jam_form_style",
        "key": "improv_jam_form_key",
        "level": "improv_jam_form_difficulty",
        "bpm": "improv_jam_form_bpm",
        "mood": "improv_jam_form_mood",
        "intensity": "improv_jam_form_intensity",
        "ensemble": "improv_jam_form_ensemble",
    },
    STYLE_JAM: {
        "style": "improv_style_form_style",
        "key": "improv_style_form_key",
        "level": "improv_style_form_difficulty",
        "bpm": "improv_style_form_bpm",
        "mood": "improv_style_form_mood",
        "intensity": "improv_style_form_groove",
        # Horn section Off / On (backing_catalog_horns.STYLE_JAM_HORN_CHOICES): On plays the Jazz quintet's horns.
        "horns": "improv_style_form_horns",
    },
}

# setting -> the existing jam's own key
JAM_KEY_KEYS = {GENERATOR: "improv_jam_key", STYLE_JAM: "improv_style_key"}


def jam_state_keys(owner: str) -> dict[str, str]:
    from jam_control_ownership import CONTROL_KEYS

    keys = dict(CONTROL_KEYS.get(owner, {}))
    if owner in JAM_KEY_KEYS:
        keys["key"] = JAM_KEY_KEYS[owner]
    return keys


def _valid(setting: str, value: Any) -> Any:
    if setting == "bpm":
        try:
            v = int(value or 0)
        except (TypeError, ValueError):
            return None
        return v if 40 <= v <= 300 else None
    if setting == "key":
        v = str(value or "").strip()
        return v or None
    try:
        from jam_control_ownership import _control_options, _option

        return _option(value, _control_options()[setting]) or None
    except Exception:
        v = str(value or "").strip()
        return v or None


def seed_generation_form(session: Any, owner: str) -> dict[str, Any]:
    """Before the form is drawn: a control with no value of its own starts from the existing jam's setting.

    A control that holds a value (the musician's choice for the next jam, kept across reruns and pages) is left
    alone. Returns what was assigned."""
    assigned: dict[str, Any] = {}
    state = jam_state_keys(owner)
    for setting, fkey in FORM_KEYS.get(owner, {}).items():
        try:
            have = session.get(fkey)
        except Exception:
            have = None
        if _valid(setting, have) is not None:
            continue
        val = _valid(setting, session.get(state.get(setting, ""))) if setting in state else None
        if val is not None:
            session[fkey] = val
            assigned[fkey] = val
    return assigned


def generation_form_values(session: Any, owner: str) -> dict[str, Any]:
    """What the form shows now (each setting a real option), falling back to the jam's own setting."""
    out: dict[str, Any] = {}
    state = jam_state_keys(owner)
    for setting, fkey in FORM_KEYS.get(owner, {}).items():
        val = _valid(setting, session.get(fkey))
        if val is None and setting in state:
            val = _valid(setting, session.get(state[setting]))
        if val is not None:
            out[setting] = val
    return out


def adopt_generated_settings(session: Any, owner: str, values: dict[str, Any]) -> None:
    """A new jam was generated from ``values``: the jam's own keys describe it (the form already shows it)."""
    state = jam_state_keys(owner)
    for setting, val in (values or {}).items():
        key = state.get(setting)
        if key and val not in (None, "", 0):
            session[key] = val
        fkey = FORM_KEYS.get(owner, {}).get(setting)
        if fkey and val not in (None, "", 0) and session.get(fkey) in (None, ""):
            session[fkey] = val


def generated_configuration(session: Any, owner: str) -> dict[str, Any]:
    """The existing jam's ORIGINAL generation settings, from its own record: style, original key, tempo, mood
    (Atmosphere), intensity, level and (Generator) ensemble. A Backing Practice Key change leaves these alone."""
    try:
        from jam_control_ownership import owner_record, record_control_values

        blob = owner_record(session, owner)
    except Exception:
        return {}
    if blob is None or not (getattr(blob, "section_map", None) or {}):
        return {}
    out = dict(record_control_values(blob, owner))
    keys = getattr(blob, "keys", None)
    tonic = str(getattr(keys, "original_tonic", "") or "").strip() if keys is not None else ""
    mode = str(getattr(keys, "original_mode", "") or "").strip() if keys is not None else ""
    if tonic:
        try:
            from music_theory import key_center_token

            out["key"] = key_center_token(tonic, mode or "major")
        except Exception:
            out["key"] = tonic + ("m" if mode.lower().startswith("min") else "")
    return out


def on_generation_form_change() -> None:
    """A form control changed: it is the next jam's setting and nothing else (no record, no Backing reseal)."""
    return None


__all__ = (
    "FORM_KEYS",
    "GENERATOR",
    "JAM_KEY_KEYS",
    "STYLE_JAM",
    "adopt_generated_settings",
    "generated_configuration",
    "generation_form_values",
    "jam_state_keys",
    "on_generation_form_change",
    "seed_generation_form",
)
