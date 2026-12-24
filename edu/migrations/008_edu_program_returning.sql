-- 008: make edu_program's policy readable by INSERT ... RETURNING.
--
-- 007 fixed the WITH CHECK but the insert still failed, and the reason is worth recording because
-- it is easy to hit again.
--
-- `INSERT ... RETURNING` re-checks the returned row against the policy's USING expression. That
-- expression was edu_owns_program(id), which looks the row up BY ID in edu_program. The function is
-- STABLE, so its query runs against the statement's snapshot -- and a row inserted by that same
-- statement is not in that snapshot. The lookup therefore found nothing and the insert was refused,
-- while the identical insert WITHOUT a RETURNING clause succeeded. That asymmetry is what pinned it
-- down.
--
-- The fix is to stop the indirection. edu_program.teacher_member_id is on the row itself, so the
-- policy asks about that column directly instead of re-reading the table to discover its own
-- teacher. No snapshot is involved and the rule is identical.
--
-- edu_owns_program() stays, because the child tables genuinely do need to ask about a DIFFERENT
-- row (their program_id), which exists before they are inserted.

drop policy if exists edu_program_all_owner on education.edu_program;
create policy edu_program_all_owner on education.edu_program
    for all to authenticated
    using (education.edu_is_my_teacher_member(teacher_member_id))
    with check (education.edu_is_my_teacher_member(teacher_member_id));
