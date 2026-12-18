# Song-Aware Coaching stabilization — 16 December 2026

Existing isolated branch: `feature/song-aware-idea-development-20261215`. No push, merge, deployment or integration approval request.

## Dev comparison

GitHub's read-only connector resolved the actual lowercase `dev` branch to `d43d672a9f82f956b502de78d87ca7c5cb204a6c`, matching the branch baseline and local remote-tracking ref. Direct shell networking failed; connector verification subsequently succeeded. No ref or other worktree was changed.

`scripts/compare_song_coach_dev.py` extracts an untouched tracked Dev snapshot inside `.preview_data/regression-comparison`, then runs the same tracked coaching corpus plus the existing groove-redraw check. Data, empty secrets, logs and reports remain separate from the review workspace. Final comparison excludes the five embedded `TestBrowserTransport` tests. They were included automatically in initial discovery; that local legacy harness is not Creative-page acceptance. It is excluded from subsequent comparisons rather than used to work around the browser review limit.

Initial branch: 32 failures, 228 passes. Dev: 9 failures, 245 passes, including five passing embedded browser tests. Repaired branch: **9 failures, 240 passes, 5 deselected**. After excluding that browser class, the remaining failing methods match Dev exactly. Pytest counts subtest failures separately: seven failing methods account for nine reported failures.

Pre-existing matching failures:

- `TestTimeline.test_loop_bars_for_challenge_or_selection`: old Perfect chord/key literal.
- `TestTimeline.test_slash_basses_are_the_expected_bass`: old slash-bass key literal.
- `TestSharedArrangerDefects.test_chord_notes_voices_these_qualities_wrongly`: assertions expecting old arranger defects.
- `TestRefusals.test_chords_the_arranger_would_voice_wrongly_are_named`: old refusal expectations.
- `TestIsolation.test_player_html_is_deterministic_and_self_contained`: metadata literal mismatch.
- `TestIsolation.test_player_says_which_bars_it_loops`: old Perfect chord/key literal.
- `test_the_feel_redraw_after_a_pop_take_keeps_pop_in_the_control_and_the_saved_settings`: existing groove-redraw expectation differs from current canonical-state behavior.

A separate state test, `test_catalog_restore_bpm::test_force_bpm_sync_overrides_stale_slider`, returns 100 instead of its expected 96 on **both untouched Dev and this branch**. It remains an open shared-state issue; the canonical BPM acceptance requirement is not marked complete. The Backing handoff note records it for coordination. No other workstream has approved or implemented a fix through this work.

The local trace isolates that precedence: the resolver returns the existing Current BPM before consuming the force-sync marker. With Current absent, it consumes the marker and returns 96. `stabilization-bpm-precedence.json` records both cases. Changing that shared priority without checking the real restoration workflow could discard an intentional Current tempo, so no speculative priority change was made.

## Branch repairs

The earlier higher-level Guided implementation discarded the existing song-, focus- and harmony-specific challenges in favor of three generic prompts. Restored the original challenge kinds, checked harmonic claims, actual note targets, rhythmic identity, special moments, and focus-specific instructions. Intermediate/Advanced practice loops still cover the complete selected passage. Added connected-phrase/section objectives and instrument-appropriate verbs. Harmonic roadmap landmarks are not independently offered as tiny playback units.

Guided range suggestions now honor the level, including undersized tails. Advanced never suggests a one-, two- or four-bar practice range. The engine still refuses short passages. Original examples and the full development renderer retain their existing separate data contracts.

Resume exposed a 30 ms scheduling lead as a briefly earlier musical position. The player now holds the paused position until the scheduled source actually starts, preserving page position and count-in timing. It does not change the saved offset, source pitch or repeat duration.

Tests deliberately updated for changed product contracts: unchanged canonical difficulty restores the saved lesson; a genuinely changed difficulty invalidates it. Catalog sampling now uses level-valid ranges and checks short-section refusal. The tenor upper-register branch is pinned by an explicit high-register fixture rather than a random engine-version-dependent phrase. The restored challenge list retains the correct saved stage. These changes are recorded rather than represented as unchanged legacy tests.

## Current acceptance status

| Requirement | Implemented and locally checked | Still required |
|---|---|---|
| Canonical state | Workspace/source-key restoration, selector initialization, visit groove persistence/reset, stale widgets, workflow isolation, tempo cache identity, canonical level invalidation | Native refresh/navigation acceptance; shared pre-existing force-BPM-sync issue above |
| Written/Shape keys | Six-domain matrix: piano, clarinet, alto/tenor/baritone sax, capo guitar. Written octave, projected chords, continuation pages, current notation BPM, unchanged concert synth inputs. Harmonic boundary labels now project too | Live capo/type switching and audible pitch comparison; projected Mission sources without a concert-register snapshot remain explicitly refused |
| Score following | Bar-clock boundary, selected song-bar offset, repeat wrap, final page, Restart, unrelated reruns; no extra audio-source creation or altered finite repeat duration in contracts | Native full-application and mobile review, audible accompaniment continuity |
| Guided continuation | Opening retained exactly; appended music uses the same source; one continuous backing render; restored specific teaching | Human assessment of thematic quality and Advanced sophistication; Guided cache refresh persistence remains incomplete |
| Musical quality | Advanced ballad gestures, space, anticipation, thematic recall; focus-specific Guided teaching restored | Professional musical review; idiom/timbre and longer-range development remain partial. Tests do not establish musical value |
| Mission compatibility | **14 checked subsets / 34 inventory entries**. Added the original five-note palette in one sounding octave across continuation; source preserved | Other 20 objectives; broader variants/combinations; actual new transfer acceptance |
| Playback reliability | Twenty mocked repeated cycles and all existing settings revision cases; source/score position contracts; shared playback infrastructure | Complete latest-build Creative-page settings matrix, two modes, audible count-in and Restart |

The five-note subset requires an explicit source key and all five pitch classes in the original. It reuses that palette, transposed to the active concert key, in a single comfortable octave. It does not silently infer missing palette notes. Harmony requiring an unavailable chord-tone target, incompatible register, other hard-rule combinations and unverified projected sources are refused. `stabilization-mission-inventory.json` lists every supported and unsupported objective. In particular, rhythm-over-notes still needs its pitch cap and rhythmic-cell validator; pentatonic/scalar/blues studies need verified pitch sets; dominant tension and next-chord approaches need boundary-specific resolution checks; song-wide thematic objectives need continuity checks. Existing generic transformations are not counted as those Missions.

## Verification and preview

- Combined focused suite: **286 passed, 1,629 subtests passed**. Includes repaired planning/examples/recovery, canonical-state protections, immutable continuation, Mission checks, and notation/audio domain matrix.
- Five-note source-completeness/refusal tightening subsequently verified: **5 passed** in its affected test file.
- JavaScript transport, component and score-follow contracts pass. Twenty transport cycles; twenty unrelated reruns retain one player mount; exact page boundary and repeat wrap retain one scheduled source. These use mocked clocks/audio contexts.
- Compilation and whitespace checks pass. Existing main-app invalid-escape warnings are unchanged.
- Comparison XML/logs and `final-comparison.json`: `.preview_data/regression-comparison`.
- Review candidate remains `scripts/evidence-song-coach-development/advanced-ballad-v9`: Autumn Leaves, Flute, Advanced, Ballad, 72 BPM, original and connected 16-bar audio plus exact events/ABC. Generic synth, rendered locally, not a browser recording or musician listening verdict.

Full application preview: **http://127.0.0.1:8771**. Open **Creative → Improvisation Intelligence → Song-Aware Coaching**. Build a new Guided plan if the old plan reports a changed engine version. For automatic following, extend the written passage beyond eight bars and select eight-/sixteen-bar score pages with following enabled. Guided continuation also offers eight-bar following.

The previous automatic approval review reported an account usage limit when opening the local review tab. It was a review failure, not a safety rejection. No attempt was made to bypass that limit or retry the limited native action in this stabilization pass. Native refresh, full-app audio and human musical acceptance remain explicitly open.
