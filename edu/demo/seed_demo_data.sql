-- Seed one complete teacher-student relationship with recorded activity.
--
-- For the local demo and for the backup-restore rehearsal, which needs real data to prove it
-- preserves. Fictional adults only. Safe to run more than once: it does nothing if an enrollment
-- already exists.

do $$
declare
    v_ta uuid; v_sa uuid; v_consent uuid; v_assignment uuid; v_step uuid; v_attempt uuid;
    v_key text;
    v_rep int;
begin
    if exists (select 1 from education.edu_enrollment) then
        raise notice 'demo data already present; leaving it alone';
        return;
    end if;

    select id into v_ta from education.edu_member
     where auth_user_id = '11111111-1111-4111-8111-111111111111';
    select id into v_sa from education.edu_member
     where auth_user_id = '33333333-3333-4333-8333-333333333333';
    if v_ta is null or v_sa is null then
        raise notice 'fictional accounts missing; run the bootstrap first';
        return;
    end if;

    insert into education.edu_consent (student_member_id, kind, granted_by)
        values (v_sa, 'student_self', 'Alex Rivera') returning id into v_consent;

    insert into education.edu_enrollment
        (teacher_member_id, student_member_id, status, consent_id, accepted_at)
        values (v_ta, v_sa, 'active', v_consent, now());

    insert into education.edu_assignment
        (teacher_member_id, title, objective, instructions, total_minutes, completion_rule)
        values (v_ta, 'Blue Bossa — bridge, then keys',
                'Even eighths through the bridge; comfort in six keys',
                'Keep the second half of the bridge even. Do not rush bar 5.',
                35,
                '{"require_recording": false, "require_ai_report": false,
                  "require_teacher_review": true, "min_credited_minutes": 20,
                  "min_verification_level": "self_reported"}'::jsonb)
        returning id into v_assignment;

    insert into education.edu_assignment_step
        (assignment_id, order_index, activity_kind, settings, requirements)
        values (v_assignment, 0, 'song_coaching',
                '{"pick_key": "catalog::blue-bossa", "song": "Blue Bossa", "display_key": "Cm",
                  "bpm": 120, "section_focus": "verse", "instrument": "tenor saxophone"}'::jsonb,
                '{"minutes": 15}'::jsonb);

    insert into education.edu_assignment_step
        (assignment_id, order_index, activity_kind, settings, requirements)
        values (v_assignment, 1, 'key_cycling',
                '{"pick_key": "catalog::blue-bossa", "bpm": 110}'::jsonb,
                '{"required_keys": ["C","F","Bb","Eb","Ab","Db"], "passes": 6, "minutes": 20}'::jsonb)
        returning id into v_step;

    insert into education.edu_assignment_target (assignment_id, student_member_id)
        values (v_assignment, v_sa);

    insert into education.edu_attempt
        (assignment_id, step_id, student_member_id, state, started_at, last_active_at,
         credited_seconds)
        values (v_assignment, v_step, v_sa, 'in_progress', now(), now(), 0)
        returning id into v_attempt;

    -- Three audio-verified passes of each required key: 18 passes, 69.8s each, about 21 minutes.
    for v_rep in 0..2 loop
        foreach v_key in array array['C','F','Bb','Eb','Ab','Db'] loop
            insert into education.edu_evidence
                (assignment_id, step_id, student_member_id, attempt_id, level, source, source_ref,
                 metrics)
                values (v_assignment, v_step, v_sa, v_attempt, 'auto_tracked', 'key_cycle_pass',
                        'pass-' || v_key || '-' || v_rep,
                        jsonb_build_object('key', v_key, 'bpm', 110, 'bars', 32, 'rep', v_rep));
        end loop;
    end loop;

    update education.edu_attempt set credited_seconds = 18 * 70, state = 'completed',
           completed_at = now() where id = v_attempt;

    insert into education.edu_evidence
        (assignment_id, step_id, student_member_id, level, source, source_ref, metrics)
        values (v_assignment, null, v_sa, 'self_reported', 'practice_log', 'manual-35',
                '{"minutes": 35, "note": "Db still shaky"}'::jsonb);

    insert into education.edu_audit (actor_member_id, action, subject_ref)
        values (v_sa, 'demo_seed', v_assignment::text);

    raise notice 'seeded: 1 enrollment, 1 assignment, 2 steps, 19 evidence rows';
end
$$;
