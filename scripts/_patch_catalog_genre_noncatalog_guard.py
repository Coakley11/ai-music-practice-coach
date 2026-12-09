# -*- coding: utf-8 -*-
"""Keep Custom and Composition picks out of the catalog lookup.

My record-first rewrite of ``catalog_genre`` looked the title up in the catalog
BEFORE considering the pick key's source. A Custom progression or a Composition
whose title collides with a catalog song therefore reported the catalog song's
genre, which stopped the Custom and Composition original-key guards from
firing. Four tests caught it:

  test_chart_song_key_resolver::test_custom_without_key_center_raises_domain_error
  test_chart_song_key_resolver::test_partial_without_key_or_pick_raises_domain_error
  test_composition_chart_original_key::test_custom_without_home_key_still_raises
  test_composition_chart_original_key::test_explicit_catalog_leave_still_uses_catalog_guard

Those four passed on Dev and failed with my fix, so they are mine. (Nine other
failures in the same files are pre-existing on Dev 11505e3f and are NOT
touched here - see the note in the commit.)

A non-catalog pick now returns its prefix immediately, exactly as before. Only
a catalog pick consults the record.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "song_identity_style.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

OLD = '''    rec = record or {}
    row = _catalog_row(str(title or rec.get("title") or ""))
    for source in (row, rec):'''

NEW = '''    pk = str(pick_key or "").strip()
    # A Custom progression or a Composition is NOT a catalog song, and its
    # title can collide with one. Looking such a pick up in the catalog made it
    # report the catalog song's genre, which stopped the Custom and Composition
    # original-key guards from firing. Those picks keep their prefix.
    if pk and song_source(pk) != "catalog":
        prefix = _clean(pk.split(PICK_KEY_SEP, 1)[0]) if PICK_KEY_SEP in pk else ""
        if prefix:
            return prefix

    rec = record or {}
    row = _catalog_row(str(title or rec.get("title") or ""))
    for source in (row, rec):'''

OLD_TAIL = '''    pk = str(pick_key or "").strip()
    if "\\x1f" in pk:
        genre = _clean(pk.split("\\x1f", 1)[0])
        if genre:
            return genre
    return ""'''

NEW_TAIL = '''    if PICK_KEY_SEP in pk:
        genre = _clean(pk.split(PICK_KEY_SEP, 1)[0])
        if genre:
            return genre
    return ""'''

# The separator is spelled out in several places in this module as a raw
# escape; give it a name once so neither this function nor a future reader has
# to re-derive it.
SEP_ANCHOR = '''def song_source(pick_key: str) -> str:'''
SEP_DECL = '''# The pick-key separator, spelled once. Canonical pick keys are
# ``genre<SEP>label`` - see song_catalog.catalog.format_pick_key.
PICK_KEY_SEP = "\\x1f"


def song_source(pick_key: str) -> str:'''

for name, old in (("body", OLD), ("tail", OLD_TAIL), ("sep anchor", SEP_ANCHOR)):
    if body.count(old) != 1:
        raise SystemExit(f"{name}: {body.count(old)} matches")
if "PICK_KEY_SEP" in body:
    raise SystemExit("PICK_KEY_SEP already defined")

body = body.replace(SEP_ANCHOR, SEP_DECL)
body = body.replace(OLD, NEW)
body = body.replace(OLD_TAIL, NEW_TAIL)

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
