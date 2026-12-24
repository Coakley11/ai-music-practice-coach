"""Canonical musician-facing icons for major studio features.

Same concept → same icon across Tutorial, nav, and in-app chrome.
Different major concepts → distinguishable icons (do not share a symbol).

Page-level identities live here; Creative Lab *tool* icons remain in
``studio_page_state.CREATIVE_TOOL_ICONS`` (Missions uses the same glyph as
``FEATURE_ICONS['mission']``).
"""

from __future__ import annotations

import html as _html

# Compact black clarinet silhouette for HTML badges / instrument strips.
# There is no Unicode clarinet emoji; never reuse Saxophone / Songs / note glyphs.
# Diagonal tube + flared bell + mouthpiece barrel + tone holes (not a pen/nib).
CLARINET_ICON_SVG = """<svg class="ui-instrument-icon-clarinet" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="1em" height="1em" aria-hidden="true" focusable="false"><path fill="#111827" d="M2.2 16.8c-.3 1.6 1.2 2.9 2.8 2.4l3.4-1.2c.6-.2.8-.9.4-1.4l-1.3-1.8c-.3-.5-1-.6-1.5-.2l-3.8 2.2z"/><path fill="#111827" d="M6.8 15.6 17.2 5.2c.5-.5 1.2-.5 1.7 0l1.4 1.4c.5.5.5 1.2 0 1.7L9.9 18.5c-.3.3-.7.3-1 .1l-1.9-.7c-.5-.2-.6-.8-.2-1.3z"/><path fill="#111827" d="M18.2 4.8 20 3c.4-.4 1-.4 1.4 0l1 1c.4.4.4 1 0 1.4l-1.8 1.8-2.4-2.4z"/><rect fill="#111827" x="17.2" y="4.3" width="2.4" height="0.75" rx="0.2" transform="rotate(-45 18.4 4.7)"/><circle fill="#f8fafc" cx="14.8" cy="8" r="0.6"/><circle fill="#f8fafc" cx="13.2" cy="9.6" r="0.6"/><circle fill="#f8fafc" cx="11.6" cy="11.2" r="0.6"/><circle fill="#f8fafc" cx="10" cy="12.8" r="0.6"/><circle fill="#f8fafc" cx="8.4" cy="14.4" r="0.6"/></svg>"""

# Brass slide trombone: mouthpiece, double slide tube with its brace, bell flaring to the right.
TROMBONE_ICON_SVG = """<svg class="ui-instrument-icon-trombone" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" width="1em" height="1em" aria-hidden="true" focusable="false"><path fill="#b7791f" d="M1.6 8.3h12.6v1.3H2.9v2.1h8.4V13H1.6z"/><rect fill="#b7791f" x="5.6" y="8.3" width="1.1" height="4.7" rx="0.3"/><path fill="#b7791f" d="M14 8.1c2.6-.2 5-1.6 7.2-3.6.5-.4 1.2-.1 1.2.6v8.6c0 .7-.7 1-1.2.6-2.2-2-4.6-3.4-7.2-3.6z"/><rect fill="#b7791f" x="11.3" y="11.7" width="3.6" height="1.3" rx="0.3"/><rect fill="#7c4a03" x="14.6" y="11.2" width="1.2" height="2.3" rx="0.4"/></svg>"""

# Major product concepts — keep values unique across this map.
FEATURE_ICONS: dict[str, str] = {
    "home": "🏠",
    "practice": "🎯",
    "practice_setup": "🎸",
    "practice_focus": "🔍",
    # Loop / restrict playback to one song section (not Practice Focus).
    "section_focus": "🔁",
    "original_key": "📜",
    # Key-related; not Songs (🎼) and not musical-note glyphs (🎵/🎶).
    "practice_concert_key": "🗝️",
    "pitch_tone_tuner": "🎛️",
    "timing_tempo_metronome": "⏱️",
    "mission": "🚩",
    "upload_analysis": "🎙️",
    "backing": "🎧",
    # Teacher & Student Center. Not Songs (🎼) and not a note glyph.
    "education": "🎓",
    "creative": "🎨",
    # Song-Aware Coaching nav action (opens Creative in Style Jam mode).
    "song_aware_coaching": "🧭",
    # Writing/composing — not the Piano instrument glyph (🎹).
    "composition": "🪶",
    "custom": "✍️",
    "songs": "🎼",
    "multitrack": "🎚️",
    "practice_log": "📓",
    "music_coach": "💬",
    # Song/chord teaching — not Practice Setup (🎸) and not Music Coach (💬).
    "chord_song_coach": "📖",
    "karaoke": "🎤",
    # Catalog song chart + lyrics editing / save / revert (Tutorial: Charts & lyrics).
    "charts_lyrics": "📝",
    "transpose_helpers": "↔️",
    # Temporary key-cycle through a sequence (rotation) — not transpose (↔️)
    # and not section loop (🔁).
    "key_cycle": "🔄",
    # Session duration / timed practice. Same glyph as metronome by design.
    "session": "⏱️",
    "level": "📈",
    # Practice page / Chart & Melody tool labels -- distinct from the
    # concept glyphs above (charts_lyrics 📝 is the edit/lyrics CTA; these
    # are the read-only Chart & Melody workspace tabs/expanders).
    "chord_chart": "🗂️",
    "notation_tab": "📑",
    "practice_melody_generated": "🌟",
    "practice_melody_uploaded": "📤",
    "practice_melody_original": "💿",
    "song_coach": "🧑‍🏫",
    "section_deep_focus": "🔬",
    "scales_approaches": "🪜",
    "practice_coach_session": "🗓️",
    "daily_time_breakdown": "⏳",
    "full_song_abc_sketch": "🗒️",
    # Composition phases — used in Guided Path, Review selectors, section lane switcher.
    "phase_vision": "💡",
    "phase_structure": "🏗️",
    "phase_chords": "🎸",
    # The three beamed notes a musician already sees on the Songs page Melody card
    # (``practice_ui_labels.FOCUS_ICONS["Melody"]`` reads this entry, so the two
    # surfaces cannot drift). Not the single note 🎵, which is the Catalog *source*
    # logo in ``SONG_SOURCE_ICONS``.
    "phase_melody": "🎶",
    "phase_lyrics": "🎤",
    "phase_review": "✅",
    # Action icons — shared across Composition Studio and Custom Progression Lab.
    "action_save": "💾",
    "action_new": "➕",
    "action_active_song": "☑️",
    "action_settings": "⚙️",
    "action_import": "📥",
    "action_play": "▶️",
    "action_edit": "✏️",
    "action_ready": "🏁",
    "action_undo": "↩️",
    "action_delete": "🗑️",
    "action_cancel": "❌",
    "action_insert": "➕",
    "action_copy": "📋",
    "action_paste": "📌",
    "action_clear": "🧹",
    "action_split": "✂️",
    "action_load": "📂",
    "action_keep_refining": "🔧",
    "action_accept": "✔️",
    "action_dismiss": "👋",
    "action_stop": "⏹️",
    "action_preview": "🔊",
    "my_compositions": "📁",
    "chord_builder": "🧱",
    "melody_refinement": "🪄",
    # Jazz & Pop Library showcase page - distinct from Songs (🎼).
    "jazz_pop_library": "🎷",
}

# Instrument identity glyphs — same instrument → same icon across Practice,
# Songs, Backing, Creative, helpers, and written-key badges.
# Clarinet must never share Saxophone (🎷), Songs (🎼), or generic note (🎵).
INSTRUMENT_ICONS: dict[str, str] = {
    "Piano": "🎹",
    "Guitar": "🎸",
    "Bass": "🎸",
    "Saxophone": "🎷",
    "Flute": "🪈",
    "Trumpet": "🎺",
    # Black clarinet SVG (no Unicode clarinet emoji).
    "Clarinet": CLARINET_ICON_SVG,
    "Voice": "🎤",
    "Drums": "🥁",
    "Violin": "🎻",
    # The bowed-strings glyph is the closest Unicode instrument for the larger violin family.
    "Cello": "🎻",
    # Brass slide SVG (no Unicode trombone emoji; never the Trumpet glyph).
    "Trombone": TROMBONE_ICON_SVG,
    "Other": "✨",
}

# Neutral music glyph for an instrument the app has no icon for (Multitrack, 2026-12-13): never
# borrow another instrument's icon (an unknown instrument once showed the piano).
NEUTRAL_INSTRUMENT_ICON = "🎶"

# Semantic meta-badge fields — Songs / Custom / Composition / Karaoke / Backing.
# Same field → same glyph everywhere. Source logos (✍️/🪶/🎼) stay on left art.
SEMANTIC_FIELD_ICONS: dict[str, str] = {
    "style": "✨",
    "concert_key": FEATURE_ICONS["practice_concert_key"],
    "original_key": FEATURE_ICONS["original_key"],
    # Neutral written-charts field when instrument is unknown. Prefer
    # ``semantic_field_icon("written_key", instrument=...)`` so Clarinet/Sax
    # badges use the correct instrument glyph.
    "written_key": "📝",
    "shape_key": INSTRUMENT_ICONS["Guitar"],
    # "Charts in E major": the chart icon (user, 2026-11-26), not the written-key memo.
    "charts": FEATURE_ICONS["chord_chart"],
    "bpm": "⏱",
    "meter": "🥁",
    "section": FEATURE_ICONS["section_focus"],
    # A Backing groove field: the Backing icon, as the album cards' "Backing groove" chip (user, 2026-11-26: a groove
    # never wears the style badge). The groove's own logo goes beside its name (``groove_logo``).
    "groove": FEATURE_ICONS["backing"],
    # Feel / groove style field (same glyph as style badges).
    "feel": "✨",
    # Advanced Key cycling control — same glyph as FEATURE_ICONS["key_cycle"].
    "key_cycle": FEATURE_ICONS["key_cycle"],
    # Source *field* badge — not Catalog/Custom/Composition identity logos.
    "source_other": "📀",
    "source_catalog": FEATURE_ICONS["songs"],
    "practice_focus": FEATURE_ICONS["practice_focus"],
    "level": FEATURE_ICONS["level"],
}
SEMANTIC_FIELD_ICONS["source"] = SEMANTIC_FIELD_ICONS["source_other"]


# One icon per *action*, so the same verb looks the same everywhere (Multitrack export, the
# Composition melody editor, and anywhere else that needs a save / delete / add button).
ACTION_ICONS: dict[str, str] = {
    # Hands a recording to the Upload Analysis page: that page's own icon, not the Practice target.
    "send_to_analysis": FEATURE_ICONS["upload_analysis"],
    "save": "💾",        # floppy disk
    "download": "⬇️",
    "upload": "⬆️",
    "create_mix": "🎛️",   # mixer slider
    "new": "➕",             # plus
    "add": "➕",
    "delete": "🗑️",       # wastebasket
    "edit": "✏️",             # pencil
    "apply_text": "📝",  # memo
    "preview": "▶️",          # play
    # Accept and Continue already had a settled look in Composition Studio before this map existed
    # ("✔️ Accept changes", "Continue →"); the map follows that rather than introducing a
    # second check mark or a second arrow.
    "accept": "✔️",           # heavy check mark
    "cancel": "❌",           # cross mark, as the chord editor's "❌ Cancel" already reads
    "reset": "↩️",            # undo arrow
    "continue": "→",        # trailing arrow, as the Continue buttons already use
    "feel": "✨",            # same glyph as the style / groove field badge
    # Creative example actions. Each one follows a look this app had already settled on
    # rather than inventing a glyph: the Composition melody generator reads "🪄 <name>",
    # Song Vision and the composer's suggestion button both read "💡 ...", and the
    # difficulty pair reuses the Level badges in practice_ui_labels.LEVEL_ICONS
    # (Beginner 🌱 / Advanced 🧠) because Easier and Harder step that same scale.
    "generate": "🪄",        # magic wand, as the Composition melody reference buttons use
    "idea": "💡",            # light bulb, as Song Vision / "Suggest starting values" use
    "easier": "🌱",          # LEVEL_ICONS["Beginner"] — one step gentler
    "harder": "🧠",          # LEVEL_ICONS["Advanced"] — one step more demanding
    # Hand a take to the AI coach. 🎯 is already this app's AI-evaluation glyph
    # ("🎯 AI improvisation evaluation"), so sending audio for analysis matches it.
    "analyze": "🎯",
    # Open a saved item. FEATURE_ICONS["action_load"] is the same 📂 the Custom
    # Progression Library's "📂 Load selected" button already shows.
    "load": FEATURE_ICONS["action_load"],
    # Play is the same transport triangle as preview; one glyph for one gesture.
    "play": "▶️",
    # Karaoke transport. "End Karaoke Set" read as a heading rather than a command - a
    # label saying where the set ends, not a button that stops it - so the stop square
    # the app already uses for transport does the telling. It stays distinct from
    # "delete" (🗑️) on Clear Setlist, because ending a performance and throwing the
    # setlist away are emphatically not the same act.
    "stop": FEATURE_ICONS["action_stop"],
    # The same two glyphs the karaoke player's transport already prints inline, moved
    # into the map so the setlist and the player cannot drift apart.
    "next": "\u23ed",
    "previous": "\u23ee",
    # Issue 66: the verbs the Songs editors need. Each one follows a glyph this app had
    # already settled on, or fills a gap the map genuinely did not cover.
    #
    # Mark a chart or lyric as the musician's own preferred version. ✅ is already what the
    # app shows for this: st.toast("User verified version saved.", icon="✅") and
    # "✅ Saved as user verified - your preferred lyrics, cues, and chart.". It stays
    # distinct from "accept" (✔️), which answers a suggestion, and from "save" (💾), so
    # "Save corrected chart" and "Save as user verified" remain tellable apart.
    "verify": "✅",
    # Go back to the published original, discarding my saved version. Deliberately NOT
    # "reset" (↩️): those are two different actions sitting side by side in the chart
    # editor - "Reset draft" throws away unsaved typing, while "Revert to catalog"
    # removes the override that was already saved - and one glyph for both would say they
    # were the same. Not 🗑️ either: deleting a section and returning to the catalog's
    # chart are not the same gesture.
    "revert": "⏪",
    # Copy something that already exists. FEATURE_ICONS["action_copy"] is the same 📋 the
    # Custom Progression page's "📋 Copy section" / "📋 Copy range" and the composer's
    # "📋 Copy progression text" already show.
    "duplicate": FEATURE_ICONS["action_copy"],
    # Take one away - a bar, a row - as the quieter counterpart of "add" (➕). Separate
    # from "delete" (🗑️) on purpose: removing the last bar of a section is not deleting
    # the section, and the pair reads as a pair.
    "remove": "➖",
    # Bring a file's contents in. FEATURE_ICONS["action_import"] is the established 📥,
    # and it follows "upload" (⬆️) rather than replacing it: the file is uploaded, then
    # imported.
    "import": FEATURE_ICONS["action_import"],
    # Put a panel away without discarding anything. The thin cross is the glyph the
    # Composition preview's "✕ Close preview" already shows; it is kept apart from
    # "cancel" (❌), which abandons an edit, because closing the Songs editor keeps it.
    "close": "✕",
    # Creative Lab motif workflow (user 2026-11-20). One verb per musical action, shared by the
    # Missions, single-chord Motif and Span Motif rows so the same act looks the same in all three.
    # These replace the arrow glyphs that used to be typed into the labels ("Sequence Up ↑",
    # "Reverse Order ⇄"), a second, competing convention. Each glyph is the one the user chose;
    # several also appear elsewhere with a related meaning (⬆️/⬇️ Upload/Download, 🔄 Key Cycling,
    # 🥁 Meter, ✅ Save as user verified, 🎼 Songs, 🎸 Guitar) on other pages.
    "sequence_up": "⬆️",
    "sequence_down": "⬇️",
    "reverse": "🔄",
    "rhythm": "🥁",
    "build": "🧩",
    "apply_settings": "✅",
    "sheet_music": "🎼",
    "guitar_tab": "🎸",
}


def semantic_action_icon(action: str) -> str:
    """Icon for a button verb (``save``, ``delete``, ``preview`` ...). Empty for an unknown verb."""
    return ACTION_ICONS.get(str(action or "").strip().lower(), "")


def action_label(action: str, text: str) -> str:
    """``"<icon> <text>"`` when the verb has an icon, otherwise the text unchanged."""
    icon = semantic_action_icon(action)
    return f"{icon} {text}" if icon else str(text)


def _normalize_instrument_family(instrument: str) -> str:
    name = str(instrument or "").strip()
    if not name:
        return ""
    if name in INSTRUMENT_ICONS:
        return name
    low = name.lower()
    if "sax" in low:
        return "Saxophone"
    if "clarinet" in low:
        return "Clarinet"
    if "trombone" in low:
        return "Trombone"
    if "trumpet" in low or "flugel" in low or "cornet" in low:
        return "Trumpet"
    if "flute" in low or "piccolo" in low:
        return "Flute"
    # Before "bass": a bass drum is a drum.
    if "drum" in low or "percussion" in low:
        return "Drums"
    if "cello" in low:
        return "Cello"
    if "violin" in low or "viola" in low or "fiddle" in low:
        return "Violin"
    if "guitar" in low:
        return "Guitar"
    if "bass" in low:
        return "Bass"
    if "piano" in low or "keyboard" in low:
        return "Piano"
    if "voice" in low or "vocal" in low or "sing" in low:
        return "Voice"
    return name


def instrument_icon(instrument: str) -> str:
    """Canonical icon for an instrument family (presentation only)."""
    family = _normalize_instrument_family(instrument)
    if family in INSTRUMENT_ICONS:
        return INSTRUMENT_ICONS[family]
    return INSTRUMENT_ICONS["Other"]


def instrument_icon_or_neutral(instrument: str) -> str:
    """The instrument's own icon, or the neutral music glyph -- never another instrument's icon."""
    family = _normalize_instrument_family(instrument)
    if family in INSTRUMENT_ICONS and family != "Other":
        return INSTRUMENT_ICONS[family]
    return NEUTRAL_INSTRUMENT_ICON


def instrument_icon_text(instrument: str) -> str:
    """Plain-text icon for places that cannot draw markup (dropdown options, captions).

    SVG instruments (Clarinet, Trombone) fall back to the neutral glyph, not to a look-alike.
    """
    icon = instrument_icon_or_neutral(instrument)
    return NEUTRAL_INSTRUMENT_ICON if icon_is_markup(icon) else icon


# The clarinet has no emoji, and a dropdown cannot draw the SVG: a one-glyph font made from that SVG does
# (static/instrument_icons, same approach and glyph as the Song-Aware Coaching preview's sidebar).
# The note sign: where the font is missing or blocked, the browser draws a music note, never an empty box.
CLARINET_OPTION_GLYPH = chr(0x266A)


def instrument_option_label(instrument: object) -> str:
    """"🎷 Tenor Saxophone" for a dropdown: use as ``format_func`` in every instrument selector.

    Presentation only: the widget, session state and saved data keep the plain instrument name. "All
    instruments" style filters and empty values pass through; an instrument without an icon gets the
    neutral music glyph, never another instrument's.
    """
    text = str(instrument if instrument is not None else "")
    name = text.strip()
    if not name or name.lower().startswith("all "):
        return text
    family = _normalize_instrument_family(name)
    if family == "Clarinet":
        return f"{CLARINET_OPTION_GLYPH} {name}"
    icon = INSTRUMENT_ICONS["Other"] if family == "Other" else instrument_icon_text(name)
    return f"{icon} {name}"


CLARINET_TEXT_GLYPH = chr(0xE266)


def instrument_text_label(instrument: object) -> str:
    """"<icon> Name" for plain text outside dropdowns: the clarinet's own glyph, never a generic note."""
    name = str(instrument or "").strip()
    if not name:
        return ""
    if _normalize_instrument_family(name) == "Clarinet":
        return f"{CLARINET_TEXT_GLYPH} {name}"
    return instrument_option_label(name)


def render_instrument_option_font(st) -> None:
    """Make the clarinet glyph available to every dropdown (closed value, chips and the open list).

    The font holds that one glyph and is limited to its code point; all other text keeps the app's font.
    """
    import base64
    from pathlib import Path

    try:
        raw = (Path(__file__).resolve().parent / "static" / "instrument_icons" / "clarinet.ttf").read_bytes()
    except OSError:  # display only: the label still names the instrument
        return
    st.html(
        "<style>@font-face{font-family:MPCInstrumentIcons;src:url(data:font/ttf;base64,"
        + base64.b64encode(raw).decode("ascii")
        + ") format('truetype');unicode-range:U+266A,U+E266;}"
        # The same glyph at a private code point, for plain text OUTSIDE dropdowns (saved-project summaries,
        # project lists, captions): the app's own text face gains that one character, nothing else changes.
        + "@font-face{font-family:'Source Sans';src:url(data:font/ttf;base64," + base64.b64encode(raw).decode("ascii")
        + ") format('truetype');unicode-range:U+E266;}"
        + "@font-face{font-family:'Source Sans Pro';src:url(data:font/ttf;base64," + base64.b64encode(raw).decode("ascii")
        + ") format('truetype');unicode-range:U+E266;}"
        # The selected value is a text input and chips are tags: each needs the rule, and !important, because
        # Streamlit sets the font on those elements itself (the first version missed the closed value).
        "[data-testid='stSelectbox'] input,[data-testid='stSelectbox'] *,[data-testid='stMultiSelect'] *,"
        "[data-baseweb='popover'] *,[role='option'] *,ul[role='listbox'] *"
        "{font-family:MPCInstrumentIcons,'Source Sans','Source Sans Pro',sans-serif !important;}</style>"
    )


def icon_is_markup(icon: str) -> bool:
    """True when the icon value is trusted inline SVG/HTML markup."""
    return str(icon or "").lstrip().startswith("<")


# Song sources (where a song came from), one mapping for every surface: Catalog -> the purple pair of beamed
# eighth notes (U+1F3B5, not the Melody notes or the Songs page score), Custom -> the hand writing with a
# pencil, Composition -> the quill. Sources are not genres: a genre's logo never stands in for one.
SONG_SOURCE_ICONS: dict[str, str] = {
    "catalog": "🎵",
    "custom": FEATURE_ICONS["custom"],
    "composition": FEATURE_ICONS["composition"],
}


def song_source_key(source_type: str) -> str:
    """"catalog", "custom" or "composition" for any source label (unknown -> catalog)."""
    low = str(source_type or "").strip().lower()
    if "compos" in low:
        return "composition"
    if "custom" in low or "progression" in low:
        return "custom"
    return "catalog"


def song_source_icon(source_type: str) -> str:
    return SONG_SOURCE_ICONS[song_source_key(source_type)]


def format_icon_html(icon: str) -> str:
    """Render an icon for HTML badges: trusted SVG passes through; text is escaped."""
    raw = str(icon or "")
    if not raw:
        return ""
    if icon_is_markup(raw):
        return raw
    return _html.escape(raw)


def semantic_field_icon(field: str, *, instrument: str = "") -> str:
    key = str(field or "").strip()
    if key == "shape_key":
        return INSTRUMENT_ICONS["Guitar"]
    if key == "written_key":
        family = _normalize_instrument_family(instrument)
        if family and family in INSTRUMENT_ICONS and family != "Other":
            return INSTRUMENT_ICONS[family]
    return SEMANTIC_FIELD_ICONS.get(key, "")


# Jam styles with no genre world of their own (practice_studio.genre_visual_style falls back to the generic note,
# which is the Catalog source logo, never a style's).
_EXTRA_STYLE_LOGOS: tuple[tuple[str, str], ...] = (
    ("samba", "🪘"),  # long drum
    ("fusion", "⚡"),  # high voltage
    ("modal", "🌀"),  # cyclone: a vamp that circles
    ("lo-fi", "📻"),  # radio
    ("lofi", "📻"),
    ("lo fi", "📻"),
)


def style_logo(style: str) -> str:
    """The logo of a musical *style* (Latin, Jazz, Rock ...): the genre's own logo, the one the Songs page shows.

    A style is not a groove: "Latin" is a style (its logo), "Bossa nova" a Backing groove (``groove_logo``)."""
    raw = str(style or "").strip()
    if not raw:
        return ""
    low = raw.lower()
    for token, logo in _EXTRA_STYLE_LOGOS:
        if token in low:
            return logo
    try:
        from practice_studio import genre_visual_style

        logo = str(genre_visual_style(raw).get("emoji") or "")
    except Exception:
        logo = ""
    return "" if logo == SONG_SOURCE_ICONS["catalog"] else logo


def groove_logo(groove: str) -> str:
    """The logo of a Backing *groove* (Bossa nova, Jazz swing, Rock groove ...): practice_ui_labels.GROOVE_ICONS,
    read through the groove's canonical name ("bossa" -> "Bossa nova")."""
    raw = str(groove or "").strip()
    if not raw:
        return ""
    try:
        from practice_ui_labels import GROOVE_ICONS
    except Exception:
        return ""
    if raw in GROOVE_ICONS:
        return GROOVE_ICONS[raw]
    try:
        from songs.playback_defaults import normalize_groove_label

        name = normalize_groove_label(raw)
    except Exception:
        name = raw
    return GROOVE_ICONS.get(name, "")


# What a chart's key badge is, by what the chart is read as: the label decides the icon (user, 2026-11-26).
#   Shape key E        -> the guitar (capo Shape Mode: the shapes the guitarist fingers)
#   Written key F#     -> the instrument that reads it (saxophone, clarinet, trumpet ...)
#   Charts in E major  -> the chart icon
CHART_ICON = FEATURE_ICONS["chord_chart"]


def chart_mode_of(label: str = "", mode: str = "") -> str:
    """"shape", "written" or "charts" from a chart mode ("shape" / "written" / "concert") or, without one, a label."""
    m = str(mode or "").strip().lower()
    if m in {"shape", "written"}:
        return m
    low = str(label or "").strip().lower()
    if "shape" in low or "capo" in low:
        return "shape"
    if "written" in low:
        return "written"
    return "charts"


def chart_key_badge(mode: str = "", *, label: str = "", instrument: str = "") -> tuple[str, str]:
    """(icon, label) for a chart key badge: Shape key (guitar), Written key (the instrument), Charts in (chart)."""
    kind = chart_mode_of(label, mode)
    if kind == "shape":
        return INSTRUMENT_ICONS["Guitar"], "Shape key"
    if kind == "written":
        icon = semantic_field_icon("written_key", instrument=instrument) or SEMANTIC_FIELD_ICONS["written_key"]
        text = str(label or "").strip()
        return icon, (text if "written" in text.lower() else "Written key")
    return CHART_ICON, "Charts in"


# Studio page id → concept key (nav, headers, compact buttons).
PAGE_FEATURE_KEYS: dict[str, str] = {
    "home": "home",
    "practice": "practice",
    "picker": "songs",
    "backing": "backing",
    "custom": "custom",
    "composer": "composition",
    "creative": "creative",
    "multitrack": "multitrack",
    "analysis": "upload_analysis",
    "log": "practice_log",
    "jazz_pop_library": "jazz_pop_library",
    "education": "education",
}


def feature_icon(concept: str) -> str:
    return FEATURE_ICONS.get(str(concept or "").strip(), "")


def feature_label(concept: str, text: str) -> str:
    """Prefix a control/heading with its canonical icon."""
    icon = feature_icon(concept)
    label = str(text or "").strip()
    if not icon:
        return label
    if not label:
        return icon
    return f"{icon} {label}"


def page_feature_icon(page_id: str) -> str:
    concept = PAGE_FEATURE_KEYS.get(str(page_id or "").strip(), "")
    return feature_icon(concept) if concept else ""


def page_feature_label(page_id: str, text: str) -> str:
    icon = page_feature_icon(page_id)
    label = str(text or "").strip()
    if not icon:
        return label
    return f"{icon} {label}" if label else icon


__all__ = (
    "CHART_ICON",
    "CLARINET_ICON_SVG",
    "chart_key_badge",
    "chart_mode_of",
    "FEATURE_ICONS",
    "INSTRUMENT_ICONS",
    "SEMANTIC_FIELD_ICONS",
    "SONG_SOURCE_ICONS",
    "PAGE_FEATURE_KEYS",
    "feature_icon",
    "feature_label",
    "format_icon_html",
    "icon_is_markup",
    "instrument_icon",
    "groove_logo",
    "semantic_field_icon",
    "song_source_icon",
    "style_logo",
    "song_source_key",
    "page_feature_icon",
    "page_feature_label",
)

# AMI card actions share the studio Unicode icon family; labels stay visible.
AMI_ACTION_ICONS = {"prev": "⬅️", "next": "➡️", "all": FEATURE_ICONS["full_song_abc_sketch"],
                    "dismiss": FEATURE_ICONS["action_cancel"], "analysis": "↗️"}
