-- 009: the expanded Phase 3 brief -- templates, persisted recurring schedules, lesson mode,
-- notifications and long-term curriculum goals.
--
-- RULE for every policy added here, learned the hard way in 007 and 008:
--   write USING and WITH CHECK against a COLUMN OF THE ROW, never by looking the row up by its own
--   id, and never through a STABLE helper that queries the table the statement is writing.
-- A WITH CHECK that re-reads the table cannot pass on INSERT (the row is not there yet), and a
-- USING that re-reads it cannot pass on INSERT ... RETURNING (the statement's own row is not in its
-- snapshot). edu_owns_program(program_id) and edu_is_my_teacher_member(teacher_member_id) are both
-- safe because the argument is a column on the row being written; edu_owns_program(id) was not.

-- --------------------------------------------------------------------------------------------
-- A program remembers what it was generated from, and whether it is a reusable template.
-- --------------------------------------------------------------------------------------------
alter table education.edu_program
    add column if not exists is_template     boolean not null default false,
    add column if not exists source_template text    not null default '',
    add column if not exists level           text    not null default '',
    add column if not exists focus           text    not null default '',
    add column if not exists instrument      text    not null default '',
    add column if not exists genre           text    not null default '',
    -- Set when this program is a personalised copy for one student. The owner's requirement:
    -- "Support individual adjustments without unintentionally changing assignments already issued
    -- to other students." A per-student change clones into one of these rather than editing the
    -- shared program.
    add column if not exists personalised_for uuid
        references education.edu_member (id) on delete cascade,
    add column if not exists cloned_from uuid
        references education.edu_program (id) on delete set null;

create index if not exists edu_program_template_idx
    on education.edu_program (teacher_member_id, is_template);

create index if not exists edu_program_personalised_idx
    on education.edu_program (personalised_for) where personalised_for is not null;

-- A step carries its own duration. It used to live only inside requirements, which worked for
-- activities that declare a 'minutes' requirement and silently lost it for those that do not.
alter table education.edu_program_step
    add column if not exists minutes      integer not null default 0
        check (minutes >= 0 and minutes <= 600),
    add column if not exists objective    text not null default '',
    add column if not exists instructions text not null default '';

alter table education.edu_assignment_step
    add column if not exists minutes      integer not null default 0
        check (minutes >= 0 and minutes <= 600),
    add column if not exists objective    text not null default '',
    add column if not exists instructions text not null default '';

-- --------------------------------------------------------------------------------------------
-- Lesson mode. Activity done with the teacher present is recorded and kept out of homework
-- totals, so lesson time is not counted twice as practice the student did alone.
-- --------------------------------------------------------------------------------------------
alter table education.edu_assignment
    add column if not exists scope text not null default 'homework'
        check (scope in ('homework', 'lesson'));

-- --------------------------------------------------------------------------------------------
-- A persisted scheduling run. This is what makes "copy last week", "change future weeks" and
-- "preserve history" answerable: each run records exactly what was generated and from what.
-- --------------------------------------------------------------------------------------------
create table if not exists education.edu_program_schedule (
    id           uuid        primary key default gen_random_uuid(),
    program_id   uuid        not null references education.edu_program (id) on delete cascade,
    starts_on    date        not null,
    ends_on      date        not null,
    weekdays     integer[]   not null default '{}',
    created_at   timestamptz not null default now(),
    cancelled_at timestamptz,
    constraint edu_program_schedule_range check (ends_on >= starts_on)
);

create index if not exists edu_program_schedule_program_idx
    on education.edu_program_schedule (program_id);

-- Which scheduling run produced an assignment. Null for assignments built by hand.
alter table education.edu_assignment
    add column if not exists schedule_id uuid
        references education.edu_program_schedule (id) on delete set null;

create index if not exists edu_assignment_schedule_idx
    on education.edu_assignment (schedule_id) where schedule_id is not null;

-- --------------------------------------------------------------------------------------------
-- In-app notifications. "The teacher should not need to manually ask every student how much of
-- their homework they completed."
-- --------------------------------------------------------------------------------------------
create table if not exists education.edu_notification (
    id                uuid        primary key default gen_random_uuid(),
    member_id         uuid        not null references education.edu_member (id) on delete cascade,
    kind              text        not null check (kind in (
                          'assignment_assigned', 'assignment_completed', 'duration_met',
                          'recording_submitted', 'review_needed', 'feedback_received',
                          'schedule_changed')),
    assignment_id     uuid        references education.edu_assignment (id) on delete cascade,
    about_member_id   uuid        references education.edu_member (id) on delete cascade,
    body              text        not null default '',
    created_at        timestamptz not null default now(),
    read_at           timestamptz
);

create index if not exists edu_notification_unread_idx
    on education.edu_notification (member_id, created_at desc) where read_at is null;

-- Deduplication: the same fact must not queue twice when a rerun replays the hook that raised it.
create unique index if not exists edu_notification_dedupe_uidx
    on education.edu_notification (member_id, kind, coalesce(assignment_id, member_id),
                                   coalesce(about_member_id, member_id));

-- --------------------------------------------------------------------------------------------
-- Long-term curriculum and skill development.
-- --------------------------------------------------------------------------------------------
create table if not exists education.edu_curriculum_goal (
    id                uuid        primary key default gen_random_uuid(),
    teacher_member_id uuid        not null references education.edu_member (id) on delete cascade,
    student_member_id uuid        not null references education.edu_member (id) on delete cascade,
    title             text        not null check (length(btrim(title)) between 1 and 200),
    detail            text        not null default '',
    skill_area        text        not null default '',
    target_level      text        not null default ''
                                  check (target_level in ('', 'beginner', 'intermediate', 'advanced')),
    status            text        not null default 'active'
                                  check (status in ('active', 'achieved', 'paused', 'dropped')),
    -- What the teacher accepts as having met the goal. Never inferred from minutes alone.
    evidence_note     text        not null default '',
    opened_at         timestamptz not null default now(),
    achieved_at       timestamptz,
    constraint edu_goal_distinct_parties check (teacher_member_id <> student_member_id),
    constraint edu_goal_achieved_has_date
        check (status <> 'achieved' or achieved_at is not null)
);

create index if not exists edu_curriculum_goal_student_idx
    on education.edu_curriculum_goal (student_member_id, status);

-- --------------------------------------------------------------------------------------------
-- Helper: is this member row me, in any role? Needed because a notification is addressed to a
-- member and a student must read their own goals.
-- --------------------------------------------------------------------------------------------
create or replace function education.edu_is_my_member(p_member uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_member m
        where m.id = p_member
          and m.auth_user_id = auth.uid()
          and m.status = 'active'
    );
$$;

-- --------------------------------------------------------------------------------------------
-- RLS
-- --------------------------------------------------------------------------------------------
do $$
declare
    t text;
begin
    foreach t in array array['edu_program_schedule', 'edu_notification', 'edu_curriculum_goal']
    loop
        execute format('alter table education.%I enable row level security', t);
        execute format('alter table education.%I force row level security', t);
        execute format('revoke all on education.%I from anon', t);
        execute format('grant select, insert, update, delete on education.%I to authenticated', t);
    end loop;
end
$$;

-- A schedule belongs to its program's teacher. program_id is a column on the row, so this is safe
-- for INSERT and for INSERT ... RETURNING.
drop policy if exists edu_program_schedule_all_owner on education.edu_program_schedule;
create policy edu_program_schedule_all_owner on education.edu_program_schedule
    for all to authenticated
    using (education.edu_owns_program(program_id))
    with check (education.edu_owns_program(program_id));

-- A notification is read and dismissed by its addressee, and by nobody else. Writes come from the
-- application acting as the member who caused the fact, so the sender must be the addressee's
-- teacher or the addressee themselves.
drop policy if exists edu_notification_read_own on education.edu_notification;
create policy edu_notification_read_own on education.edu_notification
    for select to authenticated
    using (education.edu_is_my_member(member_id));

drop policy if exists edu_notification_update_own on education.edu_notification;
create policy edu_notification_update_own on education.edu_notification
    for update to authenticated
    using (education.edu_is_my_member(member_id))
    with check (education.edu_is_my_member(member_id));

drop policy if exists edu_notification_insert_related on education.edu_notification;
create policy edu_notification_insert_related on education.edu_notification
    for insert to authenticated
    with check (
        education.edu_is_my_member(member_id)
        or education.edu_is_active_teacher_of(member_id)
        or education.edu_is_my_member(about_member_id)
    );

-- A goal is written by the teacher who owns it and read by the student it is about. The student
-- cannot change it -- it is the teacher's professional judgment, not a shared document.
drop policy if exists edu_curriculum_goal_all_teacher on education.edu_curriculum_goal;
create policy edu_curriculum_goal_all_teacher on education.edu_curriculum_goal
    for all to authenticated
    using (education.edu_is_my_teacher_member(teacher_member_id))
    with check (
        education.edu_is_my_teacher_member(teacher_member_id)
        and education.edu_is_active_teacher_of(student_member_id)
    );

drop policy if exists edu_curriculum_goal_read_student on education.edu_curriculum_goal;
create policy edu_curriculum_goal_read_student on education.edu_curriculum_goal
    for select to authenticated
    using (education.edu_is_my_member(student_member_id));
