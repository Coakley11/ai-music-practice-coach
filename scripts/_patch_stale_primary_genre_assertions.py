# -*- coding: utf-8 -*-
"""Twelve assertions that encode the pre-multi-genre model.

The matched regression run reported 14 regressions. Two were real defects of
mine - Blue Monk's Beginner minor iv turning major, and the missing Latin and
Reggae card CSS - and are fixed separately. The other twelve share ONE cause:

    the test builds its expected set from  record["genre"]      (PRIMARY genre)
    while the app filters on               song_genres(record)  (MEMBERSHIP)

Those two were indistinguishable before this expansion. The only songs with a
second genre were the Christmas ones, whose secondary genre is Holiday, so
filtering by "Jazz" happened to return only songs whose primary genre was Jazz
too, and the shortcut held by accident. This expansion adds songs whose
SECONDARY genre is Jazz while the primary is Funk, Soul or Latin - Chameleon,
Cantaloupe Island, Pick Up the Pieces, Smooth Operator, Besame Mucho, Sway - so
the shortcut now gives the wrong answer and the app gives the right one.

The behaviour was checked independently before any of these were touched: all
66 genre pairs OR-filter without duplicating a row, and every row returned for
a genre genuinely carries that genre (scripts/_report_expansion_dei.py). So the
expectations are stale, not the feature.

Each edit switches the expectation to membership and leaves a note saying why,
rather than loosening the assertion to make it pass. ``format_pick_key`` calls
are deliberately NOT touched: a pick key is identity and is built from the
primary genre by design.

Writes nothing until every anchor has matched exactly once.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EDITS: list[tuple[str, str, str]] = [
    # --- tests/test_browse_library_search.py --------------------------------
    (
        "tests/test_browse_library_search.py",
        '        self.assertLessEqual(len(pop_only), len(unfiltered))\n'
        '        self.assertTrue(all(r.get("genre") == "Pop" for r in pop_only))',
        '        self.assertLessEqual(len(pop_only), len(unfiltered))\n'
        '        # Membership, not primary genre: September is Funk+Soul+Pop and Rude\n'
        '        # is Reggae+Pop, so a Pop filter returns rows whose PRIMARY genre is\n'
        '        # not Pop. That is the multi-genre architecture working.\n'
        '        self.assertTrue(all("Pop" in song_genres(r) for r in pop_only))',
    ),
    (
        "tests/test_browse_library_search.py",
        '        rows = search_records(_RECORDS, "", genres=["Jazz"])\n'
        '        self.assertTrue(rows)\n'
        '        self.assertTrue(all(r.get("genre") == "Jazz" for r in rows))',
        '        rows = search_records(_RECORDS, "", genres=["Jazz"])\n'
        '        self.assertTrue(rows)\n'
        '        # Membership: Chameleon is Funk+Jazz, Besame Mucho is Latin+Jazz.\n'
        '        self.assertTrue(all("Jazz" in song_genres(r) for r in rows))',
    ),
    # --- tests/test_catalog_continuation_regressions.py ---------------------
    (
        "tests/test_catalog_continuation_regressions.py",
        "{pick(r) for r in records if r['genre'] in ('Jazz','Rock')}",
        "{pick(r) for r in records if {'Jazz','Rock'} & set(song_genres(r))}",
    ),
    # --- tests/test_qa22_37_catalog_browse.py -------------------------------
    (
        "tests/test_qa22_37_catalog_browse.py",
        '        rows = compose_browse_results(RECORDS, genres=["Blues"])\n'
        '        self.assertTrue(rows)\n'
        '        self.assertTrue(all(r["genre"] == "Blues" for r in rows))',
        '        rows = compose_browse_results(RECORDS, genres=["Blues"])\n'
        '        self.assertTrue(rows)\n'
        '        # Membership: the nine jazz blues are Jazz+Blues, so a Blues filter\n'
        '        # returns rows whose primary genre is Jazz.\n'
        '        self.assertTrue(all("Blues" in song_genres(r) for r in rows))',
    ),
    # --- tests/test_songs_search_query_semantics.py -------------------------
    (
        "tests/test_songs_search_query_semantics.py",
        '        rows = self.result(genres=["Jazz"])\n'
        '        self.assertTrue(rows)\n'
        '        self.assertTrue(all(row["genre"] == "Jazz" for row in rows))',
        '        rows = self.result(genres=["Jazz"])\n'
        '        self.assertTrue(rows)\n'
        '        # Membership, not primary genre.\n'
        '        self.assertTrue(all("Jazz" in song_genres(row) for row in rows))',
    ),
    (
        "tests/test_songs_search_query_semantics.py",
        '        rows = self.result(genres=["Jazz", "Rock"])\n'
        '        self.assertEqual({row["genre"] for row in rows}, {"Jazz", "Rock"})',
        '        rows = self.result(genres=["Jazz", "Rock"])\n'
        '        # Every row carries at least one of the two; the set of PRIMARY\n'
        '        # genres is wider than {Jazz, Rock} now that songs join a second\n'
        '        # genre (Chameleon is Funk+Jazz).\n'
        '        self.assertTrue(rows)\n'
        '        for row in rows:\n'
        '            self.assertTrue({"Jazz", "Rock"} & set(song_genres(row)),\n'
        '                            f"{row[\'title\']} has {song_genres(row)}")',
    ),
    # --- tests/test_qa_browse_empty_default.py ------------------------------
    (
        "tests/test_qa_browse_empty_default.py",
        'JAZZ = {_pk(r) for r in RECORDS if r["genre"] == GENRE}',
        '# Membership, not primary genre: a Jazz filter also returns Chameleon\n'
        '# (Funk+Jazz) and Besame Mucho (Latin+Jazz). The pick key itself still\n'
        '# uses the primary genre, which is why _pk is unchanged.\n'
        'JAZZ = {_pk(r) for r in RECORDS if GENRE in song_genres(r)}',
    ),
    # --- tests/test_qa22_37_catalog_exclusions.py ---------------------------
    (
        "tests/test_qa22_37_catalog_exclusions.py",
        '        jazz = {_pk(r) for r in RECORDS if r["genre"] == "Jazz"}',
        '        # Membership, not primary genre (Chameleon is Funk+Jazz).\n'
        '        jazz = {_pk(r) for r in RECORDS if "Jazz" in song_genres(r)}',
    ),
    (
        "tests/test_qa22_37_catalog_exclusions.py",
        '        self.assertEqual(len(_browse(self.state)), len([r for r in RECORDS if r["genre"] == "Jazz"]))',
        '        self.assertEqual(len(_browse(self.state)),\n'
        '                         len([r for r in RECORDS if "Jazz" in song_genres(r)]))',
    ),
]

# Each of these files needs song_genres in scope.
IMPORT_LINE = "from song_catalog.catalog import song_genres"
NEEDS_IMPORT = [
    "tests/test_browse_library_search.py",
    "tests/test_catalog_continuation_regressions.py",
    "tests/test_qa22_37_catalog_browse.py",
    "tests/test_songs_search_query_semantics.py",
    "tests/test_qa_browse_empty_default.py",
    "tests/test_qa22_37_catalog_exclusions.py",
]


def read(path: str) -> tuple[Path, str, str]:
    p = ROOT / path
    src = p.read_text(encoding="utf-8")
    return p, ("\r\n" if "\r\n" in src else "\n"), src.replace("\r\n", "\n")


def main() -> None:
    # Validate every anchor across every file BEFORE writing anything.
    bodies: dict[str, list] = {}
    for path, old, _new in EDITS:
        if path not in bodies:
            bodies[path] = list(read(path))
        body = bodies[path][2]
        if body.count(old) != 1:
            raise SystemExit(f"{path}: {body.count(old)} matches for {old[:70]!r}")

    for path, old, new in EDITS:
        bodies[path][2] = bodies[path][2].replace(old, new)

    for path in NEEDS_IMPORT:
        if path not in bodies:
            bodies[path] = list(read(path))
        body = bodies[path][2]
        if "song_genres" not in body:
            raise SystemExit(f"{path}: no song_genres use, unexpected")
        if IMPORT_LINE in body:
            continue
        # Put it after the last top-level import so module layout is preserved.
        lines = body.split("\n")
        last = max((i for i, l in enumerate(lines)
                    if l.startswith("import ") or l.startswith("from ")), default=-1)
        if last < 0:
            raise SystemExit(f"{path}: no imports found")
        lines.insert(last + 1, IMPORT_LINE)
        bodies[path][2] = "\n".join(lines)
        print(f"  {path}: added import at line {last + 2}")

    for path, (p, eol, body) in bodies.items():
        p.write_text(body.replace("\n", eol) if eol == "\r\n" else body, encoding="utf-8")
        print(f"  {path}: written")
    print("done")


if __name__ == "__main__":
    main()
