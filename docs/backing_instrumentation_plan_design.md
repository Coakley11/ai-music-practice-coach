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
