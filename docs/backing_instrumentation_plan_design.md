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

## Step 2 (drums / bass from the plan): hooks found, deliberately not wired yet

Where the renderer already has a natural per-bar parameter (`backing_audio.synthesize_chords_to_numpy`, the per-bar
loop):

| Plan field | Natural hook | Notes |
|---|---|---|
| `drum_variation` 0-3 | `section_tex.hats` (`groove` / `lighter` / `denser`), `section_tex.drums`, `ghosts`, `open_hat_and4` (`backing_section_arrangement.SectionTexture`, applied by `apply_to_grid`) | `bar_texture` already varies these by role (PRE second half denser, Verse 2 open hat). A hook = a pure `SectionTexture` adjustment from `(SectionPlan, place.bar)` applied right after `section_tex` is chosen. |
| `fill_into_next` | the section-edge fill (`section_edge` branch after the phrase-end fill; the recorded kit gets `ends_section` / `next_role` / `fill=` from the arrangement plan) | Already plays at every section change; the plan field would only *suppress* a fill (e.g. into a solo) -- little to gain. |
| `bass_variation` 1 / 2 | `tex_bass` (`groove` / `roots` / `half`, `_texture_bass_bar`); Jazz has its own walking line (`_walking_bar`) | 2 (pedal / sparser) maps to `roots` / `half`; 1 (walking / busier) has no generic busier pattern outside Jazz. |
| `repeat_index` | `place.role_pass` already exists on `BarPlace` | Use for per-repeat variation of comping / guitar / hats. |

Why not wired in this batch: the plan is computed only inside the horn stage (after drums / bass / keys render), the
role-based textures above already do most of what `drum_variation` / `bass_variation` say, and moving the plan earlier
changes every song's rhythm section -- it belongs with the piano / guitar wiring the main session does next, in the
same per-bar loop, as one reviewed change.

Piano / guitar parameters for that work: the pianist (`backing_pianist.Pianist`) is created once per take
(`_pn.start(style, seed, has_guitar=..., level=..., performance=...)`) and plays each bar through `Pianist.bar(segments,
next_chord, role=, quiet=, bar_in_section=, section_end=, bar_index=, pulses_per_bar=, intensity=, section_bars=,
lift=)` (`_bar`), with `_new_phrase(role_full, bar, lift)` choosing a phrase's comping cells and `voicing_choices(h, kind)`
the voicing; the renderer reads `section_tex.comp` (`groove` / `sparse` / `sustain` / `full`) and
`comp_extra_voice` before calling it. The only recorded guitar is `backing_rock_guitar` (Rock groove), per bar via
`_rg.add_bar(part, chord, next_chord, role, section_tex, bar_in_section, is_hit, section_edge, ..., section_part=,
section_level=)` with patterns `_chug / _boogie / _strum / _arena / _stabs / _riff` and `section_tone`; there are no
acoustic / nylon / archtop packs yet, so the planner's `guitar` / `guitar_texture` cannot sound until they exist.
