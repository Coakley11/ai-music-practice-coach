# Song-Aware Coaching: staged idea-development implementation

Local feature work only. Baseline: Dev `d43d672a9f82f956b502de78d87ca7c5cb204a6c`.
Branch: `feature/song-aware-idea-development-20261215`. No push, merge or deployment is authorized.

## Educational architecture

A musical idea can be a timed example, rhythm, contour, harmonic objective or Practice Focus.
Its original source and explicit exercise rules are separate from a generated musical application.
Continuity may include a statement, answer, development, contrasting material, space and a later return.
The source remains unchanged when a variation is generated or a passage is extended.

The existing guided bar lesson remains available in the same Creative destination. The new
"Develop an idea through the song" approach provides an occurrence-aware song-bar selection,
level-specific teaching units, timed original music and measured explanations.

- Beginner: short one/two-bar units, accessible notes, space and a personal-variation task.
- Intermediate: phrase-sized units, harmonic boundaries, question/answer and retained contour/rhythm.
- Advanced: section-sized units, separate repeated occurrences, contrast and return across the form.

The first Advanced generator is a foundation, not a finished improvisational-composition instructor.
It does not yet cover all requested transformations, chromatic devices or long-range narrative decisions.

## Initial patch review

Reviewed `C:/Users/danie/Downloads/Song-Aware-Coaching.patch` in full. Its UI base blob
`bad7e3da96c8e6fc94688df3d7c35c24f336fd50` exactly matches the current Dev UI file.
No patch was applied wholesale. Its useful ideas are incorporated in the new architecture:

- Separate phrase/section teaching from the existing guided bar lesson.
- Keep repeated chart occurrences distinct.
- Recognize dominant-resolution boundaries and connect phrases across tonal material.
- Retain earlier musical material when extending a passage.

The patch's generator uses three fixed contours, fixed four-bar subdivisions, a shared G3–D5
window and only 3/4 or 4/4 with one full chord per bar. Those restrictions would not satisfy the
expanded specification. The new implementation instead reuses Practice Melody's composer,
instrument profiles and event schema; it rechecks notes against the exact coaching harmonic timeline.

## Ownership and coordination boundaries

- `song_coach_form`: played occurrences, global/local bar identity and suggested harmonic boundaries.
- `song_coach_idea`: JSON source snapshot, provenance and explicit Mission rules; no song activation.
- `song_coach_development`: timed derived music, stable extension, validation and measured explanations.
- `song_coach_development_notation`: shared pitch/beam primitives with exact fractional durations.
- `song_coach_settings`: a narrow adapter to Backing's existing source-owned record and write policy.
- `song_coach_development_audio`: existing Composition mixer, Backing arranger and coaching player.
- Persistence: additive `idea` and `development` fields in the existing coaching session record.

Catalog, Composition, AMI and Backing engines are not edited. Shared UI changes are small import/navigation
hooks in `improvisation_intelligence_ui.py` and `mission_span_ui.py`. No live communication channel to the
named Claude sessions was available; this document records the boundaries for their review, not a claim
that cross-session coordination has occurred. Canonical groove integration still needs their live lifecycle review.

## Available in this local build

- Song-bar ranges crossing sections and whole forms, with a 256-bar resource bound.
- Actual explicit repeated section-order occurrences, alongside the unchanged legacy grouped view.
- Editable suggestions based on section edges, harmonic resolutions and no-chord space.
- Original source display; single-chord and span Motif/Mission transfer buttons.
- Exact source dictionaries, including metadata, retained in the existing persisted coaching state.
- Supported hard rules: quarter notes only, chord tones only, guide tones only, maximum leap, required rests.
- Unknown Mission rules are retained but generation refuses them explicitly rather than silently relaxing them.
- Develop, answer, contrast, more-space and return options; alternative ideas and stable passage extension.
- Shared instrument-register profiles and concert-to-written display projection, including bass/guitar octave.
- Shared canonical groove selector; a groove-only edit preserves the existing BPM/meter and increments its revision.
- Phrase score and optional complete connected score. Explanations name actual notes/roles and measured contour relationships.
- On-demand melody, backing and combined demonstrations through the existing repeating player.

## Remaining work and explicit limitations

- All Mission objectives are not implemented. Broader declarative catalog-driven rules and objective/example/both choices remain.
- Rhythm-only imported payloads without pitched timed events remain concept references; direct rhythm-only realization remains.
- Imported musical identity is currently developed through limited reference fragments, not every requested transformation.
- Richer advanced harmonic anticipation, enclosures, altered-tension development, augmentation/diminution and expressive arcs remain.
- Coaching examples do not yet become a Practice Melody object, and AMI does not consume this development state.
- Original references are visible; dedicated original/adapted audio comparison and restore controls remain.
- Demonstrations are bounded to 30 seconds and simple 3/4 or 4/4. Full-form streamed playback is not implemented.
- Split-bar melody notation/timing is supported; combined backing keeps the existing arranger refusal for inaccurate bass timing.
- The reused demonstration synth has a flute-like timbre, not instrument-specific sample playback.
- Swing feel in accompaniment is supported; expressive melody microtiming and all articulation-to-audio mappings remain.
- Groove availability follows the shared vocabulary/feature flags. No unavailable Reggae or Latin option is invented or enabled here.
- Browser/mobile visual and audible musical review are pending; AppTest does not establish musical quality.

## Validation evidence

Initial coaching engine/state run (including new development contracts): 218 tests and 1,642 subtests passed.
Expanded coaching/settings regression run: 255 tests and 1,642 subtests passed.
Practice Melody/model/register/focus/backing regression run: 170 tests passed.
Latest development, UI, settings/audio, notation and legacy-state run: 56 tests passed.
Focused new widget tests exercise build, level changes, cross-section ranges and extension.
A direct generation matrix covered Autumn Leaves, All the Things You Are, Blue Bossa, The Girl from Ipanema,
Misty, Country Roads, Perfect, Hotel California, Sir Duke and Shalom Aleichem at all three levels: 30/30 generated.

The retained Beginner Autumn Leaves Bossa demonstration uses Em7 G (2 beats), E (0.5), E (1.5),
then A7 C-sharp (3 beats) and a one-beat rest. Its JSON stores the exact events used by the renderer.
Guide-tone and quarter-note applications were generated and validated against the sounding harmony.
An actual two-bar melody-only clip and a combined clip both rendered as 4.8-second mono WAVs at 100 BPM.
The small combined clip is `scripts/evidence-song-coach-development/autumn-beginner-bossa.wav`;
the adjacent JSON contains its timed musical data. Audio files were rendered and technically checked,
but an audible quality review was not completed: the available audio input path cannot audition them.

The older full-app coaching AppTest cannot reach the tab (`KeyError: improv_intelligence_tab`). This is reproduced
on untouched Dev. Three source-text navigation tests also fail unchanged on Dev because they expect the superseded
Style Jam route rather than `request_song_aware_coaching`. These baseline failures are not silently treated as passes.

No audio is synthesized during normal render. Only one current demonstration is held in session state, never in
saved coaching JSON. Long clips are refused before calling the existing list-based mixer or arranger.
# Continuous playback and teaching-process stage — 15 December 2026

Latest local generation version: `idea-development-4`. Earlier stage notes below describe earlier behavior and are retained as history.

**Continuous accompaniment:** connected previews now ask the shared Backing renderer for the entire selected form **once**. Optional `LoopRequest.form_layout` carries each played bar's real section name, local position and section length. Its cache signature and resume-range identity include the layout. Empty-layout callers keep the existing rendering path and resume-range identity. The shared arranger preserves its bass, comping and rhythmic state across the form. Melody synthesis remains in short buffers, added at absolute sample positions onto the continuous bed; release tails overlap following buffers. The completed mix is normalized once. There are no accompaniment restarts at melody-buffer boundaries. The existing five-minute/simple-meter bounds and harmonic refusals remain. This is a prepared WAV, not streaming; full-form rendering still has an up-front CPU/memory cost and uses the shared loop cache. No new persisted audio or Backing settings ownership was added.

**Teaching process:** an unchanged source audition leads into a one-pitch rhythm scaffold, a separate chord-arrival-only audition, the complete fitted example, and a backing-only turn. The new Practice support control hides model notation and note explanations as support is reduced. Intermediate rhythmic events are saved separately from the final events and revalidated on restore. Prompts ask the musician to sing anchors, retain one feature, invent their own connection, and choose where an opening idea should return. This is guided self-assessment, not listening-based feedback. Original/scaffold native audio controls are manual auditions; stop one before starting another or the main backing player.

**Advanced vocabulary:** eligible swing/blues Intermediate/Advanced examples can connect stable notes with weak-half-beat passing tones and resolve a chromatic approach into a played downbeat. Advanced examples can enclose that target a semitone above and below. Pop/bossa/funk use anticipatory repetition of the next arrival instead of automatic chromaticism. These notes have independent timing, preparation/end-point and resolution checks, including explicit N.C. silence. Hard chord-tone/quarter-note/guide-tone Missions do not silently acquire ornaments. Delayed resolution, broad altered-dominant language and mature long-range thematic architecture are still unfinished. Enclosures currently target downbeats inside a phrase; ornament planning does not cross independently generated phrase boundaries.

**Instrument differences:** bass receives a quarter-note pulse with compact source contour rather than a wind-style played-bar/rest-bar pattern. Flute cells are capped at four notes with breathing bars; tenor cells at three notes with rhythmic augmentation outside ballads. Piano retains the broader cell. Instrument register/transposition checks remain shared. Flute phrase releases, tenor long-note tenuto and bass tenuto are added only where the focus did not already specify an articulation. Adapted audio now applies staccato/tenuto gate lengths at fixed attack positions, preserving chart/tempo alignment. All voices still use the existing generic synth; no acoustic timbre, fingering, pianistic voicing or full bass-arranging claim is made.

**Mission review:** `song_coach_mission_coverage.inventory()` derives all 34 rows from the actual 18 single-chord and 16 span registries. Nine entries expose checked rule subsets; 25 remain unsupported. The complete inventory is visible in the UI and exported as `musical-review-v3/mission-coverage.json`. Supported checks include nearest/common-tone chord-change arrivals, guide-tone bounds/arrivals, chord tones, periodic silence, and the single-chord chromatic/enclosure objectives. Chromatic development requires swing/blues and Intermediate/Advanced; enclosures require Advanced and an actual opportunity within the passage. Combined chromatic and other hard rules are explicitly refused. The span guide-tone Mission's specific 7th-to-3rd resolution is not guaranteed: the UI labels this as a rule subset. Span chromatic/enclosure Missions remain unsupported; the single-chord objectives are not substituted for their stronger per-change requirements. No claim of complete Mission generation coverage is made.

**Local preview:** `http://127.0.0.1:8766`, launched with `python -m streamlit run scripts/preview_song_coach.py --server.address 127.0.0.1 --server.port 8766 --server.headless true --browser.gatherUsageStats false`. It provides catalog-song, groove, instrument, tempo and three-source-idea controls. The comparison preview explicitly uses 4/4 and concert-pitch notation; it is not the production chart/transposition workflow. Its save adapter is session-only; it never invokes production commit/cloud persistence or activates a song. HTTP health returned `ok`; AppTest render/import/build passed. Desktop/mobile browser verification and screenshots remain uncompleted. No Node executable was found on PATH or in the checked common install/Codex runtime/cache directories. No runtime was installed, PATH edited, or system-wide configuration changed.

**Comparison artifacts:** `scripts/evidence-song-coach-development/musical-review-v3/` now includes six song/style/instrument/level candidates, three distinct source contours applied to Autumn Leaves, original-source auditions, exact events, intermediate rhythms, explanations, concert-pitch ABC and WAVs. The two extra ideas are a repeated pulse and a falling answer. This demonstrates differences in generated material, not a human judgment of stylistic authenticity. The full Autumn Leaves melody still cannot use backing at bars 27–28 because of the existing split-bar refusal. Misty and Sir Duke retain their previously reported backing refusals.

**Validation:** final combined run: **422 passed, 31 subtests passed** (100.99 seconds), covering the new coaching modules plus context/state/harmony/scope, shared melody generation/register/focus/backing, AMI, Composition timeline and multi-chord Missions. Continuous-bed tests independently compare the whole backing waveform and assert exactly one renderer call with A/B section metadata. Other new tests cover saving/revalidating teaching steps, different bass/flute/tenor roles, resolved ornaments, all-registry coverage, nearest/common-tone corruption, chromatic Mission availability and isolated-preview interaction. The legacy `test_song_coach_backing.py` produced eight failures (including four subtest failures); the exact same eight reproduced on untouched Dev `d43d672a`. These concern catalog key assumptions, tests expecting older voicing defects, and legacy player HTML expectations. They were not repaired by modifying unrelated shared behavior. `git diff --check` passed.

The refreshed pack includes `blue-bossa-complete-with-backing.wav`: **68 played-form bars / 136 seconds**, rendered continuously with melody and backing. The preview remains localhost-only; testing on a separate phone would require a separately agreed network setup. No desktop/mobile screenshots or human listening verdict are supplied.

# Musical review stage — 15 December 2026

All changes remain local on `feature/song-aware-idea-development-20261215`. No push, merge or deployment. This stage is **not ready for integration approval**.

Added explicit source-cell transformations before existing harmonic/register fitting: shortened fragments, small upward sequences, delayed rhythmic entries, inverted answers, ballad augmentation, stable pop hook placement, blues call/space, and alternate-bar breathing for winds. Explanations describe these operations and separately report actual fitted notes. These conservative rules replace fresh unrelated composition in non-contrast development roles; contrast still uses the shared composer. The generation version changed so previous saved results are not presented as current output. Original source data remains unchanged; extension still retains the saved prefix.

Added an unchanged-source audition button and connected selected-passage playback. Both are explicit user actions. The source audition uses explicit imported sounding MIDI/timing without harmonic fitting. Connected audio renders at most 30 seconds at once, joins exact PCM boundaries, and uses the shared chord-cursor transport for the entire selection. It is bounded to five minutes and simple 3/4 or 4/4. Backing pattern/release behavior restarts at chunk edges; this is not continuous full-form arranging. Original and adapted synth timbres remain generic, not acoustic instrument simulations. Separate audition tempo controls must be matched for comparison.

The rest-every-two-bars Mission now enforces a silent final beat in every even-numbered song bar, including across phrase boundaries. Existing quarter-note, chord-tone, guide-tone, leap-bound and rest rules remain. **Complete Mission coverage is not implemented**: chromatic approach, enclosure, scalar, bebop, pentatonic, nearest/common-tone and several other semantic rules still need dedicated generation/validation. Unsupported rules remain preserved and refused; the generic permissive legacy validator is not treated as proof.

Review artifacts are reproducible with `python -B scripts/review_song_coach_music.py` in `scripts/evidence-song-coach-development/musical-review-v2/`. The shared source is D4–F4–E4–D4 with quarter/eighth/eighth/quarter/rest timing. Each candidate includes JSON events/decisions and concert-pitch ABC notation. These comparison artifacts explicitly use 4/4; they are not assertions about catalog meter defaults or instrument written notation.

| Song | Groove / level / instrument | Audio |
| --- | --- | --- |
| Autumn Leaves | Swing / intermediate / piano | Eight bars with backing; opening Em7 adaptation G4–B4–A4–G4 retains the source rhythm and rise/turn/return contour. A4 is chord color rather than a chord member. |
| Blue Bossa | Bossa / beginner / flute | Eight bars with backing; short cells and alternate-bar breathing. |
| Misty | Ballad / intermediate / tenor sax | Melody only: backing refuses split-bar changes. Rhythm augmentation and space are implemented. |
| 12-Bar Blues in F | Blues / beginner / guitar | Eight bars with backing, short calls and open response bars. |
| Sir Duke | Funk / advanced / piano | Melody only: backing refuses its G♯m7 voicing. Offbeat cell placement is implemented. |
| Perfect | Pop / intermediate / piano | Eight bars with backing; stable hook placement. |
| Autumn Leaves, complete played form | Swing / advanced / piano | Melody only: bars 27–28 contain split changes. Full event JSON accompanies the WAV. |

These are **generated review candidates, not an audible quality certification**. Actual desktop/mobile browser review and notation screenshots remain blocked: the computer-use/browser tool returned `Node runtime not found; install Node or set NODE_REPL_NODE_PATH`; `Get-Command node` found no runtime on PATH. No runtime was installed and no environment configuration changed. Streamlit AppTest interactions passed but do not replace browser review.

Validation in this stage: 135 coaching/context/state/harmony/scope tests; 242 shared melody/backing/AMI/Composition/coaching tests plus 31 subtests; 66 Mission/span/variation tests; final six variation/audio contracts. These runs overlap and should not be summed. `git diff --check` passed. Test-generated diagnostic-file changes were removed only from the three files that were clean before these runs.

Remaining musical limitations: nearest stable-note fitting can flatten thematic intervals and avoids most dissonant passing/approach language; sophisticated tension/resolution is not implemented. Swing and bossa phrasing are still generic; style rules do not constitute stylistic authenticity. Repeated cells can remain predictable. Breathing is intentionally conservative, while fingering, bowing, brass register behavior and instrument role need deeper work. Song melody is not used without an explicit source. Challenges invite independent variants but no playing is heard or assessed. Full-form structural contrast remains basic, not a mature long-range improvisation model. No integration approval is requested while these review requirements remain open.

