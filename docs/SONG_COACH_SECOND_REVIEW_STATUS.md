# Song-Aware Coaching: local review status, December 16

Branch: `feature/song-aware-idea-development-20261215`, isolated worktree. Dev baseline `d43d672a9f82`. All implementation remains local and uncommitted; nothing pushed, merged or deployed. This is not a declaration of integration readiness.

## Complete application preview

http://127.0.0.1:8771 serves the real `streamlit_music_practice_app.py` through the isolation bootstrap, with normal navigation and Creative integration. Open Creative Lab > Improvisation Intelligence > Song-Aware Coaching > Develop an idea through the song (or Guided bar practice). Generate music, choose melody/backing or backing-only, tempo and repeats, then press the single in-player Play. The sheet remains on the page.

Detached launcher keeps the preview alive after the terminal/agent turn. Isolated local data: `.preview_data/song_coach_full`; production/cloud saves disabled. The pre-test Perfect/Clarinet review workspace was checkpointed as `review-checkpoint-20261216-000800.json` in that directory. Latest test context is Autumn Leaves, Voice, Advanced, Dynamics, Ballad, Cm, 82 BPM, once, imported chord-tone Mission, stopped. See the current requirements ledger for the unresolved refresh/key observation.

## Latest implementation

- Shared active-song visit groove uses the existing activation identity/epoch. Backing and Coaching edit the same authority; Practice and Backing controls/playback resolve it before stale caches. A different song activation invalidates the old choice, including returning to a previously visited song. Original song metadata and separate Mission/Jam/SBI arrangements remain unchanged.
- Epoch-tagged groove and BPM choices persist through refresh as session preferences, alongside the existing activation stamp; they are not per-song defaults. Explicit edits alone establish groove authority. Backing transport BPM is ignored while its activation epoch belongs to the previous song.
- Tempo-only edits retain the musical result and update the printed score marking and audio timing. Rhythm/Landing Notes caches include tempo and sounding context. Sidebar BPM sits on the key label's line. Coaching groove/tempo widget identities include canonical values to prevent saved widget values winning.
- Shared instrument-language rules give Voice Sing and instrumentalists Play in development tips, Guided phrase instructions and the shared Practice Focus banner. Tempo, Repeats and Volume have compact icons from the application icon family.
- Existing shared coaching Web Audio transport is hosted in one stable keyed component. The native Play gesture resumes audio before preparation; that same component receives the WAV and starts automatically. Loading is visible. Stop/Pause cancel pending starts; Restart starts a fresh two-bar count-in. Pause/resume retains the remaining position. The paused-count-in counter no longer wraps to a late bar / Repeat 0. No additional Play control was added.
- Shared ABCJS score rendering reflows four measures per line on desktop and two on a narrow window, with a content-sized frame. Transport appears immediately before the score.

Shared Backing coordination/review contract: [SONG_COACH_CANONICAL_GROOVE_HANDOFF.md](SONG_COACH_CANONICAL_GROOVE_HANDOFF.md). No other worktree was edited, and existing diagnostic logs were preserved.

## Evidence and verification

- Latest focused Python suite: 95 passed; output `.preview_data/song_coach_full/canonical-groove-bpm-final.txt`. Covers canonical visits, source/workflow isolation, stale widgets/epochs, difficulty, notation, teaching language, count-in and selected Practice/Backing regressions.
- JavaScript contracts: 20 mocked transport cycles; deferred single-click start, cancellation, count-in/pause/resume/restart, finite completion, failed-decode retry, and closed/suspended context recovery. Component protocol retains one mount through unrelated reruns and updates BPM/groove/instrument/key/repeats/level/passage/new-idea/continuation revisions. These are mocked checks, not listening tests.
- Real complete-app Chrome: Coaching Pop appeared on Backing's card and selector; Backing Latin Jazz and 109 BPM appeared in Coaching. Selecting another song and returning restored Autumn Leaves Ballad / 82 BPM. Rude's 72 BPM default was also observed. Voice selection persisted after refresh.
- Printed score markings were visually checked at 100, 109 and 82 BPM; sidebar, tempo control and transport were observed together. Voice Practice Tips visibly said Sing its rhythm. The final refreshed app also visibly displayed Dynamics - Sing the phrase three times in the shared banner.
- Final keyed player: one-click deferred melody/backing starts completed eight bars in Ballad and regenerated Latin Jazz examples. Backing-only start/pause/resume progressed from bar 1 to bar 3; Stop cancelled preparation without a later surprise start. Restart/pause visibly showed Count-in: bar 1 of 2, beat 2. A Voice/Ballad session completed with Repeat 2 of 2 - Complete, then Stop reset bar 1.
- All 14 groove options were visible in the real selector and all rendered actual backing WAVs in backend checks. Distinct explicit grooves produced distinct WAV hashes. This does not establish musical listening quality for every groove.
- Native narrow desktop review at 500 pixels: playback controls and volume fitted, score reflowed to two bars per line, and the sidebar key/BPM label remained on one line. Desktop maximized layout was restored. This is not physical mobile-device testing.
- One legacy Backing redraw-noise assertion also fails with unchanged HEAD application callbacks (existing no-op-write guard conflicts with the older expectation); it is recorded separately, not counted as a new regression.

## Remaining limitations

**Later continuation of this review:** the current item-by-item status is [SONG_COACH_REQUIREMENTS_LEDGER.md](SONG_COACH_REQUIREMENTS_LEDGER.md). Interval/Pattern studies, independent continuation, manual score pages, additional Mission rules and actual Motif/Mission transfer fixes have since been implemented. The final focused suite now passes 153 tests. The earlier observations below are retained as history, not the current list of absent features.

The full live settings/continuation matrix, physical mobile playback and audible musical assessment remain incomplete. Audio-input recording is unavailable to the current model; Chrome output activity and progressing counters are not a listening assessment. The player uses the existing generic preview synth, not realistic instrument timbres.

Broader musical review remains open: professional long-range development depth; full Mission compatibility (still partial with explicit refusals); Interval/Pattern Development; independent blank-chord continuation; Guided continuation into subsequent song sections; score paging/following; and complete Written/Shape Key/capo teaching/source projection. Passing these tests does not establish professional musical usefulness.
