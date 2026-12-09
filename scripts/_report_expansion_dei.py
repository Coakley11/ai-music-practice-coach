# -*- coding: utf-8 -*-
"""The consolidated 35-row report for the Batch D-I expansion, plus a
catalog-wide integrity sweep.

Columns are the ones the brief asked for: title, artist/composer, catalog
genres, key, tempo, metre, form, backing groove (stored AND what actually
renders, because they differ for four songs), practice levels, source
confidence, and any limitation.

The sweep below the table is deliberately whole-catalog rather than
expansion-only: the cheapest way for this work to have broken something is to
have broken a record it never touched.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from backing_audio import chord_notes, infer_groove_style  # noqa: E402
from chord_subdivisions import subdivisions  # noqa: E402
from song_card_art import card_identity, ART_DIR  # noqa: E402
from song_catalog.catalog import (  # noqa: E402
    build_libraries,
    curated_song_records,
    search_records,
    song_genres,
)
from songs.playback_defaults import default_groove_for_song, normalize_groove_label  # noqa: E402

# (batch, title, how it entered the catalog)
EXPANSION = [
    ("D", "Chameleon", "new"),
    ("D", "Cantaloupe Island", "new"),
    ("D", "Pick Up the Pieces", "new"),
    ("D", "September", "new"),
    ("E", "Careless Whisper", "genre added"),
    ("E", "Sir Duke", "new"),
    ("E", "Stand by Me", "new"),
    ("E", "My Girl", "new"),
    ("E", "Smooth Operator", "new"),
    ("E", "I Will Always Love You", "new"),
    ("E", "Human Nature", "new"),
    ("E", "Un-Break My Heart", "new"),
    ("F", "C Jam Blues", "new"),
    ("F", "Now's the Time", "new"),
    ("F", "Billie's Bounce", "new"),
    ("F", "Au Privave", "new"),
    ("F", "Blues for Alice", "new"),
    ("F", "Blue Monk", "new"),
    ("F", "Straight, No Chaser", "new"),
    ("F", "Freddie Freeloader", "new"),
    ("F", "Equinox", "new"),
    ("G", "Georgia on My Mind", "new"),
    ("G", "Donna Lee", "new"),
    ("G", "Solar", "new"),
    ("G", "Song for My Father", "new"),
    ("H", "Besame Mucho", "new"),
    ("H", "Sway", "new"),
    ("H", "Corcovado", "genre added"),
    ("H", "Desafinado", "genre added"),
    ("H", "Agua de Beber", "genre added"),
    ("H", "Blue Bossa", "genre added"),
    ("I", "No Woman, No Cry", "new"),
    ("I", "One Love / People Get Ready", "new"),
    ("I", "Rude", "new"),
    ("I", "Oh, Pretty Woman", "new"),
]

BASE_RECORD_COUNT = 140  # the accepted Dev head 7cd292a9


# Batch D predates the "**Sourced:**" wording and uses
# "**Harmonic anchor sourced and high confidence:**" instead. Both are the same
# claim; the checker accepts either rather than the data being reworded to suit
# a grep.
SOURCED_MARKERS = ("**sourced", "anchor sourced")


def confidence(notes: str, how: str = "new") -> str:
    low = notes.lower()
    if how != "new":
        return "pre-existing record"
    if "weakest sourcing" in low or "sourcing here is weak" in low or "sourcing is weak" in low:
        return "harmony ours (weak)"
    if "high confidence" in low:
        return "sourced, high"
    if "not settled in the sources" in low or "disputed" in low:
        return "sourced, disputed"
    if any(m in low for m in SOURCED_MARKERS):
        return "sourced, moderate"
    return "UNDECLARED"


def limitation(rec) -> str:
    ext = rec.get("extensions") or {}
    notes = ext.get("arrangement_notes") or ""
    bits = []
    if ext.get("groove_is_temporary_substitute"):
        bits.append("groove = temporary stand-in")
    elif "Groove note" in notes or "Groove limitation" in notes:
        bits.append("groove approximated")
    if "Deliberately omitted" in notes or "Not reproduced" in notes:
        bits.append("section omitted")
    if "half time" in notes.lower() and "Ballad" in str(ext.get("default_groove") or ""):
        bits.append("half-time feel")
    return "; ".join(bits) or "-"


def levels(rec) -> str:
    versions = rec.get("chart_versions") or {}
    order = [lvl for lvl in ("Beginner", "Intermediate", "Advanced") if lvl in versions]
    return "/".join(l[0] for l in order) or "-"


def main() -> int:
    records = curated_song_records()
    by_title = {}
    for r in records:
        by_title.setdefault(r["title"], r)

    print("=" * 150)
    print("CATALOG EXPANSION D-I - CONSOLIDATED REPORT (35 requested titles)")
    print("=" * 150)
    hdr = (f"{'B':<2} {'Title':<28} {'Writer / artist':<34} {'Genres':<22} "
           f"{'Key':<4} {'BPM':>4} {'Mtr':<4} {'Groove stored':<13} "
           f"{'-> plays':<12} {'Lv':<6} {'Confidence':<20} Limitation")
    print(hdr)
    print("-" * 150)
    missing = []
    for batch, title, how in EXPANSION:
        rec = by_title.get(title)
        if rec is None:
            missing.append(title)
            print(f"{batch:<2} {title:<28} *** NOT IN CATALOG ***")
            continue
        ext = rec.get("extensions") or {}
        stored = str(ext.get("default_groove") or "(none)")
        plays = default_groove_for_song(rec, infer_fn=infer_groove_style)
        writer = (rec.get("composer") or rec.get("artist") or "")[:34]
        notes = ext.get("arrangement_notes") or ""
        print(f"{batch:<2} {title:<28} {writer:<34} {'+'.join(song_genres(rec)):<22} "
              f"{rec['key']:<4} {str(ext.get('default_bpm') or '-'):>4} "
              f"{str(ext.get('time_signature') or '-'):<4} {stored:<13} "
              f"{plays:<12} {levels(rec):<6} {confidence(notes, how):<20} {limitation(rec)}")
    print("-" * 150)
    new = [t for _b, t, how in EXPANSION if how == "new"]
    added = [t for _b, t, how in EXPANSION if how == "genre added"]
    print(f"requested titles : {len(EXPANSION)}")
    print(f"new records      : {len(new)}")
    print(f"genre additions  : {len(added)}  ({', '.join(added)})")
    print(f"catalog          : {BASE_RECORD_COUNT} -> {len(records)} "
          f"({len(records) - BASE_RECORD_COUNT} added; expected {len(new)})")
    assert not missing, missing

    print()
    print("=" * 150)
    print("CATALOG-WIDE INTEGRITY SWEEP (all records, not just the expansion)")
    print("=" * 150)

    pairs = [(r["title"], r["artist"]) for r in records]
    dupes = sorted({p for p in pairs if pairs.count(p) > 1})
    print(f"records                      : {len(records)}")
    print(f"unique (title, artist)       : {len(set(pairs))}")
    print(f"duplicate records            : {dupes or 'none'}")

    no_primary = [r["title"] for r in records if not r.get("genre")]
    mismatch = [r["title"] for r in records if song_genres(r) and song_genres(r)[0] != r["genre"]]
    print(f"records with no primary genre: {no_primary or 'none'}")
    print(f"primary != first membership  : {mismatch or 'none'}")

    _library, _picker, genres, _recs = build_libraries(records)
    print(f"genres offered ({len(genres)})        : {', '.join(genres)}")
    for genre in sorted(genres):
        hits = search_records(records, "", genre=genre)
        keys = [(r["title"], r["artist"]) for r in hits]
        flag = "  <-- DUPLICATED" if len(keys) != len(set(keys)) else ""
        print(f"    {genre:<11} {len(hits):>4} songs{flag}")

    # Multi-genre OR across every pair in use: no row may appear twice.
    or_dupes = []
    gl = sorted(genres)
    for i, a in enumerate(gl):
        for b in gl[i + 1:]:
            keys = [(r["title"], r["artist"]) for r in search_records(records, "", genres=[a, b])]
            if len(keys) != len(set(keys)):
                or_dupes.append((a, b))
    print(f"OR-filter pairs duplicating  : {or_dupes or 'none'} ({len(gl) * (len(gl) - 1) // 2} pairs tested)")

    # Every chord in every bar of every tier of every record.
    bad_chords = []
    symbols = set()
    for rec in records:
        levels_map = dict(rec.get("chart_versions") or {})
        levels_map["(sections)"] = rec.get("sections") or {}
        for level, sections in levels_map.items():
            for section, bars in (sections or {}).items():
                for token in bars:
                    for symbol in subdivisions(token):
                        symbols.add(symbol)
                        try:
                            if not chord_notes(symbol):
                                bad_chords.append((rec["title"], level, section, symbol, "empty"))
                        except Exception as exc:
                            bad_chords.append((rec["title"], level, section, symbol, repr(exc)))
    print(f"distinct chord symbols       : {len(symbols)}")
    print(f"chords that do not voice     : {bad_chords[:8] if bad_chords else 'none'}"
          f"{f' (+{len(bad_chords) - 8} more)' if len(bad_chords) > 8 else ''}")

    # Grooves: stored vs rendered, and which are non-canonical on purpose.
    non_canon = []
    for rec in records:
        stored = (rec.get("extensions") or {}).get("default_groove")
        if stored and normalize_groove_label(str(stored)) != str(stored):
            non_canon.append((rec["title"], stored, normalize_groove_label(str(stored)),
                              bool((rec.get("extensions") or {}).get("groove_is_temporary_substitute"))))
    expansion_titles = {t for _b, t, _h in EXPANSION}
    mine = [n for n in non_canon if n[0] in expansion_titles]
    theirs = [n for n in non_canon if n[0] not in expansion_titles]
    print(f"non-canonical stored grooves : {len(non_canon)} "
          f"({len(mine)} in this expansion, {len(theirs)} pre-existing)")
    print("  in this expansion - every one must be a flagged, deliberate stand-in:")
    for title, stored, plays, flagged in mine:
        mark = "flagged temporary" if flagged else "*** NOT FLAGGED - DEFECT ***"
        print(f"    {title:<30} {stored:<12} -> {plays:<12} {mark}")
    print("  pre-existing, not touched by this work (reported, not fixed):")
    for title, stored, plays, _flagged in theirs:
        print(f"    {title:<30} {stored:<12} -> {plays:<12}")

    # Card art: every record, every membership, must resolve to a real file.
    art_missing = []
    for rec in records:
        for genre in song_genres(rec):
            identity = card_identity("catalog", genre)
            if not (ART_DIR / f"{identity.art}.svg").exists():
                art_missing.append((rec["title"], genre, identity.art))
    print(f"cards asking for missing art : {art_missing or 'none'}")

    # Provenance: every expansion record must declare itself and say what is ours.
    undeclared = []
    for _b, title, how in EXPANSION:
        if how != "new":
            continue
        notes = (by_title[title].get("extensions") or {}).get("arrangement_notes") or ""
        if "practice arrangement, not a transcription" not in notes:
            undeclared.append((title, "no arrangement disclaimer"))
        if "**Ours" not in notes:
            undeclared.append((title, "does not say what is ours"))
        if not any(m in notes.lower() for m in SOURCED_MARKERS):
            undeclared.append((title, "claims nothing as sourced"))
    print(f"expansion records missing provenance: {undeclared or 'none'}")

    # Quoted lyrics in cues would be a rights problem.
    quoted = []
    for _b, title, _how in EXPANSION:
        for section, lines in (by_title[title].get("lyric_cues") or {}).items():
            for line in lines:
                if '"' in line or "“" in line:
                    quoted.append((title, section))
    print(f"expansion cues with quoted text    : {quoted or 'none'}")

    print()
    ok = not (dupes or no_primary or mismatch or or_dupes or bad_chords or art_missing
              or undeclared or quoted or missing
              or [n for n in mine if not n[3]])
    print("SWEEP RESULT:", "CLEAN" if ok else "PROBLEMS ABOVE")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
