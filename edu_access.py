"""Explicit, fail-closed authorization for the Teacher & Student Center — the SECOND line.

The first line is row-level security in ``edu/migrations/002_edu_rls.sql``, enforced by Postgres
against the signed-in user's JWT. This module exists so the application can refuse an unauthorized
read *before* building a request, and so the rules are testable without a database. It is written in
the same spirit as ``suite_access_policy``: the account is the immutable Supabase Auth user id, and
missing or malformed input grants nothing.

It must never be the only gate. If a function here says yes and RLS says no, RLS wins and the
application has a bug. If this module says no, no request is made at all.

Deliberate omissions:

* no function here grants a teacher access to a student's practice blob, session state, private
  compositions or unrelated recordings — there is no such permission to grant;
* no role, class, organization or display name grants anything on its own; only an active
  enrollment does;
* there is no "admin override". A school admin is not a teacher of anybody.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any

_UUID_RE = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")

ROLE_TEACHER = "teacher"
ROLE_STUDENT = "student"
ROLE_SCHOOL_ADMIN = "school_admin"
ROLES: frozenset[str] = frozenset({ROLE_TEACHER, ROLE_STUDENT, ROLE_SCHOOL_ADMIN})

STATUS_INVITED = "invited"
STATUS_ACTIVE = "active"
STATUS_REVOKED = "revoked"

#: The six verification levels, weakest first. Order matters: a completion rule names a minimum.
VERIFICATION_LEVELS: tuple[str, ...] = (
    # Weakest first, and confirmed_untimed is weakest of all: it says a tool was used, not for how
    # long and not that an instrument was played. It must sit BELOW auto_tracked, because the test
    # is index(attained) >= index(minimum) -- placed any higher, a completion rule demanding
    # measured practice would be satisfied by a bare confirmation.
    "confirmed_untimed",
    "auto_tracked",
    "self_reported",
    "recording_submitted",
    "ai_analyzed",
    "teacher_reviewed",
)

#: Levels a student may write for themselves. The other two require a teacher or an analysis run.
#: Must stay in step with the edu_evidence_insert_student policy (migration 013): if the
#: application permits a level the policy refuses, the write fails at the database with a
#: confusing error; if the policy permits one the application refuses, the check here is
#: the only thing standing between a caller and a level it did not earn.
STUDENT_WRITABLE_LEVELS: frozenset[str] = frozenset(
    {"auto_tracked", "confirmed_untimed", "self_reported", "recording_submitted"}
)


def normalize_auth_user_id(value: Any) -> str:
    """A lowercase UUID, or "" for anything else. Mirrors suite_access_policy."""
    text = str(value or "").strip().lower()
    return text if _UUID_RE.match(text) else ""


def normalize_member_id(value: Any) -> str:
    text = str(value or "").strip().lower()
    return text if _UUID_RE.match(text) else ""


@dataclass(frozen=True)
class Member:
    """One account acting in one role. A person who teaches and studies has two Members."""

    member_id: str
    auth_user_id: str
    role: str
    status: str = "pending"
    org_id: str = ""
    is_minor: bool = False

    @property
    def valid(self) -> bool:
        return bool(
            normalize_member_id(self.member_id)
            and normalize_auth_user_id(self.auth_user_id)
            and self.role in ROLES
        )

    @property
    def usable(self) -> bool:
        return self.valid and self.status == "active"


@dataclass(frozen=True)
class Enrollment:
    """The permission primitive. Nothing but an active one grants a teacher anything."""

    teacher_member_id: str
    student_member_id: str
    status: str = STATUS_INVITED
    scope: dict[str, Any] = field(default_factory=dict)
    consent_id: str = ""
    accepted: bool = False

    @property
    def active(self) -> bool:
        return (
            self.status == STATUS_ACTIVE
            and bool(normalize_member_id(self.teacher_member_id))
            and bool(normalize_member_id(self.student_member_id))
            and self.teacher_member_id != self.student_member_id
            # An active enrollment without recorded consent is malformed: treat as inactive.
            and bool(str(self.consent_id or "").strip())
            and self.accepted
        )

    @property
    def grants_full_history(self) -> bool:
        """The separate, consented scope flag. Off unless explicitly and truthfully set."""
        if not self.active:
            return False
        return self.scope.get("full_practice_history") is True


@dataclass(frozen=True)
class Assignment:
    assignment_id: str
    teacher_member_id: str
    target_student_ids: tuple[str, ...] = ()
    target_class_ids: tuple[str, ...] = ()


def _enrollment_between(
    enrollments: list[Enrollment] | tuple[Enrollment, ...],
    teacher_member_id: str,
    student_member_id: str,
) -> Enrollment | None:
    teacher = normalize_member_id(teacher_member_id)
    student = normalize_member_id(student_member_id)
    if not teacher or not student:
        return None
    for enrollment in enrollments or ():
        if (
            normalize_member_id(enrollment.teacher_member_id) == teacher
            and normalize_member_id(enrollment.student_member_id) == student
        ):
            return enrollment
    return None


def is_active_teacher_of(
    teacher: Member,
    student_member_id: str,
    enrollments: list[Enrollment] | tuple[Enrollment, ...],
) -> bool:
    """The single question every teacher permission below is built on."""
    if not teacher.usable or teacher.role != ROLE_TEACHER:
        return False
    enrollment = _enrollment_between(enrollments, teacher.member_id, student_member_id)
    return bool(enrollment and enrollment.active)


def assignment_targets_student(
    assignment: Assignment,
    student_member_id: str,
    student_class_ids: tuple[str, ...] = (),
) -> bool:
    student = normalize_member_id(student_member_id)
    if not student:
        return False
    if student in {normalize_member_id(s) for s in assignment.target_student_ids}:
        return True
    classes = {str(c).strip().lower() for c in student_class_ids if str(c or "").strip()}
    return bool(classes & {str(c).strip().lower() for c in assignment.target_class_ids})


def teacher_owns_assignment(teacher: Member, assignment: Assignment) -> bool:
    if not teacher.usable or teacher.role != ROLE_TEACHER:
        return False
    return normalize_member_id(assignment.teacher_member_id) == normalize_member_id(
        teacher.member_id
    )


def can_teacher_read_assignment_evidence(
    teacher: Member,
    assignment: Assignment,
    student_member_id: str,
    enrollments: list[Enrollment] | tuple[Enrollment, ...],
) -> bool:
    """Evidence for one student on one assignment: needs BOTH ownership and an active enrollment."""
    return teacher_owns_assignment(teacher, assignment) and is_active_teacher_of(
        teacher, student_member_id, enrollments
    )


def can_teacher_read_full_practice_history(
    teacher: Member,
    student_member_id: str,
    enrollments: list[Enrollment] | tuple[Enrollment, ...],
) -> bool:
    """Only with the separate scope flag. Default enrollments return False."""
    if not is_active_teacher_of(teacher, student_member_id, enrollments):
        return False
    enrollment = _enrollment_between(enrollments, teacher.member_id, student_member_id)
    return bool(enrollment and enrollment.grants_full_history)


def can_student_read_assignment(
    student: Member,
    assignment: Assignment,
    student_class_ids: tuple[str, ...] = (),
) -> bool:
    if not student.usable or student.role != ROLE_STUDENT:
        return False
    return assignment_targets_student(assignment, student.member_id, student_class_ids)


def can_student_write_evidence_level(student: Member, level: str) -> bool:
    """A student may record what they did and what the app saw — not a review or an analysis."""
    if not student.usable or student.role != ROLE_STUDENT:
        return False
    return str(level or "").strip().lower() in STUDENT_WRITABLE_LEVELS


def can_read_other_student(viewer: Member, other_student_member_id: str) -> bool:
    """Always False. Present so the rule is explicit, testable, and cannot be added by accident."""
    return False


def can_admin_read_org_members(admin: Member, org_id: str) -> bool:
    if not admin.usable or admin.role != ROLE_SCHOOL_ADMIN:
        return False
    org = str(org_id or "").strip().lower()
    return bool(org) and str(admin.org_id or "").strip().lower() == org


def can_admin_read_practice_detail(admin: Member) -> bool:
    """Always False. Administrators get participation aggregates, never practice detail."""
    return False


def meets_verification_minimum(attained: str, minimum: str) -> bool:
    """Is ``attained`` at least ``minimum`` on the six-level scale?

    Unknown values fail closed. Note this is an ORDERING for completion rules only; it never licenses
    presenting a lower level as a higher one.
    """
    a = str(attained or "").strip().lower()
    m = str(minimum or "").strip().lower()
    if a not in VERIFICATION_LEVELS or m not in VERIFICATION_LEVELS:
        return False
    return VERIFICATION_LEVELS.index(a) >= VERIFICATION_LEVELS.index(m)


__all__ = [
    "Assignment",
    "Enrollment",
    "Member",
    "ROLES",
    "ROLE_SCHOOL_ADMIN",
    "ROLE_STUDENT",
    "ROLE_TEACHER",
    "STUDENT_WRITABLE_LEVELS",
    "VERIFICATION_LEVELS",
    "assignment_targets_student",
    "can_admin_read_org_members",
    "can_admin_read_practice_detail",
    "can_read_other_student",
    "can_student_read_assignment",
    "can_student_write_evidence_level",
    "can_teacher_read_assignment_evidence",
    "can_teacher_read_full_practice_history",
    "is_active_teacher_of",
    "meets_verification_minimum",
    "normalize_auth_user_id",
    "normalize_member_id",
    "teacher_owns_assignment",
]
