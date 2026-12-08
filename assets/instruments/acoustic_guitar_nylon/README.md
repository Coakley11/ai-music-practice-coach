# Nylon-string (classical) guitar

Meta Nylon Guitar, Meta Open Sound (`facebookincubator/Meta-open-sound`, `systems/instruments/meta-nylon-guitar`), commit `514c926efecdb3c7812bf00eedf8e5c8d61dd681`. Released under CC0 1.0: see `LICENSE` (the library's own licence text, unchanged). Credit (a courtesy, not required):

> Nylon-string guitar samples from Meta Nylon Guitar, Meta Open Sound (github.com/facebookincubator/Meta-open-sound), CC0 1.0.

From the 48 kHz / 24-bit stereo WAVs of release `meta-nylon-guitar-v1.0.0` (asset `meta-open-sound-meta-nylon-guitar-wav.zip`).
CC0 grants no trademark rights: Meta's name is used here only to say where the recordings came from.

**Kept:** 22 zones, MIDI 40-82 every 2 semitones (range 40-83), all three recorded layers, one take each (66 files, `<note>_v<1|2|3>.flac`).
Layers (softest first): velocity 0.35 = fingerstyle (Vel01Finger), velocity 0.6 = light pick (Vel02Pick), velocity 0.85 = firm pick (Vel03Pick).

**One string per zone** (first position: the lowest string reaching the note at fret 4 or below, the high E
string from E4 up; each take's `string` and `source_file` say which):

| Zones (MIDI) | String |
|---|---|
| 40, 42, 44 | LowE |
| 46, 48 | A |
| 50, 52, 54 | D |
| 56, 58 | G |
| 60, 62 | B |
| 64, 66, 68, 70, 72, 74, 76, 78, 80, 82 | HighE |

No dead strokes and no release noises were recorded (`dead` and `release` are empty).
The layer names are techniques, not only levels: fingerstyle is the bossa sound. The high E string reads
progressively flat up the neck; every take's measured `cents` corrects it on playback.

**Processing** (`tools/prepare_guitar_packs.py build acoustic_guitar_nylon`): L+R summed, resampled 48 kHz -> 44.1 kHz; started 4 ms before the onset with a 3 ms fade-in; the attack kept as played; cut 4.0 s after the onset at or below MIDI 59 and 3.0 s above (or where the note has died under -75 dB) with a 0.6 s natural-decay fade; normalised to a 0.95 peak; mono 16-bit FLAC. Every note's pitch was measured against its mapped note (a file more than half a semitone away is refused): `cents` runs -29.9 to +4.2 and is corrected on playback. `gain` brings each take to its layer's median pluck loudness (first 0.3 s), the layers kept within 9 dB of each other in their recorded order.

Played by `backing_acoustic_guitar.py` when the song's instrumentation plan chooses this guitar and the section-by-section accompaniment is on.
