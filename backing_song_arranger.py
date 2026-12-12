"""A song's wind arrangement, written like an arranger would write it (owner, 2026-12-12).

"Imagine hiring a real tenor saxophonist ... You would not hire that musician to play three notes, disappear for an
extended period, play another three notes and then disappear again." / "Do not have every available instrument
participate in every song. Choose the instrumentation intelligently for each individual song." / "I would rather hear
one flutist playing a beautiful, developed accompaniment throughout Wave than hear six different wind instruments
playing three notes each."

Two decisions, then the notes:

1. **The song's band** (:func:`lineup`): one wind, a complementary pair or a section -- chosen for the song (a few
   curated songs by title, otherwise by groove family, varied by the song's identity so two bossas need not share an
   instrument), from the winds the server can play (``available``: the future On/Off controls narrow this list; they
   never force an instrument into a song that has no part for it).
2. **Each section arranged as a whole** (:func:`section_parts`): every four-bar phrase of a section gets a part, chosen
   as a sequence for the section (countermelody -> answer -> harmonised line -> moving harmony ...), with motifs that
   recur across the song's sections of the same name and are developed on their last statement. Rests are placed on
   purpose (room under a first solo chorus, a breath in a long verse), not left as the default.

The notes are written by :mod:`backing_catalog_horn_lines` (its figures: countermelodies, lines, harmonised lines,
moving pads, riffs, stabs, call and response, trades, fills, pickups, endings), levelled by
``backing_audio._horn_presence_envelope`` with the song table. Room for a wind player comes from contrasting parts over
the tune (countermelodies in long notes and moving harmonies instead of busy lines), a little level, and the solo's
backgrounds -- not from removing the band.
"""
from __future__ import annotations

import functools
import random
import zlib
from typing import Any, Sequence

ARRANGER_VERSION = 3  # 2: breathing, per-song Jewish bands, instrument character; 3: a fourth part (owner 2026-12-12)

# Curated songs (title, lower case) -> their band, top part first. Owner examples 2026-12-12.
SONG_LINEUPS: dict[str, tuple[str, ...]] = {
    "wave": ("flute",),
    "tenor madness": ("tenor",),
    "blue monk": ("trumpet", "trombone"),
    "superstition": ("trumpet", "tenor", "trombone", "baritone"),
    "donna lee": ("alto", "trumpet"),
    # Jewish songs, each by its character (owner 2026-12-12: "Do not automatically assign clarinet to every Jewish
    # song"): an expressive traditional song -> clarinet; a modern ballad -> tenor or flute; an energetic wedding song
    # -> saxophone and brass.
    "shalom aleichem": ("clarinet",),
    "adon olam": ("clarinet", "flute"),
    "oseh shalom": ("flute",),
    "yerushalayim shel zahav": ("tenor",),
    "hinei ma tov": ("clarinet", "trumpet"),
    "hevenu shalom aleichem": ("trumpet", "tenor"),
    "am yisrael chai": ("trumpet", "tenor", "trombone"),
    "siman tov u'mazal tov": ("trumpet", "alto", "trombone"),
    "hava nagila": ("clarinet", "trumpet", "trombone"),
    # Rock: winds only where the song has a place for them (catalog review 2026-12-12).
    "rockin' around the christmas tree": ("tenor",),
    "scenes from an italian restaurant": ("clarinet", "tenor"),
    "twist and shout": ("trumpet", "tenor", "trombone"),
}

# The groove family each curated band was chosen for (a song moved to another groove gets that groove's band).
SONG_LINEUP_FAMILY: dict[str, str] = {
    "wave": "bossa", "tenor madness": "jazz", "blue monk": "blues", "superstition": "funk", "donna lee": "jazz",
    "shalom aleichem": "jewish", "adon olam": "jewish", "oseh shalom": "jewish", "yerushalayim shel zahav": "jewish",
    "hinei ma tov": "klezmer", "hevenu shalom aleichem": "jewish", "am yisrael chai": "klezmer",
    "siman tov u'mazal tov": "klezmer", "hava nagila": "klezmer", "rockin' around the christmas tree": "rock",
    "scenes from an italian restaurant": "rock", "twist and shout": "rock",
}

# Catalog review (2026-12-12): genres whose songs get no winds unless curated above (a country song, a classical theme,
# a folk song or a rock song -- its ballads included: Yesterday, Imagine, Eleanor Rigby -- is not a horn song), and
# genres with an idiomatic band of their own. In the app the genre comes from the built-in catalog (catalog_genre) and
# counts only while the song plays in its own groove family: a musician who takes a country song to Jazz swing gets
# the jazz band. A soul song keeps its groove family's band (Sir Duke's section, Smooth Operator's tenor).
NO_WIND_GENRES = frozenset({"country", "classical", "folk", "rock"})
GENRE_LINEUPS: dict[str, tuple[str, ...]] = {
    "reggae": ("trumpet", "tenor", "trombone"),  # the Wailers-style horn section
}

# Groove family -> weighted band choices (a song's identity picks one; every choice is a plausible arranger's choice).
FAMILY_LINEUPS: dict[str, tuple[tuple[tuple[str, ...], float], ...]] = {
    "bossa": ((("flute",), 3.0), (("alto",), 1.5), (("tenor",), 1.0), (("flute", "tenor"), 1.0)),
    "ballad": ((("alto",), 1.5), (("tenor",), 1.5), (("flute",), 1.0), (("clarinet",), 1.0), (("soprano",), 0.7)),
    "jazz": ((("tenor",), 2.5), (("alto",), 2.0), (("trumpet", "tenor"), 2.0), (("alto", "trumpet"), 1.0),
             (("trumpet", "tenor", "trombone"), 0.7)),
    "blues": ((("trumpet", "trombone"), 2.0), (("trumpet", "tenor"), 2.0), (("tenor",), 1.0),
              (("trumpet", "tenor", "trombone"), 1.0)),
    "funk": ((("trumpet", "tenor", "trombone", "baritone"), 2.0), (("trumpet", "alto", "tenor"), 1.5),
             (("trumpet", "tenor"), 1.0)),
    "latin": ((("trumpet", "trombone"), 2.0), (("flute", "tenor"), 1.5), (("trumpet", "tenor", "trombone"), 1.0)),
    # Pop: one colour instrument most of the time, a pair or a section now and then (catalog review 2026-12-12).
    "pop": ((("tenor",), 2.0), (("alto",), 2.0), (("flute",), 1.0), (("alto", "trumpet"), 1.0),
            (("trumpet", "tenor", "trombone"), 0.5)),
    # Rock: no winds unless the song is curated (SONG_LINEUPS) -- a horn section is foreign to most rock songs.
    "rock": ((), ),
    "jewish": ((("clarinet",), 2.0), (("flute",), 1.5), (("tenor",), 1.5), (("clarinet", "flute"), 1.0),
               (("flute", "tenor"), 0.8)),
    "klezmer": ((("clarinet", "trumpet"), 2.0), (("clarinet",), 1.5), (("trumpet", "tenor", "trombone"), 1.2),
                (("trumpet", "alto", "trombone"), 1.0)),
}

# Each instrument's nearest stand-ins when its pack is missing (or the musician switched it off).
_SUBSTITUTES = {"flute": ("clarinet", "soprano", "alto"), "clarinet": ("flute", "soprano", "alto"),
                "tenor": ("alto", "baritone"), "alto": ("tenor", "soprano"), "soprano": ("alto", "clarinet"),
                "baritone": ("trombone", "tenor"), "trombone": ("baritone", "tenor"), "trumpet": ("alto", "soprano")}


def family(style: Any, genre: Any = "") -> str:
    s = str(style or "").lower()
    if "klezmer" in s or "hora" in s:
        return "klezmer"
    if "jewish" in s:
        return "jewish"
    import backing_instrumentation_plan as ip

    return ip.groove_family(style, genre)


def lineup(style: Any, *, title: Any = "", genre: Any = "", seed: int = 0, available: Sequence[str] = (),
           catalog_genre: Any = "", required: Sequence[str] = ()) -> tuple[str, ...]:
    """The song's band, top part first: a curated song's own, else a weighted choice for its groove family; each
    instrument the server cannot play is replaced by its nearest stand-in (or dropped). ``catalog_genre`` counts for
    the genre rules only (NO_WIND_GENRES, GENRE_LINEUPS), never for the groove family: a pop ballad keeps the
    ballad palette. ``required``: winds the musician asked for (Backing instruments "Always"): seated whatever the
    song's band would be, up to four winds (backing_instruments)."""
    band = _lineup(style, title=title, genre=genre, seed=seed, available=available, catalog_genre=catalog_genre)
    req = [w for w in (required or ()) if w in set(available or ())]
    if not req:
        return band
    out = list(band)
    for w in req:
        if w not in out:
            out.append(w)
    while len(out) > 4:  # the writer seats four parts: the chosen band gives way to the requested winds
        drop = next((w for w in reversed(out) if w not in req), None)
        if drop is None:
            break
        out.remove(drop)
    return tuple(out)


def _lineup(style: Any, *, title: Any = "", genre: Any = "", seed: int = 0, available: Sequence[str] = (),
            catalog_genre: Any = "") -> tuple[str, ...]:
    avail = set(available or ())
    want = SONG_LINEUPS.get(str(title or "").strip().lower())
    fam_now = family(style, genre)
    if want is not None and SONG_LINEUP_FAMILY.get(str(title or "").strip().lower(), fam_now) != fam_now:
        want = None  # the musician moved the song to another groove: that groove's band, not the curated one
    g = str(genre or catalog_genre or "").strip().lower()
    if want is None and g in NO_WIND_GENRES:
        return ()
    if want is None and g in GENRE_LINEUPS:
        want = GENRE_LINEUPS[g]
    if want is None:
        choices = FAMILY_LINEUPS.get(family(style, genre)) or FAMILY_LINEUPS["jazz"]
        if choices == ((),):
            return ()
        rng = random.Random(zlib.crc32(f"lineup:{ARRANGER_VERSION}:{str(title or '').lower()}:{style}:{seed}".encode()))
        total = sum(w for _c, w in choices)
        r, acc = rng.random() * total, 0.0
        want = choices[-1][0]
        for c, w in choices:
            acc += w
            if r <= acc:
                want = c
                break
    out: list[str] = []
    for w in want:
        pick = w if w in avail else next((s for s in _SUBSTITUTES.get(w, ()) if s in avail and s not in out), "")
        if pick and pick not in out:
            out.append(pick)
    return tuple(out)


@functools.lru_cache(maxsize=1)
def _catalog_index() -> dict[Any, tuple[str, str]]:
    """Built-in catalog songs -> (genre, home groove): keyed by (title, artist) and by title when the title is unique.
    The built-in records only (no user data); curated rows win over bulk ones, as in the catalog."""
    try:
        from backing_audio import infer_groove_style
        from song_catalog.bulk_songs import bulk_song_records
        from song_catalog.catalog import _normalize_genre_name
        from song_catalog.curated_songs import curated_song_records
    except Exception:
        return {}
    by_pair: dict[Any, tuple[str, str]] = {}
    for rows in (bulk_song_records(), curated_song_records()):
        for r in rows:
            t, a = str(r.get("title") or "").strip().lower(), str(r.get("artist") or "").strip().lower()
            if t:
                by_pair[(t, a)] = (_normalize_genre_name(str(r.get("genre") or "")), str(infer_groove_style(r) or ""))
    titles: dict[str, set] = {}
    for (t, _a), v in by_pair.items():
        titles.setdefault(t, set()).add(v)
    out: dict[Any, tuple[str, str]] = dict(by_pair)
    out.update({t: next(iter(vs)) for t, vs in titles.items() if len(vs) == 1})
    return out


def catalog_genre(style: Any, title: Any, artist: Any = "") -> str:
    """A built-in catalog song's genre, while it plays in its own groove family (else "")."""
    t, a = str(title or "").strip().lower(), str(artist or "").strip().lower()
    if not t:
        return ""
    try:
        idx = _catalog_index()
    except Exception:
        return ""
    hit = idx.get((t, a)) or idx.get(t)
    if not hit or family(style) != family(hit[1]):
        return ""
    return hit[0]


# --- Section parts ---------------------------------------------------------------------------------------------------
# Figure names are backing_catalog_horn_lines' (_write_phrase): one wind ("counter", "solo_line", "wind_fill",
# "wind_response") or the band ("moving_pad", "line", "line_answer", "riff", "stabs", "call_response", "trade",
# "ensemble", "ending"). The patterns run through a section's phrases in order (and round again in a long section).

_ONE = {"counter", "solo_line", "wind_fill", "wind_response"}
_MOTIF_FIGURES = {"riff", "stabs", "solo_line", "line", "call_response", "ensemble", "line_answer"}


def _patterns(fam: str, group: str, occ: int, nw: int) -> list[str]:
    """The parts a section's phrases play, in order (round again in a long section). Rests are part of the
    arrangement (owner 2026-12-12: "developed musical parts with natural rests, breathing, dynamics and interaction"):
    a melody section breathes at least once in four phrases, a solo leaves phrases to the soloist."""
    import backing_catalog_horns as ch

    pair = nw >= 2
    if group == ch.INTRO:
        return ["solo_line", "moving_pad"] if fam not in ("funk", "rock", "pop") else ["stabs", "riff"]
    if group == ch.OUTRO:
        return ["riff" if fam in ("funk", "blues", "latin", "pop", "rock") else "moving_pad", "ending"]
    if fam in ("bossa", "ballad", "jewish"):
        # Lyrical accompaniment around the tune, never a second soloist: countermelodies in long notes, moving
        # harmony, an answering fill at a phrase end, and breaths.
        if group == ch.SOLO:
            return ["moving_pad", "rest", "counter", "rest"]
        if group == ch.BRIDGE:
            return ["counter", "wind_fill"] if not pair else ["line", "moving_pad"]
        if group in (ch.CHORUS, ch.INTERLUDE):
            return ["counter", "moving_pad", "wind_fill"] if not pair else ["line", "moving_pad", "line_answer"]
        return (["counter", "rest", "moving_pad", "wind_fill"] if not pair
                else ["moving_pad", "counter", "rest", "line_answer"])
    if fam == "klezmer":
        if group == ch.SOLO:
            return ["moving_pad", "wind_response", "rest"]
        return (["counter", "wind_fill", "solo_line", "rest"] if not pair
                else ["call_response", "line", "rest", "line_answer"])
    if fam == "funk":
        if group == ch.SOLO:
            return ["stabs", "rest", "stabs", "riff"]
        if group == ch.BRIDGE:
            return ["moving_pad", "stabs"]
        if group in (ch.CHORUS, ch.INTERLUDE, ch.PRE):
            return ["riff", "riff", "stabs", "riff"]
        return ["stabs", "rest", "riff", "stabs"]
    if fam in ("pop", "rock"):
        if group == ch.SOLO:
            return ["moving_pad", "rest"]
        if group in (ch.CHORUS, ch.INTERLUDE):
            return ["riff", "line", "riff", "stabs"]
        if group == ch.PRE:
            return ["line"]
        if group == ch.BRIDGE:
            return ["moving_pad", "counter"]
        return ["moving_pad", "rest"] if fam == "pop" else ["rest", "stabs"]
    if fam == "latin":
        if group == ch.SOLO:
            return ["riff", "rest", "riff", "moving_pad"]
        if group in (ch.CHORUS, ch.INTERLUDE):
            return ["riff", "stabs", "line", "riff"]
        return ["riff", "moving_pad", "rest", "line"]
    if fam == "blues":
        if group == ch.SOLO:
            return (["moving_pad", "rest", "riff"] if occ == 0 else ["riff", "riff", "stabs"]) if pair else \
                ["moving_pad", "rest", "wind_response"]
        if group in (ch.CHORUS, ch.INTERLUDE):
            return ["riff", "call_response", "stabs"] if pair else ["solo_line", "rest", "wind_fill"]
        return ["call_response", "riff", "stabs"] if pair else ["counter", "wind_fill", "rest"]
    # jazz swing
    if group == ch.SOLO:
        if not pair:
            return ["moving_pad", "rest", "wind_response", "moving_pad"]
        return (["moving_pad", "rest", "call_response", "moving_pad"] if occ == 0
                else ["riff", "moving_pad", "rest", "trade"])
    if group == ch.BRIDGE:
        return ["solo_line", "moving_pad"] if not pair else ["line", "moving_pad"]
    if group in (ch.CHORUS, ch.INTERLUDE):
        return ["solo_line", "counter"] if not pair else ["line", "riff", "ensemble", "call_response"]
    if not pair:
        return (["counter", "wind_fill", "moving_pad", "rest"] if occ == 0
                else ["solo_line", "counter", "rest", "moving_pad"])
    return (["moving_pad", "line_answer", "rest", "line"] if occ == 0
            else ["line", "moving_pad", "line_answer", "rest", "ensemble", "moving_pad"])


# Over the tune a wind player gets contrasting parts (long-note countermelodies, moving harmony), not busy lines.
_ROOM_OVER_TUNE = {"solo_line": "counter", "line": "moving_pad", "line_answer": "counter", "ensemble": "moving_pad",
                   "call_response": "moving_pad", "trade": "moving_pad"}


def _texture(fig: str, group: str) -> str:
    """The phrase's level class (backing_audio.horn_phrase_target_lu): lead / answer / bed."""
    import backing_catalog_horns as ch

    if fig == "rest":
        return "rest"
    if fig in ("moving_pad", "ending"):
        return "pad"
    if fig == "riff":
        return "riff"
    if fig == "stabs":
        return "hits"
    if fig in ("call_response", "trade"):
        return "call"
    if fig in ("line", "ensemble", "line_answer", "solo_line") and group in (ch.CHORUS, ch.INTERLUDE, ch.OUTRO):
        return "call"  # a featured passage where the song opens up
    return "response"  # countermelodies, lines under the tune, fills: clearly heard, under the melody


_GROUP_DYN = {"intro": -0.04, "melody": -0.02, "pre": 0.0, "chorus": 0.03, "bridge": -0.01, "solo": -0.08,
              "interlude": 0.02, "outro": 0.03}


def build(chord_list: Sequence[dict], cycle_len: int, *, style: str, seed: int = 0, title: Any = "", genre: Any = "",
          space: str = "", player: str = "", available: Sequence[str] = (), artist: Any = "",
          required: Sequence[str] = ()):
    """The song's arrangement (a ``backing_catalog_horns.CatalogHornArrangement``), or None (no band to play)."""
    import backing_catalog_horns as ch
    from backing_catalog_horn_lines import Figure, PhraseSpec

    band = lineup(style, title=title, genre=genre, seed=seed, available=available,
                  catalog_genre="" if genre else catalog_genre(style, title, artist), required=required)
    if not band or not chord_list:
        return None
    fam = family(style, genre)
    phrases = ch.phrases_for(chord_list, cycle_len)
    wind_player = space == ch.SPACE_HORN
    nw = len(band)
    # Blocks: a section's phrases (per pass); how many times its name has come before (to develop the motif) and
    # whether this is its name's last statement (the development).
    blocks: list[list[int]] = []
    for k, ph in enumerate(phrases):
        if k == 0 or (ph.loop, ph.block) != (phrases[k - 1].loop, phrases[k - 1].block):
            blocks.append([])
        blocks[-1].append(k)

    def label(k: int) -> str:
        e = chord_list[phrases[k].first_bar] if phrases[k].first_bar < len(chord_list) else {}
        return "".join(c for c in str(e.get("section") or phrases[k].group).lower() if not c.isdigit()).strip()

    names = [label(b[0]) for b in blocks]
    seen: dict[str, int] = {}
    group_seen: dict[str, int] = {}
    group_pos: dict[str, int] = {}  # the pattern runs on across short sections of the same kind (A1 A2 B A3 ...)
    figs: list[str] = ["rest"] * len(phrases)
    motif_of: list[int] = [-1] * len(phrases)
    variant_of: list[int] = [0] * len(phrases)
    for bi, idxs in enumerate(blocks):
        group = phrases[idxs[0]].group
        occ = group_seen.get(group, 0)
        group_seen[group] = occ + 1
        nm = names[bi]
        seen[nm] = seen.get(nm, 0) + 1
        last_statement = nm not in names[bi + 1:] and seen[nm] > 1
        pat = _patterns(fam, group, occ, nw)
        start = group_pos.get(group, 0) if len(idxs) < len(pat) else 0
        group_pos[group] = start + len(idxs)
        for j, k in enumerate(idxs):
            f = pat[(start + j) % len(pat)]
            if wind_player and group == ch.MELODY:
                f = _ROOM_OVER_TUNE.get(f, f)
            if nw == 1 and f in ("line_answer", "call_response", "trade"):
                f = "solo_line"
            figs[k] = f
            if f in _MOTIF_FIGURES:
                motif_of[k] = zlib.crc32(f"{nm}:{f}".encode()) % 997
                variant_of[k] = 1 if (last_statement and j == len(idxs) - 1) else 0
    # The take's very last phrase ends the arrangement. (The section patterns carry their own breaths: no blanket
    # rest on the first phrase, which took a quarter of a short head away.)
    if phrases:
        figs[-1] = "ending" if phrases[-1].group in (ch.OUTRO, ch.MELODY, ch.CHORUS, ch.INTERLUDE) and len(phrases[-1].bars) >= 2 else figs[-1]
    try:
        from backing_arrangement_plan import SOLO_PASS
    except ImportError:
        SOLO_PASS = "solo_pass"
    specs, bars, out_phrases, figures, winds_out = [], [], [], [], []
    solo_turn = 0
    for k, (ph, f) in enumerate(zip(phrases, figs)):
        tex = _texture(f, ph.group)
        if f == "rest":
            fig, winds = Figure("rest"), ()
        elif f in _ONE:
            # One wind at a time: in a pair or section the players take turns (they answer each other).
            who = band[solo_turn % nw]
            solo_turn += 1
            fig, winds = Figure(f, lead="trumpet", parts=1, pickup=f == "solo_line" and k > 0 and figs[k - 1] == "rest"), (who,)
        else:
            parts = min(3, nw)
            fig = Figure(f, lead="trumpet", parts=max(1, parts), pickup=f in ("line", "ensemble") and k > 0 and figs[k - 1] == "rest",
                         fill=f == "line" and nw >= 2)
            # The whole band plays a section figure: three written parts, a fourth wind doubling the bottom an octave
            # down (backing_catalog_horn_lines._fourth_part).
            winds = tuple(band)
        dyn = _GROUP_DYN.get(ph.group, 0.0) + min(0.04, 0.02 * (variant_of[k]))
        specs.append(PhraseSpec(first=ph.first_bar, n_bars=len(ph.bars), texture=tex, figure=fig, dynamic=dyn,
                                winds=winds, motif=motif_of[k], variant=variant_of[k]))
        role = SOLO_PASS if ph.group == ch.SOLO else ph.group
        for i in ph.bars:
            bars.append(ch.HornBar(index=i, role=role, horn_weights={tex: 1.0}, horn_dynamic=dyn))
        out_phrases.append((ph.first_bar, tex))
        figures.append((ph.first_bar, fig))
        winds_out.append((ph.first_bar, winds))
    return ch.CatalogHornArrangement(
        style=str(style), bars=tuple(bars), phrases=tuple(out_phrases), setups=False,
        extra_lu=-0.5 if wind_player else 0.0, figures=tuple(figures), specs=tuple(specs),
        trombone="trombone" in band, instrumentation=None, winds=tuple(winds_out),
    )


FIGURE_ROLES = {
    "counter": "lyrical countermelody in long notes on the chord tones",
    "solo_line": "a developed melodic phrase",
    "moving_pad": "sustained background harmony that moves with the chords",
    "wind_fill": "a fill answering the melody at the end of the phrase",
    "wind_response": "a short answer behind the soloist",
    "line": "a harmonised melodic passage",
    "line_answer": "a melodic line answered by the second instrument",
    "riff": "the section's recurring riff (its motif; developed on the last statement)",
    "stabs": "rhythmic ensemble hits",
    "call_response": "call and response between the instruments",
    "trade": "trading short phrases",
    "ensemble": "a harmonised ensemble passage",
    "ending": "the arranged ending",
    "rest": "rest (room for the melody or the soloist)",
}


def section_notes(arrangement, chord_list: Sequence[dict], bar_sec: float = 0.0) -> list[str]:
    """Human-readable section notes: each section's bars and each phrase's part and players."""
    out: list[str] = []
    label = None
    for (b, fig), (_b, w) in zip(arrangement.figures, arrangement.winds):
        e = chord_list[b] if b < len(chord_list) else {}
        sec = str(e.get("section") or "")
        if sec != label:
            out.append(f"{sec}:")
            label = sec
        name = getattr(fig, "name", str(fig))
        when = f" ({b * bar_sec:.0f}s)" if bar_sec else ""
        who = " + ".join(w) if w else "-"
        out.append(f"  bars {b + 1}-{b + 4}{when}: {who}: {FIGURE_ROLES.get(name, name)}")
    return out


def describe(arrangement) -> list[str]:
    """One line per phrase: bar, part, players (for the listening notes)."""
    out = []
    for (b, fig), (_b, w) in zip(arrangement.figures, arrangement.winds):
        out.append(f"bar {b + 1}: {getattr(fig, 'name', fig)} [{'+'.join(w)}]" if w else f"bar {b + 1}: rest")
    return out


__all__ = ("ARRANGER_VERSION", "FAMILY_LINEUPS", "SONG_LINEUPS", "build", "describe", "family", "lineup")
