""""Give me an exercise for this song" - answered on the page with the song exercises AMI can actually build.

The question used to reach no solver (Command Center hand-off), so the musician got no answer. AMI's song-aware
exercises each need a kind (guide tones, an arpeggio permutation, a line over one chord), and the existing design does
not guess one, so the answer names the verified chart's options; the follow-up chips are those exact requests, each one
executable (pinned by tests). Used only when every other handler declined and the chart is verified.
"""

from __future__ import annotations

import re
from typing import Any

from music_coach_ami.types import CoachIntent, CoachResponse

_GENERIC = re.compile(
    r"^\s*(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:give|show|make|create|write|suggest)\s+(?:me\s+)?(?:an?|some|one)\s+"
    r"(?:(?:good|useful|practice|improvisation|jazz|simple|short)\s+)?(?:exercises?|drills?|practice\s+ideas?|ideas?|things?\s+to\s+practi[cs]e|something\s+to\s+practi[cs]e)\s+"
    r"(?:for|over|on|with)\s+(?:this|the|my|these)\s+(?:song|tune|chart|chords|changes|progression)\s*[?.!]*\s*$",
    re.I,
)


def is_generic_song_exercise_request(question: str) -> bool:
    return bool(_GENERIC.match(str(question or "")))


def handle(question: str, req: Any) -> CoachResponse | None:
    if not is_generic_song_exercise_request(question):
        return None
    ctx = getattr(req, "context", None)
    snap = ((getattr(ctx, "extra", None) or {}).get("chart_snapshot") or {}) if ctx is not None else {}
    sections = snap.get("chart_sections") if isinstance(snap, dict) else None
    title = str(getattr(ctx, "active_song_title", "") or snap.get("chart_title") or "").strip()
    if not (snap.get("chart_verified") and isinstance(sections, dict) and any(sections.values()) and title):
        return None
    first_chord = next((str(c) for chords in sections.values() for c in (chords or []) if str(c).strip()), "")
    lines = [f"Here's what I can build from **{title}**'s chart (in your Practice Key) — pick one:",
             "- **Guide tones through the changes** — the 3rds and 7ths of each chord, so you hear every change."]
    if first_chord:
        lines.append(f"- **A guide tone line over {first_chord}** — one chord, slowly, then move to the next.")
    lines.append("- **An arpeggio permutation over the chart** (saxophone) — chord tones in changing orders through the form.")
    return CoachResponse(
        intent=CoachIntent.SONG_COACHING, direct_answer="\n".join(lines), source_solver="SongExerciseMenu", confidence=0.9,
        suggested_next_action="Tap one of the suggestions below, or ask for it in your own words.",
        diagnostics={"song_exercise_menu": True, "song": title, "first_chord": first_chord},
    )
