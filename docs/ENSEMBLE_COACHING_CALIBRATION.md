# What the recording coach can and cannot hear (calibration, 2026-12-17)

The limits in `multitrack_time_feel`, `multitrack_stem_coaching` and `multitrack_stem_ensemble` were set on one half of
the material below and checked on the other half. The material is used for analysis only; nothing of it ships with the app.

- 372 drum performances by professional drummers playing to a click (Groove MIDI Dataset, Google Magenta, CC BY 4.0).
- 431 transcribed jazz solos by well-known soloists, with beats and chords (Weimar Jazz Database, ODbL). Each solo was
  moved onto an even beat, which keeps the player's own placement against the rhythm section.
- The same performances with deliberate errors added, and the two kinds rendered to audio to test the whole chain.

## Time (held-out half)

| What was played | Drums: judged correctly | Solo lines: judged correctly / wrongly / "cannot tell" |
|---|---|---|
| The real performance (should be "steady") | 96 % (178 of 186); wrongly flagged 3 % | 51 % / 2 % / 47 % |
| 3 % too fast all the way | 98 % noticed | 47 % / 5 % / 48 % |
| 3 % too slow all the way | 99 % noticed | 45 % / 4 % / 51 % |
| Speeds up by 6 % | 98 % noticed | 44 % / 6 % / 50 % |
| Slows down by 6 % | 99 % noticed | 42 % / 7 % / 51 % |
| Tempo wanders by 5 % | 67 % noticed, 33 % "cannot tell" | 20 % / 8 % / 73 % |
| Random 30 ms errors on every note | 16 % "loose", 37 % "no clear beat", 47 % not noticed | 0 % / 4 % / 96 % |
| Random 50 ms errors on every note | 98 % noticed ("loose" or "no clear beat") | 0 % / 0 % / 100 % |

"Wrongly" for a changed performance means the change was missed or given the wrong direction. The previous version
(a fixed eighth-note grid) called 38 % of the same real drummers steady.

**Reliable:** steady time, rushing, dragging, speeding up and slowing down for drums and rhythm parts; the same for
solo lines when the beat is clear. Swing, syncopation, rests, fills and changes between eighths and sixteenths do not
count as errors.
**Approximate:** small random unevenness (30 ms) is often not noticed; where exactly a tempo change starts (about two bars).
**Not judged:** freely played or very dense solo lines, takes under 16 beats, parts with fewer than 16 notes. The report
says so under "Details" and makes no claim. Being early or late by a constant amount is called a feel, not a mistake,
and is mentioned only beyond 80 ms: real soloists sit anywhere from 35 ms ahead to 75 ms behind.

## Volume

Real soloists vary by 1.4-6 dB from note to note and by 2-9 dB from phrase to phrase. Single notes are pointed out only
above 6.5 dB of note-to-note variation; slow changes are called shape. Professional drummers show 11-42 dB between soft
and loud hits; drums are called flat only below 5 dB.
**Approximate:** loudness depends on the microphone, its distance and automatic gain.

## Pitch (flute, saxophones, clarinet, trumpet, trombone, voice, violin only)

Notes are searched where the instrument really sounds. (Until 2026-12-17 saxophones, clarinet and trumpet were searched in
their written range, so the low notes of a tenor were never heard.) On rendered lines with known tuning the average tuning is read within 2 cents and about 8 of 10 notes are found
(fast passages lose the most). **Reliable:** overall sharp or flat beyond 15 cents with at least six clear notes.
**Approximate:** vibrato against unsteadiness - the report says which it might be.
**Never judged:** piano, guitar and other chords, bass, drums.

## Phrasing and space

A wind or voice part is told about breathing only after 18 seconds without a rest (99 % of real solos stay below).
Rests are never reported as a problem. Two lead lines are called crowded only when both play at least 2.5 notes a second
with different rhythms in several places; playing the same rhythm together is recognised as playing in harmony.

## Balance

Levels are compared while each part plays, at its mixer setting, with low frequencies counted less. **Approximate:** there
was no set of professionally judged mixes to check against, so only large differences are reported (9-12 dB above
everyone else; a lead 12 dB or another part 16 dB below the loudest). Drums are compared by their hits, with a fixed 12 dB allowance
for short sounds - an estimate.

## Song and chords (song-aware coaching)

Real soloists play a chord note on only about 53 % of strong or long notes, so a percentage is never shown and a low one is
never criticised. "Your line follows the chords" needs the line to fit this song's chords clearly better than other bars of
the same song: said for 61 % of real solos, never when the chords were moved by a half step or a tritone, and for 13 % when
the chart was one bar late.

## Speed

The pitch tracker's decoder was replaced by one that gives the same result (tested for equality against librosa) and skips
impossible moves. Each recording is decoded and measured once per session; a new level, focus or mixer setting does not
measure it again.

## A recording at another tempo (added 2026-12-17)

A file played at 130 BPM and placed in a 160 BPM project used to be told it "runs slightly ahead": on real players
whose project tempo was set wrong on purpose, 94-100 % of drummers got a false timing finding. The timing step now
first asks whether the notes follow an even pulse that the project's tempo cannot produce. If so, nothing is compared
with its beat, bars or chords, and the report says so in one sentence.

| Real performances (analysis only) | recognised as another tempo |
|---|---|
| 372 drummers in tempo | 1 (0.3 %) |
| 431 jazz solos in tempo | 0 |
| drummers 3 % too fast | 0 (still reported as too fast) |
| drummers slowing down by 12 % | 2 % |
| drummers, project tempo 8-23 % wrong | 95-98 % |
| drummers, project tempo 40 % too high / 25 % too low | 33 % / 30 % |
| jazz solos, project tempo wrong | 33-43 % (most of the others are "not judged") |

Limits: at some ratios (for example 4:3 or 7:5) the notes also fit the project's triplets or sixteenths and can still
be read as slightly slow or fast. When one recording of a session clearly follows another tempo and none is steady in
the project's, the others are not compared with it either.

## A recording close to, but not on, the project's tempo (2026-12-17)

The "another tempo" rule above only catches clear cases. A take played at, say, 3-5 % off the project's tempo (or at a
tempo that happens to alias with its beat, such as 4/3) still looked like "slightly fast" or "slightly slow" - and was
reported as rushing or dragging. Rhythm and tempo-setting cannot be told apart from the notes alone.

`TimeFeel.peak_off` is how far the take's strongest even pulse sits from a whole multiple of the project's beat.
Real players in the project's tempo keep it within 2 % (124 of 124 drummers, 83 % of 108 jazz soloists; the other
soloists are rhythmically free, not steady). A steady constant offset is therefore reported as `tempo_unsure`
("cannot be told from a different tempo, so timing is not judged"), never as rushing/dragging; `moves`/`loose` are
withheld when the pulse is more than 6 % off the beat. Speeding up or slowing down *through* the take is still
reported (the pulse smears; a 12 % slow-down was found in 96 % of drummers, 32-37 % of soloists, unchanged).

Same real performances, the project tempo set to a multiple of the real tempo (a timing complaint per 100 takes):

| Project tempo x | drummers before | after | soloists before | after |
|---|---|---|---|---|
| 0.75 / 0.80 / 0.85 | 17 / 26 / 57 | 2 / 3 / 0 | 4 / 1 / 7 | 1 / 0 / 1 |
| 0.95 / 1.03 / 1.05 | 72 / 100 / 100 | 0 / 3 / 0 | 47 / 42 / 44 | 2 / 1 / 1 |
| 1.30 / 1.40 | 67 / 67 | 0 / 1 | 4 / 5 | 0 / 1 |
| in tempo | 0 | 0 | 2 | 2 |

The cost: a take that is really 2-6 % fast or slow all the way through is now told "cannot tell" instead of "you
rush". An honest "cannot tell" was chosen over a confident claim that is wrong most of the time.

The "another tempo" rule's second branch (sixteenths that look like triplets) also requires that the project's own pulse is not the stronger one: a drummer who slows down or rushes through a swung pattern smears the beat and was mistaken for another tempo (known-truth case: 7 % slower over the second half of 46 s). Cost on real data: recognised at x1.40 33 % -> 25 %, nothing else changes.
