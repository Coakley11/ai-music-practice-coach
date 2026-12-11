# -*- coding: utf-8 -*-
"""Prefer the supplied record over the title-only catalog lookup.

``_catalog_row(title)`` searches the library by TITLE alone, and three titles
are held by two different songs: All of Me (Jazz Standard / John Legend), All
the Things You Are (Jazz Standard / Jerome Kern) and Autumn Leaves (Jazz
Standard / Eric Clapton). So for the Jazz Standard's record my record-first
rewrite consulted the row it found first - John Legend's - and reported **Pop**
for a **Jazz** song. Caught by
test_the_card_genre_agrees_with_the_songs_page_rule.

The caller's ``record`` is authoritative: it IS the song, artist and all. The
title lookup is only a fallback for callers that pass a title and no record, so
the two swap order.

Known remaining limitation, not introduced here and deliberately not widened:
with no record and only a title, ``_catalog_row`` can still return the wrong
one of two same-titled songs. Making it artist-aware is a change to a
Backing-owned helper and belongs in its own piece of work.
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

NEW = '''    rec = record or {}
    # The record wins over the title lookup: _catalog_row searches by title
    # alone, and All of Me, All the Things You Are and Autumn Leaves are each
    # two different songs with different genres.
    row = _catalog_row(str(title or rec.get("title") or "")) if not rec else {}
    for source in (rec, row):'''

if body.count(OLD) != 1:
    raise SystemExit(f"anchor: {body.count(OLD)} matches")

body = body.replace(OLD, NEW)
TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
