# Baritone saxophone

Baritone saxophone from "Sax Baritone single notes" by MTG (Music Technology Group, Universitat Pompeu Fabra; good-sounds.org
dataset), https://freesound.org/people/MTG/packs/20253/, as trimmed and mapped by kinwie in MTG Solo Saxophones
(https://github.com/sfzinstruments/MTG.SoloSax).

Licences: the samples are MTG's, on Freesound under **CC BY 3.0** (https://creativecommons.org/licenses/by/3.0/; every
sound in the pack is labelled "Attribution"); kinwie's trimming and mapping in MTG Solo Saxophones
(`sfzinstruments/MTG.SoloSax`, commit `b494d256549b3d088fdec176ce82867f8a1f58b2`) is **CC BY 4.0**
(https://creativecommons.org/licenses/by/4.0/; `LICENSE` here is that repository's licence text, unchanged). Both allow
commercial use, modification and redistribution, **on condition of credit**: this line must go wherever these samples go,
and should appear in the app's credits:

> Baritone saxophone samples: "Sax Baritone single notes" by MTG (Music Technology Group, Universitat Pompeu Fabra; good-sounds.org), https://freesound.org/people/MTG/packs/20253/, licensed CC BY 3.0 (https://creativecommons.org/licenses/by/3.0/); trimmed and mapped by kinwie in "MTG Solo Saxophones" (https://github.com/sfzinstruments/MTG.SoloSax), CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/). Edited for this app: cut, faded, converted to mono 16-bit FLAC, level and tuning offsets measured.

What was changed (the "edited" in the credit): each recording cut to at most 2.5 s from its onset with fades, one channel,
resampled 48 kHz -> 44.1 kHz, converted to mono 16-bit FLAC, normalised; its tuning offset and level were measured and stored
in `manifest.json` (`cents`, `gain`) and are applied on playback. MTG does not endorse this app.

Sustain only (straight tone), concert C2-A4 (MIDI 36-69):

* `sus_<midi>_<p|m|f>.flac` - every whole tone, MIDI 36, 38, ... 68 (17 notes; A4 is played from G#4, a semitone up), all
  recorded files (`bar_p_NN`, `bar_m_NN`, `bar_f_NN`; `p` was not recorded at C2 and D2). They are **not dynamics** (within
  about 1.5 dB), so they are round-robin takes of **one layer** (three per note, two at C2 and D2), each brought to the
  layer's median loudness. 49 files.

**Short recordings.** The notes are 1.6-4.2 s long as recorded, the upper `f` takes only 1.6-2.4 s, so many files are
shorter than the usual 2.5 s cut (1.64-2.50 s here, each with the standard 0.30 s fade-out). A note held longer continues on
the horn player's crossfaded loop of the steady part, which is short on these files: listen to whole notes at slow tempos.

Left out: the odd semitones, the breath and key-click noises. No staccato was recorded: `backing_horns` plays a short note from
the head of the sustain recording with the staccato attack and release.

**Tuning:** the recordings sit -19.8 to +31.5 cents from A = 440 (flat around MIDI 50-52, sharp above 62). Each take's `cents`
was measured (searched over +-0.8 semitone, octave-checked) and agrees with kinwie's SFZ `tune=` values (median 0.9 cents, at
most 4.1 cents apart); playback corrects it.

Made by `tools/prepare_wind_packs.py baritone_sax` from the 48 kHz / 24-bit mono FLACs: resampled to 44.1 kHz,
started 4 ms before the onset with a 3 ms fade-in, a sustain's attack held to at most 3 dB over its body, sustains cut to 2.5 s from the onset with a 0.30 s fade-out, normalised and written as mono 16-bit FLAC. Each note's pitch was measured against its note (all three libraries name middle C as C3) and checked for the octave; `cents` (corrected on playback), the loudness-evening `gain` (each layer brought to its median loudness, measured on the notes recorded in every layer; an articulation's layers squeezed into 8 dB, keeping their order) and each take's source file are in `manifest.json`.

Played by `backing_horns.py` (`instrument="baritone"`) when `MUSIC_HORNS` is on. Its backgrounds measured within 1.2 dB of the
tenor's, so it has no level trim.
