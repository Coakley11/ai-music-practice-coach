# -*- coding: utf-8 -*-
"""Restore the Advanced Outro that the correction patch dropped.

Caught by test_three_levels_with_matching_shapes: when I rewrote Sway and
One Love I left the Outro out of the Advanced dict only, so an Advanced player
got four sections where Beginner and Intermediate got five. The bar-count
guard is exactly the test that should have caught that, and did.

Also loosens one assertion of my own that was too literal: No Woman No Cry
states its provenance as "**Sourced and high confidence:**", so an assertion
looking for the exact string "**Sourced:**" failed on a record that is more
strongly sourced, not less.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CURATED = "song_catalog/curated_songs.py"
I = "tests/test_catalog_expansion_batch_i_reggae_rock.py"

EDITS: list[tuple[str, str, str]] = [
    (
        CURATED,
        '                      "Cmaj9", "C6", "Fmaj9", "F6", "A7b9", "Bbmaj9", "A7b13", "A7#9",\n'
        '                  ],\n'
        '              },',
        '                      "Cmaj9", "C6", "Fmaj9", "F6", "A7b9", "Bbmaj9", "A7b13", "A7#9",\n'
        '                  ],\n'
        '                  "Outro": ["A7b9", "A7b13", "Dm9", "Dm6"],\n'
        '              },',
    ),
    (
        CURATED,
        '                      "Bb6", "Gm9", "Ebmaj9", "Bb6", "Gm11", "Ebmaj9", "Bb6", "Gm9",\n'
        '                  ],\n'
        '              },',
        '                      "Bb6", "Gm9", "Ebmaj9", "Bb6", "Gm11", "Ebmaj9", "Bb6", "Gm9",\n'
        '                  ],\n'
        '                  "Outro": ["Bb6", "Ebmaj9", "F13", "Bb6"],\n'
        '              },',
    ),
    (
        I,
        '            assert "**Sourced:**" in notes, title',
        '            # "**Sourced and high confidence:**" counts too - that record is\n'
        '            # more strongly sourced, not less.\n'
        '            assert "**Sourced" in notes, title',
    ),
]


def main() -> None:
    bodies: dict[str, list] = {}
    for path, old, _new in EDITS:
        if path not in bodies:
            src = (ROOT / path).read_text(encoding="utf-8")
            bodies[path] = [ROOT / path,
                            "\r\n" if "\r\n" in src else "\n",
                            src.replace("\r\n", "\n")]
        if bodies[path][2].count(old) != 1:
            raise SystemExit(
                f"{path}: {bodies[path][2].count(old)} matches for {old[:70]!r}")
    for path, old, new in EDITS:
        bodies[path][2] = bodies[path][2].replace(old, new)
    for path, (p, eol, body) in bodies.items():
        p.write_text(body.replace("\n", eol) if eol == "\r\n" else body, encoding="utf-8")
        print(f"  {path}: written")
    print("done")


if __name__ == "__main__":
    main()
