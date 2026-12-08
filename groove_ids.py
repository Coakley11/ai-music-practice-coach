"""Explicit backing-groove identifiers and one name -> groove mapping.

Every backing groove has a stable identifier (the same ids the style recipes use, see
``backing_style_recipes``) and one engine label (the values of
``songs.playback_defaults.GROOVE_STYLE_CHOICES``)::

    pop_groove -> "Pop groove"     jazz_swing -> "Jazz swing"    funk_groove -> "Funk groove" ...

Catalog cards, Custom, Composition and jam styles may store either the id or the label; both resolve
exactly. Anything else (free text such as "Classic smooth jazz") goes through ``resolve_groove_id``:

1. an exact id or engine label;
2. the longest named phrase in ``GROOVE_PHRASES`` found as whole consecutive words, so a two-word name
   such as "jazz funk" is decided as a whole and never by its first word -- "Jazz Funk" is Funk, not
   Jazz swing, and "Smooth Jazz" is not Jazz swing either;
3. only then single style words (``GROOVE_KEYWORDS``), in a fixed precedence that reproduces the older
   word-by-word rules, so every name that resolved before still resolves the same way unless a phrase
   above says otherwise.

Pure data and pure functions; no app imports.
"""

from __future__ import annotations

import os
import re

# --- Groove identifiers -------------------------------------------------------------------------------

POP_GROOVE = "pop_groove"
ROCK_GROOVE = "rock_groove"
JAZZ_SWING = "jazz_swing"
BOSSA_NOVA = "bossa_nova"
FUNK_GROOVE = "funk_groove"
BLUES_GROOVE = "blues_groove"
BALLAD = "ballad"
JEWISH_GROOVE = "jewish_groove"
JEWISH_HORA = "jewish_hora"
KLEZMER_GROOVE = "klezmer_groove"
JEWISH_BALLAD = "jewish_ballad"
# Backing Engine 2.0 slice 3; real grooves only with MUSIC_LATIN_GROOVES on (else they play as Bossa nova).
SAMBA = "samba"
LATIN_JAZZ = "latin_jazz"

#: id -> engine label (``GROOVE_STYLE_CHOICES`` value).
GROOVE_LABELS: dict[str, str] = {
    POP_GROOVE: "Pop groove",
    ROCK_GROOVE: "Rock groove",
    JAZZ_SWING: "Jazz swing",
    BOSSA_NOVA: "Bossa nova",
    FUNK_GROOVE: "Funk groove",
    BLUES_GROOVE: "Blues groove",
    BALLAD: "Ballad",
    JEWISH_GROOVE: "Jewish groove",
    JEWISH_HORA: "Jewish hora",
    KLEZMER_GROOVE: "Klezmer groove",
    JEWISH_BALLAD: "Jewish ballad",
    SAMBA: "Samba",
    LATIN_JAZZ: "Latin jazz",
}
_ID_BY_LABEL: dict[str, str] = {label.lower(): gid for gid, label in GROOVE_LABELS.items()}
_FLAGGED_LATIN = frozenset({SAMBA, LATIN_JAZZ})

# --- Named phrases (two or more words), decided as a whole -------------------------------------------
# Interim choices until the grooves exist (separate development batch): Jazz funk plays the Funk groove;
# Smooth jazz plays the Pop groove (straight eighths, sparse bass, backbeat) -- the Funk recipe's dense
# sixteenth-note bass is wrong for it, and Jazz swing (walking bass, ride) is wrong for both.
GROOVE_PHRASES: dict[str, str] = {
    "jazz funk": FUNK_GROOVE,
    "funk jazz": FUNK_GROOVE,
    "acid jazz": FUNK_GROOVE,
    "jazz fusion": FUNK_GROOVE,
    "smooth jazz": POP_GROOVE,
    "smooth jazz ballad": BALLAD,
    "smooth ballad": BALLAD,
    "rnb ballad": BALLAD,
    "soul ballad": BALLAD,
    "jazz blues": JAZZ_SWING,
    "jazz ballad": JAZZ_SWING,
    "jazz waltz": JAZZ_SWING,
    "hard bop": JAZZ_SWING,
    "cool jazz": JAZZ_SWING,
    "blues shuffle": BLUES_GROOVE,
    "shuffle blues": BLUES_GROOVE,
    "latin jazz": LATIN_JAZZ,
    "jewish ballad": JEWISH_BALLAD,
    "jewish prayer": JEWISH_BALLAD,
    "jewish hora": JEWISH_HORA,
    "klezmer groove": KLEZMER_GROOVE,
    "jewish groove": JEWISH_GROOVE,
}

# --- Single style words, in precedence order (first listed wins) --------------------------------------
# A word matches when it occurs inside any one word of the name ("funky" has "funk"). The order is the
# older rule order, kept so names without a listed phrase resolve exactly as before.
GROOVE_KEYWORDS: tuple[tuple[str, str], ...] = (
    ("bossa", BOSSA_NOVA),
    ("samba", SAMBA),
    ("latin", LATIN_JAZZ),
    ("fusion", FUNK_GROOVE),
    ("modal", JAZZ_SWING),
    ("lofi", BALLAD),
    ("jazz", JAZZ_SWING),
    ("swing", JAZZ_SWING),
    ("bebop", JAZZ_SWING),
    ("rock", ROCK_GROOVE),
    ("funk", FUNK_GROOVE),
    ("blues", BLUES_GROOVE),
    ("soul", FUNK_GROOVE),
    ("rnb", FUNK_GROOVE),
    ("ballad", BALLAD),
    ("jewish", JEWISH_GROOVE),
    ("klezmer", KLEZMER_GROOVE),
    ("hora", JEWISH_HORA),
    ("freylekh", KLEZMER_GROOVE),
    ("pop", POP_GROOVE),
)
_JEWISH_FAMILY = frozenset({"jewish", "klezmer", "hora", "freylekh"})


def latin_grooves_enabled() -> bool:
    """``MUSIC_LATIN_GROOVES`` on: Samba and Latin jazz are grooves of their own (default off)."""
    return str(os.environ.get("MUSIC_LATIN_GROOVES") or "").strip().lower() in {"1", "true", "yes", "on"}


def _words(text: str) -> list[str]:
    low = str(text or "").strip().lower()
    low = low.replace("r&b", " rnb ").replace("r & b", " rnb ").replace("rhythm and blues", " rnb ")
    low = re.sub(r"\blo[\s\-_]*fi\b", " lofi ", low)
    return re.findall(r"[a-z0-9]+", low)


def _phrase_id(words: list[str]) -> str | None:
    best: tuple[int, str] | None = None
    for phrase, gid in GROOVE_PHRASES.items():
        pw = phrase.split()
        n = len(pw)
        if n > len(words):
            continue
        for i in range(len(words) - n + 1):
            if words[i : i + n] == pw:
                if best is None or n > best[0]:
                    best = (n, gid)
                break
    return best[1] if best else None


def _jewish_family_id(words: list[str]) -> str:
    joined = " ".join(words)
    if "ballad" in joined or "prayer" in joined:
        return JEWISH_BALLAD
    if "hora" in joined:
        return JEWISH_HORA
    if "klezmer" in joined or "freylekh" in joined:
        return KLEZMER_GROOVE
    return JEWISH_GROOVE


def resolve_groove_id(name: str) -> str | None:
    """The groove id for a stored id, an engine label or a style name; None when nothing matches."""
    raw = str(name or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low in GROOVE_LABELS:
        return low
    if low in _ID_BY_LABEL:
        return _ID_BY_LABEL[low]
    words = _words(raw)
    if not words:
        return None
    phrase = _phrase_id(words)
    if phrase:
        return phrase
    for keyword, gid in GROOVE_KEYWORDS:
        if any(keyword in w for w in words):
            return _jewish_family_id(words) if keyword in _JEWISH_FAMILY else gid
    return None


def label_for_id(groove_id: str) -> str:
    """Engine label for an id. Samba / Latin jazz play as Bossa nova while their switch is off."""
    gid = str(groove_id or "").strip().lower()
    if gid in _FLAGGED_LATIN and not latin_grooves_enabled():
        return GROOVE_LABELS[BOSSA_NOVA]
    return GROOVE_LABELS.get(gid, GROOVE_LABELS[POP_GROOVE])


def explicit_groove_id(name: str) -> str | None:
    """Only the explicit part of the mapping: an exact id, an exact label or a named phrase.

    For callers that keep their own single-word rules (``groove_feel``) but must agree on named grooves.
    """
    raw = str(name or "").strip()
    if not raw:
        return None
    low = raw.lower()
    if low in GROOVE_LABELS:
        return low
    if low in _ID_BY_LABEL:
        return _ID_BY_LABEL[low]
    return _phrase_id(_words(raw))
