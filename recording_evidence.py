"""Which of the performance scores a recording can honestly support (owner 2026-12-17).

A 4-second take of singing and tapping was given Musicality 94, Timing 80, Groove 78 and Technique 75. A score is
shown only where the recording holds enough of the right kind of evidence; otherwise the report says what is
missing. Different categories need different evidence:

* timing / groove: enough time and attacks to follow a beat, and a detected tempo that agrees with the project's
  (or its half / double / triple feel) - a tempo that does not agree cannot be told from poor timing;
* musicality (dynamics and shape): several seconds of real playing, not a few sounds;
* tone / energy: a few seconds of sound;
* pitch: the existing pitch-evidence check, and never for an unpitched drum kit;
* technique: a blend of the others, so it needs both timing and pitch (or, for drums, timing) to be supported.

Pure, deterministic, numpy only.
"""

from __future__ import annotations

import re

from typing import Any

import numpy as np

MIN_SECONDS_TIMING = 12.0
MIN_ACTIVE_SECONDS = 8.0
MIN_ATTACKS_TIMING = 16
MIN_BEATS_TIMING = 8
MIN_SECONDS_ANY = 8.0
#: The detected tempo may be the project's tempo or a whole/triple feel of it; anything else is a mismatch.
# 2:3 and 4:3 are the triplet / dotted-quarter pulses a swing or bossa line is felt in (Blue Bossa at 135 BPM has its
# strongest pulse at ~90 and ~180).
_TEMPO_FAMILY = (0.5, 2.0 / 3.0, 0.75, 1.0, 4.0 / 3.0, 1.5, 2.0)
_TEMPO_TOLERANCE = 0.10


def is_unpitched(instrument: str) -> bool:
    low = str(instrument or "").lower()
    return any(w in low for w in ("drum", "percussion", "cajon", "conga", "bongo"))


def _active_seconds(features: Any) -> float:
    rms = np.asarray(getattr(features, "rms", []), dtype=float)
    duration = float(getattr(features, "duration", 0.0) or 0.0)
    if rms.size == 0 or duration <= 0:
        return 0.0
    loud = float(np.max(rms))
    if loud <= 1e-9:
        return 0.0
    return duration * float(np.mean(rms > 0.1 * loud))


def tempo_agrees(detected: float | None, reference: float | None) -> bool | None:
    """True / False when both tempos are known, None when there is nothing to compare."""
    try:
        d, r = float(detected), float(reference)
    except (TypeError, ValueError):
        return None
    if d <= 0 or r <= 0:
        return None
    return any(abs(d / r / f - 1.0) <= _TEMPO_TOLERANCE for f in _TEMPO_FAMILY)


def tempo_relation_note(detected: float | None, reference: float | None) -> str:
    """A plain note when the detected beat is only RELATED to the project tempo (2:3, 3:4, 4:3, 3:2, half, double).

    Accepting those ratios keeps a swing or bossa line from being called "off tempo", but it must not hide a real
    tempo problem, so the report says what was heard and leaves the musician to confirm it (owner 12-18)."""
    try:
        d, r = float(detected), float(reference)
    except (TypeError, ValueError):
        return ""
    if d <= 0 or r <= 0 or abs(d / r - 1.0) <= _TEMPO_TOLERANCE:
        return ""
    names = {0.5: "half", 2.0 / 3.0: "2:3", 0.75: "3:4", 4.0 / 3.0: "4:3", 1.5: "3:2", 2.0: "double"}
    for f, label in names.items():
        if abs(d / r / f - 1.0) <= _TEMPO_TOLERANCE:
            return (f"The beat heard here (about {d:.0f} BPM) is {label} of the project's {r:.0f} BPM. That is normal for a "
                    "triplet or swing feel; if you actually played faster or slower than the project tempo, set the "
                    "practice tempo to match and record again so timing can be judged.")
    return ""


def score_evidence(features: Any, ctx: dict[str, Any] | None, instrument: str = "") -> dict[str, str]:
    """``{score name: why it is not given}`` for every score this recording cannot support."""
    ctx = ctx or {}
    duration = float(getattr(features, "duration", 0.0) or 0.0)
    active = _active_seconds(features)
    attacks = int(np.size(getattr(features, "onset_times", [])))
    beats = int(np.size(getattr(features, "beat_times", [])))
    out: dict[str, str] = {}

    short = (f"the recording is only {duration:.1f} seconds long and a score needs at least {int(MIN_SECONDS_ANY)} seconds of playing"
             if duration < MIN_SECONDS_ANY else f"only about {active:.0f} seconds of it contains playing")
    if duration < MIN_SECONDS_ANY or active < MIN_SECONDS_ANY * 0.75:  # under ~8 s nothing is a pattern yet
        for k in ("timing", "pitch", "technique", "groove", "musicality", "confidence", "tone"):
            out[k] = f"Not enough to score: {short}."
        return out

    # The tempo the musician was asked to play at comes first (a Mission's practice tempo), then the practice tempo,
    # and only then the song's own reference.
    reference = next((ctx.get(k) for k in ("mission_tempo_bpm", "practice_bpm", "reference_bpm") if ctx.get(k) not in (None, "", 0)), None)
    agrees = tempo_agrees(getattr(features, "tempo", None), reference)
    beat_reason = ""
    if duration < MIN_SECONDS_TIMING or attacks < MIN_ATTACKS_TIMING or beats < MIN_BEATS_TIMING:
        beat_reason = (f"Not enough to score: timing needs at least {int(MIN_SECONDS_TIMING)} seconds with {MIN_ATTACKS_TIMING}+ clear attacks "
                       f"and {MIN_BEATS_TIMING}+ steady beats (this recording has {duration:.0f} seconds, {attacks} attacks, {beats} steady beats).")
    elif agrees is False:
        beat_reason = (f"Not scored: the beat heard in this recording (about {float(features.tempo):.0f} BPM) does not match the "
                       f"project's tempo ({float(reference):.0f} BPM), so poor timing cannot be told from a different tempo.")
    if beat_reason:
        out["timing"] = out["groove"] = beat_reason
    if duration < MIN_SECONDS_TIMING or active < MIN_ACTIVE_SECONDS or attacks < MIN_ATTACKS_TIMING // 2:
        out["musicality"] = (f"Not enough to score: shape and dynamics need several seconds of real playing "
                             f"(this recording has about {active:.0f} seconds of it).")
    players = ctx.get("instruments")
    if isinstance(players, (list, tuple)) and len([p for p in players if str(p).strip()]) >= 2:
        # Several instruments in one file: loudness and note density say nothing about any one player's shape or
        # energy, and one pitch tracker cannot follow several lines. Each instrument is judged from its own
        # recording when it exists, so these are not given as scores (and the 94/100 of a 4-second take is not
        # repeated for a 2-minute duet).
        why = "Not scored: this is a mix of several instruments, so one number would say nothing about any one player."
        for k in ("musicality", "confidence", "pitch", "tone"):
            out[k] = why
    if is_unpitched(instrument):
        out["pitch"] = "Not scored: a drum kit has no pitch."
    elif str(getattr(features, "pitch_evidence", "high")) not in ("high", "limited"):
        out["pitch"] = "Not enough to score: too few clear, steady notes to measure pitch."
    if "timing" in out and "pitch" in out:
        out["technique"] = "Not scored: technique blends timing and pitch, and neither could be measured."
    return {k: v for k, v in out.items() if v}


def unscored_note(withheld: dict[str, str]) -> str:
    """One plain sentence naming what could not be scored (the first reason stands for the rest)."""
    if not withheld:
        return ""
    names = {"timing": "timing", "pitch": "pitch", "technique": "technique", "groove": "groove", "musicality": "musicality",
             "confidence": "energy", "tone": "tone"}
    first = next(iter(withheld.values()))
    what = ", ".join(names.get(k, k) for k in withheld)
    return f"Not scored: {what}. {first.replace('Not enough to score: ', '').replace('Not scored: ', '').capitalize()}"


# ----------------------------------------------------------------------------------------- one story, not two
_GROOVE_PAT = [
    (re.compile(r"(?i)prioritize ensemble timing, groove, and interaction\.?"), "prioritize balance and interaction."),
    (re.compile(r"(?i)Most reliable ensemble opportunity: tighten groove/interaction while preserving[^.]*\."),
     "Next step: record again at the project's tempo so timing and groove can be judged."),
    (re.compile(r"(?i)Most reliable ensemble opportunity: tighten [a-z /]+ while preserving[^.]*\."),
     "Next step: record again at the project's tempo so timing and groove can be judged."),
    (re.compile(r"(?i)Ensemble findings prioritize timing cohesion, groove, balance, interaction/space, and musical shape\.?"),
     "Ensemble findings cover balance, interaction/space and musical shape."),
    (re.compile(r"(?i)prioritize ensemble timing, groove, and interaction"), "prioritize balance and interaction"),
]


def reconcile_withheld(result: dict[str, Any]) -> dict[str, Any]:
    """Make the text agree with the scores that were withheld.

    Fixed sentences elsewhere ("prioritize groove", "tighten groove/interaction", "strong musicality 94/100") were
    written for results that HAD those scores. When timing or groove could not be scored, or a mix-level shape
    estimate is not trusted, those sentences contradicted the report (owner 12-17, Blue Bossa).
    """
    withheld = result.get("scores_withheld") or {}
    if not isinstance(withheld, dict):
        return result
    timing_off = bool({"timing", "groove"} & set(withheld))
    for key in ("coach_summary", "biggest_issue", "next_focus"):
        text = result.get(key)
        if not isinstance(text, str) or not text:
            continue
        if timing_off:
            for pat, repl in _GROOVE_PAT:
                text = pat.sub(repl, text)
        if "musicality" in withheld:
            text = re.sub(r"(?i)Ensemble strengths include musicality \(mix-level estimate \d+/100\)\.\s*", "", text)
            text = re.sub(r"(?i)musical shape \(mix-level estimate \d+/100\)", "musical shape", text)
        result[key] = re.sub(r"\s{2,}", " ", text).strip()
    if "musicality" in withheld and str(result.get("most_improved") or "").lower().startswith("musicality"):
        result["most_improved"] = ""
    if timing_off:
        plan = result.get("practice_plan")
        if isinstance(plan, list):
            result["practice_plan"] = [p for p in plan if not (isinstance(p, str) and re.search(r"(?i)\b(shared pulse|groove clash|tighten)", p))]
    return result


_BEAT_SENTENCE = re.compile(r"The beat heard in this recording \(about \d+ bpm\) does not match the project's tempo \(\d+ bpm\), so poor timing cannot be told from a different tempo\.", re.I)


def stems_confirm_project_tempo(result: dict[str, Any]) -> bool:
    """The separate recordings play at the project's tempo (each within 6 %), whatever the mixed sound's beat tracker read."""
    stem = result.get("stem_analysis")
    if not isinstance(stem, dict) or not stem.get("available") or stem.get("other_tempo") or stem.get("tempo_unsure"):
        return False
    diffs = []
    for e in stem.get("instruments") or []:
        if isinstance(e, dict) and e.get("status") == "analysed":
            d = (e.get("measures") or {}).get("tempo_difference_pct")
            if isinstance(d, (int, float)):
                diffs.append(abs(float(d)))
    return bool(diffs) and max(diffs) <= 6.0


def explain_mix_tempo_with_stems(result: dict[str, Any]) -> dict[str, Any]:
    """When the mixed sound's beat tracker disagrees with the project but the instruments' own recordings agree with
    it, say that the tracker is the unreliable part (a blend of several lines is hard for it) instead of implying the
    players were off tempo or leaving a "tempo mismatch" standing."""
    if not stems_confirm_project_tempo(result):
        return result
    withheld = result.get("scores_withheld") or {}
    if not any("beat heard" in str(v) for v in withheld.values()):
        return result
    note = ("The beat tracker on the mixed sound read a different pulse than the project's tempo; each instrument's own "
            "recording plays at the project's tempo, so timing is judged from those recordings.")
    for k, v in list(withheld.items()):
        if "beat heard" in str(v):
            withheld[k] = "Not scored on the mix: " + note
    cats = result.get("categories")
    if isinstance(cats, dict):
        for k in ("timing", "groove"):
            c = cats.get(k)
            if isinstance(c, dict) and c.get("withheld") and "beat heard" in str(c.get("withheld")):
                c["withheld"] = withheld.get(k, note)
                c["findings"] = [c["withheld"]]
    if isinstance(result.get("coach_summary"), str):
        result["coach_summary"] = _BEAT_SENTENCE.sub(note, result["coach_summary"])
    result["mix_tempo_unreliable"] = True
    return result


__all__ = ["tempo_relation_note", "explain_mix_tempo_with_stems", "stems_confirm_project_tempo", "reconcile_withheld", "score_evidence", "tempo_agrees", "unscored_note", "is_unpitched"]
