-- Teacher & Student Center — P0 core schema.
--
-- NOT APPLIED ANYWHERE. This file is reviewed before it is ever run, and when it is run it is run
-- against an ISOLATED education Supabase project only (see docs/EDU_P0_SETUP_CHECKLIST.md).
-- It must never be executed against the shared suite project.
--
-- Design notes that the reader should not have to infer:
--   * An account is the immutable Supabase Auth user id, exactly as suite_access_policy.py requires.
--     No email, display name, workspace id or external_id is ever an identity here.
--   * org_id is nullable everywhere from day one so a solo teacher is simply an org-less teacher and
--     the institutional tier (P6) is additive rather than a migration.
--   * Permission derives ONLY from edu_enrollment. Class membership, org membership and shared
--     libraries grant nothing on their own.
--   * RLS lives in 002_edu_rls.sql. This file creates no policy, so nothing here is reachable by a
--     non-superuser until that file runs.

begin;

create extension if not exists pgcrypto;

-- A dedicated schema, not `public`. This is the whole security boundary for the shared-project
-- plan: Supabase grants its defaults on `public` (including ALTER DEFAULT PRIVILEGES, so future
-- tables inherit them), and service_role has BYPASSRLS, which bypasses POLICIES but not
-- PRIVILEGES. A schema we create and never grant to service_role is therefore unreachable by the
-- suite's service key, whatever its policies say.
--
-- Two rules that must never be relaxed:
--   * no GRANT of any kind to service_role or anon on this schema;
--   * no ALTER DEFAULT PRIVILEGES for this schema, or future tables would inherit access.
-- Both are asserted on every security run, so drift fails a test instead of opening a hole.

create schema if not exists education;

revoke all on schema education from public;
grant usage on schema education to authenticated;

-- ---------------------------------------------------------------------------
-- Accounts and relationships
-- ---------------------------------------------------------------------------

create table if not exists education.edu_org (
    id          uuid primary key default gen_random_uuid(),
    name        text        not null check (length(btrim(name)) between 1 and 200),
    kind        text        not null default 'school'
                            check (kind in ('school', 'conservatory', 'department', 'studio')),
    status      text        not null default 'active'
                            check (status in ('active', 'suspended', 'closed')),
    created_at  timestamptz not null default now()
);

create table if not exists education.edu_member (
    id            uuid primary key default gen_random_uuid(),
    org_id        uuid        references education.edu_org (id) on delete set null,
    auth_user_id  uuid        not null unique,     -- the ONLY identity
    role          text        not null check (role in ('teacher', 'student', 'school_admin')),
    status        text        not null default 'pending'
                              check (status in ('pending', 'active', 'suspended')),
    display_name  text        not null default '',
    is_minor      boolean     not null default false,
    created_at    timestamptz not null default now()
);

create index if not exists edu_member_auth_user_idx on education.edu_member (auth_user_id);
create index if not exists edu_member_org_idx       on education.edu_member (org_id) where org_id is not null;

-- A person is one member row per role at most: a teacher who is also somebody's student needs two
-- rows, and they are distinct subjects everywhere below.
create unique index if not exists edu_member_user_role_uidx
    on education.edu_member (auth_user_id, role);

create table if not exists education.edu_class (
    id                 uuid primary key default gen_random_uuid(),
    org_id             uuid        references education.edu_org (id) on delete set null,
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    name               text        not null check (length(btrim(name)) between 1 and 200),
    created_at         timestamptz not null default now(),
    archived_at        timestamptz
);

create index if not exists edu_class_teacher_idx on education.edu_class (teacher_member_id);

create table if not exists education.edu_class_member (
    class_id           uuid not null references education.edu_class (id)  on delete cascade,
    student_member_id  uuid not null references education.edu_member (id) on delete cascade,
    added_at           timestamptz not null default now(),
    primary key (class_id, student_member_id)
);

-- Consent is written BEFORE an enrollment may become active. For a minor this is the parental
-- record; granted_by names who gave it, never the student.
create table if not exists education.edu_consent (
    id                 uuid primary key default gen_random_uuid(),
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    kind               text        not null
                                   check (kind in ('student_self', 'parent_guardian', 'school')),
    granted_by         text        not null default '',
    evidence           jsonb       not null default '{}'::jsonb,
    granted_at         timestamptz not null default now(),
    revoked_at         timestamptz
);

create index if not exists edu_consent_student_idx on education.edu_consent (student_member_id);

-- The invite carries no email and no raw token: only hashes, so a leaked table row cannot be
-- replayed as a link and cannot be mined for addresses.
create table if not exists education.edu_invite (
    id                     uuid primary key default gen_random_uuid(),
    teacher_member_id      uuid        not null references education.edu_member (id) on delete cascade,
    org_id                 uuid        references education.edu_org (id) on delete set null,
    email_hash             text        not null default '',
    token_hash             text        not null unique,
    expires_at             timestamptz not null,
    consumed_at            timestamptz,
    consumed_by_member_id  uuid        references education.edu_member (id) on delete set null,
    created_at             timestamptz not null default now(),
    constraint edu_invite_expiry_future check (expires_at > created_at)
);

create index if not exists edu_invite_teacher_idx on education.edu_invite (teacher_member_id);

-- THE permission primitive. Every teacher read of student data derives from an 'active' row here.
create table if not exists education.edu_enrollment (
    id                 uuid primary key default gen_random_uuid(),
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    org_id             uuid        references education.edu_org (id) on delete set null,
    status             text        not null default 'invited'
                                   check (status in ('invited', 'active', 'revoked')),
    -- scope defaults deliberately to assignments only. full_practice_history is a SEPARATE consent
    -- and is never implied by accepting an invitation.
    scope              jsonb       not null default
                       '{"assignments_only": true, "full_practice_history": false,
                         "recordings": "on_submission"}'::jsonb,
    consent_id         uuid        references education.edu_consent (id) on delete set null,
    invited_at         timestamptz not null default now(),
    accepted_at        timestamptz,
    revoked_at         timestamptz,
    constraint edu_enrollment_distinct_parties check (teacher_member_id <> student_member_id),
    constraint edu_enrollment_active_needs_consent
        check (status <> 'active' or (accepted_at is not null and consent_id is not null))
);

create unique index if not exists edu_enrollment_pair_uidx
    on education.edu_enrollment (teacher_member_id, student_member_id)
    where status <> 'revoked';

create index if not exists edu_enrollment_student_idx on education.edu_enrollment (student_member_id);
create index if not exists edu_enrollment_teacher_idx on education.edu_enrollment (teacher_member_id);

-- ---------------------------------------------------------------------------
-- Assignments
-- ---------------------------------------------------------------------------

create table if not exists education.edu_assignment (
    id                 uuid primary key default gen_random_uuid(),
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    org_id             uuid        references education.edu_org (id) on delete set null,
    title              text        not null check (length(btrim(title)) between 1 and 200),
    instructions       text        not null default '',
    objective          text        not null default '',
    total_minutes      integer     check (total_minutes is null or total_minutes between 1 and 600),
    opens_at           timestamptz,
    due_at             timestamptz,
    -- What the teacher requires before this counts as complete. min_verification_level is one of the
    -- five levels in edu_evidence.level; the application never promotes a lower level to satisfy it.
    completion_rule    jsonb       not null default
                       '{"require_recording": false, "require_ai_report": false,
                         "require_teacher_review": false, "min_credited_minutes": 0,
                         "min_verification_level": "self_reported"}'::jsonb,
    template_of        uuid        references education.edu_assignment (id) on delete set null,
    created_at         timestamptz not null default now(),
    archived_at        timestamptz
);

create index if not exists edu_assignment_teacher_idx on education.edu_assignment (teacher_member_id);

-- Ordered steps: "Song-Aware Coaching on the verse at 120, THEN Key Cycling through six keys".
-- launch_payload is a workspace-free resume envelope; see edu_launch.py for why it must stay so.
create table if not exists education.edu_assignment_step (
    id             uuid primary key default gen_random_uuid(),
    assignment_id  uuid    not null references education.edu_assignment (id) on delete cascade,
    order_index    integer not null check (order_index >= 0),
    activity_kind  text    not null check (activity_kind in (
                       'song_practice', 'song_section', 'song_coaching', 'key_cycling',
                       'practice_melody', 'lead_sheet', 'backing_track', 'custom_progression',
                       'composition', 'mission', 'motif', 'multitrack', 'ai_coaching',
                       'warmup', 'technique', 'other')),
    launch_payload jsonb   not null default '{}'::jsonb,
    settings       jsonb   not null default '{}'::jsonb,
    requirements   jsonb   not null default '{}'::jsonb,
    unique (assignment_id, order_index)
);

create table if not exists education.edu_assignment_target (
    id                 uuid primary key default gen_random_uuid(),
    assignment_id      uuid        not null references education.edu_assignment (id) on delete cascade,
    student_member_id  uuid        references education.edu_member (id) on delete cascade,
    class_id           uuid        references education.edu_class (id)  on delete cascade,
    assigned_at        timestamptz not null default now(),
    -- exactly one of the two
    constraint edu_target_one_subject check (
        (student_member_id is not null and class_id is null)
        or (student_member_id is null and class_id is not null))
);

create index if not exists edu_target_assignment_idx on education.edu_assignment_target (assignment_id);
create index if not exists edu_target_student_idx    on education.edu_assignment_target (student_member_id);

-- Deferred surfaces: created now so P2 needs no migration, unused by P0/P1.
create table if not exists education.edu_plan (
    id                 uuid primary key default gen_random_uuid(),
    teacher_member_id  uuid not null references education.edu_member (id) on delete cascade,
    student_member_id  uuid references education.edu_member (id) on delete cascade,
    class_id           uuid references education.edu_class (id)  on delete cascade,
    cadence            text not null default 'weekly' check (cadence in ('daily', 'weekly')),
    starts_on          date not null,
    ends_on            date
);

create table if not exists education.edu_plan_item (
    plan_id        uuid    not null references education.edu_plan (id)        on delete cascade,
    assignment_id  uuid    not null references education.edu_assignment (id)  on delete cascade,
    weekday        integer check (weekday is null or weekday between 0 and 6),
    day_offset     integer check (day_offset is null or day_offset >= 0),
    order_index    integer not null default 0,
    primary key (plan_id, assignment_id, order_index)
);

-- ---------------------------------------------------------------------------
-- Doing the work
-- ---------------------------------------------------------------------------

-- One attempt per student per step. resume_state is what makes "pause and come back" work; it holds
-- the same page snapshot the app's own studio_page_persistence already produces.
create table if not exists education.edu_attempt (
    id                 uuid primary key default gen_random_uuid(),
    assignment_id      uuid        not null references education.edu_assignment (id) on delete cascade,
    step_id            uuid        references education.edu_assignment_step (id) on delete cascade,
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    state              text        not null default 'not_started'
                                   check (state in ('not_started', 'in_progress', 'paused', 'completed')),
    started_at         timestamptz,
    last_active_at     timestamptz,
    -- Credited ACTIVE practice seconds. Never wall-clock: see edu_tracking's accounting rules.
    credited_seconds   integer     not null default 0 check (credited_seconds >= 0),
    resume_state       jsonb       not null default '{}'::jsonb,
    completed_at       timestamptz,
    unique (assignment_id, step_id, student_member_id)
);

create index if not exists edu_attempt_student_idx on education.edu_attempt (student_member_id);

-- The five verification levels live in ONE column so that no query can accidentally sum two of them.
-- Nothing in the application may rewrite a row's level upward.
create table if not exists education.edu_evidence (
    id                 uuid primary key default gen_random_uuid(),
    assignment_id      uuid        not null references education.edu_assignment (id) on delete cascade,
    step_id            uuid        references education.edu_assignment_step (id) on delete cascade,
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    attempt_id         uuid        references education.edu_attempt (id) on delete set null,
    level              text        not null check (level in (
                           'auto_tracked',        -- the app observed it
                           'self_reported',       -- the student asserted it
                           'recording_submitted', -- a take exists
                           'ai_analyzed',         -- analysis ran on that take
                           'teacher_reviewed')),  -- a teacher judged it
    source             text        not null default '',  -- e.g. 'key_cycle_pass', 'practice_log'
    source_ref         text        not null default '',  -- session_id / recording_id / analysis id
    observed_at        timestamptz not null default now(),
    metrics            jsonb       not null default '{}'::jsonb
);

create index if not exists edu_evidence_assignment_idx on education.edu_evidence (assignment_id, student_member_id);
create index if not exists edu_evidence_level_idx      on education.edu_evidence (level);

-- Idempotency for automatic tracking: the same observed fact must not be bankable twice when a
-- Streamlit rerun replays a hook.
create unique index if not exists edu_evidence_dedupe_uidx
    on education.edu_evidence (assignment_id, student_member_id, level, source, source_ref)
    where source_ref <> '';

create table if not exists education.edu_submission (
    id                 uuid primary key default gen_random_uuid(),
    assignment_id      uuid        not null references education.edu_assignment (id) on delete cascade,
    student_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    status             text        not null default 'draft'
                                   check (status in ('draft', 'submitted', 'returned', 'accepted')),
    submitted_at       timestamptz,
    student_claim      jsonb       not null default '{}'::jsonb,
    evidence_refs      jsonb       not null default '[]'::jsonb,
    unique (assignment_id, student_member_id)
);

create table if not exists education.edu_review (
    id                 uuid primary key default gen_random_uuid(),
    submission_id      uuid        not null references education.edu_submission (id) on delete cascade,
    teacher_member_id  uuid        not null references education.edu_member (id) on delete cascade,
    disposition        text        not null check (disposition in
                                   ('accepted', 'needs_work', 'incomplete', 'excused')),
    feedback           text        not null default '',
    created_at         timestamptz not null default now()
);

create index if not exists edu_review_submission_idx on education.edu_review (submission_id);

-- Every cross-account read is recorded. Append-only by policy (002).
create table if not exists education.edu_audit (
    id               uuid primary key default gen_random_uuid(),
    actor_member_id  uuid        references education.edu_member (id) on delete set null,
    action           text        not null,
    subject_ref      text        not null default '',
    created_at       timestamptz not null default now()
);

create index if not exists edu_audit_actor_idx on education.edu_audit (actor_member_id, created_at desc);

commit;
