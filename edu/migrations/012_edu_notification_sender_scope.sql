-- 012: close a cross-tenant spam vector in the notification insert policy.
--
-- 009 allowed an insert when any of three things held:
--
--     edu_is_my_member(member_id)          -- a note to myself
--     edu_is_active_teacher_of(member_id)  -- my teacher writing to my student
--     edu_is_my_member(about_member_id)    -- a fact ABOUT me
--
-- The third clause is needed: a student submitting work or sharing a recording raises news for
-- their teacher, and the student is the one acting. But as written it only asks that the
-- notification be about the sender -- it never asks who the ADDRESSEE is. So a student could insert
-- a notification addressed to ANY member id, in any organisation, as long as it was about
-- themselves. That is a cross-tenant message channel, which is not what a notification table is for.
--
-- Fixed by requiring the addressee to actually be one of the sender's own active teachers. The news
-- a student can raise is now exactly the news their own teacher should receive.

create or replace function education.edu_is_my_teacher(p_teacher uuid)
returns boolean
language sql
stable
security definer
set search_path = education, pg_temp
as $$
    select exists (
        select 1
        from education.edu_enrollment e
        join education.edu_member student on student.id = e.student_member_id
        where e.teacher_member_id = p_teacher
          and e.status = 'active'
          and student.auth_user_id = auth.uid()
          and student.role = 'student'
          and student.status = 'active'
    );
$$;

drop policy if exists edu_notification_insert_related on education.edu_notification;
create policy edu_notification_insert_related on education.edu_notification
    for insert to authenticated
    with check (
        -- A note to myself.
        education.edu_is_my_member(member_id)
        -- A teacher writing to their own active student.
        or education.edu_is_active_teacher_of(member_id)
        -- A student raising news about themselves, to one of their OWN active teachers.
        or (education.edu_is_my_member(about_member_id)
            and education.edu_is_my_teacher(member_id))
    );
