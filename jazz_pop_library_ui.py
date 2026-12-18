"""Jazz & Pop Library showcase: browse songs by subgenre, then open them in Songs.

A transient VIEW layered on top of Song Selection ("picker") - never a
second top-level page and never a persistent Songs-page mode. It is built
entirely from data already on each catalog record (genre, repertoire_tags,
default_bpm, default_groove, chart_status) - no new per-song curation, no
second copy of any song's identity.

The only way in is Home's Explore Jazz/Pop Songs buttons (see
resolve_showcase_visibility, called once per render from the "picker" page
dispatch, before that page's own note_page_visit overwrites the "previous
page" marker it reads). Navigating away to any other page - Backing,
Practice, Multitrack, Composition, Creative Lab, Missions, Home, or even
back to Song Selection by a plain nav click - always closes it; it is never
remembered as "the last Songs page view."

Browsing a card only selects/highlights it - nothing is activated yet. The
handoff happens once, at "Return to Songs" (top of this page):

- With a song selected, it activates that song as the catalog's active song
  (songs.music_source.activate_catalog_song_for_backing - the same function
  Song Selection itself uses, so identity/key/artwork/backing defaults land
  exactly as they would from a normal pick), adds this showcase's genre to
  whatever Browse genre filters were already active (songs.picker_session
  .add_genre_filter - additive, never a replace), pins the song first in the
  Browse list (songs.picker_session.SHOWCASE_PIN_PICK_KEY, consumed once),
  and navigates to "picker".
- With no song selected, it only adds this showcase's genre to the existing
  filters and navigates to "picker" - the active song, and everything else
  about it, is left exactly as it was.

Merely browsing this page - switching the Jazz/Pop genre, opening a shelf,
even selecting then deselecting a card - never calls activate_catalog_song_
for_backing and never touches Browse's genre filters. Only pressing
"Return to Songs" does either.
"""

from __future__ import annotations

from typing import Any

SHOWCASE_GENRES: tuple[str, ...] = ("Jazz", "Pop")

#: Which genre tab is open. A Home "Explore Jazz/Pop songs" click pre-selects
#: one (see apply_home_genre_request); otherwise the user's own last pick
#: persists across reruns like a normal widget.
ACTIVE_GENRE_KEY = "jazz_pop_library_active_genre"
#: One-shot request from Home, consumed the next time this page renders.
HOME_GENRE_REQUEST_KEY = "_home_jazz_pop_genre"
#: The showcase card the user has picked but not yet confirmed with Return to
#: Songs. Cleared on confirm, on deselect, and never implies activation by
#: itself - only open_showcase_song_in_songs does that.
SELECTED_PICK_KEY = "jazz_pop_library_selected_pick_key"
#: Whether the showcase is the thing rendering on "picker" right now, rather
#: than the normal Songs/Browse UI. See resolve_showcase_visibility - this is
#: never read directly by anything outside this module.
SHOWCASE_ACTIVE_KEY = "_jazz_pop_showcase_active"
#: studio_page_state.note_page_visit's own "previous page" marker - read
#: here (before that function overwrites it for this render) to tell "just
#: arrived from elsewhere" from "still browsing this same page".
_LAST_PAGE_FOR_HYDRATE_KEY = "_last_studio_page_for_hydrate"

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

# One accent colour per subgenre shelf, so a user can tell Bossa Nova from Hard
# Bop at a glance before reading a single word. Chosen once, by hand, from a
# muted jewel-tone set; nothing here is derived from song data because a
# subgenre's colour is a display choice, not a musical fact.
_SUBGENRE_ACCENT: dict[str, str] = {
    "Bossa Nova": "#0d9488",
    "Latin Jazz": "#ea580c",
    "Hard Bop": "#b91c1c",
    "Modal Jazz": "#7c3aed",
    "Smooth Jazz": "#0369a1",
    "Jazz Blues": "#1e3a8a",
    "Jazz Standards": "#475569",
    "Romantic Ballad": "#be185d",
    "Soul Pop": "#a16207",
    "Pop Rock": "#dc2626",
    "Duet": "#059669",
    "Pop": "#2563eb",
}
_DEFAULT_ACCENT = "#475569"

# Tags that read as a practice benefit rather than a style descriptor.
_PRACTICE_BENEFIT_TAGS = (
    "Beginner Friendly",
    "Saxophone Friendly",
    "Flute Friendly",
    "Four Chords",
    "Practice Arrangement",
    "Improvisation",
    "Improvisation Standard",
    "Karaoke Friendly",
    "Vocal Showcase",
    "Female Vocal Showcase",
    "Guitar Showcase",
    "Clarinet Friendly",
)

# Genuine harmonic/theory vocabulary. The catalog's repertoire_tags also carry
# genre and subgenre labels ("Bossa Nova", "Jazz Standard"), era/franchise
# words ("90s Pop", "Disney"), occasions ("Wedding Song") and, for several
# songs, the artist's or composer's own name as a tag ("John Mayer", "Monk") -
# none of that is a harmonic fact, so only this allowlist is ever shown as
# one. Most songs will show nothing here; that is honest, not a missing
# feature, since most tags on most songs are not harmonic claims at all.
_HARMONIC_VOCAB = frozenset(
    {
        "ii-V-I Progressions",
        "Minor Key",
        "Modal Era",
        "Reharmonization",
        "12-Bar",
        "Medium Swing",
        "Swing",
        "Groove-Based",
        "Altered Dominants",
        "Secondary Dominants",
        "Borrowed Chords",
        "Extended Chords",
        "Chromaticism",
        "Contrafact",
        "Walking Bass",
        "Odd Meter",
    }
)

# Difficulty is shown only where the catalog's own accuracy review already
# committed to a verdict (a repertoire tag), never guessed from chord count -
# a tune like Autumn Leaves has many roots but is not hard to play, so no
# formula here is trusted to grade "inherent difficulty" on its own.
_ADVANCED_HARMONY_TAG = "Advanced Harmony"
_BEGINNER_FRIENDLY_TAG = "Beginner Friendly"
_PRACTICE_LEVEL_ORDER = ("Beginner", "Intermediate", "Advanced")

# The crop already used for every genre's Songs-page hero art (song_card_art.hero_html,
# page="songs"); reusing it exactly means a new, smaller view box never has to be
# guessed per artwork world - every world is already proven to look right at this crop.
_THUMB_VIEW = "0,0,1600,640"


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
    """Only the repertoire_tags that are genuine harmonic/theory vocabulary -
    never a style label, era, occasion, franchise or an artist's own name."""
    tags = (record.get("extensions") or {}).get("repertoire_tags") or []
    return [t for t in tags if t in _HARMONIC_VOCAB]


def practice_benefits(record: dict[str, Any]) -> list[str]:
    tags = set((record.get("extensions") or {}).get("repertoire_tags") or [])
    return [t for t in _PRACTICE_BENEFIT_TAGS if t in tags]


def subgenre_accent(subgenre: str) -> str:
    """Display colour for a subgenre shelf. Always returns something usable."""
    return _SUBGENRE_ACCENT.get(str(subgenre or ""), _DEFAULT_ACCENT)


def difficulty_badge(record: dict[str, Any]) -> str:
    """"Advanced Harmony" / "Beginner Friendly", only when the catalog itself
    already says so via a repertoire tag; "" the rest of the time rather than
    inventing a verdict the accuracy review never made."""
    tags = set((record.get("extensions") or {}).get("repertoire_tags") or [])
    if _ADVANCED_HARMONY_TAG in tags:
        return _ADVANCED_HARMONY_TAG
    if _BEGINNER_FRIENDLY_TAG in tags:
        return _BEGINNER_FRIENDLY_TAG
    return ""


def practice_levels(record: dict[str, Any]) -> list[str]:
    """Which practice-tier arrangements this song actually has, in order."""
    levels = set((record.get("extensions") or {}).get("full_form_levels") or [])
    return [lvl for lvl in _PRACTICE_LEVEL_ORDER if lvl in levels]


def musical_description(record: dict[str, Any]) -> str:
    """One templated sentence, composed only from fields the catalog already
    carries (composer, subgenre, key, groove) - never hand-written per song, so
    it can never drift from an edit made to the song's own data."""
    ext = record.get("extensions") or {}
    composer = str(record.get("composer") or ext.get("composer") or "").strip()
    artist = str(record.get("artist") or "").strip()
    subgenre = subgenre_for_record(record)
    groove = str(ext.get("default_groove") or "").strip()
    key = str(record.get("key") or "").strip()

    bits = [f"A {subgenre.lower()} piece" if subgenre else "A catalog piece"]
    if composer and composer != artist:
        bits.append(f"written by {composer}")
    sentence = ", ".join(bits)

    tail = []
    if key:
        tail.append(f"in {key}")
    if groove:
        tail.append(f"played with a {groove.lower()} feel")
    if tail:
        sentence += ", " + " and ".join(tail)
    return sentence + "."


def card_visual_identity(record: dict[str, Any]):
    """The same artistic identity (artwork world, family colours) the Songs and
    Backing cards wear for this song - so a Christmas showcase card already
    matches its Holiday artwork on Songs without any special case here."""
    from song_artwork import song_artwork_key
    from song_card_art import CATALOG, card_identity

    return card_identity(CATALOG, str(record.get("genre") or "") or "Pop", artwork=song_artwork_key(record))


def card_thumbnail_src(identity: Any) -> str:
    """The exact Songs-hero crop of this song's own artwork world, shown small."""
    from song_card_art import ART_URL

    return (
        f"{ART_URL}/{identity.art}.svg?v=jplthumb"
        f"#svgView(viewBox({_THUMB_VIEW});preserveAspectRatio(xMidYMid slice))"
    )


def showcase_card(record: dict[str, Any]) -> dict[str, Any]:
    """One card's display data. Pure function - no Streamlit, easy to unit test."""
    ext = record.get("extensions") or {}
    subgenre = subgenre_for_record(record)
    return {
        "title": record.get("title", ""),
        "artist": record.get("artist", ""),
        "genre": record.get("genre", ""),
        "subgenre": subgenre,
        "subgenre_accent": subgenre_accent(subgenre),
        "key": record.get("key", ""),
        "default_bpm": ext.get("default_bpm"),
        "default_groove": ext.get("default_groove"),
        "harmonic_characteristics": harmonic_characteristics(record),
        "practice_benefits": practice_benefits(record),
        "difficulty_badge": difficulty_badge(record),
        "practice_levels": practice_levels(record),
        "description": musical_description(record),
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
    land exactly as a normal pick would. The genre filter is *added*, not
    replaced, so genres the musician already had selected (e.g. Reggae) stay
    selected alongside this showcase's genre.
    """
    from songs.music_source import activate_catalog_song_for_backing
    from songs.picker_session import SHOWCASE_PIN_PICK_KEY, add_genre_filter
    from studio_nav_history import navigate_studio_page

    pick_key = pick_key_for_showcase_record(record)
    activate_catalog_song_for_backing(st, pick_key, reason="jazz_pop_library_showcase")
    add_genre_filter(st.session_state, str(record.get("genre") or ""))
    st.session_state[SHOWCASE_PIN_PICK_KEY] = pick_key
    navigate_studio_page(st.session_state, "picker")


def apply_home_genre_request(session_state: dict[str, Any]) -> None:
    """Consume Home's one-shot "open this genre" request, if any."""
    requested = session_state.pop(HOME_GENRE_REQUEST_KEY, None)
    if requested in SHOWCASE_GENRES:
        session_state[ACTIVE_GENRE_KEY] = requested


def resolve_showcase_visibility(session_state: dict[str, Any]) -> bool:
    """Whether the showcase renders on "picker" THIS visit, instead of the
    normal Songs/Browse UI - call this once per render, from the picker
    page's own dispatch, before studio_page_state.note_page_visit
    overwrites the "previous page" marker this reads, and only when about
    to render "picker" (the value is meaningless on any other page).

    Arriving fresh from anywhere else always closes the showcase - it is
    never remembered as the last Songs view - unless this exact arrival is
    Home's one-shot request to open it. Staying on "picker" across reruns
    (switching the genre pill, opening a shelf, selecting a card, even
    Return to Songs calling back into "picker") leaves whatever state it
    already had alone, because the previous page is still "picker" then.
    """
    previous_page = str(session_state.get(_LAST_PAGE_FOR_HYDRATE_KEY) or "")
    had_request = HOME_GENRE_REQUEST_KEY in session_state
    apply_home_genre_request(session_state)
    if had_request:
        session_state[SHOWCASE_ACTIVE_KEY] = True
        return True
    if previous_page != "picker":
        session_state[SHOWCASE_ACTIVE_KEY] = False
        session_state[SELECTED_PICK_KEY] = ""
        return False
    return bool(session_state.get(SHOWCASE_ACTIVE_KEY))


def genre_logo(genre: str) -> str:
    """The app's own existing genre logo (practice_studio.genre_visual_style) -
    the saxophone for Jazz, the microphone for Pop - never a new icon design.
    The same lookup already drives Active Song art, Backing cards and the
    Songs genre filter pills, so this showcase can never drift from them."""
    from practice_studio import genre_visual_style

    return str(genre_visual_style(genre).get("emoji") or "")


def resolve_active_genre_for_header(session_state: dict[str, Any]) -> str:
    """Which genre's header (icon, script word, kicker) and pill will render
    this pass. Resolving this once, before the page header is drawn, and
    again (idempotently - Home's request is already consumed) inside the
    pill widget itself, is what keeps the header and the pill from ever
    disagreeing about which library is showing."""
    apply_home_genre_request(session_state)
    last_key = f"{ACTIVE_GENRE_KEY}__last"
    fallback = str(session_state.get(last_key) or SHOWCASE_GENRES[0])
    current = session_state.get(ACTIVE_GENRE_KEY)
    return current if current in SHOWCASE_GENRES else fallback


def header_page_id(genre: str) -> str:
    """A distinct decorative-header identity per genre, so app_ui's header
    registry can give Jazz and Pop their own script word and kicker text."""
    return f"jazz_pop_library_{genre.lower()}" if genre in SHOWCASE_GENRES else "jazz_pop_library"


def selected_pick_key(session_state: dict[str, Any]) -> str:
    return str(session_state.get(SELECTED_PICK_KEY) or "")


def is_selected(session_state: dict[str, Any], pick_key: str) -> bool:
    return selected_pick_key(session_state) == pick_key


def toggle_card_selection(session_state: dict[str, Any], pick_key: str) -> None:
    """Select a card, or deselect it if it was already the selected one."""
    session_state[SELECTED_PICK_KEY] = "" if is_selected(session_state, pick_key) else pick_key


def return_to_songs_from_showcase(st: Any, session_state: dict[str, Any], genre: str) -> None:
    """"Return to Songs": the showcase's only exit, and its only handoff trigger.

    A selected card is activated via open_showcase_song_in_songs (identity,
    genre-merge and pin all happen there). With nothing selected, the active
    song is left completely alone - only this showcase's genre is added to
    Browse's filters before navigating to Song Selection.
    """
    from song_catalog.catalog import curated_song_records, record_for_pick_key
    from songs.picker_session import add_genre_filter
    from studio_nav_history import navigate_studio_page

    pick_key = selected_pick_key(session_state)
    session_state[SELECTED_PICK_KEY] = ""
    session_state[SHOWCASE_ACTIVE_KEY] = False
    if pick_key:
        record = record_for_pick_key(list(curated_song_records()), pick_key)
        if record is not None:
            open_showcase_song_in_songs(st, record)
            return
    add_genre_filter(session_state, genre)
    navigate_studio_page(session_state, "picker")


_PAGE_CSS = """
<style>
.jpl-card-art{position:relative;height:72px;border-radius:8px;overflow:hidden;margin-bottom:0.45rem}
.jpl-card-art img{width:100%;height:100%;object-fit:cover;display:block}
.jpl-title{font-weight:600;font-size:0.95rem;line-height:1.25;margin-bottom:0.05rem}
.jpl-artist{font-size:0.8rem;opacity:0.75;margin-bottom:0.35rem}
.jpl-chips{display:flex;flex-wrap:wrap;gap:0.3rem;margin-bottom:0.35rem}
.jpl-chip{font-size:0.72rem;padding:0.08rem 0.45rem;border-radius:999px;background:rgba(127,127,127,0.16);white-space:nowrap}
.jpl-desc{font-size:0.78rem;opacity:0.85;margin:0 0 0.3rem 0;line-height:1.3}
.jpl-tagline{font-size:0.72rem;opacity:0.75;margin:0 0 0.15rem 0}
.jpl-badge{font-size:0.72rem;padding:0.08rem 0.45rem;border-radius:999px;background:rgba(124,58,237,0.16);
  display:inline-block;margin-bottom:0.3rem}
.jpl-selected-flag{font-size:0.72rem;font-weight:700;padding:0.1rem 0.5rem;border-radius:6px;
  background:#7c3aed;color:#fff;display:inline-block;margin-bottom:0.35rem}
</style>
"""

#: Thumbnail border for a selected card - deliberately distinct from every
#: subgenre accent colour so "selected" always reads as its own state.
_SELECTED_ACCENT = "#7c3aed"


def _card_html(record: dict[str, Any], card: dict[str, Any], *, selected: bool = False) -> str:
    """The card's art, title, identity chips, description and tags - everything
    except the button, which stays a real Streamlit widget below this markup."""
    import html as _html

    identity = card_visual_identity(record)
    thumb_src = card_thumbnail_src(identity)
    accent = _SELECTED_ACCENT if selected else card["subgenre_accent"]
    border_width = "3px" if selected else "2px"
    title = _html.escape(str(card["title"]))
    artist = _html.escape(str(card["artist"]))
    alt = _html.escape(f"{card['genre']} artwork for {card['title']}")

    chips = []
    if card["key"]:
        chips.append(f"🎼 {_html.escape(str(card['key']))}")
    if card["default_bpm"]:
        chips.append(f"⏱ {_html.escape(str(card['default_bpm']))} BPM")
    if card["default_groove"]:
        groove_icon = _groove_icon(str(card["default_groove"]))
        chips.append(f"{groove_icon} {_html.escape(str(card['default_groove']))}")
    chips_html = "".join(f'<span class="jpl-chip">{c}</span>' for c in chips)

    badge_html = ""
    if card["difficulty_badge"]:
        icon = "🧠" if card["difficulty_badge"] == _ADVANCED_HARMONY_TAG else "🌱"
        badge_html = f'<div class="jpl-badge">{icon} {_html.escape(card["difficulty_badge"])}</div>'

    tagline_bits = []
    if card["harmonic_characteristics"]:
        tagline_bits.append(" · ".join(_html.escape(t) for t in card["harmonic_characteristics"][:3]))
    tagline_html = f'<p class="jpl-tagline">{tagline_bits[0]}</p>' if tagline_bits else ""

    benefits_html = ""
    if card["practice_benefits"]:
        benefits_html = (
            '<p class="jpl-tagline">🎯 Good for: '
            + _html.escape(", ".join(card["practice_benefits"]))
            + "</p>"
        )

    levels_html = ""
    if card["practice_levels"]:
        levels_html = (
            '<p class="jpl-tagline">'
            + " ".join(f"{_LEVEL_ICON.get(lvl, '')} {lvl}" for lvl in card["practice_levels"])
            + "</p>"
        )

    selected_flag_html = '<div class="jpl-selected-flag">\u2713 Selected</div>' if selected else ""

    return (
        f'<div class="jpl-card-art" style="border:{border_width} solid {accent}">'
        f'<img src="{thumb_src}" alt="{alt}" loading="lazy"></div>'
        f"{selected_flag_html}"
        f'<div class="jpl-title">{title}</div>'
        f'<div class="jpl-artist">{artist} · {_html.escape(card["subgenre"])}</div>'
        f'<div class="jpl-chips">{chips_html}</div>'
        f'{badge_html}'
        f'<p class="jpl-desc">{_html.escape(card["description"])}</p>'
        f"{tagline_html}{benefits_html}{levels_html}"
    )


def _groove_icon(groove: str) -> str:
    try:
        from practice_ui_labels import GROOVE_ICONS

        return GROOVE_ICONS.get(groove, "🎧")
    except Exception:
        return "🎧"


_LEVEL_ICON = {"Beginner": "🌱", "Intermediate": "🚀", "Advanced": "🧠"}


def _render_genre_selector(st: Any, session_state: dict[str, Any]) -> str:
    """Which genre shelf is open. A Home click pre-selects one (consumed once
    by resolve_active_genre_for_header, already called before the header was
    drawn); otherwise the user's own last pick persists. Pills report None
    when its own active segment is clicked again - treated as "no change",
    not "nothing selected", so a genre is always open. Each pill wears its
    own genre's existing logo (saxophone for Jazz, microphone for Pop)."""
    fallback = resolve_active_genre_for_header(session_state)
    if session_state.get(ACTIVE_GENRE_KEY) not in SHOWCASE_GENRES:
        session_state[ACTIVE_GENRE_KEY] = fallback
    picked = st.pills(
        "Genre",
        list(SHOWCASE_GENRES),
        selection_mode="single",
        key=ACTIVE_GENRE_KEY,
        format_func=lambda g: f"{genre_logo(g)} {g}".strip(),
        label_visibility="collapsed",
    )
    active = str(picked) if picked in SHOWCASE_GENRES else fallback
    session_state[f"{ACTIVE_GENRE_KEY}__last"] = active
    return active


def _render_return_to_songs_button(st: Any, session_state: dict[str, Any], active_genre: str) -> None:
    """The showcase's one exit, prominent at the top of both genre shelves."""
    from music_feature_icons import page_feature_icon

    icon = page_feature_icon("picker") or "\U0001F3BC"
    pick_key = selected_pick_key(session_state)
    label = f"{icon} Return to Songs"
    if pick_key:
        from song_catalog.catalog import curated_song_records, record_for_pick_key

        record = record_for_pick_key(list(curated_song_records()), pick_key)
        title = str(record.get("title") or "").strip() if record else ""
        if title:
            label = f'{icon} Return to Songs — open "{title}"'
    if st.button(label, key="jazz_pop_library_return_to_songs", type="primary", use_container_width=False):
        return_to_songs_from_showcase(st, session_state, active_genre)
        st.rerun()


def render_jazz_pop_library_page(st: Any, session_state: dict[str, Any]) -> None:
    """Render the showcase. Browsing - including selecting a card - never calls
    open_showcase_song_in_songs; only Return to Songs does."""
    from song_catalog.catalog import curated_song_records

    st.markdown(_PAGE_CSS, unsafe_allow_html=True)
    active_genre = _render_genre_selector(st, session_state)
    _render_return_to_songs_button(st, session_state, active_genre)
    st.caption(
        "Catalog browsing — your active song changes only when you select a "
        "card and press Return to Songs above."
    )

    records = list(curated_song_records())
    genre_records = showcase_records(records, active_genre)
    groups = group_by_subgenre(genre_records)
    for group_index, (subgenre, group_records) in enumerate(groups.items()):
        sorted_records = sorted(group_records, key=lambda r: str(r.get("title") or ""))
        label = f"\U0001F3B5 {subgenre} · {len(sorted_records)} song" + (
            "" if len(sorted_records) == 1 else "s"
        )
        with st.expander(label, expanded=(group_index == 0)):
            cols = st.columns(3)
            for index, record in enumerate(sorted_records):
                card = showcase_card(record)
                pick_key = pick_key_for_showcase_record(record)
                selected = is_selected(session_state, pick_key)
                with cols[index % 3]:
                    with st.container(border=True):
                        st.markdown(_card_html(record, card, selected=selected), unsafe_allow_html=True)
                        button_label = "\u2713 Selected — tap to deselect" if selected else "Select this song"
                        if st.button(
                            button_label,
                            key=f"jazz_pop_library_select_{pick_key}",
                            use_container_width=True,
                            type=("primary" if selected else "secondary"),
                        ):
                            toggle_card_selection(session_state, pick_key)
                            st.rerun()
