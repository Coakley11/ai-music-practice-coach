"""The song arranger (owner 2026-12-12): a band chosen for the song, sections arranged as a whole.

"Do not have every available instrument participate in every song" / "I would rather hear one flutist playing a
beautiful, developed accompaniment throughout Wave than hear six different wind instruments playing three notes each" /
"Selecting tenor saxophone ... should not mean that the other horn players become almost irrelevant." Pure plans.
"""
from __future__ import annotations

import backing_catalog_horns as ch
import backing_song_arranger as sa

ALL = ("trumpet", "tenor", "trombone", "alto", "soprano", "baritone", "clarinet", "flute")


def _events(secs, loops=1):
    cyc = []
    for name, n, chords in secs:
        chords = chords if isinstance(chords, (list, tuple)) else [chords]
        for i in range(n):
            cyc.append({"chord": chords[i % len(chords)], "section": name, "bar_in_section": i, "section_bars": n})
    return cyc * loops, len(cyc)


AABA = [("A1", 8, ["Dm7", "G7"]), ("A2", 8, ["Dm7", "G7"]), ("B", 8, ["Cmaj7", "A7"]), ("A3", 8, ["Dm7", "G7"]),
        ("Solo", 32, ["Dm7", "G7"]), ("Out Head", 32, ["Dm7", "G7"])]
FUNK = [("Intro", 4, "Ebm7"), ("Verse 1", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Verse 2", 8, "Ebm7"),
        ("Chorus", 8, "Ab7"), ("Solo", 8, "Ebm7"), ("Chorus", 8, "Ab7"), ("Outro", 4, "Ebm7")]


def _arr(secs, style, title="", instrument="", available=ALL):
    cl, n = _events(secs)
    return sa.build(cl, n, style=style, seed=3, title=title, space=ch.musician_space(instrument),
                    player=ch.musician_player(instrument), available=available)


def _playing(arr):
    return [w for (_b, w) in arr.winds if w]


def test_curated_songs_get_their_own_band():
    assert sa.lineup("Bossa nova", title="Wave", available=ALL) == ("flute",)
    assert sa.lineup("Jazz swing", title="Tenor Madness", available=ALL) == ("tenor",)
    assert sa.lineup("Blues groove", title="Blue Monk", available=ALL) == ("trumpet", "trombone")
    assert set(sa.lineup("Funk groove", title="Superstition", available=ALL)) == {"trumpet", "tenor", "trombone", "baritone"}
    assert sa.lineup("Jewish ballad", title="Yerushalayim Shel Zahav", available=ALL) == ("tenor",)  # a modern ballad
    assert sa.lineup("Jewish ballad", title="Shalom Aleichem", available=ALL) == ("clarinet",)  # expressive traditional
    assert "trumpet" in sa.lineup("Klezmer groove", title="Am Yisrael Chai", available=ALL)  # energetic: brass


def test_not_every_instrument_plays_every_song_and_songs_differ():
    bands = {sa.lineup("Bossa nova", title=f"bossa {k}", available=ALL) for k in range(40)}
    assert all(len(b) <= 2 for b in bands) and len(bands) >= 3  # one or two winds, not the same for every bossa
    for k in range(40):
        assert len(sa.lineup("Jazz swing", title=f"jazz {k}", available=ALL)) <= 3
        assert "flute" not in sa.lineup("Blues groove", title=f"blues {k}", available=ALL)


def test_only_available_instruments_and_their_stand_ins():
    assert sa.lineup("Bossa nova", title="Wave", available=("clarinet", "tenor")) == ("clarinet",)  # flute's stand-in
    assert sa.lineup("Bossa nova", title="Wave", available=()) == ()
    arr = _arr(AABA, "Jazz swing", title="Tenor Madness", available=("tenor", "trumpet"))
    assert {w for ws in _playing(arr) for w in ws} == {"tenor"}  # the chosen band only, never everything available


def test_the_chosen_instruments_play_most_of_the_song():
    for secs, style, title in ((AABA, "Jazz swing", "Tenor Madness"), (AABA, "Bossa nova", "Wave"),
                               (FUNK, "Funk groove", "Superstition"), (AABA, "Blues groove", "Blue Monk")):
        arr = _arr(secs, style, title=title)
        assert len(_playing(arr)) >= 0.6 * len(arr.winds), (title, len(_playing(arr)), len(arr.winds))


def test_the_parts_breathe_rests_are_placed_not_the_default():
    # Owner 2026-12-12: "developed musical parts with natural rests, breathing, dynamics and interaction".
    for secs, style, title in ((AABA, "Bossa nova", "Wave"), (AABA, "Jazz swing", "Tenor Madness")):
        arr = _arr(secs, style, title=title)
        playing = [bool(w) for (_b, w) in arr.winds]
        assert any(not p for p in playing[1:]), title  # at least one placed rest after the opening
        assert 0.6 <= sum(playing) / len(playing) <= 0.9, (title, sum(playing), len(playing))


def test_a_lyrical_bossa_wind_accompanies_and_never_plays_a_second_lead_over_the_tune():
    arr = _arr(AABA, "Bossa nova", title="Wave")
    for (b, fig) in arr.figures:
        if b < 32:  # the head: countermelody, moving harmony, fills, breaths -- not melodic lines
            assert getattr(fig, "name", "") in ("counter", "moving_pad", "wind_fill", "rest", "line_answer"), (b, fig)


def test_a_wind_player_keeps_the_band_with_contrasting_parts_over_the_tune():
    piano = _arr(AABA, "Jazz swing", title="Donna Lee")
    tenor = _arr(AABA, "Jazz swing", title="Donna Lee", instrument="Tenor Saxophone")
    assert len(_playing(tenor)) >= 0.9 * len(_playing(piano))
    melody = {b for b in range(32)}
    busy = {"solo_line", "line", "line_answer", "ensemble", "call_response", "trade"}
    for (b, fig) in tenor.figures:
        if b in melody and b > 0:
            assert getattr(fig, "name", "") not in busy  # over the tune: countermelody and moving harmony
    assert tenor.extra_lu >= -0.5


def test_sections_develop_motifs_that_come_back():
    arr = _arr(FUNK, "Funk groove", title="Superstition")
    motifs = [s.motif for s in arr.specs if s.motif >= 0]
    assert motifs and len(set(motifs)) < len(motifs)  # a riff comes back in the later choruses


def test_the_arrangement_ends_and_is_part_of_the_take():
    arr = _arr(AABA, "Jazz swing", title="Donna Lee")
    assert getattr(arr.figures[-1][1], "name", "") == "ending"
    assert "+songarr3" in ch.take_tag(("trumpet", "tenor"))


def test_a_four_wind_section_has_its_fourth_part():
    """Owner 2026-12-12: remove the three-instrument limit (Superstition's baritone). The baritone doubles the
    section's lowest written part an octave down, inside its own range, in every section figure."""
    import backing_horn_arranger as A
    import backing_catalog_horn_lines as hl

    cl, n = _events(FUNK)
    arr = sa.build(cl, n, style="Funk groove", seed=3, title="Superstition", available=ALL)
    bars = [A.ArrBar(index=i, start_sec=i * 2.0, beat_sec=0.5, chords=((e["chord"], 0.0, 4.0),),
                     bar_in_section=e["bar_in_section"], section_bars=e["section_bars"]) for i, e in enumerate(cl)]
    w = arr.write(bars, swing=0.5, seed=3)
    assert set(w.notes) >= {"trumpet", "tenor", "trombone", "baritone"}
    bari = w.notes["baritone"]
    assert len(bari) >= 20
    lo, hi, _c = hl.WIND_HARMONY_RANGE["baritone"]
    assert all(lo <= x.midi <= hi for x in bari)
    assert min(x.midi for x in bari) < min(x.midi for x in w.notes["trombone"])


def test_catalog_review_genres_and_rock():
    """Catalog review 2026-12-12: no horns forced into country / classical / folk or most rock songs; reggae and soul
    get their idiomatic bands; curated rock songs keep the winds they have a place for."""
    assert sa.lineup("Pop groove", title="Take Me Home, Country Roads", genre="Country", available=ALL) == ()
    assert sa.lineup("Pop groove", title="Ode to Joy", genre="Classical", available=ALL) == ()
    assert sa.lineup("Rock groove", title="Hotel California", genre="Rock", available=ALL) == ()
    assert sa.lineup("Rock groove", title="Rockin' Around the Christmas Tree", genre="Rock", available=ALL) == ("tenor",)
    assert sa.lineup("Pop groove", title="One Love / People Get Ready", genre="Reggae", available=ALL) == (
        "trumpet", "tenor", "trombone")
    pops = [sa.lineup("Pop groove", title=f"pop {k}", genre="Pop", available=ALL) for k in range(60)]
    assert sum(len(b) == 1 for b in pops) >= 30  # mostly one colour instrument



def test_the_app_path_applies_the_catalog_genre_rules_in_the_songs_own_groove_only():
    """backing_audio passes only the title and artist: the arranger reads a built-in catalog song's genre itself. The
    genre rules count while the song plays in its own groove family, and never change the groove family's palette."""
    cl, n = _events(AABA)
    # A country ballad and a Beatles ballad in their own Ballad groove: no winds.
    assert sa.catalog_genre("Ballad", "Love Story", "Taylor Swift") == "Country"
    assert sa.build(cl, n, style="Ballad", seed=3, title="Love Story", artist="Taylor Swift", available=ALL) is None
    assert sa.build(cl, n, style="Ballad", seed=3, title="Yesterday", artist="The Beatles", available=ALL) is None
    # The musician takes Yesterday to Jazz swing: the jazz band plays.
    assert sa.catalog_genre("Jazz swing", "Yesterday", "The Beatles") == ""
    assert sa.build(cl, n, style="Jazz swing", seed=3, title="Yesterday", artist="The Beatles", available=ALL)
    # A pop ballad keeps the ballad palette (one soft colour), exactly as before the lookup.
    assert sa.catalog_genre("Ballad", "Perfect", "Ed Sheeran") == "Pop"
    for t, a in (("Perfect", "Ed Sheeran"), ("Sir Duke", "Stevie Wonder"), ("Wave", "Antonio Carlos Jobim")):
        style = {"Perfect": "Ballad", "Sir Duke": "Funk groove", "Wave": "Bossa nova"}[t]
        assert sa.lineup(style, title=t, seed=3, available=ALL,
                         catalog_genre=sa.catalog_genre(style, t, a)) == sa.lineup(style, title=t, seed=3, available=ALL)
    # A song the catalog does not know (Custom, Style Jam) is unaffected.
    assert sa.catalog_genre("Ballad", "My own tune", "") == ""


def _shift(chord, k):
    roots = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
    idx = {"C": 0, "C#": 1, "Db": 1, "D": 2, "D#": 3, "Eb": 3, "E": 4, "F": 5, "F#": 6, "Gb": 6, "G": 7, "G#": 8,
           "Ab": 8, "A": 9, "A#": 10, "Bb": 10, "B": 11}
    r = chord[:2] if len(chord) > 1 and chord[1] in "#b" else chord[:1]
    return roots[(idx[r] + k) % 12] + chord[len(r):]


def _write(secs, style, title, *, beat=0.5, k=0, instrument="", loops=1):
    import backing_horn_arranger as A

    cl, n = _events([(nm, bars, [_shift(c, k) for c in (ch_ if isinstance(ch_, (list, tuple)) else [ch_])])
                     for nm, bars, ch_ in secs], loops)
    arr = sa.build(cl, n, style=style, seed=3, title=title, space=ch.musician_space(instrument),
                   player=ch.musician_player(instrument), available=ALL)
    bars = [A.ArrBar(index=i, start_sec=i * 4 * beat, beat_sec=beat, chords=((e["chord"], 0.0, 4.0),),
                     bar_in_section=e["bar_in_section"], section_bars=e["section_bars"]) for i, e in enumerate(cl)]
    return arr, arr.write(bars, swing=0.5, seed=3)


def test_a_tempo_change_keeps_the_arrangement_and_moves_the_notes_with_the_beat():
    a1, w1 = _write(AABA, "Jazz swing", "Donna Lee", beat=0.5)
    a2, w2 = _write(AABA, "Jazz swing", "Donna Lee", beat=0.25)
    assert [getattr(f, "name", f) for _b, f in a1.figures] == [getattr(f, "name", f) for _b, f in a2.figures]
    for nm in w1.notes:
        assert abs(len(w1.notes[nm]) - len(w2.notes[nm])) <= 0.05 * len(w1.notes[nm])  # breaths can merge a note at speed
        assert max(x.start_sec for x in w2.notes[nm]) < max(x.start_sec for x in w1.notes[nm])


def test_a_key_change_keeps_the_arrangement_and_the_notes_follow_the_chords():
    a1, w1 = _write(AABA, "Bossa nova", "Wave", k=0)
    a2, w2 = _write(AABA, "Bossa nova", "Wave", k=5)
    assert [getattr(f, "name", f) for _b, f in a1.figures] == [getattr(f, "name", f) for _b, f in a2.figures]
    import backing_catalog_horn_lines as hl
    lo, hi, _c = hl.COUNTER_RANGE["flute"]
    assert [x.midi for x in w1.notes["flute"]] != [x.midi for x in w2.notes["flute"]]
    assert all(55 <= x.midi <= 92 for x in w2.notes["flute"])  # still inside the flute's playing range


def test_a_groove_change_gets_that_grooves_band_and_parts():
    assert sa.lineup("Bossa nova", title="Wave", available=ALL) == ("flute",)
    funk = sa.lineup("Funk groove", title="Wave", available=ALL)
    assert len(funk) >= 2 and "flute" not in funk  # a funk section, not the curated bossa flute
    arr = _arr(AABA, "Funk groove", title="Wave")
    assert {getattr(f, "name", "") for _b, f in arr.figures} & {"riff", "stabs"}


def test_a_single_playback_section_is_arranged_on_its_own():
    solo_only = [("Solo", 32, ["Dm7", "G7"])]
    arr = _arr(solo_only, "Jazz swing", title="Tenor Madness")
    names = [getattr(f, "name", "") for _b, f in arr.figures]
    assert any(n != "rest" for n in names) and any(n == "rest" for n in names)  # backgrounds with room
    bridge = _arr([("B", 8, ["Cmaj7", "A7"])], "Bossa nova", title="Wave")
    assert any(getattr(f, "name", "") != "rest" for _b, f in bridge.figures)


def test_every_practice_instrument_keeps_the_same_band():
    bands = {inst: tuple(sorted({w for _b, ws in _arr(AABA, "Jazz swing", title="Donna Lee", instrument=inst).winds for w in ws}))
             for inst in ("", "Piano", "Tenor Saxophone", "Alto Saxophone", "Trumpet", "Flute", "Violin")}
    assert len(set(bands.values())) == 1, bands  # the musician's instrument never removes a player from the band
