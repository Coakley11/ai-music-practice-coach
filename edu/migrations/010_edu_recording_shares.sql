-- 010: recording submissions, by reference and by the student's deliberate act.
--
-- The investigation behind this shape (edu/planning/PHASE3_EXPANDED_REQUIREMENTS.md, last section):
-- media_storage.py already keeps a user's recordings per user and per workspace, caps a recording
-- at 50 MB and already meters egress. So the educational system must NOT store audio. It stores a
-- pointer to a recording the student already has, plus the fact that they chose to share that one
-- recording with one teacher for one assignment.
--
--   Storage cost: zero additional bytes.
--   Egress: only when a teacher actually plays a submission, attributable to that teacher.
--
-- What is deliberately NOT here, and must not be added without the owner's approval:
--
--   * any audio, or any copy of it;
--   * any signed URL, any service-role download, or any other means of actually fetching the
--     object. A teacher reading a student's object crosses from `education` into the media path,
--     which needs a grant that is a live Supabase change. This organisation also has an open
--     egress concern, and teacher playback of student recordings is exactly the traffic that would
--     worsen it. So the pointer and the consent are stored; the fetch is not built.
--
-- D12 and the owner's instruction both say nothing is exposed automatically. A recording reaches a
-- teacher only through a row here, which only the student can create.

create table if not exists education.edu_recording_share (
    id                 uuid        primary key default gen_random_uuid(),
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    assignment_id      uuid        not null references education.edu_assignment (id) on delete cascade,
    step_id            uuid        references education.edu_assignment_step (id) on delete set null,
    -- An opaque pointer into the student's own media. Never audio, never a URL.
    recording_ref      text        not null check (length(btrim(recording_ref)) between 1 and 500),
    -- Metadata the student is choosing to disclose along with it.
    filename           text        not null default '',
    duration_seconds   integer     check (duration_seconds is null or duration_seconds >= 0),
    student_note       text        not null default '',
    shared_at          timestamptz not null default now(),
    revoked_at         timestamptz,
    constraint edu_recording_share_distinct check (student_member_id <> teacher_member_id),
    -- One share per recording per assignment, so a replayed submit does not stack up rows.
    unique (assignment_id, student_member_id, recording_ref)
);

create index if not exists edu_recording_share_teacher_idx
    on education.edu_recording_share (teacher_member_id, shared_at desc)
    where revoked_at is null;

create index if not exists edu_recording_share_student_idx
    on education.edu_recording_share (student_member_id, shared_at desc);

alter table education.edu_recording_share enable row level security;
alter table education.edu_recording_share force row level security;
revoke all on education.edu_recording_share from anon;
grant select, insert, update, delete on education.edu_recording_share to authenticated;

-- The student creates the share, and only ever for themselves. Both halves are checked against
-- columns of the row, per the rule 007 and 008 taught -- never by looking the row up by its own id.
drop policy if exists edu_recording_share_insert_student on education.edu_recording_share;
create policy edu_recording_share_insert_student on education.edu_recording_share
    for insert to authenticated
    with check (
        education.edu_is_my_member(student_member_id)
        and education.edu_assignment_targets_me(assignment_id)
    );

-- A student reads and withdraws their own shares. Withdrawing is theirs by right: a recording is
-- the student's, and consent that cannot be taken back is not consent.
drop policy if exists edu_recording_share_rw_student on education.edu_recording_share;
create policy edu_recording_share_rw_student on education.edu_recording_share
    for select to authenticated
    using (education.edu_is_my_member(student_member_id));

drop policy if exists edu_recording_share_revoke_student on education.edu_recording_share;
create policy edu_recording_share_revoke_student on education.edu_recording_share
    for update to authenticated
    using (education.edu_is_my_member(student_member_id))
    with check (education.edu_is_my_member(student_member_id));

drop policy if exists edu_recording_share_delete_student on education.edu_recording_share;
create policy edu_recording_share_delete_student on education.edu_recording_share
    for delete to authenticated
    using (education.edu_is_my_member(student_member_id));

-- The teacher it was shared with can read it while it stands. Not after it is withdrawn, and never
-- a share addressed to somebody else.
drop policy if exists edu_recording_share_read_teacher on education.edu_recording_share;
create policy edu_recording_share_read_teacher on education.edu_recording_share
    for select to authenticated
    using (
        education.edu_is_my_teacher_member(teacher_member_id)
        and revoked_at is null
    );
