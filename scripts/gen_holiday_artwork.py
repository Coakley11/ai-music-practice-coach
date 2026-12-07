"""Generate the Holiday / Christmas artwork from the owner-supplied sources.

The sources in ``static/artwork/source/`` are the 1254x1254 originals supplied
by the product owner (created in ChatGPT). They are far too heavy to ship as-is
- 2.0 MB and 2.4 MB - so this script produces the runtime assets, which are
committed alongside it:

  static/song_art/holiday.svg            the song artwork, in the product's own
                                         1600x1800 card frame (see jewish.svg)
  static/artwork/holiday_logo_64.png     the Holiday genre pill icon
  static/artwork/christmas_songs_320.jpg the plain card's artwork, used when
                                         MUSIC_SONG_ART_CARDS=0 rolls the
                                         artistic cards back

``holiday.svg`` follows the conventions the other 29 artworks use, because
``song_card_art`` crops one file into several views with ``#svgView``:

  * viewBox "0 0 1600 1800", preserveAspectRatio "xMaxYMin slice";
  * y 0..640   is the hero band (Songs and Backing card headers);
  * y 660..1800 is the card-body background behind the panels.

The supplied Christmas image is square, so it cannot fill a 1600x1800 canvas
without either repeating or cropping away the wordmark. It is therefore placed
across the hero band only, framed on "Christmas Songs" and the saxophone, and
faded into a Holiday gradient that fills the rest - the same gradient
``practice_studio.genre_visual_style("holiday")`` returns, so the artwork and
the card colours match.

Run:  python scripts/gen_holiday_artwork.py
"""

from __future__ import annotations

import base64
import io
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent
SOURCE = ROOT / "static" / "artwork" / "source"
SONG_ART = ROOT / "static" / "song_art"
ARTWORK = ROOT / "static" / "artwork"

HERO_PX = 640          # raster width embedded in the SVG
PILL_PX = 64           # genre pill icon
CARD_PX = 320          # rollback card background
PHOTO_BAND = 700       # canvas height the photograph covers
FADE = 150             # height of the fade from photo into the gradient
# The gradient colour at y = PHOTO_BAND, so the fade lands on the background.
SEAM = "#1d3987"


def _jpeg_data_uri(path: Path, px: int, quality: int = 82) -> str:
    im = Image.open(path).convert("RGB").resize((px, px), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build_holiday_svg() -> str:
    photo = _jpeg_data_uri(SOURCE / "christmas_songs_source.png", HERO_PX)
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1600 1800" preserveAspectRatio="xMaxYMin slice">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2=".25" y2="1"><stop offset="0" stop-color="#0b2a6b"/><stop offset=".40" stop-color="#1e3a8a"/><stop offset=".75" stop-color="#7f1d1d"/><stop offset="1" stop-color="#b91c1c"/></linearGradient>
<linearGradient id="seam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{SEAM}" stop-opacity="0"/><stop offset="1" stop-color="{SEAM}" stop-opacity="1"/></linearGradient>
<radialGradient id="glow" cx=".5" cy=".18" r=".75"><stop offset="0" stop-color="#fcd34d" stop-opacity=".20"/><stop offset="1" stop-color="#fcd34d" stop-opacity="0"/></radialGradient>
<clipPath id="band"><rect x="0" y="0" width="1600" height="{PHOTO_BAND}"/></clipPath>
</defs>
<rect width="1600" height="1800" fill="url(#bg)"/>
<rect width="1600" height="1800" fill="url(#glow)"/>
<g clip-path="url(#band)">
<image x="0" y="0" width="1600" height="{PHOTO_BAND}" preserveAspectRatio="xMidYMid slice" xlink:href="{photo}"/>
<rect x="0" y="{PHOTO_BAND - FADE}" width="1600" height="{FADE}" fill="url(#seam)"/>
</g>
</svg>
"""


def main() -> int:
    missing = [p.name for p in (SOURCE / "christmas_songs_source.png", SOURCE / "holiday_logo_source.png") if not p.exists()]
    if missing:
        print("MISSING SOURCE:", ", ".join(missing))
        return 1

    svg = build_holiday_svg()
    out = SONG_ART / "holiday.svg"
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out.relative_to(ROOT)}  {out.stat().st_size / 1024:.1f} KB")

    logo = Image.open(SOURCE / "holiday_logo_source.png").resize((PILL_PX, PILL_PX), Image.LANCZOS)
    logo_out = ARTWORK / f"holiday_logo_{PILL_PX}.png"
    logo.save(logo_out, "PNG", optimize=True)
    print(f"wrote {logo_out.relative_to(ROOT)}  {logo_out.stat().st_size / 1024:.1f} KB")

    # The rollback card (MUSIC_SONG_ART_CARDS=0) has no SVG frame; it paints the
    # artwork as a CSS background from a base64 data URI, so it needs a small raster.
    card = Image.open(SOURCE / "christmas_songs_source.png").convert("RGB").resize((CARD_PX, CARD_PX), Image.LANCZOS)
    card_out = ARTWORK / f"christmas_songs_{CARD_PX}.jpg"
    card.save(card_out, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"wrote {card_out.relative_to(ROOT)}  {card_out.stat().st_size / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
