# Intelligent instrumentation for every song source — design proposal (2026-12-05, for approval)

User requirement (2026-12-05): the newer instruments and arrangements play on Catalog, Custom and Composition songs,
Style Jam and Jam Session Generator jams — chosen per song, genre, groove and SECTION, never one fixed band per genre,
and never in the way of the musician's own melody or improvisation. Built into the existing Arrangement Plan and Band
Balance, rolled out to Dev in small approved batches.

## What exists today (Dev 77f91af7)

| Instrument | Sound | Where it can play today |
|---|---|---|
| Drum kit | recorded (CC0) | every style |
| Piano (Steinway pianist) | recorded | every style |
| Upright bass | recorded | Jazz swing only |
| Electric guitar | recorded | Rock groove only |
| Tenor sax, trumpet | recorded | Generator jams only (Jazz quartet / quintet), behind `MUSIC_HORNS` |
| Trombone | recorded | not used on Dev; local branch `feat/catalog-horns-20261130` adds it |
| Latin / Samba percussion | recorded | Latin jazz, Samba, Bossa, behind `MUSIC_LATIN_GROOVES` / `MUSIC_SAMBA_*` |
| Other bass, organ, strings | synthesized | bass in every non-swing style; organ only when the pianist is off; strings = whole take |
| Acoustic / rhythm / jazz guitar, electric bass, alto / soprano sax, clarinet, flute, Rhodes | none | **no samples and no code yet** |

Why horns are jam-only: `backing_performance_plan.performance_plan_for_backing_context` returns no plan unless the
source is a Generator jam, and only a plan can say "horns play". The Arrangement Plan (`MUSIC_ARRANGEMENT_PLAN`)
already runs for every source, but it can only thin keys/bass and rest guitar/horns per section; "who plays" is
decided once for the whole take. The musician's instrument never reaches the renderer, and `horn_presence="solo_space"`
exists but is never passed. Band Balance today controls the drum bus only.

## Proposal

1. **One instrumentation planner** (`backing_instrumentation_plan.py`, part of the Arrangement Plan). Inputs are the
   same for every source: groove/style, genre, the song's own profile (title/artist table that already exists),
   section roles from the chart labels, energy per section, tempo, meter, the musician's instrument and its range,
   and which sample packs this server has. Output is per section: for each instrument, a role:
   `rest · comp · pad · accents · response · countermelody · fills` and a level.
2. **Song-specific, not genre-fixed.** Each groove has a palette of suitable instruments (your examples). A song picks
   a subset deterministically from its own identity and profile (one Jazz tune gets trumpet + tenor, another tenor
   alone, a ballad a flute); a curated per-song override can name the band for well-known songs. The same song always
   gets the same band, so a take is repeatable and cacheable.
3. **Section rules.** Intro sparse; verse thinner (e.g. acoustic guitar, no horns); chorus fuller with horn / sax
   accents; bridge contrasts (a flute or pad, instruments drop out); solo sections leave space (horns rest or pad
   quietly); last bar of a section may carry a fill into the next; out-head / last chorus fullest.
4. **Never over the musician.** Horn and woodwind voicings avoid the musician's instrument range (new renderer input),
   play responses in phrase gaps (end of 4-bar phrases) rather than over the line, and drop to pads or rest while
   the musician improvises. `horn_presence` is finally passed.
5. **Generator ensembles stay the musician's choice.** A chosen ensemble (Jazz trio / quartet / quintet …) overrides
   the planner's palette; everything else gets the planner.
6. **Band Balance per instrument and section.** Extend Band Balance from the drum bus to per-instrument level targets
   per section role (replacing the scattered keys/guitar/horn/strings constants step by step), so added instruments
   stay under the rhythm section and the musician.
7. **Cache safety.** The planner's tag (palette version, chosen band, register bucket) joins the take signature, so a
   new arrangement never replays an old take.

## Staged rollout (each batch: tests, before/after listening samples across sources, your exact-SHA approval)

| Batch | Content | Needs |
|---|---|---|
| 1 | Recorded drums / piano / upright / Rock guitar / loudness ON by default; Developer line lists all switches | ready locally (`feat/be2-batch1-base-sounds-20261205`), tests + samples owed |
| 2 | Planner skeleton + existing horns (tenor, trumpet, trombone) for ALL sources, section-aware, register-safe; reuse the catalog-horn line writer from `feat/catalog-horns-20261130` | code only |
| 3 | Band Balance per instrument / section | code only |
| 4 | Guitar beyond Rock (acoustic strum / fingerpick, jazz comping, funk rhythm) | new CC0 sample packs |
| 5 | Electric bass (Pop / Rock / Funk / Soul) | new CC0 pack |
| 6 | Woodwinds: flute, clarinet, alto (and soprano) sax | new CC0 packs |
| 7 | Remaining grooves: Jazz ballad (brushes), Country, Jewish styles, Soul | grooves + packs |

## Decisions I need from you

- **On by default or a control?** Proposal: on by default with a simple per-song "Band: Full arrangement / Rhythm
  section only" choice on the Backing card, so a practicer can strip it back.
- **New sample packs** (batches 4–6) add roughly 3–8 MB each to the repository; only CC0 / attribution-compatible
  sources, credited like the Samba pack. OK to source them?

## BE2 batch 2 status (2026-12-07): the planner drives the song Horn section

**Wired.** `backing_catalog_horns.render_setup` (every song source with the Horn section on) plans the song's band with
`backing_instrumentation_plan.plan_song` over every wind whose pack is on the server (`available_winds`), per section
block of the take (`block_labels`: one label per (loop, block)). Per phrase (`combine_with_instrumentation`):

* the horn module's own plan (rests, `max_run`, `min_rest`, the musician's room, solo rules) and the planner must
  **both** say the phrase plays; combining only adds rests, so every rest guarantee holds;
* two or three winds: the phrase's horn-section figure, the winds seated top / second / third by register
  (`backing_catalog_horn_lines.by_register`); a part far below the one above it is voiced an octave up and played
  down (open voicing), never dropped;
* one wind: `wind_fill` (3-6 notes at the phrase end, landing on the next chord's guide tone when the next phrase
  rests), `counter` (long guide tones moving by step, out of the tune's register), `wind_response` (a 1-2 bar answer
  in the gap) or `wind_pad` (behind a soloist);
* under a solo never two phrases running.

Take identity: `take_tag` adds `band_tag` = planner version + digest of the server's winds + the musician's wind
family (the song itself is already in the take key). Only the winds that get notes are rendered, so only their packs
open.

## Step 2 (2026-12-07): the rhythm section plays the plan -- WIRED behind `MUSIC_SECTION_ARRANGEMENT`

**One plan per take.** `backing_audio.synthesize_chords_to_numpy` makes the `SongPlan` once, right after the section
plan / arrangement plan and before the per-bar loop (drums, bass, keys, guitar), through
`backing_catalog_horns.take_instrumentation` -- the same inputs the Horn section planned with (groove, the take seed,
the musician's room / wind family from the horns markers, the server's winds). The Horn section reuses it
(`render_setup(..., instrumentation=)` -> `build_arrangement(..., instrumentation=)`): no second plan, identical
result (tested for pianist and tenor-player takes). When the recorded Rock guitar plays, `electric_guitar` is added to
the available instruments: it only chooses the plan's `guitar` / `guitar_texture`, never a wind.

**Per bar** (`backing_section_accompaniment.build` -> one `SectionBar` per rendered bar; pure, deterministic):

| Player | Through | What changes |
|---|---|---|
| Piano | `Pianist.bar(..., comp=PianoComp)` (`backing_pianist._bar`, `_new_section_phrase`) | density (verse / head 0.85-0.9, chorus 1.15, last chorus 1.2, solo 0.6), the fuller / plainer idea pool, phrase length and idea keyed by (role, phrase in the section) so a repeat keeps its structure, `repeat_index` changes every second phrase's idea and all smaller choices (hits left out / moved / added, contour, arc, register), voicing colour close / open / spread / shell (alternating on repeats), register (+2 chorus, -2 bridge / solo). Under a solo: plainer ideas, more space, no added answers / figures / pickups / blues turnaround, the right hand under the soloist's register, softer. |
| Drums | `adjust_texture` (SectionTexture `hats` / `ghosts` / `open_hat_and4`) + `BarContext.fill` | open hat on the "and" of 4 in repeated / last choruses and at phrase ends of later verses; lighter hats, no ghosts in a bridge; no ghosts under a solo; the section-end fill sized from the next section (into a chorus / out head: medium, big on odd repeats and into the last chorus; into a solo / breakdown: small; otherwise medium / small alternating) and `ending` on the take's last bar. Jam drummers asked for space keep their own fill rate. |
| Bass | `adjust_texture` (`bass`, `bass_density`) + `adjust_grid` (`bass_beats`) | Jazz upright: the tune's first section (and an intro) in two, walking after it; grid styles (Pop / Rock / Blues / Soul / Ballad): a thinner first verse (Ballad: held roots), a pushed note on the "and" of 2 every other bar of repeated / last choruses, half notes in a bridge; Funk / Bossa / Samba / Latin (their own lines): density per section (verse 0.92 first time, chorus 1.08, bridge 0.9, solo 0.95). |
| Rock guitar | `_rg.add_bar(section_part=, section_level=)` | `guitar_texture` -> part (`ROCK_GUITAR_PARTS`: clean arpeggio / fingerpick / arpeggio -> `arena` clean picking, chug, strum, comp -> stabs); odd repeats swap the part (chug <-> stabs, arena -> strum ...); last chorus big chug; solo palm-muted chug at 0.8. The arrangement plan's part (`MUSIC_ARRANGEMENT_PLAN`) wins when it names one. |
| Dynamics | `intensity *= SectionBar.dynamic` | role (intro 0.95 ... chorus 1.03, solo 0.94) x an arc over the whole take (0.97 -> 1.02) x 1.02 for the last chorus: a few percent, the textures carry the energy. Never changes `SectionTexture.intensity` (the loudness spread is shaped from the bar's own texture). |

Lettered / unlabelled sections (AABA "A1", "B" ...) play as the tune (`head`), and in the last pass of a song played
more than once as the out head (`out`, fuller). Solo passes are NOT inferred from loops (the Horn section's plan does
not infer them either; only a chart's own Solo sections lighten the band) -- an open decision.

**Switch.** `MUSIC_SECTION_ARRANGEMENT` (default `1` in `backing_sound_defaults.BASE_DEFAULTS`, listed on the developer
line). `0`: no plan is read (none is even made unless the Horn section plays), no parameter is passed, every bar is
the pre-batch-2 bar. **Take identity:** `drum_renderer_tag()` + `+secarr1.<PLAN_VERSION>` when on (the plan is a pure
function of the song, already in the take's key, plus these versions; the winds / musician family are in the Horn
section's tag); `LAST_MIX_STATS["section_plan"]` carries `take_plan_tag` (= `+secarr1` + `plan_tag(plan)`) for
diagnostics.

**The musician's room (rebalanced 2026-12-07).** `space_policy(SPACE_HORN)`: busy x0.7, rests x1.15, the style's own
`max_run`, `min_rest` +0.05, -2 LU, velocity -0.03; no riff / call / shots / staggered line over a verse or head
(answers and pads instead). Planner: `rest_bias` 0.12, -2 dB; lettered sections a pianist hears harmonised give a wind
player one wind answering / padding. Take tag `+roomh2`. A tenor player now hears ~79-94 % of a pianist's horn
phrases (was 29-78 %), never zero where a pianist has some.

**What remains.**
* Acoustic steel / nylon and archtop guitar sound (BE2 batch 4): `guitar_texture_params(texture, instrument)` is the
  contract (pattern, subdivision, strings, accents, ring, density) the packs' player will read; until the packs exist
  the plan's `guitar_texture` only drives the Rock guitar.
* Solo passes for lettered jazz forms (see above), and the musician's instrument for takes without a Horn section
  (today the accompaniment cannot know a horn player is soloing unless the horns markers ride along).
* Listening: `tools/render_be2_batch2_samples.py OUT_DIR [--baseline-repo DIR]` renders six full songs before / after,
  pianist / tenor player, with a manifest (render cost, horn phrases, and the switch-off byte check against a baseline
  checkout).
