from datetime import date, datetime
from typing import Literal, Self
from uuid import UUID

from pydantic import BaseModel, Field

from app.domain.permissions import (
    GUARDIAN_LINK_ACTIONS,
    STUDENT_ACTIONS,
    Action,
    GuardianLinkFacts,
    GuardianPermission,
    StudentFacts,
    can,
)
from app.models import GuardianLink, LessonFormat, StudentProfile, TutorStudent
from app.schemas.common import BirthDate, DurationMinutes, FullName, PriceKopecks, Subject

ConsentStatus = Literal["not_required", "pending", "granted"]


class GuardianPermissions(BaseModel):
    schedule: bool = True
    homework: bool = True
    finance: bool = True
    feedback: bool = True

    @classmethod
    def from_set(cls, permissions: frozenset[GuardianPermission]) -> Self:
        return cls(
            **{permission.value: permission in permissions for permission in GuardianPermission}
        )

    def to_set(self) -> frozenset[GuardianPermission]:
        return frozenset(
            permission for permission in GuardianPermission if getattr(self, permission.value)
        )


class StudentSummary(BaseModel):
    id: UUID
    full_name: str
    has_account: bool


class TutoringOut(BaseModel):
    id: UUID
    tutor_id: UUID
    tutor_name: str
    subject: str
    price_kopecks: int | None = Field(description="Hidden without access to finances")
    duration_minutes: int
    format: LessonFormat
    created_at: datetime


class GuardianOut(BaseModel):
    link_id: UUID
    guardian_id: UUID
    guardian_name: str
    permissions: GuardianPermissions
    consent_status: ConsentStatus
    allowed_actions: list[Action] = Field(
        description="What the current user may do with this guardian link"
    )


class StudentDetail(BaseModel):
    id: UUID
    full_name: str
    birth_date: date | None
    has_account: bool
    guardian_consent_required: bool = Field(
        description="An adult with an account: guardians see data only after consent"
    )
    tutorings: list[TutoringOut]
    guardians: list[GuardianOut]
    allowed_actions: list[Action] = Field(description="What the current user may do")


class ChildItem(BaseModel):
    link_id: UUID
    student_id: UUID
    full_name: str
    consent_status: ConsentStatus
    permissions: GuardianPermissions
    student: StudentDetail | None = Field(description="Empty until the student consents")


class TutorStudentItem(BaseModel):
    id: UUID
    subject: str
    price_kopecks: int
    duration_minutes: int
    format: LessonFormat
    created_at: datetime
    student: StudentSummary


class CreateChildRequest(BaseModel):
    full_name: FullName
    birth_date: BirthDate | None = None


class UpdateStudentRequest(BaseModel):
    full_name: FullName | None = None
    birth_date: BirthDate | None = None


class UpdateTutoringRequest(BaseModel):
    subject: Subject | None = None
    price_kopecks: PriceKopecks | None = None
    duration_minutes: DurationMinutes | None = None
    format: LessonFormat | None = None


class UpdateGuardianLinkRequest(BaseModel):
    permissions: GuardianPermissions


def consent_status(link: GuardianLink, facts: StudentFacts) -> ConsentStatus:
    if not facts.needs_guardian_consent:
        return "not_required"
    return "granted" if link.consented_at is not None else "pending"


def guardian_out(link: GuardianLink, facts: StudentFacts, actor_id: UUID) -> GuardianOut:
    link_facts = GuardianLinkFacts(guardian_id=link.guardian_id, student=facts)
    return GuardianOut(
        link_id=link.id,
        guardian_id=link.guardian_id,
        guardian_name=link.guardian.full_name,
        permissions=GuardianPermissions.from_set(link.permissions),
        consent_status=consent_status(link, facts),
        allowed_actions=[
            action for action in GUARDIAN_LINK_ACTIONS if can(actor_id, action, link_facts)
        ],
    )


def tutoring_out(tutoring: TutorStudent, facts: StudentFacts, actor_id: UUID) -> TutoringOut:
    # A tutor sees their own price, not what other tutors of the same student charge.
    sees_price = actor_id == tutoring.tutor_id or (
        actor_id not in facts.tutor_ids and can(actor_id, Action.STUDENT_FINANCE, facts)
    )
    return TutoringOut(
        id=tutoring.id,
        tutor_id=tutoring.tutor_id,
        tutor_name=tutoring.tutor.full_name,
        subject=tutoring.subject,
        price_kopecks=tutoring.price_kopecks if sees_price else None,
        duration_minutes=tutoring.duration_minutes,
        format=tutoring.lesson_format,
        created_at=tutoring.created_at,
    )


def student_detail(student: StudentProfile, facts: StudentFacts, actor_id: UUID) -> StudentDetail:
    """Expects `tutorings.tutor` and `guardian_links.guardian` to be loaded."""
    return StudentDetail(
        id=student.id,
        full_name=student.full_name,
        birth_date=student.birth_date,
        has_account=facts.has_account,
        guardian_consent_required=facts.needs_guardian_consent,
        tutorings=[
            tutoring_out(tutoring, facts, actor_id)
            for tutoring in sorted(student.tutorings, key=lambda t: t.created_at)
        ],
        guardians=[
            guardian_out(link, facts, actor_id)
            for link in sorted(student.guardian_links, key=lambda link: link.created_at)
            if link.active
        ],
        allowed_actions=[action for action in STUDENT_ACTIONS if can(actor_id, action, facts)],
    )


def tutor_student_item(tutoring: TutorStudent) -> TutorStudentItem:
    student = tutoring.student
    return TutorStudentItem(
        id=tutoring.id,
        subject=tutoring.subject,
        price_kopecks=tutoring.price_kopecks,
        duration_minutes=tutoring.duration_minutes,
        format=tutoring.lesson_format,
        created_at=tutoring.created_at,
        student=StudentSummary(
            id=student.id, full_name=student.full_name, has_account=student.user_id is not None
        ),
    )
