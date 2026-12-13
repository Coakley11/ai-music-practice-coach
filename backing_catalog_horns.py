"""The quintet's horn section (trumpet + tenor sax) in Catalog songs: an optional Backing arrangement setting.

Off by default. The Backing page offers a "Horn section" switch only for a song whose groove a horn section
belongs in (:data:`HORN_STYLES`), in 4/4, while both recorded horns can play on this server
(``MUSIC_HORNS`` and the trumpet and tenor packs: :func:`horns_playable`). With the switch off nothing here runs
and the take renders byte-for-byte as before.

The horns are levelled by the Jam Session Generator quintet's level-3 presence envelope
(``backing_audio._horn_presence_envelope``), each phrase in the level class its planned texture names. This module
decides *where the horns play* in a song -- per four-bar phrase from the chart's own section labels (intro, verse,
chorus, bridge, solo, outro via :func:`backing_section_arrangement.section_role`) and the groove -- and *what each
phrase that plays plays* (:func:`plan_figures`), written by :mod:`backing_catalog_horn_lines` (version 2,
2026-11-30, after the listening review "isolated notes that disappear": the first version played the Generator's
behind-the-soloist textures, one held note per chord or a two-note answer):

* **Jazz swing** - two-bar harmonised trumpet + tenor phrases on guide tones (swung, bebop-style passing notes),
  tenor fills between the melody's phrases, the tenor stating and the trumpet answering, trades; the last
  phrase an ensemble passage into a held chord (three parts with the trombone); lay out under a solo.
* **Blues groove** - call and response, harmonised riffs that move with the changes, stab figures; a pickup into
  a new chorus.
* **Funk groove** (Soul / R&B / Funk charts) - tight syncopated sixteenth-note stab riffs and lines, harmonised
  (three parts in a chorus), re-voiced to every chord; no pads.
* **Ballad** - sustained harmony that moves by voice leading, a soft tenor fill; most phrases rest.
* **Bossa nova** - relaxed, longer lines in thirds with gentle anticipations, a quiet answer; two horns only.

Rests are guaranteed: the first phrase of a song and its intro (but for a short figure into the tune) rest, the
horns never play more than :data:`StylePolicy.max_run` phrases in a row (two at most: never two choruses' worth
of continuous playing), and at least :data:`StylePolicy.min_rest` of the bars rest. Solos leave the soloist room.

**Who plays (BE2 batch 2, user 2026-12-07)**: "do not make all horn and woodwind instruments automatically play
together; choose individual instruments and combinations according to the particular song and section". The song's
instrumentation plan (:mod:`backing_instrumentation_plan`, :func:`section_winds`) picks, per section block, the winds
that play there -- a harmonised duo or trio (top = the highest register, :func:`backing_catalog_horn_lines.by_register`),
one wind's fill / countermelody / answer / pad, or nobody -- from the winds this server can play. The rule that joins
it to this module's plan (:func:`combine_with_instrumentation`): **a phrase plays only when both agree it plays** --
this module's plan (rests, ``max_run``, ``min_rest``, the musician's room, the solo rules) still decides *how much*
the horns play, the instrumentation plan decides *who* plays and whether a section is a section passage or one
wind's line. Combining only ever adds rests, so every rest guarantee above still holds.

A Catalog song has no ``PerformancePlan`` (one would replace its level, mood and intensity and the song would
sound different). The renderer gets a small stand-in (:class:`CatalogHornPlan`) that only answers the horn
stage's questions, and a per-bar plan (:class:`CatalogHornArrangement`) in the shape the horn stage reads from
``backing_arrangement_plan``.
"""

from __future__ import annotations

import random
import zlib
from dataclasses import dataclass, field, replace
from typing import Any, Sequence

# 2: the phrases that play are written as horn-section phrases (backing_catalog_horn_lines): harmonised lines, fills,
#    call and response, riffs re-voiced to the changes, pickups, an ensemble passage; the trombone's third part.
# 3: BE2 batch 2 -- who plays each section comes from the song's instrumentation plan (section_winds): duos / trios of
#    the server's winds, single-wind fills, countermelodies, answers and pads; a phrase plays only when both plans
#    agree (combine_with_instrumentation).
# 4: the 2026-12-12 rebalance (owner: "far too quiet ... occasional sound effects"): denser style policies, a wind
#    player keeps 70-85 % of the section, Latin jazz / Samba and Pop / Rock accent policies.
CATALOG_HORNS_VERSION = 4
# Seeds which phrases play and which rest (plan_textures): kept at 1, so the same phrases play as in version 1 (the
# horns are not more present: only what those phrases play changed).
PLAN_VERSION = 1
HORN_SECTION: tuple[str, str] = ("trumpet", "tenor")  # top first: the Jazz quintet's front line
# The switch's label: the band is chosen per song and section from the recorded winds (BE2 batch 2).
HORN_SECTION_LABEL = "Horns and woodwinds"
# The recorded trombone (backing_horns.HORNS["trombone"], F2-G4) adds a third part under the tenor in ensemble and
# harmonised passages of the grooves a three-horn front line belongs in; only while its pack is present. A Ballad or
# a Bossa keeps the lighter two-horn sound.
TROMBONE = "trombone"
TROMBONE_STYLES: tuple[str, ...] = ("Jazz swing", "Blues groove", "Funk groove", "Latin jazz", "Rock groove")

# The grooves a horn section belongs in. Pop / Rock / Jewish grooves are not offered: a horn section there is a
# different arrangement (and would compete with the guitar / the tune). Soul and R&B charts play the Funk groove.
HORN_STYLES: tuple[str, ...] = ("Jazz swing", "Blues groove", "Funk groove", "Ballad", "Bossa nova", "Latin jazz", "Samba",
                                 "Pop groove", "Rock groove", "Jewish ballad", "Klezmer groove", "Jewish groove")
# The song arranger (backing_song_arranger, owner 2026-12-12): a band chosen for the song and sections arranged as a
# whole. False keeps the phrase planner of version 4 (the recoverable checkpoint 21374c91).
SONG_ARRANGER = True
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
    # 2026-12-12 rebalance (owner: "the horns should sound like musicians participating in a real band, rather than
    # occasional sound effects"): fewer rests everywhere (the instrumentation plan's rests multiply with these), runs
    # of up to three phrases, backgrounds behind solos (riffs / pads / answers, still never two phrases running there).
    "Jazz swing": StylePolicy(
        palettes={
            MELODY: {"rest": 1.5, "solo_pad": 1.5, "response": 2.0, "staggered": 1.0, "call": 0.5},
            PRE: {"staggered": 2.0, "solo_pad": 1.0, "rest": 0.5},
            CHORUS: {"pad": 2.0, "response": 1.5, "call": 1.5, "riff": 1.5, "rest": 0.4},
            BRIDGE: {"staggered": 2.0, "solo_pad": 1.5, "rest": 0.8},
            SOLO: {"rest": 2.0, "response": 1.5, "solo_pad": 1.0, "riff": 1.0},
            INTERLUDE: {"call": 2.0, "riff": 1.5, "staggered": 1.0},
            OUTRO: {"pad": 2.0, "staggered": 1.0, "response": 1.0},
        },
        max_run=3, min_rest=0.25, intro_figure="response", ending="pad", setups=False, velocity=0.0,
    ),
    "Blues groove": StylePolicy(
        palettes={
            MELODY: {"rest": 1.2, "hits": 2.0, "call": 2.0, "riff": 1.5},
            PRE: {"hits": 2.0, "riff": 1.0},
            CHORUS: {"riff": 3.0, "hits": 2.0, "call": 1.5, "rest": 0.3},
            BRIDGE: {"hits": 1.5, "solo_pad": 1.0, "rest": 0.8},
            SOLO: {"rest": 1.5, "response": 1.5, "hits": 1.0, "riff": 1.0},
            INTERLUDE: {"riff": 2.0, "call": 1.5, "hits": 1.0},
            OUTRO: {"hits": 2.0, "riff": 1.0},
        },
        max_run=3, min_rest=0.25, intro_figure="hits", ending="hits", setups=True, velocity=0.03, short="hits",
        # Short shots: their 400 ms-block loudness under-reads how they cut, so a hits / riff phrase set to the
        # same target as a held one sounds forward of it. A little lower keeps them inside the band.
        extra_lu=-1.5,
    ),
    "Funk groove": StylePolicy(
        palettes={
            MELODY: {"rest": 1.2, "hits": 2.5, "riff": 1.0},
            PRE: {"hits": 2.0, "riff": 1.5},
            CHORUS: {"hits": 3.0, "riff": 2.5, "rest": 0.3},
            BRIDGE: {"hits": 2.0, "rest": 1.0},
            SOLO: {"rest": 2.0, "hits": 1.0, "riff": 1.0},
            INTERLUDE: {"riff": 2.5, "hits": 2.0},
            OUTRO: {"hits": 2.0, "riff": 1.5},
        },
        max_run=3, min_rest=0.25, intro_figure="hits", ending="hits", setups=True, velocity=0.05, extra_lu=-1.5,
        short="hits",
    ),
    "Ballad": StylePolicy(
        palettes={
            MELODY: {"rest": 2.5, "solo_pad": 2.0, "staggered": 1.0},
            PRE: {"staggered": 1.5, "rest": 1.0},
            CHORUS: {"rest": 1.0, "pad": 2.0, "staggered": 1.5, "solo_pad": 1.0},
            BRIDGE: {"rest": 1.2, "solo_pad": 1.5, "staggered": 1.0},
            SOLO: {"rest": 1.5, "solo_pad": 1.0},
            INTERLUDE: {"staggered": 1.5, "solo_pad": 1.0},
            OUTRO: {"pad": 1.0, "solo_pad": 1.0},
        },
        max_run=2, min_rest=0.40, intro_figure="rest", ending="solo_pad", setups=False, velocity=-0.08,
        short="solo_pad",
    ),
    "Bossa nova": StylePolicy(
        palettes={
            MELODY: {"rest": 2.0, "solo_pad": 2.0, "response": 1.5},
            PRE: {"staggered": 1.5, "rest": 1.0},
            CHORUS: {"rest": 1.0, "pad": 1.5, "staggered": 1.5, "response": 1.0},
            BRIDGE: {"rest": 1.2, "staggered": 1.5, "solo_pad": 1.0},
            SOLO: {"rest": 2.0, "response": 1.0, "solo_pad": 1.0},
            INTERLUDE: {"staggered": 1.5, "response": 1.0},
            OUTRO: {"solo_pad": 1.5, "pad": 1.0},
        },
        max_run=2, min_rest=0.35, intro_figure="response", ending="solo_pad", setups=False, velocity=-0.05,
    ),
    # Latin jazz / Samba (with MUSIC_LATIN_GROOVES): tasteful rhythmic phrases and countermelodies -- syncopated
    # section hits and riffs in the choruses, answers and pads around the tune, straight eighths.
    "Latin jazz": StylePolicy(
        palettes={
            MELODY: {"rest": 1.5, "response": 2.0, "solo_pad": 1.0, "hits": 1.0},
            PRE: {"hits": 2.0, "staggered": 1.0},
            CHORUS: {"riff": 2.0, "hits": 2.0, "pad": 1.0, "rest": 0.4},
            BRIDGE: {"staggered": 1.5, "solo_pad": 1.0, "rest": 1.0},
            SOLO: {"rest": 2.0, "response": 1.0, "hits": 1.0},
            INTERLUDE: {"riff": 2.0, "hits": 1.5},
            OUTRO: {"hits": 2.0, "riff": 1.0},
        },
        max_run=3, min_rest=0.30, intro_figure="hits", ending="hits", setups=True, velocity=0.02, extra_lu=-1.0,
        short="hits",
    ),
    "Samba": StylePolicy(
        palettes={
            MELODY: {"rest": 2.0, "response": 1.5, "solo_pad": 1.0},
            PRE: {"hits": 1.5, "staggered": 1.0},
            CHORUS: {"riff": 1.5, "hits": 1.5, "pad": 1.0, "rest": 0.6},
            BRIDGE: {"staggered": 1.5, "rest": 1.2},
            SOLO: {"rest": 2.5, "response": 1.0},
            INTERLUDE: {"riff": 1.5, "hits": 1.5},
            OUTRO: {"hits": 2.0, "pad": 1.0},
        },
        max_run=2, min_rest=0.35, intro_figure="response", ending="hits", setups=True, velocity=0.0, extra_lu=-1.0,
        short="response",
    ),
    # Pop / Rock: selective accents and melodic hooks -- the choruses, the turnarounds and the ending; the verses and
    # the solo stay the band's (a short answer at most).
    "Pop groove": StylePolicy(
        palettes={
            MELODY: {"rest": 4.0, "response": 1.0},
            PRE: {"hits": 1.5, "rest": 1.5},
            CHORUS: {"hits": 2.0, "staggered": 1.5, "riff": 1.0, "rest": 1.0},
            BRIDGE: {"rest": 2.0, "solo_pad": 1.0},
            SOLO: {"rest": 4.0, "hits": 0.5},
            INTERLUDE: {"riff": 1.5, "hits": 1.5},
            OUTRO: {"hits": 2.0, "pad": 1.0},
        },
        max_run=2, min_rest=0.50, intro_figure="rest", ending="hits", setups=True, velocity=0.0, extra_lu=-1.0,
        short="hits",
    ),
    "Rock groove": StylePolicy(
        palettes={
            MELODY: {"rest": 5.0, "hits": 0.5},
            PRE: {"hits": 1.5, "rest": 1.5},
            CHORUS: {"hits": 2.0, "riff": 1.0, "rest": 1.5},
            BRIDGE: {"rest": 3.0, "hits": 0.5},
            SOLO: {"rest": 5.0},
            INTERLUDE: {"hits": 2.0, "riff": 1.0},
            OUTRO: {"hits": 2.0},
        },
        max_run=2, min_rest=0.60, intro_figure="rest", ending="hits", setups=True, velocity=0.03, extra_lu=-1.5,
        short="hits",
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
                   playable: bool | None = None, space: str = "", player: str = "") -> tuple[str, ...]:
    """The horns a take renders with: :data:`HORN_SECTION` when the switch is on and the song is eligible, else
    ``()`` (the take renders exactly as before). ``space`` (:func:`musician_space`) rides along as a
    ``"space=..."`` entry so the room left for the musician is part of the take's identity, and ``player``
    (:func:`musician_player`) as ``"player=..."``. :data:`HORN_SECTION` is the gate (the section's recorded pair must
    be playable); which winds actually play each section is the song's instrumentation plan (:func:`section_winds`)."""
    if not (on and eligible(style, time_signature, genre=genre, playable=playable)):
        return ()
    return with_space(tuple(HORN_SECTION), space, player)


# --- Room for the musician (user 2026-12-07) -------------------------------------------------------------------
# "When I am practicing tenor saxophone, accompanying horns should leave sufficient musical space for my playing. Do
# not unnecessarily exclude instruments solely because their ranges overlap; use appropriate registers, volume,
# phrasing and rests." Every horn still plays; for a horn / woodwind player the section rests more, never plays two
# phrases running, leans to pads and answers in the gaps (fewer riffs / calls / shots over the tune), sits lower in
# the mix and on a softer layer, and lays out under a solo. Another melody instrument gets a lighter version.
SPACE_HORN = "horn"
SPACE_MELODIC = "melodic"
SPACE_PREFIX = "space="
# The musician's wind family ("sax", "trumpet", "trombone", "clarinet", "flute": backing_instrumentation_plan
# .musician_family) rides along as "player=..." so the instrumentation plan can keep that family off the colour lines
# over the tune; it is part of the take's identity (take_tag).
PLAYER_PREFIX = "player="
_HORN_FAMILY = ("sax", "trumpet", "trombone", "clarinet", "flute", "flugel", "cornet", "piccolo", "oboe",
                "bassoon", "french horn", "tuba", "euphonium")
_MELODIC_FAMILY = ("violin", "viola", "cello", "voice", "vocal", "sing", "harmonica", "melodica")


def musician_space(instrument: Any) -> str:
    """How much room the horns leave: :data:`SPACE_HORN` for a horn / woodwind player, :data:`SPACE_MELODIC` for
    another melody instrument, '' for piano, guitar, bass, drums or none (the arrangement as written)."""
    low = str(instrument or "").strip().lower()
    if not low:
        return ""
    if any(k in low for k in _HORN_FAMILY):
        return SPACE_HORN
    if any(k in low for k in _MELODIC_FAMILY):
        return SPACE_MELODIC
    return ""


def musician_player(instrument: Any) -> str:
    """The musician's wind family ('sax', 'trumpet', 'trombone', 'clarinet', 'flute'), '' for anyone else."""
    import backing_instrumentation_plan as _ip

    return _ip.musician_family(instrument)


def _is_marker(h: Any) -> bool:
    s = str(h)
    return s.startswith(SPACE_PREFIX) or s.startswith(PLAYER_PREFIX)


def with_space(horns: Sequence[str], space: Any, player: Any = "") -> tuple[str, ...]:
    names = tuple(h for h in (horns or ()) if not _is_marker(h))
    sp = str(space or "").strip()
    pl = str(player or "").strip().lower()
    return (names + ((SPACE_PREFIX + sp,) if names and sp in (SPACE_HORN, SPACE_MELODIC) else ())
            + ((PLAYER_PREFIX + pl,) if names and pl in _WIND_PLAYERS else ()))


_WIND_PLAYERS = ("sax", "trumpet", "trombone", "clarinet", "flute")


def split_space(horns: Sequence[str]) -> tuple[tuple[str, ...], str]:
    """``(horn names, space)`` from a take's horns tuple (the player marker is dropped: :func:`split_player`)."""
    names: list[str] = []
    space = ""
    for h in horns or ():
        s = str(h)
        if s.startswith(SPACE_PREFIX):
            space = s[len(SPACE_PREFIX):]
        elif not s.startswith(PLAYER_PREFIX):
            names.append(s)
    return tuple(names), space


def split_player(horns: Sequence[str]) -> str:
    """The musician's wind family carried in a take's horns tuple ('' when none)."""
    for h in horns or ():
        s = str(h)
        if s.startswith(PLAYER_PREFIX):
            return s[len(PLAYER_PREFIX):]
    return ""


_BUSY_TEXTURES = ("riff", "call", "hits", "staggered", "pad")
_ROOM_GROUPS = (MELODY, PRE, BRIDGE, SOLO)  # where the musician carries the tune or solos
_OVER_THE_TUNE = ("riff", "call", "hits", "staggered")  # busy lines a wind player never gets over a verse / head


def space_policy(pol: "StylePolicy | None", space: str) -> "StylePolicy | None":
    """The style's policy with the room :func:`musician_space` asks for (unchanged for '')."""
    if pol is None or space not in (SPACE_HORN, SPACE_MELODIC):
        return pol
    horn = space == SPACE_HORN
    # Rebalanced 2026-12-12 (owner: "Do not excessively suppress horns when the user selects tenor saxophone ... A
    # saxophone player should still be able to practice with a full horn section ... at least 70-85 % of the normal
    # horn arrangement activity ... Do not unnecessarily reduce their volume by another 5-10 dB"): the room is a
    # lighter hand over the tune (busy figures less likely, answers in the gaps more likely) and a little more space
    # under a solo -- not removed phrases, and only a touch softer.
    busy_scale = 0.85 if horn else 0.9
    rest_scale = 1.0
    palettes: dict[str, dict[str, float]] = {}
    for group, weights in pol.palettes.items():
        w = dict(weights)
        if group in _ROOM_GROUPS:
            for tex in list(w):
                if tex in _BUSY_TEXTURES:
                    w[tex] = w[tex] * busy_scale
            if horn and group == MELODY:
                # Over the tune itself: busy figures are rarer (not gone); answers in its gaps and pads under it.
                for tex in _OVER_THE_TUNE:
                    if tex in w:
                        w[tex] = w[tex] * 0.6
                w["solo_pad"] = max(float(w.get("solo_pad", 0.0)), 1.0)
            w["rest"] = float(w.get("rest", 0.5)) * rest_scale + (0.3 if group == SOLO and horn else 0.0)
            if horn and group != SOLO:
                w["response"] = max(float(w.get("response", 0.0)), 1.0)  # answers in the gaps, not over the line
        palettes[group] = w
    return replace(
        pol,
        palettes=palettes,
        max_run=pol.max_run,  # the style's own (a solo never gets two phrases running: combine_with_instrumentation)
        min_rest=min(0.70, pol.min_rest + (0.02 if horn else 0.03)),
        velocity=pol.velocity - 0.01,
        extra_lu=pol.extra_lu - 0.5,  # 2026-12-12: a touch, not another 5-10 dB (was -2.0 / -1.5)
    )


def take_tag(horns: Sequence[str]) -> str:
    """Part of the take's identity when the horns play ('' when they do not: the take keeps its old identity)."""
    names, space = split_space(horns)
    if len(names) < 2:
        return ""
    from backing_horn_arranger import arranger_tag

    tb = "tb" if trombone_playable() else ""  # the third part plays (Jazz / Blues / Funk) only with its pack
    # roomh2: the 2026-12-07 rebalance (a wind player hears most of the band's phrases, written lighter): a take
    # rendered with the sparser room is never replayed as this one. A pianist's take keeps its identity.
    # roomh3 / roomm2: the 2026-12-12 rebalance (70-85 % of the section for a wind player, -0.5 LU).
    sp = {SPACE_HORN: "+roomh3", SPACE_MELODIC: "+roomm2"}.get(space, "")
    # vib1: a wind on this server sings its long pad / countermelody notes with a recorded vibrato (the flute's
    # susvib, backing_horns.choose_vibrato). '' while no pack has vibrato: no take changes.
    vb = "+vib1" if vibrato_winds() else ""
    sa = ""
    if SONG_ARRANGER:
        import backing_song_arranger as _sa

        sa = f"+songarr{_sa.ARRANGER_VERSION}"
    return (f"+cathorns{CATALOG_HORNS_VERSION}{tb}" + arranger_tag(names[0], names[1]) + band_tag(split_player(horns))
            + sp + vb + sa)


def vibrato_winds() -> frozenset[str]:
    """The available winds whose pack has a recorded vibrato sustain."""
    try:
        import backing_horns as _bh

        return frozenset(h for h in available_winds() if _bh.has_vibrato(h))
    except Exception:
        return frozenset()


def band_tag(player: str = "", available: Sequence[str] | None = None) -> str:
    """The instrumentation plan's part of the take's identity. A song's band (:func:`section_winds`) is a pure function
    of the song (title, artist, chords, section labels, groove: already in the take's key), the planner's version, the
    winds this server can play and the musician's wind family -- so those last three are digested here: a server with
    another pack, a new planner or another player is a different band, a different take."""
    import backing_instrumentation_plan as _ip

    avail = ",".join(sorted(available_winds() if available is None else set(available)))
    digest = zlib.crc32((avail + "|" + str(player or "")).encode("utf-8"))
    return f"+inst{_ip.PLAN_VERSION}-{digest:08x}"


def available_winds() -> frozenset[str]:
    """Every wind (backing_horns.HORNS) whose recorded pack can play here (a file check: no pack is opened)."""
    try:
        import backing_horns as _bh

        return frozenset(h for h in _bh.HORNS if _bh.available(h))
    except Exception:
        return frozenset()


def trombone_playable() -> bool:
    """The trombone's pack can play on this server (``MUSIC_HORNS`` on): the third part is possible."""
    return horns_playable((TROMBONE,))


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
    block: int = 0  # section block within one pass of the song (backing_section_arrangement.BarPlace)
    loop: int = 0
    loops: int = 1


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
        ph.block, ph.loop, ph.loops = int(p_first.block), int(p_first.loop), int(p_first.loops)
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


def plan_textures(phrases: Sequence[HornPhrase], style: str, *, seed: int = 0, space: str = "") -> list[str]:
    """One texture per phrase (see the module doc). Deterministic for a song and seed. ``space``: the room left for
    the musician (:func:`space_policy`)."""
    pol = space_policy(policy(style), space)
    if pol is None:
        return ["rest"] * len(phrases)
    rng = random.Random(zlib.crc32(f"catalog-horns:{PLAN_VERSION}:{style}:{int(seed)}".encode()))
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


# --- What a phrase that plays plays (pure) -----------------------------------------------------------------
#
# The plan above decides WHICH phrases play and their level class (the texture: a bed, an answer or a lead, levelled
# by backing_audio.horn_phrase_target_lu exactly as before). This decides WHAT they play: a horn-section figure in
# the style's vocabulary (backing_catalog_horn_lines), from the phrase's place in the song --
#   * the song's last main section (its last chorus / A section of the last pass): an ensemble passage, three parts
#     with the trombone in Jazz / Blues / Funk;
#   * under a solo: one horn's short answer, a trade or a light stab figure -- never a line over the soloist;
#   * a phrase whose next phrase rests: its last bar is a tenor fill into the gap (Jazz / Blues / Ballad);
#   * a phrase that starts a new section after a rest: a pickup into it (not in a Ballad).


def _final_blocks(phrases: Sequence[HornPhrase]) -> set[tuple[int, int]]:
    """(loop, block) of the song's last main section: the last pass's last block that is not an intro, solo or outro."""
    if not phrases:
        return set()
    last_loop = max(p.loop for p in phrases)
    main = [p for p in phrases if p.loop == last_loop and p.group not in (INTRO, SOLO, OUTRO)]
    if not main:
        return set()
    return {(last_loop, max(p.block for p in main))}


def plan_figures(phrases: Sequence[HornPhrase], textures: Sequence[str], style: str, *, seed: int = 0,
                 trombone: bool = False) -> list:
    """One :class:`backing_catalog_horn_lines.Figure` per phrase (``rest`` where the plan rests). Deterministic."""
    from backing_catalog_horn_lines import Figure

    rest = Figure("rest")
    if policy(style) is None:
        return [rest] * len(phrases)
    rng = random.Random(zlib.crc32(f"catalog-horn-figures:{CATALOG_HORNS_VERSION}:{style}:{int(seed)}".encode()))
    three = 3 if (trombone and style in TROMBONE_STYLES) else 2
    final = _final_blocks(phrases)
    n = len(phrases)
    out = []
    n_solo = 0
    for k, (ph, tex) in enumerate(zip(phrases, textures)):
        if tex == "rest":
            out.append(rest)
            continue
        prev_rest = k == 0 or textures[k - 1] == "rest"
        next_rest = k == n - 1 or textures[k + 1] == "rest"
        in_final = (ph.loop, ph.block) in final
        under_solo = ph.group == SOLO
        lead = ("tenor", "trumpet")[n_solo % 2]
        bars = len(ph.bars)
        if style == "Ballad":
            if tex == "solo_pad" and not ph.last_of_take:
                n_solo += 1
                fig = Figure("moving_pad", lead="tenor", parts=1, fill=bars >= 3)
            elif tex == "staggered":
                fig = Figure("moving_pad", lead="tenor", parts=2)
            else:
                fig = Figure("moving_pad", lead="trumpet", parts=2,
                             fill=bars >= 3 and next_rest and not ph.last_of_take)
        elif under_solo:
            # Room for the soloist: a short answer in the gap at the end of the soloist's phrase.
            n_solo += 1
            if tex == "call" and style != "Bossa nova":
                fig = Figure("trade")
            elif tex in ("hits", "riff") and style in ("Blues groove", "Funk groove"):
                fig = Figure("stabs", parts=2)
            else:
                fig = Figure("answer_solo", lead=lead, parts=1)
        elif ph.last_of_take:
            if style in ("Blues groove", "Funk groove"):
                fig = Figure("stabs", parts=three)
            else:
                fig = Figure("ending", parts=three if style == "Jazz swing" else 2)
        elif ph.group == INTRO:
            fig = Figure("stabs", parts=2) if tex == "hits" else Figure("answer", parts=2)
        elif tex == "solo_pad":
            # Once a harmonised trumpet + tenor phrase, once one horn's phrase (the tenor first), by turns.
            n_solo += 1
            if n_solo % 2 == 1:
                fig = Figure("line", parts=2, fill=style != "Bossa nova" and bars >= 4)
            else:
                fig = Figure("solo_line", lead="tenor" if n_solo % 4 == 2 else "trumpet", parts=1,
                             fill=style != "Bossa nova" and bars >= 4)
        elif tex == "staggered":
            fig = Figure("line_answer", parts=2)
        elif tex == "pad":
            fig = (Figure("ensemble", parts=three) if in_final
                   else Figure("line", parts=2, fill=style != "Bossa nova" and next_rest and bars >= 4))
        elif tex == "response":
            fig = Figure("trade") if (style == "Jazz swing" and rng.random() < 0.4) else Figure("answer", parts=2)
        elif tex == "call":
            fig = (Figure("ensemble", parts=three) if (in_final and style == "Jazz swing")
                   else Figure("call_response", parts=2))
        elif tex == "riff":
            fig = Figure("riff", parts=three if (in_final or ph.group in (CHORUS, INTERLUDE)) else 2)
        elif tex == "hits":
            fig = Figure("stabs", parts=three if (in_final or ph.group in (CHORUS, INTERLUDE, OUTRO)) else 2)
        else:
            fig = Figure("answer", parts=2)
        if (k > 0 and prev_rest and ph.first_in_block and not under_solo and style != "Ballad"
                and fig.name in ("line", "line_answer", "solo_line", "ensemble", "riff", "call_response")):
            fig = Figure(fig.name, fig.lead, fig.parts, True, fig.fill)  # a pickup into the new section
        out.append(fig)
    return out


# --- Who plays each section (BE2 batch 2: backing_instrumentation_plan) ------------------------------------


def block_labels(chord_list: Sequence[dict], cycle_len: int) -> list[tuple[tuple[int, int], str]]:
    """``((loop, block), label)`` for every section block of the take, in order (one pass of the song after another,
    so a second pass may get a different band than the first)."""
    import backing_section_arrangement as sa

    places = sa.build_plan(list(chord_list), max(1, int(cycle_len)))
    out: list[tuple[tuple[int, int], str]] = []
    for ev, p in zip(chord_list, places):
        key = (int(p.loop), int(p.block))
        if not out or out[-1][0] != key:
            out.append((key, str(ev.get("section") or "") if isinstance(ev, dict) else ""))
    return out


def planner_instrument(space: str = "", player: str = "") -> str:
    """What the instrumentation planner is told the musician plays: the wind family when known, else 'wind' for a
    horn / woodwind player, 'voice' for another melody instrument, '' (the arrangement as written)."""
    if player:
        return str(player)
    return {SPACE_HORN: "wind", SPACE_MELODIC: "voice"}.get(str(space or ""), "")


def section_winds(chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0, space: str = "",
                  player: str = "", available: Sequence[str] = ()):
    """``(SongPlan, {(loop, block): SectionPlan})``: the song's instrumentation plan over its section blocks."""
    import backing_instrumentation_plan as _ip

    blocks = block_labels(chord_list, cycle_len)
    plan = _ip.plan_song([label for _k, label in blocks], style=str(style), song_id=int(seed or 0),
                         instrument=planner_instrument(space, player), available=tuple(available or ()))
    return plan, {k: sp for (k, _label), sp in zip(blocks, plan.sections)}


def take_instrumentation(horns: Sequence[str] | None, chord_list: Sequence[dict], cycle_len: int, *, style: str,
                         seed: int = 0, extra_available: Sequence[str] = ()):
    """``(SongPlan, {(loop, block): SectionPlan})`` for a take: the plan :func:`render_setup` would make (the same
    style, seed, musician room / wind family from ``horns``' markers, and this server's winds), made once by the renderer
    so the rhythm section plays it too. ``extra_available``: instruments the take plays beyond the winds (the recorded
    Rock guitar) -- they only choose the plan's guitar / guitar_texture, never a wind (the winds and their parts stay
    exactly what the Horn section alone would plan)."""
    player = split_player(horns or ())
    _names, space = split_space(horns or ())
    return section_winds(chord_list, cycle_len, style=style, seed=seed, space=space, player=player,
                         available=tuple(sorted(available_winds() | frozenset(extra_available or ()))))


# The single-wind figures (backing_catalog_horn_lines) for the planner's one-instrument parts, and the level class
# (texture) each plays in: a fill or an answer is an answer; a countermelody or a pad is a bed.
SINGLE_FIGURES = {"fill": "wind_fill", "countermelody": "counter", "response": "wind_response", "pad": "wind_pad"}
SINGLE_TEXTURES = {"wind_fill": "response", "wind_response": "response", "counter": "solo_pad", "wind_pad": "solo_pad"}


def combine_with_instrumentation(phrases: Sequence[HornPhrase], textures: Sequence[str], figures: Sequence,
                                 by_block: dict) -> tuple[list[str], list, list[tuple[str, ...]]]:
    """``(textures, figures, winds)`` per phrase: this module's plan joined to the instrumentation plan.

    * Either plan rests -> the phrase rests (both must agree that it plays; only rests are ever added).
    * Two or three winds -> the phrase's own figure, played by them (top = highest register); a section figure takes
      as many parts as the section has winds.
    * One wind -> that wind's fill / countermelody / answer / pad (:data:`SINGLE_FIGURES`), in the level class
      :data:`SINGLE_TEXTURES` names.
    * Under a solo, never two phrases running: the soloist gets every other phrase to themselves at least."""
    from backing_catalog_horn_lines import Figure, by_register

    out_t: list[str] = []
    out_f: list = []
    out_w: list[tuple[str, ...]] = []
    for k, (ph, tex, fig) in enumerate(zip(phrases, textures, figures)):
        sp = by_block.get((ph.loop, ph.block))
        winds = by_register(sp.winds)[:3] if sp is not None else ()
        solo_again = ph.group == SOLO and k > 0 and phrases[k - 1].group == SOLO and out_t[-1] != "rest"
        if (tex == "rest" or getattr(fig, "name", "rest") == "rest" or not winds or sp.wind_part == "rest"
                or solo_again):
            out_t.append("rest")
            out_f.append(Figure("rest"))
            out_w.append(())
        elif len(winds) >= 2 and not (ph.group == SOLO and tex in ("hits", "riff", "call", "staggered")):
            # Behind a soloist two horns play only soft beds and answers (2026-12-12 rebalance: backgrounds, room for
            # the improviser); a busy figure there is one wind's short answer (the single-wind branch below).
            parts = fig.parts if fig.parts <= 1 else len(winds)
            out_t.append(tex)
            out_f.append(replace(fig, parts=parts))
            out_w.append(winds)
        else:
            name = SINGLE_FIGURES.get(sp.wind_part, "wind_fill") if len(winds) == 1 else "wind_response"
            winds = winds[:1]
            out_t.append(SINGLE_TEXTURES[name])
            out_f.append(Figure(name, lead="trumpet", parts=1))  # the top seat: the section's one wind
            out_w.append(winds)
    return out_t, out_f, out_w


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
    catalog_horns: bool = True  # backing_audio._two_horn_background: write() the phrases, level them with extra_lu
    figures: tuple = ()  # (first bar, backing_catalog_horn_lines.Figure) per phrase
    specs: tuple = ()  # backing_catalog_horn_lines.PhraseSpec per phrase: what write() plays
    trombone: bool = False  # the trombone's third part may play (its pack is present, a Jazz / Blues / Funk song)
    instrumentation: Any = None  # the song's backing_instrumentation_plan.SongPlan (None: the fixed trumpet + tenor)
    winds: tuple = ()  # (first bar, winds) per phrase: who plays it (() = rest / the take's own horns)
    silenced: tuple = ()  # winds switched Off (backing_instruments): written as on Auto, then left out of the take

    def describe(self) -> list[str]:
        figs = dict(self.figures)
        winds = dict(self.winds)
        return [f"bar {b + 1}: {t}" + (f" ({figs[b].label()})" if b in figs and t != "rest" else "")
                + (f" [{'+'.join(winds[b])}]" if winds.get(b) and t != "rest" else "")
                for b, t in self.phrases]

    def write(self, bars: Sequence, *, horns: Sequence[str] = HORN_SECTION, swing: float = 0.5, seed: int = 0):
        """Every horn's notes for the take's ``bars`` (backing_horn_arranger.ArrBar): backing_catalog_horn_lines.write."""
        import backing_catalog_horn_lines as _lines

        written = _lines.write(bars, self.specs, style=self.style, swing=swing, seed=seed, horns=tuple(horns)[:2],
                               trombone=self.trombone)
        if self.silenced:  # an Off wind's part is left out; every other part is exactly as written
            written.notes = {nm: v for nm, v in written.notes.items() if nm not in self.silenced}
        return written


def build_arrangement(chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0,
                      trombone: bool = False, space: str = "", player: str = "",
                      available: Sequence[str] | None = None, instrumentation: Any = None) -> CatalogHornArrangement | None:
    """The song's horn plan: which phrases play (their level class) and what each plays. ``trombone``: the third part
    may play (only for :data:`TROMBONE_STYLES`). ``available`` (the winds this server can play): who plays each
    section comes from the song's instrumentation plan (:func:`section_winds`, :func:`combine_with_instrumentation`);
    None keeps the fixed trumpet + tenor section (version 2). ``instrumentation``: the take's plan already made by
    the renderer (``(SongPlan, {(loop, block): SectionPlan})`` from :func:`section_winds` with these same inputs), so
    the band and the rhythm section play one plan; None plans here."""
    pol = space_policy(policy(style), space)
    if pol is None or not chord_list:
        return None
    from backing_catalog_horn_lines import PhraseSpec

    phrases = phrases_for(chord_list, cycle_len)
    textures = plan_textures(phrases, style, seed=seed, space=space)
    trombone = bool(trombone and style in TROMBONE_STYLES)
    figures = plan_figures(phrases, textures, style, seed=seed, trombone=trombone)
    song_plan = None
    winds: list[tuple[str, ...]] = [()] * len(phrases)
    if instrumentation is not None:
        song_plan, by_block = instrumentation
        textures, figures, winds = combine_with_instrumentation(phrases, textures, figures, by_block)
    elif available is not None:
        song_plan, by_block = section_winds(chord_list, cycle_len, style=style, seed=seed, space=space, player=player,
                                            available=available)
        textures, figures, winds = combine_with_instrumentation(phrases, textures, figures, by_block)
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
    specs = tuple(
        PhraseSpec(first=ph.first_bar, n_bars=len(ph.bars), texture=tex, figure=fig,
                   dynamic=float(pol.velocity + _GROUP_DYNAMIC.get(ph.group, 0.0)), winds=tuple(w))
        for ph, tex, fig, w in zip(phrases, textures, figures, winds)
    )
    return CatalogHornArrangement(
        style=str(style), bars=tuple(bars), phrases=tuple((ph.first_bar, t) for ph, t in zip(phrases, textures)),
        setups=pol.setups, extra_lu=pol.extra_lu,
        figures=tuple((ph.first_bar, f) for ph, f in zip(phrases, figures)), specs=specs, trombone=trombone,
        instrumentation=song_plan, winds=tuple((ph.first_bar, tuple(w)) for ph, w in zip(phrases, winds)),
    )


def render_setup(horns: Sequence[str], chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0,
                 instrumentation: Any = None, song_title: Any = "", genre: Any = "", song_artist: Any = "",
                 instruments: Any = ""):
    """``(plan, arrangement)`` for ``backing_audio._horn_background``, or None (no horns: render as before).
    ``instrumentation``: the take's plan from :func:`take_instrumentation` (made once, early in the render, and played
    by the whole band); None plans it here, with the same inputs (identical result)."""
    player = split_player(horns)
    horns, space = split_space(horns)
    if len(horns) < 2 or not style_supported(style) or not horns_playable(horns):
        return None
    # Who plays each section: the song's instrumentation plan over every wind this server can play (BE2 batch 2).
    # Only the winds it chooses are rendered, so only their packs are opened (backing_horns._pack, per instrument).
    if SONG_ARRANGER:
        import backing_song_arranger as _sa

        import backing_instruments as _bi

        # The musician's Backing instruments ("" = every wind on Auto: exactly as before). Always winds are seated;
        # the song is arranged as on Auto, and Off winds' parts are then left out (owner 2026-12-12: no stand-in,
        # every other wind keeps its own part).
        _avail = available_winds()
        arrangement = _sa.build(chord_list, cycle_len, style=str(style), seed=seed, title=song_title, genre=genre,
                                space=space, player=player, available=_avail, artist=song_artist,
                                required=_bi.winds_required(instruments, _avail))
        _off = _bi.silenced(instruments)
        if arrangement is not None and _off:
            import dataclasses as _dc

            _kept = tuple((b, tuple(w for w in ws if w not in _off)) for b, ws in arrangement.winds)
            if not any(ws for _b, ws in _kept):
                return None  # every wind of this song's band is Off: no winds at all
            arrangement = _dc.replace(arrangement, winds=_kept, silenced=tuple(sorted(_off)))
    else:
        arrangement = build_arrangement(chord_list, cycle_len, style=style, seed=seed,
                                        trombone=str(style) in TROMBONE_STYLES and trombone_playable(), space=space,
                                        player=player, available=available_winds(), instrumentation=instrumentation)
    if arrangement is None:
        return None
    return CatalogHornPlan(horns=horns), arrangement


# --- The Backing page's choice (session-scoped, per song visit) ---------------------------------------------

CHOICE_KEY = "_backing_horn_section"  # {"sync_id": <song visit>, "on": bool}


# BE2 batch 2 (user 2026-12-07: "the instruments actually enabled where appropriate, rather than indefinitely
# remaining behind disabled feature switches"): every song that suits a horn section starts with it ON; the switch
# turns it off for this song visit.
DEFAULT_ON = True


def choice_on(session: Any, sync_id: Any) -> bool:
    """The Horn section plays for THIS song visit: the musician's own choice for it, else :data:`DEFAULT_ON`."""
    try:
        raw = session.get(CHOICE_KEY)
    except Exception:
        return DEFAULT_ON
    if isinstance(raw, dict) and str(raw.get("sync_id") or "") == str(sync_id or ""):
        return bool(raw.get("on"))
    return DEFAULT_ON


def set_choice(session: Any, sync_id: Any, on: bool) -> None:
    session[CHOICE_KEY] = {"sync_id": str(sync_id or ""), "on": bool(on)}


HELP_TEXT = (
    "Adds recorded horns and woodwinds to the band, chosen for this song and each of its sections: a harmonised "
    "duo or trio in some sections, a single trumpet, sax, clarinet or flute playing fills, countermelodies or "
    "answers in others, and rests in between -- never everyone at once. They lay out or answer sparingly under "
    "solos and leave extra room when you play a horn yourself. On for every song that suits it; switch it off "
    "for this song here. Arrangement only: song, key and tempo stay the same."
)

# Style Jam's Horn section control (jam_generation_form): its values and the ensemble each one plays.
STYLE_JAM_HORN_CHOICES: tuple[str, ...] = ("Off", "On")
STYLE_JAM_HORN_DEFAULT = "On"  # BE2 batch 2 (2026-12-07): a Style Jam whose style takes horns starts with them
STYLE_JAM_HORN_ENSEMBLE = "Jazz quintet"
# Style Jam styles (improvisation_intelligence.STYLE_JAM_STYLES) whose band takes a horn section.
STYLE_JAM_HORN_STYLES: tuple[str, ...] = ("Jazz Swing", "Blues", "Funk", "Bossa Nova", "Neo Soul")


def style_jam_ensemble(choice: Any, style: Any = "") -> str:
    """The ensemble a Style Jam plays with its Horn section choice: the Jazz quintet when On (and the horns can
    play, and the style takes horns when given), else '' (Style Jam's own band, as before)."""
    c = str(choice or "").strip().lower() or STYLE_JAM_HORN_DEFAULT.lower()  # no choice yet: the default
    if c != "on":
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
    "STYLE_JAM_HORN_DEFAULT",
    "DEFAULT_ON",
    "SPACE_HORN",
    "SPACE_MELODIC",
    "musician_space",
    "musician_player",
    "with_space",
    "split_space",
    "split_player",
    "band_tag",
    "available_winds",
    "block_labels",
    "section_winds",
    "take_instrumentation",
    "combine_with_instrumentation",
    "space_policy",
    "build_arrangement",
    "choice_on",
    "eligible",
    "horns_for_take",
    "horns_playable",
    "PLAN_VERSION",
    "TROMBONE_STYLES",
    "phrases_for",
    "plan_figures",
    "plan_textures",
    "render_setup",
    "set_choice",
    "style_jam_ensemble",
    "take_tag",
    "trombone_playable",
)
