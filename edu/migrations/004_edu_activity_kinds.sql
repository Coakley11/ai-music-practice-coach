-- 004: let the assignment step hold the registry's activity keys.
--
-- 001 pinned activity_kind to the names that existed before the activity registry, so a step built
-- from the registry ("song_aware_coaching", "motif_improvisation", "practice_mission",
-- "warmup_scales", "multitrack_recording") was refused by the database. Found by the integrated
-- launch test, not by inspection.
--
-- The constraint is widened rather than dropped: the registry decides what the application offers,
-- and the database remains a second, independent gate against a malformed step. The legacy names
-- stay listed so assignments stored before the registry still load.
-- tests/test_edu_activity_registry.py asserts this list covers every registry key, so the two
-- cannot drift apart silently.

alter table education.edu_assignment_step
    drop constraint if exists edu_assignment_step_activity_kind_check;

alter table education.edu_assignment_step
    add constraint edu_assignment_step_activity_kind_check
    check (activity_kind in (
        -- registry keys (edu_activity_registry.ACTIVITIES)
        'key_cycling', 'song_aware_coaching', 'backing_track', 'practice_melody', 'lead_sheet',
        'motif_improvisation', 'practice_mission', 'warmup_scales', 'composition',
        'multitrack_recording',
        -- names from before the registry, kept so existing assignments still load
        'song_practice', 'song_section', 'song_coaching', 'custom_progression', 'mission', 'motif',
        'multitrack', 'ai_coaching', 'warmup', 'technique', 'other'));
