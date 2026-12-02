"""Answers on the page for questions every other handler declines (they used to go to the Command Center hand-off).

Used ONLY when the routed pipeline returned nothing, so no question that is answered today changes. Each answer states
what AMI can actually see and do - never a capability it lacks:

* "Give me an exercise for this song" (and "...over these chords", "...using my uploaded melody", "...over this
  recording", "...over my composition"): the song exercises AMI can build from the VERIFIED chart, with an honest line
  when the question names something AMI cannot read (uploaded files, recordings) or a chart that may not be the one in use.
  The follow-up chips are those exact requests, each pinned executable.
* "...for the current Mission" with no Mission open: says so.
* "What tempo is the backing track?": the chart's tempo, and that the Backing player's own setting is not visible to AMI.
"""

from __future__ import annotations

import re
from typing import Any

from music_coach_ami.types import CoachIntent, CoachResponse

_ASK = r"^\s*(?:please\s+|can\s+you\s+|could\s+you\s+|now\s+)?(?:give|show|make|create|write|suggest|build)\s+(?:me\s+)?(?:an?|some|one)\s+"
_THING = r"(?:(?:good|useful|practice|improvisation|jazz|simple|short)\s+)?(?:exercises?|drills?|practice\s+ideas?|ideas?|licks?|motifs?|things?\s+to\s+practi[cs]e|something\s+to\s+practi[cs]e)"
_GENERIC = re.compile(
    _ASK + _THING + r"\s+(?:for|over|on|with|using|from)\s+(?:this|the|my|these)\s+(?:song|tune|chart|chords|changes|progression)\s*[?.!]*\s*$", re.I)
_UPLOAD = re.compile(_ASK + _THING + r".*\b(?:uploaded|my\s+upload|the\s+pdf|sheet\s+music\s+i)\b", re.I)
_RECORDING = re.compile(_ASK + _THING + r".*\b(?:recording|my\s+take|multitrack|these\s+layers|this\s+track\s+i\s+recorded)\b", re.I)
_COMPOSITION = re.compile(_ASK + _THING + r".*\bmy\s+(?:composition|song\s+i\s+wrote|original)\b", re.I)
_MISSION = re.compile(_ASK + _THING + r".*\b(?:current|this|my|the)\s+mission\b", re.I)
_TEMPO = re.compile(r"^\s*(?:what(?:'s|\s+is)|which)\s+(?:the\s+)?(?:tempo|bpm|speed)\s+(?:of\s+|is\s+)?(?:the\s+)?(?:backing(?:\s+track)?|song|track|this)\b.*$|"
                    r"^\s*what\s+tempo\s+is\s+(?:the\s+)?(?:backing(?:\s+track)?|song|track|this)\b.*$|^\s*how\s+fast\s+is\s+the\s+backing\b.*$", re.I)


def names_unreadable_source(question: str) -> bool:
    """An exercise request built on something AMI cannot read: an uploaded melody / file, or a recording."""
    q = str(question or "")
    return bool(_UPLOAD.match(q) or _RECORDING.match(q))


def names_mission(question: str) -> bool:
    """An exercise request for "the current Mission" (answered honestly up front when no Mission is open)."""
    return bool(_MISSION.match(str(question or "")))


def is_generic_song_exercise_request(question: str) -> bool:
    return bool(_GENERIC.match(str(question or "")))


def _chart(req: Any) -> tuple[str, dict, str]:
    ctx = getattr(req, "context", None)
    snap = ((getattr(ctx, "extra", None) or {}).get("chart_snapshot") or {}) if ctx is not None else {}
    sections = snap.get("chart_sections") if isinstance(snap, dict) and snap.get("chart_verified") else None
    title = str(getattr(ctx, "active_song_title", "") or (snap or {}).get("chart_title") or "").strip()
    sections = sections if isinstance(sections, dict) and any(sections.values()) else {}
    first = next((str(c) for chords in sections.values() for c in (chords or []) if str(c).strip()), "")
    return title, sections, first


def _menu_lines(title: str, first: str) -> list[str]:
    lines = [f"Here's what I can build from **{title}**'s chart (in your Practice Key) — pick one:",
             "- **Guide tones through the changes** — the 3rds and 7ths of each chord, so you hear every change."]
    if first:
        lines.append(f"- **A guide tone line over {first}** — one chord, slowly, then move to the next.")
    lines.append("- **An arpeggio permutation over the chart** (saxophone) — chord tones in changing orders through the form.")
    return lines


def _reply(text: str, *, menu: bool, title: str = "", first: str = "", kind: str) -> CoachResponse:
    diag: dict[str, Any] = {"fallback_answer": kind}
    if menu:
        diag.update(song_exercise_menu=True, song=title, first_chord=first)
    return CoachResponse(intent=CoachIntent.SONG_COACHING, direct_answer=text, source_solver="SongExerciseMenu", confidence=0.85,
                         suggested_next_action="Tap one of the suggestions below, or ask in your own words." if menu else "", diagnostics=diag)


def handle(question: str, req: Any) -> CoachResponse | None:
    q = str(question or "").strip()
    title, sections, first = _chart(req)
    has_chart = bool(sections and title)
    ctx = getattr(req, "context", None)

    if _TEMPO.match(q):
        bpm = getattr(ctx, "tempo_bpm", None)
        head = f"**{title}** is charted at **{bpm} BPM**." if bpm and title else (f"The song is charted at **{bpm} BPM**." if bpm else "")
        tail = ("I can't see the Backing player's own tempo setting or where playback is — the BPM control on the Backing page shows "
                "what is actually playing.")
        return _reply((head + " " + tail).strip(), menu=False, kind="tempo")

    if _MISSION.match(q):
        try:
            from music_coach_ami.exercise_context import mission_authority

            live = bool(mission_authority((getattr(ctx, "extra", None) or {}).get("session_ref") or {}, q).get("active"))
        except Exception:
            live = False
        if not live:
            return _reply("There's no Mission open right now, so I can't build one for it. Open one on **Creative → Missions** "
                          "(pick a chord and generate its example), then ask again.", menu=False, kind="no_mission")
        return None

    note = ""
    if _UPLOAD.match(q):
        note = "I can't read uploaded melodies or sheet music yet — I only see the active song's chart, not the file's notes."
    elif _RECORDING.match(q):
        note = "I can't listen to or analyze recordings yet — I only see the active song's chart, not what was recorded."
    elif _COMPOSITION.match(q):
        note = (f"I build from the **active song's** chart{f' (**{title}**)' if title else ''}. If your composition should be the "
                "one, make it the active song first, then ask again.")
    elif not _GENERIC.match(q):
        return None
    if not has_chart:
        return _reply((note + " " if note else "") + "Load a song on **Song Selection** and I'll build exercises from its chart.",
                      menu=False, kind="no_chart") if note else None
    lines = ([note, ""] if note else []) + _menu_lines(title, first)
    return _reply("\n".join(lines), menu=True, title=title, first=first, kind="menu")
