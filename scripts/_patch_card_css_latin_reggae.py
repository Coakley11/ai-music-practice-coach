# -*- coding: utf-8 -*-
"""Add the Latin and Reggae card worlds to song_card_art.css.

Found by the matched regression run: ``test_every_catalog_genre_has_lower_body
_artwork_css`` asserts that every genre in ``song_card_art.GENRES`` resolves
custom properties through ``_family_vars``, and latin/reggae returned ''. The
SVGs alone were not enough - each genre world also needs a ``.g-<genre>`` block
in three separate regions of the stylesheet: the main custom-property block,
the corner-ornament/divider block, and the level-tile palette.

Written as a file rather than a heredoc on purpose: the CSS content contains
escaped unicode (``\\273B``) and a heredoc collapses the double backslash, which
silently turned an anchor into an octal escape on the first attempt.

Writes nothing until all three anchors have matched exactly once.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_card_art.css"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

if ".g-latin{" in body or ".g-reggae{" in body:
    raise SystemExit("already patched")

# --- Region A: the main custom-property worlds, after the Holiday world. -----
A_ANCHOR = (
    ".g-holiday .sc-logo{border-radius:50%;border-color:#fcd34d;"
    "box-shadow:0 0 0 3px #0b2a6b,0 0 0 6px #b91c1c,0 0 24px rgba(252,211,77,.55)}\n"
)
A_ADD = """
/* Latin: the Latin repertoire world. Terracotta, burnt orange and amber, matching
   practice_studio.genre_visual_style("latin") and static/song_art/latin.svg. */
.g-latin{--accent:#fb923c;--accent-ink:#3b0a0a;--accent2:#fde68a;--logo-bg:linear-gradient(145deg,#7f1d1d,#c2410c 45%,#b45309);--title:'Playfair Display',serif;--title-weight:800;--title-size:56px;--title-ink:#fff7ed;--radius:30px;--frame:5px solid #c2410c;--panel:rgba(59,10,10,.86);--panel-line:rgba(251,146,60,.6);--key:'Playfair Display',serif;--key-size:34px;--scrim:rgba(55,10,6,.72);
  --k-bg:linear-gradient(180deg,#7f1d1d,#9a3412);--k-border:3px solid #fb923c;--k-radius:26px;--kp-bg:linear-gradient(180deg,#c2410c,#b45309);
  --chip-bg:rgba(90,22,10,.92);--chip-line:#fb923c;--tile-radius:22px;--play-bg:linear-gradient(120deg,#fde68a,#c2410c);--play-ink:#3b0a0a;--accent-text:#fed7aa}
.g-latin .sc-logo{border-radius:50%;border-color:#fde68a;box-shadow:0 0 0 3px #7f1d1d,0 0 0 6px #b45309,0 0 24px rgba(251,146,60,.5)}

/* Reggae: the Reggae repertoire world. Green, gold and red, matching
   practice_studio.genre_visual_style("reggae") and static/song_art/reggae.svg. */
.g-reggae{--accent:#facc15;--accent-ink:#06281a;--accent2:#bbf7d0;--logo-bg:linear-gradient(145deg,#14532d,#ca8a04 55%,#991b1b);--title:'Anton',sans-serif;--title-weight:400;--title-size:58px;--title-ink:#fef9c3;--radius:18px;--frame:5px solid #15803d;--panel:rgba(6,40,26,.86);--panel-line:rgba(250,204,21,.6);--key:'Anton',sans-serif;--key-weight:400;--key-size:38px;--scrim:rgba(5,32,20,.72);
  --k-bg:linear-gradient(180deg,#14532d,#166534);--k-border:3px solid #facc15;--k-radius:16px;--kp-bg:linear-gradient(180deg,#991b1b,#b91c1c);
  --chip-bg:rgba(6,40,26,.92);--chip-line:#facc15;--tile-radius:16px;--play-bg:linear-gradient(120deg,#facc15,#15803d);--play-ink:#06281a;--accent-text:#bbf7d0}
.g-reggae .sc-logo{border-radius:50%;border-color:#facc15;box-shadow:0 0 0 3px #14532d,0 0 0 6px #991b1b,0 0 24px rgba(250,204,21,.5)}
"""

# --- Region B: corner ornament + divider. Anchor avoids the escaped unicode. --
B_ANCHOR = ";--cn-ink:#fde68a;--line:1.5px solid #ca8a04}\n"
B_ADD = (
    '.g-latin{--cn:"\\273B";--cn-ink:#fed7aa;--line:2px solid rgba(251,146,60,.7)}\n'
    '.g-reggae{--cn:"\\2748";--cn-ink:#bbf7d0;--cn-size:28px;--line:3px solid #facc15}\n'
)

# --- Region C: the practice-level tile palette. ------------------------------
C_ANCHOR = ".g-holiday{--t1:#0b2a6b;--t2:#1e3a8a;--t3:#7f1d1d;--t4:#b91c1c}\n"
C_ADD = (
    ".g-latin{--t1:#7f1d1d;--t2:#9a3412;--t3:#b45309;--t4:#fde68a;--k4:#3b0a0a}\n"
    ".g-reggae{--t1:#14532d;--t2:#166534;--t3:#991b1b;--t4:#facc15;--k4:#06281a}\n"
)

for name, anchor in (("A main vars", A_ANCHOR), ("B ornament", B_ANCHOR), ("C tiles", C_ANCHOR)):
    if body.count(anchor) != 1:
        raise SystemExit(f"{name}: {body.count(anchor)} matches")

body = body.replace(A_ANCHOR, A_ANCHOR + A_ADD)
body = body.replace(B_ANCHOR, B_ANCHOR + B_ADD)
body = body.replace(C_ANCHOR, C_ANCHOR + C_ADD)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
