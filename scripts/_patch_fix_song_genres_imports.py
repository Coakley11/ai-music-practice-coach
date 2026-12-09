# -*- coding: utf-8 -*-
"""Repair the song_genres imports my previous script misplaced.

_patch_stale_primary_genre_assertions.py inserted the import after "the last
line starting with import or from", which in five of these files is the opening
line of a PARENTHESISED import - so the new line landed inside the brackets and
broke collection with a SyntaxError. Five suites failed to collect at all,
which is a louder failure than the one I was fixing and exactly why the import
belongs on an existing song_catalog.catalog import rather than at a guessed
line number.

This removes the misplaced line and adds song_genres to the import that is
already there in each file.

Writes nothing until every anchor has matched exactly once.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STRAY = "from song_catalog.catalog import song_genres\n"

# path -> (existing import text, replacement with song_genres added)
FIXES: dict[str, tuple[str, str]] = {
    "tests/test_songs_search_query_semantics.py": (
        "from song_catalog.catalog import format_pick_key, load_song_catalog\n",
        "from song_catalog.catalog import format_pick_key, load_song_catalog, song_genres\n",
    ),
    "tests/test_browse_library_search.py": (
        "from song_catalog.catalog import (\n    format_pick_key,\n    load_song_catalog,\n    search_records,\n)\n",
        "from song_catalog.catalog import (\n    format_pick_key,\n    load_song_catalog,\n    search_records,\n    song_genres,\n)\n",
    ),
    "tests/test_qa22_37_catalog_browse.py": (
        "from song_catalog.catalog import _merge_records, format_pick_key\n",
        "from song_catalog.catalog import _merge_records, format_pick_key, song_genres\n",
    ),
    "tests/test_qa22_37_catalog_exclusions.py": (
        "from song_catalog.catalog import _merge_records, format_pick_key\n",
        "from song_catalog.catalog import _merge_records, format_pick_key, song_genres\n",
    ),
    "tests/test_qa_browse_empty_default.py": (
        "from song_catalog.catalog import _merge_records, format_pick_key\n",
        "from song_catalog.catalog import _merge_records, format_pick_key, song_genres\n",
    ),
}

plans = []
for path, (old_import, new_import) in FIXES.items():
    p = ROOT / path
    src = p.read_text(encoding="utf-8")
    eol = "\r\n" if "\r\n" in src else "\n"
    body = src.replace("\r\n", "\n")
    if body.count(STRAY) != 1:
        raise SystemExit(f"{path}: {body.count(STRAY)} stray import lines")
    stripped = body.replace(STRAY, "", 1)
    if stripped.count(old_import) != 1:
        raise SystemExit(f"{path}: {stripped.count(old_import)} matches for the existing import")
    plans.append((p, eol, stripped.replace(old_import, new_import, 1)))

for p, eol, body in plans:
    p.write_text(body.replace("\n", eol) if eol == "\r\n" else body, encoding="utf-8")
    print(f"  {p.name}: repaired")
print("done")
