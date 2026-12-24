-- 005: let one account hold more than one educational role.
--
-- 001 declared `auth_user_id uuid not null unique` on edu_member, which caps a person at ONE role
-- and makes the approved role switcher (decisions R5 and D3) impossible. The intent in 001 was
-- already correct -- its own comment says "a teacher who is also somebody's student needs two rows"
-- and it creates a unique index on (auth_user_id, role) to express that -- but the column-level
-- UNIQUE contradicts it and wins.
--
-- Nothing had exercised it until a test registered a teacher as also being a student and got
-- "duplicate key value violates unique constraint edu_member_auth_user_id_key".
--
-- Dropping it loses no protection: edu_member_user_role_uidx still forbids two rows for the same
-- person in the same role, which is the rule that was actually wanted.

alter table education.edu_member
    drop constraint if exists edu_member_auth_user_id_key;

-- Restate the real rule, in case the index above was ever dropped with the constraint.
create unique index if not exists edu_member_user_role_uidx
    on education.edu_member (auth_user_id, role);
