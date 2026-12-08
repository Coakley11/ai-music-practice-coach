# AMI Practice with Backing, Import & Adapt, and Editable Improvisation: Stage A architecture (2026-12-01)

**Base:** `origin/dev` at `f6e27e76`.
**Branch:** `feature/ami-practice-backing-20261201`.

This note was produced from a read-only inspection. Line numbers refer to `f6e27e76`.

## Exercise model and history: reuse
- **The authority is `GeneratedExercise`** (`music_coach_ami/exercise_model.py`). It holds:
  - concert-pitch `notes`, `midi`, `rhythm_events`, `chords`, a chord index per note, and per-note roles
  - a derived `written` projection
  - `parent_id`, `transform`, `provenance` and a schema version
- **Exercise versions** live in `conversation_state` (`push_version`, `current_version`, `history`). Undo and redo move a cursor, so the exact earlier version comes back.
- **The template for storing an engine line is the M1d scale-pattern adapter** (`exercise_scale_pattern.py`). It:
  1. wraps the engine's own `MusicalIdeaComposition`
  2. checks that written = concert + the instrument's exact offset, octave included
  3. stores both sets of events
  4. re-renders with the same ABC writer
  5. answers each revision with deterministic transforms, then calls `push_version`.
- **Song improvisation, lick and phrase lines** (`musical_idea_knowledge.compose_musical_idea_suggestion`) carry a full event list: spelling, octave, duration, bar, beat, chord and tone role. Before Stage B they were not stored, and the answer was rendered and discarded.

## Backing hand-off (Stage C)
- **Backing plays whole sections only** (`backing_track_scope`, `backing_track_single_section`, `backing_track_multi_sections`, `backing_track_loops`). There is no bar or beat range.
  - The only slicing is the `KC_SHORT_PASS_BARS` test hook at about main 24189.
  - A `bar_range` must be added there, and also to `_backing_signature_for_bpm` (main 24296) so a stale WAV is never reused.
- **Template:** Practice Melody's "Practice with Backing" (main ~22002):
  1. `begin_practice_loop_backing_handoff(section_keys, loops)` (`backing_source_navigation.py:1297`); this keeps the song and commits the explicit source.
  2. A pending hand-off bound to the song identity (`practice_melody_backing.begin_practice_melody_backing_handoff`).
  3. `navigate_studio_page("backing")`.
  4. `consume_pending_*` on Backing, which drops the hand-off if the song changed.
- **The AMI button pattern** is `exercise_span.open_exercise_in_missions` plus `applied_math_return_insight._render_open_in_missions_action`.
- **Key Cycling** (`backing_key_cycle.py`):
  - The saved Practice Key never changes.
  - The display key comes from `project_cycle_display_key(temporary_playback_key)`.
  - Notation is always projected from a stored concert base (see `practice_melody_backing._project`), so it can't drift.
- **Follow-along uses one clock**, the Lead Sheet player (`__pmBackingPosition`).
  - The measure sync schema is `practice_melody_sync`: `{section, bar_in_section, note_start_index, note_end_index, note_offsets}`, resolved with `resolve_melody_measure_timing(entries, _follow_timeline)` and rendered by `render_abc(..., measure_sync=...)`.
  - Measure-level sync is the honest first version.
- **Tempo:** `backing_track_bpm` and the per-song slider key. The follow timeline is rebuilt from the same BPM.

## Import (Stage D)
- **My Uploaded Melodies** (`song_document_catalog.py`, `song_document_panel.py`, `media_storage.py`):
  - Accepts PDF and images only (`UPLOAD_DOCUMENT_FILE_TYPES`), with a 50 MB limit and sha256 deduplication.
  - Stored per owner and workspace.
  - Nothing is parsed into notes.
  - `key_tag` is a label only and never sets the Practice Key.
  - `_manage` (`song_document_panel.py` ~L368) is the place for "Analyze with AMI".
- **Parsers** (`composition_melody_import.py`, Composition Studio only):
  - The MusicXML parser is hand-written with `xml.etree`. It reads part 1, voice 1 only, ignores triplets and ties, and snaps durations to eighths.
  - The MIDI parser needs `mido`, which is **not** in `requirements.txt`.
  - No OMR library exists, so PDF and photo sources must have a verification and correction step and must never be presented as "read".
- **The AMI ABC path** (`improvisation_motif`, `exercise_bridge.render_abc`) supports triplets. The composition melody path rounds durations to eighths.

## Adaptation (Stage E)
- **Grok's Slice 2 (`36e4e20b`, not merged)** has `harmonic_cells._fit` (contour-preserving placement on chord material) and `_material` (scale, chord tones, extensions or guide tones per chord).
  - It is inserted ahead of `adaptive_cells` in `flexible_single.handle` and captures scale-pattern edits; its own commit message records failing chord-following scale-pattern tests.
  - **Decision:** do not merge it. Port reviewed helpers with attribution when Stage E needs them.
- **Chart timelines:** `sph.timeline_segments` handles split bars; `chord_subdivisions` handles pipe tokens; `chart_context_reader.resolve_coach_chart_snapshot` covers catalog, custom and composition charts.

## Saving (Stage F)
- There is no persistent AMI exercise store.
- **Closest patterns:**
  - `practice_melody_library.py`: per song identity, at most 12 kept melodies.
  - The song-document media catalog: add a derived-exercise kind with `parent_document_id` and the same owner and workspace fields.
  - A `saved_item` type, as `custom_song` does.

## Stage B (this branch): editable song improvisation
`music_coach_ami/exercise_song_improv.py` stores improvisation, lick and phrase lines over the active chart as `GeneratedExercise` versions. Revisions are deterministic transforms on the stored concert events:
- more sixteenths / harder
- start each phrase on the third
- keep the rhythm, change the notes
- descending
- read-only explain
- exact undo and redo through the history

Anything else gets an honest refusal and leaves the exercise unchanged.
