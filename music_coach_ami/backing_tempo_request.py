"""AMI tempo commands on Backing (AMI M3, owner 2026-12-13; interface agreed with Backing the same day).

On the Backing page, with an AMI exercise shown, bare tempo wording ("slow it down", "make it faster", "set it to 120 BPM", "slow
the band down by 10 BPM", "half speed", "back to the original tempo") changes the BAND's tempo through Backing's own helper -
Backing is the only tempo authority and AMI keeps no tempo state. Wording that names the material ("slow the lick down", "make the
exercise slower") changes only the exercise's tempo marking. Density words ("busier", "sixteenth-note run", "easier notes") are note
revisions, never tempo. Off Backing nothing here runs.
"""

from __future__ import annotations

import re
from typing import Any, Callable, Mapping, MutableMapping

# Where Backing's helper lives once written (Backing sends the name; until then it is feature-detected and AMI says to use
# Backing's BPM control).
HELPER_CANDIDATES: tuple[tuple[str, str], ...] = (("backing_ami_tempo", "request_ami_backing_bpm"),
                                                  ("songs.bpm_state", "request_ami_backing_bpm"))

_TEMPO = re.compile(r"\b(?:slow(?:er)?|fast(?:er)?|quick(?:er)?|speed\s+(?:it\s+)?up|tempo|bpm|half[\s-]*(?:speed|time|tempo)|"
                    r"double[\s-]*(?:speed|time|tempo)|original\s+(?:tempo|speed)|default\s+(?:tempo|speed))\b", re.I)
_DENSITY = re.compile(r"\bbusier\b|\bdenser\b|\bsixteenths?\b|\b16ths?\b|\brun\b|\bmore\s+notes\b|\bfewer\s+notes\b|\beasier\s+notes\b|"
                      r"\brhythm\w*\b|\bnotes?\s+(?:faster|slower)\b|\bfaster\s+notes\b", re.I)
_MATERIAL = re.compile(r"\b(?:lick|exercise|melody|line|improvisation|solo|phrase|notation|marking|written|tune\s+it)\b", re.I)
_BAND = re.compile(r"\b(?:band|backing|accompaniment|track|groove|music|song)\b", re.I)


def parse(question: str) -> dict[str, Any] | None:
    """{"target": "band" | "material", "request": {...}} for a tempo command, None for anything else (density is not tempo)."""
    q = str(question or "").strip()
    if not q or not _TEMPO.search(q):
        return None
    if _DENSITY.search(q) and not re.search(r"\bbpm\b|\btempo\b", q, re.I):
        return None
    low = q.lower()
    target = "band" if _BAND.search(low) or not _MATERIAL.search(low) else "material"
    m = re.search(r"\b(?:to|at)\s+(\d{2,3})\b(?:\s*bpm)?|\b(\d{2,3})\s*bpm\b", low)
    by = re.search(r"\bby\s+(\d{1,3})\s*(?:bpm|beats?)?\b", low)
    if re.search(r"\b(?:original|default|normal|song'?s)\s+(?:tempo|speed)\b|\bback\s+to\s+(?:the\s+)?(?:original|normal)\b", low):
        req: dict[str, Any] = {"default": True}
    elif re.search(r"\bhalf[\s-]*(?:speed|time|tempo)\b", low):
        req = {"factor": 0.5}
    elif re.search(r"\bdouble[\s-]*(?:speed|time|tempo)\b", low):
        req = {"factor": 2.0}
    elif m and not by:
        req = {"bpm": int(m.group(1) or m.group(2))}
    else:
        sign = -1 if re.search(r"\bslow\w*\b|\bdown\b|\bless\b", low) else 1
        req = {"delta": sign * (int(by.group(1)) if by else 10)}
    return {"target": target, "request": req}


def on_backing_with_exercise(session: Mapping[str, Any]) -> bool:
    try:
        from music_coach_context import resolve_coach_source_page
        from ami_backing_exercise import ACTIVE_KEY

        return resolve_coach_source_page(session) == "backing" and isinstance(session.get(ACTIVE_KEY), dict)
    except Exception:
        return False


def backing_helper() -> Callable[..., dict[str, Any]] | None:
    import importlib

    for mod, name in HELPER_CANDIDATES:
        try:
            fn = getattr(importlib.import_module(mod), name, None)
        except Exception:
            continue
        if callable(fn):
            return fn
    return None


def request_band_tempo(session: MutableMapping[str, Any], request: dict[str, Any]) -> dict[str, Any] | None:
    """Backing's answer ({"applied_bpm", "previous_bpm", "clamped", "state", "message"}) or None when its helper is not available."""
    fn = backing_helper()
    if fn is None:
        return None
    out = fn(session, dict(request), reason="ami_tempo_command")
    return dict(out) if isinstance(out, Mapping) else None


def describe(result: Mapping[str, Any]) -> str:
    """Backing's own truth, worded without claiming more: applied / being prepared / restarts (Key Cycling); a stopped band only
    plays at the new tempo on the next Play (Backing's message says so)."""
    bpm = int(result.get("applied_bpm") or 0)
    prev = result.get("previous_bpm")
    state = str(result.get("state") or "")
    head = f"**Band tempo {prev} → {bpm} BPM**" if prev else f"**Band tempo {bpm} BPM**"
    how = {"applied": "applied", "preparing": "being prepared - the current take keeps playing until the new one is ready, then it switches",
           "restart": "Key Cycling restarts the current key at the new tempo"}.get(state, state or "requested")
    msg = str(result.get("message") or "").strip()
    clamp = " (limited to Backing's range)" if result.get("clamped") else ""
    return f"{head}{clamp}: {how}." + (f" {msg}" if msg else "")
