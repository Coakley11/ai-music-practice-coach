"""The Backing card wears the SONG's genre from every entry point (owner report 12-08; Catalog Claude's browser run
on Dev 11505e3f: 7 of 12 expansion songs showed the genre they were browsed under, mostly Pop)."""

from __future__ import annotations

import pytest

from backing_art_card import catalog_card_facts
from song_catalog.catalog import curated_song_records, format_pick_key, song_genres
from song_identity_style import catalog_genre

# Songs page genre (the browser run's left column) for the songs the Backing card got wrong, plus two it got right.
SEEN_WRONG = {
    "Smooth Operator": "Soul", "Chameleon": "Funk", "September": "Funk", "Sir Duke": "Soul", "Sway": "Latin",
    "Rude": "Reggae", "Oh, Pretty Woman": "Rock", "Blue Monk": "Jazz", "Un-Break My Heart": "Pop",
}


@pytest.fixture(scope="module")
def songs():
    out = {}
    for r in curated_song_records():
        out.setdefault(r["title"], r)
    return out


@pytest.mark.parametrize("title, genre", sorted(SEEN_WRONG.items()))
def test_the_backing_card_path_shows_the_songs_genre_from_every_entry_point(songs, title, genre):
    rec = songs[title]
    label = f"{rec['title']} — {rec['artist']}"
    for via in song_genres(rec) + ["Pop", "Jazz", ""]:
        pk = format_pick_key(via, label) if via else label
        # The Backing record as the card receives it: title, artist, the pick key, sometimes a stale genre.
        for backing_record in ({"title": rec["title"], "artist": rec["artist"], "pick_key": pk},
                               {"title": rec["title"], "artist": rec["artist"], "pick_key": pk, "genre": via or "Pop"}):
            assert catalog_card_facts(backing_record)["style"] == genre, (title, via, backing_record)


def test_a_thin_record_with_a_stale_genre_never_decides(songs):
    rec = songs["Smooth Operator"]
    thin = {"title": rec["title"], "artist": rec["artist"], "genre": "Pop"}
    assert catalog_genre(format_pick_key("Pop", f"{rec['title']} — {rec['artist']}"), title=rec["title"], record=thin) == "Soul"


def test_a_label_naming_no_catalog_song_keeps_the_old_answer():
    # Not a catalog song (no such artist): the pick key's genre part, as before.
    assert catalog_genre(format_pick_key("Rock", "Smooth Operator — Nobody")) == "Rock"
