"""The quintet's horn section (trumpet + tenor sax) in Catalog songs: an optional Backing arrangement setting.

Off by default. The Backing page offers a "Horn section" switch only for a song whose groove a horn section
belongs in (:data:`HORN_STYLES`), in 4/4, while both recorded horns can play on this server
(``MUSIC_HORNS`` and the trumpet and tenor packs: :func:`horns_playable`). With the switch off nothing here runs
and the take renders byte-for-byte as before.

It does not add a horn engine: the notes come from the Jam Session Generator quintet's arranger
(:mod:`backing_horn_arranger`) and are levelled by the same level-3 presence envelope
(``backing_audio._horn_presence_envelope``). What this module adds is *what the horns play where* in a song --
decided per four-bar phrase from the chart's own section labels (intro, verse, chorus, bridge, solo, outro via
:func:`backing_section_arrangement.section_role`) and the groove:

* **Jazz swing** - backgrounds: held guide tones, a staggered entry, a soft answer at the end of the melody's
  phrase, now and then a short call and answer in a chorus; lay out under a solo.
* **Blues groove** - stabs, short harmonised riffs and call-and-response; shots that set up the next line.
* **Funk groove** (Soul / R&B / Funk charts) - tight short coordinated hits and syncopated riffs; no pads.
* **Ballad** - soft, sparse held backgrounds; most phrases rest.
* **Bossa nova** - restrained: one horn holding, a quiet answer, rarely both.

Rests are guaranteed: the first phrase of a song and its intro (but for a short figure into the tune) rest, the
horns never play more than :data:`StylePolicy.max_run` phrases in a row (two at most: never two choruses' worth
of continuous playing), and at least :data:`StylePolicy.min_rest` of the bars rest. Solos leave the soloist room.

A Catalog song has no ``PerformancePlan`` (one would replace its level, mood and intensity and the song would
sound different). The renderer gets a small stand-in (:class:`CatalogHornPlan`) that only answers the horn
stage's questions, and a per-bar plan (:class:`CatalogHornArrangement`) in the shape the horn stage reads from
``backing_arrangement_plan``.
"""

from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field
from typing import Any, Sequence

CATALOG_HORNS_VERSION = 1
HORN_SECTION: tuple[str, str] = ("trumpet", "tenor")  # top first: the Jazz quintet's front line
HORN_SECTION_LABEL = "Trumpet + tenor sax"

# The grooves a horn section belongs in. Pop / Rock / Jewish grooves are not offered: a horn section there is a
# different arrangement (and would compete with the guitar / the tune). Soul and R&B charts play the Funk groove.
HORN_STYLES: tuple[str, ...] = ("Jazz swing", "Blues groove", "Funk groove", "Ballad", "Bossa nova")
HORN_METERS: tuple[str, ...] = ("4/4",)
# A Pop / Rock song on the Ballad groove (a pop ballad) is not a horn-section song; a jazz ballad is. A Pop song the
# musician moves to Jazz swing / Blues / Funk is offered: that groove is the musician's choice.
_NO_HORN_BALLAD_GENRES = frozenset({"pop", "rock"})

PHRASE_BARS = 4

# Phrase groups (from backing_section_arrangement roles).
INTRO, MELODY, PRE, CHORUS, BRIDGE, SOLO, INTERLUDE, OUTRO = (
    "intro", "melody", "pre", "chorus", "bridge", "solo", "interlude", "outro")


@dataclass(frozen=True)
class StylePolicy:
    palettes: dict[str, dict[str, float]]  # group -> texture weights
    max_run: int  # the most phrases in a row the horns play before laying out
    min_rest: float  # the least share of bars that rest
    intro_figure: str  # the intro's last phrase ("rest": the intro stays the rhythm section's)
    ending: str  # the take's last phrase
    setups: bool  # shots / pickups at the end of a section into the next (backing_horn_arranger.arrange)
    velocity: float  # added to the horns' velocity (touch: a softer sample layer for Ballad / Bossa)
    extra_lu: float = 0.0
    short: str = "response"  # a take of one or two phrases (a short section looped): its one sparse figure  # added to the level-3 phrase target (backing_audio.horn_phrase_target_lu)


_POLICIES: dict[str, StylePolicy] = {
    "Jazz swing": StylePolicy(
        palettes={
            MELODY: {"rest": 3.0, "solo_pad": 1.5, "response": 2.0, "staggered": 1.0},
            PRE: {"staggered": 2.0, "solo_pad": 1.0, "rest": 1.0},
            CHORUS: {"pad": 2.0, "response": 1.5, "call": 1.5, "riff": 1.0, "rest": 1.0},
            BRIDGE: {"staggered": 2.0, "solo_pad": 1.5, "rest": 1.5},
            SOLO: {"rest": 4.0, "response": 1.5, "solo_pad": 1.0},
            INTERLUDE: {"call": 2.0, "riff": 1.5, "staggered": 1.0},
            OUTRO: {"pad": 2.0, "staggered": 1.0, "response": 1.0},
        },
        max_run=2, min_rest=0.40, intro_figure="response", ending="pad", setups=False, velocity=0.0,
    ),
    "Blues groove": StylePolicy(
        palettes={
            MELODY: {"rest": 2.5, "hits": 2.0, "call": 2.0, "riff": 1.5},
            PRE: {"hits": 2.0, "riff": 1.0},
            CHORUS: {"riff": 3.0, "hits": 2.0, "call": 1.5, "rest": 0.5},
            BRIDGE: {"hits": 1.5, "solo_pad": 1.0, "rest": 1.5},
            SOLO: {"rest": 3.0, "response": 1.5, "hits": 1.0},
            INTERLUDE: {"riff": 2.0, "call": 1.5, "hits": 1.0},
            OUTRO: {"hits": 2.0, "riff": 1.0},
        },
        max_run=2, min_rest=0.35, intro_figure="hits", ending="hits", setups=True, velocity=0.03, short="hits",
        # Short shots: their 400 ms-block loudness under-reads how they cut, so a hits / riff phrase set to the
        # same target as a held one sounds forward of it. A little lower keeps them inside the band.
        extra_lu=-1.5,
    ),
    "Funk groove": StylePolicy(
        palettes={
            MELODY: {"rest": 3.0, "hits": 2.5, "riff": 1.0},
            PRE: {"hits": 2.0, "riff": 1.5},
            CHORUS: {"hits": 3.0, "riff": 2.5, "rest": 0.5},
            BRIDGE: {"hits": 2.0, "rest": 2.0},
            SOLO: {"rest": 4.0, "hits": 1.0},
            INTERLUDE: {"riff": 2.5, "hits": 2.0},
            OUTRO: {"hits": 2.0, "riff": 1.5},
        },
        max_run=2, min_rest=0.40, intro_figure="hits", ending="hits", setups=True, velocity=0.05, extra_lu=-1.5,
        short="hits",
    ),
    "Ballad": StylePolicy(
        palettes={
            MELODY: {"rest": 4.0, "solo_pad": 2.0, "staggered": 1.0},
            PRE: {"staggered": 1.5, "rest": 1.5},
            CHORUS: {"rest": 2.0, "pad": 2.0, "staggered": 1.5, "solo_pad": 1.0},
            BRIDGE: {"rest": 2.0, "solo_pad": 1.5, "staggered": 1.0},
            SOLO: {"rest": 1.0},
            INTERLUDE: {"staggered": 1.5, "solo_pad": 1.0},
            OUTRO: {"pad": 1.0, "solo_pad": 1.0},
        },
        max_run=1, min_rest=0.55, intro_figure="rest", ending="solo_pad", setups=False, velocity=-0.08,
        short="solo_pad",
    ),
    "Bossa nova": StylePolicy(
        palettes={
            MELODY: {"rest": 4.0, "solo_pad": 2.0, "response": 1.5},
            PRE: {"staggered": 1.5, "rest": 1.5},
            CHORUS: {"rest": 2.0, "pad": 1.5, "staggered": 1.5, "response": 1.0},
            BRIDGE: {"rest": 2.0, "staggered": 1.5, "solo_pad": 1.0},
            SOLO: {"rest": 3.0, "response": 1.0},
            INTERLUDE: {"staggered": 1.5, "response": 1.0},
            OUTRO: {"solo_pad": 1.5, "pad": 1.0},
        },
        max_run=1, min_rest=0.50, intro_figure="response", ending="solo_pad", setups=False, velocity=-0.05,
    ),
}

# How loud each part of the song plays (added to the horns' velocity): softer under a solo, a chorus leans in.
_GROUP_DYNAMIC = {INTRO: -0.05, MELODY: -0.04, PRE: 0.0, CHORUS: 0.03, BRIDGE: -0.02, SOLO: -0.12,
                  INTERLUDE: 0.02, OUTRO: 0.0}
# Which playing phrases give way first when the song needs more rests (a verse's bed before a chorus riff).
_REST_PRIORITY = {MELODY: 0, BRIDGE: 1, PRE: 2, SOLO: 0, OUTRO: 3, INTERLUDE: 4, CHORUS: 5, INTRO: 6}


def policy(style: str) -> StylePolicy | None:
    return _POLICIES.get(str(style or ""))


# --- Eligibility ---------------------------------------------------------------------------------------------


def horns_playable(names: Sequence[str] = HORN_SECTION) -> bool:
    """``MUSIC_HORNS`` is on and every named horn's recorded pack is present on this server."""
    try:
        import backing_horns as _bh

        return bool(_bh.enabled()) and all(_bh.available(n) for n in names)
    except (ImportError, ValueError):
        return False


def _meter(time_signature: Any) -> str:
    raw = str(time_signature or "4/4").strip() or "4/4"
    import re

    # A meter written as N/M is judged as written: the app's normaliser maps meters it has no feel for (5/4, 7/8)
    # to 4/4, which would offer horns in 5/4.
    if re.fullmatch(r"\d+\s*/\s*\d+", raw):
        return raw.replace(" ", "")
    try:
        from songs.meter import normalize_time_signature

        return str(normalize_time_signature(raw))
    except Exception:
        return raw


def style_supported(style: Any) -> bool:
    return str(style or "") in HORN_STYLES


def eligible(style: Any, time_signature: Any = "4/4", *, genre: Any = "", playable: bool | None = None) -> bool:
    """Whether the Horn section switch is offered: a horn-section groove, 4/4, and both horns can be heard."""
    if not style_supported(style) or _meter(time_signature) not in HORN_METERS:
        return False
    if str(style) == "Ballad" and str(genre or "").strip().lower() in _NO_HORN_BALLAD_GENRES:
        return False
    return horns_playable() if playable is None else bool(playable)


def horns_for_take(on: bool, style: Any, time_signature: Any = "4/4", *, genre: Any = "",
                   playable: bool | None = None) -> tuple[str, ...]:
    """The horns a take renders with: :data:`HORN_SECTION` when the switch is on and the song is eligible, else
    ``()`` (the take renders exactly as before)."""
    return tuple(HORN_SECTION) if on and eligible(style, time_signature, genre=genre, playable=playable) else ()


def take_tag(horns: Sequence[str]) -> str:
    """Part of the take's identity when the horns play ('' when they do not: the take keeps its old identity)."""
    horns = tuple(horns or ())
    if len(horns) < 2:
        return ""
    from backing_horn_arranger import arranger_tag

    return f"+cathorns{CATALOG_HORNS_VERSION}" + arranger_tag(horns[0], horns[1])


# --- Planning (pure) ---------------------------------------------------------------------------------------


@dataclass
class HornPhrase:
    first_bar: int
    bars: list[int]
    group: str
    texture: str = "rest"
    first_in_block: bool = False
    last_in_block: bool = False
    last_of_take: bool = False


def group_for_role(role: str) -> str:
    import backing_section_arrangement as sa

    return {
        sa.INTRO: INTRO, sa.VERSE: MELODY, sa.NEUTRAL: MELODY, sa.PRE: PRE, sa.CHORUS: CHORUS, sa.REFRAIN: CHORUS,
        sa.BRIDGE: BRIDGE, sa.SOLO: SOLO, sa.BREAKDOWN: SOLO, sa.INTERLUDE: INTERLUDE, sa.OUTRO: OUTRO,
    }.get(str(role or ""), MELODY)


def phrases_for(chord_list: Sequence[dict], cycle_len: int) -> list[HornPhrase]:
    """The take cut into four-bar phrases, restarting at each section (as ``backing_horn_arranger.phrases_of``
    cuts it), each with its section's group."""
    import backing_section_arrangement as sa

    places = sa.build_plan(list(chord_list), max(1, int(cycle_len)))
    out: list[HornPhrase] = []
    for idx, (ev, p) in enumerate(zip(chord_list, places)):
        bis = int(ev.get("bar_in_section", p.bar)) if isinstance(ev, dict) else p.bar
        if not out or bis == 0 or bis % PHRASE_BARS == 0 or p.bar == 0:
            out.append(HornPhrase(idx, [idx], group_for_role(p.role)))
        else:
            out[-1].bars.append(idx)
    for k, ph in enumerate(out):
        nxt = out[k + 1] if k + 1 < len(out) else None
        prv = out[k - 1] if k > 0 else None
        p_first = places[ph.first_bar]
        ph.first_in_block = prv is None or places[prv.first_bar].block != p_first.block or places[prv.first_bar].loop != p_first.loop
        ph.last_of_take = nxt is None
        ph.last_in_block = nxt is None or places[nxt.first_bar].block != p_first.block or places[nxt.first_bar].loop != p_first.loop
    return out


def _weighted(rng: random.Random, weights: dict[str, float]) -> str:
    opts = [(k, float(w)) for k, w in weights.items() if w > 0]
    if not opts:
        return "rest"
    r = rng.random() * sum(w for _, w in opts)
    for k, w in opts:
        r -= w
        if r <= 0:
            return k
    return opts[-1][0]


def plan_textures(phrases: Sequence[HornPhrase], style: str, *, seed: int = 0) -> list[str]:
    """One texture per phrase (see the module doc). Deterministic for a song and seed."""
    pol = policy(style)
    if pol is None:
        return ["rest"] * len(phrases)
    rng = random.Random(zlib.crc32(f"catalog-horns:{CATALOG_HORNS_VERSION}:{style}:{int(seed)}".encode()))
    n = len(phrases)
    if n <= 2:
        # A short take (one section looped once or twice): one sparse figure at its end, the rest left to the band.
        return (["rest"] if n == 2 else []) + ([pol.short] if n else [])
    out: list[str] = []
    run = 0
    for k, ph in enumerate(phrases):
        prev = out[-1] if out else ""
        if ph.group == INTRO:
            # The rhythm section sets the song up; the intro's last phrase may lead into the tune with a short figure
            # (a one-bar answer at once, shots only after the band has played a phrase on its own).
            lead_in = ph.last_in_block and not ph.last_of_take and run < pol.max_run
            if lead_in and (pol.intro_figure == "response" or not ph.first_in_block):
                tex = pol.intro_figure
            else:
                tex = "rest"
        elif ph.last_of_take and ph.group != SOLO:
            tex = pol.ending if run < pol.max_run else "rest"
        elif k == 0:
            tex = "rest"
        elif run >= pol.max_run:
            tex = "rest"
        else:
            weights = dict(pol.palettes.get(ph.group) or pol.palettes[MELODY])
            if prev and prev != "rest" and len([t for t in weights if t != prev]) >= 1:
                weights.pop(prev, None)  # no figure twice in a row
            nxt = phrases[k + 1] if k + 1 < n else None
            if nxt is not None and nxt.last_of_take and nxt.group != SOLO and len([t for t in weights if t != pol.ending]) >= 1:
                weights.pop(pol.ending, None)  # the ending is the ending: not played just before it too
            tex = _weighted(rng, weights)
        run = 0 if tex == "rest" else run + 1
        out.append(tex)
    return _ensure_rests(phrases, out, pol.min_rest)


def _ensure_rests(phrases: Sequence[HornPhrase], textures: list[str], min_rest: float) -> list[str]:
    """Rest more phrases (verse beds first, the last phrases of the song last) until ``min_rest`` of the bars rest."""
    out = list(textures)
    total = sum(len(p.bars) for p in phrases) or 1

    def rest_share() -> float:
        return sum(len(p.bars) for p, t in zip(phrases, out) if t == "rest") / total

    order = sorted(
        (k for k, t in enumerate(out) if t != "rest" and not phrases[k].last_of_take),
        key=lambda k: (_REST_PRIORITY.get(phrases[k].group, 3), k % 2, k),
    )
    for k in order:
        if rest_share() >= min_rest:
            break
        out[k] = "rest"
    return out


def rest_share(phrases: Sequence[HornPhrase], textures: Sequence[str]) -> float:
    total = sum(len(p.bars) for p in phrases) or 1
    return sum(len(p.bars) for p, t in zip(phrases, textures) if t == "rest") / total


def longest_run(textures: Sequence[str]) -> int:
    best = run = 0
    for t in textures:
        run = 0 if t == "rest" else run + 1
        best = max(best, run)
    return best


# --- What the renderer reads -------------------------------------------------------------------------------


@dataclass(frozen=True)
class CatalogHornPlan:
    """The horn stage's questions answered for a song (a ``PerformancePlan`` would re-arrange the whole band)."""

    horns: tuple[str, ...] = HORN_SECTION
    intensity: str = "Medium"
    mood: str = ""
    level: str = ""

    def plays(self, role: str) -> bool:
        return role == "horns" and len(self.horns) > 1


@dataclass(frozen=True)
class HornBar:
    index: int
    role: str  # for the presence envelope: "solo_pass" under a solo, the group otherwise
    horn_weights: dict = field(default_factory=dict)  # {texture: 1.0}: the phrase's planned texture
    horn_dynamic: float = 0.0


@dataclass(frozen=True)
class CatalogHornArrangement:
    style: str
    bars: tuple[HornBar, ...]
    phrases: tuple[tuple[int, str], ...]  # (first bar, texture), as planned
    setups: bool = False
    extra_lu: float = 0.0
    catalog_horns: bool = True  # backing_audio._two_horn_background: read setups / extra_lu from here

    def describe(self) -> list[str]:
        return [f"bar {b + 1}: {t}" for b, t in self.phrases]


def build_arrangement(chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0) -> CatalogHornArrangement | None:
    pol = policy(style)
    if pol is None or not chord_list:
        return None
    phrases = phrases_for(chord_list, cycle_len)
    textures = plan_textures(phrases, style, seed=seed)
    try:
        from backing_arrangement_plan import SOLO_PASS
    except ImportError:
        SOLO_PASS = "solo_pass"
    bars: list[HornBar] = []
    for ph, tex in zip(phrases, textures):
        role = SOLO_PASS if ph.group == SOLO else ph.group
        dyn = float(pol.velocity + _GROUP_DYNAMIC.get(ph.group, 0.0))
        for i in ph.bars:
            # Every bar of the phrase carries its texture, so the arranger finds it whichever bar starts its phrase.
            bars.append(HornBar(index=i, role=role, horn_weights={tex: 1.0}, horn_dynamic=dyn))
    return CatalogHornArrangement(
        style=str(style), bars=tuple(bars), phrases=tuple((ph.first_bar, t) for ph, t in zip(phrases, textures)),
        setups=pol.setups, extra_lu=pol.extra_lu,
    )


def render_setup(horns: Sequence[str], chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0):
    """``(plan, arrangement)`` for ``backing_audio._horn_background``, or None (no horns: render as before)."""
    horns = tuple(horns or ())
    if len(horns) < 2 or not style_supported(style) or not horns_playable(horns):
        return None
    arrangement = build_arrangement(chord_list, cycle_len, style=style, seed=seed)
    if arrangement is None:
        return None
    return CatalogHornPlan(horns=horns), arrangement


# --- The Backing page's choice (session-scoped, per song visit) ---------------------------------------------

CHOICE_KEY = "_backing_horn_section"  # {"sync_id": <song visit>, "on": bool}


def choice_on(session: Any, sync_id: Any) -> bool:
    """The musician switched the horns on for THIS song visit (a new song starts with them off)."""
    try:
        raw = session.get(CHOICE_KEY)
    except Exception:
        return False
    return bool(isinstance(raw, dict) and raw.get("on") and str(raw.get("sync_id") or "") == str(sync_id or ""))


def set_choice(session: Any, sync_id: Any, on: bool) -> None:
    session[CHOICE_KEY] = {"sync_id": str(sync_id or ""), "on": bool(on)}


HELP_TEXT = (
    "Adds a recorded trumpet and tenor sax to the band. They play short backgrounds, riffs and answers that "
    "suit the groove, rest between phrases and lay out under solos. Arrangement only: song, key and tempo "
    "stay the same. Resets when you change song."
)

# Style Jam's Horn section control (jam_generation_form): its values and the ensemble each one plays.
STYLE_JAM_HORN_CHOICES: tuple[str, ...] = ("Off", "On")
STYLE_JAM_HORN_ENSEMBLE = "Jazz quintet"
# Style Jam styles (improvisation_intelligence.STYLE_JAM_STYLES) whose band takes a horn section.
STYLE_JAM_HORN_STYLES: tuple[str, ...] = ("Jazz Swing", "Blues", "Funk", "Bossa Nova", "Neo Soul")


def style_jam_ensemble(choice: Any, style: Any = "") -> str:
    """The ensemble a Style Jam plays with its Horn section choice: the Jazz quintet when On (and the horns can
    play, and the style takes horns when given), else '' (Style Jam's own band, as before)."""
    if str(choice or "").strip().lower() != "on":
        return ""
    if style and str(style) not in STYLE_JAM_HORN_STYLES:
        return ""
    return STYLE_JAM_HORN_ENSEMBLE if horns_playable() else ""


def style_jam_choice_for_ensemble(ensemble: Any) -> str:
    return "On" if str(ensemble or "") == STYLE_JAM_HORN_ENSEMBLE else "Off"


__all__ = (
    "CATALOG_HORNS_VERSION",
    "CHOICE_KEY",
    "CatalogHornArrangement",
    "CatalogHornPlan",
    "HELP_TEXT",
    "HORN_SECTION",
    "HORN_SECTION_LABEL",
    "HORN_STYLES",
    "STYLE_JAM_HORN_CHOICES",
    "build_arrangement",
    "choice_on",
    "eligible",
    "horns_for_take",
    "horns_playable",
    "phrases_for",
    "plan_textures",
    "render_setup",
    "set_choice",
    "style_jam_ensemble",
    "take_tag",
)
