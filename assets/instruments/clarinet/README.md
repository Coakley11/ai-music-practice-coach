# Clarinet

Clarinet from VS Chamber Orchestra 2: Community Edition (`sgossner/VSCO-2-CE`, commit
`440300901dfe9275fd84e0b7763af1f8443ae62e`; SFZ branch `6dd651d55dde97fd4028699be9d4481f26917891`), `Woodwinds/Clarinet`
(files `DCClar_*`; the library does not name the player or the instrument). Released under CC0: see `LICENSE` (the
repository's own `LICENSE` text, unchanged). The library's `Readme.txt` also *asks* (it is not a licence condition) that the
samples are not sold directly and that Versilian Studios / Sam Gossner be credited where applicable. Credit:

> Clarinet samples from VS Chamber Orchestra 2: Community Edition by Versilian Studios (recorded by Sam Gossner & Simon Dalzell; sample cutting by Elan Hickler/Soundemote), http://vis.versilstudios.net/vsco-community.html, CC0 1.0.

Two articulations, concert pitch D3-F6 (MIDI 50-89), 11 notes three to five semitones apart (50, 53, 58, 62, 65, 70, 74, 77,
82, 86, 89), so a note between them is played up to 2.5 semitones from its recording:

* `sus_<midi>_v<1|2|3>.flac` - `susLong`, all three recorded layers (genuine dynamics: soft, medium, loud), one take, 33 files.
* `stac_<midi>_v<1|2|3>[_r2].flac` - `stac`, all three layers, two takes each (round robins 1 and 2), 64 files; D6 (86) has
  no soft layer.

**Mislabelled file, remapped.** The `susLong` files named `F#5` (VSCO's naming: MIDI 90) sound F6 (MIDI 89): measured
+0.3 / +1.1 / -2.1 cents from F6, and VSCO's own `ClarinetSus.sfz` maps them to `pitch_keycenter=89`. They are kept as
`sus_89_v*.flac`, so the top of the range is a real F6 recording rather than a missing note. (The staccato `F5` files are
named correctly and are also MIDI 89.)

**Tuning.** Sustains read -2.1 to +5.5 cents. The staccato takes read -50.6 to +10.4 cents over their first 60-300 ms (the
louder takes are 20-50 cents flat, as the sourcing notes found); every take's `cents` corrects it on playback. Each staccato
take also has `attack_cents`: the pitch of its first 20-80 ms against the note, after its own `cents` correction (as the
trumpet's). Two takes stray more than 30 cents (`stac_58_v1` -33.0, `stac_89_v1_r2` -46.2); `backing_horns` plays the
clarinet with `steady_attacks`, so a short note skips them when its layer has a steadier take.

Made by `tools/prepare_wind_packs.py clarinet` from the 44.1 kHz / 16-bit stereo originals: the **left** channel only (the
pair is spaced, L/R correlation near zero on high notes, so a mono sum comb-filters; the left mic is 1.8 dB louder over the
set, and on the right mic D3's loud note fails the octave check), nothing resampled, started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at most 3 dB over its body, sustains cut to 2.5 s from the onset with a 0.30 s fade-out, staccato notes cut below -60 dB with a 25 ms fade-out, normalised and written as mono 16-bit FLAC. Each note's pitch was measured against its note (all three libraries name middle C as C3) and checked for the octave; `cents` (corrected on playback), the loudness-evening `gain` (each layer brought to its median loudness, measured on the notes recorded in every layer; an articulation's layers squeezed into 8 dB, keeping their order) and each take's source file are in `manifest.json`.
Nothing is pitch shifted.

Played by `backing_horns.py` (`instrument="clarinet"`) when `MUSIC_HORNS` is on; its backgrounds are trimmed to the
tenor's loudness (`Horn.level`: staccato 0.8).
