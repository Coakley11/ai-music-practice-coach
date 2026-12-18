# Complete Music Practice Coach local preview

Open **http://127.0.0.1:8771**. This is the complete current application from `feature/song-aware-idea-development-20261215`, including uncommitted improvements to the existing Creative-page feature. It uses Dev baseline `d43d672a9f82`, previously verified against GitHub Dev.

The previous focused preview on 8769 was a developer harness. It bypassed normal navigation and is superseded for user review. Port 8766 belongs to an older main-checkout process and is not this preview.

## Normal workflow

1. Open **Song Selection / Songs**, then select **Autumn Leaves**.
2. Open **Creative Lab**.
3. Choose **Analysis mode: Improvisation Intelligence**.
4. Select **Song-Aware Coaching** in the existing Creative tool strip.
5. Set **Coaching approach: Develop an idea through the song**.
6. Choose a level, focus, direction and passage. Click **Turn the idea into music**.
7. Sheet music appears immediately. **Show complete sheet music** is on by default; turn it off to study the currently selected practice passage.
8. Choose **Playback**, **Tempo**, and **Repeats** (Once, Twice, 4, 8, or 10). The single keyed transport provides Play/Pause/Stop/Restart and repeat progress. Play unlocks its audio context, requests any needed audio, shows loading, and starts automatically after preparation with a two-bar count-in.
9. **Play the complete selected passage** keeps the accompaniment continuous across practice-unit boundaries. **Practice Tips** contains optional rhythm and landing-note demonstrations. Unsupported accompaniment remains an explicit refusal.
10. To start from an existing example, use the normal **Phrase / Motif** or **Missions** tool, generate/select an example, and click **Send to Song-Aware Coaching**.

The original **Guided bar practice** remains available in the same approach selector. The existing Songs-page **Song-Aware Coaching** button is another route to the same Creative tab.

## Isolation and provenance

The sidebar displays **FULL APP LOCAL REVIEW - isolated worktree**. Expand **Full-app preview isolation** to verify the actual entrypoint, separate data directory and `cloud_configured: false`.

The bootstrap executes `streamlit_music_practice_app.py`; no coaching UI, active-song context, navigation or save adapter is substituted. Its child process uses `.preview_data/song_coach_full`, an empty secrets file and no inherited cloud/auth credentials. Local review saves stay in that sandbox. Cloud saves and production data are unavailable.

## Restart and verification

From the isolated worktree:

```powershell
python -B scripts/start_full_music_coach_preview.py --background
```

The background option launches a detached process so the preview survives the terminal or agent turn ending. Logs are in `.preview_data/song_coach_full/background-preview.*.log`. Omitting it runs the server in the foreground. The launcher refuses an occupied port. The older `start_song_coach_preview.py` command now forwards to this full-app launcher.

```powershell
python -B scripts/verify_full_music_coach_preview.py
```

This checks normal navigation and generation against the live Streamlit session. It does not substitute for desktop/mobile screenshot review or listening assessment.

See [SONG_COACH_ARCHITECTURE.md](SONG_COACH_ARCHITECTURE.md) for the production integration trace and the distinction between the app and the developer-only focused fixture. No push, merge or deployment was performed.

## Difficulty and musical review

Beginner means a player beginning improvisation, not beginning their instrument. Intermediate means established musicianship; Advanced means experienced creative practice. Experience in years is illustrative, never an eligibility rule. Musical depth includes phrasing, vocabulary, harmony, development and space; difficulty must not be reduced to density. This is also the intended standard for Practice Melody, Practice Focus, Motif, Mission and Improvisation Intelligence. Their existing generators still require separate musical review; this change does not claim they have all been upgraded.

Idea development enforces minimums of one/four/eight bars for Beginner/Intermediate/Advanced. Suggested units and new continuation material use the same rule. Complete notation remains visible with backing-only practice. Current development uses recurring four-bar rhythmic/contour cycles within longer units; professional-level thematic composition is still a musical-review requirement, not a verified achievement. Mission coverage is still partial and explicitly listed in the interface.

Finite-repeat scheduling and the shared two-bar meter/count-in specification are implemented. Native desktop Chrome testing observed multiple starts, pause/resume, Stop, Restart, accompaniment-only mode, and canonical tempo changes on the preliminary HTML transport. The final keyed component still requires live acceptance. Automatic approval review blocked reloading the checkpointed test tab; explicit approval is pending. Audio recording is unavailable for this model. No listening assessment or mobile verification is claimed.

Guided bar practice now uses the same minimum-length policy and shared musical notation/playback path. Intermediate and Advanced challenges cover complete valid passages. Guided continuation into subsequent song sections still needs expansion.
