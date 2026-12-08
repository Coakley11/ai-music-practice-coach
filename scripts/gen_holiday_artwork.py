"""Generate the Holiday / Christmas artwork from the owner-supplied sources.

The sources are the 1254x1254 originals supplied by the product owner. They are
~2 MB each - 4.6 MB together - and they are deliberately **NOT in this
repository**, because nothing at runtime ever opens them: only this script does,
and only when the artwork is regenerated. Keeping them out means the deployment
package does not carry 4.6 MB it never reads.

They are kept privately at::

    C:/Users/danie/Documents/ai-music-artwork-originals/
        christmas_songs_source.png   sha256 fb0724a1cfef26fb4489904f051f6a5f9...
        holiday_logo_source.png      sha256 3f60d431d5bdc0c908ecb0a2f7d3da844...

Point ``HOLIDAY_ARTWORK_SOURCE`` at that folder (or at any copy of it) to run
this script; see ``docs/HOLIDAY_ARTWORK_REGENERATION.md``. The originals are
also still in this branch's history, in commit b125f816, so they are
recoverable with ``git show`` even if the private copy is lost.

This script derives the runtime assets, which ARE committed alongside it:

  static/song_art/christmas.svg          Christmas songs: the supplied card art
  static/song_art/holiday.svg            every OTHER Holiday song: the supplied
                                         Holiday logo on the Holiday gradient
  static/artwork/holiday_logo_64.png     the Holiday genre pill icon
  static/artwork/christmas_songs_320.jpg the plain card's artwork, used when
                                         MUSIC_SONG_ART_CARDS=0 rolls the
                                         artistic cards back

Two artworks, not one, because a Holiday song is not necessarily a Christmas
song: a New Year or Thanksgiving song must not inherit Christmas imagery just
by being in the Holiday genre. ``song_artwork.song_artwork_key`` decides which.

Both SVGs follow the conventions the other artworks use, because
``song_card_art`` crops one file into several views with ``#svgView``:

  * viewBox "0 0 1600 1800", preserveAspectRatio "xMaxYMin slice";
  * y 0..640    is the hero band (Songs and Backing card headers);
  * y 660..1800 is the card-body background behind the panels.

So both place their subject inside the top band and let the Holiday gradient -
the one ``practice_studio.genre_visual_style("holiday")`` returns - fill the
rest, which keeps the card colours and the artwork in step.

Run:  HOLIDAY_ARTWORK_SOURCE=<folder with the two originals> \
      python scripts/gen_holiday_artwork.py
"""

from __future__ import annotations

import base64
import io
import os
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parent.parent

# Where the owner's originals live. The default is the private folder they were
# moved to when they were taken out of the deployment package; the in-repo path
# is still accepted so an older checkout, or a clone that restored them from
# history, keeps working unchanged.
_DEFAULT_SOURCES = (
    Path(r"C:/Users/danie/Documents/ai-music-artwork-originals"),
    ROOT / "static" / "artwork" / "source",
)


def _resolve_source() -> Path:
    env = os.environ.get("HOLIDAY_ARTWORK_SOURCE", "").strip()
    if env:
        return Path(env).expanduser()
    for candidate in _DEFAULT_SOURCES:
        if (candidate / "christmas_songs_source.png").exists():
            return candidate
    return _DEFAULT_SOURCES[0]


SOURCE = _resolve_source()
SONG_ART = ROOT / "static" / "song_art"
ARTWORK = ROOT / "static" / "artwork"

CARD_HERO_PX = 640     # Christmas photo embedded in christmas.svg
LOGO_ART_PX = 448      # Holiday logo embedded in holiday.svg
LOGO_COLORS = 128      # the logo is flat art: quantising cuts it ~7x
PILL_PX = 64           # genre pill icon
CARD_PX = 320          # rollback card background
# The source row shown at the TOP of the hero band. The supplied art carries a
# large "Christmas Songs" wordmark across its middle; framed on that, the card
# showed the word Christmas twice and the wordmark competed with the song
# title. The Jewish artwork - the agreed quality bar - has no competing text,
# so the band starts below the wordmark and shows the saxophone, holly, gift
# and lantern instead, leaving the song title the dominant text.
CHRISTMAS_TOP_SRC = 720
FADE = 140             # fade from the photograph into the gradient
SEAM = "#1d3987"       # the gradient's colour at y = PHOTO_BAND

# The Holiday gradient, shared by both artworks and by the card CSS.
BG_STOPS = (
    '<stop offset="0" stop-color="#0b2a6b"/>'
    '<stop offset=".40" stop-color="#1e3a8a"/>'
    '<stop offset=".75" stop-color="#7f1d1d"/>'
    '<stop offset="1" stop-color="#b91c1c"/>'
)
GLOW = (
    '<radialGradient id="glow" cx=".5" cy=".18" r=".75">'
    '<stop offset="0" stop-color="#fcd34d" stop-opacity=".20"/>'
    '<stop offset="1" stop-color="#fcd34d" stop-opacity="0"/></radialGradient>'
)


def _jpeg_data_uri(path: Path, px: int, quality: int = 82) -> str:
    im = Image.open(path).convert("RGB").resize((px, px), Image.LANCZOS)
    buf = io.BytesIO()
    im.save(buf, "JPEG", quality=quality, optimize=True, progressive=True)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def _png_data_uri(path: Path, px: int, colors: int) -> str:
    im = Image.open(path).convert("RGBA").resize((px, px), Image.LANCZOS)
    im = im.quantize(colors=colors, method=Image.FASTOCTREE)
    buf = io.BytesIO()
    im.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def build_christmas_svg() -> str:
    """The supplied Christmas card art, framed on the wordmark and saxophone.

    The source is square and the canvas is 1600x1800, so the photograph cannot
    fill the canvas without either repeating or cropping the wordmark away. It
    covers the hero band only and fades into the gradient below.
    """
    photo = _jpeg_data_uri(SOURCE / "christmas_songs_source.png", CARD_HERO_PX)
    k = 1600.0 / 1254.0                      # source scaled to the canvas width
    img_y = -(CHRISTMAS_TOP_SRC * k)         # slide the chosen row up to y = 0
    band = int(round(1600 + img_y))          # where the photograph runs out
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1600 1800" preserveAspectRatio="xMaxYMin slice">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2=".25" y2="1">{BG_STOPS}</linearGradient>
<linearGradient id="seam" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stop-color="{SEAM}" stop-opacity="0"/><stop offset="1" stop-color="{SEAM}" stop-opacity="1"/></linearGradient>
{GLOW}
<clipPath id="band"><rect x="0" y="0" width="1600" height="{band}"/></clipPath>
</defs>
<rect width="1600" height="1800" fill="url(#bg)"/>
<rect width="1600" height="1800" fill="url(#glow)"/>
<g clip-path="url(#band)">
<image x="0" y="{img_y:.0f}" width="1600" height="1600" xlink:href="{photo}"/>
<rect x="0" y="{band - FADE}" width="1600" height="{FADE}" fill="url(#seam)"/>
</g>
</svg>
"""


def build_holiday_svg() -> str:
    """Generic Holiday artwork: the supplied Holiday logo on the gradient.

    Worn by a Holiday song that is neither a Christmas song nor a Jewish song.
    The logo sits inside the hero band so every crop keeps it whole.
    """
    logo = _png_data_uri(SOURCE / "holiday_logo_source.png", LOGO_ART_PX, LOGO_COLORS)
    size, x, y = 520, 540, 60
    return f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1600 1800" preserveAspectRatio="xMaxYMin slice">
<defs>
<linearGradient id="bg" x1="0" y1="0" x2=".25" y2="1">{BG_STOPS}</linearGradient>
{GLOW}
</defs>
<rect width="1600" height="1800" fill="url(#bg)"/>
<rect width="1600" height="1800" fill="url(#glow)"/>
<image x="{x}" y="{y}" width="{size}" height="{size}" preserveAspectRatio="xMidYMid meet" xlink:href="{logo}"/>
</svg>
"""


def main() -> int:
    needed = ("christmas_songs_source.png", "holiday_logo_source.png")
    missing = [n for n in needed if not (SOURCE / n).exists()]
    if missing:
        print(f"MISSING SOURCE in {SOURCE}: {', '.join(missing)}")
        print("The originals are not in the repository on purpose - nothing at")
        print("runtime reads them. Set HOLIDAY_ARTWORK_SOURCE to the folder that")
        print("holds them, or recover them with:")
        print("  git show b125f816:static/artwork/source/christmas_songs_source.png > christmas_songs_source.png")
        print("  git show b125f816:static/artwork/source/holiday_logo_source.png > holiday_logo_source.png")
        print("See docs/HOLIDAY_ARTWORK_REGENERATION.md.")
        return 1
    print(f"sources: {SOURCE}")

    for name, svg in (("christmas.svg", build_christmas_svg()),
                      ("holiday.svg", build_holiday_svg())):
        out = SONG_ART / name
        out.write_text(svg, encoding="utf-8")
        print(f"wrote {out.relative_to(ROOT)}  {out.stat().st_size / 1024:.1f} KB")

    logo = Image.open(SOURCE / "holiday_logo_source.png").resize((PILL_PX, PILL_PX), Image.LANCZOS)
    logo_out = ARTWORK / f"holiday_logo_{PILL_PX}.png"
    logo.save(logo_out, "PNG", optimize=True)
    print(f"wrote {logo_out.relative_to(ROOT)}  {logo_out.stat().st_size / 1024:.1f} KB")

    # The rollback card (MUSIC_SONG_ART_CARDS=0) has no SVG frame; it paints the
    # artwork as a CSS background from a base64 data URI, so it needs a raster.
    card = Image.open(SOURCE / "christmas_songs_source.png").convert("RGB").resize((CARD_PX, CARD_PX), Image.LANCZOS)
    card_out = ARTWORK / f"christmas_songs_{CARD_PX}.jpg"
    card.save(card_out, "JPEG", quality=82, optimize=True, progressive=True)
    print(f"wrote {card_out.relative_to(ROOT)}  {card_out.stat().st_size / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
