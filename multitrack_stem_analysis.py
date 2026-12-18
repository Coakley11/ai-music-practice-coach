"""Package 4: coaching each instrument from its own separate Multitrack recording.

When a Multitrack mix sent with **Send to AI Coaching** is analysed (the musician presses **Analyze
ensemble**), the finished mix is analysed exactly as before. In addition, each instrument that is
audible in that mix is read back from the session (``mt_tracks``), checked against the fingerprint
recorded at Send, and heard as itself:

* **Drums** - time, groove, accents and fills. No pitch, tuning or melody is ever measured.
* **Lead instruments** (flute, saxophones, trumpet, clarinet, trombone, voice, violin) - tuning and held
  notes (only with enough clearly heard notes), time, phrasing and breath, and how even the volume is.
* **Piano, guitar, bass and others** - time and volume. Tuning and single notes are not judged: several
  notes sound at once (or too low), and one microphone cannot tell them apart.

Then the band together (``multitrack_stem_ensemble``), said once. The wording is in ``multitrack_stem_coaching``.

Each recording is decoded once and its pitch is followed once. The measurements are kept in the session by the
recording's fingerprint, so analysing again - with another level, focus or mixer setting - does not listen again.

Deterministic: no network, no paid AI, nothing uploaded or stored outside the session. The result is a small
plain dict (``stem_analysis``) that the dashboard renders; no audio is kept in it.
"""

from __future__ import annotations

from typing import Any, Callable, Mapping

import re
import numpy as np

from multitrack_stem_coaching import coach_signal, other_tempo_line, unsure_tempo_line
from multitrack_time_feel import settle_shared_tempo
from multitrack_stem_ensemble import ensemble_measures, stem_signal
from multitrack_stem_manifest import (
    LAYER_UNAVAILABLE_LINE,
    STATUS_EXCLUDED,
    STATUS_OK,
    resolve_session_stems,
)

#: Same key media_multitrack_export_catalog.ANALYSIS_EXPORT_HANDOFF_ID_KEY names (read only here).
_HANDOFF_ID_KEY = "_analysis_export_handoff_id"
#: Same key as media_multitrack_export_catalog.ANALYSIS_EXPORT_IDENTITY_KEY (the handoff's tempo lives there).
_HANDOFF_IDENTITY_KEY = "analysis_multitrack_export_identity"
#: Measurements of the recordings heard in this session, by fingerprint (session only, never saved).
MEASURES_KEY = "_mt_stem_measures"
_MEASURES_VERSION = 2
_MEASURES_MAX = 12

SECTION_INDIVIDUAL_TITLE = "Individual instruments (from your separate recordings)"
SECTION_BAND_TITLE = "The band together (finished mix)"

_COULD_NOT_READ = ("Could not be analysed from the separate recording; feedback for it comes from the finished mix "
                   "only.")
_ONLY_ONE = "Only one instrument could be read from its separate recording, so playing together is not measured this time."

Progress = Callable[[float, str], Any]


# --------------------------------------------------------------------------- small helpers
def _num(value: Any, default: float = 0.0) -> float:
    try:
        out = float(value)
    except (TypeError, ValueError):
        return default
    return out if np.isfinite(out) else default


def level_of(ctx: Mapping[str, Any]) -> str:
    text = str(ctx.get("level") or "").strip().lower()
    return "Beginner" if text.startswith("beg") else "Advanced" if text.startswith("adv") else "Intermediate"


def bleed_note(monitor_count: Any) -> str:
    """Short, and only when other parts really were playing through the speakers."""
    if int(_num(monitor_count)) <= 0:
        return ""
    return "Other parts were playing while this was recorded, so some of their sound may be in it."


def focuses_for_instrument(ctx: Mapping[str, Any], instrument: str) -> list[str]:
    """This instrument's own Practice Focuses (the per-instrument mapping); never another instrument's."""
    mapping = ctx.get("instrument_focuses")
    if not (isinstance(mapping, Mapping) and instrument in mapping):
        return []
    value = mapping.get(instrument)
    try:
        from recording_analysis_context import coerce_focus_list

        return list(coerce_focus_list(value))
    except Exception:
        value = value if isinstance(value, (list, tuple)) else [value]
        return [str(x).strip() for x in value if str(x or "").strip()]


def _jsonable(value: Any) -> Any:
    if isinstance(value, Mapping):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_jsonable(v) for v in value]
    if isinstance(value, np.generic):
        return value.item()
    if isinstance(value, np.ndarray):
        return [_jsonable(v) for v in value.tolist()]
    return value


def _resolve_bpm(resolved: Mapping[str, Any], session_state: Any, ctx: Mapping[str, Any],
                 mix_result: Mapping[str, Any] | None) -> float | None:
    candidates: list[Any] = [resolved.get("bpm")]
    ident = session_state.get(_HANDOFF_IDENTITY_KEY)
    if isinstance(ident, Mapping):
        candidates.append(ident.get("bpm"))
    candidates += [ctx.get("reference_bpm"), ctx.get("practice_bpm"), (mix_result or {}).get("tempo")]
    return next((v for v in (_num(c) for c in candidates) if 30.0 <= v <= 320.0), None)


def _measured(layer: Mapping[str, Any], store: dict[str, Any]) -> dict[str, Any]:
    """This recording's measurements: from the session when the same audio was heard before, else measured now."""
    fingerprint = str(layer.get("fingerprint") or "")
    key = f"{_MEASURES_VERSION}|{fingerprint}|{layer.get('instrument')}"
    sig = store.pop(key, None) if fingerprint else None
    if not isinstance(sig, dict):
        sig = stem_signal(layer)
    if fingerprint:
        store[key] = sig                               # most recently used last
        while len(store) > _MEASURES_MAX:
            store.pop(next(iter(store)))
    # Placement, gain and name belong to this mix, not to the recording.
    placement = _num(layer.get("placement_sec"))
    gain = layer.get("gain")
    return {**sig, "name": str(layer.get("name") or layer.get("instrument") or ""), "placement_sec": placement,
            "gain": 1.0 if gain is None else _num(gain, 1.0), "song_onsets": np.asarray(sig["onsets"]) + placement}


def _add_song_lines(entry: dict[str, Any], sig: Mapping[str, Any], layer: Mapping[str, Any], chart: Mapping[str, Any],
                    *, level: str, bpm: float | None, session_state: Any) -> None:
    """What this line does with the song's chords and its own ideas - only for single-line instruments, and only
    with the chart it was recorded to. Never raises: without it the report is simply the report."""
    if sig.get("kind") != "lead" or not chart.get("bars"):
        return
    try:
        from multitrack_song_coaching import chart_for_player, harmony_lines, line_facts

        player = chart_for_player(chart, str(entry.get("instrument") or ""), recorded_key=str(layer.get("recorded_key") or ""),
                                  session_state=session_state)
        facts = line_facts(sig, player, bpm)
        well, improve = harmony_lines(facts, level=level)
        if level == "Beginner" and (entry.get("improve") or any(
                n.get("note") and n["note"] in (entry.get("findings") or []) for n in entry.get("focus_notes") or [])):
            improve = []                                     # one thing to work on is enough for a Beginner
        entry["song_well"], entry["song_improve"] = well, improve
        entry["findings"] = list(entry.get("findings") or []) + well + [i["what"] for i in improve]
        if not facts.ok and facts.why and facts.why != "no chord chart":
            entry["not_judged"] = list(entry.get("not_judged") or []) + [f"notes against the chords ({facts.why})"]
    except Exception:
        return


# --------------------------------------------------------------------------- the session's recordings
def analyze_session_stems(
    session_state: Any,
    ctx: Mapping[str, Any],
    *,
    export_id: str,
    mix_result: Mapping[str, Any] | None = None,
    progress: Progress | None = None,
    signals_out: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """The ``stem_analysis`` block: per-instrument results plus the band together, or one honest reason.

    ``signals_out`` (optional) receives the measurements of every recording that was heard.
    """
    def tell(done: float, text: str) -> None:
        if progress is not None:
            try:
                progress(max(0.0, min(1.0, done)), text)
            except Exception:
                pass

    resolved = resolve_session_stems(session_state, export_id=export_id)
    if not resolved.get("available"):
        return {"available": False, "reason": str(resolved.get("reason") or ""), "instruments": [], "ensemble": {}}

    bpm = _resolve_bpm(resolved, session_state, ctx, mix_result)
    meter = str(resolved.get("meter") or ctx.get("time_signature") or "4/4")
    level = level_of(ctx)
    store = session_state.get(MEASURES_KEY)
    store = dict(store) if isinstance(store, Mapping) else {}
    layers = [x for x in (resolved.get("layers") or []) if isinstance(x, Mapping)]
    total = sum(1 for x in layers if x.get("status") == STATUS_OK)
    instruments: list[dict[str, Any]] = []
    signals: list[dict[str, Any]] = signals_out if signals_out is not None else []
    heard: list[tuple[dict[str, Any], dict[str, Any], Mapping[str, Any]]] = []
    for layer in layers:
        name = str(layer.get("name") or layer.get("instrument") or "")
        base = {"slot": str(layer.get("slot") or ""), "name": name, "instrument": str(layer.get("instrument") or "")}
        status = layer.get("status")
        if status == STATUS_EXCLUDED:
            why = str(layer.get("excluded_reason") or "left out")
            instruments.append({**base, "status": "excluded",
                                "note": f"Not in your finished mix ({why}), so it was not analysed."})
            continue
        if status != STATUS_OK:
            instruments.append({**base, "status": "unavailable", "note": LAYER_UNAVAILABLE_LINE})
            continue
        tell(len(signals) / (total + 1), f"Listening to {name} ({len(signals) + 1} of {total})…")
        try:
            sig = _measured(layer, store)
            if sig["duration"] < 1.0:
                raise ValueError("no readable audio")
            focuses = focuses_for_instrument(ctx, base["instrument"])
            entry = {**base, "kind": sig["kind"], "status": "analysed", "focuses": focuses,
                     "bleed_note": bleed_note(layer.get("monitor_count")),
                     "placement": str(layer.get("placement_mode") or "")}
            signals.append(sig)
            instruments.append(entry)
            heard.append((entry, sig, layer))
        except Exception:
            instruments.append({**base, "status": "unavailable", "note": _COULD_NOT_READ})
    # Coached together: recordings made at another tempo than the project's are recognised first.
    other_tempo = settle_shared_tempo(signals, bpm)
    try:
        from multitrack_time_feel import unsure_tempo_names

        unsure = [] if other_tempo else unsure_tempo_names(signals, bpm)
    except Exception:
        unsure = []
    for entry, sig, layer in heard:
        try:
            entry.update(coach_signal(sig, level=level, bpm=bpm, meter=meter, focuses=entry["focuses"]))
            _add_song_lines(entry, sig, layer, resolved.get("chart") or {}, level=level, bpm=bpm, session_state=session_state)
        except Exception:
            entry.update(status="unavailable", note=_COULD_NOT_READ)
    try:
        session_state[MEASURES_KEY] = store
    except Exception:
        pass

    tell(total / (total + 1), "Listening to the band together…")
    if len(signals) >= 2:
        ens = ensemble_measures(signals, bpm=bpm, level=level)
        try:
            from multitrack_song_coaching import conversation_lines

            talk = [] if (other_tempo or unsure) else conversation_lines(signals, level=level, bpm=bpm)
        except Exception:
            talk = []
        well = (talk + [x for x in ens["well"] if not talk or "take turns" not in x and "converse" not in x])
        well = well[: {"Beginner": 1, "Advanced": 3}.get(level, 2)]
        ensemble = {
            "well": well,
            "improve": ens["improve"],
            "ideas": ens["ideas"],
            "findings": well + ens["improve"] + ens["ideas"],
            "same_pulse": ens["same_pulse"] if any("same beat" in w or "same pulse" in w or "one time feel" in w for w in well) else [],
            "shared_pulse": {k: v for k, v in ens["shared_pulse"].items() if k != "findings"},
            "balance_db": dict(ens["balance"]["levels_db"]),
            "overlap": list(ens["space"]["pairs"]),
            "dynamic_shape_db": list(ens["dynamic_shape"].get("quarters_db") or []),
        }
    else:
        ensemble = {"well": [], "improve": [], "findings": [_ONLY_ONE]}
    tempo_line = other_tempo_line(other_tempo, level=level, bpm=bpm, everyone=len(other_tempo) == len(signals))
    if not tempo_line and unsure:
        tempo_line = unsure_tempo_line(unsure, level=level, bpm=bpm, everyone=len(unsure) == len(signals))
    if tempo_line:
        ensemble["improve"] = [tempo_line] + list(ensemble["improve"])
        ensemble["findings"] = [tempo_line] + [x for x in ensemble["findings"] if x != _ONLY_ONE]

    # "Steady time" is said once, for the band, not again for every player who was part of it.
    for entry in instruments:
        if entry.get("name") in (ensemble.get("same_pulse") or []) and "time" in (entry.get("well_keys") or []):
            rest = [w for w, k in zip(entry["well"], entry["well_keys"]) if k != "time"]
            if rest or entry.get("improve") or entry.get("focus_notes"):
                entry["well"] = rest

    return _jsonable({
        "available": True,
        "reason": "",
        "source": "separate_recordings",
        "other_tempo": list(other_tempo),
        "tempo_unsure": list(unsure),
        "level": level,
        "bpm": bpm,
        "meter": meter,
        "include_backing": bool(resolved.get("include_backing")),
        "instruments": instruments,
        "ensemble": ensemble,
    })


def attach_stem_analysis(
    result: dict[str, Any],
    session_state: Any,
    ctx: Mapping[str, Any],
    *,
    progress: Progress | None = None,
) -> dict[str, Any]:
    """Add ``stem_analysis`` to a finished-mix result. The mix analysis itself is left as it was."""
    out = dict(result or {})
    try:
        export_id = str(session_state.get(_HANDOFF_ID_KEY) or "").strip()
        out["stem_analysis"] = analyze_session_stems(
            session_state, ctx, export_id=export_id, mix_result=result, progress=progress
        )
    except Exception:
        from multitrack_stem_manifest import REASON_NOT_LOADED

        out["stem_analysis"] = {"available": False, "reason": REASON_NOT_LOADED, "instruments": [], "ensemble": {}}
    # The finished-mix summary says it cannot tell the instruments apart ("no isolated stems"). True of the
    # mix; when the separate recordings were analysed too, say where the per-instrument coaching is instead.
    if (out.get("stem_analysis") or {}).get("available"):
        summary = str(out.get("coach_summary") or "")
        out["coach_summary"] = summary.replace(
            "(no isolated stems).",
            "(this summary is about the finished mix; each instrument is coached from its own recording "
            "in \u201cIndividual instruments\u201d).",
        )
        # Owner 2026-12-17: never "individual recordings analysed" in one section and "no isolated stems" in another.
        # Every mix-level sentence says it is about the finished mix, and where the instruments' own coaching is.
        for key in list(out):
            if key != "stem_analysis":
                out[key] = _mix_scope(out[key])
    try:
        from recording_evidence import explain_mix_tempo_with_stems

        explain_mix_tempo_with_stems(out)
    except Exception:
        pass
    return out


_MIX_SCOPE = (
    (re.compile(r"\(no isolated stems?(?: for this part)?\)"),
     "(finished mix only; each instrument's own recording is coached under \u201cIndividual instruments\u201d)"),
    (re.compile(r"\bwithout isolated stems?\b"), "from the finished mix alone"),
    (re.compile(r"\bunless an isolated stem is (?:available|used)\b"), "from the finished mix alone"),
    (re.compile(r"\bno isolated stems?\b"), "the finished mix alone"),
)


def _mix_scope(value: Any) -> Any:
    """Reword 'no isolated stems' wherever the finished-mix analysis says it, once separate recordings were analysed."""
    if isinstance(value, str):
        for rx, text in _MIX_SCOPE:
            value = rx.sub(text, value)
        return value
    if isinstance(value, list):
        return [_mix_scope(v) for v in value]
    if isinstance(value, dict):
        return {k: _mix_scope(v) for k, v in value.items()}
    return value


__all__ = [
    "MEASURES_KEY",
    "SECTION_BAND_TITLE",
    "SECTION_INDIVIDUAL_TITLE",
    "analyze_session_stems",
    "attach_stem_analysis",
    "bleed_note",
    "focuses_for_instrument",
    "level_of",
]
