# Archtop jazz guitar (pickup)

Shinyguitar by Karoryfer Lecolds, played and mapped by D. Smolken (`sfzinstruments/karoryfer.shinyguitar`), commit `57243cca85277dbcc120ce17c6178032f93c80f3`. Released under CC0 1.0: see `LICENSE` (the library's own licence text, unchanged). Credit (a courtesy, not required):

> Archtop guitar samples from Shinyguitar by Karoryfer Lecolds, played and mapped by D. Smolken (github.com/sfzinstruments/karoryfer.shinyguitar), CC0 1.0.

The magnetic **pickup** signal (`Samples/electric/*_2.wav`, 44.1 kHz / 24-bit mono; the microphone set was
recorded at the same time and is not used). The amp and speaker are applied at render time, as for
`electric_guitar`.

**Kept:** all 17 recorded notes (MIDI 37-84, Db2-C6), layers vl1 / vl3 / vl4 (velocity 0.4 / 0.65 / 0.9), round robins rr1 and rr2 (102 files, `<note>_vl<layer>_<take>.flac`); `dead`: the muted strokes `mute_strings1-4` and `mute_string1-6` (rr1, 10 files); `release`: 5 fret-hand release noises (rr1 of e2, a2, c3, gb3, c4).

**Processing** (`tools/prepare_guitar_packs.py build archtop_guitar`): mono; started 4 ms before the onset with a 3 ms fade-in; the attack kept as played; cut 3.0 s after the onset (or where the note has died under -75 dB) with a 0.6 s natural-decay fade; normalised to a 0.95 peak; mono 16-bit FLAC. Every note's pitch was measured against its mapped note (a file more than half a semitone away is refused): `cents` runs -11.7 to +7.1 and is corrected on playback. `gain` brings each take to its layer's median pluck loudness (first 0.3 s), the layers kept within 9 dB of each other in their recorded order; dead strokes sit 4 dB and release noises 34 dB under the loudest layer.

Played by `backing_acoustic_guitar.py` when the song's instrumentation plan chooses this guitar and the section-by-section accompaniment is on.
