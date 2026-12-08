"""Image artwork for catalog songs and genres.

Two deliberate design rules, both of which the product owner asked for:

1. **Artwork is a property of the SONG, not of the session.** Every function
   here takes a song record and nothing else. There is no groove, tempo,
   practice key or instrument in any signature, so changing those cannot make a
   Christmas song fall back to generic artwork - the artwork simply is not
   reachable from that state.

2. **New songs are data, not code.** A song gets Christmas artwork by being in
   the ``Holiday`` genre, not by being named in a list here. Adding next year's
   Christmas song means adding ``Holiday`` to its genres; no change to this
   module is required. An explicit ``extensions["artwork"]`` key overrides the
   rule when a song needs different art.

Images are delivered as base64 data URIs rather than ``/app/static/...`` URLs
for the reason documented in ``app_ui._brand_emblem_data_uri``: Streamlit
Community Cloud does not reliably serve the static route. The runtime files are
small derivatives (see ``scripts/gen_holiday_artwork.py``) because a data URI
inflates bytes by 4/3 and the originals are ~2 MB each.
"""

from __future__ import annotations

import base64
import functools
from pathlib import Path
from typing import Any

HOLIDAY_GENRE = "Holiday"
JEWISH_GENRE = "Jewish"

ARTWORK_CHRISTMAS = "christmas"
ARTWORK_HOLIDAY = "holiday"
ARTWORK_JEWISH = "jewish"
ARTWORK_HOLIDAY_LOGO = "holiday_logo"

# What marks a Holiday song as a CHRISTMAS song. Belonging to Holiday is
# not enough - a New Year or Thanksgiving song must not inherit Christmas
# imagery - so a song says so in its data, through a repertoire tag or its
# title. Both are data, so a future Christmas song still needs no code.
_CHRISTMAS_WORDS = ("christmas", "noel", "nativity")

_ARTWORK_DIR = Path(__file__).resolve().parent / "static" / "artwork"

# artwork key -> (file name, mime type). Add a row to ship new artwork.
_ARTWORK_FILES: dict[str, tuple[str, str]] = {
    ARTWORK_CHRISTMAS: ("christmas_songs_320.jpg", "image/jpeg"),
    ARTWORK_HOLIDAY_LOGO: ("holiday_logo_64.png", "image/png"),
}

# Genres that have their own logo image in the genre picker.
_GENRE_LOGOS: dict[str, str] = {
    HOLIDAY_GENRE: ARTWORK_HOLIDAY_LOGO,
}

# Short human labels, used for alt text.
_ARTWORK_ALT: dict[str, str] = {
    ARTWORK_CHRISTMAS: "Christmas songs artwork",
    ARTWORK_HOLIDAY: "Holiday artwork",
    ARTWORK_HOLIDAY_LOGO: "Holiday genre logo",
}


@functools.lru_cache(maxsize=16)
def artwork_data_uri(artwork_key: str) -> str:
    """Base64 data URI for an artwork key, or "" when there is no image.

    Cached: the bytes are read and encoded at most once per process.
    """
    entry = _ARTWORK_FILES.get(str(artwork_key or ""))
    if not entry:
        return ""
    file_name, mime = entry
    try:
        encoded = base64.b64encode((_ARTWORK_DIR / file_name).read_bytes()).decode("ascii")
    except OSError:
        # A missing asset must never break a render; the caller falls back to
        # the existing gradient + emoji treatment.
        return ""
    return f"data:{mime};base64,{encoded}"


def artwork_alt_text(artwork_key: str) -> str:
    return _ARTWORK_ALT.get(str(artwork_key or ""), "Song artwork")


def genre_logo_data_uri(genre: str) -> str:
    """Logo image for a genre, or "" when that genre has no image logo."""
    key = _GENRE_LOGOS.get(str(genre or "").strip())
    return artwork_data_uri(key) if key else ""


def is_christmas_song(record: dict[str, Any] | None) -> bool:
    """Whether a song is a CHRISTMAS song, as opposed to some other holiday.

    Read from the song's own data - a ``Christmas`` repertoire tag or a
    Christmas word in the title - so a song added later needs no code here.
    An ``extensions["artwork"]`` override beats this outright.
    """
    if not record:
        return False
    ext = record.get("extensions") or {}
    tags = [str(t).strip().lower() for t in (ext.get("repertoire_tags") or [])]
    if any(word in tags for word in _CHRISTMAS_WORDS):
        return True
    title = str(record.get("title") or "").lower()
    return any(word in title for word in _CHRISTMAS_WORDS)


def song_artwork_key(record: dict[str, Any] | None) -> str:
    """Which artwork a song should display. Depends only on the song record.

    Order:
      1. an explicit ``extensions["artwork"]`` override;
      2. a Jewish holiday song keeps its existing Jewish treatment, even though
         it is also in Holiday;
      3. a Holiday song that is a CHRISTMAS song gets the Christmas artwork;
      4. any other Holiday song gets the generic Holiday artwork - being in
         Holiday never implies Christmas;
      5. everything else: no image, and the song keeps its genre treatment.
    """
    if not record:
        return ""
    from song_catalog.catalog import song_genres

    ext = record.get("extensions") or {}
    explicit = str(ext.get("artwork") or "").strip()
    if explicit:
        return explicit

    genres = song_genres(record)
    if HOLIDAY_GENRE not in genres:
        return ""
    if JEWISH_GENRE in genres:
        return ARTWORK_JEWISH
    if is_christmas_song(record):
        return ARTWORK_CHRISTMAS
    return ARTWORK_HOLIDAY


# artwork key -> the song_card_art "world" whose artwork file is used. Jewish
# songs are absent on purpose: they already resolve to the `jewish` world
# through their genre, so they keep the artwork they have always had.
_ARTWORK_WORLD: dict[str, str] = {
    ARTWORK_CHRISTMAS: "christmas",
    ARTWORK_HOLIDAY: "holiday",
}


def _title_from_pick_key(pick_key: str) -> str:
    try:
        from song_catalog.catalog import parse_pick_key

        _genre, label = parse_pick_key(str(pick_key or ""))
    except Exception:
        return ""
    return str(label or "").split(" — ")[0].strip()


def artwork_world_for_song(
    record: dict[str, Any] | None = None,
    *,
    title: str = "",
    pick_key: str = "",
) -> str:
    """The ``song_card_art`` artwork world a song should wear, or "".

    Returns ``"holiday"`` for a Christmas song, so its Songs card and its
    Backing card both load ``static/song_art/holiday.svg`` while keeping the
    Jazz or Rock genre badge. Everything else returns "", which leaves the
    existing per-genre artwork exactly as it was.

    The caller may hold only a thin Backing row (title, artist, genre) with no
    ``extensions``; when that row yields nothing the real catalog record is
    looked up by title, so both pages reach the same answer.

    Nothing here reads the groove, tempo, practice key or instrument.
    """
    # A record that carries `extensions` is authoritative: answer from it and
    # do NOT look the song up again. Only a thin row costs a lookup, which
    # matters because this runs on every card render.
    if record and (record.get("extensions") or {}):
        return _ARTWORK_WORLD.get(song_artwork_key(record), "")

    name = str(title or (record or {}).get("title") or "").strip() or _title_from_pick_key(pick_key)
    if not name:
        return ""
    try:
        from song_identity_style import _catalog_row

        row = _catalog_row(name)
    except Exception:
        return ""
    return _ARTWORK_WORLD.get(song_artwork_key(dict(row) if row else None), "")


def song_visual_genre(record: dict[str, Any] | None) -> str:
    """Which genre's visual treatment a song should wear.

    A Christmas song whose primary genre is Jazz should still LOOK like a
    holiday song, so Holiday outranks the primary genre here. Jewish outranks
    Holiday, so a Jewish holiday song keeps the Jewish treatment it already
    had even though it is also reachable under Holiday.

    This reads the song record only - never the session - so the card cannot
    change appearance when the groove, tempo, practice key or instrument
    changes.
    """
    if not record:
        return ""
    from song_catalog.catalog import song_genres

    genres = song_genres(record)
    if JEWISH_GENRE in genres:
        return JEWISH_GENRE
    if HOLIDAY_GENRE in genres:
        return HOLIDAY_GENRE
    return str(record.get("genre") or "")


def song_artwork_css_background(record: dict[str, Any] | None, gradient: str) -> str:
    """CSS ``background`` for a song's art tile.

    With artwork, the image is laid under a dark scrim so the genre caption
    stays readable over a photograph. Without artwork, the caller's gradient is
    returned unchanged, so every existing card is pixel-identical.
    """
    uri = song_artwork_data_uri(record)
    if not uri:
        return gradient
    return (
        "linear-gradient(to top, rgba(2,6,23,0.74) 0%, "
        "rgba(2,6,23,0.18) 52%, rgba(2,6,23,0.04) 100%), "
        f"url('{uri}') center/cover no-repeat"
    )


def song_artwork_data_uri(record: dict[str, Any] | None) -> str:
    """Convenience: the image for a song, or "" when it has none.

    ``ARTWORK_JEWISH`` has no image file - Jewish songs keep the gradient
    treatment they already had - so this correctly returns "" for them.
    """
    return artwork_data_uri(song_artwork_key(record))
