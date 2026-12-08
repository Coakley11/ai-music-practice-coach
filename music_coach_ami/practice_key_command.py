"""An explicit "Set the Practice Key to C minor now" (owner 2026-12-07): change the session's CONCERT Practice Key at once, through
Backing's own Practice Key control (``backing_practice_key_control.commit_backing_practice_key`` - the same write as choosing it on
Backing). Only a command naming the Practice Key does this; "transpose this exercise to C minor Practice Key" is a transposition (read
as concert C minor) and leaves the session alone. The song's Original Key is never written.
"""

from __future__ import annotations

import re
from typing import Any, Mapping

_KEY = r"(?P<tonic>[A-Ga-g])\s*(?P<acc>#|♯|b|♭|-?\s*sharp|-?\s*flat)?\s*(?P<mode>major|minor|maj|min|m)?(?![A-Za-z])"
_PK = r"practice[\s-]*key"
_COMMANDS = (
    re.compile(rf"^\s*(?:please\s+)?(?:set|change|switch|move|put)\s+(?:the\s+|my\s+)?{_PK}\s+(?:to|into|in)\s+{_KEY}", re.I),
    re.compile(rf"^\s*(?:please\s+)?make\s+{_KEY}\s*(?:the\s+|my\s+)?(?:new\s+)?{_PK}\b", re.I),
)


def _clean(v: object) -> str:
    return str(v or "").strip()


def parse(question: str) -> str:
    """The concert key token ("Cm", "Bb", "F#m") an explicit Practice Key command names, else ''."""
    q = _clean(question)
    for rx in _COMMANDS:
        m = rx.search(q)
        if not m:
            continue
        acc = re.sub(r"[\s-]", "", (m.group("acc") or "").lower())
        acc = {"#": "#", "♯": "#", "sharp": "#", "b": "b", "♭": "b", "flat": "b"}.get(acc, "")
        mode = (m.group("mode") or "").lower()
        return m.group("tonic").upper() + acc + ("m" if mode in ("minor", "min", "m") else "")
    return ""


def handle(question: str, session_state: Any) -> Any:
    """A CoachResponse after changing the Practice Key, or None when the question is not such a command."""
    token = parse(question)
    if not token or not isinstance(session_state, Mapping):
        return None
    import ami_backing_exercise as abe
    from music_coach_ami.exercise_revision import _response

    before = abe.live_practice_key(session_state)
    label = abe.key_label(token)
    base = {"practice_key_command": True, "practice_key_requested": token, "practice_key_before": before}
    if abe.same_key(token, before):
        return _response(f"The Practice Key is already **{label}** (concert), so nothing changed.", [],
                         next_action="Ask for an exercise, or open Backing.", diag={**base, "practice_key_changed": False})
    if abe.practice_key_locked(session_state):
        return _response(f"**Fixed Key is on**, so the Practice Key stays **{abe.key_label(before)}** (concert) — nothing changed.", [],
                         next_action="Turn Fixed Key off on Backing, then ask again.",
                         diag={**base, "practice_key_changed": False, "practice_key_refused": abe.FIXED_KEY_REFUSAL})
    mode_refusal = abe.practice_key_mode_refusal(session_state, token)
    if mode_refusal:
        from music_theory import key_mode

        other = token[:-1] if token.endswith("m") else token + "m"
        return _response(f"I can't set it to **{label}**: {mode_refusal}, so the Practice Key stays **{abe.key_label(before)}** (concert).",
                         [f"Ask for **{abe.key_label(other)}** instead (the {key_mode(other)} key on the same note)."],
                         next_action=f"Say “Set the Practice Key to {abe.key_label(other)} now”, or transpose the exercise instead.",
                         diag={**base, "practice_key_changed": False, "practice_key_refused": mode_refusal})
    try:   # committed through Backing's own control as this answer appears (the start of the next run, before any key control)
        abe.queue_practice_key(session_state, token, reason="ami_command")
        committed = token
    except Exception as exc:
        return _response(f"I couldn't change the Practice Key ({type(exc).__name__}), so it is still **{abe.key_label(before)}**.", [],
                         next_action="Change it on Backing's Practice Key control.",
                         diag={**base, "practice_key_changed": False, "practice_key_error": f"{type(exc).__name__}: {exc}"[:200]})
    steps = [f"Backing, its chords and Key Cycling now start from **{abe.key_label(committed)}**; the song's Original Key is unchanged."]
    try:
        from music_coach_ami import key_request_frame as krf

        frame = krf.frame_for("", session_state)
        if frame.written_steps:
            minor = committed.endswith("m")
            tonic = committed[:-1] if minor else committed
            written = krf.readable(krf._pc(tonic) + frame.written_steps, "minor" if minor else "major")
            steps.append(f"On your {frame.instrument} that reads **{abe.key_label(written + ('m' if minor else ''))}** written.")
    except Exception:
        pass
    try:
        from music_coach_ami import conversation_state as cs

        ver = cs.current_version(session_state)
        own = abe.exercise_concert_key((ver or {}).get("exercise")) if ver else ""
        if own and abe.practice_target(ver.get("exercise")) and not abe.same_key(own, committed):
            steps.append(f"Your working AMI exercise is in **{abe.key_label(own)}**: Practice with Backing plays it there and sets the "
                         f"Practice Key to {abe.key_label(own)}. To practice it in {abe.key_label(committed)}, ask “transpose this "
                         f"exercise to {abe.key_label(committed)} Practice Key”.")
    except Exception:
        pass
    return _response(f"**Practice Key set to {abe.key_label(committed)}** (concert) — it was {abe.key_label(before) or 'not set'}.",
                     steps, next_action="Open Backing, or ask for an exercise in this key.",
                     diag={**base, "practice_key_changed": True, "practice_key_after": committed})
