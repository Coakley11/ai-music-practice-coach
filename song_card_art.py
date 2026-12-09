"""Artistic Songs and Backing cards: the approved genre artwork, frames and icons.

Presentation only. Every icon comes from the app's own definitions. Widgets such as the Practice Key
selector stay real Streamlit widgets and sit between the fragments this module returns.

On by default. ``MUSIC_SONG_ART_CARDS=0`` (or off / false / no) brings back today's cards, for rollback.
"""

from __future__ import annotations

import html
import os
import pathlib
import re
from dataclasses import dataclass
from functools import lru_cache
from typing import Any, Iterable

from music_feature_icons import FEATURE_ICONS, SEMANTIC_FIELD_ICONS, SONG_SOURCE_ICONS, instrument_icon
from practice_studio import genre_visual_style
from practice_ui_labels import FOCUS_ICONS, LEVEL_ICONS, icon_for_focus

HERE = pathlib.Path(__file__).resolve().parent
ART_DIR = HERE / "static" / "song_art"
ART_URL = "app/static/song_art"
CHALLENGE_ICON = "\U0001F525"  # the session plan's challenge icon
CATALOG, CUSTOM, COMPOSITION = "catalog", "custom", "composition"
GENRES = ("pop", "rock", "jazz", "blues", "country", "soul", "funk", "jewish", "classical", "holiday",
          "latin", "reggae")
# Holiday, Latin and Reggae are catalog repertoire genres. Custom progressions and Compositions have no world
# of their own for them (there is no custom_holiday.svg, custom_latin.svg or custom_reggae.svg), so the source
# worlds keep the original nine and a Custom/Composition card with one of those styles wears its own source
# artwork. Adding latin/reggae to GENRES *without* this exclusion would make those cards request files that do
# not exist. Authoring the six missing source variations is an optional follow-up, not a defect.
_SOURCE_STYLE_GENRES = tuple(g for g in GENRES if g not in ("holiday", "latin", "reggae"))
# An artwork world that is not a genre of its own borrows another world's colours:
# a Christmas song wears christmas.svg inside the Holiday colour family.
_ART_FAMILY = {"christmas": "holiday"}
_SOURCE_NAME = {CATALOG: "Catalog", CUSTOM: "Custom", COMPOSITION: "Composition"}
# Every catalog genre has a style variation inside the Custom (green notebook) and Composition (navy and gold
# manuscript) worlds: the genre's instruments on the source's own artwork, never the Catalog album art.
_STYLE_ART = {CUSTOM: _SOURCE_STYLE_GENRES, COMPOSITION: _SOURCE_STYLE_GENRES}
# Styles the source pages offer that have no artwork world of their own: the nearest world, real name kept.
_WORLD_FOR_STYLE = {"bossa": "jazz", "bossa nova": "jazz", "folk": "country", "hip-hop": "funk", "hip hop": "funk",
                    "electronic": "pop", "soul/r&b": "soul", "r&b": "soul"}
# The generic note the app falls back to for a style with no logo; it is the Catalog source logo, so never a style's.
_GENERIC_STYLE_LOGO = "🎵"

# The part of each artwork a narrow card shows, so the instrument stays in view.
_PHONE_VIEW = {
    "jewish": "800,10,800,900", "rock": "820,0,620,640", "soul": "800,0,720,640", "classical": "900,20,640,620",
    "jazz": "900,0,620,640", "pop": "900,0,620,640", "custom_blues": "800,120,720,520", "custom_pop": "880,40,620,600",
    "composition_blues": "740,60,690,580", "composition_classical": "740,40,700,600", "funk": "820,0,720,640",
    "blues": "800,60,720,580", "country": "900,80,700,786",
    # Christmas keeps the saxophone and the wordmark in view, as the other genres keep their instrument.
    "christmas": "0,0,820,680",
    # Generic Holiday artwork is a centred logo, so a narrow card frames the logo itself.
    "holiday": "520,0,560,640",
    # Custom Soul on a phone: the chord chart stays the subject; the small record and microphone at its right edge.
    "custom_soul": "800,40,700,740",
}
# The source style variations keep their genre's instruments in view on a narrow card.
for _src in ("custom", "composition"):
    for _g, _view in (("rock", "820,0,700,640"), ("jazz", "860,0,700,640"), ("country", "880,0,700,640"), ("soul", "840,0,720,640"),
                      ("funk", "800,0,760,640"), ("jewish", "760,0,800,640"), ("classical", "860,0,700,640"), ("pop", "860,0,700,640")):
        # Custom on a phone: a card-shaped window over the handwritten chord chart, the instruments at its right
        # edge, so the narrow card still reads as a practice progression, not Catalog album art.
        _PHONE_VIEW.setdefault(f"{_src}_{_g}", "690,50,660,600" if _src == "custom" else _view)
# A second line above the title, for songs that have one.
_FLOURISH = {"Shalom Aleichem": ("שלום עליכם", "he"), "Ode to Joy": ("from Symphony No. 9", "en")}

# Instruments reviewed against each song's best-known recordings. A song only says "Great on" once it is here.
REVIEWED_INSTRUMENTS: dict[str, tuple[str, ...]] = {
    "Blue Bossa": ("Sax", "Trumpet", "Piano", "Bass"),
    "I'm Yours": ("Guitar", "Voice", "Piano"),
    "Shalom Aleichem": ("Voice", "Clarinet", "Piano", "Guitar"),
    "Let It Be": ("Piano", "Voice", "Guitar", "Bass"),
    "Ode to Joy": ("Violin", "Flute", "Piano", "Voice"),
    "12-Bar Blues in F": ("Guitar", "Piano", "Sax", "Trumpet"),
    "Take Me Home, Country Roads": ("Guitar", "Voice", "Piano"),
    "Just the Two of Us": ("Sax", "Voice", "Keys", "Bass"),
    "Superstition": ("Keys", "Drums", "Trumpet", "Sax"),
}
# General lists that need correcting from the genre default. Voice is per song in Classical, not general.
_STYLE_INSTRUMENTS = {"Classical": ("Piano", "Violin", "Flute")}


def song_art_cards_enabled() -> bool:
    """On unless switched off: the rollback for the artistic cards."""
    return str(os.environ.get("MUSIC_SONG_ART_CARDS") or "").strip().lower() not in {"0", "false", "no", "off"}


@dataclass(frozen=True)
class CardIdentity:
    source: str  # catalog / custom / composition
    family: str  # the visual world: a genre, or custom / composition
    style_id: str  # the song's genre as an id, "" when unknown
    style_name: str
    style_logo: str
    art: str  # artwork file name

    @property
    def source_name(self) -> str:
        return _SOURCE_NAME[self.source]

    @property
    def source_logo(self) -> str:
        """The app's song-source logo (music_feature_icons.SONG_SOURCE_ICONS), never a genre's or a page's."""
        return SONG_SOURCE_ICONS[self.source]

    @property
    def crest(self) -> str:
        return self.style_logo if self.source == CATALOG else self.source_logo

    @property
    def crest_name(self) -> str:
        return self.style_name if self.source == CATALOG else self.source_name

    @property
    def classes(self) -> str:
        return f"g-{self.family} st-{self.style_id}"


def _source_id(source: str) -> str:
    s = str(source or "").lower()
    if "compos" in s:
        return COMPOSITION
    if "custom" in s or "progression" in s:
        return CUSTOM
    return CATALOG


def style_world(style: str) -> tuple[str, str, str]:
    """(world, name, logo) for a song's saved style: the genre artwork world it wears, its own name and logo."""
    raw = str(style or "").strip()
    if not raw:
        return "", "", ""
    visual = genre_visual_style(raw)
    name = str(visual.get("label") or raw)
    logo = str(visual.get("emoji") or "")
    if logo == _GENERIC_STYLE_LOGO:
        logo = ""
    low = name.lower()
    world = low if low in GENRES else _WORLD_FOR_STYLE.get(raw.lower()) or _WORLD_FOR_STYLE.get(low, "")
    return world, name, logo


def card_identity(source: str, style: str, *, artwork: str = "") -> CardIdentity:
    """The artistic identity: three visually distinct families.

    Catalog songs wear their genre's full world. Custom progressions keep the green notebook world and
    Compositions the navy-and-gold manuscript world; their saved style picks the style variation inside that
    world (its own artwork where one exists, the source's artwork otherwise) and the style badge."""
    src = _source_id(source)
    if src != CATALOG and not str(style or "").strip():
        # A Custom progression or Composition with no style to show: the source's own world, no style badge.
        return CardIdentity(src, src, "", "", "", src)
    world, name, logo = style_world(str(style or "Pop"))
    if src == CATALOG:
        family = art = world or "pop"
        # `artwork` is the song's OWN artwork world, a third property beside its
        # genre and its groove (song_artwork.artwork_world_for_song). A Christmas
        # song keeps its Jazz or Rock genre badge and wears the Holiday artwork.
        if artwork:
            art = artwork
            family = _ART_FAMILY.get(artwork, artwork)
    else:
        family = src
        art = f"{src}_{world}" if world in _STYLE_ART[src] else src
    return CardIdentity(src, family, world, name, logo, art)


def _instrument_glyph(name: str) -> str:
    low = str(name).strip().lower()
    if low in {"keys", "keyboard", "keyboards"}:
        return instrument_icon("Piano")
    if low in {"drums", "drum kit", "percussion"}:
        return SEMANTIC_FIELD_ICONS["meter"]
    if low == "violin":
        return genre_visual_style("Classical")["emoji"]
    return instrument_icon(name)


def song_instruments(title: str, source: str, style: str, general: str = "") -> tuple[str, tuple[str, ...]]:
    """(heading, instruments). Only a reviewed Catalog song says "Great on"; the rest say "Common in <style>"."""
    if _source_id(source) == CATALOG and title in REVIEWED_INSTRUMENTS:
        return "Great on", REVIEWED_INSTRUMENTS[title]
    identity = card_identity(source, style)
    names = _STYLE_INSTRUMENTS.get(identity.style_name) or tuple(p.strip() for p in str(general or "").split(",") if p.strip())
    return (f"Common in {identity.style_name}" if identity.style_name else "Common instruments"), names


_E = html.escape


def _art(name: str, view: str, crop: str = "hero", align: str = "xMaxYMin") -> str:
    """One crop of an artwork, at its own address. Chrome caches one image per address and ignores the #svgView
    fragment, so two crops of one file (Songs hero, Backing hero, phone, lower body) were drawn with whichever view
    loaded first. The view in the query makes every crop a separate image; the server ignores the query."""
    key = view.replace(",", "-")
    # "%20", not a space: in srcset a space ends the address, so the phone crop was dropped as invalid.
    return f"{ART_URL}/{name}.svg?v={crop}-{key}#svgView(viewBox({view});preserveAspectRatio({align}%20slice))"


def hero_html(identity: CardIdentity, *, title: str, artist: str = "", page: str = "songs", status: str = "", bars: Iterable[str] = (), bars_note: str = "") -> str:
    view = "240,0,1360,640" if page.startswith("backing") else "0,0,1600,640"
    phone = _PHONE_VIEW.get(identity.art)
    source_tag = f'<source media="(max-width:560px)" srcset="{_E(_art(identity.art, phone, "phone"))}">' if phone else ""
    alt = f"{identity.style_name or identity.source_name} artwork for {title}"
    flourish = _FLOURISH.get(title) if identity.source == CATALOG else None
    flourish_html = f'<p class="sc-flourish" lang="{flourish[1]}">{_E(flourish[0])}</p>' if flourish else ""
    bar_list = [str(b) for b in bars if str(b or "").strip()][:4]
    prog = ""
    if bar_list:
        cells = "".join(f'<span class="sc-bar">{_E(b)}</span>' for b in bar_list)
        label = _E(f"{bars_note}: {', '.join(bar_list)}")
        prog = f'<div class="sc-prog" role="img" aria-label="{label}"><span class="sc-prog-note">{_E(bars_note)}</span><div class="sc-prog-bars">{cells}</div></div>'
    style_logo = ""
    if identity.source != CATALOG and identity.style_id and identity.style_logo:
        style_logo = f'<div class="sc-stylelogo"><b>{identity.style_logo}</b><small>{_E(identity.style_name)}</small></div>'
    status_html = f'<div class="sc-act"><span class="sc-pill">● {_E(status)}</span></div>' if status else ""
    return (
        f'<div class="sc-frag sc-frag-hero {identity.classes} p-{_E(page)}"><div class="sc-hero">'
        f'<picture>{source_tag}<img class="sc-heroart" src="{_E(_art(identity.art, view))}" alt="{_E(alt)}"></picture>'
        '<div class="sc-scrim"></div><div class="sc-top">'
        f'<div class="sc-chips"><span class="sc-src">{_E(identity.source_name)}</span></div>{status_html}</div>{prog}'
        f'<div class="sc-id"><div class="sc-crest"><div class="sc-logo"><b>{identity.crest}</b><small>{_E(identity.crest_name)}</small></div>{style_logo}</div>'
        f'<div class="sc-names">{flourish_html}<h3 class="sc-title">{_E(title)}</h3><p class="sc-artist">{_E(artist)}</p></div></div>'
        "</div></div>"
    )


def _chart_key_icon_label(label: str, instrument: str = "") -> tuple[str, str]:
    """(icon, label) of a chart key chip: Shape key = guitar, Written key = the instrument, Charts in = chart
    (music_feature_icons.chart_key_badge; user, 2026-11-26)."""
    from music_feature_icons import chart_key_badge

    raw = str(label or "Charts in")
    icon, kind_label = chart_key_badge(label=raw, instrument=str(instrument or ""))
    # The caller's own wording stays ("Shape Key", "Tenor sax written key"); "Shape" alone reads "Shape key".
    return icon, (kind_label if raw.strip().lower() in {"shape", "charts", ""} else raw)


def _stat(icon: str, label: str, value: str, logo: str = "") -> str:
    logo_html = f'<em class="vg">{logo}</em> ' if logo else ""
    return f'<span class="stat"><i>{icon}</i><span>{_E(label)}</span> <b>{logo_html}{_E(value)}</b></span>'


def _level_chips(levels: Iterable[str], active: str) -> str:
    out = []
    for lv in levels:
        cls = "lvl lvl-on" if lv == active else "lvl"
        out.append(f'<span class="{cls}"><em class="pg">{LEVEL_ICONS.get(lv, "")}</em> {_E(lv)}</span>')
    return "".join(out)


def _music_block(icon: str, heading: str, text: Any, small: str = "") -> str:
    if not str(text or "").strip():
        return ""
    small_html = f"<small>{_E(small)}</small>" if small else ""
    return f'<div class="mus"><h4><i>{icon}</i>{_E(heading)}</h4><p>{_E(str(text))}</p>{small_html}</div>'


def songs_body_html(
    identity: CardIdentity,
    *,
    title: str,
    bpm: Any,
    meter: str,
    level: str,
    instrument: str,
    focus: str,
    levels: Iterable[str],
    instruments_general: str,
    guide: dict[str, Any],
    shown_in: str = "",
    written: str = "",
    written_label: str = "",
) -> str:
    """Everything below the keys on the Songs card (plus the written / chart key when it differs)."""
    stats = "".join(
        (
            _stat(SEMANTIC_FIELD_ICONS["bpm"], "BPM", str(bpm)),
            _stat(SEMANTIC_FIELD_ICONS["meter"], "Meter", str(meter or "4/4")),
            _stat(SEMANTIC_FIELD_ICONS["style"], "Style", identity.style_name, identity.style_logo) if identity.style_name else "",
            _stat(SEMANTIC_FIELD_ICONS["source"], "Source", identity.source_name, identity.source_logo),
        )
        + ((_stat(*_chart_key_icon_label(written_label, instrument), str(written)),) if str(written or "").strip() else ())
    )
    pills = [(LEVEL_ICONS.get(level, ""), level), (instrument_icon(instrument) if instrument else "", instrument), (icon_for_focus(focus) if focus else "", focus)]
    pills_html = "".join(f'<span class="pill"><em class="pg">{g}</em> {_E(t)}</span>' for g, t in pills if str(t or "").strip())
    heading, names = song_instruments(title, identity.source, identity.style_name, instruments_general)
    medals = "".join(f'<span class="inst"><em class="im">{_instrument_glyph(n)}</em><small>{_E(n)}</small></span>' for n in names)
    focus_label = str(guide.get("focus_label") or focus or "General")
    music = "".join(
        (
            _music_block(FOCUS_ICONS["Harmony"], "Harmony", guide.get("harmony"), f"Shown in {shown_in}" if shown_in else ""),
            _music_block(FOCUS_ICONS["Melody"], "Melody", guide.get("melody")),
            _music_block(FEATURE_ICONS["practice_focus"], f"Your focus: {focus_label}", guide.get("focus")),
            _music_block(CHALLENGE_ICON, "Your challenge", guide.get("challenge")),
        )
    )
    return (
        f'<div class="sc-frag sc-frag-body {identity.classes} p-songs"><div class="sc-body">'
        f'<div class="stats">{stats}</div><div class="setup">'
        f'<div class="tile"><h4><i>{FEATURE_ICONS["practice_setup"]}</i>Your setup</h4><div class="pills">{pills_html}</div></div>'
        f'<div class="tile"><h4><i>{SEMANTIC_FIELD_ICONS["level"]}</i>Chart levels</h4><div class="lvls">{_level_chips(levels, level)}</div></div>'
        f'<div class="tile tile-on"><h4>{_E(heading)}</h4><div class="insts">{medals}</div></div></div>'
        f'<div class="music">{music}</div></div></div>'
    )


@lru_cache(maxsize=1)
def _base_css() -> str:
    return (HERE / "song_card_art.css").read_text(encoding="utf-8")


def _family_vars(family: str) -> str:
    """The custom properties of one family, for the Streamlit container that holds the card's fragments."""
    found = re.findall(r"\.g-" + re.escape(family) + r"\{([^}]*)\}", _base_css())
    decls: dict[str, str] = {}
    for block in found:
        for name, value in re.findall(r"(--[\w-]+)\s*:\s*([^;]+)", block):
            decls[name] = value.strip()
    return ";".join(f"{k}:{v}" for k, v in decls.items())


def card_style_tag(identity: CardIdentity, *, container_key: str = "picker_active_song_card_content") -> str:
    """The card's CSS, plus this card's colors, frame and lower artwork on the Streamlit container around it."""
    sel = f".st-key-{container_key}"
    body_art = _art(identity.art, "0,660,1600,1140", "body", "xMidYMin")
    return (
        f"<style>{_base_css()}\n"
        f"{sel}{{{_family_vars(identity.family)}}}\n"
        f'{sel}{{position:relative;overflow:hidden;gap:0;border-radius:var(--radius,26px);border:var(--frame,5px solid var(--accent));background:#111 url("{body_art}") center top/100% 100% no-repeat;color:var(--ink)}}\n'
        "</style>"
    )


# --- Backing: the same album cover, with the real Practice Key, BPM and Play widgets in it. ----------------

BACKING_CONTAINER = "backing_art_card"


def backing_chips_html(
    identity: CardIdentity, *, groove: str, meter: str, written: str = "", written_label: str = "", written_instrument: str = ""
) -> str:
    """Style, Backing groove, Meter, Source (and the written key when charts differ), under the keys.

    ``written_instrument``: a Mission's written key wears the active instrument's icon, as today's Mission card does."""
    from practice_ui_labels import GROOVE_ICONS

    groove_name = str(groove or "Auto").strip() or "Auto"
    chips = [
        _stat(SEMANTIC_FIELD_ICONS["style"], "Style", identity.style_name, identity.style_logo) if identity.style_name else "",
        _stat(FEATURE_ICONS["backing"], "Backing groove", groove_name, GROOVE_ICONS.get(groove_name, "")),
        _stat(SEMANTIC_FIELD_ICONS["meter"], "Meter", str(meter or "4/4")),
        _stat(SEMANTIC_FIELD_ICONS["source"], "Source", identity.source_name, identity.source_logo),
    ]
    if str(written or "").strip():
        chips.append(_stat(*_chart_key_icon_label(written_label, written_instrument), str(written)))
    return f'<div class="sc-frag sc-frag-chips {identity.classes} p-backing"><div class="stats bk-stats">{"".join(chips)}</div></div>'


def backing_mission_html(identity: CardIdentity, *, kicker: str, line: str, details: Iterable[str] = ()) -> str:
    """What a Mission / Song-Based Improvisation backing is for, under the chips: its kicker ("Mission"), the
    mission and section (or the SBI source line), and the Default vs Current style / meter when they differ."""
    rows = [f'<p class="sc-mission"><span class="sc-mission-k">{_E(kicker)}</span> <b>{_E(line)}</b></p>' if line else ""]
    rows += [f'<p class="sc-mission-d">{_E(d)}</p>' for d in details if str(d or "").strip()]
    body = "".join(r for r in rows if r)
    return f'<div class="sc-frag sc-frag-mission {identity.classes} p-backing">{body}</div>' if body else ""


def backing_key_label(which: str) -> str:
    """The two key panels' headings, with the app's own key icons."""
    if which == "original":
        return f'<p class="ui-skp-label bk-label"><i>{FEATURE_ICONS["original_key"]}</i>Original key</p>'
    return f'<p class="ui-skp-label bk-label"><i>{FEATURE_ICONS["practice_concert_key"]}</i>I&rsquo;m playing in</p>'


def play_theme(identity: CardIdentity) -> dict[str, str]:
    """The Play button's colors for this card, for the transport control's own frame."""
    found = dict(part.split(":", 1) for part in _family_vars(identity.family).split(";") if ":" in part)
    return {
        "bg": found.get("--play-bg") or found.get("--accent") or "",
        "ink": found.get("--play-ink") or found.get("--accent-ink") or "#fff",
        "accent": found.get("--accent") or "",
    }
