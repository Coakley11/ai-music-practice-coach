-- 006: reusable practice programs, their sessions and steps.
--
-- The efficiency requirement behind this: a teacher with 30 students must not build the same
-- practice program 30 times. Three structures make that possible without duplicating anything:
--
--   edu_program          a named, reusable program owned by a teacher. No dates, no students.
--   edu_program_session  one practice session in it: objective, duration, review requirement, and
--                        which day it falls on (weekday for a weekly cadence, day_offset for daily).
--   edu_program_step     the activities inside a session: an activity key from the registry, the
--                        prescribed settings, and the requirements.
--
-- Scheduling then generates ordinary edu_assignment rows from a program. That is deliberate: an
-- assignment already supports many students through edu_assignment_target, so assigning a program
-- to 30 students is ONE assignment per session with 30 targets, not 30 assignments. It also means
-- every Phase 2 guarantee -- launch, evidence, the five levels, revocation -- applies to scheduled
-- work with no new machinery.
--
-- program_session_id records where a generated assignment came from, so "edit future weeks" can
-- find them and history stays untouched.
--
-- A program is teacher-private: students never read programs, only the assignments generated from
-- them. There is deliberately no student policy on these three tables.

create table if not exists education.edu_program (
    id                 uuid        primary key default gen_random_uuid(),
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    org_id             uuid        references education.edu_org (id) on delete set null,
    name               text        not null check (length(btrim(name)) between 1 and 200),
    description        text        not null default '',
    cadence            text        not null default 'weekly'
                                   check (cadence in ('daily', 'weekly')),
    created_at         timestamptz not null default now(),
    archived_at        timestamptz
);

create index if not exists edu_program_teacher_idx
    on education.edu_program (teacher_member_id);

create table if not exists education.edu_program_session (
    id              uuid        primary key default gen_random_uuid(),
    program_id      uuid        not null references education.edu_program (id) on delete cascade,
    order_index     integer     not null default 0,
    title           text        not null check (length(btrim(title)) between 1 and 200),
    objective       text        not null default '',
    instructions    text        not null default '',
    total_minutes   integer     check (total_minutes is null or total_minutes between 1 and 600),
    completion_rule jsonb       not null default
                    '{"require_recording": false, "require_ai_report": false,
                      "require_teacher_review": true, "min_credited_minutes": 0,
                      "min_verification_level": "self_reported"}'::jsonb,
    weekday         integer     check (weekday is null or weekday between 0 and 6),
    day_offset      integer     check (day_offset is null or day_offset >= 0),
    created_at      timestamptz not null default now()
);

create unique index if not exists edu_program_session_order_uidx
    on education.edu_program_session (program_id, order_index);

create table if not exists education.edu_program_step (
    id            uuid    primary key default gen_random_uuid(),
    session_id    uuid    not null references education.edu_program_session (id) on delete cascade,
    order_index   integer not null default 0,
    activity_kind text    not null check (activity_kind in (
                      'key_cycling', 'song_aware_coaching', 'backing_track', 'practice_melody',
                      'lead_sheet', 'motif_improvisation', 'practice_mission', 'warmup_scales',
                      'composition', 'multitrack_recording',
                      'song_practice', 'song_section', 'song_coaching', 'custom_progression',
                      'mission', 'motif', 'multitrack', 'ai_coaching', 'warmup', 'technique',
                      'other')),
    settings      jsonb   not null default '{}'::jsonb,
    requirements  jsonb   not null default '{}'::jsonb
);

create unique index if not exists edu_program_step_order_uidx
    on education.edu_program_step (session_id, order_index);

-- Where a generated assignment came from. Null for one-off assignments built by hand.
alter table education.edu_assignment
    add column if not exists program_session_id uuid
        references education.edu_program_session (id) on delete set null;

create index if not exists edu_assignment_program_session_idx
    on education.edu_assignment (program_session_id) where program_session_id is not null;

-- Ownership helper. SECURITY DEFINER with a pinned search_path, like the others, so a policy can
-- ask about a program without recursing through the program's own policy.
create or replace function education.edu_owns_program(p_program uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_program p
        join education.edu_member m on m.id = p.teacher_member_id
        where p.id = p_program
          and m.auth_user_id = auth.uid()
          and m.role = 'teacher'
          and m.status = 'active'
    );
$$;

create or replace function education.edu_owns_program_session(p_session uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_program_session s
        where s.id = p_session
          and education.edu_owns_program(s.program_id)
    );
$$;

do $$
declare
    t text;
begin
    foreach t in array array['edu_program', 'edu_program_session', 'edu_program_step']
    loop
        execute format('alter table education.%I enable row level security', t);
        execute format('alter table education.%I force row level security', t);
        execute format('revoke all on education.%I from anon', t);
        execute format('grant select, insert, update, delete on education.%I to authenticated', t);
    end loop;
end
$$;

-- A teacher reads and writes their own programs. No student policy exists, so a student sees
-- nothing here at all -- they see the assignments generated from a program, never the program.
create policy edu_program_all_owner on education.edu_program
    for all to authenticated
    using (education.edu_owns_program(id))
    with check (education.edu_owns_program(id));

create policy edu_program_session_all_owner on education.edu_program_session
    for all to authenticated
    using (education.edu_owns_program(program_id))
    with check (education.edu_owns_program(program_id));

create policy edu_program_step_all_owner on education.edu_program_step
    for all to authenticated
    using (education.edu_owns_program_session(session_id))
    with check (education.edu_owns_program_session(session_id));
