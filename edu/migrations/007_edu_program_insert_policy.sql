-- 007: fix the INSERT check on edu_program.
--
-- 006 gave edu_program a single FOR ALL policy whose WITH CHECK called edu_owns_program(id). That
-- works for every operation except the one that matters most: on INSERT the row does not exist
-- yet, so the helper's lookup by id finds nothing and the check fails. Creating a program was
-- impossible -- "new row violates row-level security policy for table edu_program".
--
-- A WITH CHECK must validate the INCOMING row's own columns, not re-read the table it is inserting
-- into. So the check now asks whether teacher_member_id is one of the caller's own active teacher
-- rows, which is exactly the rule intended, and USING keeps the existing ownership test for
-- reads, updates and deletes.

create or replace function education.edu_is_my_teacher_member(p_member uuid)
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
          and m.role = 'teacher'
          and m.status = 'active'
    );
$$;

drop policy if exists edu_program_all_owner on education.edu_program;
create policy edu_program_all_owner on education.edu_program
    for all to authenticated
    using (education.edu_owns_program(id))
    with check (education.edu_is_my_teacher_member(teacher_member_id));
