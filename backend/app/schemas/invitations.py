from datetime import datetime
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, EmailStr, Field

from app.models import Invitation, InvitationKind, InvitationStatus, LessonFormat
from app.schemas.common import DurationMinutes, FullName, PriceKopecks, Subject, Token
from app.schemas.students import GuardianPermissions


class StudentTerms(BaseModel):
    subject: Subject
    price_kopecks: PriceKopecks
    duration_minutes: DurationMinutes
    format: LessonFormat


class StudentInvitationCreate(StudentTerms):
    """A tutor invites a student with the terms of their lessons."""

    kind: Literal["student"]
    email: EmailStr | None = Field(default=None, description="Send the link by email")
    student_name: FullName | None = Field(default=None, description="For the tutor's reference")


class GuardianInvitationCreate(BaseModel):
    """A tutor or a student invites a parent of the student."""

    kind: Literal["guardian"]
    student_id: UUID
    permissions: GuardianPermissions = Field(default_factory=GuardianPermissions)
    email: EmailStr | None = Field(default=None, description="Send the link by email")


InvitationCreate = Annotated[
    StudentInvitationCreate | GuardianInvitationCreate, Field(discriminator="kind")
]


class InvitationOut(BaseModel):
    id: UUID
    kind: InvitationKind
    status: InvitationStatus
    email: str | None
    created_at: datetime
    expires_at: datetime
    accepted_at: datetime | None
    student_terms: StudentTerms | None
    student_id: UUID | None
    student_name: str | None
    permissions: GuardianPermissions | None


class InvitationCreated(BaseModel):
    invitation: InvitationOut
    url: str = Field(description="Shown once: only a hash of the token is stored")


class InvitationPreview(BaseModel):
    """What the invited person sees before accepting."""

    kind: InvitationKind
    status: InvitationStatus
    inviter_name: str
    expires_at: datetime
    student_terms: StudentTerms | None
    student_name: str | None
    permissions: GuardianPermissions | None


class InvitationTokenRequest(BaseModel):
    token: Token


class AcceptInvitationRequest(BaseModel):
    token: Token
    student_id: UUID | None = Field(
        default=None,
        description="A parent accepts a tutor's invitation for a child without an account",
    )


class AcceptInvitationResult(BaseModel):
    kind: InvitationKind
    student_id: UUID
    tutoring_id: UUID | None = None
    guardian_link_id: UUID | None = None


def _student_terms(invitation: Invitation) -> StudentTerms | None:
    if invitation.kind != InvitationKind.STUDENT:
        return None
    return StudentTerms.model_validate(invitation.terms)


def _permissions(invitation: Invitation) -> GuardianPermissions | None:
    if invitation.kind != InvitationKind.GUARDIAN:
        return None
    return GuardianPermissions.model_validate(invitation.terms["permissions"])


def _student_name(invitation: Invitation) -> str | None:
    """Expects `student` to be loaded."""
    if invitation.kind == InvitationKind.STUDENT:
        name = invitation.terms.get("student_name")
        return str(name) if name else None
    return invitation.student.full_name if invitation.student else None


def invitation_out(invitation: Invitation, now: datetime) -> InvitationOut:
    return InvitationOut(
        id=invitation.id,
        kind=invitation.kind,
        status=invitation.status_at(now),
        email=invitation.email,
        created_at=invitation.created_at,
        expires_at=invitation.expires_at,
        accepted_at=invitation.accepted_at,
        student_terms=_student_terms(invitation),
        student_id=invitation.student_id,
        student_name=_student_name(invitation),
        permissions=_permissions(invitation),
    )


def invitation_preview(invitation: Invitation, now: datetime) -> InvitationPreview:
    """Expects `created_by` and `student` to be loaded."""
    return InvitationPreview(
        kind=invitation.kind,
        status=invitation.status_at(now),
        inviter_name=invitation.created_by.full_name,
        expires_at=invitation.expires_at,
        student_terms=_student_terms(invitation),
        student_name=_student_name(invitation),
        permissions=_permissions(invitation),
    )
