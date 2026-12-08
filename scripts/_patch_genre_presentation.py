# -*- coding: utf-8 -*-
"""Genre presentation: a Reggae palette, and the Soul pill reading Soul/R&B.

Two separate things, both presentation only - no record's genre membership
changes and no genre KEY is renamed.

1. Reggae gets its own palette in ``genre_visual_style`` and its own card
   treatment in ``song_card_header._STYLE``. Without them the genre renders
   through the generic slate fallback with a plain note emoji, which is what
   every unknown genre gets.

2. The owner asked for the Soul pill to read "Soul/R&B" while the genre key
   stays "Soul". It cannot be done by changing the palette's ``label``:
   ``song_card_header._STYLE`` is keyed on exactly that string, so "Soul"
   would stop matching and every soul card would fall back to neutral. Nor by
   renaming the genre, which would rewrite 11 records' memberships and any
   saved filter. So a display-name map is added and used by the two label
   helpers only.

Writes nothing until every anchor has matched.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

PS = ROOT / "practice_studio.py"
SCH = ROOT / "song_card_header.py"

ps_src = PS.read_text(encoding="utf-8")
PS_EOL = "\r\n" if "\r\n" in ps_src else "\n"
ps = ps_src.replace("\r\n", "\n")

sch_src = SCH.read_text(encoding="utf-8")
SCH_EOL = "\r\n" if "\r\n" in sch_src else "\n"
sch = sch_src.replace("\r\n", "\n")

if "reggae" in ps or "genre_display_name" in ps:
    raise SystemExit("practice_studio already patched")
if '"Reggae"' in sch:
    raise SystemExit("song_card_header already patched")

# ---------------------------------------------------------------- 1. palette
P1_OLD = '''        "latin": (
            "Latin",
            "\U0001f483",
            "linear-gradient(145deg, #7f1d1d 0%, #c2410c 45%, #b45309 100%)",
            "#c2410c",
            "#ffedd5",
            "#9a3412",
        ),
    }'''
P1_NEW = '''        "latin": (
            "Latin",
            "\U0001f483",
            "linear-gradient(145deg, #7f1d1d 0%, #c2410c 45%, #b45309 100%)",
            "#c2410c",
            "#ffedd5",
            "#9a3412",
        ),
        "reggae": (
            "Reggae",
            "\U0001f33f",
            "linear-gradient(145deg, #14532d 0%, #ca8a04 55%, #991b1b 100%)",
            "#15803d",
            "#dcfce7",
            "#14532d",
        ),
    }'''

# ------------------------------------------------- 2. display-name override
P2_OLD = '''def genre_filter_label(genre: str) -> str:
    """Button label with canonical genre emoji + name (Songs filter pills)."""
    style = genre_visual_style(genre)
    emoji = str(style.get("emoji") or "\U0001f3b5").strip()
    name = str(genre or style.get("label") or "Song").strip()
    if emoji and not name.startswith(emoji):
        return f"{emoji} {name}"
    return name'''
P2_NEW = '''# Owner-facing name for a genre whose KEY must not change. The key is what
# records store, what filters persist and - via genre_visual_style()["label"] -
# what song_card_header._STYLE is keyed on, so renaming it is not an option.
# This map is presentation only, read by the two label helpers below.
_GENRE_DISPLAY_NAMES = {
    "Soul": "Soul/R&B",
}


def genre_display_name(genre: str) -> str:
    """What the owner should read for a genre key ('Soul' -> 'Soul/R&B')."""
    raw = str(genre or "").strip()
    return _GENRE_DISPLAY_NAMES.get(raw, raw)


def genre_filter_label(genre: str) -> str:
    """Button label with canonical genre emoji + name (Songs filter pills)."""
    style = genre_visual_style(genre)
    emoji = str(style.get("emoji") or "\U0001f3b5").strip()
    name = (genre_display_name(genre) or str(style.get("label") or "Song")).strip()
    if emoji and not name.startswith(emoji):
        return f"{emoji} {name}"
    return name'''

P3_OLD = '''    if genre_logo_data_uri(genre):
        style = genre_visual_style(genre)
        return str(genre or style.get("label") or "Song").strip()
    return genre_filter_label(genre)'''
P3_NEW = '''    if genre_logo_data_uri(genre):
        style = genre_visual_style(genre)
        return (genre_display_name(genre) or str(style.get("label") or "Song")).strip()
    return genre_filter_label(genre)'''

# ---------------------------------------- 3. Reggae in the pill CSS default
P4_OLD = '''            "Country",
            "Bossa",
            "Latin",
        )
    )'''
P4_NEW = '''            "Country",
            "Bossa",
            "Latin",
            "Reggae",
        )
    )'''

for name, old in (("palette", P1_OLD), ("filter label", P2_OLD),
                  ("pill label", P3_OLD), ("pill css default", P4_OLD)):
    if ps.count(old) != 1:
        raise SystemExit(f"practice_studio {name}: {ps.count(old)} matches")

# ------------------------------------------------- 4. Reggae card treatment
S1_OLD = '''    "Latin": ("rgba(234,88,12,0.5)", "rgba(185,28,28,0.35)", "#fed7aa", "bars", "bars"),'''
S1_NEW = '''    "Latin": ("rgba(234,88,12,0.5)", "rgba(185,28,28,0.35)", "#fed7aa", "bars", "bars"),
    "Reggae": ("rgba(21,128,61,0.55)", "rgba(202,138,4,0.3)", "#bbf7d0", "guitar", "wave"),'''
if sch.count(S1_OLD) != 1:
    raise SystemExit(f"song_card_header: {sch.count(S1_OLD)} matches")

ps = ps.replace(P1_OLD, P1_NEW).replace(P2_OLD, P2_NEW)
ps = ps.replace(P3_OLD, P3_NEW).replace(P4_OLD, P4_NEW)
sch = sch.replace(S1_OLD, S1_NEW)

PS.write_text(ps.replace("\n", PS_EOL) if PS_EOL == "\r\n" else ps, encoding="utf-8")
SCH.write_text(sch.replace("\n", SCH_EOL) if SCH_EOL == "\r\n" else sch, encoding="utf-8")
print("patched practice_studio.py and song_card_header.py")
