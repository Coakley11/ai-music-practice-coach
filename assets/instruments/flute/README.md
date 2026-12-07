# Flute

Flute from VS Chamber Orchestra 2: Community Edition (`sgossner/VSCO-2-CE`, commit
`440300901dfe9275fd84e0b7763af1f8443ae62e`; SFZ branch `6dd651d55dde97fd4028699be9d4481f26917891`), `Woodwinds/Flute`
(files `LDFlute_*`; the library does not name the player). Released under CC0: see `LICENSE` (the repository's own `LICENSE`
text, unchanged). The library's `Readme.txt` also *asks* (it is not a licence condition) that the samples are not sold
directly and that Versilian Studios / Sam Gossner be credited where applicable. Credit:

> Flute samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), http://vis.versilstudios.net/vsco-community.html, CC0 1.0.

Concert pitch C4-C7 (MIDI 60-96), 10 notes (C, E and A of each octave: 60, 64, 69, 72, 76, 81, 84, 88, 93, 96):

* `sus_<midi>_v<1|3>.flac` - `susNV` (straight, no vibrato), both recorded layers, one take, 19 files. C6 and E6 (84, 88)
  were recorded `v1` + `v2`: their `v2` is the loud layer there. C7 (96) has only `v1`.
* `stac_<midi>_v<1|2|3>[_r2].flac` - `stac`, recorded from A4 (69) up only: three layers x two round robins, C7 only `v1`-`v2`,
  46 files.
* **Low short notes:** below A4 nothing short was recorded, so the staccato zones C4 and E4 (60, 64) play the *head* of the
  `susNV` recording (the same `sus_60_*` / `sus_64_*` files, marked `"derived_from": "sustain"`, with their own staccato
  `gain`). Without them a short C4 would be the A4 staccato shifted down nine semitones. A flute sustain's attack is softer
  than a tongued staccato: listen to these.

* `vib_<midi>_v1[_r2].flac` - `susvib` (sustain WITH vibrato), 10 notes (C4-C7), one layer `v1`, second takes at C5, E5 and
  E6 (72, 76, 88): 13 files, `articulations.vibrato`, processed as the sustains and played at the loudness of the straight
  soft sustain (user-approved 2026-12-07). It is used selectively: `backing_horns.choose_vibrato` gives it only to the long
  (>= 1.2 beats and >= 0.8 s), soft notes of a pad or countermelody in a ballad, bossa or slow tune, never in fills, riffs,
  answers, fast passages or Funk / Rock, and never to every note of a phrase.

Left out: the expressive vibrato swells (`expvib`), and the `v4` staccato layer, which exists only at C5 (one zone with a layer
no other zone has would change tone note by note).

**Tuning:** sustains -0.3 to +0.1 cents, staccatos -2.6 to +5.0 cents; staccato `attack_cents` are kept (one take, `stac_76_v1_r2`,
starts 52 cents sharp; the flute does not use `steady_attacks`).

Made by `tools/prepare_wind_packs.py flute` from the 44.1 kHz / 24-bit stereo originals: the **left** channel only (a wide
spaced pair, L/R correlation -0.8 to +0.9, so a mono sum partly cancels; the left mic is 2.5 dB louder over the set), nothing
resampled, started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at most 3 dB over its body, sustains cut to 2.5 s from the onset with a 0.30 s fade-out, staccato notes cut below -60 dB with a 25 ms fade-out, normalised and written as mono 16-bit FLAC. Each note's pitch was measured against its note (all three libraries name middle C as C3) and checked for the octave; `cents` (corrected on playback), the loudness-evening `gain` (each layer brought to its median loudness, measured on the notes recorded in every layer; an articulation's layers squeezed into 8 dB, keeping their order) and each take's source file are in `manifest.json`. The low C4 and E4 sustains are
quiet in the recording (-48 to -51 dBFS body on the left mic) and are lifted by normalising; the 24-bit originals keep their
floor far below that.

Played by `backing_horns.py` (`instrument="flute"`) when `MUSIC_HORNS` is on; its backgrounds are lifted to the tenor's
loudness (`Horn.level`: sustain 1.47, staccato 2.06).
