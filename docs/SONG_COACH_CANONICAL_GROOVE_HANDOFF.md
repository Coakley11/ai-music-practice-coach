# Playback preparation profiling - 2026-12-17

No shared Backing rendering or BPM restoration architecture was changed. Local Piano / 16 bars / 4-4 / Jazz swing / 100 BPM benchmark: cold backing preparation 5.3988 s versus warm 0.0228 s. Melody-plus-backing with the backing already cached was 0.1309 s; melody-only 0.0872 s. These are renderer measurements, not native practice latency guarantees. A separate profiled cold run attributed about 4.0 s to backing_drum_kit / SciPy imports. Please assess first-load cost within the Backing workstream before moving imports, changing the shared sample pipeline, or altering warm-up passes. Existing continuous accompaniment scheduling is retained.

Coaching now keeps recently practiced prepared variants, shows Preparing audio on the existing Play control, and tests repeated mode/repeat edits without extra rendering. Client contracts cover the musical clock and count-in, but native/audible acceptance remains open. New active-chord messages carry active-player ownership and a no-sounding-chord flag during paused count-in; these fields do not control playback. No direct Claude delivery/acknowledgement is claimed.

The shared motif generator has an opt-in maximum_seed_notes keyword for coaching's meter-aware Beginner density budget. Omitted/None preserves existing MC2/Mission defaults; no persisted SpanConstraints fields were added. Shared generator/development/musicality regressions are included in local checks.

---

# Second-review playback handoff ? 2026-12-16

No shared canonical BPM restoration architecture was changed in this pass. Coaching still reads the canonical current-visit tempo. Practice Rhythm / Landing Notes now use that same reader; the rhythm reference is the actual concert tonic, with display-only written-key naming. Independent recordings, uploads, Composition audio and project tempo were not modified.

Concrete Backing limitation reproduced locally: catalog Confirmation, song bars 1?16, Advanced, Samba, 144 BPM, Tenor saxophone. `form_demonstration(..., mode="Melody and backing")` refuses because the existing shared bass renderer cannot follow its mid-bar chord changes (bars 2?6, 10?15 reported). The refusal is retained; no wrong-chord accompaniment or silent substitute was introduced. This is a guard-level reproduction, not proof that every current shared-arranger mid-bar bass case is wrong: existing shared tests already exercise some supported mid-bar roots. Please review exact chord-timing support and whether the guard is stale before changing it. Melody-only rendering succeeds. Backing Claude should advise/own supported mid-bar bass scheduling before we claim this example works with backing. Please forward alongside the existing restoration-precedence findings below; no direct Claude acknowledgement is claimed.

Local client contracts pass twenty playback cycles, rapid tempo replacement, count-in, Pause/Stop/Restart, late decode cancellation, and one persistent component mount across unrelated reruns. New score highlighting consumes the same clock; it does not control audio. A bounded per-session cache reuses prepared clips when returning to unchanged settings. Native cross-page/audible verification remains pending under the existing account restrictions.

---

# Sidebar visual follow-up / shared-state coordination

Latest sidebar changes only style Original Key grouping, Practice Key text and the existing minus/BPM/plus widgets. Widget keys, canonical current BPM reader, change_tempo, explicit visit-edit provenance and safe Backing transition callbacks are unchanged. Repeated edits, key restoration selector and actual Practice/Multitrack page tempo expressions remain tested. The broader restoration precedence correction still requires Backing Claude / Composition Claude review; no independent architecture change or agreement is claimed.

Current pending live checks: native refresh, repeated active Backing tempo regeneration, cross-page playback and desktop/mobile visual review. Account browser restriction was respected. Coaching focus/recorded-sound changes are local adapters only, not changes to Composition or Backing renderers. Full ledger has latest details and test evidence.

---

# Local completion-pass coordination note

No shared BPM restoration architecture was changed. Actual Practice and new-Multitrack setup tempo expressions were checked against repeated canonical visit edits; existing project tempo stays independent. Current native Backing audible regeneration and refresh-context acceptance remain open.

Song-Aware melody rendering now reuses backing_horns._add_note and backing_sampled_instrument.SampledInstrument against existing packs, through song_coach_instrument_audio.py. This avoids automatic part-writing/breathing/octave folding that would contradict written events. Horn range is checked before rendering. No edits to those shared renderers, Backing arrangement or Composition mixer. Please flag any planned API/pack changes; this private horn adapter dependency needs coordinated maintenance. Audio review comparisons: scripts/evidence-song-coach-development/recorded-instrument-review/comparison.json. No direct delivery or agreement from another workstream claimed.

---

# Native tempo-transition evidence update

Latest native full-app observations: explicit Songs selection changed Autumn Leaves temporary 134 to Rude default 72, then returning to Autumn Leaves Jazz Standard restored its own 82 default. Normal Backing sidebar and Quick BPM both displayed 82, then two plus requests during preparation reached 92 in canonical domain, play-session override, lock and every drawn slider mirror (existing diagnostic trace). After native refresh, a persisted independent Mission context again triggered Backing's existing catalog-versus-Mission guard; do not equate that independent context with the active song. This needs shared-state owner review before claiming the complete cross-feature refresh matrix.

In integrated Creative coaching, one generated Intermediate / Articulation / Alto Sax / Bm / Ballad passage (bars 1-8, ten repeats) played melody+backing at 92. Plus during actual Playing changed all Coaching tempo displays and the printed score to 97, prepared replacement audio and automatically counted in and resumed. Subsequent plus, plus, minus settled at 102 and automatically counted in/resumed; original saved development data compared equal before/after. These are native transport/UI observations, not a loopback recording or human listening verdict. Backing-only live follow-up and the overall Backing page audible rebuild remain separate acceptance items.

Rendered proof: `scripts/evidence-song-coach-development/live-tempo/rendered-tempo-proof.json` measures backing-only and combined WAV durations at 124,129,134,129 BPM; both modes have equal length at each tempo and the original event data stays unchanged. JS lifecycle/latest-request/one-source tests are in `live-tempo/js-contracts.json`. No delivery/approval from Backing Claude or Composition Claude is claimed.

---

# Live tempo-transition review request for Backing Claude

The user's hands-on review reproduced sidebar 129 versus Backing slider 124. Local cause found: `change_tempo` called `project_own_settings_onto_controls` without `sync_id`/`slider_key`, so only the unscoped domain was projected. A stale owner-specific Quick BPM widget remained eligible for Current inference. The local repair passes the existing active BPM sync ID so both existing widget mirrors project from the same canonical record. Regression seeds both slider mirrors at 124 and checks repeated edits to 129/134/139.

Proposed transition contract for coordination: preserve musical material, key, groove and passage; a tempo-only change while playing/counting in/preparing cancels the old coaching source, prepares the new combined audio, and automatically restarts the same passage with a fresh two-bar count-in. It does not pitch/time-stretch an old WAV or layer two takes. Paused stays paused; stopped stays stopped. This matches the regular Backing settings callback's documented restart-from-first-chord behavior, but cross-workstream agreement and full audible acceptance are not yet established. Old render sequence numbers and late decode completions are rejected. No shared force-sync restoration precedence or independent recording/project tempo architecture changed.

Backing review requested: confirm ordinary Backing rebuild and Key Cycling transitions should use this same user-visible restart policy; verify stale background builds cannot install audio for an earlier requested tempo. The current Song-Aware tests cannot establish Backing's audible result. No direct workstream delivery channel is available; this is a forwardable coordination artifact, not a claim of acknowledgement.

---

# Sidebar quick-tempo integration update ? 16 December

For Composition Claude and Backing Claude: the isolated Song-Aware branch now adds global sidebar minus/plus-five commands in `sidebar_tempo_controls.py`, rendered alongside the canonical BPM/key header. No extra sidebar tempo value is stored. `adjust_tempo` reads current canonical BPM on every callback and invokes `song_coach_settings.change_tempo`, the existing Coaching slider writer, then the regular Backing slider domain function `sync_backing_bpm_from_slider` and `_on_backing_filter_change` when Backing belongs to the active song. This reuses existing paused/playing/Key Cycling settings-change transitions. An independent Mission/Jam transport is not changed.

`change_tempo` now explicitly records `note_song_visit_bpm` before projecting controls (the normal active-song Backing path, or `active_song_edit=True` when a separate workflow owns Backing), even when a Backing play-session bag is absent; this is an intentional edit receipt in the existing epoch-tagged record, not a new restoration authority. The writer and Coaching slider now accept Backing's existing 20?240 range. No change to `resolve_backing_bpm_for_slider`, force-sync precedence, source/default reset semantics, Composition persistence or recording/upload tempo settings. Please review these callback integration points with the pending shared-state correction below. Direct delivery/agreement by other workstreams is not claimed; this update is prepared for forwarding through the user's established handoff route.

Focused tests: repeated commands and button clicks, canonical edits from another control, bounds, current-visit restoration and epoch expiry, saved audio/project and workflow isolation; existing Coaching tempo/score/audio protections also pass. Native full app observed 114 to 119 to 124 to 119 with Practice Key retained. Refresh retained 119 and Backing Quick BPM agreed. At 390px responsive width, mobile +5 updated sidebar and Quick BPM to 124; row remained compact. Audible playback and physical mobile acceptance remain separate gates.

---

# Forwardable technical handoff: BPM restoration precedence

**To:** Backing Claude and Composition Claude / shared application state and persistence owners.  
**Status:** Investigation and correction proposal only. Shared BPM restoration architecture has not been changed for this handoff. Please coordinate a single correction before implementation across workstreams. Nothing pushed, merged or deployed.

**Location:** `C:\Users\danie\Documents\GitHub\ai-music-practice-coach\.worktrees\song-aware-idea-development-20261215\docs\SONG_COACH_CANONICAL_GROOVE_HANDOFF.md`  
**Branch:** `feature/song-aware-idea-development-20261215`  
**Unchanged Dev comparison commit:** `d43d672a9f82f956b502de78d87ca7c5cb204a6c` (read-only GitHub connector confirmed lowercase `dev` at that commit at time of comparison; this is not a claim about subsequent remote updates).

## Required product behavior

An intentional BPM change is canonical throughout the current active-song visit. Page changes, widget recreation, workspace restoration and native browser refresh must retain it. Changing key, instrument, difficulty, groove or coaching passage must not reset it. A genuine active-song change starts the newly selected song using the established source/default-reset rules; returning to a previously visited song is a new visit. A temporary visit edit must not rewrite catalog metadata, a Composition document, Custom source defaults or saved Multitrack projects. Separate Mission/Jam/SBI Backing sessions must not lend their tempo to the active song.

## Exact observed defect and limits of the finding

`songs/playback_defaults.py::resolve_backing_bpm_for_slider` queries `backing_play_session.current_backing_play_bpm` and returns a positive result before reaching `consume_force_bpm_sync`. In the existing catalog-restore fixture, a retained slider/domain value of 100 is classified as Current even though a one-shot reset to the supplied song default of 96 is pending. The function writes 100 back to slider/domain keys and leaves the reset marker outstanding. This makes restoration depend on which reader supplies a positive Current first; the unconsumed marker can outlive the restoration attempt.

The fixture supplies no explicit current-visit user-edit receipt. It establishes a stale-value versus reset precedence failure, **not** that a real, intentional current-visit 100-BPM edit should be reset to 96. That distinction is essential to the correction. A stale marker must not defeat a newer intentional edit either. Native refresh passed for the limited Bm/112-BPM sequence reviewed locally; that does not disprove this independent reproducible resolver failure or establish every restore route.

## Reproduction

In an unchanged checkout of the comparison Dev commit, and separately in this isolated branch, run:

```powershell
python -m pytest -q tests/test_catalog_restore_bpm.py::TestCatalogRestoreBpmSlider::test_force_bpm_sync_overrides_stale_slider
```

Use the normal local test environment, empty cloud credentials and isolated data; no hosted application or production save is needed. The existing test creates this precise input:

```python
from types import SimpleNamespace
from songs.playback_defaults import (
    active_song_sync_id, backing_bpm_slider_widget_key,
    resolve_backing_bpm_for_slider,
)
from songs.practice_key_state import mark_force_bpm_sync
sid = active_song_sync_id(
    pick_key="Pop::Shape of You",
    playback_song_id="cat::Shape of You::Ed Sheeran", is_custom=False,
)
key = backing_bpm_slider_widget_key(sid)
session = {
    "_last_bpm_song": sid,
    "_canonical_active_backing_song_id": sid,
    key: 100, "backing_track_bpm": 100, "bpm": 100,
}
mark_force_bpm_sync(session, sid)
actual = resolve_backing_bpm_for_slider(
    SimpleNamespace(session_state=session), sync_id=sid,
    default_bpm=96, song_just_reset=False,
)
print(actual, session.get("_force_bpm_sync_once"))
```

**Expected for this stale-value/reset fixture:** return 96; slider, `backing_track_bpm` and `bpm` agree at 96; consume the matching reset exactly once.  
**Actual:** return 100; retained 100 is projected back; matching marker remains. A diagnostic replacing only the Current reader with a zero-returning stub reaches the existing reset branch: return 96 and marker consumed. This isolates ordering; the stub is diagnostic evidence, not a proposed runtime workaround.

## Authorities, files and state

| File / function | Role and conflicting state |
|---|---|
| `songs/playback_defaults.py::resolve_backing_bpm_for_slider` | Pre-widget projection; Current/retained widget/override returns precede force-sync consumption. Uses `backing_bpm_slider_widget_key(sync_id, owner=...)`, `_last_bpm_song`, `active_playback_song_id`, `backing_track_bpm`, `bpm`. |
| `backing_play_session.py::current_backing_play_bpm` | Reads persisted play-session override, `_backing_current_bpm_lock`, preferred live slider and source defaults. A non-default slider can be inferred to be a user edit without an explicit edit receipt in this fixture. |
| `backing_play_session.py::promote_live_slider_bpm_to_current`, `capture_backing_play_session_overrides` | Can promote/project tempo into Current; must not turn restoration leftovers into new intentional edits. Separate workflow identity matters. |
| `songs/practice_key_state.py::mark_force_bpm_sync`, `consume_force_bpm_sync` | One-shot `_force_bpm_sync_once`, currently scoped by sync ID. Same song ID alone does not distinguish a fresh visit or a later intentional edit. |
| `songs/practice_key_state.py::get_source_bpm`, source BPM resolvers | `bpm_by_source` and source defaults/restored settings are initialization inputs; must not displace an explicit current-visit edit. |
| `songs/playback_defaults.py::retarget_backing_tempo_ownership`, `canonicalize_backing_defaults_for_song` | Genuine song-change identity/default reset; `_active_bpm_sync_id`, `_backing_trace_sync_id`, `_backing_catalog_default_bpm`, `_backing_source_default_bpm`, song-specific slider keys. |
| `active_song_transition.py::active_song_activation_epoch` | Existing visit discriminator. Same song revisited after another song is a different activation. |
| `song_visit_bpm.py::note_song_visit_bpm`, `song_visit_bpm`, `active_song_own_bpm`, `practice_tempo` | `_song_visit_bpm` is epoch-tagged explicit visit choice. `_backing_settings_activation_epoch` guards previous-song transport. Generated-workflow tempo stays separate. |
| `music_persistent_state.py::restore_music_disk_state_once`, startup/workspace finalization | Hydration ordering, restored source settings, play state, visit/epoch and widget projections must agree. Restoring widgets must not manufacture a newer user edit. |
| `song_coach_settings.py`, `song_coach_development_ui.py::render_playback` | Coaching consumes canonical BPM and uses existing writer; a local widget guard now seeds the slider from canonical tempo before rendering. This protects Coaching projection but does not repair the shared resolver defect. |

## Recommended coordinated correction ? not yet implemented

1. Agree ownership and provenance using existing active-song identity/epoch and explicit edit paths; avoid a second Coaching tempo authority. A valid explicit edit for the current visit wins over old saved settings, source defaults, widget leftovers and obsolete reset receipts, including after refresh.
2. Process a genuine activation/reset receipt atomically with invalidation of previous-visit Current/lock/widget projections, then initialize from the established source default. A catalog same-ID return must still be a new visit. Do not treat a page render or restore of the same visit as a new activation.
3. Scope/validate reset intent against the activation and edit ordering. Consume or retire an obsolete marker without applying it. The current sync-ID-only marker cannot by itself prove that a reset is newer than a deliberate edit.
4. With no valid visit edit, a valid current-activation reset must outrank a retained old slider; otherwise source/default fallback applies. Project one resolved value to dependent controls only after this decision. Do not infer a new user edit merely because a hydrated widget differs from the default.
5. Preserve the existing true-Current protections, explicit callbacks and separate workflow sessions. **Do not simply move `consume_force_bpm_sync` above every Current branch or unconditionally prefer defaults.** Determine the intended restore receipt semantics together and amend the legacy test only if a documented product contract requires it, retaining an explicit stale-value regression either way.

## Potential effects / safeguards

- Backing: Quick BPM, cards, play-session Current, widget twins, count-in and prepared-audio revision must agree; no stale reset after a deliberate slider edit.
- Song-Aware Coaching: score marking, tempo control, sidebar BPM, teaching clips, generated-melody and accompaniment timing follow the same value. Tempo-only changes preserve generated notes and source idea; regenerate timing/audio caches, not the composition.
- Practice Melody, Practice Rhythm, Landing Notes, metronome, AMI and Key Cycling: consume current song BPM without promoting unrelated workflow transport or resetting on key changes.
- Composition and Custom: source document tempo remains the default; a visit edit is not an implicit document save. Composition-to-active-song identity and refresh hydration must preserve this distinction.
- Multitrack: new project initialization can consume canonical active-song tempo; an existing saved project retains its independently saved tempo under existing rules.
- Persistence: persist/restore coherent visit identity and explicit edit provenance; legacy workspaces need a safe fallback that does not interpret every saved widget as a new edit. Do not change schema or ordering independently across workstreams.

## Required regression and acceptance tests

1. Existing catalog stale-100 / pending-default-96 fixture converges to 96 and consumes its valid reset once.
2. Intentional current-visit 100 (or 114) survives page navigation and refresh even with older source/default or stale reset state; an intentional edit equal to the song default also remains a real edit.
3. Song A edited ? Backing/Creative/Practice/Composition navigation ? same BPM everywhere. A ? B ? A resets each new visit according to established source defaults. Test same pick key with different activation epochs.
4. Restore permutations: visit record before/after play-session state, widgets, `bpm_by_source`, pending marker and source defaults. Repeated hydration is idempotent; no stale widget promoted as a fresh edit.
5. Real callback edit beats restored non-default widget and old Current; sibling owner/unscoped slider projection agrees without double commits.
6. Mission/Jam/SBI Backing tempo never changes active-song tempo; Coaching active-song edits do not overwrite their independent transport.
7. Catalog, Custom and Composition defaults, Composition document BPM, new versus existing Multitrack project behavior, key/capo/instrument/difficulty/groove changes and repeated refresh.
8. Notation tempo, sidebar, both playback modes, teaching clips and two-bar count-in match canonical BPM; tempo-only change retains exact note events. Cached audio invalidates appropriately.
9. Keep existing visit-BPM/groove, Practice Key restore, workspace persistence, Backing override and Song-Aware Coaching regression suites. Native desktop/mobile refresh/navigation and audible playback remain separate acceptance gates.

## Evidence and verification boundaries

- `scripts/evidence-song-coach-development/stabilization-bpm-precedence.json`: actual 100/marker retained; zero-Current diagnostic 96/marker consumed.
- `scripts/evidence-song-coach-development/stabilization-comparison.json`: comparison commit and matched tracked regression inventory. This file's seven-method list is the broader coaching comparison, not the separate BPM assertion.
- `docs/SONG_COACH_STABILIZATION_20261216.md`: records separate BPM test failing on both untouched Dev snapshot and branch. Snapshot lives in `.preview_data/regression-comparison/dev-d43d672a9f82`; comparison script is `scripts/compare_song_coach_dev.py`.
- Latest focused Coaching/state suite: 305 tests and 1,623 subtests passed; this excludes the known failing shared BPM test and is not evidence the shared precedence conflict is fixed.
- Native local refresh retained Bm/112 in the observed case; subsequent actual coaching tempo edit showed 114 in player/sidebar. Full shared-state browser matrix and human audible acceptance remain open.

**Coordination requested:** Backing Claude and Composition Claude should agree reset/edit provenance, ownership and hydration sequencing, then nominate the shared-state implementation owner. This document is prepared for the user to forward; no delivery, receipt or agreement by those workstreams is claimed.

---

# Earlier local handoff notes (historical context)

# Shared Backing / Coaching state contract (local, unintegrated)

Branch: feature/song-aware-idea-development-20261215. No push, merge or deployment.

The additional visit-only groove rule uses the existing active_song_transition activation identity and epoch. song_visit_groove is the shared authority, not a saved Coaching setting. Named Backing Feel callbacks and explicit Backing groove captures record real choices; ordinary captures, hydration and persistence do not promote stale values. Coaching reads and edits the same authority. Backing canonical reads, projected controls and effective playback overrides honor it; Practice resolves it before older caches. A different activation epoch immediately falls back to original source metadata, including returning to an earlier song. Tempo and other fields retain their existing ownership policy.

Mission/Jam/SBI Backing sessions stay separate: active-song Coaching edits do not overwrite their transport, while active-song Practice continues reading the song visit. The temporary field is not added to saved song metadata or per-source defaults.

Shared files touched for review with the Backing workstream: backing_track_state.py, backing_play_session.py, practice_state.py; song_visit_bpm.py already has the explicit active-song-editor path from playback fixes. No Backing renderer or groove pattern changes. The existing session-state persistence allowlist now includes the epoch-tagged visit BPM and groove records, so refresh retains the current visit; song metadata remains untouched. No other worktree was modified.

Verification: test_song_coach_visit_groove covers named actual canonical writes, page visits, stale widgets, different song and return, and workflow isolation. The native full-app verification matrix remains in progress; do not treat unit success as completed browser acceptance. The old test_groove_choice_kept_20261129 redraw assertion also fails against unchanged HEAD app callbacks (existing no-op-write guard overrides the old noise heuristic).

Follow-up: practice_tempo now rejects the live Backing tempo while its existing _backing_settings_activation_epoch differs from the active song epoch. A visit BPM chosen explicitly still wins. This prevents an old song-family Backing transport from lending 97 BPM to a newly activated 82 BPM song before Backing has rendered. Covered by test_new_visit_does_not_borrow_previous_backing_tempo.

Key-selector handoff, 16 December: the actual saved trace showed display_key_mission_backing=Cm committed over restored canonical Bm by sidebar_on_change. The shared main-app key selectboxes now use practice_key_selector.render_practice_key_selectbox: explicitly mirror the existing owner widget token before mounting, with index=None. No new canonical key store or persistence precedence is introduced. Intentional user changes still use the existing callbacks. AppTest verifies restoration and intentional changes, but native refresh acceptance remains outstanding. Other worktrees were not modified or contacted; this note is a coordination artifact, not a claim of another workstream's approval.

Stabilization comparison: GitHub connector confirms current `dev` is d43d672a. The force-BPM-sync test in tests/test_catalog_restore_bpm.py returns 100 instead of expected 96 on both the untouched Dev snapshot and the branch. This is separate from visit-tagged BPM tests, which pass. It remains a shared Backing restoration issue requiring investigation before complete canonical-state acceptance; no cross-workstream fix or approval is claimed. See SONG_COACH_STABILIZATION_20261216.md for the matched regression results.

## Completion-pass handoff for Backing Claude and shared-state owner

Coordination status: this reproducible handoff is prepared in the isolated branch. No direct Claude communication channel is available through the connected tools; the user has been asked which channel to use. This document does not represent receipt, agreement or approval by another workstream. No broader shared BPM precedence change has been made.

1. **Current versus restore-default precedence.** `resolve_backing_bpm_for_slider` in songs/playback_defaults.py returns `current_backing_play_bpm` before reaching `consume_force_bpm_sync`. Reproduction: run `python -m pytest -q tests/test_catalog_restore_bpm.py` on untouched d43d672a or this branch. Current=100, force-sync default=96: result 100 and marker remains. With the Current reader returning zero: result 96 and marker consumed. Evidence: `scripts/evidence-song-coach-development/stabilization-bpm-precedence.json`. Please establish whether the reset receipt must supersede an inferred Current value, while preserving a genuinely edited canonical BPM. An unconditional default-first change would risk overwriting the musician's tempo and is not proposed.
2. **Local Coaching projection repair.** Coaching's tempo widget is now explicitly seeded from canonical BPM before it renders. A retained widget value cannot choose a different playback tempo. Intentional callbacks run first and still use the existing canonical writer. AppTest covers stale=150 versus canonical=82, then canonical changes to 105, back to 82, then 120, without replacing generated notes. This creates no additional BPM authority and does not change the shared resolver above.
3. **Native evidence so far.** Full app on isolated 8771: refresh retained Cm / 112 BPM / Blues groove / Advanced / Alto Saxophone, then an explicit change to Bm followed by native refresh retained Bm and 112. This does not settle every Backing restoration path.
4. **Backing compatibility blockers for shared review.** Reproducible listening script `scripts/review_song_coach_completion.py`: Confirmation 1-16 / Samba is refused because its chart changes chord mid-bar; the synchronized backing adapter still cannot guarantee the bass follows those changes. Blue Bossa 1-16 / Funk is refused by the existing voicing guard (Cm7 would add A; Dm7b5 would add E/B). Please review whether that second case is an arranger issue or an overly restrictive guard for the intended style. No guard was removed and no mismatched backing was substituted. The manifest labels both cases melody-only.

Preserve canonical active-song identity/epoch, intentional tempo receipts, separate Mission/Jam Backing state, and current production deployment freezes. Integration remains unapproved.

Additional existing transport regression: `test_backing_transport_intent.py::ManualNavAckTests::test_coalesced_ack_lands_three_keys_away_and_plays` fails paused-versus-playing on both this branch and untouched comparison Dev d43d672a. The wider tempo/Composition/Practice/transport run had 60 passes and this one pre-existing failure. No unrelated Key Cycling behavior was changed.
