# -*- coding: utf-8 -*-
"""Fix the multi-genre identity defect the owner hit on Dev 11505e3f.

Reported: Smooth Operator showed Soul on the Songs page and in the sidebar, a
**Pop** Backing card, and pressing Play Backing Track made the active song
vanish and revert to Jingle Bell Rock.

Both symptoms come from code written when a song's display label lived under
exactly ONE genre. ``build_libraries`` indexes a record under every genre in
``song_genres(r)``, so a label now appears 2-3 times. Measured on 11505e3f,
not inferred.

FIX 1 - song_catalog/catalog.py::resolve_pick_key (catalog-owned)

  a) A genre-less or title-only pick key returned **None** for any multi-genre
     song: the exact / by_row / by_title branches each require exactly one
     match, and a multi-genre song produces one match per genre. Roughly 30
     call sites pass only ``song_picker_catalog`` and no ``records``, so all of
     them lost the song, and a lost active song is how a previously selected
     one takes over. Several matches that are the SAME song (same title and
     artist) are not ambiguous; they resolve to the primary genre.

  b) The stale-genre-hint fallback returned the first genre in
     ``song_picker_catalog`` holding the label. That dict is ordered Jazz, Pop,
     Rock, Funk, ... so Smooth Operator resolved to **Pop** and Chameleon to
     **Jazz** instead of Funk. It now prefers the row's own primary genre.

  Neither can change behaviour for a single-genre song: there is exactly one
  match and it already is the primary genre.

FIX 2 - song_identity_style.py::catalog_genre (Backing-owned; change agreed
with Backing Claude, who confirmed they are not editing this file and asked
for a test)

  ``catalog_genre`` returned the pick key's genre PREFIX first, so a song
  reached through a secondary genre wore that genre's Backing card even once
  Fix 1 resolves the key correctly. The owner's requirement is explicit: a
  song's genre, artwork, groove and identity must not change merely because it
  was accessed through a secondary genre.

  The record now decides, via ``song_artwork.song_visual_genre`` - the same
  record-first rule the Songs card already uses, which ranks Jewish above
  Holiday above the primary genre. That keeps the accepted Christmas Backing
  cards on Holiday while making Smooth Operator read Soul from any entry point.
  The pick key's prefix stays as the fallback for picks with no catalog record,
  such as Custom and Composition.

Writes nothing until every anchor has matched exactly once.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CATALOG = "song_catalog/catalog.py"
IDENTITY = "song_identity_style.py"

# ----------------------------------------------------------------- FIX 1 (b)
F1B_OLD = '''        if genre_hint and label_part:
            labels = song_picker_catalog.get(genre_hint) or {}
            if label_part in labels:
                return format_pick_key(genre_hint, label_part)
            # Stale/renamed genre — same display label may live under a new genre.
            for g, labels in song_picker_catalog.items():
                if label_part in labels:
                    return format_pick_key(g, label_part)
'''
F1B_NEW = '''        if genre_hint and label_part:
            labels = song_picker_catalog.get(genre_hint) or {}
            if label_part in labels:
                return format_pick_key(genre_hint, label_part)
            # Stale/renamed genre, OR a genre this song is no longer indexed
            # under. The same display label may live under several genres now
            # that a record is indexed under every genre in song_genres(), so
            # prefer the song's PRIMARY genre (the row carries it) instead of
            # whichever genre happens to come first in dict order - that order
            # is Jazz, Pop, Rock, Funk, ..., which resolved Smooth Operator to
            # Pop and Chameleon to Jazz.
            fallback: str | None = None
            for g, labels in song_picker_catalog.items():
                row = labels.get(label_part)
                if row is None:
                    continue
                if str(row.get("genre") or "") == g:
                    return format_pick_key(g, label_part)
                if fallback is None:
                    fallback = g
            if fallback is not None:
                return format_pick_key(fallback, label_part)
'''

# ----------------------------------------------------------------- FIX 1 (a)
F1A_OLD = '''        exact: list[tuple[str, str]] = []
        for g, labels in song_picker_catalog.items():
            for lab in labels:
                if lab == search_text:
                    exact.append((g, lab))
        if len(exact) == 1:
            g, lab = exact[0]
            return format_pick_key(g, lab)
'''
F1A_NEW = '''        exact: list[tuple[str, str]] = []
        for g, labels in song_picker_catalog.items():
            for lab in labels:
                if lab == search_text:
                    exact.append((g, lab))
        resolved = _one_song_or_none(exact, song_picker_catalog)
        if resolved:
            return resolved
'''

F1A2_OLD = '''        if len(by_row) == 1:
            g, lab = by_row[0]
            return format_pick_key(g, lab)
'''
F1A2_NEW = '''        resolved = _one_song_or_none(by_row, song_picker_catalog)
        if resolved:
            return resolved
'''

F1A3_OLD = '''            if len(by_title) == 1:
                g, lab = by_title[0]
                return format_pick_key(g, lab)
'''
F1A3_NEW = '''            resolved = _one_song_or_none(by_title, song_picker_catalog)
            if resolved:
                return resolved
'''

# The shared helper, inserted just above resolve_pick_key.
HELPER_ANCHOR = '''def resolve_pick_key(
    key: str,
    *,
    song_picker_catalog: dict[str, dict[str, dict]] | None = None,
    records: list[dict[str, Any]] | None = None,
) -> str | None:'''

HELPER = '''def _one_song_or_none(
    matches: list[tuple[str, str]],
    song_picker_catalog: dict[str, dict[str, dict]],
) -> str | None:
    """Collapse index hits that are all the SAME song to one canonical key.

    ``build_libraries`` indexes a record under every genre in
    ``song_genres()``, so one song yields one match per genre. The old code
    required ``len(matches) == 1`` and therefore returned None for every
    multi-genre song - the whole catalog's Holiday songs, and the 30 songs of
    the D-I expansion. Matches that differ only in genre are not ambiguous:
    they resolve to the song's primary genre. Genuinely different songs that
    share a display label stay ambiguous and still return None.
    """
    if not matches:
        return None
    if len(matches) == 1:
        g, lab = matches[0]
        return format_pick_key(g, lab)

    identities = set()
    primary: tuple[str, str] | None = None
    for g, lab in matches:
        row = (song_picker_catalog.get(g) or {}).get(lab) or {}
        identities.add((str(row.get("title") or lab), str(row.get("artist") or "")))
        if str(row.get("genre") or "") == g:
            primary = (g, lab)
    if len(identities) != 1:
        # Different songs really do collide on this text: still ambiguous.
        return None
    g, lab = primary or matches[0]
    return format_pick_key(g, lab)


'''

# ------------------------------------------------------------------- FIX 2
F2_OLD = '''def catalog_genre(pick_key: str = "", *, title: str = "", record: Mapping[str, Any] | None = None) -> str:
    """The catalog's genre for a catalog song: its pick key names it ("Rock\\\\x1fLet It Be — The Beatles")."""
    pk = str(pick_key or "").strip()
    if "\\x1f" in pk:
        genre = _clean(pk.split("\\x1f", 1)[0])
        if genre:
            return genre
    rec = record or {}
    row = _catalog_row(str(title or rec.get("title") or ""))
    return _clean(row.get("genre")) or _clean(rec.get("genre"))'''

F2_NEW = '''def catalog_genre(pick_key: str = "", *, title: str = "", record: Mapping[str, Any] | None = None) -> str:
    """The catalog's genre for a catalog song, decided by the RECORD.

    This used to return the pick key's genre prefix first. That made a song's
    Backing card change identity depending on which genre it was browsed
    under: Smooth Operator (Soul + Pop + Jazz) picked under Pop - or reached
    through a stale "Pop" hint - wore a Pop card while the Songs page and the
    sidebar both said Soul. The owner's rule is that a song's genre, artwork,
    groove and identity must not change because it was reached through a
    secondary genre.

    So the record decides, through ``song_artwork.song_visual_genre``: the same
    record-first rule the Songs card already uses, which ranks Jewish above
    Holiday above the primary genre. A Christmas song whose primary genre is
    Jazz therefore keeps its Holiday Backing card, exactly as before.

    The pick key's prefix remains the fallback, for picks with no catalog
    record behind them - Custom progressions and Compositions.
    """
    rec = record or {}
    row = _catalog_row(str(title or rec.get("title") or ""))
    for source in (row, rec):
        if not source:
            continue
        try:
            from song_artwork import song_visual_genre

            visual = _clean(song_visual_genre(dict(source)))
        except Exception:
            visual = ""
        if visual:
            return visual
        plain = _clean(source.get("genre"))
        if plain:
            return plain

    pk = str(pick_key or "").strip()
    if "\\x1f" in pk:
        genre = _clean(pk.split("\\x1f", 1)[0])
        if genre:
            return genre
    return ""'''


def main() -> None:
    plans: dict[str, list] = {}

    def load(path: str) -> list:
        if path not in plans:
            src = (ROOT / path).read_text(encoding="utf-8")
            plans[path] = [ROOT / path,
                           "\r\n" if "\r\n" in src else "\n",
                           src.replace("\r\n", "\n")]
        return plans[path]

    edits = [
        (CATALOG, HELPER_ANCHOR, HELPER + HELPER_ANCHOR),
        (CATALOG, F1B_OLD, F1B_NEW),
        (CATALOG, F1A_OLD, F1A_NEW),
        (CATALOG, F1A2_OLD, F1A2_NEW),
        (CATALOG, F1A3_OLD, F1A3_NEW),
        (IDENTITY, F2_OLD, F2_NEW),
    ]

    for path, old, _new in edits:
        body = load(path)[2]
        if body.count(old) != 1:
            raise SystemExit(f"{path}: {body.count(old)} matches for {old[:70]!r}")

    for path, old, new in edits:
        plans[path][2] = plans[path][2].replace(old, new)

    for path, (p, eol, body) in plans.items():
        p.write_text(body.replace("\n", eol) if eol == "\r\n" else body, encoding="utf-8")
        print(f"  {path}: written")
    print("done")


if __name__ == "__main__":
    main()
