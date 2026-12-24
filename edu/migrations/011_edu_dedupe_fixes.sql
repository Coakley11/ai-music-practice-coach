-- 011: two defects found by reading 009 back, both in the same family -- a uniqueness rule that
-- was either missing where it mattered or too broad to live with.

-- --------------------------------------------------------------------------------------------
-- 1. A student could be targeted at the same assignment twice.
--
-- edu_assignment_target has no uniqueness on (assignment_id, student_member_id), so nothing stopped
-- a second row. That is not a cosmetic duplicate: assigned_minutes_by_day() joins targets to count
-- a student's daily target, so a duplicate row silently DOUBLES the minutes a teacher sees as
-- assigned. An inflated "assigned 180" against a real 90 is exactly the kind of wrong number this
-- system exists to avoid.
--
-- A class target is left alone: the same class may legitimately appear once, and the existing check
-- constraint already guarantees exactly one of student or class is set.
-- --------------------------------------------------------------------------------------------
do $$
declare
    duplicates integer;
begin
    select count(*) into duplicates from (
        select assignment_id, student_member_id
        from education.edu_assignment_target
        where student_member_id is not null
        group by assignment_id, student_member_id
        having count(*) > 1
    ) d;
    if duplicates > 0 then
        -- Report rather than delete. Removing rows is a data decision, not a migration's to make.
        raise exception
            'education.edu_assignment_target already holds % duplicated (assignment, student) '
            'pairs. Resolve them before applying this migration; assigned-minute totals for those '
            'assignments are currently doubled.', duplicates;
    end if;
end
$$;

create unique index if not exists edu_target_student_uidx
    on education.edu_assignment_target (assignment_id, student_member_id)
    where student_member_id is not null;

-- --------------------------------------------------------------------------------------------
-- 2. The notification dedupe index was too broad to live with.
--
-- 009 deduplicated on (member_id, kind, coalesce(assignment_id, member_id),
-- coalesce(about_member_id, member_id)). For a notification with no assignment -- a changed
-- schedule, say -- both coalesce arms collapse to member_id, so a member could receive exactly ONE
-- such notification EVER. A teacher who rescheduled twice would never be told again.
--
-- Replaced with the pattern edu_evidence already uses: an explicit key, unique only when it is set.
-- A caller that wants replay protection names what the fact IS; a caller that does not want it
-- leaves the key empty and repeats are allowed. Replay protection becomes a decision at the call
-- site instead of a rule the schema imposes on every kind at once.
-- --------------------------------------------------------------------------------------------
alter table education.edu_notification
    add column if not exists dedupe_key text not null default '';

drop index if exists education.edu_notification_dedupe_uidx;

create unique index if not exists edu_notification_dedupe_uidx
    on education.edu_notification (member_id, kind, dedupe_key)
    where dedupe_key <> '';
