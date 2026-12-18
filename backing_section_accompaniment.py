"""The song's instrumentation plan played by the rhythm section, section by section (BE2 batch 2, 2026-12-07).

User requirements (2026-12-07): the arrangement develops through the whole song -- different piano voicings and
comping through a song, guitar textures by section, different textures between sections, tasteful variation when a
verse or chorus repeats, natural transitions and dynamics, a lighter accompaniment under a solo, varied drums (fills
into new sections) and bass lines that develop; never repetitive, never too busy, never in the musician's way; and
it must sound intentional, not random: everything is a pure function of the song (the same take always plays the
same way).

The renderer (``backing_audio.synthesize_chords_to_numpy``) computes the song's
:class:`backing_instrumentation_plan.SongPlan` once per take (the same plan the Horn section plays), then
:func:`build` turns it into one :class:`SectionBar` per rendered bar. Each player reads its part of the bar through
the parameters it already has:

* **piano** -- :class:`PianoComp`, an optional argument of ``backing_pianist.Pianist.bar``: how dense the comping is
  (sparser in verses / heads, fuller in choruses, sparsest under a solo: never more notes than a head), the phrase
  ideas keyed by (role, phrase within the section) so a repeated verse / chorus keeps its rhythmic structure while
  ``variant`` (the plan's ``repeat_index``) changes its smaller choices, the voicing colour (close / open / spread /
  shells) and the hands' register;
* **drums** -- :func:`adjust_texture` (``SectionTexture`` hats / ghosts / open hat) and the section-end fill size
  (``backing_drum_kit.BarContext.fill``: small / medium / big / ending), varied by ``repeat_index``;
* **bass** -- :func:`adjust_texture` (``SectionTexture.bass`` two-feel / held roots, ``bass_density``) and
  :func:`adjust_grid` (a thinner first verse, a pushed note in a repeated chorus) where the bass voice supports it;
* **guitar** -- :func:`rock_guitar_part`: the recorded Rock guitar's part per section (``backing_rock_guitar`` PARTS)
  from the plan's ``guitar_texture``; :func:`guitar_texture_params` documents the acoustic / nylon / archtop patterns,
  which ``backing_acoustic_guitar`` plays (``SectionBar.guitar`` / ``guitar_texture``) once their packs exist;
* **dynamics** -- :attr:`SectionBar.dynamic`: an arc over the whole take (intro < verse < chorus, the last chorus /
  out-head the peak, solos lighter), a few percent at most: the textures carry the energy.

One switch, ``MUSIC_SECTION_ARRANGEMENT`` (on by default for BE2 batch 2, backing_sound_defaults): ``0`` renders
exactly as before (no plan is read, no parameter changes). :func:`renderer_tag` joins the take's identity when on.
"""
from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Any, Sequence

import backing_section_arrangement as sa
from backing_sound_defaults import sound_switch as _sound_switch

SWITCH = "MUSIC_SECTION_ARRANGEMENT"
# 1: BE2 batch 2 (2026-12-07) -- the first section-by-section accompaniment.
VERSION = 1

# Accompaniment roles beyond the chart's: a lettered / unlabelled section is the tune (HEAD); in the take's last pass
# of a song played more than once it is the out head (OUT).
HEAD, OUT = "head", "out"


# "instruments" (BE2 batch 2A): the plan's guitar and winds play section by section, while the rhythm section (piano
# comping, drum textures and fills, bass development, the dynamic arc) plays exactly as with the switch off.
# Any other "on" value is the full section-by-section accompaniment (batch 2B).
INSTRUMENTS = "instruments"


def mode() -> str:
    """'off', 'instruments' or 'full'."""
    raw = str(_sound_switch(SWITCH) or "").strip().lower()
    if raw in {"", "0", "off", "false", "no"}:
        return "off"
    return INSTRUMENTS if raw in {INSTRUMENTS, "instrument", "instr"} else "full"


def enabled() -> bool:
    """The plan is made and its guitar plays (instruments or full)."""
    return mode() != "off"


def rhythm_enabled() -> bool:
    """The rhythm section plays the plan too (full mode only)."""
    return mode() == "full"


def renderer_tag() -> str:
    """Part of a take's identity ('' when off). The plan itself is a pure function of the song (title, artist, chords,
    section labels, groove: already in the take's key), the planner's version, this module's version, the winds on
    the server and the musician's wind family (both already in the Horn section's tag when horns play; without horns
    the accompaniment does not read them) -- so a version tag is enough for a changed arrangement never to replay an
    old take. :func:`take_plan_tag` is the plan's own digest (diagnostics, LAST_MIX_STATS)."""
    if not enabled():
        return ""
    import backing_instrumentation_plan as _ip

    # + the recorded acoustic / archtop guitars ('' while none of their packs is on the server: no take changes).
    return f"+secarr{VERSION}.{_ip.PLAN_VERSION}" + ("" if rhythm_enabled() else "i") + _acoustic_tag()


def _acoustic_tag() -> str:
    try:
        import backing_acoustic_guitar as _ag

        return _ag.renderer_tag()
    except Exception:
        return ""


def take_plan_tag(song_plan: Any) -> str:
    import backing_instrumentation_plan as _ip

    return f"+secarr{VERSION}" + _ip.plan_tag(song_plan) if song_plan is not None else ""


# --- What each bar is told ---------------------------------------------------------------------------------------


@dataclass(frozen=True)
class PianoComp:
    """The pianist's instructions for one bar (``backing_pianist.Pianist.bar(..., comp=)``)."""

    section_key: str = ""     # the section's role: phrases are chosen per (role, phrase in the section)
    variant: int = 0          # the plan's repeat_index: a repeated section changes its smaller choices
    block_bar: int = 0        # the bar within its section block (0 starts the section's first phrase)
    density: float = 1.0      # < 1 sparser (more space, plainer ideas), > 1 fuller
    full: bool | None = None  # the fuller half of the style's ideas (None: the pianist's own rule)
    voicing: str = ""         # "" as always | close | open | spread | shell
    register: int = 0         # semitones added to the hands' place
    velocity: float = 1.0
    keep_ceiling: bool = False  # under a solo the right hand stays under the soloist (the melody's ceiling)

    @property
    def light(self) -> bool:
        """A light section (a solo): no added answers, figures or pickups -- never more notes than a head."""
        return self.density < 0.75


@dataclass(frozen=True)
class SectionBar:
    role: str                 # the accompaniment role (chart role, or head / out for lettered sections)
    repeat_index: int
    block_bar: int
    block_bars: int
    piano: PianoComp
    hats: str = ""            # "" = the texture's own | lighter | denser
    ghosts: bool | None = None
    open_hat_and4: bool | None = None
    fill: str = ""            # at a section's last bar: small / medium / big / ending ("" = the drummer's own)
    bass: str = ""            # "" = the texture's own | half | roots
    bass_density: float = 1.0
    bass_push: bool = False   # one pushed note (the "and" of 2) on this bar, where the bass plays the grid
    bass_thin: bool = False   # the grid's last bass note left out (a first verse)
    guitar_part: str = ""     # backing_rock_guitar part ("" = the guitarist's own)
    guitar_level: float = 1.0
    dynamic: float = 1.0      # x the bar's intensity (the song's arc)
    # The plan's guitar and its texture for the section (backing_acoustic_guitar plays them when the guitar is
    # acoustic_steel / acoustic_nylon / archtop_guitar and its pack is on the server).
    guitar: str = ""
    guitar_texture: str = ""


# Piano by role: (density, full, voicing, register, velocity).
_PIANO = {
    sa.INTRO: (0.85, False, "close", 0, 0.94),
    sa.VERSE: (0.85, False, "close", 0, 0.96),
    HEAD: (0.9, False, "close", 0, 0.97),
    sa.NEUTRAL: (0.9, False, "close", 0, 0.97),
    sa.PRE: (1.0, False, "open", 1, 1.0),
    sa.CHORUS: (1.15, True, "open", 2, 1.03),
    sa.REFRAIN: (1.1, True, "open", 2, 1.02),
    OUT: (1.1, True, "open", 2, 1.03),
    sa.BRIDGE: (0.9, False, "spread", -2, 0.97),
    sa.INTERLUDE: (1.05, True, "open", 1, 1.0),
    sa.SOLO: (0.6, False, "shell", -2, 0.88),
    sa.BREAKDOWN: (0.7, False, "close", -2, 0.9),
    sa.OUTRO: (1.0, True, "open", 1, 1.0),  # the song's end stays full (the ending texture thins its last bars)
}
# A repeated section's voicing colour (odd repeats): the same ideas, another colour.
_VOICING_REPEAT = {"close": "open", "open": "spread", "spread": "close", "shell": "shell"}
# The song's arc by role (x the bar's intensity).
_ROLE_DYNAMIC = {sa.INTRO: 0.95, sa.VERSE: 0.98, HEAD: 0.99, sa.NEUTRAL: 0.99, sa.PRE: 1.0, sa.CHORUS: 1.03,
                 sa.REFRAIN: 1.02, OUT: 1.03, sa.BRIDGE: 0.98, sa.INTERLUDE: 1.01, sa.SOLO: 0.94,
                 sa.BREAKDOWN: 0.93, sa.OUTRO: 1.0}

# --- Guitar ------------------------------------------------------------------------------------------------------
# The planner's guitar textures (backing_instrumentation_plan) on the recorded Rock guitar's parts
# (backing_rock_guitar.PARTS): "arena" outside a chorus is clean picking that rings (an arpeggio).
ROCK_GUITAR_PARTS = {"clean_arpeggio": "arena", "arpeggio": "arena", "fingerpick": "arena", "chug": "chug",
                     "strum": "strum", "comp": "stabs", "rest": ""}
# A repeated section's other part (odd repeats): recognisably the same section, the hand doing something else.
_ROCK_REPEAT = {"chug": "stabs", "arena": "strum", "strum": "chug", "stabs": "chug"}


def rock_guitar_part(texture: str, role: str, repeat_index: int, *, final_chorus: bool = False) -> tuple[str, float]:
    """``(part, level)`` for the recorded Rock guitar in a section."""
    part = ROCK_GUITAR_PARTS.get(str(texture or ""), "")
    if not part:
        return "", 1.0
    if role == sa.SOLO:
        return "chug", 0.8  # palm-muted and under the soloist
    if final_chorus:
        return "chug", 1.05  # the last chorus: the big open chords
    if repeat_index % 2 == 1:
        part = _ROCK_REPEAT.get(part, part)
    level = {sa.INTRO: 0.85, sa.VERSE: 0.9, sa.BRIDGE: 0.9, sa.CHORUS: 1.0, sa.OUTRO: 0.95}.get(role, 0.95)
    return part, level


def guitar_texture_params(texture: str, instrument: str = "") -> dict[str, Any]:
    """What a guitarist plays for the planner's ``guitar_texture`` -- the contract the acoustic (steel / nylon) and
    archtop guitars use (``backing_acoustic_guitar``, which plays only once their recorded packs exist).

    Keys: ``pattern`` (strum / fingerpick / arpeggio / comp / chug / rest), ``subdivision`` (beats between strokes
    or notes), ``strings`` (how many strings a stroke sounds: 6 full, 3 the thin ones), ``accents`` (beats that lean),
    ``ring`` (notes ring into the next: True for picking), ``density`` (0-1: share of the grid that sounds). The
    electric guitar maps the same textures onto its existing parts (:data:`ROCK_GUITAR_PARTS`)."""
    t = str(texture or "")
    inst = str(instrument or "")
    jazz = inst == "archtop_guitar"
    table: dict[str, dict[str, Any]] = {
        "strum": {"pattern": "strum", "subdivision": 0.5, "strings": 6, "accents": (0.0, 2.0), "ring": False,
                  "density": 0.75},
        "fingerpick": {"pattern": "fingerpick", "subdivision": 0.5, "strings": 1, "accents": (0.0,), "ring": True,
                       "density": 0.6 if inst == "acoustic_nylon" else 0.7},
        "arpeggio": {"pattern": "arpeggio", "subdivision": 0.5, "strings": 1, "accents": (0.0, 2.0), "ring": True,
                     "density": 0.8},
        "clean_arpeggio": {"pattern": "arpeggio", "subdivision": 0.5, "strings": 1, "accents": (0.0,), "ring": True,
                           "density": 0.8},
        # Jazz comping (Freddie Green quarters on the archtop; short off-beat stabs otherwise).
        "comp": {"pattern": "comp", "subdivision": 1.0 if jazz else 1.5, "strings": 4 if jazz else 3,
                 "accents": (1.0, 3.0) if jazz else (1.5, 3.5), "ring": False, "density": 0.9 if jazz else 0.4},
        "chug": {"pattern": "chug", "subdivision": 0.5, "strings": 2, "accents": (0.0,), "ring": False,
                 "density": 1.0},
        "rest": {"pattern": "rest", "subdivision": 4.0, "strings": 0, "accents": (), "ring": False, "density": 0.0},
    }
    return dict(table.get(t, table["rest"]))


# --- Building the bars -------------------------------------------------------------------------------------------


def _fill_size(cur_role: str, cur_rep: int, nxt_role: str, nxt_rep: int, *, into_final: bool) -> str:
    """The fill that closes a section, from where the song goes next; a repeated transition changes its size."""
    if nxt_role in (sa.CHORUS, sa.REFRAIN, OUT, sa.INTERLUDE):
        return "big" if into_final or nxt_rep % 2 == 1 else "medium"
    if nxt_role in (sa.SOLO, sa.BREAKDOWN):
        return "small"  # the energy drops: a setup, not a roll
    if nxt_role == sa.BRIDGE and cur_role in (sa.CHORUS, sa.REFRAIN):
        return "small"
    return "medium" if cur_rep % 2 == 0 else "small"


def _accompaniment_role(role: str, loop: int, loops: int) -> str:
    if role != sa.NEUTRAL:
        return role
    return OUT if (loops >= 2 and loop == loops - 1) else HEAD


def build(song_plan: Any, chord_list: Sequence[dict], cycle_len: int, *, style: str, pulses_per_bar: int = 4,
          upright: bool = False) -> list[SectionBar]:
    """One :class:`SectionBar` per rendered bar (``chord_list`` = the song x its loops). Pure and deterministic.
    ``upright``: the Jazz walking bass plays (a two-feel is its sparser line)."""
    places = sa.build_plan(list(chord_list), max(1, int(cycle_len)))
    if not places or song_plan is None or not getattr(song_plan, "sections", ()):
        return []
    # (loop, block) -> the plan's section, in take order (the same blocks the Horn section's plan used).
    keys: list[tuple[int, int]] = []
    for p in places:
        k = (int(p.loop), int(p.block))
        if not keys or keys[-1] != k:
            keys.append(k)
    sections = list(song_plan.sections)
    by_key = {k: sections[min(i, len(sections) - 1)] for i, k in enumerate(keys)}
    order = {k: i for i, k in enumerate(keys)}
    acc_roles = {k: _accompaniment_role(by_key[k].role, k[0], places[0].loops) for k in keys}
    chorus_keys = [k for k in keys if acc_roles[k] == sa.CHORUS]
    final_chorus = chorus_keys[-1] if len(chorus_keys) >= 2 else None
    fam = sa.style_family(style)
    total = len(places)
    walking = bool(upright)
    # A song's form develops (a two-feel first chorus before the walk, a thinner first verse) only when the take HAS
    # a form to develop into: a practice loop of one section (a ii-V, one 12-bar chorus, looped) plays its full line
    # from the first bar (2026-12-09: a looped jazz ii-V never walked; a one-chorus blues lost beat 3 throughout).
    has_form = len(keys) >= 3
    grid_bass = style not in ("Funk groove", "Bossa nova", "Samba", "Latin jazz") and not walking
    first_tune = next((k for k in keys if acc_roles[k] not in (sa.INTRO,)), None)
    out: list[SectionBar] = []
    for idx, p in enumerate(places):
        k = (int(p.loop), int(p.block))
        sp = by_key[k]
        role = acc_roles[k]
        rep = int(sp.repeat_index)
        is_final = k == final_chorus
        last_bar = p.bar == p.bars - 1
        # Piano.
        density, full, voicing, register, vel = _PIANO.get(role, _PIANO[sa.NEUTRAL])
        if rep % 2 == 1:
            voicing = _VOICING_REPEAT.get(voicing, voicing)
            register = register + (1 if role != sa.SOLO else 0)
        if is_final:
            density, voicing, vel = max(density, 1.2), "open", vel * 1.02
        piano = PianoComp(section_key=role, variant=rep, block_bar=int(p.bar), density=density, full=full,
                          voicing=voicing, register=register, velocity=vel, keep_ceiling=role == sa.SOLO)
        # Drums: the plan's variation on the section's texture.
        hats, ghosts, open4 = "", None, None
        dv = int(sp.drum_variation)
        if role in (sa.CHORUS, sa.REFRAIN) and fam != "light" and (rep >= 1 or is_final):
            open4 = p.bar % 2 == 1  # a repeated chorus opens the hat on the "and" of 4 every other bar
        elif role == sa.VERSE and fam != "light" and rep >= 1:
            open4 = p.bar % 4 == 3  # a later verse breathes at its phrase ends
        elif role == sa.BRIDGE and fam != "light" and dv >= 1:
            hats, ghosts = "lighter", False
        elif role == sa.SOLO and fam != "light":
            ghosts = False  # the soloist gets the space the ghost notes took
        # The fill closing the section.
        fill = ""
        if last_bar:
            nxt_key = keys[order[k] + 1] if order[k] + 1 < len(keys) else None
            if nxt_key is None:
                fill = "ending"
            elif sp.fill_into_next or acc_roles[nxt_key] != role:  # (a lettered tune into its out head too)
                nsp = by_key[nxt_key]
                fill = _fill_size(role, rep, acc_roles[nxt_key], int(nsp.repeat_index), into_final=nxt_key == final_chorus)
        # Bass: develops through the song.
        bass, bass_density, push, thin = "", 1.0, False, False
        if walking:
            if has_form and k == first_tune and rep == 0 and role in (sa.VERSE, HEAD, sa.NEUTRAL):
                bass = "half"  # the tune's first section in two; the walk starts after it
            elif role == sa.INTRO:
                bass = "half"
        elif grid_bass:
            if role == sa.VERSE and rep == 0 and has_form:
                thin = True
            elif role in (sa.CHORUS, sa.REFRAIN, OUT) and (rep >= 1 or is_final) and style != "Ballad":
                push = p.bar % 2 == 1
            elif role == sa.BRIDGE and int(sp.bass_variation) == 2:
                bass = "half"
            if style == "Ballad" and role == sa.VERSE and rep == 0 and has_form:
                bass, thin = "roots", False
        else:
            bass_density = {sa.VERSE: 0.92 if rep == 0 else 1.0, sa.CHORUS: 1.08, sa.REFRAIN: 1.05, OUT: 1.06,
                            sa.BRIDGE: 0.9, sa.SOLO: 0.95, sa.INTRO: 0.9}.get(role, 1.0)
        # Guitar.
        gpart, glevel = rock_guitar_part(sp.guitar_texture, role, rep, final_chorus=is_final)
        # Dynamics: the role's place, and the song's arc over the whole take (a few percent).
        arc = 0.97 + 0.05 * (idx / max(1, total - 1))
        dyn = _ROLE_DYNAMIC.get(role, 1.0) * arc * (1.02 if is_final else 1.0)
        out.append(SectionBar(role=role, repeat_index=rep, block_bar=int(p.bar), block_bars=int(p.bars), piano=piano,
                              hats=hats, ghosts=ghosts, open_hat_and4=open4, fill=fill, bass=bass,
                              bass_density=bass_density, bass_push=push, bass_thin=thin, guitar_part=gpart,
                              guitar_level=glevel, dynamic=float(dyn), guitar=str(sp.guitar or ""),
                              guitar_texture=str(sp.guitar_texture or "")))
    return out


def adjust_texture(texture: "sa.SectionTexture | None", bar: SectionBar | None) -> "sa.SectionTexture | None":
    """The bar's texture with the section's drum and bass instructions. Never changes ``intensity`` (the renderer
    shapes the loudness from the texture it had before; :attr:`SectionBar.dynamic` is applied separately). A bar
    without a texture gets one only when an instruction needs it (a default ``SectionTexture`` plays the groove as
    written)."""
    if bar is None:
        return texture
    changes: dict[str, Any] = {}
    if bar.hats:
        changes["hats"] = bar.hats
    if bar.ghosts is not None:
        changes["ghosts"] = bar.ghosts
    if bar.open_hat_and4 is not None:
        changes["open_hat_and4"] = bool(bar.open_hat_and4) or bool(texture is not None and texture.open_hat_and4)
    if bar.bass and (texture is None or texture.bass == "groove"):
        changes["bass"] = bar.bass
    if bar.bass_density != 1.0:
        changes["bass_density"] = (texture.bass_density if texture is not None else 1.0) * float(bar.bass_density)
    if bar.role == sa.SOLO and (texture is None or texture.comp in ("groove", "full")):
        changes["comp"] = "sparse"
    if not changes:
        return texture
    if texture is None:
        if not (set(changes) - {"ghosts", "open_hat_and4", "hats"}) and bar.role in (HEAD, OUT, sa.NEUTRAL):
            return None  # drum colour alone never turns a lettered section's groove into a texture
        texture = sa.SectionTexture(sa.NEUTRAL if bar.role in (HEAD, OUT) else bar.role)
    return replace(texture, **changes)


def adjust_grid(grid: dict, bar: SectionBar | None, pulses_per_bar: int) -> dict:
    """The bar's rhythm grid with the section's bass rhythm (a thinner first verse, a pushed note in a repeated
    chorus); the grid itself when nothing changes."""
    if bar is None or pulses_per_bar != 4 or not (bar.bass_push or bar.bass_thin):
        return grid
    beats = list(grid.get("bass_beats", []))
    if bar.bass_thin and len(beats) >= 3:
        beats = beats[:-1]
    if bar.bass_push and len(beats) >= 1 and not any(abs(b - 1.5) < 0.3 for b in beats):
        beats = sorted(beats + [1.5])
    if beats == list(grid.get("bass_beats", [])):
        return grid
    out = dict(grid)
    out["bass_beats"] = beats
    return out


__all__ = (
    "HEAD", "OUT", "PianoComp", "ROCK_GUITAR_PARTS", "SWITCH", "SectionBar", "VERSION", "adjust_grid",
    "adjust_texture", "build", "enabled", "guitar_texture_params", "renderer_tag", "rock_guitar_part",
    "take_plan_tag",
)
