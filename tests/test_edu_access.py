"""Containment tests for the education authorization layer (application second line).

These assert the rules that must hold even if a UI mistake asks the wrong question. The database
policies in edu/migrations/002_edu_rls.sql are the first line and are tested separately against the
isolated project; nothing here proves RLS works.
"""

from __future__ import annotations

import pytest

from edu_access import (
    Assignment,
    Enrollment,
    Member,
    ROLE_SCHOOL_ADMIN,
    ROLE_STUDENT,
    ROLE_TEACHER,
    can_admin_read_org_members,
    can_admin_read_practice_detail,
    can_read_other_student,
    can_student_read_assignment,
    can_student_write_evidence_level,
    can_teacher_read_assignment_evidence,
    can_teacher_read_full_practice_history,
    is_active_teacher_of,
    meets_verification_minimum,
    normalize_auth_user_id,
    teacher_owns_assignment,
)

T_UID = "11111111-1111-4111-8111-111111111111"
S_UID = "22222222-2222-4222-8222-222222222222"
T2_UID = "33333333-3333-4333-8333-333333333333"
S2_UID = "44444444-4444-4444-8444-444444444444"

T_MID = "aaaaaaaa-1111-4111-8111-aaaaaaaaaaaa"
S_MID = "bbbbbbbb-2222-4222-8222-bbbbbbbbbbbb"
T2_MID = "cccccccc-3333-4333-8333-cccccccccccc"
S2_MID = "dddddddd-4444-4444-8444-dddddddddddd"
A_ID = "eeeeeeee-5555-4555-8555-eeeeeeeeeeee"


def teacher(member_id: str = T_MID, auth: str = T_UID, status: str = "active") -> Member:
    return Member(member_id=member_id, auth_user_id=auth, role=ROLE_TEACHER, status=status)


def student(member_id: str = S_MID, auth: str = S_UID, status: str = "active") -> Member:
    return Member(member_id=member_id, auth_user_id=auth, role=ROLE_STUDENT, status=status)


def active_enrollment(**over) -> Enrollment:
    base = dict(
        teacher_member_id=T_MID,
        student_member_id=S_MID,
        status="active",
        consent_id="ffffffff-6666-4666-8666-ffffffffffff",
        accepted=True,
        scope={"assignments_only": True, "full_practice_history": False},
    )
    base.update(over)
    return Enrollment(**base)


# --- identity -----------------------------------------------------------------


@pytest.mark.parametrize(
    "value",
    ["", None, "daniel", "teacher@example.invalid", "not-a-uuid", T_UID.upper() + "x", "u1234"],
)
def test_non_uuid_identity_is_never_an_identity(value):
    assert normalize_auth_user_id(value) == ""


def test_uppercase_uuid_is_normalized_not_rejected():
    assert normalize_auth_user_id(T_UID.upper()) == T_UID


# --- the enrollment primitive --------------------------------------------------


def test_active_enrollment_grants_the_teacher():
    assert is_active_teacher_of(teacher(), S_MID, [active_enrollment()]) is True


def test_invited_but_unaccepted_enrollment_grants_nothing():
    assert is_active_teacher_of(teacher(), S_MID, [active_enrollment(status="invited")]) is False


def test_revoked_enrollment_grants_nothing():
    assert is_active_teacher_of(teacher(), S_MID, [active_enrollment(status="revoked")]) is False


def test_active_enrollment_without_consent_is_treated_as_inactive():
    assert is_active_teacher_of(teacher(), S_MID, [active_enrollment(consent_id="")]) is False


def test_active_status_without_acceptance_is_treated_as_inactive():
    assert is_active_teacher_of(teacher(), S_MID, [active_enrollment(accepted=False)]) is False


def test_teacher_cannot_reach_a_student_they_are_not_enrolled_with():
    assert is_active_teacher_of(teacher(), S2_MID, [active_enrollment()]) is False


def test_another_teacher_cannot_borrow_the_enrollment():
    other = teacher(member_id=T2_MID, auth=T2_UID)
    assert is_active_teacher_of(other, S_MID, [active_enrollment()]) is False


def test_suspended_teacher_account_grants_nothing():
    assert is_active_teacher_of(teacher(status="suspended"), S_MID, [active_enrollment()]) is False


def test_a_student_account_cannot_act_as_a_teacher():
    impostor = Member(member_id=T_MID, auth_user_id=T_UID, role=ROLE_STUDENT, status="active")
    assert is_active_teacher_of(impostor, S_MID, [active_enrollment()]) is False


def test_self_enrollment_is_rejected():
    weird = active_enrollment(student_member_id=T_MID)
    assert is_active_teacher_of(teacher(), T_MID, [weird]) is False


def test_no_enrollments_at_all_grants_nothing():
    assert is_active_teacher_of(teacher(), S_MID, []) is False


# --- assignment-scoped evidence -------------------------------------------------


def test_teacher_reads_evidence_for_own_assignment_and_enrolled_student():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID, target_student_ids=(S_MID,))
    assert can_teacher_read_assignment_evidence(teacher(), a, S_MID, [active_enrollment()]) is True


def test_teacher_cannot_read_evidence_on_another_teachers_assignment():
    foreign = Assignment(assignment_id=A_ID, teacher_member_id=T2_MID, target_student_ids=(S_MID,))
    assert (
        can_teacher_read_assignment_evidence(teacher(), foreign, S_MID, [active_enrollment()])
        is False
    )


def test_owning_the_assignment_is_not_enough_without_an_active_enrollment():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID, target_student_ids=(S2_MID,))
    assert can_teacher_read_assignment_evidence(teacher(), a, S2_MID, [active_enrollment()]) is False


def test_teacher_owns_assignment_requires_the_teacher_role_and_active_status():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID)
    assert teacher_owns_assignment(teacher(), a) is True
    assert teacher_owns_assignment(teacher(status="pending"), a) is False


# --- the separate full-history scope --------------------------------------------


def test_default_enrollment_does_not_grant_full_practice_history():
    assert can_teacher_read_full_practice_history(teacher(), S_MID, [active_enrollment()]) is False


def test_full_history_requires_the_explicit_flag():
    granted = active_enrollment(
        scope={"assignments_only": False, "full_practice_history": True}
    )
    assert can_teacher_read_full_practice_history(teacher(), S_MID, [granted]) is True


@pytest.mark.parametrize("truthy", ["true", "True", 1, "1", "yes"])
def test_full_history_flag_must_be_a_real_boolean_not_a_truthy_string(truthy):
    """A string "true" from a hand-edited row must not silently widen access."""
    sloppy = active_enrollment(scope={"full_practice_history": truthy})
    assert can_teacher_read_full_practice_history(teacher(), S_MID, [sloppy]) is False


def test_full_history_flag_on_a_revoked_enrollment_grants_nothing():
    revoked = active_enrollment(
        status="revoked", scope={"full_practice_history": True}
    )
    assert can_teacher_read_full_practice_history(teacher(), S_MID, [revoked]) is False


# --- students --------------------------------------------------------------------


def test_student_reads_an_assignment_targeted_at_them():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID, target_student_ids=(S_MID,))
    assert can_student_read_assignment(student(), a) is True


def test_student_cannot_read_an_assignment_targeted_at_someone_else():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID, target_student_ids=(S2_MID,))
    assert can_student_read_assignment(student(), a) is False


def test_student_reads_a_class_assignment_only_for_their_own_class():
    a = Assignment(assignment_id=A_ID, teacher_member_id=T_MID, target_class_ids=("class-tue",))
    assert can_student_read_assignment(student(), a, ("class-tue",)) is True
    assert can_student_read_assignment(student(), a, ("class-wed",)) is False
    assert can_student_read_assignment(student(), a, ()) is False


def test_student_may_not_mint_teacher_or_analysis_evidence():
    assert can_student_write_evidence_level(student(), "self_reported") is True
    assert can_student_write_evidence_level(student(), "auto_tracked") is True
    assert can_student_write_evidence_level(student(), "recording_submitted") is True
    assert can_student_write_evidence_level(student(), "ai_analyzed") is False
    assert can_student_write_evidence_level(student(), "teacher_reviewed") is False


def test_a_student_can_never_read_another_student():
    assert can_read_other_student(student(), S2_MID) is False
    assert can_read_other_student(teacher(), S2_MID) is False


# --- school administrators ---------------------------------------------------------


def test_admin_reads_only_their_own_org_membership():
    admin = Member(
        member_id=T2_MID, auth_user_id=T2_UID, role=ROLE_SCHOOL_ADMIN, status="active", org_id="org-a"
    )
    assert can_admin_read_org_members(admin, "org-a") is True
    assert can_admin_read_org_members(admin, "org-b") is False
    assert can_admin_read_org_members(admin, "") is False


def test_admin_never_reads_practice_detail():
    admin = Member(
        member_id=T2_MID, auth_user_id=T2_UID, role=ROLE_SCHOOL_ADMIN, status="active", org_id="org-a"
    )
    assert can_admin_read_practice_detail(admin) is False


def test_admin_is_not_a_teacher_of_anybody():
    admin = Member(
        member_id=T_MID, auth_user_id=T_UID, role=ROLE_SCHOOL_ADMIN, status="active", org_id="org-a"
    )
    assert is_active_teacher_of(admin, S_MID, [active_enrollment()]) is False


# --- verification ordering ----------------------------------------------------------


def test_verification_minimum_ordering():
    assert meets_verification_minimum("teacher_reviewed", "self_reported") is True
    assert meets_verification_minimum("self_reported", "self_reported") is True
    assert meets_verification_minimum("auto_tracked", "self_reported") is False
    assert meets_verification_minimum("recording_submitted", "ai_analyzed") is False


@pytest.mark.parametrize("bad", ["", None, "completed", "mastered", "passed"])
def test_unknown_verification_values_fail_closed(bad):
    assert meets_verification_minimum(bad, "self_reported") is False
    assert meets_verification_minimum("teacher_reviewed", bad) is False
