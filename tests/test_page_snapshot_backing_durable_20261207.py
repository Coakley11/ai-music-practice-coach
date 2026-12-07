"""Backing scope, loops and section choices are durable settings, never page-snapshot state (user approved 2026-12-07).

QA 2026-12-06: test_backing_page_snapshots reported backing_track_scope inside the Backing page snapshot. The keys were
removed from the page-local list on 2026-06-09 (482a03d9) and put back the same day by the persistence rollback
cb0abc37; every restore already strips them, so the snapshot only carried stale copies.
"""
from __future__ import annotations

import pathlib

from backing_track_state import BACKING_DURABLE_WIDGET_KEYS, BACKING_RESTORABLE_PLAIN_KEYS
from studio_page_persistence import (
    _PAGE_LOCAL_KEYS,
    _PAGE_SNAPSHOTS_KEY,
    apply_page_snapshot,
    capture_page_snapshot,
)

FILTERS = ("backing_track_scope", "backing_track_loops", "backing_track_single_section", "backing_track_multi_sections")


def _live_backing_session() -> dict:
    return {
        "backing_track_scope": "Selected sections",
        "backing_track_loops": 3,
        "backing_track_single_section": "Bridge",
        "backing_track_multi_sections": ["A", "B"],
        "selected_sections": ["A", "B"],
        "backing_volume": 0.7,
        "_last_backing_wav": b"take",
    }


def test_no_page_lists_a_durable_backing_filter_as_page_local():
    for page, keys in _PAGE_LOCAL_KEYS.items():
        assert not (set(FILTERS) & set(keys)), page


def test_the_filters_are_still_durable_backing_settings():
    # Where they ARE saved: the song's Backing record and the workspace's plain Backing keys.
    assert set(FILTERS) <= set(BACKING_DURABLE_WIDGET_KEYS)
    assert {"backing_track_scope", "backing_track_loops"} <= set(BACKING_RESTORABLE_PLAIN_KEYS)


def test_capture_leaves_them_out_and_keeps_the_page_state():
    snap = capture_page_snapshot(_live_backing_session(), "backing")
    for key in FILTERS:
        assert key not in snap
    restored: dict = {}
    apply_page_snapshot(restored, snap)
    assert restored.get("_last_backing_wav") == b"take"
    assert restored.get("selected_sections") == ["A", "B"]
    assert restored.get("backing_volume") == 0.7


def test_an_older_snapshot_never_carries_them_forward():
    # A snapshot saved before this change still holds the filters; the next capture (keys missing from the live
    # session, e.g. widgets not rendered on the run that leaves the page) must not copy them forward.
    old = {key: val for key, val in _live_backing_session().items() if key in FILTERS}
    session = {"backing_volume": 0.5, _PAGE_SNAPSHOTS_KEY: {"backing": dict(old)}}
    snap = capture_page_snapshot(session, "backing")
    for key in FILTERS:
        assert key not in snap


def test_restoring_an_older_snapshot_keeps_the_live_settings():
    session = {"backing_track_scope": "Full song", "backing_track_loops": 1}
    apply_page_snapshot(session, {"backing_track_scope": "Single section", "backing_track_loops": 4,
                                  "_last_backing_wav": b"take"})
    assert session["backing_track_scope"] == "Full song"
    assert session["backing_track_loops"] == 1
    assert session.get("_last_backing_wav") == b"take"


def test_the_change_is_only_the_backing_page_list():
    src = (pathlib.Path(__file__).resolve().parents[1] / "studio_page_persistence.py").read_text(encoding="utf-8")
    for key in FILTERS:
        assert f'"{key}",' not in src, key
