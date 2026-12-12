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
    assert "+songarr2" in ch.take_tag(("trumpet", "tenor"))
