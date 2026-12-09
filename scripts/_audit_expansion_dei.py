# -*- coding: utf-8 -*-
"""Audit the 35 requested titles against the catalog on the latest Dev.

Section 13 of the brief: before implementing anything, establish for each title
whether it already exists with the right genres, exists and only needs another
genre membership, exists under a different title or spelling, or is genuinely
new. The point is to avoid duplicate song records, which the brief forbids and
which the multi-genre architecture exists to make unnecessary.

Matching is deliberately fuzzy in BOTH directions: a requested title is
normalised (case, accents, punctuation, bracketed subtitles, leading articles)
and compared against every catalog title normalised the same way, and a token
subset test catches "Corcovado (Quiet Nights of Quiet Stars)" against a stored
"Corcovado". Near misses are reported rather than silently treated as new, so a
human decides the ambiguous ones.
"""
from __future__ import annotations

import re
import sys
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.stdout.reconfigure(encoding="utf-8", errors="replace")

from song_catalog.catalog import curated_song_records, song_genres  # noqa: E402

# (title, artist/composer as the brief gives it, requested genres, batch)
REQUESTED = [
    # Batch D - Funk
    ("Pick Up the Pieces", "Average White Band", ["Funk", "Jazz"], "D"),
    ("September", "Earth, Wind & Fire", ["Funk", "Soul/R&B", "Pop"], "D"),
    ("Chameleon", "Herbie Hancock", ["Funk", "Jazz"], "D"),
    ("Cantaloupe Island", "Herbie Hancock", ["Funk", "Jazz"], "D"),
    # Batch E - Soul/R&B and Pop ballads
    ("Careless Whisper", "George Michael", ["Pop", "Soul/R&B"], "E"),
    ("Sir Duke", "Stevie Wonder", ["Soul/R&B", "Funk", "Pop"], "E"),
    ("Stand by Me", "Ben E. King", ["Soul/R&B", "Pop"], "E"),
    ("My Girl", "The Temptations", ["Soul/R&B", "Pop"], "E"),
    ("Smooth Operator", "Sade", ["Soul/R&B", "Pop", "Jazz"], "E"),
    ("I Will Always Love You", "Whitney Houston", ["Pop", "Soul/R&B"], "E"),
    ("Human Nature", "Michael Jackson", ["Pop", "Soul/R&B"], "E"),
    ("Un-Break My Heart", "Toni Braxton", ["Pop", "Soul/R&B"], "E"),
    # Batch F - Jazz blues
    ("C Jam Blues", "Duke Ellington", ["Jazz", "Blues"], "F"),
    ("Now's the Time", "Charlie Parker", ["Jazz", "Blues"], "F"),
    ("Billie's Bounce", "Charlie Parker", ["Jazz", "Blues"], "F"),
    ("Au Privave", "Charlie Parker", ["Jazz", "Blues"], "F"),
    ("Blues for Alice", "Charlie Parker", ["Jazz", "Blues"], "F"),
    ("Blue Monk", "Thelonious Monk", ["Jazz", "Blues"], "F"),
    ("Straight, No Chaser", "Thelonious Monk", ["Jazz", "Blues"], "F"),
    ("Freddie Freeloader", "Miles Davis", ["Jazz", "Blues"], "F"),
    ("Equinox", "John Coltrane", ["Jazz", "Blues"], "F"),
    # Batch G - further jazz standards
    ("Georgia on My Mind", "Hoagy Carmichael / Ray Charles", ["Jazz", "Soul/R&B", "Blues"], "G"),
    ("Donna Lee", "Charlie Parker-associated standard", ["Jazz"], "G"),
    ("Solar", "Miles Davis-associated standard", ["Jazz"], "G"),
    ("Song for My Father", "Horace Silver", ["Jazz", "Latin"], "G"),
    # Batch H - Latin
    ("Besame Mucho", "Consuelo Velazquez", ["Latin", "Jazz"], "H"),
    ("Sway", "Dean Martin", ["Latin", "Pop", "Jazz"], "H"),
    ("Corcovado (Quiet Nights of Quiet Stars)", "Antonio Carlos Jobim", ["Latin", "Jazz"], "H"),
    ("Desafinado", "Antonio Carlos Jobim", ["Latin", "Jazz"], "H"),
    ("Agua de Beber", "Antonio Carlos Jobim", ["Latin", "Jazz"], "H"),
    ("Blue Bossa", "Kenny Dorham", ["Jazz", "Latin"], "H"),
    # Batch I - Reggae and Rock
    ("No Woman, No Cry", "Bob Marley & The Wailers", ["Reggae"], "I"),
    ("One Love / People Get Ready", "Bob Marley & The Wailers", ["Reggae"], "I"),
    ("Rude", "MAGIC!", ["Reggae", "Pop"], "I"),
    ("Oh, Pretty Woman", "Roy Orbison", ["Rock", "Pop"], "I"),
]

_ARTICLES = ("the ", "a ", "an ")


def norm(text: str) -> str:
    """Casefold, strip accents, drop bracketed subtitles and punctuation."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.casefold()
    s = re.sub(r"\([^)]*\)", " ", s)          # "(quiet nights...)"
    s = s.replace("&", " and ")
    s = re.sub(r"[^a-z0-9 ]+", " ", s)        # apostrophes, commas, slashes, !
    s = re.sub(r"\s+", " ", s).strip()
    for art in _ARTICLES:
        if s.startswith(art):
            s = s[len(art):]
    return s


def tokens(text: str) -> set:
    return set(norm(text).split())


def main() -> int:
    records = curated_song_records()
    by_norm: dict[str, list] = {}
    for r in records:
        by_norm.setdefault(norm(r["title"]), []).append(r)

    print(f"CATALOG ON LATEST DEV: {len(records)} records, "
          f"{len({(r['title'], r['artist']) for r in records})} unique (title, artist)\n")

    genres_in_use = sorted({g for r in records for g in song_genres(r)})
    print(f"GENRES CURRENTLY IN USE: {', '.join(genres_in_use)}\n")

    exact, needs_genres, near, new = [], [], [], []

    for title, artist, want, batch in REQUESTED:
        n = norm(title)
        hits = list(by_norm.get(n, []))
        if not hits:
            # token-subset match, either direction, for subtitle differences
            tq = tokens(title)
            for cand_norm, recs in by_norm.items():
                tc = set(cand_norm.split())
                if not tq or not tc:
                    continue
                if tq <= tc or tc <= tq:
                    near.append((batch, title, artist, want, recs))
                    break
            else:
                new.append((batch, title, artist, want))
            continue
        rec = hits[0]
        have = song_genres(rec)
        missing = [g for g in want if g not in have]
        if missing:
            needs_genres.append((batch, title, rec, have, missing))
        else:
            exact.append((batch, title, rec, have))

    def show(rec):
        ext = rec.get("extensions") or {}
        return (f"key={rec['key']:<4} bpm={str(ext.get('default_bpm') or '-'):<4} "
                f"meter={str(ext.get('time_signature') or ext.get('meter') or '-'):<5} "
                f"groove={str(ext.get('default_groove') or '-')}")

    print("=" * 78)
    print(f"ALREADY PRESENT WITH THE REQUESTED GENRES  ({len(exact)})")
    print("=" * 78)
    for batch, title, rec, have in exact:
        print(f"  [{batch}] {title} - {rec['artist']}")
        print(f"        genres={'+'.join(have)}  {show(rec)}")

    print()
    print("=" * 78)
    print(f"PRESENT, NEEDS ADDITIONAL GENRE MEMBERSHIP ONLY  ({len(needs_genres)})")
    print("=" * 78)
    for batch, title, rec, have, missing in needs_genres:
        print(f"  [{batch}] {title} - {rec['artist']}")
        print(f"        has={'+'.join(have)}  ADD={'+'.join(missing)}  {show(rec)}")

    print()
    print("=" * 78)
    print(f"POSSIBLE MATCH UNDER A DIFFERENT TITLE - NEEDS A DECISION  ({len(near)})")
    print("=" * 78)
    for batch, title, artist, want, recs in near:
        print(f"  [{batch}] requested: {title} - {artist}")
        for rec in recs:
            print(f"        catalog has: {rec['title']} - {rec['artist']}")
            print(f"        genres={'+'.join(song_genres(rec))}  {show(rec)}")

    print()
    print("=" * 78)
    print(f"GENUINELY NEW - NEEDS A NEW ARRANGEMENT  ({len(new)})")
    print("=" * 78)
    for batch, title, artist, want in new:
        print(f"  [{batch}] {title} - {artist}  -> {'+'.join(want)}")

    print()
    print("=" * 78)
    print("SUMMARY")
    print("=" * 78)
    print(f"  requested titles              : {len(REQUESTED)}")
    print(f"  already present, genres OK    : {len(exact)}")
    print(f"  present, need extra genres    : {len(needs_genres)}")
    print(f"  possible title variants       : {len(near)}")
    print(f"  genuinely new                 : {len(new)}")
    print(f"  catalog now                   : {len(records)}")
    print(f"  catalog after, if all new land: {len(records) + len(new) + len(near)} (upper bound)")

    # Genres the brief needs that the catalog does not yet use at all.
    wanted = {g for _t, _a, gs, _b in REQUESTED for g in gs}
    print()
    print(f"  genres the brief asks for that are NOT yet in use: "
          f"{', '.join(sorted(wanted - set(genres_in_use))) or 'none'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
