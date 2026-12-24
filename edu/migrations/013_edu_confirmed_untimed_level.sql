-- 013: "the application saw this, but cannot say for how long" becomes a level of its own.
--
-- Three activities -- song-aware coaching, practice missions and composition -- emit a signal when
-- the student uses them, but nothing about that signal carries a duration. Until now they were
-- stored as 'auto_tracked' with credited_seconds simply left out of the metrics blob. Two things
-- were wrong with that. A teacher grouping evidence by level saw "Measured by the application"
-- against a row that measured nothing; and "contributes no minutes" depended on every present and
-- future call site remembering to omit a key, rather than on the data model.
--
-- 'confirmed_untimed' is deliberately NOT in edu_minutes.DURATION_LEVELS, so row_minutes() returns
-- zero for it before it ever reads the metrics. A confirmation cannot become practice time even if
-- a caller mistakenly attaches seconds to one.
--
-- Existing rows are left exactly as they are. Nothing is rewritten: edu_minutes.is_engagement still
-- recognises the old shape (auto_tracked + carries_duration false), so evidence banked before this
-- migration keeps the meaning it was banked with. Rewriting history to match a new vocabulary would
-- destroy the distinction between what was recorded and what we now call it.

-- 1. The CHECK constraint. 001 declared it inline, so PostgreSQL will have named it
--    edu_evidence_level_check -- but that is a guess about an auto-generated name, and
--    "drop constraint if exists <wrong name>" succeeds silently while leaving the old constraint in
--    place. The new level would then be refused by a constraint this migration believed it had
--    replaced. So: find every check constraint on the table that mentions the old vocabulary and
--    drop it by its real name, then assert at the end that the new level is actually accepted.
do $$
declare
    con record;
    dropped int := 0;
begin
    for con in
        select c.conname
        from pg_constraint c
        join pg_class t on t.oid = c.conrelid
        join pg_namespace n on n.oid = t.relnamespace
        where n.nspname = 'education'
          and t.relname = 'edu_evidence'
          and c.contype = 'c'
          and pg_get_constraintdef(c.oid) like '%auto_tracked%'
    loop
        execute format('alter table education.edu_evidence drop constraint %I', con.conname);
        dropped := dropped + 1;
    end loop;
    if dropped = 0 then
        raise exception
            'migration 013 found no level CHECK constraint on edu_evidence to replace. The table '
            'is not in the shape 001 created, so stopping rather than adding a second constraint '
            'beside an unknown one.';
    end if;
end
$$;

alter table education.edu_evidence
    add constraint edu_evidence_level_check check (level in (
        'auto_tracked',        -- the app observed it AND can put minutes on it
        'confirmed_untimed',   -- the app observed it and explicitly cannot put minutes on it
        'self_reported',       -- the student asserted it
        'recording_submitted', -- a take exists
        'ai_analyzed',         -- analysis ran on that take
        'teacher_reviewed'));  -- a teacher judged it

-- 2. The student insert policy. Without this the new level is refused by RLS and every
--    confirmation write fails, so the two must change together.
drop policy if exists edu_evidence_insert_student on education.edu_evidence;

create policy edu_evidence_insert_student on education.edu_evidence
    for insert to authenticated
    with check (
        student_member_id = education.edu_my_member_id('student')
        and education.edu_assignment_targets_me(assignment_id)
        -- A student may record what they did and what the app saw, whether or not the app could
        -- time it. They may NOT mint the three levels that require a teacher or an analysis run.
        and level in ('auto_tracked', 'confirmed_untimed', 'self_reported', 'recording_submitted')
    );

-- 3. Prove it. A migration that silently failed to widen the constraint would leave every
--    confirmation write failing at runtime, far from here and with a much less obvious message.
--
--    Checked by reading the constraint definition rather than by attempting an insert. edu_evidence
--    has FORCE ROW LEVEL SECURITY, so even the table owner is subject to its policies: a probe
--    insert could fail on privilege or on a foreign key and tell us nothing about the constraint,
--    and a migration whose self-check can break for unrelated reasons is worse than one with none.
do $$
declare
    def text;
begin
    select pg_get_constraintdef(c.oid) into def
    from pg_constraint c
    join pg_class t on t.oid = c.conrelid
    join pg_namespace n on n.oid = t.relnamespace
    where n.nspname = 'education'
      and t.relname = 'edu_evidence'
      and c.contype = 'c'
      and c.conname = 'edu_evidence_level_check';

    if def is null then
        raise exception 'migration 013 did not take: edu_evidence_level_check is missing.';
    end if;
    if def not like '%confirmed_untimed%' then
        raise exception
            'migration 013 did not take: edu_evidence still refuses ''confirmed_untimed''. Its '
            'constraint reads: %', def;
    end if;
    -- The levels only a teacher or an analysis run may produce must still be inside the constraint
    -- (the column accepts them; the student INSERT policy is what withholds them).
    if def not like '%teacher_reviewed%' or def not like '%ai_analyzed%' then
        raise exception
            'migration 013 narrowed the constraint instead of widening it. It reads: %', def;
    end if;
end
$$;
