# Song-Aware Coaching integration

This branch extends the existing Creative-page feature. It does not add another production coaching page, song owner, library or persistence system.

## Production application route

`streamlit_music_practice_app.py` → Creative Lab → Improvisation Intelligence → Song-Aware Coaching → `song_coach_ui.render_song_aware_coaching_tab()`.

The existing renderer retains **Guided bar practice** and adds **Develop an idea through the song**. The latter calls `song_coach_development_ui.render_development()` inside the same tab. New generation/form/variation/ornament modules implement that approach as an extension; they are not another application.

The existing `creative_coach_context()` resolves the authoritative active Catalog/Custom/Composition song, concert key and chart projection. New development reads that context, preserves played-form occurrences, and reads shared Backing groove/tempo settings. It does not select another global song or own a competing key.

`CoachState` carries additive `idea` and `development` fields. Original Motif/Mission material remains separate from its applications. Saves still use `song_coach_state.commit()` and the existing Creative canonical snapshot/user-event path. The normal application does not use the focused harness's session-only replacement adapter.

Existing single-chord/span Motif and Mission UIs provide **Send to Song-Aware Coaching**. Their callback captures the actual source and calls the existing `studio_page_state.request_song_aware_coaching()` navigation helper. No standalone destination is used.

Notation reuses shared pitch spelling, clef, transposition, sheet-music rendering and guitar TAB helpers, with an additive exact-duration ABC adapter. Playback reuses the existing coaching transport, shared Backing arranger and Composition melody mixer. Continuous-form requests add section metadata to the same Backing request type. Coverage limitations in the Mission inventory remain real; integrated access does not mean every Mission is supported.

## What the focused harness did

`scripts/preview_song_coach.py` directly called the same development renderer, but supplied a synthetic context, three canned source ideas, simplified selectors, and a session-only save adapter. Those testing controls are not production features. All substantive development/teaching/notation/source-transfer/playback code is reached through the existing Creative tab. The harness is retained solely as an automated-test fixture; it is no longer the user-facing preview.

## Complete application preview

Open **http://127.0.0.1:8771**.

The small `full_music_coach_preview.py` bootstrap executes the actual `streamlit_music_practice_app.py`, without replacing its coaching renderer, navigation, context or save functions. The launcher sets `MUSIC_APP_DATA_DIR` to `.preview_data/song_coach_full`, removes cloud/auth credentials from the child environment, supplies an explicitly empty secrets file, and asserts no cloud config exists before executing the app. Normal local persistence therefore operates only in the sandbox directory. The sidebar badge reports the real entrypoint and isolation status. Static assets are served from the normal application root.

1. Open **Song Selection / Songs** and select **Autumn Leaves**.
2. Open **Creative Lab**.
3. Set **Analysis mode** to **Improvisation Intelligence**.
4. Select **Song-Aware Coaching** in the existing tool strip.
5. Set **Coaching approach** to **Develop an idea through the song**.
6. Choose level, focus, direction and passage, then click **Turn the idea into music**.
7. Review notation, **Learn the development process**, reduced-support practice and **Hear and practice this phrase**.
8. For a saved/generated source, use **Phrase / Motif** or **Missions**, generate/select an example and click **Send to Song-Aware Coaching**.

The Songs page also has its existing **Song-Aware Coaching** action, which opens the same Creative tab. **Guided bar practice** remains available in the same approach selector.

Start/restart with `python -B scripts/start_full_music_coach_preview.py`. The older `start_song_coach_preview.py` command now forwards to this full-app launcher. Port 8766 is an unrelated older main-checkout process. The focused harness on 8769 is superseded.

Live integration verification uses `scripts/verify_full_music_coach_preview.py` to navigate the actual served app, rather than importing the development renderer directly. This is protocol-level verification, not a desktop/mobile screenshot or audible quality certification. The normal browser workflow remains the review target. No feature-development changes were undertaken during this architecture clarification.

The live check completed successfully: Songs → Autumn Leaves → Creative Lab → Improvisation Intelligence → Song-Aware Coaching → Develop an idea through the song → generation. The real renderer produced notation and teaching controls with `cloud_configured: false`, without replacing production persistence functions. Evidence: `scripts/evidence-song-coach-development/full-app-live-verification.json`. The focused server on 8769 was stopped; the full app on 8771 remains running.
