# -*- coding: utf-8 -*-
"""Re-pin the expansion suites on the corrected facts.

The owner's corrections changed real facts about four songs, so thirteen of my
own assertions were pinning the superseded ones. Every edit here moves an
assertion onto the NEW fact; none loosens a check. Two gaps in my own tests
turned up while doing it and are closed:

  - Batch I carried key and tempo in its fixture dict but never asserted them,
    so Rude's wrong key (Bbm instead of Db) and wrong tempo (144 instead of 72)
    would not have been caught by that suite at all. Now asserted.
  - Rude's harmony is identical in every section by design, which needed a test
    saying so deliberately - otherwise a later "no two sections are the same"
    tidy-up would quietly break the song.

Also three wording changes to Sway's own note so it reads like the other three
stand-ins. Anchors are single lines on purpose: matching multi-line source
literals is what made the first attempt at this script brittle.
"""
from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

CURATED = "song_catalog/curated_songs.py"
G = "tests/test_catalog_expansion_batch_g_standards.py"
H = "tests/test_catalog_expansion_batch_h_latin.py"
I = "tests/test_catalog_expansion_batch_i_reggae_rock.py"

EDITS: list[tuple[str, str, str]] = [
    # ---------- Sway's note: wording only, no facts change ------------------
    (
        CURATED,
        '"groove ships. Not the label \'Samba\': that is a real groove "',
        '"groove ships, and it will not fix itself. It is a **stand-in**. "\n'
        '                  "**Why not the label \'Samba\':** that is a real groove "',
    ),
    (
        CURATED,
        '"nova is. No melody or lyric is reproduced."',
        '"nova is. **Note the key coincidence:** this and Besame Mucho are "\n'
        '                  "both in D minor because the sources say so, not because they "\n'
        '                  "were made to match. No melody or lyric is reproduced."',
    ),
    # ---------------------------- Batch G ----------------------------------
    (G, '"artist": "Hoagy Carmichael", "key": "F", "bpm": 80,',
        '"artist": "Hoagy Carmichael", "key": "F", "bpm": 80,'),  # no-op guard
    (G, '        "artist": "Charlie Parker", "key": "Ab", "bpm": 220,',
        '        # Rebuilt 2026-12-08 on a published bar-by-bar grid of the Indiana\n'
        '        # changes; 226 is the figure given for the 1947 Savoy recording.\n'
        '        "artist": "Charlie Parker", "key": "Ab", "bpm": 226,'),
    (G, '        "bars": {"A": 8, "B": 8, "A2": 8, "C": 8, "Solo": 32},',
        '        "bars": {"A1": 8, "B": 8, "A2": 8, "C": 8, "Solo": 32},'),
    (G, '        assert min(bpms) == 80 and max(bpms) == 220',
        '        assert min(bpms) == 80 and max(bpms) == 226'),
    (G, '        assert "weakest sourcing" in notes',
        '        assert "**Sourced:**" in notes and "Indiana" in notes'),
    (G, '        assert "could not obtain a citable bar-by-bar chart" in notes',
        '        assert "could not obtain a citable bar-by-bar chart" not in notes'),
    (G, '        assert "not as authoritative" in notes',
        '        assert "bar 8" in notes and "D7" in notes, "name the disputed bar"\n'
        '        assert "bar 28" in notes\n'
        '        assert "Corrected 2026-12-08" in notes, (\n'
        '            "a chart that was rebuilt should say so in the record"\n'
        '        )'),
    (G, '    def test_donna_lee_does_not_claim_sourced_harmony(self, by_title):\n'
        '        """The weakest sourcing in the batch must say so, not imply certainty."""\n'
        '        notes = (by_title["Donna Lee"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "high confidence" not in notes',
        '    def test_donna_lee_now_cites_its_harmony_and_its_open_questions(self, by_title):\n'
        '        """It used to carry the weakest sourcing in the batch - no citable\n'
        '        bar-by-bar chart at all. A published grid of the Indiana changes was\n'
        '        located, so the harmony is sourced now and what stays open is named.\n'
        '        """\n'
        '        notes = (by_title["Donna Lee"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "high confidence" not in notes'),
    (G, '        assert len(set(patterns.values())) == 4, patterns',
        '        assert len(set(patterns.values())) == 4, patterns\n'
        '        # And the opening must actually MOVE. The defect that prompted the\n'
        '        # rebuild was four bars of Abmaj7 inside the first eight.\n'
        '        a1 = by_title["Donna Lee"]["sections"]["A1"]\n'
        '        assert a1[:4] == ["Abmaj7", "F7", "Bb7", "Bb7"], a1[:4]\n'
        '        assert a1.count("Abmaj7") <= 2, a1'),
    # ---------------------------- Batch H ----------------------------------
    (H, '    @pytest.mark.parametrize("title", sorted(NEW_LATIN))\n'
        '    def test_thirty_two_bar_aaba_with_a_full_solo_chorus(self, by_title, title):\n'
        '        rec = by_title[title]\n'
        '        assert {s: len(c) for s, c in rec["sections"].items()} == {\n'
        '            "A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 32,\n'
        '        }',
        '    def test_besame_mucho_is_a_32_bar_aaba_with_a_full_solo_chorus(self, by_title):\n'
        '        assert {s: len(c) for s, c in by_title["Besame Mucho"]["sections"].items()} == {\n'
        '            "A1": 8, "A2": 8, "Bridge": 8, "A3": 8, "Solo": 32,\n'
        '        }\n'
        '\n'
        '    def test_sway_follows_its_sourced_verse_chorus_shape(self, by_title):\n'
        '        """Not AABA. The source gives a verse loop and a chorus that leaves\n'
        '        the tonic, so the chart is intro/verse/chorus/solo/outro."""\n'
        '        rec = by_title["Sway"]\n'
        '        assert {s: len(c) for s, c in rec["sections"].items()} == {\n'
        '            "Intro": 4, "Verse": 8, "Chorus": 8, "Solo": 16, "Outro": 4,\n'
        '        }\n'
        '        # The verse never leaves the tonic-dominant rock.\n'
        '        assert set(rec["sections"]["Verse"]) <= {"Dm6", "A", "A7"}\n'
        '        # The chorus does, and that is the whole point of it.\n'
        '        chorus = rec["sections"]["Chorus"]\n'
        '        for expected in ("C", "F", "Bb"):\n'
        '            assert expected in chorus, chorus\n'
        '        assert "Dm6" not in chorus'),
    (H, '    def test_the_two_new_songs_are_not_the_same_chart(self, by_title):\n'
        '        a = tuple(by_title["Besame Mucho"]["sections"]["A1"])\n'
        '        b = tuple(by_title["Sway"]["sections"]["A1"])\n'
        '        assert a != b\n'
        '        bridge_a = set(by_title["Besame Mucho"]["sections"]["Bridge"])\n'
        '        bridge_b = set(by_title["Sway"]["sections"]["Bridge"])\n'
        '        assert bridge_a != bridge_b, "the bridges are what separate them"\n'
        '        # Besame Mucho lifts to the relative major; Sway stays minor.\n'
        '        assert any(c.startswith(("Fmaj", "Bbmaj")) for c in bridge_a)\n'
        '        assert not any(c.startswith(("Fmaj", "Bbmaj")) for c in bridge_b)',
        '    def test_the_two_new_songs_are_not_the_same_chart(self, by_title):\n'
        '        """They share a key - both D minor, because their sources say so - and\n'
        '        nothing else: different forms, different sections, different harmony."""\n'
        '        besame = by_title["Besame Mucho"]["sections"]\n'
        '        sway = by_title["Sway"]["sections"]\n'
        '        assert set(besame) != set(sway)\n'
        '        assert tuple(besame["Solo"]) != tuple(sway["Solo"])\n'
        '        # Besame Mucho turns on its minor iv; Sway has no Gm anywhere now.\n'
        '        assert any("Gm" in c for bars in besame.values() for c in bars)\n'
        '        assert not any("Gm" in c for bars in sway.values() for c in bars)\n'
        '        # Besame Mucho lifts in a major-key bridge; Sway lifts in its chorus.\n'
        '        assert any(c.startswith(("Fmaj", "Bbmaj")) for c in besame["Bridge"])\n'
        '        assert "F" in sway["Chorus"]'),
    (H, '    def test_sway_admits_its_harmony_is_unsourced(self, by_title):\n'
        '        notes = (by_title["Sway"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "sourcing here is weak" in notes\n'
        '        assert "no reliable transcription" in notes\n'
        '        assert "Quien sera" in notes, "the Spanish original should be credited"',
        '    def test_sway_records_the_source_disagreement(self, by_title):\n'
        '        """Its harmony is sourced now, but a second reference puts the whole\n'
        '        tune in G minor with a different chord set. That belongs on the\n'
        '        record, not quietly dropped for being inconvenient."""\n'
        '        notes = (by_title["Sway"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "sourcing here is weak" not in notes\n'
        '        assert "source disagreement" in notes\n'
        '        assert "G minor" in notes, "the rejected reading must be named"\n'
        '        assert "Quien sera" in notes, "the Spanish original should be credited"\n'
        '        assert "Corrected 2026-12-08" in notes'),
    # ---------------------------- Batch I ----------------------------------
    (I, '    "Rude": {\n'
        '        "artist": "MAGIC!", "key": "Bbm", "bpm": 144,\n'
        '        "genres": ["Reggae", "Pop"],\n'
        '    },',
        '    "Rude": {\n'
        '        # Corrected 2026-12-08. Every reference gives Db major as the tonal\n'
        '        # centre; Bb minor is its relative minor, which is why sources split.\n'
        '        # 144 is the recording pulse and 72 the half-time count, and at one\n'
        '        # chord per bar 72 is what produces the feel the record has.\n'
        '        "artist": "MAGIC!", "key": "Db", "bpm": 72,\n'
        '        "genres": ["Reggae", "Pop"],\n'
        '    },'),
    (I, '    @pytest.mark.parametrize("title", sorted(BATCH_I))\n'
        '    def test_memberships_in_order(self, by_title, title):\n'
        '        assert song_genres(by_title[title]) == BATCH_I[title]["genres"]',
        '    @pytest.mark.parametrize("title", sorted(BATCH_I))\n'
        '    def test_memberships_in_order(self, by_title, title):\n'
        '        assert song_genres(by_title[title]) == BATCH_I[title]["genres"]\n'
        '\n'
        '    @pytest.mark.parametrize("title", sorted(BATCH_I))\n'
        '    def test_key_and_tempo(self, by_title, title):\n'
        '        """The fixture carried these but nothing asserted them, so Rude\'s\n'
        '        wrong key and tempo would not have failed this suite at all."""\n'
        '        rec = by_title[title]\n'
        '        assert rec["key"] == BATCH_I[title]["key"]\n'
        '        assert (rec["extensions"] or {})["default_bpm"] == BATCH_I[title]["bpm"]'),
    (I, '    def test_no_woman_no_cry_is_the_only_high_confidence_chart_here(self, by_title):\n'
        '        notes = (by_title["No Woman, No Cry"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "high confidence" in notes\n'
        '        for title in ("One Love / People Get Ready", "Rude"):\n'
        '            other = (by_title[title]["extensions"] or {})["arrangement_notes"]\n'
        '            assert "high confidence" not in other, title\n'
        '            assert "harmonic sourcing is weak" in other, title',
        '    def test_every_chart_here_now_cites_a_source(self, by_title):\n'
        '        """All three started with unsourced harmony. References were located\n'
        '        for One Love and Rude, so neither still claims its harmony is ours."""\n'
        '        for title in sorted(BATCH_I):\n'
        '            notes = (by_title[title]["extensions"] or {})["arrangement_notes"]\n'
        '            assert "**Sourced:**" in notes, title\n'
        '            assert "harmonic sourcing is weak" not in notes, title\n'
        '        assert "high confidence" in (\n'
        '            by_title["No Woman, No Cry"]["extensions"] or {})["arrangement_notes"]'),
    (I, '    def test_disputed_keys_name_the_alternative(self, by_title):\n'
        '        one_love = (by_title["One Love / People Get Ready"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "key is disputed" in one_love\n'
        '        rude = (by_title["Rude"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "key is disputed" in rude\n'
        '        assert "B minor" in rude, "the semitone-apart alternative must be named"',
        '    def test_one_love_now_cites_the_published_key(self, by_title):\n'
        '        notes = (by_title["One Love / People Get Ready"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "original published key as B flat major" in notes\n'
        '        assert "G minor in the verse is therefore confirmed" in notes\n'
        '        assert "Corrected 2026-12-08" in notes\n'
        '\n'
        '    def test_rude_records_the_relative_minor_ambiguity(self, by_title):\n'
        '        """Db major is the tonal centre and Bb minor is its relative minor.\n'
        '        That relationship is WHY the sources split, so it is on the record\n'
        '        rather than resolved silently."""\n'
        '        notes = (by_title["Rude"]["extensions"] or {})["arrangement_notes"]\n'
        '        assert "D flat major" in notes\n'
        '        assert "relative" in notes and "minor" in notes\n'
        '        assert "B flat minor" in notes, "the rejected reading must be named"\n'
        '        assert "Corrected 2026-12-08" in notes\n'
        '        assert "144" in notes and "72" in notes, "both tempo readings"\n'
        '\n'
        '    def test_rudes_harmony_is_identical_in_every_section_on_purpose(self, by_title):\n'
        '        """A theory text uses this song as its example of sections that differ\n'
        '        by texture while the harmony barely moves. A later tidy-up that made\n'
        '        sections differ would break the song, so this pins the sameness."""\n'
        '        rec = by_title["Rude"]\n'
        '        loop = ["Gbmaj7", "Ab", "Dbmaj7", "Bbm7"]\n'
        '        for section in ("Intro", "Outro"):\n'
        '            assert rec["sections"][section] == loop, section\n'
        '        for section in ("Verse", "Pre-Chorus", "Chorus"):\n'
        '            assert rec["sections"][section] == loop * 2, section\n'
        '        assert rec["sections"]["Solo"] == loop * 4'),
]


def main() -> None:
    bodies: dict[str, list] = {}
    for path, old, _new in EDITS:
        if path not in bodies:
            src = (ROOT / path).read_text(encoding="utf-8")
            bodies[path] = [ROOT / path,
                            "\r\n" if "\r\n" in src else "\n",
                            src.replace("\r\n", "\n")]
        if bodies[path][2].count(old) != 1:
            raise SystemExit(
                f"{path}: {bodies[path][2].count(old)} matches for {old[:70]!r}")
    for path, old, new in EDITS:
        if old == new:
            continue
        bodies[path][2] = bodies[path][2].replace(old, new)
    for path, (p, eol, body) in bodies.items():
        p.write_text(body.replace("\n", eol) if eol == "\r\n" else body, encoding="utf-8")
        print(f"  {path}: written")
    print("done")


if __name__ == "__main__":
    main()
