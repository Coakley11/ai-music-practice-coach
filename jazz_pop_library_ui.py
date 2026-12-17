"""Jazz & Pop Library showcase: browse songs by subgenre, then open them in Songs.

A separate page from Song Selection ("picker"), built entirely from data
already on each catalog record (genre, repertoire_tags, default_bpm,
default_groove, chart_status) - no new per-song curation, no second copy of
any song's identity.

Selecting a song here does the full handoff: activate it as the catalog's
active song (songs.music_source.activate_catalog_song_for_backing - the
same function Song Selection itself uses, so identity/key/artwork/backing
defaults land exactly as they would from a normal pick), set Song
Selection's genre filter to that song's primary genre, pin it first in the
Browse list (songs.picker_session.SHOWCASE_PIN_PICK_KEY, consumed once),
and navigate to "picker".

Merely browsing this page touches none of that - no activation call runs
until a card's own button is pressed.
"""

from __future__ import annotations

from typing import Any

SHOWCASE_GENRES: tuple[str, ...] = ("Jazz", "Pop")

# Checked in order against a song's repertoire_tags; first match wins. Not an
# exhaustive taxonomy - just enough to group an already-tagged catalog into
# browsable shelves without inventing a new per-song field.
_JAZZ_SUBGENRES: tuple[tuple[str, str], ...] = (
    ("Bossa Nova", "Bossa Nova"),
    ("Latin Jazz", "Latin Jazz"),
    ("Hard Bop", "Hard Bop"),
    ("Modal", "Modal Jazz"),
    ("Smooth Jazz", "Smooth Jazz"),
    ("Blues", "Jazz Blues"),
)
_POP_SUBGENRES: tuple[tuple[str, str], ...] = (
    ("Romantic Ballad", "Romantic Ballad"),
    ("Soul", "Soul Pop"),
    ("Rock and Roll", "Pop Rock"),
    ("Duet", "Duet"),
)
_FALLBACK_SUBGENRE = {"Jazz": "Jazz Standards", "Pop": "Pop"}

# Tags that read as a practice benefit rather than a style descriptor.
_PRACTICE_BENEFIT_TAGS = (
    "Beginner Friendly",
    "Saxophone Friendly",
    "Flute Friendly",
    "Four Chords",
    "Practice Arrangement",
)


def subgenre_for_record(record: dict[str, Any]) -> str:
    """One display subgenre, derived from repertoire_tags; never invented per-song."""
    genre = str(record.get("genre") or "")
    tags = set((record.get("extensions") or {}).get("repertoire_tags") or [])
    table = _JAZZ_SUBGENRES if genre == "Jazz" else _POP_SUBGENRES if genre == "Pop" else ()
    for tag, label in table:
        if tag in tags:
            return label
    return _FALLBACK_SUBGENRE.get(genre, genre or "Other")


def harmonic_characteristics(record: dict[str, Any]) -> list[str]:
    """The repertoire_tags that describe musical character, not practice logistics."""
    tags = (record.get("extensions") or {}).get("repertoire_tags") or []
    return [t for t in tags if t not in _PRACTICE_BENEFIT_TAGS and t != "Christmas"]


def practice_benefits(record: dict[str, Any]) -> list[str]:
    tags = set((record.get("extensions") or {}).get("repertoire_tags") or [])
    return [t for t in _PRACTICE_BENEFIT_TAGS if t in tags]


def showcase_card(record: dict[str, Any]) -> dict[str, Any]:
    """One card's display data. Pure function - no Streamlit, easy to unit test."""
    ext = record.get("extensions") or {}
    return {
        "title": record.get("title", ""),
        "artist": record.get("artist", ""),
        "genre": record.get("genre", ""),
        "subgenre": subgenre_for_record(record),
        "key": record.get("key", ""),
        "default_bpm": ext.get("default_bpm"),
        "default_groove": ext.get("default_groove"),
        "harmonic_characteristics": harmonic_characteristics(record),
        "practice_benefits": practice_benefits(record),
        "chart_status": record.get("chart_status", ""),
    }


def showcase_records(records: list[dict[str, Any]], genre: str) -> list[dict[str, Any]]:
    """Records whose PRIMARY genre is the given showcase genre, grouped by subgenre below."""
    return [r for r in records if str(r.get("genre") or "") == genre]


def group_by_subgenre(records: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        groups.setdefault(subgenre_for_record(record), []).append(record)
    return {k: groups[k] for k in sorted(groups)}


def pick_key_for_showcase_record(record: dict[str, Any]) -> str:
    from song_catalog.catalog import format_pick_key

    return format_pick_key(
        str(record.get("genre") or ""), f"{record.get('title', '')} — {record.get('artist', '')}"
    )


def open_showcase_song_in_songs(st: Any, record: dict[str, Any]) -> None:
    """The handoff: activate the song, filter+pin it on Song Selection, navigate there.

    Mirrors what choosing a song directly on Song Selection already does -
    activate_catalog_song_for_backing is the same function that page uses -
    so canonical identity, primary genre, artwork and backing settings all
    land exactly as a normal pick would.
    """
    from songs.music_source import activate_catalog_song_for_backing
    from songs.picker_session import SHOWCASE_PIN_PICK_KEY, WORKSPACE_GENRE_FILTERS_KEY
    from studio_nav_history import navigate_studio_page

    pick_key = pick_key_for_showcase_record(record)
    activate_catalog_song_for_backing(st, pick_key, reason="jazz_pop_library_showcase")
    st.session_state[WORKSPACE_GENRE_FILTERS_KEY] = [str(record.get("genre") or "")]
    st.session_state[SHOWCASE_PIN_PICK_KEY] = pick_key
    navigate_studio_page(st.session_state, "picker")


def render_jazz_pop_library_page(st: Any, session_state: dict[str, Any]) -> None:
    """Render the showcase. Browsing alone never calls open_showcase_song_in_songs."""
    from song_catalog.catalog import curated_song_records

    st.markdown(
        "Browse Jazz and Pop songs by style. Selecting a song opens it on "
        "**Song Selection**, filtered to its genre and listed first - "
        "nothing here changes your active song until you do."
    )
    records = list(curated_song_records())
    genre_tabs = st.tabs(list(SHOWCASE_GENRES))
    for genre, tab in zip(SHOWCASE_GENRES, genre_tabs):
        with tab:
            genre_records = showcase_records(records, genre)
            groups = group_by_subgenre(genre_records)
            for subgenre, group_records in groups.items():
                st.markdown(f"#### {subgenre}")
                cols = st.columns(3)
                for index, record in enumerate(
                    sorted(group_records, key=lambda r: str(r.get("title") or ""))
                ):
                    card = showcase_card(record)
                    with cols[index % 3]:
                        with st.container(border=True):
                            st.markdown(f"**{card['title']}**")
                            st.caption(f"{card['artist']} · {card['key']} · {card['default_bpm']} BPM")
                            if card["harmonic_characteristics"]:
                                st.caption(" · ".join(card["harmonic_characteristics"][:3]))
                            if card["practice_benefits"]:
                                st.caption("Good for: " + ", ".join(card["practice_benefits"]))
                            if st.button(
                                "Open in Song Selection",
                                key=f"jazz_pop_library_open_{pick_key_for_showcase_record(record)}",
                                use_container_width=True,
                            ):
                                open_showcase_song_in_songs(st, record)
                                st.rerun()
