"""Print reproducible musical results; synthesize no audio unless explicitly requested.

Run from the worktree root: python -B scripts/inspect_song_coach_development.py
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--song", default="Autumn Leaves")
    parser.add_argument("--level", choices=["Beginner", "Intermediate", "Advanced"], default="Intermediate")
    parser.add_argument("--groove", default="Bossa nova")
    parser.add_argument("--focus", default="Melodic Phrasing")
    parser.add_argument("--instrument", default="Piano")
    parser.add_argument("--written-offset", type=int, default=0)
    parser.add_argument("--start", type=int, default=1)
    parser.add_argument("--end", type=int, default=8)
    parser.add_argument("--whole-song", action="store_true")
    args = parser.parse_args()
    from song_catalog.catalog import curated_song_records
    from song_coach_context import build_song_coach_context
    from song_coach_development import build_development
    from song_coach_form import form_bars
    record = next((r for r in curated_song_records() if r["title"] == args.song), None)
    if record is None:
        parser.error("Song not found in the current catalog.")
    ext = record.get("extensions") or {}
    ctx = build_song_coach_context(identity="catalog|" + args.song, source_kind="catalog",
              concert_sections=record["sections"], concert_key=record["key"], record=record,
              section_order=record.get("section_order"), meter=ext.get("time_signature") or "4/4",
              bpm=ext.get("default_bpm") or 100, instrument=args.instrument)
    end = len(form_bars(ctx)) if args.whole_song else args.end
    try:
        music = build_development(ctx, start=args.start, end=end, level=args.level, focus=args.focus,
                     groove=args.groove, instrument=args.instrument, written_offset=args.written_offset)
    except ValueError as exc:
        parser.error(str(exc))
    print(json.dumps(music.to_dict(), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    main()
