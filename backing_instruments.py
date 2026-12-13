"""Backing instruments: the musician's per-instrument choices for the backing band (owner 2026-12-11 / 2026-12-12).

Every instrument has one of three settings:

* **Auto** (the default): available. The arranger decides whether it plays in this song and section.
* **Off**: never plays in this song's backing.
* **Always**: the musician asked for it, so the arranger seats it even where it would not have chosen it.

Kept apart from both of these is whether the instrument is actually **playing in the take**, which is the arranger's
automatic choice (:func:`record_playing` / :func:`playing`).

* The Backing page's Advanced playback settings is the only place these are chosen. Multitrack uses the same
  choices when it creates or recreates a backing (owner 2026-12-12).
* The choices belong to one activation of the active song. They survive navigation and reload, and reset to Auto
  when another song becomes active or on Reset to Default.
* The renderer gets them as one compact string (:func:`spec`). The string is "" while everything is on Auto, so the
  take's identity (:func:`tag`) and the rendered audio stay byte-for-byte what they were before this module existed.

Part 1 covers the guitars, the winds, the strings and the Latin percussion. Piano, bass and drums come in Part 2.
"""

from __future__ import annotations

import threading
import zlib
from dataclasses import dataclass
from typing import Any, Mapping, MutableMapping

AUTO = "auto"
OFF = "off"
ALWAYS = "always"
SETTINGS = (AUTO, OFF, ALWAYS)
LABELS = {AUTO: "Auto", OFF: "Off", ALWAYS: "Always"}

#: Version of the identity tag; a change of meaning makes every customised take a new take.
TAG_VERSION = 1

STATE_KEY = "_backing_instruments"
"""``{"epoch": int, "choices": {instrument: "off" | "always"}}``. It is saved with Music's state; Auto is absence."""


@dataclass(frozen=True)
class Instrument:
    id: str
    label: str
    group: str
    note: str = ""  # when it can play, shown under its row


GROUPS = (("guitars", "Guitars"), ("winds", "Winds"), ("strings", "Strings and percussion"))

INSTRUMENTS: tuple[Instrument, ...] = (
    Instrument("electric_guitar", "Electric guitar", "guitars", "Rock groove"),
    Instrument("acoustic_steel", "Steel-string guitar", "guitars", "where the groove uses an acoustic guitar"),
    Instrument("acoustic_nylon", "Nylon-string guitar", "guitars", "Bossa nova, Latin and ballad grooves"),
    Instrument("archtop_guitar", "Jazz guitar", "guitars", "jazz and blues grooves"),
    Instrument("trumpet", "Trumpet", "winds"),
    Instrument("trombone", "Trombone", "winds"),
    Instrument("alto", "Alto saxophone", "winds"),
    Instrument("tenor", "Tenor saxophone", "winds"),
    Instrument("soprano", "Soprano saxophone", "winds"),
    Instrument("baritone", "Baritone saxophone", "winds"),
    Instrument("clarinet", "Clarinet", "winds"),
    Instrument("flute", "Flute", "winds"),
    Instrument("strings", "Strings", "strings"),
    Instrument("latin_percussion", "Latin percussion", "strings", "Samba and Latin jazz"),
)
BY_ID = {i.id: i for i in INSTRUMENTS}
WINDS = tuple(i.id for i in INSTRUMENTS if i.group == "winds")
GUITARS = tuple(i.id for i in INSTRUMENTS if i.group == "guitars")
#: The band's one acoustic-style guitar seat (owner 2026-12-12): one of these plays at a time; the electric guitar may
#: play beside it (backing_acoustic_guitar.beside_electric gives the two complementary parts).
ACOUSTIC_STYLE = ("acoustic_steel", "acoustic_nylon", "archtop_guitar")
#: A short-lived notice for the Backing instruments block (not saved): which Always guitar gave way to which.
NOTE_KEY = "_backing_instruments_note"
WIND_NOTE = "horn grooves in 4/4"


# --- The choices (session) -------------------------------------------------------------------------------------------


def _epoch(session: Mapping[str, Any]) -> int:
    try:
        from active_song_transition import active_song_activation_epoch

        return int(active_song_activation_epoch(session))  # type: ignore[arg-type]
    except Exception:
        return 0


def _state(session: MutableMapping[str, Any]) -> dict[str, Any]:
    """The current song activation's record; another activation's record is replaced by the defaults."""
    now = _epoch(session)
    rec = session.get(STATE_KEY)
    if not isinstance(rec, dict) or int(rec.get("epoch", -1) or 0) != now or not isinstance(rec.get("choices"), dict):
        rec = {"epoch": now, "choices": {}}
        session[STATE_KEY] = rec
    return rec


def follow_active_song(session: MutableMapping[str, Any]) -> bool:
    """Reset to Auto when another song became active since the choices were made. Returns True when it reset."""
    rec = session.get(STATE_KEY)
    had = isinstance(rec, dict) and bool(rec.get("choices"))
    before = rec.get("epoch") if isinstance(rec, dict) else None
    _state(session)
    return bool(had and before != session[STATE_KEY].get("epoch"))


def choice(session: MutableMapping[str, Any], instrument: str) -> str:
    v = str(_state(session)["choices"].get(str(instrument), AUTO))
    return v if v in SETTINGS else AUTO


def choices(session: MutableMapping[str, Any]) -> dict[str, str]:
    """``{instrument: "off" | "always"}``: only the instruments not on Auto."""
    return {k: v for k, v in _state(session)["choices"].items() if k in BY_ID and v in (OFF, ALWAYS)}


def set_choice(session: MutableMapping[str, Any], instrument: str, value: str) -> bool:
    """Returns True when the choice changed."""
    if instrument not in BY_ID or value not in SETTINGS:
        return False
    rec = _state(session)
    cur = dict(rec["choices"])
    before = cur.get(instrument, AUTO)
    if value == AUTO:
        cur.pop(instrument, None)
    else:
        cur[instrument] = value
    if before == value:
        return False
    displaced = []
    if value == ALWAYS and instrument in ACOUSTIC_STYLE:
        # One acoustic-style guitar seat: a second one on Always takes it, and the first goes back to Auto -- said
        # out loud (NOTE_KEY), never silently ignored (owner 2026-12-12).
        for other in ACOUSTIC_STYLE:
            if other != instrument and cur.get(other) == ALWAYS:
                cur.pop(other, None)
                displaced.append(other)
    session[STATE_KEY] = {"epoch": rec["epoch"], "choices": cur}
    if displaced:
        try:
            session[NOTE_KEY] = (
                f"{BY_ID[instrument].label} now takes the acoustic guitar seat, so "
                + " and ".join(BY_ID[d].label for d in displaced)
                + " went back to Auto. One of steel-string, nylon-string or jazz guitar plays at a time.")
        except Exception:
            pass
    return True


def displaced_by_last_change(session: MutableMapping[str, Any]) -> str:
    """The notice from the last change (and clears it): which acoustic-style guitar gave way, or ""."""
    try:
        return str(session.pop(NOTE_KEY, "") or "")
    except Exception:
        return ""


def guitar_notes(text: Any, style: Any, genre: Any = "") -> list[str]:
    """Why a guitar set to Always does not play in this groove (owner 2026-12-12: make it clear, never ignore a
    selection silently). Empty when every Always guitar can play."""
    _off, on = parse(text)
    out: list[str] = []
    try:
        import backing_instrumentation_plan as _ip

        fam = _ip.groove_family(style, genre)
        pal = _ip.PALETTES.get(fam)
    except Exception:
        return out
    groove = str(style or "this groove")
    for g in GUITARS:
        if g not in on:
            continue
        if g == "electric_guitar":
            if str(style or "") != "Rock groove":
                out.append(f"{BY_ID[g].label} has a part in the Rock groove only, so it does not play in {groove}.")
        elif pal is not None and g not in pal.guitars:
            out.append(f"{BY_ID[g].label} is not part of the {groove} band, so it does not play here.")
    return out


def restore_defaults(session: MutableMapping[str, Any]) -> bool:
    rec = _state(session)
    if not rec["choices"]:
        return False
    session[STATE_KEY] = {"epoch": rec["epoch"], "choices": {}}
    return True


def is_default(session: MutableMapping[str, Any]) -> bool:
    return not choices(session)


# --- What the renderer gets ------------------------------------------------------------------------------------------


def spec_of(chosen: Mapping[str, str]) -> str:
    """The canonical string for ``{instrument: setting}``: "" when nothing is Off or Always, else
    ``"off:a,b|always:c"`` (sorted)."""
    off = sorted(k for k, v in chosen.items() if v == OFF and k in BY_ID)
    on = sorted(k for k, v in chosen.items() if v == ALWAYS and k in BY_ID and k not in off)
    parts = []
    if off:
        parts.append("off:" + ",".join(off))
    if on:
        parts.append("always:" + ",".join(on))
    return "|".join(parts)


def spec(session: MutableMapping[str, Any]) -> str:
    """The current song's choices as the renderer's string (see :func:`spec_of`)."""
    return spec_of(choices(session))


def canonical(text: Any) -> str:
    off, on = parse(text)
    return spec_of({**{k: OFF for k in off}, **{k: ALWAYS for k in on}})


def parse(text: Any) -> tuple[frozenset[str], frozenset[str]]:
    """``(off, always)`` from :func:`spec`'s string (unknown names are ignored)."""
    off: set[str] = set()
    on: set[str] = set()
    for part in str(text or "").split("|"):
        kind, _, names = part.partition(":")
        target = off if kind == OFF else on if kind == ALWAYS else None
        if target is None:
            continue
        target.update(n for n in names.split(",") if n in BY_ID)
    return frozenset(off), frozenset(on - off)


def tag(text: Any) -> str:
    """The take-identity part: "" for the default band (every existing take keeps its identity)."""
    canon = canonical(text)
    if not canon:
        return ""
    return f"+band{TAG_VERSION}-{zlib.crc32(canon.encode('utf-8')):08x}"


def strings_on(text: Any, default: bool) -> bool:
    off, on = parse(text)
    if "strings" in off:
        return False
    if "strings" in on:
        return True
    return bool(default)


def winds_available(text: Any, available: Any) -> frozenset[str]:
    """The winds the arranger may use: this server's winds minus the ones switched Off. (Not used for the song's
    arrangement since 12-12: Off silences a part, it never hands it to another wind -- see :func:`silenced`.)"""
    return frozenset(available or ()) - parse(text)[0]


def silenced(text: Any) -> frozenset[str]:
    """The instruments switched Off (owner 2026-12-12): the song is arranged exactly as on Auto (plus any Always
    winds), then these parts are left out. Nothing takes their place; every other part plays what it played."""
    return parse(text)[0]


def winds_required(text: Any, available: Any) -> tuple[str, ...]:
    """The winds asked for (Always) that this server can play, in the registry's order."""
    on = parse(text)[1]
    avail = frozenset(available or ())
    return tuple(w for w in WINDS if w in on and w in avail)


def all_winds_off(text: Any) -> bool:
    return set(WINDS) <= set(parse(text)[0])


def guitars_available(text: Any, available: Any) -> tuple[str, ...]:
    """The guitars the band's plan may choose from, in their given order. Off does NOT remove one here (owner
    2026-12-12: no stand-in): the plan picks as on Auto and the renderer leaves an Off guitar's part out. With a
    guitar on Always, the other guitars step aside so the groove's plan picks it (where the groove's palette has it)."""
    _off, on = parse(text)
    avail = [g for g in (available or ())]
    wanted = [g for g in avail if g in on and g in GUITARS]
    if wanted:
        return tuple(g for g in avail if g not in GUITARS or g in wanted)
    return tuple(avail)


def plays(text: Any, instrument: str) -> bool:
    """False when the instrument is switched Off."""
    return instrument not in parse(text)[0]


# --- Which instruments the last take of a song actually played (the arranger's automatic choice) ---------------------

_PLAYING: dict[tuple[str, str, str], frozenset[str]] = {}
_PLAYING_LOCK = threading.Lock()
_PLAYING_MAX = 256


def _pkey(title: Any, style: Any, text: Any) -> tuple[str, str, str]:
    return (str(title or "").strip().lower(), str(style or ""), canonical(text))


def record_playing(title: Any, style: Any, text: Any, instruments: Any) -> None:
    """Called by the renderer: the instruments this take played (winds, guitar, strings, percussion)."""
    key = _pkey(title, style, text)
    with _PLAYING_LOCK:
        _PLAYING.pop(key, None)
        _PLAYING[key] = frozenset(str(i) for i in (instruments or ()) if str(i) in BY_ID)
        while len(_PLAYING) > _PLAYING_MAX:
            _PLAYING.pop(next(iter(_PLAYING)))


def playing(title: Any, style: Any, text: Any) -> frozenset[str] | None:
    """What the last take for this song, groove and choice played; None before any such take."""
    with _PLAYING_LOCK:
        return _PLAYING.get(_pkey(title, style, text))
