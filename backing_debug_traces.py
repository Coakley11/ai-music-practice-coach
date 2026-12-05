"""Backing's developer evidence traces (JSONL files under scripts/evidence-creative-backing/) - OFF unless asked for.

They were written unconditionally: on every Backing rerun, in the live app too, each appended a snapshot to a file in
the app folder (growing without bound) and computed it first (profiled 2026-12-05: trace_backing_bpm alone ~24% of a
Backing rerun). Developers turn them on with MUSIC_BACKING_DEBUG_TRACES=1.
"""
from __future__ import annotations

import os


def backing_debug_traces_enabled() -> bool:
    return str(os.environ.get("MUSIC_BACKING_DEBUG_TRACES") or "").strip().lower() in {"1", "true", "yes", "on"}


__all__ = ("backing_debug_traces_enabled",)
