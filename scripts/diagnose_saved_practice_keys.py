"""READ-ONLY diagnostic: which saved Practice Keys look leaked from another song (user request, 2026-11-29).

usage: python scripts/diagnose_saved_practice_keys.py STATE.json [--json OUT.json]

STATE.json is an exported music state (the saved app state, or a dict holding ``practice_key_by_source`` and
``practice_key_user_override_picks`` at any depth). Nothing is written back and nothing is deleted: any cleanup is a
separate, approved migration.

Each saved concert key is classified:
  user_choice    the song carries the "musician chose this" mark -> preserve
  original       equals the song's own Original Key -> harmless
  likely_leaked  unmarked, differs from its own Original, and equals the Original Key of Say (the Catalog's first
                 song and the app's fallback pick) or of another song whose key is saved here -> review
  ambiguous      anything else (e.g. an unmarked transposition) -> preserve
Custom, Composition and jam picks are listed but not judged (their keys have their own owners).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def _find(obj, name):
    if isinstance(obj, dict):
        if name in obj:
            return obj[name]
        for v in obj.values():
            got = _find(v, name)
            if got is not None:
                return got
    elif isinstance(obj, list):
        for v in obj:
            got = _find(v, name)
            if got is not None:
                return got
    return None


def _originals():
    from song_catalog.catalog import format_pick_key, load_song_catalog

    lib = load_song_catalog()
    picker = next((x for x in lib if isinstance(x, dict)), {}) if isinstance(lib, tuple) else lib
    out = {}
    for genre, labels in (picker or {}).items():
        for label, rec in labels.items():
            key = str((rec or {}).get("key") or "").strip() if isinstance(rec, dict) else ""
            out[format_pick_key(genre, label)] = key
    return out


def classify(state: dict) -> list[dict]:
    from songs.practice_key_state import same_practice_pick

    store = _find(state, "practice_key_by_source") or {}
    marked = set(_find(state, "practice_key_user_override_picks") or [])
    originals = _originals()

    def original_of(pick):
        for cand, key in originals.items():
            if same_practice_pick(cand, pick):
                return key
        return ""

    say = next((k for p, k in originals.items() if p.split("\x1f")[-1].split(" — ")[0] == "Say"), "")
    others = {p: original_of(p) for p in store}
    rows = []
    for pick, key in sorted(store.items()):
        key = str(key or "").strip()
        row = {"pick": pick, "saved_key": key, "original": "", "class": "", "why": ""}
        if str(pick).startswith(("custom::", "custom\x1f", "composition::", "composition\x1f", "creative::")):
            row.update({"class": "not_judged", "why": "identity pick with its own owner"})
            rows.append(row)
            continue
        orig = original_of(pick)
        row["original"] = orig
        if any(same_practice_pick(m, pick) for m in marked):
            row.update({"class": "user_choice", "why": "marked as the musician's choice"})
        elif orig and key == orig:
            row.update({"class": "original", "why": "equals its own Original"})
        elif key and say and key == say and not same_practice_pick(pick, "Say"):
            row.update({"class": "likely_leaked", "why": f"unmarked; equals Say's Original {say} (the fallback song)"})
        elif key and any(o == key and not same_practice_pick(p, pick) for p, o in others.items() if o):
            src = next(p for p, o in others.items() if o == key and not same_practice_pick(p, pick))
            row.update({"class": "likely_leaked", "why": f"unmarked; equals the Original of {src.split(chr(31))[-1]}"})
        else:
            row.update({"class": "ambiguous", "why": "unmarked; no other song explains it"})
        rows.append(row)
    return rows


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("state")
    ap.add_argument("--json", dest="out")
    a = ap.parse_args(argv)
    rows = classify(json.loads(Path(a.state).read_text(encoding="utf-8")))
    counts = {}
    for r in rows:
        counts[r["class"]] = counts.get(r["class"], 0) + 1
    print("saved Practice Keys:", len(rows), counts)
    for r in rows:
        print(f"  {r['class']:14s} {r['pick'].replace(chr(31), ' / '):55s} saved={r['saved_key']:4s} original={r['original']:4s} {r['why']}")
    if a.out:
        Path(a.out).write_text(json.dumps(rows, indent=1, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
