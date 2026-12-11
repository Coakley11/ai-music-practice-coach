# Alto saxophone

Alto saxophone from Weresax by Karoryfer Lecolds (`sfzinstruments/karoryfer.weresax`, commit
`a4d756b21d2a573aca0d840cce7e71ba5effd4c6`; the CC0 licence was added in commit `8cdbcf4f06`, 2022-11-04). Released under CC0:
see `LICENSE` (the repository's own `LICENSE` text, unchanged). The readme: "royalty-free for all commercial and
non-commercial use. Copyright 2015, 2018 Karoryfer Lecolds." No credit is required; given anyway:

> Optional (not required): Alto saxophone samples from Weresax by Karoryfer Lecolds (github.com/sfzinstruments/karoryfer.weresax), CC0 1.0.

**It is an alto (measured).** Karoryfer's shop page lists Weresax as "tenor sax samples"; the repository readme, the folder
name (`Samples/alto`) and the recordings say alto. Every condenser note was pitch-measured and octave-checked: the lowest file
(`db2`) is Db3 (MIDI 49, +0.1 / +0.4 cents) and the highest (`ab4`) is Ab5 (MIDI 80, +0.7 / +0.2 cents), chromatic in
between: exactly the alto's normal range (written Bb3-F6). A tenor's would be Ab2-E5. Not checked by ear.

Sustain only, concert Db3-Ab5 (MIDI 49-80):

* `sus_<midi>_<p|f>.flac` - every whole tone, MIDI 49, 51, ... 79 (16 notes; Ab5 is played from G5, a semitone up), both
  recorded layers (`p` and `f`: genuine dynamics, `f` brighter and 1-6 dB louder), round robin 1, the clean condenser mic
  (`_cnd`) only. 32 files.

Left out: the second round robin (recorded at only three notes in the download), the overdriven dynamic mic (`_dnm`, a
possible later "gritty" variant), and the library's synthesised vibrato (an SFZ feature, not audio). No staccato was
recorded: `backing_horns` plays a short note from the head of the sustain recording with the staccato attack and release.

**Tuning:** -0.5 to +0.4 cents; the pitch within a note is unusually steady (the sourcing notes: 0.3-1.3 cents deviation),
which may be a controlled straight tone or editing; listen for sterility.

Made by `tools/prepare_wind_packs.py alto_sax` from the 44.1 kHz / 24-bit mono originals, nothing resampled,
started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at most 3 dB over its body, sustains cut to 2.5 s from the onset with a 0.30 s fade-out, normalised and written as mono 16-bit FLAC. Each note's pitch was measured against its note (all three libraries name middle C as C3) and checked for the octave; `cents` (corrected on playback), the loudness-evening `gain` (each layer brought to its median loudness, measured on the notes recorded in every layer; an articulation's layers squeezed into 8 dB, keeping their order) and each take's source file are in `manifest.json`. The recordings end abruptly (made for a sampler envelope); the 2.5 s cut and fade remove that.

Played by `backing_horns.py` (`instrument="alto"`) when `MUSIC_HORNS` is on. Its backgrounds measured within 0.6 dB of the
tenor's, so it has no level trim.
