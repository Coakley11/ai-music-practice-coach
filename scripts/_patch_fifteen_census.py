# -*- coding: utf-8 -*-
"""Point the 15-song suite's census guards at the shared constant.

These two tests existed to prove the earlier 15-song expansion had not padded
the catalog, and they did it with an absolute figure: BASELINE_SONG_COUNT (125)
+ 15 = 140. That guard is real and worth keeping, but "the catalog is exactly
140" stopped being the right assertion the moment a second authorised expansion
landed. Rather than bump 140 to 170 here and leave a third copy of the same
number in the tree, both now read tests/_catalog_census.py, which is the one
place that records how big the catalog is meant to be and why.

What the guard still catches: an accidental duplicate or a silently dropped
record, because EXPECTED_RECORD_COUNT only moves in the same commit as the
records that justify it. What it no longer pins: that the only growth ever came
from those fifteen songs - which is no longer true and should not be asserted.

Writes nothing until both anchors have matched exactly once.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGET = ROOT / "tests" / "test_all_fifteen_requested_songs.py"

src = TARGET.read_text(encoding="utf-8")
EOL = "\r\n" if "\r\n" in src else "\n"
body = src.replace("\r\n", "\n")

OLD = '''    def test_the_catalog_grew_by_exactly_fifteen(self, recs):
        assert len(recs) == BASELINE_SONG_COUNT + 15, (
            "expected %d songs, found %d - if another session added or removed "
            "a song concurrently this needs re-checking, not re-baselining"
            % (BASELINE_SONG_COUNT + 15, len(recs))
        )

    def test_no_unrelated_song_was_added_to_pad_the_count(self, recs):
        """Any song beyond the baseline must be one of the fifteen requested."""
        titles = [str(r.get("title") or "") for r in recs]
        assert len(titles) == len(set(titles)) + (len(titles) - len(set(titles))), "sanity"
        extra = len(recs) - BASELINE_SONG_COUNT
        assert extra == 15, "catalog grew by %d, not 15" % extra'''

NEW = '''    def test_the_catalog_matches_the_shared_census(self, recs):
        """This used to assert BASELINE_SONG_COUNT + 15 == 140.

        A second authorised expansion has since landed, so the absolute figure
        belongs in one place rather than in every suite that wants a guard.
        EXPECTED_RECORD_COUNT only moves in the same commit as the records that
        justify it, so this still catches an accidental duplicate or a dropped
        record - it just no longer claims the fifteen are the only growth.
        """
        assert len(recs) == EXPECTED_RECORD_COUNT, (
            "expected %d songs, found %d - if another session added or removed "
            "a song concurrently this needs re-checking, not re-baselining"
            % (EXPECTED_RECORD_COUNT, len(recs))
        )

    def test_the_growth_since_the_baseline_is_fully_accounted_for(self, recs):
        """Every record beyond the 125-song baseline belongs to a recorded
        expansion: 15 from this suite's batch, 30 from Batches D-I."""
        assert len(recs) - BASELINE_SONG_COUNT == 15 + 30, (
            "catalog grew by %d since the baseline; if that is intentional, raise "
            "EXPECTED_RECORD_COUNT and this figure together, in the commit that "
            "adds the records" % (len(recs) - BASELINE_SONG_COUNT)
        )

    def test_no_record_is_duplicated(self, recs):
        """What the old padding guard was really protecting against."""
        keys = [(str(r.get("title") or ""), str(r.get("artist") or "")) for r in recs]
        dupes = sorted({k for k in keys if keys.count(k) > 1})
        assert dupes == [], "duplicate song records: %s" % dupes'''

if body.count(OLD) != 1:
    raise SystemExit(f"anchor: {body.count(OLD)} matches")

IMPORT_ANCHOR = "from song_catalog.catalog import curated_song_records"
if body.count(IMPORT_ANCHOR) != 1:
    raise SystemExit(f"import anchor: {body.count(IMPORT_ANCHOR)} matches")

body = body.replace(OLD, NEW)
if "_catalog_census" not in body:
    body = body.replace(
        IMPORT_ANCHOR,
        IMPORT_ANCHOR + "\n\nfrom ._catalog_census import EXPECTED_RECORD_COUNT",
    )

TARGET.write_text(body.replace("\n", EOL) if EOL == "\r\n" else body, encoding="utf-8")
print("patched", TARGET)
