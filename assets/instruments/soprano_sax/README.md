# Soprano saxophone

Soprano saxophone from "Sax Soprano single notes" by MTG (Music Technology Group, Universitat Pompeu Fabra; good-sounds.org
dataset; Neumann U87; tuning reference A = 442 Hz per Freesound's metadata), https://freesound.org/people/MTG/packs/20251/,
as trimmed and mapped by kinwie in MTG Solo Saxophones (https://github.com/sfzinstruments/MTG.SoloSax).

Licences: the samples are MTG's, on Freesound under **CC BY 3.0** (https://creativecommons.org/licenses/by/3.0/; every
sound in the pack is labelled "Attribution"); kinwie's trimming and mapping in MTG Solo Saxophones
(`sfzinstruments/MTG.SoloSax`, commit `b494d256549b3d088fdec176ce82867f8a1f58b2`) is **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/; `LICENSE` here is that repository's licence text, unchanged). Both allow
commercial use, modification and redistribution, **on condition of credit**: this line must go wherever these samples go,
and should appear in the app's credits:

> Soprano saxophone samples: "Sax Soprano single notes" by MTG (Music Technology Group, Universitat Pompeu Fabra; good-sounds.org), https://freesound.org/people/MTG/packs/20251/, licensed CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/); trimmed and mapped by kinwie in "MTG Solo Saxophones" (https://github.com/sfzinstruments/MTG.SoloSax), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Edited for this app: cut, faded, converted to mono 16-bit FLAC, level and tuning offsets measured.

What was changed (the "edited" in the credit): each recording cut to 2.5 s from its onset with fades, one channel, resampled
48 kHz -> 44.1 kHz, converted to mono 16-bit FLAC, normalised; its tuning offset and level were measured and stored in
`manifest.json` (`cents`, `gain`) and are applied on playback. MTG does not endorse this app.

Sustain only (straight tone, no vibrato), concert Ab3-E6 (MIDI 56-88):

* `sus_<midi>_<p|f>.flac` - every whole tone, MIDI 56, 58, ... 88 (17 notes), both recorded files (`sop_p_NN`, `sop_f_NN`).
  They are **not dynamics** (1-2.5 dB apart, nearly the same brightness), so they are two round-robin takes of **one layer**,
  each brought to the layer's median loudness. 34 files. The app's horn gain makes the dynamics.

Left out: the odd semitones (played from the note a semitone away), the breath and key-click noises. No staccato was recorded:
`backing_horns` plays a short note from the head of the sustain recording with the staccato attack and release.

**Tuning:** the recordings sit -1.7 to +37.7 cents from A = 440 (sharper going up: A = 442 accounts for +8 cents, the rest
is the instrument and player). Each take's `cents` was measured (searched over +-0.8 semitone, octave-checked) and agrees with
kinwie's SFZ `tune=` values (median 2.7 cents, at most 9.5 cents apart). Playback corrects it, so rendered notes measure within
2.5 cents; a correction of up to 38 cents also moves the formants slightly (listen to the top octave).

Made by `tools/prepare_wind_packs.py soprano_sax` from the 48 kHz / 24-bit mono FLACs: resampled to 44.1 kHz,
started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at most 3 dB over its body, sustains cut to 2.5 s from the onset with a 0.30 s fade-out, normalised and written as mono 16-bit FLAC. Each note's pitch was measured against its note (all three libraries name middle C as C3) and checked for the octave; `cents` (corrected on playback), the loudness-evening `gain` (each layer brought to its median loudness, measured on the notes recorded in every layer; an articulation's layers squeezed into 8 dB, keeping their order) and each take's source file are in `manifest.json`.

Played by `backing_horns.py` (`instrument="soprano"`) when `MUSIC_HORNS` is on. Its backgrounds measured within 0.7 dB of the
tenor's, so it has no level trim.
