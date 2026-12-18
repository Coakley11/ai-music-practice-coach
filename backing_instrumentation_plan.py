"""Who plays what, song by song and section by section (BE2 batch 2, user 2026-12-07). Pure planning: no audio.

The user: "do not make all horn and woodwind instruments automatically play together. Choose individual instruments and
combinations according to the particular song and section." Wanted: harmonised horn sections where musically
appropriate; individual trumpet / saxophone / clarinet / flute fills; tasteful countermelodies; instruments entering and
leaving through the song; acoustic guitar strumming, fingerpicking and arpeggios; jazz guitar comping; electric guitar
for Rock and Pop; more varied drums, bass lines and accompaniment rhythms; every song source; the Solo section leaves
room for the musician (sparse pads and occasional responses only).

How a plan is made (deterministic: the same song always gets the same band, so a take is repeatable and cacheable):

1. **The song's band.** Each groove family has a palette of suitable instruments (:data:`PALETTES`). A song picks a
   subset from its own identity (title / artist / source id): one jazz tune gets trumpet + tenor, another an alto with
   a flute bridge, a bossa a flute and nylon guitar, a funk tune trumpet + tenor + baritone. Only instruments whose
   recorded pack is on this server are chosen (:func:`plan_song` takes ``available``).
2. **Each section's role decides who plays and how** (:data:`SECTION_RULES`): the intro is sparse (rhythm section, a
   single pickup at most); a verse is thinner (a single instrument's fill at phrase ends, or a quiet countermelody,
   guitar picking rather than strumming); a chorus is fuller (a harmonised section of two or three horns, strummed
   guitar, a busier drum variation); a bridge contrasts (a different instrument enters, others drop out); a solo leaves
   room (rhythm section, sparse pad or an occasional answer, never a line over the soloist); the last chorus / outro is
   the fullest, with a fill into it.
3. **Never over the musician** (:func:`musician_room`): a horn / woodwind player's own instrument family is not the one
   that carries countermelodies or fills over the tune; the section rests more and plays answers in the gaps. Nothing is
   excluded only because its range overlaps -- the voicing is placed and levelled around the musician instead.
4. **Entries and exits.** No instrument plays every section: consecutive sections rotate the colour instrument, and a
   horn section never plays more than two sections in a row.

The renderer reads a :class:`SongPlan` (one :class:`SectionPlan` per section block) and its :func:`plan_tag` joins the
take's identity.
"""
from __future__ import annotations

import zlib
from dataclasses import dataclass, field
from typing import Any, Iterable, Sequence

# 2: an unlabelled / lettered section ("A1", "A2", "Head": role neutral) of a horn-section idiom (Jazz, Blues, Funk,
#    Latin: palettes whose harmonised roles include the interlude) is harmonised on every second neutral block and on
#    the song's last neutral block -- an AABA standard's horns otherwise never played together; a generic "wind"
#    player (the take knows only that the musician plays a horn) gets a wind player's room; a trio band enters as a
#    duo (its lead and one other) and plays as a trio on every second harmonised section and at the end.
# 3: the 2026-12-12 rebalance (owner): more sections play (solo backgrounds, more verse colour), a wind player keeps
#    the harmonised sections and hears its own family in the band (the practice instrument never removes an
#    instrument), the Rock palette gets an accent section (choruses / ending only).
PLAN_VERSION = 3

# Instruments: winds are backing_horns.HORNS keys; guitars are pack folder names under assets/instruments.
TRUMPET, TROMBONE = "trumpet", "trombone"
SOPRANO, ALTO, TENOR, BARI = "soprano", "alto", "tenor", "baritone"  # backing_horns.HORNS keys
CLARINET, FLUTE = "clarinet", "flute"
STEEL, NYLON, ARCHTOP, ELECTRIC = "acoustic_steel", "acoustic_nylon", "archtop_guitar", "electric_guitar"
HORNS = (TRUMPET, TROMBONE, SOPRANO, ALTO, TENOR, BARI)
WOODWINDS = (CLARINET, FLUTE)
GUITARS = (STEEL, NYLON, ARCHTOP, ELECTRIC)

# Section roles (backing_section_arrangement.section_role).
INTRO, VERSE, PRE, CHORUS, REFRAIN, BRIDGE, INTERLUDE, SOLO, BREAKDOWN, OUTRO, NEUTRAL = (
    "intro", "verse", "pre", "chorus", "refrain", "bridge", "interlude", "solo", "breakdown", "outro", "neutral")

# What the horns / woodwinds do in a section.
REST, FILL, COUNTER, PAD, HARMONISED, RESPONSE, RIFF = (
    "rest", "fill", "countermelody", "pad", "harmonised", "response", "riff")
# Guitar textures.
G_REST, STRUM, FINGERPICK, ARPEGGIO, COMP, CHUG, CLEAN_ARP = (
    "rest", "strum", "fingerpick", "arpeggio", "comp", "chug", "clean_arpeggio")


@dataclass(frozen=True)
class Palette:
    """The instruments a groove family may use, and how its sections like to sound."""

    horns: tuple[str, ...]            # candidates for a harmonised section / fills (picked per song)
    colour: tuple[str, ...]           # single-instrument colours: fills, countermelodies, bridge entries
    guitars: tuple[str, ...]          # guitar candidates, first = most typical
    section_max: int                  # most horns in a harmonised section
    guitar_textures: dict[str, str]   # role -> guitar texture
    harmonised_roles: tuple[str, ...]  # roles where a horn section may play together


_JAZZ = Palette(
    horns=(TRUMPET, TENOR, ALTO, TROMBONE), colour=(TRUMPET, TENOR, ALTO, CLARINET, FLUTE), guitars=(ARCHTOP,),
    section_max=3, guitar_textures={INTRO: G_REST, VERSE: COMP, CHORUS: COMP, BRIDGE: COMP, SOLO: COMP, OUTRO: COMP},
    harmonised_roles=(CHORUS, REFRAIN, INTERLUDE, OUTRO),
)
_BOSSA = Palette(
    horns=(TENOR, TRUMPET), colour=(FLUTE, TENOR, SOPRANO, CLARINET), guitars=(NYLON,),
    section_max=2, guitar_textures={INTRO: FINGERPICK, VERSE: FINGERPICK, CHORUS: COMP, BRIDGE: ARPEGGIO,
                                    SOLO: FINGERPICK, OUTRO: FINGERPICK},
    harmonised_roles=(CHORUS, OUTRO),
)
_BALLAD = Palette(
    # Steel-string first for ballads (user 2026-12-08: steel for Pop, Country, Ballads and Jewish music; nylon for
    # Bossa / Latin; archtop for Jazz).
    horns=(ALTO, TENOR, TROMBONE), colour=(FLUTE, CLARINET, ALTO, SOPRANO), guitars=(STEEL, NYLON),
    section_max=2, guitar_textures={INTRO: ARPEGGIO, VERSE: FINGERPICK, CHORUS: ARPEGGIO, BRIDGE: FINGERPICK,
                                    SOLO: FINGERPICK, OUTRO: ARPEGGIO},
    harmonised_roles=(CHORUS, OUTRO),
)
_BLUES = Palette(
    horns=(TENOR, TRUMPET, BARI, TROMBONE), colour=(TENOR, TRUMPET, ALTO), guitars=(ELECTRIC, ARCHTOP),
    section_max=3, guitar_textures={INTRO: COMP, VERSE: COMP, CHORUS: COMP, BRIDGE: COMP, SOLO: COMP, OUTRO: COMP},
    harmonised_roles=(CHORUS, REFRAIN, INTERLUDE, OUTRO),
)
_FUNK = Palette(
    horns=(TRUMPET, TENOR, BARI, TROMBONE, ALTO), colour=(TENOR, ALTO, TRUMPET), guitars=(ELECTRIC,),
    section_max=3, guitar_textures={INTRO: CHUG, VERSE: CHUG, CHORUS: CHUG, BRIDGE: CLEAN_ARP, SOLO: CHUG, OUTRO: CHUG},
    harmonised_roles=(CHORUS, REFRAIN, INTERLUDE, PRE, OUTRO),
)
_POP = Palette(
    horns=(ALTO, TRUMPET), colour=(FLUTE, ALTO, CLARINET), guitars=(STEEL, ELECTRIC),
    section_max=2, guitar_textures={INTRO: ARPEGGIO, VERSE: FINGERPICK, PRE: ARPEGGIO, CHORUS: STRUM,
                                    BRIDGE: ARPEGGIO, SOLO: STRUM, OUTRO: STRUM},
    harmonised_roles=(CHORUS, OUTRO),
)
_ROCK = Palette(
    # 2026-12-12: selective accents only -- a horn section in the choruses and the ending, no colour lines.
    horns=(TRUMPET, TENOR, TROMBONE), colour=(), guitars=(ELECTRIC, STEEL),
    section_max=3, guitar_textures={INTRO: CLEAN_ARP, VERSE: CHUG, PRE: CHUG, CHORUS: CHUG, BRIDGE: CLEAN_ARP,
                                    SOLO: CHUG, OUTRO: CHUG},
    harmonised_roles=(CHORUS, OUTRO),
)
_LATIN = Palette(
    horns=(TRUMPET, TROMBONE, TENOR, ALTO), colour=(FLUTE, TRUMPET, TENOR), guitars=(NYLON,),
    section_max=3, guitar_textures={INTRO: COMP, VERSE: COMP, CHORUS: COMP, BRIDGE: ARPEGGIO, SOLO: COMP, OUTRO: COMP},
    harmonised_roles=(CHORUS, REFRAIN, INTERLUDE, OUTRO),
)
_COUNTRY_FOLK = Palette(
    horns=(), colour=(FLUTE, CLARINET), guitars=(STEEL, NYLON),
    section_max=0, guitar_textures={INTRO: FINGERPICK, VERSE: FINGERPICK, CHORUS: STRUM, BRIDGE: ARPEGGIO,
                                    SOLO: STRUM, OUTRO: STRUM},
    harmonised_roles=(),
)

PALETTES: dict[str, Palette] = {
    "jazz": _JAZZ, "bossa": _BOSSA, "ballad": _BALLAD, "blues": _BLUES, "funk": _FUNK, "pop": _POP,
    "rock": _ROCK, "latin": _LATIN, "folk": _COUNTRY_FOLK,
}


def groove_family(style: Any, genre: Any = "") -> str:
    """The palette a take uses, from its groove (and the song's genre for a ballad)."""
    s = str(style or "").lower()
    g = str(genre or "").lower()
    if "bossa" in s or "samba" in s:
        return "bossa"
    if "latin" in s or "salsa" in s or "mambo" in s or "cha" in s:
        return "latin"
    if "funk" in s or "soul" in s or "r&b" in s or "motown" in s:
        return "funk"
    if "blues" in s or "shuffle" in s:
        return "blues"
    if "ballad" in s:
        return "pop" if g in ("pop", "rock") else "ballad"
    if "rock" in s:
        return "rock"
    if "country" in s or "folk" in s:
        return "folk"
    if "pop" in s:
        return "pop"
    if "swing" in s or "jazz" in s or "bebop" in s:
        return "jazz"
    return "pop"


# ---- The musician -------------------------------------------------------------------------------------------------
_FAMILY_OF = {TRUMPET: "trumpet", TROMBONE: "trombone", SOPRANO: "sax", ALTO: "sax", TENOR: "sax", BARI: "sax",
              CLARINET: "clarinet", FLUTE: "flute"}


def musician_family(instrument: Any) -> str:
    """'sax' / 'trumpet' / 'trombone' / 'clarinet' / 'flute' for a wind player, '' otherwise."""
    low = str(instrument or "").lower()
    for key in ("sax", "trumpet", "trombone", "clarinet", "flute"):
        if key in low:
            return key
    return ""


def musician_room(instrument: Any) -> dict[str, float]:
    """How much room the arrangement leaves: ``rest_bias`` (0..1 more rests in tune / solo sections) and ``level_db``
    (horns / woodwinds lower). A wind player gets the most; another melody instrument a little; others none."""
    fam = musician_family(instrument)
    if fam or str(instrument or "").strip().lower() in ("wind", "horn"):
        # Rebalanced 2026-12-07 (was 0.35 / -3 dB): the room comes from level, placement and lighter parts, not
        # from removing whole sections (a tenor player still hears a musically interesting band).
        # 2026-12-12 (owner: 70-85 % of the section, not another 5-10 dB): a light touch.
        return {"rest_bias": 0.04, "level_db": -0.5}
    low = str(instrument or "").lower()
    if any(k in low for k in ("violin", "viola", "cello", "voice", "vocal", "sing", "harmonica")):
        return {"rest_bias": 0.06, "level_db": -0.5}
    return {"rest_bias": 0.0, "level_db": 0.0}


# ---- Plans --------------------------------------------------------------------------------------------------------
@dataclass(frozen=True)
class SectionPlan:
    index: int                      # section block index in the take
    role: str
    winds: tuple[str, ...]          # horns / woodwinds that play in this section ((): none)
    wind_part: str                  # REST / FILL / COUNTER / PAD / HARMONISED / RESPONSE / RIFF
    guitar: str                     # '' = no guitar
    guitar_texture: str
    drum_variation: int             # 0 = the groove as written; 1..3 busier / different patterns
    fill_into_next: bool            # a drum (and, if winds play, a pickup) fill into the next section
    bass_variation: int             # 0 = as written; 1 = walking / busier; 2 = pedal / sparser
    level_db: float = 0.0           # winds' level offset (musician room, section dynamics)
    # Which occurrence of its role this section is (0 = the first verse / chorus, 1 = the second ...): a repeated
    # verse or chorus may vary its accompaniment (piano comping / voicing, guitar texture) by it. New per-section
    # fields (e.g. the piano's comping and voicing) go after this one, each with a default.
    repeat_index: int = 0


@dataclass(frozen=True)
class SongPlan:
    family: str
    band_winds: tuple[str, ...]     # the song's chosen winds (subset of the palette)
    band_guitar: str
    sections: tuple[SectionPlan, ...] = field(default_factory=tuple)


def _rng(seed_text: str):
    import random

    return random.Random(zlib.crc32(f"instrumentation:{PLAN_VERSION}:{seed_text}".encode("utf-8", "replace")))


def _choose_band(pal: Palette, rng, available: set[str], musician_fam: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """The song's harmonised-section horns and its colour instruments, from what is available."""
    horns = [h for h in pal.horns if h in available]
    rng.shuffle(horns)
    n = min(pal.section_max, len(horns))
    if n >= 2:
        n = rng.choice([k for k in (2, 3) if k <= n])  # a duo or a trio: not always the biggest section
    section = tuple(sorted(horns[:n], key=pal.horns.index)) if n >= 2 else ()
    colours = [c for c in pal.colour if c in available]
    rng.shuffle(colours)
    # 2026-12-12 (owner: "Selecting a practice instrument should not automatically prevent the user from hearing that
    # instrument in the backing band"): the musician's own family is chosen like any other colour.
    return section, tuple(colours[:2])


def plan_song(
    sections: Sequence[str],
    *,
    style: Any,
    genre: Any = "",
    song_id: Any = "",
    instrument: Any = "",
    available: Iterable[str] = (),
) -> SongPlan:
    """The plan for a take whose section blocks are labelled ``sections`` (one label per block, in order)."""
    from backing_section_arrangement import section_role

    fam = groove_family(style, genre)
    pal = PALETTES[fam]
    avail = set(available or ())
    rng = _rng(f"{fam}:{song_id}")
    room = musician_room(instrument)
    mfam = musician_family(instrument)
    wp = bool(mfam) or str(instrument or "").strip().lower() in ("wind", "horn")  # the musician plays a wind
    section_horns, colours = _choose_band(pal, rng, avail, mfam)
    guitar = next((g for g in pal.guitars if g in avail), "")
    roles = [section_role(s) for s in sections]
    n = len(roles)
    out: list[SectionPlan] = []
    horn_run = 0
    colour_i = 0
    n_harm = 0
    # Lettered / unlabelled sections (neutral) that may be harmonised: every second one and the last one, in a horn-
    # section idiom, for a musician who is not a wind player. A wind player carries the tune: no section over it --
    # one wind answers in the gaps there instead (2026-12-07 rebalance: room, not silence).
    neutral_at = [i for i, r in enumerate(roles) if r == NEUTRAL]
    harmonised_neutral = set()
    if INTERLUDE in pal.harmonised_roles:
        # 2026-12-12: every lettered section of a horn-section idiom may be harmonised (was every second one and the
        # last): the horn plan decides how much plays; the two-in-a-row limit below still brings a colour in between.
        harmonised_neutral = set(neutral_at[1:])  # the first one stays a colour: the section enters, not starts
    # 2026-12-12: a wind player keeps the harmonised sections (a full horn section to practise with); the room is in
    # the horn plan's lighter hand over the tune, not in removed sections.
    answer_neutral: set[int] = set()
    seen_roles: dict[str, int] = {}
    for i, role in enumerate(roles):
        repeat_index = seen_roles.get(role, 0)
        seen_roles[role] = repeat_index + 1
        last = i == n - 1
        nxt = roles[i + 1] if i + 1 < n else ""
        busy_rest = room["rest_bias"]
        winds: tuple[str, ...] = ()
        part = REST
        if role == SOLO:
            # Room for the improviser: at most a sparse pad or an occasional answer, by one instrument.
            # 2026-12-12: a solo is one block, so one coin toss used to silence every background in it. The section's
            # first two horns are always there for backgrounds (pads, answers, now and then a riff); the horn plan
            # decides which phrases play (its solo rests and "never two solo phrases running" keep the soloist room).
            if section_horns:
                r = rng.random()
                winds, part = tuple(section_horns[:2]), (PAD if r < 0.45 else RESPONSE if r < 0.85 else RIFF)
            elif colours:
                winds, part = (colours[0],), RESPONSE
        elif role == INTRO:
            if colours and rng.random() < 0.3:
                winds, part = (colours[0],), FILL  # one pickup into the tune
        elif i in answer_neutral and (section_horns or colours):
            # A wind player's tune: one wind (not of the musician's family when another can) answers in its gaps or
            # pads under it, where a pianist would hear the section harmonised.
            pool = [w for w in section_horns + colours if _FAMILY_OF.get(w, "") != mfam] or list(section_horns + colours)
            winds, part = (pool[colour_i % len(pool)],), (RESPONSE if rng.random() < 0.6 else PAD)
        elif ((role in pal.harmonised_roles or i in harmonised_neutral) and section_horns and horn_run < 2
              and rng.random() > busy_rest * 0.6):
            winds, part = section_horns, (HARMONISED if role != PRE else RIFF)
            if len(section_horns) >= 3 and not (n_harm % 2 == 1 or role == OUTRO or last):
                # Instruments enter and leave: the trio's lead with one of the others, the full trio next time.
                other = section_horns[1 + rng.randrange(len(section_horns) - 1)]
                winds = (section_horns[0], other)
            n_harm += 1
        elif role in (VERSE, NEUTRAL, PRE):
            if colours and rng.random() > 0.2 + busy_rest:
                c = colours[colour_i % len(colours)]
                winds, part = (c,), (FILL if rng.random() < 0.6 or wp else COUNTER)
        elif role == BRIDGE:
            if colours:
                c = colours[(colour_i + 1) % len(colours)]  # a different colour enters for the bridge
                winds, part = (c,), (COUNTER if not wp else PAD)
        elif role in (CHORUS, REFRAIN, OUTRO, INTERLUDE) and colours:
            winds, part = (colours[colour_i % len(colours)],), (RESPONSE if wp else FILL)
        if part == HARMONISED:
            horn_run += 1
        else:
            horn_run = 0
        if len(winds) == 1:
            colour_i += 1
        gtex = pal.guitar_textures.get(role, pal.guitar_textures.get(VERSE, G_REST)) if guitar else G_REST
        drums = {INTRO: 0, VERSE: 0, PRE: 1, CHORUS: 2, REFRAIN: 2, BRIDGE: 1, SOLO: 1, INTERLUDE: 2,
                 BREAKDOWN: 3, OUTRO: 2}.get(role, 0)
        bass = {CHORUS: 1, REFRAIN: 1, SOLO: 1, BRIDGE: 2, INTRO: 2}.get(role, 0)
        fill = bool(nxt and nxt != role) or last
        level = room["level_db"] + ({SOLO: -1.5, VERSE: -0.5, INTRO: -1.0, CHORUS: 0.5, OUTRO: 0.5}.get(role, 0.0))
        out.append(SectionPlan(index=i, role=role, winds=winds, wind_part=part, guitar=guitar,
                               guitar_texture=gtex, drum_variation=drums, fill_into_next=fill,
                               bass_variation=bass, level_db=level, repeat_index=repeat_index))
    return SongPlan(family=fam, band_winds=tuple(dict.fromkeys(section_horns + colours)), band_guitar=guitar,
                    sections=tuple(out))


def plan_tag(plan: SongPlan | None) -> str:
    """Part of the take's identity ('' when there is no plan)."""
    if plan is None:
        return ""
    body = "|".join(f"{s.role}:{'+'.join(s.winds)}:{s.wind_part}:{s.guitar_texture}:{s.drum_variation}"
                    for s in plan.sections)
    return f"+inst{PLAN_VERSION}:{zlib.crc32(body.encode()):08x}"


__all__ = (
    "PALETTES", "PLAN_VERSION", "Palette", "SectionPlan", "SongPlan", "groove_family", "musician_family",
    "musician_room", "plan_song", "plan_tag",
)
