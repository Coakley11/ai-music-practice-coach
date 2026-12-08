"""How AMI reads the key in "transpose this to C minor" (owner 2026-12-07).

Without a qualifier the key is read in the frame the player is looking at:
* Written Key Charts ON (a transposing instrument): the instrument's WRITTEN key - tenor "C minor" sounds B-flat minor;
* Shape Key Charts ON (guitar with capo): the SHAPE key - with the capo kept where it is, "C minor" sounds C minor + the capo fret;
* otherwise: concert.
"Concert C minor", "C minor Practice Key" and "sounding C minor" always mean concert; "written" / "shape" name their frame outright.

The exercise's sounding pitches stay canonical: the frame only decides which CONCERT key the request means. The frame used is
recorded with the version (instrument, chart view, offset, capo fret), so the answer and Practice with Backing can say exactly what
was meant. Nothing here writes session state.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from typing import Any, Mapping

_CONCERT = re.compile(r"\bconcert(?:[\s-]*(?:pitch|key))?\b|\bpractice[\s-]+key\b|\bsounding\b", re.I)
_WRITTEN = re.compile(r"\bwritten\b|\bas\s+(?:i|it)\s+reads?\b", re.I)
_SHAPE = re.compile(r"\bshape(?:[\s-]+key)?\b", re.I)
_PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}


def _clean(v: object) -> str:
    return str(v or "").strip()


def _pc(tonic: str) -> int:
    t = _clean(tonic)
    return (_PC[t[0].upper()] + sum({"#": 1, "b": -1}.get(ch, 0) for ch in t[1:])) % 12


@dataclass(frozen=True)
class KeyFrame:
    frame: str              # "concert" | "written" | "shape"
    explicit: bool          # the request named its frame ("concert", "Practice Key", "written", "shape")
    instrument: str         # what the player had selected: "Tenor saxophone (Bb)", "Piano", "Guitar" ...
    written_steps: int      # written minus concert, mod 12 (tenor 2, alto 9); 0 for a concert-pitch instrument
    capo_fret: int          # shape frame only: the capo fret kept while the key changes
    chart_view: str         # "written" | "shape" | "concert" - the chart view on screen when AMI got the request

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def concert_pc(self, asked_pc: int) -> int:
        if self.frame == "written":
            return (asked_pc - self.written_steps) % 12
        if self.frame == "shape":
            return (asked_pc + self.capo_fret) % 12
        return asked_pc % 12

    def shown_pc(self, concert_pc: int) -> int:
        """The key as the player reads it in THIS frame, for a concert key."""
        if self.frame == "written":
            return (concert_pc + self.written_steps) % 12
        if self.frame == "shape":
            return (concert_pc - self.capo_fret) % 12
        return concert_pc % 12


def _transposing_type(session: Mapping[str, Any]) -> str:
    inst = _clean(session.get("instrument"))
    try:
        from instrument_transposition import is_transposing_instrument, selected_transposing_type

        if is_transposing_instrument(inst):
            return _clean(selected_transposing_type(dict(session), inst)) or inst
    except Exception:
        pass
    return ""


def _written_steps(type_label: str) -> int:
    if not type_label:
        return 0
    try:
        from instrument_transposition import semitone_steps_for_label

        return int(semitone_steps_for_label(type_label)) % 12
    except Exception:
        return 0


def _written_charts_on(session: Mapping[str, Any]) -> bool:
    try:
        from instrument_transposition import chart_in_instrument_key

        return bool(chart_in_instrument_key(dict(session)))
    except Exception:
        return bool(session.get("show_chart_in_instrument_key"))


def _live_concert_key(session: Mapping[str, Any]) -> str:
    try:
        from music_coach_ami.chart_context_reader import resolve_live_coach_practice_key

        key, _src = resolve_live_coach_practice_key(dict(session) if not isinstance(session, dict) else session)
        if _clean(key):
            return _clean(key)
    except Exception:
        pass
    return _clean(session.get("display_key") or session.get("practice_key"))


def _shape_fret(session: Mapping[str, Any]) -> int | None:
    """The capo fret while Shape Key Charts are on for a guitar, else None."""
    if _clean(session.get("instrument")) != "Guitar":
        return None
    try:
        from guitar_capo import CAPO_ENABLED_KEY, CAPO_SHAPE_KEY, capo_fret_for_shape, shape_tonic_only
    except Exception:
        return None
    shape = _clean(session.get(CAPO_SHAPE_KEY))
    if not session.get(CAPO_ENABLED_KEY) or not shape:
        return None
    concert = _live_concert_key(session)
    if not concert:
        return None
    try:
        tonic = concert[:-1] if concert.endswith("m") and len(concert) > 1 else concert
        return int(capo_fret_for_shape(tonic, shape_tonic_only(shape))) % 12
    except Exception:
        return None


def frame_for(question: str, session: Mapping[str, Any] | None) -> KeyFrame:
    """The frame in which the key named in ``question`` is meant (see the module docstring)."""
    s = session if isinstance(session, Mapping) else {}
    q = _clean(question)
    t_type = _transposing_type(s)
    steps = _written_steps(t_type)
    fret = _shape_fret(s)
    view = "shape" if fret is not None else ("written" if t_type and steps and _written_charts_on(s) else "concert")
    instrument = t_type or _clean(s.get("instrument")) or "your instrument"
    if _CONCERT.search(q):
        frame, explicit = "concert", True
    elif _SHAPE.search(q) and fret is not None:
        frame, explicit = "shape", True
    elif _WRITTEN.search(q) and t_type and steps:
        frame, explicit = "written", True
    else:
        frame, explicit = view, False
    return KeyFrame(frame=frame, explicit=explicit, instrument=instrument, written_steps=steps if t_type else 0,
                    capo_fret=int(fret or 0), chart_view=view)


def readable(pc: int, mode: str) -> str:
    from music_coach_ami import imported_transform as tx

    return tx.readable_tonic(pc % 12, "minor" if mode == "minor" else "major")


def concert_tonic(frame: KeyFrame, asked_tonic: str, mode: str) -> str:
    """The concert tonic (readable spelling) the request means."""
    return readable(frame.concert_pc(_pc(asked_tonic)), mode)


def _mode_word(mode: str) -> str:
    return "minor" if mode == "minor" else "major"


def pretty(tonic: str) -> str:
    return _clean(tonic).replace("b", "♭").replace("#", "♯") if len(_clean(tonic)) > 1 else _clean(tonic)


def confirmation(frame: KeyFrame, concert_tonic_name: str, mode: str, *, notation_instrument: str = "") -> str:
    """One line naming both keys: what the notation shows and what Backing will sound (the Practice Key it sets)."""
    m = _mode_word(mode)
    concert = f"{pretty(concert_tonic_name)} {m}"
    if frame.frame == "written":
        shown = readable(frame.shown_pc(_pc(concert_tonic_name)), mode)
        return (f"Notation: **{pretty(shown)} {m}** written for {notation_instrument or frame.instrument} · sounding / Practice Key "
                f"with Backing: **{concert}** (concert)")
    if frame.frame == "shape":
        shown = readable(frame.shown_pc(_pc(concert_tonic_name)), mode)
        return (f"Shape key: **{pretty(shown)} {m}** (capo {frame.capo_fret}) · sounding / Practice Key with Backing: **{concert}**"
                " (concert)")
    note = f" (written for {notation_instrument})" if notation_instrument and frame.written_steps else ""
    return f"Sounding / Practice Key with Backing: **{concert}** (concert){note}"
