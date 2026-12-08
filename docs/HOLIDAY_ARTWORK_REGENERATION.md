# Regenerating the Holiday and Christmas artwork

The product owner supplied two original images, created in ChatGPT. They are
1254x1254 PNGs, ~2 MB each (4.6 MB together).

**They are deliberately not in this repository.** Nothing in the running app
ever opens them — only `scripts/gen_holiday_artwork.py` does, and only when the
artwork is regenerated. Shipping them would have put 4.6 MB into every clone and
every Streamlit Community Cloud deployment for no runtime benefit.

## Where the originals are

Kept privately, outside the repository:

```
C:/Users/danie/Documents/ai-music-artwork-originals/
    christmas_songs_source.png   2,494,095 bytes
    holiday_logo_source.png      2,100,081 bytes
```

| File | SHA-256 |
|---|---|
| `christmas_songs_source.png` | `fb0724a1cfef26fb4489904f051f6a5f99999292e5ac9205c6ce98407081f05f` |
| `holiday_logo_source.png` | `3f60d431d5bdc0c908ecb0a2f7d3da8443b4e81250c9e7338aa6413dd37df431` |

They are **also still in this branch's git history**, in commit `b125f816`,
which added them. So even if the private copy is lost they are recoverable:

```bash
git show b125f816:static/artwork/source/christmas_songs_source.png > christmas_songs_source.png
git show b125f816:static/artwork/source/holiday_logo_source.png  > holiday_logo_source.png
```

Verify a recovered file against the table above before regenerating from it.

## The runtime assets (these ARE committed)

| File | Size | Used by |
|---|---:|---|
| `static/song_art/christmas.svg` | 155.9 KB | Christmas Songs cards and Christmas Backing cards |
| `static/song_art/holiday.svg` | 48.8 KB | any future non-Christmas Holiday song |
| `static/artwork/holiday_logo_64.png` | 10.5 KB | the Holiday genre selector pill |
| `static/artwork/christmas_songs_320.jpg` | 36.6 KB | the plain card, when `MUSIC_SONG_ART_CARDS=0` rolls the artistic cards back |

Total runtime cost: **251.8 KB**, against 4.6 MB of originals.

These four files are what the app loads. Removing the originals cannot change
the artwork, its quality or its performance, because the derivation already
happened and its output is what is committed.

## How to regenerate

Needs Pillow.

```bash
HOLIDAY_ARTWORK_SOURCE=C:/Users/danie/Documents/ai-music-artwork-originals \
  python scripts/gen_holiday_artwork.py
```

The script finds that folder by default, so the variable is only needed when the
originals are somewhere else. It prints the folder it used and the size of each
file it writes, and exits 1 with recovery instructions if the sources are absent.

Regenerating is byte-deterministic for a given Pillow version: the same sources
and the same constants produce the same outputs. If the committed assets change
after a run you did not intend to change anything in, suspect a different Pillow
version before suspecting the sources.

## The choices baked into the constants

Changing these changes how the cards look, so they are worth understanding
before touching them.

- `CHRISTMAS_TOP_SRC = 720` — the hero band starts at source row 720, *below*
  the "Christmas Songs" wordmark in the supplied art. Framed higher, the card
  showed the word "Christmas" twice and the wordmark competed with the song
  title. The Jewish artwork, which is the agreed quality bar, has no competing
  text. This is the single most important constant.
- `LOGO_COLORS = 128` — quantizing the pill logo to 128 colours took it from
  205 KB to 29.5 KB with no visible loss at 64 px.
- The card raster is JPEG, not PNG: 214 KB to 37 KB for a photographic image.
- `CARD_HERO_PX = 640`, `PILL_PX = 64`, `CARD_PX = 320` — the display sizes.
  Larger buys nothing: the pill renders at 1.2 rem and the hero band at 640 px.

Sizes matter here beyond tidiness. The artwork is delivered as base64 data URIs
rather than `/app/static/...` URLs, because Streamlit Community Cloud does not
reliably serve the static route (documented in `app_ui._brand_emblem_data_uri`),
and base64 inflates bytes by 4/3. `tests/test_holiday_genre_and_artwork.py`
pins the runtime assets' sizes so a careless regeneration cannot quietly make
the per-render payload heavier.
